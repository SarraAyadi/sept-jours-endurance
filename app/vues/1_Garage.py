"""Page 1 « Garage » : le navire, sa boucle, sa consommation et ses règles (chapitre 1/5, page d'ouverture).

Écran (maquette validée le 20/11/2026, D-E6-12) : un titre, UN gros chiffre (la longueur de la boucle),
la photo du navire (ou sa silhouette dessinée) et la vraie carte où un petit navire suit l'horaire
publié en UTC (D-E6-15), puis « Next ». Tout le reste est dans « Details » :
* fiche navire (data/kg/navire.csv, valeurs (H) lues dans config.yaml) ;
* consommation calibrée sur les déclarations EU MRV (Monitoring, Reporting and Verification) ;
* règles applicables (Q2) et alertes réglementaires (ALERTE_REGLEMENTAIRE), lues dans Neo4j ;
* ports compatibles (Q1), lus dans Neo4j ou dans data/ports_q1_apercu.csv (même contenu, contrôlé en E2).
« What the graph knows » (D-E6-25, dans « Details ») : le sous-graphe du navire lu dans Neo4j (APERCU_GRAPHE),
en deux vues au choix, « Sea view » (sur la carte) et « Graph view » (nœuds et flèches, comme Neo4j
Browser), avec ce qu'on y remarque, calculé sur le graphe (cycle, degrés, zones partagées).
Cours : graphe de connaissances imposé par le sujet (Ship, Port, Regulation, Leg) ; le modèle de
consommation est convexe, linéarisé par tangentes dans la PL de Q-C (partie 1).
"""
import re

import pandas as pd
import streamlit as st

from app import animations, carte, commun, graphe_kg, moteur
from app import graphiques as gr
from app.commun import FOND, GRIS, GRIS_FONCE, MAGENTA, NOIR, NUIT, RACINE, SARCELLE, nb
from src.config import CARBURANT_PROVISOIRE
from src.models.fuel import ModeleCarburant

cfg = commun.config()
hs_ete = commun.lire("e3/hs_saison_troncons.csv")
hs_moy = float(hs_ete.hs_moy_moyenne_m.mean()) if hs_ete is not None else 0.6
commun.entete(1, hs_moy, f"HOME PORT LA GOULETTE · SUMMER SEA {nb(hs_moy, 1)} m")

# ----------------------------------------------------------------------------- données
nav = pd.read_csv(RACINE / "data" / "kg" / "navire.csv", dtype=str, keep_default_na=False)
for i, r in nav.iterrows():                                  # valeurs (H) prises dans config.yaml
    if isinstance(r.cle_config, str) and r.cle_config:
        nav.at[i, "valeur"] = str(cfg.v(r.cle_config))
        nav.at[i, "statut"] = cfg.statut(r.cle_config)
v = dict(zip(nav.propriete, nav.valeur))
legs = carte.troncons()
boucle_nm = float(legs.distance_searoute_nm.sum())           # 1 594,1 milles (00.3, World Port Index)

kg_aretes, kg_direct = graphe_kg.apercu()                       # sous-graphe du navire (D-E6-25)
kg_noeuds = graphe_kg.noeuds(kg_aretes)
alertes = commun.requete("alerte", cfg)
regles = commun.requete("q2_regles", cfg)
if alertes is not None and "statut" in alertes:
    n_warn = int((alertes.statut == "warning").sum())
    n_viol = int((alertes.statut == "violation").sum())
    petite = (f"{n_warn} warnings, {n_viol} rules broken." if n_viol else
              f"{n_warn} things to watch, 0 rules broken.")
else:                                                        # Neo4j hors ligne : on ne recopie aucun chiffre
    petite = "One home port: La Goulette. Every Thursday, all summer."

# ----------------------------------------------------------------------------- l'histoire
st.markdown('<div class="prologue">Summer 2026. Every Thursday evening, the MSC Meraviglia leaves La Goulette '
            'for a seven-day loop of the western Mediterranean. Follow her through five chapters: the ship, '
            'the season, the timetable, the storm, and the call the captain has to make.</div>',
            unsafe_allow_html=True)
