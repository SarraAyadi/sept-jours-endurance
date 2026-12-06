"""Étape E2 : préparation des fichiers lus par Neo4j (neo4j/02_load.cypher).

Ce module ne parle pas à Neo4j. Il lit les données réelles du dépôt et écrit, dans
data/kg/genere/ (non versionné, régénéré à chaque chargement), des CSV « prêts pour
LOAD CSV » : une colonne par propriété, des valeurs déjà typées, des booléens écrits
true / false, des listes séparées par « ; ». Neo4j les lit par le dossier data/ monté
sur /import (docker-compose.yml) : 'file:///kg/genere/ports.csv'.

Sources (toutes réelles sauf mention (H)) :
    navire     data/kg/navire.csv + config.yaml (valeurs de modèle, avec leur statut)
    ports      data/ports.csv (fetch_ports : World Port Index et quais de croisière de
               data/ports_croisiere.csv) ; donnée absente = inconnue, jamais inventée
    règles     data/kg/reglementations.csv (sourcé règle par règle)
    zones      data/kg/zones_meteo.csv (rectangles de 6.6.4) ; Hs par scénario lu dans
               data/weather/grille/<période>.parquet (ERA5-Ocean, machine de Sarra)
    tronçons   data/horaire_publie_utc.csv + data/legs_searoute.csv (distances searoute)
    CROSSES    part de la polyligne searoute de chaque tronçon dans chaque zone (rectangles
               de 6.6.4 ; polygone officiel de la PSSA, data/kg/zones_polygones.csv)

Lien avec le cours : partie 2, point 1 (graphe orienté à attributs : les propriétés des
noeuds et des arcs) ; la part d'un tronçon dans une zone est une propriété d'arc.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import RACINE, Config

DOSSIER_KG = Path("data") / "kg"
DOSSIER_GENERE = DOSSIER_KG / "genere"
REFERENCE = "reference"           # scénario des zones « géographie seule » (sans Hs)
PAS_ECHANTILLON_NM = 0.5          # pas d'échantillonnage des polylignes pour la part dans une zone


@dataclass
class Preparation:
    """Tables prêtes pour le chargement, plus les messages à afficher à Sarra."""
    tables: dict = field(default_factory=dict)          # nom -> DataFrame (un CSV chacune)
    zones_scenarios: dict = field(default_factory=dict) # scénario -> liste de dict (requête ZONES_SCENARIO_ECRIRE)
    messages: list = field(default_factory=list)
    source_ports: str = ""


# --------------------------------------------------------------------------- outils

def _bool(x) -> str | None:
    """Booléen écrit pour LOAD CSV ('true' / 'false'), vide si inconnu."""
    if x is None or (isinstance(x, float) and math.isnan(x)) or x is pd.NA:
        return None
    if isinstance(x, str):
        return "true" if x.strip().lower() in ("true", "vrai", "oui", "1") else "false"
    return "true" if bool(x) else "false"


def haversine_nm(a: tuple, b: tuple) -> float:
    """Distance orthodromique en milles nautiques entre deux points (lat, lon) en degrés."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 3440.065 * math.asin(math.sqrt(h))


def dans_rectangle(lat: float, lon: float, r) -> bool:
    """Rectangle semi-ouvert [min, max[ : deux zones voisines ne se partagent pas un point."""
    return r["lat_min"] <= lat < r["lat_max"] and r["lon_min"] <= lon < r["lon_max"]


def dans_polygone(lat: float, lon: float, sommets: list[tuple]) -> bool:
    """Point dans un polygone (sommets (lat, lon) dans l'ordre), par la méthode du rayon :
    on compte les côtés coupés par la demi-droite partant du point vers l'est ; impair = dedans."""
    dedans = False
    n = len(sommets)
    for i in range(n):
        (la1, lo1), (la2, lo2) = sommets[i], sommets[(i + 1) % n]
        if (la1 > lat) != (la2 > lat):
            lon_coupe = lo1 + (lat - la1) * (lo2 - lo1) / (la2 - la1)
            if lon < lon_coupe:
                dedans = not dedans
    return dedans


