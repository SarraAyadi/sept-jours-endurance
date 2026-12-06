"""Animations du tableau de bord « de navigateur » (E6 bis, D-E6-15).

Tout est dessiné sur la machine (HTML, SVG, JavaScript inséré par st.html) : aucun réseau.
Règles communes :
* chaque animation dure environ une seconde à l'ouverture de la page (sauf le navire et le voyant) ;
* le texte final est écrit dans le HTML : sans JavaScript, à l'impression ou si Windows demande
  de réduire les animations (« prefers-reduced-motion »), on voit directement la valeur finale ;
* la hauteur des vagues est une ILLUSTRATION ; le chiffre écrit à côté est le vrai.

Contenu : bandeau du chapitre avec vagues ; gros chiffre qui défile (et voyant RED FLAG) ;
jauge à aiguille de la hauteur des vagues ; carte de la boucle avec le petit navire qui la parcourt
à ses vraies heures (horaire publié en UTC).
"""
from __future__ import annotations

import json
import math
import uuid

import pandas as pd
import streamlit as st

from app import carte
from app.commun import (AMBRE, GRIS, GRIS_CLAIR, GRIS_FONCE, MER, NOIR, NUIT, RACINE, ROUGE, SABLE, SARCELLE,
                        VAGUE, VAGUE_CLAIRE, nb, nom_port)


def _id() -> str:
    return "sje" + uuid.uuid4().hex[:8]


def encoder_scripts(code: str) -> str:
    """Chaque script du HTML est encodé en base64 et décodé dans le navigateur.

    Le filtre HTML de Streamlit (DOMPurify) prend « k<s.cum » ou « <br> » écrits dans un script pour
    des balises et jette le script sans erreur (constaté le 20/11/2026 sur la carte de la boucle).
    Encodé, le script ne contient plus aucun « < ». Rien n'est chargé depuis le réseau."""
    import base64
    import re

    def coder(m):
        b64 = base64.b64encode(m.group(1).encode("utf-8")).decode("ascii")
        return f'<script>(new Function(decodeURIComponent(escape(atob("{b64}")))))();</script>'

    return re.sub(r"<script>(.*?)</script>", coder, code, flags=re.S)


def _html(code: str) -> None:
    st.html(encoder_scripts(code), unsafe_allow_javascript=True)


def _injecte(i: str, morceaux: dict) -> str:
    """Script qui insère des dessins SVG dans le bloc #i.

    st.html filtre les balises SVG écrites directement (constaté le 20/11/2026) ; insérées par
    le script (innerHTML), elles passent. Rien n'est chargé : le dessin est dans la page."""
    return ('(function(){const r=document.getElementById("%s");if(!r)return;const M=%s;'
            'for(const k in M){const e=r.querySelector(k);if(e)e.innerHTML=M[k];}})();'
            % (i, json.dumps(morceaux).replace("<", "\\u003c").replace(">", "\\u003e")))


# --------------------------------------------------------------------------- bandeau et vagues

def _vague(amplitude: float, longueur: float, base: float, largeur: int = 1600) -> str:
    """Chemin SVG d'une sinusoïde sur deux largeurs d'écran (le défilement de -50 % boucle sans saut)."""
    pts = [f"{x},{base + amplitude * math.sin(2 * math.pi * x / longueur):.1f}" for x in range(0, largeur + 1, 10)]
    return "M" + " L".join(pts)


def _rose(taille: int = 64) -> str:
    """Rose des vents dessinée ici (deux cercles, 4 pointes, 4 petites), à l'encre de la carte."""
    c = taille / 2
    r1, r2 = c - 2, c - 8
    pointe = lambda ang, lg, la: (f'<path d="M{c},{c} L{c + la * math.cos(math.radians(ang + 90)):.1f},'
                                  f'{c - la * math.sin(math.radians(ang + 90)):.1f} L{c + lg * math.cos(math.radians(ang)):.1f},'
                                  f'{c - lg * math.sin(math.radians(ang)):.1f} Z" fill="{NUIT}"/>'
                                  f'<path d="M{c},{c} L{c - la * math.cos(math.radians(ang + 90)):.1f},'
                                  f'{c + la * math.sin(math.radians(ang + 90)):.1f} L{c + lg * math.cos(math.radians(ang)):.1f},'
                                  f'{c - lg * math.sin(math.radians(ang)):.1f} Z" fill="#fff" stroke="{NUIT}" stroke-width=".6"/>')
    corps = "".join(pointe(a_, r1 - 1, 4) for a_ in (90, 0, 270, 180))
    corps += "".join(pointe(a_, r2 - 8, 2.5) for a_ in (45, 135, 225, 315))
    return (f'<svg viewBox="0 0 {taille} {taille}" width="{taille}" height="{taille}">'
            f'<circle cx="{c}" cy="{c}" r="{r1}" fill="none" stroke="{NUIT}" stroke-width="1"/>'
            f'<circle cx="{c}" cy="{c}" r="{r2}" fill="none" stroke="{NUIT}" stroke-width=".5" stroke-dasharray="1.5 2.5"/>'
            f'{corps}<text x="{c}" y="9" text-anchor="middle" font-size="8" font-family="Georgia,serif" fill="{NUIT}">N</text></svg>')


SOUS_TITRES = ["meet the ship", "choose the season", "set the timetable", "face the storm", "make the call"]


