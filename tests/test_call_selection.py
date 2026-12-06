"""Tests de src/models/call_selection.py (Q-B : PLNE de choix des escales, Big M, contrôle DFS).

Lancement : python -m pytest tests/test_call_selection.py -q
"""
import shutil
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import pandas as pd
import pytest

from src.config import CARBURANT_PROVISOIRE, charger_config
from src.models import call_selection as cs
from src.models import schedule_audit as sa

PAX = 5714


@pytest.fixture(scope="module")
def cfg():
    return charger_config().avec(CARBURANT_PROVISOIRE)      # repères calculés à la main (H)


@pytest.fixture(scope="module")
def scenarios(cfg):
    """Les quatre scénarios de l'étape E5a : (instance, PLNE, DFS, audit)."""
    cas = {"aucun": [], **cfg.v("selection.scenarios")}
    return {nom: cs.resoudre_scenario(cfg, fermes) for nom, fermes in cas.items()}


def test_aucun_port_ferme_redonne_la_boucle_publiee(cfg, scenarios):
    inst, plne, dfs, audit = scenarios["aucun"]
    assert plne.sequence == ["DEP", "ITPMO", "ITNAP", "ITLIV", "FRMRS", "ESBCN", "RET"]
    assert plne.penalites == 0 and not plne.sautees and not plne.remplacees
    # La séquence passée à l'audit redonne exactement le résultat de l'étape E4a.
    e4a = sa.audit_provisoire(cfg)[0]
    assert audit.totaux["cout_audite_usd"] == pytest.approx(e4a.totaux["cout_audite_usd"], rel=1e-9)


@pytest.mark.parametrize("nom", ["aucun", "marseille_ferme", "palerme_ferme", "marseille_et_toulon_fermes"])
def test_plne_et_dfs_donnent_le_meme_cout(nom, scenarios):
    inst, plne, dfs, _ = scenarios[nom]
    assert plne.statut == dfs.statut == "Optimal"
    assert plne.objectif == pytest.approx(dfs.objectif, rel=1e-6)
    # l'élagage ne change pas l'optimum : énumération complète
    complet = cs.enumerer_dfs(inst, elagage=False)
    assert complet.objectif == pytest.approx(dfs.objectif, rel=1e-9)
    assert complet.taille["etats_explores"] >= dfs.taille["etats_explores"]


def test_marseille_ferme_remplacee_par_toulon(scenarios):
    inst, plne, _, _ = scenarios["marseille_ferme"]
    assert plne.remplacees == {"FRMRS": "FRTLN@FRMRS"} and not plne.sautees
    assert plne.penalites == pytest.approx(20 * PAX)
    assert [inst.port[n] for n in plne.sequence[1:-1]] == ["ITPMO", "ITNAP", "ITLIV", "FRTLN", "ESBCN"]


def test_palerme_ferme_remplacee_par_cagliari(scenarios):
    inst, plne, _, _ = scenarios["palerme_ferme"]
    assert plne.remplacees == {"ITPMO": "ITCAG@ITPMO"} and not plne.sautees


def test_marseille_et_toulon_fermes_escale_supprimee(scenarios):
    inst, plne, _, _ = scenarios["marseille_et_toulon_fermes"]
    assert plne.sautees == ["FRMRS"] and not plne.remplacees
    assert plne.penalites == pytest.approx(50 * PAX)


@pytest.mark.parametrize("nom", ["marseille_ferme", "palerme_ferme", "marseille_et_toulon_fermes"])
def test_solution_admissible(nom, scenarios):
    inst, plne, _, audit = scenarios[nom]
    visites = plne.sequence[1:-1]
    assert not {inst.port[n] for n in visites} & inst.fermes                 # aucun port fermé visité
    assert len({inst.creneau[n] for n in visites}) == len(visites)          # une escale par créneau
    assert len({inst.port[n] for n in visites}) == len(visites)             # un port une seule fois
    for n in visites:                                                       # fenêtres respectées
        assert inst.e[n] - 1e-6 <= plne.arrivees[n] <= inst.l[n] + 1e-6
    assert plne.arrivees["RET"] <= inst.t_ret + 1e-6
    assert plne.objectif == pytest.approx(plne.cout_carburant + plne.penalites)
    assert audit.statut == "Optimal"                                        # séquence acceptée par Q-C