def parts_par_zone(polyligne: list, tests: list) -> list[float]:
    """Part de la longueur de la polyligne dans chaque zone ; `tests` : une fonction (lat, lon) -> bool
    par zone. Chaque segment est découpé en petits pas d'au plus 0,5 mille ; le milieu de chaque
    pas est testé. Erreur de l'ordre d'un pas par traversée de bord (< 0,5 % sur nos tronçons)."""
    longueurs = np.zeros(len(tests))
    total = 0.0
    for p, q in zip(polyligne[:-1], polyligne[1:]):
        d = haversine_nm(tuple(p), tuple(q))
        if d == 0:
            continue
        n = max(1, math.ceil(d / PAS_ECHANTILLON_NM))
        for k in range(n):
            f = (k + 0.5) / n
            lat, lon = p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1])
            for i, test in enumerate(tests):
                if test(lat, lon):
                    longueurs[i] += d / n
        total += d
    return list(longueurs / total) if total > 0 else [0.0] * len(tests)


def parts_par_rectangle(polyligne: list, rectangles: list[dict]) -> list[float]:
    """Part de la longueur de la polyligne dans chaque rectangle (même ordre que `rectangles`)."""
    return parts_par_zone(polyligne, [lambda la, lo, r=r: dans_rectangle(la, lo, r) for r in rectangles])


# --------------------------------------------------------------------------- navire

def navire(cfg: Config, racine: Path = RACINE) -> tuple[pd.DataFrame, list]:
    """Une ligne, une colonne par propriété. Les valeurs de modèle viennent de config.yaml."""
    brut = pd.read_csv(racine / DOSSIER_KG / "navire.csv", dtype=str, keep_default_na=False)
    ligne, hypotheses = {}, []
    for r in brut.itertuples():
        if r.cle_config:
            valeur, statut = cfg.v(r.cle_config), cfg.statut(r.cle_config)
        else:
            valeur, statut = r.valeur, r.statut
        if r.type == "reel":
            valeur = float(valeur)
        elif r.type == "entier":
            valeur = int(float(valeur))
        elif r.type == "booleen":
            valeur = _bool(valeur)
        ligne[r.propriete] = valeur
        if statut == "H":
            hypotheses.append(r.propriete)
    ligne["proprietes_h"] = ";".join(hypotheses)
    return pd.DataFrame([ligne]), hypotheses


# --------------------------------------------------------------------------- ports

COLONNES_PORTS = ["id", "name", "country", "lat", "lon", "eu", "role", "max_draft_m", "max_loa_m",
                  "max_loa_unlimited", "max_air_draft_m", "berths_cruise", "shore_power", "shore_power_source",
                  "max_draft_source", "cruise_berth", "cruise_value_m", "cruise_value_type",
                  "cruise_quay_length_m", "official_channel_m", "cruise_source", "cruise_link",
                  "cruise_published", "cruise_surveyed", "cruise_hypothesis", "cruise_note", "coord_source"]


def ports(cfg: Config, racine: Path = RACINE) -> tuple[pd.DataFrame, str]:
    """Les 14 ports de data/ports.csv (fetch_ports : World Port Index + quais de croisière).

    max_draft_m = plus grand tirant d'eau de navire accepté, marge déjà comprise (D-E1-14) ;
    max_loa_unlimited = longueur « non limitée » (Barcelone, Gênes). Une valeur vide reste
    vide (« inconnue ») : Q1 ne déclare jamais un port compatible par défaut.
    """
    fichier = racine / "data" / "ports.csv"
    if not fichier.exists():
        raise FileNotFoundError("data/ports.csv absent : lancer python -m src.data.fetch_ports (étape E1).")
    df = pd.read_csv(fichier)
    for c in COLONNES_PORTS:
        if c not in df:
            df[c] = pd.NA
    for c in ("eu", "max_loa_unlimited"):
        df[c] = df[c].map(_bool)
    df["max_loa_unlimited"] = df["max_loa_unlimited"].fillna("false")
    # Branchement électrique à quai : la donnée du port si elle existe, sinon config.yaml (H)
    branches = set(cfg.v("escales.branchement_quai"))
    sp = df["shore_power"].map(_bool)
    df["shore_power_source"] = np.where(sp.isna(), "config.yaml escales.branchement_quai (H)", "data/ports.csv")
    df["shore_power"] = [s if s is not None else _bool(pid in branches) for s, pid in zip(sp, df["id"])]
    df["max_draft_source"] = df["max_draft_source"].fillna("inconnue")
    return df[COLONNES_PORTS].reset_index(drop=True), "data/ports.csv (World Port Index et quais de croisière)"


# --------------------------------------------------------------------------- règles

