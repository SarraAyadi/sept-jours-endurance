"""Étape E1 : téléchargement ERA5-Ocean (1996 à 2025) le long des 6 tronçons.

Ce que fait le script
---------------------
1. Trace la route maritime de chaque tronçon avec `searoute` (réseau maritime
   MARNET d'Eurostat), à partir des coordonnées de data/ports.csv (World Port
   Index, fetch_ports.py) ou, à défaut, des coordonnées approximatives (H) de 6.6.3.
2. Échantillonne un point tous les `--pas-nm` milles nautiques le long de la
   route, en laissant `--marge-port-nm` à chaque extrémité (les cellules de port
   sont souvent à terre ou abritées, donc peu représentatives de la traversée).
3. Ramène chaque point à la cellule ERA5-Ocean la plus proche (grille de 0,5°)
   et supprime les doublons. Les 6 cellules du test E1.0 sont ajoutées d'office.
4. Télécharge, pour chaque cellule et chaque année, la hauteur significative des
   vagues (Hs), leur direction et leur période, heure par heure, en temps
   universel coordonné (UTC) : interface Open-Meteo, models=era5_ocean,
   timezone=GMT. Même méthode qu'en E1.0 : une requête par point et par année,
   cache par fichier, reprise après erreur, journal des appels.
5. Assemble des fichiers parquet : un fichier horaire par cellule et un fichier
   journalier (Hs maximal et moyen par jour UTC) pour l'étape E3.

Le budget gratuit d'Open-Meteo (10 000 appels par jour, 5 000 par heure,
600 par minute ; une requête d'un an pèse environ 26 appels) impose d'étaler le
téléchargement sur plusieurs jours. Le script compte les appels dans le journal
et s'arrête de lui-même quand le budget du jour est atteint : il suffit de le
relancer le lendemain, il reprend là où il s'est arrêté.

Utilisation (PowerShell, à la racine du dépôt, environnement virtuel activé)
---------------------------------------------------------------------------
    pip install searoute                                # une seule fois
    python -m src.data.fetch_climate --plan             # nombre de requêtes et durée, sans réseau
    python -m src.data.fetch_climate                    # télécharge (relancer chaque jour)
    python -m src.data.fetch_climate --harry            # tempête Harry, 14 au 25 janvier 2026
    python -m src.data.fetch_climate --assembler        # reconstruit les parquet depuis le cache
    python -m src.data.fetch_climate --verifier-e10     # contrôle croisé avec les chiffres de 00.11

Lien avec le cours : aucun modèle de Recherche Opérationnelle ici ; ces données
alimentent Q-A (statistique, E3), les nœuds WeatherZone du graphe (E2) et la
valuation des arêtes de Dijkstra (Q-D, E5).
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import os
import sys
import time
from collections import deque
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from src.data.reference import BOUCLE, CELLULES_E10, P_E10_MOIS, PORTS_6_6_3, TRONCONS

# ---------------------------------------------------------------------------
# Paramètres
# ---------------------------------------------------------------------------
URL_API = "https://marine-api.open-meteo.com/v1/marine"
VARIABLES = ["wave_height", "wave_direction", "wave_period"]  # Hs (m), direction (°), période (s)
PAS_GRILLE = 0.5            # résolution de la grille ERA5-Ocean (degrés), constatée en E1.0
RAYON_TERRE_NM = 3440.065   # rayon terrestre en milles nautiques

# Limites gratuites d'Open-Meteo (conditions d'utilisation, vérifiées le 12/11/2026)
# avec une marge de sécurité.
LIMITE_MINUTE = 480         # 600 autorisés
LIMITE_HEURE = 4500         # 5 000 autorisés
BUDGET_JOUR_DEFAUT = 9000   # 10 000 autorisés

HORLOGE = time.time   # remplacée par une horloge simulée dans les tests


def configurer(racine: Path):
    """Fixe les dossiers de travail à partir de la racine du dépôt."""
    global RACINE, DOSSIER_METEO, DOSSIER_CACHE, FICHIER_JOURNAL, FICHIER_ETAT
    RACINE = Path(racine)
    DOSSIER_METEO = RACINE / "data" / "weather"
    DOSSIER_CACHE = RACINE / "data" / "cache" / "era5_ocean_horaire"
    FICHIER_JOURNAL = DOSSIER_METEO / "journal_appels.csv"
    FICHIER_ETAT = DOSSIER_METEO / "etat_cellules.json"


configurer(Path.cwd())

HARRY_DEBUT, HARRY_FIN = "2026-01-14", "2026-01-25"   # tempête du 16 au 23 janvier 2026, plus 2 jours de part et d'autre


def poids_requete(n_jours: int, n_variables: int = len(VARIABLES), n_lieux: int = 1) -> float:
    """Poids d'une requête selon la règle Open-Meteo (nLieux x nJours/14 x nVariables/10, chaque facteur au moins 1)."""
    return n_lieux * max(1.0, n_jours / 14) * max(1.0, n_variables / 10)


