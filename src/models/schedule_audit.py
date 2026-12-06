"""Q-C « Réglages » : audit de l'horaire publié par une Programmation Linéaire (PL).

Question : l'horaire publié est-il le bon ? Que vaut une heure de plus ou de moins à
chaque escale ? Formulation M3 de la section 6.7 de RO_projet_notes.md.

Lien avec le cours (partie 1 : Programmation Linéaire)
------------------------------------------------------
* Point 1, formulation : variables de décision, objectif linéaire, contraintes linéaires.
  Le carburant F(t) = F_hotel t + kk / t^2 est convexe en t : on le remplace par ses
  tangentes (F >= tangente en chaque point d'une grille), ce qui reste une PL.
* Point 2, simplexe : résolution par HiGHS (simplexe dual), appelé par PuLP.
* Point 3, dualité et sensibilité (notes 3.5 et 3.6) : la variable duale d'une contrainte
  est son prix marginal, « ce que vaut une heure ». Complémentarité : dual non nul =>
  contrainte saturée (l'escale est le relais critique) ; contrainte non saturée => dual nul.
  Signe (5.0 bis) : c'est un problème de MINIMISATION, donc `constraint.pi` de HiGHS se lit
  directement : dual >= 0 pour une contrainte « >= », dual <= 0 pour une contrainte « <= ».
  Les tests vérifient ce signe par différence finie (on déplace le second membre).

Modèle (toutes les heures en UTC, comptées en heures depuis le départ de La Goulette)
------------------------------------------------------------------------------------
Ports k = 0..n (0 = départ, n = retour) ; tronçon i = 1..n, du port i-1 au port i.
Variables : A_k (arrivée, k = 1..n), D_k (départ, k = 0..n-1), t_i (durée du tronçon),
            F_i >= 0 (carburant du tronçon, t).
Objectif  : min  somme c_i F_i  +  somme q_k (D_k - A_k)
            c_i = prix du fioul en mer + quota EU ETS x facteur CO2 x part couverte (USD/t) ;
            q_k = coût d'une heure à quai (charge hôtelière au gazole marin), 0 si branchement.
Contraintes :
  tang_i_j     F_i >= F(tau_j) + F'(tau_j) (t_i - tau_j)        tangentes
  troncon_i    A_i - D_{i-1} - t_i >= 0                          attente au mouillage permise
  vmax_i       t_i >= d_i / v_max        vmin_i   t_i <= d_i / v_min
  escale_min_k D_k - A_k >= S_k^min                              durée minimale (Q-E, flot)
  arr_tot_k    A_k >= e_k                arr_tard_k  A_k <= lmax_k     fenêtre commerciale
  dep_tot_k    D_k >= Dpub_k - delta_k   dep_tard_k  D_k <= Dpub_k + delta_k
  depart       D_0 = 0
Variante « 110 h de mer fixées » (E4, option escales_fixees) : les escales gardent leur
durée publiée (escale_fix_k : D_k - A_k = S_k^pub, au lieu de escale_min_k) et le temps
total en mer reste celui de l'horaire publié (mer_totale : somme des A_i - D_{i-1} = 110 h).
Seule la répartition des 110 h entre les tronçons change (dans la fenêtre commerciale) :
c'est le gain « 1,2 % » attendu en 6.7. Sans cette option, les escales peuvent descendre
jusqu'à leur durée minimale : gain plus grand, mais BORNE HAUTE (le temps passé à terre
par les passagers n'a aucune valeur dans le modèle, limite de 00.12).

Entrées
-------
* q4 : tableau au format de la requête Q4 du graphe (6.6.6), une ligne par tronçon :
  seq, from_id, to_id, d (milles nautiques), e et lmax (fenêtre d'arrivée au port to_id,
  en heures depuis le départ), stay (escale publiée au port to_id, h), hs (m).
  La demi-largeur de la fenêtre commerciale du port est delta_k = (lmax - e) / 2.
* horaire : heures publiées en UTC (colonnes seq, port_id, arrivee_utc, depart_utc).
* s_min : durée minimale d'escale par port (h) ; à Marseille elle vient de Q-E.
En E4a, q4 est construit par `entrees_provisoires` à partir des fichiers de E1
(data/legs_searoute.csv, data/horaire_publie_utc.csv) et de config.yaml ; en E4, il
viendra de Neo4j, sans changer ce module.

Utilisation : python -m src.models.schedule_audit
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pulp

from src.config import RACINE, Config, charger_config
from src.data.reference import PORTS_6_6_3
from src.models.fuel import ModeleCarburant

EPS = 1e-6
NOMS_PORTS = {p[0]: p[1] for p in PORTS_6_6_3}
PORTS_UE = {p[0]: p[5] for p in PORTS_6_6_3}        # donnée réelle : le port est-il dans l'UE ?


# --------------------------------------------------------------------------- entrées

def entrees_provisoires(cfg: Config, depart: str = "2026-06-04", delta_h: float | None = None,
                        racine: Path = RACINE) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Tableau au format de Q4 et horaire publié, à partir des fichiers de l'étape E1.

    Provisoire (E4a) : remplacé en E4 par la requête Q4 sur Neo4j. Les distances
    (searoute) et l'horaire sont réels ; la fenêtre (delta) et Hs sont des valeurs (H).
    """
    delta = cfg.v("escales.delta_fenetre_h") if delta_h is None else delta_h
    hor = pd.read_csv(racine / "data" / "horaire_publie_utc.csv")
    hor = hor[hor.depart_croisiere == depart].sort_values("seq").reset_index(drop=True)
    if hor.empty:
        raise ValueError(f"Aucune croisière au départ du {depart} dans data/horaire_publie_utc.csv")
    for col in ("arrivee_utc", "depart_utc"):
        hor[col] = pd.to_datetime(hor[col], utc=True)
    legs = pd.read_csv(racine / "data" / "legs_searoute.csv").set_index(["from_id", "to_id"])
    t0 = hor.depart_utc[0]
    lignes = []
    for k in range(1, len(hor)):
        a_pub = (hor.arrivee_utc[k] - t0).total_seconds() / 3600
        lignes.append({"seq": k, "from_id": hor.port_id[k - 1], "to_id": hor.port_id[k],
                       "d": float(legs.loc[(hor.port_id[k - 1], hor.port_id[k]), "distance_searoute_nm"]),
                       "e": a_pub - delta, "lmax": a_pub + delta,
                       "stay": float(hor.escale_h[k]), "hs": cfg.v("carburant.hs_defaut_m")})
    return pd.DataFrame(lignes), hor[["seq", "port_id", "arrivee_utc", "depart_utc"]]


