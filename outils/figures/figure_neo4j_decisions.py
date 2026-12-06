"""Figure 2 : le graphe des décisions de Neo4j, annoté, à partir de l'export de Neo4j Browser.

Usage (racine du dépôt) :
    python outils/figures/figure_neo4j_decisions.py data/neo4j_browser/graphe_decisions_2026-11-27.csv neo4j_decisions_explique.png
Écrit aussi sortie.svg. Le PNG est produit par Chromium (playwright) ;
sinon, ouvrir le SVG dans un navigateur.
Compatible Python 3.11 : aucune barre oblique inverse dans une expression de f-string.
"""
import math
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lecture_decisions import lire, nombre  # noqa: E402

SRC, OUT = sys.argv[1], sys.argv[2]
scenarios, noeuds, arcs = lire(SRC)

# ---------------------------------------------------------------- données utiles
REJEUX = [("harry", "Tempête Harry", "semaine du 16 janvier 2026"),
          ("2005-01-13", "Pire semaine des 30 ans", "semaine du 13 janvier 2005"),
          ("2003-01-30", "Deuxième pire semaine (annexe)", "semaine du 30 janvier 2003")]
ORDRE_ZONES = ["WZ_SICILY", "WZ_TYRRHENIAN", "WZ_LIGURIAN", "WZ_LION", "WZ_BALEARIC"]
NOM_PORT = {"ESBCN": "Barcelone", "ESPMI": "Palma de Majorque", "ESTAR": "Tarragone",
            "ESVLC": "Valence", "TNLGN": "La Goulette", "FRMRS": "Marseille"}
SEUILS = ["3.5", "4.0", "5.0"]


def hs_zone(id_zone):
    """Hs maximal de la zone pendant la semaine rejouée, lu dans le motif d'une relation."""
    for (_, rel, i, p) in arcs:
        if i == id_zone:
            return p["motif"].split("Hs de la zone ")[1].split(" m")[0]
    return "?"


def sortants(sid):
    return [(rel, i) for (s, rel, i, _) in arcs if s == sid]


# ---------------------------------------------------------------- mise en page
W, H = 2400, 1760
INK, GR, TEAL, SEA, MAG = "#16324f", "#5a6470", "#2a6f73", "#e3eef4", "#9b1d5a"
s = []      # éléments du graphe (dessinés au-dessus des flèches)
fl = []     # flèches
pos = {}

X_ROUTE, X_SC, X_Z = 250, 700, 1080
LARG_SC, HAUT_SC = 300, 58
pos["BOUCLE_LGN_2026"] = (X_ROUTE, 560)
pos["TNLGN"] = (X_ROUTE, 1250)

# bandes : audits E4, puis les trois semaines rejouées
bandes = []
y = 180
bandes.append(("E4", y, ["E4_audit_110h_fixees", "E4_audit_escales_raccourcies"]))
for k, (rej, _, _) in enumerate(REJEUX):
    y_haut = [395, 935, 1290][k]
    bandes.append((rej, y_haut, [f"E5_{rej}_hs{h}" for h in SEUILS]))

# positions des scénarios et des zones
for nom, y0, ids in bandes:
    if nom == "E4":
        for j, sid in enumerate(ids):
            pos[sid] = (X_SC, y0 + 66 + 70 * j)
        continue
    zones = [f"{z}@{nom}" for z in ORDRE_ZONES]
    items = zones + (["ESBCN", "ESVLC", "ESTAR", "ESPMI"] if nom == "harry" else [])
    for j, i in enumerate(items):
        pos[i] = (X_Z, y0 + 48 + 56 * j)
    centre = (pos[items[0]][1] + pos[items[-1]][1]) / 2
    for j, sid in enumerate(ids):
        pos[sid] = (X_SC, centre + 80 * (j - 1))
for p in ["ESBCN", "ESVLC", "ESTAR", "ESPMI"]:
    pos[p] = (X_Z - 60, pos[p][1])


