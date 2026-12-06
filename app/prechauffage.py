"""Préchauffage du tableau de bord : tout ce qui est lent est fait une fois, au démarrage.

Contrainte de la démonstration (E6) : de bout en bout en moins de 2 minutes, sans réseau
extérieur. Le préchauffage lit les sorties de E3 à E5, ouvre Neo4j, lit la météo de la grille
et prépare les calculs des pages ; ensuite chaque page répond sans attendre.
"""
from __future__ import annotations

import time

from app import calculs, commun

FICHIERS = ["e3/climat_semaines.csv", "e3/climat_total.csv", "e3/hs_saison_troncons.csv",
            "e4/cote_a_cote.csv", "e4/sensibilite_fenetre.csv", "e4/duals_B.csv",
            "e5/sensibilite_hs_max.csv", "e5/bascules_troncons.csv", "e5/comparaison_reelle_harry.csv",
            "e5/sensibilite_lecture.csv"]


def prechauffer() -> float:
    """Remplit les caches. Renvoie la durée en secondes. Une erreur n'arrête pas l'application :
    la page concernée affichera elle-même ce qui manque."""
    t = time.perf_counter()
    cfg = commun.config()
    commun.graphe()
    for f in FICHIERS:
        try:
            commun.csv(f)
        except commun.FichierAbsent:
            pass
    try:
        calculs.audit(float(cfg.v("escales.delta_fenetre_h")), float(cfg.v("escales.part_passagers_a_terre")))
    except Exception:
        pass
    commun.scenarios_q5()
    # Pages 4 et 5 : 3 semaines x 3 seuils ; environ 1 s (Q-D, Q-B) et 2 s (M5) chacun la première fois,
    # puis lus sur le disque (cache de Streamlit) aux démarrages suivants.
    sig = commun.signature()
    for nom in calculs.REJEUX:
        for x in cfg.v("reagir.seuils_hs_max"):
            for f in (calculs.reagir, calculs.m5, calculs.coupures):
                try:
                    f(nom, float(x), sig)
                except Exception:
                    pass
    for nom in calculs.REJEUX:
        commun.trace_scenario(f"E5_{nom}_hs{float(cfg.v('navire_meteo.hs_max_m')):.1f}")
    return time.perf_counter() - t
