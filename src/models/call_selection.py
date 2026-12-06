"""Q-B « Drapeau rouge » : choix des escales quand un port ferme, par une Programmation
Linéaire en Nombres Entiers (PLNE) avec Big M.

Question : un port ferme (tempête, Mistral) : quelles escales garder, sauter ou remplacer,
et dans quel ordre ? Formulation M2 de la section 6.7 de RO_projet_notes.md.

Lien avec le cours
------------------
* Partie 1, point 4, PLNE : variables binaires (escale retenue, arc emprunté), résolution
  par séparation et évaluation (Branch and Bound ; HiGHS fait du Branch and Cut).
* Partie 1, Big M (cours de C. Gonzales, notes 3.4) : la contrainte d'enchaînement
  T_j >= T_i + S_i + tau_ij n'existe que si l'arc (i, j) est emprunté. On l'écrit
  T_j >= T_i + S_i + tau_ij - M (1 - x_ij) : si x_ij = 0, M la désactive. On prend le plus
  petit M valide ; `relaxation=True` montre qu'un M trop grand affaiblit la relaxation linéaire.
* Partie 2, point 2, parcours en profondeur (DFS, Depth-First Search ; notes 4.B) :
  `enumerer_dfs` construit tous les itinéraires par descente et retour arrière, et sert de
  contrôle : il doit trouver le même coût que la PLNE.

Modèle (heures en UTC, comptées depuis le départ de La Goulette)
----------------------------------------------------------------
Ensembles : DEP = La Goulette au départ, RET = La Goulette au retour ;
  P = escales prévues ; F = ports fermés ; S = substituts compatibles (requête Q1), chacun
  rattaché à l'escale prévue r(s) qu'il remplace (un port rattaché à deux escales est
  dédoublé : noeud « ITGOA@FRMRS » = Gênes à la place de Marseille).
Variables : y_i (escale i retenue), u_p (escale prévue p supprimée sans remplacement),
  x_ij (le navire va de i à j), T_i (heure d'arrivée en i).
Objectif : min  somme c_ij x_ij  +  somme p_p u_p  +  somme q_s y_s        (USD)
Contraintes :
  ferme_i        y_i = 0 si le port de i est fermé
  depart, retour un arc sort de DEP, un arc entre en RET
  sort_i, entre_i   somme_j x_ij = y_i  et  somme_j x_ji = y_i
  creneau_p      y_p + somme_{s : r(s) = p} y_s <= 1     (une escale par créneau)
  supprimee_p    u_p >= 1 - y_p - somme_{s : r(s) = p} y_s
  une_fois_port  un port dédoublé est retenu au plus une fois
  ench_i_j       T_j >= T_i + S_i + tau_ij - M (1 - x_ij)             (Big M ; élimine les sous-tours)
  appar_i_j      T_j >= dep_tot_i + tau_ij - M (1 - x_ij)             (Big M ; départ au plus tôt)
  fen_tot_i      T_i >= e_i y_i          fen_tard_i   T_i <= l_i + M (1 - y_i)
  retour_max     T_RET <= T_ret
Fenêtres (H) : une escale gardée reste dans sa fenêtre commerciale (heure publiée +/- 1 h,
comme dans Q-C) ; un substitut prend le créneau de l'escale qu'il remplace, avec une fenêtre
plus large (config.yaml, selection.delta_substitut_h). Deux précisions par rapport à 6.7 :
la contrainte `creneau_p` inclut y_p (on ne fait pas l'escale et son substitut), et `appar_i_j`
interdit de quitter une escale avant l'heure de départ annoncée moins la tolérance. Grâce à
elles, toute solution de la PLNE est un horaire admissible pour l'audit (Q-C).

Coûts : c_ij = carburant à la vitesse de planification x prix de la tonne (fioul et quota
EU ETS, comme dans Q-C). C'est une estimation pour comparer des itinéraires : le carburant
réel est recalculé par l'audit de l'horaire (`vers_audit`, schedule_audit.py).

Données provisoires (H) de l'étape E5a : ports de 6.6.3 ; distances searoute pour les six
tronçons de la boucle, orthodromie x 1,15 ailleurs ; durée minimale d'escale de berthing.py ;
compatibilité Q1 par `compatibilite_q1` si data/ports.csv existe, sinon repli (H) de config.yaml.

Utilisation : python -m src.models.call_selection
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import pulp

from src.config import RACINE, Config, charger_config
from src.data.fetch_ports import compatibilite_q1
from src.data.reference import PORTS_6_6_3
from src.models.fuel import ModeleCarburant
from src.models.routing import haversine_nm
from src.models.schedule_audit import auditer_horaire, couts_unitaires, entrees_provisoires

DEP, RET = "DEP", "RET"
PORT_ATTACHE = "TNLGN"
NOMS_PORTS = {p[0]: p[1] for p in PORTS_6_6_3}
COORD_6_6_3 = {p[0]: (p[3], p[4]) for p in PORTS_6_6_3}


# --------------------------------------------------------------------------- données

def statuts_q1(cfg: Config, racine: Path = RACINE) -> pd.DataFrame:
    """Compatibilité des substituts avec le navire (requête Q1), avec la source de chaque statut.

    data/ports.csv présent : `compatibilite_q1` (World Port Index) décide ; un port classé
    « inconnu » (donnée absente du WPI) prend la valeur du repli (H). Fichier absent : repli (H)
    pour tous. Un port « incompatible » selon Q1 n'est jamais repêché par le repli.
    """
    repli = cfg.v("selection.q1_repli")
    substituts = sorted({s for liste in cfg.v("selection.rattachement").values() for s in liste})
    q1 = {}
    fichier = racine / "data" / "ports.csv"
    if fichier.exists():
        q1 = compatibilite_q1(pd.read_csv(fichier)).set_index("id").statut_q1.to_dict()
    lignes = []
    for s in substituts:
        if q1.get(s) in ("compatible", "incompatible"):
            lignes.append({"id": s, "statut_q1": q1[s], "source": "Q1 sur data/ports.csv (World Port Index)"})
        else:
            lignes.append({"id": s, "statut_q1": repli.get(s, "inconnu"), "source": "repli (H) de config.yaml"})
    return pd.DataFrame(lignes)


def distance_provisoire(a: str, b: str, cfg: Config, legs: dict, coords: dict) -> float:
    """Distance maritime (milles nautiques) : searoute si le tronçon existe, sinon orthodromie x 1,15 (H)."""
    if a == b:
        return 0.0
    if (a, b) in legs or (b, a) in legs:
        return legs.get((a, b), legs.get((b, a)))
    return haversine_nm(coords[a], coords[b]) * cfg.v("planification.facteur_detour")


@dataclass
class Instance:
    """Données d'un scénario « port fermé », prêtes pour la PLNE et pour le parcours en profondeur."""
    noeuds: list                 # escales candidates : escales prévues puis copies de substituts
    port: dict                   # noeud -> port réel (UN/LOCODE) ; DEP et RET -> La Goulette
    creneau: dict                # noeud -> escale prévue dont il occupe le créneau
    prevues: list                # P, dans l'ordre publié
    fermes: set                  # F (ports réels)
    e: dict                      # fenêtre d'arrivée : au plus tôt (h)
    l: dict                      # fenêtre d'arrivée : au plus tard (h)
    dep_tot: dict                # départ au plus tôt (h)
    a_pub: dict                  # créneau publié : arrivée (h)
    d_pub: dict                  # créneau publié : départ (h)
    delta: dict                  # demi-largeur de la fenêtre (h)
    s_min: dict                  # durée minimale d'escale (h)
    dist: dict                   # (i, j) -> milles nautiques
    tau: dict                    # (i, j) -> durée du trajet à la vitesse de planification (h)
    cout: dict                   # (i, j) -> USD
    pen_supprimee: dict          # p -> USD
    pen_substitution: dict       # s -> USD
    t_ret: float                 # retour au plus tard à La Goulette (h)
    t0: pd.Timestamp             # départ de La Goulette (UTC)
    q1: pd.DataFrame             # statut Q1 des substituts
    escale_publiee_h: dict = field(default_factory=dict)

    @property
    def M(self) -> float:
        """Plus petit Big M valide (6.7) : T_ret + max S_i + max tau_ij."""
        return self.t_ret + max(self.s_min.values()) + max(self.tau.values())

    def substituts(self, p: str) -> list:
        return [n for n in self.noeuds if self.creneau[n] == p and n != p]

    def nom(self, n: str) -> str:
        return NOMS_PORTS.get(self.port[n], n)


