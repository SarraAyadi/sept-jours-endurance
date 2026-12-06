"""Le graphe des décisions de Neo4j dans le tableau de bord (D-E6-26) : page « Red flag », « Details ».

Chaque fois qu'un modèle tourne (étapes E4 et E5), la requête Q5 écrit un nœud Scenario, une flèche
EVALUATES vers la route qu'il évalue et des flèches TRIGGERED_BY vers ce qui l'a déclenché : zone de
mer où la houle dépasse la limite (requête Q3), port fermé faute de route sûre (Q-D), ou La Goulette
quand le retour est impossible à l'heure publiée (piste de Peng et al., 2024 : situation -> réponse).

Lecture en direct par la requête nommée GRAPHE_DECISIONS (neo4j/03_queries.cypher), une ligne par
flèche. Sans Neo4j, la page lit l'export CSV de Neo4j Browser du 27/11/2026
(data/neo4j_browser/graphe_decisions_2026-11-27.csv, requête
MATCH p=(sc:Scenario)-[:TRIGGERED_BY|EVALUATES]->(n) RETURN p) et le dit.

Deux vues du MÊME graphe (comme au Garage, D-E6-25) :
* « By week » : une bande par semaine rejouée ; à gauche la route et La Goulette, au milieu les
  scénarios, à droite les zones (avec leur plus haute vague) et les ports fermés ;
* « Graph view » : nœuds et flèches en étoile, à la manière de Neo4j Browser.
Les observations (« What the decision graph says ») sont calculées sur le graphe, jamais recopiées.
Cours : partie 2 (graphe orienté, biparti, sources et puits, degré entrant et sortant).
"""
from __future__ import annotations

import csv
import math
import re
from html import escape

import pandas as pd
import streamlit as st

from app import animations, commun
from app.commun import (
    GRIS_FONCE,
    MAGENTA,
    MER,
    NOIR,
    NUIT,
    RACINE,
    decision_en,
    nb,
    nom_port,
    ports_en,
)
from app.graphe_kg import ZONES_EN

EXPORT = RACINE / "data" / "neo4j_browser" / "graphe_decisions_2026-11-27.csv"
DATE_EXPORT = "27 Nov 2026"
COLONNES = ["scenario", "kpis", "rel", "motif", "type", "cible", "nom"]
PORT_ATTACHE = "TNLGN"
# Semaines rejouées en E5 : (nom affiché, sous-titre). Une autre semaine garde son identifiant.
SEMAINES = {"harry": ("Storm Harry", "week of 16 Jan 2026"),
            "2005-01-13": ("Worst week in 30 years", "week of 13 Jan 2005"),
            "2003-01-30": ("Second worst week", "week of 30 Jan 2003, appendix")}
ORDRE_ZONES = ["WZ_SICILY", "WZ_TYRRHENIAN", "WZ_LIGURIAN", "WZ_LION", "WZ_BALEARIC"]   # ordre de la boucle
NOMBRE = re.compile(r"^-?\d+(\.\d+)?$")


# ----------------------------------------------------------------------------- lecture

def _proprietes(texte: str) -> dict:
    """« cle: valeur, cle: valeur » de l'export de Neo4j Browser -> dictionnaire (nombres convertis)."""
    props = {}
    for m in re.split(r", (?=[A-Za-z_0-9]+: )", texte or ""):
        if ": " in m:
            k, v = m.split(": ", 1)
            v = v.strip()
            props[k.strip()] = float(v) if NOMBRE.match(v) else v
        elif m.endswith(":"):
            props[m[:-1].strip()] = ""
    return props


@st.cache_data(show_spinner=False)
def depuis_export(chemin: str = str(EXPORT)) -> pd.DataFrame:
    """Le graphe des décisions relu dans l'export CSV de Neo4j Browser (une ligne par chemin)."""
    motif = re.compile(r"\(:Scenario \{(.*?)\}\)-\[:(\w+)(?: \{(.*?)\})?\]->\(:(\w+) \{(.*)\}\)\s*$")
    csv.field_size_limit(10**9)
    with open(chemin, encoding="utf-8") as f:
        lignes = [r[0] for r in list(csv.reader(f))[1:] if r]
    out = []
    for p in lignes:
        sc, rel, pr, lab, cible = motif.match(p).groups()
        k, n = _proprietes(sc), _proprietes(cible)
        out.append((k["id"], k, rel, _proprietes(pr or "").get("motif", ""), lab, n["id"], n.get("name", "")))
    return pd.DataFrame(out, columns=COLONNES)


def lire() -> tuple[pd.DataFrame, bool]:
    """(une ligne par flèche, lu en direct dans Neo4j ?)."""
    d = commun.requete("graphe_decisions")
    if d is not None and len(d):
        d = d[COLONNES].copy()
        d["motif"] = d.motif.fillna("").astype(str)
        d["kpis"] = [dict(k) for k in d.kpis]
        return d, True
    return depuis_export(), False


