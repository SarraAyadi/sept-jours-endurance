"""Page 5 « Briefing » : plans complets comparés par la somme pondérée (multi-objectif, M5).

Chapitre 5/5 de l'histoire. Les plans viennent des quatre modèles (Q-C, Q-D, Phase I, Q-B) ;
sécurité et faisabilité sont des contraintes dures (un plan dangereux ou impossible est écarté
AVANT la comparaison) ; les plans restants sont comparés par somme pondérée normalisée sur
carburant, durée et confort, avec 4 jeux de poids (H). Émissions proportionnelles au carburant :
indicateur, pas critère. Cours, partie 1 : somme pondérée, contraintes dures, table des gains.
Calcul préparé au démarrage (≈ 2 s par situation) par src/models/multiobjective.py.

Écran (maquette validée le 20/11/2026, D-E6-12) : même situation que la page 4 ; titre et gros
chiffre CALCULÉS ; cartes des plans (écartés grisés avec un tampon écrit, choisi en sarcelle) ;
le vote des quatre priorités ; la fiche de briefing à télécharger.
"""
import math
from collections import Counter

import pandas as pd
import streamlit as st

from app import calculs, commun, moteur
from app import graphiques as gr
from app.commun import GRIS_FONCE, NOIR, NUIT, SARCELLE, motif_en, nb, nom_port, usd

NOMS = {"route_directe": "Direct route", "contournement": "Detour", "contournement_retard": "Detour, late is OK",
        "contournement_confort": "Comfort detour", "remplacement": "Replace the stop (Q-B)",
        "suppression": "Skip the stop (Q-B)", "attendre_barcelone": "Wait in Barcelona"}
VERBES = {"route_directe": "go straight", "contournement": "go around", "contournement_retard": "go around, even late",
          "contournement_confort": "go around", "remplacement": "change the stop", "suppression": "skip the stop",
          "attendre_barcelone": "wait in Barcelona"}
LIB = {"economique": "Cheapest", "ponctuel": "On time", "confort": "Comfort", "equilibre": "Balanced"}
CHIFFRES = {1: "One", 2: "Two", 3: "Three", 4: "Four"}

cfg = commun.config()
sig = commun.signature()
JEUX = cfg.v("routage.jeux_de_poids")   # les mêmes 4 jeux pour la route (Q-D) et pour M5
nom, hs_max = commun.situation(cfg)
R = calculs.reagir(nom, hs_max, sig)
pire_mer = max(l["directe"]["hs_pire_m"] for l in R["legs"])
commun.entete(5, pire_mer, f"WORST SEA ON THE PLANNED ROUTE · {nb(pire_mer, 1)} m")
nom, hs_max = commun.boutons_situation(cfg)
M = calculs.m5(nom, hs_max, sig)

if M["erreur"]:
    commun.alerte("CANNOT COMPUTE.", M["erreur"])
    st.stop()

# ----------------------------------------------------------------------------- contrôle (recalcul = fichiers)
syn = commun.lire("e5/sensibilite_hs_max.csv")
ok = None
if syn is not None:
    l = syn[(syn.rejeu == nom) & (syn.hs_max_m == hs_max)]
    if len(l):
        l = l.iloc[0]
        fichier = {j: str(l.get(f"m5_{j}")) for j in JEUX if pd.notna(l.get(f"m5_{j}"))}
        calcul = {j: " = ".join(r) for j, r in M.get("recommandes", {}).items()}
        ok = fichier == calcul
        if not ok:
            commun.alerte("MISMATCH.", "The live M5 differs from resultats/e5: run python -m src.models.reagir.")

# ----------------------------------------------------------------------------- l'histoire (calculée)
admissibles = [p for p in M["plans"] if p["admissible"]]
rec = M.get("recommandes", {})
votes = Counter(r[0] for r in rec.values() if len(r) == 1)
if not admissibles:
    commun.histoire("No safe plan. The tool stays silent; the captain decides.", 0, "safe plans",
                    "Every plan on the table is unsafe or impossible at this limit.")
elif len(admissibles) == 1:
    seul = admissibles[0]["nom"]
    commun.histoire("When one safe plan is left, safety has already decided.", 1, "safe plan",
                    f"Same choice for all four priorities: {VERBES.get(seul, seul)}.")
