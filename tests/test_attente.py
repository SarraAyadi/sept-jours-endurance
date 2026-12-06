"""Tests de l'étape E5d : attendre à Barcelone quand le retour est impossible (aucun accès réseau).

La météo « réelle » est fabriquée sur la vraie grille (386 noeuds), au format de fetch_grid :
une semaine de 14 jours (2005-01-12 au 2005-01-25), mer calme (0,5 m) partout, et une
tempête synthétique de 7,0 m (> Hs_max = 5,0 m) sur TOUTE la grille pendant X heures à
partir du départ publié de Barcelone (mardi 18 janvier 2005, 16:00 UTC).

Repères de calcul (heures en indice de la série, qui commence le 12 janvier à 00:00 UTC) :
    appareillage rejoué : jeudi 13 janvier 17:00 UTC = indice 41
    départ publié de Barcelone : 41 + 119 = indice 160 ; arrivée publiée à La Goulette : 41 + 158 = 199
    tempête de X heures : indices 160 à 160 + X - 1

Lien avec le cours : Dijkstra répété (partie 2, plus court chemin) ; Phase I et certificat
de Farkas (partie 1, cours de Gonzales, 3.4 et 3.7).

Lancement : python -m pytest tests/test_attente.py -q
"""
import math
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import numpy as np
import pandas as pd
import pytest

from src.config import CARBURANT_PROVISOIRE, charger_config
from src.models import infeasibility as inf
from src.models import multiobjective as mo
from src.models import routing as ro
from src.weather import real_field as rf

SEMAINE = "2005-01-13"
HEURES_14 = pd.date_range("2005-01-12", "2005-01-25 23:00", freq="h")     # fetch_grid --semaine, 14 jours (E5d)
HEURES_9 = pd.date_range("2005-01-12", "2005-01-20 23:00", freq="h")      # ancienne semaine de 9 jours (E5c)
I_DEP = 160                                                                # départ publié de Barcelone (indice)
T0 = pd.Timestamp("2005-01-13 17:00")


@pytest.fixture(scope="module")
def cfg():
    return charger_config().avec(CARBURANT_PROVISOIRE)      # repères calculés à la main (H)


@pytest.fixture(scope="module")
def G():
    return ro.charger_grille()


@pytest.fixture()
def racine(tmp_path, monkeypatch):
    """Dossier temporaire lu à la place du dépôt pour la météo de la grille."""
    monkeypatch.setattr(rf, "DOSSIER_RACINE", tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "troncons_horaire_utc.csv").write_bytes(
        (RACINE / "data" / "troncons_horaire_utc.csv").read_bytes())
    return tmp_path


def ecrire_meteo(dossier: Path, hs: pd.DataFrame, periode: str = f"semaine_{SEMAINE}"):
    """Écrit un tableau heure x noeud au format long de fetch_grid."""
    (dossier / "data" / "weather" / "grille").mkdir(parents=True, exist_ok=True)
    t = hs.rename_axis(index="time_utc", columns="noeud").stack().rename("hs_m").reset_index()
    t["dir_deg"], t["tp_s"] = 270.0, 6.0
    t[["noeud", "time_utc", "hs_m", "dir_deg", "tp_s"]].to_parquet(
        dossier / "data" / "weather" / "grille" / f"{periode}.parquet", index=False)


def tempete(G, cfg, x_h: int, heures=HEURES_14, debut: int = I_DEP) -> pd.DataFrame:
    """Mer calme partout, 7,0 m sur toute la grille de l'indice `debut` à `debut + x_h - 1`."""
    calme = ro.champ_provisoire(G, cfg, "calme")
    hs = pd.DataFrame({n: np.full(len(heures), v) for n, v in calme.items()}, index=heures)
    hs.iloc[debut:debut + x_h, :] = 7.0
    return hs


def mode(cfg, m: str):
    return cfg.avec({"rejeu.champ_reel": {"mode": m, "marge_h": 3.0}})


# --- 1. tempête synthétique qui passe après X h -> attente X ---

def test_mode_depart_attente_exactement_x(cfg, G, racine):
    """Mode « depart » (Hs à l'heure du départ) : une tempête de 10 h donne 10 h d'attente, calcul à la main."""
    ecrire_meteo(racine, tempete(G, cfg, 10))
    att = rf.attente_retour(G, mode(cfg, "depart"), SEMAINE)
    assert att.statut == "attente" and att.attente_h == 10.0
    assert att.utc(att.depart_h) == pd.Timestamp("2005-01-19 02:00")                    # indice 160 + 10 = 170
    assert list(att.essais.route_sure) == [False] * 10 + [True]
    # après la tempête, la mer est calme : route par mer calme (488,8 -> 489,6 milles le 18/11, WPI), aucun inconfort
    assert att.route.distance_nm == pytest.approx(489.64, abs=0.1) and att.detour_nm == pytest.approx(0.0, abs=1e-6)
    assert att.route.hs_pire_m == 0.5 and att.route.heures_inconfort == 0.0
    assert "ALERTE" in att.message and "attendre à quai à Barcelone 10 h" in att.message


