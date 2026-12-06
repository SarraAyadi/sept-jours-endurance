"""Page 2 « Calendar » (Calendrier) : climat sur 52 semaines et 30 ans (Q-A).

Chapitre 2/5 de l'histoire (acte 1, « préparer »). Lit resultats/e3 (python -m src.climate, validé
sur la machine de Sarra le 19 novembre 2026). Rien n'est recalculé : le rééchantillonnage
(5 000 tirages) est lent. Statistique de préparation des données (ERA5-Ocean, 1996 à 2025) :
elle fixe le Hs de saison de la PL de Q-C et la semaine rejouée par Dijkstra (Q-D).

Écran (maquette validée le 20/11/2026, D-E6-12) : un titre, UN gros chiffre (le décalage de la
saison, en semaines), un curseur de semaine qui pilote la carte de chaleur et la vraie carte.
"""
import pandas as pd
import streamlit as st

from app import commun, moteur
from app import graphiques as gr
from app.commun import ECHELLE_MER, FOND, NOIR, NUIT, SARCELLE, nb

MOIS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
        "November", "December"]

cfg = commun.config()
commun.style()
s, t, sens = (commun.lire(f"e3/{f}.csv") for f in ("climat_semaines", "climat_total", "sensibilite_seuil"))
if s is None or t is None or sens is None:
    st.stop()


def date_semaine(w: int, plus_jours: int = 0) -> pd.Timestamp:
    """Premier jour de la semaine w (colonne « debut » de E3, jj/mm), en 2026, décalé de plus_jours."""
    j, m = t.loc[t.semaine == w, "debut"].iloc[0].split("/")
    return pd.Timestamp(2026, int(m), int(j)) + pd.Timedelta(days=plus_jours)


saison = tuple(cfg.v("climat.saison")["semaines"])
ref = sens[sens.seuil_m.round(2) == float(cfg.v("navire_meteo.hs_confort_m"))].iloc[0]
calme = tuple(int(x) for x in str(ref.fenetre_calme).split(" à "))
navigable = tuple(int(x) for x in str(ref.fenetre_navigable).split(" à "))
b, p = t.loc[t.troncons_mer_forte.idxmin()], t.loc[t.troncons_mer_forte.idxmax()]
moy_saison = t[t.saison].troncons_mer_forte.mean()
moy_calme = t[t.semaine.between(*calme)].troncons_mer_forte.mean()
decalage = abs(int(ref.decalage_fenetre_calme))
debut_saison = pd.Timestamp("2026-" + cfg.v("climat.saison")["debut"])

# ----------------------------------------------------------------------------- bandeau et histoire
semaine = int(st.session_state.get("w_semaine", saison[1]))     # la dernière semaine de la saison réelle
hs_sem = float(s[s.semaine == semaine].mediane_m.mean())
commun.entete(2, hs_sem, f"WEEK {semaine} · TYPICAL WAVES {nb(hs_sem, 1)} m")
commun.histoire(
    f"The sea says: start in {MOIS[date_semaine(calme[0]).month - 1]}, not {MOIS[debut_saison.month - 1]}.",
    decalage, "too late, at both ends of the season",
    f"Calmest week of the year: week {int(b.semaine)}, from {date_semaine(int(b.semaine)):%d %B}.",
    suffixe=" weeks")

commun.intro("<b>Thirty years of waves (1996–2025), week by week</b> (" + commun.cite("D1") + "). Each row of the "
             "grid is a leg, each column a "
             "week of the year: the darker the cell, the more often the sea is rough. Move the slider to pick a "
             "week: the grid frames it and the map shows the loop that week.")
semaine = st.select_slider("Pick a week", options=list(range(1, 53)), value=semaine, key="w_semaine",
                           format_func=lambda w: f"Week {w} · {date_semaine(w):%d %b}")
g, d = st.columns([3, 2])
with g:
    st.plotly_chart(gr.heatmap_calendrier(s, saison, semaine), config=gr.CONFIG, width="stretch")