# ----------------------------------------------------------------------------- noms et ordre

def _f(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def _pt(s: str) -> str:
    """« 7,64 » (écrit par les modèles) -> « 7.64 »."""
    return s.replace(",", ".")


def semaine(rejeu: str) -> tuple[str, str]:
    return SEMAINES.get(rejeu, (f"Week {rejeu}", "replayed week"))


def kpis(d: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par scénario : ses indicateurs (écrits par Q5), dans l'ordre d'affichage."""
    k = d.drop_duplicates("scenario")
    t = pd.DataFrame(list(k.kpis), index=k.scenario.values)
    t["id"] = t.index
    for c in ("etape", "rejeu", "question", "variante", "F", "retour_heure_publiee", "retour_depuis",
              "qb_decision", "accords_decisions_reelles"):
        if c not in t:
            t[c] = ""
        t[c] = t[c].fillna("").astype(str)
    semaines = list(SEMAINES) + sorted(set(t.rejeu) - set(SEMAINES) - {""})
    t["_ordre"] = [(0, 0, i) if not r else (1, semaines.index(r), -_f(h)) for i, r, h in
                   zip(t.id, t.rejeu, t.get("hs_max_m", pd.Series(math.nan, index=t.index)))]
    return t.sort_values("_ordre").drop(columns="_ordre")


def titre(d: pd.DataFrame, sid: str) -> str:
    """Nom court d'un scénario, en anglais."""
    r = kpis(d).loc[sid]
    if not r.rejeu:
        v = str(r.variante)
        return ("Timetable audit A: 110 h at sea fixed" if "fix" in v else
                "Timetable audit B: shorter port stays" if "raccourci" in v else f"Scenario {sid}")
    return f"{semaine(r.rejeu)[0]}, wave limit {nb(_f(r.hs_max_m), 1)} m"


def nom_cible(type_: str, cible: str, nom_graphe: str = "") -> str:
    if type_ == "Port":
        return nom_port(cible)
    if type_ == "WeatherZone":
        return ZONES_EN.get(cible.split("@")[0], nom_graphe or cible)
    if type_ == "Route":
        return "The La Goulette loop"
    return str(nom_graphe or cible)


def raison(motif: str) -> tuple[str, str]:
    """Motif d'une flèche TRIGGERED_BY (écrit en français par src/models/reagir.py) -> (raison, tronçons)."""
    m = ports_en(motif or "")
    r = re.match(r"Q3 : Hs de la zone ([\d,]+) m ≥ Hs_max ([\d,]+) m \(tronçons? (.+)\)", m)
    if r:
        return (f"Q3: highest wave in the area {_pt(r.group(1))} m ≥ limit {_pt(r.group(2))} m",
                r.group(3))
    r = re.match(r"Q-D : aucune route sûre au créneau \(Hs_max ([\d,]+) m\)", m)
    if r:
        return ((f"Q-D: no safe route at its time slot (limit {_pt(r.group(1))} m): port closed for the "
                "stop choice (Q-B)"), "")
    r = re.match(r"Q-D : retour impossible à l'heure publiée ; attente de ([\d,]+) h à (.+)$", m)
    if r:
        return (f"Q-D: no safe way home at the published hour: wait {_pt(r.group(1))} h in {r.group(2)}",
                "way home")
    if "aucune fenêtre sûre" in m:
        return "Q-D: no safe way home, and no safe window within the horizon", "way home"
    return m, ""


def hs_zone(motif: str) -> float:
    r = re.search(r"Hs de la zone ([\d,]+) m", motif or "")
    return float(_pt(r.group(1))) if r else math.nan


# ----------------------------------------------------------------------------- observations

def constats(d: pd.DataFrame) -> list[tuple[str, str, str]]:
    """« What the decision graph says » : (idée, preuve chiffrée, ce qu'on en fait), calculés sur le graphe."""
    K = kpis(d)
    tb = d[d.rel == "TRIGGERED_BY"]
    puces = []
    # 1. graphe orienté biparti : les scénarios sont des sources, les cibles des puits
    cibles = set(d.cible)
    sources = set(d.scenario) - cibles
    puits = cibles - set(d.scenario)
    n_n, n_r = len(set(d.scenario)) + len(cibles), len(d)
    puces.append((f"A directed bipartite graph: {len(sources)} scenarios on one side, {len(puits)} causes on the other.",
                  (f"{n_n} nodes and {n_r} arrows ({int((d.rel == 'EVALUATES').sum())} EVALUATES, "
                  f"{len(tb)} TRIGGERED_BY). Every arrow leaves a scenario: scenarios are sources (in-degree 0), the "
                  "route, ports and sea areas are sinks (out-degree 0)."),
                  "read it from left to right: a decision, then what caused it"))
    # 2. La Goulette : degré entrant = nombre de semaines où le retour à l'heure est impossible
    e5 = K[K.rejeu != ""]
    vers_maison = set(tb[tb.cible == PORT_ATTACHE].scenario)
    if len(e5):
        exceptions = [titre(d, s) for s in e5.id if s not in vers_maison]
        puces.append(((f"La Goulette has an in-degree of {len(vers_maison)}: in {len(vers_maison)} of the {len(e5)} "
                      "replayed situations the ship cannot sail home on time."),
                      ("The only exception: " + "; ".join(exceptions) + "." if exceptions else "No exception.")
                      + " The wait is written on the arrow (reason in the table below).",
                      "the way home, not the outward legs, is the weak point of a winter week"))
    # 3. plus la limite baisse, plus il y a de flèches et plus l'attente est longue
    morceaux = []
    for r_, g in e5.groupby("rejeu", sort=False):
        g = g.sort_values("hs_max_m", ascending=False)
        n_t = [int((tb.scenario == s).sum()) for s in g.id]
        att = [("0 h" if str(x) == "possible" else f"{nb(_f(h))} h") for x, h in
               zip(g.retour_heure_publiee, g.get("attente_h", pd.Series(math.nan, index=g.index)))]
        lim = " → ".join(f"{nb(_f(h), 1)}" for h in g.hs_max_m)
        morceaux.append(f"{semaine(r_)[0]} (limit {lim} m): {' → '.join(map(str, n_t))} triggers, wait "
                        f"{' → '.join(att)}")
    if morceaux:
        puces.append(("The lower the wave limit, the more arrows, and the longer the wait.",
                      "; ".join(morceaux) + ".",
                      "the wave limit (H) is the captain's main lever: test it, do not guess it"))
    # 4. ports fermés (Q-D) : d'où viennent-ils ?
    fermes = tb[(tb.type == "Port") & (tb.cible != PORT_ATTACHE)]
    if len(fermes):
        par = fermes.groupby("scenario").cible.apply(lambda s: sorted(nom_port(x) for x in s))
        qui = sorted(set(par.index), key=list(K.id).index)
        ports_txt = ", ".join(par.iloc[0])
        depuis = {nom_port(str(K.loc[s, "retour_depuis"])) for s in qui if K.loc[s, "retour_depuis"]}
        par_semaine = {}
        for s in qui:
            par_semaine.setdefault(K.loc[s, "rejeu"], []).append(nb(_f(K.loc[s, "hs_max_m"]), 1))
        origine = " and ".join(f"{semaine(r_)[0]} at limits {' and '.join(h)} m" if len(h) > 1 else
                               f"{semaine(r_)[0]} at limit {h[0]} m" for r_, h in par_semaine.items())
        puces.append((f"Closed ports come only from {origine}.",
                      f"{len(par.iloc[0])} ports have no safe route at their time slot: {ports_txt}. "
                      + (f"{decision_en(str(K.loc[qui[0], 'qb_decision']))}; the way home leaves from "
                         f"{', '.join(sorted(depuis))}." if depuis else ""),
                      "the integer program (Q-B) only sees the ports this arrow closes"))
    # 5. une zone en alerte ne coupe pas forcément la route
    alerte_sans_coupure = [s for s in e5.id if s not in vers_maison and
                           ((tb.scenario == s) & (tb.type == "WeatherZone")).any()]
    for s in alerte_sans_coupure[:1]:
        z = tb[(tb.scenario == s) & (tb.type == "WeatherZone")]
        puces.append(("An area on alert does not cut the route.",
                      (f"{titre(d, s)}: {len(z)} sea areas reach the limit (highest wave over the whole area and the "
                      f"week, up to {nb(max(hs_zone(m) for m in z.motif), 2)} m), yet Dijkstra finds a safe route at "
                      "the hours the ship really passes, and the ship sails home on time."),
                      "the area arrow (Q3) is a warning; the decision comes from the route (Q-D)"))
    # 6. les audits de E4 : une seule flèche
    e4 = K[K.rejeu == ""]
    if len(e4):
        sorties = {s: int((d.scenario == s).sum()) for s in e4.id}
        puces.append(((f"The {len(e4)} timetable audits have out-degree {max(sorties.values())}: one EVALUATES arrow, "
                      "no TRIGGERED_BY."),
                      " ".join(f"{titre(d, s)}: {nb(_f(K.loc[s, 'carburant_mer_t']), 2)} t of fuel at sea, "
                               f"{nb(_f(K.loc[s, 'gain_pct']), 2)}% saved." for s in e4.id),
                      "setting a timetable is a choice, not a reaction: nothing triggers it"))
    return puces


# ----------------------------------------------------------------------------- tableaux

def tableau(d: pd.DataFrame) -> pd.DataFrame:
    """Chaque scénario, en détail : une ligne par nœud Scenario."""
    K = kpis(d)
    lignes = []
    for s in K.id:
        r, f = K.loc[s], d[d.scenario == s]
        tb = f[f.rel == "TRIGGERED_BY"]
        nz, npf = int((tb.type == "WeatherZone").sum()), int(((tb.type == "Port") & (tb.cible != PORT_ATTACHE)).sum())
        if not r.rejeu:
            home, resultat = "–", (f"{nb(_f(r.carburant_mer_t), 2)} t at sea · saves {nb(_f(r.gain_pct), 2)}% "
                                   f"(${nb(_f(r.gain_usd))})")
            declencheurs = "none (a choice)"
        else:
            home = ("on time" if r.retour_heure_publiee == "possible" else
                    f"wait {nb(_f(r.attente_h))} h in {nom_port(r.retour_depuis)}")
            resultat = decision_en(r.qb_decision) + (f" · {r.accords_decisions_reelles} real decisions matched"
                                                    if r.accords_decisions_reelles else "")
            declencheurs = (f"{nz} sea areas" + (f" · {npf} closed ports" if npf else "")
                            + (" · La Goulette" if (tb.cible == PORT_ATTACHE).any() else ""))
        lignes.append({"scenario (Neo4j id)": s, "question": r.question,
                       "week": semaine(r.rejeu)[0] if r.rejeu else "summer timetable",
                       "wave limit": f"{nb(_f(r.hs_max_m), 1)} m" if r.rejeu else "–",
                       "out-degree": len(f), "triggered by": declencheurs, "way home": home, "result": resultat})
    return pd.DataFrame(lignes)


def detail(d: pd.DataFrame, sid: str) -> pd.DataFrame:
    """Les flèches d'un scénario : relation, cible, raison (traduite), tronçons concernés."""
    f = d[d.scenario == sid].copy()
    f["_o"] = [(0 if t == "Port" else 1 if t == "WeatherZone" else 2) for t in f.type]
    f["_h"] = [-hs_zone(m) if t == "WeatherZone" else 0 for t, m in zip(f.type, f.motif)]
    f = f.sort_values(["_o", "_h"])
    rs = [raison(m) if r == "TRIGGERED_BY" else ("the scenario evaluates the published loop", "T1 to T6")
          for r, m in zip(f.rel, f.motif)]
    return pd.DataFrame({"arrow": f.rel, "to": [nom_cible(t, c, n) for t, c, n in zip(f.type, f.cible, f.nom)],
                         "label": f.type, "reason": [x[0] for x in rs], "legs": [x[1] for x in rs]})


# ----------------------------------------------------------------------------- dessin

def _positions_semaines(d: pd.DataFrame, K: pd.DataFrame, W: float) -> tuple[dict, float, list]:
    """« By week » : route et La Goulette à gauche, scénarios au milieu, causes à droite, une bande par semaine."""
    pos, bandes = {}, []
    XR, XS, XZ = 92.0, 372.0, 700.0
    y = 76.0
    groupes = [("", K[K.rejeu == ""].id.tolist())] + [(r_, g.id.tolist()) for r_, g in
                                                      K[K.rejeu != ""].groupby("rejeu", sort=False)]
    for r_, ids in groupes:
        if not ids:
            continue
        haut = y
        bandes.append((r_, y))
        y += 52
        cibles = d[(d.scenario.isin(ids)) & (d.rel == "TRIGGERED_BY")]
        zones = sorted(set(cibles[cibles.type == "WeatherZone"].cible),
                       key=lambda z: (ORDRE_ZONES.index(z.split("@")[0]) if z.split("@")[0] in ORDRE_ZONES else 9, z))
        ports = sorted(set(cibles[(cibles.type == "Port") & (cibles.cible != PORT_ATTACHE)].cible), key=nom_port)
        items = zones + ports
        for j, i in enumerate(items):
            pos[i] = (XZ if i in zones else XZ - 62, y + 30 * j)
        centre = y + 30 * (len(items) - 1) / 2 if items else y + 18 + 24 * (len(ids) - 1)
        pas = 54.0 if items else 48.0
        for j, s in enumerate(ids):
            pos[s] = (XS, centre + pas * (j - (len(ids) - 1) / 2))
        bas = max([pos[i][1] for i in items + ids] + [y])
        y = bas + 52
        bandes[-1] = (r_, haut, bas)
    H = y - 10
    for r_ in d[d.type == "Route"].cible.unique():
        pos[r_] = (XR, 0.33 * H)
    pos[PORT_ATTACHE] = (XR, 0.72 * H)
    return pos, H, bandes


def _positions_etoile(d: pd.DataFrame, K: pd.DataFrame, W: float, H: float) -> dict:
    """« Graph view » : en étoile, comme Neo4j Browser ; un secteur par semaine rejouée."""
    cx, cy, R1, R2 = W * 0.47, 380.0, 165.0, 300.0
    pos = {}
    for r_ in d[d.type == "Route"].cible.unique():
        pos[r_] = (cx + 58, cy - 34)
    pos[PORT_ATTACHE] = (cx - 58, cy + 34)
    angles = [-62.0, 180.0, 58.0, 122.0, -150.0]

    def polaire(a, r):
        return (cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))

    for k, (r_, g) in enumerate(K[K.rejeu != ""].groupby("rejeu", sort=False)):
        a0 = angles[k % len(angles)]
        ids = g.id.tolist()
        for j, s in enumerate(ids):
            pos[s] = polaire(a0 + 20 * (j - (len(ids) - 1) / 2), R1)
        c = d[(d.scenario.isin(ids)) & (d.rel == "TRIGGERED_BY")]
        ports = sorted(set(c[(c.type == "Port") & (c.cible != PORT_ATTACHE)].cible), key=nom_port, reverse=True)
        zones = sorted(set(c[c.type == "WeatherZone"].cible),
                       key=lambda z: (ORDRE_ZONES.index(z.split("@")[0]) if z.split("@")[0] in ORDRE_ZONES else 9, z))
        items = ports + zones
        pas = 12.5 if len(items) > 6 else 14.0
        for j, i in enumerate(items):
            pos[i] = polaire(a0 + pas * (j - (len(items) - 1) / 2), R2)
    for j, s in enumerate(K[K.rejeu == ""].id):
        pos[s] = polaire(6 + 16 * j, R1 + 10 * j)
    return pos


def cle(disposition: str = "By week") -> list[tuple[str, str, str]]:
    """Clé de lecture de la vue (commun.cle_de_lecture) : une ligne par élément dessiné."""
    sc = ([("cadre", NUIT, "Box: a Scenario node (a decision), its limit and result")] if disposition == "By week"
          else [("rond", NUIT, "Small circle: a Scenario node"),
                ("texte:4.0", NUIT, "Inside: the wave limit tested (m); A, B: audits")])
    return sc + [
        ("carre-plein", NUIT, "Dark blue: the situation chosen above"),
        ("double", NUIT, "The Route (the published loop)"),
        ("rond", NOIR, "Thick circle: La Goulette, the home port"),
        ("rond", GRIS_FONCE, "Thin circle: a closed port"),
        ("ellipse", GRIS_FONCE, "A sea area that week, with its highest wave"),
        ("points", GRIS_FONCE, "EVALUATES: the scenario tests the route"),
        ("tirets", NUIT, "TRIGGERED_BY an area (Q3: waves ≥ limit)"),
        ("trait", MAGENTA, "TRIGGERED_BY a port (Q-D: no safe route)"),
    ]


def vue(d: pd.DataFrame, choisi: str | None = None, disposition: str = "By week", hauteur_px: int = 900) -> None:
    """Le graphe des décisions en nœuds et flèches orientées (SVG inséré par script, comme vue_graphe)."""
    K = kpis(d)
    W = 1000.0
    if disposition == "By week":
        pos, H, bandes = _positions_semaines(d, K, W)
    else:
        H, bandes = 790.0, []
        pos = _positions_etoile(d, K, W, H)
    t = escape
    entrant = d.groupby("cible").size().to_dict()
    sortant = d.groupby("scenario").size().to_dict()
    boite = disposition == "By week"
    BW, BH = 236.0, 40.0

    def bord(i, vers, est_sc):
        x, y = pos[i]
        vx, vy = vers[0] - x, vers[1] - y
        L = math.hypot(vx, vy) or 1.0
        if est_sc and boite:
            return x + math.copysign(BW / 2, vx), y
        if est_sc:
            r = 19.0
        else:
            ty = d.loc[d.cible == i, "type"].iloc[0]
            if ty == "WeatherZone":
                rx, ry = (62.0, 13.0) if boite else (26.0, 14.0)
                k = 1 / math.sqrt((vx / L / rx) ** 2 + (vy / L / ry) ** 2)
                return x + vx / L * k, y + vy / L * k
            r = 30.0 if ty == "Route" else (17.0 if i == PORT_ATTACHE else 11.0)
        return x + vx / L * r, y + vy / L * r

    traits = []
    for r in d.itertuples():
        if r.scenario not in pos or r.cible not in pos:
            continue
        xa, ya = bord(r.scenario, pos[r.cible], True)
        xb, yb = bord(r.cible, pos[r.scenario], False)
        if r.rel == "EVALUATES":
            k, coul, w, tiret = "G", GRIS_FONCE, 0.9, ' stroke-dasharray="1.5 3.5"'
        elif r.type == "Port":
            k, coul, w, tiret = "M", MAGENTA, 1.7, ""
        else:
            k, coul, w, tiret = "N", NUIT, 0.9, ' stroke-dasharray="5 4"'
        fort = choisi is None or r.scenario == choisi
        why = raison(r.motif)[0] if r.rel == "TRIGGERED_BY" else "evaluates the published loop"
        traits.append(f'<g class="e" data-a="{t(r.scenario)}" data-b="{t(r.cible)}"><title>{t(titre(d, r.scenario))} '
                      f'-[{r.rel}]-> {t(nom_cible(r.type, r.cible, r.nom))}: {t(why)}</title>'
                      f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="{coul}" '
                      f'stroke-width="{w + (0.6 if fort and choisi else 0):.1f}"{tiret} opacity="{1 if fort else 0.45}" '
                      f'marker-end="url(#d{k})"/>'
                      f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="transparent" '
                      f'stroke-width="8"/></g>')
    sous = 'paint-order="stroke" stroke="#fbfaf5" stroke-width="3"'
    formes = []
    # scénarios
    for s in K.id:
        if s not in pos:
            continue
        x, y = pos[s]
        r = K.loc[s]
        plein = s == choisi
        fond, encre = (NUIT, "#fff") if plein else ("#fff", NOIR)
        if r.rejeu:
            l1 = f"limit {nb(_f(r.hs_max_m), 1)} m"
            l2 = ("sails home on time" if r.retour_heure_publiee == "possible" else
                  f"waits {nb(_f(r.attente_h))} h in {nom_port(r.retour_depuis)}")
            if r.F and r.F != "aucun":
                l2 = f"Barcelona skipped · {l2}" if "ESBCN" in r.F.split() else f"ports closed · {l2}"
            court = f"{nb(_f(r.hs_max_m), 1)}"
        else:
            l1 = "Audit A: 110 h at sea" if "fix" in r.variante else "Audit B: shorter stays"
            l2 = f"{nb(_f(r.carburant_mer_t), 2)} t · saves {nb(_f(r.gain_pct), 2)}%"
            court = "A" if "fix" in r.variante else "B"
        info = (f"Scenario · {titre(d, s)} — in-degree 0, out-degree {sortant.get(s, 0)} "
                f"({int(((d.scenario == s) & (d.rel == 'TRIGGERED_BY')).sum())} TRIGGERED_BY, 1 EVALUATES)")
        if boite:
            g = (f'<rect x="{x - BW / 2:.1f}" y="{y - BH / 2:.1f}" width="{BW:.0f}" height="{BH:.0f}" rx="3" '
                 f'fill="{fond}" stroke="{NUIT}" stroke-width="{1.8 if plein else 1.1}"/>'
                 f'<text x="{x:.1f}" y="{y - 3:.1f}" text-anchor="middle" font-size="12.5" font-weight="bold" '
                 f'fill="{encre}">{t(l1)}</text><text x="{x:.1f}" y="{y + 12:.1f}" text-anchor="middle" '
                 f'font-size="11" fill="{encre}">{t(l2)}</text>')
        else:
            g = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="19" fill="{fond}" stroke="{NUIT}" '
                 f'stroke-width="{1.8 if plein else 1.1}"/><text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" '
                 f'font-size="11" fill="{encre}">{t(court)}</text>')
        formes.append(f'<g class="n" data-id="{t(s)}" data-info="{t(info)}" style="cursor:pointer">'
                      f'<title>{t(titre(d, s))}&#10;{t(l2)}</title>{g}</g>')
    # cibles : route, ports, zones
    for c, g_ in d.groupby("cible", sort=False):
        if c not in pos:
            continue
        x, y = pos[c]
        ty, nom_g = g_.type.iloc[0], g_.nom.iloc[0]
        n_ = nom_cible(ty, c, nom_g)
        de = sorted({titre(d, s) for s in g_.scenario})
        info = f"{ty} · {n_} — in-degree {entrant.get(c, 0)}, out-degree 0" + (
            f" — from: {'; '.join(de)}" if len(de) <= 4 else f" — from {len(de)} scenarios")
        if ty == "Route":
            g = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="30" fill="#fff" stroke="{NUIT}" stroke-width="1.4"/>'
                 f'<circle cx="{x:.1f}" cy="{y:.1f}" r="26" fill="none" stroke="{NUIT}" stroke-width=".6"/>'
                 f'<text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" font-size="10.5" letter-spacing="1.5" '
                 f'fill="{NUIT}">ROUTE</text><text x="{x:.1f}" y="{y - 40:.1f}" text-anchor="middle" font-size="12.5" '
                 f'fill="{NOIR}" {sous}>The loop · in-degree {entrant.get(c, 0)}</text>')
        elif ty == "Port" and c == PORT_ATTACHE:
            g = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="17" fill="#fff" stroke="{NOIR}" stroke-width="3"/>'
                 f'<text x="{x:.1f}" y="{y + 34:.1f}" text-anchor="middle" font-size="13" font-weight="bold" '
                 f'fill="{NOIR}" {sous}>{t(n_)}</text><text x="{x:.1f}" y="{y + 50:.1f}" text-anchor="middle" '
                 f'font-size="11.5" font-style="italic" fill="{GRIS_FONCE}" {sous}>home port · in-degree '
                 f'{entrant.get(c, 0)}</text>')
        elif ty == "Port":
            dx, ancre = (18, "start") if boite else (0, "middle")
            dy = 4 if boite else -17
            g = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11" fill="#fff" stroke="{NOIR}" stroke-width="1.6"/>'
                 f'<text x="{x + dx:.1f}" y="{y + dy:.1f}" text-anchor="{ancre}" font-size="12" fill="{NOIR}" {sous}>'
                 f'{t(n_)}{" (closed)" if boite else ""}</text>')
        else:
            hs = max(hs_zone(m) for m in g_.motif)
            if boite:
                g = (f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="62" ry="13" fill="{MER}" stroke="{GRIS_FONCE}" '
                     f'stroke-dasharray="3 3"/><text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" font-size="11.5" '
                     f'font-style="italic" fill="{GRIS_FONCE}">{t(n_)}</text><text x="{x + 72:.1f}" y="{y + 4:.1f}" '
                     f'font-size="12" font-weight="bold" fill="{NUIT}">{nb(hs, 2)} m</text>')
            else:
                g = (f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="26" ry="14" fill="{MER}" stroke="{GRIS_FONCE}" '
                     f'stroke-dasharray="3 3"/><text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" font-size="10" '
                     f'fill="{NUIT}">{nb(hs, 1)} m</text><text x="{x:.1f}" y="{y + 27:.1f}" text-anchor="middle" '
                     f'font-size="10.5" font-style="italic" fill="{GRIS_FONCE}" {sous}>{t(n_)}</text>')
            info += f" — highest wave in the area that week: {nb(hs, 2)} m"
        formes.append(f'<g class="n" data-id="{t(c)}" data-info="{t(info)}" style="cursor:pointer">'
                      f'<title>{t(info)}</title>{g}</g>')
    # titres des bandes (By week) ou des secteurs (Graph view)
    deco = []
    if boite:
        for k, (r_, y0, y1) in enumerate(bandes):
            nom_b, sous_b = semaine(r_) if r_ else ("Timetable audits (Q-C)", "summer timetable, nothing triggers them")
            if k:
                deco.append(f'<line x1="250" y1="{y0 - 14:.1f}" x2="{W - 30:.0f}" y2="{y0 - 14:.1f}" stroke="{GRIS_FONCE}" '
                            'stroke-width=".5"/>')
            deco.append(f'<text x="254" y="{y0 + 6:.1f}" font-size="12.5" letter-spacing="1.2" fill="{NUIT}">'
                        f'{t(nom_b.upper())}</text><text x="254" y="{y0 + 22:.1f}" font-size="11.5" font-style="italic" '
                        f'fill="{GRIS_FONCE}">{t(sous_b)}</text>')
        if len(bandes) > 1:
            deco.append(f'<text x="{700 + 72:.0f}" y="{bandes[1][1] + 6:.1f}" font-size="11" font-style="italic" '
                        f'fill="{GRIS_FONCE}">highest wave</text>')
        # titres de colonnes : on lit le graphe du milieu vers les côtés
        for x, l1, l2 in [(92, "WHAT IT EVALUATES", "← EVALUATES"), (372, "THE DECISIONS", "Scenario nodes (Q5)"),
                          (720, "WHAT TRIGGERED THEM", "TRIGGERED_BY →")]:
            deco.append(f'<text x="{x}" y="22" text-anchor="middle" font-size="12" font-weight="bold" letter-spacing="1.4" '
                        f'fill="{NUIT}">{l1}</text><text x="{x}" y="38" text-anchor="middle" font-size="11.5" '
                        f'font-style="italic" fill="{GRIS_FONCE}">{t(l2)}</text>')
        deco.append(f'<line x1="20" y1="50" x2="{W - 20:.0f}" y2="50" stroke="{NUIT}" stroke-width=".6"/>')
    else:
        angles = [-62.0, 180.0, 58.0, 122.0, -150.0]
        cx, cy = W * 0.47, 380.0
        for k, (r_, g_s) in enumerate(K[K.rejeu != ""].groupby("rejeu", sort=False)):
            a = math.radians(angles[k % len(angles)])
            c_s = d[d.scenario.isin(g_s.id) & (d.rel == "TRIGGERED_BY") & (d.cible != PORT_ATTACHE)].cible.unique()
            xs, ys = [pos[c][0] for c in c_s if c in pos], [pos[c][1] for c in c_s if c in pos]
            if math.sin(a) < -0.5 or not xs:          # secteur du haut : à côté, vers l'extérieur
                x, y = cx + 372 * math.cos(a), cy + 345 * math.sin(a)
            elif math.sin(a) > 0.5:                   # secteur du bas : sous ses nœuds
                x, y = sum(xs) / len(xs), max(ys) + 44
            else:                                     # secteur de côté : au-dessus de ses nœuds
                x, y = sum(xs) / len(xs), min(ys) - 30
            x = min(max(x, 90), W - 90)
            y = min(max(y, 16), H - 8)
            deco.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="middle" font-size="12.5" font-style="italic" '
                        f'fill="{GRIS_FONCE}" {sous}>{t(semaine(r_)[0])}</text>')
        e4 = [pos[s] for s in K[K.rejeu == ""].id if s in pos]
        if e4:
            deco.append(f'<text x="{e4[-1][0] + 28:.1f}" y="{e4[-1][1] + 4:.1f}" font-size="11.5" font-style="italic" '
                        f'fill="{GRIS_FONCE}" {sous}>timetable audits</text>')
    defs = "".join(f'<marker id="d{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                   f'orient="auto"><path d="M0,0 L10,5 L0,10 Z" fill="{c}"/></marker>'
                   for k, c in (("G", GRIS_FONCE), ("M", MAGENTA), ("N", NUIT)))
    svg = (f'<svg viewBox="0 0 {W:.0f} {H:.0f}" style="width:100%;max-height:{hauteur_px}px;display:block;'
           f'background:#fbfaf5;border:1.5px solid {NUIT};outline:.5px solid {NUIT};outline-offset:3px;'
           f'font-family:Georgia,serif"><defs>{defs}</defs><rect class="fond" width="{W:.0f}" height="{H:.0f}" '
           f'fill="transparent"/>{"".join(deco)}{"".join(traits)}{"".join(formes)}</svg>')
    # puces de comptage, comme le panneau de Neo4j Browser
    puce = ("display:inline-block;margin:0 6px 5px 0;padding:1px 9px;border:.5px solid {c};border-radius:{r}px;"
            "font:12.5px Georgia,serif;color:{c};background:#fff")
    n_types = {"Scenario": len(K)}
    for ty, n in d.drop_duplicates("cible").type.value_counts().items():
        n_types[ty] = int(n)
    puces = ("".join(f'<span style="{puce.format(c=NUIT, r=9)}">{k} ({v})</span>' for k, v in sorted(n_types.items()))
             + "".join(f'<span style="{puce.format(c=GRIS_FONCE, r=2)}">{k} ({v})</span>'
                       for k, v in sorted(d.rel.value_counts().items())))
    i = animations._id()
    animations._html(f"""<div id="{i}"><div style="margin:2px 0 6px">{puces}</div><div class="c"></div>
<div class="info" style="font:italic 14px Georgia,serif;color:{NUIT};min-height:1.4em;margin:9px 2px 0">
Click a node to see its neighbours and its in- and out-degree.</div></div>
<script>{animations._injecte(i, {".c": svg})}
(function(){{
const r=document.getElementById("{i}");if(!r)return;const info=r.querySelector(".info"),defaut=info.textContent;
function reset(){{r.querySelectorAll(".e,.n").forEach(x=>x.style.opacity="");info.textContent=defaut;}}
r.querySelectorAll(".n").forEach(n=>n.addEventListener("click",ev=>{{ev.stopPropagation();const id=n.dataset.id,v=new Set([id]);
 r.querySelectorAll(".e").forEach(e=>{{const ok=e.dataset.a===id||e.dataset.b===id;e.style.opacity=ok?"1":"0.06";
  if(ok){{v.add(e.dataset.a);v.add(e.dataset.b);}}}});
 r.querySelectorAll(".n").forEach(m=>m.style.opacity=v.has(m.dataset.id)?"1":"0.18");info.textContent=n.dataset.info;}}));
const f=r.querySelector(".fond");if(f)f.addEventListener("click",reset);
}})();</script>""")


# ----------------------------------------------------------------------------- le code montré à l'écran

def code_cypher(nom: str) -> str:
    from src.kg import requetes as rq
    return rq.Q()[nom].strip()


def code_declencheurs() -> str:
    """La fonction Python qui choisit les TRIGGERED_BY d'un scénario (src/models/reagir.py)."""
    import inspect

    from src.models import reagir
    return inspect.getsource(reagir.declencheurs)


REQUETE_BROWSER = """MATCH p=(sc:Scenario)-[:TRIGGERED_BY|EVALUATES]->(n)
RETURN p"""