def _route_voyage(i: str, numero: int, noms: list[str], liens: list[str], de: int | None) -> tuple[str, str]:
    """Navigation (D-E6-23) : les 5 chapitres sont 5 ports sur un trait de route ; un clic sur un port
    y mène, et le navire « MSC MERAVIGLIA » navigue du chapitre quitté (de) au chapitre courant.
    Rend (svg, js). Les liens rechargent la page : la situation de Red flag voyage dans l'adresse."""
    X = [70 + k * 215 for k in range(len(noms))]
    Y = [62, 40, 58, 36, 54][:len(noms)]
    segs = [(X[k], Y[k], X[k] + 75, Y[k], X[k + 1] - 75, Y[k + 1], X[k + 1], Y[k + 1]) for k in range(len(noms) - 1)]
    d = f"M{X[0]},{Y[0]} " + " ".join(f"C{a},{b} {c},{e} {f},{g}" for _, _, a, b, c, e, f, g in segs)
    ports = ""
    for k, (x, y, n, lien) in enumerate(zip(X, Y, noms, liens), start=1):
        ici = k == numero
        ports += (f'<a href="{lien}" target="_self" class="pt{" ici" if ici else ""}">'
                  f'<circle cx="{x}" cy="{y}" r="{8 if ici else 6.5}" fill="{NUIT if ici else "#fff"}" stroke="{NUIT}" stroke-width="1.8"/>'
                  f'<text x="{x}" y="{y + 25}" text-anchor="middle" font-size="14.5" font-family="Georgia,serif" fill="{NUIT}" '
                  f'font-weight="{700 if ici else 400}">{k} · {n}</text>'
                  f'<text x="{x}" y="{y + 42}" text-anchor="middle" font-size="12.5" font-style="italic" font-family="Georgia,serif" '
                  f'fill="{GRIS_FONCE}">{SOUS_TITRES[k - 1] if k <= len(SOUS_TITRES) else ""}</text></a>')
    nav = (f'<g class="nv"><g class="cp"><path d="M14,0 L7,-6 L-12,-6 L-13,0 L-12,6 L7,6 Z" fill="#fff" stroke="{NUIT}" stroke-width="1.8"/>'
           f'<rect x="-9" y="-3" width="13" height="6" fill="{SARCELLE}"/><circle cx="7" cy="0" r="1.6" fill="{NUIT}"/></g>'
           f'<text y="-13" text-anchor="middle" font-size="10" font-family="Georgia,serif" letter-spacing="1.5" fill="{NUIT}">'
           f'MSC MERAVIGLIA</text></g>')
    svg = (f'<svg viewBox="0 0 1000 108" style="width:100%;display:block;overflow:visible">'
           f'<path d="{d}" fill="none" stroke="{NUIT}" stroke-width="1.3" stroke-dasharray="5 5"/>{ports}{nav}</svg>')
    aller = [] if de is None or de == numero else (
        segs[de - 1:numero - 1] if de < numero else [(f, g, c, e, a, b, x, y) for x, y, a, b, c, e, f, g in reversed(segs[numero - 1:de - 1])])
    d_aller = " ".join((f"M{x},{y} " if j == 0 else "") + f"C{a},{b} {c},{e} {f},{g}" for j, (x, y, a, b, c, e, f, g) in enumerate(aller))
    js = f"""(function(){{const r=document.getElementById("{i}");if(!r)return;const nv=r.querySelector(".nv"),cp=r.querySelector(".cp");
if(!nv)return;const X={X[numero - 1]},Y={Y[numero - 1]},D={json.dumps(d_aller)};
function pose(x,y,a,g){{nv.setAttribute("transform","translate("+x+","+(y-4)+")");
 cp.setAttribute("transform",g?"rotate("+(a-180)+") scale(-1,1)":"rotate("+a+")");}}
const reduit=window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches;
if(!D||reduit){{pose(X,Y,0,false);return;}}
const sv=r.querySelector(".voy svg");sv.insertAdjacentHTML("beforeend",'<path class="aller" fill="none" d="'+D+'"/>');
const p=sv.querySelector("path.aller");const L=p.getTotalLength(),t0=performance.now(),T=Math.min(2600,700+L*2.2);
(function pas(t){{if(!r.isConnected)return;const u=Math.min(1,(t-t0)/T),e=u<.5?2*u*u:1-Math.pow(-2*u+2,2)/2;
 const a=p.getPointAtLength(e*L),b=p.getPointAtLength(Math.min(L,e*L+1)),ang=Math.atan2(b.y-a.y,b.x-a.x)*180/Math.PI;
 const g=Math.abs(ang)>90;pose(a.x,a.y,u<1?(g?ang:ang):0,g&&u<1);if(u<1)requestAnimationFrame(pas);else pose(X,Y,0,false);}})(t0);}})();"""
    return svg, js