def bord(i, vers):
    """Point de sortie sur le bord du nœud i, dans la direction du point vers."""
    x, y = pos[i]
    vx, vy = vers[0] - x, vers[1] - y
    L = math.hypot(vx, vy) or 1
    lab = "Scenario" if i in scenarios else noeuds[i][0]
    if lab == "Scenario":
        # rectangle : on sort par le milieu du côté gauche ou droit
        return (x + math.copysign(LARG_SC / 2, vx), y)
    if lab == "Route":
        r = 64
    elif lab == "Port":
        r = 42 if i == "TNLGN" else 24
    else:
        # ellipse de zone (demi-axes 108 et 22)
        t = 1 / math.sqrt((vx / L / 108) ** 2 + (vy / L / 22) ** 2)
        return (x + vx / L * t, y + vy / L * t)
    return (x + vx / L * r, y + vy / L * r)


STYLE = {"EVALUATES": (GR, 1.3, "2 5", "g"),
         "ZONE": (INK, 1.3, "7 5", "f"),
         "PORT": (MAG, 2.6, "", "m")}

for (sid, rel, i, _) in arcs:
    cle = "EVALUATES" if rel == "EVALUATES" else ("PORT" if noeuds[i][0] == "Port" else "ZONE")
    c, w, d, m = STYLE[cle]
    xa, ya = bord(sid, pos[i])
    xb, yb = bord(i, pos[sid])
    tiret = f'stroke-dasharray="{d}"' if d else ""
    fl.append(f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="{c}" '
              f'stroke-width="{w}" {tiret} marker-end="url(#{m})"/>')


def texte(x, y, t, taille=17, poids="normal", c="#222", ital=False, ancre="middle"):
    style_it = 'font-style="italic"' if ital else ""
    s.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{ancre}" font-size="{taille}" '
             f'font-weight="{poids}" fill="{c}" {style_it}>{escape(t)}</text>')


# en-têtes des bandes et séparateurs
for nom, y0, ids in bandes:
    if nom == "E4":
        titre, sous = "Réglages de l'horaire (étape E4, question Q-C)", "pas d'événement déclencheur"
    else:
        r = [x for x in REJEUX if x[0] == nom][0]
        titre, sous = r[1], r[2]
    texte(X_SC - LARG_SC / 2, y0, titre.upper(), 15, "bold", INK, ancre="start")
    texte(X_SC - LARG_SC / 2, y0 + 20, sous, 14, c=GR, ital=True, ancre="start")
    if nom != "E4":
        s.append(f'<line x1="{X_SC - LARG_SC / 2}" y1="{y0 - 30}" x2="{X_Z + 200}" y2="{y0 - 30}" '
                 f'stroke="{GR}" stroke-width=".7"/>')

# nœud Route
x, y = pos["BOUCLE_LGN_2026"]
s.append(f'<circle cx="{x}" cy="{y}" r="64" fill="#fff" stroke="{INK}" stroke-width="2.5"/>'
         f'<circle cx="{x}" cy="{y}" r="57" fill="none" stroke="{INK}"/>')
texte(x, y - 4, "ROUTE", 16, c=INK)
texte(x, y + 18, "BOUCLE_LGN_2026", 11.5, c=INK)
texte(x, y - 106, "La boucle publiée", 18, "bold", "#111")
texte(x, y - 84, "degré entrant 11", 15, c=GR, ital=True)

# nœud La Goulette (port d'attache)
x, y = pos["TNLGN"]
s.append(f'<circle cx="{x}" cy="{y}" r="42" fill="#fff" stroke="#111" stroke-width="3.5"/>')
texte(x, y + 6, "PORT", 14, c="#111")
texte(x, y + 72, "La Goulette", 20, "bold", "#111")
texte(x, y + 96, "degré entrant 8", 15, c=GR, ital=True)
texte(x, y + 120, "port d'attache : retour", 15, c=GR, ital=True)
texte(x, y + 140, "impossible à l'heure publiée", 15, c=GR, ital=True)

