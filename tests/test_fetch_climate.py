"""Tests hors ligne de src/data/fetch_climate.py (aucun accès réseau).

L'interface Open-Meteo est remplacée par un faux serveur qui renvoie des séries
synthétiques et simule les pannes : coupure réseau, erreur 500, limite par
minute (429), réponse JSON tronquée, cellule à terre (valeurs nulles), cellule
renvoyée en double, fichier de cache abîmé. L'horloge est simulée : les pauses
ne prennent pas de temps réel.

Lancement : python -m pytest tests/test_fetch_climate.py -q
       ou : python tests/test_fetch_climate.py
"""
import gzip
import json
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from src.data import fetch_climate as fc
from src.data.reference import CELLULES_E10


class Horloge:
    """Horloge simulée : dormir() fait avancer le temps."""
    def __init__(self, t0=1_800_000_000.0):
        self.t = t0
        self.pauses = []

    def time(self):
        return self.t

    def sleep(self, s):
        self.pauses.append(s)
        self.t += s


class Reponse:
    def __init__(self, code, donnees=None, texte="", json_casse=False):
        self.status_code, self._d, self.text, self._casse = code, donnees, texte, json_casse

    def json(self):
        if self._casse:
            raise ValueError("JSON tronqué (simulé)")
        return self._d


class FauxServeur:
    """Faux Open-Meteo. pannes[(lat, lon, début)] = liste d'incidents consommés dans l'ordre."""
    def __init__(self, horloge, terre=(), alias=None, pannes=None):
        self.horloge, self.terre, self.alias = horloge, set(terre), alias or {}
        self.pannes = {k: list(v) for k, v in (pannes or {}).items()}
        self.appels = []

    def __call__(self, url, params=None, timeout=None):
        self.horloge.t += 1.0   # une requête dure 1 s
        lat, lon = float(params["latitude"]), float(params["longitude"])
        debut, fin = params["start_date"], params["end_date"]
        self.appels.append((lat, lon, debut))
        assert params["models"] == "era5_ocean" and params["timezone"] == "GMT"
        incidents = self.pannes.get((lat, lon, debut), [])
        if incidents:
            i = incidents.pop(0)
            if i == "coupure":
                raise ConnectionError("coupure réseau simulée")
            if i == "500":
                return Reponse(500, texte="Internal Server Error")
            if i == "429m":
                return Reponse(429, texte='{"reason":"Minutely API request limit exceeded"}')
            if i == "json":
                return Reponse(200, json_casse=True)
        d0, d1 = date.fromisoformat(debut), date.fromisoformat(fin)
        heures = [datetime(d0.year, d0.month, d0.day) + timedelta(hours=h) for h in range(((d1 - d0).days + 1) * 24)]
        rlat, rlon = self.alias.get((lat, lon), (lat, lon))   # cellule réellement servie
        if (lat, lon) in self.terre:
            hs = [None] * len(heures)
        elif (rlat, rlon) in CELLULES_E10.values():
            hs = [3.0 if t.month == 1 else 1.0 for t in heures]   # P(Hs > 2,5) = 100 % en janvier, 0 sinon
        else:
            hs = [round(1.0 + 0.5 * ((t.hour + int(rlat * 10)) % 5), 2) for t in heures]
        return Reponse(200, {"latitude": rlat, "longitude": rlon, "timezone": "GMT",
                             "hourly": {"time": [t.strftime("%Y-%m-%dT%H:%M") for t in heures],
                                        "wave_height": hs, "wave_direction": [270.0] * len(heures),
                                        "wave_period": [6.0] * len(heures)}})


def _scenario():
    h = Horloge()
    serveur = FauxServeur(
        h,
        terre={(37.0, 10.5)},                       # cellule près de La Goulette « à terre »
        alias={(41.5, 12.0): (42.0, 11.0)},          # l'interface renvoie la cellule d'une autre
        pannes={(38.0, 11.5, "1996-01-01"): ["coupure"],
                (42.0, 4.0, "1996-01-01"): ["500"],
                (40.5, 3.5, "1997-01-01"): ["json"],
                (39.5, 6.0, "1997-01-01"): ["429m"]})
    return h, serveur