def couts_unitaires(q4: pd.DataFrame, cfg: Config, ports_ue: dict | None = None) -> tuple[list, list]:
    """c_i (USD par tonne brûlée sur le tronçon i) et q_k (USD par heure à quai au port k).

    Part EU ETS : 100 % entre deux ports de l'UE, 50 % si une extrémité est hors UE
    (La Goulette) ; à quai : 100 % dans un port de l'UE, rien ailleurs.
    """
    ue = ports_ue or PORTS_UE
    quota_usd = cfg.v("prix.quota_ets_eur_t_co2") * cfg.v("prix.usd_par_eur") * cfg.v("prix.part_restitution_ets")
    c, q = [], []
    for r in q4.itertuples():
        intra = ue[r.from_id] and ue[r.to_id]
        part = cfg.v("prix.couverture_ets_intra_ue") if intra else cfg.v("prix.couverture_ets_pays_tiers")
        c.append(cfg.v("prix.hsfo_usd_t") + quota_usd * cfg.v("carburant.co2_hsfo_t_par_t") * part)
        branche = r.to_id in cfg.v("escales.branchement_quai")
        if not cfg.v("escales.compter_quai") or branche:
            q.append(0.0)
        else:
            part_quai = cfg.v("prix.couverture_ets_intra_ue") if ue[r.to_id] else 0.0
            q.append(cfg.v("carburant.f_hotel_tph")
                     * (cfg.v("prix.mgo_usd_t") + quota_usd * cfg.v("carburant.co2_mgo_t_par_t") * part_quai))
    return c, q


