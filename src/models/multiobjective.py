"""M5 : choix multi-objectif entre des plans candidats (étape E5b, page « Briefing »).

Décision de Sarra du 15 novembre 2026 : M5 s'applique au CHOIX ENTRE PLANS COMPLETS, pas
à l'objectif d'un modèle. Face à une perturbation (ici une tempête sur un tronçon), on
construit quelques plans avec les modèles déjà écrits, on les mesure sur trois critères,
puis on les classe par somme pondérée pour quatre jeux de poids.

Lien avec le cours et avec les autres modules
---------------------------------------------
* Chaque plan sort des modèles du cours : route par Dijkstra (Q-D, routing.py ; partie 2,
  plus court chemin), escales par la PLNE avec Big M (Q-B, call_selection.py ; partie 1,
  point 4), horaire et vitesses par la PL d'audit (Q-C, schedule_audit.py ; partie 1,
  points 1 à 3), faisabilité par la Phase I (infeasibility.py ; cours de Gonzales).
* M5 de la section 6.7 de RO_projet_notes.md : table des gains, normalisation, somme
  pondérée. C'est une « généralisation de la PL » : ici l'ensemble des solutions est fini
  (quelques plans), donc optimiser un critère seul revient à prendre le meilleur plan
  pour ce critère. Pas d'epsilon-contrainte (00.5).

Les trois critères (à minimiser)
--------------------------------
* carburant (t) : carburant en mer de l'horaire audité (formule exacte de fuel.py) plus la
  charge hôtelière à quai dans les ports sans branchement électrique.
* durée (h) : retard cumulé au-delà de la tolérance commerciale, somme sur les ports
  visités de max(0, arrivée - arrivée publiée du créneau - delta), retour à La Goulette
  compris ; delta = `escales.delta_fenetre_h` (± 1 h, H). Un décalage à l'intérieur de la
  fenêtre commerciale n'est pas un retard : l'audit s'en sert pour économiser du carburant.
* confort (h) : heures de mer au-delà du seuil de confort (Hs > Hs_confort) plus heures
  d'escale perdues par rapport au programme publié (une escale supprimée perd toute sa
  durée publiée). Additionner les deux est une hypothèse (H) : une heure vaut une heure.
  Ce critère donne enfin une valeur au temps à terre, que l'audit Q-C ignore (limite de
  00.12) : même sans tempête, l'horaire audité perd 9,6 h d'escale (plan de référence).

Ce qui n'est PAS un critère
---------------------------
* ÉMISSIONS : elles sont proportionnelles au carburant (3,114 t de CO2 par tonne de fioul
  lourd en mer, 3,206 par tonne de gazole marin à quai). Un jeu de poids « vert » classe
  donc les plans comme le critère carburant ; le CO2 est affiché comme indicateur, et
  `rapport_co2` mesure l'écart à la proportionnalité stricte (il vient du quai seulement).
* SÉCURITÉ : contrainte dure, jamais pondérée. Un plan est écarté AVANT la comparaison si
  sa route touche une cellule où Hs > Hs_max, s'il n'existe aucune route sûre, ou si son
  horaire est impossible (Phase I > 0 ; le blocage de Farkas est donné comme motif).
* Les pénalités commerciales (H) de Q-B : elles servent à produire les plans
  « remplacement » et « suppression », mais n'entrent pas dans les critères. Ici, une
  escale perdue se compte en heures (critère confort), pas en dollars sans source.

Méthode
-------
1. Plans admissibles (sécurité et faisabilité), puis plans non dominés (Pareto).
2. Table des gains : pour chaque critère, le plan qui le minimise et ses valeurs sur les
   autres critères. Bornes : f_min = la diagonale de la table (point idéal) ; f_max = la
   pire valeur du critère parmi les plans non dominés (point nadir). La table des gains
   ne donne qu'une estimation du nadir ; l'ensemble étant fini, on prend la valeur exacte.
3. Normalisation : f~ = (f - f_min) / (f_max - f_min) ; 0 si le critère ne départage pas.
   Un plan dominé peut dépasser 1.
4. Somme pondérée : score = somme_k w_k f~_k ; les 4 jeux de poids de config.yaml
   (`routage.jeux_de_poids`, les mêmes que pour le choix de la route dans Q-D).

5. Limite connue de la somme pondérée, mesurée par `est_supporte` : un plan non dominé
   peut n'être le meilleur pour AUCUN jeu de poids (plan « non supporté », dans un creux
   du front de Pareto). On le vérifie par une petite PL : existe-t-il des poids w >= 0,01,
   de somme 1, tels que le score du plan soit <= celui de tous les autres ? L'epsilon-
   contrainte le trouverait ; elle est hors périmètre (00.5).

Situation PROVISOIRE (H) de config.yaml (`multiobjectif.situation`) : le champ analytique
`tempete_sicile`, supposé durer 36 h, une vitesse plafonnée dans la mer forte, Palerme
menacé. Remplacée en E5 par ERA5-Ocean (tempête Harry) sans toucher à ce module.

Limites : champ figé pendant sa durée ; quelques plans seulement (le classement ne dit
rien d'un plan qu'on n'a pas construit) ; un port de substitution vaut une escale prévue.

Étape E5d (17 novembre 2026) : sur la météo réelle, si le retour à La Goulette est
impossible à l'heure publiée, un plan « attendre à Barcelone » s'ajoute aux candidats
(plan_attente) : attente à quai jusqu'à la première fenêtre sûre (Dijkstra répété,
real_field.attente_retour), charge hôtelière au gazole marin pendant l'attente, puis Phase I
sur l'arrivée à La Goulette. Les plans existants ne changent pas ; sur les champs analytiques
(H), ce plan n'existe pas (le champ ne change pas avec l'heure).

Utilisation : python -m src.models.multiobjective
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
import pulp

from src.config import Config, charger_config
from src.models import call_selection as cs
from src.models import infeasibility as inf
from src.models import routing as ro
from src.models.schedule_audit import NOMS_PORTS, auditer_horaire, entrees_provisoires

CRITERES = ["carburant", "duree", "confort"]
UNITES = {"carburant": "t", "duree": "h de retard", "confort": "h"}
COLONNES = {"carburant": "carburant_t", "duree": "retard_h", "confort": "confort_h"}


@dataclass
class Plan:
    nom: str
    description: str
    modeles: str                           # modèles du cours qui ont produit le plan
    admissible: bool = False
    motif: str = ""                        # pourquoi le plan est écarté (sécurité, horaire impossible)
    carburant_t: float = float("nan")
    retard_h: float = float("nan")
    confort_h: float = float("nan")
    co2_t: float = float("nan")            # indicateur, pas un critère
    cout_usd: float = float("nan")         # indicateur : coût d'exploitation de l'audit
    inconfort_mer_h: float = float("nan")
    escale_perdue_h: float = float("nan")
    hs_pire_m: float = float("nan")
    sequence: list = field(default_factory=list)
    detail: dict = field(default_factory=dict)

    def critere(self, k: str) -> float:
        return getattr(self, COLONNES[k])


# --------------------------------------------------------------------------- évaluation d'un plan

def _heures(horaire: pd.DataFrame):
    """Heures publiées (depuis le départ) des créneaux d'un plan : arrivées et départs."""
    t0 = horaire.depart_utc[0]
    h = lambda ts: (ts - t0).total_seconds() / 3600
    n = len(horaire) - 1
    return [None] + [h(horaire.arrivee_utc[k]) for k in range(1, n + 1)], [h(horaire.depart_utc[k]) for k in range(n)]