def bandeau(numero: int, nom: str, noms: list[str], hs_m: float, texte_mer: str,
            liens: list[str] | None = None, de: int | None = None, graphe_ok: bool | None = None) -> None:
    """Titre de carte marine (D-E6-22) : échelle graduée des 5 chapitres (comme l'échelle d'une carte),
    rose des vents, nom du chapitre en capitales espacées, cartouche ; houle dessinée en lignes d'encre
    dont la hauteur suit hs_m (illustration ; le chiffre écrit est le vrai)."""
    a = min(14.0, 1.5 + 1.7 * max(float(hs_m), 0.0))           # amplitude dessinée (px), bornée
    vitesse = max(6.0, 18.0 - 1.2 * float(hs_m))              # mer forte : houle plus rapide
    i = _id()
    route_svg, route_js = _route_voyage(i, numero, noms, liens or ["#"] * len(noms), de)
    etat_graphe = ("" if graphe_ok is None else
                   f'<br><span>graph</span> {"● connected" if graphe_ok else "○ offline (result files)"}')
    vagues = (f'<svg class="w3" viewBox="0 0 1600 40" preserveAspectRatio="none"><path d="{_vague(a * 0.5, 170, 14)}" fill="none" stroke="{NUIT}" stroke-width=".6" stroke-dasharray="3 3"/></svg>'
              f'<svg class="w1" viewBox="0 0 1600 40" preserveAspectRatio="none"><path d="{_vague(a * 0.75, 230, 22)}" fill="none" stroke="{NUIT}" stroke-width=".8"/></svg>'
              f'<svg class="w2" viewBox="0 0 1600 40" preserveAspectRatio="none"><path d="{_vague(a, 340, 29)}" fill="none" stroke="{VAGUE}" stroke-width="1.2"/></svg>')
    _html(f"""
<style>
#{i} {{ font-family: Georgia, "Source Serif Pro", serif; color:{NUIT}; }}
#{i} .voy {{ margin:0 0 6px 0; min-height:96px; }}
#{i} .voy a.pt {{ cursor:pointer; }}
#{i} .voy a.pt:hover circle {{ fill:{SARCELLE}; }}
#{i} .voy a.pt:hover text {{ text-decoration:underline; }}
#{i} .seg {{ flex:1; }}
#{i} .seg i {{ display:block; height:7px; border:1px solid {NUIT}; border-right:none; background:#fff; }}
#{i} .seg:last-child i {{ border-right:1px solid {NUIT}; }}
#{i} .seg.fait i {{ background:{NUIT}; }}
#{i} .seg.ici i {{ background:repeating-linear-gradient(90deg,{NUIT} 0 6px,#fff 6px 12px); }}
#{i} .seg span {{ display:block; font-size:11px; font-variant:small-caps; letter-spacing:.08em; color:{GRIS_FONCE};
                 padding-top:2px; }}
#{i} .seg.ici span {{ color:{NUIT}; font-weight:700; }}
#{i} .tb {{ position:relative; display:grid; grid-template-columns:72px 1fr auto; align-items:center; gap:14px;
           border-top:1.5px solid {NUIT}; border-bottom:.5px solid {NUIT}; padding:8px 0 34px 0; overflow:hidden; }}
#{i} .nm {{ text-align:center; }}
#{i} .nm b {{ font-weight:400; font-size:30px; letter-spacing:.32em; display:block; line-height:1.1; }}
#{i} .nm em {{ font-size:13px; color:{GRIS_FONCE}; }}
#{i} .car {{ border:.5px solid {NUIT}; outline:.5px solid {NUIT}; outline-offset:2px; background:#fff;
            font-size:11.5px; line-height:1.45; padding:4px 10px; margin-right:4px; z-index:2; }}
#{i} .car span {{ font-variant:small-caps; letter-spacing:.06em; color:{GRIS_FONCE}; }}
#{i} .vg {{ position:absolute; left:0; right:0; bottom:0; height:30px; overflow:hidden; }}
#{i} .vg svg {{ position:absolute; left:0; bottom:0; width:200%; height:30px; }}
#{i} .w1 {{ animation:{i}mv {vitesse:.1f}s linear infinite; }}
#{i} .w2 {{ animation:{i}mv {vitesse * 0.7:.1f}s linear infinite reverse; }}
#{i} .w3 {{ animation:{i}mv {vitesse * 1.5:.1f}s linear infinite; }}
@keyframes {i}mv {{ from {{ transform:translateX(0) }} to {{ transform:translateX(-50%) }} }}
@media (prefers-reduced-motion: reduce) {{ #{i} .w1, #{i} .w2, #{i} .w3 {{ animation:none; }} }}
</style>
<div id="{i}">
  <div class="voy"></div>
  <div class="tb">
    <div class="rose"></div>
    <div class="nm"><b>{nom.upper()}</b><em>Chapter {numero} of {len(noms)}</em></div>
    <div class="car"><span>chart</span> {numero}/{len(noms)} · <span>datum</span> UTC<br>{texte_mer}{etat_graphe}</div>
    <div class="vg"></div>
  </div>
</div>
<script>{_injecte(i, {".vg": vagues, ".rose": _rose(), ".voy": route_svg})}
{route_js}</script>""")


# --------------------------------------------------------------------------- gros chiffre (et voyant)

_JS_DEFILE = """
(function(){const r=document.getElementById("%(id)s");if(!r)return;const e=r.querySelector(".val");
const v=%(v)s,d=%(d)s,p=%(p)s,s=%(s)s;
const f=x=>p+x.toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d})+s;
if(window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches){e.textContent=f(v);return;}
const t0=performance.now(),D=1000;function pas(t){if(!e.isConnected)return;let k=Math.min(1,(t-t0)/D);
k=1-Math.pow(1-k,3);e.textContent=f(v*k);if(k<1)requestAnimationFrame(pas);else e.textContent=f(v);}
e.textContent=f(0);requestAnimationFrame(pas);})();
"""