def jours_annee(annee: int) -> int:
    return 366 if (annee % 4 == 0 and (annee % 100 != 0 or annee % 400 == 0)) else 365


# ---------------------------------------------------------------------------
# Géométrie : distances, interpolation, routes
# ---------------------------------------------------------------------------
def haversine_nm(a, b) -> float:
    """Distance orthodromique en milles nautiques entre a=(lat, lon) et b=(lat, lon)."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * RAYON_TERRE_NM * math.asin(min(1.0, math.sqrt(h)))


def _vers_vecteur(p):
    la, lo = map(math.radians, p)
    return (math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la))


def interpoler_orthodromie(a, b, f: float):
    """Point situé à la fraction f (0 à 1) de l'arc de grand cercle entre a et b."""
    va, vb = _vers_vecteur(a), _vers_vecteur(b)
    omega = math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(va, vb)))))
    if omega < 1e-12:
        return a
    s = math.sin(omega)
    k1, k2 = math.sin((1 - f) * omega) / s, math.sin(f * omega) / s
    x, y, z = (k1 * u + k2 * v for u, v in zip(va, vb))
    return (math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x)))


def longueur_polyligne(points) -> float:
    return sum(haversine_nm(p, q) for p, q in zip(points, points[1:]))


def point_a_distance(points, d: float):
    """Point de la polyligne (liste de (lat, lon)) situé à d milles du début."""
    reste = d
    for p, q in zip(points, points[1:]):
        seg = haversine_nm(p, q)
        if reste <= seg and seg > 0:
            return interpoler_orthodromie(p, q, reste / seg)
        reste -= seg
    return points[-1]


def route_maritime(depart, arrivee):
    """Route maritime entre deux ports (lat, lon) avec searoute ; renvoie la polyligne en (lat, lon)."""
    try:
        import searoute as sr
    except ImportError:
        sys.exit("Le paquet searoute manque : lance  pip install searoute  puis relance le script.")
    r = sr.searoute([depart[1], depart[0]], [arrivee[1], arrivee[0]], units="naut")
    coords = [(c[1], c[0]) for c in r["geometry"]["coordinates"]]
    # searoute part du nœud du réseau le plus proche : on raccorde le port lui-même aux deux bouts
    if haversine_nm(coords[0], depart) > 0.01:
        coords.insert(0, tuple(depart))
    if haversine_nm(coords[-1], arrivee) > 0.01:
        coords.append(tuple(arrivee))
    return coords


# ---------------------------------------------------------------------------
# Ports et plan d'échantillonnage
# ---------------------------------------------------------------------------
def charger_ports() -> tuple[dict, str]:
    """Coordonnées des ports : data/ports.csv (World Port Index) si présent, sinon 6.6.3 (H)."""
    fichier = RACINE / "data" / "ports.csv"
    if fichier.exists():
        df = pd.read_csv(fichier)
        ports = {r.id: (float(r.lat), float(r.lon)) for r in df.itertuples() if pd.notna(r.lat)}
        manquants = [p for p in set(BOUCLE) if p not in ports]
        if not manquants:
            return ports, "data/ports.csv (World Port Index)"
        print(f"  Attention : {manquants} absents de data/ports.csv, coordonnées 6.6.3 (H) utilisées pour eux.")
        for pid, _, _, lat, lon, *_ in PORTS_6_6_3:
            ports.setdefault(pid, (lat, lon))
        return ports, "data/ports.csv complété par 6.6.3 (H)"
    return {pid: (lat, lon) for pid, _, _, lat, lon, *_ in PORTS_6_6_3}, "6.6.3 (H, approximatives)"


def cellule(lat: float, lon: float) -> tuple[float, float]:
    """Cellule ERA5-Ocean la plus proche (grille de 0,5°)."""
    return (round(round(lat / PAS_GRILLE) * PAS_GRILLE, 2), round(round(lon / PAS_GRILLE) * PAS_GRILLE, 2))