def test_mode_passage_marge_de_prudence_calculee_a_la_main(cfg, G, racine):
    """Mode « passage » (décision du 16 novembre) : 10 h de tempête donnent 11 h d'attente.

    Calcul à la main. La cellule de mer la plus éloignée de Barcelone parmi ses accès est
    W_41.5_3.0, à 38,58 milles (38,44 avant le 18/11), soit 38,58 / 18 = 2,14 h de mer. Sa fenêtre de passage
    commence à floor(160 + w + 2,14 - 3) ; elle doit éviter la tempête (indices 160 à 169) :
    160 + w - 0,86 >= 170, donc w >= 10,86, soit 11 h (pas de 1 h). Toutes les autres
    cellules d'accès sont plus proches de Barcelone, donc encore dans la tempête à w = 10.
    La marge de ± 3 h (H) coûte ici 1 h d'attente de plus que la tempête elle-même.
    """
    ecrire_meteo(racine, tempete(G, cfg, 10))
    att = rf.attente_retour(G, cfg, SEMAINE)
    assert att.statut == "attente" and att.attente_h == 11.0
    assert not att.essais.route_sure.iloc[:-1].any() and att.essais.route_sure.iloc[-1]
    # la formule de passage, appliquée à la cellule de la route la plus proche de Barcelone, redonne 11 h
    d = rf.distances_calmes(G, "ESBCN")
    cellules = {c for a, b in zip(att.route.chemin, att.route.chemin[1:]) for c in G[a][b]["cellules"]}
    d1 = min(d[c] for c in cellules)
    v, marge = cfg.v("planification.v_kn"), cfg.v("rejeu.champ_reel")["marge_h"]
    w_main = next(w for w in range(100) if math.floor(I_DEP + w + d1 / v - marge) >= I_DEP + 10)
    assert d1 == pytest.approx(38.58, abs=0.01) and w_main == 11


# --- 2. pas de fenêtre dans l'horizon -> message clair ---

def test_aucune_fenetre_dans_l_horizon(cfg, G, racine):
    ecrire_meteo(racine, tempete(G, cfg, len(HEURES_14) - I_DEP))          # tempête jusqu'à la fin de la période
    att = rf.attente_retour(G, cfg, SEMAINE)
    horizon = cfg.v("rejeu.attente_retour")["horizon_h"]
    assert att.statut == "aucune_fenetre" and not att.trouvee and math.isnan(att.attente_h)
    assert len(att.essais) == int(horizon) + 1                             # 0, 1, ..., 72 h : tout l'horizon essayé
    assert f"Aucune fenêtre sûre dans les {horizon:.0f} h (H)" in att.message and "sort de l'outil" in att.message


# --- 3. heure hors période -> signalement, jamais une valeur inventée ---

def test_hors_periode_signale_jamais_borne(cfg, G, racine):
    """Ancienne semaine de 9 jours (fin le 20 janvier 23:00 UTC = indice 215).

    Correction du journal du 17 novembre (section 5) : à l'heure publiée, le retour tient dans
    ces 9 jours (le noeud le plus éloigné de Barcelone, à 802,6 milles = 44,6 h, a sa fenêtre
    jusqu'à l'indice ceil(160 + 44,6 + 3) = 208 <= 215). Mais dès 8 h d'attente, sa fenêtre
    finirait à l'indice 216 : avant E5d, la valeur était prise à l'indice 215 sans le dire.
    """
    ecrire_meteo(racine, tempete(G, cfg, len(HEURES_9) - I_DEP, HEURES_9))
    m = rf.charger_meteo(f"semaine_{SEMAINE}", G)
    assert len(m.hs) == 216
    assert rf.champ_troncon(G, cfg, m, T0, "ESBCN", 119.0, "TNLGN")          # heure publiée : dans la période
    assert rf.champ_troncon(G, cfg, m, T0, "ESBCN", 119.0 + 7, "TNLGN")      # 7 h d'attente : encore dedans
    with pytest.raises(rf.HorsPeriode, match="sort de la période téléchargée") as e:
        rf.champ_troncon(G, cfg, m, T0, "ESBCN", 119.0 + 8, "TNLGN")
    assert "fetch_grid --semaine 2005-01-13" in str(e.value) and "21/01/2005 00:00 UTC" in str(e.value)
    att = rf.attente_retour(G, cfg, SEMAINE)
    assert att.statut == "hors_periode" and len(att.essais) == 8 and not att.essais.route_sure.any()
    assert "Recherche de la fenêtre arrêtée" in att.message and "fetch_grid --semaine 2005-01-13" in att.message
    # départ hors période : même exception (sous-classe de ValueError, comme avant E5d)
    with pytest.raises(ValueError, match="hors de la période"):
        rf.champ_troncon(G, cfg, m, T0, "ESBCN", 500.0, "TNLGN")


