"""« How the tool thinks » : la chaîne des modèles et les cartes « The puzzle » (D-E6-20).

Deux affichages, demandés le 21/11/2026, sans nommer les chapitres du cours :
* la CHAÎNE : ce que trouve un modèle devient une donnée ou une règle du suivant (la force n° 1 du
  projet). En petit sous le bandeau de chaque page (cases de la page allumées), en entier sur le Garage ;
* la carte « THE PUZZLE » de chaque modèle : ce qu'on choisit (variables), ce qu'on cherche
  (objectif), ce qu'on doit respecter (contraintes), les données utilisées, ce que le modèle donne.
  Les textes suivent les formulations M1 à M5 et Q-E de la section 6.7 des notes, en mots simples.

Correspondance avec le cours (pour le rapport et le code, pas pour l'écran) :
* Fuel model : modèle convexe, linéarisé par tangentes dans la PL (partie 1) ;
* Sea calendar : statistiques (Q-A), pas un modèle d'optimisation ;
* Marseille flow : flot maximal et coupe minimale, Edmonds-Karp (partie 2, flots) ;
* Timetable : PL, dualité, complémentarité (partie 1, M3) ;
* Safe route : plus court chemin, Dijkstra (partie 2, M1) ;
* Stops : PLNE avec Big M (partie 1, M2) ;
* Plan choice : somme pondérée (multi-objectif, M5).
HTML et CSS seulement (aucun script) : lisible à l'impression en noir et blanc. Plein = préparer la
saison ; pointillé = réagir à une tempête (le motif porte le sens, pas la couleur).
"""
from __future__ import annotations

import streamlit as st

from app.commun import GRIS, GRIS_CLAIR, GRIS_FONCE, MAGENTA, NUIT, SARCELLE, SERIF

# (clé, nom affiché, ce qu'il apporte, chapitre, tempête ?)
MODELES = [
    ("fuel", "Fuel model", "real reports 2019, 2022", 1, False),
    ("calendar", "Sea calendar", "30 years of real waves", 2, False),
    ("flow", "Marseille flow", "gangways and guests", 3, False),
    ("timetable", "Timetable puzzle", "price of one more hour", 3, False),
    ("route", "Safe route", "real storm waves, way around", 4, True),
    ("stops", "Stops puzzle", "keep, skip or replace a port", 4, True),
    ("choice", "Plan choice", "4 priorities vote", 5, True),
]
NOM = {m[0]: m[1] for m in MODELES}