commun.histoire("Meet the ship: one loop, six legs, seven days.", boucle_nm, "nautical miles per loop",
                petite, decimales=1)

g, d = st.columns([2, 3])
with g:
    photo = RACINE / "app" / "assets" / "meraviglia.jpg"
    credit = RACINE / "app" / "assets" / "meraviglia_credit.txt"
    if photo.exists():
        st.image(str(photo), width="stretch")
        commun.legende(credit.read_text(encoding="utf-8").strip() if credit.exists()
                       else "Photo: MSC Meraviglia (credit missing: add app/assets/meraviglia_credit.txt).")
    else:
        animations.silhouette("")
    st.markdown(
        f'<div class="faits">{nb(float(v["loa_m"]), 1)} m long · {nb(float(v["pax_double"]))} guests · '
        f'{nb(float(v["crew"]))} crew · {nb(float(v["v_service_kn"]), 1)} knots</div>', unsafe_allow_html=True)
    # ---- le programme de la semaine (D-E6-29) : ce que la carte anime à droite, en clair, heures UTC
    _hp = animations._horaire()
    _lignes, _pas = [], {r.from_id: r for r in legs.itertuples()}
    for k, r in _hp.iterrows():
        arr = pd.Timestamp(r.arrivee_utc) if isinstance(r.arrivee_utc, str) else None
        dep = pd.Timestamp(r.depart_utc) if isinstance(r.depart_utc, str) and k < len(_hp) - 1 else None
        jour = (arr or dep)
        heures = (f"{arr:%H:%M} – {dep:%H:%M}" if arr is not None and dep is not None else
                  f"leaves {dep:%H:%M}" if dep is not None else f"arrives {arr:%H:%M}")
        attache = r.port_id == "TNLGN"
        _lignes.append(f'<tr class="{"attache" if attache else ""}"><td class="j">{jour:%a %d}</td>'
                       f'<td class="p">{commun.nom_port(r.port_id)}</td><td class="h">{heures}</td></tr>')
        if dep is not None and k + 1 < len(_hp):                 # journée entière en mer avant l'escale suivante
            suiv = pd.Timestamp(_hp.arrivee_utc.iloc[k + 1])
            for j in range(1, (suiv.normalize() - dep.normalize()).days):
                jour_mer = dep.normalize() + pd.Timedelta(days=j)
                leg = _pas[r.port_id]
                _lignes.append(f'<tr class="mer"><td class="j">{jour_mer:%a %d}</td><td class="p">at sea all day '
                               f'({leg.troncon}, {nb(leg.distance_searoute_nm, 1)} nm)</td><td class="h"></td></tr>')
    _d0 = pd.Timestamp(_hp.depart_utc.iloc[0])                  # « 4 June 2026 » (pas de %-d : refusé sous Windows)
    _n_dep = int(pd.read_csv(RACINE / "data" / "horaire_publie_utc.csv").depart_croisiere.nunique())
    st.markdown(f'<div class="semaine-t">The week at a glance · UTC</div><table class="semaine">{"".join(_lignes)}'
                f'</table><div class="semaine-n">First cruise: {_d0.day} {_d0:%B %Y}. The same week '
                f'repeats every Thursday: {_n_dep} departures in summer 2026.</div>', unsafe_allow_html=True)