def test_telechargement_complet_reprise_et_pannes():
    with tempfile.TemporaryDirectory() as tmp:
        h, serveur = _scenario()
        args = ["--annee-debut", "1996", "--annee-fin", "1997", "--budget-jour", "600"]
        # 600 appels par 24 h = 22 requêtes d'un an : il faut plusieurs « jours »
        for jour in range(12):
            fc.main(args, http_get=serveur, dormir=h.sleep, horloge=h.time, racine=tmp)
            etat = json.loads((Path(tmp) / "data/weather/etat_cellules.json").read_text(encoding="utf-8"))
            actives = [e for e in etat.values() if e["statut"] == "active"]
            restantes = sum(1 for e in actives for an in (1996, 1997)
                            if not fc.chemin_cache(tuple(e["cellule_effective"]), str(an)).exists())
            pts = pd.read_csv(Path(tmp) / "data/weather/points_troncons.csv")
            if restantes == 0 and len(etat) == len(fc.cellules_uniques(pts)):
                break
            h.t += 86400   # lendemain
        assert jour >= 2, "le budget aurait dû imposer plusieurs lancements"
        assert restantes == 0
        # cellule à terre remplacée par une voisine en mer
        e_terre = etat["lat37.00_lon10.50"]
        assert e_terre["statut"] == "active" and tuple(e_terre["cellule_effective"]) != (37.0, 10.5)
        # cellule renvoyée en double
        assert sorted([etat["lat41.50_lon12.00"]["statut"], etat["lat42.00_lon11.00"]["statut"]]) == ["active", "doublon"]
        # aucune année téléchargée deux fois avec succès
        journal = pd.read_csv(Path(tmp) / "data/weather/journal_appels.csv")
        ok = journal[journal.statut == "ok"]
        assert not ok.duplicated(["cellule", "periode"]).any()
        # pannes reprises : coupure, 500, JSON tronqué, limite par minute (pause de 65 s)
        assert set(journal.statut) >= {"ok", "nouvel_essai"}
        assert 65 in h.pauses
        # le budget par 24 h n'est jamais dépassé
        t = pd.to_datetime(journal[journal.http.astype(str) != ""].horodatage_utc)
        poids = journal.loc[t.index, "poids"].astype(float)
        for i in t.index:
            fen = (t > t[i] - pd.Timedelta(hours=24)) & (t <= t[i])
            assert poids[fen].sum() <= 600 + 1e-6
        # parquet journalier : 1996 bissextile (366 j) + 1997 (365 j) par cellule active
        j = pd.read_parquet(Path(tmp) / "data/weather/era5_ocean_journalier_1996_1997.parquet")
        assert len(j) == len(actives) * 731
        assert (j.n_heures == 24).all()
        hor = pd.read_parquet(next((Path(tmp) / "data/weather/era5_ocean_horaire").glob("*.parquet")))
        assert len(hor) == (366 + 365) * 24 and hor.time_utc.iloc[0] == pd.Timestamp("1996-01-01 00:00")

        # contrôle croisé E1.0 : janvier à 100 %, les autres mois à 0 % (données synthétiques)
        res = fc.verifier_e10(list(range(1996, 1998)))
        assert set(res.troncon) == set(CELLULES_E10)
        assert (res[res.mois == 1].p_e1 == 100.0).all() and (res[res.mois != 1].p_e1 == 0.0).all()

        # cache abîmé : supprimé à la lecture, puis retéléchargé une seule fois
        e0 = next(iter(actives))
        f = fc.chemin_cache(tuple(e0["cellule_effective"]), "1997")
        f.write_bytes(gzip.compress(b'{"hourly": {"time": [')[:-5])
        n_avant = len(serveur.appels)
        h.t += 86400
        fc.main(args, http_get=serveur, dormir=h.sleep, horloge=h.time, racine=tmp)
        assert len(serveur.appels) == n_avant + 1

        # tempête Harry : 12 jours x 24 h par cellule active
        fc.main(args + ["--harry"], http_get=serveur, dormir=h.sleep, horloge=h.time, racine=tmp)
        harry = pd.read_parquet(Path(tmp) / "data/weather/harry_2026_horaire.parquet")
        assert len(harry) == len(actives) * 12 * 24
        assert harry.time_utc.min() == pd.Timestamp("2026-01-14 00:00")


def test_limiteur_respecte_minute_et_heure():
    with tempfile.TemporaryDirectory() as tmp:
        fc.configurer(Path(tmp))
        h = Horloge()
        lim = fc.Limiteur(100000, h.time, h.sleep)
        instants = []
        for _ in range(400):
            assert lim.attendre(26.07)
            lim.noter(26.07)
            instants.append(h.t)
            h.t += 1
        s = pd.Series(instants)
        for t in instants:
            assert ((s > t - 60) & (s <= t)).sum() * 26.07 <= fc.LIMITE_MINUTE + 1e-6
            assert ((s > t - 3600) & (s <= t)).sum() * 26.07 <= fc.LIMITE_HEURE + 1e-6


def test_validation_reponse():
    h = Horloge()
    d = FauxServeur(h)("", params={"latitude": 40.0, "longitude": 5.0, "start_date": "1996-01-01",
                                     "end_date": "1996-12-31", "models": "era5_ocean", "timezone": "GMT"})._d
    assert fc.valider(d, "1996-01-01", "1996-12-31")[0]               # 8 784 heures (bissextile)
    assert not fc.valider(d, "1997-01-01", "1997-12-31")[0]           # mauvais nombre d'heures
    d2 = json.loads(json.dumps(d)); d2["hourly"]["time"][0] = "1995-12-31T23:00"
    assert not fc.valider(d2, "1996-01-01", "1996-12-31")[0]          # décalage horaire (pas UTC)


def test_geometrie():
    # La Goulette -> Palerme, coordonnées 6.6.3 : orthodromie ≈ 165,9 nm
    assert abs(fc.haversine_nm((36.81, 10.31), (38.13, 13.37)) - 165.9) < 0.5
    poly = [(36.81, 10.31), (37.5, 11.5), (38.13, 13.37)]
    L = fc.longueur_polyligne(poly)
    assert fc.point_a_distance(poly, 0) == poly[0]
    p = fc.point_a_distance(poly, L)
    assert abs(p[0] - poly[-1][0]) < 1e-6 and abs(p[1] - poly[-1][1]) < 1e-6
    assert fc.cellule(42.21, 12.32) == (42.0, 12.5) and fc.cellule(37.48, 11.83) == (37.5, 12.0)
    assert abs(fc.poids_requete(365) - 26.07) < 0.01 and fc.poids_requete(12) == 1.0


if __name__ == "__main__":
    for nom, f in list(globals().items()):
        if nom.startswith("test_"):
            f()
            print(f"OK  {nom}")
