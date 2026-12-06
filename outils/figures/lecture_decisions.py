"""Lecture de l'export CSV de Neo4j Browser pour le graphe des décisions.

Requête : MATCH p=(sc:Scenario)-[:TRIGGERED_BY|EVALUATES]->(n) RETURN p
Chaque ligne est un chemin (Scenario)-[relation]->(nœud) ; on ne garde que ce qui est écrit.
"""
import csv
import re

csv.field_size_limit(10**9)

MOTIF_CHEMIN = re.compile(
    r"\(:Scenario \{(.*?)\}\)-\[:(\w+)(?: \{(.*?)\})?\]->\(:(\w+) \{(.*)\}\)\s*$"
)


def proprietes(texte):
    """Découpe « cle: valeur, cle: valeur » (les listes entre crochets restent entières)."""
    props = {}
    morceaux = re.split(r"(, (?=[a-zA-Z_0-9]+: ))", texte)
    for m in morceaux:
        if m == ", ":
            continue
        if ": " in m:
            k, v = m.split(": ", 1)
            props[k.strip()] = v.strip()
    return props


def lire(chemin):
    """Renvoie (scenarios, noeuds, arcs).

    scenarios : {id: propriétés} ; noeuds : {id: (étiquette, propriétés)} ;
    arcs : liste de (id du scénario, relation, id du nœud, propriétés de la relation).
    """
    scenarios, noeuds, arcs = {}, {}, []
    with open(chemin, encoding="utf-8") as f:
        lignes = list(csv.reader(f))[1:]
    for (p,) in lignes:
        corps, rel, props_rel, etiquette, corps_n = MOTIF_CHEMIN.match(p).groups()
        sc = proprietes(corps)
        n = proprietes(corps_n)
        scenarios[sc["id"]] = sc
        noeuds[n["id"]] = (etiquette, n)
        arcs.append((sc["id"], rel, n["id"], proprietes(props_rel or "")))
    return scenarios, noeuds, arcs


def nombre(x, d=1):
    """Nombre à la française : virgule décimale, espace pour les milliers."""
    return f"{float(x):,.{d}f}".replace(",", " ").replace(".", ",")
