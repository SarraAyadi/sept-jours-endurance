"""Aperçu du graphe Neo4j dans le tableau de bord (D-E6-25) : page Garage, « What the graph knows ».

Le sous-graphe du navire et de sa boucle, lu dans Neo4j par la requête APERCU_GRAPHE
(neo4j/03_queries.cypher) : une ligne par arête orientée a -[rel]-> b. Sans Neo4j, le même
sous-graphe est reconstruit à partir des fichiers préparés pour le chargement
(src/kg/preparation.py) ; la page le dit, et les relations écrites par le graphe lui-même
(SUBJECT_TO des tronçons, statuts M4) n'y sont pas.

Deux vues du MÊME sous-graphe (choix de Sarra, 23/11/2026) :
* « Sea view » : les nœuds posés sur la vraie carte (ports à leurs coordonnées, tronçons sur leur
  route réelle, zones de mer en pointillé, règles en bouées le long des tronçons) ;
* « Graph view » : nœuds et flèches orientées, le nom de la relation écrit, comme Neo4j Browser.
  La boucle y apparaît comme un cycle Port -> Leg -> Port -> ... (partie 2 du cours : graphe
  orienté, cycle, degré entrant et sortant, parcours).
Les observations (« What we noticed ») sont calculées sur ce sous-graphe, jamais recopiées.
"""
from __future__ import annotations

import math
from html import escape

import networkx as nx
import pandas as pd
import streamlit as st

from app import animations, carte, commun
from app.commun import (GRIS_FONCE, MAGENTA, MER, NOIR, NUIT, RACINE, SABLE, SARCELLE,
                        nb, nom_port)

ZONES_EN = {"WZ_LION": "Gulf of Lion", "WZ_LIGURIAN": "Ligurian Sea", "WZ_TYRRHENIAN": "Tyrrhenian Sea",
            "WZ_SICILY": "Sicily Channel", "WZ_BALEARIC": "Balearic Sea"}
REGLES_EN = {"MARPOL_VI_14_GLOBAL": "MARPOL sulphur 0.50%", "MED_SOX_ECA": "Med SOx area 0.10%",
             "EU_ETS_MARITIME": "EU carbon market", "FUELEU_MARITIME": "FuelEU Maritime",
             "IMO_CII": "IMO carbon rating", "SOLAS_WEATHER": "Safety: wave limit",
             "NWMED_PSSA": "Protected sea area (PSSA)", "BCN_CRUISE_TAX": "Barcelona cruise tax"}
LIGNES = ["a_type", "a_id", "a_nom", "rel", "b_type", "b_id", "b_nom", "part"]
# Requête de Neo4j Browser du sous-graphe de la boucle (figure 1, export du 24/11/2026), en une seule ligne
# à coller : les identifiants sont écrits en clair (pas de :param). La page, elle, lit APERCU_GRAPHE.
REQUETE_BROWSER = """MATCH p=(:Ship {id:'IMO9760512'})-[:ASSIGNED_TO]->(:Route {id:'BOUCLE_LGN_2026'})
-[:HAS_LEG]->(:Leg)-[:DEPARTS_FROM|ARRIVES_AT|CROSSES]->(x)
WHERE NOT x:Regulation AND (NOT x:WeatherZone OR x.scenario = 'reference')
RETURN p"""


def nom(type_: str, id_: str, nom_: str | None = None) -> str:
    """Nom anglais court d'un nœud (le graphe stocke les noms en français)."""
    if type_ == "Port":
        return nom_port(id_)
    if type_ == "WeatherZone":
        return ZONES_EN.get(id_, nom_ or id_)
    if type_ == "Regulation":
        if id_.startswith("PORT_ACCESS_"):
            return f"Port access: {nom_port(id_[12:])}"
        return REGLES_EN.get(id_, id_)
    if type_ == "Leg":
        return str(nom_ or id_).split("_")[-1]
    if type_ == "Ship":
        return "MSC Meraviglia"
    if type_ == "Route":
        return "The La Goulette loop"
    return str(nom_ or id_)


# ----------------------------------------------------------------------------- extraction

@st.cache_data(show_spinner=False)
def _depuis_fichiers() -> pd.DataFrame:
    """Le même sous-graphe, reconstruit à partir des tables préparées pour le chargement de Neo4j.
    Manquent : SUBJECT_TO (écrit par le graphe, statuts M4) ; COMPATIBLE_WITH vient de Q1 en fichier."""
    from src.kg import preparation as pp
    t = pp.preparer(commun.config(), avec_meteo=False).tables
    nav, route, legs = t["navire"].iloc[0], t["route"].iloc[0], t["troncons"]
    lignes = [("Ship", nav.id, nav["name"], "ASSIGNED_TO", "Route", route.id, route["name"], None)]
    for l in legs.itertuples():
        lignes += [("Route", route.id, route["name"], "HAS_LEG", "Leg", l.id, l.troncon, None),
                   ("Leg", l.id, l.troncon, "DEPARTS_FROM", "Port", l.from_id, None, None),
                   ("Leg", l.id, l.troncon, "ARRIVES_AT", "Port", l.to_id, None, None)]
    for c in t["croisements"].itertuples():
        tr = legs.set_index("id").loc[c.leg_id, "troncon"]
        lignes.append(("Leg", c.leg_id, tr, "CROSSES", c.cible_label, c.cible_id, None, float(c.share)))
    boucle = set(legs.from_id)
    for a in t["applique"].itertuples():
        if a.cible_label == "WeatherZone" or a.cible_id in boucle:
            lignes.append(("Regulation", a.reg_id, None, "APPLIES_TO", a.cible_label, a.cible_id, None, None))
    q1 = pd.read_csv(RACINE / "data" / "ports_q1_apercu.csv")
    for p in q1[q1.statut_q1 == "compatible"].id:
        lignes.append(("Ship", nav.id, nav["name"], "COMPATIBLE_WITH", "Port", p, None, None))
    return pd.DataFrame(lignes, columns=LIGNES)