with d:
    st.plotly_chart(gr.carte_semaine(s, semaine), config=gr.CONFIG, width="stretch")
_w = s[s.semaine == semaine]
_pire = _w.loc[_w.p_pct.idxmax()]
_dans = saison[0] <= semaine <= saison[1]
_rang = int(t.troncons_mer_forte.rank(method="min").loc[t.semaine == semaine].iloc[0])
commun.cle_de_lecture(
    [("degrade", ",".join(c for _, c in ECHELLE_MER), "Light → dark: rough sea more and more often"),
     ("texte:> " + nb(float(cfg.v("navire_meteo.hs_confort_m")), 1) + " m", NUIT, "Rough sea: waves above this height"),
     ("cadre", NOIR, f"Black frame: the real season ({debut_saison:%d %b} – 15 Oct)"),
     ("cadre", SARCELLE, "Teal frame: the week you picked"),
     ("texte:T5 9%", NOIR, "On the map: each leg and its share that week")],
    [f"Week {semaine}: rough sea <b>{nb(_w.p_pct.mean(), 1)}%</b> of the time on average over the 6 legs.",
     f"Most exposed: <b>{_pire.troncon}</b> {commun.ports_en(str(_pire.nom))} ({nb(_pire.p_pct, 1)}%).",
     f"{'Inside' if _dans else 'Outside'} the real season · <b>{_rang}</b> of 52 from the calmest. "
     "30 years of data (1996–2025)."])

a0, a1 = cfg.v("climat.annees")
boot = cfg.v("climat.bootstrap")
moins = 100 * (1 - moy_calme / moy_saison)
moteur.lecture([
    (f"Winter is {nb(ref.hiver_moyenne / ref.saison_moyenne)} times rougher than the season.",
     f"{nb(ref.hiver_moyenne, 2)} rough legs per cruise in winter, {nb(ref.saison_moyenne, 2)} in season.",
     "winter cruises need the Red flag tools"),
    (f"The real season starts and ends {decalage} weeks too late.",
     f"The calmest {calme[1] - calme[0] + 1} weeks run from {date_semaine(calme[0]):%d %B} to "
     f"{date_semaine(calme[1], 6):%d %B}: {nb(moins, 1)}% fewer rough legs.", "sell earlier departures"),
    ("This is not luck.",
     f"In {boot['tirages']:,} redraws of the 30 years, the real season came out calmest only "
     f"{100 * ref.part_tirages_saison:.2f}% of the time.", ""),
    (f"There is room for {int(ref.semaines_navigables_hors_saison)} more weeks.",
     f"Weeks {navigable[0]} to {navigable[1]} are all as calm as the roughest week of the real season.",
     "a longer season is possible"),
])
moteur.puzzles([moteur.carte_calendar(nb(float(cfg.v("navire_meteo.hs_confort_m")), 1), saison[1] - saison[0] + 1,
                                      f"{a0}–{a1}", int(cfg.v("climat.lissage_semaines")), int(boot["tirages"]))])
commun.suivant(2)

