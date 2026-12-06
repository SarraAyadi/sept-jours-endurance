"""Étape E2 : appel des requêtes de neo4j/03_queries.cypher depuis Python.

Chaque fonction prend un client (src.kg.client.KG, ou tout objet qui a les méthodes
df() et ecrire()) et la configuration ; elle renvoie un DataFrame pandas prêt pour les
modèles (Q4 -> schedule_audit.py) ou pour le tableau de bord (Q1, Q2, Q3, alerte).

Paramètres lus dans config.yaml : graphe.route_id, carburant.hs_defaut_m ; l'identifiant du navire vient de data/kg/navire.csv.
"""
from __future__ import annotations

from functools import lru_cache

import pandas as pd

from src.config import RACINE, Config
from src.kg.client import requetes_du_fichier
from src.kg.preparation import DOSSIER_KG, REFERENCE

NOEUDS_IMPOSES = ["Ship", "Port", "Regulation", "WeatherZone", "Route", "Leg"]
RELATIONS_IMPOSEES = ["DEPARTS_FROM", "ARRIVES_AT", "CROSSES", "SUBJECT_TO", "APPLIES_TO"]
COLONNES_Q4 = ["seq", "from_id", "to_id", "d", "e", "lmax", "stay", "hs"]   # format de schedule_audit.py


@lru_cache(maxsize=None)
def Q() -> dict:
    """Les requêtes nommées de neo4j/03_queries.cypher."""
    return requetes_du_fichier("03_queries.cypher")


def id_navire(racine=RACINE) -> str:
    nav = pd.read_csv(racine / DOSSIER_KG / "navire.csv", dtype=str)
    return nav.loc[nav.propriete == "id", "valeur"].iloc[0]


def parametres(cfg: Config) -> dict:
    return {"ship": id_navire(), "route": cfg.v("graphe.route_id")}


# --------------------------------------------------------------------------- Q1

def q1_ports(kg, cfg: Config) -> pd.DataFrame:
    """Q1 : statut compatible / incompatible / inconnu de chaque port, avec les marges (m)."""
    p = parametres(cfg)
    df = kg.df(Q()["Q1_PORTS_COMPATIBLES"], ship=p["ship"])
    for c in ("marge_profondeur_m", "marge_longueur_m"):
        df[c] = pd.to_numeric(df[c], errors="coerce").round(2)
    return df.sort_values(["statut", "id"]).reset_index(drop=True)


def q1_ecrire(kg, cfg: Config) -> int:
    p = parametres(cfg)
    r = kg.ecrire(Q()["Q1_ECRIRE_COMPATIBLE_WITH"], ship=p["ship"])
    return int(r[0]["n"]) if r else 0


# --------------------------------------------------------------------------- Q2, M4, alerte

def q2_regles(kg, cfg: Config) -> pd.DataFrame:
    """Q2 : règles applicables, par tronçon (seq 1 à 6) et au navire (seq 0)."""
    p = parametres(cfg)
    df = kg.df(Q()["Q2_REGLES_APPLICABLES"], ship=p["ship"], route=p["route"])
    return df.sort_values(["seq", "regle"]).reset_index(drop=True)


def m4_statuts(kg, cfg: Config) -> tuple[int, int]:
    """M4, post-vérification de l'horaire publié : écrit SUBJECT_TO.status (navire, tronçons)."""
    p = parametres(cfg)
    a = kg.ecrire(Q()["M4_STATUTS_NAVIRE"], ship=p["ship"])
    b = kg.ecrire(Q()["M4_STATUTS_TRONCONS"], ship=p["ship"], route=p["route"])
    return (int(a[0]["n"]) if a else 0, int(b[0]["n"]) if b else 0)


def alerte(kg, cfg: Config) -> pd.DataFrame:
    """Alerte réglementaire du tableau de bord : violations d'abord, puis avertissements."""
    p = parametres(cfg)
    df = kg.df(Q()["ALERTE_REGLEMENTAIRE"], ship=p["ship"], route=p["route"])
    return df.sort_values(["gravite", "seq", "regle"]).reset_index(drop=True)


# --------------------------------------------------------------------------- Q3, Q4

def q3_zones(kg, cfg: Config, scenario: str) -> pd.DataFrame:
    """Q3 : zones météo du scénario dont Hs atteint le seuil de confort (INCONFORT ou DANGER)."""
    p = parametres(cfg)
    df = kg.df(Q()["Q3_ZONES_SENSIBLES"], ship=p["ship"], route=p["route"], scenario=str(scenario))
    return df.sort_values(["hs_m", "seq"], ascending=[False, True]).reset_index(drop=True)


def q4_entrees(kg, cfg: Config, scenario: str | None = None) -> pd.DataFrame:
    """Q4 : tableau d'entrée des modèles (même format que schedule_audit.entrees_provisoires).

    scenario = None : aucune météo de scénario, Hs = carburant.hs_defaut_m sur chaque tronçon.
    """
    p = parametres(cfg)
    df = kg.df(Q()["Q4_ENTREES_MODELES"], route=p["route"], scenario=str(scenario or REFERENCE),
               hs_defaut=float(cfg.v("carburant.hs_defaut_m")))
    df = df[COLONNES_Q4].sort_values("seq").reset_index(drop=True)
    df["seq"] = df["seq"].astype(int)
    for c in ("d", "e", "lmax", "stay", "hs"):
        df[c] = df[c].astype(float)
    return df