def evaluer_plan(nom: str, description: str, modeles: str, q4: pd.DataFrame, horaire: pd.DataFrame, s_min: dict,
                 cfg: Config, G, situation: dict, reference: dict, delta_arrivee: dict | None = None,
                 poids_route: str = "economique", route_directe: bool = False,
                 depart_fixe: dict | None = None, routes_imposees: dict | None = None) -> Plan:
    """Mesure un plan (séquence d'escales au format de Q4) dans la situation météo donnée.

    Pour chaque tronçon qui part pendant la tempête : route sûre par Dijkstra (ou route
    directe, pour montrer qu'elle est écartée), allongement ajouté à la distance, Hs moyen
    pour le carburant, vitesse plafonnée sur la part du tronçon en mer forte. Puis Phase I
    (faisabilité) et audit de l'horaire (Q-C). `reference` : {heure publiée d'arrivée du
    créneau : durée publiée de l'escale}, pour compter les heures d'escale perdues.
    `depart_fixe` (E5d) : {port : demi-largeur de la fenêtre de départ}, 0 pour un départ fixé
    (attente à quai jusqu'à la première fenêtre sûre).
    `routes_imposees` (E5d, choix B) : {rang du tronçon : ResultatRoute} ; la route donnée est
    gardée telle quelle (route déjà vérifiée à ses vraies heures de passage par attente_retour).
    """
    q4 = q4.sort_values("seq").reset_index(drop=True).copy()
    horaire = horaire.sort_values("seq").reset_index(drop=True)
    plan = Plan(nom, description, modeles, sequence=[horaire.port_id[0]] + list(q4.to_id))
    a_pub, d_pub = _heures(horaire)
    hs_conf, hs_max = cfg.v("navire_meteo.hs_confort_m"), cfg.v("navire_meteo.hs_max_m")
    v_nav = cfg.v("navire.v_max_kn")
    calme = ro.champ_provisoire(G, cfg, "calme")
    poids = cfg.v("routage.jeux_de_poids")[poids_route]
    v_max_troncon, part_forte, hs_pire = {}, {}, 0.0

    for i in range(1, len(q4) + 1):
        if d_pub[i - 1] >= situation["duree_h"]:
            continue                                            # la tempête est passée : mer du jour (Hs de Q4)
        dep, arr = q4.from_id[i - 1], q4.to_id[i - 1]
        # champ analytique (H), ou météo réelle (« reel:harry », E5c) à l'heure de passage sur ce tronçon
        champ = ro.champ_scenario(G, cfg, situation["champ"], dep, d_pub[i - 1], arr)
        ref = ro.route(G, calme, cfg, dep, arr)
        if routes_imposees and i in routes_imposees:            # route vérifiée (attente à quai, E5d)
            r = routes_imposees[i]
            H = ro.valuer(G, champ, cfg)
        elif route_directe:
            r = ro.route_directe(G, champ, cfg, dep, arr)
            H = ro.valuer(G, champ, cfg, securite=False)
        else:
            r = ro.route(G, champ, cfg, dep, arr, poids)
            H = ro.valuer(G, champ, cfg, poids)
        if r.statut == "aucune_route":
            plan.motif = f"sécurité : aucune route sûre de {NOMS_PORTS.get(dep, dep)} à {NOMS_PORTS.get(arr, arr)}"
            return plan
        hs_pire = max(hs_pire, r.hs_pire_m)
        if r.hs_pire_m > hs_max:
            plan.hs_pire_m = hs_pire
            plan.motif = (f"sécurité : la route {NOMS_PORTS.get(dep, dep)} → {NOMS_PORTS.get(arr, arr)} touche "
                          f"{inf.fmt_n(r.hs_pire_m)} m, au-delà de Hs_max = {inf.fmt_n(hs_max)} m")
            return plan
        aretes = [H[a][b] for a, b in zip(r.chemin, r.chemin[1:])]
        dist = sum(e["distance_nm"] for e in aretes)
        forte = sum(e["distance_nm"] for e in aretes if e["hs_moy"] > hs_conf) / dist
        q4.loc[i - 1, "d"] = q4.d[i - 1] + (r.distance_nm - ref.distance_nm)       # allongement, biais de grille éliminé
        q4.loc[i - 1, "hs"] = round(sum(e["hs_moy"] * e["distance_nm"] for e in aretes) / dist, 2)
        part_forte[i] = forte
        if situation.get("v_max_kn") and forte > 0:              # vitesse plafonnée sur la part en mer forte
            v_max_troncon[i] = 1.0 / (forte / situation["v_max_kn"] + (1 - forte) / v_nav)
    plan.hs_pire_m = hs_pire

    delta_depart = {}
    for port, delta in (delta_arrivee or {}).items():           # retard toléré à l'arrivée, départ inchangé
        j = q4.index[q4.to_id == port]
        if len(j):
            j = int(j[0])
            delta_depart[port] = (q4.lmax[j] - q4.e[j]) / 2
            milieu = (q4.e[j] + q4.lmax[j]) / 2
            q4.loc[j, "e"], q4.loc[j, "lmax"] = milieu - delta, milieu + delta
    delta_depart.update(depart_fixe or {})                      # départ fixé (attente à quai, E5d)

    p1, cert, phrases, _ = inf.diagnostiquer(q4, horaire, cfg, s_min, v_max_troncon, delta_depart)
    plan.detail = {"q4": q4, "v_max_troncon": v_max_troncon, "part_forte": part_forte, "phase1": p1.valeur}
    if not p1.faisable:
        exigences = [l.texte for l in cert.blocage if l.famille != "troncon"] if cert and cert.valide else []
        plan.motif = (f"horaire impossible : Phase I = {inf.fmt_h(p1.valeur)} ; exigences incompatibles : "
                      + " ; ".join(exigences))
        return plan
    audit = auditer_horaire(q4, horaire, cfg, s_min, v_max_troncon=v_max_troncon, delta_depart=delta_depart)
    if audit.statut != "Optimal":                               # ne doit pas arriver : Phase I = 0
        plan.motif = f"audit non résolu ({audit.statut})"
        return plan

    # --- Heures auditées, reconstruites sans arrondi à la minute ---
    n = len(q4)
    t, att = list(audit.troncons.t_audite_h), list(audit.troncons.attente_h)
    escale = [0.0] + [float(x) for x in audit.horaire.escale_auditee_h[1:n]]
    A, D = [None] * (n + 1), [0.0] * n
    for i in range(1, n + 1):
        A[i] = D[i - 1] + t[i - 1] + att[i - 1]
        if i < n:
            D[i] = A[i] + escale[i]
    # --- Critères ---
    f_hotel = cfg.v("carburant.f_hotel_tph")
    branches = cfg.v("escales.branchement_quai") if cfg.v("escales.compter_quai") else list(q4.to_id)
    quai_t = sum(f_hotel * escale[k] for k in range(1, n) if q4.to_id[k - 1] not in branches)
    mer_t = audit.totaux["carburant_mer_audite_t"]
    plan.carburant_t = mer_t + quai_t
    plan.co2_t = cfg.v("carburant.co2_hsfo_t_par_t") * mer_t + cfg.v("carburant.co2_mgo_t_par_t") * quai_t
    plan.cout_usd = audit.totaux["cout_audite_usd"]
    tolerance = cfg.v("escales.delta_fenetre_h")
    plan.retard_h = sum(max(0.0, A[k] - a_pub[k] - tolerance) for k in range(1, n + 1))
    plan.inconfort_mer_h = sum(part_forte.get(i, 0.0) * t[i - 1] for i in range(1, n + 1))
    tenues = {round(a_pub[k], 3): escale[k] for k in range(1, n)}
    plan.escale_perdue_h = sum(max(0.0, pub - tenues.get(round(a, 3), 0.0)) for a, pub in reference.items())
    plan.confort_h = plan.inconfort_mer_h + plan.escale_perdue_h
    plan.admissible = True
    plan.detail["audit"] = audit
    return plan