def construire_instance(cfg: Config, fermes, depart: str = "2026-06-04", s_min_h: float | None = None,
                        distances: dict | None = None, racine: Path = RACINE) -> Instance:
    """Instance de M2 à partir de l'horaire publié (UTC), de config.yaml et de la liste des ports fermés.

    distances : dictionnaire {(port a, port b): milles} pour remplacer les distances provisoires
    (par exemple celles de la grille maritime, routing.distances_ports).
    """
    fermes = set(fermes)
    q4, hor = entrees_provisoires(cfg, depart, racine=racine)       # horaire publié, comme dans Q-C
    t0 = hor.depart_utc[0]
    heures = lambda ts: (ts - t0).total_seconds() / 3600
    prevues = list(hor.port_id[1:-1])
    if s_min_h is None:
        from src.models.berthing import duree_min_escale
        s_min_h = duree_min_escale(cfg)["s_min_h"]                  # Q-E : flot de Marseille (H ailleurs)
    q1 = statuts_q1(cfg, racine)
    compatibles = set(q1[q1.statut_q1 == "compatible"].id)
    delta_p, delta_s = cfg.v("escales.delta_fenetre_h"), cfg.v("selection.delta_substitut_h")
    pax = cfg.v("navire.pax_max")

    noeuds, port, creneau, delta = [], {DEP: PORT_ATTACHE, RET: PORT_ATTACHE}, {}, {}
    a_pub, d_pub, escale = {}, {}, {}
    for k, p in enumerate(prevues, start=1):
        noeuds.append(p)
        port[p], creneau[p], delta[p] = p, p, delta_p
        a_pub[p], d_pub[p], escale[p] = heures(hor.arrivee_utc[k]), heures(hor.depart_utc[k]), float(q4.stay[k - 1])
    for p in prevues:
        for s in cfg.v("selection.rattachement").get(p, []):
            if s not in compatibles:
                continue                                            # écarté par Q1
            n = f"{s}@{p}"
            noeuds.append(n)
            port[n], creneau[n], delta[n] = s, p, delta_s
            a_pub[n], d_pub[n], escale[n] = a_pub[p], d_pub[p], escale[p]
    a_ret = heures(hor.arrivee_utc[len(hor) - 1])

    legs_df = pd.read_csv(racine / "data" / "legs_searoute.csv")
    legs = {(r.from_id, r.to_id): float(r.distance_searoute_nm) for r in legs_df.itertuples()}
    coords = dict(COORD_6_6_3)
    v = cfg.v("planification.v_kn")
    mc = ModeleCarburant.depuis_config(cfg)
    hs = cfg.v("carburant.hs_defaut_m")
    tous = [DEP] + noeuds + [RET]
    arcs = [(i, j) for i in tous for j in tous
            if i != j and i != RET and j != DEP and (port[i] != port[j] or (i, j) == (DEP, RET))]
    paires = pd.DataFrame([{"from_id": port[i], "to_id": port[j]} for i, j in arcs])
    prix_tonne, _ = couts_unitaires(paires, cfg)                    # USD par tonne, part EU ETS comprise
    dist, tau, cout = {}, {}, {}
    for (i, j), c in zip(arcs, prix_tonne):
        a, b = port[i], port[j]
        d = distances[a, b] if distances else distance_provisoire(a, b, cfg, legs, coords)
        dist[i, j], tau[i, j] = d, d / v
        cout[i, j] = c * mc.troncon(d, d / v, hs) if d > 0 else 0.0   # DEP -> RET : aucune escale, navire à quai
    return Instance(
        noeuds=noeuds, port=port, creneau=creneau, prevues=prevues, fermes=fermes,
        e={n: a_pub[n] - delta[n] for n in noeuds}, l={n: a_pub[n] + delta[n] for n in noeuds},
        dep_tot={n: d_pub[n] - delta[n] for n in noeuds}, a_pub={**a_pub, RET: a_ret}, d_pub=d_pub,
        delta={**delta, RET: delta_p}, s_min={n: s_min_h for n in noeuds}, dist=dist, tau=tau, cout=cout,
        pen_supprimee={p: cfg.v("selection.penalite_supprimee_usd_par_pax") * pax for p in prevues},
        pen_substitution={n: cfg.v("selection.penalite_substitution_usd_par_pax") * pax
                          for n in noeuds if n not in prevues},
        t_ret=a_ret + delta_p, t0=t0, q1=q1, escale_publiee_h=escale)


