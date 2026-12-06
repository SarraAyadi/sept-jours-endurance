"""Socle commun du tableau de bord « mur des stands » (étapes E6 et E6 bis).

Ce module ne contient AUCUN modèle : il lit les sorties des étapes E3 à E5
(resultats/e3, resultats/e4, resultats/e5), le graphe Neo4j (requêtes Q1 à Q5, TRACE_SCENARIO)
et appelle les modèles déjà validés seulement quand le calcul est rapide (moins d'une seconde).
Ce qui est lent est préparé une fois par app/prechauffage.py (cache de Streamlit sur le disque).

E6 bis (D-E6-10 à D-E6-18) : l'écran est en anglais, avec des mots simples ; chaque page est un
chapitre d'une histoire (un titre, un gros chiffre, un ou deux visuels, un bloc « Details ») ;
couleurs sobres, toujours lisibles en noir et blanc ; animations dessinées sur la machine
(app/animations.py), sans aucun réseau. Le code reste commenté en français.
Toutes les heures sont en temps universel coordonné (UTC).
"""
from __future__ import annotations

import math
import re
import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:                      # « streamlit run app/streamlit_app.py » depuis la racine
    sys.path.insert(0, str(RACINE))

from src.config import charger_config  # noqa: E402
from src.models.schedule_audit import NOMS_PORTS  # noqa: E402

RES = RACINE / "resultats"

# --------------------------------------------------------------------------- palette (D-E6-13, D-E6-22)
# Style « carte marine » (D-E6-22) : papier de carte, encre bleu marine, magenta des cartes pour les
# notes. Chaque couleur qui porte un sens a une clarté différente (lisible en gris) ou un mot écrit.
NOIR, GRIS_FONCE, GRIS, GRIS_CLAIR, FOND = "#1c2733", "#4f5964", "#8c8f93", "#d6d3c8", "#ece8db"
NUIT, SARCELLE, AMBRE, ROUGE = "#16324f", "#2a6f73", "#c08100", "#b00020"
SABLE, MER, VAGUE_CLAIRE, VAGUE = "#efe4c8", "#e3eef4", "#b9d6ea", "#5d8fb3"
PAPIER, MAGENTA = "#f6f4ec", "#9b1d5a"                  # papier de carte ; magenta = notes et annotations
SERIF = 'Georgia, "Source Serif Pro", "Times New Roman", serif'
MARINE = NUIT                                         # nom gardé pour les graphiques existants
# Échelle « état de la mer » : sable (calme) -> sarcelle -> bleu nuit (forte), clarté décroissante.
ECHELLE_MER = [[0.0, "#f6f0dd"], [0.15, SABLE], [0.4, "#7fb3ad"], [0.7, SARCELLE], [1.0, NUIT]]

# --------------------------------------------------------------------------- chapitres (D-E6-12)
CHAPITRES = [  # (numéro, nom affiché, fichier, adresse)
    (1, "Garage", "vues/1_Garage.py", ""),
    (2, "Calendar", "vues/2_Calendrier.py", "calendar"),
    (3, "Tuning", "vues/3_Reglages.py", "tuning"),
    (4, "Red flag", "vues/4_Drapeau_rouge.py", "red-flag"),
    (5, "Briefing", "vues/5_Briefing.py", "briefing"),
]

# Noms anglais des 14 ports (UN/LOCODE). Les modèles écrivent en français (src/) : on traduit ici.
NOMS_EN = {"TNLGN": "La Goulette", "ITPMO": "Palermo", "ITNAP": "Naples", "ITLIV": "Livorno",
           "FRMRS": "Marseille", "ESBCN": "Barcelona", "MTMLA": "Valletta", "ITCAG": "Cagliari",
           "ITCVV": "Civitavecchia", "ITGOA": "Genoa", "FRTLN": "Toulon", "ESVLC": "Valencia",
           "ESTAR": "Tarragona", "ESPMI": "Palma"}

