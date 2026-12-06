"""Étape E5c : de la météo réelle (ERA5-Ocean sur la grille) au champ {noeud : Hs} de Q-D.

Entrée : data/weather/grille/<periode>.parquet, écrit par src/data/fetch_grid.py (Hs heure
par heure, en temps universel coordonné, UTC, sur les noeuds de mer de la grille).
Sortie : un dictionnaire {identifiant de noeud : Hs en m}, exactement le format attendu par
src/models/routing.py. Les modèles ne changent pas.

Trois décisions de Sarra (16 novembre 2026), toutes dans config.yaml (section `rejeu`)
-----------------------------------------------------------------------------------
1. Départ rejoué pour la tempête Harry : jeudi 15 janvier 2026 (rejeu « harry »).
   L'horaire publié de l'été 2026 est rejoué tel quel, en heures comptées depuis
   l'appareillage (17:00 UTC) : c'est une hypothèse (H), la boucle n'existe pas en hiver.
2. Hs d'un noeud quand la météo change pendant la traversée, SANS graphe espace-temps
   (00.5) : mode « passage ». Le noeud reçoit le Hs de l'heure où le navire y passerait :
       heure de passage = départ du tronçon + (distance par mer calme depuis le port de
       départ, sur la grille) / vitesse de planification,
   et on prend le maximum sur plus ou moins `marge_h` heures (3 h, H) autour de cette
   heure, pour couvrir un retard ou un détour. On obtient UN champ figé par tronçon :
   Dijkstra s'applique sans modification. Deux autres modes pour la sensibilité :
   « pire » (maximum sur toute la traversée) et « depart » (instantané au départ).
3. Ports fermés F transmis à Q-B : un port est fermé si AUCUNE ROUTE SÛRE (Hs <= Hs_max)
   n'y mène depuis l'escale précédente, dans le champ de son créneau. Chaque escale
   candidate de Q-B (escale prévue ou port de substitution) a son créneau : F se calcule
   donc créneau par créneau. Les fermetures réelles de janvier 2026 (presse) sont
   affichées à côté, pour comparer ; elles n'entrent pas dans F.

Noms de champ : « reel:harry » ou « reel:AAAA-MM-JJ » (date de départ d'une semaine
téléchargée par fetch_grid --semaine). routing.champ_scenario les reconnaît.

Étape E5d (17 novembre 2026)
----------------------------
4. Jamais de valeur hors de la période téléchargée. Avant E5d, une heure de passage
   au-delà de la dernière heure du fichier était ramenée, sans le dire, à cette dernière
   heure. Désormais, si la fenêtre d'un seul noeud sort de la période, le champ n'est pas
   calculé : exception HorsPeriode, avec les dates nécessaires et la commande à lancer.
   Une fenêtre entièrement vide (Hs manquant) donne aussi une erreur claire.
5. Retour à La Goulette impossible (décision de Sarra : option 1). La Goulette, port
   d'attache, n'est pas une variable de la PLNE de Q-B : si aucune route sûre ne relie la
   dernière escale à La Goulette à l'heure publiée, le navire ATTEND À QUAI et part à la
   première heure où Dijkstra trouve une route sûre (fonction attente_retour). Même
   Dijkstra, même champ en mode « passage », reconstruit pour chaque heure de départ
   essayée : pas de graphe espace-temps (00.5). Pas et horizon (H) : config.yaml,
   rejeu.attente_retour. L'alerte « retour impossible à l'heure publiée » reste affichée.
6. Vérification a posteriori (choix B de Sarra, 17 novembre 2026). Le mode « passage »
   estime l'heure de passage par la distance PAR MER CALME ; la marge de ± 3 h couvre
   environ 54 milles de détour. Les routes réelles de 2005 et 2003 font 225 et 245 milles
   de détour : la fin de la route était lue 10 à 13 h trop tôt. Chaque route trouvée par
   attente_retour est donc vérifiée à ses VRAIES heures de passage (distance cumulée le long
   de la route, même vitesse, même marge) : si une cellule dépasse Hs_max à l'heure où le
   navire y passe, ce départ est refusé et l'heure suivante est essayée (verifier_route).
   Même règle, mieux appliquée ; aucun modèle changé, pas de graphe espace-temps.

Lien avec le cours (partie 2) : les distances par mer calme viennent de Dijkstra (plus
court chemin, longueurs >= 0) ; l'accessibilité d'un port est une question de connexité
(parcours du graphe privé de ses arêtes dangereuses). L'attente répète le même plus court
chemin (Dijkstra) pour des heures de départ successives.

Utilisation : python -m src.weather.real_field --rejeu harry
              python -m src.weather.real_field --rejeu 2005-01-13
"""
from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd

from src.config import RACINE, Config, charger_config
from src.models import routing as ro

PREFIXE = "reel:"
PORT_ATTACHE = "TNLGN"               # La Goulette : départ et retour de la boucle (call_selection.PORT_ATTACHE)
DOSSIER_RACINE = RACINE              # racine du dépôt où lire data/ (remplacée dans les tests)
_CACHE_METEO: dict = {}


class MeteoAbsente(FileNotFoundError):
    """Le fichier de la période n'a pas encore été téléchargé."""


