"""Tests de l'aperçu du graphe Neo4j dans le tableau de bord (D-E6-25).

* Le sous-graphe du navire, reconstruit sans Neo4j à partir des fichiers de chargement, a les
  relations attendues (6 tronçons, 9 CROSSES vers les zones, 6 ports compatibles...).
* « What we noticed » est calculé sur le graphe : cycle de 6 ports, 1 594,1 milles, 48 h à quai.
* Sur FalkorDB (banc d'essai Cypher, s'il est installé) : la requête APERCU_GRAPHE redonne les
  mêmes arêtes que les fichiers, plus les SUBJECT_TO écrits par le graphe.
* Page 4 « The storm cuts the graph », 9 situations : La Goulette est reliée au navire exactement
  quand la vague du chemin minimax est sous la limite (propriété de l'arbre couvrant minimal), et
  la dernière image correspond à l'heure de départ trouvée par attente_retour.
* La page Garage s'affiche dans les deux vues, filtres de la vue graphe compris.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from test_kg import cfg, falkor_sur  # noqa: F401  (fixtures du banc d'essai FalkorDB)

RACINE = Path(__file__).resolve().parents[1]
RES = RACINE / "resultats"
GRILLE = RACINE / "data" / "weather" / "grille"
besoin_e5 = pytest.mark.skipif(not (RES / "e5" / "sensibilite_hs_max.csv").exists()
                               or not any(GRILLE.glob("*.parquet")), reason="resultats/e5 ou météo de la grille absents")
besoin_tout = pytest.mark.skipif(not all((RES / f).exists() for f in ("e3/climat_total.csv", "e4/cote_a_cote.csv",
                                                                      "e5/sensibilite_hs_max.csv")),
                                 reason="sorties de E3 à E5 absentes")


def test_apercu_hors_ligne():
    from app import graphe_kg as gk
    d = gk._depuis_fichiers()
    n = d.groupby(["a_type", "rel", "b_type"]).size().to_dict()
    assert n[("Ship", "ASSIGNED_TO", "Route")] == 1
    assert n[("Route", "HAS_LEG", "Leg")] == 6
    assert n[("Leg", "DEPARTS_FROM", "Port")] == n[("Leg", "ARRIVES_AT", "Port")] == 6
    assert n[("Leg", "CROSSES", "WeatherZone")] == 9
    assert n[("Leg", "CROSSES", "Regulation")] == 10
    assert n[("Ship", "COMPATIBLE_WITH", "Port")] == 6
    assert not ((d.rel == "SUBJECT_TO").any())                     # écrit par le graphe : absent hors ligne
    assert set(gk.noeuds(d).type) == set(gk.TYPES)


def test_constats_calcules():
    from app import graphe_kg as gk
    texte = " ".join(" ".join(p) for p in gk.constats(gk._depuis_fichiers()))
    assert "cycle of 6 ports" in texte
    assert "1,594.1 nautical miles" in texte and "48 h in port" in texte
    assert "Gulf of Lion is crossed by T4 and T5" in texte
    assert "4 legs cross the protected sea area" in texte
    assert "Only 6 of the 14 ports" in texte


def test_apercu_neo4j_egal_fichiers(falkor_sur, cfg):  # noqa: F811
    """La requête APERCU_GRAPHE (banc FalkorDB) redonne les arêtes des fichiers, SUBJECT_TO en plus."""
    from app import graphe_kg as gk
    from src.kg import chargeur
    from src.kg import requetes as rq
    kg = falkor_sur(RACINE)
    chargeur.charger(kg, cfg, RACINE, avec_meteo=False, journal=lambda *a: None)
    vivant = rq.apercu(kg, cfg)[gk.LIGNES]
    cle = lambda d: set(zip(d.a_id, d.rel, d.b_id))
    fichiers = gk._depuis_fichiers()
    assert cle(vivant[vivant.rel != "SUBJECT_TO"]) == cle(fichiers)
    assert (vivant.rel == "SUBJECT_TO").sum() > 0


@besoin_e5
def test_la_tempete_coupe_le_graphe_9_situations():
    from app import calculs
    syn = pd.read_csv(RES / "e5" / "sensibilite_hs_max.csv")
    for r in syn.itertuples():
        C = calculs.coupures(r.rejeu, float(r.hs_max_m))
        for im in C["images"]:                      # relié  <=>  vague minimax <= limite (arbre couvrant minimal)
            assert im["relie"] == (im["bascule_m"] <= r.hs_max_m + 1e-9), (r.rejeu, r.hs_max_m, im["attente_h"])
            assert im["relie"] == bool(im["chemin"])
        R = calculs.reagir(r.rejeu, float(r.hs_max_m))
        att = R["attente"]
        if att is not None and att["statut"] == "attente":
            assert C["cas"] == "attente"
            assert not C["images"][0]["relie"]
            assert C["images"][-1]["attente_h"] == att["attente_h"]
            # relié = Dijkstra trouve une route ; vérifiée = elle passe aussi aux vraies heures de passage
            ess = att["essais"]
            assert [im["relie"] for im in C["images"]] == list(ess.route_sure.astype(bool))
            assert [im["verifiee"] for im in C["images"]] == list(ess.verifiee.astype(bool))
            assert sum(im["verifiee"] for im in C["images"]) == 1 and C["images"][-1]["verifiee"]
        if att is None:
            assert all(im["relie"] for im in C["images"]) or C["cas"] == "ferme"


@besoin_tout
def test_garage_deux_vues():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(RACINE / "app" / "streamlit_app.py"), default_timeout=300)
    at.run()
    at.switch_page("vues/1_Garage.py")
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("What the graph knows" in m.value for m in at.markdown)
    assert any("What we noticed in the graph" in m.value for m in at.markdown)
    at.segmented_control(key="w_vue_graphe").set_value("Graph view").run()
    assert not at.exception, [e.value for e in at.exception]
    at.pills(key="w_types_graphe").set_value(["Ship", "Route", "Leg", "Port"]).run()
    assert not at.exception, [e.value for e in at.exception]
    at.pills(key="w_types_graphe").set_value([]).run()                 # rien de coché : tout est montré
    assert not at.exception, [e.value for e in at.exception]


def test_requete_browser_boucle(falkor_sur, cfg):  # noqa: F811
    """D-E6-30 : la requête du petit cadre « Cypher » du Garage redonne la figure 1 (21 chemins, 19 nœuds)."""
    from app import graphe_kg as gk
    from src.kg import chargeur
    kg = falkor_sur(RACINE)
    chargeur.charger(kg, cfg, RACINE, avec_meteo=False, journal=lambda *a: None)
    r = kg.df(gk.REQUETE_BROWSER.replace("RETURN p", "RETURN count(p) AS chemins, count(DISTINCT x) AS cibles"))
    assert int(r.chemins[0]) == 21 and int(r.cibles[0]) + 1 + 1 + 6 == 19      # + navire, route, 6 tronçons
