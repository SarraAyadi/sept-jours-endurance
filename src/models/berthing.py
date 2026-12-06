"""Q-E « Arrêt au stand » : durée minimale de l'escale de Marseille par le flot maximal.

Question : combien de temps faut-il pour faire descendre puis remonter les passagers à
Marseille, et où est le goulot d'étranglement ?

Lien avec le cours
------------------
* Partie 2, point 3 (flots ; notes 4.G de RO_projet_notes.md) : réseau de transport,
  flot maximal, coupe minimale, théorème flot max / coupe min, algorithme de
  Ford-Fulkerson. Ici : NetworkX, avec la variante d'Edmonds-Karp, c'est-à-dire
  Ford-Fulkerson où le chemin améliorant est cherché par un parcours en largeur
  (BFS, Breadth-First Search), comme conseillé dans la démarche de 4.G.
* Partie 1, point 3 (dualité) : le même problème écrit en Programmation Linéaire (PL)
      max  somme des f(s, v) - somme des f(v, s)
      s.c. f(u, v) <= c(u, v)                    pour chaque arc      (capacité)
           flot entrant = flot sortant            pour chaque sommet autre que s et t
           f >= 0
  Le dual de cette PL est le problème de la coupe minimale : la variable duale de la
  contrainte de capacité d'un arc vaut 1 si l'arc est dans la coupe, 0 sinon, et la
  dualité forte donne  somme c(u, v) * y(u, v) = flot maximal.
  Attention au signe (5.0 bis) : c'est un problème de MAXIMISATION et HiGHS renvoie les
  duals dans la convention de minimisation : prix du cours y = -pi.

Entrées : les deux réseaux (débarquement, embarquement) de config.yaml, en passagers par
heure. TOUTES les capacités sont provisoires (H) : aucun débit public trouvé (E1).

Sortie : la durée minimale d'escale (formule de la section 6.7, débit constant (H)) :
    S_min = N_deb / phi_deb + N_emb / phi_emb + s0
où phi_deb et phi_emb sont les deux flots maximaux, N le nombre de passagers concernés
et s0 la durée des opérations fixes. Cette durée est injectée dans Q-C (schedule_audit.py).

Utilisation : python -m src.models.berthing
"""
from __future__ import annotations

from dataclasses import dataclass, field

import networkx as nx
import pulp
from networkx.algorithms.flow import edmonds_karp

from src.config import Config, charger_config

EPS = 1e-6


@dataclass
class ResultatFlot:
    """Flot maximal et coupe minimale d'un réseau."""
    valeur: float                          # flot maximal (passagers par heure)
    flot: dict                             # {(u, v): flot sur l'arc}
    coupe: list                            # arcs de la coupe minimale : [(u, v, capacité)]
    cote_source: set = field(default_factory=set)   # S (vide pour la résolution par PL)
    duals: dict = field(default_factory=dict)       # {(u, v): y} (résolution par PL seulement)

    @property
    def capacite_coupe(self) -> float:
        return sum(c for _, _, c in self.coupe)


def construire_reseau(arcs) -> nx.DiGraph:
    """Graphe orienté à partir d'une liste [origine, extrémité, capacité]."""
    G = nx.DiGraph()
    for u, v, c in arcs:
        if c <= 0:
            raise ValueError(f"Capacité non strictement positive sur l'arc ({u}, {v})")
        if G.has_edge(v, u):
            # Définition du cours (4.G) : un réseau de transport n'a pas d'arcs symétriques.
            raise ValueError(f"Arcs symétriques ({u}, {v}) et ({v}, {u}) : interdit dans un réseau de transport")
        G.add_edge(u, v, capacity=float(c))
    return G


def flot_max_networkx(G: nx.DiGraph, s, t) -> ResultatFlot:
    """Flot maximal et coupe minimale par Ford-Fulkerson (variante d'Edmonds-Karp, NetworkX)."""
    valeur, flot = nx.maximum_flow(G, s, t, flow_func=edmonds_karp)
    capacite, (S, T) = nx.minimum_cut(G, s, t, flow_func=edmonds_karp)
    # Coupe : arcs de S vers T uniquement (les arcs de T vers S ne comptent pas, piège de 4.G).
    coupe = sorted((u, v, G[u][v]["capacity"]) for u, v in G.edges if u in S and v in T)
    assert abs(capacite - valeur) < EPS, "théorème flot max / coupe min violé"
    return ResultatFlot(valeur=valeur, flot={(u, v): flot[u][v] for u, v in G.edges},
                        coupe=coupe, cote_source=set(S))