with d:
    commun.intro("<b>The loop on the real map.</b> The small ship follows the published timetable hour by hour "
                 "(UTC): it sails, then stops in each port. One week takes 20 seconds. Timetable: "
                 + commun.cite("D12") + "; routes: " + commun.cite("D4") + ".")
    animations.carte_boucle(duree_s=20.0, hauteur_px=470)
    _h = animations._horaire()
    _dep, _arr = pd.to_datetime(_h.depart_utc), pd.to_datetime(_h.arrivee_utc)
    _mer = sum((_arr.iloc[k] - _dep.iloc[k - 1]).total_seconds() / 3600 for k in range(1, len(_h)))
    _quai = float(_h.escale_h.iloc[1:-1].sum())
    _long = legs.sort_values("distance_searoute_nm").iloc[-1]
    commun.cle_de_lecture(
        [("trait", SARCELLE, "Sailed so far"), ("points", GRIS, "Still to sail (legs T1 to T6)"),
         ("rond", NOIR, "Port of call"), ("navire", NUIT, "The ship, on the published timetable"),
         ("texte:DAY 1", NUIT, "Clock: day and hour, UTC")],
        [f"<b>{len(legs)} legs</b>, {nb(boucle_nm, 1)} nm: <b>{nb(_mer)} h at sea</b>, {nb(_quai)} h in port.",
         f"Longest leg: <b>{_long.troncon}</b>, {commun.nom_port(_long.from_id)} → {commun.nom_port(_long.to_id)} "
         f"({nb(_long.distance_searoute_nm, 1)} nm).",
         "Seven days played in 20 seconds; the ship stops at each port."])

# ---- ce que ça veut dire (chiffres calculés ici, D-E6-21)
_cal = ModeleCarburant.depuis_config(cfg)
_prov = ModeleCarburant.depuis_config(cfg.avec(CARBURANT_PROVISOIRE))
_tr = commun.lire("e4/troncons_A.csv")
puces = []
if _tr is not None:
    v_moy = float(_tr.v_publiee_kn.mean())
    f = lambda m, v: m.f_hotel + m.k * v ** 3                       # t/h, mer calme
    plus_h = 100 * (f(_cal, 1.1 * v_moy) / f(_cal, v_moy) - 1)
    plus_nm = 100 * ((f(_cal, 1.1 * v_moy) / (1.1 * v_moy)) / (f(_cal, v_moy) / v_moy) - 1)
    puces.append(("Speed is the expensive lever.",
                  f"At {nb(v_moy, 1)} knots (the timetable's average), 10% faster burns {nb(plus_h)}% more fuel per "
                  f"hour and {nb(plus_nm)}% more per mile.", "slow down wherever the timetable allows"))
    ecart_mrv = 100 * (f(_cal, v_moy) / f(_prov, v_moy) - 1)
    puces.append(("Built on the ship's real reports, not on a brochure.",
                  f"At sea the Meraviglia burns {nb(ecart_mrv)}% more than our first estimate did.",
                  "every dollar on these pages uses the real figure"))
if alertes is not None and "statut" in alertes:
    puces.append(("No rule is broken on this loop." if n_viol == 0 else f"{n_viol} rules are broken.",
                  f"{n_warn} points to watch: port taxes, a protected sea area, port access (Details).",
                  "check them before each season"))
if puces:
    moteur.lecture(puces)

st.markdown('<div class="titre-section">How the tool thinks</div>', unsafe_allow_html=True)
commun.intro("<b>The five chapters are linked.</b> Each box is one model; what one box finds becomes data, or a "
             "rule, for the next. The card on the right shows the first puzzle: what we measure, choose and get.")
commun.cle_de_lecture(
    [("rond", NUIT, "Round waypoint, solid box: plan the season"),
     ("losange-vide", NUIT, "Diamond, dashed box: react to a storm"),
     ("fleche", NUIT, "What one box finds feeds the next one"),
     ("cadre-double", NUIT, "Each box: one small puzzle (the model)")])
c1, c2 = st.columns([3, 2])
with c1:
    moteur.chaine_complete()
with c2:
    moteur.puzzles([moteur.carte_fuel()])
commun.suivant(1)