CSS = f"""<style>
/* ---- plan de route des modèles (points de passage), sous le titre de chaque page (D-E6-22) */
.chaine-mini {{ display:flex; align-items:flex-start; margin:.3rem 0 1.1rem 0; font-family:{SERIF}; }}
.chaine-mini .lab {{ font-size:.78rem; font-variant:small-caps; letter-spacing:.1em; color:{GRIS_FONCE};
  padding:.15rem .9rem 0 0; white-space:nowrap; }}
.chaine-mini .wp {{ flex:1; position:relative; text-align:center; font-size:.78rem; font-style:italic; color:{GRIS_FONCE}; }}
.chaine-mini .wp::before {{ content:""; position:absolute; top:.55rem; left:-50%; right:50%;
  border-top:1px dashed {NUIT}; z-index:0; }}
.chaine-mini .wp:first-of-type::before {{ display:none; }}
.chaine-mini .wp i {{ position:relative; z-index:1; display:block; width:.8rem; height:.8rem; margin:.15rem auto .2rem auto;
  border:1.5px solid {NUIT}; border-radius:50%; background:#fff; }}
.chaine-mini .wp.t i {{ border-radius:0; transform:rotate(45deg); width:.7rem; height:.7rem; }}
.chaine-mini .wp.on {{ color:{NUIT}; font-style:normal; font-weight:700; }}
.chaine-mini .wp.on i {{ background:{NUIT}; box-shadow:0 0 0 3px #fff, 0 0 0 4px {NUIT}; }}
.titre-section {{ font-family:{SERIF}; font-size:1.05rem; letter-spacing:.3em; color:{NUIT}; text-align:center;
  text-transform:uppercase; border-top:.5px solid {NUIT}; border-bottom:.5px solid {NUIT}; padding:.3rem 0;
  margin:1.4rem 0 .6rem 0; }}
/* ---- la chaîne entière (Garage) : fiches reliées par des routes, ce qui passe écrit en magenta */
.moteur {{ margin:.4rem 0 1rem 0; font-family:{SERIF}; }}
.moteur .rang {{ display:grid; gap:1rem; }}
.moteur .b {{ border:.5px solid {NUIT}; padding:.45rem .7rem; background:#fff; }}
.moteur .b.t {{ border-style:dashed; }}
.moteur .b .n {{ color:{NUIT}; font-size:1rem; }}
.moteur .b .s {{ font-size:.85rem; color:{GRIS_FONCE}; font-style:italic; }}
.moteur .b .p {{ float:right; font-size:.72rem; color:{GRIS_FONCE}; font-variant:small-caps; letter-spacing:.08em; }}
.moteur .fl {{ font-size:.85rem; font-style:italic; color:{MAGENTA}; padding:.25rem 0; text-align:center; }}
.moteur .etroit {{ max-width:34rem; margin:0 auto; }}
/* ---- avis aux navigateurs : notes numérotées, sans boîte ni barre */
.sens {{ margin:.6rem 0 1.2rem 0; font-family:{SERIF}; break-inside:avoid; }}
.sens .titre {{ text-align:center; font-size:.95rem; letter-spacing:.28em; text-transform:uppercase; color:{NUIT};
  border-top:1.5px solid {NUIT}; border-bottom:.5px solid {NUIT}; padding:.3rem 0; margin-bottom:.5rem; }}
.sens ol {{ margin:0; padding:0; list-style:none; counter-reset:avis; columns:2; column-gap:2.4rem;
  column-rule:.5px solid {GRIS_CLAIR}; }}
.sens li {{ counter-increment:avis; break-inside:avoid; margin:0 0 .7rem 0; font-size:.98rem; line-height:1.5;
  padding-left:2.6rem; position:relative; }}
.sens li::before {{ content:"No. " counter(avis); position:absolute; left:0; top:.1rem; font-size:.75rem;
  font-variant:small-caps; letter-spacing:.06em; color:{GRIS_FONCE}; }}
.sens li b {{ color:{NUIT}; font-weight:700; }}
.sens .a {{ display:block; font-style:italic; color:{MAGENTA}; font-size:.92rem; }}
/* ---- légende de carte (cartouche) : ce qu'on choisit, cherche, respecte ; points de conduite */
.puzzle {{ border:3px double {NUIT}; padding:.5rem .9rem .45rem .9rem; margin:.4rem 0 .8rem 0; background:#fff;
  font-family:{SERIF}; break-inside:avoid; }}
.puzzle .titre {{ text-align:center; font-size:.78rem; letter-spacing:.22em; text-transform:uppercase;
  color:{GRIS_FONCE}; margin-bottom:.35rem; }}
.puzzle .titre b {{ display:block; font-size:1.05rem; letter-spacing:.06em; text-transform:none; font-weight:400;
  font-style:italic; color:{NUIT}; }}
.puzzle .titre i {{ font-style:normal; }}
.puzzle .l {{ display:grid; grid-template-columns:auto 1fr; gap:.5rem; padding:.16rem 0; font-size:.93rem; }}
.puzzle .l .k {{ font-variant:small-caps; letter-spacing:.06em; color:{GRIS_FONCE}; white-space:nowrap;
  min-width:6.6rem; border-bottom:1px dotted {GRIS}; height:1.05rem; }}
.puzzle .l.m {{ border-top:.5px solid {NUIT}; margin-top:.25rem; padding-top:.35rem; }}
.puzzle .l.m .k {{ color:{MAGENTA}; }}
</style>"""


