"""Page 4 « Red flag » (Drapeau rouge) : port fermé (Q-B) et routage météo (Q-D), sur la météo réelle.

Chapitre 4/5 de l'histoire (acte 3, « réagir »). Les décisions sont celles de resultats/e5 (validées
sur la machine de Sarra le 19 novembre 2026). La carte et les routes sont recalculées (≈ 1 s par
semaine et par seuil, préparé au démarrage) par les mêmes fonctions que src/models/reagir.py ;
un contrôle vérifie que ce recalcul redonne resultats/e5. Cours : partie 2 (plus court chemin,
Dijkstra ; seuil de bascule = chemin « minimax » ; parcours) ; partie 1 (PLNE avec Big M pour Q-B ;
Phase I et certificat de Farkas pour un horaire impossible).

Écran (maquette validée le 20/11/2026, D-E6-12, D-E6-15, D-E6-17) : boutons de situation ; titre et
gros chiffre CALCULÉS (heures d'attente) avec le voyant RED FLAG ; vraie carte et jauge des vagues.
La comparaison avec MSC et Silversea reste montrée telle quelle, accords ET désaccords (« Details »).
« The storm cuts the graph » (D-E6-25, dans « Details ») : la grille maritime vue comme un graphe, heure par heure
(composante connexe, coupe, chemin minimax lu sur l'arbre couvrant minimal, puis Dijkstra).
« The decision graph » (D-E6-26, dans « Details ») : les noeuds Scenario écrits par Q5 et leurs flèches
EVALUATES et TRIGGERED_BY, lus dans Neo4j (GRAPHE_DECISIONS) ou dans l'export de Neo4j Browser du
27/11/2026 ; deux vues, observations calculées, chaque scénario en détail, et le code (Cypher, Python).
"""
import pandas as pd
import streamlit as st

from app import animations, calculs, commun, graphe_decisions, graphe_kg, moteur
from app import graphiques as gr
from app.commun import ECHELLE_MER, GRIS_FONCE, MAGENTA, NOIR, ROUGE, SARCELLE, decision_en, nb, nom_port, usd, utc

cfg = commun.config()
sig = commun.signature()
nom, hs_max = commun.situation(cfg)
R = calculs.reagir(nom, hs_max, sig)
att = R["attente"]
pire_mer = max(l["directe"]["hs_pire_m"] for l in R["legs"])
commun.entete(4, pire_mer, f"WORST SEA ON THE PLANNED ROUTE · {nb(pire_mer, 1)} m")
nom, hs_max = commun.boutons_situation(cfg)

# ----------------------------------------------------------------------------- contrôle (recalcul = fichiers)
syn = commun.lire("e5/sensibilite_hs_max.csv")
ligne, ok = None, None
if syn is not None:
    sel = syn[(syn.rejeu == nom) & (syn.hs_max_m == hs_max)]
    ligne = sel.iloc[0] if len(sel) else None
if ligne is not None:
    F_fichier = [] if ligne.F == "aucun" else str(ligne.F).split()
    ok = (F_fichier == R["F"] and ligne.qb_decision == R["qb"]["decision"]
          and (att is None) == (ligne.retour_heure_publiee == "possible")
          and (att is None or pd.isna(ligne.attente_h) or att["attente_h"] == float(ligne.attente_h)))
    if not ok:
        commun.alerte("MISMATCH.", "The live result differs from resultats/e5: run python -m src.models.reagir.")

# ----------------------------------------------------------------------------- l'histoire (calculée)
BOUCLE = ["ITPMO", "ITNAP", "ITLIV", "FRMRS", "ESBCN", "TNLGN"]
tempete = calculs.REJEUX_TITRES[nom]
fermes_boucle = [nom_port(p) for p in BOUCLE if p in R["F"]]
liste = " and ".join(fermes_boucle)
if R["F"] and att is not None:
    titre = f"{tempete}. {liste or 'Nearby ports'} close{'s' if len(fermes_boucle) == 1 else ''}. We wait."
elif R["F"]:
    titre = f"{tempete}. {liste or 'Nearby ports'} close{'s' if len(fermes_boucle) == 1 else ''}. We change the stops."