# scénarios
for sid, p in scenarios.items():
    x, y = pos[sid]
    s.append(f'<rect x="{x - LARG_SC / 2}" y="{y - HAUT_SC / 2}" width="{LARG_SC}" height="{HAUT_SC}" '
             f'rx="6" fill="#fff" stroke="{INK}" stroke-width="1.8"/>')
    if p["etape"] == "E4":
        l1 = "Audit A : 110 h de mer fixées" if "fixees" in sid else "Audit B : escales raccourcies"
        l2 = f"{nombre(p['carburant_mer_t'], 2)} t · gain {nombre(p['gain_pct'], 2)} %"
    else:
        l1 = f"Hs_max {nombre(p['hs_max_m'])} m"
        if p["retour_heure_publiee"] == "possible":
            l2 = "boucle tenue, retour à l'heure"
        else:
            port = NOM_PORT[p["retour_depuis"]]
            l2 = f"attente {nombre(p['attente_h'], 0)} h à {port}"
            if p["F"] != "aucun":
                l2 = f"Barcelone sautée · {l2}"
        l1 += f"   ({len([r for r in sortants(sid) if r[0] == 'TRIGGERED_BY'])} déclencheurs)"
    texte(x, y - 5, l1, 16, "bold", "#111")
    texte(x, y + 17, l2, 14.5, c="#333")

# zones (une copie par semaine rejouée) et ports fermés
for i, (lab, p) in noeuds.items():
    if lab == "WeatherZone":
        x, y = pos[i]
        s.append(f'<ellipse cx="{x}" cy="{y}" rx="108" ry="22" fill="{SEA}" stroke="{GR}" '
                 f'stroke-width="1.4" stroke-dasharray="6 5"/>')
        texte(x, y + 5, p["name"], 14.5, c="#333", ital=True)
        texte(x + 120, y + 5, f"{hs_zone(i)} m", 15, "bold", INK, ancre="start")
    elif lab == "Port" and i != "TNLGN":
        x, y = pos[i]
        s.append(f'<circle cx="{x}" cy="{y}" r="24" fill="#fff" stroke="#111" stroke-width="2.5"/>')
        texte(x, y + 5, "PORT", 10.5, c="#111")
        texte(x + 36, y + 6, f"{NOM_PORT[i]} (fermé)", 16, "bold", "#111", ancre="start")
texte(X_Z + 120, 395 - 2, "Hs max", 13, c=GR, ital=True, ancre="start")
texte(X_Z + 120, 395 + 14, "de la zone", 13, c=GR, ital=True, ancre="start")

# ---------------------------------------------------------------- panneau de droite
X0 = 1560
s.append(f'<line x1="{X0 - 40}" y1="150" x2="{X0 - 40}" y2="{H - 90}" stroke="{INK}" stroke-width="1"/>')
yy = 180
texte(X0, yy, "CE QUE DIT CHAQUE ÉLÉMENT", 21, "bold", INK, ancre="start")
yy += 46
items = [
    ("sc", "Scenario — une décision calculée", ["écrit par la requête Q5 quand un modèle tourne ;",
                                                "Hs_max : seuil de vagues du navire testé (H)."]),
    ("route", "Route — la boucle publiée", ["ce que chaque scénario évalue."]),
    ("port", "Port — La Goulette ou un port fermé", ["trait épais : retour impossible, ou port", "sans route sûre au créneau (Q-D)."]),
    ("zone", "WeatherZone — une zone de mer, pour une semaine", ["copie de la zone pour la semaine rejouée ;",
                                                             "à droite, sa hauteur de vagues maximale."]),
]
for k, titre, lignes in items:
    xi, yi = X0 + 22, yy - 6
    if k == "sc":
        s.append(f'<rect x="{xi - 20}" y="{yi - 12}" width="40" height="24" rx="4" fill="#fff" stroke="{INK}" stroke-width="1.8"/>')
    if k == "route":
        s.append(f'<circle cx="{xi}" cy="{yi}" r="17" fill="#fff" stroke="{INK}" stroke-width="2"/>'
                 f'<circle cx="{xi}" cy="{yi}" r="13" fill="none" stroke="{INK}"/>')
    if k == "port":
        s.append(f'<circle cx="{xi}" cy="{yi}" r="16" fill="#fff" stroke="#111" stroke-width="2.5"/>')
    if k == "zone":
        s.append(f'<ellipse cx="{xi}" cy="{yi}" rx="24" ry="12" fill="{SEA}" stroke="{GR}" stroke-dasharray="4 3"/>')
    texte(X0 + 62, yy, titre, 18, "bold", "#111", ancre="start")
    for j, t in enumerate(lignes):
        texte(X0 + 62, yy + 25 + 23 * j, t, 16, c="#333", ancre="start")
    yy += 50 + 23 * len(lignes)