def _css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def mini_chaine(numero: int) -> None:
    """Plan de route des modèles : 7 points de passage reliés par une route en tirets ; ceux de la page
    sont pleins. Rond = préparer la saison ; losange = réagir à une tempête (lisible en gris)."""
    _css()
    pts = "".join(f'<div class="wp{" t" if tempete else ""}{" on" if chap == numero else ""}"><i></i>{nom}</div>'
                  for cle, nom, _, chap, tempete in MODELES)
    st.markdown(f'<div class="chaine-mini"><span class="lab">How the tool thinks</span>{pts}</div>',
                unsafe_allow_html=True)


def _boite(cle: str, sous: str | None = None) -> str:
    m = next(x for x in MODELES if x[0] == cle)
    page = ["Garage", "Calendar", "Tuning", "Red flag", "Briefing"][m[3] - 1]
    return (f'<div class="b{" t" if m[4] else ""}"><span class="p">{page}</span>'
            f'<div class="n">{m[1]}</div><div class="s">{sous or m[2]}</div></div>')


def chaine_complete() -> None:
    """La chaîne entière (page Garage) : chaque flèche dit ce qui passe d'une boîte à la suivante."""
    _css()
    html = f"""<div class="moteur">
<div class="rang" style="grid-template-columns:repeat(3, minmax(0,1fr));">
{_boite("fuel")}{_boite("calendar")}{_boite("flow")}</div>
<div class="rang" style="grid-template-columns:repeat(3, minmax(0,1fr));">
<div class="fl">↓ fuel per hour</div><div class="fl">↓ summer waves</div><div class="fl">↓ shortest stop</div></div>
<div class="etroit">{_boite("timetable")}
<div class="fl">↓ a storm hits</div>{_boite("route")}
<div class="fl">↓ sea distances</div>{_boite("stops")}
<div class="fl">↓ candidate plans</div>{_boite("choice", "4 priorities vote, real ships check")}</div>
</div>"""
    st.markdown(html, unsafe_allow_html=True)


def puzzle(cle: str, lignes: list[tuple[str, str]]) -> str:
    """Une carte « The puzzle » (HTML) : lignes = [(libellé, texte)], ex. ("We choose", "...")."""
    m = next(x for x in MODELES if x[0] == cle)
    corps = "".join(f'<div class="l{" m" if k == "Method" else ""}"><span class="k">{k.lower()}</span>'
                    f'<span>{v}</span></div>' for k, v in lignes)
    genre = "storm" if m[4] else "season"
    return (f'<div class="puzzle"><div class="titre">The puzzle <i>·</i> {genre}<b>{m[1]}</b></div>'
            f"{corps}</div>")


def puzzles(cartes: list[str]) -> None:
    """Affiche une ou deux cartes côte à côte."""
    _css()
    if len(cartes) == 1:
        st.markdown(cartes[0], unsafe_allow_html=True)
        return
    for col, carte in zip(st.columns(len(cartes)), cartes):
        with col:
            st.markdown(carte, unsafe_allow_html=True)


def lecture(puces: list[tuple[str, str, str]], titre: str = "Notices to mariners · what it means") -> None:
    """Encadré « WHAT IT MEANS » : puces (idée en gras, preuve chiffrée, « → » ce qu'on en fait).

    Les chiffres viennent des résultats, calculés par la page ; l'action est une piste pour l'exploitant,
    pas une décision du modèle."""
    _css()
    li = "".join(f"<li><b>{idee}</b> {preuve}" + (f'<span class="a">→ {action}</span>' if action else "") + "</li>"
                 for idee, preuve, action in puces)
    st.markdown(f'<div class="sens"><div class="titre">{titre}</div><ol>{li}</ol></div>',
                unsafe_allow_html=True)