# --------------------------------------------------------------------------- résultat

@dataclass
class ResultatSelection:
    statut: str                      # "Optimal", "Infeasible"...
    methode: str                     # "PLNE (HiGHS)", "DFS", "relaxation linéaire"
    objectif: float = float("nan")   # USD
    sequence: list = field(default_factory=list)      # noeuds visités, de DEP à RET
    arrivees: dict = field(default_factory=dict)      # noeud -> arrivée au plus tôt (h depuis le départ)
    gardees: list = field(default_factory=list)
    remplacees: dict = field(default_factory=dict)    # escale prévue -> noeud substitut
    sautees: list = field(default_factory=list)
    cout_carburant: float = float("nan")
    penalites: float = float("nan")
    taille: dict = field(default_factory=dict)        # variables, contraintes, M, noeuds explorés
    temps_s: float = float("nan")


def arrivees_au_plus_tot(inst: Instance, sequence: list) -> dict | None:
    """Heures d'arrivée au plus tôt le long d'une séquence (attente permise) ; None si une fenêtre est manquée.

    Les coûts ne dépendent pas des heures : une séquence est admissible si et seulement si cet
    horaire au plus tôt l'est. Les heures définitives sont fixées par l'audit (Q-C).
    """
    pret, arrivees = 0.0, {}
    for i, j in zip(sequence, sequence[1:]):
        t = pret + inst.tau[i, j]
        if j == RET:
            arrivees[RET] = t
            return arrivees if t <= inst.t_ret + 1e-6 else None
        t = max(inst.e[j], t)
        if t > inst.l[j] + 1e-6:
            return None
        arrivees[j] = t
        pret = max(t + inst.s_min[j], inst.dep_tot[j])
    return arrivees