def apercu() -> tuple[pd.DataFrame, bool]:
    """(arêtes du sous-graphe, lu en direct dans Neo4j ?)."""
    d = commun.requete("apercu", commun.config())
    if d is not None and len(d):
        return d[LIGNES].copy(), True
    return _depuis_fichiers(), False


def noeuds(d: pd.DataFrame) -> pd.DataFrame:
    """Nœuds distincts du sous-graphe : id, type, nom anglais."""
    a = d[["a_id", "a_type", "a_nom"]].set_axis(["id", "type", "nom_graphe"], axis=1)
    b = d[["b_id", "b_type", "b_nom"]].set_axis(["id", "type", "nom_graphe"], axis=1)
    n = pd.concat([a, b]).drop_duplicates("id")
    n["nom"] = [nom(t, i, g) for t, i, g in zip(n.type, n.id, n.nom_graphe)]
    return n.reset_index(drop=True)


# ----------------------------------------------------------------------------- observations

def constats(d: pd.DataFrame) -> list[tuple[str, str, str]]:
    """« What we noticed » : puces (idée, preuve chiffrée, ce qu'on en fait), calculées sur le sous-graphe."""
    from src.kg import preparation as pp
    t = pp.preparer(commun.config(), avec_meteo=False).tables
    legs = t["troncons"].set_index("id")
    puces = []
    # 1. la boucle est un cycle : graphe orienté des ports, une arête par tronçon
    dep = d[d.rel == "DEPARTS_FROM"].set_index("a_id").b_id
    arr = d[d.rel == "ARRIVES_AT"].set_index("a_id").b_id
    P = nx.DiGraph()
    P.add_edges_from((dep[l], arr[l]) for l in dep.index if l in arr.index)
    cycle = (len(P) == P.number_of_edges() and all(P.in_degree(x) == 1 and P.out_degree(x) == 1 for x in P)
             and nx.is_strongly_connected(P))
    nt = t["next_troncons"]                                    # 48 h : la rotation à La Goulette exclue
    escales = float(nt[nt.croisiere_suivante.astype(str).str.lower() != "true"].escale_h.sum())
    dist = float(legs.loc[dep.index, "distance_nm"].sum())
    plus_long = legs.loc[dep.index].sort_values("distance_nm").iloc[-1]
    puces.append((f"The loop is a cycle of {len(P)} ports." if cycle else "The loop is not a closed cycle.",
                  f"Read each leg as an arrow from its DEPARTS_FROM port to its ARRIVES_AT port: every port is "
                  f"entered once and left once (in-degree = out-degree = 1). Walking the cycle "
                  f"gives {nb(dist, 1)} nautical miles at sea and {nb(escales)} h in port. The longest edge is "
                  f"{plus_long.troncon} ({nom_port(plus_long.from_id)} → {nom_port(plus_long.to_id)}, "
                  f"{nb(plus_long.distance_nm, 1)} nm).", "a closed walk: the next cruise starts where this one ends"))
    # 2. zones de mer : degré entrant de chaque zone (tronçons qui la traversent)
    cz = d[(d.rel == "CROSSES") & (d.b_type == "WeatherZone")]
    par_zone = cz.groupby("b_id").a_nom.apply(lambda s: sorted(str(x) for x in s))
    seuls = [ZONES_EN.get(z, z) for z, l in par_zone.items() if len(l) == 1]
    deux = {z: l for z, l in par_zone.items() if len(l) == 2}
    lion = par_zone.get("WZ_LION")
    puces.append((f"{len(deux)} of the {len(par_zone)} sea areas are shared by two neighbouring legs.",
                  (f"Only the {', '.join(seuls)} is crossed by a single leg. " if seuls else "")
                  + (f"The Gulf of Lion is crossed by {' and '.join(lion)}, the two legs around Marseille." if lion is not None else ""),
                  "one storm there hits two legs in a row"))
    # 3. zone marine protégée (PSSA) : part de chaque tronçon
    ps = d[(d.rel == "CROSSES") & (d.b_id == "NWMED_PSSA")].sort_values("a_nom")
    if len(ps):
        entiers = [str(x) for x, p in zip(ps.a_nom, ps.part) if p is not None and float(p) >= 0.999]
        puces.append((f"{len(ps)} legs cross the protected sea area (PSSA).",
                      ", ".join(f"{x} {100 * float(p):.0f}%" for x, p in zip(ps.a_nom, ps.part))
                      + (f": {' and '.join(entiers)} sail inside it all the way." if entiers else "."),
                      "voluntary slow-down zone: speed matters there"))
    # 4. compatibilité des ports (Q1) : le graphe n'invente rien
    q1 = pd.read_csv(RACINE / "data" / "ports_q1_apercu.csv")
    n_comp = int((d.rel == "COMPATIBLE_WITH").sum())
    serre = q1.sort_values("marge_profondeur_m").iloc[0]
    puces.append((f"Only {n_comp} of the {len(q1)} ports are proven compatible.",
                  f"{int((q1.statut_q1 == 'inconnu').sum())} stay « unknown » (length not published): the graph never "
                  f"assumes. Tightest: {nom_port(serre.id)}, {nb(serre.marge_profondeur_m, 2)} m of water under the keel.",
                  "a substitute port must come from the proven list"))
    return puces


# ----------------------------------------------------------------------------- dessin

def _dessin(svg: str) -> None:
    """Le SVG est inséré par un script (st.html filtre les balises SVG écrites directement, 20/11/2026)."""
    i = animations._id()
    animations._html(f'<div id="{i}"><div class="c"></div></div><script>{animations._injecte(i, {".c": svg})}</script>')


# ----------------------------------------------------------------------------- Sea view (carte)