else:
    tete, k = votes.most_common(1)[0] if votes else (None, 0)
    if k == len(JEUX):
        titre = f"All four priorities agree: {VERBES.get(tete, tete)}."
    else:
        autres = [f"{LIB[j]} says {VERBES.get(r[0], r[0])}" for j, r in rec.items() if r[0] != tete]
        titre = f"{CHIFFRES.get(k, k)} priorities say {VERBES.get(tete, tete)}. " + ". ".join(autres) + "."
    commun.histoire(titre, k, "priorities agree", f"{len(admissibles)} safe plans on the table.",
                    suffixe=f" of {len(JEUX)}")

# ----------------------------------------------------------------------------- cartes des plans et vote
choisis = {}
for jeu, r in rec.items():
    for n in r:
        choisis.setdefault(n, []).append(LIB[jeu])
cartes = []
for p in M["plans"]:
    if p["admissible"] and p["nom"] in choisis:
        cartes.append(f'<div class="plan choisi"><div class="nom">{NOMS.get(p["nom"], p["nom"])}</div>'
                      f'<span class="tampon vert">✓ CHOSEN</span><div class="pourquoi">by '
                      f'{", ".join(choisis[p["nom"]])}</div></div>')
    elif p["admissible"]:
        cartes.append(f'<div class="plan"><div class="nom">{NOMS.get(p["nom"], p["nom"])}</div>'
                      f'<span class="tampon">SAFE</span><div class="pourquoi">safe, but no priority picks it</div></div>')
    else:
        tampon, raison = motif_en(p["motif"])
        cartes.append(f'<div class="plan ecarte"><div class="nom">{NOMS.get(p["nom"], p["nom"])}</div>'
                      f'<span class="tampon rouge">{tampon}</span><div class="pourquoi">{raison}</div></div>')
st.markdown("**The plans on the table**")
commun.intro("<b>Every plan the tool considered for this storm.</b> Unsafe or impossible plans are crossed out "
             "first; then four sets of priorities (cheapest, on time, comfort, balanced) vote among the safe ones "
             "(weighted sum, " + commun.cite("C1") + ").")
st.markdown('<div class="plans">' + "".join(cartes) + "</div>", unsafe_allow_html=True)
if rec:
    st.markdown("**Four priorities vote**")
    st.markdown('<div class="votes">' + "".join(
        f'<div><span class="qui">{LIB[j]} votes</span><b>{" = ".join(NOMS.get(x, x) for x in r)}</b></div>'
        for j, r in rec.items()) + "</div>", unsafe_allow_html=True)
_exclus = len(M["plans"]) - len(admissibles)
commun.cle_de_lecture(
    [("cadre-double", NUIT, "Double frame, ✓ CHOSEN: picked by a priority"),
     ("cadre", NUIT, "Plain frame, SAFE: safe, but picked by no one"),
     ("cadre-tirets", GRIS_FONCE, "Dashed, crossed out: excluded, with the reason")],
    [f"<b>{len(admissibles)}</b> safe plans out of {len(M['plans'])}; <b>{_exclus}</b> excluded by safety or "
     "feasibility.",
     (f"<b>{len(choisis)}</b> plan(s) chosen by at least one of the {len(JEUX)} priorities." if choisis
      else "No safe plan: no priority can vote."),
     "No weighting can buy back an unsafe or impossible plan."])

# ----------------------------------------------------------------------------- fiche de briefing (anglais)
e4 = commun.lire("e4/cote_a_cote.csv")
tot = commun.lire("e3/climat_total.csv")
from src.climate import semaine_de  # noqa: E402
from src.weather import real_field as rf  # noqa: E402
w = int(semaine_de([rf.rejeu(cfg, nom)[1]])[0])
pw = tot[tot.semaine == w].iloc[0] if tot is not None else None
att = R["attente"]
fiche = [f"# Briefing: {calculs.REJEUX[nom]}, safety limit {nb(hs_max, 1)} m (H)", "",
         "Ship: MSC Meraviglia · the La Goulette loop · all times in UTC.", "", "## Prepare (calendar)"]
if pw is not None:
    fiche.append(f"- Week {w}: {nb(pw.troncons_mer_forte, 2)} legs in rough sea per cruise on average over 30 years "
                 f"[{nb(pw.ic_bas, 2)}; {nb(pw.ic_haut, 2)}]; real season: 0.18.")
