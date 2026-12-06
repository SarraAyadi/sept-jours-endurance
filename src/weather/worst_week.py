"""Étape E5c : quelle a été la pire semaine des 30 ans pour la boucle de La Goulette ?

But : ne télécharger la grille complète (386 noeuds, fetch_grid.py) que pour UNE semaine.
On la désigne à partir des 26 cellules des tronçons, déjà téléchargées sur 1996 à 2025
par fetch_climate.py (data/weather/era5_ocean_horaire/*.parquet).

Critère retenu (décision de Sarra, 16 novembre 2026) : l'EXPOSITION DE LA BOUCLE
-------------------------------------------------------------------------------
Pour chaque jeudi des 30 ans, on fait naviguer l'horaire publié (heures en temps
universel coordonné, UTC) comme si la croisière partait ce jeudi-là à 17:00 UTC. À chaque
heure de mer, le navire est supposé à la fraction (temps écoulé / durée publiée) de son
tronçon ; on lit la hauteur significative des vagues (Hs) de la cellule la plus proche de
cette position. On compte :
    1. danger_h    : heures de mer où Hs dépasse Hs_max (5,0 m, limite de sécurité) ;
    2. inconfort_h : heures de mer où Hs dépasse le seuil de confort (2,5 m) ;
    3. hs_moyen_m  : Hs moyen rencontré sur les 110 h de mer.
La pire semaine est la première dans l'ordre (danger_h, inconfort_h, hs_moyen_m)
décroissant. Deux autres critères sont calculés pour contrôle, sans décider :
    severite_m : moyenne, sur les jours de la croisière, du Hs maximal journalier des cellules ;
    pic_m      : plus fort Hs horaire d'une cellule pendant la croisière.

Hypothèses (H) à dire : l'horaire d'été est rejoué tel quel en hiver (mêmes heures UTC) ;
la position du navire suit l'horaire publié à vitesse constante sur chaque tronçon ;
26 cellules seulement (une tempête entre deux cellules peut être sous-estimée).

Lien avec le cours : aucun modèle de Recherche Opérationnelle ici (statistique sur les
données) ; le résultat fixe la semaine rejouée par Dijkstra (Q-D) et la PLNE (Q-B) en E5.

Utilisation : python -m src.weather.worst_week            (classement, 10 premières semaines)
              python -m src.weather.worst_week --top 20
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import RACINE, Config, charger_config

DEPART_REFERENCE = "2026-06-04"      # croisière dont on rejoue l'horaire publié (toutes identiques en UTC)
JOUR_DEPART = 3                      # jeudi (lundi = 0)


# --------------------------------------------------------------------------- horaire

def troncons_publies(racine: Path = RACINE, depart: str = DEPART_REFERENCE) -> tuple[pd.DataFrame, float]:
    """Tronçons de l'horaire publié (heures de départ et d'arrivée comptées depuis l'appareillage)
    et heure UTC de l'appareillage (17,0)."""
    df = pd.read_csv(Path(racine) / "data" / "troncons_horaire_utc.csv")
    df = df[df.depart_croisiere == depart].reset_index(drop=True)
    if df.empty:
        raise ValueError(f"Aucune croisière au départ du {depart} dans data/troncons_horaire_utc.csv")
    dep, arr = pd.to_datetime(df.depart_utc, utc=True), pd.to_datetime(df.arrivee_utc, utc=True)
    t0 = dep[0]
    df["dep_h"] = (dep - t0).dt.total_seconds() / 3600
    df["arr_h"] = (arr - t0).dt.total_seconds() / 3600
    return df[["troncon", "from_id", "to_id", "dep_h", "arr_h"]], t0.hour + t0.minute / 60


# --------------------------------------------------------------------------- données des 26 cellules

