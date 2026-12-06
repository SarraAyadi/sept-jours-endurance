"""Horaire impossible : Phase I écrite à la main et certificat de Farkas (étape E5b).

Question : quand la météo rend l'horaire publié intenable, l'audit Q-C (schedule_audit.py)
répond seulement « Infeasible ». Ce module dit POURQUOI : il prouve l'infaisabilité par la
Phase I, puis en tire un certificat de Farkas, traduit en langage de commandant
(quelles fenêtres, quelles durées minimales et quelles vitesses sont incompatibles).

Lien avec le cours (partie 1 : Programmation Linéaire ; cours de C. Gonzales,
Cours_BigM_PhaseI_PhaseII_Farkas_Gonzales.md ; notes 3.4 et 3.7)
---------------------------------------------------------------------------
* Phase I. On écrit le système de l'audit sous forme d'égalités, avec des variables
  d'écart (e_i >= 0) et, là où l'écart ne donne pas de base réalisable évidente, une
  variable artificielle (a_i >= 0, coefficient w_i = +1 si b_i >= 0, -1 sinon) :
      somme_j a_ij x_j  +  s_i e_i  +  w_i a_i  =  b_i ,   x, e, a >= 0
  (s_i = +1 pour « <= », -1 pour « >= », pas d'écart pour « = »). On résout
      min  somme_i a_i .
  Proposition du cours : le système d'origine est réalisable si et seulement si ce
  minimum vaut 0. Optimum > 0  =>  horaire impossible.
  Remarque du cours reprise ici : si l'écart suffit (« <= » avec b_i >= 0, « >= » avec
  b_i <= 0), la variable artificielle est inutile et on ne la crée pas.
* Dualité (3.5). Le dual de la Phase I est  max b^T y  sous  y^T (colonnes de x et des
  écarts) <= 0  et  w_i y_i <= 1. À l'optimum, b^T y* = min somme a_i > 0.
* Lemme de Farkas (3.7, forme du cours) : « (A x >= 0 => c^T x >= 0)  <=>  il existe
  v >= 0 tel que v^T A = c^T ». On l'applique avec A := Abar^T (Abar = matrice des
  colonnes de x et des écarts), c := b, v := (x, e). L'énoncé 2 dit exactement « l'horaire
  est réalisable » (il existe (x, e) >= 0 tel que Abar (x, e) = b). Il est faux dès qu'on
  exhibe un vecteur y_c qui viole l'énoncé 1 :
      Abar^T y_c >= 0   et   b^T y_c < 0 .
  Ce vecteur est y_c = - y*. Le module le VÉRIFIE numériquement avec numpy, sans le
  solveur : le certificat se contrôle par un simple produit de matrices.
* Signe des duals (5.0 bis). HiGHS, appelé par PuLP, renvoie `constraint.pi` dans la
  convention de MINIMISATION, même pour un problème max. Conséquence, vérifiée par les
  tests : que la Phase I soit écrite « min somme a_i » ou, comme dans le cours,
  « max - somme a_i », HiGHS renvoie le MÊME pi, et y = pi. Le prix marginal « du cours »
  du problème max vaut -pi : c'est justement y_c, le vecteur du lemme de Farkas. Un autre
  solveur (CBC) renvoie le signe opposé sur le problème max. Pour ne dépendre d'aucune
  convention, le module oriente y par la dualité forte (b^T y = valeur de la Phase I > 0),
  puis la vérification numpy rejette tout vecteur de mauvais signe.

Lecture du certificat. On multiplie chaque contrainte i par y_i et on additionne : les
variables disparaissent et il reste « 0 >= manque », avec manque = b^T y > 0 (en heures
quand les multiplicateurs valent 1). Les contraintes de multiplicateur non nul forment
le « blocage » : elles ne peuvent pas être tenues ensemble.

Ce que le module ne fait pas : le certificat désigne UN blocage, pas forcément tous ;
la valeur de la Phase I n'est pas une recommandation (elle ne relâche que les
contraintes qui portent une variable artificielle).

Les tangentes du carburant (variables F_i de l'audit) sont laissées de côté : F_i n'est
borné que par en dessous, ces contraintes ne peuvent jamais rendre l'horaire impossible.
Les variables de temps sont >= 0, comme dans la forme du cours ; c'est sans effet (toutes
les heures comptées depuis le départ sont positives).

Étape E5d (17 novembre 2026) : quand le retour à La Goulette est impossible à l'heure
publiée, le navire attend à quai la première fenêtre sûre (option 1, real_field.attente_retour) ;
`diagnostiquer_attente` fixe le départ à cette heure et la Phase I dit si l'arrivée à La
Goulette tient encore dans sa fenêtre ; sinon, le certificat de Farkas donne le retard
minimal (le « manque »). Aucune formulation n'est modifiée.

Scénarios PROVISOIRES (H) de config.yaml (`infaisabilite.scenarios`) : contournement du
champ analytique `tempete_sicile` (Q-D, routing.py) et vitesse plafonnée par la mer.
En E5, on remplace le champ par ERA5-Ocean (tempête Harry) : un scénario dont le champ
s'appelle « reel:harry » lit la météo réelle (src/weather/real_field.py, étape E5c).

Utilisation : python -m src.models.infeasibility
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import pulp

from src.config import Config, charger_config
from src.models.fuel import ModeleCarburant
from src.models.schedule_audit import NOMS_PORTS, auditer_horaire, entrees_provisoires

TOL = 1e-6
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


# --------------------------------------------------------------------------- système linéaire

@dataclass
class Ligne:
    """Une contrainte linéaire : somme coef[var] x var  (<=, >=, =)  b."""
    nom: str
    coef: dict                 # {nom de variable : coefficient}
    sens: str                  # "<=", ">=" ou "="
    b: float
    famille: str = ""          # troncon, vmax, vmin, arr_tot, arr_tard, escale_min, dep_tot, dep_tard, depart
    seq: int = 0               # rang du port ou du tronçon
    texte: str = ""            # la contrainte en langage de commandant


def fmt_h(x: float) -> str:
    """Durée en heures, à la française : 1,28 h."""
    return f"{x:.2f}".replace(".", ",") + " h"


def fmt_n(x: float, nd: int = 1) -> str:
    """Nombre à la française : 260,5."""
    return f"{x:.{nd}f}".replace(".", ",")


def fmt_utc(t0: pd.Timestamp, h: float) -> str:
    """Heure UTC lisible : « vendredi 5 juin, 08:00 UTC »."""
    ts = t0 + pd.Timedelta(hours=h)
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
            "octobre", "novembre", "décembre"][ts.month - 1]
    return f"{JOURS[ts.weekday()]} {ts.day} {mois}, {ts:%H:%M} UTC"


def contraintes_audit(q4: pd.DataFrame, horaire: pd.DataFrame, cfg: Config, s_min: dict | None = None,
                      v_max_troncon: dict | None = None, delta_depart: dict | None = None):
    """Les contraintes de l'audit Q-C (schedule_audit.py), sans l'objectif ni les tangentes.

    Mêmes noms de contraintes que dans l'audit. v_max_troncon : {rang du tronçon : vitesse
    maximale en noeuds} (mer forte) ; delta_depart : {port : demi-largeur de la fenêtre de
    départ en h}, par défaut celle de la fenêtre d'arrivée de Q4, comme dans l'audit.
    Renvoie (liste des variables, liste des Ligne).
    """
    q4 = q4.sort_values("seq").reset_index(drop=True)
    horaire = horaire.sort_values("seq").reset_index(drop=True)
    n = len(q4)
    mc = ModeleCarburant.depuis_config(cfg)
    s_min, v_max_troncon, delta_depart = s_min or {}, v_max_troncon or {}, delta_depart or {}
    t0 = horaire.depart_utc[0]
    h = lambda ts: (ts - t0).total_seconds() / 3600
    d_pub = [h(horaire.depart_utc[k]) for k in range(n)]
    nom = lambda p: NOMS_PORTS.get(p, p)

    variables = ["D_0"]
    for i in range(1, n + 1):
        variables += [f"t_{i}", f"A_{i}"] + ([f"D_{i}"] if i < n else [])
    lignes = [Ligne("depart", {"D_0": 1.0}, "=", d_pub[0], "depart", 0,
                    f"départ de {nom(horaire.port_id[0])} fixé au {fmt_utc(t0, d_pub[0])}")]
    for i in range(1, n + 1):
        r = q4.iloc[i - 1]
        a, b = nom(r.from_id), nom(r.to_id)
        vmax = float(v_max_troncon.get(i, mc.v_max))
        lo, hi = r.d / vmax, r.d / mc.v_min
        lignes += [
            Ligne(f"troncon_{i}", {f"A_{i}": 1.0, f"D_{i - 1}": -1.0, f"t_{i}": -1.0}, ">=", 0.0, "troncon", i,
                  f"on n'arrive pas à {b} avant d'avoir quitté {a} et fait la traversée"),
            Ligne(f"vmax_{i}", {f"t_{i}": 1.0}, ">=", lo, "vmax", i,
                  f"tronçon T{i} {a} → {b} : {fmt_n(r.d)} milles à {fmt_n(vmax)} noeuds au plus, soit au moins "
                  f"{fmt_h(lo)} de mer"),
            Ligne(f"vmin_{i}", {f"t_{i}": 1.0}, "<=", hi, "vmin", i,
                  f"tronçon T{i} {a} → {b} : au plus {fmt_h(hi)} de mer (vitesse minimale)"),
            Ligne(f"arr_tot_{i}", {f"A_{i}": 1.0}, ">=", float(r.e), "arr_tot", i,
                  f"arrivée à {b} au plus tôt le {fmt_utc(t0, r.e)}"),
            Ligne(f"arr_tard_{i}", {f"A_{i}": 1.0}, "<=", float(r.lmax), "arr_tard", i,
                  f"arrivée à {b} au plus tard le {fmt_utc(t0, r.lmax)}"),
        ]
    for k in range(1, n):
        port = q4.to_id[k - 1]
        delta = float(delta_depart.get(port, (q4.lmax[k - 1] - q4.e[k - 1]) / 2))
        s = float(s_min.get(port, 0.0))
        lignes += [
            Ligne(f"escale_min_{k}", {f"D_{k}": 1.0, f"A_{k}": -1.0}, ">=", s, "escale_min", k,
                  f"escale de {nom(port)} d'au moins {fmt_h(s)} (débarquement et embarquement, flot Q-E)"),
            Ligne(f"dep_tot_{k}", {f"D_{k}": 1.0}, ">=", d_pub[k] - delta, "dep_tot", k,
                  f"départ de {nom(port)} au plus tôt le {fmt_utc(t0, d_pub[k] - delta)}"),
            Ligne(f"dep_tard_{k}", {f"D_{k}": 1.0}, "<=", d_pub[k] + delta, "dep_tard", k,
                  f"départ de {nom(port)} au plus tard le {fmt_utc(t0, d_pub[k] + delta)}"),
        ]
    return variables, lignes


# --------------------------------------------------------------------------- Phase I

@dataclass
class ResultatPhase1:
    valeur: float                      # min somme des variables artificielles (0 = réalisable)
    faisable: bool
    x: dict                            # valeurs des variables d'origine
    artificielles: dict                # {contrainte : valeur de sa variable artificielle} (non nulles)
    y: dict                            # variables duales, convention min : b^T y = valeur
    sens: str                          # "min" ou "max" (écriture utilisée)
    n_artificielles: int = 0
    signe_pi: float = 1.0              # +1 si y = pi du solveur, -1 s'il a fallu changer le signe


def _besoin_artificielle(l: Ligne) -> bool:
    """Remarque du cours : si l'écart donne une base réalisable évidente, pas d'artificielle."""
    return not ((l.sens == "<=" and l.b >= 0) or (l.sens == ">=" and l.b <= 0))


def phase1(variables: list, lignes: list, sens: str = "min", libres: bool = False,
           solveur=None) -> ResultatPhase1:
    """Phase I écrite à la main (cours de Gonzales) et résolue par HiGHS.

    sens="min" : min somme a_i. sens="max" : max - somme a_i, l'écriture du cours. Avec
    HiGHS, pi est le même dans les deux cas (convention de minimisation, 5.0 bis). y est
    orienté par la dualité forte : b^T y = valeur de la Phase I. `solveur` : HiGHS par défaut.
    libres=True : variables de signe quelconque (x = x' - x'', notes 3.2), comme dans l'audit ;
    sert au test d'irréductibilité (lever « départ fixé » = pouvoir partir plus tôt).
    """
    if sens not in ("min", "max"):
        raise ValueError("sens : 'min' ou 'max'")
    pl = pulp.LpProblem("phase_1", pulp.LpMinimize if sens == "min" else pulp.LpMaximize)
    x = {v: pulp.LpVariable(f"x_{v}", lowBound=None if libres else 0) for v in variables}
    art = {}
    for i, l in enumerate(lignes):
        expr = pulp.lpSum(c * x[v] for v, c in l.coef.items())
        if l.sens == "<=":
            expr += pulp.LpVariable(f"ecart_{i}", lowBound=0)            # variable d'écart
        elif l.sens == ">=":
            expr -= pulp.LpVariable(f"ecart_{i}", lowBound=0)            # variable d'excédent
        if _besoin_artificielle(l):
            art[l.nom] = pulp.LpVariable(f"art_{i}", lowBound=0)         # variable artificielle
            expr += (1.0 if l.b >= 0 else -1.0) * art[l.nom]
        pl += (expr == l.b, l.nom)
    somme = pulp.lpSum(art.values())
    pl.setObjective(somme if sens == "min" else -somme)
    pl.solve(solveur or pulp.HiGHS(msg=False))
    if pulp.LpStatus[pl.status] != "Optimal":                             # ne doit jamais arriver
        raise RuntimeError(f"Phase I non résolue : {pulp.LpStatus[pl.status]}")
    valeur = sum(a.value() or 0.0 for a in art.values())
    pi = {nom: ct.pi or 0.0 for nom, ct in pl.constraints.items()}
    b_pi = sum(l.b * pi[l.nom] for l in lignes)
    signe = -1.0 if (valeur > TOL and b_pi < 0) else 1.0                  # dualité forte : b^T y = valeur > 0
    y = {nom: signe * v for nom, v in pi.items()}
    return ResultatPhase1(valeur, valeur <= TOL, {v: x[v].value() or 0.0 for v in variables},
                          {n: a.value() for n, a in art.items() if (a.value() or 0.0) > TOL}, y, sens, len(art),
                          signe)


# --------------------------------------------------------------------------- certificat de Farkas

@dataclass
class Certificat:
    valide: bool                       # les deux conditions de la forme du cours sont vérifiées
    manque: float                      # b^T y (> 0) : le « 0 >= manque » obtenu en sommant les contraintes
    min_At_yc: float                   # plus petite composante de Abar^T y_c (doit être >= 0)
    b_yc: float                        # b^T y_c (doit être < 0)
    multiplicateurs: dict              # {contrainte : y_i}, contraintes du blocage seulement
    blocage: list = field(default_factory=list)      # les Ligne du blocage
    irreductible: bool | None = None   # retirer une seule contrainte du blocage le rend réalisable ?


def matrice_standard(variables: list, lignes: list):
    """Abar (colonnes des variables puis des écarts) et b, pour la vérification avec numpy."""
    m, n = len(lignes), len(variables)
    ecarts = [i for i, l in enumerate(lignes) if l.sens != "="]
    A = np.zeros((m, n + len(ecarts)))
    col = {v: j for j, v in enumerate(variables)}
    for i, l in enumerate(lignes):
        for v, c in l.coef.items():
            A[i, col[v]] = c
    for j, i in enumerate(ecarts):
        A[i, n + j] = 1.0 if lignes[i].sens == "<=" else -1.0
    return A, np.array([l.b for l in lignes])


def certificat_farkas(variables: list, lignes: list, y: dict, tol: float = 1e-7,
                      irreductible: bool = True) -> Certificat:
    """Vérifie le certificat dans la forme du cours : Abar^T y_c >= 0 et b^T y_c < 0, y_c = -y.

    La vérification n'utilise que numpy : elle ne fait pas confiance au solveur.
    """
    A, b = matrice_standard(variables, lignes)
    yv = np.array([y.get(l.nom, 0.0) for l in lignes])
    yc = -yv                                                # vecteur de l'énoncé 1 du lemme de Farkas
    at_yc, b_yc = A.T @ yc, float(b @ yc)
    echelle = max(1.0, float(np.abs(yv).max()))
    valide = bool(at_yc.min() >= -tol * echelle and b_yc < -tol * echelle)
    mult = {l.nom: float(yv[i]) for i, l in enumerate(lignes) if abs(yv[i]) > tol * echelle}
    blocage = [l for l in lignes if l.nom in mult]
    cert = Certificat(valide, -b_yc, float(at_yc.min()), b_yc, mult, blocage)
    if valide and irreductible:
        cert.irreductible = est_irreductible(variables, blocage)
    return cert


def est_irreductible(variables: list, blocage: list) -> bool:
    """Le blocage seul est impossible, et il devient réalisable dès qu'on lui retire une contrainte.

    Variables de signe quelconque, comme dans l'audit : sinon « départ fixé » ne pourrait
    jamais être levé (une heure comptée depuis le départ publié resterait >= 0).
    """
    if phase1(variables, blocage, libres=True).faisable:
        return False
    return all(phase1(variables, [l for l in blocage if l is not r], libres=True).faisable for r in blocage)


# --------------------------------------------------------------------------- lecture

LIBELLES_LEVIER = {
    "depart": "partir plus tôt",
    "vmax": "aller plus vite sur ce tronçon (ou raccourcir la route)",
    "arr_tard": "accepter d'arriver plus tard",
    "arr_tot": "accepter d'arriver plus tôt",
    "escale_min": "raccourcir l'escale (moins de passagers à terre)",
    "dep_tard": "accepter de partir plus tard",
    "dep_tot": "accepter de partir plus tôt",
    "vmin": "aller moins vite sur ce tronçon",
}


def phrases_commandant(cert: Certificat, p1: ResultatPhase1) -> list[str]:
    """Le certificat en langage de commandant : les exigences incompatibles et les leviers."""
    if p1.faisable:
        return ["Horaire tenable : la Phase I vaut 0, aucune exigence n'est à lever."]
    if not cert.valide:
        return ["Horaire impossible (Phase I > 0), mais le certificat n'a pas pu être vérifié."]
    exigences = [l for l in cert.blocage if l.famille != "troncon"]
    phrases = [f"Horaire impossible : ces {len(exigences)} exigences ne peuvent pas être tenues ensemble."]
    for l in exigences:
        phrases.append(f"  - {l.texte}")
    y_max = max(abs(v) for v in cert.multiplicateurs.values())
    phrases.append(f"Mises bout à bout, il manque {fmt_h(cert.manque / y_max)} "
                   f"(en additionnant les contraintes, les heures s'éliminent et il reste "
                   f"« 0 >= {fmt_h(cert.manque / y_max)} »).")
    if cert.irreductible:
        phrases.append("Chacune compte : il suffit d'en lever UNE pour que l'horaire redevienne possible.")
        for l in exigences:
            besoin = cert.manque / abs(cert.multiplicateurs[l.nom])
            phrases.append(f"  - {LIBELLES_LEVIER.get(l.famille, l.famille)} : au moins {fmt_h(besoin)} "
                           f"({l.nom})")
    elif cert.irreductible is False:
        phrases.append("Le blocage contient des exigences en trop : en lever une seule ne suffit pas toujours.")
    return phrases


def diagnostiquer(q4, horaire, cfg, s_min=None, v_max_troncon=None, delta_depart=None, sens: str = "min"):
    """Chaîne complète : contraintes de l'audit, Phase I, certificat, phrases."""
    variables, lignes = contraintes_audit(q4, horaire, cfg, s_min, v_max_troncon, delta_depart)
    p1 = phase1(variables, lignes, sens)
    cert = None if p1.faisable else certificat_farkas(variables, lignes, p1.y)
    return p1, cert, (phrases_commandant(cert, p1) if cert else phrases_commandant(None, p1)), lignes


# --------------------------------------------------------------------------- scénarios (H)

class AucuneRouteSure(ValueError):
    """Q-D ne trouve aucune route sûre sur le tronçon : l'audit (et donc la Phase I) ne s'applique pas."""


@dataclass
class Scenario:
    nom: str
    q4: pd.DataFrame
    horaire: pd.DataFrame
    s_min: dict
    v_max_troncon: dict
    delta_depart: dict
    detour_nm: float = 0.0
    description: str = ""


def detour_grille(cfg: Config, champ: str, depart: str, arrivee: str, G=None,
                  heure_depart_h: float = 0.0) -> dict:
    """Allongement de la route sûre de Q-D (Dijkstra) par rapport à la mer calme, sur la grille.

    Les deux distances sont prises sur la même grille : son biais (00.13) s'élimine. Renvoie
    aussi le Hs moyen le long de la route sûre (pondéré par la distance).
    """
    from src.models import routing as ro
    G = G if G is not None else ro.charger_grille()
    calme = ro.route(G, ro.champ_provisoire(G, cfg, "calme"), cfg, depart, arrivee)
    # champ analytique (H) ou météo réelle (« reel:harry », E5c) à l'heure de passage sur ce tronçon
    ch = ro.champ_scenario(G, cfg, champ, depart, heure_depart_h, arrivee)
    sure = ro.route(G, ch, cfg, depart, arrivee)
    if sure.statut != "ok":
        return {"statut": "aucune_route", "detour_nm": float("nan"), "hs_moy_m": float("nan")}
    H = ro.valuer(G, ch, cfg)
    aretes = [H[a][b] for a, b in zip(sure.chemin, sure.chemin[1:])]
    hs_moy = sum(e["hs_moy"] * e["distance_nm"] for e in aretes) / sum(e["distance_nm"] for e in aretes)
    return {"statut": "ok", "detour_nm": sure.distance_nm - calme.distance_nm, "hs_moy_m": hs_moy,
            "hs_pire_m": sure.hs_pire_m, "distance_sure_nm": sure.distance_nm,
            "distance_calme_nm": calme.distance_nm}


def construire_scenario(cfg: Config, nom: str, depart: str = "2026-06-04", G=None,
                        v_max_kn: float | None = "config") -> Scenario:
    """Scénario (H) de config.yaml : horaire publié + contournement de Q-D + vitesse plafonnée.

    `v_max_kn` remplace la vitesse du scénario (recherche du seuil) ; None = vitesse du navire.
    """
    from src.models.berthing import duree_min_escale
    sc = cfg.v("infaisabilite.scenarios")[nom]
    q4, horaire = entrees_provisoires(cfg, depart)
    flot = duree_min_escale(cfg)
    s_min = {p: flot["s_min_h"] for p in q4.to_id[:-1]}          # même règle (H) que l'audit de E4a
    v_max_troncon, delta_depart, detour = {}, {}, 0.0
    if sc.get("champ"):
        dep, arr = sc["troncon"]
        i = int(q4.index[(q4.from_id == dep) & (q4.to_id == arr)][0])
        if sc.get("attente_h"):
            # E5d, option 1 : le navire attend à quai à `dep` la première fenêtre sûre (real_field.attente_retour).
            # Le départ publié est retardé de l'attente et FIXÉ à cette heure (fenêtre de départ de demi-largeur
            # nulle) : partir plus tôt est exclu, la mer n'est pas sûre avant. La formulation de l'audit ne change
            # pas : seules les données (heure de départ publiée, fenêtre) changent.
            horaire = horaire.copy()
            horaire.loc[i, "depart_utc"] = horaire.depart_utc[i] + pd.Timedelta(hours=float(sc["attente_h"]))
            delta_depart[dep] = 0.0
        h_dep = (horaire.depart_utc[i] - horaire.depart_utc[0]).total_seconds() / 3600   # départ (publié) du tronçon
        info = detour_grille(cfg, sc["champ"], dep, arr, G, h_dep)
        if info["statut"] != "ok":
            suite = ("le retour est impossible à cette heure : attendre la première fenêtre sûre "
                     "(option 1, real_field.attente_retour)" if arr == "TNLGN" else
                     "c'est un cas pour Q-B (port fermé), pas pour l'audit")
            raise AucuneRouteSure(f"Aucune route sûre de {dep} à {arr} dans le champ {sc['champ']} : {suite}")
        detour = info["detour_nm"]
        q4.loc[i, "d"] = round(q4.d[i] + detour, 1)
        q4.loc[i, "hs"] = round(info["hs_moy_m"], 2)
        v = sc.get("v_max_kn") if v_max_kn == "config" else v_max_kn
        if v is not None:
            v_max_troncon[i + 1] = float(v)
        if sc.get("delta_arrivee_h") is not None:               # retard toléré à l'arrivée, départ inchangé
            a_pub = (q4.e[i] + q4.lmax[i]) / 2
            delta_depart[arr] = (q4.lmax[i] - q4.e[i]) / 2
            q4.loc[i, "e"], q4.loc[i, "lmax"] = a_pub - sc["delta_arrivee_h"], a_pub + sc["delta_arrivee_h"]
    return Scenario(nom, q4, horaire, s_min, v_max_troncon, delta_depart, detour, sc.get("description", ""))


def diagnostiquer_scenario(cfg: Config, nom: str, G=None, v_max_kn="config", sens: str = "min"):
    sc = construire_scenario(cfg, nom, G=G, v_max_kn=v_max_kn)
    return (sc,) + diagnostiquer(sc.q4, sc.horaire, cfg, sc.s_min, sc.v_max_troncon, sc.delta_depart, sens)


def seuil_vitesse(cfg: Config, nom: str, G=None, precision: float = 0.005) -> float | None:
    """Plus petite vitesse maximale (noeuds) sur le tronçon touché qui garde l'horaire tenable.

    Dichotomie sur la valeur de la Phase I. None si l'horaire est impossible même à la
    vitesse maximale du navire. C'est le résultat robuste : la vitesse du scénario est (H).
    """
    haut = cfg.v("navire.v_max_kn")
    bas = cfg.v("navire.v_min_kn")
    faisable = lambda v: diagnostiquer_scenario(cfg, nom, G, v)[1].faisable
    if not faisable(haut):
        return None
    if faisable(bas):
        return bas
    while haut - bas > precision:
        milieu = (haut + bas) / 2
        haut, bas = (milieu, bas) if faisable(milieu) else (haut, milieu)
    return haut


# --------------------------------------------------------------------------- exemple jouet (annexe)

def exemple_jouet():
    """Exemple à 3 contraintes, résolu à la main dans docs/annexe_phase1_farkas.md.

    A = heure d'arrivée, D = heure de départ (heures depuis l'appareillage), A, D >= 0 :
        (1) A >= 16        traversée d'au moins 16 h (mer forte)
        (2) D - A >= 7     escale d'au moins 7 h
        (3) D <= 22        départ au plus tard à la 22e heure
    (1) + (2) donnent D >= 23, contre (3) : impossible, il manque 1 h.
    Résultat à la main : Phase I = 1 ; y = (1, 1, -1) ; certificat du cours y_c = (-1, -1, 1).
    """
    variables = ["A", "D"]
    lignes = [Ligne("mer", {"A": 1.0}, ">=", 16.0, "vmax", 1, "traversée d'au moins 16 h"),
              Ligne("escale", {"D": 1.0, "A": -1.0}, ">=", 7.0, "escale_min", 1, "escale d'au moins 7 h"),
              Ligne("depart_tard", {"D": 1.0}, "<=", 22.0, "dep_tard", 1, "départ au plus tard à la 22e heure")]
    return variables, lignes


# --------------------------------------------------------------------------- démonstration

def _afficher(titre: str, p1: ResultatPhase1, cert, phrases: list):
    print(f"\n{titre}")
    print(f"  Phase I : min somme des variables artificielles = {p1.valeur:.4f} "
          f"({p1.n_artificielles} variables artificielles) -> {'réalisable' if p1.faisable else 'IMPOSSIBLE'}")
    if cert:
        print(f"  Certificat de Farkas (forme du cours) : min(Abar^T y_c) = {cert.min_At_yc:+.1e} >= 0 ; "
              f"b^T y_c = {cert.b_yc:+.4f} < 0 ; vérifié : {cert.valide} ; irréductible : {cert.irreductible}")
        print("  Multiplicateurs y : " + ", ".join(f"{k} {v:+.2f}" for k, v in cert.multiplicateurs.items()))
    for p in phrases:
        print("  " + p)


def diagnostiquer_attente(cfg: Config, G, nom: str, dep: str, arr: str, attente_h: float,
                          v_max_kn: float | None = None):
    """Phase I sur l'horaire publié dont le départ de `dep` est retardé de `attente_h` (E5d, option 1).

    Question : après l'attente à quai, l'arrivée à La Goulette tient-elle encore dans sa
    fenêtre (heure publiée ± 1 h, H) ? Le départ de `dep` est fixé à la première heure sûre ;
    la route est celle de Q-D (Dijkstra) dans la météo réelle à cette heure. Si la Phase I
    vaut 0, le navire rattrape l'attente en mer ; sinon, le certificat de Farkas (cours de
    Gonzales, 3.4 et 3.7) désigne les exigences incompatibles, et le « manque » est le retard
    minimal au-delà de la fenêtre. Aucune formulation n'est modifiée : seules les données
    du scénario (heure de départ, fenêtre de départ nulle) changent.
    Renvoie (scénario, Phase I, certificat ou None, phrases).
    """
    from src.weather import real_field as rf
    cfg2, cle = rf.scenario_infaisabilite(cfg, nom, (dep, arr), v_max_kn=v_max_kn, attente_h=attente_h)
    sc, p1, cert, phrases, _ = diagnostiquer_scenario(cfg2, cle, G)
    return sc, p1, cert, phrases


def retard_minimal_h(cert, p1, delta_h: float) -> float:
    """Retard minimal à l'arrivée par rapport à l'heure publiée : tolérance + manque du certificat (0 si tenable).

    Lecture du certificat de Farkas (cours de Gonzales, 3.7) : en additionnant les contraintes du
    blocage (départ fixé, traversée, vitesse maximale, arrivée au plus tard), il reste
    « 0 >= manque » ; il faut donc décaler l'arrivée au plus tard d'au moins ce manque.
    """
    if p1.faisable:
        return 0.0
    y_max = max(abs(v) for v in cert.multiplicateurs.values())
    return delta_h + cert.manque / y_max


def rejouer(cfg: Config, G, nom: str) -> int:
    """Phase I et Farkas sur la météo réelle (étape E5c) : chaque tronçon publié, un par un.

    Pour chaque tronçon : route sûre de Q-D dans la météo réelle à l'heure de passage, puis
    l'horaire est testé sans plafond de vitesse et avec le plafond (H) de mer forte.
    E5d : si aucune route sûre ne mène à La Goulette (retour impossible à l'heure publiée),
    on cherche la première fenêtre sûre (attente à quai, option 1), puis la Phase I dit si
    l'arrivée à La Goulette tient encore dans sa fenêtre (certificat de Farkas sinon).
    """
    from src.weather import real_field as rf
    v_forte = cfg.v("multiobjectif.situation")["v_max_kn"]
    q4, _ = entrees_provisoires(cfg)
    print(f"Rejeu « {nom} » (ERA5-Ocean sur la grille) : horaire publié rejoué, heures en UTC.")
    for dep, arr in zip(q4.from_id, q4.to_id):
        for v in (None, v_forte):
            cfg2, cle = rf.scenario_infaisabilite(cfg, nom, (dep, arr), v_max_kn=v)
            try:
                sc, p1, cert, phrases, _ = diagnostiquer_scenario(cfg2, cle, G)
            except (rf.MeteoAbsente, rf.HorsPeriode) as e:
                print(e)
                return 1
            except AucuneRouteSure as e:
                print(f"\n{dep} -> {arr} : {e}")
                if arr == rf.PORT_ATTACHE:                # E5d : retour impossible, attendre (option 1)
                    try:
                        _rejouer_attente(cfg, G, nom, dep, arr, v_forte)
                    except (rf.MeteoAbsente, rf.HorsPeriode) as e2:
                        print(e2)
                        return 1
                break
            except ValueError as e:                      # autre donnée inutilisable : message, tronçon suivant
                print(f"\n{dep} -> {arr} : {e}")
                break
            if v is None and sc.detour_nm < 0.05:
                print(f"\n{dep} -> {arr} : route directe sûre, aucun contournement ; horaire inchangé.")
                break
            _afficher(f"{dep} -> {arr} : contournement +{sc.detour_nm:.1f} milles ; "
                      + ("vitesse du navire" if v is None else f"plafond de {v:.0f} noeuds (H)"), p1, cert, phrases)
    return 0


def _rejouer_attente(cfg: Config, G, nom: str, dep: str, arr: str, v_forte: float):
    """Attente à quai (option 1), puis Phase I sur l'arrivée à La Goulette, sans plafond puis avec plafond (H)."""
    from src.weather import real_field as rf
    att = rf.attente_retour(G, cfg, nom, origine=dep)
    print("  " + att.message)
    if att.statut != "attente":
        return att
    print("  (Phrases de la Phase I : dates de l'horaire publié du 4 juin 2026, rejoué tel quel (H) ; seules les "
          "heures depuis l'appareillage comptent. Dates du rejeu : lignes du titre et de la conclusion.)")
    delta = cfg.v("escales.delta_fenetre_h")
    for v in (None, v_forte):
        sc, p1, cert, phrases = diagnostiquer_attente(cfg, G, nom, dep, arr, att.attente_h, v)
        _afficher(f"{dep} -> {arr} après {att.attente_h:.0f} h d'attente à quai (départ fixé au "
                  f"{rf.fmt_utc(att.utc(att.depart_h))}) ; route +{sc.detour_nm:.1f} milles par rapport à "
                  f"la mer calme ; " + ("vitesse du navire" if v is None else f"plafond de {v:.0f} noeuds (H)"),
                  p1, cert, phrases)
        a_pub = att.arrivee_publiee_h
        if p1.faisable:
            print(f"  Arrivée à {NOMS_PORTS.get(arr, arr)} tenue dans sa fenêtre (± {fmt_h(delta)}) : "
                  "le navire rattrape l'attente en mer.")
        elif cert is not None and cert.valide:
            r = retard_minimal_h(cert, p1, delta)
            vitesse = ("le navire est déjà à sa vitesse maximale" if v is None else
                       f"aller plus vite dépend de la mer (plafond de {fmt_n(v, 0)} noeuds, H)")
            print(f"  Partir plus tôt est exclu : avant cette heure, aucune route sûre (Q-D) ; {vitesse}. Arrivée à "
                  f"{NOMS_PORTS.get(arr, arr)} au plus tôt le {rf.fmt_utc(att.utc(a_pub + r))}, "
                  f"soit {fmt_h(r)} après l'heure publiée.")
    return att


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Horaire impossible : Phase I et certificat de Farkas (E5b).")
    ap.add_argument("--rejeu", help="météo réelle : « harry » ou une date de départ AAAA-MM-JJ (étape E5c)")
    a = ap.parse_args(argv)
    cfg = charger_config()
    from src.models import routing as ro
    G = ro.charger_grille()
    if a.rejeu:
        return rejouer(cfg, G, a.rejeu)
    print("E5b : horaire impossible, Phase I et certificat de Farkas. Scénarios PROVISOIRES (H) ; heures en UTC.")

    v, l = exemple_jouet()
    p1 = phase1(v, l)
    _afficher("Exemple jouet (annexe du rapport) : A >= 16 ; D - A >= 7 ; D <= 22", p1,
              certificat_farkas(v, l, p1.y), [])

    q4b, hor = entrees_provisoires(cfg)
    from src.models.berthing import duree_min_escale
    s = duree_min_escale(cfg)["s_min_h"]
    p1, cert, phrases, _ = diagnostiquer(q4b, hor, cfg, {p: s for p in q4b.to_id[:-1]})
    _afficher("Contrôle : horaire publié de E4a (fenêtre de ± 1 h)", p1, cert, phrases)

    for nom in cfg.v("infaisabilite.scenarios"):
        sc, p1, cert, phrases, _ = diagnostiquer_scenario(cfg, nom, G)
        vm = ", ".join(f"T{i} plafonné à {x:.0f} noeuds" for i, x in sc.v_max_troncon.items()) or "vitesse du navire"
        _afficher(f"Scénario « {nom} » (H) : {sc.description} [contournement +{sc.detour_nm:.1f} milles ; {vm}]",
                  p1, cert, phrases)
        seuil = seuil_vitesse(cfg, nom, G)
        print("  Seuil : horaire tenable " + ("jamais, même à la vitesse maximale du navire." if seuil is None else
              f"dès que le navire peut tenir {fmt_n(seuil)} noeuds sur le tronçon touché."))
        if p1.faisable:
            a = auditer_horaire(sc.q4, sc.horaire, cfg, sc.s_min, v_max_troncon=sc.v_max_troncon,
                                delta_depart=sc.delta_depart)
            print(f"  Audit Q-C de ce scénario : {a.statut} ; {a.totaux['carburant_mer_audite_t']:.1f} t en mer ; "
                  f"{a.totaux['cout_audite_usd']:,.0f} USD".replace(",", " "))


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    import sys
    sys.exit(main())
