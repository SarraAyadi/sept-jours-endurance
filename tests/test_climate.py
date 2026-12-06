"""Tests de src/climate.py (étape E3, Q-A) sur des données synthétiques (aucun accès réseau).

Les résultats attendus sont calculés à la main (en commentaire) ou par un second calcul
indépendant (le script d'E1.0, scripts/test_signal_climat.py).

Lancement : python -m pytest tests/test_climate.py -q
"""
import importlib.util
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import numpy as np
import pandas as pd
import pytest

from src import climate as cl
from src.config import charger_config
from src.data.reference import CELLULES_E10, P_E10_MOIS

A0, A1 = 2001, 2010          # 10 années non bissextiles sauf 2004 et 2008


# --------------------------------------------------------------------------- fabrique de données

def ecrire_depot(racine: Path, a0: int, a1: int, hs_par_cellule, cellules: list[dict]) -> None:
    """Écrit data/weather/era5_ocean_journalier_<a0>_<a1>.parquet et cellules_troncons.csv.

    hs_par_cellule : {nom : fonction(dates) -> Hs maximal journalier} ; cellules : lignes du CSV,
    avec les clés troncon, nom, frac (None = cellule ajoutée seulement pour E1.0), lat, lon."""
    meteo = racine / "data" / "weather"
    meteo.mkdir(parents=True, exist_ok=True)
    dates = pd.date_range(f"{a0}-01-01", f"{a1}-12-31", freq="D")
    morceaux, vues = [], set()
    for c in cellules:
        if c["nom"] in vues:
            continue
        vues.add(c["nom"])
        hs = np.asarray(hs_par_cellule[c["nom"]](dates), dtype=float)
        morceaux.append(pd.DataFrame({"cellule": c["nom"], "lat": c["lat"], "lon": c["lon"], "date": dates,
                                      "hs_max_m": hs, "hs_moy_m": 0.6 * hs, "n_heures": 24}))
    pd.concat(morceaux).to_parquet(meteo / f"era5_ocean_journalier_{a0}_{a1}.parquet", index=False)
    pd.DataFrame([{"troncon": c["troncon"], "k": 0 if c["frac"] is not None else -1, "frac": c["frac"],
                   "origine": "route" if c["frac"] is not None else "E1.0", "cellule_demandee": c["nom"],
                   "cellule_effective": c["nom"], "cellule_renvoyee": f"{c['lat']};{c['lon']}",
                   "statut": "active"} for c in cellules]).to_csv(meteo / "cellules_troncons.csv", index=False)


def cellules_simples() -> list[dict]:
    """Une cellule par tronçon, la cellule d'E1.0 (sur la route), comme pour le contrôle."""
    return [{"troncon": t, "nom": f"c{t}", "frac": 0.5, "lat": la, "lon": lo} for t, (la, lo) in CELLULES_E10.items()]


def saisonnier(amplitude: float, graine: int):
    """Hs maximal journalier synthétique : fort en hiver, calme en été, plus du bruit."""
    def f(dates):
        rng = np.random.default_rng(graine)
        j = pd.DatetimeIndex(dates).day_of_year.to_numpy()
        return 1.4 + amplitude * np.cos(2 * np.pi * (j - 20) / 365.25) + rng.gamma(2.0, 0.35, len(j))
    return f


@pytest.fixture()
def cfg():
    return charger_config().avec({"climat.annees": [A0, A1]})


@pytest.fixture()
def depot(tmp_path):
    """Dépôt synthétique réaliste : 2 cellules de route par tronçon (dont celle d'E1.0)."""
    cel, fonctions = [], {}
    for i, (t, (la, lo)) in enumerate(CELLULES_E10.items()):
        cel.append({"troncon": t, "nom": f"e10_{t}", "frac": 0.5, "lat": la, "lon": lo})
        cel.append({"troncon": t, "nom": f"r_{t}", "frac": 0.8, "lat": la + 10, "lon": lo})
        fonctions[f"e10_{t}"] = saisonnier(0.6 + 0.1 * i, 10 + i)
        fonctions[f"r_{t}"] = saisonnier(0.5 + 0.1 * i, 20 + i)
    ecrire_depot(tmp_path, A0, A1, fonctions, cel)
    return tmp_path


# --------------------------------------------------------------------------- calendrier

def test_semaine_de():
    d = ["2026-01-01", "2026-01-07", "2026-01-08", "2026-06-04", "2026-10-08", "2026-10-14",
         "2026-10-15", "2026-12-23", "2026-12-31", "2024-12-31"]
    # 1er janv. = semaine 1 ; 8 janv. = semaine 2 ; 4 juin (jour 155) = 23 ; 8 et 14 oct. (281, 287) = 41 ;
    # 15 oct. (288) = 42 ; 23 déc. (357) = 51 ; 31 déc. (365 et 366) = 52 (plafond)
    assert list(cl.semaine_de(d)) == [1, 1, 2, 23, 41, 41, 42, 51, 52, 52]


