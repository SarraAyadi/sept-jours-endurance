"""Page 3 « Tuning » (Réglages) : audit de l'horaire publié (Q-C) et flot de Marseille (Q-E).

Chapitre 3/5 de l'histoire (acte 2, « régler »). Lit resultats/e4 (validé sur la machine de Sarra
le 19 novembre 2026) et relance les deux modèles quand on change un réglage « What if » (< 1 s) :
* Q-E : flot maximal et coupe minimale (berthing.py) -> durée minimale d'escale ;
  cours, partie 2 : flots, Ford-Fulkerson, coupe minimale ; partie 1 : sa PL duale ;
* Q-C : PL d'audit (schedule_audit.py), variantes A et B (reglages.py), variables duales ;
  cours, partie 1 : Programmation Linéaire, dualité, sensibilité.
Avec les réglages de config.yaml, le recalcul redonne resultats/e4 (contrôle dans « Details »).

Écran (maquette validée le 20/11/2026, D-E6-12) : un titre, UN gros chiffre (ce que coûte une heure
d'escale de plus), deux visuels (valeur d'une heure par escale ; débarquement à Marseille), « Next ».
"""
import pandas as pd
import streamlit as st

from app import calculs, commun, moteur
from app import graphiques as gr
from app.commun import GRIS_CLAIR, GRIS_FONCE, NOIR, NUIT, ROUGE, SARCELLE, nb, nom_port, usd
from src.models import reglages as rg

cfg = commun.config()
hs_ete = commun.lire("e3/hs_saison_troncons.csv")
hs_moy = float(hs_ete.hs_moy_moyenne_m.mean()) if hs_ete is not None else 0.6
commun.entete(3, hs_moy, f"SUMMER SEA · WAVES {nb(hs_moy, 1)} m ON AVERAGE")

# ----------------------------------------------------------------------------- réglages visibles (H), D-E6-24
# Deux rangées de boutons (comme sur Red flag) au lieu d'une fenêtre « What if » qui cachait le titre.
# Le choix voyage dans l'adresse (?fenetre=0.5&terre=1.0) : chaque scénario a sa capture de secours.
DELTA0, PART0 = float(cfg.v("escales.delta_fenetre_h")), float(cfg.v("escales.part_passagers_a_terre"))
FENETRES, PARTS = [0.0, 0.5, 1.0, 2.0], [0.6, 0.7, 0.8, 0.9, 1.0]


def _url(cle: str, valeurs: list[float], defaut: float) -> float:
    try:
        v = float(st.query_params.get(cle, defaut))
    except ValueError:
        return defaut
    return v if v in valeurs else defaut


if st.session_state.get("_tuning_init") is None:                 # arrivée sur la page : on lit l'adresse
    st.session_state["w_delta"] = _url("fenetre", FENETRES, DELTA0)
    st.session_state["w_part"] = _url("terre", PARTS, PART0)
    st.session_state["_tuning_init"] = True


def _rapport():
    st.session_state["w_delta"], st.session_state["w_part"] = DELTA0, PART0


c1, c2, c3 = st.columns([4, 5, 2], vertical_alignment="bottom")
with c1:
    choix_d = st.segmented_control(
        "Time window around the published hours", FENETRES, key="w_delta",
        format_func=lambda x: f"±{x:g} h" + (" · report" if x == DELTA0 else ""))
with c2:
    choix_p = st.segmented_control(
        "Guests going ashore in Marseille", PARTS, key="w_part",
        format_func=lambda x: f"{x:.0%}" + (" · report" if x == PART0 else ""))
with c3:
    st.button("↺ Back to the report", on_click=_rapport, width="stretch")
delta = float(choix_d) if choix_d is not None else st.session_state.get("_delta_prec", DELTA0)
part = float(choix_p) if choix_p is not None else st.session_state.get("_part_prec", PART0)
st.session_state["_delta_prec"], st.session_state["_part_prec"] = delta, part
defaut = delta == DELTA0 and part == PART0
for cle, val, val0 in (("fenetre", delta, DELTA0), ("terre", part, PART0)):
    if val == val0:
        st.query_params.pop(cle, None)
    else:
        st.query_params[cle] = f"{val:g}"