def vue_mer(d: pd.DataFrame, hauteur_px: int = 600) -> None:
    """Le sous-graphe posé sur la vraie carte. Survol : <title> de chaque élément (type, id, relations)."""
    pr = carte.Projection(carte.CADRE_BOUCLE, largeur=1000.0)
    W, H = pr.largeur, pr.hauteur
    legs = carte.troncons().set_index("troncon")
    pts = carte.ports().set_index("id")
    t = escape
    svg = [f'<rect width="{W:.0f}" height="{H:.0f}" fill="{MER}"/>']
    # zones de mer (rectangles de référence) : WeatherZone, avec les tronçons qui les traversent
    from src.kg import preparation as pp
    zref = pp.zones_reference(RACINE)
    cz = d[(d.rel == "CROSSES") & (d.b_type == "WeatherZone")]
    etiquettes = []
    for z in zref.itertuples():
        x0, y0 = pr(z.lon_min, z.lat_max)
        x1, y1 = pr(z.lon_max, z.lat_min)
        qui = ", ".join(f"{a} ({100 * float(p):.0f}%)" for a, p in zip(cz[cz.b_id == z.id].a_nom, cz[cz.b_id == z.id].part))
        svg.append(f'<g><title>WeatherZone · {t(ZONES_EN.get(z.id, z.id))}&#10;CROSSES ← {t(qui)}</title>'
                   f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" fill="{MER}" '
                   f'fill-opacity=".25" stroke="{GRIS_FONCE}" stroke-width="1" stroke-dasharray="4 5"/></g>')
        etiquettes.append(f'<text x="{x0 + 6:.1f}" y="{y1 - 8:.1f}" font-family="Georgia,serif" font-style="italic" '
                          f'font-size="15" letter-spacing="2" fill="{GRIS_FONCE}" paint-order="stroke" stroke="{MER}" '
                          f'stroke-width="3"><title>WeatherZone</title>{t(ZONES_EN.get(z.id, z.id))}</text>')
    # zone marine protégée (Regulation NWMED_PSSA, polygone officiel), hachurée
    pol = pd.read_csv(RACINE / "data" / "kg" / "zones_polygones.csv")
    pol = pol[pol.zone == "PSSA"].sort_values("ordre")
    if len(pol):
        pp_ = " ".join(f"{pr(lo, la)[0]:.1f},{pr(lo, la)[1]:.1f}" for la, lo in zip(pol.lat, pol.lon))
        svg.append(f'<defs><pattern id="hpssa" width="8" height="8" patternUnits="userSpaceOnUse" '
                   f'patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="8" stroke="{MAGENTA}" '
                   f'stroke-width="1" opacity=".45"/></pattern></defs>'
                   f'<g><title>Regulation · Protected sea area (PSSA)&#10;CROSSES ← legs T3 to T6</title>'
                   f'<polygon points="{pp_}" fill="url(#hpssa)" stroke="{MAGENTA}" stroke-width=".8" '
                   f'stroke-dasharray="2 3"/></g>')
    # la terre par-dessus les zones (les rectangles et le polygone débordent sur la côte)
    svg.append(f'<path d="{carte.terre_svg(pr)}" fill="{SABLE}" stroke="{GRIS_FONCE}" stroke-width=".7" fill-rule="evenodd"/>')
    # tronçons : Leg, avec DEPARTS_FROM et ARRIVES_AT ; bouées = règles SUBJECT_TO du tronçon
    soumis = d[(d.rel == "SUBJECT_TO") & (d.a_type == "Leg")]
    for l in d[d.rel == "HAS_LEG"].b_nom.astype(str):
        if l not in legs.index:
            continue
        r = legs.loc[l]
        xy = [pr(lo, la) for la, lo in r.points]
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)
        regles = [nom("Regulation", b) for b in soumis[soumis.a_nom.astype(str) == l].b_id]
        titre = (f"Leg {l} · {nom_port(r.from_id)} → {nom_port(r.to_id)} · {nb(r.distance_searoute_nm, 1)} nm"
                 f"&#10;DEPARTS_FROM {nom_port(r.from_id)} · ARRIVES_AT {nom_port(r.to_id)}"
                 + (f"&#10;SUBJECT_TO {len(regles)} rules: {t(', '.join(regles))}" if regles else ""))
        svg.append(f'<g><title>{titre}</title><polyline points="{poly}" fill="none" stroke="#fff" stroke-width="7"/>'
                   f'<polyline points="{poly}" fill="none" stroke="{SARCELLE}" stroke-width="3.2" stroke-linejoin="round"/></g>')
        m = xy[len(xy) // 2]
        svg.append(f'<text x="{m[0] + 8:.1f}" y="{m[1] - 8:.1f}" font-family="Georgia,serif" font-size="15" '
                   f'fill="{NUIT}" paint-order="stroke" stroke="#fff" stroke-width="3">{l}</text>')
        # bouées : réparties le long du tronçon, décalées sur le côté
        n_b = len(regles)
        for j in range(n_b):
            k = int((0.25 + 0.5 * j / max(1, n_b - 1)) * (len(xy) - 1)) if n_b > 1 else len(xy) // 3
            (xa, ya), (xb, yb) = xy[max(0, k - 1)], xy[min(len(xy) - 1, k + 1)]
            nrm = math.hypot(xb - xa, yb - ya) or 1.0
            bx, by = xy[k][0] - (yb - ya) / nrm * 11, xy[k][1] + (xb - xa) / nrm * 11
            svg.append(f'<g><title>Regulation · {t(regles[j])}&#10;{l} SUBJECT_TO this rule</title>'
                       f'<path d="M{bx:.1f},{by - 6:.1f} L{bx + 4.5:.1f},{by + 4:.1f} L{bx - 4.5:.1f},{by + 4:.1f} Z" '
                       f'fill="{MAGENTA}" stroke="#fff" stroke-width=".8"/></g>')
    svg.extend(etiquettes)                                     # noms des zones, au-dessus des routes
    # ports : ceux de la boucle (pleins de blanc), les remplaçants compatibles (petits, pointillés)
    boucle = set(d[d.rel == "DEPARTS_FROM"].b_id)
    comp = set(d[d.rel == "COMPATIBLE_WITH"].b_id)
    acces = d[(d.rel == "APPLIES_TO") & (d.b_type == "Port")]
    TIRETS, ITALIQUE = 'stroke-dasharray="2 2"', 'font-style="italic"'
    for p in sorted(boucle | comp):
        if p not in pts.index:
            continue
        x, y = pr(pts.loc[p, "lon"], pts.loc[p, "lat"])
        regles = [nom("Regulation", a) for a in acces[acces.b_id == p].a_id]
        dans = p in boucle
        titre = (f"Port · {nom_port(p)}" + (" · on the loop" if dans else " · substitute")
                 + (" · COMPATIBLE_WITH the ship" if p in comp else "")
                 + (f"&#10;APPLIES_TO ← {t(', '.join(regles))}" if regles else ""))
        svg.append(f'<g><title>{titre}</title><circle cx="{x:.1f}" cy="{y:.1f}" r="{7 if dans else 5}" fill="#fff" '
                   f'stroke="{NOIR if dans else GRIS_FONCE}" stroke-width="{2 if dans else 1.3}" '
                   f'{"" if dans else TIRETS}/>'
                   f'<text x="{x + 10:.1f}" y="{y + 5:.1f}" font-family="Georgia,serif" font-size="{14 if dans else 12}" '
                   f'fill="{NOIR if dans else GRIS_FONCE}" paint-order="stroke" stroke="#fff" stroke-width="3" '
                   f'{"" if dans else ITALIQUE}>{nom_port(p)}</text></g>')
    # le navire (Ship) à son port d'attache, relié à la route (ASSIGNED_TO)
    if "TNLGN" in pts.index:
        x, y = pr(pts.loc["TNLGN", "lon"], pts.loc["TNLGN", "lat"])
        n_s = int(((d.rel == "SUBJECT_TO") & (d.a_type == "Ship")).sum())
        svg.append(f'<g transform="translate({x - 52:.1f},{y + 26:.1f})"><title>Ship · MSC Meraviglia (IMO 9760512)'
                   f'&#10;ASSIGNED_TO → the La Goulette loop'
                   + (f"&#10;SUBJECT_TO {n_s} rules" if n_s else "") + f'&#10;COMPATIBLE_WITH {len(comp)} ports</title>'
                   f'<path d="M22,0 L13,-9 L-17,-9 L-19,0 L-17,9 L13,9 Z" fill="#fff" stroke="{NUIT}" stroke-width="2"/>'
                   f'<rect x="-12" y="-4.5" width="20" height="9" fill="{SARCELLE}"/>'
                   f'<text x="0" y="26" text-anchor="middle" font-family="Georgia,serif" font-size="11" '
                   f'letter-spacing="1.5" fill="{NUIT}">SHIP</text></g>')
    _dessin(f'<svg viewBox="0 0 {W:.0f} {H:.0f}" style="width:100%;max-width:{hauteur_px * W / H:.0f}px;display:block;'
            f'margin:4px auto;border:1.5px solid {NUIT};outline:.5px solid {NUIT};outline-offset:3px">'
            f'<defs><clipPath id="cmer"><rect width="{W:.0f}" height="{H:.0f}"/></clipPath></defs>'
            f'<g clip-path="url(#cmer)">{"".join(svg)}</g></svg>')


# ----------------------------------------------------------------------------- Graph view (nœuds et flèches)

STYLE = {  # type : (forme, remplissage, trait, texte)
    "Ship": ("rect", NUIT, NUIT, "#fff"), "Route": ("double", "#fff", NUIT, NUIT),
    "Leg": ("carre", SARCELLE, NUIT, "#fff"), "Port": ("rond", "#fff", NOIR, NOIR),
    "WeatherZone": ("ellipse", "#fff", GRIS_FONCE, GRIS_FONCE), "Regulation": ("bouee", MAGENTA, MAGENTA, MAGENTA),
}


def _anneau(d: pd.DataFrame) -> list[str]:
    """Le cycle de la boucle dans l'ordre : Port, Leg, Port, Leg, ... (La Goulette d'abord)."""
    legs = d[d.rel == "HAS_LEG"].drop_duplicates("b_id").copy()
    legs["seq"] = [int(str(x).lstrip("T")) if str(x).lstrip("T").isdigit() else 99 for x in legs.b_nom]
    dep = d[d.rel == "DEPARTS_FROM"].set_index("a_id").b_id
    anneau = []
    for l in legs.sort_values("seq").b_id:
        if l in dep.index and dep[l] not in anneau:
            anneau.append(dep[l])
        anneau.append(l)
    return anneau


def _positions(d: pd.DataFrame, nds: pd.DataFrame, W: float, H: float) -> dict:
    """Mise en page déterministe, orientée comme la carte : la route au centre, le cycle
    Port -> Leg -> Port en anneau (La Goulette en bas, Naples à l'est, Barcelone à l'ouest), les zones
    de mer à l'extérieur près des tronçons qui les traversent ; en haut le navire et les ports de
    remplacement ; les règles en colonnes sur les côtés (accès au port : près de son port)."""
    cx, cy, R = W / 2, H / 2 + 28, min(W, H) * 0.27
    pos, angle = {}, {}
    for r in nds[nds.type == "Route"].id:
        pos[r] = (cx, cy)
    anneau = _anneau(d)
    n = max(1, len(anneau))
    for k, x in enumerate(anneau):
        a = math.pi / 2 + math.pi / n - 2 * math.pi * k / n    # sens antihoraire à l'écran : vers l'est d'abord
        angle[x] = a
        pos[x] = (cx + R * math.cos(a), cy + R * math.sin(a))
    occupe = list(pos.values())

    def poser(i, x, y):
        for _ in range(16):                                    # on écarte un nœud trop proche d'un autre
            if all(math.hypot(x - a, y - b) > 54 for a, b in occupe):
                break
            ang, rr = math.atan2(y - cy, x - cx) + 0.1, math.hypot(x - cx, y - cy) + 4
            x, y = cx + rr * math.cos(ang), cy + rr * math.sin(ang)
        occupe.append((x, y))
        pos[i] = (x, y)

    def direction(cibles):
        a_ = [angle[c] for c in cibles if c in angle]
        if not a_:
            return None
        sx, sy = sum(math.cos(a) for a in a_), sum(math.sin(a) for a in a_)
        return math.atan2(sy, sx) if abs(sx) + abs(sy) > 1e-6 else a_[0]

    for z in nds[nds.type == "WeatherZone"].id:
        a = direction(d[(d.b_id == z) & (d.rel == "CROSSES")].a_id.tolist())
        if a is not None:
            poser(z, cx + R * 1.6 * math.cos(a), cy + R * 1.5 * math.sin(a))
    # en haut : le navire, puis les ports de remplacement de part et d'autre
    for s in nds[nds.type == "Ship"].id:
        pos[s] = (cx, 34.0)
        occupe.append(pos[s])
    autres = [p for p in nds[nds.type == "Port"].id if p not in pos]
    for k, p in enumerate(autres):
        cote = -1 if k % 2 == 0 else 1
        rang = k // 2
        pos[p] = (cx + cote * (150 + 125 * rang), 74.0 if rang % 2 == 0 else 32.0)
        occupe.append(pos[p])
    # règles : accès au port près de son port (vers l'extérieur), les autres en colonnes latérales
    generales = []
    for g in nds[nds.type == "Regulation"].id:
        if g.startswith("PORT_ACCESS_") and g[12:] in angle:
            a = angle[g[12:]]
            poser(g, cx + R * 1.3 * math.cos(a), cy + R * 1.3 * math.sin(a))
        else:
            generales.append(g)
    for k, g in enumerate(generales):
        gauche = k % 2 == 0
        rang = k // 2
        pos[g] = (W * (0.075 if gauche else 0.925), 120 + rang * (H - 170) / max(1, (len(generales) + 1) // 2 - 1))
        occupe.append(pos[g])
    return pos


TYPES = ["Ship", "Route", "Leg", "Port", "WeatherZone", "Regulation"]


def vue_graphe(d: pd.DataFrame, montrer: list | set | None = None, hauteur_px: int = 640) -> None:
    """Le sous-graphe en nœuds et flèches orientées, à la manière de Neo4j Browser. Le nom de chaque
    relation est écrit une fois en clair (sur sa plus longue flèche), et sur chaque flèche au survol.
    Un point parcourt le cycle Port -> Leg -> Port : la boucle est un circuit du graphe orienté.
    Les positions sont calculées sur le sous-graphe complet : masquer un type ne déplace rien."""
    montrer = set(montrer or TYPES)
    nds_tout = noeuds(d)
    W, H = 1000.0, 660.0
    pos = _positions(d, nds_tout, W, H)
    d = d[d.a_type.isin(montrer) & d.b_type.isin(montrer)]
    nds = nds_tout[nds_tout.type.isin(montrer)]
    rayon = {"Ship": 18, "Route": 30, "Leg": 16, "Port": 17, "WeatherZone": 18, "Regulation": 8}
    t = escape
    traits, plus_longue = [], {}
    for r in d.itertuples():
        if r.a_id not in pos or r.b_id not in pos:
            continue
        (x0, y0), (x1, y1) = pos[r.a_id], pos[r.b_id]
        L = math.hypot(x1 - x0, y1 - y0) or 1.0
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        ra, rb = rayon.get(r.a_type, 12) + 2, rayon.get(r.b_type, 12) + 5
        xa, ya, xb, yb = x0 + ux * ra, y0 + uy * ra, x1 - ux * rb, y1 - uy * rb
        principale = r.rel in ("ASSIGNED_TO", "HAS_LEG", "DEPARTS_FROM", "ARRIVES_AT")
        regle = "Regulation" in (r.a_type, r.b_type)
        k = "P" if principale else ("M" if regle else "G")
        coul = {"P": NUIT, "M": MAGENTA, "G": GRIS_FONCE}[k]
        part = f" (share {100 * float(r.part):.0f}%)" if r.part is not None and not pd.isna(r.part) else ""
        traits.append(f'<g class="e" data-a="{t(str(r.a_id))}" data-b="{t(str(r.b_id))}"><title>{t(nom(r.a_type, r.a_id, r.a_nom))} -[{r.rel}]-> {t(nom(r.b_type, r.b_id, r.b_nom))}{part}</title>'
                      f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="{coul}" '
                      f'stroke-width="{1.7 if principale else .9}" opacity="{1 if principale else (.4 if regle else .6)}" '
                      f'marker-end="url(#fl{k})"/>'
                      f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="transparent" stroke-width="9"/></g>')
        visible = math.hypot(xb - xa, yb - ya)
        if visible > 7.0 * len(r.rel) + 12 and visible > plus_longue.get(r.rel, (0,))[0]:
            plus_longue[r.rel] = (visible, xa, ya, xb, yb, coul)   # écrit seulement s'il tient sur la flèche
    noms_rel = []
    for rel, (L, xa, ya, xb, yb, coul) in plus_longue.items():   # le nom de chaque relation, écrit une fois
        mx, my = (xa + xb) / 2, (ya + yb) / 2
        ang = math.degrees(math.atan2(yb - ya, xb - xa))
        if ang > 90 or ang < -90:
            ang += 180
        noms_rel.append(f'<text class="lr" transform="translate({mx:.1f},{my:.1f}) rotate({ang:.1f})" y="-5" text-anchor="middle" '
                        f'font-size="10" letter-spacing="1" fill="{coul}" paint-order="stroke" stroke="#fbfaf5" '
                        f'stroke-width="4">{rel}</text>')
    formes = []
    for n_ in nds.itertuples():
        if n_.id not in pos:
            continue
        x, y = pos[n_.id]
        e, s_ = int((d.b_id == n_.id).sum()), int((d.a_id == n_.id).sum())
        titre = f"{n_.type} · {t(n_.nom)} ({t(str(n_.id))})&#10;in-degree {e} · out-degree {s_}"
        voisins = sorted({nom(a, b, c) for a, b, c in zip(d[d.b_id == n_.id].a_type, d[d.b_id == n_.id].a_id, d[d.b_id == n_.id].a_nom)}
                         | {nom(a, b, c) for a, b, c in zip(d[d.a_id == n_.id].b_type, d[d.a_id == n_.id].b_id, d[d.a_id == n_.id].b_nom)})
        info = (f"{n_.type} · {n_.nom} — in-degree {e}, out-degree {s_}"
                + (f" — neighbours: {', '.join(voisins)}" if voisins else ""))
        sous = 'paint-order="stroke" stroke="#fbfaf5" stroke-width="3"'
        if n_.type == "Ship":
            g = (f'<g transform="translate({x:.1f},{y:.1f})"><path d="M30,0 L18,-12 L-24,-12 L-27,0 L-24,12 L18,12 Z" '
                 f'fill="{NUIT}"/><text x="-2" y="4" text-anchor="middle" font-size="10.5" letter-spacing="1.5" '
                 f'fill="#fff">SHIP</text></g>')
        elif n_.type == "Route":
            g = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="30" fill="#fff" stroke="{NUIT}" stroke-width="1.4"/>'
                 f'<circle cx="{x:.1f}" cy="{y:.1f}" r="26" fill="none" stroke="{NUIT}" stroke-width=".6"/>'
                 f'<text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" font-size="10.5" letter-spacing="1.5" fill="{NUIT}">ROUTE</text>')
        elif n_.type == "Leg":
            g = (f'<rect x="{x - 13:.1f}" y="{y - 13:.1f}" width="26" height="26" transform="rotate(45 {x:.1f} {y:.1f})" '
                 f'fill="{SARCELLE}" stroke="{NUIT}"/><text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" '
                 f'font-size="12" fill="#fff">{t(n_.nom)}</text>')
        elif n_.type == "Port":
            dans = n_.id in pos and math.hypot(x - W / 2, y - (H / 2 + 28)) < 200
            g = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{17 if dans else 12}" fill="#fff" stroke="{NOIR if dans else GRIS_FONCE}" '
                 f'stroke-width="{1.8 if dans else 1.2}"/><text x="{x:.1f}" y="{y + (32 if dans else 26):.1f}" '
                 f'text-anchor="middle" font-size="{12.5 if dans else 11}" fill="{NOIR if dans else GRIS_FONCE}" {sous}>{t(n_.nom)}</text>')
        elif n_.type == "WeatherZone":
            g = (f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="30" ry="15" fill="{MER}" stroke="{GRIS_FONCE}" stroke-dasharray="3 3"/>'
                 f'<text x="{x:.1f}" y="{y + 30:.1f}" text-anchor="middle" font-size="12" font-style="italic" '
                 f'fill="{GRIS_FONCE}" {sous}>{t(n_.nom)}</text>')
        else:
            g = (f'<path d="M{x:.1f},{y - 9:.1f} L{x + 7:.1f},{y + 6:.1f} L{x - 7:.1f},{y + 6:.1f} Z" fill="{MAGENTA}"/>'
                 f'<text x="{x:.1f}" y="{y + 19:.1f}" text-anchor="middle" font-size="10" fill="{MAGENTA}" {sous}>'
                 f'{"access" if str(n_.id).startswith("PORT_ACCESS_") else t(n_.nom)}</text>')
        formes.append(f'<g class="n" data-id="{t(str(n_.id))}" data-info="{t(info)}" style="cursor:pointer">'
                      f'<title>{titre}</title>{g}</g>')
    defs = "".join(f'<marker id="fl{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                   f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 Z" fill="{c}"/></marker>'
                   for k, c in (("P", NUIT), ("M", MAGENTA), ("G", GRIS_FONCE)))
    # le point qui parcourt le cycle (si les ports et les tronçons sont montrés)
    cycle = [pos[x] for x in _anneau(d) if x in pos] if {"Port", "Leg"} <= montrer else []
    point = (f'<circle class="pt" pointer-events="none" r="6" fill="{MAGENTA}" stroke="#fff" stroke-width="2" '
             f'cx="{cycle[0][0]:.1f}" cy="{cycle[0][1]:.1f}"/>' if cycle else "")
    svg = (f'<svg viewBox="0 0 {W:.0f} {H:.0f}" style="width:100%;max-height:{hauteur_px}px;display:block;'
           f'background:#fbfaf5;border:1.5px solid {NUIT};outline:.5px solid {NUIT};outline-offset:3px;'
           f'font-family:Georgia,serif"><defs>{defs}</defs><rect class="fond" width="{W:.0f}" height="{H:.0f}" '
           f'fill="transparent"/>{"".join(traits)}{"".join(noms_rel)}{"".join(formes)}{point}</svg>')
    # puces de comptage, comme le panneau de Neo4j Browser : étiquettes de nœuds, types de relations
    puce = ("display:inline-block;margin:0 6px 5px 0;padding:1px 9px;border:.5px solid {c};border-radius:9px;"
            "font:12.5px Georgia,serif;color:{c};background:#fff")
    r_types = d.rel.value_counts()                             # les étiquettes de nœuds : sur les boutons
    puces = "".join(f'<span style="{puce.format(c=GRIS_FONCE)};border-radius:2px">{k} ({v})</span>'
                    for k, v in r_types.items())
    i = animations._id()
    animations._html(f"""<div id="{i}"><div style="margin:2px 0 6px">{puces}</div><div class="c"></div>
<div class="info" style="font:italic 14px Georgia,serif;color:{NUIT};min-height:1.4em;margin:9px 2px 0">
Click a node to see its neighbours and its in- and out-degree.</div></div>
<script>{animations._injecte(i, {".c": svg})}
(function(){{
const r=document.getElementById("{i}");if(!r)return;const info=r.querySelector(".info"),defaut=info.textContent;
function reset(){{r.querySelectorAll(".e,.n,.lr").forEach(x=>x.style.opacity="");info.textContent=defaut;}}
r.querySelectorAll(".n").forEach(n=>n.addEventListener("click",ev=>{{ev.stopPropagation();const id=n.dataset.id,v=new Set([id]);
 r.querySelectorAll(".e").forEach(e=>{{const ok=e.dataset.a===id||e.dataset.b===id;e.style.opacity=ok?"1":"0.06";
  if(ok){{v.add(e.dataset.a);v.add(e.dataset.b);}}}});
 r.querySelectorAll(".n").forEach(m=>m.style.opacity=v.has(m.dataset.id)?"1":"0.18");
 r.querySelectorAll(".lr").forEach(x=>x.style.opacity="0.12");info.textContent=n.dataset.info;}}));
const f=r.querySelector(".fond");if(f)f.addEventListener("click",reset);
const P={[[round(x, 1), round(y, 1)] for x, y in cycle]};
const pt=r.querySelector(".pt");if(!pt||P.length<2)return;
if(window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches)return;
P.push(P[0]);const D=1400*(P.length-1),t0=performance.now();
(function pas(t){{if(!r.isConnected)return;const u=((t-t0)%D)/1400,k=Math.floor(u),g=u-k,a=P[k],b=P[k+1];
 const h=g<.25?0:(g-.25)/.75;                       // un temps d'arrêt à chaque nœud
 pt.setAttribute("cx",a[0]+h*(b[0]-a[0]));pt.setAttribute("cy",a[1]+h*(b[1]-a[1]));requestAnimationFrame(pas);}})(t0);
}})();</script>""")


def legende_graphe() -> str:
    return ("Diamond: Leg · circle: Port · double circle: Route · dark hull: Ship · dashed oval: WeatherZone · "
            "small triangle: Regulation. Arrows point from a node to the one it relates to. Hover an arrow for its "
            "relation; click a node to keep only its neighbours, click the background to see everything again.")


# ----------------------------------------------------------------------------- page 4 : la tempête coupe le graphe

def vue_coupure(C: dict, hauteur_px: int = 560) -> None:
    """La grille maritime (graphe de 0,5°) heure par heure : arêtes sûres reliées au navire (sarcelle),
    sûres mais hors de sa portée (gris), retirées par la tempête (rouge pâle), et la coupe qui sépare
    le navire du port visé (rouge plein). Quand le port entre dans la composante du navire, Dijkstra
    trouve la route (magenta) : c'est l'heure du départ. Curseur et lecture : une image par heure
    essayée par attente_retour (calculs.coupures)."""
    from app.commun import ROUGE, utc
    noeuds_ = C["noeuds"]
    mer = [v for k, v in noeuds_.items()]
    lons, lats = [v[1] for v in mer], [v[0] for v in mer]
    pr = carte.Projection((min(lons) - 0.4, max(lons) + 0.4, min(lats) - 0.4, max(lats) + 0.4), largeur=900.0)
    W, H = pr.largeur, pr.hauteur
    xy = {k: pr(v[1], v[0]) for k, v in noeuds_.items()}
    lignes = "".join(f'<line x1="{xy[a][0]:.1f}" y1="{xy[a][1]:.1f}" x2="{xy[b][0]:.1f}" y2="{xy[b][1]:.1f}"/>'
                     for a, b in C["aretes"])
    A, B = C["A"], C["B"]
    marque = lambda p, txt: (f'<circle cx="{xy[p][0]:.1f}" cy="{xy[p][1]:.1f}" r="6" fill="#fff" stroke="{NOIR}" '
                             f'stroke-width="2"/><text x="{xy[p][0] + 9:.1f}" y="{xy[p][1] - 8:.1f}" font-size="15" '
                             f'fill="{NOIR}" paint-order="stroke" stroke="#fff" stroke-width="3">{escape(txt)}</text>')
    svg = (f'<svg viewBox="0 0 {W:.0f} {H:.0f}" style="width:100%;max-width:{hauteur_px * W / H:.0f}px;display:block;'
           f'margin:4px auto;border:1.5px solid {NUIT};outline:.5px solid {NUIT};outline-offset:3px;font-family:Georgia,serif">'
           f'<defs><clipPath id="ccp"><rect width="{W:.0f}" height="{H:.0f}"/></clipPath></defs><g clip-path="url(#ccp)">'
           f'<rect width="{W:.0f}" height="{H:.0f}" fill="{MER}"/>'
           f'<path d="{carte.terre_svg(pr)}" fill="{SABLE}" stroke="{GRIS_FONCE}" stroke-width=".6" fill-rule="evenodd"/>'
           f'<g class="ar" stroke-linecap="round">{lignes}</g>'
           f'<polyline class="ch" fill="none" stroke="{MAGENTA}" stroke-width="4" stroke-linejoin="round" points=""/>'
           f'{marque(A, nom_port(A))}{marque(B, nom_port(B))}</g></svg>')
    images = [{"e": im["etats"], "r": bool(im["relie"]), "w": float(im["attente_h"]), "u": utc(im["depart_utc"]),
               "c": int(im["coupe"]), "x": int(im["retirees"]), "t": int(im["taille"]), "v": bool(im["verifiee"]),
               "b": None if math.isnan(im["bascule_m"]) else round(float(im["bascule_m"]), 2),
               "p": [[round(xy[n][0], 1), round(xy[n][1], 1)] for n in im["chemin"]]} for im in C["images"]]
    seul = len(images) == 1
    cmd = ("" if seul else
           f'<div style="display:flex;align-items:center;gap:14px;margin:8px auto 0;max-width:{hauteur_px * W / H:.0f}px">'
           f'<button class="jo" style="font:13px Georgia,serif;color:{NUIT};background:#fff;border:1px solid {NUIT};'
           f'padding:3px 14px;cursor:pointer;letter-spacing:.05em">Play</button>'
           f'<input class="cu" type="range" min="0" max="{len(images) - 1}" value="0" step="1" '
           f'style="flex:1;accent-color:{NUIT}"></div>')
    i = animations._id()
    hs = f"{C['hs_max']:.1f}"
    animations._html(f"""<div id="{i}"><div class="c"></div>
<div class="lu" style="font:italic 15px Georgia,serif;color:{NUIT};text-align:center;margin:10px 0 2px;min-height:1.4em"></div>
<div class="lu2" style="font:13px Georgia,serif;color:{GRIS_FONCE};text-align:center;min-height:1.3em"></div></div>
<script>{animations._injecte(i, {".c": svg + cmd})}
(function(){{
const r=document.getElementById("{i}");if(!r)return;const I={__import__("json").dumps(images)};
const L=Array.from(r.querySelectorAll(".ar line")),ch=r.querySelector(".ch"),lu=r.querySelector(".lu"),lu2=r.querySelector(".lu2");
const S=[["{SARCELLE}","1.1","0.75",""],["{GRIS_FONCE}","0.7","0.25",""],["{ROUGE}","0.8","0.35","2 3"],["{ROUGE}","2.2","0.95",""]];
const nA={json_q(nom_port(A))},nB={json_q(nom_port(B))},NA={C["n_aretes"]};
function voir(k){{const m=I[k];
 for(let j=0;j<L.length;j++){{let q=+m.e[j];if(m.r&&q===3)q=2;const s=S[q];L[j].setAttribute("stroke",s[0]);L[j].setAttribute("stroke-width",s[1]);
  L[j].setAttribute("opacity",s[2]);if(s[3])L[j].setAttribute("stroke-dasharray",s[3]);else L[j].removeAttribute("stroke-dasharray");}}
 ch.setAttribute("points",m.p.map(q=>q.join(",")).join(" "));if(m.v)ch.removeAttribute("stroke-dasharray");else ch.setAttribute("stroke-dasharray","7 6");
 const att=m.w>0?(" · waited "+m.w+" h"):"";
 lu.textContent=m.u+" UTC"+att+" · "+(m.v?(nB+" is in the ship's part of the graph: Dijkstra finds the way, the ship leaves."):
  m.r?("a path exists, but at the hours the ship would really pass, the waves are too high: the ship still waits."):
  (nB+" is cut off from "+nA+": no path exists, the ship waits."));
 const f=n=>n.toLocaleString("en-US");
 lu2.textContent=f(m.x)+" of "+f(NA)+" sea edges closed by the waves"+(m.r?"":" · the cut: "+f(m.c)+" closed edges between the two sides")+
  (m.b===null?"":" · minimax wave on the way: "+m.b.toFixed(2)+" m (limit {hs} m)");
 const cu=r.querySelector(".cu");if(cu)cu.value=k;}}
voir(0);const cu=r.querySelector(".cu"),jo=r.querySelector(".jo");if(!cu)return;
let k=0,h=null;function stop(){{if(h){{clearInterval(h);h=null;jo.textContent="Play";}}}}
function joue(){{if(k>=I.length-1)k=0;jo.textContent="Pause";h=setInterval(()=>{{if(!r.isConnected){{stop();return;}}
 k++;voir(k);if(k>=I.length-1)stop();}},Math.max(160,Math.min(700,9000/I.length)));}}
jo.addEventListener("click",()=>h?stop():joue());cu.addEventListener("input",()=>{{stop();k=+cu.value;voir(k);}});
// le film démarre quand la carte devient visible (« Details » ouvert), une seule fois
if(!(window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches)){{
 const z=r.querySelector("svg");let parti=false;
 if(window.IntersectionObserver&&z){{new IntersectionObserver((es,o)=>{{if(!parti&&es.some(e=>e.isIntersecting)){{parti=true;o.disconnect();setTimeout(joue,600);}}}}).observe(z);}}
 else setTimeout(joue,900);}}
}})();</script>""")


def json_q(s: str) -> str:
    """Chaîne JavaScript sûre (guillemets, chevrons échappés)."""
    import json
    return json.dumps(s).replace("<", "\\u003c").replace(">", "\\u003e")


def constats_coupure(C: dict) -> list[tuple[str, str, str]]:
    """« What the graph says » sous la carte : lu sur la première et la dernière image."""
    from app.commun import utc
    i0, i1 = C["images"][0], C["images"][-1]
    A, B, hs = nom_port(C["A"]), nom_port(C["B"]), C["hs_max"]
    puces = []
    if not i0["relie"]:
        puces.append((f"At the planned hour, {B} is not in the ship's connected component.",
                      f"The waves close {nb(i0['retirees'])} of the {nb(C['n_aretes'])} sea edges. From {A}, the ship "
                      f"can still reach {nb(i0['taille'])} points, but a cut of {nb(i0['coupe'])} closed edges "
                      f"separates them from {B}.", "no shortest path can exist: Dijkstra has nothing to search"))
    else:
        puces.append((f"{B} stays in the ship's connected component.",
                      f"The waves close {nb(i0['retirees'])} of the {nb(C['n_aretes'])} sea edges; a path from {A} "
                      f"remains.", "Dijkstra finds the safe route at the planned hour"))
    if not math.isnan(i0["bascule_m"]):
        puces.append(("One number decides: the minimax path.",
                      f"The lowest limit that links {A} to {B} is the highest wave on the « minimax » path: "
                      f"{nb(i0['bascule_m'], 2)} m at the planned hour, against our {nb(hs, 1)} m. We read it on the "
                      "minimum spanning tree of the sea, weighted by the wave on each edge.",
                      "connected exactly when this number falls below the limit"))
    faux = [im for im in C["images"] if im["relie"] and not im["verifiee"]]
    if faux:
        puces.append(("Connected is not enough.",
                      f"For {nb(len(faux))} hours (from {nb(faux[0]['attente_h'])} h of waiting) the graph links {A} to "
                      f"{B}, but the route Dijkstra finds meets waves above the limit at the hours the ship would "
                      "really pass. We check it, and keep waiting (dashed path).",
                      "a path on the graph is a candidate, not a decision"))
    if len(C["images"]) > 1 and i1["verifiee"]:
        puces.append((f"The graph reconnects after {nb(i1['attente_h'])} h.",
                      f"{utc(i1['depart_utc'])} UTC: the minimax wave falls to {nb(i1['bascule_m'], 2)} m, {B} joins the "
                      f"ship's component, and Dijkstra gives the way home ({nb(len(i1['chemin']) - 1)} edges).",
                      "the waiting time is read on the graph, hour by hour"))
    return puces
