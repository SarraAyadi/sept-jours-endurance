"""Figure 1 : le sous-graphe Neo4j de la boucle, annoté, à partir de l'export CSV de Neo4j Browser (D-E6-32).

Usage (racine du dépôt) :
    python outils/figures/figure_neo4j.py data/neo4j_browser/graphe_boucle_2026-11-24.csv neo4j_boucle_explique.png
Requête de Neo4j Browser : celle du cadre « Cypher » du Garage (app/graphe_kg.REQUETE_BROWSER).
Écrit le SVG, puis le PNG si playwright (Chromium) est installé. Compatible Python 3.11 : aucune barre
oblique inverse dans une expression de f-string.
"""
import csv, math, re, sys
from html import escape
csv.field_size_limit(10**9)
SRC = sys.argv[1]; OUT = sys.argv[2]
legs, ports, zones, arcs = {}, {}, {}, []
for (p,) in list(csv.reader(open(SRC, encoding="utf-8")))[1:]:
    l = re.search(r"\(:Leg \{[^}]*?distance_nm: ([\d.]+)[^}]*?mer_h: ([\d.]+)[^}]*?troncon: (T\d)[^}]*?depart_utc: ([\dT:Z-]+)[^}]*?arrivee_utc: ([\dT:Z-]+)", p)
    seq = re.search(r"HAS_LEG \{seq: (\d)\}", p).group(1)
    t = l.group(3); legs[t] = dict(nm=float(l.group(1)), h=float(l.group(2)), seq=int(seq), dep=l.group(4), arr=l.group(5))
    m = re.search(r"-\[:(CROSSES|ARRIVES_AT|DEPARTS_FROM)(?: \{share: ([\d.]+)\})?\]->\(:(\w+) \{(.*)\}\)\s*$", p)
    rel, share, lab, body = m.groups()
    nom = re.search(r"\bname: ([^,]+),", body).group(1); ident = re.search(r"\bid: (\w+)", body).group(1)
    if lab == "Port":
        ports[ident] = dict(nom=nom, tirant=float(re.search(r"max_draft_m: ([\d.]+)", body).group(1)))
    else:
        zones[ident] = dict(nom=nom)
    arcs.append((t, rel, ident, float(share) if share else None))
print(len(arcs), "arêtes ;", sorted(legs), sorted(ports), sorted(zones))

W, H = 2300, 1640
cx, cy, R = 760, 830, 400
ordre = []
for t in sorted(legs, key=lambda x: legs[x]["seq"]):
    d = [i for (a, r, i, s) in arcs if a == t and r == "DEPARTS_FROM"][0]
    ordre += [d, t]
pos, ang = {}, {}
n = len(ordre)
for k, x in enumerate(ordre):
    a = math.pi / 2 + math.pi / n - 2 * math.pi * k / n
    ang[x] = a; pos[x] = (cx + R * math.cos(a), cy + R * math.sin(a))
for z in zones:
    ts = [a for (a, r, i, s) in arcs if i == z]
    sx = sum(math.cos(ang[t]) for t in ts); sy = sum(math.sin(ang[t]) for t in ts)
    a = math.atan2(sy, sx)
    pos[z] = (cx + R * 1.58 * math.cos(a), cy + R * 1.6 * math.sin(a))
pos["ROUTE"] = (cx, cy + 40); pos["SHIP"] = (cx + 52, cy - 160)
INK, GR, TEAL, SEA = "#16324f", "#5a6470", "#2a6f73", "#e3eef4"
F = "font-family:Georgia,'Times New Roman',serif"
TIRETS, ITALIQUE, GRAS = 'stroke-dasharray="7 5"', 'font-style="italic"', 'font-weight="bold"'   # Python 3.11
s = []
def fleche(a, b, ra, rb, rel, txt=None, fort=True, dx=0, dy=0, frac=0.5):
    (x0, y0), (x1, y1) = pos[a], pos[b]
    L = math.hypot(x1 - x0, y1 - y0); ux, uy = (x1 - x0) / L, (y1 - y0) / L
    xa, ya, xb, yb = x0 + ux * ra, y0 + uy * ra, x1 - ux * rb, y1 - uy * rb
    c = INK if fort else GR
    s.append(f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="{c}" stroke-width="{2.2 if fort else 1.4}" '
             f'{"" if fort else TIRETS} marker-end="url(#{"f" if fort else "g"})"/>')
    if txt:
        mx, my = xa + frac * (xb - xa) + dx, ya + frac * (yb - ya) + dy
        an = math.degrees(math.atan2(yb - ya, xb - xa))
        if an > 90 or an < -90: an += 180
        s.append(f'<text transform="translate({mx:.1f},{my:.1f}) rotate({an:.1f})" y="-7" text-anchor="middle" font-size="17" '
                 f'letter-spacing="1" fill="{c}" paint-order="stroke" stroke="#fff" stroke-width="5">{escape(txt)}</text>')