class HorsPeriode(ValueError):
    """La météo demandée sort de la période téléchargée : aucune valeur n'est inventée (E5d)."""


def commande_fetch(periode: str) -> str:
    """Commande qui télécharge la période : « --harry » ou « --semaine AAAA-MM-JJ »."""
    return "--harry" if periode == "harry_2026" else f"--semaine {periode.replace('semaine_', '')}"


def conseil_periode(periode: str) -> str:
    """Que faire quand la période est trop courte."""
    if periode == "harry_2026":
        return ("La période de Harry est fixe (14 au 25 janvier 2026, fetch_climate.HARRY_DEBUT et HARRY_FIN) : "
                "réduire l'attente cherchée (rejeu.attente_retour.horizon_h) ou allonger la période dans le code.")
    return ("Retélécharger la semaine sur 14 jours (jour J-1 au jour J+12, étape E5d) : "
            f"python -m src.data.fetch_grid {commande_fetch(periode)}")


def fmt_utc(ts: pd.Timestamp) -> str:
    return f"{ts:%d/%m/%Y %H:%M} UTC"


# --------------------------------------------------------------------------- rejeu : période et départ

def heure_appareillage(racine: Path | None = None) -> float:
    """Heure UTC du départ publié de La Goulette (17,0)."""
    from src.weather.worst_week import troncons_publies
    return troncons_publies(racine or DOSSIER_RACINE)[1]


def rejeu(cfg: Config, nom: str, racine: Path | None = None) -> tuple[str, pd.Timestamp]:
    """(période téléchargée, instant UTC de l'appareillage) d'un rejeu.

    `nom` : une clé de config.yaml (rejeu.rejeux, par exemple « harry ») ou une date de
    départ AAAA-MM-JJ (semaine téléchargée par fetch_grid --semaine).
    """
    nom = nom[len(PREFIXE):] if nom.startswith(PREFIXE) else nom
    connus = cfg.v("rejeu.rejeux")
    if nom in connus:
        periode, depart = connus[nom]["periode"], connus[nom]["depart"]
    else:
        try:
            depart = pd.Timestamp(nom).date().isoformat()
        except ValueError:
            raise KeyError(f"Rejeu inconnu : {nom} (connus : {', '.join(connus)} ; ou une date AAAA-MM-JJ)")
        periode = f"semaine_{depart}"
    return periode, pd.Timestamp(depart) + pd.Timedelta(hours=heure_appareillage(racine))


# --------------------------------------------------------------------------- lecture de la météo

@dataclass
class Meteo:
    periode: str
    hs: pd.DataFrame                       # index : heure UTC ; colonnes : noeuds de mer ; valeurs : Hs (m)
    remplis: dict = field(default_factory=dict)      # noeud sans donnée -> noeud voisin dont il prend la valeur (H)

    @property
    def debut(self) -> pd.Timestamp:
        return self.hs.index[0]

    @property
    def fin(self) -> pd.Timestamp:
        return self.hs.index[-1]


def completer(hs: pd.DataFrame, G: nx.Graph) -> tuple[pd.DataFrame, dict]:
    """Donne à chaque noeud de mer sans donnée la série du noeud de mer le plus proche qui en a (H)."""
    mer = {n: (a["lat"], a["lon"]) for n, a in G.nodes(data=True) if a["type"] == "mer"}
    connus = [n for n in mer if n in hs.columns and hs[n].notna().any()]
    if not connus:
        raise ValueError("Aucun noeud de la grille n'a de donnée dans ce fichier")
    remplis, ajouts = {}, {}
    for n, c in mer.items():
        if n not in connus:
            remplis[n] = min(connus, key=lambda m: ro.haversine_nm(c, mer[m]))
            ajouts[n] = hs[remplis[n]]
    if ajouts:
        hs = pd.concat([hs.drop(columns=[n for n in ajouts if n in hs.columns]), pd.DataFrame(ajouts)], axis=1)
    return hs[sorted(mer)], remplis


def charger_meteo(periode: str, G: nx.Graph, racine: Path | None = None) -> Meteo:
    """Lit data/weather/grille/<periode>.parquet et le met en tableau heure x noeud (avec mémoire)."""
    fichier = Path(racine or DOSSIER_RACINE) / "data" / "weather" / "grille" / f"{periode}.parquet"
    cle = (str(fichier), fichier.stat().st_mtime if fichier.exists() else None)
    if cle in _CACHE_METEO:
        return _CACHE_METEO[cle]
    if not fichier.exists():
        raise MeteoAbsente(f"Météo de la grille absente ({fichier.name}). Lancer : "
                           f"python -m src.data.fetch_grid {commande_fetch(periode)}")
    t = pd.read_parquet(fichier, columns=["noeud", "time_utc", "hs_m"])
    hs = t.pivot(index="time_utc", columns="noeud", values="hs_m").astype("float64").sort_index()
    hs.index = pd.to_datetime(hs.index)
    if not (hs.index.to_series().diff().dropna() == pd.Timedelta(hours=1)).all():
        raise ValueError(f"{fichier.name} : série horaire discontinue ; relancer fetch_grid avec --assembler")
    hs, remplis = completer(hs, G)
    _CACHE_METEO[cle] = Meteo(periode, hs, remplis)
    return _CACHE_METEO[cle]


# --------------------------------------------------------------------------- champ d'un tronçon