def test_fenetre_sans_valeur_erreur_claire(cfg, G, racine):
    hs = tempete(G, cfg, 0)
    hs.iloc[150:220, hs.columns.get_loc("W_41.5_3.0")] = np.nan          # 70 h sans valeur sur un noeud
    ecrire_meteo(racine, hs)
    m = rf.charger_meteo(f"semaine_{SEMAINE}", G)
    with pytest.raises(ValueError, match="Hs manquant sur toute la fenêtre de 1 noeud"):
        rf.champ_troncon(G, cfg, m, T0, "ESBCN", 119.0, "TNLGN")


# --- message de Q-D corrigé ---

def test_phrase_drapeau_rouge_la_goulette(cfg, G):
    rien = ro.ResultatRoute("aucune_route")
    texte = ro.phrase_drapeau_rouge(rien, rien, "ESBCN", "TNLGN")
    assert "RETOUR IMPOSSIBLE" in texte and "attend à Barcelone" in texte and "passe au choix" not in texte
    assert "la décision passe au choix des escales (Q-B)" in ro.phrase_drapeau_rouge(rien, rien, "ITLIV", "FRMRS")


def test_programme_principal_attente(cfg, G, racine, capsys):
    ecrire_meteo(racine, tempete(G, cfg, 10))
    assert rf.main(["--rejeu", SEMAINE]) == 0
    sortie = capsys.readouterr().out
    assert "T6 Barcelone -> Tunis-La Goulette : aucune route sûre, RETOUR IMPOSSIBLE à l'heure publiée" in sortie
    assert "retour à La Goulette IMPOSSIBLE par une route sûre à l'heure publiée" in sortie
    assert "ALERTE : retour Barcelone → Tunis-La Goulette impossible à l'heure publiée (18/01/2005 16:00 UTC)" in sortie
    assert "attendre à quai à Barcelone 11 h ; départ le 19/01/2005 03:00 UTC" in sortie
    assert "route sûre de 498,3 milles (+8,6 par rapport à la mer calme)" in sortie   # 18/11 : 497,4 -> 498,3 (WPI)
    assert "Q-B ne décide que des escales intermédiaires" in sortie
    essais = pd.read_csv(racine / "resultats" / "e5d" / f"attente_{SEMAINE}.csv")
    assert len(essais) == 12 and essais.route_sure.sum() == 1
    # 9 jours seulement : erreur claire, code 1, aucun chiffre inventé
    ecrire_meteo(racine, tempete(G, cfg, len(HEURES_9) - I_DEP, HEURES_9))
    assert rf.main(["--rejeu", SEMAINE]) == 0                               # l'attente s'arrête et le dit
    assert "Recherche de la fenêtre arrêtée" in capsys.readouterr().out


# --- Phase I et Farkas après l'attente (infeasibility.py) ---

