"""Étape E3 : calendrier climatique de la boucle (question Q-A, acte 1 « Préparer »).

Question Q-A
------------
Quelles semaines de l'année sont navigables, tronçon par tronçon ? La saison réelle
(départs du 4 juin au 8 octobre 2026, dernier retour le 15 octobre) est-elle bien placée ?

Données
-------
ERA5-Ocean (réanalyse des vagues de l'ECMWF, *European Centre for Medium-Range Weather
Forecasts*), 1996 à 2025, téléchargée en E1 (src/data/fetch_climate.py) :
    data/weather/era5_ocean_journalier_1996_2025.parquet   Hs maximal et moyen par jour UTC
    data/weather/cellules_troncons.csv                     cellules de chaque tronçon

Méthode (décisions D-E3-01 à D-E3-08 de docs/DECISIONS.md ; paramètres : config.yaml, climat)
-----------------------------------------------------------------------------------------------
1. Valeur d'un tronçon un jour donné : part de ses cellules de route où le Hs maximal
   journalier dépasse le seuil de confort (2,5 m, H). Chaque cellule compte autant (D-E3-01).
2. Semaine de l'année = (jour de l'année - 1) div 7 + 1, plafonnée à 52 (définition d'E1.0).
3. Par tronçon et par semaine, sur 30 ans : P(Hs > seuil), médiane et 90e centile de Hs,
   lissés sur 3 semaines (moyenne mobile centrée, circulaire, pondérée par les jours).
4. Intervalle de confiance à 95 % par rééchantillonnage des ANNÉES entières (bootstrap,
   5 000 tirages, graine 2026) : les mêmes années tirées pour les 6 tronçons, d'où un
   intervalle cohérent pour leur somme.
5. Somme des 6 probabilités = nombre attendu de tronçons en mer forte par croisière
   (règle de lecture d'E1.0) : meilleure et pire semaine, avec leur intervalle.
6. Navigable (D-E3-03) : P lissée au plus égale à la pire semaine de la saison réelle,
   tronçon par tronçon. Fenêtre de 19 semaines la plus calme (même durée que la saison)
   et sa stabilité par bootstrap : c'est la réponse à « la saison est-elle bien placée ? ».
7. Sensibilité du seuil de confort à plus ou moins 20 % (2,0 m et 3,0 m).
8. Contrôle : les 6 cellules d'E1.0 redonnent les chiffres de 00.11 (P par mois et
   contraste hiver / saison avec son intervalle) ; puis le contraste est recalculé avec la
   saison complète (4 juin au 15 octobre) pour dire de combien il bouge.

Lien avec le cours : aucun modèle de Recherche Opérationnelle ici. C'est la statistique
qui prépare les données des modèles : le Hs de saison par tronçon (hs_saison_troncons.csv)
remplacera la valeur provisoire carburant.hs_defaut_m de l'audit de l'horaire (PL, Q-C, E4).

Utilisation (PowerShell, à la racine du dépôt, environnement virtuel activé)
---------------------------------------------------------------------------
    python -m src.climate                     # tout : tableaux, figures, contrôle E1.0
    python -m src.climate --tirages 500       # essai rapide (intervalles moins précis)

Sorties : resultats/e3/ (CSV, figures PDF et PNG, resume_e3.md). Toutes les dates sont en UTC.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import RACINE, Config, charger_config
from src.data.reference import CELLULES_E10, CONTRASTE_E10, P_E10_MOIS, TRONCONS

N_SEMAINES = 52
NOMS = {"T1": "La Goulette → Palerme", "T2": "Palerme → Naples", "T3": "Naples → Livourne",
        "T4": "Livourne → Marseille", "T5": "Marseille → Barcelone", "T6": "Barcelone → La Goulette"}
ORDRE = list(TRONCONS)                       # T1 à T6
TOLERANCE_E10 = 0.1                          # points : arrondi des chiffres de 00.11


# =========================================================================== calendrier

def semaine_de(dates) -> np.ndarray:
    """Semaine 1 à 52 : jours 1 à 7 = semaine 1, etc. ; les jours 358 à 366 vont en semaine 52
    (8 ou 9 jours), pour avoir exactement 52 semaines chaque année (définition d'E1.0)."""
    jdla = pd.DatetimeIndex(dates).day_of_year.to_numpy()
    return np.minimum((jdla - 1) // 7 + 1, N_SEMAINES)


def mois_jour(dates) -> np.ndarray:
    """Code mois * 100 + jour (604 = 4 juin) : pour tester l'appartenance à une période de l'année."""
    d = pd.DatetimeIndex(dates)
    return d.month.to_numpy() * 100 + d.day.to_numpy()


def code(md: str) -> int:
    """« 06-04 » -> 604."""
    m, j = md.split("-")
    return int(m) * 100 + int(j)


def debut_semaine(w: int, annee: int = 2026) -> pd.Timestamp:
    """Premier jour de la semaine w (pour les étiquettes)."""
    return pd.Timestamp(f"{annee}-01-01") + pd.Timedelta(days=7 * (w - 1))


# =========================================================================== données

def charger_donnees(racine: Path = RACINE, cfg: Config | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fichier journalier d'E1 et cellules de route de chaque tronçon.

    Renvoie (jour, cellules) : jour = cellule, lat, lon, date, hs_max_m, hs_moy_m ;
    cellules = troncon, cellule (cellules de la route seulement : celles qui ont une position frac).
    """
    cfg = cfg or charger_config()
    a0, a1 = cfg.v("climat.annees")
    meteo = Path(racine) / "data" / "weather"
    f_jour = meteo / f"era5_ocean_journalier_{a0}_{a1}.parquet"
    f_cel = meteo / "cellules_troncons.csv"
    for f in (f_jour, f_cel):
        if not f.exists():
            sys.exit(f"Fichier absent : {f.relative_to(racine)}. Il est produit en E1 par "
                     "python -m src.data.fetch_climate (puis --assembler).")
    jour = pd.read_parquet(f_jour)
    jour["date"] = pd.to_datetime(jour["date"])
    jour = jour[(jour.date.dt.year >= a0) & (jour.date.dt.year <= a1)]
    cel = pd.read_csv(f_cel)
    cel = cel[cel.frac.notna() & cel.cellule_effective.notna() & (cel.cellule_effective != "")]
    cel = cel.rename(columns={"cellule_effective": "cellule"})[["troncon", "cellule"]].drop_duplicates()
    absentes = sorted(set(cel.cellule) - set(jour.cellule))
    if absentes:
        sys.exit(f"Cellules de route absentes du fichier journalier : {absentes}. "
                 "Relancer python -m src.data.fetch_climate --assembler.")
    manquants = sorted(set(ORDRE) - set(cel.troncon))
    if manquants:
        sys.exit(f"Aucune cellule de route pour {manquants} dans cellules_troncons.csv.")
    return jour, cel


def jours_troncons(jour: pd.DataFrame, cellules: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par (tronçon, cellule, jour) : une cellule partagée par deux tronçons voisins
    compte pour chacun des deux."""
    long = cellules.merge(jour[["cellule", "date", "hs_max_m", "hs_moy_m"]], on="cellule")
    long = long.dropna(subset=["hs_max_m"]).reset_index(drop=True)
    long["annee"] = long.date.dt.year
    long["semaine"] = semaine_de(long.date)
    return long


def jours_e10(jour: pd.DataFrame) -> pd.DataFrame:
    """Les 6 cellules du test E1.0 (cellule renvoyée par l'interface : lat, lon), une par tronçon."""
    morceaux = []
    for t, (la, lo) in CELLULES_E10.items():
        s = jour[(jour.lat == la) & (jour.lon == lo)]
        if s.empty:
            sys.exit(f"Cellule E1.0 de {t} ({la} ; {lo}) absente du fichier journalier.")
        morceaux.append(s.assign(troncon=t))
    long = pd.concat(morceaux, ignore_index=True).dropna(subset=["hs_max_m"])
    long["annee"] = long.date.dt.year
    long["semaine"] = semaine_de(long.date)
    return long


# =========================================================================== comptes et lissage

@dataclass
class Comptes:
    """Jours-cellules au-delà du seuil (S) et observés (N), par tronçon, année et semaine."""
    troncons: list
    annees: np.ndarray
    S: np.ndarray            # (T, A, 52)
    N: np.ndarray            # (T, A, 52)


def compter(long: pd.DataFrame, seuil: float) -> Comptes:
    annees = np.sort(long.annee.unique())
    ia = {a: i for i, a in enumerate(annees)}
    S = np.zeros((len(ORDRE), len(annees), N_SEMAINES))
    N = np.zeros_like(S)
    g = (long.assign(dep=long.hs_max_m > seuil)
             .groupby(["troncon", "annee", "semaine"]).dep.agg(["sum", "count"]).reset_index())
    it = np.array([ORDRE.index(t) for t in g.troncon])
    ja = np.array([ia[a] for a in g.annee])
    jw = g.semaine.to_numpy() - 1
    S[it, ja, jw] = g["sum"].to_numpy()
    N[it, ja, jw] = g["count"].to_numpy()
    return Comptes(ORDRE, annees, S, N)


def lisser(X: np.ndarray, largeur: int) -> np.ndarray:
    """Somme glissante centrée sur `largeur` semaines (impaire), circulaire sur le dernier axe.
    Appliquée aux comptes S et N, elle donne une moyenne mobile pondérée par les jours."""
    if largeur % 2 != 1:
        raise ValueError("La largeur du lissage doit être impaire (fenêtre centrée).")
    h = largeur // 2
    return sum(np.roll(X, k, axis=-1) for k in range(-h, h + 1))


def probabilites(c: Comptes, largeur: int = 1) -> np.ndarray:
    """P(Hs > seuil) en %, (T, 52), sur toutes les années ; largeur 1 = sans lissage."""
    S, N = lisser(c.S, largeur).sum(axis=1), lisser(c.N, largeur).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return 100 * S / N


def poids_bootstrap(n_annees: int, tirages: int, graine: int) -> np.ndarray:
    """(tirages, A) : nombre de fois où chaque année est tirée (tirage avec remise de A années)."""
    rng = np.random.default_rng(graine)
    idx = rng.integers(0, n_annees, size=(tirages, n_annees))
    W = np.zeros((tirages, n_annees))
    np.add.at(W, (np.repeat(np.arange(tirages), n_annees), idx.ravel()), 1)
    return W


def probabilites_bootstrap(c: Comptes, largeur: int, W: np.ndarray) -> np.ndarray:
    """(T, tirages, 52) : P lissée (%) pour chaque tirage d'années (mêmes années pour tous les tronçons)."""
    Ss, Ns = lisser(c.S, largeur), lisser(c.N, largeur)
    with np.errstate(invalid="ignore", divide="ignore"):
        return 100 * np.einsum("ba,taw->tbw", W, Ss) / np.einsum("ba,taw->tbw", W, Ns)


def centiles(niveau: float) -> list[float]:
    q = round(100 * (1 - niveau) / 2, 10)
    return [q, 100 - q]


# =========================================================================== statistiques par semaine

def quantiles_lisses(long: pd.DataFrame, largeur: int) -> pd.DataFrame:
    """Médiane et 90e centile du Hs maximal journalier, par tronçon et semaine, sur la fenêtre
    de `largeur` semaines centrée (circulaire), toutes cellules et années confondues."""
    h = largeur // 2
    lignes = []
    for t in ORDRE:
        d = long[long.troncon == t]
        par_sem = {w: g.to_numpy() for w, g in d.groupby("semaine").hs_max_m}
        for w in range(1, N_SEMAINES + 1):
            voisins = [((w - 1 + k) % N_SEMAINES) + 1 for k in range(-h, h + 1)]
            v = np.concatenate([par_sem.get(x, np.array([])) for x in voisins])
            lignes.append({"troncon": t, "semaine": w,
                           "mediane_m": float(np.median(v)) if len(v) else np.nan,
                           "p90_m": float(np.quantile(v, 0.90)) if len(v) else np.nan})
    return pd.DataFrame(lignes)


def navigabilite(P: np.ndarray, semaines_saison: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """Règle D-E3-03 : navigable si P <= niveau de la pire semaine de la saison, tronçon par tronçon.
    Renvoie (navigable (T, 52) booléen, niveau (T,))."""
    s0, s1 = semaines_saison
    niveau = np.nanmax(P[:, s0 - 1:s1], axis=1)
    return P <= niveau[:, None] + 1e-9, niveau


def fenetre_navigable(nav: np.ndarray, semaines_saison: tuple[int, int]) -> tuple[int, int]:
    """Plus longue suite de semaines navigables sur les 6 tronçons qui contient la saison
    (on l'étend avant et après tant que toutes les semaines restent navigables)."""
    tous = nav.all(axis=0)
    s0, s1 = semaines_saison
    a, b = s0, s1
    while a > 1 and tous[a - 2]:
        a -= 1
    while b < N_SEMAINES and tous[b]:
        b += 1
    return a, b


def fenetre_la_plus_calme(total: np.ndarray, longueur: int) -> np.ndarray:
    """Début (1 à 52) de la fenêtre circulaire de `longueur` semaines de plus petit total moyen.
    total : (52,) ou (tirages, 52). Renvoie un entier ou un tableau d'entiers."""
    t = np.atleast_2d(total)
    moyennes = lisser_avant(t, longueur) / longueur
    debuts = np.argmin(moyennes, axis=-1) + 1
    return debuts[0] if np.ndim(total) == 1 else debuts


def lisser_avant(X: np.ndarray, longueur: int) -> np.ndarray:
    """Somme des semaines w à w + longueur - 1 (circulaire), rangée à la semaine w."""
    return sum(np.roll(X, -k, axis=-1) for k in range(longueur))


# =========================================================================== contraste (méthode d'E1.0)

def contraste(long: pd.DataFrame, seuil: float, debut: str, fin: str, mois_hiver, tirages: int,
              graine: int, niveau: float = 0.95) -> pd.DataFrame:
    """Écart hiver (décembre à février) moins saison réelle de P(Hs > seuil), par tronçon, avec un
    intervalle de confiance par rééchantillonnage des années. Même calcul, même ordre des tirages
    que scripts/test_signal_climat.py (E1.0) : avec les cellules d'E1.0 et la saison du
    4 juin au 8 octobre, il redonne 00.11. `long` peut avoir plusieurs cellules par tronçon."""
    rng = np.random.default_rng(graine)
    md = mois_jour(long.date)
    d0 = long.assign(depasse=long.hs_max_m > seuil, mois=long.date.dt.month,
                     saison=(md >= code(debut)) & (md <= code(fin)))
    lignes = []
    for t in ORDRE:
        d = d0[d0.troncon == t]
        hiver = d[d.mois.isin(mois_hiver)].groupby("annee").depasse.agg(["sum", "count"])
        saison = d[d.saison].groupby("annee").depasse.agg(["sum", "count"])
        annees = hiver.index.intersection(saison.index).to_numpy()
        h, s = hiver.loc[annees], saison.loc[annees]
        p_h = 100 * h["sum"].sum() / h["count"].sum()
        p_s = 100 * s["sum"].sum() / s["count"].sum()
        tir = rng.integers(0, len(annees), size=(tirages, len(annees)))
        hs, hc = h["sum"].to_numpy()[tir].sum(1), h["count"].to_numpy()[tir].sum(1)
        ss, sc = s["sum"].to_numpy()[tir].sum(1), s["count"].to_numpy()[tir].sum(1)
        bas, haut = np.percentile(100 * (hs / hc - ss / sc), centiles(niveau))
        lignes.append({"troncon": t, "nom": NOMS[t], "p_hiver_pct": p_h, "p_saison_pct": p_s,
                       "ecart_pts": p_h - p_s, "ic_bas": bas, "ic_haut": haut,
                       "rapport": p_h / p_s if p_s > 0 else np.inf})
    return pd.DataFrame(lignes)


def controle_e10(e10: pd.DataFrame, cfg: Config) -> dict:
    """Retrouver 00.11 avec les 6 cellules d'E1.0 : P par mois et contraste (4 juin au 8 octobre)."""
    seuil = cfg.v("navire_meteo.hs_confort_m")
    b, sai = cfg.v("climat.bootstrap"), cfg.v("climat.saison")
    p = (e10.assign(m=e10.date.dt.month).groupby(["troncon", "m"]).hs_max_m
             .apply(lambda s: 100 * (s > seuil).mean()).unstack())
    mois = pd.DataFrame([{"troncon": t, "mois": m, "p_e3": p.loc[t, m], "p_00_11": P_E10_MOIS[t][m - 1]}
                         for t in ORDRE for m in range(1, 13)])
    mois["ecart"] = (mois.p_e3.round(1) - mois.p_00_11).round(1)
    c = contraste(e10, seuil, sai["debut"], sai["fin_e10"], cfg.v("climat.mois_hiver"),
                  b["tirages"], b["graine"], b["niveau"])
    ref = pd.DataFrame(CONTRASTE_E10, index=["p_hiver_pct", "p_saison_pct", "ecart_pts", "ic_bas",
                                             "ic_haut"]).T
    ecarts = (c.set_index("troncon")[ref.columns].round(1) - ref).round(1)
    return {"mois": mois, "contraste": c, "ecarts_contraste": ecarts,
            "ecart_max_mois": float(mois.ecart.abs().max()),
            "ecart_max_contraste": float(ecarts.abs().to_numpy().max())}


# =========================================================================== analyse complète

@dataclass
class Resultats:
    seuil: float
    semaines: pd.DataFrame           # tronçon x semaine
    total: pd.DataFrame              # semaine : somme des 6 P, intervalle
    niveau_saison: dict              # tronçon -> niveau de la pire semaine de saison (%)
    fenetre_nav: tuple               # semaines navigables contiguës autour de la saison
    meilleure: dict
    pire: dict
    fenetre_calme: dict              # fenêtre de 19 semaines la plus calme et sa stabilité


def analyser(long: pd.DataFrame, cfg: Config, seuil: float | None = None,
             tirages: int | None = None, avec_quantiles: bool = True) -> Resultats:
    """Calendrier 52 semaines x 6 tronçons pour un seuil donné (défaut : hs_confort_m)."""
    seuil = cfg.v("navire_meteo.hs_confort_m") if seuil is None else seuil
    larg = cfg.v("climat.lissage_semaines")
    b = cfg.v("climat.bootstrap")
    tirages = tirages or b["tirages"]
    s0, s1 = cfg.v("climat.saison")["semaines"]
    c = compter(long, seuil)
    P_brut, P = probabilites(c, 1), probabilites(c, larg)
    W = poids_bootstrap(len(c.annees), tirages, b["graine"])
    Pb = probabilites_bootstrap(c, larg, W)                       # (T, B, 52)
    q = centiles(b["niveau"])
    ic = np.percentile(Pb, q, axis=1)                             # (2, T, 52)
    nav, niveau = navigabilite(P, (s0, s1))
    lignes = []
    for i, t in enumerate(ORDRE):
        for w in range(1, N_SEMAINES + 1):
            lignes.append({"troncon": t, "nom": NOMS[t], "semaine": w,
                           "debut": debut_semaine(w).strftime("%d/%m"),
                           "p_brut_pct": P_brut[i, w - 1], "p_pct": P[i, w - 1],
                           "ic_bas": ic[0, i, w - 1], "ic_haut": ic[1, i, w - 1],
                           "jours_cellules": int(c.N[i, :, w - 1].sum()),
                           "saison": s0 <= w <= s1, "navigable": bool(nav[i, w - 1])})
    sem = pd.DataFrame(lignes)
    if avec_quantiles:
        sem = sem.merge(quantiles_lisses(long, larg), on=["troncon", "semaine"])
    tot, tot_b = P.sum(axis=0) / 100, Pb.sum(axis=0) / 100      # tronçons en mer forte par croisière
    ic_tot = np.percentile(tot_b, q, axis=0)
    total = pd.DataFrame({"semaine": range(1, N_SEMAINES + 1),
                          "debut": [debut_semaine(w).strftime("%d/%m") for w in range(1, N_SEMAINES + 1)],
                          "troncons_mer_forte": tot, "ic_bas": ic_tot[0], "ic_haut": ic_tot[1],
                          "saison": [s0 <= w <= s1 for w in range(1, N_SEMAINES + 1)],
                          "navigable_6": nav.all(axis=0)})
    wm, wp = int(np.argmin(tot)) + 1, int(np.argmax(tot)) + 1
    rang_m = (tot_b.argmin(axis=1) + 1)
    L = s1 - s0 + 1
    debut_calme = int(fenetre_la_plus_calme(tot, L))
    debuts_b = fenetre_la_plus_calme(tot_b, L)
    moy = lisser_avant(np.atleast_2d(tot), L)[0] / L
    return Resultats(
        seuil=seuil, semaines=sem, total=total,
        niveau_saison={t: float(niveau[i]) for i, t in enumerate(ORDRE)},
        fenetre_nav=fenetre_navigable(nav, (s0, s1)),
        meilleure={"semaine": wm, "debut": debut_semaine(wm).strftime("%d/%m"), "valeur": float(tot[wm - 1]),
                   "ic": (float(ic_tot[0, wm - 1]), float(ic_tot[1, wm - 1])),
                   "part_tirages_en_saison": float(np.mean((rang_m >= s0) & (rang_m <= s1)))},
        pire={"semaine": wp, "debut": debut_semaine(wp).strftime("%d/%m"), "valeur": float(tot[wp - 1]),
              "ic": (float(ic_tot[0, wp - 1]), float(ic_tot[1, wp - 1]))},
        fenetre_calme={"longueur": L, "debut": debut_calme, "fin": (debut_calme + L - 2) % N_SEMAINES + 1,
                       "moyenne": float(moy[debut_calme - 1]), "moyenne_saison": float(moy[s0 - 1]),
                       "part_tirages_saison": float(np.mean(debuts_b == s0)),
                       "debuts_ic": tuple(int(x) for x in np.percentile(debuts_b, q, method="nearest")),
                       "debut_le_plus_frequent": int(np.bincount(debuts_b).argmax())},
    )


def sensibilite(long: pd.DataFrame, cfg: Config, tirages: int | None = None) -> pd.DataFrame:
    """Seuil de confort à -20 %, 0, +20 % : ce qui change dans les conclusions de Q-A."""
    s = cfg.v("navire_meteo.hs_confort_m")
    e = cfg.v("climat.sensibilite_seuil")
    s0, s1 = cfg.v("climat.saison")["semaines"]
    lignes = []
    for seuil in (round(s * (1 - e), 2), s, round(s * (1 + e), 2)):
        r = analyser(long, cfg, seuil, tirages, avec_quantiles=False)
        t = r.total
        hiver = t[t.semaine.isin(list(range(1, 9)) + list(range(49, 53)))].troncons_mer_forte.mean()
        lignes.append({
            "seuil_m": seuil,
            "saison_moyenne": t[t.saison].troncons_mer_forte.mean(),
            "hiver_moyenne": hiver,
            "meilleure_semaine": r.meilleure["semaine"], "meilleure_valeur": r.meilleure["valeur"],
            "pire_semaine": r.pire["semaine"], "pire_valeur": r.pire["valeur"],
            "fenetre_navigable": f"{r.fenetre_nav[0]} à {r.fenetre_nav[1]}",
            "semaines_navigables_hors_saison": int((t.navigable_6 & ~t.saison).sum()),
            "fenetre_calme": f"{r.fenetre_calme['debut']} à {r.fenetre_calme['fin']}",
            "decalage_fenetre_calme": r.fenetre_calme["debut"] - s0,
            "part_tirages_saison": r.fenetre_calme["part_tirages_saison"],
        })
    return pd.DataFrame(lignes)


def hs_saison_troncons(long: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Hs de la saison réelle (4 juin au 15 octobre) par tronçon, pour l'audit de l'horaire (Q-C, E4) :
    moyenne et centiles du Hs MOYEN journalier (la mer typique d'une traversée), et rappel du Hs maximal."""
    sai = cfg.v("climat.saison")
    md = mois_jour(long.date)
    d = long[(md >= code(sai["debut"])) & (md <= code(sai["fin"]))]
    g = d.groupby("troncon")
    res = pd.DataFrame({"hs_moy_moyenne_m": g.hs_moy_m.mean(), "hs_moy_mediane_m": g.hs_moy_m.median(),
                        "hs_moy_p90_m": g.hs_moy_m.quantile(0.9), "hs_max_p90_m": g.hs_max_m.quantile(0.9),
                        "n_cellules": g.cellule.nunique(), "jours_cellules": g.size()}).reindex(ORDRE)
    return res.reset_index()


# =========================================================================== figures (noir et blanc)

CLASSES = [0, 2, 5, 10, 20, 30, 100]                       # % des jours
GRIS = ["#ffffff", "#e3e3e3", "#c2c2c2", "#969696", "#5e5e5e", "#262626"]


def _style():
    import matplotlib
    matplotlib.use("Agg")                                   # sans fenêtre (Windows, tests)
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "serif", "font.serif": ["DejaVu Serif"], "font.size": 8,
                         "axes.edgecolor": "black", "axes.labelcolor": "black", "text.color": "black",
                         "xtick.color": "black", "ytick.color": "black", "pdf.fonttype": 42})
    return plt


def _mois_sur_axe(ax):
    """Étiquettes des mois au-dessus de la heatmap, à la semaine du 1er de chaque mois."""
    noms = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
    pos = [semaine_de([pd.Timestamp(f"2026-{m:02d}-01")])[0] for m in range(1, 13)]
    ax2 = ax.secondary_xaxis("top")
    ax2.set_xticks(pos)
    ax2.set_xticklabels(noms)
    ax2.tick_params(length=2)


def figure_heatmap(r: Resultats, cfg: Config, base: Path) -> list[Path]:
    """Heatmap 52 semaines x 6 tronçons de P(Hs > seuil) lissée, en niveaux de gris ;
    saison réelle encadrée ; semaines navigables hors saison marquées d'un cercle."""
    plt = _style()
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.patches import Rectangle
    s0, s1 = cfg.v("climat.saison")["semaines"]
    P = r.semaines.pivot(index="troncon", columns="semaine", values="p_pct").reindex(ORDRE).to_numpy()
    nav = r.semaines.pivot(index="troncon", columns="semaine", values="navigable").reindex(ORDRE).to_numpy()
    fig, ax = plt.subplots(figsize=(10, 3.6))
    cmap, norm = ListedColormap(GRIS), BoundaryNorm(CLASSES, len(GRIS))
    im = ax.imshow(P, aspect="auto", cmap=cmap, norm=norm, interpolation="nearest",
                   extent=(0.5, N_SEMAINES + 0.5, len(ORDRE) + 0.5, 0.5))
    for y in np.arange(1.5, len(ORDRE), 1):                  # séparation des tronçons
        ax.axhline(y, color="white", lw=0.6)
    ax.add_patch(Rectangle((s0 - 0.5, 0.5), s1 - s0 + 1, len(ORDRE), fill=False, lw=2.2, ec="black"))
    yy, xx = np.nonzero(nav)
    hors = (xx + 1 < s0) | (xx + 1 > s1)
    ax.scatter(xx[hors] + 1, yy[hors] + 1, s=9, facecolors="none", edgecolors="black", lw=0.7)
    ax.set_yticks(range(1, len(ORDRE) + 1))
    ax.set_yticklabels([f"{t}  {NOMS[t]}" for t in ORDRE])
    ax.set_xticks([1] + list(range(4, N_SEMAINES + 1, 4)))
    ax.set_xlabel("Semaine de l'année (1 à 52)")
    _mois_sur_axe(ax)
    cb = fig.colorbar(im, ax=ax, ticks=CLASSES[:-1] + [100], fraction=0.025, pad=0.01)
    cb.ax.set_yticklabels(["0", "2", "5", "10", "20", "30", "100"])
    cb.set_label(f"P(Hs > {r.seuil:g} m), % des jours", fontsize=7)
    fig.text(0.01, 0.01, f"Cadre noir : saison réelle 2026 (semaines {s0} à {s1}, 4 juin – 15 oct.).  "
             f"○ : semaine hors saison navigable (pas plus agitée que la pire semaine de la saison).\n"
             f"ERA5-Ocean 1996–2025, part du tronçon au-delà du seuil, lissage sur 3 semaines.",
             fontsize=6.5)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    return _enregistrer(fig, plt, base)


def figure_total(r: Resultats, cfg: Config, base: Path) -> list[Path]:
    """Nombre attendu de tronçons en mer forte par croisière, semaine par semaine, avec l'intervalle."""
    plt = _style()
    s0, s1 = cfg.v("climat.saison")["semaines"]
    t = r.total
    fig, ax = plt.subplots(figsize=(10, 2.9))
    ax.axvspan(s0 - 0.5, s1 + 0.5, facecolor="none", edgecolor="#9a9a9a", hatch="////", lw=0,
               label=f"saison réelle 2026 (semaines {s0} à {s1})")
    ax.fill_between(t.semaine, t.ic_bas, t.ic_haut, color="#bdbdbd", lw=0, label="intervalle à 95 % (années rééchantillonnées)")
    ax.plot(t.semaine, t.troncons_mer_forte, color="black", lw=1.4, label="lissé sur 3 semaines")
    haut = float(t.ic_haut.max())
    for d, m, dy in ((r.meilleure, "o", 8), (r.pire, "s", -14)):
        ax.plot(d["semaine"], d["valeur"], m, ms=5, mfc="white", mec="black")
        ax.annotate(f"S{d['semaine']} : {fr(d['valeur'], 2)} [{fr(d['ic'][0], 2)} ; {fr(d['ic'][1], 2)}]",
                    (d["semaine"], d["valeur"]), xytext=(8, dy), textcoords="offset points", fontsize=7)
    ax.set_xlim(0.5, N_SEMAINES + 0.5)
    ax.set_ylim(0, haut * 1.08)
    ax.set_xticks([1] + list(range(4, N_SEMAINES + 1, 4)))
    ax.set_xlabel("Semaine de l'année")
    ax.set_ylabel("tronçons en mer forte\npar croisière")
    _mois_sur_axe(ax)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=7, frameon=False)
    fig.tight_layout()
    return _enregistrer(fig, plt, base)


def _enregistrer(fig, plt, base: Path) -> list[Path]:
    base.parent.mkdir(parents=True, exist_ok=True)
    fichiers = [base.with_suffix(".pdf"), base.with_suffix(".png")]
    fig.savefig(fichiers[0])
    fig.savefig(fichiers[1], dpi=200)
    plt.close(fig)
    return fichiers


# =========================================================================== sorties

def fr(x: float, n: int = 1) -> str:
    """Nombre à la française (virgule décimale)."""
    return f"{x:.{n}f}".replace(".", ",")


def resume(r: Resultats, sens: pd.DataFrame, ctrl: dict, cont: dict, hs: pd.DataFrame, cfg: Config) -> str:
    s0, s1 = cfg.v("climat.saison")["semaines"]
    fc = r.fenetre_calme
    L = [f"# Étape E3 : calendrier climatique (Q-A)", "",
         f"Seuil de confort {fr(r.seuil)} m ; ERA5-Ocean 1996–2025 ; part du tronçon (D-E3-01) ; "
         f"lissage sur 3 semaines ; intervalles à 95 % par rééchantillonnage des années.", "",
         "## Contrôle E1.0 (00.11)", "",
         f"- P par mois, 6 cellules d'E1.0 : écart maximal **{fr(ctrl['ecart_max_mois'])} point(s)**.",
         f"- Contraste hiver / saison (4 juin – 8 oct.) et intervalle : écart maximal "
         f"**{fr(ctrl['ecart_max_contraste'])} point(s)**.", "",
         "## Contraste hiver / saison réelle", "",
         "| Tronçon | E1.0, 4 juin–8 oct. | E1.0, 4 juin–15 oct. | Part du tronçon, 4 juin–15 oct. |",
         "|---|---|---|---|"]
    a, b, c = (cont[k].set_index("troncon") for k in ("e10_8oct", "e10_15oct", "troncon_15oct"))
    for t in ORDRE:
        L.append(f"| {t} {NOMS[t]} | " + " | ".join(
            f"{fr(x.loc[t, 'ecart_pts'])} [{fr(x.loc[t, 'ic_bas'])} ; {fr(x.loc[t, 'ic_haut'])}] "
            f"(saison {fr(x.loc[t, 'p_saison_pct'])} %)" for x in (a, b, c)) + " |")
    L += ["", "## Calendrier", "",
          f"- Meilleure semaine : **S{r.meilleure['semaine']}** (à partir du {r.meilleure['debut']}) : "
          f"{fr(r.meilleure['valeur'], 2)} tronçon en mer forte par croisière "
          f"[{fr(r.meilleure['ic'][0], 2)} ; {fr(r.meilleure['ic'][1], 2)}].",
          f"- Pire semaine : **S{r.pire['semaine']}** (à partir du {r.pire['debut']}) : "
          f"{fr(r.pire['valeur'], 2)} [{fr(r.pire['ic'][0], 2)} ; {fr(r.pire['ic'][1], 2)}].",
          f"- Saison réelle (S{s0} à S{s1}) : {fr(r.total[r.total.saison].troncons_mer_forte.mean(), 2)} "
          f"tronçon en moyenne ; de {fr(r.total[r.total.saison].troncons_mer_forte.min(), 2)} à "
          f"{fr(r.total[r.total.saison].troncons_mer_forte.max(), 2)}.",
          f"- Semaines navigables sur les 6 tronçons, d'un seul tenant autour de la saison : "
          f"**S{r.fenetre_nav[0]} à S{r.fenetre_nav[1]}**.",
          f"- Fenêtre de {fc['longueur']} semaines la plus calme : **S{fc['debut']} à S{fc['fin']}** "
          f"(moyenne {fr(fc['moyenne'], 3)} contre {fr(fc['moyenne_saison'], 3)} pour la saison réelle) ; "
          f"début retrouvé en S{s0} dans {fr(100 * fc['part_tirages_saison'], 0)} % des tirages ; "
          f"intervalle du début : S{fc['debuts_ic'][0]} à S{fc['debuts_ic'][1]}.", "",
          "## Niveau de la pire semaine de saison, par tronçon (règle « navigable », D-E3-03)", ""]
    L += [f"- {t} {NOMS[t]} : {fr(v)} %" for t, v in r.niveau_saison.items()]
    L += ["", "## Sensibilité du seuil (± 20 %)", "", tableau_md(sens, 3), "",
          "## Hs de saison par tronçon (pour Q-C, E4)", "", tableau_md(hs, 2), ""]
    return "\n".join(L)


def tableau_md(df: pd.DataFrame, n: int) -> str:
    """Tableau Markdown simple, nombres à la française (sans dépendance supplémentaire)."""
    def cel(x):
        if isinstance(x, (bool, np.bool_)):
            return "oui" if x else "non"
        if isinstance(x, (float, np.floating)):
            return fr(float(x), n)
        return str(x)
    lignes = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    lignes += ["| " + " | ".join(cel(x) for x in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(lignes)


def executer(racine: Path = RACINE, cfg: Config | None = None, tirages: int | None = None,
             figures: bool = True, verbeux: bool = True) -> dict:
    """Chaîne complète d'E3 ; écrit resultats/e3/ et renvoie les principaux objets (tests)."""
    cfg = cfg or charger_config()
    racine = Path(racine)
    jour, cel = charger_donnees(racine, cfg)
    long, e10 = jours_troncons(jour, cel), jours_e10(jour)
    seuil, b, sai = cfg.v("navire_meteo.hs_confort_m"), cfg.v("climat.bootstrap"), cfg.v("climat.saison")
    hiver = cfg.v("climat.mois_hiver")
    ctrl = controle_e10(e10, cfg)
    cont = {"e10_8oct": ctrl["contraste"],
            "e10_15oct": contraste(e10, seuil, sai["debut"], sai["fin"], hiver, b["tirages"], b["graine"], b["niveau"]),
            "troncon_15oct": contraste(long, seuil, sai["debut"], sai["fin"], hiver, b["tirages"], b["graine"], b["niveau"])}
    r = analyser(long, cfg, tirages=tirages)
    sens = sensibilite(long, cfg, tirages)
    hs = hs_saison_troncons(long, cfg)
    out = racine / "resultats" / "e3"
    out.mkdir(parents=True, exist_ok=True)
    opt = {"index": False, "float_format": "%.4f"}
    r.semaines.to_csv(out / "climat_semaines.csv", **opt)
    r.total.to_csv(out / "climat_total.csv", **opt)
    sens.to_csv(out / "sensibilite_seuil.csv", **opt)
    ctrl["mois"].to_csv(out / "controle_e10_mois.csv", **opt)
    pd.concat([v.assign(variante=k) for k, v in cont.items()]).to_csv(out / "contraste_saison.csv", **opt)
    hs.to_csv(out / "hs_saison_troncons.csv", **opt)
    fichiers = []
    if figures:
        fichiers += figure_heatmap(r, cfg, out / "heatmap_q_a")
        fichiers += figure_total(r, cfg, out / "troncons_mer_forte")
    texte = resume(r, sens, ctrl, cont, hs, cfg)
    (out / "resume_e3.md").write_text(texte, encoding="utf-8")
    if verbeux:
        print(texte)
        print(f"\nFichiers : {out.relative_to(racine)}/ (climat_semaines.csv, climat_total.csv, "
              f"sensibilite_seuil.csv, contraste_saison.csv, controle_e10_mois.csv, hs_saison_troncons.csv"
              + (", heatmap_q_a.pdf/.png, troncons_mer_forte.pdf/.png" if figures else "") + ", resume_e3.md)")
        ok = ctrl["ecart_max_mois"] <= TOLERANCE_E10 + 1e-9 and ctrl["ecart_max_contraste"] <= TOLERANCE_E10 + 1e-9
        print("Contrôle E1.0 : " + ("RÉUSSI (00.11 retrouvé à l'arrondi près)." if ok
                                    else "À SIGNALER : écart avec 00.11 au-delà de 0,1 point."))
    return {"resultats": r, "sensibilite": sens, "controle": ctrl, "contraste": cont, "hs_saison": hs,
            "figures": fichiers, "resume": texte}


def main(argv=None, racine: Path = RACINE) -> int:
    ap = argparse.ArgumentParser(description="Calendrier climatique 52 semaines x 6 tronçons (étape E3, Q-A).")
    ap.add_argument("--tirages", type=int, default=None, help="tirages du bootstrap (défaut : config.yaml, 5 000)")
    ap.add_argument("--sans-figures", action="store_true", help="ne produit pas les figures")
    a = ap.parse_args(argv)
    executer(racine, tirages=a.tirages, figures=not a.sans_figures)
    return 0


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    sys.exit(main())
