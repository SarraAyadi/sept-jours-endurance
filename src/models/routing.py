"""Q-D « Drapeau rouge » : routage météo par l'algorithme de Dijkstra sur une grille maritime.

Question : la météo du jour tourne mal, par où passer ? Formulation M1 de la section 6.7
de RO_projet_notes.md.

Lien avec le cours (partie 2 : graphes)
---------------------------------------
* Point 1, définitions : graphe non orienté valué G = (W, E). W = noeuds de mer (un par
  cellule de 0,5° de la réanalyse ERA5-Ocean) plus les ports ; E = arêtes entre voisins.
  Chaque arête porte des attributs (distance, hauteur de vagues), comme dans Neo4j
  (noeuds `Waypoint`, relations `NEXT`).
* Point 3, plus court chemin : algorithme de Moore-Dijkstra. Il est valable parce que
  toutes les longueurs sont >= 0 (distance, carburant, durée, inconfort). Avec une longueur
  négative (courant favorable compté comme un gain), il faudrait Bellman-Ford (notes 4.F) ;
  les tests vérifient que les deux algorithmes donnent la même longueur.
* La sécurité n'est pas un coût : c'est une contrainte dure. Les arêtes qui touchent une
  cellule où Hs > Hs_max sont RETIRÉES du graphe avant Dijkstra. Si le port d'arrivée
  n'est plus relié au port de départ, il n'y a pas de route : le port est inaccessible,
  et c'est Q-B (call_selection.py) qui décide quelles escales garder.

Modèle
------
Longueur d'une arête (i, j) de d milles nautiques, parcourue à la vitesse constante v,
avec Hs = moyenne des cellules touchées :
    carburant  F = (F_hotel + k v^3 (1 + alpha Hs)) d / v          (t, modèle de fuel.py)
    durée      d / v                                                (h)
    inconfort  d x max(0, Hs - Hs_confort) / (Hs_max - Hs_confort)  (milles « inconfortables »)
Somme pondérée (multi-objectif, M5) : chaque critère est ramené à des milles équivalents,
    longueur = d x [ w_carb x F_h(v, Hs) / F_h(v, 0) + w_duree + w_confort x excès relatif ].
Sécurité : arête interdite si max des Hs des cellules touchées > Hs_max (plus prudent que
la moyenne des deux extrémités de 6.7 : on ne traverse pas une cellule à 6 m parce que la
suivante est à 3 m).

Données
-------
* Grille : data/waypoints.csv et data/waypoints_next.csv (versionnés). Ils sont produits
  par `python -m src.models.routing --grille`, qui demande le paquet global-land-mask
  (masque terre-mer GLOBE de la NOAA, 1 km) ; le reste du module n'en a pas besoin.
* Champ de vagues : dictionnaire {identifiant de noeud : Hs en m}. En E5a ce sont des
  champs analytiques PROVISOIRES (H) de config.yaml ; en E5, ERA5-Ocean (tempête Harry)
  sur la même grille : `champ_scenario` choisit entre les deux d'après le nom du champ
  (« reel:harry » : météo réelle, étape E5c, src/weather/real_field.py).

Limites connues : vitesse constante ; champ figé pendant la traversée (pas de graphe
espace-temps, 00.5) ; à 0,5° le détroit de Bonifacio est fermé et celui de Messine ne
passe que par une seule arête (saut de cavalier).

Utilisation : python -m src.models.routing            (démonstration sur champs (H))
              python -m src.models.routing --grille   (reconstruit la grille)
"""
from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, field
from pathlib import Path

import networkx as nx
import pandas as pd

from src.config import RACINE, Config, charger_config
from src.data.reference import PORTS_6_6_3
from src.models.fuel import ModeleCarburant

RAYON_TERRE_NM = 3440.065
FICHIER_NOEUDS = "waypoints.csv"
FICHIER_ARETES = "waypoints_next.csv"
NOMS_PORTS = {p[0]: p[1] for p in PORTS_6_6_3}


