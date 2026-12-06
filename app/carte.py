"""Fond de carte du tableau de bord : la vraie côte, sans réseau (D-E6-14).

Lit data/carte/cote_mediterranee.geojson (Natural Earth 1:10 m, domaine public, découpé et
simplifié par scripts/extraire_cote.py), les routes réelles des tronçons (data/legs_searoute.csv,
réseau MARNET via searoute) et les ports (data/ports.csv, World Port Index).
Aucune tuile, aucun téléchargement : tout est sur la machine.

Deux usages :
* Plotly (cartes des pages Calendar et Red flag) : la terre est un polygone rempli en sable ;
* SVG (carte animée du Garage) : projection équirectangulaire simple, corrigée de cos(latitude).
"""
from __future__ import annotations

import ast
import json
import math
from functools import lru_cache

import pandas as pd

from app.commun import GRIS, RACINE, SABLE

FICHIER_COTE = RACINE / "data" / "carte" / "cote_mediterranee.geojson"
CADRE_BOUCLE = (0.5, 16.5, 35.3, 45.0)          # longitude min, max ; latitude min, max (la boucle)


@lru_cache(maxsize=1)
def anneaux() -> list[list[tuple[float, float]]]:
    """Contours de la terre : liste d'anneaux [(lon, lat), ...] (extérieurs et trous)."""
    fc = json.loads(FICHIER_COTE.read_text(encoding="utf-8"))
    out = []
    for f in fc["features"]:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            for ring in poly:
                out.append([(float(x), float(y)) for x, y in ring])
    return out


@lru_cache(maxsize=1)
def troncons() -> pd.DataFrame:
    """Tronçons T1 à T6 avec leur polyligne réelle [(lat, lon), ...] (data/legs_searoute.csv)."""
    t = pd.read_csv(RACINE / "data" / "legs_searoute.csv")
    t["points"] = [ast.literal_eval(p) for p in t.polyligne]
    return t


@lru_cache(maxsize=1)
def ports() -> pd.DataFrame:
    return pd.read_csv(RACINE / "data" / "ports.csv", usecols=["id", "lat", "lon", "role"])


# --------------------------------------------------------------------------- Plotly

def ajouter_terre(fig, cadre: tuple | None = None) -> None:
    """Ajoute la terre (sable, trait gris) à une figure Plotly en longitude / latitude, sous les données.
    Les anneaux sont séparés par None : une seule trace, remplie anneau par anneau."""
    import plotly.graph_objects as go
    xs, ys = [], []
    for r in anneaux():
        if cadre is not None and not any(cadre[0] - 1 <= x <= cadre[1] + 1 and cadre[2] - 1 <= y <= cadre[3] + 1
                                         for x, y in r[:: max(1, len(r) // 50)]):
            continue
        xs += [p[0] for p in r] + [None]
        ys += [p[1] for p in r] + [None]
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", fill="toself", fillcolor=SABLE,
                             line=dict(color=GRIS, width=0.7), hoverinfo="skip", showlegend=False))


def axes_carte(fig, cadre: tuple = CADRE_BOUCLE, mer: str = "#e3eef4") -> None:
    """Axes sans graduations, cadre fixe, proportions respectées (1° de latitude plus long qu'1° de longitude)."""
    lat0 = (cadre[2] + cadre[3]) / 2
    fig.update_xaxes(range=[cadre[0], cadre[1]], visible=False, fixedrange=False)
    fig.update_yaxes(range=[cadre[2], cadre[3]], visible=False, scaleanchor="x",
                     scaleratio=1 / math.cos(math.radians(lat0)))
    fig.update_layout(plot_bgcolor=mer)


# --------------------------------------------------------------------------- SVG (carte animée)

class Projection:
    """Équirectangulaire corrigée : x proportionnel à la longitude, y à la latitude / cos(lat0)."""

    def __init__(self, cadre: tuple = CADRE_BOUCLE, largeur: float = 640.0):
        self.cadre = cadre
        self.kx = largeur / (cadre[1] - cadre[0])
        self.ky = self.kx / math.cos(math.radians((cadre[2] + cadre[3]) / 2))
        self.largeur, self.hauteur = largeur, (cadre[3] - cadre[2]) * self.ky

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        return (lon - self.cadre[0]) * self.kx, (self.cadre[3] - lat) * self.ky


def terre_svg(pr: Projection) -> str:
    """Un seul chemin SVG pour toute la terre visible (règle evenodd : les lacs restent des trous)."""
    morceaux = []
    for r in anneaux():
        if not any(pr.cadre[0] - 2 <= x <= pr.cadre[1] + 2 and pr.cadre[2] - 2 <= y <= pr.cadre[3] + 2 for x, y in r):
            continue
        pts = [pr(x, y) for x, y in r]
        morceaux.append("M" + " L".join(f"{a:.1f},{b:.1f}" for a, b in pts) + " Z")
    return " ".join(morceaux)