# ----------------------------------------------------------------------------- textes des cartes
# Les seuils sont lus dans config.yaml par les pages (jamais recopiés à la main).
def carte_fuel() -> str:
    return puzzle("fuel", [
        ("We measure", "fuel per hour = hotel load + k × speed³ × (1 + α × wave height)."),
        ("We fit it on", "the ship's real fuel reports (EU MRV, 2019 and 2022)."),
        ("It gives", "the fuel bill of every leg, used by every other box."),
        ("Method", "two real years, two unknowns: an exact fit, with no error margin."),
    ])


def carte_calendar(seuil_m: str, longueur_sem: int, annees: str, lissage: int = 3, tirages: int = 5000) -> str:
    return puzzle("calendar", [
        ("We count", f"for every week and every leg, how often the waves passed {seuil_m} m ({annees})."),
        ("We look for", f"the calmest run of {longueur_sem} weeks, as long as the real season."),
        ("We check", "we redraw the 30 years at random, many times, to see how sure the answer is."),
        ("It gives", "the summer waves on each leg, used by the timetable."),
        ("Method", f"counting, smoothed over {lissage} weeks; {tirages:,} redraws of whole years give a 95% "
                   "interval (bootstrap)."),
    ])


def carte_flow() -> str:
    return puzzle("flow", [
        ("We choose", "how many guests take each path per hour: gangways, terminal, exits."),
        ("We want", "the most guests per hour."),
        ("We must", "never put more guests on a path than it can carry."),
        ("It gives", "the slowest point, and the shortest possible Marseille stop."),
        ("Method", "maximum flow (Edmonds-Karp). Its narrowest cut is the bottleneck."),
    ])


def carte_timetable(n_tangentes: int = 20) -> str:
    return puzzle("timetable", [
        ("We choose", "the arrival and departure time in each port, so the speed on each leg."),
        ("We want", "the smallest fuel bill."),
        ("We must", "stay close to the published times; stay long enough in each port; keep the speed "
                    "between its limits."),
        ("It uses", "the fuel model, the summer waves, the shortest Marseille stop."),
        ("It gives", "the price of one more hour in each port."),
        ("Method", f"linear program, solved exactly. The fuel curve is cut into {n_tangentes} straight pieces; "
                   "the price of an hour is the dual value of each port's stop rule."),
    ])


def carte_route(hs_max: str, voisins: int = 16) -> str:
    return puzzle("route", [
        ("We choose", "a path across the sea, cell by cell (half a degree each)."),
        ("We want", "the shortest way."),
        ("We must", f"never enter a cell where the waves pass {hs_max} m when the ship gets there."),
        ("If no way", "the ship waits in port; we try again hour by hour."),
        ("It uses", "the storm's real waves, hour by hour."),
        ("Method", f"shortest path (Dijkstra) on the sea grid, unsafe cells removed first; {voisins} headings "
                   "from each cell."),
    ])


def carte_stops() -> str:
    return puzzle("stops", [
        ("We choose", "for each port: keep it, skip it or replace it (yes or no), and the arrival times."),
        ("We want", "the least fuel, plus a penalty for each lost port."),
        ("We must", "leave closed ports out; keep the order; arrive in each port's time slot; be home on time."),
        ("It uses", "the sea distances of the safe route; the ports that can take the ship (graph)."),
        ("Method", "integer program (yes/no choices), solved exactly by branch and bound; a big-M rule links "
                   "each time to its choice."),
    ])


def carte_choice() -> str:
    return puzzle("choice", [
        ("We choose", "one full plan among the candidates."),
        ("We want", "the best mix of fuel, delay and comfort, for 4 sets of priorities."),
        ("We must", "never choose an unsafe or impossible plan, whatever the priorities."),
        ("It uses", "the plans from Red flag; CO₂ follows the fuel."),
        ("Method", "weighted sum: fuel, delay and comfort each scaled from 0 to 1; unsafe plans removed first."),
    ])