elif att is not None:
    titre = f"{tempete}. The way home is blocked. We wait in {nom_port(att['origine'])}."
else:
    titre = f"{tempete}. Rough, but every port stays open."

if att is None:
    valeur, libelle = 0.0, "of waiting: sail as planned"
elif att["statut"] == "attente":
    valeur, libelle = att["attente_h"], f"waiting in {nom_port(att['origine'])} for a safe way home"
else:
    valeur = float(cfg.v("rejeu.attente_retour")["horizon_h"])
    libelle = f"and still no safe way home from {nom_port(att['origine'])}"

comp = commun.lire("e5/comparaison_reelle_harry.csv")
if nom == "harry" and comp is not None and len(comp):
    c = comp[comp.hs_max_m == hs_max]
    petite = f"Real ships during Harry: the tool agrees with {int(c.accord.astype(bool).sum())} of {len(c)} decisions."
elif ligne is not None and pd.notna(ligne.retard_min_vmax_h):
    petite = f"Back in La Goulette at best {nb(ligne.retard_min_vmax_h, 1)} h late."
else:
    petite = decision_en(R["qb"]["decision"]) + "."
alarme = bool(R["F"]) or att is not None
commun.histoire(titre, valeur, libelle, petite, suffixe=" h", drapeau="red" if alarme else "green",
                mot_drapeau="RED FLAG" if alarme else "GREEN FLAG")

# ----------------------------------------------------------------------------- carte et jauge
choix = {f"{l['troncon']} · {nom_port(l['from_id'])} → {nom_port(l['to_id'])} (leaves {utc(l['depart_utc'])} UTC)": l
         for l in R["legs"]}
if att is not None and att.get("route"):
    choix[f"Way home: {nom_port(att['origine'])} → La Goulette (leaves {utc(att['depart_utc'])} UTC)"] = {
        "troncon": "retour", "from_id": att["origine"], "to_id": att["arrivee"], "depart_utc": att["depart_utc"],
        "champ": att["champ"], "sure": att["route"], "directe": att["directe"]}
cles = list(choix)


def _interet(l):
    """Passage le plus parlant par défaut : sans route sûre, puis le plus long détour, puis la mer la plus forte."""
    ok_ = l["sure"]["statut"] == "ok"
    return (not ok_, l["sure"]["distance_nm"] - l["directe"]["distance_nm"] if ok_ else 0.0, l["directe"]["hs_pire_m"])


defaut = len(cles) - 1 if att is not None and att.get("route") else max(range(len(R["legs"])),
                                                                         key=lambda i: _interet(R["legs"][i]))
commun.intro("<b>One leg on the real weather of the replayed week.</b> The squares show the waves when the ship "
             "would pass (" + commun.cite("D1") + "); the tool looks for a safe route around them (Dijkstra). Pick "
             "another leg in the list.")
cle = st.selectbox("Route shown", cles, index=defaut)
L = choix[cle]
routes = [(L["directe"]["points"], f"direct route ({nb(L['directe']['distance_nm'])} nm)", "directe")]
if L["sure"]["statut"] == "ok":
    routes.append((L["sure"]["points"], f"safe route ({nb(L['sure']['distance_nm'])} nm)", "sure"))
G = calculs.grille()
ports = [n for n, a in G.nodes(data=True) if a.get("type") == "port"]
g, d = st.columns([3, 1])
with g:
    animations.carte_tempete(G, L["champ"], hs_max, L["sure"]["points"] if L["sure"]["statut"] == "ok" else None,
                             L["directe"]["points"], ports, set(R["F"]), L["from_id"], utc(L["depart_utc"]),
                             pas_deg=float(cfg.v("routage.pas_grille_deg")))
with d:
    animations.jauge(L["directe"]["hs_pire_m"], hs_max, "Worst waves on the direct route")
_montre = [f"Direct route: waves up to <b>{nb(L['directe']['hs_pire_m'], 1)} m</b>, against a limit of "
           f"{nb(hs_max, 1)} m: <b>{'too high' if L['directe']['hs_pire_m'] > hs_max else 'safe'}</b>."]
