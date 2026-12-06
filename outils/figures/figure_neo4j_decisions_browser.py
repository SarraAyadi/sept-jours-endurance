"""Le graphe des décisions redessiné à l'allure de Neo4j Browser, depuis l'export CSV.

Usage (racine du dépôt) :
    python outils/figures/figure_neo4j_decisions_browser.py data/neo4j_browser/graphe_decisions_2026-11-27.csv neo4j_decisions_browser_clair.png [sombre]
Légendes des nœuds = celles affichées par Neo4j Browser le 27/11/2026 (captures de Sarra) :
audits E4 -> carburant_mer_t ; rejeux de 2005 et 2003 -> attente_h ; rejeux de Harry -> 3/4.
Compatible Python 3.11 : aucune barre oblique inverse dans une expression de f-string.
"""
import math
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lecture_decisions import lire, nombre  # noqa: E402

SRC, OUT = sys.argv[1], sys.argv[2]
SOMBRE = len(sys.argv) > 3 and sys.argv[3] == "sombre"
scenarios, noeuds, arcs = lire(SRC)

ORDRE_ZONES = ["WZ_SICILY", "WZ_TYRRHENIAN", "WZ_LIGURIAN", "WZ_LION", "WZ_BALEARIC"]
SEUILS = ["3.5", "4.0", "5.0"]

# ---------------------------------------------------------------- disposition (secteurs)
W, H = 2560, 1560
cx, cy = 880, 800
R1, R2 = 330, 610
pos = {"BOUCLE_LGN_2026": (cx + 110, cy - 70), "TNLGN": (cx - 110, cy + 70)}
SECTEURS = {"harry": -62, "2005-01-13": 180, "2003-01-30": 58}


def polaire(a_deg, r):
    a = math.radians(a_deg)
    return (cx + r * math.cos(a), cy + r * math.sin(a))


for rej, a0 in SECTEURS.items():
    for j, h in enumerate(SEUILS):
        pos[f"E5_{rej}_hs{h}"] = polaire(a0 + 20 * (j - 1), R1)
    items = [f"{z}@{rej}" for z in ORDRE_ZONES]
    if rej == "harry":
        items = ["ESPMI", "ESTAR", "ESVLC", "ESBCN"] + items
    pas = 12.5 if rej == "harry" else 14
    for j, i in enumerate(items):
        pos[i] = polaire(a0 + pas * (j - (len(items) - 1) / 2), R2)
pos["E4_audit_110h_fixees"] = polaire(4, R1 - 10)
pos["E4_audit_escales_raccourcies"] = polaire(20, R1 + 10)

# ---------------------------------------------------------------- couleurs (palette de Neo4j Browser)
COUL = {"Scenario": "#c9d8fc", "Route": "#f5b998", "Port": "#a3d0d6", "WeatherZone": "#c9b17e"}
BORD = {"Scenario": "#9fb5e8", "Route": "#d9946f", "Port": "#7fb0b8", "WeatherZone": "#a8915e"}
FOND = "#1d1e21" if SOMBRE else "#fff"
TXT_REL = "#c9ced6" if SOMBRE else "#4d5562"
TX = "#e6e8ec" if SOMBRE else "#1d2633"
TX2 = "#aab1bb" if SOMBRE else "#55606e"
r0 = 40


def legende_noeud(i):
    """Le texte que Neo4j Browser affiche dans le nœud."""
    if i in scenarios:
        p = scenarios[i]
        if p["etape"] == "E4":
            return p["carburant_mer_t"]
        if p["rejeu"] == "harry":
            return p["accords_decisions_reelles"]
        return p["attente_h"]
    lab, p = noeuds[i]
    if lab == "Route":
        return "Boucle de 7 nuits au..."
    return p["name"]


def etiquette(i):
    return "Scenario" if i in scenarios else noeuds[i][0]


s, fl = [], []
for (sid, rel, i, _) in arcs:
    (x0, y0), (x1, y1) = pos[sid], pos[i]
    L = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    xa, ya, xb, yb = x0 + ux * (r0 + 2), y0 + uy * (r0 + 2), x1 - ux * (r0 + 4), y1 - uy * (r0 + 4)
    fl.append(f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="#a5abb6" '
              f'stroke-width="1.6" marker-end="url(#m)"/>')
    mx, my = xa + 0.55 * (xb - xa), ya + 0.55 * (yb - ya)
    an = math.degrees(math.atan2(yb - ya, xb - xa))
    if an > 90 or an < -90:
        an += 180
    fl.append(f'<text transform="translate({mx:.1f},{my:.1f}) rotate({an:.1f})" y="4" text-anchor="middle" '
              f'font-size="10.5" fill="{TXT_REL}" paint-order="stroke" stroke="{FOND}" stroke-width="5">{rel}</text>')