res = calculs.audit(delta, part)
A, B, fl = res["A"], res["B"], res["flot"]
tA, tB = A.totaux, B.totaux
ecart = None
if not defaut:
    st.markdown(f'<div class="scenario">Scenario: window ± {delta:g} h, {part:.0%} of guests ashore. '
                "Live figures, not the report's.</div>", unsafe_allow_html=True)
else:
    try:
        ecart = calculs.controle_e4(res)
        if ecart >= 1e-2:
            commun.alerte("MISMATCH.", "The live result differs from resultats/e4: run python -m src.models.reglages.")
    except commun.FichierAbsent as e:
        commun.alerte("MISSING FILE.", str(e))

# ----------------------------------------------------------------------------- l'histoire
ordre = [p for p in res["q4"].to_id[:-1]]
vh = calculs.valeur_heure(B, ordre)                 # une heure de moins : valeur et règle qui bloque
vedette = calculs.chiffre_vedette(vh)
nom_v = nom_port(vedette.port_id)
libelle_v = {"minimum stop": f"one hour less in {nom_v} is worth",
             "leave earlier": f"leaving {nom_v} one hour earlier is worth",
             "arrive later": f"arriving in {nom_v} one hour later is worth"}.get(vedette.regle, "one hour less in port")
tient = ("Held by its minimum stop: the time the gangways need." if vedette.regle == "minimum stop" else
         f"Held by the published hours (± {delta:g} h), not by the gangways.")
commun.histoire(
    "The timetable is already fast. Port time is the real price.",
    float(vedette.valeur_usd_h), libelle_v,
    f"{tient} New speeds alone save only {nb(tA['gain_pct'], 2)}% per cruise.",
    prefixe="$")

g, d = st.columns([2, 3])
with g:
    commun.intro("<b>What one hour less in each port is worth.</b> A linear program re-plans the timetable at the "
                 "lowest fuel cost; for each stop, it tells which rule holds it and what one hour of slack would save "
                 "(duality, " + commun.cite("C1") + ").")
    st.plotly_chart(gr.barres_heure_moins(vh), config=gr.CONFIG, width="stretch")
    _n_min = int((vh.famille == "escale_min").sum())
    commun.cle_de_lecture(
        [("carre-plein", SARCELLE, "Solid: held by its minimum stop (gangways)"),
         ("hachures", GRIS_FONCE, f"Hatched: held by the published hours (± {delta:g} h)"),
         ("texte:$", NOIR, "Bar: USD saved per cruise by one hour of slack")],
        [f"Top: <b>{nom_v}</b>, {usd(vedette.valeur_usd_h)} ({vedette.regle}).",
         f"<b>{_n_min}</b> stop(s) held by the gangways, <b>{len(vh) - _n_min}</b> by the published hours.",
         "Shorter stop → more time at sea → slower ship → much less fuel."])
with d:
    st.markdown(f'<div class="sonde-mrs"><b>{nb(fl["s_min_h"], 2)} h</b>everyone off and back on in Marseille '
                f'({part:.0%} of guests ashore)</div>', unsafe_allow_html=True)
    commun.intro("<b>How fast the guests can get off in Marseille.</b> Each arrow is one step from the ship to the "
                 "city, with its capacity; the narrowest point (the maximum flow, " + commun.cite("C5") + ") sets the "
                 "minimum stop. Capacities are assumptions (H): the terminal " + commun.cite("D21") + " does not "
                 "publish them.")
    st.plotly_chart(gr.reseau_flot(cfg.v("marseille.debarquement.arcs"), fl["flot_deb"], fl["coupe_deb"],
                                   "navire", "ville", "Getting passengers off in Marseille", hauteur=340),
                    config=gr.CONFIG, width="stretch")
    _coupe = lambda c: ", ".join(f"{gr._noeud(u)} → {gr._noeud(v)}" for u, v, _ in c)
    CLE_FLOT = [("carre-plein", NUIT, "Square: start and end"), ("rond", NOIR, "Circle: one step of the way"),
                ("trait", SARCELLE, "Teal: passengers flow here"), ("fin", GRIS_CLAIR, "Light grey: not used"),
                ("tirets", ROUGE, "Red dashed, LIMIT: the minimum cut"),
                ("texte:f / c", NOIR, "Flow / capacity, passengers per hour")]
    commun.cle_de_lecture(
        CLE_FLOT,
        [f"Max flow: <b>{nb(fl['phi_deb'])} passengers per hour</b>; the limit is {_coupe(fl['coupe_deb'])}.",
         f"Everyone off in <b>{nb(fl['t_deb_h'], 2)} h</b>; minimum stop <b>{nb(fl['s_min_h'], 2)} h</b>.",
         "More guests ashore = a longer stop; the gangways' speed does not change."])

