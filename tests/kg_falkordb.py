"""Banc d'essai du Cypher sans Neo4j : FalkorDB embarqué (paquet falkordblite), Linux et macOS.

Sert aux tests automatiques sur une machine où Neo4j n'est pas lancé (Linux ou macOS).
FalkorDB parle Cypher (openCypher) mais n'est PAS Neo4j :
pas de contraintes d'unicité « REQUIRE » (01_schema.cypher sauté). Sous Windows, le
paquet n'existe pas : les tests qui l'utilisent sont sautés ; le contrôle qui fait foi
est scripts/verifier_graphe.py sur le vrai Neo4j.

LOAD CSV : FalkorDB lit 'file:///...' dans /var/lib/FalkorDB/import, qui doit être un
lien vers le dossier data/ du dépôt (comme /import pour Neo4j dans docker-compose.yml).
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd

from src.kg.client import requetes_du_fichier

DOSSIER_IMPORT = Path("/var/lib/FalkorDB/import")


def disponible(racine: Path) -> bool:
    try:
        import redislite.falkordb_client  # noqa: F401
    except Exception:
        return False
    return DOSSIER_IMPORT.exists() and (DOSSIER_IMPORT / "waypoints.csv").exists() \
        and DOSSIER_IMPORT.resolve() == (racine / "data").resolve()


class KGFalkor:
    prend_en_charge_schema = False

    def __init__(self):
        from redislite.falkordb_client import FalkorDB
        self._dossier = tempfile.mkdtemp()
        self._db = FalkorDB(str(Path(self._dossier) / "kg.db"))
        self.g = self._db.select_graph("endurance")

    def executer(self, requete: str, **params) -> list[dict]:
        res = self.g.query(requete, params or None)
        noms = [h[1] if isinstance(h, (list, tuple)) else h for h in (res.header or [])]
        return [dict(zip(noms, ligne)) for ligne in res.result_set]

    def df(self, requete: str, **params) -> pd.DataFrame:
        res = self.g.query(requete, params or None)
        noms = [h[1] if isinstance(h, (list, tuple)) else h for h in (res.header or [])]
        return pd.DataFrame(res.result_set, columns=noms)

    ecrire = executer

    def executer_fichier(self, fichier, sauf=()):
        faits = []
        for nom, q in requetes_du_fichier(fichier).items():
            if nom not in sauf:
                self.executer(q)
                faits.append(nom)
        return faits

    def close(self):
        try:
            self._db.close()
        except Exception:
            pass
