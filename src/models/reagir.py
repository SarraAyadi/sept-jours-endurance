"""Étape E5 « Réagir » : rejeux réels (Q-B, Q-D), sensibilité à Hs_max, comparaison aux décisions réelles.

Ce module ne contient AUCUN nouveau modèle : il enchaîne, sur la météo réelle (ERA5-Ocean sur
la grille), les modèles écrits en E5a à E5d, pour chaque semaine rejouée (tempête Harry,
13 janvier 2005, 30 janvier 2003 : graphe.scenarios_meteo) et chaque seuil de sécurité
Hs_max (reagir.seuils_hs_max : 5,0 ; 4,0 ; 3,5 m, H) :
1. ports fermés F (real_field.ports_fermes : aucune route sûre au créneau, Q-D) ;
2. choix des escales (Q-B, PLNE avec Big M, contrôle par parcours en profondeur), distances
   de la grille (reagir.distances_qb) ;
3. retour impossible : attente à la dernière escale (E5d), puis Phase I et certificat de
   Farkas sur l'arrivée à La Goulette ;
4. Phase I et Farkas tronçon par tronçon quand la route sûre fait un détour ;
5. M5 : plans comparés par jeux de poids ;
6. Q5 : le Scenario, EVALUATES et TRIGGERED_BY (zones en danger de Q3, ports fermés, retour
   impossible) sont écrits dans le graphe Neo4j.
Pour Harry, les décisions réelles des compagnies (reagir.decisions_reelles) sont rejouées
passage par passage, et comparées sans les embellir (page « Drapeau rouge »).

Données lues dans Neo4j : Q1 (statut des ports de substitution, contrôlé contre
data/ports.csv) et Q3 (zones en danger, déclencheurs de Q5). La météo horaire de la grille
reste dans data/weather/grille/*.parquet (D-E2-03 : le graphe porte les zones, Q-D le passage).

Lien avec le cours
------------------
* Partie 2, plus court chemin : Dijkstra (Q-D) ; seuil de bascule = chemin « minimax »
  (variante de Dijkstra où la longueur d'un chemin est son arête la plus haute, pas la somme) ;
  parcours de graphe (accessibilité des ports, F).
* Partie 1 : PLNE et Big M (Q-B) ; Phase I et certificat de Farkas (cours de Gonzales, 3.4 et
  3.7) ; somme pondérée (M5) ; dualité (Q-C, rappelée dans les plans).

Utilisation (PowerShell, à la racine du dépôt, environnement virtuel activé, Neo4j lancé)
--------------------------------------------------------------------------------------
    python -m src.models.reagir                       # tout (3 semaines x 3 seuils) : quelques minutes
    python -m src.models.reagir --rejeu harry         # une seule semaine
    python -m src.models.reagir --sans-graphe         # sans Neo4j (ni Q1, ni Q3, ni Q5)

Sorties : resultats/e5/ (CSV et resume_e5.md). Toutes les heures sont en UTC.
"""
from __future__ import annotations

import argparse
import heapq
import sys
import time
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd

from src.config import RACINE, Config, charger_config
from src.models import call_selection as cs
from src.models import infeasibility as inf
from src.models import multiobjective as mo
from src.models import routing as ro
from src.weather import real_field as rf

NOMS = ro.NOMS_PORTS


def _n(x, d=1) -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "–"
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def nom_port(p: str) -> str:
    return NOMS.get(p, p)