# --------------------------------------------------------------------------- plans candidats

def plans_candidats(cfg: Config, G=None, situation: dict | None = None, depart: str = "2026-06-04") -> list:
    """Les plans candidats de la situation (H) : route directe, contournements, remplacement, suppression."""
    G = G if G is not None else ro.charger_grille()
    situation = situation or cfg.v("multiobjectif.situation")
    port = situation["port_menace"]
    nom_port = NOMS_PORTS.get(port, port)
    from src.models.berthing import duree_min_escale
    q4, horaire = entrees_provisoires(cfg, depart)
    s = duree_min_escale(cfg)["s_min_h"]
    s_min = {p: s for p in q4.to_id[:-1]}
    reference = {round((r.e + r.lmax) / 2, 3): float(r.stay) for r in q4.itertuples() if r.seq < len(q4)}
    retard = {port: situation["delta_retard_h"]}
    ev = lambda *a, **k: evaluer_plan(*a, cfg=cfg, G=G, situation=situation, reference=reference, **k)
    plans = [
        ev("route_directe", "Horaire publié, route directe à travers la tempête", "Q-C", q4, horaire, s_min,
           route_directe=True),
        ev("contournement", "Route contournée (la moins chère), horaire publié tenu à ± 1 h", "Q-D, Phase I, Q-C",
           q4, horaire, s_min),
        ev("contournement_retard", f"Route contournée, {inf.fmt_n(situation['delta_retard_h'], 0)} h de retard "
           f"tolérées à {nom_port}", "Q-D, Phase I, Q-C", q4, horaire, s_min, delta_arrivee=retard),
        ev("contournement_confort", f"Route contournée la plus confortable, {inf.fmt_n(situation['delta_retard_h'], 0)}"
           f" h de retard tolérées à {nom_port}", "Q-D (poids confort), Phase I, Q-C", q4, horaire, s_min,
           delta_arrivee=retard, poids_route="confort"),
    ]
    # Plans de Q-B : le port menacé est fermé (remplacement), puis ses substituts aussi (suppression).
    substituts = cfg.v("selection.rattachement").get(port, [])
    for nom, fermes, texte in (("remplacement", [port], f"{nom_port} remplacée par un port de substitution"),
                               ("suppression", [port] + substituts, f"{nom_port} supprimée, sans remplacement")):
        inst = cs.construire_instance(cfg, fermes, depart=depart)
        res = cs.resoudre_plne(inst)
        if res.statut != "Optimal":
            plans.append(Plan(nom, texte, "Q-B", motif=f"PLNE sans solution ({res.statut})"))
            continue
        _, q4b, horb = cs.vers_audit(inst, res, cfg)
        s_b = {inst.port[n_]: inst.s_min[n_] for n_ in res.sequence[1:-1]}
        plans.append(ev(nom, f"{texte} : {cs.resume_decision(inst, res)}", "Q-B (PLNE, Big M), Q-D, Phase I, Q-C",
                        q4b, horb, s_b))
    # E5d (option 1) : sur la météo réelle, si le retour est impossible à l'heure publiée, attendre à quai.
    if str(situation.get("champ", "")).startswith("reel:"):
        p = plan_attente(cfg, G, situation, q4, horaire, s_min, ev)
        if p is not None:
            plans.append(p)
    return plans


