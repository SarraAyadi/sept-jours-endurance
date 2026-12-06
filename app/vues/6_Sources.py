"""Annexe « Sources » (D-E6-31) : tout ce qui a servi, cliquable, pour vérifier chaque chiffre.

Hors de la route des 5 chapitres (choix de Sarra, 28/11/2026) : on y arrive par le lien « Sources » sous la
route du voyage et par le bas de chaque chapitre. Contenu : app/sources.py (repris de docs/BIBLIOGRAPHIE.md
et de data/SOURCES.md, mêmes identifiants). Pour chaque source : la référence et son lien, ce qu'on en a
repris, et les chapitres où elle sert (liens vers ces chapitres). Puis les fichiers de données du dépôt, avec
leur origine. Écran en anglais.
"""
from html import escape

import streamlit as st

from app import animations, commun
from app.commun import CHAPITRES
from app.sources import ORIGINES, PAGES, SECTIONS, SOURCES, ancre

commun.style()
ADRESSES = {n: (a or "garage") for n, _, _, a in CHAPITRES}

st.markdown('<div style="text-align:right;font-size:.9rem"><a class="cite" href="garage" target="_self">'
            '← back to the voyage</a></div>', unsafe_allow_html=True)
st.markdown('<div class="titre-histoire">Sources: every number can be checked.</div>', unsafe_allow_html=True)
n_par = {k: sum(1 for s in SOURCES.values() if s["section"] == k) for k, _, _ in SECTIONS}
commun.intro("<b>How to check a figure: follow the chain source → file → script → screen.</b> Each chapter ends "
             "with the sources it uses; click one to open it. Here you find them all, with what we took from each and "
             "where it shows, then where every data file comes from: downloaded (from which link), typed from a "
             "document, or computed by our scripts. Values marked (H) are assumptions: they have no source, and the "
             "tool says so. Every choice is dated in docs/DECISIONS.md.")
commun.tuiles([("Scientific articles", str(n_par["articles"]), "read, and what we took"),
               ("Data sources", str(n_par["donnees"]), "waves, routes, ship, timetable, fuel"),
               ("Port documents", str(n_par["ports"]), "cruise berths of 14 ports"),
               ("Rules and press", str(n_par["regles"] + n_par["harry"]), "regulations; Storm Harry"),
               ("Data files", str(sum(len(g[3]) for g in ORIGINES)), "downloaded, typed or computed")])
st.markdown('<div class="refs-sommaire">' + "".join(f'<a href="#s-{k}">{escape(titre)}</a>' for k, titre, _ in SECTIONS)
            + '<a href="#s-fichiers">Where the data comes from</a></div>', unsafe_allow_html=True)


def _chapitres(ou: dict, section: str = "") -> str:
    if not ou:
        texte = "the whole dashboard" if section == "outils" else "not used in the screens"
        return f'<span class="ou">{texte}</span>'
    return "".join(f'<a class="ch" href="{ADRESSES[n]}" target="_self">{n} · {PAGES[n]}</a>'
                   + (f'<br><span class="ou">{escape(u)}</span><br>' if u else "<br>") for n, u in sorted(ou.items()))