def test_phase1_apres_attente_rattrapable_ou_non(cfg, G, racine):
    """Arrivée publiée à La Goulette : 158 h après l'appareillage, ± 1 h (H).

    Mode « passage », 11 h d'attente : les cellules de mer à moins de 38 milles de Barcelone
    sont encore dans leur fenêtre de tempête (marge de ± 3 h), la route sûre part par la
    cellule d'accès la plus éloignée : +8,64 milles. T6 = 499,8 (searoute) + 8,64 = 508,44 milles.
    22,7 noeuds : 119 + 11 + 508,44 / 22,7 = 152,40 <= 159 : tenable (rattrapage en mer).
    Plafond de 16 noeuds (H) : 119 + 11 + 508,44 / 16 = 161,78 > 159 : il manque 2,78 h.
    Mode « depart », 30 h d'attente, mer calme ensuite (aucun détour) : 119 + 30 + 499,8 / 22,7
    = 171,02 > 159 : il manque 12,02 h.
    (18/11/2026, coordonnées du WPI : 498,9 -> 499,8 milles ; 8,59 -> 8,64 ; 2,72 -> 2,78 h ; 11,98 -> 12,02 h.)
    """
    ecrire_meteo(racine, tempete(G, cfg, 10))
    sc, p1, cert, _ = inf.diagnostiquer_attente(cfg, G, SEMAINE, "ESBCN", "TNLGN", 11.0)
    assert p1.faisable and sc.detour_nm == pytest.approx(8.64, abs=0.01)
    assert sc.q4.d.iloc[-1] == pytest.approx(508.4, abs=0.01)               # arrondi au dixième par l'audit
    assert sc.delta_depart["ESBCN"] == 0.0                                  # départ de Barcelone fixé
    sc, p1, cert, phrases = inf.diagnostiquer_attente(cfg, G, SEMAINE, "ESBCN", "TNLGN", 11.0, v_max_kn=16.0)
    assert not p1.faisable and cert.valide and cert.irreductible
    assert p1.valeur == pytest.approx(119 + 11 + 508.4 / 16 - 159, abs=0.01)                 # 2,78 h
    assert {"dep_tot_5", "vmax_6", "arr_tard_6"} <= set(cert.multiplicateurs)
    assert inf.retard_minimal_h(cert, p1, 1.0) == pytest.approx(1 + 2.78, abs=0.01)
    assert any("départ de Barcelone au plus tôt" in p for p in phrases)
    ecrire_meteo(racine, tempete(G, cfg, 30))
    sc, p1, cert, _ = inf.diagnostiquer_attente(mode(cfg, "depart"), G, SEMAINE, "ESBCN", "TNLGN", 30.0)
    assert sc.detour_nm == pytest.approx(0.0, abs=1e-6)
    assert p1.valeur == pytest.approx(119 + 30 + 499.8 / 22.7 - 159, abs=0.01) and cert.valide   # 12,02 h


def test_rejeu_infeasibility_branche_l_attente(cfg, G, racine, capsys):
    ecrire_meteo(racine, tempete(G, cfg, 10))
    assert inf.main(["--rejeu", SEMAINE]) == 0
    sortie = capsys.readouterr().out
    assert "ESBCN -> TNLGN : Aucune route sûre" in sortie and "attendre la première fenêtre sûre" in sortie
    assert "c'est un cas pour Q-B" not in sortie
    assert "ESBCN -> TNLGN après 11 h d'attente à quai" in sortie and "rattrape l'attente en mer" in sortie
    assert "Partir plus tôt est exclu" in sortie and "soit 3,78 h après l'heure publiée" in sortie


# --- Plan « attendre à Barcelone » dans M5 (multiobjective.py) ---

def test_m5_plan_attendre_barcelone(cfg, G, racine):
    ecrire_meteo(racine, tempete(G, cfg, 10))
    sit = {**cfg.v("multiobjectif.situation"), "champ": f"reel:{SEMAINE}", "duree_h": float("inf")}
    plans = {p.nom: p for p in mo.plans_candidats(cfg, G, sit)}
    attente = plans["attendre_barcelone"]
    assert attente.admissible and attente.detail["attente"].attente_h == 11.0 and attente.retard_h == 0.0
    # la route de T6 est celle vérifiée par attente_retour (choix B), pas une autre route de même heure
    assert attente.detail["q4"].d.iloc[-1] == pytest.approx(499.8 + attente.detail["attente"].detour_nm, abs=0.05)
    # tous les autres plans partent de Barcelone à l'heure publiée : écartés pour la sécurité
    for nom, p in plans.items():
        if nom != "attendre_barcelone":
            assert not p.admissible and p.motif.startswith("sécurité") and "Barcelone" in p.motif
    # l'attente se passe à quai, au gazole marin : escale de Barcelone d'au moins 10 + 11 - 1 = 20 h
    audit = attente.detail["audit"]
    escale_bcn = float(audit.horaire.set_index("port_id").loc["ESBCN", "escale_auditee_h"])
    assert escale_bcn >= 20.0 - 1e-6
    res = mo.comparer(list(plans.values()), cfg)
    assert all(v == ["attendre_barcelone"] for v in res.recommandes.values())
    # sur le champ analytique (H), ce plan n'existe pas : les résultats de 00.14 ne changent pas
    assert "attendre_barcelone" not in {p.nom for p in mo.plans_candidats(cfg, G)}


