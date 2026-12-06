"""Calculs RAPIDES relancés par le tableau de bord (moins d'une seconde chacun).

Aucun modèle nouveau : on appelle les fonctions validées en E4 (reglages.py, schedule_audit.py,
berthing.py). Sert à la page « Réglages » quand on bouge un curseur (fenêtre commerciale,
part des passagers à terre). Avec les réglages de config.yaml, le recalcul doit redonner
exactement resultats/e4 : c'est le contrôle affiché sur la page.

Lien avec le cours : Q-E, partie 2 (flots, Ford-Fulkerson) et partie 1 (dualité) ;
Q-C, partie 1 (Programmation Linéaire, dualité, sensibilité).
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app import commun
from src.models import reglages as rg
from src.models import schedule_audit as sa
from src.models.berthing import duree_min_escale


@st.cache_data(show_spinner=False)
def entrees_q4() -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """(q4, horaire, source). Neo4j d'abord (requête Q4 et HORAIRE_PUBLIE, contrôlées contre
    les fichiers de E1 par reglages.entrees_graphe) ; sinon les fichiers de E1 (même contenu)."""
    cfg = commun.config()
    hs = rg.hs_saison(commun.RACINE)
    kg = commun.graphe()
    if kg is not None:
        try:
            q4, hor, _ = rg.entrees_graphe(kg, cfg, hs)
            return q4, hor, "Neo4j (Q4, HORAIRE_PUBLIE), zero gap with the E1 files"
        except Exception:
            pass
    q4, hor = sa.entrees_provisoires(cfg, cfg.v("graphe.depart_reference"))
    q4["hs"] = [float(hs[f"T{k}"]) for k in q4.seq]
    q4["hs_source"] = "saison E3"
    return q4, hor, "E1 files (Neo4j offline; same content as Q4)"


@st.cache_data(show_spinner=False)
def flot(part_a_terre: float) -> dict:
    """Q-E : flot maximal et coupe minimale de Marseille (NetworkX et PL), durée minimale d'escale."""
    cfg = commun.config().avec({"escales.part_passagers_a_terre": float(part_a_terre)})
    return duree_min_escale(cfg)


@st.cache_data(show_spinner=False)
def audit(delta_h: float, part_a_terre: float) -> dict:
    """Q-C : variantes A (110 h de mer fixées) et B (escales raccourcies, borne haute)."""
    cfg = commun.config().avec({"escales.part_passagers_a_terre": float(part_a_terre)})
    q4, hor, src = entrees_q4()
    fl = flot(part_a_terre)
    milieu = (q4.e + q4.lmax) / 2                      # même construction que reglages.regler (sensibilité)
    q4d = q4.assign(e=milieu - delta_h, lmax=milieu + delta_h)
    s_min = rg.s_min_ports(cfg, fl, list(q4.to_id[:-1]))
    A = sa.auditer_horaire(q4d, hor, cfg, s_min, escales_fixees=True)
    B = sa.auditer_horaire(q4d, hor, cfg, s_min)
    return {"A": A, "B": B, "q4": q4d, "source": src, "flot": fl}


REGLES = {"escale_min": "minimum stop", "dep_tot": "leave earlier", "arr_tard": "arrive later"}


def valeur_heure(B, ordre: list[str]) -> pd.DataFrame:
    """Ce que vaut UNE heure d'escale de moins, port par port, et la règle qui l'empêche (D-E6-24).

    Une escale ne raccourcit que si le navire part plus tôt ou arrive plus tard. Deux règles l'en
    empêchent (variante B, PL de Q-C) : la durée minimale d'escale (le flot de Marseille) et la fenêtre
    horaire (départ au plus tôt, arrivée au plus tard, ± h autour de l'heure publiée).
    * si la durée minimale est saturée (dual non nul) : valeur = |dual| de escale_min ;
    * sinon : valeur = le plus grand |dual| des deux règles de fenêtre (dep_tot, arr_tard).
    Ce ne sont que les variables duales déjà calculées (rien de nouveau dans le modèle) : le gain
    marginal de la fonction objectif si la règle cédait une heure (complémentarité, partie 1)."""
    d = B.duals
    lignes = []
    for p in ordre:
        dp = d[d.port_id == p]
        val = {f: float(dp[(dp.famille == f) & dp.sature].dual_usd_par_h.abs().sum()) for f in REGLES}
        if val["escale_min"] > 1e-4:
            f = "escale_min"
        else:
            f = max(("dep_tot", "arr_tard"), key=lambda k: val[k])
        lignes.append({"port_id": p, "valeur_usd_h": val[f] if val[f] > 1e-4 else 0.0,
                       "famille": f if val[f] > 1e-4 else "", "regle": REGLES[f] if val[f] > 1e-4 else "nothing"})
    return pd.DataFrame(lignes)