def flot_max_pl(G: nx.DiGraph, s, t) -> ResultatFlot:
    """Le même problème en PL (PuLP, HiGHS). Le dual des contraintes de capacité est la coupe."""
    pl = pulp.LpProblem("flot_maximal", pulp.LpMaximize)
    arcs = list(G.edges)
    f = {a: pulp.LpVariable(f"f_{i}", lowBound=0) for i, a in enumerate(arcs)}
    # Objectif : valeur du flot = ce qui sort de la source moins ce qui y rentre.
    pl += (pulp.lpSum(f[a] for a in arcs if a[0] == s) - pulp.lpSum(f[a] for a in arcs if a[1] == s))
    # Capacité : écrite comme contrainte (et non comme borne de variable) pour lire son dual.
    for i, a in enumerate(arcs):
        pl += (f[a] <= G[a[0]][a[1]]["capacity"], f"cap_{i}")
    # Conservation en chaque sommet intermédiaire.
    for j, n in enumerate(G.nodes):
        if n not in (s, t):
            pl += (pulp.lpSum(f[a] for a in arcs if a[1] == n)
                   == pulp.lpSum(f[a] for a in arcs if a[0] == n), f"cons_{j}")
    pl.solve(pulp.HiGHS(msg=False))
    if pulp.LpStatus[pl.status] != "Optimal":
        raise RuntimeError(f"PL du flot : statut {pulp.LpStatus[pl.status]}")
    # Problème max résolu par HiGHS : prix marginal du cours y = -pi (5.0 bis).
    y = {a: -pl.constraints[f"cap_{i}"].pi for i, a in enumerate(arcs)}
    coupe = sorted((u, v, G[u][v]["capacity"]) for (u, v) in arcs if y[(u, v)] > 0.5)
    return ResultatFlot(valeur=pulp.value(pl.objective), flot={a: f[a].value() for a in arcs},
                        coupe=coupe, duals=y)


def resoudre_reseau(cfg: Config, sens: str) -> tuple[ResultatFlot, ResultatFlot]:
    """Résout un réseau de config.yaml (« debarquement » ou « embarquement ») des deux façons
    et vérifie qu'elles donnent la même valeur (contrôle demandé par l'étape E4a)."""
    bloc = f"marseille.{sens}"
    G = construire_reseau(cfg.v(f"{bloc}.arcs"))
    s, t = cfg.v(f"{bloc}.source_noeud"), cfg.v(f"{bloc}.puits_noeud")
    r_nx, r_pl = flot_max_networkx(G, s, t), flot_max_pl(G, s, t)
    if abs(r_nx.valeur - r_pl.valeur) > EPS:
        raise AssertionError(f"{sens} : NetworkX {r_nx.valeur} et la PL {r_pl.valeur} diffèrent")
    # Dualité forte : somme des capacités pondérées par les duals = flot maximal.
    dual = sum(G[u][v]["capacity"] * y for (u, v), y in r_pl.duals.items())
    if abs(dual - r_pl.valeur) > 1e-4:
        raise AssertionError(f"{sens} : valeur du dual {dual} différente du flot {r_pl.valeur}")
    return r_nx, r_pl


def duree_min_escale(cfg: Config | None = None) -> dict:
    """Durée minimale de l'escale de Marseille : S_min = N/phi_deb + N/phi_emb + s0 (6.7)."""
    cfg = cfg or charger_config()
    deb_nx, deb_pl = resoudre_reseau(cfg, "debarquement")
    emb_nx, emb_pl = resoudre_reseau(cfg, "embarquement")
    n = cfg.v("navire.pax_max") * cfg.v("escales.part_passagers_a_terre")
    s0 = cfg.v("escales.s0_operations_fixes_h")
    t_deb, t_emb = n / deb_nx.valeur, n / emb_nx.valeur
    return {"passagers": n, "phi_deb": deb_nx.valeur, "phi_emb": emb_nx.valeur,
            "t_deb_h": t_deb, "t_emb_h": t_emb, "s0_h": s0, "s_min_h": t_deb + t_emb + s0,
            "coupe_deb": deb_nx.coupe, "coupe_emb": emb_nx.coupe,
            "coupe_deb_pl": deb_pl.coupe, "coupe_emb_pl": emb_pl.coupe,
            "flot_deb": deb_nx.flot, "flot_emb": emb_nx.flot}


def phrase_goulot(r: dict) -> str:
    """Le résultat en langage de commandant."""
    def arcs(coupe):
        return ", ".join(f"{u} -> {v} ({c:.0f})" for u, v, c in coupe)
    return (f"Débarquement : {r['phi_deb']:.0f} passagers par heure au mieux ; goulot : {arcs(r['coupe_deb'])}.\n"
            f"Embarquement : {r['phi_emb']:.0f} passagers par heure au mieux ; goulot : {arcs(r['coupe_emb'])}.\n"
            f"Pour {r['passagers']:.0f} passagers : {r['t_deb_h']:.2f} h pour descendre, {r['t_emb_h']:.2f} h pour "
            f"remonter, {r['s0_h']:.2f} h d'opérations fixes : escale d'au moins {r['s_min_h']:.2f} h (H).\n"
            "Élargir un arc qui n'est pas dans le goulot ne fait pas gagner une minute.")


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    res = duree_min_escale()
    print("Q-E : escale de Marseille (capacités provisoires (H), config.yaml)")
    print(phrase_goulot(res))
    print("Contrôle : NetworkX et la PL donnent la même valeur ; coupe de la PL (duals = 1) :")
    print("  débarquement :", res["coupe_deb_pl"])
    print("  embarquement :", res["coupe_emb_pl"])