def noeud(i):
    x, y = pos[i]
    lab = etiquette(i)
    epais = 2
    if i == "TNLGN":   # La Goulette entourée comme le nœud sélectionné de la capture
        s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r0 + 6}" fill="none" stroke="#7fd6dc" stroke-width="4"/>')
    s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r0}" fill="{COUL[lab]}" stroke="{BORD[lab]}" stroke-width="{epais}"/>')
    cap = legende_noeud(i)
    mots, lignes, cur = cap.split(), [], ""
    for m in mots:
        if len(cur + " " + m) > 11 and cur:
            lignes.append(cur)
            cur = m
        else:
            cur = (cur + " " + m).strip()
    lignes.append(cur)
    lignes = lignes[:3]
    if cap == "Mer Tyrrhénienne":
        lignes = ["Mer", "Tyrrhénien..."]
    if cap == "Palma de Majorque":
        lignes = ["Palma de", "Majorque"]
    taille = min(13.5, min(64 / (0.56 * max(1, len(li))) for li in lignes))
    for k, li in enumerate(lignes):
        yy = y + 5 + 15 * (k - (len(lignes) - 1) / 2)
        s.append(f'<text x="{x:.1f}" y="{yy:.1f}" text-anchor="middle" font-size="{taille:.1f}" '
                 f'fill="#1d2633">{escape(li)}</text>')


for i in list(scenarios) + list(noeuds):
    noeud(i)

# ---------------------------------------------------------------- pastilles en haut (comme Neo4j Browser)
compte_n = {}
for i in list(scenarios) + list(noeuds):
    compte_n[etiquette(i)] = compte_n.get(etiquette(i), 0) + 1
compte_r = {}
for a in arcs:
    compte_r[a[1]] = compte_r.get(a[1], 0) + 1
puces, x = [], 40
for lab, n in [("*", sum(compte_n.values()))] + sorted(compte_n.items()):
    txt = f"{lab} ({n})"
    w = 14 + 8.6 * len(txt)
    fond = COUL.get(lab, "#e6e8ec")
    puces.append(f'<rect x="{x}" y="36" width="{w:.0f}" height="30" rx="15" fill="{fond}"/>'
                 f'<text x="{x + w / 2:.0f}" y="56" text-anchor="middle" font-size="15" fill="#1d2633">{txt}</text>')
    x += w + 10
x = 40
fond_r = "#4a4f57" if SOMBRE else "#dfe3ea"
txt_r = "#e6e8ec" if SOMBRE else "#1d2633"
for rel, n in [("*", len(arcs))] + sorted(compte_r.items()):
    txt = f"{rel} ({n})"
    w = 14 + 8.6 * len(txt)
    puces.append(f'<rect x="{x}" y="78" width="{w:.0f}" height="30" rx="4" fill="{fond_r}"/>'
                 f'<text x="{x + w / 2:.0f}" y="98" text-anchor="middle" font-size="15" fill="{txt_r}">{txt}</text>')
    x += w + 10

# étiquettes des secteurs (discrètes, hors de Neo4j : elles aident à lire)
for rej, titre in [("harry", "Tempête Harry (janvier 2026)"), ("2005-01-13", "Pire semaine (13 janvier 2005)"),
                   ("2003-01-30", "Deuxième pire semaine (30 janvier 2003)")]:
    xx, yy = polaire(SECTEURS[rej], R2 + 95) if rej != "2005-01-13" else (cx - R2 + 60, cy - 395)
    s.append(f'<text x="{xx:.0f}" y="{yy:.0f}" text-anchor="middle" font-size="16" font-style="italic" '
             f'fill="{TX2}">{escape(titre)}</text>')
xx, yy = polaire(10, R1 + 150)
s.append(f'<text x="{xx:.0f}" y="{yy:.0f}" text-anchor="middle" font-size="16" font-style="italic" fill="{TX2}">Audits de l&apos;horaire (E4)</text>')

# ---------------------------------------------------------------- légende (à droite)
X0, y = 1800, 170
Y_HAUT = y - 50
lg = [f'<text x="{X0}" y="{y}" font-size="24" font-weight="bold" fill="{TX}">Légende</text>']
y += 48
lg.append(f'<text x="{X0}" y="{y}" font-size="17" font-weight="bold" fill="{TX}">Les nœuds (couleur = étiquette)</text>')
y += 38
for lab, expl in [("Scenario", "une décision calculée (requête Q5)"), ("Route", "la boucle publiée"),
                  ("Port", "La Goulette ou un port fermé"), ("WeatherZone", "une zone de mer, une semaine rejouée")]:
    lg.append(f'<circle cx="{X0 + 16}" cy="{y - 6}" r="16" fill="{COUL[lab]}" stroke="{BORD[lab]}" stroke-width="2"/>'
              f'<text x="{X0 + 46}" y="{y}" font-size="17" font-weight="bold" fill="{TX}">{lab}</text>'
              f'<text x="{X0 + 175}" y="{y}" font-size="16" fill="{TX2}">{escape(expl)}</text>')
    y += 44
