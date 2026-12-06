"""Tests de l'étape E4 : audit de l'horaire (Q-C) sur les données du graphe, deux variantes.

Sans Neo4j : un faux client renvoie Q4 et HORAIRE_PUBLIE tels que le graphe les donne
(même calcul que src/kg/preparation.py). L'intégration sur un vrai moteur Cypher est dans
tests/test_kg.py (FalkorDB, Linux) ; le contrôle qui fait foi reste la machine de Sarra.

Repères de E4a (00.12, recalcul du 18 novembre 2026), Hs = 0,5 m partout :
    carburant publié 433,0 t ; variante B : 415,7 t, gain 44 481 USD, escales saturées Palerme et Marseille.

Lien avec le cours : partie 1, PL, dualité (signe des duals vérifié par différence finie, 5.0 bis).

Lancement : python -m pytest tests/test_reglages.py -q
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import pandas as pd
import pytest

from src.config import CARBURANT_PROVISOIRE, charger_config
from src.kg import preparation as pm
from src.models import reglages as rg
from src.models import schedule_audit as sa
from src.models.berthing import duree_min_escale

HS_E3 = {"T1": 0.62, "T2": 0.53, "T3": 0.51, "T4": 0.66, "T5": 0.74, "T6": 0.77}    # 00.18 (arrondis)


@pytest.fixture(scope="module")
def cfg():
    return charger_config().avec(CARBURANT_PROVISOIRE)      # repères calculés à la main (H)


class FauxGraphe:
    """Répond aux deux requêtes de E4 comme le ferait Neo4j après python -m src.kg.chargeur."""

    def __init__(self, cfg, decalage_nm: float = 0.0):
        self.legs = pm.troncons(cfg, RACINE)
        self.legs["distance_nm"] = self.legs.distance_nm + decalage_nm
        self.cfg = cfg

    def df(self, requete, **p):
        l = self.legs
        if "eta_window_start_h" in requete:                                   # Q4_ENTREES_MODELES
            return pd.DataFrame({"seq": l.seq, "from_id": l.from_id, "to_id": l.to_id, "d": l.distance_nm,
                                 "e": l.eta_window_start_h, "lmax": l.eta_window_end_h, "stay": l.stay_h,
                                 "hs": p["hs_defaut"]})
        if "depart_utc" in requete:                                           # HORAIRE_PUBLIE
            return pd.DataFrame({"seq": l.seq, "from_id": l.from_id, "to_id": l.to_id, "depart_utc": l.depart_utc,
                                 "arrivee_utc": l.arrivee_utc, "stay": l.stay_h})
        raise AssertionError(requete[:60])


def smin(cfg, q4):
    return rg.s_min_ports(cfg, duree_min_escale(cfg), list(q4.to_id[:-1]))


def test_hs_saison_lu_et_message_si_absent(tmp_path):
    (tmp_path / "resultats" / "e3").mkdir(parents=True)
    with pytest.raises(rg.HsSaisonAbsent, match="python -m src.climate"):
        rg.hs_saison(tmp_path)
    pd.DataFrame({"troncon": list(HS_E3), "hs_moy_moyenne_m": list(HS_E3.values())}).to_csv(
        tmp_path / rg.FICHIER_HS, index=False)
    assert rg.hs_saison(tmp_path) == HS_E3


def test_graphe_redonne_les_fichiers_de_e1(cfg):
    q4, hor, c = rg.entrees_graphe(FauxGraphe(cfg), cfg, HS_E3)
    assert c["identique"] and c["ecart_max"] < 1e-9
    assert list(q4.hs) == list(HS_E3.values()) and set(q4.hs_source) == {"saison E3"}
    q4f, horf = sa.entrees_provisoires(cfg)
    assert list(hor.port_id) == list(horf.port_id)


def test_graphe_perime_refuse(cfg):
    with pytest.raises(ValueError, match="src.kg.chargeur"):
        rg.entrees_graphe(FauxGraphe(cfg, decalage_nm=1.0), cfg, HS_E3)


def test_repere_e4a_retrouve_avec_hs_05(cfg):
    """Hs = 0,5 m : la variante B redonne exactement E4a (00.12, recalcul du 18 novembre 2026)."""
    q4, hor, _ = rg.entrees_graphe(FauxGraphe(cfg), cfg, None)
    r = sa.auditer_horaire(q4, hor, cfg, smin(cfg, q4))
    assert r.totaux["carburant_mer_publie_t"] == pytest.approx(433.0, abs=0.05)
    assert r.totaux["carburant_mer_audite_t"] == pytest.approx(415.7, abs=0.05)
    assert r.totaux["gain_usd"] == pytest.approx(44481, abs=1)
    assert rg.escales_saturees(r) == ["ITPMO", "FRMRS"]


def test_variante_a_garde_110_h_de_mer_et_48_h_a_quai(cfg):
    q4, hor, _ = rg.entrees_graphe(FauxGraphe(cfg), cfg, HS_E3)
    a = sa.auditer_horaire(q4, hor, cfg, smin(cfg, q4), escales_fixees=True)
    b = sa.auditer_horaire(q4, hor, cfg, smin(cfg, q4))
    assert a.totaux["mer_audite_h"] == pytest.approx(110.0, abs=1e-6)
    assert a.totaux["quai_audite_h"] == pytest.approx(48.0, abs=1e-6)
    for x in a.horaire.itertuples():                                      # chaque escale à sa durée publiée
        if x.escale_publiee_h == x.escale_publiee_h and x.escale_publiee_h is not None:
            assert x.escale_auditee_h == pytest.approx(x.escale_publiee_h, abs=1e-6)
    assert 0 < a.totaux["gain_usd"] < b.totaux["gain_usd"]                # A <= B : B est la borne haute
    assert a.totaux["gain_pct"] < 2.0                                     # ordre de grandeur de 6.7 (≈ 1,2 %)


def test_hs_de_saison_augmente_le_carburant(cfg):
    """Hs de saison > 0,5 m sur 5 tronçons : carburant publié plus élevé, de 2,6 à 3,9 % au plus par tronçon (00.18)."""
    g = FauxGraphe(cfg)
    q05, hor, _ = rg.entrees_graphe(g, cfg, None)
    qs, _, _ = rg.entrees_graphe(g, cfg, HS_E3)
    r05 = sa.auditer_horaire(q05, hor, cfg, smin(cfg, q05))
    rs = sa.auditer_horaire(qs, hor, cfg, smin(cfg, qs))
    assert rs.totaux["carburant_mer_publie_t"] > r05.totaux["carburant_mer_publie_t"]
    hausse = rs.totaux["carburant_mer_publie_t"] / r05.totaux["carburant_mer_publie_t"] - 1
    assert 0 < hausse < 0.02


def test_dual_mer_totale_par_difference_finie(cfg):
    """Signe du dual de l'égalité « mer_totale » (problème min, HiGHS : pi lu directement, 5.0 bis)."""
    q4, hor, _ = rg.entrees_graphe(FauxGraphe(cfg), cfg, HS_E3)
    s = smin(cfg, q4)
    r0 = sa.auditer_horaire(q4, hor, cfg, s, escales_fixees=True)
    eps = 0.01
    rp = sa.auditer_horaire(q4, hor, cfg, s, escales_fixees=True, mer_totale_h=110.0 + eps)
    y = r0.totaux["dual_mer_totale_usd_par_h"]
    assert (rp.totaux["objectif_pl_usd"] - r0.totaux["objectif_pl_usd"]) / eps == pytest.approx(y, rel=1e-4)
    assert y < 0                                                          # une heure de mer de plus fait gagner