def reglementations(cfg: Config, ports_df: pd.DataFrame, racine: Path = RACINE) -> pd.DataFrame:
    """Règles de data/kg/reglementations.csv ; la ligne PORT_ACCESS devient une règle par port."""
    brut = pd.read_csv(racine / DOSSIER_KG / "reglementations.csv", dtype=str, keep_default_na=False)
    lignes = []
    for r in brut.to_dict("records"):
        if r["cle_config"]:
            r["limit_value"] = str(cfg.v(r["cle_config"]))
            r["statut"] = r["statut"] or cfg.statut(r["cle_config"])
        if r["ports"] == "PORT":
            for p in ports_df.itertuples():
                q = dict(r)
                q.update(id=f"PORT_ACCESS_{p.id}", name=f"{r['name']} : {p.name}", ports=p.id)
                lignes.append(q)
        else:
            lignes.append(r)
    df = pd.DataFrame(lignes)
    df["niveau_navire"] = df["niveau_navire"].map(_bool)
    return df.drop(columns=["cle_config"])


def applique(regles: pd.DataFrame, ports_df: pd.DataFrame, zones_ref: pd.DataFrame) -> pd.DataFrame:
    """Relations APPLIES_TO (Regulation)->(Port | WeatherZone) : champ d'application géographique."""
    ue = set(ports_df.loc[ports_df.eu == "true", "id"])
    tous = list(ports_df["id"])
    lignes = []
    for r in regles.itertuples():
        cibles = {"TOUS": tous, "UE": [p for p in tous if p in ue], "": []}.get(r.ports, [r.ports])
        lignes += [{"reg_id": r.id, "cible_id": p, "cible_label": "Port"} for p in cibles]
        if r.zone == "METEO":
            lignes += [{"reg_id": r.id, "cible_id": z, "cible_label": "WeatherZone"} for z in zones_ref["id"]]
    return pd.DataFrame(lignes, columns=["reg_id", "cible_id", "cible_label"])


# --------------------------------------------------------------------------- route et tronçons

def troncons(cfg: Config, racine: Path = RACINE) -> pd.DataFrame:
    """Les 6 tronçons de la boucle publiée, heures comptées depuis l'appareillage (UTC)."""
    route = cfg.v("graphe.route_id")
    depart = cfg.v("graphe.depart_reference")
    delta = cfg.v("escales.delta_fenetre_h")
    hor = pd.read_csv(racine / "data" / "horaire_publie_utc.csv")
    hor = hor[hor.depart_croisiere == depart].sort_values("seq").reset_index(drop=True)
    if hor.empty:
        raise ValueError(f"Aucune croisière au départ du {depart} dans data/horaire_publie_utc.csv")
    for c in ("arrivee_utc", "depart_utc"):
        hor[c] = pd.to_datetime(hor[c], utc=True)
    legs = pd.read_csv(racine / "data" / "legs_searoute.csv").set_index(["from_id", "to_id"])
    t0 = hor.depart_utc[0]
    h = lambda t: (t - t0).total_seconds() / 3600
    lignes = []
    for k in range(1, len(hor)):
        a, b = hor.port_id[k - 1], hor.port_id[k]
        leg = legs.loc[(a, b)]
        dep, arr = h(hor.depart_utc[k - 1]), h(hor.arrivee_utc[k])
        d = float(leg["distance_searoute_nm"])
        lignes.append({
            "id": f"{route}_{leg['troncon']}", "route_id": route, "troncon": leg["troncon"], "seq": k,
            "from_id": a, "to_id": b, "distance_nm": d,
            "depart_publie_h": dep, "arrivee_publiee_h": arr, "mer_h": arr - dep,
            "planned_speed_kn": round(d / (arr - dep), 3),
            "eta_window_start_h": arr - delta, "eta_window_end_h": arr + delta,
            "stay_h": float(hor.escale_h[k]),
            "depart_utc": hor.depart_utc[k - 1].strftime("%Y-%m-%dT%H:%MZ"),
            "arrivee_utc": hor.arrivee_utc[k].strftime("%Y-%m-%dT%H:%MZ"),
            "polyligne": leg["polyligne"],
        })
    return pd.DataFrame(lignes)


def route(cfg: Config, legs: pd.DataFrame, ship_id: str, racine: Path = RACINE) -> pd.DataFrame:
    """Le noeud Route de la boucle publiée (et le navire qui lui est affecté : ASSIGNED_TO)."""
    hor = pd.read_csv(racine / "data" / "horaire_publie_utc.csv")
    departs = sorted(hor.depart_croisiere.unique())
    return pd.DataFrame([{
        "id": cfg.v("graphe.route_id"), "ship_id": ship_id, "name": "Boucle de 7 nuits au départ de La Goulette (été 2026)",
        "start_port": legs.from_id.iloc[0], "duration_h": float(legs.arrivee_publiee_h.iloc[-1]),
        "mer_h": float(legs.mer_h.sum()), "distance_nm": round(float(legs.distance_nm.sum()), 1),
        "scenario": "publie", "departs": ";".join(departs), "n_departs": len(departs),
        "source": "data/horaire_publie_utc.csv ; data/legs_searoute.csv"}])