# --------------------------------------------------------------------------- modèle

@dataclass
class ResultatAudit:
    statut: str
    horaire: pd.DataFrame      # par port : heures publiées et auditées (UTC), escales
    troncons: pd.DataFrame     # par tronçon : durées, vitesses, carburant, coût
    duals: pd.DataFrame        # par contrainte : écart, variable duale (USD/h)
    totaux: dict               # coûts et carburant, publié et audité
    phrases: list              # une phrase par escale, en langage de commandant


def auditer_horaire(q4: pd.DataFrame, horaire: pd.DataFrame, cfg: Config, s_min: dict | None = None,
                    ports_ue: dict | None = None, v_max_troncon: dict | None = None,
                    delta_depart: dict | None = None, escales_fixees: bool = False,
                    mer_totale_h: float | None = None) -> ResultatAudit:
    """Résout la PL d'audit (M3) et renvoie l'horaire audité, les duals et leur lecture.

    Options de l'étape E5b (scénarios de mer forte ; sans elles, rien ne change) :
    v_max_troncon = {rang du tronçon : vitesse maximale en noeuds} ; delta_depart =
    {port : demi-largeur de la fenêtre de départ en h} quand elle diffère de celle d'arrivée.
    Option de l'étape E4 : escales_fixees = True, variante « 110 h de mer fixées » (escales
    à leur durée publiée, temps total en mer de l'horaire publié ; docstring du module) ;
    mer_totale_h remplace alors les 110 h publiées (« et si » ; contrôle du dual par différence finie).
    """
    q4 = q4.sort_values("seq").reset_index(drop=True)
    horaire = horaire.sort_values("seq").reset_index(drop=True)
    n = len(q4)
    mc = ModeleCarburant.depuis_config(cfg)
    s_min = s_min or {}
    t0 = horaire.depart_utc[0]
    h = lambda ts: (ts - t0).total_seconds() / 3600               # horodatage -> heures depuis le départ
    a_pub = [None] + [h(horaire.arrivee_utc[k]) for k in range(1, n + 1)]
    d_pub = [h(horaire.depart_utc[k]) for k in range(n)]
    d, hs = list(q4.d), list(q4.hs)
    v_max_troncon, delta_depart = v_max_troncon or {}, delta_depart or {}
    delta = [None] + [delta_depart.get(r.to_id, (r.lmax - r.e) / 2) for r in q4.itertuples()]
    for k in range(1, n + 1):
        if abs((q4.e[k - 1] + q4.lmax[k - 1]) / 2 - a_pub[k]) > 1e-6:
            raise ValueError(f"Fenêtre de Q4 non centrée sur l'heure publiée au port {q4.to_id[k - 1]}")
    c, q = couts_unitaires(q4, cfg, ports_ue)

    pl = pulp.LpProblem("audit_horaire", pulp.LpMinimize)
    A = {k: pulp.LpVariable(f"A_{k}") for k in range(1, n + 1)}
    D = {k: pulp.LpVariable(f"D_{k}") for k in range(n)}
    t = {i: pulp.LpVariable(f"t_{i}") for i in range(1, n + 1)}
    F = {i: pulp.LpVariable(f"F_{i}", lowBound=0) for i in range(1, n + 1)}

    # Objectif : carburant en mer (prix + carbone) et heures à quai des escales intermédiaires.
    pl += (pulp.lpSum(c[i - 1] * F[i] for i in range(1, n + 1))
           + pulp.lpSum(q[k - 1] * (D[k] - A[k]) for k in range(1, n)))

    n_tan = cfg.v("lineaire.n_tangentes")
    for i in range(1, n + 1):
        lo, hi = d[i - 1] / v_max_troncon.get(i, mc.v_max), d[i - 1] / mc.v_min
        for j in range(n_tan):                                   # tangentes de F(t), convexe
            tau = lo + j * (hi - lo) / (n_tan - 1)
            pl += (F[i] - mc.derivee(d[i - 1], tau, hs[i - 1]) * t[i]
                   >= mc.troncon(d[i - 1], tau, hs[i - 1]) - mc.derivee(d[i - 1], tau, hs[i - 1]) * tau,
                   f"tang_{i}_{j}")
        pl += (A[i] - D[i - 1] - t[i] >= 0, f"troncon_{i}")
        pl += (t[i] >= lo, f"vmax_{i}")
        pl += (t[i] <= hi, f"vmin_{i}")
        pl += (A[i] >= q4.e[i - 1], f"arr_tot_{i}")
        pl += (A[i] <= q4.lmax[i - 1], f"arr_tard_{i}")
    for k in range(1, n):
        port = q4.to_id[k - 1]
        if escales_fixees:                                       # E4 : escale à sa durée publiée
            if d_pub[k] - a_pub[k] < s_min.get(port, 0.0) - EPS:
                raise ValueError(f"Escale publiée à {port} plus courte que sa durée minimale "
                                 f"({d_pub[k] - a_pub[k]:.2f} h < {s_min[port]:.2f} h)")
            pl += (D[k] - A[k] == d_pub[k] - a_pub[k], f"escale_fix_{k}")
        else:
            pl += (D[k] - A[k] >= s_min.get(port, 0.0), f"escale_min_{k}")
        pl += (D[k] >= d_pub[k] - delta[k], f"dep_tot_{k}")
        pl += (D[k] <= d_pub[k] + delta[k], f"dep_tard_{k}")
    pl += (D[0] == d_pub[0], "depart")
    mer_pub_h = sum(a_pub[i] - d_pub[i - 1] for i in range(1, n + 1))
    if escales_fixees:                                           # E4 : les 110 h de mer publiées
        pl += (pulp.lpSum(A[i] - D[i - 1] for i in range(1, n + 1))
               == (mer_pub_h if mer_totale_h is None else mer_totale_h), "mer_totale")

    pl.solve(pulp.HiGHS(msg=False))
    statut = pulp.LpStatus[pl.status]
    if statut != "Optimal":
        # Horaire impossible (par exemple durée minimale plus longue que la fenêtre) :
        # la Phase I et le certificat de Farkas disent quelles contraintes s'opposent
        # (src/models/infeasibility.py, fonction diagnostiquer, étape E5b).
        return ResultatAudit(statut, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), {}, [])

    Av = {k: A[k].value() for k in A}
    Dv = {k: D[k].value() for k in D}
    tv = {i: t[i].value() for i in t}
    utc = lambda x: (t0 + pd.Timedelta(hours=x)).strftime("%Y-%m-%dT%H:%MZ")

    # --- Horaire par port ---
    lignes = [{"seq": 0, "port_id": horaire.port_id[0], "arrivee_publiee": "", "arrivee_auditee": "",
               "depart_publie": utc(d_pub[0]), "depart_audite": utc(Dv[0]),
               "escale_publiee_h": None, "escale_auditee_h": None, "escale_min_h": None}]
    for k in range(1, n + 1):
        port = q4.to_id[k - 1]
        lignes.append({"seq": k, "port_id": port, "arrivee_publiee": utc(a_pub[k]), "arrivee_auditee": utc(Av[k]),
                       "depart_publie": utc(d_pub[k]) if k < n else "", "depart_audite": utc(Dv[k]) if k < n else "",
                       "escale_publiee_h": d_pub[k] - a_pub[k] if k < n else None,
                       "escale_auditee_h": Dv[k] - Av[k] if k < n else None,
                       "escale_min_h": s_min.get(port, 0.0) if k < n else None})
    tab_h = pd.DataFrame(lignes)

    # --- Tronçons : le carburant est recalculé par la formule exacte (pas par les tangentes) ---
    lignes = []
    for i in range(1, n + 1):
        tp = a_pub[i] - d_pub[i - 1]
        fp, fa = mc.troncon(d[i - 1], tp, hs[i - 1]), mc.troncon(d[i - 1], tv[i], hs[i - 1])
        lignes.append({"troncon": f"T{i}", "from_id": q4.from_id[i - 1], "to_id": q4.to_id[i - 1], "d_nm": d[i - 1],
                       "t_publie_h": tp, "t_audite_h": tv[i], "v_publiee_kn": d[i - 1] / tp,
                       "v_auditee_kn": d[i - 1] / tv[i], "carburant_publie_t": fp, "carburant_audite_t": fa,
                       "cout_usd_par_t": c[i - 1], "pente_t_par_h": mc.derivee(d[i - 1], tv[i], hs[i - 1]),
                       "attente_h": max(0.0, Av[i] - Dv[i - 1] - tv[i])})   # >= 0 ; arrondi du solveur retiré
    tab_t = pd.DataFrame(lignes)

    quai_pub = sum(q[k - 1] * (d_pub[k] - a_pub[k]) for k in range(1, n))
    quai_aud = sum(q[k - 1] * (Dv[k] - Av[k]) for k in range(1, n))
    mer_pub = float((tab_t.carburant_publie_t * tab_t.cout_usd_par_t).sum())
    mer_aud = float((tab_t.carburant_audite_t * tab_t.cout_usd_par_t).sum())
    totaux = {"carburant_mer_publie_t": float(tab_t.carburant_publie_t.sum()),
              "carburant_mer_audite_t": float(tab_t.carburant_audite_t.sum()),
              "cout_mer_publie_usd": mer_pub, "cout_mer_audite_usd": mer_aud,
              "cout_quai_publie_usd": quai_pub, "cout_quai_audite_usd": quai_aud,
              "cout_publie_usd": mer_pub + quai_pub, "cout_audite_usd": mer_aud + quai_aud,
              "gain_usd": mer_pub + quai_pub - mer_aud - quai_aud,
              "gain_pct": 100 * (1 - (mer_aud + quai_aud) / (mer_pub + quai_pub)),
              "objectif_pl_usd": pulp.value(pl.objective),          # avec tangentes : un peu en dessous
              "mer_publie_h": float(tab_t.t_publie_h.sum()), "mer_audite_h": float(tab_t.t_audite_h.sum()),
              "quai_publie_h": sum(d_pub[k] - a_pub[k] for k in range(1, n)),
              "quai_audite_h": sum(Dv[k] - Av[k] for k in range(1, n)),
              "variante": "110 h de mer fixées" if escales_fixees else "escales raccourcies (borne haute)"}
    if escales_fixees:
        # Dual de l'égalité « mer_totale » (problème min, 5.0 bis : pi se lit directement) :
        # coût d'une heure de mer de plus sur la boucle (arrivée à La Goulette une heure plus tard).
        totaux["dual_mer_totale_usd_par_h"] = pl.constraints["mer_totale"].pi

    # --- Variables duales (problème min : pi se lit directement, 5.0 bis) ---
    libelles = {"escale_min": "durée minimale d'escale", "escale_fix": "durée d'escale publiée (fixée)",
                "arr_tot": "arrivée au plus tôt",
                "arr_tard": "arrivée au plus tard", "dep_tot": "départ au plus tôt",
                "dep_tard": "départ au plus tard", "vmax": "vitesse maximale", "vmin": "vitesse minimale",
                "troncon": "enchaînement du tronçon"}
    lignes = []
    for nom, ct in pl.constraints.items():
        famille, _, indice = nom.rpartition("_")
        if famille not in libelles:
            continue
        k = int(indice)
        port = q4.to_id[k - 1]
        lignes.append({"contrainte": nom, "famille": famille, "libelle": libelles[famille], "seq": k,
                       "port_id": port, "ecart_h": abs(ct.slack), "dual_usd_par_h": ct.pi,
                       "sature": abs(ct.slack) < 1e-5})
    tab_d = pd.DataFrame(lignes)

    res = ResultatAudit(statut, tab_h, tab_t, tab_d, totaux, [])
    res.phrases = phrases_commandant(res, cfg)
    return res