def distances_calmes(G: nx.Graph, depart: str) -> dict:
    """Distance sur la grille (milles) du port de départ à chaque noeud, par mer calme : Dijkstra."""
    memoire = G.graph.setdefault("_distances_calmes", {})
    if depart not in memoire:
        # Aucun autre port comme point de passage (même règle que routing.route, 18/11/2026) :
        # Dijkstra sur la mer seule, puis chaque autre port = son noeud d'accès le plus proche + l'accès.
        d = dict(nx.single_source_dijkstra_path_length(ro.sans_ports_de_passage(G, (depart,)), depart,
                                                       weight="distance_nm"))
        for p, a in G.nodes(data=True):
            if a.get("type") == "port" and p != depart:
                acces = [d[v] + G[p][v]["distance_nm"] for v in G.neighbors(p) if v in d]
                if acces:
                    d[p] = min(acces)
        memoire[depart] = d
    return memoire[depart]


def champ_troncon(G: nx.Graph, cfg: Config, meteo: Meteo, t0: pd.Timestamp, depart: str,
                  heure_depart_h: float = 0.0, arrivee: str | None = None, mode: str | None = None,
                  marge_h: float | None = None, v: float | None = None) -> dict:
    """Champ {noeud : Hs} du tronçon qui quitte `depart` à t0 + heure_depart_h.

    mode « passage » (défaut de config.yaml) : Hs à l'heure de passage estimée, maximum sur ± marge_h.
    mode « pire »    : maximum de Hs du départ à l'arrivée estimée par mer calme (± marge_h).
    mode « depart »  : Hs à l'heure du départ.

    Règle E5d : si la fenêtre d'un seul noeud sort de la période téléchargée, aucun champ
    n'est rendu (HorsPeriode, avec les dates nécessaires) ; avant E5d, la fenêtre était
    ramenée sans le dire à la dernière heure disponible. Même règle pour une fenêtre sans
    aucune valeur de Hs (ValueError).
    """
    reglage = cfg.v("rejeu.champ_reel")
    mode = mode or reglage["mode"]
    marge = reglage["marge_h"] if marge_h is None else marge_h
    v = v or cfg.v("planification.v_kn")
    if mode not in ("passage", "pire", "depart"):
        raise ValueError(f"Mode inconnu : {mode} (passage, pire ou depart)")
    n_h = len(meteo.hs)
    h0 = (t0 - meteo.debut) / pd.Timedelta(hours=1) + heure_depart_h     # heure du départ, en indice de la série
    t_dep = t0 + pd.Timedelta(hours=heure_depart_h)
    if h0 < 0 or h0 > n_h - 1:
        raise HorsPeriode(f"Le départ du tronçon ({fmt_utc(t_dep)}) est hors de la période téléchargée "
                          f"({fmt_utc(meteo.debut)} au {fmt_utc(meteo.fin)}). " + conseil_periode(meteo.periode))
    dist = distances_calmes(G, depart)
    valeurs, colonnes = meteo.hs.to_numpy(), {n: j for j, n in enumerate(meteo.hs.columns)}
    duree = dist[arrivee] / v if arrivee is not None else max(dist.values()) / v
    fenetres = {}                                             # noeud -> (colonne, première heure, dernière heure)
    for n, j in colonnes.items():
        if n not in dist:
            continue                                          # noeud non relié au port de départ
        if mode == "passage":
            h = h0 + dist[n] / v
            fenetres[n] = (j, math.floor(h - marge), math.ceil(h + marge))
        elif mode == "pire":
            fenetres[n] = (j, math.floor(h0 - marge), math.ceil(h0 + duree + marge))
        else:
            fenetres[n] = (j, round(h0), round(h0))
    hors = [n for n, (_, lo, hi) in fenetres.items() if lo < 0 or hi > n_h - 1]
    if hors:
        heure = lambda i: meteo.debut + pd.Timedelta(hours=i)
        lo_min, hi_max = min(fenetres[n][1] for n in hors), max(fenetres[n][2] for n in hors)
        nom = lambda p: ro.NOMS_PORTS.get(p, p)
        raise HorsPeriode(
            f"Tronçon {nom(depart)} → {nom(arrivee) if arrivee else '?'} parti le {fmt_utc(t_dep)} "
            f"(mode « {mode} », ± {marge:.0f} h) : la fenêtre de {len(hors)} noeud(s) sur {len(fenetres)} sort de la "
            f"période téléchargée ({fmt_utc(meteo.debut)} au {fmt_utc(meteo.fin)}) ; il faudrait la météo du "
            f"{fmt_utc(heure(min(lo_min, 0)))} au {fmt_utc(heure(max(hi_max, n_h - 1)))}. "
            f"Aucune valeur n'est prise hors période. " + conseil_periode(meteo.periode))
    champ, vides = {}, []
    for n, (j, lo, hi) in fenetres.items():
        bloc = valeurs[lo:hi + 1, j]
        if np.isnan(bloc).all():
            vides.append(n)
            continue
        champ[n] = round(float(np.nanmax(bloc)), 3)
    if vides:
        raise ValueError(f"Hs manquant sur toute la fenêtre de {len(vides)} noeud(s) ({', '.join(vides[:5])}"
                         f"{' …' if len(vides) > 5 else ''}) : aucune valeur n'est inventée. Vérifier "
                         f"data/weather/grille/{meteo.periode}_noeuds.csv, puis relancer fetch_grid.")
    return champ