fiche += ["", "## Tune (timetable)"]
if e4 is not None:
    g4 = e4.set_index("indicateur")
    fiche.append(f"- Summer timetable: new speeds save {nb(g4.loc['Gain (%)', 'A_110h_mer_fixees'], 2)}% with the "
                 f"same 110 h at sea; shorter stops save up to {nb(g4.loc['Gain (%)', 'B_escales_raccourcies_borne_haute'], 2)}%. "
                 "Minimum stop in Marseille: 7.19 h (max flow).")
fiche += ["", "## React (red flag)",
          f"- Closed ports: {', '.join(nom_port(p) for p in R['F']) or 'none'}; stops: "
          f"{commun.decision_en(R['qb']['decision'])}."]
if att is None:
    fiche.append("- Way home to La Goulette at the published hour.")
elif att["statut"] == "attente":
    fiche.append(f"- Way home blocked at the published hour: wait {nb(att['attente_h'])} h in "
                 f"{nom_port(att['origine'])}, leave {att['depart_utc']}.")
fiche += ["", "## Decide (weighted plans)"]
if rec:
    for jeu, r in rec.items():
        fiche.append(f"- {LIB[jeu]}: {' = '.join(NOMS.get(x, x) for x in r)}.")
else:
    fiche.append("- No safe plan: the decision is outside the tool.")
fiche += ["", "## To say", "- Safety limit, penalties, weights and Marseille capacities are assumptions (H): "
          "results are given by tipping points.",
          "- Real decisions during Harry: found 3 times out of 4 at each limit, never 4 out of 4 (page 4)."]
texte = "\n".join(fiche)
# ---- ce que ça veut dire (chiffres calculés ici, D-E6-21)
par_nom = {p["nom"]: p for p in M["plans"]}
puces = []
if not admissibles:
    puces.append(("The tool does not pretend.", f"All {len(M['plans'])} plans fail at this limit: it recommends nothing.",
                  "the captain decides, with the reasons in hand"))
elif len(admissibles) == 1:
    puces.append(("Safety decided, not the weights.",
                  f"{len(M['plans']) - 1} of the {len(M['plans'])} plans were unsafe or impossible.",
                  "no debate needed: act early"))
else:
    d_, c_ = par_nom.get("route_directe"), par_nom.get("contournement_confort")
    if d_ and c_ and d_["admissible"] and c_["admissible"]:
        puces.append(("Comfort has a price, and now it has a number.",
                      f"The comfort detour costs {usd(c_['cout_usd'] - d_['cout_usd'])} more and spares "
                      f"{nb(d_['inconfort_mer_h'] - c_['inconfort_mer_h'], 1)} h of rough sea.",
                      "offer it when guests' comfort comes first"))
eq = rec.get("equilibre")
if eq and len(eq) == 1 and eq[0] in par_nom:
    puces.append(("Emissions follow fuel.",
                  f"The balanced choice emits {nb(par_nom[eq[0]]['co2_t'])} t of CO₂ on this cruise; EU carbon "
                  "costs are already in the fuel bill.", "less fuel, less CO₂: one goal, not two"))
if puces:
    moteur.lecture(puces)
moteur.puzzles([moteur.carte_choice()])
st.download_button("⬇ Download the briefing sheet (1 page)", texte.encode("utf-8"),
                   file_name=f"briefing_{nom}_limit{hs_max:.1f}.md", mime="text/markdown")

commun.suivant(5)

