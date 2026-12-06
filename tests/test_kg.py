"""Tests de l'étape E2 (graphe de connaissances) : src/kg/ et neo4j/*.cypher.

Lancement : python -m pytest tests/test_kg.py -q

Deux familles :
- tests sans base de données (préparation des CSV, découpage des fichiers Cypher, calculs
  de zones faits à la main) : tournent partout, Windows compris ;
- tests d'intégration sur FalkorDB embarqué (banc d'essai Cypher, paquet falkordblite) :
  sautés si le paquet n'est pas installé (cas de Windows). Le contrôle qui fait foi sur le
  vrai Neo4j est scripts/verifier_graphe.py.
"""
import shutil
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))
sys.path.insert(0, str(RACINE / "scripts"))

import pandas as pd
import pytest

from src.config import charger_config
from src.kg import preparation as pm
from src.kg.client import requetes_du_fichier


@pytest.fixture(scope="module")
def cfg():
    return charger_config()


@pytest.fixture(scope="module")
def prep(cfg):
    return pm.preparer(cfg, RACINE, avec_meteo=False)


# --------------------------------------------------------------------------- fichiers Cypher

def test_fichiers_cypher_decoupes():
    s = requetes_du_fichier("01_schema.cypher")
    c = requetes_du_fichier("02_load.cypher")
    q = requetes_du_fichier("03_queries.cypher")
    assert len(s) == 12 and all(v.startswith("CREATE") for v in s.values())
    assert list(c)[:2] == ["navire", "ports"] and len(c) == 14
    for nom in ("Q1_PORTS_COMPATIBLES", "Q2_REGLES_APPLICABLES", "Q3_ZONES_SENSIBLES", "Q4_ENTREES_MODELES",
                "Q5_ECRIRE_SCENARIO", "ALERTE_REGLEMENTAIRE", "M4_STATUTS_TRONCONS", "TRACE_SCENARIO"):
        assert nom in q
    for v in list(c.values()) + list(q.values()):
        assert not v.rstrip().endswith(";") and "\n//" not in v       # commentaires et « ; » retirés


# --------------------------------------------------------------------------- préparation

def test_ports_reels(prep):
    p = prep.tables["ports"].set_index("id")
    assert len(p) == 14 and p.loc["TNLGN", "max_draft_m"] == 8.8 and pd.isna(p.loc["TNLGN", "max_loa_m"])
    assert (p.loc["ESBCN", "max_loa_unlimited"], p.loc["ITGOA", "max_loa_unlimited"]) == ("true", "true")
    assert p.loc["ITLIV", "max_loa_unlimited"] == "false" and p.loc["ITLIV", "max_loa_m"] == 360
    assert p.loc["FRMRS", "shore_power"] == "true" and p.loc["ESBCN", "shore_power"] == "false"   # config (H)
    assert p.loc["TNLGN", "eu"] == "false" and p.loc["TNLGN", "cruise_value_type"] == "T"


def test_navire_valeurs_config(prep, cfg):
    n = prep.tables["navire"].iloc[0]
    assert n.pax_max == cfg.v("navire.pax_max") == 5714 and n.hs_max_m == 5.0 and n.draft_m == 8.75
    # fuel_hotel_tph n'est plus (H) depuis la calibration EU MRV (D-E4-09, 19/11/2026)
    assert set(n.proprietes_h.split(";")) == {"v_min_kn", "hs_comfort_m", "hs_max_m"}
    assert n.fuel_hotel_tph == cfg.v("carburant.f_hotel_tph") == 2.648


def test_regles_et_applique(prep):
    r = prep.tables["reglementations"]
    assert len(r) == 8 + 14 and "PORT_ACCESS" not in set(r.id)
    a = prep.tables["applique"]
    assert len(a) == 47                                    # 13 + 14 + 1 + 14 + 5 (verifier_graphe.py)
    assert set(a[a.reg_id == "EU_ETS_MARITIME"].cible_id) == set(prep.tables["ports"].id) - {"TNLGN"}


def test_troncons_et_next(prep):
    t = prep.tables["troncons"]
    assert list(t.troncon) == [f"T{k}" for k in range(1, 7)]
    assert t.distance_nm.sum() == pytest.approx(1594.1) and t.mer_h.sum() == pytest.approx(110.0)
    assert list(t.eta_window_start_h) == [13.0, 34.5, 61.0, 86.0, 108.0, 157.0]
    n = prep.tables["next_troncons"]
    assert n.iloc[-1].to_dict() == {"from_id": t.id.iloc[-1], "to_id": t.id.iloc[0], "port_id": "TNLGN",
                                    "escale_h": 10.0, "croisiere_suivante": "true"}


