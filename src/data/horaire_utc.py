"""Étape E1 : horaire publié de la boucle, converti en temps universel coordonné (UTC).

Les compagnies publient les heures d'escale en heure LOCALE du port (usage
général des itinéraires de croisière ; voir data/SOURCES.md). La Tunisie est à
UTC+1 toute l'année ; l'Italie, la France et l'Espagne sont à UTC+2 en été
(heure d'été du 29 mars au 25 octobre 2026), donc pendant toute la saison.

Entrée  : data/horaire_publie_local.csv (heures locales relevées, jour 0 = jeudi de départ).
Sorties : data/horaire_publie_utc.csv  (escales, une ligne par port et par croisière)
          data/troncons_horaire_utc.csv (tronçons : départ, arrivée et heures en mer en UTC)

Contrôle : 110 h en mer et 58 h à quai par croisière (00.8), identiques pour tous les départs.

Utilisation : python -m src.data.horaire_utc [--premier 2026-06-04 --dernier 2026-10-08]
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo   # sous Windows, nécessite le paquet tzdata (installé avec pandas)

import pandas as pd


def convertir(local: pd.DataFrame, depart: date) -> pd.DataFrame:
    """Une croisière : heures locales -> UTC."""
    lignes = []
    for r in local.itertuples():
        jour = depart + timedelta(days=int(r.jour))
        tz = ZoneInfo(r.fuseau)

        def utc(hhmm):
            if not isinstance(hhmm, str) or not hhmm:
                return pd.NaT
            h, m = map(int, hhmm.split(":"))
            return datetime(jour.year, jour.month, jour.day, h, m, tzinfo=tz).astimezone(timezone.utc)

        a, d = utc(r.arrivee_locale), utc(r.depart_locale)
        decalage = datetime(jour.year, jour.month, jour.day, 12, tzinfo=tz).utcoffset()
        lignes.append({"depart_croisiere": depart.isoformat(), "seq": r.seq, "port_id": r.port_id,
                       "fuseau": r.fuseau, "decalage_utc_h": decalage.total_seconds() / 3600,
                       "arrivee_locale": r.arrivee_locale if isinstance(r.arrivee_locale, str) else "",
                       "depart_locale": r.depart_locale if isinstance(r.depart_locale, str) else "",
                       "arrivee_utc": a, "depart_utc": d,
                       "escale_h": (d - a).total_seconds() / 3600 if pd.notna(a) and pd.notna(d) else None})
    return pd.DataFrame(lignes)


def troncons(esc: pd.DataFrame) -> pd.DataFrame:
    """Tronçons T1 à T6 : du départ du port k-1 à l'arrivée au port k."""
    lignes = []
    for (dep, g) in esc.groupby("depart_croisiere"):
        g = g.sort_values("seq").reset_index(drop=True)
        for k in range(1, len(g)):
            lignes.append({"depart_croisiere": dep, "troncon": f"T{k}", "from_id": g.port_id[k - 1],
                           "to_id": g.port_id[k], "depart_utc": g.depart_utc[k - 1], "arrivee_utc": g.arrivee_utc[k],
                           "mer_h": (g.arrivee_utc[k] - g.depart_utc[k - 1]).total_seconds() / 3600})
    return pd.DataFrame(lignes)


def main(argv=None, racine: Path | None = None):
    ap = argparse.ArgumentParser(description="Horaire publié converti en UTC (étape E1).")
    ap.add_argument("--premier", default="2026-06-04", help="premier départ (jeudi)")
    ap.add_argument("--dernier", default="2026-10-08", help="dernier départ de la boucle de 7 nuits")
    a = ap.parse_args(argv)
    racine = Path(racine or Path.cwd())
    local = pd.read_csv(racine / "data" / "horaire_publie_local.csv", dtype={"arrivee_locale": str, "depart_locale": str})
    d, fin = date.fromisoformat(a.premier), date.fromisoformat(a.dernier)
    departs = []
    while d <= fin:
        departs.append(d)
        d += timedelta(days=7)
    esc = pd.concat([convertir(local, d) for d in departs], ignore_index=True)
    tr = troncons(esc)
    # contrôles
    mer = tr.groupby("depart_croisiere").mer_h.sum()
    quai = esc.groupby("depart_croisiere").escale_h.sum()
    assert (mer.round(2) == mer.iloc[0].round(2)).all(), "heures en mer différentes selon le départ (heure d'été ?)"
    for c in ("arrivee_utc", "depart_utc"):
        esc[c] = esc[c].map(lambda x: x.strftime("%Y-%m-%dT%H:%MZ") if pd.notna(x) else "")
        tr[c] = tr[c].map(lambda x: x.strftime("%Y-%m-%dT%H:%MZ"))
    esc.to_csv(racine / "data" / "horaire_publie_utc.csv", index=False)
    tr.to_csv(racine / "data" / "troncons_horaire_utc.csv", index=False)
    print(f"{len(departs)} départs du {departs[0]:%d/%m} au {departs[-1]:%d/%m/%Y} ; "
          f"par croisière : {mer.iloc[0]:.1f} h en mer, {quai.iloc[0]:.1f} h à quai (La Goulette comprise)")
    print(tr[tr.depart_croisiere == departs[0].isoformat()][["troncon", "from_id", "to_id", "depart_utc",
                                                              "arrivee_utc", "mer_h"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    sys.exit(main())