def chiffre_vedette(v: pd.DataFrame) -> pd.Series:
    """Gros chiffre de la page Tuning (option 1, D-E6-24) : l'escale la plus chère parmi celles que
    retient la durée minimale ; s'il n'y en a aucune, l'escale la plus chère retenue par la fenêtre."""
    mini = v[v.famille == "escale_min"]
    base = mini if len(mini) else v
    return base.sort_values("valeur_usd_h", ascending=False, kind="stable").iloc[0]


def cote_a_cote(res: dict) -> pd.DataFrame:
    """Même tableau que reglages.cote_a_cote (resultats/e4/cote_a_cote.csv)."""
    r = rg.ResultatE4(res["flot"], res["q4"], None, {}, res["A"], res["B"])
    return rg.cote_a_cote(r)


def controle_e4(res: dict) -> float:
    """Écart maximal entre le recalcul et resultats/e4/cote_a_cote.csv (réglages de config.yaml)."""
    f = commun.csv("e4/cote_a_cote.csv")
    c = cote_a_cote(res)
    cols = ["horaire_publie", "A_110h_mer_fixees", "B_escales_raccourcies_borne_haute"]
    return float((c[cols].to_numpy() - f[cols].to_numpy()).__abs__().max())


# =============================================================================== page 4 « Drapeau rouge »

# Semaines rejouées (clés = noms de src/weather/real_field.py) ; libellés affichés en anglais (D-E6-10).
REJEUX = {"harry": "Storm Harry (leaving 15 Jan 2026)",
          "2005-01-13": "Worst week in 30 years (leaving 13 Jan 2005)",
          "2003-01-30": "Second worst week (leaving 30 Jan 2003, appendix)"}
REJEUX_COURTS = {"harry": "Storm Harry · Jan 2026", "2005-01-13": "Worst week · Jan 2005",
                 "2003-01-30": "Jan 2003"}
# Nom de la tempête dans les titres de la page Red flag (phrase courte, D-E6-12).
REJEUX_TITRES = {"harry": "Storm Harry", "2005-01-13": "The worst week in 30 years", "2003-01-30": "January 2003"}


@st.cache_resource(show_spinner=False)
def grille():
    """Grille maritime de 0,5° (data/waypoints*.csv), versionnée dans le dépôt."""
    from src.models import routing as ro
    return ro.charger_grille(commun.RACINE)


def _route(r) -> dict:
    """ResultatRoute -> dictionnaire simple (mis en cache sur disque)."""
    return {"statut": r.statut, "points": list(r.points), "distance_nm": float(r.distance_nm),
            "duree_h": float(r.duree_h), "hs_pire_m": float(r.hs_pire_m)}


@st.cache_data(show_spinner=False, persist="disk")
def reagir(nom: str, hs_max: float, sig: str = "") -> dict:
    """Q-D puis Q-B sur la météo réelle, pour une semaine rejouée et un seuil Hs_max (≈ 1 s).

    Mêmes fonctions que src/models/reagir.py (aucun modèle modifié) : ports fermés F
    (real_field.ports_fermes), choix des escales (call_selection, PLNE et parcours en
    profondeur), attente au port de la dernière escale (real_field.attente_retour, Dijkstra
    répété), routes directe et sûre de chaque tronçon publié (routing, Dijkstra), dans le
    champ « heure de passage » (± 3 h, H) qui est la mer vue par Dijkstra.
    sig : commun.signature(), pour refaire le calcul si config.yaml, le code ou la météo changent.
    """
    from src.models import call_selection as cs
    from src.models import reagir as rgr
    from src.models import routing as ro
    from src.weather import real_field as rf
    from src.weather.worst_week import troncons_publies
    G = grille()
    c = commun.config().avec({"navire_meteo.hs_max_m": float(hs_max)})
    periode, t0 = rf.rejeu(c, nom)
    meteo = rf.charger_meteo(periode, G)
    fermes, detail, retour = rf.ports_fermes(G, c, nom)
    legs = []
    for r in troncons_publies()[0].itertuples():
        champ = rf.champ_troncon(G, c, meteo, t0, r.from_id, r.dep_h, r.to_id)
        sure, directe = ro.route(G, champ, c, r.from_id, r.to_id), ro.route_directe(G, champ, c, r.from_id, r.to_id)
        legs.append({"troncon": r.troncon, "from_id": r.from_id, "to_id": r.to_id,
                     "depart_utc": (t0 + pd.Timedelta(hours=r.dep_h)).strftime("%Y-%m-%dT%H:%MZ"),
                     "champ": {k: float(v) for k, v in champ.items()}, "sure": _route(sure),
                     "directe": _route(directe), "phrase": ro.phrase_drapeau_rouge(directe, sure, r.from_id, r.to_id)})
    attente = None
    if not retour:
        att = rf.attente_retour(G, c, nom, detail.attrs["retour_origine"], detail.attrs["retour_depart_h"])
        attente = {"statut": att.statut, "origine": att.origine, "arrivee": att.arrivee,
                   "attente_h": float(att.attente_h), "essais": att.essais,
                   "depart_publie_utc": att.utc(att.depart_publie_h).strftime("%Y-%m-%dT%H:%MZ")}
        if att.trouvee:
            champ = rf.champ_troncon(G, c, meteo, t0, att.origine, att.depart_h, att.arrivee)
            attente.update(route=_route(att.route), detour_nm=float(att.detour_nm),
                           depart_utc=att.utc(att.depart_h).strftime("%Y-%m-%dT%H:%MZ"),
                           champ={k: float(v) for k, v in champ.items()},
                           directe=_route(ro.route_directe(G, champ, c, att.origine, att.arrivee)))
    distances = rgr.distances_grille(G) if c.v("reagir.distances_qb") == "grille" else None
    inst, plne, dfs, audit = cs.resoudre_scenario(c, fermes, distances=distances)
    return {"nom": nom, "hs_max": float(hs_max), "F": list(fermes), "detail": detail.reset_index(drop=True),
            "retour": bool(retour), "legs": legs, "attente": attente,
            "qb": {"decision": cs.resume_decision(inst, plne), "cout_usd": float(plne.objectif),
                   "dfs_usd": float(dfs.objectif), "phrases": cs.phrases_commandant(inst, plne, audit)}}