def gros_chiffre(valeur: float, libelle: str, petite: str = "", decimales: int = 0, prefixe: str = "",
                 suffixe: str = "", drapeau: str | None = None, mot_drapeau: str = "") -> None:
    """UN chiffre, très grand, qui défile de 0 à sa valeur ; libellé dessous ; petite ligne grise.
    drapeau « red » : voyant rouge qui clignote, avec le mot écrit (lisible en noir et blanc)."""
    i = _id()
    final = prefixe + nb(float(valeur), decimales) + suffixe
    voyant = ""
    if drapeau:
        coul = ROUGE if drapeau == "red" else SARCELLE
        voyant = (f'<div class="fl {drapeau}"><span class="dot" style="background:{coul}"></span>'
                  f'<b style="color:{coul}">{mot_drapeau or ("RED FLAG" if drapeau == "red" else "GREEN FLAG")}</b></div>')
    _html(f"""
<style>
#{i} {{ text-align:center; margin:.2rem 0 .4rem 0; }}
#{i} .fl {{ display:inline-flex; align-items:center; gap:8px; font:15px Georgia,serif; font-variant:small-caps;
           letter-spacing:.16em; padding:2px 12px; border:1.5px solid; outline:.5px solid; outline-offset:2px;
           margin-bottom:8px; background:#fff; }}
#{i} .fl.red {{ border-color:{ROUGE}; outline-color:{ROUGE}; }} #{i} .fl.green {{ border-color:{SARCELLE}; outline-color:{SARCELLE}; }}
#{i} .dot {{ width:14px; height:14px; border-radius:50%; display:inline-block; }}
#{i} .fl.red .dot {{ animation:{i}bl 1.1s ease-in-out infinite; }}
@keyframes {i}bl {{ 0%,100% {{ opacity:1 }} 50% {{ opacity:.15 }} }}
@media (prefers-reduced-motion: reduce) {{ #{i} .dot {{ animation:none !important; }} }}
#{i} .val {{ font:italic 400 66px/1.05 Georgia,"Source Serif Pro",serif; color:{NUIT};
            font-variant-numeric:tabular-nums; }}
#{i} .lib {{ font:15px/1.4 Georgia,serif; color:{NOIR}; font-variant:small-caps; letter-spacing:.14em;
            border-top:.5px solid {NUIT}; display:inline-block; padding:2px 18px 0 18px; margin-top:2px; }}
#{i} .pt {{ font:italic 15px/1.5 Georgia,serif; color:{GRIS_FONCE}; margin-top:4px; }}
</style>
<div id="{i}">{voyant}<div class="val">{final}</div><div class="lib">{libelle}</div>
<div class="pt">{petite}</div></div>
<script>{_JS_DEFILE % dict(id=i, v=float(valeur), d=int(decimales), p=json.dumps(prefixe), s=json.dumps(suffixe))}</script>""")


# --------------------------------------------------------------------------- jauge à aiguille

def jauge(valeur_m: float, limite_m: float, titre: str, maxi: float = 10.0) -> None:
    """Jauge demi-cercle de 0 à maxi (m) : zone rouge au-delà de la limite, aiguille animée.
    Lisible en noir et blanc : la zone au-delà de la limite est aussi hachurée et le verdict écrit."""
    i = _id()
    v = max(0.0, min(float(valeur_m), maxi))

    def point(x, r=90):
        t = math.pi * (1 - x / maxi)
        return 110 + r * math.cos(t), 115 - r * math.sin(t)

    (x0, y0), (x1, y1) = point(limite_m), point(maxi)
    angle = -90 + 180 * v / maxi
    verdict = "ABOVE THE LIMIT" if valeur_m > limite_m else "BELOW THE LIMIT"
    coul = ROUGE if valeur_m > limite_m else SARCELLE
    graduations = "".join(
        f'<text x="{point(k, 104)[0]:.0f}" y="{point(k, 104)[1] + 4:.0f}" text-anchor="middle" '
        f'font-size="10" font-family="Georgia,serif" fill="{GRIS_FONCE}">{k}</text>' for k in range(0, int(maxi) + 1, 2))
    dessin = f"""<svg viewBox="0 0 220 150" style="width:100%;max-width:330px">
 <defs><pattern id="{i}h" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
  <rect width="6" height="6" fill="{ROUGE}"/><line x1="0" y1="0" x2="0" y2="6" stroke="#fff" stroke-width="2"/></pattern></defs>
 <path d="M20 115 A90 90 0 0 1 200 115" fill="none" stroke="#c9d9c4" stroke-width="16"/>
 <path d="M{x0:.1f} {y0:.1f} A90 90 0 0 1 {x1:.1f} {y1:.1f}" fill="none" stroke="url(#{i}h)" stroke-width="16"/>
 {graduations}
 <g class="ai" style="transform-origin:110px 115px;transform:rotate({angle:.1f}deg);transition:transform 1.3s cubic-bezier(.3,1.35,.5,1)">
  <line x1="110" y1="115" x2="110" y2="34" stroke="{NOIR}" stroke-width="3.5" stroke-linecap="round"/></g>
 <circle cx="110" cy="115" r="7" fill="{NOIR}"/>
 <text x="110" y="142" text-anchor="middle" font-size="20" font-style="italic" font-family="Georgia,serif" fill="{NUIT}">{nb(valeur_m, 1)} m</text>
</svg>"""
    _html(f"""
<div id="{i}" style="text-align:center;font-family:Georgia,serif">
<div style="font:13px Georgia,serif;letter-spacing:.1em;color:{GRIS_FONCE};font-variant:small-caps">{titre}</div>
<div class="g"></div>
<div style="font:14px Georgia,serif;font-variant:small-caps;letter-spacing:.12em;color:{coul}">{verdict.lower()} ({nb(limite_m, 1)} m)</div>
</div>
<script>{_injecte(i, {".g": dessin})}
(function(){{const r=document.getElementById("{i}");if(!r)return;const g=r.querySelector(".ai");
if(window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches)return;
g.style.transition="none";g.style.transform="rotate(-90deg)";
requestAnimationFrame(()=>requestAnimationFrame(()=>{{g.style.transition="transform 1.3s cubic-bezier(.3,1.35,.5,1)";
g.style.transform="rotate({angle:.1f}deg)";}}));}})();</script>""")


# --------------------------------------------------------------------------- la boucle et le petit navire

def _horaire(depart: str = "2026-06-04") -> pd.DataFrame:
    h = pd.read_csv(RACINE / "data" / "horaire_publie_utc.csv")
    return h[h.depart_croisiere == depart].sort_values("seq").reset_index(drop=True)