def charger_cellules(racine: Path = RACINE) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hs horaire des cellules des tronçons (tableau large : une colonne par cellule) et leur position.

    Renvoie (hs, cellules) : hs indexé par l'heure UTC ; cellules = troncon, frac (position le
    long du tronçon, 0 = départ, 1 = arrivée), cellule (nom de la colonne de hs).
    """
    meteo = Path(racine) / "data" / "weather"
    fichier = meteo / "cellules_troncons.csv"
    if not fichier.exists():
        sys.exit("data/weather/cellules_troncons.csv absent : lancer d'abord le téléchargement des 30 ans "
                 "(python -m src.data.fetch_climate, une fois par jour pendant 3 jours).")
    cel = pd.read_csv(fichier)
    cel = cel[cel.cellule_effective.notna() & (cel.cellule_effective != "") & cel.frac.notna()]
    series, absentes = {}, []
    for nom in sorted(set(cel.cellule_effective)):
        p = meteo / "era5_ocean_horaire" / f"{nom}.parquet"
        if not p.exists():
            absentes.append(nom)
            continue
        t = pd.read_parquet(p, columns=["time_utc", "hs_m"])
        series[nom] = pd.Series(t.hs_m.to_numpy(dtype="float32"), index=pd.to_datetime(t.time_utc))
    if absentes:
        print(f"  ATTENTION : {len(absentes)} cellule(s) pas encore complète(s) sur les 30 ans "
              f"({', '.join(absentes[:4])}{'...' if len(absentes) > 4 else ''}) : classement PROVISOIRE.")
    cel = cel[cel.cellule_effective.isin(series)]
    manquants = sorted(set(pd.read_csv(fichier).troncon) - set(cel.troncon))
    if manquants:
        sys.exit(f"Aucune cellule complète pour le(s) tronçon(s) {manquants} : attendre la fin du téléchargement.")
    hs = pd.DataFrame(series).sort_index()
    return hs, cel.rename(columns={"cellule_effective": "cellule"})[["troncon", "frac", "cellule"]]


# --------------------------------------------------------------------------- exposition

def _positions(troncons: pd.DataFrame, cellules: pd.DataFrame, colonnes: list) -> tuple[np.ndarray, np.ndarray]:
    """Pour chaque heure de mer de la boucle : décalage (h depuis l'appareillage) et colonne de la cellule."""
    decalages, cols = [], []
    for r in troncons.itertuples():
        c = cellules[cellules.troncon == r.troncon]
        fracs, noms = c.frac.to_numpy(), list(c.cellule)
        for j in range(int(np.ceil(r.arr_h - r.dep_h))):           # une mesure par heure de mer
            h = r.dep_h + j
            f = (h - r.dep_h) / (r.arr_h - r.dep_h)
            decalages.append(int(np.floor(h)))
            cols.append(colonnes.index(noms[int(np.argmin(np.abs(fracs - f)))]))
    return np.array(decalages), np.array(cols)


def classer_semaines(hs: pd.DataFrame, cellules: pd.DataFrame, troncons: pd.DataFrame, cfg: Config,
                     heure_depart_utc: float = 17.0) -> pd.DataFrame:
    """Exposition de la boucle pour chaque jeudi couvert par les données ; triée de la pire à la meilleure."""
    hs_max, hs_conf = cfg.v("navire_meteo.hs_max_m"), cfg.v("navire_meteo.hs_confort_m")
    pas = hs.index.to_series().diff().dropna()
    if not (pas == pd.Timedelta(hours=1)).all():
        raise ValueError("Série horaire discontinue : relancer python -m src.data.fetch_climate --assembler")
    valeurs = hs.to_numpy(dtype="float32")
    decalages, cols = _positions(troncons, cellules, list(hs.columns))
    duree = int(np.ceil(troncons.arr_h.max()))                      # 158 h
    t_debut = hs.index[0]
    jeudis = pd.date_range(t_debut.normalize(), hs.index[-1].normalize(), freq="D")
    jeudis = jeudis[jeudis.day_of_week == JOUR_DEPART]
    lignes = []
    for j in jeudis:
        i0 = int((j + pd.Timedelta(hours=heure_depart_utc) - t_debut) / pd.Timedelta(hours=1))
        if i0 < 0 or i0 + duree >= len(valeurs):
            continue
        rencontre = valeurs[i0 + decalages, cols]                   # Hs rencontré, heure de mer par heure de mer
        bloc = valeurs[i0:i0 + duree + 1]
        jour_max = np.nanmax(bloc[: (len(bloc) // 24) * 24].reshape(-1, 24, bloc.shape[1]), axis=1)
        lignes.append({"depart": j.date().isoformat(),
                       "danger_h": int(np.nansum(rencontre > hs_max)),
                       "inconfort_h": int(np.nansum(rencontre > hs_conf)),
                       "hs_moyen_m": round(float(np.nanmean(rencontre)), 3),
                       "hs_max_rencontre_m": round(float(np.nanmax(rencontre)), 2),
                       "severite_m": round(float(np.nanmean(jour_max)), 3),
                       "pic_m": round(float(np.nanmax(bloc)), 2)})
    res = pd.DataFrame(lignes)
    if res.empty:
        raise ValueError("Aucune semaine complète dans les données")
    res = res.sort_values(["danger_h", "inconfort_h", "hs_moyen_m"], ascending=False).reset_index(drop=True)
    res.insert(0, "rang", res.index + 1)
    res["rang_severite"] = res.severite_m.rank(ascending=False, method="min").astype(int)
    res["rang_pic"] = res.pic_m.rank(ascending=False, method="min").astype(int)
    return res


def pire_semaine(racine: Path = RACINE, cfg: Config | None = None) -> pd.DataFrame:
    cfg = cfg or charger_config()
    hs, cellules = charger_cellules(racine)
    tr, heure = troncons_publies(racine)
    return classer_semaines(hs, cellules, tr, cfg, heure)


def main(argv=None, racine: Path = RACINE) -> int:
    ap = argparse.ArgumentParser(description="Pire semaine des 30 ans pour la boucle (étape E5c).")
    ap.add_argument("--top", type=int, default=10, help="nombre de semaines affichées (défaut : 10)")
    a = ap.parse_args(argv)
    res = pire_semaine(racine)
    sortie = Path(racine) / "resultats" / "e5c"
    sortie.mkdir(parents=True, exist_ok=True)
    res.to_csv(sortie / "pire_semaine_classement.csv", index=False)
    pire = res.iloc[0]
    (sortie / "pire_semaine.json").write_text(json.dumps(
        {"depart": pire.depart, "critere": "exposition de la boucle (danger_h, inconfort_h, hs_moyen_m)",
         **{k: (v.item() if hasattr(v, "item") else v) for k, v in pire.items() if k != "depart"}},
        indent=1, ensure_ascii=False), encoding="utf-8")
    pd.set_option("display.width", 200, "display.max_columns", 20)
    print(f"Semaines classées : {len(res)} (départs du jeudi, {res.depart.min()} au {res.depart.max()})")
    print("Critère : heures de mer au-delà de Hs_max, puis au-delà du seuil de confort, puis Hs moyen rencontré.\n")
    print(res.head(a.top).to_string(index=False))
    print(f"\nPire semaine pour la boucle : départ du jeudi {pire.depart} "
          f"({pire.danger_h} h au-delà de Hs_max, {pire.inconfort_h} h au-delà du seuil de confort, "
          f"Hs moyen rencontré {pire.hs_moyen_m:.2f} m).")
    print(f"Contrôle : elle est {pire.rang_severite}e au critère de sévérité moyenne et {pire.rang_pic}e au pic absolu.")
    print(f"Classement complet : resultats/e5c/pire_semaine_classement.csv")
    print(f"\nÉtape suivante (386 appels, ≈ 10 min ; AVANT fetch_climate ce jour-là) :\n"
          f"    python -m src.data.fetch_grid --semaine {pire.depart}")
    return 0


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    sys.exit(main())