def champ_nomme(G: nx.Graph, cfg: Config, nom: str, depart: str, heure_depart_h: float = 0.0,
                arrivee: str | None = None, racine: Path | None = None) -> dict:
    """Champ réel désigné par son nom (« reel:harry », « reel:2003-12-04 ») : point d'entrée de routing."""
    periode, t0 = rejeu(cfg, nom, racine)
    return champ_troncon(G, cfg, charger_meteo(periode, G, racine), t0, depart, heure_depart_h, arrivee)


# --------------------------------------------------------------------------- ports fermés (F de Q-B)

def ports_fermes(G: nx.Graph, cfg: Config, nom: str, racine: Path | None = None) -> tuple[list, pd.DataFrame, bool]:
    """Ports fermés F pour Q-B, créneau par créneau : (F, détail, retour à La Goulette possible).

    Pour chaque créneau de la boucle, dans l'ordre : origine = la dernière escale prévue
    restée ouverte (La Goulette au début), départ à son heure publiée. Chaque candidat du
    créneau (escale prévue, substituts) est « accessible » si Dijkstra trouve une route sûre
    depuis l'origine dans le champ de ce tronçon. Un port dédoublé sur deux créneaux (Gênes,
    Civitavecchia) est mis dans F dès qu'un de ses créneaux est inaccessible : F désigne des
    ports, pas des créneaux (prudence ; le détail montre le cas s'il se produit).
    """
    from src.models import call_selection as cs
    periode, t0 = rejeu(cfg, nom, racine)
    meteo = charger_meteo(periode, G, racine)
    inst = cs.construire_instance(cfg, [])
    hs_max = cfg.v("navire_meteo.hs_max_m")
    calme = ro.champ_provisoire(G, cfg, "calme")

    def idx(h: float) -> int:
        """Indice horaire de t0 + h dans la série ; hors période : erreur (E5d), jamais une valeur bornée."""
        i = round((t0 - meteo.debut) / pd.Timedelta(hours=1) + h)
        if i < 0 or i > len(meteo.hs) - 1:
            raise HorsPeriode(f"Escale : le {fmt_utc(t0 + pd.Timedelta(hours=h))} est hors de la période téléchargée "
                              f"({fmt_utc(meteo.debut)} au {fmt_utc(meteo.fin)}). " + conseil_periode(meteo.periode))
        return i

    origine, h_dep, lignes = cs.PORT_ATTACHE, 0.0, []
    for p in inst.prevues:
        for n in [p] + inst.substituts(p):
            port = inst.port[n]
            champ = champ_troncon(G, cfg, meteo, t0, origine, h_dep, port)
            r = ro.route(G, champ, cfg, origine, port)
            acces = [m for m in G.neighbors(port) if m in meteo.hs.columns]
            escale = meteo.hs.iloc[idx(inst.a_pub[n] - inst.delta[n]): idx(inst.d_pub[n] + inst.delta[n]) + 1][acces]
            lignes.append({"creneau": p, "candidat": n, "port": port, "origine": origine,
                           "depart_utc": (t0 + pd.Timedelta(hours=h_dep)).strftime("%Y-%m-%dT%H:%MZ"),
                           "accessible": r.statut == "ok",
                           "hs_pire_route_m": round(r.hs_pire_m, 2) if r.statut == "ok" else float("nan"),
                           "detour_nm": round(r.distance_nm - ro.route(G, calme, cfg, origine, port).distance_nm, 1)
                           if r.statut == "ok" else float("nan"),
                           "hs_acces_escale_max_m": round(float(np.nanmax(escale.to_numpy())), 2)})
        if lignes[[l["candidat"] for l in lignes].index(p)]["accessible"]:
            origine, h_dep = p, inst.d_pub[p]                  # l'escale prévue tient : on en repart
    detail = pd.DataFrame(lignes)
    fermes = sorted(set(detail[~detail.accessible].port))
    detail["dans_F"] = detail.port.isin(fermes)
    detail["danger_hs_max_m"] = hs_max
    retour = ro.route(G, champ_troncon(G, cfg, meteo, t0, origine, h_dep, cs.PORT_ATTACHE), cfg,
                      origine, cs.PORT_ATTACHE).statut == "ok"
    # port et heure (depuis l'appareillage) d'où part le retour : utilisés par attente_retour (E5d)
    detail.attrs["retour_origine"], detail.attrs["retour_depart_h"] = origine, float(h_dep)
    return fermes, detail, retour


# --------------------------------------------------------------------------- attendre la fenêtre sûre (E5d)