# arêtes
fleche("SHIP", "ROUTE", 30, 60, "ASSIGNED_TO", "ASSIGNED_TO", dy=0)
for t, v in legs.items():
    fleche("ROUTE", t, 60, 34, "HAS_LEG", f"HAS_LEG {{seq: {v['seq']}}}" if t in ("T1", "T6") else None)
deja = set()
for (t, rel, i, sh) in arcs:
    if rel in ("DEPARTS_FROM", "ARRIVES_AT"):
        fleche(t, i, 34, 40, rel, rel if (t, rel) in (("T2", "DEPARTS_FROM"), ("T2", "ARRIVES_AT")) else None)
    else:
        fleche(t, i, 34, 58, rel, f"CROSSES {round(100*sh)} %", fort=False, frac=0.62)
# nœuds
def txt(x, y, t, size=19, w="normal", c=INK, it=False, anchor="middle"):
    s.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{size}" font-weight="{w}" fill="{c}" '
             f'{ITALIQUE if it else ""} paint-order="stroke" stroke="#fff" stroke-width="5">{escape(t)}</text>')
x, y = pos["SHIP"]
s.append(f'<path transform="translate({x},{y}) scale(.8)" d="M58,0 L36,-24 L-48,-24 L-54,0 L-48,24 L36,24 Z" fill="{INK}"/>')
s.append(f'<text x="{x - 3}" y="{y + 6}" text-anchor="middle" font-size="15" letter-spacing="2" fill="#fff">SHIP</text>')
txt(x, y - 38, "MSC Meraviglia", 19, "bold")
x, y = pos["ROUTE"]
s.append(f'<circle cx="{x}" cy="{y}" r="60" fill="#fff" stroke="{INK}" stroke-width="2.5"/><circle cx="{x}" cy="{y}" r="53" fill="none" stroke="{INK}"/>')
s.append(f'<text x="{x}" y="{y - 4}" text-anchor="middle" font-size="16" letter-spacing="2" fill="{INK}">ROUTE</text>')
s.append(f'<text x="{x}" y="{y + 18}" text-anchor="middle" font-size="11.5" fill="{INK}">BOUCLE_LGN_2026</text>')
for t, v in legs.items():
    x, y = pos[t]
    s.append(f'<rect x="{x - 25}" y="{y - 25}" width="50" height="50" transform="rotate(45 {x} {y})" fill="{TEAL}" stroke="{INK}" stroke-width="1.5"/>')
    s.append(f'<text x="{x}" y="{y + 7}" text-anchor="middle" font-size="20" font-weight="bold" fill="#fff">{t}</text>')
for p, v in ports.items():
    x, y = pos[p]
    s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="38" fill="#fff" stroke="#111" stroke-width="3"/>')
    nom = v["nom"].replace("Tunis-La Goulette", "La Goulette")
    dyn = 64 if math.sin(ang[p]) > -0.2 else -50
    txt(x, y + dyn, nom, 21, "bold", "#111")
    s.append(f'<text x="{x:.1f}" y="{y + 6:.1f}" text-anchor="middle" font-size="14" fill="#111">PORT</text>')