y += 12
lg.append(f'<text x="{X0}" y="{y}" font-size="17" font-weight="bold" fill="{TX}">Les relations (flèches)</text>')
y += 34
for r, e in [("EVALUATES", "le scénario évalue la route"),
             ("TRIGGERED_BY", "ce qui a déclenché le scénario :"),
             ("", "zone où Hs ≥ Hs_max, port fermé,"), ("", "ou La Goulette si le retour est impossible")]:
    lg.append(f'<text x="{X0}" y="{y}" font-size="15" fill="{TX}" font-weight="bold">{r}</text>'
              f'<text x="{X0 + 175}" y="{y}" font-size="16" fill="{TX2}">{escape(e)}</text>')
    y += 28
y += 24
lg.append(f'<text x="{X0}" y="{y}" font-size="17" font-weight="bold" fill="{TX}">Les nombres dans les scénarios</text>')
y += 32
for cap, expl in [("600.56", "audit A (110 h de mer) : carburant en mer, t"),
                  ("578.87", "audit B (escales raccourcies) : carburant, t"),
                  ("71.0", "attente avant le retour à La Goulette, h"),
                  ("3/4", "Harry : décisions réelles retrouvées (3 sur 4)")]:
    lg.append(f'<circle cx="{X0 + 18}" cy="{y - 6}" r="18" fill="{COUL["Scenario"]}" stroke="{BORD["Scenario"]}" stroke-width="1.5"/>'
              f'<text x="{X0 + 18}" y="{y - 2}" text-anchor="middle" font-size="10.5" fill="#1d2633">{cap}</text>'
              f'<text x="{X0 + 50}" y="{y}" font-size="16" fill="{TX2}">{escape(expl)}</text>')
    y += 44
y += 4
lg.append(f'<text x="{X0}" y="{y}" font-size="15" fill="{TX2}">Attentes (h) pour Hs_max = 3,5 / 4,0 / 5,0 m (H) :</text>')
y += 26
for rej, titre in [("2005-01-13", "2005"), ("2003-01-30", "2003")]:
    v = " / ".join(nombre(scenarios[f"E5_{rej}_hs{h}"]["attente_h"], 0) for h in SEUILS)
    lg.append(f'<text x="{X0}" y="{y}" font-size="15" fill="{TX2}">{titre} : {v} h à Barcelone</text>')
    y += 24
lg.append(f'<text x="{X0}" y="{y}" font-size="15" fill="{TX2}">Harry : 24 / 18 h à Marseille / retour à l&apos;heure</text>')
y += 40
lg.append(f'<text x="{X0}" y="{y}" font-size="17" font-weight="bold" fill="{TX}">Ce qu&apos;on y lit</text>')
y += 30
for li in ["La Goulette reçoit 8 flèches TRIGGERED_BY : 8 semaines", "rejouées sur 9 rendent le retour impossible à l'heure.",
           "Moins de flèches quand Hs_max monte : 10 → 10 → 4 pour Harry.",
           "Les ports fermés (Barcelone, Valence, Tarragone, Palma)", "ne viennent que de Harry, à 3,5 et 4,0 m."]:
    lg.append(f'<text x="{X0}" y="{y}" font-size="16" fill="{TX2}">{escape(li)}</text>')
    y += 25
lg.insert(0, f'<rect x="{X0 - 30}" y="{Y_HAUT}" width="720" height="{y - Y_HAUT + 10}" rx="10" fill="none" '
             f'stroke="{"#4a4f57" if SOMBRE else "#c9ced6"}"/>')

pied = (f'<text x="40" y="{H - 30}" font-size="15" fill="{"#9aa1ab" if SOMBRE else "#6b7280"}">'
        f'Figure 2 bis. Redessiné à l&apos;allure de Neo4j Browser à partir de son export CSV du 27/11/2026 '
        f'(requête MATCH p=(sc:Scenario)-[:TRIGGERED_BY|EVALUATES]->(n) RETURN p) : mêmes 32 nœuds et 71 relations, '
        f'mêmes légendes. Les titres en italique des secteurs sont ajoutés pour la lecture.</text>')

POLICE = "font-family:'Open Sans',Helvetica,Arial,sans-serif"
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" style="{POLICE}">'
       f'<defs><marker id="m" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
       f'<path d="M0,0 L10,5 L0,10 Z" fill="#a5abb6"/></marker></defs>'
       f'<rect width="{W}" height="{H}" fill="{FOND}"/>{"".join(puces)}{"".join(fl)}{"".join(s)}{"".join(lg)}{pied}</svg>')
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