CSS = f"""
<style>
:root {{ --mono: Consolas, "Cascadia Mono", "Liberation Mono", "Courier New", monospace; --serif: {SERIF}; }}
/* ---- la page est une carte marine : papier, double filet et cadre gradué (D-E6-22) */
[data-testid="stApp"] {{ background: {PAPIER}; }}
[data-testid="stMainBlockContainer"] {{
  max-width: 1220px; margin-top: 1.2rem; margin-bottom: 1.5rem; padding: 2.2rem 2.6rem 2rem 2.6rem;
  border: 1.5px solid {NUIT}; outline: .5px solid {NUIT}; outline-offset: 5px;
  background:
    repeating-linear-gradient(90deg, {NUIT} 0 1px, transparent 1px 24px) top / 100% 7px no-repeat,
    repeating-linear-gradient(90deg, {NUIT} 0 1px, transparent 1px 24px) bottom / 100% 7px no-repeat,
    repeating-linear-gradient(0deg, {NUIT} 0 1px, transparent 1px 24px) left / 7px 100% no-repeat,
    repeating-linear-gradient(0deg, {NUIT} 0 1px, transparent 1px 24px) right / 7px 100% no-repeat,
    #fbfaf5; }}
[data-testid="stSidebar"] {{ background: {FOND}; border-right: .5px solid {NUIT}; }}
h1, h2, h3 {{ color: {NUIT}; font-family: var(--serif); font-weight: 400; }}
.titre-histoire {{ font-family: var(--serif); font-style: italic; color: {NUIT}; font-size: 2.1rem; line-height: 1.2;
                   margin: .5rem 0 .1rem 0; font-weight: 400; text-align: center; }}
/* ---- sondes (petits chiffres de Details) : pas de boîte, un filet dessous */
.tuile {{ border-bottom: .5px solid {NUIT}; padding: .3rem .1rem .45rem .1rem; height: 100%; }}
.tuile .lib {{ font-size: .78rem; font-variant: small-caps; letter-spacing: .06em; color: {GRIS_FONCE}; }}
.tuile .val {{ font-family: var(--serif); font-style: italic; font-size: 1.6rem; color: {NUIT};
               font-variant-numeric: tabular-nums; line-height: 1.2; }}
.tuile .sous {{ font-size: .82rem; color: {GRIS_FONCE}; font-style: italic; }}
.tuile.accent .val {{ color: {MAGENTA}; }}
.phrase {{ font-family: var(--serif); font-style: italic; color: {NOIR}; margin: .35rem 0; }}
.alerte {{ border: 1.5px solid {ROUGE}; outline: .5px solid {ROUGE}; outline-offset: 3px; color: {NOIR};
           padding: .35rem .8rem; margin: .6rem 0; background: #fff; }}
.alerte b.mot {{ color: {ROUGE}; letter-spacing: .12em; font-variant: small-caps; }}
.legende {{ font-size: .86rem; color: {GRIS_FONCE}; font-style: italic; }}
/* ---- programme de la semaine (Garage, D-E6-29) : comme le tableau d'une carte, filets fins */
.semaine-t {{ font-variant: small-caps; letter-spacing: .13em; color: {NUIT}; font-size: .86rem; text-align: center;
              margin: 1.1rem 0 .3rem 0; }}
table.semaine {{ width: 100%; border-collapse: collapse; font-family: var(--serif); font-size: .92rem; color: {NOIR};
                 font-variant-numeric: tabular-nums; }}
table.semaine, table.semaine tr {{ border: none !important; background: transparent !important; }}
table.semaine td {{ padding: .22rem .35rem; border: none !important; border-bottom: .5px dotted {NUIT} !important;
                    background: transparent !important; }}
table.semaine tr:first-child td {{ border-top: .5px solid {NUIT} !important; }}
table.semaine tr:last-child td {{ border-bottom: .5px solid {NUIT} !important; }}
table.semaine td.j {{ font-variant: small-caps; letter-spacing: .06em; color: {GRIS_FONCE}; white-space: nowrap; }}
table.semaine td.h {{ text-align: right; white-space: nowrap; }}
table.semaine tr.mer td {{ font-style: italic; color: {GRIS_FONCE}; }}
table.semaine tr.attache td.p {{ font-weight: 600; color: {NUIT}; }}
.semaine-n {{ font-size: .8rem; color: {GRIS_FONCE}; font-style: italic; text-align: center; margin-top: .3rem; }}
/* ---- sources (D-E6-31) : citations cliquables, bloc de fin de chapitre, page « Sources » */
a.cite {{ color: {NUIT}; text-decoration: none; border-bottom: .5px dotted {NUIT}; white-space: nowrap; }}
a.cite:hover {{ color: {MAGENTA}; border-bottom-color: {MAGENTA}; }}
a.cite sup, span.cite sup {{ font-size: .66em; color: {GRIS_FONCE}; margin-left: 1px; }}
.sources-ch {{ margin: 1.6rem 0 .6rem 0; border-top: .5px solid {NUIT}; padding-top: .35rem; }}
.sources-ch .t {{ font-variant: small-caps; letter-spacing: .13em; color: {NUIT}; font-size: .82rem; }}
.sources-ch ul {{ list-style: none; padding: 0; margin: .3rem 0 0 0; columns: 2 28rem; column-gap: 2.2rem; }}
.sources-ch li {{ break-inside: avoid; font-size: .84rem; line-height: 1.35; margin: 0 0 .35rem 0; }}
.sources-ch li .id {{ font-family: var(--mono); font-size: .74rem; color: {GRIS_FONCE}; margin-right: .35rem; }}
.sources-ch li .usage {{ color: {GRIS_FONCE}; font-style: italic; }}
.sources-ch .donnees {{ font-size: .84rem; line-height: 1.55; margin-top: .15rem; }}
.sources-ch .donnees > div {{ margin-bottom: .2rem; }}
.sources-ch .donnees .g {{ font-style: italic; color: {GRIS_FONCE}; margin-right: .3rem; }}
.sources-ch .donnees code {{ font-family: var(--mono); font-size: .76rem; background: transparent; color: {NUIT}; }}
.sources-ch .tout {{ font-size: .84rem; margin-top: .2rem; }}
.sources-ch .tout a {{ color: {MAGENTA}; text-decoration: none; border-bottom: 1px dashed {MAGENTA}; }}
.refs-h {{ font-variant: small-caps; letter-spacing: .14em; color: {NUIT}; font-size: 1.05rem; text-align: center;
           border-top: .5px solid {NUIT}; border-bottom: .5px solid {NUIT}; padding: .25rem 0; margin: 1.6rem 0 .3rem 0; }}
.refs-i {{ font-family: var(--serif); font-style: italic; color: {GRIS_FONCE}; text-align: center; font-size: .92rem;
           margin-bottom: .5rem; }}
table.refs {{ width: 100%; border-collapse: collapse; font-size: .86rem; color: {NOIR}; }}
table.refs, table.refs tr {{ border: none !important; background: transparent !important; }}
table.refs th {{ font-variant: small-caps; letter-spacing: .08em; font-weight: 400; color: {GRIS_FONCE}; text-align: left;
                 border: none !important; border-bottom: .5px solid {NUIT} !important; padding: .2rem .4rem;
                 background: transparent !important; }}
table.refs td {{ vertical-align: top; padding: .38rem .4rem; border: none !important;
                 border-bottom: .5px dotted {NUIT} !important; background: transparent !important; line-height: 1.35; }}
table.refs td.id {{ font-family: var(--mono); font-size: .76rem; color: {GRIS_FONCE}; white-space: nowrap; }}
table.refs td .ref a {{ color: {NUIT}; text-decoration: none; border-bottom: .5px dotted {NUIT}; font-weight: 600; }}
table.refs td .ref a:hover {{ color: {MAGENTA}; }}
table.refs td .meta {{ color: {GRIS_FONCE}; font-size: .8rem; }}
table.refs td .ch {{ display: inline-block; font-variant: small-caps; letter-spacing: .05em; font-size: .78rem;
                     border: .5px solid {NUIT}; padding: 0 .35rem; margin: 0 .2rem .2rem 0; color: {NUIT};
                     text-decoration: none; }}
table.refs td .ou {{ font-size: .8rem; color: {GRIS_FONCE}; font-style: italic; }}
table.refs td code {{ font-family: var(--mono); font-size: .76rem; background: transparent; color: {NOIR}; }}
.origines {{ margin: .2rem 0 .6rem 0; }}
.origines .g {{ font-variant: small-caps; letter-spacing: .12em; color: {NUIT}; font-size: .9rem; margin: .9rem 0 0 0; }}
.origines .gi {{ font-style: italic; color: {GRIS_FONCE}; font-size: .84rem; margin-bottom: .25rem; }}
.origines ul {{ list-style: none; padding: 0; margin: 0; columns: 2 30rem; column-gap: 2.4rem; }}
.origines li {{ break-inside: avoid; font-size: .85rem; line-height: 1.4; margin: 0 0 .55rem 0;
                border-bottom: .5px dotted {NUIT}; padding-bottom: .35rem; }}
.origines li code {{ font-family: var(--mono); font-size: .76rem; color: {NOIR}; background: transparent; }}
.origines li .de a {{ color: {NUIT}; text-decoration: none; border-bottom: .5px dotted {NUIT}; }}
.origines li .q {{ color: {GRIS_FONCE}; }}
.origines li .garde {{ font-variant: small-caps; letter-spacing: .05em; color: {SARCELLE}; }}
.origines li .pas {{ font-variant: small-caps; letter-spacing: .05em; color: {MAGENTA}; }}
.origines li .ch {{ font-variant: small-caps; font-size: .76rem; border: .5px solid {NUIT}; padding: 0 .3rem;
                    color: {NUIT}; text-decoration: none; margin-right: .15rem; }}
.refs-sommaire {{ text-align: center; font-size: .9rem; margin: .4rem 0 .2rem 0; }}
.refs-sommaire a {{ color: {NUIT}; text-decoration: none; border-bottom: .5px dotted {NUIT}; margin: 0 .5rem; }}
/* ---- petit cadre « Cypher » sous un graphe Neo4j (D-E6-30) : la requête exacte, sobre */
.cypher {{ border: .5px solid {NUIT}; background: #fff; padding: .35rem .6rem .4rem .6rem; margin: .2rem 0 .9rem 0;
           max-width: 52rem; }}
.cypher-t {{ font-variant: small-caps; letter-spacing: .13em; font-size: .74rem; color: {NUIT}; }}
.cypher .q {{ font-family: var(--mono) !important; font-size: .78rem; line-height: 1.45; color: {NOIR};
              margin: .2rem 0 .15rem 0; }}
.cypher-n {{ font-size: .76rem; color: {GRIS_FONCE}; font-style: italic; }}
/* ---- introduction d'un visuel (D-E6-28) : une ou deux phrases avant le graphe, pour qui découvre seul */
.intro {{ font-family: var(--serif); font-style: italic; font-size: .97rem; line-height: 1.45; color: {NOIR};
          max-width: 62rem; margin: .5rem 0 .45rem 0; }}
.intro b {{ font-style: normal; color: {NUIT}; font-weight: 600; }}
.faits {{ font-family: var(--serif); font-style: italic; font-size: 1rem; color: {NUIT}; text-align: center;
          border-top: .5px solid {NUIT}; border-bottom: .5px solid {NUIT}; padding: .35rem 0; margin-top: .6rem; }}
.hyp {{ font-size: .84rem; color: {GRIS_FONCE}; }}
/* ---- clé de lecture sous chaque visuel (D-E6-27) : « how to read » et « what it shows », sans paragraphe */
.cle {{ display: grid; grid-template-columns: 1.2fr 1fr; gap: 0 36px; margin: .35rem 0 1.1rem 0; font-size: .87rem;
        color: {NOIR}; }}
.cle.seule {{ grid-template-columns: 1fr; }}
.cle-t {{ font-variant: small-caps; letter-spacing: .13em; color: {NUIT}; font-size: .82rem;
          border-bottom: .5px solid {NUIT}; padding-bottom: .1rem; margin-bottom: .35rem; }}
.cle-g {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(235px, 1fr)); gap: 4px 20px; }}
.cle-l {{ display: flex; align-items: center; gap: 10px; line-height: 1.25; }}
.cle-e {{ flex: 0 0 34px; height: 16px; display: inline-flex; align-items: center; justify-content: center; }}
.cle-e i {{ display: block; }}
.cle ol {{ margin: 0; padding-left: 1.25rem; }}
.cle ol li {{ margin: .1rem 0 .22rem 0; line-height: 1.3; }}
.cle ol li::marker {{ color: {MAGENTA}; font-style: italic; }}
@media (max-width: 820px) {{ .cle {{ grid-template-columns: 1fr; gap: 10px; }} }}
.etat {{ font-family: var(--mono); font-size: .8rem; }}
/* ---- plans du Briefing : fiches de carte ; le plan choisi a un double filet */
.plans {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin: .3rem 0 .9rem 0; }}
.plan {{ border: .5px solid {NUIT}; padding: .6rem .75rem; background: #fff; position: relative; }}
.plan .nom {{ font-family: var(--serif); font-size: 1.02rem; color: {NUIT}; }}
.plan .pourquoi {{ font-size: .82rem; color: {GRIS_FONCE}; margin-top: .25rem; font-style: italic; }}
.plan.ecarte {{ background: transparent; color: {GRIS_FONCE}; border-style: dashed; }}
.plan.ecarte .nom {{ color: {GRIS_FONCE}; text-decoration: line-through; }}
.plan.choisi {{ border: 3px double {NUIT}; }}
.tampon {{ display: inline-block; font-family: var(--serif); font-variant: small-caps; font-size: .9rem;
           letter-spacing: .12em; padding: 0 .45rem; margin-top: .35rem; border: 1.5px solid {NOIR};
           transform: rotate(-3deg); }}
.tampon.rouge {{ color: {ROUGE}; border-color: {ROUGE}; }}
.tampon.vert {{ color: {SARCELLE}; border: 3px double {SARCELLE}; }}
.votes {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 6px 22px; margin-bottom: .7rem; }}
.votes > div {{ border-bottom: .5px dotted {NUIT}; padding: .3rem 0; font-family: var(--serif); }}
.votes span.qui {{ display: block; font-size: .8rem; font-variant: small-caps; letter-spacing: .08em; color: {GRIS_FONCE}; }}
[data-testid="stExpander"] details {{ border-radius: 0; border: .5px solid {NUIT}; background: #fff; }}
[data-testid="stExpander"] summary p {{ font-family: var(--serif); font-variant: small-caps; letter-spacing: .1em; }}
a.suivant {{ display: inline-block; font-family: var(--serif); font-style: italic; font-size: 1.15rem; color: {MAGENTA};
             text-decoration: none; border-bottom: 1px dashed {MAGENTA}; margin: .4rem 0 1rem 0; }}
a.suivant:hover {{ color: {NUIT}; border-bottom-color: {NUIT}; }}
/* ---- pas de colonne de gauche : la route du voyage sert de navigation (D-E6-23) */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stSidebarNav"] {{ display: none !important; }}
.scenario {{ font-family: var(--serif); font-style: italic; color: {MAGENTA}; text-align: center;
             border-top: .5px dashed {MAGENTA}; border-bottom: .5px dashed {MAGENTA}; padding: .3rem 0; margin: .4rem 0; }}
.sonde-mrs {{ font-family: var(--serif); text-align: center; color: {GRIS_FONCE}; font-style: italic; font-size: .95rem; }}
.sonde-mrs b {{ display: block; font-weight: 400; font-size: 2.2rem; color: {NUIT}; font-variant-numeric: tabular-nums; }}
.auteur {{ font-family: var(--serif); font-style: italic; font-size: .86rem; color: {GRIS_FONCE}; text-align: center;
           border-top: .5px dotted {NUIT}; padding-top: .45rem; margin-top: 1.4rem; }}
.auteur b {{ font-style: normal; font-weight: 600; color: {NUIT}; }}
.prologue {{ font-family: var(--serif); font-style: italic; font-size: 1.12rem; line-height: 1.6; color: {NOIR};
             max-width: 46rem; margin: .2rem auto 1.1rem auto; text-align: center; }}

[data-testid="stMetricValue"] {{ font-family: var(--serif); font-style: italic; }}
@media print {{
  [data-testid="stSidebar"], [data-testid="stHeader"], [data-testid="stToolbar"] {{ display: none !important; }}
  [data-testid="stApp"], [data-testid="stMainBlockContainer"] {{ background: #fff !important; }}
}}
</style>
"""