# --------------------------------------------------------------------------- lecture des duals

def phrases_commandant(res: ResultatAudit, cfg: Config) -> list[str]:
    """Une phrase par escale, en langage de commandant, à partir des variables duales.

    Lecture (min) : dual de « durée minimale » (>= 0) = coût d'une heure d'escale imposée
    en plus ; dual de « arrivée au plus tard » (<= 0) = économie si l'on peut arriver une
    heure plus tard ; dual de « départ au plus tôt » (>= 0) = économie si l'on peut partir
    une heure plus tôt. Les montants sont provisoires (H) : paramètres de config.yaml.
    """
    du = res.duals
    phrases = []

    def montant(x):
        return f"{abs(x):,.0f} USD".replace(",", " ")

    def heures(x):
        return f"{x:.2f}".replace(".", ",") + " h"

    for r in res.horaire.itertuples():
        if r.seq == 0:
            continue
        nom = NOMS_PORTS.get(r.port_id, r.port_id)
        actifs = du[(du.seq == r.seq) & du.sature & (du.dual_usd_par_h.abs() > 1e-4)
                    & du.famille.isin(["escale_min", "escale_fix", "arr_tard", "arr_tot", "dep_tot", "dep_tard"])]
        d = {x.famille: x.dual_usd_par_h for x in actifs.itertuples()}
        morceaux = []
        if "escale_min" in d:
            morceaux.append(f"l'escale est à son plancher de {heures(r.escale_min_h)} (débarquement et embarquement) : "
                            f"chaque heure d'escale ajoutée ici coûte {montant(d['escale_min'])}")
        if "escale_fix" in d:
            sens = "coûterait" if d["escale_fix"] > 0 else "ferait gagner"
            morceaux.append(f"l'escale garde sa durée publiée ({heures(r.escale_publiee_h)}) : une heure de plus ici, "
                            f"la suite de l'horaire décalée d'autant, {sens} {montant(d['escale_fix'])}")
        if "arr_tard" in d:
            morceaux.append(f"on accoste à la dernière heure permise ({r.arrivee_auditee[11:]}) : le droit d'arriver "
                            f"une heure plus tard vaudrait {montant(d['arr_tard'])}")
        if "arr_tot" in d:
            morceaux.append(f"on accoste à la première heure permise ({r.arrivee_auditee[11:]}) : le droit d'arriver "
                            f"une heure plus tôt vaudrait {montant(d['arr_tot'])}")
        if "dep_tot" in d:
            morceaux.append(f"on largue à la première heure permise ({r.depart_audite[11:]}) : le droit de partir "
                            f"une heure plus tôt vaudrait {montant(d['dep_tot'])}")
        if "dep_tard" in d:
            morceaux.append(f"on largue à la dernière heure permise ({r.depart_audite[11:]}) : le droit de partir "
                            f"une heure plus tard vaudrait {montant(d['dep_tard'])}")
        if morceaux:
            phrases.append(f"{nom} : " + " ; ".join(morceaux) + " par croisière.")
        else:
            phrases.append(f"{nom} : de la marge, une heure de plus ou de moins ne change pas la facture (duals nuls).")
    if "dual_mer_totale_usd_par_h" in res.totaux:
        y = res.totaux["dual_mer_totale_usd_par_h"]
        phrases.append(f"Boucle : les 110 h de mer sont tenues ; une heure de mer de plus (retour à La Goulette une heure "
                       f"plus tard) {'ferait gagner' if y < 0 else 'coûterait'} {montant(y)} par croisière.")
    for x in du[(du.famille == "vmax") & du.sature & (du.dual_usd_par_h.abs() > 1e-4)].itertuples():
        phrases.append(f"Tronçon T{x.seq} : le navire est à sa vitesse maximale ; une heure de mer de plus "
                       f"vaudrait {montant(x.dual_usd_par_h)}.")
    return phrases