def test_m5_attente_trop_longue_retard_tolere(cfg, G, racine):
    """30 h d'attente (mode « depart ») : arrivée impossible à ± 1 h ; plan réévalué avec le retard minimal."""
    ecrire_meteo(racine, tempete(G, cfg, 30))
    c = mode(cfg, "depart")
    sit = {**c.v("multiobjectif.situation"), "champ": f"reel:{SEMAINE}", "duree_h": float("inf")}
    p = {p.nom: p for p in mo.plans_candidats(c, G, sit)}["attendre_barcelone"]
    assert p.admissible and p.detail["attente"].attente_h == 30.0
    assert p.retard_h == pytest.approx(119 + 30 + 499.8 / 22.7 - 159, abs=0.05)                # 12,02 h


# --- choix B (17 novembre 2026) : vérification aux vraies heures de passage le long de la route ---

def test_verification_refuse_une_route_detournee_lue_trop_tot(cfg, G, racine):
    """Grand détour : la fin de la route est lue trop tôt par le mode « passage ».

    Bande fixe de 7 m (longitude 5 à 8,5°, latitude <= 41°) : la route sûre fait le tour,
    environ 754 milles au lieu de 489 (détour d'environ 265 milles, l'ordre de 2005 et 2003).
    Tempête de 7 m sur les cellules d'accès à La Goulette, de 32 h à 50 h après le départ
    publié. Mode « passage » : ces cellules sont estimées à environ 26 h ± 3 h (distance par mer
    calme), donc vues calmes à w = 0. En vrai, le navire y arrive vers 41 h : en pleine
    tempête. La vérification refuse ce départ ; sans elle, l'attente serait 0 h.
    """
    calme = ro.champ_provisoire(G, cfg, "calme")
    hs = pd.DataFrame({n: np.full(len(HEURES_14), v) for n, v in calme.items()}, index=HEURES_14)
    bande = [n for n in calme if 5 <= G.nodes[n]["lon"] <= 8.5 and G.nodes[n]["lat"] <= 41]
    hs.loc[:, bande] = 7.0
    acces = [n for n in G.neighbors("TNLGN") if n in calme]
    hs.iloc[I_DEP + 32:I_DEP + 51, [hs.columns.get_loc(n) for n in acces]] = 7.0
    ecrire_meteo(racine, hs)
    m = rf.charger_meteo(f"semaine_{SEMAINE}", G)
    # à w = 0, le mode « passage » trouve une route ; à ses vraies heures, elle traverse la tempête
    r0 = ro.route(G, rf.champ_troncon(G, cfg, m, T0, "ESBCN", 119.0, "TNLGN"), cfg, "ESBCN", "TNLGN")
    assert r0.statut == "ok" and r0.distance_nm > 700
    v0 = rf.verifier_route(G, cfg, m, T0, 119.0, r0.chemin)
    assert not v0["sure"] and v0["hs_max_reel_m"] == 7.0 and v0["cellule"] in acces
    att = rf.attente_retour(G, cfg, SEMAINE)
    assert att.statut == "attente" and att.attente_h > 0
    assert att.essais.route_sure.iloc[0] and not att.essais.verifiee.iloc[0]       # refusé par la vérification
    assert att.verification["sure"] and att.essais.verifiee.iloc[-1]
    assert "départ(s) refusé(s) par cette vérification" in att.message


def test_verification_sans_detour_ne_change_rien(cfg, G, racine):
    """Mer calme : la route par mer calme passe la vérification ; ses heures sont celles du mode « passage »."""
    ecrire_meteo(racine, tempete(G, cfg, 0))
    m = rf.charger_meteo(f"semaine_{SEMAINE}", G)
    r = ro.route(G, ro.champ_provisoire(G, cfg, "calme"), cfg, "ESBCN", "TNLGN")
    v = rf.verifier_route(G, cfg, m, T0, 119.0, r.chemin)
    assert v["sure"] and v["hs_max_reel_m"] == 0.5 and v["duree_h"] == pytest.approx(r.distance_nm / 18)
    att = rf.attente_retour(G, cfg, SEMAINE)
    assert att.statut == "sans_attente" and att.verification["sure"]


def test_sortie_redirigee_en_cp1252_ne_plante_pas(tmp_path):
    """Piège Windows (17 novembre 2026) : `python -m ... | Out-File` écrit en cp1252 ; « → » plantait."""
    import os
    import subprocess
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    r = subprocess.run([sys.executable, "-m", "src.models.infeasibility"], cwd=RACINE, env=env,
                       capture_output=True, timeout=600)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-300:]
    assert "→".encode("utf-8") in r.stdout                                   # sortie bien écrite en UTF-8
