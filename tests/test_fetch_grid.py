"""Tests hors ligne de src/data/fetch_grid.py (aucun accès réseau).

Même faux serveur Open-Meteo et même horloge simulée que pour fetch_climate (E1) : pannes
réseau, reprise, noeud sans donnée, budget d'appels partagé avec fetch_climate.

Lancement : python -m pytest tests/test_fetch_grid.py -q
"""
import csv
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd

from src.data import fetch_climate as fc
from src.data import fetch_grid as fg
from test_fetch_climate import FauxServeur, Horloge

NOEUDS = [("W_37.5_12.0", 37.5, 12.0), ("W_38.0_12.0", 38.0, 12.0), ("W_38.0_12.5", 38.0, 12.5),
          ("W_38.5_12.5", 38.5, 12.5), ("W_39.0_13.0", 39.0, 13.0)]


def _racine(tmp, noeuds=NOEUDS):
    """Petit dépôt de test : une grille de quelques noeuds de mer et un port."""
    (Path(tmp) / "data").mkdir(parents=True, exist_ok=True)
    lignes = [{"id": i, "lat": la, "lon": lo, "type": "mer"} for i, la, lo in noeuds]
    lignes.append({"id": "TNLGN", "lat": 36.81, "lon": 10.31, "type": "port"})
    pd.DataFrame(lignes).to_csv(Path(tmp) / "data" / "waypoints.csv", index=False)
    return Path(tmp)


def _journal(tmp):
    return pd.read_csv(Path(tmp) / "data" / "weather" / "journal_appels.csv")


def test_periodes_et_poids():
    assert fg.periode_harry() == ("harry_2026", "2026-01-14", "2026-01-25")
    # E5d (17 novembre 2026) : semaine du jour J-1 au jour J+12, 14 jours (avant : J+7, 9 jours)
    assert fg.periode_semaine("2003-12-04") == ("semaine_2003-12-04", "2003-12-03", "2003-12-16")
    assert fg.n_jours("2026-01-14", "2026-01-25") == 12 and fg.n_jours("2003-12-03", "2003-12-16") == 14
    # 14 jours au plus et 3 variables : 1 appel par noeud (règle Open-Meteo)
    assert fc.poids_requete(12) == 1.0 and fc.poids_requete(9) == 1.0 and fc.poids_requete(14) == 1.0
    assert fc.poids_requete(15) > 1.0                       # un jour de plus coûterait plus d'un appel


def test_grille_du_depot_386_noeuds():
    """Chiffre annoncé à Sarra : 386 requêtes, 386 appels pour Harry."""
    noeuds = fg.noeuds_mer(RACINE)
    assert len(noeuds) == 386
    assert len(noeuds) * fc.poids_requete(fg.n_jours(*fg.periode_harry()[1:])) == 386


def test_harry_complet_pannes_et_reprise():
    with tempfile.TemporaryDirectory() as tmp:
        racine, h = _racine(tmp), Horloge()
        serveur = FauxServeur(h, terre={(38.5, 12.5)},
                              pannes={(38.0, 12.0, "2026-01-14"): ["coupure", "500"],
                                      (39.0, 13.0, "2026-01-14"): ["json"]})
        code = fg.main(["--harry"], http_get=serveur, dormir=h.sleep, horloge=h.time, racine=racine)
        assert code == 0
        table = pd.read_parquet(racine / "data/weather/grille/harry_2026.parquet")
        etat = pd.read_csv(racine / "data/weather/grille/harry_2026_noeuds.csv")
        # 4 noeuds avec données, 12 jours x 24 h chacun ; le noeud « à terre » est noté sans_donnee
        assert sorted(table.noeud.unique()) == sorted(n for n, la, lo in NOEUDS if (la, lo) != (38.5, 12.5))
        assert len(table) == 4 * 12 * 24
        assert str(table.time_utc.min()) == "2026-01-14 00:00:00" and str(table.time_utc.max()) == "2026-01-25 23:00:00"
        assert dict(zip(etat.id, etat.statut))["W_38.5_12.5"] == "sans_donnee"
        # journal partagé : lignes de type « grille », poids 1, pannes reprises
        j = _journal(tmp)
        assert set(j.type) == {"grille"} and (j.poids == 1.0).all()
        assert (j.statut == "ok").sum() == 5 and (j.statut == "nouvel_essai").sum() == 3
        # relance : tout est en cache, aucun appel de plus (y compris pour le noeud sans donnée)
        n = len(serveur.appels)
        assert fg.main(["--harry"], http_get=serveur, dormir=h.sleep, horloge=h.time, racine=racine) == 0
        assert len(serveur.appels) == n


def test_budget_partage_avec_fetch_climate():
    """fetch_climate a déjà consommé presque tout le budget : fetch_grid s'arrête, puis reprend le lendemain."""
    with tempfile.TemporaryDirectory() as tmp:
        racine, h = _racine(tmp), Horloge()
        fc.HORLOGE = h.time
        fc.configurer(racine)
        for k in range(345):                              # 345 requêtes de fetch_climate, une par minute :
            h.t += 60                                     # 345 x 26,08 = 8 997,6 appels sur les 9 000 du jour
            fc.ecrire_journal(type="annee", cellule="lat39.00_lon6.50", periode=str(1996 + k % 30), http=200,
                              statut="ok", poids=26.08)
        serveur = FauxServeur(h)
        code = fg.main(["--harry", "--pause", "0"], http_get=serveur, dormir=h.sleep, horloge=h.time, racine=racine)
        assert code == 1 and len(serveur.appels) == 2      # il reste 2,4 appels : 2 noeuds passent, pas le 3e
        assert not (racine / "data/weather/grille/harry_2026.parquet").exists()
        h.t += 86400                                       # lendemain : le budget est revenu
        code = fg.main(["--harry", "--pause", "0"], http_get=serveur, dormir=h.sleep, horloge=h.time, racine=racine)
        assert code == 0 and len(serveur.appels) == 5
        assert (racine / "data/weather/grille/harry_2026.parquet").exists()


