"""Étape E5c : téléchargement ERA5-Ocean sur la GRILLE maritime (les 386 noeuds de mer).

Pourquoi ce script
------------------
Le routage météo (Q-D, src/models/routing.py) a besoin de la hauteur significative des
vagues (Hs) sur chaque noeud de mer de data/waypoints.csv. Or fetch_climate.py ne
télécharge que les 26 cellules situées le long des tronçons (elles servent au calendrier
climatique, Q-A). Ce script télécharge donc, pour une période courte, Hs heure par heure
sur toute la grille. Deux usages :

    python -m src.data.fetch_grid --harry                 # tempête Harry, 14 au 25 janvier 2026
    python -m src.data.fetch_grid --semaine 2005-01-13    # croisière partie ce jour-là (un jeudi), 14 jours
    python -m src.data.fetch_grid --harry --plan          # nombre d'appels et durée, sans réseau

Même méthode qu'en E1 (fetch_climate.py, dont on réutilise le code) : interface
Open-Meteo, models=era5_ocean (réanalyse), timezone=GMT (heures en temps universel
coordonné, UTC), une requête par noeud, cache par fichier, reprise après erreur.

Étape E5d (17 novembre 2026) : la semaine va du jour J-1 au jour J+12 (14 jours, toujours
1 appel par noeud). Les 9 jours d'E5c (J-1 à J+7) couvraient le retour publié (arrivée le
jeudi J+7 à 07:00 UTC) mais ne laissaient aucune marge pour attendre à Barcelone une
fenêtre sûre (real_field.attente_retour). Une réponse en cache qui ne couvre pas exactement
la période demandée (ancienne semaine de 9 jours) est ignorée et retéléchargée : le même
dossier de cache sert, et le fichier de la période est réécrit.

Budget d'appels PARTAGÉ avec fetch_climate.py
---------------------------------------------
Les deux scripts écrivent dans le même journal (data/weather/journal_appels.csv) et
comptent leurs appels sur les mêmes 24 heures glissantes (9 000 appels par défaut, pour
10 000 autorisés). Une période de moins de 14 jours pèse 1 appel par noeud : 386 appels
pour Harry, 386 pour une semaine de 14 jours. ATTENTION : chaque script ne lit le journal qu'à son
démarrage. Ne jamais lancer les deux en même temps ; le jour où fetch_climate tourne,
lancer fetch_grid AVANT lui (fetch_climate consomme tout le budget du jour).

Sorties
-------
    data/weather/grille/<periode>.parquet       noeud, time_utc, hs_m, dir_deg, tp_s (format long)
    data/weather/grille/<periode>_noeuds.csv    par noeud : cellule renvoyée, part de valeurs nulles, statut
    data/cache/era5_ocean_grille/<periode>/     une réponse compressée par noeud (reprise)
<periode> vaut « harry_2026 » ou « semaine_AAAA-MM-JJ » (date du départ de La Goulette).

Un noeud dont l'interface ne renvoie que des valeurs nulles (cellule à terre dans la
réanalyse, alors que le masque à 1 km le dit en mer) est noté « sans_donnee » : il n'est
pas retéléchargé, et la conversion (src/weather/real_field.py) lui donne la valeur du
noeud de mer le plus proche (H).

Lien avec le cours : aucun modèle ici ; ces données valuent les arêtes du graphe de
Dijkstra (partie 2, plus court chemin, Q-D).
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from src.data import fetch_climate as fc

TYPE_REQUETE = "grille"          # valeur de la colonne « type » du journal partagé
JOURS_AVANT, JOURS_APRES = 1, 12  # fenêtre d'une semaine : du jour J-1 au jour J+12 (14 jours, E5d)
RETARD_ERA5_JOURS = 7            # la réanalyse est publiée avec quelques jours de retard
SEUIL_NUL = fc.SEUIL_NUL         # au-delà de 50 % d'heures sans valeur : noeud « sans_donnee »


# --------------------------------------------------------------------------- période

def periode_harry() -> tuple[str, str, str]:
    """(nom, début, fin) de la tempête Harry : mêmes dates que fetch_climate --harry."""
    return "harry_2026", fc.HARRY_DEBUT, fc.HARRY_FIN


def periode_semaine(depart: str) -> tuple[str, str, str]:
    """(nom, début, fin) pour une croisière partie le jour `depart` (AAAA-MM-JJ).

    La boucle dure 7 jours et 14 h (jeudi 17:00 UTC au jeudi suivant 07:00 UTC). Depuis E5d,
    on prend du jour J-1 au jour J+12, soit 14 jours (14 jours au plus : 1 appel par noeud) :
    le retour publié, plus 5 jours pour attendre à Barcelone une fenêtre sûre (horizon de
    72 h, H, plus le temps de passage sur la grille).
    """
    j = date.fromisoformat(depart)
    return (f"semaine_{j.isoformat()}", (j - timedelta(days=JOURS_AVANT)).isoformat(),
            (j + timedelta(days=JOURS_APRES)).isoformat())


def n_jours(debut: str, fin: str) -> int:
    return (date.fromisoformat(fin) - date.fromisoformat(debut)).days + 1


# --------------------------------------------------------------------------- grille et cache

def noeuds_mer(racine: Path) -> pd.DataFrame:
    """Noeuds de mer de la grille (id, lat, lon), lus dans data/waypoints.csv."""
    fichier = Path(racine) / "data" / "waypoints.csv"
    if not fichier.exists():
        sys.exit("Grille absente (data/waypoints.csv) : récupérer le dépôt (git pull) ou lancer "
                 "python -m src.models.routing --grille")
    df = pd.read_csv(fichier)
    return df[df.type == "mer"][["id", "lat", "lon"]].reset_index(drop=True)


def dossier_cache(racine: Path, periode: str) -> Path:
    return Path(racine) / "data" / "cache" / "era5_ocean_grille" / periode


def dossier_sortie(racine: Path) -> Path:
    return Path(racine) / "data" / "weather" / "grille"


def lire_cache_valide(racine: Path, periode: str, noeud: str, debut: str, fin: str):
    """Réponse en cache seulement si elle couvre exactement la période (sinon None : à retélécharger).

    Une réponse d'une autre durée (semaine de 9 jours d'avant E5d) n'est jamais utilisée :
    elle sera remplacée au téléchargement.
    """
    d = lire_cache(racine, periode, noeud)
    return d if d is not None and fc.valider(d, debut, fin)[0] else None


def perimes(racine: Path, periode: str, ids, debut: str, fin: str) -> list:
    """Noeuds dont la réponse en cache existe mais ne couvre pas la période (autre durée)."""
    return [n for n in ids if (dossier_cache(racine, periode) / f"{n}.json.gz").exists()
            and lire_cache_valide(racine, periode, n, debut, fin) is None]


def lire_cache(racine: Path, periode: str, noeud: str):
    """Réponse en cache pour ce noeud, ou None si absente ou illisible (fichier abîmé : supprimé)."""
    p = dossier_cache(racine, periode) / f"{noeud}.json.gz"
    if not p.exists():
        return None
    try:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, EOFError, json.JSONDecodeError, UnicodeDecodeError):
        print(f"    cache illisible, supprimé : {p.name}")
        p.unlink(missing_ok=True)
        return None


def ecrire_cache(racine: Path, periode: str, noeud: str, donnees: dict):
    """Écriture atomique : fichier temporaire puis renommage (jamais de cache à moitié écrit)."""
    p = dossier_cache(racine, periode) / f"{noeud}.json.gz"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(donnees, f)
    os.replace(tmp, p)


# --------------------------------------------------------------------------- plan

def afficher_plan(noeuds: pd.DataFrame, periode: str, debut: str, fin: str, racine: Path,
                  limiteur: fc.Limiteur, pause: float) -> dict:
    """Nombre de requêtes, poids en appels Open-Meteo, durée ; ne télécharge rien."""
    jours = n_jours(debut, fin)
    poids = fc.poids_requete(jours)
    restants = [n for n in noeuds.id if lire_cache_valide(racine, periode, n, debut, fin) is None]
    total = poids * len(restants)
    vieux = perimes(racine, periode, noeuds.id, debut, fin)
    reste = limiteur.reste_du_jour()
    print(f"Période « {periode} » : du {debut} au {fin} ({jours} jours, heure par heure, UTC)")
    print(f"Noeuds de mer : {len(noeuds)} ; déjà en cache : {len(noeuds) - len(restants)} ; "
          f"requêtes à envoyer : {len(restants)}")
    if vieux:
        print(f"  dont {len(vieux)} réponse(s) en cache d'une autre durée (semaine de 9 jours d'avant E5d) : "
              "retéléchargée(s)")
    print(f"Poids : {poids:.2f} appel(s) par requête, soit ≈ {total:.0f} appels Open-Meteo")
    print(f"Durée : ≈ {max(1, round(len(restants) * (pause + 0.6) / 60))} min "
          f"(une requête toutes les {pause:.1f} s, plus le temps de réponse)")
    print(f"Budget partagé avec fetch_climate : {reste:.0f} appels encore disponibles sur 24 h "
          f"(budget {limiteur.budget_jour:.0f})")
    if total > reste:
        print("ATTENTION : budget insuffisant aujourd'hui. Le script s'arrêtera de lui-même et reprendra "
              "au prochain lancement. Lancer fetch_grid AVANT fetch_climate ce jour-là.")
    return {"requetes": len(restants), "appels": total, "reste": reste}


# --------------------------------------------------------------------------- assemblage

def assembler(noeuds: pd.DataFrame, periode: str, debut: str, fin: str, racine: Path):
    """Écrit le parquet de la période si tous les noeuds sont en cache. Renvoie (table, état) ou None."""
    tables, etat, manquants = [], [], 0
    for r in noeuds.itertuples():
        d = lire_cache(racine, periode, r.id)
        if d is None:
            manquants += 1
            continue
        ok, _, nul = fc.valider(d, debut, fin)
        if not ok:                             # réponse d'une autre période (ancienne semaine de 9 jours)
            manquants += 1
            continue
        statut = "ok" if nul <= SEUIL_NUL else "sans_donnee"
        etat.append({"id": r.id, "lat": r.lat, "lon": r.lon,
                     "lat_renvoyee": round(float(d.get("latitude", r.lat)), 3),
                     "lon_renvoyee": round(float(d.get("longitude", r.lon)), 3),
                     "part_nulle": round(nul, 4), "statut": statut})
        if statut == "ok":
            t = fc.tableau_horaire(d)
            t.insert(0, "noeud", r.id)
            tables.append(t)
    if manquants:
        print(f"  {manquants} noeud(s) pas encore téléchargé(s) : fichier de la période non écrit.")
        return None
    if not tables:
        print("  Aucun noeud avec des données : rien à écrire.")
        return None
    sortie = dossier_sortie(racine)
    sortie.mkdir(parents=True, exist_ok=True)
    table, etat = pd.concat(tables, ignore_index=True), pd.DataFrame(etat)
    table.to_parquet(sortie / f"{periode}.parquet", index=False)
    etat.to_csv(sortie / f"{periode}_noeuds.csv", index=False)
    sans = int((etat.statut == "sans_donnee").sum())
    nul = float(table.hs_m.isna().mean())
    print(f"  Écrit : data/weather/grille/{periode}.parquet ({len(tables)} noeuds avec données, "
          f"{len(table)} lignes, Hs maximal {float(table.hs_m.max()):.2f} m)")
    if sans:
        print(f"  {sans} noeud(s) sans donnée (cellule à terre dans la réanalyse) : la conversion leur donnera "
              "la valeur du noeud le plus proche (H).")
    if nul > 0.05:
        print(f"  ATTENTION : {nul:.0%} de valeurs nulles (réanalyse pas encore publiée pour ces dates ?)")
    return table, etat


# --------------------------------------------------------------------------- programme principal

def main(argv=None, http_get=None, dormir=time.sleep, horloge=None, racine=None) -> int:
    ap = argparse.ArgumentParser(description="ERA5-Ocean sur la grille maritime (étape E5c).")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--harry", action="store_true", help="tempête Harry : 14 au 25 janvier 2026")
    g.add_argument("--semaine", metavar="AAAA-MM-JJ", help="croisière partie ce jour-là : du jour J-1 au jour J+12 (14 jours)")
    ap.add_argument("--plan", action="store_true", help="affiche le nombre d'appels et la durée, sans télécharger")
    ap.add_argument("--assembler", action="store_true", help="reconstruit le parquet depuis le cache, sans réseau")
    ap.add_argument("--budget-jour", type=float, default=fc.BUDGET_JOUR_DEFAUT,
                    help="appels Open-Meteo par 24 h, fetch_climate compris (défaut : 9000)")
    ap.add_argument("--pause", type=float, default=1.0, help="secondes entre deux requêtes (défaut : 1)")
    a = ap.parse_args(argv)

    racine = Path(racine or Path.cwd())
    fc.HORLOGE = horloge or time.time
    fc.configurer(racine)                      # même journal des appels que fetch_climate
    if a.harry:
        periode, debut, fin = periode_harry()
    else:
        try:
            periode, debut, fin = periode_semaine(a.semaine)
        except ValueError:
            print(f"Date illisible : {a.semaine} (attendu : AAAA-MM-JJ, par exemple 2003-12-04)")
            return 2
        if date.fromisoformat(a.semaine).weekday() != 3:
            print(f"Remarque : le {a.semaine} n'est pas un jeudi (la boucle part le jeudi).")
    aujourdhui = datetime.fromtimestamp(fc.HORLOGE(), timezone.utc).date()
    if date.fromisoformat(fin) > aujourdhui - timedelta(days=RETARD_ERA5_JOURS):
        print(f"ATTENTION : la période finit le {fin}, à moins de {RETARD_ERA5_JOURS} jours d'aujourd'hui : "
              "la réanalyse ERA5 n'est peut-être pas encore publiée (valeurs nulles possibles).")

    noeuds = noeuds_mer(racine)
    if a.assembler:
        return 0 if assembler(noeuds, periode, debut, fin, racine) is not None else 1
    limiteur = fc.Limiteur(a.budget_jour, fc.HORLOGE, dormir)
    if a.plan:
        afficher_plan(noeuds, periode, debut, fin, racine, limiteur, a.pause)
        return 0

    vieux = perimes(racine, periode, noeuds.id, debut, fin)
    a_faire = [r for r in noeuds.itertuples() if lire_cache_valide(racine, periode, r.id, debut, fin) is None]
    print(f"Période « {periode} » ({debut} au {fin}) : {len(noeuds)} noeuds, {len(a_faire)} à télécharger ; "
          f"budget restant sur 24 h : {limiteur.reste_du_jour():.0f} appels")
    if vieux:
        print(f"  {len(vieux)} réponse(s) en cache d'une autre durée (semaine de 9 jours d'avant E5d) : retéléchargée(s).")
    echecs = 0
    try:
        for i, r in enumerate(a_faire, 1):
            d = fc.telecharger((float(r.lat), float(r.lon)), debut, fin, f"{periode}:{r.id}", TYPE_REQUETE,
                               limiteur, http_get, dormir=dormir)
            if d is None:
                echecs += 1                    # sera repris au prochain lancement
            else:
                ecrire_cache(racine, periode, r.id, d)
            if i % 50 == 0 or i == len(a_faire):
                print(f"  {i}/{len(a_faire)} ; budget restant {limiteur.reste_du_jour():.0f}")
            if a.pause > 0 and i < len(a_faire):
                dormir(a.pause)
    except fc.BudgetEpuise:
        demain = datetime.fromtimestamp(fc.HORLOGE(), timezone.utc) + timedelta(hours=24)
        print(f"\nBudget du jour atteint (partagé avec fetch_climate). Relancer la même commande après "
              f"{demain:%d/%m %H:%M} UTC : le script reprendra là où il s'est arrêté.")
    except KeyboardInterrupt:
        print("\nInterrompu. Relancer la même commande : le script reprendra là où il s'est arrêté.")
    restants = sum(1 for n in noeuds.id if lire_cache_valide(racine, periode, n, debut, fin) is None)
    if restants:
        print(f"\nReste à télécharger : {restants} noeud(s)" + (f" (dont {echecs} échec(s) réseau)" if echecs else "")
              + ". Relancer la même commande.")
        return 1
    assembler(noeuds, periode, debut, fin, racine)
    print("Téléchargement terminé.")
    return 0


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    sys.exit(main())