@dataclass
class Attente:
    """Décision « attendre au port de la dernière escale » quand le retour est impossible (option 1)."""
    statut: str                        # sans_attente, attente, aucune_fenetre ou hors_periode
    origine: str                       # port où le navire attend (la dernière escale)
    arrivee: str                       # La Goulette
    t0: pd.Timestamp                   # appareillage rejoué (UTC)
    depart_publie_h: float             # départ publié du retour, en heures depuis l'appareillage
    arrivee_publiee_h: float           # arrivée publiée à La Goulette, idem
    pas_h: float
    horizon_h: float
    attente_h: float = float("nan")    # retard au départ (h) ; NaN si aucune fenêtre trouvée
    route: object = None               # ResultatRoute de la route sûre retenue (Dijkstra)
    detour_nm: float = float("nan")    # allongement par rapport à la route par mer calme (même grille)
    essais: pd.DataFrame = field(default_factory=pd.DataFrame)   # une ligne par heure de départ essayée
    verification: dict = field(default_factory=dict)  # verifier_route sur la route retenue (mode « passage »)
    message: str = ""

    @property
    def trouvee(self) -> bool:
        return self.statut in ("sans_attente", "attente")

    def utc(self, h: float) -> pd.Timestamp:
        return self.t0 + pd.Timedelta(hours=h)

    @property
    def depart_h(self) -> float:
        return self.depart_publie_h + (self.attente_h if self.trouvee else 0.0)

    @property
    def arrivee_estimee_h(self) -> float:
        """Arrivée à La Goulette à la vitesse de planification (18 noeuds, H), sur la route retenue."""
        return self.depart_h + self.route.duree_h if self.trouvee else float("nan")

    @property
    def retard_arrivee_h(self) -> float:
        """Retard à l'arrivée à 18 noeuds ; la Phase I dit si la vitesse maximale permet de rattraper."""
        return max(0.0, self.arrivee_estimee_h - self.arrivee_publiee_h) if self.trouvee else float("nan")


def heures_publiees(racine: Path | None = None) -> tuple[dict, float]:
    """({port : heure de départ publiée}, heure d'arrivée publiée à La Goulette), depuis l'appareillage."""
    from src.weather.worst_week import troncons_publies
    tr = troncons_publies(racine or DOSSIER_RACINE)[0]
    return dict(zip(tr.from_id, tr.dep_h)), float(tr[tr.to_id == PORT_ATTACHE].arr_h.iloc[-1])


def verifier_route(G: nx.Graph, cfg: Config, meteo: Meteo, t0: pd.Timestamp, heure_depart_h: float,
                   chemin: list, v: float | None = None, marge_h: float | None = None) -> dict:
    """Vérifie une route à ses vraies heures de passage (contrôle a posteriori, choix B, E5d).

    Le navire avance le long de `chemin` à la vitesse de planification (18 noeuds, H) ;
    l'heure de passage d'une cellule est l'heure du début de l'arête pour sa première
    extrémité, de la fin pour la seconde, du milieu pour une cellule intermédiaire. Même
    règle que le mode « passage » (maximum de Hs sur ± marge_h), mais avec la distance le
    long de la route au lieu de la distance par mer calme. Hors période : HorsPeriode.
    Renvoie {"sure", "hs_max_reel_m", "cellule", "heure_utc", "duree_h"}.

    Lien avec le cours : aucun nouveau modèle ; c'est un contrôle du chemin rendu par
    Dijkstra (partie 2, plus court chemin), qui garde le graphe statique du cours.
    """
    reglage = cfg.v("rejeu.champ_reel")
    marge = reglage["marge_h"] if marge_h is None else marge_h
    v = v or cfg.v("planification.v_kn")
    hs_max = cfg.v("navire_meteo.hs_max_m")
    n_h = len(meteo.hs)
    h0 = (t0 - meteo.debut) / pd.Timedelta(hours=1) + heure_depart_h
    valeurs, colonnes = meteo.hs.to_numpy(), {n: j for j, n in enumerate(meteo.hs.columns)}
    cum, pire, ou, quand = 0.0, -1.0, None, None
    for a, b in zip(chemin, chemin[1:]):
        e = G[a][b]
        ta, tb = h0 + cum / v, h0 + (cum + e["distance_nm"]) / v
        for c in e["cellules"]:
            if c not in colonnes:
                continue
            t = ta if c == a else tb if c == b else (ta + tb) / 2
            lo, hi = math.floor(t - marge), math.ceil(t + marge)
            if lo < 0 or hi > n_h - 1:
                raise HorsPeriode(f"Vérification de la route : le passage sur {c} "
                                  f"({fmt_utc(meteo.debut + pd.Timedelta(hours=t))}, ± {marge:.0f} h) sort de la "
                                  f"période téléchargée ({fmt_utc(meteo.debut)} au {fmt_utc(meteo.fin)}). "
                                  + conseil_periode(meteo.periode))
            bloc = valeurs[lo:hi + 1, colonnes[c]]
            if np.isnan(bloc).all():
                raise ValueError(f"Vérification de la route : Hs manquant sur toute la fenêtre de {c}")
            val = float(np.nanmax(bloc))
            if val > pire:
                pire, ou, quand = val, c, meteo.debut + pd.Timedelta(hours=t)
        cum += e["distance_nm"]
    return {"sure": pire <= hs_max, "hs_max_reel_m": round(pire, 3), "cellule": ou, "heure_utc": quand,
            "duree_h": cum / v}