def test_saison_semaines_config():
    """La saison par semaines (23 à 41) couvre exactement le 4 juin au 14 octobre 2026 (D-E3-02)."""
    s0, s1 = charger_config().v("climat.saison")["semaines"]
    assert cl.semaine_de(["2026-06-03"])[0] == s0 - 1 and cl.semaine_de(["2026-06-04"])[0] == s0
    assert cl.semaine_de(["2026-10-14"])[0] == s1 and cl.semaine_de(["2026-10-15"])[0] == s1 + 1


# --------------------------------------------------------------------------- part du tronçon (D-E3-01)

def test_part_du_troncon(tmp_path, cfg):
    """T1 : une cellule toujours à 3 m, une toujours à 1 m -> 50 % chaque semaine.
    La cellule ajoutée seulement pour E1.0 (sans position sur la route, 9,9 m) est ignorée."""
    cel = [{"troncon": "T1", "nom": "haut", "frac": 0.3, "lat": 1.0, "lon": 1.0},
           {"troncon": "T1", "nom": "bas", "frac": 0.7, "lat": 2.0, "lon": 2.0},
           {"troncon": "T1", "nom": "e10seule", "frac": None, "lat": 3.0, "lon": 3.0}]
    cel += [{"troncon": t, "nom": f"c{t}", "frac": 0.5, "lat": 5.0 + i, "lon": 5.0} for i, t in enumerate(cl.ORDRE[1:])]
    f = {"haut": lambda d: np.full(len(d), 3.0), "bas": lambda d: np.full(len(d), 1.0),
         "e10seule": lambda d: np.full(len(d), 9.9)}
    f.update({f"c{t}": (lambda d: np.full(len(d), 1.0)) for t in cl.ORDRE[1:]})
    ecrire_depot(tmp_path, A0, A1, f, cel)
    jour, c = cl.charger_donnees(tmp_path, cfg)
    assert "e10seule" not in set(c.cellule)
    P = cl.probabilites(cl.compter(cl.jours_troncons(jour, c), 2.5), 3)
    assert np.allclose(P[0], 50.0) and np.allclose(P[1:], 0.0)


def test_cellule_de_route_absente(tmp_path, cfg):
    cel = cellules_simples()
    ecrire_depot(tmp_path, A0, A1, {c["nom"]: (lambda d: np.ones(len(d))) for c in cel}, cel)
    csv = tmp_path / "data" / "weather" / "cellules_troncons.csv"
    df = pd.read_csv(csv)
    df.loc[0, "cellule_effective"] = "inconnue"
    df.to_csv(csv, index=False)
    with pytest.raises(SystemExit):
        cl.charger_donnees(tmp_path, cfg)


# --------------------------------------------------------------------------- lissage

def test_lissage_circulaire_pondere_par_les_jours(tmp_path):
    """Dépassement les 7 jours de la semaine 1 seulement, années 2001 à 2003 (non bissextiles :
    la semaine 52 a 8 jours). Lissé : S1 = S52 = 7 / (8 + 7 + 7) = 7/22 ; S2 = 7/21 ; S3 = 0."""
    cel = cellules_simples()
    f = {c["nom"]: (lambda d: np.where(pd.DatetimeIndex(d).day_of_year <= 7, 3.0, 1.0)) for c in cel}
    ecrire_depot(tmp_path, 2001, 2003, f, cel)
    cfg = charger_config().avec({"climat.annees": [2001, 2003]})
    jour, c = cl.charger_donnees(tmp_path, cfg)
    comptes = cl.compter(cl.jours_troncons(jour, c), 2.5)
    brut, P = cl.probabilites(comptes, 1)[0], cl.probabilites(comptes, 3)[0]
    assert brut[0] == pytest.approx(100) and brut[1] == 0
    assert P[0] == pytest.approx(100 * 7 / 22) and P[51] == pytest.approx(100 * 7 / 22)
    assert P[1] == pytest.approx(100 * 7 / 21) and P[2] == 0


def test_lissage_largeur_paire_refusee():
    with pytest.raises(ValueError):
        cl.lisser(np.zeros((1, 52)), 2)


# --------------------------------------------------------------------------- bootstrap des années

def test_poids_bootstrap():
    W = cl.poids_bootstrap(30, 200, 2026)
    assert W.shape == (200, 30) and np.all(W.sum(axis=1) == 30)
    idx = np.random.default_rng(2026).integers(0, 30, size=(200, 30))
    assert np.array_equal(W[7], np.bincount(idx[7], minlength=30))