# ----------------------------------------------------------------------------- la tempête coupe le graphe (D-E6-25)

def _etat_graphe(G, champ: dict, c, A: str, B: str, aretes: list) -> dict:
    """Une image : quelles arêtes la tempête retire, ce qui reste relié à A, et le seuil de bascule.

    Mêmes fonctions que la route sûre (routing.valuer, sans_ports_de_passage) : rien de nouveau dans
    le modèle. Lecture « théorie des graphes » (partie 2) :
    * composante connexe de A dans le graphe sûr ; B y est-il ? (parcours) ;
    * la coupe : arêtes retirées qui joignent cette composante au reste (S, V \\ S) ;
    * le seuil de bascule : la plus petite limite de vagues qui relie A à B, c'est-à-dire la plus
      grande vague du chemin « minimax », lue sur l'arbre couvrant minimal (Kruskal) pondéré par la
      vague la plus haute de chaque arête ;
    * le plus court chemin (Dijkstra) quand A et B sont reliés."""
    import networkx as nx
    from src.models import routing as ro
    H = ro.sans_ports_de_passage(ro.valuer(G, champ, c), (A, B))
    comp = nx.node_connected_component(H, A)
    etats = []
    for a, b, _ in aretes:
        if H.has_edge(a, b):
            etats.append("0" if a in comp else "1")            # sûre, reliée à A / sûre, ailleurs
        else:
            etats.append("3" if (a in comp) != (b in comp) else "2")   # retirée : sur la coupe / ailleurs
    K = nx.Graph()                                              # vague la plus haute de chaque arête
    for a, b, at in G.edges(data=True):
        hs = [champ[x] for x in at["cellules"] if x in champ]
        if hs and (G.nodes[a].get("type") != "port" or a in (A, B)) and (G.nodes[b].get("type") != "port" or b in (A, B)):
            K.add_edge(a, b, hs=max(hs))
    try:
        arbre = nx.minimum_spanning_tree(K, weight="hs")
        chemin_mm = nx.shortest_path(arbre, A, B)
        bascule = max(arbre[u][v]["hs"] for u, v in zip(chemin_mm, chemin_mm[1:]))
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        bascule = float("nan")
    relie = B in comp
    chemin = nx.dijkstra_path(H, A, B, weight="longueur") if relie else []
    return {"etats": "".join(etats), "relie": relie, "taille": len(comp), "coupe": etats.count("3"),
            "retirees": etats.count("2") + etats.count("3"), "bascule_m": float(bascule), "chemin": chemin}