def attente_retour(G: nx.Graph, cfg: Config, nom: str, origine: str = "ESBCN", depart_h: float | None = None,
                   racine: Path | None = None, mode: str | None = None, marge_h: float | None = None,
                   arrivee: str = PORT_ATTACHE) -> Attente:
    """Première heure de départ, à partir du départ publié, où une route sûre relie `origine` à La Goulette.

    Option 1 (décision de Sarra, 17 novembre 2026). Pour w = 0, pas, 2 pas, …, horizon
    (config.yaml, rejeu.attente_retour, H) : champ du tronçon reconstruit en mode « passage »
    pour un départ à (départ publié + w), puis Dijkstra sur les arêtes sûres (Hs <= Hs_max).
    La première heure où une route existe ET passe la vérification à ses vraies heures de
    passage (verifier_route, mode « passage » seulement) est retenue. Aucun graphe
    espace-temps (00.5) : le même plus court chemin du cours (partie 2, Dijkstra) est répété,
    une fois par heure essayée, puis contrôlé. Limite : si la route de Dijkstra est refusée,
    on passe à l'heure suivante ; une autre route sûre à la même heure n'est pas cherchée.

    Statuts : « sans_attente » (route sûre dès l'heure publiée), « attente », « aucune_fenetre »
    (aucune route dans l'horizon), « hors_periode » (la météo nécessaire sort de la période
    téléchargée avant la fin de l'horizon : recherche arrêtée, rien n'est inventé).
    `depart_h` : départ publié depuis `origine` (heures depuis l'appareillage) ; par défaut,
    l'horaire publié (mardi 16:00 UTC depuis Barcelone, 119 h après l'appareillage).
    `arrivee` (E5, comparaison aux décisions réelles) : autre port d'arrivée que La Goulette ;
    `depart_h` est alors obligatoire et l'« arrivée publiée » devient l'arrivée par mer calme
    à la vitesse de planification (repère du retard, H).
    """
    periode, t0 = rejeu(cfg, nom, racine)
    meteo = charger_meteo(periode, G, racine)
    deps, arr_pub = heures_publiees(racine)
    if depart_h is None:
        if origine not in deps or arrivee != PORT_ATTACHE:
            raise ValueError(f"Pas de départ publié depuis {origine} vers {arrivee} : préciser depart_h")
        depart_h = deps[origine]
    reglage = cfg.v("rejeu.attente_retour")
    pas, horizon = float(reglage["pas_h"]), float(reglage["horizon_h"])
    if pas <= 0 or horizon < 0:
        raise ValueError("rejeu.attente_retour : pas_h > 0 et horizon_h >= 0 attendus")
    calme = ro.route(G, ro.champ_provisoire(G, cfg, "calme"), cfg, origine, arrivee)
    if arrivee != PORT_ATTACHE:                               # repère : arrivée par mer calme (H)
        arr_pub = float(depart_h) + calme.duree_h
    att = Attente("aucune_fenetre", origine, arrivee, t0, float(depart_h), arr_pub, pas, horizon)
    mode_eff = mode or cfg.v("rejeu.champ_reel")["mode"]
    essais, k = [], 0
    while k * pas <= horizon + 1e-9:
        w = k * pas
        try:
            champ = champ_troncon(G, cfg, meteo, t0, origine, depart_h + w, arrivee, mode, marge_h)
        except HorsPeriode as e:
            att.statut, att.message = "hors_periode", str(e)
            break
        r = ro.route(G, champ, cfg, origine, arrivee)
        verif = {}
        if r.statut == "ok" and mode_eff == "passage":       # choix B : vraies heures de passage le long de la route
            try:
                verif = verifier_route(G, cfg, meteo, t0, depart_h + w, r.chemin, marge_h=marge_h)
            except HorsPeriode as e:
                att.statut, att.message = "hors_periode", str(e)
                break
        ok = r.statut == "ok" and verif.get("sure", True)
        essais.append({"attente_h": w, "depart_utc": att.utc(depart_h + w).strftime("%Y-%m-%dT%H:%MZ"),
                       "route_sure": r.statut == "ok",
                       "verifiee": ok if r.statut == "ok" else False,
                       "distance_nm": round(r.distance_nm, 1) if r.statut == "ok" else float("nan"),
                       "hs_pire_route_m": round(r.hs_pire_m, 2) if r.statut == "ok" else float("nan"),
                       "hs_max_heure_reelle_m": verif.get("hs_max_reel_m", float("nan")),
                       "heures_inconfort": round(r.heures_inconfort, 1) if r.statut == "ok" else float("nan")})
        if ok:
            att.statut = "sans_attente" if w == 0 else "attente"
            att.attente_h, att.route, att.detour_nm = w, r, r.distance_nm - calme.distance_nm
            att.verification = verif
            break
        k += 1
    att.essais = pd.DataFrame(essais)
    att.message = phrase_attente(att, cfg, nom) + (f" {att.message}" if att.statut == "hors_periode" else "")
    return att


def phrase_verification(att: Attente, nf) -> str:
    """Bout de phrase sur la vérification aux vraies heures de passage (vide hors mode « passage »)."""
    if not att.verification:
        return ""
    refus = int((att.essais.route_sure & ~att.essais.verifiee).sum()) if len(att.essais) else 0
    return (f"vérifiée à ses vraies heures de passage (mer la plus forte {nf(att.verification['hs_max_reel_m'])} m)"
            + (f", après {refus} départ(s) refusé(s) par cette vérification" if refus else "") + " ; ")