def plan_attente(cfg: Config, G, situation: dict, q4: pd.DataFrame, horaire: pd.DataFrame, s_min: dict, ev):
    """Plan « attendre à la dernière escale » (E5d, option 1), ou None si le retour est possible à l'heure publiée.

    L'attente vient de real_field.attente_retour (Dijkstra répété, heure par heure, sur la
    météo réelle). Le plan est l'horaire publié dont le départ de la dernière escale
    (Barcelone) est retardé de l'attente et fixé ; le navire attend à quai au gazole marin
    (Barcelone sans branchement électrique : la charge hôtelière de l'attente entre dans le
    critère carburant). Si l'arrivée à La Goulette ne tient plus dans sa fenêtre (Phase I > 0),
    le plan est réévalué avec le plus petit retard toléré qui la rend tenable : le critère
    durée compte alors ce retard. Aucune formulation n'est modifiée.
    """
    from src.weather import real_field as rf
    q4 = q4.sort_values("seq").reset_index(drop=True)
    horaire = horaire.sort_values("seq").reset_index(drop=True)
    n = len(q4)
    origine = q4.from_id[n - 1]                                  # dernière escale (Barcelone)
    nom_o = NOMS_PORTS.get(origine, origine)
    att = rf.attente_retour(G, cfg, situation["champ"], origine)
    if att.statut == "sans_attente":
        return None                                              # même plan que les autres : rien à ajouter
    nom, modeles = "attendre_barcelone", "Q-D (Dijkstra répété), Phase I, Q-C"
    if att.statut != "attente":
        return Plan(nom, f"Attendre à {nom_o} une fenêtre sûre (option 1)", modeles, motif=att.message)
    texte = (f"Attendre à {nom_o} {inf.fmt_n(att.attente_h, 0)} h la première fenêtre sûre (option 1), "
             f"puis rentrer à {NOMS_PORTS.get(rf.PORT_ATTACHE, rf.PORT_ATTACHE)}")
    hor = horaire.copy()
    hor.loc[n - 1, "depart_utc"] = hor.depart_utc[n - 1] + pd.Timedelta(hours=att.attente_h)
    imposee = {n: att.route}                                     # la route vérifiée par attente_retour
    plan = ev(nom, texte, modeles, q4, hor, s_min, depart_fixe={origine: 0.0}, routes_imposees=imposee)
    if not plan.admissible and plan.motif.startswith("horaire impossible") and "q4" in plan.detail:
        # plus petit retard toléré à La Goulette qui rend l'arrivée tenable : départ fixé + traversée la plus rapide
        qd, vmax = plan.detail["q4"], plan.detail["v_max_troncon"].get(n, cfg.v("navire.v_max_kn"))
        d_dep = (hor.depart_utc[n - 1] - hor.depart_utc[0]).total_seconds() / 3600
        a_min, a_pub = d_dep + qd.d[n - 1] / vmax, (qd.e[n - 1] + qd.lmax[n - 1]) / 2
        tol = max(cfg.v("escales.delta_fenetre_h"), a_min - a_pub) + 0.01
        plan = ev(nom, f"{texte} (arrivée au plus tôt possible, retard accepté)", modeles, q4, hor, s_min,
                  depart_fixe={origine: 0.0}, delta_arrivee={rf.PORT_ATTACHE: tol}, routes_imposees=imposee)
    plan.detail["attente"] = att
    return plan


