"""Figure 1 bis : le sous-graphe de la boucle à l'allure de Neo4j Browser, depuis l'export CSV (D-E6-32).

Usage (racine du dépôt) :
    python outils/figures/figure_neo4j_browser.py data/neo4j_browser/graphe_boucle_2026-11-24.csv neo4j_browser_clair.png
    python outils/figures/figure_neo4j_browser.py data/neo4j_browser/graphe_boucle_2026-11-24.csv neo4j_browser_sombre.png sombre
Mêmes légendes que Neo4j Browser (tronçons : heure d'arrivée publiée). Écrit le SVG, puis le PNG si
playwright est installé. Compatible Python 3.11.
"""
import csv, math, re, sys
from html import escape
csv.field_size_limit(10**9)
SRC, OUT = sys.argv[1], sys.argv[2]
SOMBRE = len(sys.argv) > 3 and sys.argv[3] == "sombre"
legende = {}
legs, noms, arcs = {}, {}, []
for (p,) in list(csv.reader(open(SRC, encoding="utf-8")))[1:]:
    l = re.search(r"\(:Leg \{[^}]*?troncon: (T\d)", p).group(1)
    legende[l] = re.search(r"\(:Leg \{[^}]*?arrivee_publiee_h: ([\d.]+)", p).group(1)   # légende choisie par Neo4j Browser
    seq = int(re.search(r"HAS_LEG \{seq: (\d)\}", p).group(1)); legs[l] = seq
    rel, share, lab, body = re.search(r"-\[:(CROSSES|ARRIVES_AT|DEPARTS_FROM)(?: \{share: ([\d.]+)\})?\]->\(:(\w+) \{(.*)\}\)\s*$", p).groups()
    i = re.search(r"\bid: (\w+)", body).group(1); noms[i] = (lab, re.search(r"\bname: ([^,]+),", body).group(1))
    arcs.append((l, rel, i))
W, H = 2560, 1500
cx, cy, R = 950, 790, 390
ordre = []
for t in sorted(legs, key=legs.get):
    ordre += [[i for (a, r, i) in arcs if a == t and r == "DEPARTS_FROM"][0], t]
pos, ang = {}, {}
for k, x in enumerate(ordre):
    a = math.pi / 2 + math.pi / len(ordre) - 2 * math.pi * k / len(ordre)
    ang[x] = a; pos[x] = (cx + R * math.cos(a), cy + R * math.sin(a))
for z in [i for i, (lab, _) in noms.items() if lab == "WeatherZone"]:
    ts = [a for (a, r, i) in arcs if i == z]
    a = math.atan2(sum(math.sin(ang[t]) for t in ts), sum(math.cos(ang[t]) for t in ts))
    pos[z] = (cx + R * 1.62 * math.cos(a), cy + R * 1.62 * math.sin(a))
pos["ROUTE"] = (cx, cy + 30); pos["SHIP"] = (cx + 60, cy - 190)
COUL = {"Ship": "#7898f5", "Route": "#f5b998", "Leg": "#b2e8f5", "Port": "#a3d0d6", "WeatherZone": "#c9b17e"}
BORD = {"Ship": "#5a7ad6", "Route": "#d9946f", "Leg": "#86c6d6", "Port": "#7fb0b8", "WeatherZone": "#a8915e"}
r0 = 44
s = []
FOND = "#1d1e21" if SOMBRE else "#fff"
TXT_REL = "#c9ced6" if SOMBRE else "#4d5562"
def arete(a, b, rel):
    (x0, y0), (x1, y1) = pos[a], pos[b]
    L = math.hypot(x1 - x0, y1 - y0); ux, uy = (x1 - x0) / L, (y1 - y0) / L
    xa, ya, xb, yb = x0 + ux * (r0 + 2), y0 + uy * (r0 + 2), x1 - ux * (r0 + 4), y1 - uy * (r0 + 4)
    s.append(f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="#a5abb6" stroke-width="2" marker-end="url(#m)"/>')
    mx, my = (xa + xb) / 2, (ya + yb) / 2
    an = math.degrees(math.atan2(yb - ya, xb - xa))
    if an > 90 or an < -90: an += 180
    s.append(f'<text transform="translate({mx:.1f},{my:.1f}) rotate({an:.1f})" y="4" text-anchor="middle" font-size="13" '
             f'fill="{TXT_REL}" paint-order="stroke" stroke="{FOND}" stroke-width="6">{rel}</text>')
arete("SHIP", "ROUTE", "ASSIGNED_TO")
for t in legs: arete("ROUTE", t, "HAS_LEG")
for (t, rel, i) in arcs: arete(t, i, rel)
def noeud(i, lab, cap):
    x, y = pos[i]
    s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r0}" fill="{COUL[lab]}" stroke="{BORD[lab]}" stroke-width="2"/>')
    mots, lignes, cur = cap.split(), [], ""
    for m in mots:
        if len(cur + " " + m) > 12 and cur: lignes.append(cur); cur = m
        else: cur = (cur + " " + m).strip()
    lignes.append(cur); lignes = lignes[:3]
    if lab == "Route": lignes = ["Boucle de", "7 nuits au..."]
    if cap == "Mer Tyrrhénienne": lignes = ["Mer", "Tyrrhénien..."]
    taille = min(14.5, min(70 / (0.58 * max(1, len(li))) for li in lignes))
    for k, li in enumerate(lignes):
        s.append(f'<text x="{x:.1f}" y="{y + 5 + 17 * (k - (len(lignes) - 1) / 2):.1f}" text-anchor="middle" font-size="{taille:.1f}" fill="#1d2633">{escape(li)}</text>')