def test_plan_sans_reseau_et_semaine():
    with tempfile.TemporaryDirectory() as tmp:
        racine, h = _racine(tmp), Horloge()

        def interdit(*a, **k):
            raise AssertionError("--plan ne doit rien télécharger")
        assert fg.main(["--semaine", "2003-12-04", "--plan"], http_get=interdit, dormir=h.sleep,
                       horloge=h.time, racine=racine) == 0
        assert not (racine / "data" / "cache").exists()
        serveur = FauxServeur(h)
        assert fg.main(["--semaine", "2003-12-04"], http_get=serveur, dormir=h.sleep, horloge=h.time,
                       racine=racine) == 0
        table = pd.read_parquet(racine / "data/weather/grille/semaine_2003-12-04.parquet")
        assert len(table) == 5 * 14 * 24 and {a[2] for a in serveur.appels} == {"2003-12-03"}   # 14 jours (E5d)
        # --assembler reconstruit le fichier depuis le cache, sans réseau
        (racine / "data/weather/grille/semaine_2003-12-04.parquet").unlink()
        assert fg.main(["--semaine", "2003-12-04", "--assembler"], http_get=interdit, dormir=h.sleep,
                       horloge=h.time, racine=racine) == 0
        assert (racine / "data/weather/grille/semaine_2003-12-04.parquet").exists()


def test_cache_abime_retelecharge():
    with tempfile.TemporaryDirectory() as tmp:
        racine, h = _racine(tmp), Horloge()
        serveur = FauxServeur(h)
        fg.main(["--harry", "--pause", "0"], http_get=serveur, dormir=h.sleep, horloge=h.time, racine=racine)
        p = fg.dossier_cache(racine, "harry_2026") / "W_38.0_12.0.json.gz"
        p.write_bytes(p.read_bytes()[:40])                 # fichier tronqué
        n = len(serveur.appels)
        assert fg.main(["--harry", "--pause", "0"], http_get=serveur, dormir=h.sleep, horloge=h.time,
                       racine=racine) == 0
        assert len(serveur.appels) == n + 1


def test_semaine_de_9_jours_en_cache_retelechargee_sur_14_jours(capsys):
    """E5d : une semaine déjà téléchargée sur 9 jours (avant E5d) n'est jamais réutilisée telle quelle.

    Même commande, même nom de période : --plan annonce 5 requêtes (1 appel chacune), le
    téléchargement les refait sur 14 jours et réécrit le fichier de la période.
    """
    with tempfile.TemporaryDirectory() as tmp:
        racine, h = _racine(tmp), Horloge()
        fc.HORLOGE = h.time
        fc.configurer(racine)                                                   # journal dans le dossier de test
        serveur = FauxServeur(h)
        ancien = ("semaine_2005-01-13", "2005-01-12", "2005-01-20")          # période de E5c (9 jours)
        for r in fg.noeuds_mer(racine).itertuples():
            d = fc.telecharger((r.lat, r.lon), ancien[1], ancien[2], f"{ancien[0]}:{r.id}", fg.TYPE_REQUETE,
                               fc.Limiteur(9000, h.time, h.sleep), serveur, dormir=h.sleep)
            fg.ecrire_cache(racine, ancien[0], r.id, d)
        n = len(serveur.appels)

        def interdit(*a, **k):
            raise AssertionError("--plan ne doit rien télécharger")
        assert fg.main(["--semaine", "2005-01-13", "--plan"], http_get=interdit, dormir=h.sleep, horloge=h.time,
                       racine=racine) == 0
        sortie = capsys.readouterr().out
        assert "requêtes à envoyer : 5" in sortie and "5 réponse(s) en cache d'une autre durée" in sortie
        assert "≈ 5 appels" in sortie                                           # 1 appel par noeud sur 14 jours
        assert fg.main(["--semaine", "2005-01-13", "--pause", "0"], http_get=serveur, dormir=h.sleep,
                       horloge=h.time, racine=racine) == 0
        assert len(serveur.appels) == n + 5
        table = pd.read_parquet(racine / "data/weather/grille/semaine_2005-01-13.parquet")
        assert len(table) == 5 * 14 * 24 and str(table.time_utc.max()) == "2005-01-25 23:00:00"
        # le --assembler d'un cache d'une autre durée n'écrit rien (jamais de fichier de 9 jours sous ce nom)
        for f in fg.dossier_cache(racine, "semaine_2005-01-13").glob("*.json.gz"):
            f.unlink()
        for r in fg.noeuds_mer(racine).itertuples():
            d = fc.telecharger((r.lat, r.lon), ancien[1], ancien[2], f"{ancien[0]}:{r.id}", fg.TYPE_REQUETE,
                               fc.Limiteur(9000, h.time, h.sleep), serveur, dormir=h.sleep)
            fg.ecrire_cache(racine, ancien[0], r.id, d)
        assert fg.assembler(fg.noeuds_mer(racine), *fg.periode_semaine("2005-01-13"), racine) is None


if __name__ == "__main__":
    for nom, f in list(globals().items()):
        if nom.startswith("test_"):
            f()
            print(f"OK  {nom}")