def _decrire(inst: Instance, sequence: list, statut: str, methode: str,
             taille: dict, temps_s: float) -> ResultatSelection:
    visites = sequence[1:-1]
    arrivees = arrivees_au_plus_tot(inst, sequence)
    if arrivees is None:
        raise AssertionError(f"Séquence inadmissible renvoyée par {methode} : {sequence}")
    remplacees = {inst.creneau[n]: n for n in visites if n not in inst.prevues}
    gardees = [n for n in visites if n in inst.prevues]
    sautees = [p for p in inst.prevues if p not in gardees and p not in remplacees]
    carburant = sum(inst.cout[a, b] for a, b in zip(sequence, sequence[1:]))
    pen = sum(inst.pen_supprimee[p] for p in sautees) + sum(inst.pen_substitution[n] for n in remplacees.values())
    return ResultatSelection(statut, methode, carburant + pen, sequence, arrivees, gardees, remplacees,
                             sautees, carburant, pen, taille, temps_s)


# --------------------------------------------------------------------------- PLNE (Big M)

def resoudre_plne(inst: Instance, relaxation: bool = False, M: float | None = None,
                  solveur=None) -> ResultatSelection:
    """Résout M2 par HiGHS (Branch and Cut). relaxation=True : relaxation linéaire (binaires dans [0, 1])."""
    debut = time.perf_counter()
    M = inst.M if M is None else M
    cat = "Continuous" if relaxation else "Binary"
    N, arcs = inst.noeuds, list(inst.cout)
    pl = pulp.LpProblem("choix_des_escales", pulp.LpMinimize)
    nom = lambda n: n.replace("@", "_a_")
    y = {i: pulp.LpVariable(f"y_{nom(i)}", 0, 1, cat) for i in N}
    u = {p: pulp.LpVariable(f"u_{p}", 0, 1, cat) for p in inst.prevues}
    x = {(i, j): pulp.LpVariable(f"x_{nom(i)}__{nom(j)}", 0, 1, cat) for i, j in arcs}
    T = {i: pulp.LpVariable(f"T_{nom(i)}", 0, inst.t_ret) for i in N + [RET]}
    T[DEP] = 0.0                                                    # départ : T_0 = 0, S_0 = 0

    pl += (pulp.lpSum(inst.cout[a] * x[a] for a in arcs)
           + pulp.lpSum(inst.pen_supprimee[p] * u[p] for p in inst.prevues)
           + pulp.lpSum(q * y[s] for s, q in inst.pen_substitution.items())), "cout_total_usd"

    for i in N:
        if inst.port[i] in inst.fermes:
            pl += y[i] == 0, f"ferme_{nom(i)}"
        pl += pulp.lpSum(x[i, j] for (a, j) in arcs if a == i) == y[i], f"sort_{nom(i)}"
        pl += pulp.lpSum(x[j, i] for (j, b) in arcs if b == i) == y[i], f"entre_{nom(i)}"
    pl += pulp.lpSum(x[DEP, j] for (a, j) in arcs if a == DEP) == 1, "depart"
    pl += pulp.lpSum(x[i, RET] for (i, b) in arcs if b == RET) == 1, "retour"
    for p in inst.prevues:
        subs = pulp.lpSum(y[s] for s in inst.substituts(p))
        pl += y[p] + subs <= 1, f"creneau_{p}"
        pl += u[p] >= 1 - y[p] - subs, f"supprimee_{p}"
    for port_reel in sorted({inst.port[n] for n in N}):
        copies = [n for n in N if inst.port[n] == port_reel]
        if len(copies) > 1:
            pl += pulp.lpSum(y[n] for n in copies) <= 1, f"une_fois_{port_reel}"
    for i, j in arcs:
        s_i = inst.s_min[i] if i != DEP else 0.0
        pl += T[j] >= T[i] + s_i + inst.tau[i, j] - M * (1 - x[i, j]), f"ench_{nom(i)}__{nom(j)}"
        if i != DEP:
            pl += T[j] >= inst.dep_tot[i] + inst.tau[i, j] - M * (1 - x[i, j]), f"appar_{nom(i)}__{nom(j)}"
    for i in N:
        pl += T[i] >= inst.e[i] * y[i], f"fen_tot_{nom(i)}"
        pl += T[i] <= inst.l[i] + M * (1 - y[i]), f"fen_tard_{nom(i)}"
    pl += T[RET] <= inst.t_ret, "retour_max"

    pl.solve(solveur or pulp.HiGHS(msg=False))
    statut = pulp.LpStatus[pl.status]
    taille = {"variables": pl.numVariables(), "binaires": 0 if relaxation else len(y) + len(u) + len(x),
              "contraintes": pl.numConstraints(), "M": M}
    temps = time.perf_counter() - debut
    if statut != "Optimal":
        return ResultatSelection(statut, "PLNE (HiGHS)", taille=taille, temps_s=temps)
    if relaxation:
        return ResultatSelection(statut, "relaxation linéaire", objectif=pulp.value(pl.objective),
                                 taille=taille, temps_s=temps)
    suivant = {i: j for (i, j) in arcs if x[i, j].value() > 0.5}
    sequence = [DEP]
    while sequence[-1] != RET:
        sequence.append(suivant[sequence[-1]])
    return _decrire(inst, sequence, statut, "PLNE (HiGHS)", taille, temps)