def nom_cellule(c) -> str:
    return f"lat{c[0]:.2f}_lon{c[1]:.2f}"


def construire_plan(pas_nm: float, marge_nm: float, ports: dict):
    """Renvoie (points, troncons) : DataFrame des points échantillonnés et des tronçons."""
    lignes_points, lignes_troncons = [], []
    for t, (a, b) in TRONCONS.items():
        poly = route_maritime(ports[a], ports[b])
        L = longueur_polyligne(poly)
        ortho = haversine_nm(ports[a], ports[b])
        lignes_troncons.append({"troncon": t, "from_id": a, "to_id": b,
                                "distance_searoute_nm": round(L, 1),
                                "distance_orthodromie_nm": round(ortho, 1),
                                "facteur_detour": round(L / ortho, 3),
                                "polyligne": json.dumps([[round(x, 4), round(y, 4)] for x, y in poly])})
        # distances d'échantillonnage : marge, marge + pas, ..., jusqu'à L - marge
        utile = max(0.0, L - 2 * marge_nm)
        n = max(2, int(math.floor(utile / pas_nm)) + 1)
        distances = [marge_nm + utile * k / (n - 1) for k in range(n)]
        vues = set()
        for k, d in enumerate(distances):
            lat, lon = point_a_distance(poly, d)
            c = cellule(lat, lon)
            if c in vues:
                continue
            vues.add(c)
            lignes_points.append({"troncon": t, "k": k, "dist_depuis_depart_nm": round(d, 1),
                                  "frac": round(d / L, 3), "lat_route": round(lat, 4),
                                  "lon_route": round(lon, 4), "lat_cell": c[0], "lon_cell": c[1],
                                  "origine": "route"})
        c10 = CELLULES_E10[t]
        if c10 not in vues:
            lignes_points.append({"troncon": t, "k": -1, "dist_depuis_depart_nm": None, "frac": None,
                                  "lat_route": None, "lon_route": None, "lat_cell": c10[0],
                                  "lon_cell": c10[1], "origine": "E1.0"})
        else:
            for p in lignes_points:
                if p["troncon"] == t and (p["lat_cell"], p["lon_cell"]) == c10:
                    p["origine"] = "route+E1.0"
    return pd.DataFrame(lignes_points), pd.DataFrame(lignes_troncons)


def cellules_uniques(points: pd.DataFrame) -> list[tuple[float, float]]:
    vues, ordre = set(), []
    for r in points.itertuples():
        c = (r.lat_cell, r.lon_cell)
        if c not in vues:
            vues.add(c)
            ordre.append(c)
    return ordre