# ----------------------------------------------------------------------------- Details
with commun.details():
    if not admissibles and att is not None and att["origine"] != "ESBCN":
        commun.phrase(f"<b>Limit (D-E5-08).</b> The last planned stop is closed: the way home leaves from "
                      f"{nom_port(att['origine'])} after {nb(att['attente_h'])} h of waiting (page 4), but the "
                      "« wait » plan of M5 assumes Barcelona is open. This case is not compared.")
    lignes = []
    for p in M["plans"]:
        pareto = p["nom"] in M.get("pareto", [])
        lignes.append({"Plan": NOMS.get(p["nom"], p["nom"]),
                       "Status": ("safe" + (" · Pareto" if pareto else "")) if p["admissible"] else "OUT",
                       "Fuel (t)": nb(p["carburant_t"], 1), "Late (h)": nb(p["retard_h"], 1),
                       "Discomfort (h)": nb(p["confort_h"], 1), "CO₂ (t)": nb(p["co2_t"], 0),
                       "Highest wave (m)": nb(p["hs_pire_m"], 2),
                       "Why out": motif_en(p["motif"])[1] if not p["admissible"] else ""})
    st.dataframe(pd.DataFrame(lignes), hide_index=True, width="stretch")
    st.caption("Safety (waves ≤ limit) and feasibility (Phase I = 0) are hard constraints: no weighting buys back an "
               "excluded plan. Discomfort = hours at sea above 2.5 m + lost port hours (H). CO₂ = 3.114 t per tonne "
               "of fuel at sea, 3.206 in port: emissions follow fuel.")
    if "scores" in M:
        c1, c2 = st.columns([3, 2])
        with c1:
            commun.intro("<b>Each safe plan, placed by fuel (across) and discomfort (up).</b> Down and to the left is "
                         "better; a plan is « not beaten » when no other plan is better on both.")
            st.plotly_chart(gr.nuage_plans(M["plans"], NOMS, M["pareto"]), config=gr.CONFIG, width="stretch")
            _ad = [q for q in M["plans"] if q["admissible"]]
            _eco = min(_ad, key=lambda q: q["carburant_t"])
            _conf = min(_ad, key=lambda q: q["confort_h"])
            commun.cle_de_lecture(
                [("rond-plein", SARCELLE, "Not beaten by any plan (Pareto)"),
                 ("rond", NOIR, "Beaten: another plan is better on both"),
                 ("texte:t →", NOIR, "Across: fuel, further left is better"),
                 ("texte:h ↑", NOIR, "Up: discomfort and lost port time")],
                [f"<b>{len(M['pareto'])}</b> of {len(_ad)} safe plans are not beaten.",
                 f"Least fuel: <b>{NOMS.get(_eco['nom'], _eco['nom'])}</b> ({nb(_eco['carburant_t'], 1)} t).",
                 f"Most comfortable: <b>{NOMS.get(_conf['nom'], _conf['nom'])}</b> ({nb(_conf['confort_h'], 1)} h)."])
        with c2:
            sc = M["scores"].copy()
            aff = pd.DataFrame({"Plan": [NOMS.get(i, i) for i in sc.index]})
            for jeu in sc.columns:
                mini = sc[jeu].min()
                aff[LIB.get(jeu, jeu)] = [nb(v, 3) + (" ◀" if abs(v - mini) < 1e-9 else "") for v in sc[jeu]]
            st.dataframe(aff, hide_index=True, width="stretch")
            st.caption("Score = weighted sum of criteria scaled between the best and the worst of the pay-off table "
                       "(0 = best). ◀: plan picked by this weighting.")
            st.caption("Weights (fuel · time · comfort): " + "; ".join(
                f"{LIB[j]} {nb(v['carburant'], 2)} · {nb(v['duree'], 2)} · {nb(v['confort'], 2)}"
                for j, v in JEUX.items()) + ".")
            if M.get("non_supportes"):
                commun.phrase("Plans not beaten that no weighting picks: "
                              + ", ".join(NOMS.get(n, n) for n in M["non_supportes"])
                              + ". Known limit of the weighted sum (ε-constraint: future work).")
            marges = {j: m for j, m in M.get("marges", {}).items() if not (isinstance(m, float) and math.isnan(m))}
            if marges:
                st.caption("Margin over the next plan: " + "; ".join(f"{LIB[j]} {nb(m, 2)}" for j, m in marges.items())
                           + ".")
    st.markdown("**Briefing sheet**")
    with st.container(border=True):
        st.markdown(texte.replace("# Briefing", "#### Briefing", 1).replace("\n## ", "\n##### "))
    st.caption("To print it: Ctrl+P in the browser (readable in black and white).")
    if ok is not None:
        commun.controle(ok, "live M5 = columns m5_* of resultats/e5/sensibilite_hs_max.csv.", "")
    commun.hypotheses([
        "4 weightings (cheapest, on time, comfort, balanced), without a source.",
        "Speed cap of 16 knots in rough sea; 3 h of delay accepted for detour plans.",
        "A finite set of plans: the ranking says nothing about a plan that was not built.",
    ])
    commun.source("src/models/multiobjective.py (M5) run on the real weather; same results as the m5_* columns of "
                  "resultats/e5/sensibilite_hs_max.csv.")

commun.sources_chapitre(5)                     # sources de ce chapitre, cliquables (D-E6-31)