# --------------------------------------------------------------------------- contrôle par DFS

def enumerer_dfs(inst: Instance, elagage: bool = True) -> ResultatSelection:
    """Contrôle de la PLNE par énumération en parcours en profondeur (cours, partie 2, point 2).

    Un état = (escale courante, créneaux déjà servis). On descend en ajoutant une escale
    admissible (port ouvert, créneau libre, fenêtre respectée en arrivant au plus tôt), on
    ferme l'itinéraire par le retour à La Goulette, puis on revient en arrière.
    elagage=True coupe une branche dont le coût dépasse déjà le meilleur itinéraire connu
    (tous les coûts sont >= 0) ; elagage=False énumère tout.
    """
    debut = time.perf_counter()
    meilleur = {"cout": float("inf"), "sequence": None}
    compteur = {"etats": 0, "itineraires": 0}
    ouverts = [n for n in inst.noeuds if inst.port[n] not in inst.fermes]

    def descendre(courant, pret, creneaux, ports, cout, sequence):
        compteur["etats"] += 1
        # 1. fermer l'itinéraire : retour à La Goulette
        t_retour = pret + inst.tau[courant, RET]
        if t_retour <= inst.t_ret + 1e-9:
            compteur["itineraires"] += 1
            total = (cout + inst.cout[courant, RET]
                     + sum(inst.pen_supprimee[p] for p in inst.prevues if p not in creneaux))
            if total < meilleur["cout"] - 1e-9:
                meilleur.update(cout=total, sequence=sequence + [RET])
        # 2. prolonger par une escale de plus (descente), puis retour arrière
        for j in ouverts:
            if inst.creneau[j] in creneaux or inst.port[j] in ports or (courant, j) not in inst.tau:
                continue
            t_arr = max(inst.e[j], pret + inst.tau[courant, j])        # arrivée au plus tôt (attente permise)
            if t_arr > inst.l[j] + 1e-9:
                continue                                                # fenêtre manquée
            c = cout + inst.cout[courant, j] + inst.pen_substitution.get(j, 0.0)
            if elagage and c >= meilleur["cout"]:
                continue
            descendre(j, max(t_arr + inst.s_min[j], inst.dep_tot[j]), creneaux | {inst.creneau[j]},
                      ports | {inst.port[j]}, c, sequence + [j])

    descendre(DEP, 0.0, frozenset(), frozenset(), 0.0, [DEP])
    temps = time.perf_counter() - debut
    taille = {"etats_explores": compteur["etats"], "itineraires_complets": compteur["itineraires"]}
    if meilleur["sequence"] is None:
        return ResultatSelection("Infeasible", "DFS", taille=taille, temps_s=temps)
    return _decrire(inst, meilleur["sequence"], "Optimal", "DFS", taille, temps)