def audit_provisoire(cfg: Config | None = None, depart: str = "2026-06-04", delta_h: float | None = None):
    """Chaîne complète de l'étape E4a : Q-E (flot de Marseille) puis Q-C (audit de l'horaire)."""
    from src.models.berthing import duree_min_escale
    cfg = cfg or charger_config()
    flot = duree_min_escale(cfg)
    q4, horaire = entrees_provisoires(cfg, depart, delta_h)
    # Marseille : durée minimale issue du flot. Autres ports : même valeur (H, config.yaml).
    if cfg.v("escales.duree_min_autres_ports") == "comme_marseille":
        s_min = {p: flot["s_min_h"] for p in q4.to_id[:-1]}
    else:
        s_min = {p: float(cfg.v("escales.duree_min_autres_ports")) for p in q4.to_id[:-1]}
        s_min["FRMRS"] = flot["s_min_h"]
    return auditer_horaire(q4, horaire, cfg, s_min), flot, q4


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    pd.set_option("display.width", 200, "display.max_columns", 20, "display.float_format", "{:.2f}".format)
    res, flot, q4 = audit_provisoire()
    print("Q-C : audit de l'horaire publié (paramètres provisoires (H), config.yaml) ; heures en UTC")
    print(f"Durée minimale d'escale issue du flot de Marseille (Q-E) : {flot['s_min_h']:.2f} h\n")
    print(res.horaire.drop(columns="seq").to_string(index=False), "\n")
    print(res.troncons.drop(columns=["from_id", "to_id"]).to_string(index=False), "\n")
    T = res.totaux
    print(f"Publié : {T['carburant_mer_publie_t']:.1f} t en mer, {T['cout_publie_usd']:,.0f} USD "
          f"(dont quai {T['cout_quai_publie_usd']:,.0f})")
    print(f"Audité : {T['carburant_mer_audite_t']:.1f} t en mer, {T['cout_audite_usd']:,.0f} USD "
          f"(dont quai {T['cout_quai_audite_usd']:,.0f})")
    print(f"Gain : {T['gain_usd']:,.0f} USD par croisière ({T['gain_pct']:.1f} %)\n")
    print("Contraintes saturées et variables duales (USD par heure) :")
    sat = res.duals[res.duals.sature & (res.duals.dual_usd_par_h.abs() > 1e-4)]
    print(sat[["contrainte", "port_id", "libelle", "dual_usd_par_h"]].to_string(index=False), "\n")
    print("Lecture pour le commandant :")
    for p in res.phrases:
        print(" -", p)
    print("\nSensibilité à la demi-largeur de la fenêtre commerciale (H) :")
    for dl in (0.0, 0.5, 1.0, 2.0):
        r, _, _ = audit_provisoire(delta_h=dl)
        if r.statut != "Optimal":
            print(f"  delta = {dl:.1f} h : horaire impossible ({r.statut})")
        else:
            print(f"  delta = {dl:.1f} h : gain {r.totaux['gain_usd']:>9,.0f} USD ({r.totaux['gain_pct']:.1f} %), "
                  f"carburant en mer {r.totaux['carburant_mer_audite_t']:.1f} t")