def test_tableau_pour_l_audit_au_format_q4(cfg, scenarios):
    inst, plne, _, _ = scenarios["marseille_ferme"]
    audit, q4, horaire = cs.vers_audit(inst, plne, cfg)
    assert list(q4.columns) == ["seq", "from_id", "to_id", "d", "e", "lmax", "stay", "hs"]
    assert list(q4.to_id) == ["ITPMO", "ITNAP", "ITLIV", "FRTLN", "ESBCN", "TNLGN"]
    assert list(horaire.columns) == ["seq", "port_id", "arrivee_utc", "depart_utc"]
    toulon = q4[q4.to_id == "FRTLN"].iloc[0]
    assert toulon.lmax - toulon.e == pytest.approx(2 * cfg.v("selection.delta_substitut_h"))
    assert audit.totaux["cout_audite_usd"] > 0


def test_tous_les_ports_fermes_cas_calcule_a_la_main(cfg):
    """Tout est fermé : le navire reste à La Goulette ; coût = 5 escales supprimées = 5 x 50 x 5 714 USD."""
    tous = [p[0] for p in cs.PORTS_6_6_3 if p[0] != "TNLGN"]
    inst = cs.construire_instance(cfg, tous)
    plne, dfs = cs.resoudre_plne(inst), cs.enumerer_dfs(inst)
    assert plne.sequence == dfs.sequence == ["DEP", "RET"]
    assert plne.objectif == pytest.approx(5 * 50 * PAX) == pytest.approx(dfs.objectif)


def test_penalite_de_suppression_et_seuil(cfg):
    """Sans pénalité de suppression, on supprime ; le remplacement apparaît dès que p dépasse q + surcoût."""
    c0 = cfg.avec({"selection.penalite_supprimee_usd_par_pax": 0.0})
    inst = cs.construire_instance(c0, ["FRMRS"])
    assert "FRMRS" in cs.resoudre_plne(inst).sautees
    seuil = cs.seuil_penalite(cfg, ["FRMRS"])
    q = cfg.v("selection.penalite_substitution_usd_par_pax")
    assert q < seuil <= q + 10


def test_big_m(cfg):
    inst = cs.construire_instance(cfg, ["FRMRS"])
    # M est le plus petit valide de la section 6.7
    assert inst.M == pytest.approx(inst.t_ret + max(inst.s_min.values()) + max(inst.tau.values()))
    entier = cs.resoudre_plne(inst)
    # un M dix fois plus grand ne change pas l'optimum entier...
    assert cs.resoudre_plne(inst, M=10 * inst.M).objectif == pytest.approx(entier.objectif, rel=1e-6)
    # ... mais affaiblit la relaxation linéaire (borne inférieure moins bonne)
    serre, lache = cs.resoudre_plne(inst, relaxation=True), cs.resoudre_plne(inst, relaxation=True, M=1e5)
    assert lache.objectif <= serre.objectif + 1e-6 <= entier.objectif + 1e-6
    assert lache.objectif < serre.objectif - 1.0


def test_filtre_q1_et_repli(cfg, tmp_path):
    """Sans data/ports.csv : repli (H). Avec : Q1 décide, et un port incompatible est écarté."""
    q1 = cs.statuts_q1(cfg, tmp_path)
    assert set(q1.source) == {"repli (H) de config.yaml"} and len(q1) == 8
    (tmp_path / "data").mkdir()
    for f in ("horaire_publie_utc.csv", "legs_searoute.csv"):
        shutil.copy(RACINE / "data" / f, tmp_path / "data" / f)
    pd.DataFrame([
        {"id": "FRTLN", "name": "Toulon", "role": "substitut", "max_draft_m": 12.0, "max_loa_m": 250.0},   # trop court
        {"id": "ITGOA", "name": "Gênes", "role": "substitut", "max_draft_m": 12.0, "max_loa_m": 340.0},
        {"id": "ITCAG", "name": "Cagliari", "role": "substitut", "max_draft_m": None, "max_loa_m": None},  # inconnu
    ]).to_csv(tmp_path / "data" / "ports.csv", index=False)
    q1 = cs.statuts_q1(cfg, tmp_path).set_index("id")
    assert q1.loc["FRTLN", "statut_q1"] == "incompatible"
    assert q1.loc["ITGOA", "statut_q1"] == "compatible" and "ports.csv" in q1.loc["ITGOA", "source"]
    assert q1.loc["ITCAG", "source"] == "repli (H) de config.yaml"
    inst = cs.construire_instance(cfg, ["FRMRS"], racine=tmp_path, s_min_h=7.19)
    assert "FRTLN@FRMRS" not in inst.noeuds and "ITGOA@FRMRS" in inst.noeuds
    res = cs.resoudre_plne(inst)
    assert "FRTLN" not in [inst.port[n] for n in res.sequence]
    assert res.objectif == pytest.approx(cs.enumerer_dfs(inst).objectif, rel=1e-6)