def test_croisements_calcul_a_la_main(prep):
    import verifier_graphe as vg
    c = prep.tables["croisements"]
    for t, zones in vg.ATTENDU_ZONES.items():
        obt = c[(c.leg_id.str.endswith(t)) & (c.cible_label == "WeatherZone")].set_index("cible_id").share
        assert set(obt.index) == set(zones)
        for z, p in zones.items():
            if p is not None:
                assert obt[z] == pytest.approx(p, abs=vg.TOL_PART)


def test_part_rectangle_segment_simple():
    # Segment le long de l'équateur de lon 0 à 2 ; rectangle lon 1 à 3 : la moitié du segment.
    r = [{"lat_min": -1, "lat_max": 1, "lon_min": 1, "lon_max": 3}]
    assert pm.parts_par_rectangle([[0, 0], [0, 2]], r)[0] == pytest.approx(0.5, abs=0.01)


def test_stats_zones_a_la_main(cfg):
    """2 noeuds dans le golfe du Lion, 3 heures ; valeurs choisies : max 3,0 ; moyenne 2,0 ; 2 sur 6 >= 2,5."""
    wp = pd.DataFrame([{"id": "A", "lat": 42.5, "lon": 4.0, "type": "mer"},
                       {"id": "B", "lat": 43.0, "lon": 5.0, "type": "mer"},
                       {"id": "C", "lat": 40.0, "lon": 2.0, "type": "mer"}])        # C : Baléares
    t0 = pd.Timestamp("2026-01-15 17:00", tz="UTC")
    h = [t0 + pd.Timedelta(hours=k) for k in range(4)]                            # la 4e heure sort de la fenêtre
    lignes = [("A", h[0], 1.0), ("A", h[1], 2.0), ("A", h[2], 3.0), ("A", h[3], 9.0),
              ("B", h[0], 1.5), ("B", h[1], 1.5), ("B", h[2], 3.0), ("C", h[0], 4.0)]
    g = pd.DataFrame(lignes, columns=["noeud", "time_utc", "hs_m"])
    s = {x["zone_id"]: x for x in pm.stats_zones(g, wp, pm.zones_reference(RACINE), t0, h[2], 2.5)}
    assert (s["WZ_LION"]["hs_m"], s["WZ_LION"]["hs_mean_m"], s["WZ_LION"]["part_inconfort"]) == (3.0, 2.0, round(2 / 6, 4))
    assert s["WZ_BALEARIC"]["hs_m"] == 4.0 and s["WZ_SICILY"]["hs_m"] is None


def test_scenario_absent_ou_trop_court(cfg, tmp_path):
    """Parquet absent : message ; parquet trop court : scénario sauté (jamais de valeur prolongée)."""
    racine = copie_minimale(tmp_path)
    legs = pm.troncons(cfg, racine)
    zref = pm.zones_reference(racine)
    c = cfg.avec({"graphe.scenarios_meteo": ["harry"]})
    sorties, msgs = pm.zones_scenarios(c, legs, zref, racine)
    assert sorties == {} and "absent" in msgs[0]
    ecrire_grille_fictive(racine, debut="2026-01-14", fin="2026-01-18")          # s'arrête avant le 22 janvier
    sorties, msgs = pm.zones_scenarios(c, legs, zref, racine)
    assert sorties == {} and "ne couvre pas" in msgs[0]


# --------------------------------------------------------------------------- outils de test

def copie_minimale(tmp_path: Path) -> Path:
    """Copie du dépôt réduite à ce que lisent le chargeur et le script de vérification."""
    racine = tmp_path / "depot"
    for d in ("data/kg", "neo4j"):
        shutil.copytree(RACINE / d, racine / d, ignore=shutil.ignore_patterns("genere"))
    for f in ("horaire_publie_utc.csv", "legs_searoute.csv", "waypoints.csv", "waypoints_next.csv",
              "troncons_horaire_utc.csv", "ports.csv", "ports_q1_apercu.csv"):
        shutil.copy(RACINE / "data" / f, racine / "data" / f)
    shutil.copy(RACINE / "config.yaml", racine / "config.yaml")
    return racine