def horaire_publie(kg, cfg: Config) -> pd.DataFrame:
    """Horaire publié lu dans le graphe (E4), au format de schedule_audit (seq, port_id, arrivee_utc, depart_utc).

    Une ligne par port de la boucle : 0 = La Goulette au départ, 6 = La Goulette au retour.
    Contrôle : départ du tronçon suivant - arrivée = durée d'escale du graphe (stay_h).
    """
    p = parametres(cfg)
    t = kg.df(Q()["HORAIRE_PUBLIE"], route=p["route"]).sort_values("seq").reset_index(drop=True)
    t["seq"] = t["seq"].astype(int)
    for c in ("depart_utc", "arrivee_utc"):
        t[c] = pd.to_datetime(t[c], utc=True)
    lignes = [{"seq": 0, "port_id": t.from_id[0], "arrivee_utc": pd.NaT, "depart_utc": t.depart_utc[0]}]
    for k in range(len(t)):
        dep = t.depart_utc[k + 1] if k + 1 < len(t) else pd.NaT
        if k + 1 < len(t):
            if t.from_id[k + 1] != t.to_id[k]:
                raise ValueError(f"Graphe : le tronçon {k + 2} ne part pas du port d'arrivée du tronçon {k + 1}")
            escale = (dep - t.arrivee_utc[k]).total_seconds() / 3600
            if abs(escale - float(t.stay[k])) > 1e-6:
                raise ValueError(f"Graphe : escale de {t.to_id[k]} incohérente ({escale} h contre stay_h = {t.stay[k]})")
        lignes.append({"seq": k + 1, "port_id": t.to_id[k], "arrivee_utc": t.arrivee_utc[k], "depart_utc": dep})
    return pd.DataFrame(lignes)


# --------------------------------------------------------------------------- zones d'un scénario

def zones_scenario_ecrire(kg, scenario: str, zones: list[dict]) -> dict:
    if str(scenario) == REFERENCE:
        raise ValueError("Le nom « reference » est réservé aux zones sans Hs.")
    r = kg.ecrire(Q()["ZONES_SCENARIO_ECRIRE"], scenario=str(scenario), zones=zones)
    return r[0] if r else {"zones": 0, "crosses": 0}


def zones_scenario_supprimer(kg, scenario: str) -> None:
    kg.ecrire(Q()["ZONES_SCENARIO_SUPPRIMER"], scenario=str(scenario))


# --------------------------------------------------------------------------- Q5 et trace (Peng et al.)

def q5_ecrire(kg, cfg: Config, sid: str, kpis: dict, declencheurs: list[dict] | None = None) -> int:
    """Q5 : écrit le scénario, EVALUATES vers la route, TRIGGERED_BY vers ses déclencheurs.

    declencheurs : [{"id": "WZ_BALEARIC@2005-01-13", "motif": "..."}, ...] (zone, règle ou port).
    Renvoie le nombre de relations TRIGGERED_BY écrites.
    """
    r = kg.ecrire(Q()["Q5_ECRIRE_SCENARIO"], sid=sid, route=cfg.v("graphe.route_id"),
                  kpis=dict(kpis), declencheurs=list(declencheurs or []))
    return int(r[0]["declencheurs_ecrits"]) if r else 0


def apercu(kg, cfg: Config) -> pd.DataFrame:
    """Aperçu du graphe (page Garage, D-E6-25) : une ligne par arête orientée du sous-graphe du navire
    et de sa boucle (a_type, a_id, a_nom, rel, b_type, b_id, b_nom, part)."""
    return kg.df(Q()["APERCU_GRAPHE"], **parametres(cfg))


def trace(kg, sid: str) -> pd.DataFrame:
    return kg.df(Q()["TRACE_SCENARIO"], sid=sid)


def graphe_decisions(kg) -> pd.DataFrame:
    """Graphe des décisions (D-E6-26) : une ligne par flèche sortant d'un Scenario
    (scenario, kpis, rel, motif, type, cible, nom)."""
    return kg.df(Q()["GRAPHE_DECISIONS"])


def scenario_supprimer(kg, sid: str) -> None:
    kg.ecrire(Q()["SCENARIO_SUPPRIMER"], sid=sid)


# --------------------------------------------------------------------------- parcours et inventaire

def parcours(kg, cfg: Config) -> pd.DataFrame:
    return kg.df(Q()["PARCOURS_BOUCLE"], route=cfg.v("graphe.route_id"))


def inventaire(kg) -> tuple[dict, dict]:
    """({étiquette : nombre de noeuds}, {type : nombre de relations})."""
    n = kg.df(Q()["INVENTAIRE_NOEUDS"])
    r = kg.df(Q()["INVENTAIRE_RELATIONS"])
    return dict(zip(n.etiquette, n.n.astype(int))), dict(zip(r.relation, r.n.astype(int)))