def next_troncons(legs: pd.DataFrame) -> pd.DataFrame:
    """NEXT entre tronçons successifs (piste de Suo et al., décision du 18 novembre 2026).

    T1 -> T2 -> ... -> T6, plus T6 -> T1 (la croisière suivante repart après l'escale de
    La Goulette) : la boucle se parcourt par une requête de chemin (partie 2, parcours).
    """
    n = len(legs)
    return pd.DataFrame([{
        "from_id": legs.id[i], "to_id": legs.id[(i + 1) % n], "port_id": legs.to_id[i],
        "escale_h": legs.stay_h[i], "croisiere_suivante": _bool(i == n - 1)} for i in range(n)])


# --------------------------------------------------------------------------- zones et CROSSES

def zones_reference(racine: Path = RACINE) -> pd.DataFrame:
    z = pd.read_csv(racine / DOSSIER_KG / "zones_meteo.csv")
    z["zone_id"] = z["id"]
    z["scenario"] = REFERENCE
    return z


def verifier_zones_disjointes(z: pd.DataFrame) -> list[tuple]:
    """Paires de rectangles qui se chevauchent (intérieurs). Attendu : aucune (6.6.4)."""
    paires = []
    for i in range(len(z)):
        for j in range(i + 1, len(z)):
            a, b = z.iloc[i], z.iloc[j]
            if a.lat_min < b.lat_max and b.lat_min < a.lat_max and a.lon_min < b.lon_max and b.lon_min < a.lon_max:
                paires.append((a.id, b.id))
    return paires


def croisements(legs: pd.DataFrame, zones_ref: pd.DataFrame, regles: pd.DataFrame,
                racine: Path = RACINE) -> pd.DataFrame:
    """CROSSES (Leg)->(WeatherZone de référence) et (Leg)->(Regulation de zone), avec `share`."""
    zr = pd.read_csv(racine / DOSSIER_KG / "zones_reglementaires.csv")
    zp = pd.read_csv(racine / DOSSIER_KG / "zones_polygones.csv").sort_values(["zone", "ordre"])
    polygones = {z: list(zip(g.lat, g.lon)) for z, g in zp.groupby("zone")}
    lignes = []
    for leg in legs.itertuples():
        poly = json.loads(leg.polyligne)
        rects = zones_ref.to_dict("records")
        for z, part in zip(rects, parts_par_rectangle(poly, rects)):
            if part > 0:
                lignes.append({"leg_id": leg.id, "cible_id": z["id"], "cible_label": "WeatherZone", "share": round(part, 4)})
        for reg in regles[regles.zone.isin(set(zr.zone) | set(polygones))].itertuples():
            if reg.zone in polygones:                                # limites officielles (PSSA)
                part = parts_par_zone(poly, [lambda la, lo, s=polygones[reg.zone]: dans_polygone(la, lo, s)])[0]
            else:                                                    # rectangles d'une même zone, disjoints
                part = sum(parts_par_rectangle(poly, zr[zr.zone == reg.zone].to_dict("records")))
            if part > 0:
                lignes.append({"leg_id": leg.id, "cible_id": reg.id, "cible_label": "Regulation",
                               "share": round(min(part, 1.0), 4)})
    return pd.DataFrame(lignes, columns=["leg_id", "cible_id", "cible_label", "share"])


def stats_zones(grille: pd.DataFrame, waypoints: pd.DataFrame, zones_ref: pd.DataFrame,
                t0: pd.Timestamp, t1: pd.Timestamp, seuil_confort: float) -> list[dict]:
    """Hs par zone sur la fenêtre [t0, t1] (bornes comprises) : max, moyenne, part >= seuil.

    `grille` : format long de fetch_grid (noeud, time_utc, hs_m). Seuls les noeuds de mer
    situés dans le rectangle comptent ; les valeurs manquantes sont ignorées (jamais remplies).
    """
    g = grille.copy()
    g["time_utc"] = pd.to_datetime(g["time_utc"], utc=True)
    g = g[(g.time_utc >= t0) & (g.time_utc <= t1)].dropna(subset=["hs_m"])
    mer = waypoints[waypoints.type == "mer"].set_index("id")
    sorties = []
    for z in zones_ref.to_dict("records"):
        ids = [n for n, r in mer.iterrows() if dans_rectangle(r.lat, r.lon, z)]
        v = g.loc[g.noeud.isin(ids), "hs_m"]
        sorties.append({
            "zone_id": z["id"], "n_noeuds": len(ids), "n_valeurs": int(v.size),
            "hs_m": None if v.empty else round(float(v.max()), 2),
            "hs_mean_m": None if v.empty else round(float(v.mean()), 2),
            "part_inconfort": None if v.empty else round(float((v >= seuil_confort).mean()), 4),
        })
    return sorties