# --------------------------------------------------------------------------- nombres et noms (D-E6-10)

def nb(x, d: int = 0, signe: bool = False) -> str:
    """Nombre au format anglais : 12345.6 -> « 12,345.6 » ; valeur absente -> « – »."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    return f"{x:+,.{d}f}" if signe else f"{x:,.{d}f}"


def usd(x, d: int = 0) -> str:
    """Montant en dollars : 5101.5 -> « $5,101 »."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    return ("-" if x < 0 else "") + "$" + nb(abs(x), d)


def nom_port(p: str) -> str:
    """Nom anglais d'un port à partir de son code UN/LOCODE."""
    return NOMS_EN.get(p, NOMS_PORTS.get(p, p))


# Noms français écrits par les modèles (src/) -> noms anglais, pour traduire leurs phrases.
_FR_EN = sorted(((NOMS_PORTS[k], v) for k, v in NOMS_EN.items() if k in NOMS_PORTS), key=lambda t: -len(t[0]))


def ports_en(texte: str) -> str:
    """Remplace les noms de ports français d'un texte des modèles par les noms anglais."""
    for fr_, en in _FR_EN:
        texte = texte.replace(fr_, en)
    return texte.replace("->", "→")


def decision_en(decision: str) -> str:
    """Décision de Q-B (call_selection.resume_decision, en français) -> phrase anglaise simple."""
    if decision == "boucle publiée":
        return "All stops kept"
    if decision == "horaire impossible":
        return "No timetable works"
    morceaux = []
    for m in decision.split(" ; "):
        m = ports_en(m)
        if m.endswith(" supprimée"):
            morceaux.append(f"{m[:-len(' supprimée')]} skipped")
        elif " → " in m:
            a, b = m.split(" → ")
            morceaux.append(f"{a} replaced by {b}")
        else:
            morceaux.append(m)
    return " · ".join(morceaux)