# La part à terre ne change-t-elle rien ici ? (même fenêtre, part du rapport) : on le dit.
if part != PART0:
    vh0 = calculs.valeur_heure(calculs.audit(delta, PART0)["B"], ordre)
    if (vh0.famille.tolist() == vh.famille.tolist()
            and (vh0.valeur_usd_h - vh.valeur_usd_h).abs().max() < 1.0):
        st.markdown(f'<div class="scenario">With ± {delta:g} h, the published hours hold every stop before the '
                    f"gangways do: the share of guests ashore changes nothing here, except Marseille's minimum stop "
                    f"({nb(fl['s_min_h'], 2)} h).</div>", unsafe_allow_html=True)

# ---- ce que ça veut dire (chiffres calculés ici, D-E6-21)
import networkx as nx
arcs = cfg.v("marseille.debarquement.arcs")
G = nx.DiGraph()
G.add_weighted_edges_from(arcs, weight="capacity")
v1, (S1, _) = nx.minimum_cut(G, "navire", "ville")
for u, w in [(u, w) for u, w in G.edges if u in S1 and w not in S1]:   # on lève le goulot actuel
    G[u][w]["capacity"] = float("inf")
v2, (S2, _) = nx.minimum_cut(G, "navire", "ville")
suivant_ = sorted({gr._noeud(u) for u, w in G.edges if u in S2 and w not in S2})
puces = [("The published timetable is already close to the best.",
          f"New speeds alone save {nb(tA['gain_pct'], 2)}% ({usd(tA['gain_usd'])}) per cruise.", "keep it; look for savings in port"),
         ("The money is in port time.",
          f"Shorter stops could save up to {nb(tB['gain_pct'], 2)}% ({usd(tB['gain_usd'])}) per cruise "
          "(best case).", "")]
fen = vh[vh.famille.isin(["dep_tot", "arr_tard"])].sort_values("valeur_usd_h", ascending=False)
mini = vh[vh.famille == "escale_min"].sort_values("valeur_usd_h", ascending=False)
if len(mini):
    m0 = mini.iloc[0]
    autres = [f"{nom_port(p)} {usd(x)}" for p, x in zip(mini.port_id[1:], mini.valeur_usd_h[1:])]
    puces.append((f"{nom_port(m0.port_id)} is held by its minimum stop.",
                  f"One hour less there is worth {usd(m0.valeur_usd_h)}"
                  + (f" ({', '.join(autres)}" + ("; shore power makes Marseille cheaper" if "FRMRS" in set(mini.port_id) else "")
                     + ")." if autres else "."),
                  "faster gangways shorten it"))
if len(fen):
    noms_f = [nom_port(p) for p in fen.port_id]
    liste = ", ".join(noms_f[:-1]) + " and " + noms_f[-1] if len(noms_f) > 1 else noms_f[0]
    puces.append((f"{liste} {'are' if len(noms_f) > 1 else 'is'} held by the published hours, not by the gangways.",
                  f"One hour of slack there is worth up to {usd(fen.valeur_usd_h.iloc[0])}: leave earlier or arrive later.",
                  "ask these ports for wider slots"))
puces.append(("In Marseille, the gangways set the pace.",
              f"They let {nb(v1)} guests per hour off. Faster gangways help up to {nb(v2)} per hour; then the "
              f"{', '.join(suivant_[:-1]) + ' and ' + suivant_[-1] if len(suivant_) > 1 else suivant_[0]} "
              "become the limit.", "add gangway capacity before anything else"))
moteur.lecture(puces)
moteur.puzzles([moteur.carte_flow(), moteur.carte_timetable(int(cfg.v("lineaire.n_tangentes")))])
commun.suivant(3)