if L["sure"]["statut"] == "ok":
    detour = L["sure"]["distance_nm"] - L["directe"]["distance_nm"]
    _montre.append(f"Safe route: <b>{nb(L['sure']['distance_nm'])} nm</b>"
                   + (f", {nb(detour)} nm longer" if detour > 0.5 else ", same length")
                   + f"; waves up to {nb(L['sure']['hs_pire_m'], 1)} m.")
else:
    _montre.append("<b>No safe route</b> at this limit: this passage is closed.")
if R["F"]:
    _montre.append(f"Closed ports: <b>{', '.join(nom_port(p) for p in R['F'])}</b>.")
commun.cle_de_lecture(
    [("degrade", ",".join(c for _, c in ECHELLE_MER), "Square: waves when the ship passes (± 3 h)"),
     ("croix", NOIR, f"✕ on a square: waves above {nb(hs_max, 1)} m"),
     ("trait", SARCELLE, "Safe route, followed by the ship"), ("points", NOIR, "Direct route"),
     ("rond", NOIR, "Open port"), ("croix", ROUGE, "Closed port"),
     ("hachures", ROUGE, "Gauge: red hatched = above the limit")],
    _montre)

# ---- ce que ça veut dire (chiffres calculés ici, D-E6-21)
puces = []
if syn is not None:
    meme = syn[syn.rejeu == nom].sort_values("hs_max_m", ascending=False)
    attentes = [0.0 if pd.isna(a) else float(a) for a in meme.attente_h]
    if len(set(attentes)) > 1:
        puces.append(("Caution has a price, in hours.",
                      "Safety limit " + " / ".join(f"{nb(h, 1)}" for h in meme.hs_max_m) + " m: wait "
                      + " / ".join(nb(a) for a in attentes) + " h in port.",
                      "set the limit before the storm, not during it"))
    base = float(syn[syn.qb_decision == "boucle publiée"].qb_cout_usd.min())
    if ligne is not None and float(ligne.qb_cout_usd) > base + 1:
        n_perdus = int(ligne.qb_decision.count("supprim"))           # escales supprimées sans remplacement
        penalite = n_perdus * float(cfg.v("selection.penalite_supprimee_usd_par_pax")) * float(cfg.v("navire.pax_max"))
        puces.append(("Losing a port is the real cost, not the fuel.",
                      f"The new stop plan costs {usd(float(ligne.qb_cout_usd) - base)} more than the normal loop"
                      + (f": the guests' compensation ({usd(penalite)}, assumed) outweighs the fuel saved."
                         if n_perdus else ", detours and replacement ports included."),
                      "a replacement port is worth looking for"))
    if ligne is not None and pd.notna(ligne.retard_min_vmax_h):
        puces.append(("The next cruise is already at risk.",
                      f"Even at top speed, the ship gets home {nb(ligne.retard_min_vmax_h, 1)} h late.",
                      "warn the next guests early"))
if nom == "harry" and comp is not None and len(comp):
    c = comp[comp.hs_max_m == hs_max]
    k = int(c.accord.astype(bool).sum())
    puces.append((f"The tool matches real captains {k} times out of {len(c)}.",
                  "Same storm, same hours, real ships (MSC, Silversea). The gap is shown, not hidden (Details).",
                  "trust it as a second opinion, not as the captain"))
if puces:
    moteur.lecture(puces)
moteur.puzzles([moteur.carte_route(nb(hs_max, 1), int(cfg.v("routage.voisinage"))), moteur.carte_stops()])
commun.suivant(4)

