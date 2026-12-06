"""Tests de l'étape E5 : rejeux réels, sensibilité à Hs_max, décisions réelles, déclencheurs de Q5.

La météo « réelle » de Harry est fabriquée sur la vraie grille (386 noeuds), au format de
fetch_grid : période harry_2026 (14 au 25 janvier 2026), mer calme (0,5 m) partout, plus une
tempête synthétique. Aucun accès réseau, pas de Neo4j (le Q5 sur un moteur Cypher est testé
dans tests/test_kg.py).

Repères de calcul (indices de la série, qui commence le 14 janvier 2026 à 00:00 UTC) :
    appareillage rejoué : jeudi 15 janvier 17:00 UTC = indice 41 (mêmes indices que test_attente.py)
    départ publié de Barcelone : 41 + 119 = indice 160 (mardi 20 janvier, 16:00 UTC)
Tempête de 10 h sur toute la grille à partir de l'indice 160 : attente de 11 h en mode
« passage » ; Phase I à 22,7 noeuds = 0 ; au plafond de 16 noeuds, arrivée au plus tôt 3,78 h
après l'heure publiée (00.16, recalcul du 18 novembre 2026).

Lien avec le cours : Dijkstra et chemin minimax (partie 2) ; PLNE, Phase I, Farkas (partie 1).

Lancement : python -m pytest tests/test_reagir.py -q
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import numpy as np
import pandas as pd
import pytest

from src.config import CARBURANT_PROVISOIRE, charger_config
from src.models import reagir as rg
from src.models import routing as ro
from src.weather import real_field as rf

HEURES = pd.date_range("2026-01-14", "2026-01-25 23:00", freq="h")
I_BCN = 160


@pytest.fixture(scope="module")
def cfg():
    return charger_config().avec(CARBURANT_PROVISOIRE)      # repères calculés à la main (H)


@pytest.fixture(scope="module")
def G():
    return ro.charger_grille()


@pytest.fixture()
def racine(tmp_path, monkeypatch):
    monkeypatch.setattr(rf, "DOSSIER_RACINE", tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "troncons_horaire_utc.csv").write_bytes(
        (RACINE / "data" / "troncons_horaire_utc.csv").read_bytes())
    return tmp_path


def calme(G, cfg) -> pd.DataFrame:
    c = ro.champ_provisoire(G, cfg, "calme")
    return pd.DataFrame({n: np.full(len(HEURES), v) for n, v in c.items()}, index=HEURES)


def ecrire(dossier: Path, hs: pd.DataFrame):
    (dossier / "data" / "weather" / "grille").mkdir(parents=True, exist_ok=True)
    t = hs.rename_axis(index="time_utc", columns="noeud").stack().rename("hs_m").reset_index()
    t["dir_deg"], t["tp_s"] = 270.0, 6.0
    t[["noeud", "time_utc", "hs_m", "dir_deg", "tp_s"]].to_parquet(
        dossier / "data" / "weather" / "grille" / "harry_2026.parquet", index=False)


def tempete_malte(G, cfg) -> pd.DataFrame:
    """4,5 m au sud de la Sicile et autour de Malte (lat < 37,6 ; lon > 11,9), du 19/01 12:00 au 21/01 06:00 UTC."""
    hs = calme(G, cfg)
    zone = [n for n, a in G.nodes(data=True) if a["type"] == "mer" and a["lat"] < 37.6 and a["lon"] > 11.9]
    hs.loc["2026-01-19 12:00":"2026-01-21 06:00", zone] = 4.5
    return hs


def test_seuil_bascule_est_le_chemin_minimax(cfg, G):
    """Route sûre si et seulement si Hs_max >= seuil de bascule (contrôle par Dijkstra de routing)."""
    champ = ro.champ_provisoire(G, cfg, "tempete_sicile")
    s = rg.seuil_bascule(G, champ, cfg, "TNLGN", "ITPMO")
    directe = ro.route_directe(G, champ, cfg, "TNLGN", "ITPMO")
    assert 1.5 <= s <= directe.hs_pire_m
    ok = ro.route(G, champ, cfg.avec({"navire_meteo.hs_max_m": s}), "TNLGN", "ITPMO")
    non = ro.route(G, champ, cfg.avec({"navire_meteo.hs_max_m": s - 0.01}), "TNLGN", "ITPMO")
    assert ok.statut == "ok" and ok.hs_pire_m == pytest.approx(s) and non.statut == "aucune_route"
    assert rg.seuil_bascule(G, ro.champ_provisoire(G, cfg, "calme"), cfg, "TNLGN", "ITPMO") == pytest.approx(0.5)


def test_decisions_reelles_tempete_de_malte(cfg, G, racine):
    """4,5 m autour de Malte : La Valette -> La Goulette fermé sous 4,5 m seulement ; Naples -> Palerme ouvert."""
    ecrire(racine, tempete_malte(G, cfg))
    t = rg.comparer_reel(G, cfg, "harry", [5.0, 4.0, 3.5]).set_index(["cas", "hs_max_m"])
    sm = t.loc["SM_LA_VALETTE_LA_GOULETTE"]
    assert sm.seuil_bascule_m.iloc[0] == pytest.approx(4.5)
    assert list(sm.verdict_outil) == ["ouvert", "fermé", "fermé"] and list(sm.accord) == [False, True, True]
    # attente : la tempête finit le 21/01 à 06:00 ; le navire part de Malte (cellules d'accès à moins de 40 milles),
    # marge de ± 3 h : départ vers 08:00-09:00 le 21/01, soit 39 à 40 h après le 19/01 17:00 UTC
    assert 37 <= sm.loc[4.0, "attente_outil_h"] <= 41
    assert sm.loc[4.0, "attente_reelle_min_h"] == 34.0
    pal = t.loc["WE_NAPLES_PALERME"]
    assert list(pal.verdict_outil) == ["ouvert"] * 3 and pal.accord.all()
    ph = rg.phrase_comparaison(t.reset_index())
    assert any("sous 4,50 m : d'accord avec Hs_max = 4,0, 3,5 m" in p for p in ph)
    assert any("en désaccord à tous les seuils testés" in p for p in ph)     # rien n'est embelli


def test_retour_impossible_attente_et_phase1(cfg, G, racine):
    """Tempête de 10 h sur toute la grille au départ de Barcelone : mêmes chiffres que 00.16 (contrôles)."""
    hs = calme(G, cfg)
    hs.iloc[I_BCN:I_BCN + 10, :] = 7.0
    ecrire(racine, hs)
    r = rg.rejouer_seuil(G, cfg, "harry", 5.0, rg.distances_grille(G), avec_m5=False)
    assert r["F"] == [] and not r["retour_possible"]
    assert r["attente"].statut == "attente" and r["attente"].attente_h == 11
    assert r["retard_min_vmax_h"] == 0.0 and r["phase1_vmax_h"] == pytest.approx(0.0, abs=1e-6)
    assert r["retard_min_plafond_h"] == pytest.approx(3.78, abs=0.01) and r["farkas_plafond"] is True
    assert r["qb_decision"] == "boucle publiée" and r["qb_cout_usd"] == pytest.approx(r["qb_dfs_usd"])
    s = rg.ligne_synthese(r)
    assert s["retour_heure_publiee"] == "impossible" and s["attente_h"] == 11
    d = rg.declencheurs(None, cfg, r)
    assert [x["id"] for x in d] == ["TNLGN"] and "attente de 11 h à Barcelone" in d[0]["motif"]


def test_seuil_plus_bas_ferme_plus_de_ports(cfg, G, racine):
    """4,2 m autour de Barcelone pendant son escale : ouvert à 5,0 et 4,5 m, Barcelone dans F à 4,0 m."""
    hs = calme(G, cfg)
    bcn = [n for n in G.neighbors("ESBCN") if n in hs.columns]
    hs.loc["2026-01-19 12:00":"2026-01-20 12:00", bcn] = 4.2
    ecrire(racine, hs)
    f = {x: rg.rejouer_seuil(G, cfg, "harry", x, None, avec_m5=False)["F"] for x in (5.0, 4.5, 4.0)}
    assert f[5.0] == [] and f[4.5] == [] and "ESBCN" in f[4.0]
    r = rg.rejouer_seuil(G, cfg, "harry", 4.0, None, avec_m5=False)
    assert "Barcelone" in r["qb_decision"]
    assert any(x["id"] == "ESBCN" for x in rg.declencheurs(None, cfg, r))


def test_barcelone_fermee_et_retour_impossible_depuis_marseille(cfg, G, racine):
    """Cas de Harry à 4,0 m (machine de Sarra, 19/11/2026) : Barcelone fermée, le retour part de Marseille.

    4,2 m autour de Barcelone pendant son escale, puis 7,0 m sur toute la grille 10 h à partir du
    départ publié de Marseille (lundi 19 janvier 17:00 UTC = 96 h après l'appareillage, indice 137) :
    le retour Marseille -> La Goulette est impossible à l'heure publiée. Ce tronçon n'est pas dans
    l'horaire publié : pas de Phase I, une note le dit, et le programme continue (D-E5-08).
    """
    hs = calme(G, cfg)
    bcn = [n for n in G.neighbors("ESBCN") if n in hs.columns]
    hs.loc["2026-01-19 12:00":"2026-01-20 12:00", bcn] = 4.2
    hs.iloc[137:147, :] = 7.0
    ecrire(racine, hs)
    r = rg.rejouer_seuil(G, cfg, "harry", 4.0, None, avec_m5=False)
    assert "ESBCN" in r["F"] and not r["retour_possible"]
    assert r["attente"].origine == "FRMRS" and r["attente"].statut == "attente"
    assert "Phase I du retour non calculée" in r["phase1_retour_note"] and "retard_min_vmax_h" not in r
    s = rg.ligne_synthese(r)
    assert s["retour_depuis"] == "FRMRS" and s["note"]


def test_sensibilite_lecture_tempete_de_10_h(cfg, G, racine, capsys):
    """Tempête de 10 h au départ de Barcelone : 10 h en mode « depart », 11 h en mode « passage » ± 3 h
    (mêmes repères que test_attente.py, E5d) ; le mode « pire » attend au moins autant."""
    hs = calme(G, cfg)
    hs.iloc[I_BCN:I_BCN + 10, :] = 7.0
    ecrire(racine, hs)
    t = rg.sensibilite_lecture(G, cfg, "harry")
    r = t[t.passage == "retour"].set_index(["mode", "marge_h"])
    assert r.loc[("depart", 0.0), "attente_h"] == 10 and r.loc[("passage", 3.0), "attente_h"] == 11
    assert r.loc[("passage", 1.0), "attente_h"] <= 11 <= r.loc[("passage", 6.0), "attente_h"]
    assert r.loc[("pire", 3.0), "attente_h"] >= 11
    assert t.retenu.sum() == 2                     # retour et Silver Muse : une lecture retenue chacun
    assert rg.main(["--rejeu", "harry", "--sensibilite-lecture"], racine=racine) == 0
    assert "depart : 10 h" in capsys.readouterr().out
    assert (racine / "resultats" / "e5" / "sensibilite_lecture.csv").exists()


def test_programme_principal_sans_graphe(cfg, G, racine, capsys):
    ecrire(racine, tempete_malte(G, cfg))
    assert rg.main(["--rejeu", "harry", "--sans-graphe", "--sans-m5"], racine=racine) == 0
    out = capsys.readouterr().out
    assert "Seuil de bascule par tronçon" in out and "Décisions réelles" in out
    s = pd.read_csv(racine / "resultats" / "e5" / "sensibilite_hs_max.csv")
    assert list(s.hs_max_m) == [5.0, 4.0, 3.5] and set(s.rejeu) == {"harry"}
    c = pd.read_csv(racine / "resultats" / "e5" / "comparaison_reelle_harry.csv")
    assert len(c) == 4 * 3
    assert (racine / "resultats" / "e5" / "resume_e5.md").read_text(encoding="utf-8").startswith("# Étape E5")


def test_meteo_absente_message_et_suite(cfg, racine, capsys):
    """Semaine non téléchargée : message avec la commande, le programme continue (rien d'inventé)."""
    assert rg.main(["--rejeu", "2005-01-13", "--sans-graphe", "--sans-m5"], racine=racine) == 0
    assert "python -m src.data.fetch_grid --semaine 2005-01-13" in capsys.readouterr().out
