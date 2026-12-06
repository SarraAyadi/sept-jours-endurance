"""Tests du graphe des décisions dans le tableau de bord (D-E6-26, page « Red flag »).

* L'export de Neo4j Browser du 27/11/2026 est relu sans perte : 11 scénarios, 21 cibles,
  71 flèches (11 EVALUATES, 60 TRIGGERED_BY), et les indicateurs écrits par Q5.
* « What the decision graph says » est calculé sur le graphe : biparti, degré entrant de
  La Goulette = 8, attentes 12 -> 23 -> 71 h en 2005, ports fermés seulement par Harry à 4,0 et
  3,5 m, zone en alerte sans coupure (Harry à 5,0 m), audits de E4 de degré sortant 1.
* Les motifs écrits en français par src/models/reagir.py sont traduits.
* Les deux vues se dessinent et contiennent tous les nœuds et toutes les flèches.
* Sur FalkorDB (banc d'essai Cypher, s'il est installé) : Q5 écrit, GRAPHE_DECISIONS relit la
  même chose, au même format que l'export.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from test_kg import cfg, falkor_sur  # noqa: F401  (fixtures du banc d'essai FalkorDB)

RACINE = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def d():
    from app import graphe_decisions as gd
    return gd.depuis_export()


def test_export_relu_sans_perte(d):
    assert len(d) == 71 and d.scenario.nunique() == 11 and d.cible.nunique() == 21
    assert (d.rel == "EVALUATES").sum() == 11 and (d.rel == "TRIGGERED_BY").sum() == 60
    assert d.drop_duplicates("cible").type.value_counts().to_dict() == {"WeatherZone": 15, "Port": 5, "Route": 1}
    from app import graphe_decisions as gd
    K = gd.kpis(d)
    assert list(K.id[:3]) == ["E4_audit_110h_fixees", "E4_audit_escales_raccourcies", "E5_harry_hs5.0"]
    assert K.loc["E5_2005-01-13_hs3.5", "attente_h"] == 71.0
    assert K.loc["E4_audit_escales_raccourcies", "carburant_mer_t"] == 578.87
    assert K.loc["E5_harry_hs4.0", "F"] == "ESBCN ESPMI ESTAR ESVLC"
    assert K.loc["E5_harry_hs5.0", "note"] == ""                       # propriété vide gardée


def test_constats_calcules(d):
    from app import graphe_decisions as gd
    texte = " ".join(" ".join(p) for p in gd.constats(d))
    assert "11 scenarios on one side, 21 causes" in texte and "32 nodes and 71 arrows" in texte
    assert "in-degree of 8: in 8 of the 9 replayed situations" in texte
    assert "The only exception: Storm Harry, wave limit 5.0 m" in texte
    assert "wait 12 h → 23 h → 71 h" in texte and "wait 0 h → 18 h → 24 h" in texte
    assert "Closed ports come only from Storm Harry at limits 4.0 and 3.5 m" in texte
    assert "An area on alert does not cut the route" in texte and "up to 7.64 m" in texte
    assert "out-degree 1" in texte and "9.00% saved" in texte


def test_tableaux_et_raisons(d):
    from app import graphe_decisions as gd
    t = gd.tableau(d).set_index("scenario (Neo4j id)")
    assert len(t) == 11
    assert t.loc["E5_harry_hs4.0", "way home"] == "wait 18 h in Marseille"
    assert t.loc["E5_harry_hs4.0", "out-degree"] == 11
    assert t.loc["E5_harry_hs5.0", "way home"] == "on time"
    det = gd.detail(d, "E5_harry_hs4.0")
    assert list(det.to[:1]) == ["La Goulette"] and (det.label == "Port").sum() == 5
    assert "Q3: highest wave in the area 7.64 m ≥ limit 4.0 m" in set(det.reason)
    assert gd.raison("Q-D : aucune route sûre au créneau (Hs_max 3,5 m) ; port fermé pour Q-B")[0].startswith(
        "Q-D: no safe route at its time slot (limit 3.5 m)")
    assert gd.raison("Q-D : retour impossible à l'heure publiée ; attente de 71 h à Barcelone")[0].endswith(
        "wait 71 h in Barcelona")


@pytest.mark.parametrize("disposition", ["By week", "Graph view"])
def test_deux_vues(d, disposition, monkeypatch):
    from app import animations
    from app import graphe_decisions as gd
    pris = []
    monkeypatch.setattr(animations, "_html", lambda code: pris.append(code))
    gd.vue(d, choisi="E5_harry_hs4.0", disposition=disposition)
    svg = json.loads(re.search(r"const M=(\{.*?\});for", pris[0], re.DOTALL).group(1))[".c"]
    assert svg.count('class="e"') == 71
    ids = set(re.findall(r'class="n" data-id="([^"]+)"', svg))
    assert ids == set(d.scenario) | set(d.cible)
    assert "Scenario (11)" in pris[0] and "TRIGGERED_BY (60)" in pris[0]


def test_code_montre():
    from app import graphe_decisions as gd
    assert gd.code_cypher("GRAPHE_DECISIONS").startswith("MATCH (sc:Scenario)-[r:TRIGGERED_BY|EVALUATES]->(n)")
    assert "MERGE (sc)-[t:TRIGGERED_BY]->(n)" in gd.code_cypher("Q5_ECRIRE_SCENARIO")
    assert gd.code_declencheurs().startswith("def declencheurs(")


def test_graphe_decisions_neo4j(falkor_sur, cfg):  # noqa: F811
    """Q5 écrit deux scénarios ; GRAPHE_DECISIONS les relit au format de l'export."""
    from app import graphe_decisions as gd
    from src.kg import chargeur
    from src.kg import requetes as rq
    kg = falkor_sur(RACINE)
    chargeur.charger(kg, cfg, RACINE, avec_meteo=False, journal=lambda *a: None)
    rq.q5_ecrire(kg, cfg, "E4_test", {"etape": "E4", "question": "Q-C", "variante": "110 h de mer fixées",
                                       "carburant_mer_t": 600.0, "gain_pct": 1.0, "gain_usd": 7000.0}, [])
    n = rq.q5_ecrire(kg, cfg, "E5_test_hs4.0", {"etape": "E5", "question": "Q-B, Q-D", "rejeu": "test",
                                                 "hs_max_m": 4.0, "F": "ESBCN", "retour_heure_publiee": "impossible",
                                                 "attente_h": 18.0, "retour_depuis": "FRMRS",
                                                 "qb_decision": "Barcelone supprimée"},
                     [{"id": "WZ_LION", "motif": "Q3 : Hs de la zone 5,50 m ≥ Hs_max 4,0 m (tronçons T4, T5)"},
                      {"id": "ESBCN", "motif": "Q-D : aucune route sûre au créneau (Hs_max 4,0 m) ; port fermé pour Q-B"},
                      {"id": "TNLGN", "motif": "Q-D : retour impossible à l'heure publiée ; attente de 18 h à Marseille"}])
    assert n == 3
    vivant = rq.graphe_decisions(kg)
    assert list(vivant.columns) == gd.COLONNES and len(vivant) == 5
    assert set(zip(vivant.scenario, vivant.rel, vivant.cible)) == {
        ("E4_test", "EVALUATES", "BOUCLE_LGN_2026"), ("E5_test_hs4.0", "EVALUATES", "BOUCLE_LGN_2026"),
        ("E5_test_hs4.0", "TRIGGERED_BY", "WZ_LION"), ("E5_test_hs4.0", "TRIGGERED_BY", "ESBCN"),
        ("E5_test_hs4.0", "TRIGGERED_BY", "TNLGN")}
    vivant["motif"] = vivant.motif.fillna("").astype(str)
    vivant["kpis"] = [dict(k) for k in vivant.kpis]
    texte = " ".join(" ".join(p) for p in gd.constats(vivant))
    assert "in-degree of 1: in 1 of the 1 replayed situations" in texte
    assert gd.tableau(vivant).set_index("scenario (Neo4j id)").loc["E5_test_hs4.0", "way home"] == \
        "wait 18 h in Marseille"