# ----------------------------------------------------------------------------- Details
with commun.details():
    # ---- la tempête coupe le graphe, dans « Details » (D-E6-25 ; la page reste comme avant)
    st.markdown("**The storm cuts the graph**")
    CP = calculs.coupures(nom, hs_max, sig)
    commun.intro(f"<b>The sea as a graph:</b> {nb(CP['n_noeuds'])} points half a degree apart, {nb(CP['n_aretes'])} "
                 "edges. Hour by hour, the waves close edges; when the ship and its target port are in the same "
                 "connected part again, Dijkstra finds the way (sea points: " + commun.cite("D23") + ")."
                 + (" Press Play, or drag the slider hour by hour." if len(CP["images"]) > 1 else ""))
    graphe_kg.vue_coupure(CP)
    commun.cle_de_lecture(
        [("trait", SARCELLE, "Open edge the ship can reach"), ("fin", GRIS_FONCE, "Open edge, out of reach"),
         ("tirets", "#e8a0ad", "Edge closed by the waves"),
         ("epais", ROUGE, f"The cut: closed edges between the ship and {nom_port(CP['B'])}"),
         ("epais", MAGENTA, "Dijkstra's path, once one exists"),
         ("tirets", MAGENTA, "Dashed path: linked, but unsafe at the real hours"),
         ("rond", NOIR, "Start and target ports")])
    moteur.lecture(graphe_kg.constats_coupure(CP), titre="What the graph says")

    # ---- le graphe des décisions (D-E6-26) : chaque scénario et ce qui l'a déclenché
    st.markdown("**The decision graph (Neo4j): what triggered each scenario**")
    GD, gd_direct = graphe_decisions.lire()
    sid = f"E5_{nom}_hs{hs_max:.1f}"
    VUES_D = {"Decisions, week by week": "By week", "As in Neo4j Browser": "Graph view"}
    commun.intro("<b>Every decision the tool made, and why.</b> Each time a model runs, it writes a Scenario node "
                 "linked to the route it evaluates and to what triggered it (the situation → response chain of "
                 + commun.cite("A2") + "): a stormy sea area, a closed port, or a "
                 f"blocked way home. Two views of the same graph ({GD.scenario.nunique() + GD.cible.nunique()} nodes, "
                 f"{len(GD)} arrows): <b>Decisions, week by week</b> explains each decision; <b>As in Neo4j "
                 "Browser</b> shows the structure, the way the database draws it. Pick one, then click any node.")
    commun.legende(("Read live from Neo4j (query GRAPHE_DECISIONS)." if gd_direct else
                    f"Neo4j is offline: the same graph, read from the Neo4j Browser export of "
                    f"{graphe_decisions.DATE_EXPORT}.")
                   + (" The situation chosen above is filled in dark blue." if sid in set(GD.scenario) else ""))
    choix_v = st.segmented_control("View", list(VUES_D), default="Decisions, week by week", key="w_vue_decisions",
                                   label_visibility="collapsed") or "Decisions, week by week"
    vue_d = VUES_D[choix_v]
    graphe_decisions.vue(GD, choisi=sid if sid in set(GD.scenario) else None, disposition=vue_d)
    commun.cle_de_lecture(graphe_decisions.cle(vue_d))
    commun.legende("Click a node to keep only its neighbours and read its in- and out-degree; click the background "
                   "to see everything again.")
    commun.cypher(graphe_decisions.REQUETE_BROWSER,
                  f"Every Scenario node and its arrows: {GD.scenario.nunique() + GD.cible.nunique()} nodes, {len(GD)} "
                  "relations. More code (how a scenario is written, how its triggers are chosen) at the end of this "
                  "section.")
    moteur.lecture(graphe_decisions.constats(GD), titre="What the decision graph says")

    st.markdown("**Every scenario, in detail**")
    st.dataframe(graphe_decisions.tableau(GD), hide_index=True, width="stretch")
    ids = list(graphe_decisions.kpis(GD).id)
    choix = st.selectbox("Open one scenario: its arrows and why", ids, index=ids.index(sid) if sid in ids else 0,
                         format_func=lambda s: graphe_decisions.titre(GD, s), key="w_scenario_detail")
    st.dataframe(graphe_decisions.detail(GD, choix), hide_index=True, width="stretch")
    st.caption(f"Scenario node {choix}. Reasons are written by the models in French and translated here; "
               "« highest wave in the area » is the maximum over the whole area and the replayed week (query Q3), "
               "not on the route: that is why an area on alert does not always cut the route. "
               "Situation → response chain taken from Peng et al. (2024).")

    st.markdown("**The code behind the decision graph**")
    o1, o2, o3, o4 = st.tabs(["Read the graph (Cypher)", "Write a scenario (Cypher, Q5)",
                              "Choose the triggers (Python)", "See it in Neo4j Browser"])
    with o1:
        st.code(graphe_decisions.code_cypher("GRAPHE_DECISIONS"), language="cypher")
        st.caption("neo4j/03_queries.cypher, called by src/kg/requetes.graphe_decisions: one row per arrow "
                   "leaving a Scenario node. This page draws the two views and computes the notes from these rows.")
    with o2:
        st.code(graphe_decisions.code_cypher("Q5_ECRIRE_SCENARIO"), language="cypher")
        st.caption("Called by src/kg/requetes.q5_ecrire at the end of src/models/reglages.py (step E4: two audits, "
                   "no trigger) and src/models/reagir.py (step E5: 3 weeks × 3 wave limits). MERGE: running a model "
                   "again updates its node, it never duplicates it.")
    with o3:
        st.code(graphe_decisions.code_declencheurs(), language="python")
        st.caption("src/models/reagir.py: an area arrow when its highest wave reaches the limit (Q3); a port arrow "
                   "for each port closed by Q-D; an arrow to La Goulette when the way home is impossible at the "
                   "published hour.")
    with o4:
        st.code(graphe_decisions.REQUETE_BROWSER, language="cypher")
        st.caption("Paste it at http://localhost:7474 (the « neo4j$ » bar) to see the same graph in Neo4j Browser: "
                   "32 nodes and 71 relations on " + graphe_decisions.DATE_EXPORT + ".")

    F_txt = ", ".join(nom_port(p) for p in R["F"]) or "none"
    retour_val = "on time" if att is None else (f"wait {nb(att['attente_h'])} h" if att["statut"] == "attente"
                                                 else "no window")
    retard = f"+{nb(ligne.retard_min_vmax_h, 2)} h" if ligne is not None and pd.notna(ligne.retard_min_vmax_h) else "–"
    commun.tuiles([
        ("Closed ports (Q-D)", F_txt if len(F_txt) < 22 else f"{len(R['F'])} ports", F_txt if len(F_txt) >= 22
         else "no safe route at their time slot"),
        ("Stops (Q-B)", decision_en(R["qb"]["decision"]), f"{usd(R['qb']['cout_usd'])} · depth-first search: "
         + ("same cost" if abs(R["qb"]["cout_usd"] - R["qb"]["dfs_usd"]) < 1 else "DIFFERENT"), True),
        ("Way home", retour_val, (f"leave {utc(att['depart_utc'])} UTC" if att is not None and att.get("depart_utc")
                                  else "at the published hour")),
        ("Earliest arrival (Phase I)", retard, "at top speed" if retard != "–" else
         ("nothing to catch up" if att is None else "not computed (D-E5-08)")),
    ])
    st.markdown("")
    if ligne is not None and isinstance(ligne.note, str) and ligne.note:
        commun.phrase("<b>Limit (D-E5-08).</b> The last planned stop is closed: the way home leaves from "
                      f"{nom_port(att['origine']) if att else '–'}, a passage outside the published timetable, so "
                      "Phase I is not computed for it.")

    if comp is not None and len(comp) and nom == "harry":
        st.markdown("**Real precedent: what MSC and Silversea did during Harry**")
        commun.intro("<b>The same storm, real ships.</b> What the cruise lines really did during Harry ("
                     + commun.cite("H1", "H2") + "), next to what the tool would have done at each wave limit.")
        seuils = sorted(comp.hs_max_m.unique(), reverse=True)
        lignes = []
        for cas, gc in comp.groupby("cas", sort=False):
            r0 = gc.iloc[0]
            l_ = {"Ship": r0.navire.split(" (")[0], "Passage (leaves, H)":
                  f"{nom_port(r0.origine)} → {nom_port(r0.arrivee)} ({utc(r0.depart_utc)})",
                  "Real decision": "did not sail" if r0.attendu == "ferme" else "sailed",
                  "Tool closes below": f"{nb(r0.seuil_bascule_m, 2)} m"}
            for x in seuils:
                l_[f"{nb(x, 1)} m"] = "agrees" if bool(gc[gc.hs_max_m == x].accord.iloc[0]) else "DISAGREES"
            lignes.append(l_)
        st.dataframe(pd.DataFrame(lignes), hide_index=True, width="stretch")
        n = len(lignes)
        accords = {x: int(comp[comp.hs_max_m == x].accord.astype(bool).sum()) for x in seuils}
        tous = [x for x, a_ in accords.items() if a_ == n]
        commun.phrase("<b>As it is.</b> " + "; ".join(f"limit {nb(x, 1)} m: {a_} of {n}" for x, a_ in accords.items())
                      + (f". No limit finds all {n} decisions." if not tous else
                         f". Limit that finds all: {', '.join(nb(x, 1) for x in tous)} m."))
        st.caption("Limits: the companies decided on FORECASTS (MSC on 17 January); the tool judges with the "
                   "REANALYSIS; departure hours not published (H); World Europa came from Messina (not among our 14 "
                   "ports): tested from Naples; other ships and routes than the Meraviglia.")

    bas = commun.lire("e5/bascules_troncons.csv")
    c1, c2 = st.columns([3, 2])
    with c1:
        if bas is not None:
            st.markdown("**Tipping point of each leg**")
            commun.intro("<b>For each leg, the lowest wave limit that still leaves a safe route.</b> Legs to the "
                         "right of the dashed line are closed at the limit you chose.")
            st.plotly_chart(gr.barres_bascule(bas[bas.rejeu == nom], hs_max), config=gr.CONFIG, width="stretch")
            _b = bas[bas.rejeu == nom]
            _fr = _b[_b.seuil_bascule_m > hs_max]
            _fragile = _b.sort_values("seuil_bascule_m").iloc[-1]
            commun.cle_de_lecture(
                [("cadre", NOIR, "White bar: a safe route exists"),
                 ("hachures", ROUGE, "Red hatched, CLOSED: no safe route"),
                 ("tirets", NOIR, "Dashed line: the limit you chose"),
                 ("texte:m", NOIR, "Bar: tipping point, in metres")],
                [f"<b>{len(_fr)}</b> of {len(_b)} legs closed at {nb(hs_max, 1)} m.",
                 f"Most fragile: <b>{_fragile.troncon}</b>, safe only from {nb(_fragile.seuil_bascule_m, 2)} m.",
                 "Minimax path: a route is as bad as its highest wave."])
    with c2:
        if syn is not None:
            s_ = syn[syn.rejeu == nom].sort_values("hs_max_m", ascending=False)
            st.markdown("**The same week at each limit**")
            st.dataframe(pd.DataFrame({
                "limit": [f"{nb(x, 1)} m" for x in s_.hs_max_m],
                "closed": [f if f == "aucun" else f"{len(f.split())} ports" for f in s_.F],
                "stops": [decision_en(q) for q in s_.qb_decision],
                "wait": [f"{nb(a_)} h" if pd.notna(a_) else "–" for a_ in s_.attente_h],
                "earliest arrival": [f"+{nb(a_, 2)} h" if pd.notna(a_) else "–" for a_ in s_.retard_min_vmax_h]}
            ).replace({"aucun": "none"}), hide_index=True, width="stretch")
    if att is not None and len(att["essais"]):
        st.markdown(f"**Waiting in {nom_port(att['origine'])}: every hour, Dijkstra looks for a safe route**")
        commun.intro("<b>The waiting, hour by hour.</b> Each mark is one try; the first route that stays safe at the "
                     "hours the ship would really pass is the departure.")
        st.plotly_chart(gr.bande_attente(att["essais"], att["origine"], hs_max), config=gr.CONFIG, width="stretch")
        _e = att["essais"]
        _lie = int((_e.route_sure.astype(bool) & ~_e.verifiee.astype(bool)).sum())
        commun.cle_de_lecture(
            [("croix", NOIR, "✕: no safe route at that hour"),
             ("rond-plein", SARCELLE, "Teal dot: a safe route that holds"),
             ("trait", SARCELLE, "Line: the hour the ship leaves")],
            [f"<b>{len(_e)}</b> hours tested with Dijkstra; the ship leaves after <b>{nb(att['attente_h'])} h</b>.",
             (f"<b>{_lie}</b> hour(s) where a path exists but meets high waves at the real hours."
              if _lie else "Each hour a path exists, it is also safe at the real hours."),
             f"Departure: {utc(att['depart_utc'])} UTC."])
    lec = commun.lire("e5/sensibilite_lecture.csv")
    if lec is not None and (lec.rejeu == nom).any():
        l_ = lec[lec.rejeu == nom]
        st.markdown("**Does the wait depend on how the weather is read? (limit 5.0 m, D-E5-09)**")
        st.dataframe(pd.DataFrame({
            "passage": [f"{nom_port(o)} → {nom_port(a_)}" for o, a_ in zip(l_.origine, l_.arrivee)],
            "reading": [(f"{'when passing' if m == 'passage' else 'worst'} ± {nb(h)} h" if m != "depart"
                         else "at departure") + (" (kept)" if r else "") for m, h, r in zip(l_["mode"], l_.marge_h,
                                                                                           l_.retenu)],
            "wait": [f"{nb(a_)} h" for a_ in l_.attente_h]}), hide_index=True, width="stretch")
        st.caption("Reading at departure never waits: the sea is calm when leaving, the storm comes during the "
                   "crossing. That is why the sea is read when the ship passes.")

    p1 = commun.lire(f"e5/phase1_{nom}_hs{hs_max:.1f}.csv")
    statuts = {"route directe sûre": "direct route safe", "tenable": "can be kept", "impossible": "impossible",
               "aucune route sûre (port fermé : Q-B)": "no safe route (port closed: stop choice)",
               "aucune route sûre (retour : attente)": "no safe route (way home: wait)"}

    def _blocage(b):
        if not isinstance(b, str) or not b:
            return ""
        noms_c = {"troncon": "crossing time of leg", "vmax": "top speed on leg", "arr_tard": "latest arrival, stop",
                  "dep_tot": "earliest departure, stop", "arr_tot": "earliest arrival, stop",
                  "dep_tard": "latest departure, stop"}
        out = []
        for c_ in b.split(" ; "):
            base, _, k = c_.rpartition("_")
            out.append(f"{noms_c.get(base, base)} {k}")
        return "; ".join(out)

    if p1 is not None:
        p1 = p1[p1.statut != "route directe sûre"]
        st.markdown("**Can the timetable be kept? Phase I and the Farkas certificate**")
        if p1.empty:
            st.caption("Every direct route is safe at this limit: no timetable to test with Phase I.")
        else:
            st.dataframe(pd.DataFrame({
                "leg": p1.troncon, "status": [statuts.get(s_, s_) for s_ in p1.statut],
                "detour": [f"+{nb(v, 1)} nm" if pd.notna(v) else "–" for v in p1.detour_nm],
                "speed cap": [f"{nb(v, 1)} kn" for v in p1.plafond_kn],
                "Phase I": [f"{nb(v, 2)} h" if pd.notna(v) else "–" for v in p1.phase1_h],
                "blocking constraints (Farkas)": [_blocage(b) for b in p1.get("blocage", pd.Series([""] * len(p1), index=p1.index))]}), hide_index=True,
                width="stretch")
            st.caption("Phase I > 0: no timetable works; the Farkas certificate names the constraints that block each "
                       "other. Speed cap of 16 knots in rough sea (H).")
    if ok is not None:
        commun.controle(ok, "live recompute = resultats/e5/sensibilite_hs_max.csv (closed ports, stops, way home, "
                        "wait).", "")
    commun.hypotheses([
        "Safety limit of 5.0 m by default, without a source: hence the tipping point shown for each leg.",
        "Sea read at the estimated passing hour, ± 3 h (no space-time graph).",
        "Summer timetable replayed on winter weather; waiting tested every hour, up to 72 h.",
        "Penalties for a skipped or replaced stop (no source); speed cap of 16 knots in rough sea.",
    ])
    commun.source("resultats/e5 (python -m src.models.reagir); Neo4j (GRAPHE_DECISIONS) or "
                  "data/neo4j_browser/graphe_decisions_2026-11-27.csv; data/weather/grille (ERA5-Ocean, Open-Meteo); real "
                  "decisions: Cruise Mummy and CruiseHive, January 2026 (docs/BIBLIOGRAPHIE.md); coastline: "
                  "Natural Earth.")

commun.sources_chapitre(4)                     # sources de ce chapitre, cliquables (D-E6-31)
