"""Tests de src/models/schedule_audit.py (Q-C : PL d'audit de l'horaire, variables duales).

Lancement : python -m pytest tests/test_schedule_audit.py -q
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import pandas as pd
import pytest

from src.config import CARBURANT_PROVISOIRE, charger_config
from src.models import schedule_audit as sa
from src.models.fuel import ModeleCarburant


@pytest.fixture(scope="module")
def cfg():
    return charger_config().avec(CARBURANT_PROVISOIRE)      # repères calculés à la main (H)


@pytest.fixture(scope="module")
def audit(cfg):
    return sa.audit_provisoire(cfg)            # (résultat, flot de Marseille, tableau Q4)


def test_entrees_format_q4(cfg):
    q4, hor = sa.entrees_provisoires(cfg)
    assert list(q4.columns) == ["seq", "from_id", "to_id", "d", "e", "lmax", "stay", "hs"]
    assert len(q4) == 6 and q4.d.sum() == pytest.approx(1594.1)            # total searoute ; 18/11 : 1 593,0 -> 1 594,1 (WPI)
    assert (q4.lmax - q4.e == 2 * cfg.v("escales.delta_fenetre_h")).all()
    mer = [(hor.arrivee_utc[k] - hor.depart_utc[k - 1]).total_seconds() / 3600 for k in range(1, 7)]
    assert sum(mer) == pytest.approx(110) and q4.stay[:5].sum() == pytest.approx(48)   # 58 h avec La Goulette


def test_fenetre_nulle_redonne_l_horaire_publie(cfg):
    """delta = 0 : la seule solution est l'horaire publié (contrôle du modèle et des coûts)."""
    res, _, _ = sa.audit_provisoire(cfg, delta_h=0.0)
    assert res.statut == "Optimal"
    assert (res.horaire.arrivee_auditee == res.horaire.arrivee_publiee).all()
    assert (res.horaire.depart_audite == res.horaire.depart_publie).all()
    assert res.totaux["gain_usd"] == pytest.approx(0, abs=1e-6)
    assert res.troncons.t_publie_h.sum() == pytest.approx(110)


def test_audit_respecte_les_contraintes(cfg, audit):
    res, flot, q4 = audit
    assert res.statut == "Optimal"
    t = res.troncons
    assert (t.v_auditee_kn <= cfg.v("navire.v_max_kn") + 1e-6).all()
    assert (t.v_auditee_kn >= cfg.v("navire.v_min_kn") - 1e-6).all()
    assert (t.attente_h >= -1e-6).all()
    h = res.horaire[res.horaire.seq.between(1, 5)]
    assert (h.escale_auditee_h >= flot["s_min_h"] - 1e-6).all()
    # L'horaire publié est une solution réalisable : l'audit ne peut pas coûter plus cher.
    assert res.totaux["cout_audite_usd"] <= res.totaux["cout_publie_usd"] + 1e-6
    # Les tangentes approchent F par en dessous : l'objectif de la PL est sous le coût exact, de peu.
    assert res.totaux["objectif_pl_usd"] <= res.totaux["cout_audite_usd"] + 1e-6
    assert res.totaux["cout_audite_usd"] - res.totaux["objectif_pl_usd"] < 0.005 * res.totaux["cout_audite_usd"]


def test_signe_des_duals_et_complementarite(audit):
    """Problème min (5.0 bis) : dual >= 0 pour « >= », dual <= 0 pour « <= » ; dual non nul => saturée."""
    res = audit[0]
    d = res.duals
    assert (d[d.famille.isin(["escale_min", "arr_tot", "dep_tot", "vmax", "troncon"])].dual_usd_par_h >= -1e-6).all()
    assert (d[d.famille.isin(["arr_tard", "dep_tard", "vmin"])].dual_usd_par_h <= 1e-6).all()
    assert d[d.dual_usd_par_h.abs() > 1e-4].sature.all()