def afficher_plan(points, troncons, annees, budget_jour, source_ports):
    cel = cellules_uniques(points)
    n_req = len(cel) * len(annees)
    poids = sum(poids_requete(jours_annee(a)) for a in annees) * len(cel)
    req_par_jour = int(budget_jour // poids_requete(365))
    req_par_heure = int(LIMITE_HEURE // poids_requete(365))
    pause = 3600 / req_par_heure
    print(f"\nCoordonnées des ports : {source_ports}")
    print("\nTronçons (route searoute) :")
    for r in troncons.itertuples():
        n = (points.troncon == r.troncon).sum()
        print(f"  {r.troncon} {r.from_id} -> {r.to_id} : {r.distance_searoute_nm:7.1f} nm "
              f"(orthodromie {r.distance_orthodromie_nm:.1f}, détour x{r.facteur_detour:.3f}), {n} cellules")
    print(f"  Total : {troncons.distance_searoute_nm.sum():.1f} nm")
    print(f"\nCellules uniques : {len(cel)} ; années {annees[0]} à {annees[-1]} ({len(annees)} ans)")
    print(f"Requêtes : {n_req} (une par cellule et par année), poids total ≈ {poids:,.0f} appels Open-Meteo")
    print(f"Rythme : au plus {req_par_heure} requêtes par heure (une toutes les {pause:.0f} s), "
          f"{req_par_jour} par jour (budget {budget_jour} appels)")
    jours = math.ceil(n_req / req_par_jour)
    print(f"Durée : ≈ {n_req * pause / 3600:.1f} h de téléchargement, réparties sur {jours} jour(s) ; "
          f"relancer le script une fois par jour.")
    print(f"Disque : ≈ {len(cel) * len(annees) * 0.09:.0f} Mo de cache compressé, "
          f"≈ {len(cel) * 3:.0f} Mo de parquet.\n")
    return n_req


# ---------------------------------------------------------------------------
# Journal des appels et limiteur de débit
# ---------------------------------------------------------------------------
CHAMPS_JOURNAL = ["horodatage_utc", "type", "cellule", "periode", "http", "statut", "poids",
                  "duree_s", "cellule_renvoyee", "part_nulle", "message", "url"]


def ecrire_journal(**ligne):
    FICHIER_JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    nouveau = not FICHIER_JOURNAL.exists()
    with open(FICHIER_JOURNAL, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CHAMPS_JOURNAL)
        if nouveau:
            w.writeheader()
        ligne.setdefault("horodatage_utc", datetime.fromtimestamp(HORLOGE(), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        w.writerow({k: ligne.get(k, "") for k in CHAMPS_JOURNAL})


class Limiteur:
    """Compte les appels envoyés (journal compris) sur la dernière minute, heure et journée."""

    def __init__(self, budget_jour: float, horloge=None, dormir=time.sleep):
        horloge = horloge or HORLOGE
        self.budget_jour, self.horloge, self.dormir = budget_jour, horloge, dormir
        self.envois = deque()  # (instant, poids)
        if FICHIER_JOURNAL.exists():
            maintenant = self.horloge()
            with open(FICHIER_JOURNAL, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if not r.get("http"):      # requête non envoyée (cache) : ne compte pas
                        continue
                    t = datetime.strptime(r["horodatage_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
                    if maintenant - t < 86400:
                        self.envois.append((t, float(r["poids"] or 0)))

    def _somme(self, fenetre):
        maintenant = self.horloge()
        while self.envois and maintenant - self.envois[0][0] >= 86400:
            self.envois.popleft()
        return sum(p for t, p in self.envois if maintenant - t < fenetre)

    def reste_du_jour(self) -> float:
        return self.budget_jour - self._somme(86400)

    def attendre(self, poids: float) -> bool:
        """Attend que la requête puisse partir. Renvoie False si le budget du jour est épuisé."""
        if self._somme(86400) + poids > self.budget_jour:
            return False
        for fenetre, limite in ((3600, LIMITE_HEURE), (60, LIMITE_MINUTE)):
            while self._somme(fenetre) + poids > limite:
                plus_ancien = min(t for t, _ in self.envois if self.horloge() - t < fenetre)
                attente = max(1.0, plus_ancien + fenetre - self.horloge() + 1)
                print(f"    limite par {'heure' if fenetre == 3600 else 'minute'} : pause de {attente:.0f} s")
                self.dormir(attente)
        return True

    def noter(self, poids: float):
        self.envois.append((self.horloge(), poids))


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------
def chemin_cache(c, periode: str) -> Path:
    return DOSSIER_CACHE / nom_cellule(c) / f"{periode}.json.gz"


def lire_cache(c, periode: str):
    """Réponse en cache, ou None si absente ou illisible (fichier tronqué : supprimé)."""
    p = chemin_cache(c, periode)
    if not p.exists():
        return None
    try:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, EOFError, json.JSONDecodeError, UnicodeDecodeError):
        print(f"    cache illisible, supprimé : {p.name} ({nom_cellule(c)})")
        p.unlink(missing_ok=True)
        return None


def ecrire_cache(c, periode: str, donnees: dict):
    """Écriture atomique : fichier temporaire puis renommage (pas de cache à moitié écrit)."""
    p = chemin_cache(c, periode)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(donnees, f)
    os.replace(tmp, p)


# ---------------------------------------------------------------------------
# Téléchargement
# ---------------------------------------------------------------------------
class BudgetEpuise(Exception):
    pass


def valider(donnees: dict, debut: str, fin: str) -> tuple[bool, str, float]:
    """Vérifie la réponse : bonnes clés, bon nombre d'heures. Renvoie (ok, message, part de valeurs nulles)."""
    h = donnees.get("hourly")
    if not isinstance(h, dict) or "time" not in h:
        return False, "réponse sans bloc hourly", 1.0
    attendu = ((date.fromisoformat(fin) - date.fromisoformat(debut)).days + 1) * 24
    if len(h["time"]) != attendu:
        return False, f"{len(h['time'])} heures reçues au lieu de {attendu}", 1.0
    for v in VARIABLES:
        if v not in h or len(h[v]) != attendu:
            return False, f"variable {v} absente ou incomplète", 1.0
    if not h["time"][0].startswith(debut):
        return False, f"première heure {h['time'][0]} au lieu de {debut} (fuseau ?)", 1.0
    nul = sum(x is None for x in h["wave_height"]) / attendu
    return True, "", nul


def telecharger(c, debut: str, fin: str, periode: str, type_req: str, limiteur: Limiteur,
                http_get=None, essais: int = 5, dormir=time.sleep):
    """Télécharge une période pour une cellule, avec reprises. Renvoie les données, ou None en cas d'échec."""
    if http_get is None:
        try:
            import requests
        except ImportError:
            sys.exit("Le paquet requests manque : pip install requests")
        http_get = requests.get
    params = {"latitude": c[0], "longitude": c[1], "hourly": ",".join(VARIABLES),
              "models": "era5_ocean", "timezone": "GMT", "start_date": debut, "end_date": fin}
    n_jours = (date.fromisoformat(fin) - date.fromisoformat(debut)).days + 1
    poids = poids_requete(n_jours)
    url = URL_API + "?" + "&".join(f"{k}={v}" for k, v in params.items())
    attente = 5
    for essai in range(1, essais + 1):
        if not limiteur.attendre(poids):
            raise BudgetEpuise()
        t0 = time.time()
        code, message = "", ""
        try:
            r = http_get(URL_API, params=params, timeout=90)
            limiteur.noter(poids)
            code = r.status_code
            if code == 200:
                donnees = r.json()
                ok, message, nul = valider(donnees, debut, fin)
                if ok:
                    renv = (round(float(donnees.get("latitude", c[0])), 3), round(float(donnees.get("longitude", c[1])), 3))
                    ecrire_journal(type=type_req, cellule=nom_cellule(c), periode=periode, http=code,
                                   statut="ok", poids=round(poids, 2), duree_s=round(time.time() - t0, 2),
                                   cellule_renvoyee=f"{renv[0]};{renv[1]}", part_nulle=round(nul, 4), url=url)
                    return donnees
            elif code == 429:
                texte = r.text.lower()
                message = "limite d'appels atteinte (429)"
                if "daily" in texte:
                    ecrire_journal(type=type_req, cellule=nom_cellule(c), periode=periode, http=code,
                                   statut="limite_jour", poids=round(poids, 2), message=message, url=url)
                    raise BudgetEpuise()
                attente = 3600 if "hourly" in texte else 65
            elif code == 400:
                message = f"requête refusée (400) : {r.text[:200]}"
                ecrire_journal(type=type_req, cellule=nom_cellule(c), periode=periode, http=code,
                               statut="erreur", poids=round(poids, 2), message=message, url=url)
                return None   # erreur de paramètres : inutile de réessayer
            else:
                message = f"erreur du serveur ({code})"
        except BudgetEpuise:
            raise
        except Exception as e:  # coupure réseau, délai dépassé, JSON tronqué...
            limiteur.noter(poids)
            message = f"{type(e).__name__}: {str(e)[:150]}"
        ecrire_journal(type=type_req, cellule=nom_cellule(c), periode=periode, http=code or "exception",
                       statut="nouvel_essai" if essai < essais else "echec", poids=round(poids, 2),
                       duree_s=round(time.time() - t0, 2), message=message, url=url)
        if essai < essais:
            print(f"    {nom_cellule(c)} {periode} : {message} ; nouvel essai dans {attente} s")
            dormir(attente)
            attente = min(attente * 2, 3600)
    print(f"    {nom_cellule(c)} {periode} : abandon après {essais} essais (sera repris au prochain lancement)")
    return None


# ---------------------------------------------------------------------------
# État des cellules (sonde de la première année)
# ---------------------------------------------------------------------------
def charger_etat() -> dict:
    if FICHIER_ETAT.exists():
        return json.loads(FICHIER_ETAT.read_text(encoding="utf-8"))
    return {}


def sauver_etat(etat: dict):
    FICHIER_ETAT.parent.mkdir(parents=True, exist_ok=True)
    tmp = FICHIER_ETAT.with_suffix(".tmp")
    tmp.write_text(json.dumps(etat, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, FICHIER_ETAT)


def voisines(c, deja: set) -> list:
    """Cellules voisines (8-voisinage) d'une cellule, non encore utilisées."""
    res = []
    for dla in (-PAS_GRILLE, 0, PAS_GRILLE):
        for dlo in (-PAS_GRILLE, 0, PAS_GRILLE):
            v = (round(c[0] + dla, 2), round(c[1] + dlo, 2))
            if v != c and v not in deja:
                res.append(v)
    return sorted(res, key=lambda v: abs(v[0] - c[0]) + abs(v[1] - c[1]))


SEUIL_NUL = 0.5   # au-delà de 50 % d'heures sans valeur, la cellule est considérée comme à terre


def sonder(cellules, annee: int, etat: dict, limiteur, http_get=None, dormir=time.sleep):
    """Première année de chaque cellule : détecte les cellules à terre et les doublons renvoyés par l'interface."""
    periode = str(annee)
    debut, fin = f"{annee}-01-01", f"{annee}-12-31"
    renvoyees = {v["cellule_renvoyee"]: k for k, v in etat.items() if v.get("statut") == "active"}
    for c in cellules:
        cle = nom_cellule(c)
        if cle in etat:
            continue
        candidats, utilisees = [c], {tuple(v["cellule_effective"]) for v in etat.values() if v.get("cellule_effective")}
        candidats += voisines(c, utilisees)[:3]
        for cand in candidats:
            donnees = lire_cache(cand, periode)
            if donnees is None:
                donnees = telecharger(cand, debut, fin, periode, "sonde", limiteur, http_get, dormir=dormir)
                if donnees is None:
                    break   # échec réseau : la cellule sera sondée au prochain lancement
                ecrire_cache(cand, periode, donnees)
            ok, _, nul = valider(donnees, debut, fin)
            renv = f"{round(float(donnees['latitude']), 3)};{round(float(donnees['longitude']), 3)}"
            if nul > SEUIL_NUL:
                print(f"    {nom_cellule(cand)} : {nul:.0%} de valeurs nulles (cellule à terre ?), essai d'une voisine")
                continue
            if renv in renvoyees:
                etat[cle] = {"statut": "doublon", "cellule_effective": list(cand), "cellule_renvoyee": renv,
                             "doublon_de": renvoyees[renv]}
            else:
                etat[cle] = {"statut": "active", "cellule_effective": list(cand), "cellule_renvoyee": renv,
                             "part_nulle_sonde": round(nul, 4)}
                renvoyees[renv] = cle
            break
        else:
            etat[cle] = {"statut": "terre", "cellule_effective": None, "cellule_renvoyee": None}
            print(f"    {cle} : aucune cellule en mer trouvée (abandonnée)")
        sauver_etat(etat)


# ---------------------------------------------------------------------------
# Assemblage en parquet
# ---------------------------------------------------------------------------
def tableau_horaire(donnees: dict) -> pd.DataFrame:
    h = donnees["hourly"]
    return pd.DataFrame({
        "time_utc": pd.to_datetime(h["time"]),
        "hs_m": pd.array(h["wave_height"], dtype="Float32"),
        "dir_deg": pd.array(h["wave_direction"], dtype="Float32"),
        "tp_s": pd.array(h["wave_period"], dtype="Float32"),
    })


def assembler(points: pd.DataFrame, etat: dict, annees) -> pd.DataFrame | None:
    """Fichier parquet horaire par cellule complète, puis fichier journalier commun."""
    dossier_h = DOSSIER_METEO / "era5_ocean_horaire"
    dossier_h.mkdir(parents=True, exist_ok=True)
    journaliers, completes = [], []
    for cle, e in etat.items():
        if e.get("statut") != "active":
            continue
        c = tuple(e["cellule_effective"])
        morceaux = [lire_cache(c, str(a)) for a in annees]
        if any(m is None for m in morceaux):
            continue
        df = pd.concat([tableau_horaire(m) for m in morceaux], ignore_index=True)
        df.to_parquet(dossier_h / f"{nom_cellule(c)}.parquet", index=False)
        completes.append(cle)
        j = (df.assign(date=df.time_utc.dt.date)
               .groupby("date")
               .agg(hs_max_m=("hs_m", "max"), hs_moy_m=("hs_m", "mean"), n_heures=("hs_m", "count"))
               .reset_index())
        # lat, lon = cellule ERA5 réellement renvoyée par l'interface (peut différer de la cellule demandée)
        rlat, rlon = (float(x) for x in e["cellule_renvoyee"].split(";"))
        j.insert(0, "lon", rlon); j.insert(0, "lat", rlat); j.insert(0, "cellule", nom_cellule(c))
        journaliers.append(j)
    # correspondance tronçon -> cellule effective (pour E3)
    lignes = []
    for r in points.itertuples():
        e = etat.get(nom_cellule((r.lat_cell, r.lon_cell)), {})
        if e.get("statut") == "doublon":
            e = etat.get(e["doublon_de"], {})
        lignes.append({"troncon": r.troncon, "k": r.k, "frac": r.frac, "origine": r.origine,
                       "cellule_demandee": nom_cellule((r.lat_cell, r.lon_cell)),
                       "cellule_effective": nom_cellule(e["cellule_effective"]) if e.get("cellule_effective") else "",
                       "cellule_renvoyee": e.get("cellule_renvoyee") or "",
                       "statut": e.get("statut", "non_sondee")})
    pd.DataFrame(lignes).to_csv(DOSSIER_METEO / "cellules_troncons.csv", index=False)
    if not journaliers:
        print("  Aucune cellule complète pour l'instant : rien à assembler.")
        return None
    jour = pd.concat(journaliers, ignore_index=True)
    jour["date"] = pd.to_datetime(jour["date"])
    sortie = DOSSIER_METEO / f"era5_ocean_journalier_{annees[0]}_{annees[-1]}.parquet"
    jour.to_parquet(sortie, index=False)
    print(f"  {len(completes)} cellule(s) complète(s) ; journalier : {sortie.relative_to(RACINE)} ({len(jour)} lignes)")
    return jour


# ---------------------------------------------------------------------------
# Contrôle croisé avec E1.0
# ---------------------------------------------------------------------------
def verifier_e10(annees) -> pd.DataFrame | None:
    """Recalcule P(Hs max journalier > 2,5 m) par mois sur les 6 cellules d'E1.0 et compare à 00.11."""
    fichier = DOSSIER_METEO / f"era5_ocean_journalier_{annees[0]}_{annees[-1]}.parquet"
    if not fichier.exists():
        print("  Fichier journalier absent : lancer d'abord le téléchargement.")
        return None
    j = pd.read_parquet(fichier)
    lignes = []
    for t, c in CELLULES_E10.items():
        sous = j[(j.lat == c[0]) & (j.lon == c[1])]
        if sous.empty:
            print(f"  {t} : cellule {nom_cellule(c)} pas encore complète")
            continue
        p = (sous.assign(m=sous.date.dt.month).groupby("m").hs_max_m
             .apply(lambda s: 100 * (s > 2.5).sum() / s.notna().sum()))
        for m in range(1, 13):
            lignes.append({"troncon": t, "mois": m, "p_e1": round(float(p[m]), 1),
                           "p_e10": P_E10_MOIS[t][m - 1], "ecart": round(float(p[m]) - P_E10_MOIS[t][m - 1], 1)})
    if not lignes:
        return None
    res = pd.DataFrame(lignes)
    pire = res.ecart.abs().max()
    print(res.pivot(index="mois", columns="troncon", values="ecart").to_string())
    print(f"\n  Écart maximal avec 00.11 : {pire:.1f} point(s) "
          + ("(identique à l'arrondi près : méthode E1 cohérente avec E1.0)" if pire <= 0.1
             else "(À SIGNALER : les chiffres d'E1.0 et d'E1 diffèrent)"))
    res.to_csv(DOSSIER_METEO / "controle_e10.csv", index=False)
    return res


# ---------------------------------------------------------------------------
# Programme principal
# ---------------------------------------------------------------------------
def main(argv=None, http_get=None, dormir=time.sleep, horloge=None, racine=None):
    ap = argparse.ArgumentParser(description="Téléchargement ERA5-Ocean le long des tronçons (étape E1).")
    ap.add_argument("--plan", action="store_true", help="affiche le plan (requêtes, durée) sans rien télécharger")
    ap.add_argument("--harry", action="store_true", help="télécharge la tempête Harry (14 au 25 janvier 2026)")
    ap.add_argument("--assembler", action="store_true", help="reconstruit les parquet depuis le cache")
    ap.add_argument("--verifier-e10", action="store_true", help="compare aux chiffres d'E1.0 (00.11)")
    ap.add_argument("--pas-nm", type=float, default=60.0, help="espacement des points le long de la route (milles)")
    ap.add_argument("--marge-port-nm", type=float, default=15.0, help="distance aux ports sans échantillon (milles)")
    ap.add_argument("--annee-debut", type=int, default=1996)
    ap.add_argument("--annee-fin", type=int, default=2025)
    ap.add_argument("--budget-jour", type=float, default=BUDGET_JOUR_DEFAUT, help="appels Open-Meteo par 24 h")
    a = ap.parse_args(argv)
    global HORLOGE
    HORLOGE = horloge or time.time
    configurer(racine or Path.cwd())
    annees = list(range(a.annee_debut, a.annee_fin + 1))

    DOSSIER_METEO.mkdir(parents=True, exist_ok=True)
    ports, source_ports = charger_ports()
    points, troncons = construire_plan(a.pas_nm, a.marge_port_nm, ports)
    points.to_csv(DOSSIER_METEO / "points_troncons.csv", index=False)
    troncons.to_csv(RACINE / "data" / "legs_searoute.csv", index=False)
    cel = cellules_uniques(points)

    if a.plan:
        afficher_plan(points, troncons, annees, a.budget_jour, source_ports)
        return 0
    if a.verifier_e10:
        verifier_e10(annees)
        return 0

    etat = charger_etat()
    if a.assembler:
        assembler(points, etat, annees)
        return 0

    limiteur = Limiteur(a.budget_jour, HORLOGE, dormir)
    print(f"Budget restant sur 24 h : {limiteur.reste_du_jour():.0f} appels")
    try:
        if a.harry:
            actives = [tuple(e["cellule_effective"]) for e in etat.values() if e.get("statut") == "active"]
            if not actives:
                print("Lancer d'abord le téléchargement principal (au moins la sonde).")
                return 1
            tables = []
            for c in actives:
                d = lire_cache(c, "harry_2026")
                if d is None:
                    d = telecharger(c, HARRY_DEBUT, HARRY_FIN, "harry_2026", "harry", limiteur, http_get, dormir=dormir)
                    if d is None:
                        continue
                    ecrire_cache(c, "harry_2026", d)
                t = tableau_horaire(d)
                t.insert(0, "lon", c[1]); t.insert(0, "lat", c[0]); t.insert(0, "cellule", nom_cellule(c))
                tables.append(t)
            harry = pd.concat(tables, ignore_index=True)
            harry.to_parquet(DOSSIER_METEO / "harry_2026_horaire.parquet", index=False)
            n_nul = harry.hs_m.isna().mean()
            print(f"Harry : {len(tables)} cellules, {len(harry)} lignes, Hs max {harry.hs_m.max():.2f} m"
                  + (f" ; ATTENTION {n_nul:.0%} de valeurs nulles (réanalyse pas encore publiée ?)" if n_nul > 0.05 else ""))
            return 0

        print(f"Sonde ({annees[0]}) : {len(cel)} cellules")
        sonder(cel, annees[0], etat, limiteur, http_get, dormir)
        actives = [(k, tuple(e["cellule_effective"])) for k, e in etat.items() if e.get("statut") == "active"]
        # lire_cache() vérifie chaque fichier et supprime ceux qui sont abîmés : ils seront retéléchargés
        a_faire = [(c, an) for _, c in actives for an in annees if lire_cache(c, str(an)) is None]
        print(f"Cellules actives : {len(actives)} ; requêtes restantes : {len(a_faire)}")
        for i, (c, an) in enumerate(a_faire, 1):
            d = telecharger(c, f"{an}-01-01", f"{an}-12-31", str(an), "annee", limiteur, http_get, dormir=dormir)
            if d is not None:
                ecrire_cache(c, str(an), d)
            if i % 25 == 0 or i == len(a_faire):
                print(f"  {i}/{len(a_faire)} ({nom_cellule(c)} {an}) ; budget restant {limiteur.reste_du_jour():.0f}")
    except BudgetEpuise:
        demain = datetime.fromtimestamp(HORLOGE(), timezone.utc) + timedelta(hours=24)
        print(f"\nBudget du jour atteint. Relancer le script après {demain:%d/%m %H:%M} UTC "
              f"(il reprendra là où il s'est arrêté).")
    except KeyboardInterrupt:
        print("\nInterrompu. Relancer le script : il reprendra là où il s'est arrêté.")
    finally:
        sauver_etat(etat)
        assembler(points, etat, annees)
    restantes = sum(1 for e in etat.values() if e.get("statut") == "active"
                    for an in annees if not chemin_cache(tuple(e["cellule_effective"]), str(an)).exists())
    non_sondees = sum(1 for c in cel if nom_cellule(c) not in etat)
    print(f"\nReste à télécharger : {restantes} requête(s) ; cellules non sondées : {non_sondees}.")
    if restantes == 0 and non_sondees == 0:
        print("Téléchargement terminé. Étape suivante : python -m src.data.fetch_climate --verifier-e10")
    return 0


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    sys.exit(main())
