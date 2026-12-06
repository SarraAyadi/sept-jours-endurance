"""Étape E2 : connexion à Neo4j et lecture des fichiers Cypher du dossier neo4j/.

    from src.kg.client import KG, requetes_du_fichier
    with KG() as kg:                                   # lit NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD dans .env
        df = kg.df("MATCH (p:Port) RETURN p.id AS id")    # résultat en DataFrame pandas
        kg.ecrire("MATCH (n) DETACH DELETE n")            # écriture

Les fichiers neo4j/*.cypher sont découpés en instructions nommées : chaque instruction
est précédée d'une ligne « // @nom NOM » et finit par « ; ». Les lignes de commentaire
(« // ... ») sont retirées avant l'envoi.

Lien avec le cours : partie 2, point 1 (le graphe de connaissances est un graphe orienté
à attributs, interrogé ici depuis Python).
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pandas as pd

from src.config import RACINE

DOSSIER_CYPHER = RACINE / "neo4j"
_NOM = re.compile(r"^\s*//\s*@nom\s+(\S+)")


class ConnexionImpossible(RuntimeError):
    """Neo4j injoignable ou identifiants refusés (message en clair pour Sarra)."""


def requetes_du_fichier(fichier: str | Path) -> dict[str, str]:
    """{nom : requête} dans l'ordre du fichier (commentaires retirés, « ; » final retiré)."""
    chemin = Path(fichier)
    if not chemin.is_absolute():
        chemin = DOSSIER_CYPHER / chemin
    requetes, nom, lignes = {}, None, []

    def fermer():
        texte = "\n".join(lignes).strip().rstrip(";").strip()
        if nom and texte:
            requetes[nom] = texte

    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        m = _NOM.match(ligne)
        if m:
            fermer()
            nom, lignes = m.group(1), []
        elif ligne.strip().startswith("//") or not ligne.strip():
            continue
        else:
            lignes.append(ligne.rstrip())
    fermer()
    return requetes


class KG:
    """Client Neo4j minimal : df() pour lire, ecrire() pour écrire, close() pour fermer."""

    prend_en_charge_schema = True        # contraintes et index de Neo4j (01_schema.cypher)

    def __init__(self, uri: str | None = None, user: str | None = None, password: str | None = None,
                 database: str | None = None):
        try:
            from dotenv import load_dotenv
            load_dotenv(RACINE / ".env")
        except ImportError:                      # python-dotenv absent : variables d'environnement seules
            pass
        from neo4j import GraphDatabase
        from neo4j.exceptions import AuthError, ServiceUnavailable
        self._erreurs = (AuthError, ServiceUnavailable)
        self.uri = uri or os.getenv("NEO4J_URI", "bolt://localhost:7687")
        user = user or os.getenv("NEO4J_USER", "neo4j")
        password = password or os.getenv("NEO4J_PASSWORD")
        if not password:
            raise ConnexionImpossible("Mot de passe Neo4j absent : copier .env.example en .env et le remplir.")
        self.database = database
        self.driver = GraphDatabase.driver(self.uri, auth=(user, password))
        try:
            self.driver.verify_connectivity()
        except self._erreurs as e:
            self.driver.close()
            raise ConnexionImpossible(
                f"Neo4j injoignable sur {self.uri} ({type(e).__name__}). Vérifier que Docker Desktop tourne, "
                f"puis : docker compose up -d   (attendre « healthy » : docker compose ps). "
                f"Vérifier aussi le mot de passe de .env.") from e

    # -- lecture et écriture
    def executer(self, requete: str, **params) -> list[dict]:
        records, _, _ = self.driver.execute_query(requete, params, database_=self.database)
        return [r.data() for r in records]

    def df(self, requete: str, **params) -> pd.DataFrame:
        records, _, keys = self.driver.execute_query(requete, params, database_=self.database)
        return pd.DataFrame([r.data() for r in records], columns=keys)

    def ecrire(self, requete: str, **params) -> list[dict]:
        return self.executer(requete, **params)

    def executer_fichier(self, fichier: str | Path, sauf: tuple = ()) -> list[str]:
        """Exécute toutes les instructions d'un fichier .cypher, dans l'ordre. Renvoie leurs noms."""
        faits = []
        for nom, q in requetes_du_fichier(fichier).items():
            if nom in sauf:
                continue
            self.executer(q)
            faits.append(nom)
        return faits

    # -- fermeture
    def close(self) -> None:
        self.driver.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