yy += 8
texte(X0, yy, "LES RELATIONS (flèches orientées)", 19, "bold", INK, ancre="start")
yy += 34
for cle, nom, expl in [("EVALUATES", "EVALUATES", "le scénario évalue la route"),
                       ("ZONE", "TRIGGERED_BY", "zone où Hs ≥ Hs_max (requête Q3)"),
                       ("PORT", "TRIGGERED_BY", "port fermé, ou retour impossible (Q-D)")]:
    c, w, d, m = STYLE[cle]
    tiret = f'stroke-dasharray="{d}"' if d else ""
    s.append(f'<line x1="{X0}" y1="{yy - 6}" x2="{X0 + 58}" y2="{yy - 6}" stroke="{c}" stroke-width="{w}" '
             f'{tiret} marker-end="url(#{m})"/>')
    texte(X0 + 74, yy, nom, 15, "bold", INK, ancre="start")
    texte(X0 + 220, yy, expl, 16, c="#333", ancre="start")
    yy += 30

yy += 26
texte(X0, yy, "ATTENTE AVANT LE RETOUR À LA GOULETTE (heures)", 19, "bold", INK, ancre="start")
yy += 32
cols = [X0, X0 + 330, X0 + 450, X0 + 570]
for c_, t_ in zip(cols, ["semaine rejouée", "Hs_max 3,5 m", "4,0 m", "5,0 m"]):
    texte(c_, yy, t_, 14.5, c=GR, ital=True, ancre="start")
yy += 9
s.append(f'<line x1="{X0}" y1="{yy}" x2="{X0 + 700}" y2="{yy}" stroke="{GR}" stroke-width=".8"/>')
yy += 26
for rej, titre, _ in REJEUX:
    vals = []
    for h in SEUILS:
        p = scenarios[f"E5_{rej}_hs{h}"]
        if p["retour_heure_publiee"] == "possible":
            vals.append("0")
        else:
            lieu = " (Marseille)" if p["retour_depuis"] == "FRMRS" else ""
            vals.append(f"{nombre(p['attente_h'], 0)}{lieu}")
    for c_, t_ in zip(cols, [titre.replace(" (annexe)", ", annexe"), *vals]):
        texte(c_, yy, t_, 16, c="#222", ancre="start")
    yy += 27
s.append(f'<line x1="{X0}" y1="{yy - 18}" x2="{X0 + 700}" y2="{yy - 18}" stroke="{GR}" stroke-width=".8"/>')
texte(X0, yy + 4, "Sans indication : attente à Barcelone, dernière escale.", 14.5, c="#333", ancre="start")
yy += 52