def motif_en(motif: str) -> tuple[str, str]:
    """Motif d'un plan écarté par M5 (français) -> (tampon, phrase anglaise courte)."""
    m = ports_en(motif or "")
    r = re.match(r"sécurité : aucune route sûre de (.+) à (.+)$", m)
    if r:
        return "UNSAFE", f"No safe route from {r.group(1)} to {r.group(2)}."
    r = re.match(r"sécurité : la route (.+) → (.+) touche ([\d,]+) m, au-delà de Hs_max = ([\d,]+) m", m)
    if r:
        return "UNSAFE", (f"Waves reach {r.group(3).replace(',', '.')} m between {r.group(1)} and {r.group(2)} "
                          f"(limit {r.group(4).replace(',', '.')} m).")
    r = re.match(r"horaire impossible : Phase I = ([\d,]+) h", m)
    if r:
        return "IMPOSSIBLE", f"The timetable cannot be kept: {r.group(1).replace(',', '.')} h short (Phase I)."
    if m.startswith("sécurité"):
        return "UNSAFE", "Not safe."
    return "OUT", m


def utc(s: str, jour: bool = False) -> str:
    """« 2026-06-05T07:00Z » -> « 05 Jun 07:00 » (heure UTC) ; jour=True -> « Fri 05 Jun 07:00 »."""
    if not isinstance(s, str) or not s:
        return "–"
    t = pd.Timestamp(s)
    return t.strftime("%a %d %b %H:%M" if jour else "%d %b %H:%M")