noeud("SHIP", "Ship", "MSC Meraviglia"); noeud("ROUTE", "Route", "Boucle de 7 nuits au")
for t in legs: noeud(t, "Leg", legende[t])
for i, (lab, nom) in noms.items(): noeud(i, lab, nom)
# pastilles d'étiquettes et de relations, comme en haut d'un résultat de Neo4j Browser
puces, x = [], 40
for lab, n in [("*", 19), ("Leg", 6), ("Port", 6), ("Route", 1), ("Ship", 1), ("WeatherZone", 5)]:
    txt = f"{lab} ({n})"; w = 14 + 8.6 * len(txt)
    fond = COUL.get(lab, "#e6e8ec")
    puces.append(f'<rect x="{x}" y="36" width="{w:.0f}" height="30" rx="15" fill="{fond}"/><text x="{x + w / 2:.0f}" y="56" text-anchor="middle" font-size="15" fill="#1d2633">{txt}</text>')
    x += w + 10
x = 40
for rel, n in [("*", 28), ("ARRIVES_AT", 6), ("ASSIGNED_TO", 1), ("CROSSES", 9), ("DEPARTS_FROM", 6), ("HAS_LEG", 6)]:
    txt = f"{rel} ({n})"; w = 14 + 8.6 * len(txt)
    puces.append(f'<rect x="{x}" y="78" width="{w:.0f}" height="30" rx="4" fill="{"#4a4f57" if SOMBRE else "#dfe3ea"}"/><text x="{x + w / 2:.0f}" y="98" text-anchor="middle" font-size="15" fill="{"#e6e8ec" if SOMBRE else "#1d2633"}">{txt}</text>')
    x += w + 10
pied = (f'<text x="40" y="{H - 30}" font-size="15" fill="{"#9aa1ab" if SOMBRE else "#6b7280"}">Figure 1 bis. Redessiné à l\'allure de Neo4j Browser à partir de son export CSV du 24/11/2026 : mêmes 19 nœuds et 28 relations (21 chemins), '
        f'mêmes légendes (tronçons : heure d\'arrivée publiée, 14.0 = T1 … 158.0 = T6).</text>')
# ---- légende (à droite)
TX = "#e6e8ec" if SOMBRE else "#1d2633"; TX2 = "#aab1bb" if SOMBRE else "#55606e"
X0, y = 1860, 200
Y_HAUT = y - 50
lg = [f'<text x="{X0}" y="{y}" font-size="24" font-weight="bold" fill="{TX}">Légende</text>']
y += 50
lg.append(f'<text x="{X0}" y="{y}" font-size="17" font-weight="bold" fill="{TX}">Les nœuds (couleur = étiquette)</text>'); y += 38
for lab, titre, expl in [("Ship", "Ship", "le navire : MSC Meraviglia"), ("Route", "Route", "la boucle publiée (1 594,1 milles, 158 h)"),
                         ("Leg", "Leg", "un tronçon entre deux escales"), ("Port", "Port", "une escale de la boucle"),
                         ("WeatherZone", "WeatherZone", "une zone de mer où l'on lit la météo")]:
    lg.append(f'<circle cx="{X0 + 16}" cy="{y - 6}" r="16" fill="{COUL[lab]}" stroke="{BORD[lab]}" stroke-width="2"/>'
              f'<text x="{X0 + 46}" y="{y}" font-size="17" font-weight="bold" fill="{TX}">{titre}</text>'
              f'<text x="{X0 + 175}" y="{y}" font-size="16" fill="{TX2}">{escape(expl)}</text>')
    y += 44