# --------------------------------------------------------------------------- comparaison

def non_domines(plans: list) -> list:
    """Plans de Pareto : aucun autre plan n'est au moins aussi bon partout et meilleur quelque part."""
    adm = [p for p in plans if p.admissible]
    domine = lambda p, q: (all(q.critere(k) <= p.critere(k) + 1e-9 for k in CRITERES)
                           and any(q.critere(k) < p.critere(k) - 1e-9 for k in CRITERES))
    return [p for p in adm if not any(domine(p, q) for q in adm if q is not p)]


def table_des_gains(plans: list) -> pd.DataFrame:
    """Chaque critère optimisé seul : le plan champion (ligne) et ses valeurs sur tous les critères.

    En cas d'égalité, on prend un champion non dominé (le meilleur sur les autres critères).
    """
    adm = [p for p in plans if p.admissible]
    if not adm:
        raise ValueError("Aucun plan admissible : rien à comparer")
    lignes = []
    for k in CRITERES:
        autres = [c for c in CRITERES if c != k]
        champion = min(adm, key=lambda p: (round(p.critere(k), 6),) + tuple(round(p.critere(c), 6) for c in autres))
        lignes.append({"critere_optimise": k, "plan": champion.nom, **{c: champion.critere(c) for c in CRITERES}})
    return pd.DataFrame(lignes).set_index("critere_optimise")


