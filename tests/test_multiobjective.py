"""Tests de src/models/multiobjective.py (étape E5b : M5, choix entre plans candidats).

Lancement : python -m pytest tests/test_multiobjective.py -q
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import pandas as pd
import pytest

from src.config import CARBURANT_PROVISOIRE, charger_config
from src.models import multiobjective as mo
from src.models import routing as ro


@pytest.fixture(scope="module")
def cfg():
    return charger_config().avec(CARBURANT_PROVISOIRE)      # repères calculés à la main (H)


@pytest.fixture(scope="module")
def G():
    return ro.charger_grille()


@pytest.fixture(scope="module")
def res(cfg, G):
    r = mo.comparer(mo.plans_candidats(cfg, G), cfg)
    r.reference = mo.plan_reference(cfg, G)
    return r


def plan(res, nom):
    return next(p for p in res.plans if p.nom == nom)


# --- Outils de comparaison sur un cas calculé à la main ---

def faux_plans():
    """Trois plans admissibles et un dominé : A (10 ; 0 ; 8), B (20 ; 0 ; 2), C (14 ; 4 ; 6), D (21 ; 1 ; 9)."""
    v = {"A": (10, 0, 8), "B": (20, 0, 2), "C": (14, 4, 6), "D": (21, 1, 9)}
    return [mo.Plan(n, n, "test", admissible=True, carburant_t=c, retard_h=r, confort_h=f, co2_t=3.114 * c)
            for n, (c, r, f) in v.items()] + [mo.Plan("X", "X", "test", motif="sécurité")]


def test_table_des_gains_normalisation_a_la_main(cfg):
    plans = faux_plans()
    assert [p.nom for p in mo.non_domines(plans)] == ["A", "B", "C"]          # D dominé par B, X écarté
    gains = mo.table_des_gains(plans)
    assert list(gains.plan) == ["A", "A", "B"]                                 # égalité sur la durée : A (moins de carburant)
    assert mo.bornes(plans, gains) == {"carburant": (10, 20), "duree": (0, 4), "confort": (2, 8)}
    norm = mo.normaliser(plans, gains)
    assert norm.loc["C"].tolist() == pytest.approx([0.4, 1.0, 4 / 6])
    assert norm.loc["D", "carburant"] == pytest.approx(1.1)                     # un plan dominé peut dépasser 1
    assert "X" not in norm.index
    r = mo.comparer(plans, cfg)
    assert r.recommandes["economique"] == ["A"] and r.recommandes["confort"] == ["B"]
    assert r.scores.loc["A", "economique"] == pytest.approx(0.2) and r.scores.loc["B", "economique"] == pytest.approx(0.6)
    assert sorted(r.recommandes["ponctuel"]) == ["A", "B"]                      # ex aequo signalé (0,2 et 0,2)
    assert r.non_supportes == ["C"]                                            # non dominé, jamais choisi


def test_plan_supporte(cfg):
    norm = pd.DataFrame({"carburant": [0, 1, 0.4], "duree": [0, 0, 0.0], "confort": [1, 0, 0.5]}, index=list("ABC"))
    w = mo.est_supporte(norm, "C")                                             # C sous la droite A-B : supporté
    assert w is not None and abs(sum(w.values()) - 1) < 1e-6
    assert all(sum(w[k] * (norm.loc["C", k] - norm.loc[q, k]) for k in mo.CRITERES) <= 1e-7 for q in "AB")
    norm.loc["C"] = [0.6, 0.0, 0.5]                                            # C au-dessus : non supporté
    assert mo.est_supporte(norm, "C") is None


def test_poids_invalides_refuses():
    norm = pd.DataFrame({"carburant": [0.0], "duree": [0.0], "confort": [0.0]}, index=["A"])
    with pytest.raises(ValueError):
        mo.somme_ponderee(norm, {"faux": {"carburant": 0.5, "duree": 0.2, "confort": 0.2}})
    with pytest.raises(ValueError):
        mo.somme_ponderee(norm, {"faux": {"carburant": 1.2, "duree": -0.2, "confort": 0.0}})


# --- Situation provisoire (H) : tempête dans le canal de Sicile ---

def test_reference_sans_tempete_redonne_e4a(res):
    ref = res.reference
    assert ref.admissible and ref.cout_usd == pytest.approx(473918, abs=1)      # 00.12
    assert ref.retard_h == pytest.approx(0, abs=1e-6) and ref.inconfort_mer_h == 0
    assert ref.escale_perdue_h == pytest.approx(48.0 - 38.38, abs=0.01)         # 48 h publiées, 38,4 h auditées
    assert ref.carburant_t == pytest.approx(415.74 + 2.0 * (38.38 - 7.19), abs=0.1)   # 18/11 : 415,6 -> 415,74   # mer + quai hors Marseille


def test_securite_et_faisabilite_ecartent_avant_la_comparaison(res):
    assert not plan(res, "route_directe").admissible and "sécurité" in plan(res, "route_directe").motif
    c = plan(res, "contournement")
    assert not c.admissible and "horaire impossible" in c.motif and "Palerme au plus tard" in c.motif
    assert c.detail["phase1"] == pytest.approx(1.34, abs=0.01)                  # même blocage ; 18/11 : 1,28 -> 1,34
    assert not plan(res, "contournement_confort").admissible
    assert all(n not in res.normalise.index for n in ("route_directe", "contournement", "contournement_confort"))
    assert all(p.hs_pire_m <= 5.0 for p in res.plans if p.admissible)           # contrainte dure


def test_plans_admissibles_et_criteres(res):
    r, s, c = plan(res, "remplacement"), plan(res, "suppression"), plan(res, "contournement_retard")
    assert r.sequence[1] == "ITCAG" and "ITPMO" not in s.sequence and len(s.sequence) == 6
    assert s.carburant_t < c.carburant_t < r.carburant_t                        # sauter une escale économise
    assert r.confort_h < c.confort_h < s.confort_h                              # Cagliari évite la tempête
    assert r.retard_h == pytest.approx(0, abs=1e-6) and 0 < c.retard_h <= 2.0   # au plus 3 h tolérées - 1 h
    assert s.escale_perdue_h == pytest.approx(r.escale_perdue_h + 7.19, abs=0.01)   # l'escale de Palerme en moins
    assert res.pareto == ["contournement_retard", "remplacement", "suppression"]


def test_recommandations_par_jeu_de_poids(res):
    assert res.recommandes["economique"] == ["suppression"]
    assert res.recommandes["confort"] == ["remplacement"]
    assert sorted(res.recommandes["ponctuel"]) == ["remplacement", "suppression"]    # ex aequo
    assert res.recommandes["equilibre"] == ["suppression"] and res.marges["equilibre"] < 0.02   # fragile
    assert res.non_supportes == ["contournement_retard"]
    assert (res.scores.min() >= 0).all()


def test_emissions_proportionnelles_au_carburant(res):
    lo, hi = res.rapport_co2
    assert 3.114 <= lo <= hi <= 3.206 and hi / lo - 1 < 0.002                   # écart < 0,2 % : le quai seul
    adm = [p for p in res.plans if p.admissible]
    assert sorted(adm, key=lambda p: p.co2_t) == sorted(adm, key=lambda p: p.carburant_t)   # même classement


def test_phrases_briefing(res):
    ph = mo.phrases_briefing(res)
    assert sum(p.startswith("Écarté") for p in ph) == 3
    assert any("ex aequo" in p for p in ph) and any("jamais choisi" in p for p in ph)
    assert any("Émissions" in p for p in ph)