# --------------------------------------------------------------------------- vers l'audit (Q-C)

def vers_audit(inst: Instance, res: ResultatSelection, cfg: Config):
    """Passe la séquence retenue à l'audit de l'horaire (Q-C, schedule_audit.py).

    Renvoie (résultat de l'audit, tableau au format Q4, horaire de référence). Le créneau d'un
    substitut est celui de l'escale qu'il remplace ; une escale sautée disparaît du tableau.
    """
    visites = res.sequence[1:-1]
    ts = lambda h: inst.t0 + pd.Timedelta(hours=h)
    hs = cfg.v("carburant.hs_defaut_m")
    horaire = [{"seq": 0, "port_id": PORT_ATTACHE, "arrivee_utc": pd.NaT, "depart_utc": inst.t0}]
    q4 = []
    for k, n in enumerate(visites + [RET], start=1):
        precedent = res.sequence[k - 1]
        q4.append({"seq": k, "from_id": inst.port[precedent], "to_id": inst.port[n],
                   "d": inst.dist[precedent, n], "e": inst.a_pub[n] - inst.delta[n],
                   "lmax": inst.a_pub[n] + inst.delta[n],
                   "stay": inst.escale_publiee_h.get(n, 0.0), "hs": hs})
        horaire.append({"seq": k, "port_id": inst.port[n], "arrivee_utc": ts(inst.a_pub[n]),
                        "depart_utc": ts(inst.d_pub[n]) if n != RET else pd.NaT})
    q4, horaire = pd.DataFrame(q4), pd.DataFrame(horaire)
    s_min = {inst.port[n]: inst.s_min[n] for n in visites}
    return auditer_horaire(q4, horaire, cfg, s_min), q4, horaire


