"""Vérifie que chaque lien de la page « Sources » s'ouvre encore (D-E6-31).

Lancement (PowerShell, à la racine du dépôt, environnement virtuel activé ; il faut Internet) :
    python scripts/verifier_liens.py
Ouvre chaque adresse de app/sources.py (articles, données, ports, règles, presse, outils, origine des
fichiers) et écrit un tableau à l'écran et dans resultats/verification_liens.csv :
    OK       la page répond (code HTTP inférieur à 400) ;
    BLOQUÉ   le site refuse les programmes (403, 401, 429) : l'ouvrir à la main dans le navigateur ;
    CASSÉ    la page n'existe plus (404, 410...) ou le site ne répond pas : à remplacer.
Le tableau de bord, lui, ne télécharge rien : ce script est le seul à aller sur Internet.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import requests

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from app.sources import ORIGINES, SOURCES  # noqa: E402

ENTETES = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/131.0 Safari/537.36", "Accept-Language": "en,fr;q=0.8"}


def liens() -> dict[str, list[str]]:
    """{adresse : identifiants qui l'utilisent}."""
    out: dict[str, list[str]] = {}
    for i, s in SOURCES.items():
        if s.get("url"):
            out.setdefault(s["url"], []).append(i)
    for _, _, _, entrees in ORIGINES:
        for e in entrees:
            if e["url"]:
                out.setdefault(e["url"], []).append(e["fichiers"].split()[0])
    return out


def verifier(url: str) -> tuple[str, str]:
    try:
        r = requests.get(url, headers=ENTETES, timeout=25, allow_redirects=True, stream=True)
        r.close()
    except requests.RequestException as e:
        return "CASSÉ", type(e).__name__
    if r.status_code < 400:
        return "OK", str(r.status_code)
    if r.status_code in (401, 403, 429):
        return "BLOQUÉ", str(r.status_code)
    return "CASSÉ", str(r.status_code)


def main() -> None:
    lignes = []
    tous = liens()
    for k, (url, ids) in enumerate(tous.items(), start=1):
        etat, code = verifier(url)
        lignes.append({"etat": etat, "code": code, "ids": " ".join(ids), "url": url})
        print(f"{k:2d}/{len(tous)}  {etat:7s} {code:>15s}  {' '.join(ids):12s} {url}", flush=True)
    sortie = RACINE / "resultats" / "verification_liens.csv"
    sortie.parent.mkdir(exist_ok=True)
    with open(sortie, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["etat", "code", "ids", "url"])
        w.writeheader()
        w.writerows(lignes)
    n = {e: sum(1 for l in lignes if l["etat"] == e) for e in ("OK", "BLOQUÉ", "CASSÉ")}
    print(f"\n{n['OK']} OK, {n['BLOQUÉ']} bloqués (à ouvrir à la main), {n['CASSÉ']} cassés. Tableau : {sortie}")


if __name__ == "__main__":
    main()
