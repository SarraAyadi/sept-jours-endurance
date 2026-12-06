"""Étape E1 : extraction des 14 ports (section 6.6.3) depuis le World Port Index.

Source : World Port Index (WPI, publication 150 de la NGA, National
Geospatial-Intelligence Agency), fichier officiel « UpdatedPub150.csv », mis à
jour chaque mois. Le fichier se télécharge à la main sur le site de la NGA
(lien dans data/SOURCES.md)
et place-le dans data/raw/UpdatedPub150.csv.

Ce que fait le script
---------------------
1. Lit le CSV (noms de colonnes reconnus même s'ils changent légèrement).
2. Retrouve chaque port par son code UN/LOCODE (écrit « IT PMO » dans le WPI),
   puis, à défaut, par son nom dans le bon pays.
3. Garde les colonnes utiles à la requête Q1 (compatibilité navire-port) :
   profondeurs du chenal et du quai, longueur, largeur et tirant d'eau maximaux.
   Dans le WPI, la valeur 0 signifie « non renseigné » : elle devient vide
   (« inconnue »), jamais 0 m.
4. Écrit data/ports.csv au format du chargement Neo4j (6.6.5), avec les
   colonnes brutes du WPI à côté, et data/ports_q1_apercu.csv : le résultat de
   la requête Q1 recalculé en Python pour le MSC Meraviglia.

Quais de croisière (18 novembre 2026, décisions D-E1-03 à D-E1-10 de docs/DECISIONS.md)
-----------------------------------------------------------------------------------------
Le WPI donne la profondeur du quai de COMMERCE, pas celle du quai de croisière.
Le fichier data/ports_croisiere.csv (une ligne par port, source officielle et
date) est donc PRIORITAIRE sur le WPI. Chaque valeur a un type :
    T = tirant d'eau admissible publié par le port (marge déjà comptée) ;
    P = profondeur d'eau au quai.
Toutes les valeurs sont ramenées à un seul chiffre, max_draft_m = le plus grand
tirant d'eau de navire accepté (règle du « clair sous quille » du Guide
d'information portuaire du port de Marseille, § 8.12) :
    valeur T            ->  T
    valeur P au quai    ->  P - 0,50 m                       (H)
    chenal (profondeur) ->  chenal / 1,10   (10 % sous la coque, (H))
et max_draft_m = la plus petite de ces valeurs connues.
Quand un port a une ligne dans ports_croisiere.csv, le chenal du WPI n'est PLUS
utilisé (choix « a » du 18/11/2026) : seul le chenal officiel publié par le port
compte (colonne chenal_officiel_m). Sans ligne : repli sur le WPI, min(chenal,
quai de commerce) / 1,10 (H), comme avant.

Règle de Q1 (6.6.6), réécrite le 18/11/2026 (la marge est déjà dans max_draft_m) :
    draft_m <= max_draft_m
    loa_m   <= max_loa_m        (« non limitée » dans ports_croisiere.csv = pas de limite)
Si une donnée manque, le port est classé « inconnu », jamais compatible par défaut.

Utilisation (PowerShell, à la racine du dépôt) :
    python -m src.data.fetch_ports                         # lit data/raw/UpdatedPub150.csv et data/ports_croisiere.csv
    python -m src.data.fetch_ports --wpi chemin\\vers\\UpdatedPub150.csv

Lien avec le cours : partie 2, point 1 (graphe à attributs) : ces colonnes
deviennent les propriétés des nœuds Port du graphe Neo4j (E2), et le filtre Q1
réduit l'ensemble des substituts S de la PLNE M2 (Q-B, E5).
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

import pandas as pd

from src.data.reference import NAVIRE, PAYS_WPI, PORTS_6_6_3

# Colonnes du WPI utilisées : nom interne -> noms possibles (comparés sans casse ni ponctuation)
ALIAS = {
    "wpi_number": ["World Port Index Number", "INDEX_NO", "wpinumber"],
    "main_name": ["Main Port Name", "PORT_NAME", "portname"],
    "alt_name": ["Alternate Port Name", "alternate", "alternatename"],
    "locode": ["UN/LOCODE", "unlocode", "LOCODE"],
    "country": ["Country Code", "COUNTRY", "countrycode"],
    "region": ["Region Name", "regionname"],
    "lat": ["Latitude", "LATITUDE", "lat"],
    "lon": ["Longitude", "LONGITUDE", "lon"],
    "harbor_size": ["Harbor Size", "HARBORSIZE"],
    "harbor_type": ["Harbor Type", "HARBORTYPE"],
    "shelter": ["Shelter Afforded", "SHELTER"],
    "swell_restriction": ["Entrance Restriction - Heavy Swell", "ENTRY_SWEL"],
    "tidal_range_m": ["Tidal Range (m)", "tidalrange"],
    "entrance_width_m": ["Entrance Width (m)", "entrancewidth"],
    "channel_depth_m": ["Channel Depth (m)", "channeldepth"],
    "anchorage_depth_m": ["Anchorage Depth (m)", "anchoragedepth"],
    "cargo_pier_depth_m": ["Cargo Pier Depth (m)", "cargopierdepth"],
    "max_vessel_length_m": ["Maximum Vessel Length (m)", "maxvessellength"],
    "max_vessel_beam_m": ["Maximum Vessel Beam (m)", "maxvesselbeam"],
    "max_vessel_draft_m": ["Maximum Vessel Draft (m)", "maxvesseldraft"],
    "overhead_limits": ["Overhead Limits", "OVERHD_LIM"],
}
OBLIGATOIRES = ["main_name", "locode", "country", "lat", "lon"]
NUMERIQUES = ["tidal_range_m", "entrance_width_m", "channel_depth_m", "anchorage_depth_m",
              "cargo_pier_depth_m", "max_vessel_length_m", "max_vessel_beam_m", "max_vessel_draft_m"]
PIED_DE_PILOTE = 1.10   # (H) chenal : 10 % du tirant d'eau sous la coque (bas de la fourchette 10-15 %,
                        #     Guide d'information portuaire du port de Marseille, § 8.12)
MARGE_QUAI_M = 0.50     # (H) quai donné en profondeur (P) : 0,50 m sous la coque (haut de la fourchette
                        #     0,30-0,50 m du même guide, par prudence) ; décision D-E1-04
SANS_LIMITE = float("inf")   # « non limitée » dans ports_croisiere.csv (longueur des navires)
COLONNES_CROISIERE = ["id", "port", "poste", "valeur_m", "type_valeur", "longueur_max_m", "longueur_quai_m",
                      "chenal_officiel_m", "source", "lien", "publie", "releve", "hypothese", "remarque"]


def _cle(nom: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(nom).lower())


def lire_wpi(chemin: Path) -> pd.DataFrame:
    """Lit le CSV du WPI et renomme les colonnes utiles."""
    for enc in ("utf-8-sig", "latin-1"):
        try:
            brut = pd.read_csv(chemin, dtype=str, encoding=enc, keep_default_na=False)
            break
        except UnicodeDecodeError:
            continue
    index = {_cle(c): c for c in brut.columns}
    renommage, manquantes = {}, []
    for interne, noms in ALIAS.items():
        trouve = next((index[_cle(n)] for n in noms if _cle(n) in index), None)
        if trouve:
            renommage[trouve] = interne
        elif interne in OBLIGATOIRES:
            manquantes.append(interne)
    if manquantes:
        sys.exit(f"Colonnes introuvables dans {chemin.name} : {manquantes}.\n"
                 f"Colonnes présentes : {list(brut.columns)[:40]}")
    df = brut.rename(columns=renommage)[list(renommage.values())].copy()
    for c in ALIAS:
        if c not in df:
            df[c] = ""
    df["lat"] = df["lat"].map(coordonnee)
    df["lon"] = df["lon"].map(coordonnee)
    for c in NUMERIQUES:
        v = pd.to_numeric(df[c].str.replace(",", ".", regex=False), errors="coerce")
        df[c] = v.where(v > 0)          # 0 dans le WPI = non renseigné
    df["locode_norm"] = df["locode"].str.replace(r"\s+", "", regex=True).str.upper()
    df["country_norm"] = df["country"].str.strip().str.upper()
    return df


def coordonnee(texte) -> float:
    """Convertit « 43.3 », « 43,3 » ou « 43°18'00\"N » en degrés décimaux (sud et ouest négatifs)."""
    s = str(texte).strip()
    if not s:
        return math.nan
    try:
        return float(s.replace(",", "."))
    except ValueError:
        pass
    m = re.match(r"^\s*(\d+)[°\s]+(\d+)?['\s]*(\d+(?:\.\d+)?)?[\"\s]*([NSEW])\s*$", s, re.I)
    if not m:
        return math.nan
    deg = float(m.group(1)) + float(m.group(2) or 0) / 60 + float(m.group(3) or 0) / 3600
    return -deg if m.group(4).upper() in "SW" else deg


