"""Étape E2 : construction du graphe de connaissances dans Neo4j, de bout en bout.

Utilisation (PowerShell, racine du dépôt, Neo4j lancé par « docker compose up -d ») :
    python -m src.kg.chargeur                 # prépare les CSV, vide la base, recharge tout
    python -m src.kg.chargeur --sans-meteo    # sans les zones des scénarios météo (Harry, 2005, 2003)
    python -m src.kg.chargeur --preparer      # écrit seulement data/kg/genere/*.csv (sans Neo4j)

Étapes :
    1. src/kg/preparation.py écrit data/kg/genere/*.csv à partir des données du dépôt ;
    2. neo4j/01_schema.cypher : contraintes d'unicité et index ;
    3. la base est vidée (le graphe est entièrement reconstruit à chaque chargement :
       les résultats de scénarios écrits par Q5 sont à réécrire ensuite) ;
    4. neo4j/02_load.cypher : noeuds et relations (LOAD CSV) ;
    5. zones des scénarios météo réels (requête ZONES_SCENARIO_ECRIRE) ;
    6. Q1 écrite (COMPATIBLE_WITH) et statuts de conformité M4 (SUBJECT_TO.status) ;
    7. inventaire, et liste de ce qui reste vide, avec la raison.

Lien avec le cours : partie 2, point 1 (graphe orienté à attributs) ; M4 de 6.7.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src import sortie_utf8
from src.config import RACINE, Config, charger_config
from src.kg import preparation as prep_mod
from src.kg import requetes as rq
from src.kg.client import ConnexionImpossible, KG


def charger(kg, cfg: Config, racine: Path = RACINE, avec_meteo: bool = True, vider: bool = True,
            journal=print) -> dict:
    """Construit le graphe. Renvoie {préparation, inventaire, vides} (utilisé par verifier_graphe.py)."""
    prep = prep_mod.preparer(cfg, racine, avec_meteo=avec_meteo)
    dossier = prep_mod.ecrire(prep, racine)
    journal(f"1. Fichiers préparés : {dossier.relative_to(racine)} ({len(prep.tables)} fichiers ; "
            f"ports : {prep.source_ports})")
    if getattr(kg, "prend_en_charge_schema", True):
        kg.executer_fichier("01_schema.cypher")
        journal("2. Schéma : contraintes d'unicité et index (01_schema.cypher)")
    if vider:
        kg.ecrire(rq.Q()["TOUT_SUPPRIMER"])
        journal("3. Base vidée")
    faits = kg.executer_fichier("02_load.cypher")
    journal(f"4. Chargement : {len(faits)} instructions de 02_load.cypher")
    for sc, zones in prep.zones_scenarios.items():
        r = rq.zones_scenario_ecrire(kg, sc, zones)
        journal(f"5. Scénario météo {sc} : {r['zones']} zones, {r['crosses']} relations CROSSES")
    if not prep.zones_scenarios:
        journal("5. Aucun scénario météo chargé (parquets de la grille absents)")
    n_compat = rq.q1_ecrire(kg, cfg)
    n_nav, n_leg = rq.m4_statuts(kg, cfg)
    journal(f"6. Q1 écrite : {n_compat} relation(s) COMPATIBLE_WITH ; M4 : {n_nav} statuts du navire, "
            f"{n_leg} statuts des tronçons (SUBJECT_TO)")
    noeuds, relations = rq.inventaire(kg)
    vides = elements_vides(kg, cfg, prep, noeuds, relations)
    return {"preparation": prep, "noeuds": noeuds, "relations": relations, "vides": vides}


def elements_vides(kg, cfg: Config, prep, noeuds: dict, relations: dict) -> list[str]:
    """Ce qui reste vide (ou incomplet) dans le graphe, avec la raison. Rien n'est inventé pour le remplir."""
    vides = []
    for e in rq.NOEUDS_IMPOSES:
        if noeuds.get(e, 0) == 0:
            vides.append(f"Noeud imposé {e} : AUCUN (anomalie)")
    for r in rq.RELATIONS_IMPOSEES:
        if relations.get(r, 0) == 0:
            vides.append(f"Relation imposée {r} : AUCUNE (anomalie)")
    inconnus = kg.df("MATCH (p:Port) WHERE p.max_draft_m IS NULL OR "
                     "(p.max_loa_unlimited <> true AND p.max_loa_m IS NULL) RETURN p.id AS id ORDER BY id")
    if len(inconnus):
        vides.append(f"Port : longueur maximale ou tirant d'eau admis non publiés pour {len(inconnus)} port(s) sur "
                     f"{noeuds.get('Port', 0)} ({', '.join(inconnus.id)}) : Q1 les classe « inconnu » (D-E1-03). "
                     f"Tirant d'air et nombre de postes : jamais publiés, propriétés absentes.")
    if relations.get("COMPATIBLE_WITH", 0) == 0:
        vides.append("COMPATIBLE_WITH : aucune relation, car aucun port n'a de tirant d'eau admis ET de longueur "
                     "connus et suffisants (jamais compatible par défaut).")
    charges = set(prep.zones_scenarios)
    manquants = [str(s) for s in cfg.v("graphe.scenarios_meteo") if str(s) not in charges]
    if manquants:
        vides.append(f"WeatherZone : pas de Hs pour {', '.join(manquants)} (parquet de la grille absent ou trop court). "
                     f"Les 5 zones de référence existent (géographie seule) ; Q3 ne renvoie rien sans scénario.")
    for e in ("Scenario",):
        if noeuds.get(e, 0) == 0:
            vides.append("Scenario, EVALUATES, TRIGGERED_BY : vides tant que les modèles n'écrivent pas leurs "
                         "résultats par Q5 (E5) ; testés par scripts/verifier_graphe.py puis effacés.")
    return vides


def afficher_inventaire(res: dict, journal=print) -> None:
    journal("\nInventaire du graphe")
    for e, n in sorted(res["noeuds"].items()):
        journal(f"  noeud    {e:12} {n:6d}{'   (imposé)' if e in rq.NOEUDS_IMPOSES else ''}")
    for r, n in sorted(res["relations"].items()):
        journal(f"  relation {r:16} {n:6d}{'   (imposée)' if r in rq.RELATIONS_IMPOSEES else ''}")
    if res["preparation"].messages:
        journal("\nMessages de la préparation")
        for m in res["preparation"].messages:
            journal(f"  - {m}")
    journal("\nCe qui reste vide, et pourquoi")
    for v in res["vides"] or ["rien"]:
        journal(f"  - {v}")


def main(argv=None) -> int:
    sortie_utf8()
    ap = argparse.ArgumentParser(description="Construit le graphe Neo4j du projet (étape E2).")
    ap.add_argument("--sans-meteo", action="store_true", help="ne pas charger les zones des scénarios météo")
    ap.add_argument("--preparer", action="store_true", help="écrire seulement data/kg/genere/*.csv (sans Neo4j)")
    a = ap.parse_args(argv)
    cfg = charger_config()
    if a.preparer:
        p = prep_mod.preparer(cfg, avec_meteo=not a.sans_meteo)
        d = prep_mod.ecrire(p)
        print(f"Écrit : {d.relative_to(RACINE)} ({', '.join(p.tables)})")
        for m in p.messages:
            print(f"  - {m}")
        return 0
    try:
        with KG() as kg:
            res = charger(kg, cfg, avec_meteo=not a.sans_meteo)
            afficher_inventaire(res)
    except ConnexionImpossible as e:
        print(e)
        return 2
    print("\nSuite : python scripts/verifier_graphe.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
