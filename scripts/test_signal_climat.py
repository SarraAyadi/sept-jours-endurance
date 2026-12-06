# -*- coding: utf-8 -*-
"""
Étape E1.0 : test du signal climatique (projet « 7 jours d'endurance »).

Question : le calendrier climatique (question Q-A, acte 1 « Préparer ») doit-il
porter sur les 52 semaines de l'année, ou l'été suffit-il ?
C'est un TEST, pas un livrable : le vrai calendrier sera fait en E3 (src/climate.py).

Données : ERA5-Ocean (réanalyse des vagues de l'ECMWF, European Centre for
Medium-Range Weather Forecasts, grille de 0,5°, données horaires depuis 1940),
servie par l'interface marine d'Open-Meteo :
    https://marine-api.open-meteo.com/v1/marine?models=era5_ocean
Variable : wave_height_max = maximum journalier de la hauteur significative des
vagues Hs (m), jour calculé en temps universel coordonné (UTC, timezone=GMT).
Période : 1er janvier 1996 au 31 décembre 2025 (30 ans, 10 958 jours).

Points : un point au milieu de chaque tronçon de la boucle de La Goulette
(milieu orthodromique entre les ports de la section 6.6.3 de RO_projet_notes.md).
Exception (H) : le milieu de Naples -> Livourne (42,21 N ; 12,32 E) tombe à
terre, dans le Latium ; il est remplacé par un point en mer sur la route côtière,
au large de Civitavecchia (42,0 N ; 11,0 E).

Appels à l'interface : 1 requête par tronçon et par année = 6 x 30 = 180 requêtes.
Poids Open-Meteo (règle publiée : nLieux x nJours/14 x nVariables/10) :
au plus 365/14 = 26 appels par requête, au plus 4 700 au total, sous la limite
gratuite de 10 000 par jour et de 5 000 par heure. Une requête de 30 ans d'un
coup pèserait 783 appels, au-dessus de la limite de 600 par minute : d'où le
découpage par année. Une pause de 3 s entre requêtes garde moins de 600 appels
par minute. Durée attendue : 10 à 15 minutes.

Cache : un fichier CSV par tronçon et par année dans data/cache/era5_ocean_signal/.
Un fichier présent et complet n'est JAMAIS retéléchargé. Si le script est
interrompu (coupure réseau, Ctrl+C, limite d'appels), il suffit de le relancer :
il reprend là où il s'était arrêté.

Sorties (dossier resultats/e1_0/) :
- signal_mois.csv       : 12 mois x 6 tronçons : P(Hs > 2,5 m), médiane, 90e centile
- signal_semaines.csv   : 52 semaines x 6 tronçons : mêmes statistiques
- signal_contraste.csv  : contraste hiver / saison réelle par tronçon, avec
                          intervalle de confiance par rééchantillonnage des années
- resume_e1_0.md        : résumé à coller dans la conversation (tableaux et verdict)
- journal_appels.csv    : journal de chaque requête (heure UTC, statut, poids)

Utilisation (PowerShell, depuis la racine du dépôt, environnement activé) :
    python scripts/test_signal_climat.py
    python scripts/test_signal_climat.py --hors-ligne      # calcule depuis le cache seul
    python scripts/test_signal_climat.py --pause 5         # plus lent, plus prudent

Dépendances : bibliothèque standard, numpy, pandas (déjà installés en E0).
"""

from __future__ import annotations

import argparse
import calendar
import csv
import json
import math
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# 0. Paramètres
# ---------------------------------------------------------------------------

RACINE = Path(__file__).resolve().parents[1]           # racine du dépôt
DOSSIER_CACHE = RACINE / "data" / "cache" / "era5_ocean_signal"
DOSSIER_SORTIE = RACINE / "resultats" / "e1_0"

URL_API = "https://marine-api.open-meteo.com/v1/marine"
MODELE = "era5_ocean"
VARIABLE = "wave_height_max"

