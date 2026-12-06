"""Extrait le trait de côte de la Méditerranée occidentale pour les cartes du tableau de bord (E6, D-E6-14).

Source : Natural Earth, « Land » au 1:10 m (domaine public), fichier ne_10m_land.geojson
(dépôt nvkelso/natural-earth-vector, dossier geojson/). Le tableau de bord ne télécharge rien :
il lit la copie versionnée data/carte/cote_mediterranee.geojson (≈ 38 Ko).

Pour la refaire (une seule fois, réseau nécessaire pour obtenir le fichier source) :
    python -m pip install "shapely>=2,<3"
    python scripts/extraire_cote.py chemin\\vers\\ne_10m_land.geojson

Traitement : découpe sur 2° O à 18° E et 33,5° à 46,5° N ; simplification à 0,01° (environ 1 km,
topologie conservée) ; coordonnées arrondies au millième de degré.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
SORTIE = RACINE / "data" / "carte" / "cote_mediterranee.geojson"
CADRE = (-2.0, 33.5, 18.0, 46.5)          # longitude min, latitude min, longitude max, latitude max
TOLERANCE = 0.01                          # degrés


def arrondir(c):
    """Arrondit récursivement des coordonnées [lon, lat] au millième de degré."""
    return [arrondir(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], 3), round(c[1], 3)]


def extraire(source: Path, sortie: Path = SORTIE) -> int:
    from shapely.geometry import box, mapping, shape
    cadre = box(*CADRE)
    entites = []
    for f in json.loads(source.read_text(encoding="utf-8"))["features"]:
        g = shape(f["geometry"]).intersection(cadre)
        if g.is_empty:
            continue
        g = json.loads(json.dumps(mapping(g.simplify(TOLERANCE, preserve_topology=True))))
        g["coordinates"] = arrondir(g["coordinates"])
        entites.append({"type": "Feature", "properties": {}, "geometry": g})
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps({"type": "FeatureCollection", "features": entites}, separators=(",", ":")),
                      encoding="utf-8")
    return len(entites)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    n = extraire(Path(sys.argv[1]))
    print(f"{n} entités écrites dans {SORTIE.relative_to(RACINE)} ({SORTIE.stat().st_size / 1024:.0f} Ko)")