@st.cache_data(show_spinner=False, persist="disk")
def coupures(nom: str, hs_max: float, sig: str = "") -> dict:
    """« The storm cuts the graph » (page 4) : la grille maritime vue comme un graphe, heure par heure.

    Question posée au graphe, selon la situation (mêmes choix que la page) :
    * attente au port (retour impossible à l'heure publiée) : de la dernière escale à La Goulette,
      une image par heure essayée par attente_retour (0, 1, 2 h, ... jusqu'au départ) ;
    * un port de la boucle fermé : du port précédent à ce port, à l'heure de départ prévue ;
    * sinon : le retour vers La Goulette, à l'heure publiée.
    sig : commun.signature(), pour refaire le calcul si config.yaml, le code ou la météo changent."""
    from src.weather import real_field as rf
    G = grille()
    c = commun.config().avec({"navire_meteo.hs_max_m": float(hs_max)})
    periode, t0 = rf.rejeu(c, nom)
    meteo = rf.charger_meteo(periode, G)
    fermes, detail, retour = rf.ports_fermes(G, c, nom)
    A, h0 = detail.attrs["retour_origine"], float(detail.attrs["retour_depart_h"])
    B, heures, cas = rf.PORT_ATTACHE, [0.0], "retour"
    R = reagir(nom, hs_max, sig)
    if R["attente"] is not None:
        cas = "attente"
        ess = R["attente"]["essais"]
        heures = [float(w) for w in ess.attente_h] if len(ess) else [0.0]
    elif fermes:
        boucle = [p for p in ["ITPMO", "ITNAP", "ITLIV", "FRMRS", "ESBCN"] if p in fermes]
        lig = detail[detail.port == (boucle[0] if boucle else fermes[0])].iloc[0]
        A, B, cas = lig.origine, lig.port, "ferme"
        h0 = (pd.Timestamp(lig.depart_utc) - t0) / pd.Timedelta(hours=1)
    aretes = [(a, b, at) for a, b, at in G.edges(data=True)
              if (G.nodes[a].get("type") != "port" or a in (A, B)) and (G.nodes[b].get("type") != "port" or b in (A, B))]
    # « vérifiée » : la route de Dijkstra passe aussi le contrôle aux vraies heures de passage
    # (attente_retour, mode « passage ») ; reliée ne suffit pas toujours (2005, 3,5 m : 9 heures).
    verif = (dict(zip(R["attente"]["essais"].attente_h.astype(float), R["attente"]["essais"].verifiee.astype(bool)))
             if cas == "attente" and len(R["attente"]["essais"]) else {})
    images = []
    for w in heures:
        champ = rf.champ_troncon(G, c, meteo, t0, A, h0 + w, B)
        e = _etat_graphe(G, champ, c, A, B, aretes)
        e.update(attente_h=w, depart_utc=(t0 + pd.Timedelta(hours=h0 + w)).strftime("%Y-%m-%dT%H:%MZ"),
                 verifiee=bool(verif.get(w, e["relie"])) and e["relie"])
        images.append(e)
    noeuds = {n: (float(at["lat"]), float(at["lon"])) for n, at in G.nodes(data=True)}
    return {"cas": cas, "A": A, "B": B, "hs_max": float(hs_max), "images": images,
            "aretes": [(a, b) for a, b, _ in aretes], "noeuds": noeuds,
            "n_noeuds": len({x for a, b, _ in aretes for x in (a, b)}), "n_aretes": len(aretes)}


# =============================================================================== page 5 « Briefing » (M5)

def _plan(p) -> dict:
    return {"nom": p.nom, "description": p.description, "modeles": p.modeles, "admissible": bool(p.admissible),
            "motif": p.motif, "carburant_t": p.carburant_t, "retard_h": p.retard_h, "confort_h": p.confort_h,
            "co2_t": p.co2_t, "cout_usd": p.cout_usd, "hs_pire_m": p.hs_pire_m,
            "inconfort_mer_h": p.inconfort_mer_h, "escale_perdue_h": p.escale_perdue_h}


@st.cache_data(show_spinner=False, persist="disk")
def m5(nom: str, hs_max: float, sig: str = "") -> dict:
    """M5 sur la météo réelle (≈ 2 s) : plans candidats, table des gains, scores par jeu de poids.

    Même enchaînement que reagir.rejouer_seuil (multiobjective.plans_candidats puis comparer) ;
    aucun modèle modifié. Si aucun plan n'est admissible, on le dit (pas de recommandation).
    sig : commun.signature(), pour refaire le calcul si config.yaml, le code ou la météo changent.
    """
    from src.models import multiobjective as mo
    from src.weather import real_field as rf
    G = grille()
    c = commun.config().avec({"navire_meteo.hs_max_m": float(hs_max)})
    fermes, detail, _ = rf.ports_fermes(G, c, nom)
    try:
        plans = mo.plans_candidats(c, G, rf.situation_m5(c, nom, fermes, detail))
    except Exception as e:                                   # météo hors période, aucune route...
        return {"erreur": f"{type(e).__name__} : {e}", "plans": []}
    sortie = {"plans": [_plan(p) for p in plans], "erreur": ""}
    if any(p.admissible for p in plans):
        r = mo.comparer(plans, c)
        sortie.update(scores=r.scores, gains=r.gains, normalise=r.normalise, recommandes=r.recommandes,
                      marges=r.marges, pareto=r.pareto, non_supportes=r.non_supportes,
                      phrases=mo.phrases_briefing(r))
    return sortie
