"""Vérification de l'installation du projet « 7 jours d'endurance ».

Lancement, depuis la racine du dépôt, environnement virtuel activé :
    python scripts/verifier_installation.py            # tout, y compris Neo4j
    python scripts/verifier_installation.py --sans-neo4j

Chaque test affiche [OK] ou [ÉCHEC] avec une explication.
Le script s'arrête avec le code 1 si au moins un test échoue.
"""
from __future__ import annotations

import argparse
import importlib
import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
resultats: list[bool] = []


def verdict(ok: bool, message: str) -> None:
    """Affiche une ligne de résultat et la mémorise."""
    resultats.append(ok)
    print(f"[{'OK' if ok else 'ÉCHEC'}] {message}")


# --- 1. Version de Python -------------------------------------------------
def tester_python() -> None:
    v = sys.version_info
    verdict(v >= (3, 11), f"Python {v.major}.{v.minor}.{v.micro} (3.11 ou plus exigé)")


# --- 2. Paquets et leurs versions ----------------------------------------
# (nom du module à importer, nom du paquet pip)
PAQUETS = [("pandas", "pandas"), ("numpy", "numpy"), ("pyarrow", "pyarrow"),
           ("requests", "requests"), ("networkx", "networkx"), ("pulp", "pulp"),
           ("highspy", "highspy"), ("neo4j", "neo4j"), ("streamlit", "streamlit"),
           ("plotly", "plotly"), ("dotenv", "python-dotenv"), ("yaml", "pyyaml"),
           ("pytest", "pytest")]


def tester_paquets() -> None:
    from importlib.metadata import version as version_pip
    for module_nom, pip_nom in PAQUETS:
        try:
            importlib.import_module(module_nom)
            verdict(True, f"paquet {pip_nom} {version_pip(pip_nom)}")
        except ImportError as err:
            verdict(False, f"paquet {pip_nom} absent ({err}) : relancer pip install -r requirements.txt")

    # PuLP 4.x a changé d'interface (section 5.0 bis des notes) : on exige 3.x.
    try:
        import pulp
        majeure = int(pulp.__version__.split(".")[0])
        verdict(majeure == 3, f"PuLP en version 3.x (trouvé : {pulp.__version__})")
    except ImportError:
        pass


# --- 3. Solveur HiGHS sur un exemple du cours ----------------------------
def tester_highs() -> None:
    """TD Q10 (section 3.7 bis) : max 5x1 + 4x2, solution connue z* = 90, y* = (1 ; 2)."""
    try:
        import pulp
    except ImportError:
        verdict(False, "PuLP absent, test HiGHS impossible")
        return
    m = pulp.LpProblem("TD_Q10", pulp.LpMaximize)
    x1 = pulp.LpVariable("x1", lowBound=0)
    x2 = pulp.LpVariable("x2", lowBound=0)
    m += 5 * x1 + 4 * x2
    m += (x1 + 2 * x2 <= 20, "c1")
    m += (2 * x1 + x2 <= 35, "c2")
    try:
        m.solve(pulp.HiGHS(msg=False))
    except Exception as err:  # solveur introuvable ou mal installé
        verdict(False, f"HiGHS ne résout pas le TD Q10 ({err}) : installer highspy")
        return
    z = pulp.value(m.objective)
    # ATTENTION, convention de signe (constaté le 8 novembre 2026, PuLP 3.3.2 + highspy 1.15.1) :
    # avec HiGHS, PuLP renvoie les duals dans la convention de MINIMISATION, même pour un max.
    # Pour retrouver le y* du cours (prix marginal positif), on prend y = -pi sur un problème max.
    # (CBC, lui, renvoie directement +1 et +2.) Pour un problème min, comme M3, pas de changement.
    y = (-m.constraints["c1"].pi, -m.constraints["c2"].pi)
    ok = abs(z - 90) < 1e-6 and abs(y[0] - 1) < 1e-6 and abs(y[1] - 2) < 1e-6
    verdict(ok, f"HiGHS via PuLP : TD Q10 z* = {z:g} (attendu 90), y* = -pi = {y} (attendu (1, 2))")


# --- 4. NetworkX : Dijkstra sur l'exemple du cours ------------------------
def tester_networkx() -> None:
    """Graphe de la section 4.C, hypothèse B→E = 2 et C→D = 3 : plus court chemin A–B–E–F = 30."""
    try:
        import networkx as nx
    except ImportError:
        verdict(False, "NetworkX absent")
        return
    G = nx.DiGraph()
    G.add_weighted_edges_from([("A", "B", 10), ("A", "C", 15), ("B", "D", 20), ("C", "E", 12),
                               ("D", "F", 14), ("E", "F", 18), ("B", "E", 2), ("C", "D", 3)])
    chemin = nx.dijkstra_path(G, "A", "F")
    longueur = nx.dijkstra_path_length(G, "A", "F")
    verdict(longueur == 30, f"NetworkX Dijkstra : {'–'.join(chemin)} = {longueur} (attendu 30)")


# --- 5. Neo4j : connexion, version, dossier import -----------------------
def tester_neo4j() -> None:
    try:
        from dotenv import load_dotenv
        from neo4j import GraphDatabase
    except ImportError:
        verdict(False, "neo4j ou python-dotenv absent")
        return
    if not (RACINE / ".env").exists():
        verdict(False, "fichier .env absent : copier .env.example en .env")
        return
    load_dotenv(RACINE / ".env")
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    mdp = os.getenv("NEO4J_PASSWORD", "")
    try:
        with GraphDatabase.driver(uri, auth=(user, mdp)) as driver:
            driver.verify_connectivity()
            enregistrements, _, _ = driver.execute_query(
                "CALL dbms.components() YIELD name, versions RETURN name, versions[0] AS v")
            nom, version = enregistrements[0]["name"], enregistrements[0]["v"]
            verdict(version.startswith("5."), f"Neo4j joignable sur {uri} : {nom} {version}")
            # Le dossier data/ du dépôt doit être visible comme dossier import de Neo4j.
            # LOAD CSV lit data/SOURCES.md ligne par ligne : on compte simplement les lignes.
            enregistrements, _, _ = driver.execute_query(
                "LOAD CSV FROM 'file:///SOURCES.md' AS ligne RETURN count(ligne) AS n")
            n = enregistrements[0]["n"]
            verdict(n > 0, f"dossier data/ monté sur /import : SOURCES.md lu ({n} lignes)")
    except Exception as err:
        verdict(False, f"Neo4j injoignable sur {uri} ({type(err).__name__} : {err}). "
                       "Vérifier « docker compose ps » et le mot de passe du .env")


def main() -> None:
    parser = argparse.ArgumentParser(description="Vérifie l'installation du projet.")
    parser.add_argument("--sans-neo4j", action="store_true", help="ne pas tester Neo4j")
    args = parser.parse_args()

    print("=== Vérification de l'installation : « 7 jours d'endurance » ===")
    tester_python()
    tester_paquets()
    tester_highs()
    tester_networkx()
    if not args.sans_neo4j:
        tester_neo4j()

    echecs = resultats.count(False)
    print(f"=== {len(resultats) - echecs}/{len(resultats)} tests réussis ===")
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