def carte_boucle(duree_s: float = 20.0, hauteur_px: int = 470) -> None:
    """Carte de la boucle (vraie côte, vraies routes) ; le navire suit l'horaire publié en UTC.

    Les 158 h de la boucle (110 h en mer, 48 h à quai) durent duree_s secondes ; à quai, le navire
    s'arrête et l'horloge l'écrit. La position en mer avance proportionnellement à la distance."""
    i = _id()
    pr = carte.Projection()
    h = _horaire()
    t0 = pd.Timestamp(h.depart_utc.iloc[0])
    tr = carte.troncons()
    pts_ports = carte.ports().set_index("id")
    segments = []                                      # un segment par tronçon : début, fin (h), points
    for k in range(1, len(h)):
        dep = (pd.Timestamp(h.depart_utc.iloc[k - 1]) - t0).total_seconds() / 3600
        arr = (pd.Timestamp(h.arrivee_utc.iloc[k]) - t0).total_seconds() / 3600
        ligne = tr[(tr.from_id == h.port_id.iloc[k - 1]) & (tr.to_id == h.port_id.iloc[k])].iloc[0]
        pts = [pr(lon, lat) for lat, lon in ligne.points]
        segments.append({"t0": dep, "t1": arr, "de": nom_port(ligne.from_id), "vers": nom_port(ligne.to_id),
                         "pts": [[round(x, 1), round(y, 1)] for x, y in pts], "nom": ligne.troncon})
    total = segments[-1]["t1"]
    routes = "".join(
        f'<polyline points="{" ".join(f"{x},{y}" for x, y in s["pts"])}" fill="none" stroke="{GRIS}" '
        f'stroke-width="3" stroke-dasharray="2 4" stroke-linecap="round"/>' for s in segments)
    etiquettes_t = ""
    for s in segments:
        x, y = s["pts"][len(s["pts"]) // 2]
        etiquettes_t += (f'<text x="{x + 6:.0f}" y="{y - 6:.0f}" font-size="11" font-family="Consolas,monospace" '
                         f'fill="{GRIS_FONCE}">{s["nom"]}</text>')
    marques = ""
    for pid in dict.fromkeys(h.port_id):
        x, y = pr(float(pts_ports.loc[pid, "lon"]), float(pts_ports.loc[pid, "lat"]))
        decal = {"TNLGN": (8, 18), "ESBCN": (8, 22), "FRMRS": (8, 20), "ITLIV": (10, 14), "ITNAP": (10, 18),
                 "ITPMO": (6, 20)}.get(pid, (8, 16))
        ancre = "end" if decal[0] < 0 else "start"
        marques += (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="#fff" stroke="{NOIR}" stroke-width="2"/>'
                    f'<text x="{x + decal[0]:.0f}" y="{y + decal[1]:.0f}" text-anchor="{ancre}" font-size="14" '
                    f'font-family="Georgia,serif" fill="{NOIR}">{nom_port(pid)}</text>')
    debut = (segments[0]["pts"][0])
    dessin = f"""<svg viewBox="0 0 {pr.largeur:.0f} {pr.hauteur:.0f}" style="width:100%;max-height:{hauteur_px}px;display:block;background:{MER};border:1.5px solid {NUIT};outline:.5px solid {NUIT};outline-offset:3px">
 <path d="{carte.terre_svg(pr)}" fill="#efe4c8" stroke="{GRIS}" stroke-width="0.7" fill-rule="evenodd"/>
 {routes}
 <path class="fait" d="" fill="none" stroke="{SARCELLE}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
 {etiquettes_t}{marques}
 <g class="nav" transform="translate({debut[0]},{debut[1]})">
  <g class="cap"><path d="M13,0 L6,-5.5 L-11,-5.5 L-12,0 L-11,5.5 L6,5.5 Z" fill="#fff" stroke="{NUIT}" stroke-width="1.8"/>
  <rect x="-8" y="-3" width="11" height="6" fill="{SARCELLE}"/><circle cx="6" cy="0" r="1.5" fill="{NUIT}"/></g></g>
</svg>"""
    _html(f"""
<div id="{i}" style="position:relative">
<div class="c"></div>
<div class="hor" style="position:absolute;left:12px;top:12px;background:#fff;color:{NUIT};padding:4px 10px;
 border:.5px solid {NUIT};outline:.5px solid {NUIT};outline-offset:2px;font:13px Georgia,serif;letter-spacing:.05em">DAY 1 · THU 04 JUN 17:00 UTC<br>
 <span style="color:{SARCELLE};font-style:italic">LEAVING LA GOULETTE</span></div>
</div>
<script>{_injecte(i, {".c": dessin})}
(function(){{
const r=document.getElementById("{i}");if(!r)return;
const S={json.dumps(segments)},T={total:.4f},D={duree_s * 1000:.0f},T0=Date.parse("{t0.strftime('%Y-%m-%dT%H:%M:00Z')}");
const nav=r.querySelector(".nav"),cap=r.querySelector(".cap"),fait=r.querySelector(".fait"),hor=r.querySelector(".hor");
const J=["SUN","MON","TUE","WED","THU","FRI","SAT"],M=["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"];
for(const s of S){{let c=[0];for(let k=1;k<s.pts.length;k++){{const a=s.pts[k-1],b=s.pts[k];c.push(c[k-1]+Math.hypot(b[0]-a[0],b[1]-a[1]));}}s.cum=c;s.L=c[c.length-1];}}
const p2=n=>String(n).padStart(2,"0");
function horloge(h,etat){{const d=new Date(T0+h*3600e3);const jour=Math.floor((Date.UTC(d.getUTCFullYear(),d.getUTCMonth(),d.getUTCDate())-Date.UTC(new Date(T0).getUTCFullYear(),new Date(T0).getUTCMonth(),new Date(T0).getUTCDate()))/864e5)+1;
hor.innerHTML="DAY "+jour+" · "+J[d.getUTCDay()]+" "+p2(d.getUTCDate())+" "+M[d.getUTCMonth()]+" "+p2(d.getUTCHours())+":"+p2(d.getUTCMinutes())+" UTC\\u003cbr\\u003e\\u003cspan style='color:{SARCELLE};font-style:italic'\\u003e"+etat+"\\u003c/span\\u003e";}}
function position(h){{let trace=[];for(const s of S){{if(h<s.t0){{return {{p:s.pts[0],a:null,trace:trace,etat:"IN PORT · "+s.de.toUpperCase()}};}}
 if(h<=s.t1){{const f=(h-s.t0)/(s.t1-s.t0),L=f*s.L;let k=1;while(k<s.cum.length-1&&s.cum[k]<L)k++;
  const a=s.pts[k-1],b=s.pts[k],g=(L-s.cum[k-1])/Math.max(1e-9,s.cum[k]-s.cum[k-1]);
  const p=[a[0]+g*(b[0]-a[0]),a[1]+g*(b[1]-a[1])];trace=trace.concat(s.pts.slice(0,k),[p]);
  return {{p:p,a:Math.atan2(b[1]-a[1],b[0]-a[0])*180/Math.PI,trace:trace,etat:"AT SEA → "+s.vers.toUpperCase()}};}}
 trace=trace.concat(s.pts);}}
 const z=S[S.length-1];return {{p:z.pts[z.pts.length-1],a:null,trace:trace,etat:"BACK IN "+z.vers.toUpperCase()}};}}
let angle=0;function dessine(h){{const q=position(h);if(q.a!==null)angle=q.a;
 nav.setAttribute("transform","translate("+q.p[0]+","+q.p[1]+")");cap.setAttribute("transform","rotate("+angle+")");
 fait.setAttribute("d",q.trace.length?"M"+q.trace.map(p=>p[0]+","+p[1]).join(" L"):"");horloge(h,q.etat);}}
if(window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches){{dessine(0);return;}}
const t0=performance.now();function pas(t){{if(!r.isConnected)return;const h=(((t-t0)%(D+1500))/D)*T;dessine(Math.min(h,T));requestAnimationFrame(pas);}}
requestAnimationFrame(pas);}})();</script>""")


# --------------------------------------------------------------------------- silhouette (si pas de photo)

def silhouette(legende: str) -> None:
    """Silhouette de paquebot vue de côté, dessinée ici (sans logo ni marque), sur une mer qui ondule.
    Remplace la photo tant que app/assets/meraviglia.jpg n'existe pas."""
    i = _id()
    hublots = "".join(f'<rect x="{x}" y="{y}" width="5" height="3" fill="{NUIT}"/>'
                      for y in (88, 98) for x in range(70, 400, 11))
    balcons = "".join(f'<line x1="{x}" y1="56" x2="{x}" y2="80" stroke="#9fb3c6" stroke-width="1"/>'
                      for x in range(120, 380, 9))
    dessin = f"""<svg viewBox="0 0 480 170" style="width:100%;display:block;background:{MER};border:1.5px solid {NUIT};outline:.5px solid {NUIT};outline-offset:3px">
 <rect x="0" y="128" width="480" height="42" fill="#cfe1ec"/>
 <path d="M30 108 L450 108 L428 132 L60 132 Z" fill="{NUIT}"/>
 <path d="M44 84 L440 84 L450 108 L30 108 Z" fill="#fff" stroke="{NUIT}" stroke-width="1.5"/>
 {hublots}
 <path d="M100 52 L405 52 L425 84 L80 84 Z" fill="#fff" stroke="{NUIT}" stroke-width="1.5"/>
 {balcons}
 <path d="M150 32 L360 32 L372 52 L140 52 Z" fill="#fff" stroke="{NUIT}" stroke-width="1.5"/>
 <rect x="165" y="38" width="180" height="6" fill="{SARCELLE}"/>
 <path d="M300 10 L330 10 L336 32 L294 32 Z" fill="{NUIT}"/>
 <rect x="296" y="16" width="38" height="4" fill="{SARCELLE}"/>
 <path class="vg" d="M0 132 Q20 126 40 132 T80 132 T120 132 T160 132 T200 132 T240 132 T280 132 T320 132 T360 132 T400 132 T440 132 T480 132 T520 132 T560 132 T600 132 T640 132 T680 132 T720 132 T760 132 T800 132 T840 132 T880 132 T920 132 T960 132"
  fill="none" stroke="{VAGUE}" stroke-width="2"/>
</svg>"""
    _html(f"""
<style>#{i} .vg {{ animation:{i}mv 6s linear infinite; }}
@keyframes {i}mv {{ from {{ transform:translateX(0) }} to {{ transform:translateX(-480px) }} }}
@media (prefers-reduced-motion: reduce) {{ #{i} .vg {{ animation:none; }} }}</style>
<div id="{i}"><div class="c"></div>
{f'<div style="font:italic 13px Georgia,serif;color:{GRIS_FONCE};margin-top:4px">{legende}</div>' if legende else ""}</div>
<script>{_injecte(i, {".c": dessin})}</script>""")


# --------------------------------------------------------------------------- carte de la tempête (Red flag)

def _couleur_mer(v: float, vmax: float = 8.0) -> str:
    """Couleur de l'échelle « état de la mer » (ECHELLE_MER) pour v mètres, interpolée."""
    from app.commun import ECHELLE_MER
    x = min(max(v / vmax, 0.0), 1.0)
    for (x0, c0), (x1, c1) in zip(ECHELLE_MER, ECHELLE_MER[1:]):
        if x <= x1:
            g = (x - x0) / max(x1 - x0, 1e-9)
            a, b = [int(c0[k:k + 2], 16) for k in (1, 3, 5)], [int(c1[k:k + 2], 16) for k in (1, 3, 5)]
            return "#" + "".join(f"{round(p + g * (q - p)):02x}" for p, q in zip(a, b))
    return ECHELLE_MER[-1][1]


def carte_tempete(G, hs: dict | None, hs_max: float, sure: list | None, directe: list | None,
                  ports: list, fermes: set, origine: str | None, depart: str, duree_s: float = 11.0,
                  pas_deg: float = 0.5, hauteur_px: int = 520) -> None:
    """Carte marine de la tempête (D-E6-22) : cases de 0,5° colorées par la houle à l'heure de passage,
    croix sur les cases au-delà de la limite, ports fermés barrés, route directe en pointillé,
    route sûre en sarcelle ; un petit navire suit la route sûre. Sans route sûre, il attend au port
    d'origine et la carte l'écrit. Mêmes données que la figure Plotly qu'elle remplace (E6)."""
    from app.commun import MAGENTA, PAPIER
    i = _id()
    mer = [(n, a) for n, a in G.nodes(data=True) if a.get("type") != "port"]
    lons = [a["lon"] for _, a in mer]
    lats = [a["lat"] for _, a in mer]
    cadre = (min(lons) - 0.4, max(lons) + 0.4, min(lats) - 0.4, max(lats) + 0.4)
    pr = carte.Projection(cadre, largeur=900.0)
    W, H = pr.largeur, pr.hauteur
    dx, dy = pas_deg * pr.kx, pas_deg * pr.ky
    cases, croix = [], []
    for n, a in mer:
        v = None if hs is None else hs.get(n)
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        x, y = pr(a["lon"], a["lat"])
        cases.append(f'<rect x="{x - dx / 2:.1f}" y="{y - dy / 2:.1f}" width="{dx + .3:.1f}" height="{dy + .3:.1f}" '
                     f'fill="{_couleur_mer(float(v))}"><title>{a["lat"]:.1f}° N, {a["lon"]:.1f}° E · waves '
                     f'{float(v):.1f} m</title></rect>')
        if float(v) > hs_max:
            e = min(dx, dy) * 0.22
            croix.append(f'<path d="M{x - e:.1f},{y - e:.1f} L{x + e:.1f},{y + e:.1f} M{x - e:.1f},{y + e:.1f} '
                         f'L{x + e:.1f},{y - e:.1f}" stroke="#fff" stroke-width="1.4"/>')
    poly = lambda pts: " ".join(f"{pr(lon, lat)[0]:.1f},{pr(lon, lat)[1]:.1f}" for lat, lon in pts)
    routes = ""
    if directe:
        routes += f'<polyline points="{poly(directe)}" fill="none" stroke="{NOIR}" stroke-width="1.6" stroke-dasharray="2 5" stroke-linecap="round"/>'
    pts_sure = [[round(pr(lon, lat)[0], 1), round(pr(lon, lat)[1], 1)] for lat, lon in (sure or [])]
    if sure:
        routes += (f'<polyline points="{poly(sure)}" fill="none" stroke="#fff" stroke-width="7" stroke-linejoin="round"/>'
                   f'<polyline points="{poly(sure)}" fill="none" stroke="{SARCELLE}" stroke-width="3.5" stroke-linejoin="round"/>')
    marques, poses = "", []                      # poses : boîtes des étiquettes déjà placées
    for p in sorted((p for p in ports if p in G), key=lambda p: -G.nodes[p]["lat"]):
        x, y = pr(G.nodes[p]["lon"], G.nodes[p]["lat"])
        ferme = p in fermes
        texte = f"{nom_port(p)} · closed" if ferme else nom_port(p)
        lg = 7.2 * len(texte)
        ty = y - 6
        for _ in range(6):                        # on descend l'étiquette tant qu'elle en touche une autre
            if not any(abs(ty - py) < 14 and x + 10 < px + pl and px < x + 10 + lg for px, py, pl in poses):
                break
            ty += 14
        poses.append((x + 10, ty, lg))
        if ferme:
            marques += (f'<path d="M{x - 7:.1f},{y - 7:.1f} L{x + 7:.1f},{y + 7:.1f} M{x - 7:.1f},{y + 7:.1f} L{x + 7:.1f},{y - 7:.1f}" '
                        f'stroke="{ROUGE}" stroke-width="3"/>')
        else:
            marques += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#fff" stroke="{NOIR}" stroke-width="1.8"/>'
        PETITES_CAPS = 'font-variant="small-caps" letter-spacing="1"'      # Python 3.11 : pas de barre oblique inverse dans un f-string
        marques += (f'<text x="{x + 10:.0f}" y="{ty:.0f}" font-size="{13 if ferme else 12.5}" font-family="Georgia,serif" '
                    f'fill="{ROUGE if ferme else NOIR}" paint-order="stroke" stroke="#fff" stroke-width="3" '
                    f'{PETITES_CAPS if ferme else ""}>{texte}</text>')
    # cadre gradué en degrés (comme le bord d'une carte) et échelle de 60 milles (1° de latitude)
    grad = ""
    for lon in range(math.ceil(cadre[0]), math.floor(cadre[1]) + 1):
        x, _ = pr(lon, cadre[3])
        grad += (f'<line x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="8" stroke="{NUIT}"/>'
                 f'<text x="{x + 3:.1f}" y="18" font-size="10" font-family="Georgia,serif" fill="{NUIT}">{lon}°E</text>')
    for lat in range(math.ceil(cadre[2]), math.floor(cadre[3]) + 1):
        _, y = pr(cadre[0], lat)
        grad += (f'<line x1="0" y1="{y:.1f}" x2="8" y2="{y:.1f}" stroke="{NUIT}"/>'
                 f'<text x="11" y="{y - 3:.1f}" font-size="10" font-family="Georgia,serif" fill="{NUIT}">{lat}°N</text>')
    l60 = pr.ky
    echelle = (f'<g transform="translate(18,{H - 44:.0f})"><rect x="-6" y="-16" width="{max(l60, 150) + 140:.0f}" height="38" fill="#fff" '
               f'stroke="{NUIT}" stroke-width=".5"/>'
               + "".join(f'<rect x="{k * 22}" y="-8" width="22" height="7" fill="{_couleur_mer(k * 2 + 1)}" stroke="{NUIT}" stroke-width=".4"/>'
                         for k in range(4))
               + "".join(f'<text x="{k * 22}" y="9" font-size="9" font-family="Georgia,serif" fill="{NUIT}" text-anchor="middle">{k * 2}</text>'
                         for k in range(5))
               + f'<text x="0" y="-10" font-size="9.5" font-family="Georgia,serif" font-style="italic" fill="{NUIT}">waves (m)</text>'
               + f'<line x1="110" y1="-4" x2="{110 + l60:.1f}" y2="-4" stroke="{NUIT}" stroke-width="3" stroke-dasharray="{l60 / 3:.1f} {l60 / 3:.1f}"/>'
               + f'<line x1="110" y1="-4" x2="{110 + l60:.1f}" y2="-4" stroke="{NUIT}" stroke-width=".5"/>'
               + f'<text x="110" y="9" font-size="9" font-family="Georgia,serif" fill="{NUIT}">0</text>'
               + f'<text x="{110 + l60:.1f}" y="9" font-size="9" font-family="Georgia,serif" fill="{NUIT}" text-anchor="middle">60 nm</text></g>')
    x0 = y0 = None
    if origine and origine in G:
        x0, y0 = pr(G.nodes[origine]["lon"], G.nodes[origine]["lat"])
    debut = pts_sure[0] if pts_sure else ([round(x0, 1), round(y0, 1)] if x0 is not None else [W / 2, H / 2])
    etat = (f"SAFE ROUTE · LEAVES {depart} UTC" if pts_sure else
            f"NO SAFE ROUTE · WAITING IN {nom_port(origine).upper() if origine else 'PORT'}")
    dessin = f"""<svg viewBox="0 0 {W:.0f} {H:.0f}" style="width:100%;max-height:{hauteur_px}px;display:block;background:{MER};
 border:1.5px solid {NUIT};outline:.5px solid {NUIT};outline-offset:3px">
 {''.join(cases)}
 <path d="{carte.terre_svg(pr)}" fill="{SABLE}" stroke="{GRIS_FONCE}" stroke-width=".7" fill-rule="evenodd"/>
 {''.join(croix)}{routes}{marques}{grad}{echelle}
 <g class="nav" transform="translate({debut[0]},{debut[1]})"><circle class="halo" r="11" fill="none" stroke="{MAGENTA}" stroke-width="1.5" opacity="0"/>
  <g class="cap"><path d="M13,0 L6,-5.5 L-11,-5.5 L-12,0 L-11,5.5 L6,5.5 Z" fill="#fff" stroke="{NUIT}" stroke-width="1.8"/>
  <rect x="-8" y="-3" width="11" height="6" fill="{SARCELLE}"/><circle cx="6" cy="0" r="1.5" fill="{NUIT}"/></g></g>
</svg>"""
    _html(f"""
<div id="{i}" style="position:relative">
<div class="c"></div>
<div style="position:absolute;right:14px;top:12px;background:#fff;border:.5px solid {NUIT};outline:.5px solid {NUIT};outline-offset:2px;
 padding:4px 10px;font:12px Georgia,serif;color:{NUIT};letter-spacing:.06em">{etat}</div>
</div>
<script>{_injecte(i, {".c": dessin})}
(function(){{
const r=document.getElementById("{i}");if(!r)return;const P={json.dumps(pts_sure)},D={duree_s * 1000:.0f};
const nav=r.querySelector(".nav"),cap=r.querySelector(".cap"),halo=r.querySelector(".halo");
if(!nav)return;const reduit=window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches;
if(P.length<2){{if(reduit)return;const t0=performance.now();(function pas(t){{if(!r.isConnected)return;
 halo.setAttribute("opacity",(0.5+0.5*Math.sin((t-t0)/300)).toFixed(2));requestAnimationFrame(pas);}})(t0);return;}}
let c=[0];for(let k=1;k<P.length;k++)c.push(c[k-1]+Math.hypot(P[k][0]-P[k-1][0],P[k][1]-P[k-1][1]));const L=c[c.length-1];
function pose(f){{const l=f*L;let k=1;while(k<c.length-1&&c[k]<l)k++;const a=P[k-1],b=P[k],g=(l-c[k-1])/Math.max(1e-9,c[k]-c[k-1]);
 nav.setAttribute("transform","translate("+(a[0]+g*(b[0]-a[0]))+","+(a[1]+g*(b[1]-a[1]))+")");
 cap.setAttribute("transform","rotate("+(Math.atan2(b[1]-a[1],b[0]-a[0])*180/Math.PI)+")");}}
if(reduit){{pose(0);return;}}
const t0=performance.now();(function pas(t){{if(!r.isConnected)return;const u=((t-t0)%(D+1800))/D;pose(Math.min(u,1));requestAnimationFrame(pas);}})(t0);
}})();</script>""")
