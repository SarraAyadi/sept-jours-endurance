"""Tests de src/weather/worst_week.py sur des données synthétiques (aucun accès réseau).

On fabrique une année de Hs horaire sur 12 cellules (2 par tronçon) avec trois semaines
particulières, dont les scores se calculent à la main.

Lancement : python -m pytest tests/test_worst_week.py -q
"""
import shutil
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import numpy as np
import pandas as pd
import pytest

from src.config import charger_config
from src.weather import worst_week as ww


@pytest.fixture()
def racine(tmp_path):
    """Dépôt de test : horaire réel, 2 cellules par tronçon (au quart et aux trois quarts), Hs = 1 m."""
    (tmp_path / "data" / "weather" / "era5_ocean_horaire").mkdir(parents=True)
    shutil.copy(RACINE / "data" / "troncons_horaire_utc.csv", tmp_path / "data" / "troncons_horaire_utc.csv")
    heures = pd.date_range("1996-01-01", "1996-12-31 23:00", freq="h")
    lignes, series = [], {}
    for i in range(1, 7):
        for frac, lettre in ((0.25, "a"), (0.75, "b")):
            nom = f"cell_T{i}{lettre}"
            lignes.append({"troncon": f"T{i}", "k": 0, "frac": frac, "origine": "route", "cellule_demandee": nom,
                           "cellule_effective": nom, "cellule_renvoyee": "0;0", "statut": "active"})
            series[nom] = pd.Series(1.0, index=heures)
    # cellule du test E1.0 sans position le long de la route : ignorée par le critère
    lignes.append({"troncon": "T1", "k": -1, "frac": None, "origine": "E1.0", "cellule_demandee": "cell_e10",
                   "cellule_effective": "cell_e10", "cellule_renvoyee": "0;0", "statut": "active"})
    series["cell_e10"] = pd.Series(9.9, index=heures)
    # Semaine A (départ jeudi 15 février) : 6 m sur la première moitié du retour (T6), toute la semaine
    series["cell_T6a"]["1996-02-15":"1996-02-23"] = 6.0
    # Semaine B (départ jeudi 7 novembre) : 3 m partout : beaucoup d'inconfort, aucun danger
    for nom in series:
        if nom != "cell_e10":
            series[nom]["1996-11-07":"1996-11-15"] = 3.0
    # Semaine C (départ jeudi 7 mars) : pic de 9 m sur T1, mais le dimanche : le navire n'y est plus
    series["cell_T1a"]["1996-03-10"] = 9.0
    for nom, s in series.items():
        pd.DataFrame({"time_utc": s.index, "hs_m": s.to_numpy(dtype="float32")}).to_parquet(
            tmp_path / "data" / "weather" / "era5_ocean_horaire" / f"{nom}.parquet", index=False)
    pd.DataFrame(lignes).to_csv(tmp_path / "data" / "weather" / "cellules_troncons.csv", index=False)
    return tmp_path


def test_horaire_publie():
    tr, heure = ww.troncons_publies(RACINE)
    assert heure == 17.0
    assert list(tr.dep_h) == [0.0, 23.0, 45.5, 72.0, 96.0, 119.0]
    assert list(tr.arr_h) == [14.0, 35.5, 62.0, 87.0, 109.0, 158.0]
    assert (tr.arr_h - tr.dep_h).sum() == 110.0                     # 110 h de mer (00.3)


def test_classement_calcule_a_la_main(racine):
    res = ww.pire_semaine(racine, charger_config())
    par = res.set_index("depart")
    # 52 jeudis en 1996 ; le dernier départ possible laisse 158 h avant la fin des données
    assert res.depart.min() == "1996-01-04" and res.depart.max() == "1996-12-19" and len(res) == 51
    # Semaine A : T6 dure 39 h ; la cellule du premier quart est lue pendant les 20 premières heures
    assert res.depart[0] == "1996-02-15"
    assert par.loc["1996-02-15", "danger_h"] == 20 and par.loc["1996-02-15", "inconfort_h"] == 20
    # Semaine B : 3 m sur toutes les heures de mer mesurées (14 + 13 + 17 + 15 + 13 + 39 = 111), aucun danger
    assert res.depart[1] == "1996-11-07"
    assert par.loc["1996-11-07", "danger_h"] == 0 and par.loc["1996-11-07", "inconfort_h"] == 111
    assert par.loc["1996-11-07", "hs_moyen_m"] == pytest.approx(3.0)
    # Semaine C : pic absolu le plus fort, mais le navire ne le rencontre pas
    assert par.loc["1996-03-07", "rang_pic"] == 1 and par.loc["1996-03-07", "danger_h"] == 0
    assert par.loc["1996-03-07", "hs_max_rencontre_m"] == 1.0
    assert par.loc["1996-11-07", "rang_severite"] == 1               # la semaine uniformément agitée
    # une semaine ordinaire
    assert par.loc["1996-06-06", "inconfort_h"] == 0 and par.loc["1996-06-06", "hs_moyen_m"] == pytest.approx(1.0)


def test_programme_principal(racine, capsys):
    assert ww.main(["--top", "3"], racine=racine) == 0
    sortie = capsys.readouterr().out
    assert "python -m src.data.fetch_grid --semaine 1996-02-15" in sortie
    assert (racine / "resultats" / "e5c" / "pire_semaine_classement.csv").exists()
    assert '"depart": "1996-02-15"' in (racine / "resultats" / "e5c" / "pire_semaine.json").read_text(encoding="utf-8")


def test_serie_discontinue_refusee(racine):
    p = racine / "data" / "weather" / "era5_ocean_horaire" / "cell_T2a.parquet"
    t = pd.read_parquet(p)
    t.drop(index=range(100, 110)).to_parquet(p, index=False)
    hs, cel = ww.charger_cellules(racine)
    tr, heure = ww.troncons_publies(racine)
    # une cellule trouée laisse des valeurs manquantes : elles ne comptent ni en danger ni en inconfort
    res = ww.classer_semaines(hs, cel, tr, charger_config(), heure)
    assert res.danger_h.max() == 20
    with pytest.raises(ValueError):
        ww.classer_semaines(hs.drop(index=hs.index[5000:5010]), cel, tr, charger_config(), heure)