# ----------------------------------------------------------------------------- Details
with commun.details():
    # ---- le graphe Neo4j, dans « Details » (D-E6-25, choix de Sarra : la page reste comme avant)
    st.markdown("**What the graph knows (Neo4j)**")
    commun.intro("<b>Everything the tool knows is stored in a graph database (Neo4j):</b> nodes (the ship, ports, "
                 "legs, sea areas, rules) linked by arrows (relations). Two views of the same graph: <b>Sea view</b> "
                 "puts it on the map; <b>Graph view</b> draws nodes and arrows, as Neo4j Browser does. Rules first, then "
                 "optimisation: " + commun.cite("A3") + "; weather added to a ship graph: " + commun.cite("A1") + ".")
    commun.legende((f"Read live from Neo4j: {len(kg_noeuds)} nodes and {len(kg_aretes)} relations around the ship. "
                    if kg_direct else
                    f"Neo4j is offline: the same {len(kg_noeuds)} nodes, rebuilt from the files loaded into the graph "
                    "(the rules the graph attaches by itself are missing). ")
)
    vue = st.segmented_control("View", ["Sea view", "Graph view"], default="Sea view", key="w_vue_graphe",
                               label_visibility="collapsed") or "Sea view"
    if vue == "Sea view":
        graphe_kg.vue_mer(kg_aretes)
        commun.cle_de_lecture(
            [("trait", SARCELLE, "A leg (Leg) between two ports"), ("rond", NOIR, "A port of the loop (Port)"),
             ("texte:<i>Genoa</i>", GRIS_FONCE, "A substitute port the ship can use"),
             ("cadre-tirets", GRIS_FONCE, "A sea area (WeatherZone)"),
             ("hachures", MAGENTA, "The protected sea area (Regulation)"),
             ("triangle", MAGENTA, "A rule, buoy along a leg (Regulation)")])
        commun.legende("Hover anything to read its node type and relations.")
    else:
        compte = kg_noeuds.type.value_counts()
        montrer = st.pills("Node labels", graphe_kg.TYPES, selection_mode="multi", key="w_types_graphe",
                           format_func=lambda x: f"{x} ({compte.get(x, 0)})",
                           default=[x for x in graphe_kg.TYPES if x != "Regulation"], label_visibility="collapsed")
        graphe_kg.vue_graphe(kg_aretes, montrer=montrer or graphe_kg.TYPES)
        commun.cle_de_lecture(
            [("navire", NUIT, "Ship"), ("double", NUIT, "Route"), ("losange", SARCELLE, "Leg (T1 to T6)"),
             ("rond", NOIR, "Port"), ("ellipse", GRIS_FONCE, "WeatherZone (sea area)"),
             ("triangle", MAGENTA, "Regulation"), ("trait", NUIT, "Main relations (the loop)"),
             ("fin", GRIS_FONCE, "CROSSES, COMPATIBLE_WITH"), ("fin", MAGENTA, "Relations to a rule"),
             ("rond-plein", MAGENTA, "The dot walks the cycle Port → Leg → Port")])
        commun.legende("Click a node to keep only its neighbours and read its in- and out-degree; click the "
                       "background to see everything again. Hover an arrow for its relation.")
    commun.cypher(graphe_kg.REQUETE_BROWSER,
                  "The ship, its route, the 6 legs, their ports and sea areas: 19 nodes, 28 relations. The full "
                  "extract drawn here (rules and substitute ports too) is the query APERCU_GRAPHE, at the end of "
                  "Details.")
    moteur.lecture(graphe_kg.constats(kg_aretes), titre="What we noticed in the graph")

    st.markdown("**The ship: MSC Meraviglia (IMO 9760512)**")
    commun.tuiles([
        ("Length · beam", f"{nb(float(v['loa_m']), 2)} m", f"beam {nb(float(v['beam_m']), 1)} m"),
        ("Draught", f"{nb(float(v['draft_m']), 2)} m", f"air draught {nb(float(v['air_draft_m']), 1)} m"),
        ("Passengers (max.)", nb(float(v["pax_max"])), f"{nb(float(v['crew']))} crew"),
        ("Speed max. · service", f"{nb(float(v['v_max_kn']), 1)} kn", f"service {nb(float(v['v_service_kn']), 1)} kn"),
        ("Gross tonnage", nb(float(v["gt"])), f"propulsion {nb(float(v['power_mw']), 1)} MW"),
    ])
    st.markdown("")
    st.dataframe(nav[["propriete", "valeur", "statut", "source"]].astype(str).rename(columns={
        "propriete": "property", "valeur": "value", "statut": "status (real or H)"}), hide_index=True, width="stretch")

    st.markdown("**Fuel: the model calibrated on the ship's EU MRV reports**")
    commun.intro("<b>How much fuel the ship burns per hour, at each speed.</b> The curve is fitted on the ship's own "
                 "yearly reports to the EU (EU MRV, " + commun.cite("M1") + "); every tonne and dollar in the tool "
                 "comes from it.")
    cal = ModeleCarburant.depuis_config(cfg)
    prov = ModeleCarburant.depuis_config(cfg.avec(CARBURANT_PROVISOIRE))
    mrv = commun.lire("e4/calibration_mrv.csv")
    tr = commun.lire("e4/troncons_A.csv")
    c1, c2 = st.columns([3, 2])
    with c1:
        if mrv is not None and tr is not None:
            st.plotly_chart(gr.courbe_carburant(cal, prov, mrv, (float(tr.v_publiee_kn.min()),
                                                                 float(tr.v_publiee_kn.max()))),
                            config=gr.CONFIG, width="stretch")
    with c2:
        st.markdown(f"F(v) = F_hotel + k·v³·(1 + α·Hs), with F_hotel = {nb(cal.f_hotel, 3)} t/h, "
                    f"k = {nb(cal.k * 1e4, 3)}·10⁻⁴ t/h per knot³, α = {nb(cfg.v('carburant.alpha_par_m'), 2)} per m "
                    "(H). Two reported years (2019, 2022) at two average speeds: two equations, two unknowns.")
        if mrv is not None:
            for r in mrv.itertuples():
                st.markdown(f"- {r.periode}: {nb(r.conso_mer_tph, 2)} t/h at {nb(r.vitesse_moyenne_kn, 2)} knots "
                            f"(first model: {nb(prov.f_hotel + prov.k * r.vitesse_moyenne_kn ** 3, 2)} t/h)")
        st.caption("At sea the ship burns about 40% more than the first model (H). Tonnes and dollars change "
                   "(×1.4); the binding stops and the storm decisions do not (D-E4-09).")
    if tr is not None:
        _v = float(tr.v_publiee_kn.mean())
        _f = lambda m, x: m.f_hotel + m.k * x ** 3
        commun.cle_de_lecture(
            [("epais", SARCELLE, "Model calibrated on the ship's EU MRV reports"),
             ("points", GRIS_FONCE, "First guess (H), before 19 Nov"),
             ("losange-vide", NOIR, "One reported year (2019, 2022)"),
             ("carre-plein", FOND, "Speeds of the published timetable")],
            [f"At {nb(_v, 1)} knots (timetable average): <b>{nb(_f(cal, _v), 2)} t/h</b>, against "
             f"{nb(_f(prov, _v), 2)} t/h for the first guess.",
             f"10% faster costs <b>+{nb(100 * (_f(cal, 1.1 * _v) / _f(cal, _v) - 1))}%</b> per hour: the speed term "
             "grows with the cube.",
             "Both diamonds sit on the teal line: 2 years, 2 unknowns, an exact fit."])

    st.markdown("**Rules and regulatory alerts (Neo4j)**")
    if alertes is None or regles is None:
        st.caption("Neo4j offline: graph alerts not shown. Rules loaded in the graph (data/kg/reglementations.csv):")
        rg = pd.read_csv(RACINE / "data" / "kg" / "reglementations.csv")
        st.dataframe(rg[["id", "name", "scope", "type"]], hide_index=True, width="stretch")
    else:
        commun.tuiles([("Rules that apply (Q2)", str(len(regles)), "rule × leg rows, ship included"),
                       ("Warnings", str(n_warn), "to watch", True),
                       ("Violations", str(n_viol), "no rule broken" if n_viol == 0 else "to fix")])
        st.markdown("")
        if n_viol:
            commun.alerte("VIOLATION.", "at least one rule is broken: see the table.")
        propre = lambda m: re.sub(r"(\d+)\.0+\b", r"\1", str(m))
        st.dataframe(pd.DataFrame({"leg": alertes.troncon, "rule": alertes.regle, "type": alertes.type,
                                   "status": alertes.statut, "reason (French, from the graph)":
                                   [propre(m) for m in alertes.motif]}), hide_index=True, width="stretch")
        st.caption("ALERTE_REGLEMENTAIRE (Neo4j): FuelEU and CII not assessed; Barcelona tax, protected sea area "
                   "(PSSA) and port access are warnings (D-E2-08).")
        m = pd.crosstab(regles.regle, regles.troncon).reindex(columns=["navire"] + [f"T{k}" for k in range(1, 7)],
                                                               fill_value=0)
        st.dataframe(m.rename(columns={"navire": "ship"}).replace({1: "✓", 0: ""}), width="stretch")

    st.markdown("**Ports that can take the ship (Q1)**")
    q1 = commun.requete("q1_ports", cfg)
    src_q1 = "Neo4j, query Q1"
    if q1 is None:
        q1 = pd.read_csv(RACINE / "data" / "ports_q1_apercu.csv").rename(columns={"name": "port",
                                                                                  "statut_q1": "statut"})
        src_q1 = "data/ports_q1_apercu.csv (Neo4j offline; same as Q1, checked in E2)"
    q1 = q1.sort_values("marge_profondeur_m")
    st.dataframe(pd.DataFrame({
        "port": [commun.ports_en(str(p)) for p in q1.port], "role": q1.role, "status": q1.statut,
        "water under the keel (m)": [nb(x, 2) for x in q1.marge_profondeur_m],
        "length margin (m)": [nb(x, 2) if pd.notna(x) else ("no limit" if l else "not published")
                              for x, l in zip(q1.marge_longueur_m, q1.longueur_non_limitee)]}),
        hide_index=True, width="stretch")
    low = q1.iloc[0]
    st.caption(f"Tightest: {commun.ports_en(str(low.port))}, {nb(low.marge_profondeur_m, 2)} m under the keel "
               "(depth read as the allowed draught (H), to be confirmed). « inconnu » = length not published: never "
               f"declared compatible by default. Source: {src_q1}.")

    st.markdown("**The same extract, as a table (Neo4j query APERCU_GRAPHE)**")
    from src.kg import requetes as _rq
    st.code(_rq.Q()["APERCU_GRAPHE"].strip(), language="cypher")
    st.dataframe(pd.DataFrame({
        "from": [graphe_kg.nom(a, b, c) for a, b, c in zip(kg_aretes.a_type, kg_aretes.a_id, kg_aretes.a_nom)],
        "label": kg_aretes.a_type, "relation": kg_aretes.rel, "to": [graphe_kg.nom(a, b, c) for a, b, c in
                                                                   zip(kg_aretes.b_type, kg_aretes.b_id, kg_aretes.b_nom)],
        "label ": kg_aretes.b_type, "share of the leg": [f"{100 * float(x):.0f}%" if pd.notna(x) else ""
                                                        for x in kg_aretes.part]}), hide_index=True, width="stretch")
    st.caption("Parameters: $ship = 'IMO9760512', $route = 'BOUCLE_LGN_2026'. "
               + ("Read live from Neo4j." if kg_direct else "Neo4j offline: rebuilt from data/kg (src/kg/preparation.py)."))

    commun.hypotheses([
        "α = 0.05 per metre of wave height (extra fuel), no source.",
        "EU MRV calibration on two years only: exact line, no error margin.",
        "La Goulette: quay depth read as the allowed draught (OMMP).",
        "Ship drawing and map: illustrations; the coast is Natural Earth 1:10 m (public domain), offline.",
    ])
    commun.source("data/kg/navire.csv, config.yaml, resultats/e4/calibration_mrv.csv (THETIS-MRV, EMSA), "
                  "Neo4j (Q1, Q2, ALERTE_REGLEMENTAIRE), data/legs_searoute.csv, data/horaire_publie_utc.csv, "
                  "data/carte/cote_mediterranee.geojson, Neo4j (APERCU_GRAPHE).")

commun.sources_chapitre(1)                     # sources de ce chapitre, cliquables (D-E6-31)