def haversine_nm(a, b) -> float:
    """Distance orthodromique en milles nautiques entre a = (lat, lon) et b = (lat, lon)."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * RAYON_TERRE_NM * math.asin(min(1.0, math.sqrt(h)))


def id_noeud(lat: float, lon: float) -> str:
    return f"W_{lat:.1f}_{lon:.1f}"


# --------------------------------------------------------------------------- grille

def coordonnees_ports(racine: Path = RACINE) -> tuple[dict, str]:
    """Coordonnées des 14 ports : data/ports.csv (World Port Index) si présent, sinon 6.6.3 (H)."""
    ports = {pid: (lat, lon) for pid, _, _, lat, lon, *_ in PORTS_6_6_3}
    fichier = racine / "data" / "ports.csv"
    if not fichier.exists():
        return ports, "6.6.3 (H, approximatives)"
    df = pd.read_csv(fichier)
    for r in df.itertuples():
        if pd.notna(r.lat) and pd.notna(r.lon):
            ports[r.id] = (float(r.lat), float(r.lon))
    return ports, "data/ports.csv (World Port Index)"


def construire_grille(cfg: Config, racine: Path = RACINE, ecrire: bool = True):
    """Construit la grille maritime et l'écrit dans data/ (noeuds et arêtes).

    Noeud de mer : centre de cellule (multiple du pas) qui n'est pas à terre.
    Arête entre deux voisins si le segment ne touche pas la terre (7 points testés).
    Port : relié aux noeuds de mer proches (rayon et part de terre de config.yaml), ou à
    défaut au plus proche. On ne garde que la partie de la grille reliée à La Goulette.
    """
    from global_land_mask import globe          # nécessaire seulement pour reconstruire la grille

    pas = cfg.v("routage.pas_grille_deg")
    z = cfg.v("routage.zone")
    n_lat = round((z["lat_max"] - z["lat_min"]) / pas)
    n_lon = round((z["lon_max"] - z["lon_min"]) / pas)
    mer = {}                                     # (i, j) -> (lat, lon)
    for i in range(n_lat + 1):
        for j in range(n_lon + 1):
            lat, lon = round(z["lat_min"] + i * pas, 4), round(z["lon_min"] + j * pas, 4)
            if not globe.is_land(lat, lon):
                mer[i, j] = (lat, lon)

    def part_terre(p, q, n):
        return sum(bool(globe.is_land(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n))
                   for k in range(1, n)) / (n - 1)

    pas_voisins = [(0, 1), (1, 0), (1, 1), (1, -1)]                 # 8 voisins (arêtes non orientées)
    cavalier = [(2, 1), (2, -1), (1, 2), (1, -2)]                   # 16 voisins : sauts de cavalier
    if cfg.v("routage.voisinage") == 16:
        pas_voisins += cavalier
    G = nx.Graph()
    for (i, j), p in mer.items():
        G.add_node(id_noeud(*p), lat=p[0], lon=p[1], type="mer")
    for (i, j), p in mer.items():
        for di, dj in pas_voisins:
            q = mer.get((i + di, j + dj))
            if q is None or part_terre(p, q, 8) > 0:
                continue
            touchees = [p, q]
            if (di, dj) in cavalier:             # cellules frôlées par un saut de cavalier
                flancs = [(i + di // 2, j + dj // 2), (i + di - di // 2, j + dj - dj // 2)]
                touchees += [mer[f] for f in flancs if f in mer]
            G.add_edge(id_noeud(*p), id_noeud(*q), distance_nm=round(haversine_nm(p, q), 2), type="mer",
                       cellules="|".join(id_noeud(*c) for c in touchees))
    ports, source = coordonnees_ports(racine)
    rayon, part_max = cfg.v("routage.rayon_acces_port_nm"), cfg.v("routage.part_terre_acces_max")
    for pid, c in ports.items():
        cand = sorted((haversine_nm(c, p), p) for p in mer.values())
        acces = [(d, p) for d, p in cand if d <= rayon and part_terre(c, p, 20) <= part_max]
        if not acces:                            # repli : le noeud le plus proche dont l'accès est surtout en mer
            acces = [x for x in cand if part_terre(c, x[1], 20) <= 0.5][:1] or cand[:1]
        G.add_node(pid, lat=c[0], lon=c[1], type="port")
        for d, p in acces:
            G.add_edge(pid, id_noeud(*p), distance_nm=round(d, 2), type="acces_port", cellules=id_noeud(*p))
    G = G.subgraph(nx.node_connected_component(G, "TNLGN")).copy()
    noeuds = pd.DataFrame([{"id": n, "lat": a["lat"], "lon": a["lon"], "type": a["type"]}
                           for n, a in sorted(G.nodes(data=True))])
    aretes = pd.DataFrame(sorted((min(u, v), max(u, v), a["distance_nm"], a["type"], a["cellules"])
                                 for u, v, a in G.edges(data=True)),
                          columns=["from_id", "to_id", "distance_nm", "type", "cellules"])
    if ecrire:
        noeuds.to_csv(racine / "data" / FICHIER_NOEUDS, index=False)
        aretes.to_csv(racine / "data" / FICHIER_ARETES, index=False)
    return noeuds, aretes, source


def charger_grille(racine: Path = RACINE) -> nx.Graph:
    """Lit data/waypoints.csv et data/waypoints_next.csv ; renvoie le graphe (attribut `distance_nm`)."""
    fn, fa = racine / "data" / FICHIER_NOEUDS, racine / "data" / FICHIER_ARETES
    if not fn.exists() or not fa.exists():
        raise FileNotFoundError("Grille absente : lancer  python -m src.models.routing --grille")
    G = nx.Graph()
    for r in pd.read_csv(fn).itertuples():
        G.add_node(r.id, lat=float(r.lat), lon=float(r.lon), type=r.type)
    for r in pd.read_csv(fa).itertuples():
        G.add_edge(r.from_id, r.to_id, distance_nm=float(r.distance_nm), type=r.type,
                   cellules=tuple(str(r.cellules).split("|")))
    return G


# --------------------------------------------------------------------------- champ de vagues

def champ_provisoire(G: nx.Graph, cfg: Config, nom: str) -> dict:
    """Champ de vagues analytique PROVISOIRE (H) : fond plus bosses gaussiennes (config.yaml)."""
    champs = cfg.v("routage.champs_provisoires")
    if nom not in champs:
        raise KeyError(f"Champ inconnu : {nom} (disponibles : {', '.join(champs)})")
    fond, bosses = champs[nom]["fond_m"], champs[nom]["bosses"]
    champ = {}
    for n, a in G.nodes(data=True):
        if a["type"] != "mer":
            continue
        hs = fond
        for lat, lon, pic, rayon in bosses:
            hs = max(hs, fond + (pic - fond) * math.exp(-(haversine_nm((a["lat"], a["lon"]), (lat, lon)) / rayon) ** 2))
        champ[n] = round(hs, 3)
    return champ


def champ_scenario(G: nx.Graph, cfg: Config, nom: str, depart: str | None = None,
                   heure_depart_h: float = 0.0, arrivee: str | None = None) -> dict:
    """Champ de vagues désigné par son nom : analytique (H) ou réel (ERA5-Ocean, étape E5c).

    « reel:harry » ou « reel:AAAA-MM-JJ » : météo réelle de la grille (src/weather/real_field.py),
    lue à l'heure de passage du navire sur le tronçon qui quitte `depart` à `heure_depart_h`
    (heures depuis l'appareillage). Tout autre nom : champ provisoire de config.yaml, le même
    pour tous les tronçons.
    """
    if nom.startswith("reel:"):
        from src.weather import real_field
        if depart is None:
            raise ValueError("Un champ réel dépend du tronçon : préciser le port de départ")
        return real_field.champ_nomme(G, cfg, nom, depart, heure_depart_h, arrivee)
    return champ_provisoire(G, cfg, nom)


# --------------------------------------------------------------------------- valuation

def valuer(G: nx.Graph, champ: dict, cfg: Config, poids: dict | None = None, v: float | None = None,
           securite: bool = True) -> nx.Graph:
    """Graphe valué par la météo : arêtes dangereuses retirées, attributs carburant, durée, confort.

    poids : {"carburant", "duree", "confort"} >= 0 (somme pondérée) ; par défaut le carburant seul.
    securite=False garde toutes les arêtes (pour évaluer la route directe dans la tempête).
    """
    mc = ModeleCarburant.depuis_config(cfg)
    v = v or cfg.v("planification.v_kn")
    hs_max, hs_conf = cfg.v("navire_meteo.hs_max_m"), cfg.v("navire_meteo.hs_confort_m")
    poids = poids or {"carburant": 1.0, "duree": 0.0, "confort": 0.0}
    if min(poids.values()) < 0:
        raise ValueError("Dijkstra exige des longueurs >= 0 : poids négatif refusé")
    conso = lambda hs: mc.f_hotel + mc.k * v ** 3 * (1 + mc.alpha * hs)        # t/h
    H = nx.Graph()
    H.add_nodes_from(G.nodes(data=True))
    for a, b, att in G.edges(data=True):
        hs_cell = [champ[c] for c in att["cellules"] if c in champ]
        hs_moy, hs_pire = sum(hs_cell) / len(hs_cell), max(hs_cell)
        if securite and hs_pire > hs_max:
            continue                                                            # arête interdite
        d = att["distance_nm"]
        exces = max(0.0, hs_moy - hs_conf) / (hs_max - hs_conf)
        H.add_edge(a, b, distance_nm=d, duree_h=d / v, carburant_t=conso(hs_moy) * d / v,
                   hs_moy=hs_moy, hs_pire=hs_pire, inconfort_nm=d * exces,
                   heures_inconfort=d / v if hs_moy > hs_conf else 0.0,
                   longueur=d * (poids.get("carburant", 0) * conso(hs_moy) / conso(0.0)
                                 + poids.get("duree", 0) + poids.get("confort", 0) * exces))
    return H


# --------------------------------------------------------------------------- plus court chemin

@dataclass
class ResultatRoute:
    statut: str                      # "ok" ou "aucune_route"
    chemin: list = field(default_factory=list)       # identifiants des noeuds
    points: list = field(default_factory=list)       # (lat, lon)
    distance_nm: float = float("nan")
    duree_h: float = float("nan")
    carburant_t: float = float("nan")
    hs_pire_m: float = float("nan")                  # plus forte mer touchée par la route
    heures_inconfort: float = float("nan")           # heures où Hs dépasse le seuil de confort
    longueur: float = float("nan")                   # valeur minimisée par Dijkstra


def _mesurer(H: nx.Graph, chemin: list, statut: str = "ok") -> ResultatRoute:
    aretes = [H[a][b] for a, b in zip(chemin, chemin[1:])]
    somme = lambda cle: sum(e[cle] for e in aretes)
    return ResultatRoute(statut, chemin, [(H.nodes[n]["lat"], H.nodes[n]["lon"]) for n in chemin],
                         somme("distance_nm"), somme("duree_h"), somme("carburant_t"),
                         max(e["hs_pire"] for e in aretes), somme("heures_inconfort"), somme("longueur"))


def sans_ports_de_passage(H: nx.Graph, garder=()) -> nx.Graph:
    """Vue du graphe sans les ports autres que `garder` (correction du 18/11/2026).

    Un port est un point de départ ou d'arrivée, jamais un point de passage : sinon Dijkstra
    peut « traverser » un port par ses arêtes d'accès et couper un cap (constaté le 18/11/2026 :
    Livourne -> Marseille passait par le noeud de Toulon et coupait le cap Sicié).
    """
    exclus = [n for n, a in H.nodes(data=True) if a.get("type") == "port" and n not in set(garder)]
    return nx.restricted_view(H, exclus, [])


def route(G: nx.Graph, champ: dict, cfg: Config, depart: str, arrivee: str, poids: dict | None = None,
          v: float | None = None) -> ResultatRoute:
    """Route météo-optimale de `depart` à `arrivee` (Dijkstra sur le graphe valué, arêtes sûres seulement)."""
    H = sans_ports_de_passage(valuer(G, champ, cfg, poids, v), (depart, arrivee))
    try:
        chemin = nx.dijkstra_path(H, depart, arrivee, weight="longueur")
    except nx.NetworkXNoPath:
        return ResultatRoute("aucune_route")
    return _mesurer(H, chemin)


def route_directe(G: nx.Graph, champ: dict, cfg: Config, depart: str, arrivee: str,
                  v: float | None = None) -> ResultatRoute:
    """Route la plus courte en distance, sans regarder la météo, puis mesurée dans cette météo.

    Sert de référence : statut "dangereuse" si elle touche une cellule au-delà de Hs_max.
    """
    H = sans_ports_de_passage(valuer(G, champ, cfg, {"carburant": 0.0, "duree": 1.0, "confort": 0.0}, v,
                                     securite=False), (depart, arrivee))
    r = _mesurer(H, nx.dijkstra_path(H, depart, arrivee, weight="distance_nm"))
    if r.hs_pire_m > cfg.v("navire_meteo.hs_max_m"):
        r.statut = "dangereuse"
    return r


def ports_inaccessibles(G: nx.Graph, champ: dict, cfg: Config, origine: str = "TNLGN") -> list:
    """Ports qu'aucune route sûre ne relie à `origine` : l'ensemble F des ports fermés de Q-B."""
    H = valuer(G, champ, cfg)
    mer = sans_ports_de_passage(H, (origine,))                     # aucun port de passage
    atteints = nx.node_connected_component(mer, origine)
    return sorted(n for n, a in G.nodes(data=True) if a["type"] == "port" and n != origine
                  and not any(v in atteints for v in H.neighbors(n)))


def distances_ports(G: nx.Graph, ports: list | None = None) -> pd.DataFrame:
    """Matrice des distances maritimes entre ports sur la grille (milles nautiques), par Dijkstra.

    Entrée de Q-B en E5, à la place de l'orthodromie x 1,15 (H). (Annexe du rapport : la même
    matrice par l'algorithme de Floyd, 00.9.)
    """
    ports = ports or [n for n, a in G.nodes(data=True) if a["type"] == "port"]
    lignes = {p: {q: (0.0 if p == q else nx.dijkstra_path_length(sans_ports_de_passage(G, (p, q)), p, q,
                                                                   weight="distance_nm")) for q in ports}
              for p in ports}
    return pd.DataFrame({p: {q: round(lignes[p][q], 1) for q in ports} for p in ports}).T


# --------------------------------------------------------------------------- affichage

def carte_texte(G: nx.Graph, champ: dict, cfg: Config, chemin: list | None = None) -> str:
    """Carte en caractères, lisible en noir et blanc.

    '#' terre ; '.' mer ; '~' mer au-delà du seuil de confort ; 'X' mer interdite (Hs > Hs_max) ;
    'o' route ; 'P' port.
    """
    pas, z = cfg.v("routage.pas_grille_deg"), cfg.v("routage.zone")
    hs_max, hs_conf = cfg.v("navire_meteo.hs_max_m"), cfg.v("navire_meteo.hs_confort_m")
    sur_route = set(chemin or [])
    case = lambda lat, lon: (round((lat - z["lat_min"]) / pas), round((lon - z["lon_min"]) / pas))
    ports = {case(a["lat"], a["lon"]) for n, a in G.nodes(data=True) if a["type"] == "port"}
    lignes = []
    for i in range(round((z["lat_max"] - z["lat_min"]) / pas), -1, -1):
        ligne = f"{z['lat_min'] + i * pas:5.1f} "
        for j in range(round((z["lon_max"] - z["lon_min"]) / pas) + 1):
            n = id_noeud(z["lat_min"] + i * pas, z["lon_min"] + j * pas)
            if n in sur_route:
                c = "o"
            elif (i, j) in ports:
                c = "P"
            elif n not in champ:
                c = "#"
            else:
                c = "X" if champ[n] > hs_max else "~" if champ[n] > hs_conf else "."
            ligne += c
        lignes.append(ligne)
    return "\n".join(lignes)


def phrase_drapeau_rouge(directe: ResultatRoute, sure: ResultatRoute, depart: str, arrivee: str,
                         port_attache: str = "TNLGN") -> str:
    """Une phrase de commandant : que fait-on sur ce tronçon ?

    Correction E5d (17 novembre 2026) : quand le port inaccessible est La Goulette (port
    d'attache), la décision ne passe PAS par Q-B, dont la PLNE ne choisit que les escales
    intermédiaires ; le navire attend au port de départ la première fenêtre sûre (option 1,
    src/weather/real_field.attente_retour).
    """
    nom = lambda p: NOMS_PORTS.get(p, p)
    if sure.statut != "ok":
        if arrivee == port_attache:
            return (f"{nom(depart)} -> {nom(arrivee)} : aucune route sûre, RETOUR IMPOSSIBLE à l'heure publiée. "
                    f"{nom(arrivee)}, port d'attache, n'est pas une variable du choix des escales (Q-B) : le navire "
                    f"attend à {nom(depart)} la première fenêtre sûre (option 1).")
        return (f"{nom(depart)} -> {nom(arrivee)} : aucune route sûre, le port est inaccessible ; "
                f"la décision passe au choix des escales (Q-B).")
    if directe.statut == "ok" and abs(sure.distance_nm - directe.distance_nm) < 1e-6:
        return f"{nom(depart)} -> {nom(arrivee)} : la route directe est sûre ({sure.distance_nm:.0f} milles), on la garde."
    return (f"{nom(depart)} -> {nom(arrivee)} : la route directe touche une mer de {directe.hs_pire_m:.1f} m ; "
            f"le contournement ajoute {sure.distance_nm - directe.distance_nm:.0f} milles "
            f"({sure.duree_h - directe.duree_h:+.1f} h à vitesse constante) et reste sous {sure.hs_pire_m:.1f} m.")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Q-D : routage météo par Dijkstra (étape E5a).")
    ap.add_argument("--grille", action="store_true", help="reconstruit data/waypoints*.csv (global-land-mask)")
    a = ap.parse_args(argv)
    cfg = charger_config()
    if a.grille:
        noeuds, aretes, source = construire_grille(cfg)
        print(f"Grille écrite : {len(noeuds)} noeuds ({(noeuds.type == 'mer').sum()} de mer, "
              f"{(noeuds.type == 'port').sum()} ports), {len(aretes)} arêtes ; ports : {source}")
        return
    G = charger_grille()
    v = cfg.v("planification.v_kn")
    print(f"Q-D : routage météo (Dijkstra), vitesse constante {v:.0f} noeuds, Hs_max = "
          f"{cfg.v('navire_meteo.hs_max_m')} m. Champs de vagues PROVISOIRES (H).\n")
    legs = pd.read_csv(RACINE / "data" / "legs_searoute.csv")
    calme = champ_provisoire(G, cfg, "calme")
    print("Contrôle par mer calme : distance sur la grille contre searoute")
    for r in legs.itertuples():
        d = route(G, calme, cfg, r.from_id, r.to_id).distance_nm
        print(f"  {r.troncon} {r.from_id} -> {r.to_id} : {d:6.1f} contre {r.distance_searoute_nm:6.1f} milles "
              f"({100 * (d / r.distance_searoute_nm - 1):+.1f} %)")
    for nom, dep, arr in (("mistral_lion", "FRMRS", "ESBCN"), ("tempete_sicile", "TNLGN", "ITPMO"),
                          ("mistral_fort", "ITLIV", "FRMRS")):
        champ = champ_provisoire(G, cfg, nom)
        directe, sure = route_directe(G, champ, cfg, dep, arr), route(G, champ, cfg, dep, arr)
        print(f"\nChamp « {nom} » (H) : {dep} -> {arr}")
        print(f"  route directe : {directe.distance_nm:6.1f} milles, {directe.carburant_t:5.1f} t, "
              f"mer la plus forte {directe.hs_pire_m:.1f} m ({directe.statut})")
        if sure.statut == "ok":
            print(f"  route sûre    : {sure.distance_nm:6.1f} milles, {sure.carburant_t:5.1f} t, "
                  f"mer la plus forte {sure.hs_pire_m:.1f} m, {sure.heures_inconfort:.1f} h au-delà du seuil de confort")
        print("  " + phrase_drapeau_rouge(directe, sure, dep, arr))
        print(f"  ports inaccessibles depuis La Goulette : {ports_inaccessibles(G, champ, cfg) or 'aucun'}")
        print(carte_texte(G, champ, cfg, sure.chemin if sure.statut == "ok" else None))


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    main()