ANNEE_DEBUT, ANNEE_FIN = 1996, 2025
SEUIL_HS_M = 2.5          # (H) seuil de confort, mer « forte » au-delà (code OMM 5), section 6.4
PAUSE_S = 3.0             # pause entre deux requêtes (limite de 600 appels par minute)
DELAI_RESEAU_S = 60       # délai d'attente d'une réponse
ESSAIS_MAX = 6            # tentatives par requête en cas d'erreur réseau
N_BOOTSTRAP = 5000        # tirages pour l'intervalle de confiance
GRAINE = 2026             # graine fixe : résultat reproductible

# Ports de la boucle (section 6.6.3, coordonnées approximatives à remplacer en E1
# par celles du World Port Index ; sans effet notable sur un point à 0,5° près).
PORTS = {
    "TNLGN": ("La Goulette", 36.81, 10.31),
    "ITPMO": ("Palerme", 38.13, 13.37),
    "ITNAP": ("Naples", 40.84, 14.26),
    "ITLIV": ("Livourne", 43.55, 10.30),
    "FRMRS": ("Marseille", 43.30, 5.36),
    "ESBCN": ("Barcelone", 41.35, 2.17),
}
BOUCLE = ["TNLGN", "ITPMO", "ITNAP", "ITLIV", "FRMRS", "ESBCN", "TNLGN"]

# Points remplaçant un milieu tombé à terre (H), avec leur justification.
POINTS_CORRIGES = {
    ("ITNAP", "ITLIV"): (42.0, 11.0,
                         "milieu orthodromique à terre (Latium) ; point en mer sur la "
                         "route côtière, au large de Civitavecchia (H)"),
}

# Saison réelle de la boucle (Orange Cruises, 2026) et hiver météorologique.
SAISON_DEBUT, SAISON_FIN = (6, 4), (10, 8)      # (mois, jour) : 4 juin au 8 octobre
MOIS_HIVER = (12, 1, 2)                          # décembre, janvier, février
MOIS_ETE = (6, 7, 8)                             # juin, juillet, août

# Règle de lecture (H, à justifier dans le rapport) : écart hiver - saison réelle
# de P(Hs > 2,5 m), en points de pourcentage.
ECART_FORT_PTS = 10.0
ECART_FAIBLE_PTS = 5.0

NOMS_MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin",
             "juil.", "août", "sept.", "oct.", "nov.", "déc."]


# ---------------------------------------------------------------------------
# 1. Géométrie : milieu de chaque tronçon
# ---------------------------------------------------------------------------