def bornes(plans: list, gains: pd.DataFrame) -> dict:
    """f_min (diagonale de la table des gains, point idéal) et f_max (pire valeur parmi les plans
    non dominés, point nadir)."""
    pareto = non_domines(plans)
    return {k: (float(gains.loc[k, k]), max(p.critere(k) for p in pareto)) for k in CRITERES}


def normaliser(plans: list, gains: pd.DataFrame) -> pd.DataFrame:
    b = bornes(plans, gains)
    lignes = {}
    for p in plans:
        if p.admissible:
            lignes[p.nom] = {k: 0.0 if b[k][1] - b[k][0] < 1e-9 else (p.critere(k) - b[k][0]) / (b[k][1] - b[k][0])
                             for k in CRITERES}
    return pd.DataFrame(lignes).T[CRITERES]


def somme_ponderee(norm: pd.DataFrame, jeux: dict) -> pd.DataFrame:
    """Score de chaque plan pour chaque jeu de poids (somme = 1, poids >= 0)."""
    scores = {}
    for nom, w in jeux.items():
        if min(w.values()) < 0 or abs(sum(w.values()) - 1) > 1e-6:
            raise ValueError(f"Jeu de poids « {nom} » : poids >= 0 et de somme 1 attendus")
        scores[nom] = sum(w[k] * norm[k] for k in CRITERES)
    return pd.DataFrame(scores)