# --------------------------------------------------------------------------- lecture

def resume_decision(inst: Instance, res: ResultatSelection) -> str:
    """La décision en une ligne : ce qui change par rapport à la boucle publiée."""
    if res.statut != "Optimal":
        return "horaire impossible"
    morceaux = [f"{inst.nom(p)} -> {inst.nom(s)}" for p, s in res.remplacees.items()]
    morceaux += [f"{inst.nom(p)} supprimée" for p in res.sautees]
    return " ; ".join(morceaux) or "boucle publiée"


def phrases_commandant(inst: Instance, res: ResultatSelection, audit=None) -> list:
    """La décision en langage de commandant (heures en UTC).

    Avec `audit` (résultat de Q-C sur la séquence), les heures sont celles de l'horaire audité ;
    sinon ce sont les arrivées au plus tôt."""
    if res.statut != "Optimal":
        return ["Aucun itinéraire ne respecte les fenêtres et l'heure de retour : horaire impossible "
                "(à prouver par la Phase I en E5)."]
    jours = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
    if audit is not None and audit.statut == "Optimal":
        auditee = dict(zip(res.sequence[1:-1], pd.to_datetime(audit.horaire.arrivee_auditee[1:-1], utc=True)))
        quand = lambda n: auditee[n]
    else:
        quand = lambda n: inst.t0 + pd.Timedelta(hours=res.arrivees[n])
    heure = lambda n: f"{jours[quand(n).weekday()]} {quand(n):%d/%m à %H:%M} UTC"
    phrases = []
    for p in inst.prevues:
        if p in res.remplacees:
            s = res.remplacees[p]
            phrases.append(f"{inst.nom(p)} : remplacée par {inst.nom(s)}, arrivée {heure(s)}.")
        elif p in res.sautees:
            raison = "port fermé, aucun substitut tenable" if p in inst.fermes else "escale sacrifiée"
            phrases.append(f"{inst.nom(p)} : escale supprimée ({raison}) ; journée en mer.")
        else:
            phrases.append(f"{inst.nom(p)} : gardée, arrivée {heure(p)}.")
    phrases.append("Ordre : " + " -> ".join(inst.nom(n) for n in res.sequence) + ".")
    return phrases


def resoudre_scenario(cfg: Config, fermes, **options):
    """Chaîne de l'étape E5a : instance, PLNE, contrôle DFS (même coût exigé), audit de l'horaire."""
    inst = construire_instance(cfg, fermes, **options)
    plne, dfs = resoudre_plne(inst), enumerer_dfs(inst)
    if plne.statut != dfs.statut or (plne.statut == "Optimal" and abs(plne.objectif - dfs.objectif) > 1e-4 * max(1.0, abs(dfs.objectif))):
        raise AssertionError(f"PLNE ({plne.statut}, {plne.objectif}) et DFS ({dfs.statut}, {dfs.objectif}) en désaccord")
    audit = vers_audit(inst, plne, cfg)[0] if plne.statut == "Optimal" and len(plne.sequence) > 2 else None
    return inst, plne, dfs, audit