# --------------------------------------------------------------------------- mise en page

def style() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def entete(numero: int, hs_m: float, texte_mer: str | None = None) -> None:
    """Bandeau du chapitre : progression « CHAPTER n/5 », nom de la page, vagues animées.

    hs_m : hauteur des vagues de la page (m). Elle règle la houle dessinée (illustration) ;
    le chiffre écrit à côté est le vrai (D-E6-15)."""
    from app import animations
    style()
    nom = CHAPITRES[numero - 1][1]
    try:
        de = int(st.query_params.get("de", "0")) or None
    except ValueError:
        de = None
    animations.bandeau(numero, nom, [c[1] for c in CHAPITRES], hs_m,
                       texte_mer or f"SEA STATE · WAVES {nb(hs_m, 1)} m",
                       liens=[lien_chapitre(k, numero) for k in range(1, len(CHAPITRES) + 1)],
                       de=de if de and 1 <= de <= len(CHAPITRES) else None, graphe_ok=graphe() is not None)
    from app import moteur
    moteur.mini_chaine(numero)                          # « How the tool thinks » (D-E6-20)
    st.markdown('<div style="text-align:right;font-size:.85rem;margin-top:-.4rem"><a class="cite" href="sources" '
                'target="_self">Sources and references →</a></div>', unsafe_allow_html=True)   # D-E6-31


def histoire(titre: str, valeur: float, libelle: str, petite: str = "", decimales: int = 0,
             prefixe: str = "", suffixe: str = "", drapeau: str | None = None,
             mot_drapeau: str = "") -> None:
    """Le cœur du chapitre : un titre accrocheur, puis UN gros chiffre qui défile jusqu'à sa valeur.

    drapeau : None, « red » (voyant rouge qui clignote) ou « green » (voyant fixe)."""
    from app import animations
    st.markdown(f'<div class="titre-histoire">{titre}</div>', unsafe_allow_html=True)
    animations.gros_chiffre(valeur, libelle, petite, decimales, prefixe, suffixe, drapeau, mot_drapeau)


def lien_chapitre(cible: int, depuis: int) -> str:
    """Adresse d'un chapitre (D-E6-23) : la page recharge ; la situation de Red flag (rejeu, hs) et le
    chapitre quitté (de, pour que le navire navigue de l'un à l'autre) voyagent dans l'adresse."""
    from urllib.parse import urlencode
    adresse = CHAPITRES[cible - 1][3]
    params = {"de": depuis}
    sit = st.session_state.get("situation")
    if sit:
        params.update(rejeu=sit[0], hs=f"{float(sit[1]):.1f}")
    elif "rejeu" in st.query_params and "hs" in st.query_params:      # on la garde de page en page
        params.update(rejeu=st.query_params["rejeu"], hs=st.query_params["hs"])
    return f"/{adresse}?{urlencode(params)}"


def suivant(numero: int) -> None:
    """Lien vers le chapitre suivant (le dernier renvoie au premier) : le navire y navigue."""
    cible = numero % len(CHAPITRES) + 1
    nom = CHAPITRES[cible - 1][1]
    texte = (f"Next chapter: {nom} →" if numero < len(CHAPITRES) else f"Sail home: back to the {nom} ↺")
    st.markdown(f'<a class="suivant" href="{lien_chapitre(cible, numero)}" target="_self">{texte}</a>',
                unsafe_allow_html=True)


def details():
    """Le seul bloc repliable de la page : tout le détail y va (D-E6-12)."""
    return st.expander("Details", expanded=False)


def tuile(libelle: str, valeur: str, sous: str = "", accent: bool = False) -> str:
    taille = ' style="font-size:1.1rem"' if len(str(valeur)) > 10 else ""
    return (f'<div class="tuile{" accent" if accent else ""}"><div class="lib">{libelle}</div>'
            f'<div class="val"{taille}>{valeur}</div><div class="sous">{sous}</div></div>')


def tuiles(liste: list[tuple]) -> None:
    """Une rangée de tuiles : (libellé, valeur, sous-titre[, accent])."""
    cols = st.columns(len(liste))
    for c, t in zip(cols, liste):
        c.markdown(tuile(*t), unsafe_allow_html=True)