def test_bootstrap_annees_identiques_intervalle_nul():
    """Toutes les années pareilles : chaque tirage redonne la même P, l'intervalle se réduit au point."""
    S = np.zeros((6, 10, 52)); N = np.full((6, 10, 52), 7.0)
    S[:, :, 4] = 3
    c = cl.Comptes(cl.ORDRE, np.arange(10), S, N)
    Pb = cl.probabilites_bootstrap(c, 3, cl.poids_bootstrap(10, 100, 1))
    assert np.allclose(Pb, cl.probabilites(c, 3)[:, None, :])


def test_bootstrap_annees_differentes():
    """Une année sur deux, tempête en semaine 5 : l'intervalle contient le point et a une largeur ;
    même graine, même intervalle (reproductible)."""
    S = np.zeros((6, 10, 52)); N = np.full((6, 10, 52), 7.0)
    S[:, ::2, 4] = 7
    c = cl.Comptes(cl.ORDRE, np.arange(10), S, N)
    P = cl.probabilites(c, 1)[0, 4]
    assert P == pytest.approx(50)
    ic = np.percentile(cl.probabilites_bootstrap(c, 1, cl.poids_bootstrap(10, 2000, 2026))[0, :, 4], [2.5, 97.5])
    ic2 = np.percentile(cl.probabilites_bootstrap(c, 1, cl.poids_bootstrap(10, 2000, 2026))[0, :, 4], [2.5, 97.5])
    assert ic[0] < P < ic[1] and ic[1] - ic[0] > 20 and np.array_equal(ic, ic2)


# --------------------------------------------------------------------------- contraste et contrôle E1.0