def seuil_penalite(cfg: Config, fermes, pas: float = 1.0, maxi: float = 200.0) -> float | None:
    """Plus petite pénalité de suppression (USD par passager) à partir de laquelle la PLNE
    remplace au moins une escale fermée au lieu de la supprimer. None si elle ne remplace jamais."""
    p = 0.0
    while p <= maxi:
        inst = construire_instance(cfg.avec({"selection.penalite_supprimee_usd_par_pax": p}), fermes)
        res = enumerer_dfs(inst)
        if res.statut == "Optimal" and res.remplacees:
            return p
        p += pas
    return None


def main():
    cfg = charger_config()
    v = cfg.v("planification.v_kn")
    print("Q-B : choix des escales quand un port ferme (PLNE, Big M) ; paramètres provisoires (H), heures en UTC")
    q1 = statuts_q1(cfg)
    print(f"Substituts (requête Q1) : {', '.join(f'{r.id} {r.statut_q1}' for r in q1.itertuples())}")
    print(f"  source : {', '.join(sorted(set(q1.source)))}")
    print(f"Vitesse de planification {v:.0f} noeuds ; pénalités : escale supprimée "
          f"{cfg.v('selection.penalite_supprimee_usd_par_pax'):.0f} USD, remplacée "
          f"{cfg.v('selection.penalite_substitution_usd_par_pax'):.0f} USD par passager.\n")
    scenarios = {"aucun_port_ferme": [], **cfg.v("selection.scenarios")}
    for nom, fermes in scenarios.items():
        inst, plne, dfs, audit = resoudre_scenario(cfg, fermes)
        print(f"Scénario « {nom} » : ports fermés = {fermes or 'aucun'}")
        print(f"  PLNE : {plne.taille['binaires']} variables binaires, {plne.taille['contraintes']} contraintes, "
              f"M = {plne.taille['M']:.1f} h ; {plne.statut} en {plne.temps_s:.2f} s")
        print(f"  DFS  : {dfs.taille['etats_explores']} états, {dfs.taille['itineraires_complets']} itinéraires complets ; "
              f"même coût : {'oui' if abs(plne.objectif - dfs.objectif) < 1e-4 * dfs.objectif else 'NON'}")
        print(f"  Coût : {plne.objectif:,.0f} USD = carburant estimé {plne.cout_carburant:,.0f} + pénalités {plne.penalites:,.0f}")
        for ph in phrases_commandant(inst, plne, audit):
            print("   -", ph)
        if audit is not None:
            t = audit.totaux
            print(f"  Audit de l'horaire (Q-C) sur cette séquence : {audit.statut} ; {t['carburant_mer_audite_t']:.1f} t en mer, "
                  f"{t['cout_audite_usd']:,.0f} USD")
        if fermes:
            seuil = seuil_penalite(cfg, fermes)
            print(f"  Seuil : remplacement dès {seuil:.0f} USD par passager de pénalité de suppression"
                  if seuil is not None else "  Seuil : aucun remplacement, même à 200 USD par passager")
        print()

    print("Sensibilité (H) : décision selon la vitesse de planification et la fenêtre des substituts")
    for nom in ("marseille_ferme", "palerme_ferme"):
        fermes = cfg.v("selection.scenarios")[nom]
        for vv in (v, 21.8):
            ligne = []
            for ds in (1.0, 2.0, 3.0, 4.0):
                c = cfg.avec({"planification.v_kn": vv, "selection.delta_substitut_h": ds})
                inst = construire_instance(c, fermes)
                ligne.append(f"+/-{ds:.0f} h : {resume_decision(inst, enumerer_dfs(inst))}")
            print(f"  {nom}, {vv:.1f} noeuds :\n      " + "\n      ".join(ligne))

    print("\nBig M : relaxation linéaire du scénario « marseille_ferme »")
    inst = construire_instance(cfg, cfg.v("selection.scenarios")["marseille_ferme"])
    entier = resoudre_plne(inst)
    for M in (inst.M, 10 * inst.M, 1e5):
        rl = resoudre_plne(inst, relaxation=True, M=M)
        print(f"  M = {M:9.1f} : relaxation {rl.objectif:10,.0f} USD ; optimum entier {entier.objectif:,.0f} USD")


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    main()
