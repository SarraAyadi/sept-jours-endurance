"""Étape E2 : vérification du graphe Neo4j, requête par requête, contre des résultats
attendus CALCULÉS À LA MAIN (détail des calculs en commentaire à côté de chaque valeur).

Utilisation (PowerShell, racine du dépôt, Neo4j lancé : docker compose up -d) :
    python scripts/verifier_graphe.py              # vérifie le graphe déjà chargé
    python scripts/verifier_graphe.py --charger    # le reconstruit d'abord (src.kg.chargeur)

Contrôles :
    0. cohérence des données (navire, pied de pilote, zones disjointes)
    1. inventaire : chaque noeud et chaque relation imposés existent, en nombre attendu
    2. CROSSES : zones traversées par chaque tronçon et parts (calcul à la main)
    3. Q1 : ports compatibles (à la main, = data/ports_q1_apercu.csv, = compatibilite_q1)
    4. Q2 : règles applicables, tronçon par tronçon
    5. alerte réglementaire (statuts M4)
    6. Q3 et Q4 sur un scénario de contrôle aux valeurs de Hs choisies à la main
    7. Q3 et Q4 sur les scénarios réels chargés (contre un second calcul en pandas)
    8. Q4 sans scénario = entrees_provisoires de schedule_audit.py (E4a)
    9. Q5, TRIGGERED_BY et trace d'un scénario (écrits, relus, puis effacés)
   10. parcours de la boucle par NEXT
Sortie : un rapport « OK / ÉCHEC » par contrôle ; code de sortie 1 si un contrôle échoue.
Le scénario de contrôle et le scénario Q5 sont effacés à la fin : le graphe est laissé intact.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import pandas as pd

from src import sortie_utf8
from src.config import Config, charger_config
from src.data.fetch_ports import compatibilite_q1
from src.data.reference import NAVIRE
from src.kg import preparation as prep_mod
from src.kg import requetes as rq

TOL = 1e-3                     # tolérance numérique (Neo4j : flottants 64 bits ; le banc d'essai : 32 bits)

# --------------------------------------------------------------------------- attendus (à la main)

# Q4 sans scénario. Heures depuis l'appareillage de La Goulette (jeudi 4 juin 2026, 17:00 UTC),
# lues dans data/horaire_publie_utc.csv ; fenêtre = arrivée publiée ± 1 h (escales.delta_fenetre_h) ;
# distances searoute de data/legs_searoute.csv (coordonnées du WPI, fin de E1) ; Hs = 0,5 m
# (carburant.hs_defaut_m).
#   Palerme   05/06 07:00 UTC -> 14 h      Naples    06/06 04:30 -> 35,5 h   Livourne  07/06 07:00 -> 62 h
#   Marseille 08/06 08:00 -> 87 h          Barcelone 09/06 06:00 -> 109 h    La Goulette 11/06 07:00 -> 158 h
#   escales : 9 ; 10 ; 10 ; 9 ; 10 ; 10 h (La Goulette : escale avant la croisière suivante)
ATTENDU_Q4 = [
    (1, "TNLGN", "ITPMO", 191.9, 13.0, 15.0, 9.0),
    (2, "ITPMO", "ITNAP", 169.5, 34.5, 36.5, 10.0),
    (3, "ITNAP", "ITLIV", 280.2, 61.0, 63.0, 10.0),
    (4, "ITLIV", "FRMRS", 257.0, 86.0, 88.0, 9.0),
    (5, "FRMRS", "ESBCN", 195.7, 108.0, 110.0, 10.0),
    (6, "ESBCN", "TNLGN", 499.8, 157.0, 159.0, 10.0),
]
DISTANCE_BOUCLE = 1594.1       # 191,9 + 169,5 + 280,2 + 257,0 + 195,7 + 499,8
ESCALES_ENTRE_TRONCONS = 48.0  # 9 + 10 + 10 + 9 + 10 (T1 -> T6) ; La Goulette (10 h) sur NEXT T6 -> T1

# Zones météo traversées (rectangles de 6.6.4, polylignes searoute), lues sur les coordonnées :
#   T1 La Goulette -> Palerme : entre dans le canal de Sicile à lon 10,5 (lat 36,92), en sort à
#      lat 38,0 (lon 11,85) ; segment presque droit : 64,9 nm en latitude, 64,5 en longitude
#      (1,354° x 60 x cos 37,5°), soit 91,5 nm sur 191,9 -> 0,477. Puis 38,0 à 38,3 : aucune zone.
#   T2 Palerme -> Naples : Tyrrhénienne dès lat 38,5 (lon 13,46) jusqu'à Naples (40,83 ; 14,28) :
#      140,0 nm en latitude, 37,8 en longitude -> 145,0 nm sur 169,5 -> 0,856.
#   T3 Naples -> Livourne : Tyrrhénienne jusqu'à lat 42,5 ; Ligure quand lon < 10,5 (lat 42,89).
#   T4 Livourne -> Marseille : Ligure tant que lon >= 7 ; Lion depuis (42,8 ; 6,0) : 41,6 + 9,3 +
#      2,3 = 53,2 nm sur 257,0 -> 0,207.
#   T5 Marseille -> Barcelone : Lion tant que lat >= 42 ; Baléares dès lat 41,5.
#   T6 Barcelone -> La Goulette : Baléares jusqu'à lon 5,0 (lat 40,03) : 3,0 + 13,1 + 26,4 + 25,5 +
#      30,3 + 36,3 + 18,6 = 153,1 nm sur 499,8 -> 0,306 ; ensuite aucune zone (lon < 10,5 au sud).
ATTENDU_ZONES = {
    "T1": {"WZ_SICILY": 0.477},
    "T2": {"WZ_TYRRHENIAN": 0.856},
    "T3": {"WZ_TYRRHENIAN": None, "WZ_LIGURIAN": None},
    "T4": {"WZ_LIGURIAN": None, "WZ_LION": 0.207},
    "T5": {"WZ_LION": None, "WZ_BALEARIC": None},
    "T6": {"WZ_BALEARIC": 0.306},
}
TOL_PART = 0.01                # calcul à plat à la main contre l'orthodromie du code
# Zones réglementaires : ECA = toute la Méditerranée (part 1 partout). PSSA : polygone officiel
# (MEPC.380(80), points A à J ; côté nord fermé à terre). T1 et T2 restent au sud-est de la ligne
# I-J et de la côte sarde : hors PSSA. T4 et T5 : entièrement dedans.
#   T3 : coupe la ligne I-J (lat - 41,153 = 0,6014 x (lon - 9,520)) sur le segment (42,00 ; 11,36) ->
#        (42,20 ; 11,10), en (42,146 ; 11,170) ; de là à Livourne : 4,5 + 45,6 + 34,9 + 10,9 + 0,9
#        = 96,8 nm sur 280,2 -> 0,345.
#   T6 : coupe la ligne F-G (lat = 39,856 + 0,395 x (lon - 2,269)) vers (40,54 ; 4,00) ; de Barcelone
#        à ce point : 3,0 + 13,1 + 26,4 + 25,5 + 30,3 = 98,3 nm sur 499,8 -> 0,197.
ATTENDU_REGLES_ZONE = {
    "T1": {"MED_SOX_ECA": 1.0}, "T2": {"MED_SOX_ECA": 1.0},
    "T3": {"MED_SOX_ECA": 1.0, "NWMED_PSSA": 0.345}, "T4": {"MED_SOX_ECA": 1.0, "NWMED_PSSA": 1.0},
    "T5": {"MED_SOX_ECA": 1.0, "NWMED_PSSA": 1.0}, "T6": {"MED_SOX_ECA": 1.0, "NWMED_PSSA": 0.197},
}

# Q1 : tirant d'eau du navire 8,75 m, longueur 315,83 m (6.4). max_draft_m et max_loa_m lus dans
# data/ports.csv (E1). Compatible si 8,75 <= max_draft_m ET (longueur non limitée OU max_loa_m >= 315,83).
#   marge de profondeur = max_draft_m - 8,75 ; marge de longueur = max_loa_m - 315,83
#   TNLGN 8,80 - 8,75 = 0,05 ; longueur non publiée          -> inconnu
#   ITPMO 11,50 -> 2,75 ; ITNAP 10,17 -> 1,42 ; FRMRS 10,90 -> 2,15 ; ITCAG 10,90 -> 2,15 ;
#   ITCVV 12,30 -> 3,55 ; ESVLC 13,50 -> 4,75 ; ESPMI 11,50 -> 2,75 : longueur non publiée -> inconnu
#   ITLIV 12,00 -> 3,25 ; 360 - 315,83 = 44,17                 -> compatible
#   ESBCN 9,70 -> 0,95 ; longueur non limitée                  -> compatible
#   MTMLA 10,50 -> 1,75 ; 360 -> 44,17                         -> compatible
#   ITGOA 10,00 -> 1,25 ; longueur non limitée                 -> compatible
#   FRTLN 9,00 -> 0,25 ; 340 -> 24,17                          -> compatible
#   ESTAR 18,00 -> 9,25 ; 362 -> 46,17                         -> compatible
# Soit 6 compatibles, 8 inconnus, aucun incompatible (00.8, 18 novembre 2026).
ATTENDU_Q1 = {
    "TNLGN": ("inconnu", 0.05, None), "ITPMO": ("inconnu", 2.75, None), "ITNAP": ("inconnu", 1.42, None),
    "ITLIV": ("compatible", 3.25, 44.17), "FRMRS": ("inconnu", 2.15, None), "ESBCN": ("compatible", 0.95, None),
    "MTMLA": ("compatible", 1.75, 44.17), "ITCAG": ("inconnu", 2.15, None), "ITCVV": ("inconnu", 3.55, None),
    "ITGOA": ("compatible", 1.25, None), "FRTLN": ("compatible", 0.25, 24.17), "ESVLC": ("inconnu", 4.75, None),
    "ESTAR": ("compatible", 9.25, 46.17), "ESPMI": ("inconnu", 2.75, None),
}

# Q2 : règles applicables. Par tronçon : ECA (zone traversée) ; SOLAS (zones météo traversées,
# toutes les jambes en traversent au moins une) ; EU ETS (port de l'UE au départ ou à l'arrivée :
# T6 part de Barcelone) ; accès au port d'arrivée ; PSSA si traversée ; taxe de Barcelone (arrivée
# à Barcelone, T5). Navire (seq 0) : les 6 règles « niveau navire » (jauge 171 598 >= 5 000).
ARRIVEE = {"T1": "ITPMO", "T2": "ITNAP", "T3": "ITLIV", "T4": "FRMRS", "T5": "ESBCN", "T6": "TNLGN"}
COMMUNES = {"MED_SOX_ECA", "SOLAS_WEATHER", "EU_ETS_MARITIME"}
ATTENDU_Q2 = {
    "navire": {"MARPOL_VI_14_GLOBAL", "MED_SOX_ECA", "EU_ETS_MARITIME", "FUELEU_MARITIME", "IMO_CII", "SOLAS_WEATHER"},
    "T1": COMMUNES | {"PORT_ACCESS_ITPMO"},
    "T2": COMMUNES | {"PORT_ACCESS_ITNAP"},
    "T3": COMMUNES | {"PORT_ACCESS_ITLIV", "NWMED_PSSA"},
    "T4": COMMUNES | {"PORT_ACCESS_FRMRS", "NWMED_PSSA"},
    "T5": COMMUNES | {"PORT_ACCESS_ESBCN", "NWMED_PSSA", "BCN_CRUISE_TAX"},
    "T6": COMMUNES | {"PORT_ACCESS_TNLGN", "NWMED_PSSA"},
}

# Scénario de contrôle : Hs choisis à la main (pas de la météo réelle), effacés après usage.
# Seuils du navire : confort 2,5 m, sécurité 5,0 m (config.yaml, navire_meteo).
HS_CONTROLE = {"WZ_LION": 6.0, "WZ_BALEARIC": 3.0, "WZ_SICILY": 2.5, "WZ_TYRRHENIAN": 1.0, "WZ_LIGURIAN": 2.4}
# Q3 : zones traversées avec Hs >= 2,5 : Lion (T4, T5 : 6,0 >= 5,0 -> DANGER), Baléares (T5, T6 :
# 3,0 -> INCONFORT), Sicile (T1 : 2,5 = seuil -> INCONFORT, test « >= »). Ligure 2,4 et Tyrrhénienne
# 1,0 : sous le seuil. Tri par Hs décroissant puis tronçon.
ATTENDU_Q3_CONTROLE = [("T4", "WZ_LION", 6.0, "DANGER"), ("T5", "WZ_LION", 6.0, "DANGER"),
                       ("T5", "WZ_BALEARIC", 3.0, "INCONFORT"), ("T6", "WZ_BALEARIC", 3.0, "INCONFORT"),
                       ("T1", "WZ_SICILY", 2.5, "INCONFORT")]
# Q4 : Hs du tronçon = max des zones traversées : T1 2,5 ; T2 1,0 ; T3 max(1,0 ; 2,4) = 2,4 ;
# T4 max(2,4 ; 6,0) = 6,0 ; T5 max(6,0 ; 3,0) = 6,0 ; T6 3,0.
ATTENDU_Q4_CONTROLE_HS = [2.5, 1.0, 2.4, 6.0, 6.0, 3.0]
SCENARIO_CONTROLE = "CONTROLE_E2"
SCENARIO_Q5 = "E2_CONTROLE_Q5"

# Inventaire sans scénario météo : 8 règles + 14 règles d'accès = 22 ;
# 400 points de grille (386 de mer + 14 ports) ; NEXT = 2 439 arêtes de grille (2 393 en mer + 46 accès
# aux ports, data/waypoints_next.csv après D-E1-15) + 6 entre tronçons = 2 445 ;
# CROSSES = 9 vers les zones (1+1+2+2+2+1) + 10 vers les règles (6 ECA + 4 PSSA) ;
# APPLIES_TO = 13 (EU ETS, ports de l'UE) + 14 (ECA) + 1 (taxe) + 14 (accès) + 5 (SOLAS, zones) = 47 ;
# SUBJECT_TO = 6 (navire) + 4+4+5+5+6+5 (tronçons, ATTENDU_Q2) = 35 ;
# COMPATIBLE_WITH = 6 (ports compatibles de Q1).
ATTENDU_NOEUDS = {"Ship": 1, "Port": 14, "Regulation": 22, "WeatherZone": 5, "Route": 1, "Leg": 6, "Waypoint": 400}
ATTENDU_RELATIONS = {"DEPARTS_FROM": 6, "ARRIVES_AT": 6, "HAS_LEG": 6, "ASSIGNED_TO": 1, "CROSSES": 19,
                     "APPLIES_TO": 47, "SUBJECT_TO": 35, "NEXT": 2445, "IS_PORT": 14, "COMPATIBLE_WITH": 6}


# --------------------------------------------------------------------------- rapport

class Rapport:
    def __init__(self):
        self.lignes = []

    def note(self, nom: str, ok: bool, detail: str = "") -> bool:
        self.lignes.append((nom, bool(ok), detail))
        print(f"  [{'OK' if ok else 'ÉCHEC'}] {nom}" + (f" : {detail}" if detail else ""))
        return ok

    @property
    def echecs(self):
        return [l for l in self.lignes if not l[1]]


def proche(a, b, tol=TOL) -> bool:
    return a is not None and b is not None and not (isinstance(a, float) and math.isnan(a)) and abs(float(a) - float(b)) <= tol


# --------------------------------------------------------------------------- contrôles

def c0_coherence(cfg: Config, r: Rapport, racine: Path) -> None:
    print("\n0. Cohérence des données")
    nav, _ = prep_mod.navire(cfg, racine)
    ecarts = [k for k in ("draft_m", "loa_m", "beam_m", "air_draft_m") if not proche(nav[k].iloc[0], NAVIRE[k])]
    r.note("navire.csv = src/data/reference.py (tirant d'eau, longueur, largeur, tirant d'air)", not ecarts,
           f"écarts : {ecarts}" if ecarts else "8,75 m ; 315,83 m ; 43 m ; 65 m")
    q1py = compatibilite_q1(pd.read_csv(racine / "data" / "ports.csv"))
    apercu = pd.read_csv(racine / "data" / "ports_q1_apercu.csv")
    r.note("compatibilite_q1 (Python) = data/ports_q1_apercu.csv (fichier de E1)",
           list(q1py.statut_q1) == list(apercu.statut_q1), "")
    seuils = (cfg.v("navire_meteo.hs_confort_m"), cfg.v("navire_meteo.hs_max_m"))
    r.note("seuils du navire = ceux des attendus à la main (2,5 m et 5,0 m)", seuils == (2.5, 5.0), f"{seuils}")
    paires = prep_mod.verifier_zones_disjointes(prep_mod.zones_reference(racine))
    r.note("rectangles des zones météo disjoints (6.6.4)", not paires, f"chevauchements : {paires}" if paires else "")


def c1_inventaire(kg, cfg: Config, r: Rapport, n_scenarios: int) -> None:
    print("\n1. Inventaire : noeuds et relations")
    noeuds, rels = rq.inventaire(kg)
    for e in rq.NOEUDS_IMPOSES:
        r.note(f"noeud imposé {e} peuplé", noeuds.get(e, 0) > 0, f"{noeuds.get(e, 0)}")
    for t in rq.RELATIONS_IMPOSEES:
        r.note(f"relation imposée {t} peuplée", rels.get(t, 0) > 0, f"{rels.get(t, 0)}")
    att_n = dict(ATTENDU_NOEUDS, WeatherZone=5 + 5 * n_scenarios)
    att_r = dict(ATTENDU_RELATIONS, CROSSES=19 + 9 * n_scenarios)
    for e, n in att_n.items():
        r.note(f"nombre de {e}", noeuds.get(e, 0) == n, f"{noeuds.get(e, 0)} (attendu {n})")
    for t, n in att_r.items():
        r.note(f"nombre de {t}", rels.get(t, 0) == n, f"{rels.get(t, 0)} (attendu {n})")
    # Les Scenario écrits par les modèles (E4 et E5, propriété « etape ») sont légitimes ;
    # seul un Scenario de contrôle oublié par ce script serait un résidu.
    res = kg.df("MATCH (s:Scenario) WHERE s.etape IS NULL RETURN count(s) AS n")
    n_res = int(res.n.iloc[0]) if len(res) else 0
    r.note("aucun Scenario de contrôle résiduel (ceux de E4 et E5 sont gardés)", n_res == 0,
           f"{n_res} (Scenario des modèles : {noeuds.get('Scenario', 0) - n_res})")


def c2_croisements(kg, r: Rapport) -> None:
    print("\n2. CROSSES : zones traversées et parts")
    df = kg.df("MATCH (l:Leg)-[c:CROSSES]->(w:WeatherZone {scenario: 'reference'}) "
               "RETURN l.troncon AS t, w.id AS z, c.share AS part")
    for t, att in ATTENDU_ZONES.items():
        obt = {z: p for z, p in zip(df[df.t == t].z, df[df.t == t].part)}
        r.note(f"{t} : zones météo traversées", set(obt) == set(att), f"{sorted(obt)} (attendu {sorted(att)})")
        for z, p in att.items():
            if p is not None and z in obt:
                r.note(f"{t} : part dans {z}", proche(obt[z], p, TOL_PART), f"{obt[z]:.3f} (à la main {p})")
        r.note(f"{t} : somme des parts <= 1 (zones disjointes)", sum(obt.values()) <= 1 + TOL, f"{sum(obt.values()):.3f}")
    dr = kg.df("MATCH (l:Leg)-[c:CROSSES]->(g:Regulation) RETURN l.troncon AS t, g.id AS g, c.share AS part")
    for t, att in ATTENDU_REGLES_ZONE.items():
        obt = {g: p for g, p in zip(dr[dr.t == t].g, dr[dr.t == t].part)}
        r.note(f"{t} : zones réglementaires traversées", set(obt) == set(att), f"{sorted(obt)}")
        for g, p in att.items():
            if p is not None and g in obt:
                r.note(f"{t} : part dans {g}", proche(obt[g], p, TOL_PART), f"{obt[g]:.3f} (attendu {p})")


def c3_q1(kg, cfg: Config, r: Rapport, racine: Path) -> None:
    print("\n3. Q1 : ports compatibles avec le navire")
    q1 = rq.q1_ports(kg, cfg).set_index("id")
    r.note("Q1 renvoie les 14 ports", len(q1) == 14, f"{len(q1)}")
    ecarts = []
    for p, (statut, mp, ml) in ATTENDU_Q1.items():
        if p not in q1.index:
            ecarts.append(f"{p} absent")
            continue
        o = q1.loc[p]
        if o.statut != statut or not proche(o.marge_profondeur_m, mp, 0.005) or \
                (ml is None) != pd.isna(o.marge_longueur_m) or (ml is not None and not proche(o.marge_longueur_m, ml, 0.005)):
            ecarts.append(f"{p} : {o.statut}, {o.marge_profondeur_m}, {o.marge_longueur_m}")
    r.note("Q1 = tableau calculé à la main (statut, marges de profondeur et de longueur)", not ecarts,
           f"{dict(q1.statut.value_counts())}" if not ecarts else f"{ecarts}")
    apercu = pd.read_csv(racine / "data" / "ports_q1_apercu.csv").set_index("id")
    diff = [p for p in apercu.index if p not in q1.index or q1.loc[p, "statut"] != apercu.loc[p, "statut_q1"]
            or not proche(q1.loc[p, "marge_profondeur_m"], apercu.loc[p, "marge_profondeur_m"], 0.005)]
    r.note("Q1 (Neo4j) = data/ports_q1_apercu.csv (Python, E1) port par port", not diff,
           f"différences : {diff}" if diff else "6 compatibles, 8 inconnus")
    cw = kg.df("MATCH (:Ship)-[c:COMPATIBLE_WITH]->(p:Port) RETURN p.id AS id ORDER BY id")
    att = sorted(p for p, v in ATTENDU_Q1.items() if v[0] == "compatible")
    r.note("COMPATIBLE_WITH = les 6 ports compatibles", list(cw.id) == att, f"{list(cw.id)}")


def c4_q2(kg, cfg: Config, r: Rapport) -> None:
    print("\n4. Q2 : règles applicables au navire sur la route")
    q2 = rq.q2_regles(kg, cfg)
    for t, att in ATTENDU_Q2.items():
        obt = set(q2.loc[q2.troncon == t, "regle"])
        r.note(f"Q2, {t}", obt == att, f"{len(obt)} règles" if obt == att
               else f"en trop : {sorted(obt - att)} ; manquantes : {sorted(att - obt)}")
    r.note("Q2 : nombre total de lignes", len(q2) == 35, f"{len(q2)} (attendu 6 + 4+4+5+5+6+5 = 35)")


def alerte_attendue() -> set:
    """(tronçon, règle, statut) attendus dans l'alerte, calculés à la main.

    Navire : FuelEU et CII non évalués (2). Taxe de Barcelone : escale de 10 h < 12 h sur T5 (1).
    PSSA traversée par T3 à T6 (4). Accès au port d'arrivée « inconnu » (Q1) : Palerme (T1),
    Naples (T2), Marseille (T4), La Goulette (T6) (4) ; Livourne (T3) et Barcelone (T5) sont
    compatibles, donc sans alerte. Soit 11 avertissements, aucune violation.
    """
    att = {("navire", "FUELEU_MARITIME", "warning"), ("navire", "IMO_CII", "warning"),
           ("T5", "BCN_CRUISE_TAX", "warning")} | {(t, "NWMED_PSSA", "warning") for t in ("T3", "T4", "T5", "T6")}
    for t, p in ARRIVEE.items():
        s = ATTENDU_Q1[p][0]
        if s != "compatible":
            att.add((t, f"PORT_ACCESS_{p}", "violation" if s == "incompatible" else "warning"))
    return att


def c5_alerte(kg, cfg: Config, r: Rapport) -> None:
    print("\n5. Alerte réglementaire (statuts M4 de SUBJECT_TO)")
    al = rq.alerte(kg, cfg)
    obt = set(zip(al.troncon, al.regle, al.statut))
    att = alerte_attendue()
    r.note("alerte = liste calculée à la main", obt == att,
           f"{len(obt)} lignes" if obt == att else f"en trop : {sorted(obt - att)} ; manquantes : {sorted(att - obt)}")
    r.note("violations en tête de liste", list(al.gravite) == sorted(al.gravite), "")
    st = kg.df("MATCH (l:Leg {troncon: 'T6'})-[s:SUBJECT_TO]->(:Regulation {id: 'EU_ETS_MARITIME'}) "
               "RETURN s.status AS statut, s.couverture AS c")
    r.note("EU ETS sur T6 (Barcelone -> La Goulette) : ok, couverture 50 %",
           len(st) == 1 and st.statut[0] == "ok" and proche(st.c[0], 0.5), st.to_dict("records").__str__())


def c6_controle(kg, cfg: Config, r: Rapport) -> None:
    print(f"\n6. Q3 et Q4 sur le scénario de contrôle {SCENARIO_CONTROLE} (Hs choisis à la main)")
    zones = [{"zone_id": z, "hs_m": h, "hs_mean_m": h, "part_inconfort": None, "n_noeuds": 0,
              "periode_debut": None, "periode_fin": None, "source": "contrôle E2 (valeurs choisies à la main)"}
             for z, h in HS_CONTROLE.items()]
    try:
        w = rq.zones_scenario_ecrire(kg, SCENARIO_CONTROLE, zones)
        r.note("zones de contrôle écrites (5 zones, 9 CROSSES recopiés)", (w["zones"], w["crosses"]) == (5, 9), f"{w}")
        q3 = rq.q3_zones(kg, cfg, SCENARIO_CONTROLE)
        obt = list(zip(q3.troncon, q3.zone, q3.hs_m.round(2), q3.niveau))
        r.note("Q3 sur le contrôle = 5 lignes calculées à la main", obt == ATTENDU_Q3_CONTROLE,
               f"{obt}" if obt != ATTENDU_Q3_CONTROLE else "Lion DANGER (T4, T5), Baléares et Sicile INCONFORT")
        q4 = rq.q4_entrees(kg, cfg, SCENARIO_CONTROLE)
        hs = [round(x, 2) for x in q4.hs]
        r.note("Q4 sur le contrôle : Hs = max des zones traversées", hs == ATTENDU_Q4_CONTROLE_HS,
               f"{hs} (attendu {ATTENDU_Q4_CONTROLE_HS})")
    finally:
        rq.zones_scenario_supprimer(kg, SCENARIO_CONTROLE)
    reste = kg.df("MATCH (w:WeatherZone {scenario: $s}) RETURN count(w) AS n", s=SCENARIO_CONTROLE).n[0]
    r.note("zones de contrôle effacées", int(reste) == 0, "")


def stats_independantes(fichier: Path, t0: pd.Timestamp, t1: pd.Timestamp, racine: Path) -> dict:
    """Second calcul, écrit autrement que preparation.stats_zones : Hs max par zone."""
    g = pd.read_parquet(fichier, columns=["noeud", "time_utc", "hs_m"])
    g["time_utc"] = pd.to_datetime(g.time_utc, utc=True)
    wp = pd.read_csv(racine / "data" / "waypoints.csv").query("type == 'mer'")
    g = g.merge(wp, left_on="noeud", right_on="id").query("@t0 <= time_utc <= @t1")
    zr = pd.read_csv(racine / "data" / "kg" / "zones_meteo.csv")
    res = {}
    for z in zr.itertuples():
        m = (g.lat >= z.lat_min) & (g.lat < z.lat_max) & (g.lon >= z.lon_min) & (g.lon < z.lon_max)
        res[z.id] = round(float(g.loc[m, "hs_m"].max()), 2) if m.any() else None
    return res


def c7_scenarios_reels(kg, cfg: Config, r: Rapport, racine: Path) -> list:
    print("\n7. Q3 et Q4 sur les scénarios météo réels chargés")
    from src.weather.real_field import rejeu
    charges = set(kg.df("MATCH (w:WeatherZone) WHERE w.scenario <> 'reference' RETURN DISTINCT w.scenario AS s").s)
    if not charges:
        print("  (aucun scénario réel dans le graphe : parquets de la grille absents ; contrôle sauté)")
        return []
    resume = []
    duree = ATTENDU_Q4[-1][5] - 1.0                     # 158 h : retour publié à La Goulette
    for sc in sorted(charges):
        periode, t0 = rejeu(cfg, sc, racine)
        t0 = pd.Timestamp(t0).tz_localize("UTC")
        hs_z = stats_independantes(racine / "data" / "weather" / "grille" / f"{periode}.parquet",
                                   t0, t0 + pd.Timedelta(hours=duree), racine)
        g = kg.df("MATCH (w:WeatherZone {scenario: $s}) RETURN w.zone_id AS z, w.hs_m AS hs", s=sc)
        obt = {z: (None if pd.isna(h) else round(float(h), 2)) for z, h in zip(g.z, g.hs)}
        r.note(f"{sc} : Hs max des 5 zones = second calcul pandas", obt == hs_z, f"{obt}")
        att_q3 = sorted((t, z, hs_z[z]) for t, zs in ATTENDU_ZONES.items() for z in zs
                        if hs_z[z] is not None and hs_z[z] >= 2.5)
        q3 = rq.q3_zones(kg, cfg, sc)
        obt_q3 = sorted(zip(q3.troncon, q3.zone, q3.hs_m.round(2)))
        r.note(f"{sc} : Q3 (zones traversées avec Hs >= 2,5 m)", obt_q3 == att_q3, f"{len(obt_q3)} lignes")
        q4 = rq.q4_entrees(kg, cfg, sc)
        att_q4 = [max(hs_z[z] for z in ATTENDU_ZONES[f"T{k}"]) for k in range(1, 7)]
        r.note(f"{sc} : Q4, Hs par tronçon = max des zones traversées", [round(x, 2) for x in q4.hs] == att_q4,
               f"{[round(x, 2) for x in q4.hs]}")
        resume.append((sc, obt, list(zip(q3.troncon, q3.zone, q3.hs_m.round(2), q3.niveau))))
    return resume


def c8_q4_contre_e4a(kg, cfg: Config, r: Rapport) -> None:
    print("\n8. Q4 sans scénario : entrée des modèles")
    from src.models.schedule_audit import entrees_provisoires
    q4 = rq.q4_entrees(kg, cfg)
    att = pd.DataFrame(ATTENDU_Q4, columns=["seq", "from_id", "to_id", "d", "e", "lmax", "stay"])
    ok = (list(q4.seq) == list(att.seq) and list(q4.from_id) == list(att.from_id) and list(q4.to_id) == list(att.to_id)
          and all(proche(a, b) for c in ("d", "e", "lmax", "stay") for a, b in zip(q4[c], att[c]))
          and all(proche(h, cfg.v("carburant.hs_defaut_m")) for h in q4.hs))
    r.note("Q4 = tableau calculé à la main (horaire publié en UTC, fenêtre ± 1 h, Hs 0,5 m)", ok,
           "" if ok else f"\n{q4}")
    e4a, _ = entrees_provisoires(cfg)
    ok2 = list(q4.columns) == list(e4a.columns) and all(
        proche(a, b) if isinstance(a, float) else a == b
        for c in q4.columns for a, b in zip(q4[c], e4a[c]))
    r.note("Q4 (Neo4j) = entrees_provisoires (schedule_audit.py, E4a) : E4 peut lire Neo4j", ok2, "")


def c9_q5(kg, cfg: Config, r: Rapport) -> None:
    print("\n9. Q5 : écriture d'un scénario, TRIGGERED_BY (Peng et al.) et trace")
    zones = [{"zone_id": "WZ_LION", "hs_m": 6.0, "hs_mean_m": 6.0, "part_inconfort": None, "n_noeuds": 0,
              "periode_debut": None, "periode_fin": None, "source": "contrôle E2"}]
    try:
        rq.zones_scenario_ecrire(kg, SCENARIO_CONTROLE, zones)
        decl = [{"id": f"WZ_LION@{SCENARIO_CONTROLE}", "motif": "Hs 6,0 m (contrôle)"},
                {"id": "BCN_CRUISE_TAX", "motif": "escale de moins de 12 h"},
                {"id": "ESBCN", "motif": "port de la dernière escale"},
                {"id": "ZONE_INEXISTANTE", "motif": "doit être ignorée"}]
        n = rq.q5_ecrire(kg, cfg, SCENARIO_Q5, {"carburant_t": 1.0, "origine": "verifier_graphe"}, decl)
        r.note("Q5 : 3 déclencheurs écrits sur 4 (l'identifiant inconnu est ignoré)", n == 3, f"{n}")
        ev = kg.df("MATCH (s:Scenario {id: $sid})-[:EVALUATES]->(r:Route) RETURN r.id AS r, s.carburant_t AS c",
                   sid=SCENARIO_Q5)
        r.note("Q5 : EVALUATES vers la route et indicateurs écrits", len(ev) == 1 and proche(ev.c[0], 1.0),
               f"{ev.to_dict('records')}")
        tr = rq.trace(kg, SCENARIO_Q5)
        obt = {d: sorted(t) for d, t in zip(tr.declencheur, tr.troncons)}
        # À la main : la zone Lion du contrôle est traversée par T4 et T5 ; la taxe de Barcelone
        # s'applique à T5 (SUBJECT_TO) ; Barcelone est le port d'arrivée de T5 (ARRIVES_AT).
        att = {f"WZ_LION@{SCENARIO_CONTROLE}": ["T4", "T5"], "BCN_CRUISE_TAX": ["T5"], "ESBCN": ["T5"]}
        r.note("trace : déclencheurs et tronçons concernés", obt == att, f"{obt}")
    finally:
        rq.scenario_supprimer(kg, SCENARIO_Q5)
        rq.zones_scenario_supprimer(kg, SCENARIO_CONTROLE)
    n = kg.df("MATCH (s:Scenario {id: $sid}) RETURN count(s) AS n", sid=SCENARIO_Q5).n[0]
    r.note("scénario de contrôle Q5 effacé", int(n) == 0, "")


def c10_parcours(kg, cfg: Config, r: Rapport) -> None:
    print("\n10. Parcours de la boucle par NEXT (piste de Suo et al.)")
    p = rq.parcours(kg, cfg)
    ok = len(p) == 1 and list(p.troncons[0]) == [f"T{k}" for k in range(1, 7)]
    r.note("T1 -> T2 -> ... -> T6 en 5 arcs NEXT", ok, f"{list(p.troncons[0]) if len(p) else 'aucun chemin'}")
    if ok:
        r.note("distance le long du chemin = 1 594,1 milles", proche(p.distance_nm[0], DISTANCE_BOUCLE, 0.05),
               f"{p.distance_nm[0]:.1f}")
        r.note("escales entre T1 et T6 = 48 h", proche(p.escales_h[0], ESCALES_ENTRE_TRONCONS), f"{p.escales_h[0]:.1f}")
    b = kg.df(rq.Q()["BOUCLE_FERMEE"])
    r.note("boucle fermée : NEXT T6 -> T1 par La Goulette (10 h)",
           len(b) == 1 and (b.de[0], b.vers[0], b.port[0]) == ("T6", "T1", "TNLGN") and proche(b.escale_h[0], 10.0),
           f"{b.to_dict('records')}")


# --------------------------------------------------------------------------- programme

def verifier(kg, cfg: Config, racine: Path = RACINE) -> Rapport:
    r = Rapport()
    n_sc = int(kg.df("MATCH (w:WeatherZone) WHERE w.scenario <> 'reference' "
                     "RETURN count(DISTINCT w.scenario) AS n").n[0])
    c0_coherence(cfg, r, racine)
    c1_inventaire(kg, cfg, r, n_sc)
    c2_croisements(kg, r)
    c3_q1(kg, cfg, r, racine)
    c4_q2(kg, cfg, r)
    c5_alerte(kg, cfg, r)
    c6_controle(kg, cfg, r)
    resume = c7_scenarios_reels(kg, cfg, r, racine)
    c8_q4_contre_e4a(kg, cfg, r)
    c9_q5(kg, cfg, r)
    c10_parcours(kg, cfg, r)
    if resume:
        print("\nScénarios réels : Hs maximal par zone pendant la croisière rejouée, et sortie de Q3")
        for sc, hs, q3 in resume:
            print(f"  {sc} : {hs}")
            for ligne in q3:
                print(f"      {ligne[0]} {ligne[1]:14} {ligne[2]:5.2f} m  {ligne[3]}")
    return r


def main(argv=None) -> int:
    sortie_utf8()
    ap = argparse.ArgumentParser(description="Vérifie le graphe Neo4j (étape E2) contre des résultats calculés à la main.")
    ap.add_argument("--charger", action="store_true", help="reconstruire le graphe avant de le vérifier")
    a = ap.parse_args(argv)
    cfg = charger_config()
    from src.kg.client import ConnexionImpossible, KG
    try:
        with KG() as kg:
            if a.charger:
                from src.kg.chargeur import afficher_inventaire, charger
                print("Chargement du graphe")
                afficher_inventaire(charger(kg, cfg))
            print("\nVérification du graphe")
            r = verifier(kg, cfg)
    except ConnexionImpossible as e:
        print(e)
        return 2
    n, e = len(r.lignes), len(r.echecs)
    print(f"\n=== {n - e}/{n} contrôles réussis ===")
    for nom, _, d in r.echecs:
        print(f"  ÉCHEC : {nom} : {d}")
    return 1 if e else 0


if __name__ == "__main__":
    sys.exit(main())