def ecrire_grille_fictive(racine: Path, debut="2026-01-14", fin="2026-01-25") -> pd.DataFrame:
    """Météo FICTIVE (tests seulement) au format de fetch_grid : Hs = 1 + latitude - 38, plus 2 m
    dans le golfe du Lion le 18 janvier. Donne des valeurs différentes par zone, calculables."""
    wp = pd.read_csv(racine / "data" / "waypoints.csv").query("type == 'mer'")
    heures = pd.date_range(f"{debut} 00:00", f"{fin} 23:00", freq="h", tz="UTC")
    lignes = []
    for n in wp.itertuples():
        base = max(0.2, 1 + n.lat - 38)
        lion = 42.0 <= n.lat < 43.5 and 3.0 <= n.lon < 6.0
        for t in heures:
            lignes.append((n.id, t, round(base + (2.0 if lion and t.day == 18 else 0.0), 2), 0.0, 6.0))
    g = pd.DataFrame(lignes, columns=["noeud", "time_utc", "hs_m", "dir_deg", "tp_s"])
    (racine / "data" / "weather" / "grille").mkdir(parents=True, exist_ok=True)
    g.to_parquet(racine / "data" / "weather" / "grille" / "harry_2026.parquet", index=False)
    return g


def ports_fictifs(racine: Path) -> pd.DataFrame:
    """data/ports.csv FICTIF (tests seulement) : La Goulette n'admet que 8,5 m (< 8,75 m), Barcelone
    limitée à 300 m (< 315,83 m), La Valette inconnue, les autres compatibles (12 m, 400 m)."""
    p = pd.read_csv(RACINE / "data" / "ports.csv")
    p["max_draft_m"], p["max_loa_m"], p["max_loa_unlimited"] = 12.0, 400.0, False
    p.loc[p.id == "TNLGN", "max_draft_m"] = 8.5
    p.loc[p.id == "ESBCN", "max_loa_m"] = 300.0
    p.loc[p.id == "MTMLA", ["max_draft_m", "max_loa_m"]] = None
    p.to_csv(racine / "data" / "ports.csv", index=False)
    return p


# --------------------------------------------------------------------------- intégration (FalkorDB)

import kg_falkordb  # noqa: E402

LIEN = kg_falkordb.DOSSIER_IMPORT


@pytest.fixture
def falkor_sur(request):
    """Client FalkorDB dont LOAD CSV lit le dossier data/ de la racine donnée (lien symbolique)."""
    try:
        import redislite.falkordb_client  # noqa: F401
    except Exception:
        pytest.skip("falkordblite absent (normal sous Windows) : banc d'essai Cypher indisponible")
    if not LIEN.is_symlink():
        pytest.skip(f"{LIEN} n'est pas un lien symbolique vers data/ : banc d'essai non configuré")
    ancien = LIEN.resolve()
    clients = []

    def ouvrir(racine: Path):
        LIEN.unlink()
        LIEN.symlink_to(racine / "data")
        kg = kg_falkordb.KGFalkor()
        clients.append(kg)
        return kg

    yield ouvrir
    for kg in clients:
        kg.close()
    LIEN.unlink()
    LIEN.symlink_to(ancien)


def test_integration_depot_reel(falkor_sur, cfg):
    """Données du dépôt (sans météo) : tous les contrôles du script de vérification passent."""
    import verifier_graphe as vg
    from src.kg import chargeur
    kg = falkor_sur(RACINE)
    chargeur.charger(kg, cfg, RACINE, avec_meteo=False, journal=lambda *a: None)
    r = vg.verifier(kg, cfg, RACINE)
    assert not r.echecs, r.echecs