def cle_seuil(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


# --------------------------------------------------------------------------- seuil de bascule (minimax)

def seuil_bascule(G: nx.Graph, champ: dict, cfg: Config, depart: str, arrivee: str) -> float:
    """Plus petit Hs_max pour lequel une route sûre relie `depart` à `arrivee` dans ce champ.

    Chemin « minimax » : variante de Dijkstra (partie 2, plus court chemin) où la longueur d'un
    chemin est la plus forte mer de ses arêtes (max) au lieu de la somme. Une arête est sûre
    si sa mer la plus forte (hs_pire de routing.valuer) ne dépasse pas Hs_max : la route existe
    donc si et seulement si Hs_max >= cette valeur. Les autres ports ne sont jamais des points
    de passage (D-E1-16). Renvoie inf si les deux ports ne sont pas reliés du tout.
    """
    H = ro.sans_ports_de_passage(ro.valuer(G, champ, cfg, securite=False), (depart, arrivee))
    meilleur = {depart: 0.0}
    tas = [(0.0, depart)]
    while tas:
        m, n = heapq.heappop(tas)
        if n == arrivee:
            return m
        if m > meilleur.get(n, float("inf")):
            continue
        for v in H.neighbors(n):
            c = max(m, H[n][v]["hs_pire"])
            if c < meilleur.get(v, float("inf")):
                meilleur[v] = c
                heapq.heappush(tas, (c, v))
    return float("inf")


def heure_depuis_appareillage(cfg: Config, nom: str, utc: str) -> float:
    _, t0 = rf.rejeu(cfg, nom)
    t = pd.Timestamp(utc)
    t = t.tz_convert(None) if t.tzinfo else t
    return (t - t0).total_seconds() / 3600


# --------------------------------------------------------------------------- tronçons publiés

def bascules_troncons(G: nx.Graph, cfg: Config, nom: str) -> pd.DataFrame:
    """Seuil de bascule de chaque tronçon publié, à son heure publiée (mode « passage »)."""
    from src.weather.worst_week import troncons_publies
    _, t0 = rf.rejeu(cfg, nom)
    meteo = rf.charger_meteo(rf.rejeu(cfg, nom)[0], G)
    lignes = []
    for r in troncons_publies()[0].itertuples():
        champ = rf.champ_troncon(G, cfg, meteo, t0, r.from_id, r.dep_h, r.to_id)
        directe = ro.route_directe(G, champ, cfg, r.from_id, r.to_id)
        lignes.append({"rejeu": nom, "troncon": r.troncon, "from_id": r.from_id, "to_id": r.to_id,
                       "depart_utc": (t0 + pd.Timedelta(hours=r.dep_h)).strftime("%Y-%m-%dT%H:%MZ"),
                       "hs_pire_route_directe_m": round(directe.hs_pire_m, 2),
                       "seuil_bascule_m": round(seuil_bascule(G, champ, cfg, r.from_id, r.to_id), 2)})
    return pd.DataFrame(lignes)


def phase1_troncons(G: nx.Graph, cfg: Config, nom: str) -> pd.DataFrame:
    """Phase I et certificat de Farkas, tronçon par tronçon (même enchaînement que infeasibility.rejouer).

    Pour chaque tronçon publié : route sûre de Q-D à l'heure de passage ; sans détour, rien à
    tester ; avec détour, l'horaire est testé à la vitesse du navire puis avec le plafond de
    mer forte (H). Retour impossible : traité par l'attente (rejouer_seuil), pas ici.
    """
    v_forte = cfg.v("multiobjectif.situation")["v_max_kn"]
    q4, _ = inf.entrees_provisoires(cfg)
    lignes = []
    for i, (dep, arr) in enumerate(zip(q4.from_id, q4.to_id), start=1):
        for v in (None, v_forte):
            base = {"troncon": f"T{i}", "from_id": dep, "to_id": arr,
                    "plafond_kn": v if v is not None else cfg.v("navire.v_max_kn")}
            cfg2, cle = rf.scenario_infaisabilite(cfg, nom, (dep, arr), v_max_kn=v)
            try:
                sc, p1, cert, _, _ = inf.diagnostiquer_scenario(cfg2, cle, G)
            except inf.AucuneRouteSure:
                lignes.append({**base, "statut": "aucune route sûre" + (" (retour : attente)" if arr == rf.PORT_ATTACHE
                                                                       else " (port fermé : Q-B)")})
                break
            if v is None and sc.detour_nm < 0.05:
                lignes.append({**base, "statut": "route directe sûre", "detour_nm": 0.0, "phase1_h": 0.0})
                break
            lignes.append({**base, "statut": "tenable" if p1.faisable else "impossible",
                           "detour_nm": round(sc.detour_nm, 1), "phase1_h": round(p1.valeur, 2),
                           "farkas_valide": None if p1.faisable else bool(cert and cert.valide),
                           "blocage": "" if p1.faisable or cert is None else " ; ".join(cert.multiplicateurs)})
    return pd.DataFrame(lignes)


# --------------------------------------------------------------------------- un rejeu, un seuil

def distances_grille(G: nx.Graph) -> dict:
    D = ro.distances_ports(G)
    return {(a, b): float(D.loc[a, b]) for a in D.index for b in D.columns}


def rejouer_seuil(G: nx.Graph, cfg: Config, nom: str, hs_max: float, distances: dict | None,
                  avec_m5: bool = True, journal=print) -> dict:
    """Toute la chaîne de E5 pour un rejeu et un seuil Hs_max. Renvoie un dictionnaire de résultats."""
    c = cfg.avec({"navire_meteo.hs_max_m": float(hs_max)})
    res = {"rejeu": nom, "hs_max_m": float(hs_max)}
    fermes, detail, retour = rf.ports_fermes(G, c, nom)
    res.update(F=fermes, detail=detail, retour_possible=bool(retour))
    inst, plne, dfs, audit = cs.resoudre_scenario(c, fermes, distances=distances)
    res.update(qb_decision=cs.resume_decision(inst, plne), qb_cout_usd=float(plne.objectif),
               qb_dfs_usd=float(dfs.objectif), qb_phrases=cs.phrases_commandant(inst, plne, audit))
    res["attente"] = None
    if not retour:
        att = rf.attente_retour(G, c, nom, detail.attrs["retour_origine"], detail.attrs["retour_depart_h"])
        res["attente"] = att
        publie = (att.origine, att.arrivee) in set(zip(*inf.entrees_provisoires(c)[0][["from_id", "to_id"]].T.values))
        res["phase1_retour_note"] = ""
        if att.statut == "attente" and not publie:
            # La dernière escale prévue (Barcelone) est fermée : le retour part d'une escale plus tôt dans la
            # boucle (D-E5-08). Ce tronçon n'existe pas dans l'horaire publié : la Phase I sur l'arrivée à
            # La Goulette n'a pas de fenêtre de départ publiée à tester. On le dit, rien n'est inventé.
            res["phase1_retour_note"] = (f"Phase I du retour non calculée : départ de {nom_port(att.origine)}, "
                                         "tronçon hors de l'horaire publié (dernière escale prévue fermée)")
        if att.statut == "attente" and publie:
            delta = c.v("escales.delta_fenetre_h")
            for v, cle in ((None, "vmax"), (c.v("multiobjectif.situation")["v_max_kn"], "plafond")):
                _, p1, cert, _ = inf.diagnostiquer_attente(c, G, nom, att.origine, att.arrivee, att.attente_h, v)
                res[f"retard_min_{cle}_h"] = inf.retard_minimal_h(cert, p1, delta)
                res[f"phase1_{cle}_h"] = float(p1.valeur)
                res[f"farkas_{cle}"] = None if p1.faisable else bool(cert and cert.valide)
    res["phase1"] = phase1_troncons(G, c, nom)
    res["m5"] = None
    if avec_m5:
        try:
            plans = mo.plans_candidats(c, G, rf.situation_m5(c, nom, fermes, detail))
            res["m5"] = mo.comparer(plans, c) if any(p.admissible for p in plans) else plans
        except (ValueError, inf.AucuneRouteSure) as e:            # météo hors période, aucune route
            res["m5"] = str(e)
    return res


def _impossibles(p1: pd.DataFrame, vmax: bool) -> int:
    """Nombre de tronçons dont la Phase I est > 0, à la vitesse maximale ou au plafond de mer forte (H)."""
    if p1.empty or "statut" not in p1:
        return 0
    v_max = charger_config().v("navire.v_max_kn")
    garde = (p1.plafond_kn == v_max) if vmax else (p1.plafond_kn != v_max)
    return int(((p1.statut == "impossible") & garde).sum())


def ligne_synthese(r: dict) -> dict:
    """Une ligne du tableau de sensibilité (resultats/e5/sensibilite_hs_max.csv)."""
    att = r["attente"]
    m5 = r["m5"]
    l = {"rejeu": r["rejeu"], "hs_max_m": r["hs_max_m"], "F": " ".join(r["F"]) or "aucun",
         "retour_heure_publiee": "possible" if r["retour_possible"] else "impossible",
         "attente_h": att.attente_h if att is not None and att.trouvee else (None if att is None else float("nan")),
         "attente_statut": "" if att is None else att.statut,
         "depart_retour_utc": "" if att is None or not att.trouvee else att.utc(att.depart_h).strftime("%Y-%m-%dT%H:%MZ"),
         "retard_min_vmax_h": r.get("retard_min_vmax_h"), "retard_min_plafond_h": r.get("retard_min_plafond_h"),
         "retour_depuis": "" if att is None else att.origine,
         "note": r.get("phase1_retour_note", ""),
         "qb_decision": r["qb_decision"], "qb_cout_usd": round(r["qb_cout_usd"], 0),
         "troncons_impossibles_vmax": _impossibles(r["phase1"], vmax=True),
         "troncons_impossibles_plafond": _impossibles(r["phase1"], vmax=False)}
    if isinstance(m5, mo.ResultatM5):
        l["m5_admissibles"] = sum(p.admissible for p in m5.plans)
        for jeu, noms in m5.recommandes.items():
            l[f"m5_{jeu}"] = " = ".join(noms)
    elif isinstance(m5, list):
        l["m5_admissibles"] = 0
    elif isinstance(m5, str):
        l["m5_admissibles"], l["m5_erreur"] = None, m5[:200]
    return l


# --------------------------------------------------------------------------- décisions réelles (Harry)

def comparer_reel(G: nx.Graph, cfg: Config, nom: str, seuils: list) -> pd.DataFrame:
    """Chaque décision réelle, rejouée à chaque seuil : verdict de l'outil, accord, seuil de bascule.

    Verdict : « ouvert » si une route sûre existe à l'heure de départ (H) ; sinon « fermé »,
    avec la première heure de départ sûre (Dijkstra répété, E5d) dans l'horizon de 72 h (H).
    Accord : verdict = ce que la compagnie a fait (attendu). Seuil de bascule : l'outil ferme
    ce passage dès que Hs_max est sous cette valeur (chemin minimax), quel que soit le seuil.
    """
    cas = cfg.v("reagir.decisions_reelles").get(nom, [])
    if not cas:
        return pd.DataFrame()
    periode, t0 = rf.rejeu(cfg, nom)
    meteo = rf.charger_meteo(periode, G)
    lignes = []
    for c in cas:
        h = heure_depuis_appareillage(cfg, nom, c["depart_utc"])
        champ = rf.champ_troncon(G, cfg, meteo, t0, c["origine"], h, c["arrivee"])
        bascule = seuil_bascule(G, champ, cfg, c["origine"], c["arrivee"])
        acces = [m for m in G.neighbors(c["arrivee"]) if m in meteo.hs.columns]
        for x in seuils:
            cx = cfg.avec({"navire_meteo.hs_max_m": float(x)})
            att = rf.attente_retour(G, cx, nom, c["origine"], h, arrivee=c["arrivee"])
            if att.statut == "sans_attente":
                verdict = "ouvert"
            elif att.statut in ("attente", "aucune_fenetre"):
                verdict = "fermé"
            else:
                verdict = "non évalué (hors période)"
            route = att.route if att.trouvee else None
            l = {"cas": c["id"], "navire": c["navire"], "origine": c["origine"], "arrivee": c["arrivee"],
                 "depart_utc": c["depart_utc"], "hs_max_m": float(x), "attendu": c["attendu"],
                 "verdict_outil": verdict, "accord": verdict.replace("é", "e") == c["attendu"],
                 "seuil_bascule_m": round(bascule, 2),
                 "attente_outil_h": att.attente_h if att.trouvee else (float("nan") if att.statut != "aucune_fenetre"
                                                                       else float(att.horizon_h)),
                 "attente_au_dela_horizon": att.statut == "aucune_fenetre",
                 "attente_reelle_min_h": c.get("attente_reelle_min_h"),
                 "hs_pire_route_m": round(route.hs_pire_m, 2) if route else float("nan"),
                 "detour_nm": round(att.detour_nm, 1) if att.trouvee else float("nan"),
                 "decision_reelle": c["decision"]}
            lignes.append(l)
        hs_acces = meteo.hs[acces]
        jour = pd.Timestamp(c["depart_utc"]).tz_convert(None).normalize() + pd.Timedelta(days=1)   # jour de l'escale (H)
        if hs_acces.index.tz is not None:
            jour = jour.tz_localize("UTC")
        bloc = hs_acces.loc[jour: jour + pd.Timedelta(hours=23)]
        for l in lignes[-len(seuils):]:
            l["hs_abords_arrivee_jour_m"] = round(float(np.nanmax(bloc.to_numpy())), 2) if len(bloc) else float("nan")
    return pd.DataFrame(lignes)


def phrase_comparaison(t: pd.DataFrame) -> list[str]:
    """Une phrase par décision réelle : seuils où l'outil est d'accord, sans embellir."""
    phrases = []
    for cas, g in t.groupby("cas", sort=False):
        r0 = g.iloc[0]
        accords = [cle_seuil(x) for x, a in zip(g.hs_max_m, g.accord) if a]
        txt = (f"{r0.navire}, {nom_port(r0.origine)} → {nom_port(r0.arrivee)} (départ {r0.depart_utc}, H) : "
               f"la compagnie a {'renoncé à' if r0.attendu == 'ferme' else 'fait'} ce passage. ")
        if r0.attendu == "ferme":
            txt += (f"L'outil le ferme dès que Hs_max est sous {_n(r0.seuil_bascule_m, 2)} m"
                    + (f" : d'accord avec Hs_max = {', '.join(accords)} m." if accords else
                       " : en désaccord à tous les seuils testés."))
            att = g[g.accord & g.attente_reelle_min_h.notna()]
            if len(att):
                a = att.iloc[0]
                txt += (f" Attente de l'outil à Hs_max = {cle_seuil(a.hs_max_m)} m : "
                        + (f"plus de {_n(a.attente_outil_h, 0)} h (horizon)" if a.attente_au_dela_horizon
                           else f"{_n(a.attente_outil_h, 0)} h")
                        + f", contre au moins {_n(a.attente_reelle_min_h, 0)} h en réalité.")
        else:
            txt += (f"L'outil le garde ouvert tant que Hs_max ≥ {_n(r0.seuil_bascule_m, 2)} m"
                    + (f" : d'accord avec Hs_max = {', '.join(accords)} m." if accords else
                       " : en désaccord à tous les seuils testés."))
        phrases.append(txt)
    return phrases


# --------------------------------------------------------------------------- sensibilité à la lecture de la météo

LECTURES = [("passage", 1.0), ("passage", 3.0), ("passage", 6.0), ("pire", 3.0), ("depart", 0.0)]


def sensibilite_lecture(G: nx.Graph, cfg: Config, nom: str) -> pd.DataFrame:
    """Attente selon la façon de lire la météo pendant la traversée (Hs_max de config.yaml).

    Modes de real_field.champ_troncon : « passage » (retenu, Hs à l'heure de passage estimée,
    maximum sur ± marge), « pire » (maximum sur toute la traversée, plus prudent), « depart »
    (instantané au départ, plus optimiste). Marges testées : 1, 3 (retenue, H) et 6 h.
    Passages testés : le retour à La Goulette s'il est impossible à l'heure publiée (E5d) ;
    pour Harry, aussi La Valette → La Goulette (Silver Muse, reagir.decisions_reelles).
    Aucun modèle ne change : seul le champ de vagues donné à Dijkstra change.
    """
    passages = []
    _, detail, retour = rf.ports_fermes(G, cfg, nom)
    if not retour:
        passages.append(("retour", detail.attrs["retour_origine"], rf.PORT_ATTACHE, detail.attrs["retour_depart_h"]))
    for c in cfg.v("reagir.decisions_reelles").get(nom, []):
        if c["arrivee"] == rf.PORT_ATTACHE:
            passages.append((c["id"], c["origine"], c["arrivee"], heure_depuis_appareillage(cfg, nom, c["depart_utc"])))
    lignes = []
    for cle, o, a, h in passages:
        for mode, marge in LECTURES:
            att = rf.attente_retour(G, cfg, nom, o, h, mode=mode, marge_h=marge, arrivee=a)
            lignes.append({"rejeu": nom, "passage": cle, "origine": o, "arrivee": a,
                           "depart_prevu_utc": att.utc(h).strftime("%Y-%m-%dT%H:%MZ"),
                           "mode": mode, "marge_h": marge, "retenu": (mode, marge) == ("passage", 3.0),
                           "statut": att.statut, "attente_h": att.attente_h if att.trouvee else float("nan"),
                           "hs_pire_route_m": round(att.route.hs_pire_m, 2) if att.trouvee else float("nan"),
                           "detour_nm": round(att.detour_nm, 1) if att.trouvee else float("nan")})
    return pd.DataFrame(lignes)


def afficher_lecture(t: pd.DataFrame, journal=print) -> None:
    for (nom, cle), g in t.groupby(["rejeu", "passage"], sort=False):
        r0 = g.iloc[0]
        morceaux = []
        for r in g.itertuples():
            lib = (f"{r.mode} ± {r.marge_h:.0f} h" if r.mode != "depart" else "depart") + (" (retenu)" if r.retenu else "")
            val = f"{r.attente_h:.0f} h" if r.statut in ("attente", "sans_attente") else r.statut.replace("_", " ")
            morceaux.append(f"{lib} : {val}")
        journal(f"  {nom}, {nom_port(r0.origine)} → {nom_port(r0.arrivee)} (départ prévu {r0.depart_prevu_utc}) : "
                + " ; ".join(morceaux))


# --------------------------------------------------------------------------- graphe : Q1, Q3, Q5

def controle_q1(kg, cfg: Config) -> bool:
    """Q1 lue dans Neo4j = Q1 de data/ports.csv (celle qu'utilise call_selection.statuts_q1)."""
    from src.kg import requetes as rq
    n = rq.q1_ports(kg, cfg).set_index("id").statut
    f = cs.compatibilite_q1(pd.read_csv(RACINE / "data" / "ports.csv")).set_index("id").statut_q1
    return bool((n.sort_index() == f.reindex(n.index).sort_index()).all())


def declencheurs(kg, cfg: Config, r: dict) -> list[dict]:
    """TRIGGERED_BY du scénario : zones de Q3 au-delà de Hs_max, ports fermés F, retour impossible."""
    from src.kg import requetes as rq
    d = []
    if kg is not None:
        q3 = rq.q3_zones(kg, cfg, r["rejeu"])
        for z, g in q3.groupby("zone"):
            hs = float(g.hs_m.max())
            if hs >= r["hs_max_m"]:
                d.append({"id": f"{z}@{r['rejeu']}", "motif": f"Q3 : Hs de la zone {_n(hs, 2)} m ≥ Hs_max "
                                                              f"{_n(r['hs_max_m'])} m (tronçons {', '.join(sorted(set(g.troncon)))})"})
    for p in r["F"]:
        d.append({"id": p, "motif": f"Q-D : aucune route sûre au créneau (Hs_max {_n(r['hs_max_m'])} m) ; port fermé pour Q-B"})
    att = r["attente"]
    if att is not None:
        d.append({"id": rf.PORT_ATTACHE, "motif": "Q-D : retour impossible à l'heure publiée ; "
                  + (f"attente de {_n(att.attente_h, 0)} h à {nom_port(att.origine)}" if att.trouvee
                     else "aucune fenêtre sûre dans l'horizon")})
    return d


def id_scenario(r: dict) -> str:
    return f"E5_{r['rejeu']}_hs{r['hs_max_m']:.1f}"


def ecrire_q5(kg, cfg: Config, r: dict, comparaison: pd.DataFrame | None = None) -> int:
    from src.kg import requetes as rq
    s = ligne_synthese(r)
    kpis = {k: (v.item() if isinstance(v, (np.floating, np.integer, np.bool_)) else v) for k, v in s.items()
            if v is not None and not (isinstance(v, float) and np.isnan(v))}
    kpis.update(etape="E5", question="Q-B, Q-D")          # F : texte (« aucun » ou ports séparés par un espace)
    if comparaison is not None and len(comparaison):
        g = comparaison[comparaison.hs_max_m == r["hs_max_m"]]
        kpis["accords_decisions_reelles"] = f"{int(g.accord.sum())}/{len(g)}"
    return rq.q5_ecrire(kg, cfg, id_scenario(r), kpis, declencheurs(kg, cfg, r))


# --------------------------------------------------------------------------- sorties

def afficher_seuil(r: dict, journal=print) -> None:
    s = ligne_synthese(r)
    if s["attente_statut"] == "attente" and not s["note"]:
        suite = (f" ; attente {_n(s['attente_h'], 0)} h à {nom_port(s['retour_depuis'])}, départ {s['depart_retour_utc']}, "
                 f"arrivée au plus tôt +{_n(s['retard_min_vmax_h'], 2)} h (vitesse maximale) / "
                 f"+{_n(s['retard_min_plafond_h'], 2)} h (plafond de mer forte, H)")
    elif s["attente_statut"] == "attente":
        suite = (f" ; attente {_n(s['attente_h'], 0)} h à {nom_port(s['retour_depuis'])}, départ "
                 f"{s['depart_retour_utc']} ; {s['note']}")
    else:
        suite = f" ; attente : {s['attente_statut']}" if s["attente_statut"] else ""
    journal(f"  Hs_max = {cle_seuil(r['hs_max_m'])} m : F = {s['F']} ; retour à l'heure publiée "
            f"{s['retour_heure_publiee']}" + suite)
    journal(f"    Q-B : {s['qb_decision']} ({_n(s['qb_cout_usd'], 0)} USD ; parcours en profondeur : même coût)")
    p1 = r["phase1"]
    for t in p1[p1.statut.isin(["tenable", "impossible"])].itertuples():
        journal(f"    Phase I {t.troncon} (+{_n(t.detour_nm)} milles, {_n(t.plafond_kn)} noeuds) : {t.statut}, "
                f"{_n(t.phase1_h, 2)} h" + (f" ; Farkas : {t.blocage}" if t.statut == "impossible" else ""))
    m5 = r["m5"]
    if isinstance(m5, mo.ResultatM5):
        journal("    M5 : " + " ; ".join(f"{jeu} → {' = '.join(n)}" for jeu, n in m5.recommandes.items())
                + f" ({s['m5_admissibles']} plan(s) admissible(s))")
    elif isinstance(m5, list):
        journal("    M5 : aucun plan admissible")
    elif isinstance(m5, str):
        journal(f"    M5 : non calculé ({m5[:120]})")


def _note(r) -> str:
    n = getattr(r, "note", "")
    return n if isinstance(n, str) else ""


def resume(synthese: pd.DataFrame, bascules: pd.DataFrame, comparaison: pd.DataFrame) -> str:
    l = ["# Étape E5 : réagir sur la météo réelle (Q-B, Q-D)", "",
         "| Rejeu | Hs_max (m) | F | Retour à l'heure publiée | Attente (h) | Arrivée au plus tôt (h) | Q-B |",
         "|---|---|---|---|---|---|---|"]
    for r in synthese.itertuples():
        l.append(f"| {r.rejeu} | {cle_seuil(r.hs_max_m)} | {r.F} | {r.retour_heure_publiee} | "
                 f"{_n(r.attente_h, 0) if r.attente_statut == 'attente' else (r.attente_statut or '–')} | "
                 f"{('+' + _n(r.retard_min_vmax_h, 2)) if r.attente_statut == 'attente' and not _note(r) else '–'} | "
                 f"{r.qb_decision} |")
    notes = [f"- {r.rejeu}, Hs_max = {cle_seuil(r.hs_max_m)} m : {_note(r)}." for r in synthese.itertuples() if _note(r)]
    if notes:
        l += [""] + notes
    if len(bascules):
        l += ["", "Seuil de bascule par tronçon, à l'heure publiée (m) : l'outil ferme le passage sous cette valeur.", "",
              "| Rejeu | " + " | ".join(f"T{k}" for k in range(1, 7)) + " |", "|---|" + "---|" * 6]
        for nom, g in bascules.groupby("rejeu", sort=False):
            l.append(f"| {nom} | " + " | ".join(_n(x, 2) for x in g.seuil_bascule_m) + " |")
    if len(comparaison):
        l += ["", "## Décisions réelles pendant Harry (sans embellir)", ""]
        l += [f"- {p}" for p in phrase_comparaison(comparaison)]
    return "\n".join(l) + "\n"


def main(argv=None, kg=None, racine: Path = RACINE) -> int:
    ap = argparse.ArgumentParser(description="E5 : rejeux réels, sensibilité à Hs_max, décisions réelles, Q5.")
    ap.add_argument("--rejeu", action="append", help="« harry » ou AAAA-MM-JJ (répétable) ; défaut : graphe.scenarios_meteo")
    ap.add_argument("--sans-graphe", action="store_true", help="sans Neo4j : ni contrôle Q1, ni Q3, ni Q5")
    ap.add_argument("--sans-m5", action="store_true", help="sans la comparaison multi-objectif (plus rapide)")
    ap.add_argument("--sensibilite-lecture", action="store_true",
                    help="seulement l'attente selon la lecture de la météo (modes passage, pire, depart ; marges 1, 3, 6 h)")
    a = ap.parse_args(argv)
    cfg = charger_config()
    rejeux = a.rejeu or [str(x) for x in cfg.v("graphe.scenarios_meteo")]
    seuils = [float(x) for x in cfg.v("reagir.seuils_hs_max")]
    G = ro.charger_grille()
    if a.sensibilite_lecture:                        # sans Neo4j : aucune lecture ni écriture dans le graphe
        print(f"Attente selon la lecture de la météo (Hs_max = {cfg.v('navire_meteo.hs_max_m')} m ; "
              "horizon de 72 h, H) :")
        tables = []
        for nom in rejeux:
            try:
                tables.append(sensibilite_lecture(G, cfg, nom))
            except (rf.MeteoAbsente, rf.HorsPeriode) as e:
                print(f"  {nom} : {e}")
                continue
            afficher_lecture(tables[-1])
        out = Path(racine) / "resultats" / "e5"
        out.mkdir(parents=True, exist_ok=True)
        t = pd.concat(tables, ignore_index=True) if tables else pd.DataFrame()
        t.to_csv(out / "sensibilite_lecture.csv", index=False, float_format="%.4f")
        print("Sortie : resultats/e5/sensibilite_lecture.csv")
        return 0
    fermer = False
    if kg is None and not a.sans_graphe:
        from src.kg.client import KG, ConnexionImpossible
        try:
            kg, fermer = KG(), True
        except ConnexionImpossible as e:
            print(e)
            return 1
    if a.sans_graphe:
        kg = None
    try:
        print("E5 : réagir sur la météo réelle (ERA5-Ocean sur la grille) ; horaire d'été rejoué (H) ; heures en UTC.")
        if kg is not None:
            print(f"Contrôle : Q1 (Neo4j) = Q1 de data/ports.csv : {'oui' if controle_q1(kg, cfg) else 'NON'}")
        distances = distances_grille(G) if cfg.v("reagir.distances_qb") == "grille" else None
        print(f"Distances de Q-B : {'grille maritime par mer calme (Dijkstra)' if distances else 'provisoires (E5a)'}.")
        resultats, bascules, comparaisons = [], [], []
        for nom in rejeux:
            t = time.time()
            print(f"\nRejeu « {nom} » :")
            try:
                bascules.append(bascules_troncons(G, cfg, nom))
                print("  Seuil de bascule par tronçon (m) : " + " ; ".join(
                    f"{b.troncon} {_n(b.seuil_bascule_m, 2)}" for b in bascules[-1].itertuples()))
                comp = comparer_reel(G, cfg, nom, seuils)
                for x in seuils:
                    try:
                        r = rejouer_seuil(G, cfg, nom, x, distances, avec_m5=not a.sans_m5)
                    except (rf.MeteoAbsente, rf.HorsPeriode):
                        raise
                    except Exception as e:                     # signalé, puis seuil suivant (rien n'est inventé)
                        print(f"  Hs_max = {cle_seuil(x)} m : ERREUR {type(e).__name__} : {e} (à me signaler)")
                        continue
                    resultats.append(r)
                    afficher_seuil(r)
                    if kg is not None:
                        n = ecrire_q5(kg, cfg, r, comp)
                        print(f"    Q5 : Scenario {id_scenario(r)} écrit, {n} TRIGGERED_BY.")
            except (rf.MeteoAbsente, rf.HorsPeriode) as e:
                print(f"  {e}")
                continue
            if len(comp):
                comparaisons.append(comp)
                print("  Décisions réelles (reagir.decisions_reelles) :")
                for p in phrase_comparaison(comp):
                    print("   - " + p)
            print(f"  ({time.time() - t:.0f} s)")
        out = Path(racine) / "resultats" / "e5"
        out.mkdir(parents=True, exist_ok=True)
        synthese = pd.DataFrame([ligne_synthese(r) for r in resultats])
        bas = pd.concat(bascules, ignore_index=True) if bascules else pd.DataFrame()
        comp = pd.concat(comparaisons, ignore_index=True) if comparaisons else pd.DataFrame()
        opt = {"index": False, "float_format": "%.4f"}
        synthese.to_csv(out / "sensibilite_hs_max.csv", **opt)
        bas.to_csv(out / "bascules_troncons.csv", **opt)
        comp.to_csv(out / "comparaison_reelle_harry.csv", **opt)
        for r in resultats:
            suffixe = f"{r['rejeu']}_hs{r['hs_max_m']:.1f}"
            r["detail"].to_csv(out / f"ports_fermes_{suffixe}.csv", **opt)
            r["phase1"].to_csv(out / f"phase1_{suffixe}.csv", **opt)
            if r["attente"] is not None:
                r["attente"].essais.to_csv(out / f"attente_{suffixe}.csv", **opt)
        (out / "resume_e5.md").write_text(resume(synthese, bas, comp), encoding="utf-8")
        print(f"\nSorties : {out.relative_to(racine) if out.is_relative_to(racine) else out}")
    finally:
        if fermer:
            kg.close()
    return 0


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    sys.exit(main())