# ----------------------------------------------------------------------------- Details
with commun.details():
    commun.tuiles([
        ("Calmest week", f"Week {int(b.semaine)}", f"from {date_semaine(int(b.semaine)):%d %b} · "
         f"{nb(b.troncons_mer_forte, 2)} rough legs per cruise"),
        ("Roughest week", f"Week {int(p.semaine)}", f"from {date_semaine(int(p.semaine)):%d %b} · "
         f"{nb(p.troncons_mer_forte / b.troncons_mer_forte, 0)}× the calmest"),
        ("Calm enough", f"{date_semaine(navigable[0]):%d %b} – {date_semaine(navigable[1], 6):%d %b}",
         f"weeks {navigable[0]} to {navigable[1]}"),
        ("Better season", f"{date_semaine(calme[0]):%d %b} – {date_semaine(calme[1], 6):%d %b}",
         f"{nb(100 * (1 - moy_calme / moy_saison), 1)}% calmer than the real season", True),
    ])
    st.markdown("")
    commun.intro("<b>The six legs added up.</b> For each week: how many legs of one cruise meet rough sea, with "
                 "its uncertainty band. The lower the line, the calmer the week.")
    st.plotly_chart(gr.courbe_calendrier(t, saison, calme), config=gr.CONFIG, width="stretch")
    commun.cle_de_lecture(
        [("trait", NUIT, "Legs in rough sea per cruise (sum of the 6 legs)"),
         ("carre-plein", "rgba(42,111,115,0.18)", "95% interval: 30 years redrawn 5,000 times"),
         ("carre-plein", FOND, "Grey band: the real season"),
         ("epais", SARCELLE, "Teal bar: the calmest 19 weeks")],
        [f"Calmest: <b>week {int(b.semaine)}</b> ({nb(b.troncons_mer_forte, 2)} legs); roughest: "
         f"<b>week {int(p.semaine)}</b> ({nb(p.troncons_mer_forte, 2)}, "
         f"{nb(p.troncons_mer_forte / b.troncons_mer_forte, 0)}×).",
         f"The calmest 19 weeks start <b>{decalage} weeks</b> before the real season.",
         f"The real season is the calmest window in <b>{nb(100 * ref.part_tirages_saison, 2)}%</b> of the draws."])
    st.caption("Redraws: the same years for the 6 legs, because one storm hits several legs.")
    c1, c2 = st.columns(2)
    with c1:
        cont = commun.lire("e3/contraste_saison.csv")
        if cont is not None:
            c = cont[cont.variante == cont.variante.unique()[-1]]
            st.dataframe(pd.DataFrame({
                "Leg": [f"{a} {commun.ports_en(n)}" for a, n in zip(c.troncon, c.nom)],
                "winter (%)": [nb(x, 1) for x in c.p_hiver_pct], "season (%)": [nb(x, 1) for x in c.p_saison_pct],
                "gap (points) [95% CI]": [f"{nb(e, 1)} [{nb(a, 1)}; {nb(b_, 1)}]"
                                          for e, a, b_ in zip(c.ecart_pts, c.ic_bas, c.ic_haut)]}),
                hide_index=True, width="stretch")
            st.caption("Winter (December to February) against the real season (4 June to 15 October). In season, "
                       "Marseille → Barcelona is the most exposed leg.")
    with c2:
        st.dataframe(pd.DataFrame({
            "threshold": [f"{nb(x, 1)} m" for x in sens.seuil_m], "season": [nb(x, 2) for x in sens.saison_moyenne],
            "winter": [nb(x, 2) for x in sens.hiver_moyenne],
            "calmest": [f"week {int(w)}" for w in sens.meilleure_semaine],
            "roughest": [f"week {int(w)}" for w in sens.pire_semaine],
            "calmest 19 weeks": [f"{x.replace(' à ', ' to ')}" for x in sens.fenetre_calme]}),
            hide_index=True, width="stretch")
        st.caption("Rough-sea threshold ± 20%: levels move a lot, conclusions do not (calmest week 33; calmest window "
                   "4 to 5 weeks before the real season).")
    ctl = commun.lire("e3/controle_e10_mois.csv")
    if ctl is not None:
        ecart = float(ctl.ecart.abs().max())
        commun.controle(ecart < 0.05, f"step E1.0 found again: monthly gap {nb(ecart, 1)} point "
                        "(resultats/e3/controle_e10_mois.csv).", "Step E1.0 is not found again.")
    commun.hypotheses([
        "Rough sea = waves (significant height) above 2.5 m, tested at 2.0 and 3.0 m.",
        "Daily maximum wave height: overstates what a 12 to 39 h crossing meets.",
        "27 cells on the routes, each counted the same (D-E3-01); smoothed over 3 weeks.",
        "A climate finding, not a business advice: demand (school holidays, warm sea) is not measured.",
    ])
    commun.source("resultats/e3 (python -m src.climate); ERA5-Ocean via Open-Meteo, 1996 to 2025.")

commun.sources_chapitre(2)                     # sources de ce chapitre, cliquables (D-E6-31)