def distance_km(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def trouver(df: pd.DataFrame, pid: str, pays: str, motif: str, approx) -> tuple[pd.Series | None, str]:
    """Ligne du WPI d'un port : par UN/LOCODE, puis par nom dans le pays. Renvoie (ligne, méthode)."""
    pays_wpi = PAYS_WPI[pays]
    cand = df[df.locode_norm == pid]
    methode = "UN/LOCODE"
    if cand.empty:
        noms = df.main_name.str.upper() + " " + df.alt_name.str.upper()
        cand = df[(df.country_norm == pays_wpi) & noms.str.contains(motif, regex=True)]
        methode = "nom"
    if cand.empty:
        return None, "introuvable"
    if len(cand) > 1:
        # plusieurs entrées (sous-ports) : on garde celle dont le nom correspond, puis la plus proche
        nommes = cand[cand.main_name.str.upper().str.contains(motif, regex=True)]
        cand = nommes if not nommes.empty else cand
        d = cand.apply(lambda r: distance_km((r.lat, r.lon), approx) if pd.notna(r.lat) else 1e9, axis=1)
        cand = cand.loc[[d.idxmin()]]
        methode += f" (1 parmi plusieurs)"
    return cand.iloc[0], methode


def _longueur(texte) -> float:
    """Longueur maximale des navires : nombre, « non limitée » (= pas de limite) ou vide (= inconnue)."""
    s = str(texte).strip().lower() if pd.notna(texte) else ""
    if s == "":
        return float("nan")
    if s.startswith("non limit") or s in ("illimitée", "illimitee", "inf"):
        return SANS_LIMITE
    return float(s.replace(",", "."))


def lire_croisiere(chemin: Path) -> pd.DataFrame:
    """Lit data/ports_croisiere.csv (quais de croisière, sources officielles) et contrôle chaque ligne.

    Arrête le programme avec un message clair si une ligne est mal remplie : une valeur
    de quai sans type ni source ne doit jamais entrer en silence dans Q1.
    """
    df = pd.read_csv(chemin, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    manquantes = [c for c in COLONNES_CROISIERE if c not in df.columns]
    if manquantes:
        sys.exit(f"{chemin.name} : colonnes manquantes {manquantes}.")
    erreurs = []
    for i, r in df.iterrows():
        n = f"ligne {i + 2} ({r.id})"
        if r.type_valeur not in ("P", "T"):
            erreurs.append(f"{n} : type_valeur doit être P ou T, pas « {r.type_valeur} »")
        if r.valeur_m.strip() and not r.source.strip():
            erreurs.append(f"{n} : une valeur sans source n'est pas acceptée")
        if not r.releve.strip():
            erreurs.append(f"{n} : date de relevé manquante")
    if df.id.duplicated().any():
        erreurs.append(f"identifiants en double : {df.id[df.id.duplicated()].tolist()}")
    if erreurs:
        sys.exit(f"{chemin.name} mal rempli :\n  " + "\n  ".join(erreurs))
    out = df.copy()
    for c in ("valeur_m", "longueur_quai_m", "chenal_officiel_m"):
        out[c] = pd.to_numeric(out[c].str.replace(",", ".", regex=False), errors="coerce")
    out["longueur_max_m"] = out["longueur_max_m"].map(_longueur)
    return out.set_index("id")


def tirant_admissible(valeur_m, type_valeur: str) -> float:
    """Ramène une valeur de quai au plus grand tirant d'eau de navire accepté (règle D-E1-04)."""
    if pd.isna(valeur_m):
        return float("nan")
    return float(valeur_m) if type_valeur == "T" else float(valeur_m) - MARGE_QUAI_M


def extraire(df: pd.DataFrame, croisiere: pd.DataFrame | None = None) -> pd.DataFrame:
    """Une ligne par port de 6.6.3 : coordonnées et colonnes du WPI, puis quais de croisière.

    croisiere : contenu de data/ports_croisiere.csv (lire_croisiere), prioritaire sur le WPI ;
    None = repli sur le WPI seul (comportement d'avant le 18/11/2026).
    """
    lignes = []
    for pid, nom, pays, lat0, lon0, eu, role, motif in PORTS_6_6_3:
        r, methode = trouver(df, pid, pays, motif, (lat0, lon0))
        ligne = {"id": pid, "name": nom, "country": pays, "eu": str(eu).lower(), "role": role,
                 "lat": lat0, "lon": lon0, "coord_source": "6.6.3 (H)", "wpi_methode": methode}
        if r is not None:
            ligne.update({k: r[k] for k in ["wpi_number", "main_name", "locode", "harbor_size", "harbor_type",
                                            "shelter", "swell_restriction", "overhead_limits"] + NUMERIQUES})
            if pd.notna(r.lat) and pd.notna(r.lon):
                ligne.update(lat=round(r.lat, 5), lon=round(r.lon, 5), coord_source="WPI")
                ligne["ecart_6_6_3_km"] = round(distance_km((r.lat, r.lon), (lat0, lon0)), 1)
        lignes.append(ligne)
    out = pd.DataFrame(lignes).rename(columns={"main_name": "wpi_name", "locode": "wpi_locode"})
    for c in NUMERIQUES + ["wpi_number", "wpi_name", "wpi_locode", "harbor_size", "harbor_type",
                           "shelter", "swell_restriction", "overhead_limits", "ecart_6_6_3_km"]:
        if c not in out:
            out[c] = pd.NA
    # Colonnes attendues par le chargement Neo4j (6.6.5) et la requête Q1 (6.6.6).
    # max_draft_m = plus grand tirant d'eau de navire accepté (marge comprise, voir le début du fichier).
    croisiere = croisiere if croisiere is not None else pd.DataFrame(columns=COLONNES_CROISIERE[1:])
    colonnes_quai = {"cruise_berth": pd.NA, "cruise_value_m": pd.NA, "cruise_value_type": pd.NA,
                     "cruise_quay_length_m": pd.NA, "official_channel_m": pd.NA, "cruise_source": pd.NA,
                     "cruise_link": pd.NA, "cruise_published": pd.NA, "cruise_surveyed": pd.NA,
                     "cruise_hypothesis": pd.NA, "cruise_note": pd.NA}
    for c, v in colonnes_quai.items():
        out[c] = v
    for c in ("max_draft_m", "max_loa_m"):
        out[c] = float("nan")
    out["max_draft_source"] = "inconnue"
    for i, r in out.iterrows():
        if r.id in croisiere.index:
            q = croisiere.loc[r.id]
            candidats = {"quai de croisière": tirant_admissible(q.valeur_m, q.type_valeur),
                         "chenal officiel": q.chenal_officiel_m / PIED_DE_PILOTE
                         if pd.notna(q.chenal_officiel_m) else float("nan")}
            connus = {k: v for k, v in candidats.items() if pd.notna(v)}
            if connus:
                limite = min(connus, key=connus.get)
                out.at[i, "max_draft_m"] = round(connus[limite], 3)
                hyp = " (H)" if q.hypothese.strip().lower() == "oui" else ""
                out.at[i, "max_draft_source"] = (f"{limite} ({q.type_valeur if limite == 'quai de croisière' else 'chenal'})"
                                                 f", data/ports_croisiere.csv{hyp}")
            out.at[i, "max_loa_m"] = q.longueur_max_m     # vide = inconnue, même si le WPI donne une valeur
            out.at[i, "cruise_berth"] = q.poste
            out.at[i, "cruise_value_m"] = q.valeur_m
            out.at[i, "cruise_value_type"] = q.type_valeur
            out.at[i, "cruise_quay_length_m"] = q.longueur_quai_m
            out.at[i, "official_channel_m"] = q.chenal_officiel_m
            out.at[i, "cruise_source"] = q.source
            out.at[i, "cruise_link"] = q.lien
            out.at[i, "cruise_published"] = q.publie
            out.at[i, "cruise_surveyed"] = q.releve
            out.at[i, "cruise_hypothesis"] = q.hypothese
            out.at[i, "cruise_note"] = q.remarque
        else:
            # Repli : WPI seul, profondeur limitante min(chenal, quai de commerce) avec 10 % de marge (H)
            prof = pd.Series([r.channel_depth_m, r.cargo_pier_depth_m], dtype=float).min(skipna=True)
            if pd.notna(prof):
                out.at[i, "max_draft_m"] = round(prof / PIED_DE_PILOTE, 3)
                out.at[i, "max_draft_source"] = "min(chenal, quai de commerce) WPI / 1,10 (H)"
            out.at[i, "max_loa_m"] = r.max_vessel_length_m
    # « non limitée » : colonne booléenne à part, max_loa_m vide (lisible par LOAD CSV de Neo4j en E2)
    out["max_loa_unlimited"] = out["max_loa_m"].map(lambda v: bool(pd.notna(v) and v == SANS_LIMITE))
    out.loc[out.max_loa_unlimited, "max_loa_m"] = float("nan")
    out["max_air_draft_m"] = pd.NA       # le WPI ne donne pas de hauteur libre chiffrée
    out["shore_power"] = pd.NA           # à renseigner à la main (sites des ports)
    out["berths_cruise"] = pd.NA         # idem
    ordre = ["id", "name", "country", "lat", "lon", "eu", "role", "max_draft_m", "max_loa_m",
             "max_loa_unlimited", "max_air_draft_m", "shore_power", "berths_cruise", "max_draft_source"] + list(colonnes_quai) + [
             "coord_source",
             "ecart_6_6_3_km", "wpi_methode", "wpi_number", "wpi_name", "wpi_locode", "harbor_size",
             "harbor_type", "shelter", "swell_restriction", "overhead_limits"] + NUMERIQUES
    return out[ordre]


def compatibilite_q1(ports: pd.DataFrame, navire: dict = NAVIRE) -> pd.DataFrame:
    """Requête Q1 (6.6.6) en Python : statut compatible / incompatible / inconnu pour chaque port.

    Sert de filtre des substituts en attendant Neo4j (E5a), puis de contrôle de Q1 (E2).
    """
    res = []
    illimite = (ports["max_loa_unlimited"].astype(str).str.lower() == "true") if "max_loa_unlimited" in ports \
        else pd.Series(False, index=ports.index)
    for r, sans_limite in zip(ports.itertuples(), illimite):
        besoin = navire["draft_m"]          # la marge sous la coque est déjà dans max_draft_m (D-E1-04)
        if sans_limite:
            longueur = True
        else:
            longueur = None if pd.isna(r.max_loa_m) else r.max_loa_m >= navire["loa_m"]
        tests = {"profondeur": None if pd.isna(r.max_draft_m) else r.max_draft_m >= besoin,
                 "longueur": longueur}
        if False in tests.values():
            statut = "incompatible"
        elif None in tests.values():
            statut = "inconnu"
        else:
            statut = "compatible"
        res.append({"id": r.id, "name": r.name, "role": r.role, "statut_q1": statut,
                    "marge_profondeur_m": None if pd.isna(r.max_draft_m) else round(r.max_draft_m - besoin, 2),
                    "marge_longueur_m": None if (sans_limite or pd.isna(r.max_loa_m))
                    else round(r.max_loa_m - navire["loa_m"], 2),
                    "longueur_non_limitee": bool(sans_limite),
                    "donnees_manquantes": ", ".join(k for k, v in tests.items() if v is None)})
    return pd.DataFrame(res)


def main(argv=None, racine: Path | None = None):
    ap = argparse.ArgumentParser(description="Extraction des 14 ports depuis le World Port Index (étape E1).")
    ap.add_argument("--wpi", default="data/raw/UpdatedPub150.csv", help="chemin du fichier UpdatedPub150.csv")
    ap.add_argument("--croisiere", default="data/ports_croisiere.csv",
                    help="quais de croisière (sources officielles), prioritaires sur le WPI")
    ap.add_argument("--sortie", default="data/ports.csv")
    a = ap.parse_args(argv)
    racine = Path(racine or Path.cwd())
    chemin = racine / a.wpi
    if not chemin.exists():
        sys.exit(f"Fichier introuvable : {chemin}\nTélécharge UpdatedPub150.csv (lien dans data/SOURCES.md) "
                 f"et place-le dans data/raw/.")
    df = lire_wpi(chemin)
    print(f"World Port Index : {len(df)} entrées lues ({chemin.name})")
    fichier_croisiere = racine / a.croisiere
    if fichier_croisiere.exists():
        croisiere = lire_croisiere(fichier_croisiere)
        print(f"Quais de croisière : {len(croisiere)} ports lus ({fichier_croisiere.name}), prioritaires sur le WPI")
    else:
        croisiere = None
        print(f"Attention : {a.croisiere} absent ; profondeur du quai de COMMERCE du WPI utilisée (H).")
    ports = extraire(df, croisiere)
    sortie = racine / a.sortie
    sortie.parent.mkdir(parents=True, exist_ok=True)
    ports.to_csv(sortie, index=False)
    q1 = compatibilite_q1(ports)
    q1.to_csv(sortie.with_name("ports_q1_apercu.csv"), index=False)

    print(f"\n{'id':6} {'port':18} {'méthode':26} {'écart 6.6.3':>11} {'tirant adm. (m)':>15} "
          f"{'long. max (m)':>13}  Q1")
    for p, q in zip(ports.itertuples(), q1.itertuples()):
        ec = "" if pd.isna(p.ecart_6_6_3_km) else f"{p.ecart_6_6_3_km:.1f} km"
        pr = "" if pd.isna(p.max_draft_m) else f"{p.max_draft_m:.2f}"
        lo = "non limitée" if p.max_loa_unlimited else ("" if pd.isna(p.max_loa_m) else f"{p.max_loa_m:.0f}")
        print(f"{p.id:6} {p.name:18} {p.wpi_methode:26} {ec:>11} {pr:>15} {lo:>13}  {q.statut_q1}"
              + (f" (manque : {q.donnees_manquantes})" if q.donnees_manquantes else ""))
    introuvables = ports[ports.wpi_methode == "introuvable"].id.tolist()
    if introuvables:
        print(f"\nIntrouvables dans le WPI : {introuvables} (coordonnées 6.6.3 (H) conservées).")
    # Contrôle de vraisemblance : le Meraviglia fait réellement escale dans les 6 ports de la boucle.
    # Si Q1 les déclare incompatibles, c'est la donnée WPI (quai de commerce) qui ne convient pas, pas le navire.
    faux = q1[(q1.role == "boucle") & (q1.statut_q1 == "incompatible")].id.tolist()
    if faux:
        print(f"\nIncohérence : {faux} reçoivent réellement le navire mais sont « incompatibles ». "
              f"Vérifier leur ligne dans data/ports_croisiere.csv (valeur, type P ou T, source).")
    loin = ports[ports.ecart_6_6_3_km > 15]
    if not loin.empty:
        print(f"\nÀ vérifier : écart de plus de 15 km avec 6.6.3 pour {loin.id.tolist()} (mauvaise entrée du WPI ?).")
    print(f"\nÉcrit : {sortie.relative_to(racine)} et {sortie.with_name('ports_q1_apercu.csv').relative_to(racine)}")
    print("Rappel : relancer ensuite  python -m src.data.fetch_climate --plan  (routes recalculées "
          "avec les coordonnées du WPI).")
    return 0


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    sys.exit(main())