for cle, titre, phrase in SECTIONS:
    lignes = []
    for i, s in SOURCES.items():
        if s["section"] != cle:
            continue
        lien = (f'<a href="{escape(s["url"], quote=True)}" target="_blank" rel="noopener">{escape(s["titre"])} ↗</a>'
                if s.get("url") else escape(s["titre"]))
        meta = " · ".join(x for x in (s["auteurs"], s["annee"], s["lieu"]) if x)
        lu = f' · <i>{escape(s["date"])}</i>' if s.get("date") else ""
        lignes.append(f'<tr id="src-{i}"><td class="id">{i}</td><td style="width:40%"><div class="ref">{lien}</div>'
                      f'<div class="meta">{escape(meta)}{lu}</div></td><td style="width:34%">{escape(s["repris"])}</td>'
                      f'<td style="width:20%">{_chapitres(s["ou"], s["section"])}</td></tr>')
    st.markdown(f'<div class="refs-h" id="s-{cle}">{escape(titre)}</div><div class="refs-i">{escape(phrase)}</div>'
                f'<table class="refs"><tr><th></th><th>Reference</th><th>What we took</th><th>Where in the tool</th></tr>'
                + "".join(lignes) + "</table>", unsafe_allow_html=True)
    if cle == "articles":
        st.caption("Also screened, not open access, nothing taken: Liu et al. (2026, IEEE IoT Journal); Huang and "
                   "DeLaurentis (2025, AIAA); Jiang and Wang (2026, SPIE); Wang et al. (2026, RAITS); Jing et al. "
                   "(2025, AIAA).")
    if cle == "ports":
        st.caption("Two port documents are PDF files given by Sarra (Marseille, Tarragona), kept in docs/sources/ports/ "
                   "of the repository. Consulted but not used as a source: MedCruise sheets, cruise guide sites, "
                   "trade press.")

# ---- d'où viennent les données : trois groupes, la chaîne source -> fichier -> script -> écran
blocs = []
for _, titre_g, phrase_g, entrees in ORIGINES:
    li = []
    for e in entrees:
        de = (f'<a href="{escape(e["url"], quote=True)}" target="_blank" rel="noopener">{escape(e["de"])} ↗</a>'
              if e["url"] else escape(e["de"]))
        garde = ('<span class="garde">in the repository</span>' if e["garde"] else
                 f'<span class="pas">not kept</span> <span class="q">({escape(e["pourquoi"])})</span>')
        if e["garde"] and e["pourquoi"]:
            garde += f' <span class="q">({escape(e["pourquoi"])})</span>'
        ids = (", ".join(f'<a class="cite" href="#src-{i}">{i}</a>' for i in e["ids"])
               or ("<i>none, assumption (H)</i>" if "(H)" in e["de"] else "<i>all the files above</i>"))
        ch = "".join(f'<a class="ch" href="{ADRESSES[n]}" target="_self">{n} · {PAGES[n]}</a>' for n in e["pages"])
        li.append(f'<li id="{ancre(e)}"><code>{escape(e["fichiers"])}</code><br><span class="de">{de}</span> '
                  f'<span class="q">· {escape(e["date"])} · {escape(e["comment"])}</span><br>{garde} '
                  f'<span class="q">· sources</span> {ids} <span class="q">· shown in</span> {ch}</li>')
    blocs.append(f'<div class="g">{escape(titre_g)}</div><div class="gi">{escape(phrase_g)}</div>'
                 f'<ul>{"".join(li)}</ul>')
st.markdown('<div class="refs-h" id="s-fichiers">Where the data comes from</div><div class="refs-i">Downloaded, typed '
            'from a document, or computed by our scripts: for each file, from where, when, how, and whether we keep '
            f'it.</div><div class="origines">{"".join(blocs)}</div>', unsafe_allow_html=True)
# ---- arrivée depuis un chapitre (sources#ancre) : Streamlit dessine la page après son chargement, le navigateur
# ne trouve donc pas l'ancre ; on attend qu'elle existe, on y va, et on la souligne un instant (D-E6-31).
animations._html("""<script>(function(){
const h=decodeURIComponent((window.parent||window).location.hash||"").slice(1);if(!h)return;let n=0;
(function cherche(){const d=(window.parent||window).document,e=d.getElementById(h);
 if(e){e.scrollIntoView({block:"start"});e.style.transition="background 1.2s";e.style.background="#f3e6ec";
  setTimeout(()=>{e.style.background="";},1800);return;}
 if(++n<60)setTimeout(cherche,150);})();})();</script>""")
commun.source("app/sources.py, docs/BIBLIOGRAPHIE.md, data/SOURCES.md, docs/DECISIONS.md.")