y += 14
lg.append(f'<text x="{X0}" y="{y}" font-size="17" font-weight="bold" fill="{TX}">Les relations (flèches)</text>'); y += 34
for r, e in [("ASSIGNED_TO", "le navire est affecté à la route"), ("HAS_LEG", "la route contient ce tronçon"),
             ("DEPARTS_FROM", "le tronçon part de ce port"), ("ARRIVES_AT", "le tronçon arrive à ce port"),
             ("CROSSES", "le tronçon traverse cette zone")]:
    lg.append(f'<text x="{X0}" y="{y}" font-size="15" fill="{TX}" font-weight="bold">{r}</text>'
              f'<text x="{X0 + 175}" y="{y}" font-size="16" fill="{TX2}">{escape(e)}</text>')
    y += 30
y += 24
lg.append(f'<text x="{X0}" y="{y}" font-size="17" font-weight="bold" fill="{TX}">Les nombres sur les tronçons</text>'); y += 26
lg.append(f'<text x="{X0}" y="{y}" font-size="15" fill="{TX2}">Heure d\'arrivée publiée, en heures depuis le départ de La Goulette.</text>'); y += 36
court = lambda i: noms[i][1].replace("Tunis-La Goulette", "La Goulette")
for t in sorted(legs, key=legs.get):
    d = [i for (a_, r, i) in arcs if a_ == t and r == "DEPARTS_FROM"][0]
    ar = [i for (a_, r, i) in arcs if a_ == t and r == "ARRIVES_AT"][0]
    lg.append(f'<circle cx="{X0 + 16}" cy="{y - 6}" r="15" fill="{COUL["Leg"]}" stroke="{BORD["Leg"]}" stroke-width="1.5"/>'
              f'<text x="{X0 + 16}" y="{y - 1}" text-anchor="middle" font-size="11" fill="#1d2633">{legende[t]}</text>'
              f'<text x="{X0 + 46}" y="{y}" font-size="17" font-weight="bold" fill="{TX}">{t}</text>'
              f'<text x="{X0 + 90}" y="{y}" font-size="16" fill="{TX2}">{escape(court(d))} → {escape(court(ar))}</text>')
    y += 40
y += 16
lg.append(f'<text x="{X0}" y="{y}" font-size="17" font-weight="bold" fill="{TX}">Ce qu\'on y lit</text>'); y += 30
for li in ["Chaque port a un tronçon qui arrive et un qui repart :", "la boucle est un cycle de 6 ports.",
           "Le golfe du Lion est traversé par 87.0 (T4) et 109.0 (T5),", "les deux tronçons autour de Marseille."]:
    lg.append(f'<text x="{X0}" y="{y}" font-size="16" fill="{TX2}">{escape(li)}</text>'); y += 25
lg.insert(0, f'<rect x="{X0 - 30}" y="{Y_HAUT}" width="660" height="{y - Y_HAUT + 10}" rx="10" fill="none" stroke="{"#4a4f57" if SOMBRE else "#c9ced6"}"/>')
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" style="font-family:\'Open Sans\',Helvetica,Arial,sans-serif">'
       f'<defs><marker id="m" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 Z" fill="#a5abb6"/></marker></defs>'
       f'<rect width="{W}" height="{H}" fill="{FOND}"/>{"".join(puces)}{"".join(s)}{"".join(lg)}{pied}</svg>')
open(OUT.replace(".png", ".svg"), "w", encoding="utf-8").write(svg)
try:                                    # PNG par Chromium (playwright) ; sinon, ouvrir le SVG dans un navigateur
    from pathlib import Path
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        options = {"executable_path": "/usr/bin/google-chrome"} if Path("/usr/bin/google-chrome").exists() else {}
        b = pw.chromium.launch(args=["--no-sandbox"], **options)
        pg = b.new_page(viewport={"width": W, "height": H})
        pg.set_content(f"<html><body style='margin:0'>{svg}</body></html>")
        pg.screenshot(path=OUT)
        b.close()
except Exception as e:                  # playwright ou Chromium absent : le SVG suffit (s'ouvre dans un navigateur)
    print(f"PNG non produit ({type(e).__name__}) : ouvrir le SVG dans un navigateur.")
print(len(noms) + len(legs) + 2, "nœuds,", len(arcs) + 1 + len(legs), "relations")