def phrase_attente(att: Attente, cfg: Config, nom: str) -> str:
    """La décision d'attente en langage de commandant."""
    n = lambda p: ro.NOMS_PORTS.get(p, p)
    nf = lambda x, d=1: f"{x:.{d}f}".replace(".", ",")
    hs_max, hs_conf = cfg.v("navire_meteo.hs_max_m"), cfg.v("navire_meteo.hs_confort_m")
    publie = fmt_utc(att.utc(att.depart_publie_h))
    if att.statut == "sans_attente":
        return f"Retour {n(att.origine)} → {n(att.arrivee)} possible à l'heure publiée ({publie}) : pas d'attente."
    alerte = (f"ALERTE : retour {n(att.origine)} → {n(att.arrivee)} impossible à l'heure publiée ({publie}) : "
              f"aucune route sûre (Hs <= {nf(hs_max)} m).")
    if att.statut == "attente":
        r = att.route
        return (f"{alerte} Décision (option 1) : attendre à quai à {n(att.origine)} {nf(att.attente_h, 0)} h ; départ le "
                f"{fmt_utc(att.utc(att.depart_h))} ; route sûre de {nf(r.distance_nm)} milles "
                f"({'+' if att.detour_nm >= 0 else '-'}{nf(abs(att.detour_nm))} par rapport à la mer calme), "
                f"mer la plus forte {nf(r.hs_pire_m)} m, "
                f"{nf(r.heures_inconfort)} h au-delà de {nf(hs_conf)} m ; {phrase_verification(att, nf)}arrivée estimée à "
                f"{nf(cfg.v('planification.v_kn'), 0)} noeuds le {fmt_utc(att.utc(att.arrivee_estimee_h))}, "
                f"{nf(att.retard_arrivee_h)} h après l'heure publiée. Rattrapage à la vitesse maximale : "
                f"Phase I (python -m src.models.infeasibility --rejeu {nom.replace(PREFIXE, '')}).")
    essayees = len(att.essais)
    if essayees == 0:                                         # hors période dès l'heure publiée
        return (f"Retour {n(att.origine)} → {n(att.arrivee)} NON ÉVALUÉ : dès l'heure publiée ({publie}), la météo "
                "nécessaire sort de la période téléchargée.")
    if att.statut == "aucune_fenetre":
        return (f"{alerte} Aucune fenêtre sûre dans les {nf(att.horizon_h, 0)} h (H) qui suivent ({essayees} heures de "
                f"départ essayées, une toutes les {nf(att.pas_h, 0)} h, jusqu'au "
                f"{fmt_utc(att.utc(att.depart_publie_h + att.horizon_h))}) : l'attente dépasse l'horizon ; la "
                "décision sort de l'outil (escale prolongée au-delà de 3 jours, croisière suivante touchée).")
    derniere = att.depart_publie_h + (essayees - 1) * att.pas_h if essayees else att.depart_publie_h
    return (f"{alerte} Recherche de la fenêtre arrêtée : aucune route sûre jusqu'au départ du "
            f"{fmt_utc(att.utc(derniere))} ({essayees} heures essayées) ; au-delà, la météo nécessaire sort de la "
            "période téléchargée.")


# --------------------------------------------------------------------------- branchement sur E5b

def scenario_infaisabilite(cfg: Config, nom: str, troncon: tuple, v_max_kn: float | None = None,
                           delta_arrivee_h: float | None = None, attente_h: float | None = None) -> tuple[Config, str]:
    """Ajoute à la configuration un scénario d'horaire (infeasibility.py) sur la météo réelle.

    Renvoie (configuration complétée, nom du scénario) : à passer à
    infeasibility.diagnostiquer_scenario, sans rien changer au module.
    `attente_h` (E5d) : le départ du tronçon est retardé d'autant (attente à quai jusqu'à la
    première fenêtre sûre, attente_retour) et fixé à cette heure.
    """
    nom = nom[len(PREFIXE):] if nom.startswith(PREFIXE) else nom
    cle = f"rejeu_{nom}_{troncon[0]}_{troncon[1]}" + (f"_attente_{attente_h:g}h" if attente_h else "")
    scenarios = dict(cfg.v("infaisabilite.scenarios"))
    scenarios[cle] = {"description": f"rejeu « {nom} » (ERA5-Ocean), tronçon {troncon[0]} - {troncon[1]}"
                      + (f", départ retardé de {attente_h:g} h (attente à quai)" if attente_h else ""),
                      "champ": PREFIXE + nom, "troncon": list(troncon), "v_max_kn": v_max_kn,
                      "delta_arrivee_h": delta_arrivee_h, "attente_h": attente_h}
    return cfg.avec({"infaisabilite.scenarios": scenarios}), cle


def situation_m5(cfg: Config, nom: str, fermes: list | None = None, detail: pd.DataFrame | None = None) -> dict:
    """Situation de multiobjective.plans_candidats sur la météo réelle.

    Mêmes réglages (H) que la situation provisoire (vitesse plafonnée en mer forte, retard
    toléré) ; la tempête dure toute la croisière (champ réel sur chaque tronçon) ; le port
    menacé est la première escale prévue fermée, sinon celle dont la route est la plus dure.
    """
    nom = nom[len(PREFIXE):] if nom.startswith(PREFIXE) else nom
    base = dict(cfg.v("multiobjectif.situation"))
    port = base["port_menace"]
    if detail is not None:
        prevues = detail[detail.candidat == detail.creneau]
        fermees = [p for p in prevues.port if p in (fermes or [])]
        port = fermees[0] if fermees else prevues.sort_values("hs_pire_route_m", ascending=False).port.iloc[0]
    return {**base, "champ": PREFIXE + nom, "duree_h": float("inf"), "port_menace": port}