def test_dual_escale_min_par_difference_finie(cfg):
    """Variante B : dual de la durée minimale de Palerme = coût d'une heure d'escale imposée en plus."""
    q4, hor, _ = rg.entrees_graphe(FauxGraphe(cfg), cfg, HS_E3)
    s = smin(cfg, q4)
    r0 = sa.auditer_horaire(q4, hor, cfg, s)
    d = r0.duals.set_index("contrainte").dual_usd_par_h["escale_min_1"]
    s2 = dict(s, ITPMO=s["ITPMO"] + 0.01)
    r1 = sa.auditer_horaire(q4, hor, cfg, s2)
    assert (r1.totaux["objectif_pl_usd"] - r0.totaux["objectif_pl_usd"]) / 0.01 == pytest.approx(d, rel=1e-3)
    assert d > 0


def test_une_phrase_par_escale_saturee(cfg):
    q4, hor, _ = rg.entrees_graphe(FauxGraphe(cfg), cfg, HS_E3)
    b = sa.auditer_horaire(q4, hor, cfg, smin(cfg, q4))
    ph = rg.phrases_saturees(b)
    assert len(ph) == len(rg.escales_saturees(b)) == 2
    assert ph[0].startswith("Palerme : l'escale est à son plancher") and "USD" in ph[0]


def test_programme_principal_ecrit_les_sorties(cfg, tmp_path, capsys):
    (tmp_path / "resultats" / "e3").mkdir(parents=True)
    pd.DataFrame({"troncon": list(HS_E3), "hs_moy_moyenne_m": list(HS_E3.values())}).to_csv(
        tmp_path / rg.FICHIER_HS, index=False)
    assert rg.main(["--sans-ecrire"], kg=FauxGraphe(cfg), racine=tmp_path) == 0
    out = capsys.readouterr().out
    assert "les deux chiffres côte à côte" in out and "Palerme : l'escale est à son plancher" in out
    for f in ("cote_a_cote.csv", "duals_A.csv", "duals_B.csv", "resume_e4.md", "sensibilite_fenetre.csv"):
        assert (tmp_path / "resultats" / "e4" / f).exists()
    t = pd.read_csv(tmp_path / "resultats" / "e4" / "cote_a_cote.csv").set_index("indicateur")
    assert t.loc["Heures en mer", "A_110h_mer_fixees"] == pytest.approx(110.0)
    sens = pd.read_csv(tmp_path / "resultats" / "e4" / "sensibilite_fenetre.csv")
    assert (sens[sens.delta_h == 0].gain_usd.abs() < 1e-6).all()          # fenêtre nulle : horaire publié retrouvé