def test_dual_egale_difference_finie(cfg, audit):
    """Le dual est bien « ce que vaut une heure » : on déplace le second membre et on résout à nouveau."""
    res, flot, q4 = audit
    hor = sa.entrees_provisoires(cfg)[1]
    base = res.totaux["objectif_pl_usd"]
    s_min = {p: flot["s_min_h"] for p in q4.to_id[:-1]}
    eps = 0.01

    # (a) durée minimale à Marseille allongée de eps heure : le coût monte de dual x eps.
    dual = res.duals.set_index("contrainte").dual_usd_par_h["escale_min_4"]
    assert dual > 100           # Marseille est au plancher : dual strictement positif
    r = sa.auditer_horaire(q4, hor, cfg, {**s_min, "FRMRS": s_min["FRMRS"] + eps})
    assert (r.totaux["objectif_pl_usd"] - base) / eps == pytest.approx(dual, rel=0.02)

    # (b) durée minimale à Naples (non saturée, dual nul) : rien ne change.
    assert res.duals.set_index("contrainte").dual_usd_par_h["escale_min_2"] == pytest.approx(0, abs=1e-6)
    r = sa.auditer_horaire(q4, hor, cfg, {**s_min, "ITNAP": s_min["ITNAP"] + eps})
    assert r.totaux["objectif_pl_usd"] == pytest.approx(base, abs=1e-3)


def test_escales_saturees_et_phrases(audit):
    """Avec les valeurs provisoires (H) : les deux escales de 9 h (Palerme, Marseille) sont au plancher."""
    res = audit[0]
    d = res.duals.set_index("contrainte")
    assert d.sature["escale_min_1"] and d.sature["escale_min_4"]
    assert not d.sature["escale_min_2"] and not d.sature["escale_min_3"] and not d.sature["escale_min_5"]
    assert len(res.phrases) == 6
    assert res.phrases[0].startswith("Palerme") and "plancher" in res.phrases[0]
    assert res.phrases[3].startswith("Marseille") and "plancher" in res.phrases[3]


def test_fenetres_larges_vitesse_economique(cfg):
    """Contrôle de 6.11 : sans contrainte d'horaire ni coût de quai, vitesse constante = vitesse économique."""
    c = cfg.avec({"escales.compter_quai": False})
    q4, hor = sa.entrees_provisoires(c, delta_h=30.0)
    res = sa.auditer_horaire(q4, hor, c, s_min={})
    v_eco = ModeleCarburant.depuis_config(c).vitesse_economique(c.v("carburant.hs_defaut_m"))
    assert v_eco == pytest.approx(11.8, abs=0.2)
    assert (res.troncons.v_auditee_kn - v_eco).abs().max() < 0.5           # écart dû aux tangentes


def test_duree_minimale_trop_longue_horaire_impossible(cfg):
    """Une escale minimale plus longue que ce que la fenêtre permet : pas de solution (Phase I en E5)."""
    q4, hor = sa.entrees_provisoires(cfg)
    res = sa.auditer_horaire(q4, hor, cfg, s_min={"FRMRS": 12.0})          # publié 9 h, fenêtre +/- 1 h
    assert res.statut != "Optimal"


def test_part_ets_par_troncon(cfg):
    q4, _ = sa.entrees_provisoires(cfg)
    c, q = sa.couts_unitaires(q4, cfg)
    quota = 86.69 * cfg.v("prix.usd_par_eur") * 3.114
    assert c[0] == pytest.approx(626.5 + 0.5 * quota) and c[5] == pytest.approx(626.5 + 0.5 * quota)   # La Goulette
    assert all(x == pytest.approx(626.5 + quota) for x in c[1:5])                                      # intra-UE
    assert q[5] == 0 or q[5] == pytest.approx(2.0 * 1526.5)      # La Goulette : hors UE, pas de quota à quai
    c2, q2 = sa.couts_unitaires(q4, cfg.avec({"escales.branchement_quai": ["FRMRS"]}))
    assert q2[3] == 0 and q2[2] > 0                              # Marseille branchée : quai gratuit


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