texte(X0, yy, "CE QU'ON Y LIT", 19, "bold", INK, ancre="start")
yy += 34
lecture = [
    "• Graphe orienté biparti : les 11 scénarios sont des sources (degré",
    "   entrant 0) ; route, ports et zones sont des puits (degré sortant 0).",
    "• La Goulette a un degré entrant de 8 : sur 9 semaines rejouées, le",
    "   retour à l'heure publiée est impossible 8 fois. Seule exception :",
    "   Harry avec Hs_max = 5,0 m.",
    "• Plus le seuil Hs_max baisse, plus les flèches sont nombreuses et",
    "   plus l'attente est longue (2005 : 12 h, puis 23 h, puis 71 h).",
    "• Les 4 ports espagnols fermés ne viennent que de Harry à 3,5 m et",
    "   4,0 m : Barcelone est sautée et le retour part de Marseille.",
    "• Une zone en alerte ne coupe pas la route : avec Harry à 5,0 m,",
    "   4 zones dépassent 5 m, mais Dijkstra trouve une route sûre.",
    "• Les audits E4 n'ont qu'une flèche (EVALUATES) : un réglage",
    "   d'horaire n'est déclenché par aucun événement.",
]
for t in lecture:
    texte(X0, yy, t, 16, c="#222", ancre="start")
    yy += 24

# ---------------------------------------------------------------- titre et source
titre = ('<text x="60" y="78" font-size="30" fill="' + INK + '" letter-spacing="1">'
         'Figure 2. Le graphe des décisions dans Neo4j : ce qui a déclenché chaque scénario</text>'
         '<text x="60" y="114" font-size="18" fill="' + GR + '" font-style="italic">'
         '11 scénarios, 1 route, 5 ports, 15 zones de mer (5 par semaine rejouée) : 32 nœuds et 71 relations '
         'renvoyés par la requête de Neo4j Browser (27/11/2026).</text>')
s.insert(0, titre)
pied = [
    "Source : export CSV de Neo4j Browser du 27/11/2026, requête MATCH p=(sc:Scenario)-[:TRIGGERED_BY|EVALUATES]->(n) RETURN p. "
    "Scénarios écrits par la requête Q5 (src/models/reglages.py, src/models/reagir.py).",
    "Hs : hauteur significative des vagues, en mètres (ERA5-Ocean). Hs_max : hauteur de vagues maximale admise pour le navire ; "
    "seuils testés 3,5, 4,0 et 5,0 m (H). Carburant en tonnes (t). (H) : hypothèse du projet. Heures en UTC.",
]
for j, t in enumerate(pied):
    texte(60, H - 58 + 24 * j, t, 14.5, c=GR, ancre="start")

defs = ""
for m, c, t in [("f", INK, 8), ("g", GR, 7), ("m", MAG, 7)]:
    defs += (f'<marker id="{m}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="{t}" markerHeight="{t}" '
             f'orient="auto"><path d="M0,0 L10,5 L0,10 Z" fill="{c}"/></marker>')
POLICE = "font-family:Georgia,'Times New Roman',serif"
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" style="{POLICE}">'
       f'<defs>{defs}</defs><rect width="{W}" height="{H}" fill="#fff"/>{"".join(fl)}{"".join(s)}</svg>')
Path(OUT).with_suffix(".svg").write_text(svg, encoding="utf-8")

try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        options = {"args": ["--no-sandbox"]}
        if Path("/usr/bin/google-chrome").exists():
            options["executable_path"] = "/usr/bin/google-chrome"
        b = pw.chromium.launch(**options)
        pg = b.new_page(viewport={"width": W, "height": H})
        pg.set_content(f"<html><body style='margin:0'>{svg}</body></html>")
        pg.screenshot(path=OUT)
        b.close()
except Exception as e:                  # playwright ou Chromium absent : le SVG suffit (s'ouvre dans un navigateur)
    print(f"PNG non produit ({type(e).__name__}) : ouvrir le SVG dans un navigateur.")
print(len(scenarios) + len(noeuds), "nœuds,", len(arcs), "relations")