def phrase(texte: str) -> None:
    st.markdown(f'<div class="phrase">{texte}</div>', unsafe_allow_html=True)


def alerte(mot: str, texte: str) -> None:
    """Alerte : cadre rouge ET mot écrit (lisible en noir et blanc)."""
    st.markdown(f'<div class="alerte"><b class="mot">{mot}</b> {texte}</div>', unsafe_allow_html=True)


def intro(texte: str) -> None:
    """Une ou deux phrases AVANT un visuel (D-E6-28) : ce qu'il montre, la question à laquelle il répond,
    et ce qu'on peut y faire. L'application doit se lire seule, sans présentation orale."""
    st.markdown(f'<div class="intro">{texte}</div>', unsafe_allow_html=True)


def _code_html(code: str) -> str:
    """Code sur plusieurs lignes, sans balise <pre> (le Markdown de Streamlit la défait) : retours à la ligne
    en <br>, retraits en espaces insécables."""
    from html import escape
    lignes = []
    for l in code.strip().split("\n"):
        retrait = len(l) - len(l.lstrip(" "))
        lignes.append("&nbsp;" * retrait + escape(l.lstrip(" ")))
    return "<br>".join(lignes)


def cite(*ids: str) -> str:
    """Citation cliquable dans un texte (D-E6-31) : « Peng et al., 2024 » qui ouvre la source dans un nouvel
    onglet, avec son identifiant en exposant (le même que sur la page « Sources »)."""
    from html import escape

    from app.sources import SOURCES
    morceaux = []
    for i in ids:
        s = SOURCES[i]
        titre = escape(f"{s['titre']} — {s['auteurs']}".strip(" —"), quote=True)
        if s.get("url"):
            morceaux.append(f'<a class="cite" href="{escape(s["url"], quote=True)}" target="_blank" '
                            f'rel="noopener" title="{titre}">{escape(s["court"])}<sup>{i}</sup></a>')
        else:
            morceaux.append(f'<span class="cite" title="{titre}">{escape(s["court"])}<sup>{i}</sup></span>')
    return "; ".join(morceaux)


def sources_chapitre(numero: int) -> None:
    """En bas de chaque chapitre (D-E6-31) : les sources utilisées ICI, cliquables, avec ce qu'elles donnent."""
    from html import escape

    from app.sources import par_page
    sources = [(i, s, u) for i, s, u in par_page(numero) if u]
    ports = [i for i, s, _ in sources if s["section"] == "ports"]
    li = ""
    for i, s, u in sources:
        if s["section"] == "ports":
            if i == ports[0]:                    # les documents des ports : une seule ligne (page « Sources »)
                li += (f'<li><span class="id">{ports[0]}–{ports[-1]}</span><a class="cite" href="sources#s-ports" '
                       f'target="_self">Port authorities, {len(ports)} official documents</a> <span class="usage">· '
                       "depth and length of each cruise berth</span></li>")
            continue
        li += f'<li><span class="id">{i}</span>{cite(i)} <span class="usage">· {escape(u)}</span></li>' 
    from app.sources import ancre, donnees_par_page
    groupes: dict[str, list[str]] = {}
    for _, mot, e in donnees_par_page(numero):          # une ligne par groupe : téléchargé, recopié, calculé
        groupes.setdefault(mot, []).append(
            f'<a class="cite" href="sources#{ancre(e)}" target="_self"><code>{escape(e["fichiers"])}</code></a>'
            + ("" if e["garde"] else ' <span class="usage">(not kept)</span>'))
    lignes_d = "".join(f'<div><span class="g">{mot.capitalize()}:</span> {" · ".join(f)}</div>'
                       for mot, f in groupes.items())
    li += (f'</ul><div class="t" style="margin-top:.5rem">Data used here</div><div class="donnees">{lignes_d}</div><ul>'
           if lignes_d else "")
    st.markdown(f'<div class="sources-ch"><div class="t">Sources for this chapter</div><ul>{li}</ul>'
                f'<div class="tout"><a href="sources" target="_self">All sources, data files and course '
                f'material →</a></div></div>', unsafe_allow_html=True)


def cypher(requete: str, note: str = "") -> None:
    """Petit cadre sous un graphe Neo4j (D-E6-30) : la requête Cypher exacte, à coller dans Neo4j Browser."""
    st.markdown(f'<div class="cypher"><div class="cypher-t">Cypher · paste it in Neo4j Browser</div>'
                f'<div class="q">{_code_html(requete)}</div>' + (f'<div class="cypher-n">{note}</div>' if note else "")
                + "</div>", unsafe_allow_html=True)


def legende(texte: str) -> None:
    st.markdown(f'<div class="legende">{texte}</div>', unsafe_allow_html=True)


