"""Tests de src/models/routing.py (Q-D : grille maritime, Dijkstra, arêtes interdites).

Lancement : python -m pytest tests/test_routing.py -q
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import networkx as nx
import pandas as pd
import pytest

from src.config import CARBURANT_PROVISOIRE, charger_config
from src.models import routing as ro


@pytest.fixture(scope="module")
def cfg():
    return charger_config().avec(CARBURANT_PROVISOIRE)      # repères calculés à la main (H)


@pytest.fixture(scope="module")
def G():
    return ro.charger_grille()


def test_grille(G, cfg):
    ports = [n for n, a in G.nodes(data=True) if a["type"] == "port"]
    assert len(ports) == 14 and nx.is_connected(G)
    pas = cfg.v("routage.pas_grille_deg")
    for n, a in G.nodes(data=True):
        if a["type"] == "mer":                                  # noeuds de mer = cellules ERA5-Ocean
            assert (a["lat"] / pas).is_integer() and (a["lon"] / pas).is_integer()
    assert all(a["distance_nm"] > 0 for _, _, a in G.edges(data=True))
    for u, v, a in G.edges(data=True):                          # les cellules touchées existent
        assert all(c in G for c in a["cellules"])


def test_mer_calme_proche_de_searoute(G, cfg):
    calme = ro.champ_provisoire(G, cfg, "calme")
    for r in pd.read_csv(RACINE / "data" / "legs_searoute.csv").itertuples():
        d = ro.route(G, calme, cfg, r.from_id, r.to_id).distance_nm
        # 18/11/2026 : plus aucun port comme point de passage. T4 Livourne -> Marseille ne passe plus
        # par le noeud de Toulon (276,1 -> 284,4 milles, +10,7 %) : Marseille n'est relié à la grille
        # de 0,5° que par l'ouest (limite déjà notée en 00.13). Tolérance 1,11 pour T4 seulement.
        haut = 1.11 if r.troncon == "T4" else 1.10
        assert 0.93 <= d / r.distance_searoute_nm <= haut, r.troncon


def test_aucun_port_de_passage(G, cfg):
    """Correction du 18/11/2026 : une route ne traverse jamais un autre port (ni en mer calme ni en tempête)."""
    calme = ro.champ_provisoire(G, cfg, "calme")
    ports = {n for n, a in G.nodes(data=True) if a["type"] == "port"}
    for r in pd.read_csv(RACINE / "data" / "legs_searoute.csv").itertuples():
        for chemin in (ro.route(G, calme, cfg, r.from_id, r.to_id).chemin,
                       ro.route_directe(G, calme, cfg, r.from_id, r.to_id).chemin):
            assert not (set(chemin[1:-1]) & ports), r.troncon
    # Livourne -> Marseille : plus par Toulon (avant : 276,1 milles en passant par le noeud FRTLN)
    assert "FRTLN" not in ro.route(G, calme, cfg, "ITLIV", "FRMRS").chemin


def test_petit_graphe_calcule_a_la_main(cfg):
    """A - B - C en ligne (2 x 30 milles) ; détour A - D - C (2 x 40 milles). Tempête sur B."""
    g = nx.Graph()
    for n in "ABCD":
        g.add_node(n, lat=0.0, lon=0.0, type="mer")
    for a, b, d in (("A", "B", 30.0), ("B", "C", 30.0), ("A", "D", 40.0), ("D", "C", 40.0)):
        g.add_edge(a, b, distance_nm=d, type="mer", cellules=(a, b))
    calme = {n: 0.0 for n in "ABCD"}
    r = ro.route(g, calme, cfg, "A", "C")
    assert r.chemin == ["A", "B", "C"] and r.distance_nm == 60
    # carburant à 18 noeuds par mer plate : (2 + k 18^3) x 60 / 18, avec k = 5,5 / 21^3
    k = (7.5 - 2.0) / 21.0 ** 3
    assert r.carburant_t == pytest.approx((2.0 + k * 18 ** 3) * 60 / 18)
    tempete = {**calme, "B": 6.0}                               # 6 m > Hs_max = 5 m : arêtes de B interdites
    r = ro.route(g, tempete, cfg, "A", "C")
    assert r.chemin == ["A", "D", "C"] and r.distance_nm == 80 and r.hs_pire_m == 0
    assert ro.route_directe(g, tempete, cfg, "A", "C").statut == "dangereuse"
    # moyenne des extrémités sous le seuil (3 m), mais une cellule au-dessus : interdite quand même
    assert ro.route(g, {**calme, "B": 6.0, "D": 6.0}, cfg, "A", "C").statut == "aucune_route"
    # inconfort : B à 3,75 m = moitié de l'intervalle [2,5 ; 5] ; moyenne d'arête 1,875 m < seuil
    r = ro.route(g, {**calme, "B": 3.75}, cfg, "A", "C")
    assert r.chemin == ["A", "B", "C"] and r.heures_inconfort == 0


def test_dijkstra_et_bellman_ford_concordent(G, cfg):
    H = ro.valuer(G, ro.champ_provisoire(G, cfg, "mistral_lion"), cfg)
    assert min(a["longueur"] for _, _, a in H.edges(data=True)) >= 0        # condition de Dijkstra
    for dep, arr in (("FRMRS", "ESBCN"), ("TNLGN", "ITGOA")):
        dij = nx.dijkstra_path_length(H, dep, arr, weight="longueur")
        assert dij == pytest.approx(nx.bellman_ford_path_length(H, dep, arr, weight="longueur"))
        assert ro.route(G, ro.champ_provisoire(G, cfg, "mistral_lion"), cfg, dep, arr).longueur == pytest.approx(dij)


def test_poids_negatif_refuse(G, cfg):
    with pytest.raises(ValueError):
        ro.valuer(G, ro.champ_provisoire(G, cfg, "calme"), cfg, {"carburant": -1.0, "duree": 0, "confort": 0})


@pytest.mark.parametrize("champ, dep, arr", [("mistral_lion", "FRMRS", "ESBCN"), ("tempete_sicile", "TNLGN", "ITPMO")])
def test_contournement(G, cfg, champ, dep, arr):
    hs = ro.champ_provisoire(G, cfg, champ)
    hs_max = cfg.v("navire_meteo.hs_max_m")
    directe, sure = ro.route_directe(G, hs, cfg, dep, arr), ro.route(G, hs, cfg, dep, arr)
    assert directe.statut == "dangereuse" and sure.statut == "ok"
    assert sure.hs_pire_m <= hs_max < directe.hs_pire_m
    assert sure.distance_nm > directe.distance_nm
    assert all(hs[n] <= hs_max for n in sure.chemin if n in hs)             # aucune cellule interdite sur la route
    assert sure.chemin[0] == dep and sure.chemin[-1] == arr
    for a, b in zip(sure.chemin, sure.chemin[1:]):                          # la route suit des arêtes de la grille
        assert G.has_edge(a, b)


def test_port_inaccessible(G, cfg):
    hs = ro.champ_provisoire(G, cfg, "mistral_fort")
    assert ro.route(G, hs, cfg, "ITLIV", "FRMRS").statut == "aucune_route"
    assert ro.ports_inaccessibles(G, hs, cfg) == ["FRMRS", "FRTLN"]         # = scénario de Q-B
    assert ro.ports_inaccessibles(G, ro.champ_provisoire(G, cfg, "calme"), cfg) == []
    assert "Q-B" in ro.phrase_drapeau_rouge(ro.route_directe(G, hs, cfg, "ITLIV", "FRMRS"),
                                            ro.route(G, hs, cfg, "ITLIV", "FRMRS"), "ITLIV", "FRMRS")


def test_jeux_de_poids(G, cfg):
    hs = ro.champ_provisoire(G, cfg, "tempete_sicile")
    jeux = cfg.v("routage.jeux_de_poids")
    eco, confort = (ro.route(G, hs, cfg, "TNLGN", "ITPMO", jeux[j]) for j in ("economique", "confort"))
    assert confort.heures_inconfort <= eco.heures_inconfort                 # le confort s'achète en distance
    assert confort.distance_nm >= eco.distance_nm
    assert eco.carburant_t <= confort.carburant_t


def test_matrice_des_distances(G):
    D = ro.distances_ports(G, ["TNLGN", "ITPMO", "ITNAP", "MTMLA"])
    assert (D.values.diagonal() == 0).all() and (D.values == D.values.T).all()
    assert D.loc["TNLGN", "ITNAP"] <= D.loc["TNLGN", "ITPMO"] + D.loc["ITPMO", "ITNAP"] + 1e-6   # inégalité triangulaire
    assert D.loc["ITPMO", "MTMLA"] > 200                    # il faut contourner la Sicile (orthodromie : 144 milles)


def test_carte_texte(G, cfg):
    hs = ro.champ_provisoire(G, cfg, "mistral_lion")
    carte = ro.carte_texte(G, hs, cfg, ro.route(G, hs, cfg, "FRMRS", "ESBCN").chemin)
    assert "X" in carte and "o" in carte and len(carte.splitlines()) == 21