# ----------------------------------------------------------------------------- Details
with commun.details():
    commun.tuiles([
        ("Fuel at sea, published", f"{nb(tA['carburant_mer_publie_t'], 1)} t", f"{usd(tA['cout_publie_usd'])} per cruise"),
        ("A · new speeds", f"{nb(tA['gain_pct'], 2)}%", f"{usd(tA['gain_usd'])} saved · same 110 h at sea", True),
        ("B · shorter stops", f"{nb(tB['gain_pct'], 2)}%", f"{usd(tB['gain_usd'])} · best case (upper bound)"),
        ("Marseille stop", f"{nb(fl['s_min_h'], 2)} h", "minimum, from the max flow"),
    ])
    st.markdown("")
    noms = {"Heures en mer": "Hours at sea", "Heures à quai (5 escales)": "Hours in port (5 stops)",
            "Carburant en mer (t)": "Fuel at sea (t)", "Coût en mer (USD)": "Cost at sea (USD)",
            "Coût à quai, hors Marseille branché (USD)": "Cost in port, except Marseille on shore power (USD)",
            "Coût total (USD)": "Total cost (USD)", "Gain par croisière (USD)": "Saving per cruise (USD)",
            "Gain (%)": "Saving (%)"}
    t = calculs.cote_a_cote(res)
    t = pd.DataFrame({"": [noms.get(i, i) for i in t.indicateur]} | {
        c2: [nb(v, 2 if "%" in i else 1 if ("(t)" in i or "Heures" in i) else 0) for v, i in zip(t[c1], t.indicateur)]
        for c1, c2 in (("horaire_publie", "Published"), ("A_110h_mer_fixees", "A. Same 110 h at sea"),
                       ("B_escales_raccourcies_borne_haute", "B. Shorter stops (best case)"))})
    st.dataframe(t, hide_index=True, width="stretch")
    st.caption("A keeps the stops and the 110 h at sea: only speeds change. B shortens stops down to the "
               "technical minimum from the Marseille flow: a ceiling, since passengers' time ashore has no value "
               "in the Linear Programme (D-E4-02).")

    st.markdown("**One hour less in port: every stop, and the rule that holds it**")
    st.dataframe(pd.DataFrame({"port": [nom_port(p) for p in vh.port_id], "held by": vh.regle,
                               "one hour less is worth (USD)": [nb(x) for x in vh.valeur_usd_h]}),
                 hide_index=True, width="stretch")
    st.markdown("**Dual variables (B): every binding constraint**")
    commun.intro("<b>Every rule that binds the tuned timetable.</b> The bar is its dual value: what one hour of "
                 "slack on that rule would save. A rule with slack is worth nothing and is not shown.")
    duals = B.duals[B.duals.sature & (B.duals.dual_usd_par_h.abs() > 1e-4)
                    & B.duals.famille.isin(["escale_min", "arr_tard", "dep_tot", "arr_tot", "dep_tard"])]
    st.plotly_chart(gr.barres_duals(duals), config=gr.CONFIG, width="stretch")
    _top = duals.assign(v=duals.dual_usd_par_h.abs()).sort_values("v").iloc[-1] if len(duals) else None
    commun.cle_de_lecture(
        [("carre-plein", SARCELLE, "Minimum stop (from the Marseille flow)"),
         ("hachures", GRIS_FONCE, "Arrival or departure window (± h, H)"),
         ("texte:USD/h", NOIR, "Bar: |dual|, USD per hour of slack")],
        ([f"<b>{len(duals)}</b> binding constraints; the largest: <b>{nom_port(_top.port_id)}</b> "
          f"({usd(abs(_top.dual_usd_par_h))} per hour)."] if _top is not None else [])
        + ["Not binding → dual = 0 (complementary slackness): not shown.",
           f"Variant A: one more hour at sea saves {usd(abs(tA.get('dual_mer_totale_usd_par_h', float('nan'))))}."])
    st.caption("Minimisation solved with HiGHS: the dual is read directly (notes 5.0 bis). Variant A: the duals of "
               "the fixed stops are not unique (degenerate LP, D-E4-07).")

    st.markdown("**Stops: published and tuned (B), in UTC**")
    commun.intro("<b>Each port stop on a time line.</b> White: the published stop; teal: the stop the linear "
                 "program would keep (B). The gap is time given back to the sea.")
    st.plotly_chart(gr.chronogramme(B.horaire), config=gr.CONFIG, width="stretch")
    _hz = B.horaire[B.horaire.seq.between(1, len(B.horaire) - 2)]
    _pub, _aud = float(_hz.escale_publiee_h.sum()), float(_hz.escale_auditee_h.sum())
    _cut = _hz.assign(d=_hz.escale_publiee_h - _hz.escale_auditee_h).sort_values("d").iloc[-1]
    commun.cle_de_lecture(
        [("cadre", NOIR, "White bar: stop in the published timetable"),
         ("carre-plein", SARCELLE, "Teal bar: stop tuned by the LP (B)"),
         ("texte:9.00 h", NOIR, "Inside the bar: length of the stop"),
         ("texte:UTC", NUIT, "Across: date and hour, UTC")],
        [f"In port: <b>{nb(_pub, 1)} h</b> published → <b>{nb(_aud, 1)} h</b> tuned: "
         f"{nb(_pub - _aud, 1)} h given back to the sea.",
         f"Biggest cut: <b>{nom_port(_cut.port_id)}</b>, {nb(_cut.escale_publiee_h, 2)} → "
         f"{nb(_cut.escale_auditee_h, 2)} h.",
         "B is a ceiling: guests' time ashore has no value in the LP."])

    commun.intro("<b>The same network, the other way:</b> the guests come back on board before the ship leaves "
                 "Marseille.")
    st.plotly_chart(gr.reseau_flot(cfg.v("marseille.embarquement.arcs"), fl["flot_emb"], fl["coupe_emb"],
                                   "ville", "navire", "Getting passengers back on board in Marseille"),
                    config=gr.CONFIG, width="stretch")
    commun.cle_de_lecture(
        CLE_FLOT,
        [f"On board: <b>{nb(fl['phi_emb'])} passengers per hour</b>, {nb(fl['t_emb_h'], 2)} h; the limit is "
         f"{_coupe(fl['coupe_emb'])}.",
         f"Off: {nb(fl['phi_deb'])} per hour, {nb(fl['t_deb_h'], 2)} h · fixed operations {nb(fl['s0_h'], 2)} h (H).",
         "Ford-Fulkerson (NetworkX) and the LP give the same value and the same cut "
         f"({_coupe(fl['coupe_deb_pl'])}; {_coupe(fl['coupe_emb_pl'])})."])

    s1, s2 = st.columns(2)
    with s1:
        sens = commun.lire("e4/sensibilite_fenetre.csv")
        if sens is not None:
            p = sens.pivot(index="delta_h", columns="variante", values="gain_pct").reset_index()
            p.columns = ["Window ± h", "Saving A (%)", "Saving B (%)"]
            st.dataframe(p.map(lambda x: nb(x, 2) if isinstance(x, float) else x), hide_index=True, width="stretch")
            st.caption("resultats/e4/sensibilite_fenetre.csv. No window: no saving; the LP gives back the published "
                       "timetable.")
    with s2:
        q5 = commun.scenarios_q5()
        if q5 is None:
            st.caption("Neo4j offline: Q5 trace not shown.")
        else:
            e4 = q5[q5.scenario.str.startswith("E4")]
            st.dataframe(pd.DataFrame([{"Scenario (Q5)": r.scenario, "saving (USD)": nb(r.kpis.get("gain_usd")),
                                        "stops at minimum": r.kpis.get("escales_saturees", "")}
                                       for r in e4.itertuples()]), hide_index=True, width="stretch")
            st.caption("Scenario nodes written by Q5 (EVALUATES relation to the Route).")

    if defaut and ecart is not None:
        commun.controle(ecart < 1e-2, f"live recompute = resultats/e4/cote_a_cote.csv (max gap {nb(ecart, 4)}). "
                        f"Inputs: {res['source']}.", "")
    commun.hypotheses([
        f"Time window ± {nb(DELTA0, 1)} h around the published hour.",
        "Marseille terminal capacities: orders of magnitude, no published figures.",
        f"{PART0:.0%} of passengers go ashore (worst case); Marseille's minimum stop used for the other ports.",
        "Fuel calibrated on EU MRV (2019, 2022): F_hotel = 2.648 t/h, k = 8.767·10⁻⁴ (D-E4-09).",
        "Summer waves from step E3 on each leg (0.51 to 0.77 m).",
    ])
    commun.source("resultats/e4 (python -m src.models.reglages); live recompute by src/models/schedule_audit.py and "
                  "src/models/berthing.py; config.yaml.")

commun.sources_chapitre(3)                     # sources de ce chapitre, cliquables (D-E6-31)