# --------------------------------------------------------------------------- programme principal

def main(argv=None, racine: Path | None = None) -> int:
    ap = argparse.ArgumentParser(description="Météo réelle sur la grille : champs, ports fermés, attente (E5c, E5d).")
    ap.add_argument("--rejeu", default="harry", help="« harry » ou une date de départ AAAA-MM-JJ (défaut : harry)")
    a = ap.parse_args(argv)
    racine = Path(racine or DOSSIER_RACINE)
    cfg = charger_config()
    G = ro.charger_grille()
    try:
        return _main(a, racine, cfg, G)
    except (MeteoAbsente, HorsPeriode) as e:
        print(e)
        return 1


def _main(a, racine: Path, cfg: Config, G: nx.Graph) -> int:
    """Corps du programme principal (les erreurs de période sont affichées par main)."""
    periode, t0 = rejeu(cfg, a.rejeu, racine)
    meteo = charger_meteo(periode, G, racine)
    reglage = cfg.v("rejeu.champ_reel")
    print(f"Rejeu « {a.rejeu} » : période {periode} ({fmt_utc(meteo.debut)} au {fmt_utc(meteo.fin)}), "
          f"appareillage le {t0:%d/%m/%Y à %H:%M} UTC ; horaire publié de l'été 2026 rejoué tel quel (H).")
    print(f"Champ par tronçon : mode « {reglage['mode']} », marge de ± {reglage['marge_h']:.0f} h (H) ; "
          f"{len(meteo.remplis)} noeud(s) sans donnée complété(s) par leur voisin (H).")
    print(f"Hs maximal de la période sur la grille : {float(np.nanmax(meteo.hs.to_numpy())):.2f} m "
          f"(Hs_max = {cfg.v('navire_meteo.hs_max_m')} m, confort = {cfg.v('navire_meteo.hs_confort_m')} m)\n")
    from src.weather.worst_week import troncons_publies
    for r in troncons_publies()[0].itertuples():
        champ = champ_troncon(G, cfg, meteo, t0, r.from_id, r.dep_h, r.to_id)
        directe, sure = ro.route_directe(G, champ, cfg, r.from_id, r.to_id), ro.route(G, champ, cfg, r.from_id, r.to_id)
        print(f"{r.troncon} " + ro.phrase_drapeau_rouge(directe, sure, r.from_id, r.to_id)
              + (f" [mer la plus forte sur la route retenue : {sure.hs_pire_m:.1f} m ; "
                 f"{sure.heures_inconfort:.1f} h au-delà du seuil de confort]" if sure.statut == "ok" else ""))
    fermes, detail, retour = ports_fermes(G, cfg, a.rejeu, racine)
    pd.set_option("display.width", 220, "display.max_columns", 20)
    print("\nAccessibilité créneau par créneau :\n" + detail.drop(columns="danger_hs_max_m").to_string(index=False))
    print(f"\nPorts fermés transmis à Q-B : F = {fermes or 'aucun'} ; retour à La Goulette "
          f"{'possible' if retour else 'IMPOSSIBLE par une route sûre'} à l'heure publiée.")
    att = None
    if not retour:                                            # E5d : option 1, attendre à la dernière escale
        att = attente_retour(G, cfg, a.rejeu, detail.attrs["retour_origine"], detail.attrs["retour_depart_h"], racine)
        print(att.message)
        sortie_d = Path(racine) / "resultats" / "e5d"
        sortie_d.mkdir(parents=True, exist_ok=True)
        att.essais.to_csv(sortie_d / f"attente_{a.rejeu}.csv", index=False)
        print(f"(Heures de départ essayées : resultats/e5d/attente_{a.rejeu}.csv)")
    reelles = cfg.v("rejeu.fermetures_reelles").get(a.rejeu)
    if reelles:
        print("Fermetures réelles (presse, pour comparer ; elles n'entrent pas dans F) :")
        for port, texte in reelles.items():
            print(f"  {port} : {texte}")
    sortie = Path(racine) / "resultats" / "e5c"
    sortie.mkdir(parents=True, exist_ok=True)
    detail.to_csv(sortie / f"ports_fermes_{a.rejeu}.csv", index=False)
    from src.models import call_selection as cs
    inst, plne, dfs, _ = cs.resoudre_scenario(cfg, fermes)
    cout = f"{dfs.objectif:,.0f}".replace(",", " ")
    print(f"\nQ-B avec ce F (PLNE, contrôle par parcours en profondeur : {cout} USD) : "
          f"{cs.resume_decision(inst, plne)}")
    if not retour:
        print("Q-B ne décide que des escales intermédiaires : La Goulette, point d'arrivée fixe, n'est pas une "
              "variable de la PLNE. Le retour impossible est traité par l'attente ci-dessus (option 1), pas par Q-B.")
    return 0


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    sys.exit(main())