def _echantillon(forme: str, c: str) -> str:
    """Petit dessin de la clé de lecture (CSS seulement, lisible en noir et blanc)."""
    if forme.startswith("texte:"):
        return f'<b style="font-size:.74rem;color:{c};font-family:var(--serif);white-space:nowrap">{forme[6:]}</b>'
    if forme == "degrade":
        return (f'<i style="width:32px;height:12px;border:.5px solid {NOIR};'
                f'background:linear-gradient(90deg,{c})"></i>')
    d = {
        "trait": f"width:30px;border-top:3px solid {c}",
        "epais": f"width:30px;border-top:5px solid {c}",
        "fin": f"width:30px;border-top:1.5px solid {c}",
        "tirets": f"width:30px;border-top:2.5px dashed {c}",
        "points": f"width:30px;border-top:3px dotted {c}",
        "rond": f"width:12px;height:12px;border:2px solid {c};border-radius:50%;background:#fff",
        "rond-plein": f"width:12px;height:12px;border:1.5px solid {NOIR};border-radius:50%;background:{c}",
        "double": f"width:15px;height:15px;border:3px double {c};border-radius:50%;background:#fff",
        "carre-plein": f"width:24px;height:12px;border:.5px solid {NOIR};background:{c}",
        "cadre": f"width:24px;height:12px;border:2.5px solid {c};background:transparent",
        "cadre-tirets": f"width:24px;height:12px;border:1.5px dashed {c};background:transparent",
        "cadre-double": f"width:24px;height:13px;border:3px double {c};background:#fff",
        "losange": f"width:10px;height:10px;background:{c};transform:rotate(45deg)",
        "losange-vide": f"width:10px;height:10px;border:2px solid {c};background:#fff;transform:rotate(45deg)",
        "ellipse": f"width:26px;height:12px;border:1.5px dashed {c};border-radius:50%;background:{MER}",
        "hachures": (f"width:24px;height:12px;border:.5px solid {NOIR};"
                     f"background:repeating-linear-gradient(45deg,{c} 0 2px,#fff 2px 5px)"),
        "triangle": f"width:0;height:0;border-left:6px solid transparent;border-right:6px solid transparent;"
                    f"border-bottom:11px solid {c}",
        "navire": f"width:22px;height:10px;background:{c};clip-path:polygon(0 0,75% 0,100% 50%,75% 100%,0 100%)",
    }
    if forme == "croix":
        return f'<b style="color:{c};font-size:1rem">✕</b>'
    if forme == "fleche":
        return f'<b style="color:{c};font-size:1.05rem">→</b>'
    return f'<i style="{d.get(forme, d["trait"])}"></i>'


def cle_de_lecture(lire: list[tuple[str, str, str]], montre: list[str] | None = None,
                   titre_lire: str = "How to read", titre_montre: str = "What it shows") -> None:
    """Sous un visuel (D-E6-27) : à gauche une ligne par élément dessiné (échantillon + quelques mots),
    à droite 1 à 3 constats courts, numérotés, CALCULÉS par la page. Pas de paragraphe.

    lire : [(forme, couleur, texte)] ; forme parmi trait, epais, fin, tirets, points, rond, rond-plein,
    double, carre-plein, cadre, cadre-tirets, cadre-double, losange, losange-vide, ellipse, hachures,
    triangle, navire, croix, fleche, degrade (couleur = « c1,c2,... »), texte:XYZ."""
    lignes = "".join(f'<div class="cle-l"><span class="cle-e">{_echantillon(f, c)}</span><span>{x}</span></div>'
                     for f, c, x in lire)
    gauche = f'<div><div class="cle-t">{titre_lire}</div><div class="cle-g">{lignes}</div></div>'
    if not montre:
        st.markdown(f'<div class="cle seule">{gauche}</div>', unsafe_allow_html=True)
        return
    droite = (f'<div><div class="cle-t">{titre_montre}</div><ol>'
              + "".join(f"<li>{m}</li>" for m in montre) + "</ol></div>")
    st.markdown(f'<div class="cle">{gauche}{droite}</div>', unsafe_allow_html=True)


def hypotheses(lignes: list[str]) -> None:
    st.markdown('<div class="hyp"><b>Assumptions (H)</b><br>' + "<br>".join(f"• {l}" for l in lignes)
                + "</div>", unsafe_allow_html=True)


def source(texte: str) -> None:
    t = st.session_state.get("prechauffage_s")
    st.caption(f"Source: {texte} All times in UTC. (H) = assumption, justified in config.yaml."
               + (f" Warm-up: {nb(t, 1)} s." if t is not None else ""))


def controle(ok: bool, texte_ok: str, texte_ecart: str) -> None:
    """Contrôle « recalcul = fichiers » (D-E6-01) : une ligne discrète dans Details si tout va bien ;
    un cadre rouge sur la page s'il y a un écart (l'appelant le place hors de Details)."""
    if ok:
        st.caption(f"✓ Check: {texte_ok}")
    else:
        alerte("MISMATCH.", texte_ecart)


# --------------------------------------------------------------------------- configuration et fichiers

@st.cache_resource(show_spinner=False)
def config():
    return charger_config()


@st.cache_resource(show_spinner=False)
def signature() -> str:
    """Empreinte des entrées des calculs mis en cache sur disque : config.yaml, code de src/, météo de
    la grille. Si l'une change, les calculs sont refaits (jamais de résultat périmé en démonstration)."""
    import hashlib
    h = hashlib.sha1((RACINE / "config.yaml").read_bytes())
    for f in sorted((RACINE / "src").rglob("*.py")):
        h.update(f.read_bytes())
    for f in sorted((RACINE / "data" / "weather" / "grille").glob("*.parquet")):
        h.update(f"{f.name}{f.stat().st_size}{f.stat().st_mtime_ns}".encode())
    return h.hexdigest()[:12]


class FichierAbsent(FileNotFoundError):
    pass


@st.cache_data(show_spinner=False)
def csv(chemin: str) -> pd.DataFrame:
    """Lit resultats/<chemin>. Les sorties de E3 à E5 ne sont pas versionnées (.gitignore) :
    message clair avec la commande qui les produit si le fichier manque."""
    f = RES / chemin
    if not f.exists():
        etape = chemin.split("/")[0]
        commandes = {"e3": "python -m src.climate", "e4": "python -m src.models.reglages",
                     "e5": "python -m src.models.reagir  (and --sensibilite-lecture)"}
        raise FichierAbsent(f"resultats/{chemin} is missing: run  {commandes.get(etape, '?')}")
    return pd.read_csv(f)