def milieu_orthodromique(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    """Milieu du grand cercle entre deux points (lat, lon) en degrés."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    bx = math.cos(la2) * math.cos(lo2 - lo1)
    by = math.cos(la2) * math.sin(lo2 - lo1)
    la = math.atan2(math.sin(la1) + math.sin(la2),
                    math.sqrt((math.cos(la1) + bx) ** 2 + by ** 2))
    lo = lo1 + math.atan2(by, math.cos(la1) + bx)
    return round(math.degrees(la), 2), round(math.degrees(lo), 2)


def troncons() -> list[dict]:
    """Les 6 tronçons de la boucle, avec le point retenu pour chacun."""
    liste = []
    for i, (a, b) in enumerate(zip(BOUCLE, BOUCLE[1:]), start=1):
        milieu = milieu_orthodromique(PORTS[a][1:], PORTS[b][1:])
        if (a, b) in POINTS_CORRIGES:
            lat, lon, note = POINTS_CORRIGES[(a, b)]
        else:
            (lat, lon), note = milieu, "milieu orthodromique"
        liste.append({
            "id": f"T{i}",
            "nom": f"{PORTS[a][0]} -> {PORTS[b][0]}",
            "lat": lat, "lon": lon,
            "milieu_calcule": milieu, "note": note,
        })
    return liste


# ---------------------------------------------------------------------------
# 2. Téléchargement avec cache et reprise
# ---------------------------------------------------------------------------

class LimiteAtteinte(Exception):
    """Limite horaire ou journalière d'Open-Meteo : il faut relancer plus tard."""


def poids_requete(n_jours: int, n_lieux: int = 1, n_variables: int = 1) -> float:
    """Poids d'une requête selon la règle publiée par Open-Meteo (borne haute :
    on compte au moins 1 pour le facteur des variables)."""
    return n_lieux * max(n_jours / 14, 1.0) * max(n_variables / 10, 1.0)


def chemin_cache(id_troncon: str, annee: int) -> Path:
    return DOSSIER_CACHE / f"{id_troncon}_{annee}.csv"


def cache_complet(chemin: Path, annee: int) -> bool:
    """Vrai si le fichier existe et contient une valeur par jour de l'année."""
    if not chemin.exists():
        return False
    try:
        df = pd.read_csv(chemin)
    except Exception:
        return False
    n_attendu = 366 if calendar.isleap(annee) else 365
    return len(df) == n_attendu and df["hs_max_m"].notna().sum() >= 0.95 * n_attendu


def appel_api(url: str) -> dict:
    """Un appel HTTP brut. Isolé dans une fonction pour pouvoir le simuler en test."""
    requete = urllib.request.Request(url, headers={"User-Agent": "ESSAI-projet-RO/1.0"})
    with urllib.request.urlopen(requete, timeout=DELAI_RESEAU_S) as reponse:
        return json.loads(reponse.read().decode("utf-8"))


def lire_erreur_http(err: urllib.error.HTTPError) -> str:
    try:
        return json.loads(err.read().decode("utf-8")).get("reason", str(err))
    except Exception:
        return str(err)


def journaliser(ligne: dict) -> None:
    DOSSIER_SORTIE.mkdir(parents=True, exist_ok=True)
    chemin = DOSSIER_SORTIE / "journal_appels.csv"
    nouveau = not chemin.exists()
    with open(chemin, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(ligne))
        if nouveau:
            w.writeheader()
        w.writerow(ligne)


def telecharger_annee(t: dict, annee: int) -> None:
    """Télécharge une année pour un tronçon et l'écrit dans le cache.
    Réessaie en cas d'erreur réseau ; lève LimiteAtteinte si le quota est épuisé."""
    debut, fin = date(annee, 1, 1), date(annee, 12, 31)
    params = {
        "latitude": t["lat"], "longitude": t["lon"],
        "daily": VARIABLE, "models": MODELE,
        "start_date": debut.isoformat(), "end_date": fin.isoformat(),
        "timezone": "GMT",            # jours en UTC (règle du projet)
        "cell_selection": "sea",      # cellule de mer la plus proche (valeur par défaut)
    }
    url = URL_API + "?" + urllib.parse.urlencode(params)
    n_jours = (fin - debut).days + 1

    attente = 5.0
    for essai in range(1, ESSAIS_MAX + 1):
        statut = "ok"
        try:
            donnees = appel_api(url)
            break
        except urllib.error.HTTPError as err:
            raison = lire_erreur_http(err)
            statut = f"HTTP {err.code} : {raison}"
            if err.code == 429:
                texte = raison.lower()
                if "daily" in texte or "hourly" in texte or "monthly" in texte:
                    journaliser(_ligne_journal(t, annee, statut, 0))
                    raise LimiteAtteinte(raison)
                attente = max(attente, 65.0)          # limite par minute : on attend
            elif 400 <= err.code < 500:
                # Requête mal formée : inutile de réessayer.
                journaliser(_ligne_journal(t, annee, statut, 0))
                raise RuntimeError(f"Requête refusée par l'interface ({statut}). URL : {url}")
        except (urllib.error.URLError, socket.timeout, TimeoutError,
                ConnectionError, json.JSONDecodeError) as err:
            statut = f"erreur réseau : {err}"
        journaliser(_ligne_journal(t, annee, statut, 0))
        if essai == ESSAIS_MAX:
            raise ConnectionError(f"{t['id']} {annee} : échec après {ESSAIS_MAX} essais ({statut})")
        print(f"      essai {essai} échoué ({statut}) ; nouvel essai dans {attente:.0f} s")
        time.sleep(attente)
        attente = min(attente * 2, 300.0)

    # Contrôle du contenu
    jours = donnees.get("daily", {}).get("time", [])
    valeurs = donnees.get("daily", {}).get(VARIABLE, [])
    if len(jours) != n_jours or len(valeurs) != n_jours:
        raise RuntimeError(f"{t['id']} {annee} : {len(jours)} jours reçus au lieu de {n_jours}")
    if all(v is None for v in valeurs):
        raise RuntimeError(f"{t['id']} {annee} : aucune valeur (point à terre ?) "
                           f"lat={t['lat']} lon={t['lon']}")

    df = pd.DataFrame({
        "date": jours,
        "hs_max_m": pd.to_numeric(pd.Series(valeurs, dtype="object"), errors="coerce"),
        "lat_cellule": donnees.get("latitude"),
        "lon_cellule": donnees.get("longitude"),
    })
    # Écriture atomique : un fichier interrompu en cours d'écriture n'est jamais pris pour complet.
    DOSSIER_CACHE.mkdir(parents=True, exist_ok=True)
    final = chemin_cache(t["id"], annee)
    temporaire = final.with_suffix(".tmp")
    df.to_csv(temporaire, index=False)
    temporaire.replace(final)
    journaliser(_ligne_journal(t, annee, "ok", poids_requete(n_jours),
                               donnees.get("latitude"), donnees.get("longitude")))


def _ligne_journal(t, annee, statut, poids, lat_c=None, lon_c=None) -> dict:
    return {
        "horodatage_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "troncon": t["id"], "annee": annee, "statut": statut,
        "poids_appels": round(poids, 1), "lat_cellule": lat_c, "lon_cellule": lon_c,
    }


def tout_telecharger(liste: list[dict], pause: float) -> list[tuple[str, int]]:
    """Télécharge ce qui manque. Renvoie la liste des (tronçon, année) encore manquants."""
    a_faire = [(t, a) for t in liste for a in range(ANNEE_DEBUT, ANNEE_FIN + 1)
               if not cache_complet(chemin_cache(t["id"], a), a)]
    total = len(liste) * (ANNEE_FIN - ANNEE_DEBUT + 1)
    print(f"Cache : {total - len(a_faire)} fichiers sur {total} déjà présents ; "
          f"{len(a_faire)} requêtes à faire.")
    if a_faire:
        poids = sum(poids_requete(366 if calendar.isleap(a) else 365) for _, a in a_faire)
        duree = len(a_faire) * (pause + 1.5) / 60
        print(f"Poids estimé : {poids:.0f} appels Open-Meteo au plus ; "
              f"durée estimée : {duree:.0f} min environ.\n")

    manquants = []
    for k, (t, annee) in enumerate(a_faire, start=1):
        print(f"[{k:3d}/{len(a_faire)}] {t['id']} ({t['nom']}) {annee}")
        try:
            telecharger_annee(t, annee)
        except LimiteAtteinte as err:
            print(f"\nLimite d'appels Open-Meteo atteinte : {err}")
            print("Relancez le script plus tard (dans une heure, ou demain) : il reprendra ici.")
            manquants += [(tt["id"], aa) for tt, aa in a_faire[k - 1:]]
            break
        except (ConnectionError, RuntimeError) as err:
            print(f"      ABANDON pour cette année : {err}")
            manquants.append((t["id"], annee))
        if k < len(a_faire):
            time.sleep(pause)
    return manquants


# ---------------------------------------------------------------------------
# 3. Statistiques
# ---------------------------------------------------------------------------

def charger_cache(liste: list[dict]) -> pd.DataFrame:
    morceaux = []
    for t in liste:
        for a in range(ANNEE_DEBUT, ANNEE_FIN + 1):
            chemin = chemin_cache(t["id"], a)
            if chemin.exists():
                df = pd.read_csv(chemin, parse_dates=["date"])
                df["troncon"] = t["id"]
                morceaux.append(df)
    df = pd.concat(morceaux, ignore_index=True)
    df["annee"] = df["date"].dt.year
    df["mois"] = df["date"].dt.month
    # Semaine 1 à 52 : jours 1-7 = semaine 1, etc. ; les jours 358 à 366 vont en
    # semaine 52 (8 ou 9 jours), pour avoir exactement 52 semaines chaque année.
    df["semaine"] = np.minimum((df["date"].dt.dayofyear - 1) // 7 + 1, 52)
    md = df["date"].dt.month * 100 + df["date"].dt.day
    df["saison_reelle"] = (md >= SAISON_DEBUT[0] * 100 + SAISON_DEBUT[1]) & \
                          (md <= SAISON_FIN[0] * 100 + SAISON_FIN[1])
    df["depasse"] = df["hs_max_m"] > SEUIL_HS_M
    return df.dropna(subset=["hs_max_m"])


def statistiques(df: pd.DataFrame, cle: str) -> pd.DataFrame:
    """P(Hs > seuil) en %, médiane et 90e centile de Hs, par tronçon et par mois ou semaine."""
    g = df.groupby(["troncon", cle])["hs_max_m"]
    res = pd.DataFrame({
        "p_depassement_pct": g.apply(lambda s: 100 * (s > SEUIL_HS_M).mean()),
        "mediane_m": g.median(),
        "p90_m": g.quantile(0.90),
        "n_jours": g.size(),
    }).reset_index()
    return res.round({"p_depassement_pct": 1, "mediane_m": 2, "p90_m": 2})


def contraste(df: pd.DataFrame, liste: list[dict]) -> pd.DataFrame:
    """Écart hiver (déc.-févr.) moins saison réelle (4 juin-8 oct.) de P(Hs > seuil),
    avec un intervalle de confiance à 95 % par rééchantillonnage des ANNÉES
    (les jours d'une même année ne sont pas indépendants : on tire des années entières)."""
    rng = np.random.default_rng(GRAINE)
    lignes = []
    for t in liste:
        d = df[df["troncon"] == t["id"]]
        hiver = d[d["mois"].isin(MOIS_HIVER)].groupby("annee")["depasse"].agg(["sum", "count"])
        saison = d[d["saison_reelle"]].groupby("annee")["depasse"].agg(["sum", "count"])
        ete = d[d["mois"].isin(MOIS_ETE)]["depasse"].mean()
        annees = hiver.index.intersection(saison.index).to_numpy()
        h, s = hiver.loc[annees], saison.loc[annees]
        p_h = 100 * h["sum"].sum() / h["count"].sum()
        p_s = 100 * s["sum"].sum() / s["count"].sum()
        tirages = rng.integers(0, len(annees), size=(N_BOOTSTRAP, len(annees)))
        hs, hc = h["sum"].to_numpy()[tirages].sum(1), h["count"].to_numpy()[tirages].sum(1)
        ss, sc = s["sum"].to_numpy()[tirages].sum(1), s["count"].to_numpy()[tirages].sum(1)
        ecarts = 100 * (hs / hc - ss / sc)
        bas, haut = np.percentile(ecarts, [2.5, 97.5])
        ecart = p_h - p_s
        if ecart >= ECART_FORT_PTS and bas > 0:
            niveau = "fort"
        elif ecart < ECART_FAIBLE_PTS or bas <= 0:
            niveau = "faible"
        else:
            niveau = "intermédiaire"
        med_h = d[d["mois"].isin(MOIS_HIVER)]["hs_max_m"].median()
        med_s = d[d["saison_reelle"]]["hs_max_m"].median()
        lignes.append({
            "troncon": t["id"], "nom": t["nom"],
            "p_hiver_pct": round(p_h, 1), "p_ete_jja_pct": round(100 * ete, 1),
            "p_saison_reelle_pct": round(p_s, 1),
            "ecart_pts": round(ecart, 1), "ic95_bas": round(bas, 1), "ic95_haut": round(haut, 1),
            "rapport_hiver_saison": round(p_h / p_s, 1) if p_s > 0 else float("inf"),
            "mediane_hiver_m": round(med_h, 2), "mediane_saison_m": round(med_s, 2),
            "niveau": niveau,
        })
    return pd.DataFrame(lignes)


def verdict(c: pd.DataFrame) -> str:
    n_fort = int((c["niveau"] == "fort").sum())
    n_faible = int((c["niveau"] == "faible").sum())
    if n_fort >= 4:
        return (f"52 SEMAINES JUSTIFIÉES : contraste fort sur {n_fort} tronçons sur 6 "
                f"(écart >= {ECART_FORT_PTS:.0f} points et intervalle au-dessus de 0).")
    if n_faible >= 4:
        return (f"RETOUR À L'ÉTÉ : contraste faible sur {n_faible} tronçons sur 6 "
                f"(écart < {ECART_FAIBLE_PTS:.0f} points ou intervalle contenant 0).")
    return (f"ZONE GRISE ({n_fort} forts, {n_faible} faibles) : décision à prendre par "
            f"Sarra ; proposition : 52 semaines avec un zoom sur la saison réelle.")


# ---------------------------------------------------------------------------
# 4. Mise en forme des sorties
# ---------------------------------------------------------------------------

def tableau_large(stats: pd.DataFrame, cle: str, colonne: str, liste: list[dict]) -> pd.DataFrame:
    t = stats.pivot(index=cle, columns="troncon", values=colonne)
    return t[[x["id"] for x in liste]]


def fr(x: float) -> str:
    """Nombre à une décimale avec virgule (écriture française)."""
    return f"{x:.1f}".replace(".", ",")


def markdown(df: pd.DataFrame, index_noms=None) -> str:
    """Tableau Markdown simple (sans dépendance à tabulate)."""
    cols = [str(c) for c in df.columns]
    lignes = ["| " + " | ".join([df.index.name or ""] + cols) + " |",
              "|" + "---|" * (len(cols) + 1)]
    for idx, row in df.iterrows():
        nom = index_noms[idx] if index_noms else idx
        cellules = [f"{v:.1f}".replace(".", ",") if isinstance(v, float) else str(v) for v in row]
        lignes.append("| " + " | ".join([str(nom)] + cellules) + " |")
    return "\n".join(lignes)


def ecrire_sorties(df: pd.DataFrame, liste: list[dict], partiel: bool) -> None:
    DOSSIER_SORTIE.mkdir(parents=True, exist_ok=True)
    mois, semaines = statistiques(df, "mois"), statistiques(df, "semaine")
    c = contraste(df, liste)
    # CSV pour Excel en français : séparateur « ; », virgule décimale.
    options = dict(index=False, sep=";", decimal=",", encoding="utf-8-sig")
    mois.to_csv(DOSSIER_SORTIE / "signal_mois.csv", **options)
    semaines.to_csv(DOSSIER_SORTIE / "signal_semaines.csv", **options)
    c.to_csv(DOSSIER_SORTIE / "signal_contraste.csv", **options)

    noms_mois = {i + 1: NOMS_MOIS[i] for i in range(12)}
    p_mois = tableau_large(mois, "mois", "p_depassement_pct", liste)
    med_mois = tableau_large(mois, "mois", "mediane_m", liste)
    p90_mois = tableau_large(mois, "mois", "p90_m", liste)
    p_sem = tableau_large(semaines, "semaine", "p_depassement_pct", liste)
    saison = p_sem.loc[23:41]               # semaines de la saison réelle (4 juin-8 oct.)
    texte_verdict = verdict(c)

    lignes = [
        "# Résultat du test E1.0 (signal climatique)",
        "",
        f"Calculé le {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. Source : ERA5-Ocean "
        f"(ECMWF) via Open-Meteo, `wave_height_max` journalier en UTC, "
        f"{ANNEE_DEBUT} à {ANNEE_FIN}. Seuil Hs = {fr(SEUIL_HS_M)} m (H).",
        "",
        "**ATTENTION : RÉSULTAT PARTIEL, des années manquent dans le cache.**" if partiel else "",
        "## Points retenus",
        "",
        "| Tronçon | Trajet | lat | lon | Cellule ERA5 renvoyée | Note |",
        "|---|---|---|---|---|---|",
    ]
    for t in liste:
        cel = df[df["troncon"] == t["id"]][["lat_cellule", "lon_cellule"]].iloc[0]
        lignes.append(f"| {t['id']} | {t['nom']} | {t['lat']} | {t['lon']} | "
                      f"{cel['lat_cellule']} ; {cel['lon_cellule']} | {t['note']} |")
    lignes += [
        "", "## P(Hs > 2,5 m) par mois (%)", "", markdown(p_mois, noms_mois),
        "", "## Médiane de Hs maximal journalier par mois (m)", "", markdown(med_mois, noms_mois),
        "", "## 90e centile de Hs maximal journalier par mois (m)", "", markdown(p90_mois, noms_mois),
        "", "## Contraste hiver (déc.-févr.) / saison réelle (4 juin-8 oct.)", "",
        "Intervalle de confiance à 95 % par rééchantillonnage des années "
        f"({N_BOOTSTRAP} tirages, graine {GRAINE}).", "",
        markdown(c.set_index("troncon")[["p_hiver_pct", "p_ete_jja_pct", "p_saison_reelle_pct",
                                         "ecart_pts", "ic95_bas", "ic95_haut", "niveau"]]),
        "",
        f"Dans la saison réelle (semaines 23 à 41), P(Hs > 2,5 m) hebdomadaire varie de "
        f"{fr(saison.min().min())} à {fr(saison.max().max())} % ; sur l'année, de "
        f"{fr(p_sem.min().min())} à {fr(p_sem.max().max())} %.",
        "",
        f"**Verdict proposé : {texte_verdict}**",
        "",
        "Tableau par semaine complet : `resultats/e1_0/signal_semaines.csv`.",
    ]
    (DOSSIER_SORTIE / "resume_e1_0.md").write_text("\n".join(lignes), encoding="utf-8")

    # Affichage console
    pd.set_option("display.width", 140)
    print("\nP(Hs > 2,5 m) par mois (%) :")
    print(p_mois.rename(index=noms_mois).to_string())
    print("\nContraste hiver / saison réelle :")
    print(c[["troncon", "nom", "p_hiver_pct", "p_saison_reelle_pct", "ecart_pts",
             "ic95_bas", "ic95_haut", "niveau"]].to_string(index=False))
    print(f"\nVerdict proposé : {texte_verdict}")
    print(f"\nFichiers écrits dans {DOSSIER_SORTIE}")
    print("À coller dans la conversation : resultats/e1_0/resume_e1_0.md")


# ---------------------------------------------------------------------------
# 5. Programme principal
# ---------------------------------------------------------------------------

def main() -> int:
    # Accents corrects dans la console PowerShell, même en redirigeant vers un fichier.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Test du signal climatique (étape E1.0).")
    parser.add_argument("--pause", type=float, default=PAUSE_S,
                        help="pause entre deux requêtes, en secondes (défaut : 3)")
    parser.add_argument("--hors-ligne", action="store_true",
                        help="ne rien télécharger ; calculer depuis le cache seul")
    parser.add_argument("--partiel", action="store_true",
                        help="calculer même si des années manquent (résultat marqué PARTIEL)")
    args = parser.parse_args()

    liste = troncons()
    print("Points retenus (milieu de chaque tronçon) :")
    for t in liste:
        print(f"  {t['id']} {t['nom']:<26} {t['lat']:6.2f} N {t['lon']:6.2f} E   {t['note']}")
    print()

    manquants = []
    if not args.hors_ligne:
        try:
            manquants = tout_telecharger(liste, args.pause)
        except KeyboardInterrupt:
            print("\nInterrompu. Les fichiers déjà téléchargés sont gardés ; relancez pour reprendre.")
            return 1
    else:
        manquants = [(t["id"], a) for t in liste for a in range(ANNEE_DEBUT, ANNEE_FIN + 1)
                     if not cache_complet(chemin_cache(t["id"], a), a)]

    if manquants:
        print(f"\n{len(manquants)} fichiers manquent encore : "
              + ", ".join(f"{i} {a}" for i, a in manquants[:10])
              + (" ..." if len(manquants) > 10 else ""))
        if not args.partiel:
            print("Relancez le script pour compléter (ou ajoutez --partiel pour un calcul provisoire).")
            return 1

    df = charger_cache(liste)
    if df.empty:
        print("Aucune donnée dans le cache.")
        return 1
    ecrire_sorties(df, liste, partiel=bool(manquants))
    return 0


if __name__ == "__main__":
    sys.exit(main())