for z, v in zones.items():
    x, y = pos[z]
    s.append(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="62" ry="30" fill="{SEA}" stroke="{GR}" stroke-width="1.6" stroke-dasharray="6 5"/>')
    s.append(f'<text x="{x:.1f}" y="{y + 5:.1f}" text-anchor="middle" font-size="12" letter-spacing="1" fill="{GR}">ZONE</text>')
    txt(x, y + 54, v["nom"], 18, c="#333", it=True)
# panneau d'explication
X0 = 1500
def ligne(y, t, size=19, c="#222", w="normal", it=False):
    s.append(f'<text x="{X0}" y="{y}" font-size="{size}" fill="{c}" font-weight="{w}" {ITALIQUE if it else ""}>{escape(t)}</text>')
s.append(f'<line x1="{X0 - 40}" y1="90" x2="{X0 - 40}" y2="{H - 70}" stroke="{INK}" stroke-width="1"/>')
ligne(120, "CE QUE DIT CHAQUE ÉLÉMENT", 22, INK, "bold")
items = [
 ("ship", "Ship — le navire", ["MSC Meraviglia : 315,83 m, tirant d'eau 8,75 m,", "5 714 passagers, limite de vagues 5,0 m (H)."]),
 ("route", "Route — la boucle publiée", ["1 594,1 milles en 158 h, dont 110 h en mer ;", "19 départs, du 4 juin au 8 octobre 2026."]),
 ("leg", "Leg — un tronçon entre deux escales", ["Distance et heures de mer de l'horaire publié", "(tableau ci-dessous)."]),
 ("port", "Port — une escale", ["Porte le tirant d'eau admis au quai de croisière", "(source : le port), dans le tableau ci-dessous."]),
 ("zone", "WeatherZone — une zone de mer", ["Rectangle approximatif (H) où l'on lit la météo", "(Mistral, tempêtes d'hiver…)."]),
]
y = 175
for k, titre, lignes in items:
    xi, yi = X0 + 22, y - 6
    if k == "ship": s.append(f'<path transform="translate({xi},{yi}) scale(.45)" d="M58,0 L36,-24 L-48,-24 L-54,0 L-48,24 L36,24 Z" fill="{INK}"/>')
    if k == "route": s.append(f'<circle cx="{xi}" cy="{yi}" r="18" fill="#fff" stroke="{INK}" stroke-width="2"/><circle cx="{xi}" cy="{yi}" r="14" fill="none" stroke="{INK}"/>')
    if k == "leg": s.append(f'<rect x="{xi - 13}" y="{yi - 13}" width="26" height="26" transform="rotate(45 {xi} {yi})" fill="{TEAL}" stroke="{INK}"/>')
    if k == "port": s.append(f'<circle cx="{xi}" cy="{yi}" r="17" fill="#fff" stroke="#111" stroke-width="2.5"/>')
    if k == "zone": s.append(f'<ellipse cx="{xi}" cy="{yi}" rx="24" ry="13" fill="{SEA}" stroke="{GR}" stroke-dasharray="4 3"/>')
    s.append(f'<text x="{X0 + 62}" y="{y}" font-size="19" font-weight="bold" fill="#111">{escape(titre)}</text>')
    for j, t in enumerate(lignes):
        s.append(f'<text x="{X0 + 62}" y="{y + 27 + 24 * j}" font-size="17" fill="#333">{escape(t)}</text>')
    y += 100
y += 6
ligne(y, "LES RELATIONS (flèches orientées)", 20, INK, "bold"); y += 36
rels = [("ASSIGNED_TO", "le navire est affecté à la route."), ("HAS_LEG {seq}", "la route a 6 tronçons ; seq donne l'ordre."),
        ("DEPARTS_FROM", "le tronçon part de ce port."), ("ARRIVES_AT", "le tronçon arrive à ce port."),
        ("CROSSES {share}", "part du tronçon dans la zone (pointillés).")]
for r, d in rels:
    s.append(f'<text x="{X0}" y="{y}" font-size="16" letter-spacing="1" fill="{INK}" font-weight="bold">{r}</text>')
    s.append(f'<text x="{X0 + 195}" y="{y}" font-size="17" fill="#333">{escape(d)}</text>'); y += 30
y += 26
ligne(y, "LES TRONÇONS (propriétés des nœuds)", 20, INK, "bold"); y += 34
cols = [X0, X0 + 52, X0 + 330, X0 + 420, X0 + 485]
for c_, t_ in zip(cols, ["", "départ → arrivée", "milles", "h mer", "zones traversées (part)"]):
    s.append(f'<text x="{c_}" y="{y}" font-size="14.5" fill="{GR}" font-style="italic">{t_}</text>')
y += 8; s.append(f'<line x1="{X0}" y1="{y}" x2="{X0 + 760}" y2="{y}" stroke="{GR}" stroke-width=".8"/>'); y += 26
court = lambda i: ports[i]["nom"].replace("Tunis-La Goulette", "La Goulette")
zc = {"WZ_SICILY": "Sicile", "WZ_TYRRHENIAN": "Tyrrhénienne", "WZ_LIGURIAN": "Ligure", "WZ_LION": "Lion", "WZ_BALEARIC": "Baléares"}
for t in sorted(legs, key=lambda x: legs[x]["seq"]):
    v = legs[t]
    d = [i for (a_, r, i, sh) in arcs if a_ == t and r == "DEPARTS_FROM"][0]
    ar = [i for (a_, r, i, sh) in arcs if a_ == t and r == "ARRIVES_AT"][0]
    zz = ", ".join(f"{zc[i]} {round(100 * sh)} %" for (a_, r, i, sh) in arcs if a_ == t and r == "CROSSES")
    vals = [t, f"{court(d)} → {court(ar)}", f"{v['nm']:.1f}".replace(".", ","), f"{v['h']:g}".replace(".", ","), zz]
    for c_, t_ in zip(cols, vals):
        s.append(f'<text x="{c_}" y="{y}" font-size="16" fill="#222" {GRAS if t_ == t else ""}>{escape(t_)}</text>')
    y += 27
s.append(f'<line x1="{X0}" y1="{y - 18}" x2="{X0 + 760}" y2="{y - 18}" stroke="{GR}" stroke-width=".8"/>')
s.append(f'<text x="{X0 + 52}" y="{y + 4}" font-size="16" fill="#222" font-weight="bold">total</text>'
         f'<text x="{cols[2]}" y="{y + 4}" font-size="16" fill="#222" font-weight="bold">{sum(v["nm"] for v in legs.values()):,.1f}</text>'.replace(",", " ").replace(".", ",")
         + f'<text x="{cols[3]}" y="{y + 4}" font-size="16" fill="#222" font-weight="bold">{sum(v["h"] for v in legs.values()):g}</text>')
y += 34
tir = ", ".join(f"{court(i)} {str(ports[i]['tirant']).replace('.', ',')}" for i in ["TNLGN", "ITPMO", "ITNAP", "ITLIV", "FRMRS", "ESBCN"])
s.append(f'<text x="{X0}" y="{y}" font-size="15.5" fill="#333">Tirant d\'eau admis (m) : {escape(tir)}.</text>'); y += 24
s.append(f'<text x="{X0}" y="{y}" font-size="15.5" fill="#333">Le navire cale 8,75 m : à La Goulette, 5 cm de marge.</text>')
y += 48
ligne(y, "CE QU'ON Y LIT", 20, INK, "bold"); y += 36
lect = ["• Chaque port a un tronçon qui arrive et un qui repart : la boucle est",
        "   un cycle orienté de 6 ports (1 594,1 milles, 110 h de mer).",
        "• Le golfe du Lion est traversé par T4 et T5, les deux tronçons autour",
        "   de Marseille : une tempête là-bas en touche deux d'affilée.",
        "• Le canal de Sicile n'est traversé que par T1.",
        "• T6, le retour de Barcelone, est le plus long (39 h) : c'est là que",
        "   les tempêtes d'hiver font attendre le navire."]
for t in lect:
    s.append(f'<text x="{X0}" y="{y}" font-size="17" fill="#222">{escape(t)}</text>'); y += 26
# titre et source
s.insert(0, f'<text x="60" y="80" font-size="30" fill="{INK}" letter-spacing="1">Figure 1. Le sous-graphe Neo4j de la boucle de La Goulette</text>'
            f'<text x="60" y="116" font-size="18" fill="{GR}" font-style="italic">1 navire, 1 route, 6 tronçons, 6 ports, 5 zones de mer : 21 chemins renvoyés par la requête de Neo4j Browser (24/11/2026).</text>')
s.append(f'<text x="60" y="{H - 40}" font-size="15" fill="{GR}">Source : export de Neo4j Browser, requête MATCH p=(:Ship)-[:ASSIGNED_TO]->(:Route)-[:HAS_LEG]->(:Leg)-[:DEPARTS_FROM|ARRIVES_AT|CROSSES]->(x). (H) : hypothèse du projet. Milles marins (mi).</text>')
defs = (f'<marker id="f" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto"><path d="M0,0 L10,5 L0,10 Z" fill="{INK}"/></marker>'
        f'<marker id="g" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0,0 L10,5 L0,10 Z" fill="{GR}"/></marker>')
svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" style="{F};background:#fff"><defs>{defs}</defs><rect width="{W}" height="{H}" fill="#fff"/>{"".join(s)}</svg>'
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