def test_integration_ports_et_meteo_fictifs(falkor_sur, cfg, tmp_path, monkeypatch):
    """Avec des ports et une météo Harry fictifs : accès en violation, zones par scénario."""
    import verifier_graphe as vg
    from src.kg import chargeur, requetes as rq
    racine = copie_minimale(tmp_path)
    ports_fictifs(racine)
    ecrire_grille_fictive(racine)
    c = cfg.avec({"graphe.scenarios_meteo": ["harry"]})
    monkeypatch.setattr(pm, "RACINE", racine)
    kg = falkor_sur(racine)
    res = chargeur.charger(kg, c, racine, journal=lambda *a: None)
    assert res["noeuds"]["WeatherZone"] == 10 and res["relations"]["CROSSES"] == 19 + 9
    assert res["relations"]["COMPATIBLE_WITH"] == 11                              # 14 - TNLGN - ESBCN - MTMLA
    q1 = rq.q1_ports(kg, c).set_index("id")
    assert (q1.loc["TNLGN", "statut"], q1.loc["ESBCN", "statut"], q1.loc["MTMLA", "statut"]) == \
           ("incompatible", "incompatible", "inconnu")
    assert q1.loc["TNLGN", "marge_profondeur_m"] == pytest.approx(8.5 - 8.75, abs=0.01)         # -0,25 m
    al = rq.alerte(kg, c)
    assert al.statut.iloc[0] == "violation"                                       # violations en tête
    assert set(al[al.statut == "violation"].regle) == {"PORT_ACCESS_TNLGN", "PORT_ACCESS_ESBCN"}
    # Météo fictive : Hs = 1 + lat - 38 ; Lion +2 m le 18 janvier (dans la croisière du 15 au 22).
    # Lion : lat max des noeuds de mer dans [42 ; 43,5[ = 43,0 -> 1 + 5 + 2 = 8,0 m (DANGER)
    z = kg.df("MATCH (w:WeatherZone {scenario: 'harry'}) RETURN w.zone_id AS z, w.hs_m AS hs")
    hs = dict(zip(z.z, z.hs.round(2)))
    assert hs["WZ_LION"] == pytest.approx(8.0) and hs["WZ_SICILY"] == pytest.approx(1 + 37.5 - 38)
    q3 = rq.q3_zones(kg, c, "harry")
    assert set(zip(q3.troncon, q3.zone, q3.niveau)) >= {("T4", "WZ_LION", "DANGER"), ("T5", "WZ_LION", "DANGER")}
    # Scénario réel (fictif ici) : second calcul pandas du script = valeurs du graphe
    r = vg.Rapport()
    vg.c7_scenarios_reels(kg, c, r, racine)
    assert r.lignes and not r.echecs, r.echecs


def test_integration_e4_e5_sur_le_graphe(falkor_sur, cfg):
    """E4 : Q4 et HORAIRE_PUBLIE redonnent les fichiers de E1 ; E5 : Q5 écrit Scenario et TRIGGERED_BY."""
    from src.kg import chargeur, requetes as rq
    from src.models import reagir, reglages
    kg = falkor_sur(RACINE)
    chargeur.charger(kg, cfg, RACINE, avec_meteo=False, journal=lambda *a: None)
    hs = {f"T{k}": 0.5 + k / 10 for k in range(1, 7)}
    q4, hor, c = reglages.entrees_graphe(kg, cfg, hs)
    assert c["identique"] and list(q4.hs) == list(hs.values())
    res = reglages.regler(kg, cfg, hs)
    assert reglages.ecrire_q5(kg, cfg, res) == 2
    assert reglages.escales_saturees(res.B) == ["ITPMO", "FRMRS"]
    r = {"rejeu": "harry", "hs_max_m": 4.0, "F": ["ESBCN"], "retour_possible": True, "attente": None,
         "qb_decision": "Barcelone -> Tarragone", "qb_cout_usd": 1.0, "phase1": pd.DataFrame(), "m5": None}
    n = reagir.ecrire_q5(kg, cfg, r)
    assert n == 1                                   # aucune zone « harry » chargée ici : seul le port fermé
    t = rq.trace(kg, "E5_harry_hs4.0")
    assert list(t.declencheur) == ["ESBCN"] and "T5" in list(t.troncons[0])
    sc = kg.df("MATCH (s:Scenario)-[:EVALUATES]->(:Route) RETURN s.id AS id ORDER BY id")
    assert list(sc.id) == ["E4_audit_110h_fixees", "E4_audit_escales_raccourcies", "E5_harry_hs4.0"]


def test_client_neo4j_injoignable():
    """Neo4j absent : message clair (ConnexionImpossible), pas une trace du pilote."""
    from src.kg.client import ConnexionImpossible, KG
    with pytest.raises(ConnexionImpossible, match="docker compose up -d"):
        KG(uri="bolt://localhost:1", password="x")


def test_point_dans_polygone_pssa():
    """Polygone officiel de la PSSA : Marseille et le golfe de Gênes dedans ; Palerme, Naples et
    le sud de la Sardaigne dehors (lus sur la carte de MEPC.380(80))."""
    zp = pd.read_csv(RACINE / "data" / "kg" / "zones_polygones.csv").sort_values("ordre")
    s = list(zip(zp.lat, zp.lon))
    for lat, lon in [(43.0, 5.0), (44.0, 9.0), (41.2, 2.5), (42.5, 10.5)]:
        assert pm.dans_polygone(lat, lon, s)
    for lat, lon in [(38.5, 13.0), (40.5, 14.0), (38.5, 8.5), (40.0, 5.0)]:
        assert not pm.dans_polygone(lat, lon, s)