def _script_e10():
    spec = importlib.util.spec_from_file_location("signal_e10", RACINE / "scripts" / "test_signal_climat.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_contraste_identique_au_script_e10(depot, cfg):
    """Second calcul indépendant : le code d'E1.0 sur les mêmes jours donne exactement le même
    contraste et le même intervalle (même ordre des tirages, même graine)."""
    e10m = _script_e10()
    jour, _ = cl.charger_donnees(depot, cfg)
    e10 = cl.jours_e10(jour)
    df = e10[["troncon", "date", "hs_max_m"]].copy()
    df["annee"], df["mois"] = df.date.dt.year, df.date.dt.month
    md = df.date.dt.month * 100 + df.date.dt.day
    df["saison_reelle"] = (md >= 604) & (md <= 1008)
    df["depasse"] = df.hs_max_m > 2.5
    attendu = e10m.contraste(df, [{"id": t, "nom": cl.NOMS[t]} for t in cl.ORDRE]).set_index("troncon")
    obtenu = cl.contraste(e10, 2.5, "06-04", "10-08", [12, 1, 2], 5000, 2026).set_index("troncon")
    for col_a, col_o in (("p_hiver_pct", "p_hiver_pct"), ("p_saison_reelle_pct", "p_saison_pct"),
                         ("ecart_pts", "ecart_pts"), ("ic95_bas", "ic_bas"), ("ic95_haut", "ic_haut")):
        assert np.allclose(attendu[col_a], obtenu[col_o].round(1)), col_a


def test_controle_e10_compare_aux_mois_de_00_11(tmp_path, cfg):
    """Chaque mois a k jours au-delà de 2,5 m, k choisi au plus près de la P de 00.11 : le contrôle
    doit calculer exactement 100 k / n et l'écart avec 00.11 doit rester sous la résolution d'un jour."""
    dates = pd.date_range(f"{A0}-01-01", f"{A1}-12-31", freq="D")
    mois = dates.month.to_numpy()
    f, attendu = {}, {}
    for t in cl.ORDRE:
        hs = np.ones(len(dates))
        for m in range(1, 13):
            pos = np.nonzero(mois == m)[0]
            k = int(round(P_E10_MOIS[t][m - 1] * len(pos) / 100))
            if k:
                hs[pos[np.linspace(0, len(pos) - 1, k).astype(int)]] = 3.0
            attendu[(t, m)] = (100 * k / len(pos), 100 / len(pos))
        f[f"c{t}"] = (lambda h: (lambda d: h))(hs)
    ecrire_depot(tmp_path, A0, A1, f, cellules_simples())
    jour, _ = cl.charger_donnees(tmp_path, cfg)
    ctrl = cl.controle_e10(cl.jours_e10(jour), cfg)
    assert len(ctrl["mois"]) == 72
    for r in ctrl["mois"].itertuples():
        p, pas = attendu[(r.troncon, r.mois)]
        assert r.p_e3 == pytest.approx(p)
        assert abs(r.ecart) <= pas / 2 + 0.1 + 1e-9


# --------------------------------------------------------------------------- navigable et fenêtre

def test_navigabilite_niveau_de_saison():
    P = np.full((6, 52), 30.0)
    P[:, 22:41] = 5.0                       # saison, semaines 23 à 41
    P[0, 30] = 8.0                          # pire semaine de saison de T1 : 8 %
    P[:, 21] = 7.0                          # semaine 22 : sous 8 % pour T1, au-dessus de 5 % pour les autres
    P[:, 41] = 4.0                          # semaine 42 : navigable partout
    nav, niveau = cl.navigabilite(P, (23, 41))
    assert niveau[0] == 8.0 and np.all(niveau[1:] == 5.0)
    assert nav[0, 21] and not nav[1, 21] and nav[:, 41].all()
    assert nav[:, 22:41].all()              # par construction, toute la saison est navigable
    assert cl.fenetre_navigable(nav, (23, 41)) == (23, 42)


def test_fenetre_la_plus_calme():
    tot = np.ones(52)
    tot[9:28] = 0.1                         # semaines 10 à 28 (19 semaines)
    assert cl.fenetre_la_plus_calme(tot, 19) == 10
    tot = np.ones(52)
    tot[[*range(44, 52), *range(0, 11)]] = 0.1     # semaines 45 à 52 puis 1 à 11 : passe le 31 décembre
    assert cl.fenetre_la_plus_calme(tot, 19) == 45
    b = cl.fenetre_la_plus_calme(np.vstack([tot, np.roll(tot, 3)]), 19)
    assert list(b) == [45, 48]


# --------------------------------------------------------------------------- analyse complète

def test_analyse_et_sensibilite(depot, cfg):
    jour, c = cl.charger_donnees(depot, cfg)
    long = cl.jours_troncons(jour, c)
    r = cl.analyser(long, cfg, tirages=300)
    assert len(r.semaines) == 6 * 52 and len(r.total) == 52
    assert (r.semaines.ic_bas <= r.semaines.p_pct + 1e-9).all() and (r.semaines.p_pct <= r.semaines.ic_haut + 1e-9).all()
    # total = somme des 6 P / 100
    s = r.semaines.groupby("semaine").p_pct.sum().to_numpy() / 100
    assert np.allclose(s, r.total.troncons_mer_forte)
    # données synthétiques calmes en été : meilleure semaine en été, pire en hiver
    assert 20 <= r.meilleure["semaine"] <= 40 and (r.pire["semaine"] <= 10 or r.pire["semaine"] >= 45)
    assert r.meilleure["ic"][0] <= r.meilleure["valeur"] <= r.meilleure["ic"][1]
    sens = cl.sensibilite(long, cfg, tirages=100)
    assert list(sens.seuil_m) == [2.0, 2.5, 3.0]
    assert sens.saison_moyenne.is_monotonic_decreasing and sens.hiver_moyenne.is_monotonic_decreasing


def test_hs_saison_troncons(tmp_path, cfg):
    cel = cellules_simples()
    ecrire_depot(tmp_path, A0, A1, {c["nom"]: (lambda d: np.full(len(d), 2.0)) for c in cel}, cel)
    jour, c = cl.charger_donnees(tmp_path, cfg)
    hs = cl.hs_saison_troncons(cl.jours_troncons(jour, c), cfg)
    assert list(hs.troncon) == cl.ORDRE
    assert np.allclose(hs.hs_moy_moyenne_m, 1.2) and np.allclose(hs.hs_max_p90_m, 2.0)


def test_executer_sorties_et_figures_en_gris(depot, cfg):
    """Chaîne complète : fichiers écrits ; figures en niveaux de gris seulement (lisibles en noir et blanc)."""
    import matplotlib.image as mpimg
    res = cl.executer(depot, cfg, tirages=200, verbeux=False)
    out = depot / "resultats" / "e3"
    for nom in ("climat_semaines.csv", "climat_total.csv", "sensibilite_seuil.csv", "contraste_saison.csv",
                "controle_e10_mois.csv", "hs_saison_troncons.csv", "resume_e3.md",
                "heatmap_q_a.pdf", "heatmap_q_a.png", "troncons_mer_forte.pdf", "troncons_mer_forte.png"):
        assert (out / nom).exists(), nom
    for png in ("heatmap_q_a.png", "troncons_mer_forte.png"):
        img = mpimg.imread(out / png)[..., :3]
        assert np.abs(img[..., 0] - img[..., 1]).max() < 1e-6 and np.abs(img[..., 1] - img[..., 2]).max() < 1e-6, png
    assert "Contrôle E1.0" in res["resume"]
    assert set(res["contraste"]) == {"e10_8oct", "e10_15oct", "troncon_15oct"}