def est_supporte(norm: pd.DataFrame, nom: str, poids_min: float = 0.01) -> dict | None:
    """Existe-t-il des poids (somme 1) pour lesquels le plan `nom` a le plus petit score ?

    Chaque poids vaut au moins `poids_min` : tous les critères comptent (sinon un plan
    « gagnerait » avec un poids nul sur tout ce qui le pénalise).
    Petite PL de faisabilité (cours, partie 1) : variables w_k ; contraintes
    somme_k w_k (f~_k(nom) - f~_k(q)) <= 0 pour tout autre plan q. Renvoie un jeu de poids
    qui convient, ou None : le plan est alors « non supporté », la somme pondérée ne le
    choisira jamais, quels que soient les poids.
    """
    pl = pulp.LpProblem("plan_supporte", pulp.LpMinimize)
    w = {k: pulp.LpVariable(f"w_{k}", lowBound=poids_min) for k in CRITERES}
    pl += pulp.lpSum([])                                        # pas d'objectif : faisabilité seule
    pl += (pulp.lpSum(w.values()) == 1, "somme")
    for q in norm.index:
        if q != nom:
            pl += (pulp.lpSum(w[k] * (norm.loc[nom, k] - norm.loc[q, k]) for k in CRITERES) <= 0, f"bat_{q}")
    pl.solve(pulp.HiGHS(msg=False))
    if pulp.LpStatus[pl.status] != "Optimal":
        return None
    return {k: w[k].value() or 0.0 for k in CRITERES}


@dataclass
class ResultatM5:
    plans: list
    pareto: list                       # noms des plans non dominés
    gains: pd.DataFrame
    normalise: pd.DataFrame
    scores: pd.DataFrame
    recommandes: dict                  # {jeu de poids : [plans de plus petit score]} (plusieurs si ex aequo)
    marges: dict                       # {jeu de poids : écart de score avec le plan suivant}
    non_supportes: list                # plans non dominés qu'aucun jeu de poids ne peut choisir
    rapport_co2: tuple                 # (min, max) de CO2 / carburant sur les plans admissibles
    reference: Plan | None = None      # même semaine sans tempête (repère de lecture, pas un candidat)

    def tableau(self) -> pd.DataFrame:
        lignes = ([self.reference] if self.reference else []) + self.plans
        return pd.DataFrame([{"plan": p.nom, "admissible": p.admissible, "carburant_t": p.carburant_t,
                              "retard_h": p.retard_h, "confort_h": p.confort_h, "dont_mer_forte_h": p.inconfort_mer_h,
                              "dont_escale_perdue_h": p.escale_perdue_h, "co2_t": p.co2_t, "cout_usd": p.cout_usd,
                              "pareto": p.nom in self.pareto} for p in lignes]).set_index("plan")


def plan_reference(cfg: Config, G=None, depart: str = "2026-06-04") -> Plan:
    """La même semaine sans tempête : l'horaire audité de E4a, mesuré sur les trois critères."""
    from src.models.berthing import duree_min_escale
    G = G if G is not None else ro.charger_grille()
    q4, horaire = entrees_provisoires(cfg, depart)
    s = duree_min_escale(cfg)["s_min_h"]
    reference = {round((r.e + r.lmax) / 2, 3): float(r.stay) for r in q4.itertuples() if r.seq < len(q4)}
    return evaluer_plan("reference_sans_tempete", "Sans tempête : horaire audité de E4a", "Q-C", q4, horaire,
                        {p: s for p in q4.to_id[:-1]}, cfg, G, {"champ": "calme", "duree_h": 0.0}, reference)


def comparer(plans: list, cfg: Config) -> ResultatM5:
    """Table des gains, normalisation, somme pondérée pour les 4 jeux de poids, plan recommandé par jeu."""
    gains = table_des_gains(plans)
    norm = normaliser(plans, gains)
    scores = somme_ponderee(norm, cfg.v("routage.jeux_de_poids"))
    adm = [p for p in plans if p.admissible]
    rapports = [p.co2_t / p.carburant_t for p in adm]
    pareto = [p.nom for p in non_domines(plans)]
    recommandes, marges = {}, {}
    for jeu in scores.columns:
        tri = scores[jeu].sort_values()
        recommandes[jeu] = [n for n in tri.index if tri[n] - tri.iloc[0] < 1e-9]       # ex aequo signalés
        suivants = tri[len(recommandes[jeu]):]
        marges[jeu] = float(suivants.iloc[0] - tri.iloc[0]) if len(suivants) else float("nan")
    return ResultatM5(plans, pareto, gains, norm, scores, recommandes, marges,
                      [n for n in pareto if est_supporte(norm, n) is None], (min(rapports), max(rapports)))