def zones_scenarios(cfg: Config, legs: pd.DataFrame, zones_ref: pd.DataFrame,
                    racine: Path = RACINE) -> tuple[dict, list]:
    """Pour chaque scénario de graphe.scenarios_meteo : Hs par zone, lu dans le parquet de la grille.

    Un scénario dont le fichier manque, ou ne couvre pas toute la croisière, est sauté avec
    un message (jamais de valeur inventée ni prolongée).
    """
    from src.weather.real_field import rejeu        # import tardif : seulement si on charge la météo
    waypoints = pd.read_csv(racine / "data" / "waypoints.csv")
    seuil = cfg.v("navire_meteo.hs_confort_m")
    duree = float(legs.arrivee_publiee_h.iloc[-1])
    sorties, messages = {}, []
    for nom in cfg.v("graphe.scenarios_meteo"):
        periode, t0 = rejeu(cfg, str(nom), racine)
        t0 = pd.Timestamp(t0).tz_localize("UTC") if pd.Timestamp(t0).tzinfo is None else pd.Timestamp(t0)
        t1 = t0 + pd.Timedelta(hours=duree)
        fichier = racine / "data" / "weather" / "grille" / f"{periode}.parquet"
        if not fichier.exists():
            messages.append(f"Scénario {nom} : {fichier.relative_to(racine)} absent, zones sans Hs pour ce scénario "
                            f"(lancer python -m src.data.fetch_grid "
                            f"{'--harry' if nom == 'harry' else '--semaine ' + str(nom)}).")
            continue
        grille = pd.read_parquet(fichier, columns=["noeud", "time_utc", "hs_m"])
        heures = pd.to_datetime(grille.time_utc, utc=True)
        if heures.min() > t0 or heures.max() < t1:
            messages.append(f"Scénario {nom} : la période du fichier ({heures.min():%d/%m/%Y %H:%M} au "
                            f"{heures.max():%d/%m/%Y %H:%M} UTC) ne couvre pas la croisière "
                            f"({t0:%d/%m/%Y %H:%M} au {t1:%d/%m/%Y %H:%M} UTC) : scénario sauté.")
            continue
        lignes = stats_zones(grille, waypoints, zones_ref, t0, t1, seuil)
        for l in lignes:
            l.update(periode_debut=t0.strftime("%Y-%m-%dT%H:%MZ"), periode_fin=t1.strftime("%Y-%m-%dT%H:%MZ"),
                     source=f"ERA5-Ocean sur la grille ({fichier.name}) ; fenêtre : graphe.fenetre_zones (H)")
        sorties[str(nom)] = lignes
    return sorties, messages


# --------------------------------------------------------------------------- tout préparer

def preparer(cfg: Config, racine: Path = RACINE, avec_meteo: bool = True) -> Preparation:
    prep = Preparation()
    nav, hyp = navire(cfg, racine)
    pts, prep.source_ports = ports(cfg, racine)
    regs = reglementations(cfg, pts, racine)
    zref = zones_reference(racine)
    legs = troncons(cfg, racine)
    prep.tables = {
        "navire": nav, "ports": pts, "reglementations": regs, "zones": zref,
        "route": route(cfg, legs, nav.id.iloc[0], racine), "troncons": legs.drop(columns=["polyligne"]),
        "next_troncons": next_troncons(legs),
        "croisements": croisements(legs, zref, regs, racine),
        "applique": applique(regs, pts, zref),
    }
    chevauchements = verifier_zones_disjointes(zref)
    if chevauchements:
        prep.messages.append(f"Attention : rectangles de zones qui se chevauchent : {chevauchements}")
    if avec_meteo:
        prep.zones_scenarios, msgs = zones_scenarios(cfg, legs, zref, racine)
        prep.messages += msgs
    return prep


def ecrire(prep: Preparation, racine: Path = RACINE) -> Path:
    """Écrit data/kg/genere/<table>.csv (lu par neo4j/02_load.cypher)."""
    dossier = racine / DOSSIER_GENERE
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, df in prep.tables.items():
        df.to_csv(dossier / f"{nom}.csv", index=False)
    return dossier