def lire(chemin: str) -> pd.DataFrame | None:
    """csv() avec affichage de l'erreur dans la page au lieu d'un arrêt."""
    try:
        return csv(chemin)
    except FichierAbsent as e:
        alerte("MISSING FILE.", str(e))
        return None


# --------------------------------------------------------------------------- graphe Neo4j

@st.cache_resource(show_spinner=False)
def _connexion():
    """(kg, message). Neo4j local (Docker) : aucun réseau extérieur. Absent : (None, raison)."""
    from src.kg.client import KG, ConnexionImpossible
    try:
        return KG(), "connected"
    except ConnexionImpossible as e:
        return None, str(e)
    except Exception as e:                       # pilote absent, délai dépassé...
        return None, f"{type(e).__name__}: {e}"


def graphe():
    """Le client Neo4j, ou None si Neo4j n'est pas lancé (la page lit alors les fichiers)."""
    return _connexion()[0]


def etat_graphe() -> str:
    return _connexion()[1]


def requete(nom_fonction: str, *args, **kwargs):
    """Appelle src.kg.requetes.<nom_fonction>(kg, ...) ; None si Neo4j est absent ou en erreur."""
    kg = graphe()
    if kg is None:
        return None
    from src.kg import requetes as rq
    try:
        return getattr(rq, nom_fonction)(kg, *args, **kwargs)
    except Exception as e:
        st.caption(f"Neo4j: {nom_fonction} failed ({type(e).__name__}); reading files instead.")
        return None


@st.cache_data(show_spinner=False, ttl=600)
def scenarios_q5() -> pd.DataFrame | None:
    """Les noeuds Scenario écrits par Q5 (E4, E5) avec leurs indicateurs."""
    kg = graphe()
    if kg is None:
        return None
    try:
        return kg.df("MATCH (s:Scenario) OPTIONAL MATCH (s)-[t:TRIGGERED_BY]->() "
                     "RETURN s.id AS scenario, properties(s) AS kpis, count(t) AS declencheurs ORDER BY scenario")
    except Exception:
        return None


@st.cache_data(show_spinner=False, ttl=600)
def trace_scenario(sid: str) -> pd.DataFrame | None:
    return requete("trace", sid)


# --------------------------------------------------------------------------- situation des pages 4 et 5

def situation_url(cfg) -> tuple[str, float]:
    """Situation de départ des pages 4 et 5 : celle de l'adresse si elle y est
    (…/red-flag?rejeu=harry&hs=4.0, pour les captures d'écran de secours), sinon la dernière
    choisie sur l'autre page (la démonstration passe de la page 4 à la page 5 sans tout refaire)."""
    nom0, hs0 = st.session_state.get("situation", ("harry", float(cfg.v("navire_meteo.hs_max_m"))))
    nom = st.query_params.get("rejeu", nom0)
    seuils = [float(x) for x in cfg.v("reagir.seuils_hs_max")]
    try:
        hs = float(st.query_params.get("hs", hs0))
    except ValueError:
        hs = float(hs0)
    from app.calculs import REJEUX
    return (nom if nom in REJEUX else "harry"), (hs if hs in seuils else float(cfg.v("navire_meteo.hs_max_m")))


def situation(cfg) -> tuple[str, float]:
    """Situation courante des pages 4 et 5 (sans rien afficher) : à l'arrivée sur la page, les boutons
    reprennent la situation de l'adresse ou celle de l'autre page ; ensuite, celle des boutons."""
    nom0, hs0 = situation_url(cfg)
    if st.session_state.get("_situation_page") != st.session_state.get("_page_courante"):
        st.session_state["w_rejeu"], st.session_state["w_hs"] = nom0, hs0     # arrivée sur la page
        st.session_state["_situation_page"] = st.session_state.get("_page_courante")
    nom = st.session_state.get("w_rejeu") or nom0
    hs = st.session_state.get("w_hs")
    return nom, float(hs if hs is not None else hs0)


def boutons_situation(cfg) -> tuple[str, float]:
    """Boutons « Storm week » et « Safety limit » en haut des pages 4 et 5 (D-E6-17).
    Un clic sur le bouton déjà choisi le désélectionne : on garde alors le choix précédent."""
    from app.calculs import REJEUX_COURTS
    nom0, hs0 = st.session_state.get("situation", situation_url(cfg))
    seuils = sorted((float(x) for x in cfg.v("reagir.seuils_hs_max")), reverse=True)
    c1, c2 = st.columns([3, 2])
    with c1:
        nom = st.segmented_control("Storm week", list(REJEUX_COURTS), format_func=REJEUX_COURTS.get, key="w_rejeu")
    with c2:
        hs = st.segmented_control("Safety limit (wave height)", seuils, format_func=lambda x: f"{x:.1f} m",
                                  key="w_hs")
    nom = nom if nom is not None else nom0
    hs = float(hs) if hs is not None else float(hs0)
    st.session_state["situation"] = (nom, hs)
    return nom, hs


AUTEUR = ("<b>Sarra Ayadi</b> · ESSAI, University of Carthage · Statistical Engineering and Data Analysis, "
          "2nd year · Operations Research project, 2026")


def credit_auteur() -> None:
    """Ligne de l'autrice en bas de chaque page (E8, D-E8-07), y compris la page Sources."""
    st.markdown(f'<div class="auteur">{AUTEUR}</div>', unsafe_allow_html=True)


def pied_de_page() -> None:
    """Plus de barre latérale (D-E6-23) : l'état du graphe est dans le cartouche du bandeau ; la durée du
    préchauffage et la lecture de (H) vont en bas de « Details »."""
    return None


class Chrono:
    """Petit chronomètre pour mesurer le préchauffage et chaque page."""
    def __enter__(self):
        self.t = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.s = time.perf_counter() - self.t