def phrases_briefing(res: ResultatM5) -> list[str]:
    """La comparaison en langage de commandant, pour la page « Briefing »."""
    par_nom = {p.nom: p for p in res.plans}
    phrases = []
    for p in res.plans:
        if not p.admissible:
            phrases.append(f"Écarté avant comparaison : « {p.description} » ({p.motif}).")
    for jeu, noms in res.recommandes.items():
        for nom in noms:
            p = par_nom[nom]
            phrases.append(f"Poids « {jeu} »{' (ex aequo)' if len(noms) > 1 else ''} : {p.description} "
                           f"({inf.fmt_n(p.carburant_t)} t de carburant, {inf.fmt_n(p.retard_h)} h de retard "
                           f"au-delà de la tolérance, {inf.fmt_n(p.confort_h)} h d'inconfort et d'escale perdue).")
        if len(noms) == 1 and res.marges[jeu] < 0.02:
            phrases.append(f"  Attention : avec les poids « {jeu} », le plan suivant est à "
                           f"{inf.fmt_n(res.marges[jeu], 3)} de score : quasi ex aequo, le choix n'est pas robuste.")
    for nom in res.non_supportes:
        phrases.append(f"Plan non dominé mais jamais choisi, quels que soient les poids : « {par_nom[nom].description} » "
                       "(limite de la somme pondérée).")
    lo, hi = res.rapport_co2
    phrases.append(f"Émissions : de {inf.fmt_n(lo, 3)} à {inf.fmt_n(hi, 3)} t de CO2 par tonne de carburant selon le "
                   "plan ; elles suivent le carburant, un jeu de poids « vert » donnerait le classement du carburant.")
    return phrases


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="M5 : choix multi-objectif entre plans candidats (E5b).")
    ap.add_argument("--rejeu", help="météo réelle : « harry » ou une date de départ AAAA-MM-JJ (étape E5c)")
    a = ap.parse_args(argv)
    pd.set_option("display.width", 220, "display.max_columns", 20, "display.float_format", "{:.2f}".format)
    cfg = charger_config()
    G = ro.charger_grille()
    if a.rejeu:                                  # météo réelle : même comparaison, champ lu tronçon par tronçon
        from src.weather import real_field as rf
        try:
            fermes, detail, _ = rf.ports_fermes(G, cfg, a.rejeu)
        except (rf.MeteoAbsente, rf.HorsPeriode) as e:
            print(e)
            return 1
        sit = rf.situation_m5(cfg, a.rejeu, fermes, detail)
        print(f"M5 sur la météo réelle (rejeu « {a.rejeu} ») ; ports fermés F = {fermes or 'aucun'} ; situation :", sit, "\n")
    else:
        sit = cfg.v("multiobjectif.situation")
        print("M5 : choix multi-objectif entre plans candidats. Situation PROVISOIRE (H) :", sit, "\n")
    try:
        plans = plans_candidats(cfg, G, sit)
    except ValueError as e:                      # météo hors période (HorsPeriode) ou inutilisable
        print(e)
        return 1
    if not any(p.admissible for p in plans):
        for p in plans:
            print(f" - Écarté : « {p.description} » ({p.motif}).")
        print("Aucun plan admissible : rien à comparer.")
        return 0
    res = comparer(plans, cfg)
    res.reference = plan_reference(cfg, G)
    print(res.tableau().to_string(), "\n")
    print("Table des gains (chaque critère optimisé seul) :\n" + res.gains.to_string(), "\n")
    print("Critères normalisés :\n" + res.normalise.to_string(), "\n")
    print("Somme pondérée (le plus petit score gagne) :\n" + res.scores.to_string(), "\n")
    for p in phrases_briefing(res):
        print(" -", p)


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    import sys
    sys.exit(main())
