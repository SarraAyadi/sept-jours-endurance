"""Tests du tableau de bord (étapes E6 et E6 bis) : app/.

* Mise en forme (nombres au format anglais, D-E6-10) et chapitres de l'histoire (D-E6-11, D-E6-12, D-E6-18).
* Carte hors ligne (côtes Natural Earth versionnées, D-E6-14) ; scripts des animations encodés (D-E6-15).
* Les calculs relancés par le tableau de bord redonnent exactement les sorties validées de E4 et
  E5 (resultats/e4, resultats/e5) : le tableau de bord n'invente rien.
* Les 5 pages s'exécutent sans erreur (streamlit.testing.AppTest), avec ou sans Neo4j.
* Démonstration sans réseau extérieur : aucune adresse Internet appelée par le code de app/.

Les tests qui lisent resultats/ ou la météo de la grille sont sautés si ces fichiers manquent
(ils ne sont pas versionnés : python -m src.climate, src.models.reglages, src.models.reagir).
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import pytest

RACINE = Path(__file__).resolve().parents[1]
RES = RACINE / "resultats"
GRILLE = RACINE / "data" / "weather" / "grille"

besoin_e4 = pytest.mark.skipif(not (RES / "e4" / "cote_a_cote.csv").exists(), reason="resultats/e4 absent")
besoin_e5 = pytest.mark.skipif(not (RES / "e5" / "sensibilite_hs_max.csv").exists()
                               or not any(GRILLE.glob("*.parquet")), reason="resultats/e5 ou météo de la grille absents")
besoin_tout = pytest.mark.skipif(not all((RES / f).exists() for f in ("e3/climat_total.csv", "e4/cote_a_cote.csv",
                                                                      "e5/sensibilite_hs_max.csv")),
                                 reason="sorties de E3 à E5 absentes")


def test_nombres_au_format_anglais():
    from app.commun import nb, usd
    assert nb(716712.58) == "716,713"
    assert nb(1.0214, 2) == "1.02"
    assert nb(-0.5, 1, signe=True) == "-0.5"
    assert nb(float("nan")) == "–"
    assert usd(5101.4) == "$5,101"


def test_chapitres_de_l_histoire():
    """5 chapitres dans l'ordre de l'histoire, noms et adresses en anglais, le Garage ouvre (D-E6-12, D-E6-18)."""
    from app.commun import CHAPITRES
    assert [c[1] for c in CHAPITRES] == ["Garage", "Calendar", "Tuning", "Red flag", "Briefing"]
    assert [c[3] for c in CHAPITRES] == ["", "calendar", "tuning", "red-flag", "briefing"]
    for _, _, fichier, _ in CHAPITRES:
        assert (RACINE / "app" / fichier).exists(), fichier


def test_carte_hors_ligne():
    """La côte est un fichier du dépôt (Natural Earth, D-E6-14) qui couvre les 6 ports de la boucle."""
    from app import carte
    anneaux = carte.anneaux()
    assert len(anneaux) > 50
    lons = [x for a in anneaux for x, _ in a]
    lats = [y for a in anneaux for _, y in a]
    assert min(lons) <= 0.5 and max(lons) >= 16.5 and min(lats) <= 35.3 and max(lats) >= 45.0
    assert carte.FICHIER_COTE.stat().st_size < 100_000                     # petit fichier versionné
    assert len(carte.troncons()) == 6


def test_scripts_encodes_sans_chevron():
    """Le filtre HTML de Streamlit jette un script qui contient « <s » ou « <br> » : on l'encode (D-E6-15)."""
    import base64
    import re
    from app.animations import encoder_scripts
    js = 'for(let k=1;k<s.length;k++){};e.innerHTML="a<br><span>b</span>";'
    sortie = encoder_scripts(f"<div>x</div><script>{js}</script>")
    corps = re.findall(r"<script>(.*?)</script>", sortie, flags=re.S)
    assert len(corps) == 1 and "<" not in corps[0]
    b64 = re.search(r'atob\("([^"]+)"\)', corps[0]).group(1)
    assert base64.b64decode(b64).decode("utf-8") == js


def test_aucune_adresse_internet_dans_le_tableau_de_bord():
    """Démonstration sans réseau extérieur : aucun appel vers Internet depuis app/.

    Seule exception (D-E6-31) : app/sources.py, le registre des sources, dont les adresses sont des liens
    sur lesquels on clique (ouverts dans un nouvel onglet), jamais chargés par la page. Partout, y compris
    là : aucune ressource chargée depuis Internet (src=, url(), import de requests ou urllib.request)."""
    for f in (RACINE / "app").rglob("*.py"):
        texte = f.read_text(encoding="utf-8")
        if f.name != "sources.py":
            assert not re.search(r"https?://(?!localhost)", texte), f.name
        assert not re.search(r"""(src=|url\()["']?https?://""", texte), f.name
        assert not re.search(r"^\s*(import requests|from requests|import urllib.request|from urllib.request)",
                             texte, re.M), f.name
    conf = (RACINE / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert "gatherUsageStats = false" in conf


@besoin_e4
def test_reglages_recalcul_egal_e4():
    """Page 3 : le recalcul en direct (réglages de config.yaml) = resultats/e4/cote_a_cote.csv."""
    from app import calculs, commun
    cfg = commun.config()
    res = calculs.audit(float(cfg.v("escales.delta_fenetre_h")), float(cfg.v("escales.part_passagers_a_terre")))
    assert calculs.controle_e4(res) < 1e-2                     # 1e-2 USD : arrondi à 4 décimales du fichier
    assert res["flot"]["s_min_h"] == pytest.approx(7.19, abs=0.005)
    from src.models import reglages as rg
    assert rg.escales_saturees(res["B"]) == ["ITPMO", "FRMRS"]


@besoin_e4
def test_reglages_curseurs():
    """Fenêtre nulle : la PL redonne l'horaire publié (gain nul) ; 80 % à terre : escale minimale plus courte."""
    from app import calculs
    assert abs(calculs.audit(0.0, 1.0)["B"].totaux["gain_usd"]) < 1e-3
    assert calculs.flot(0.8)["s_min_h"] < calculs.flot(1.0)["s_min_h"]


@besoin_e5
def test_drapeau_rouge_recalcul_egal_e5():
    """Page 4 : F, Q-B et attente recalculés = resultats/e5/sensibilite_hs_max.csv, 3 semaines x 3 seuils."""
    from app import calculs, commun
    syn = pd.read_csv(RES / "e5" / "sensibilite_hs_max.csv")
    for r in syn.itertuples():
        R = calculs.reagir(r.rejeu, float(r.hs_max_m), commun.signature())
        assert (" ".join(R["F"]) or "aucun") == r.F, (r.rejeu, r.hs_max_m)
        assert R["qb"]["decision"] == r.qb_decision
        assert (R["attente"] is None) == (r.retour_heure_publiee == "possible")
        if R["attente"] is not None and pd.notna(r.attente_h):
            assert R["attente"]["attente_h"] == pytest.approx(float(r.attente_h))
            assert R["attente"]["depart_utc"] == r.depart_retour_utc


@besoin_e5
def test_briefing_m5_egal_e5():
    """Page 5 : plans recommandés par M5 = colonnes m5_* de resultats/e5/sensibilite_hs_max.csv."""
    from app import calculs, commun
    syn = pd.read_csv(RES / "e5" / "sensibilite_hs_max.csv")
    for r in syn.itertuples():
        M = calculs.m5(r.rejeu, float(r.hs_max_m), commun.signature())
        attendu = {j: getattr(r, f"m5_{j}") for j in ("economique", "ponctuel", "confort", "equilibre")
                   if pd.notna(getattr(r, f"m5_{j}"))}
        assert {j: " = ".join(v) for j, v in M.get("recommandes", {}).items()} == attendu, (r.rejeu, r.hs_max_m)


@besoin_tout
@pytest.mark.parametrize("page", ["vues/1_Garage.py", "vues/2_Calendrier.py", "vues/3_Reglages.py",
                                  "vues/4_Drapeau_rouge.py", "vues/5_Briefing.py"])
def test_pages_sans_erreur(page):
    """Chaque page s'exécute de bout en bout (préchauffage compris), sans exception, et suit la maquette :
    un titre d'histoire, un seul bloc « Details », un lien vers le chapitre suivant (D-E6-12)."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(RACINE / "app" / "streamlit_app.py"), default_timeout=300)
    at.run()
    at.switch_page(page)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert sum('<div class="titre-histoire">' in m.value for m in at.markdown) == 1, "titre du chapitre absent"
    assert [e.label for e in at.expander] == ["Details"]
    assert any('<div class="sens">' in m.value for m in at.markdown), "encadré « What it means » absent"
    assert any('class="puzzle' in m.value for m in at.markdown), "carte « The puzzle » absente"


@besoin_tout
@pytest.mark.parametrize("page", ["vues/4_Drapeau_rouge.py", "vues/5_Briefing.py"])
def test_red_flag_et_briefing_9_situations(page):
    """Pages 4 et 5 : les 9 situations (3 semaines x 3 seuils) s'affichent sans exception, « Details » compris
    (le contenu d'un bloc repliable est exécuté même fermé). Erreur trouvée le 20/11/2026 sur 2005 à 5,0 m."""
    from streamlit.testing.v1 import AppTest
    syn = pd.read_csv(RES / "e5" / "sensibilite_hs_max.csv")
    for r in syn.itertuples():
        at = AppTest.from_file(str(RACINE / "app" / "streamlit_app.py"), default_timeout=300)
        at.query_params["rejeu"] = r.rejeu
        at.query_params["hs"] = str(float(r.hs_max_m))
        at.run()
        at.switch_page(page)
        at.run()
        assert not at.exception, (r.rejeu, r.hs_max_m, [e.value for e in at.exception])


def test_cartes_du_puzzle_et_chaine():
    """Chaque carte dit ce qu'on choisit, cherche, respecte (D-E6-20) ; chaque page allume ses boîtes."""
    from app import moteur
    cartes = {"timetable": moteur.carte_timetable(), "flow": moteur.carte_flow(), "route": moteur.carte_route("5.0"),
              "stops": moteur.carte_stops(), "choice": moteur.carte_choice()}
    for cle, html in cartes.items():
        for lib in ("We choose", "We want", "We must"):
            assert lib.lower() in html.lower(), (cle, lib)
        assert moteur.NOM[cle] in html
    assert "5.0 m" in cartes["route"]
    assert "2.5 m" in moteur.carte_calendar("2.5", 19, "1996–2025")
    allumees = {n: [m[1] for m in moteur.MODELES if m[3] == n] for n in range(1, 6)}
    assert allumees[3] == ["Marseille flow", "Timetable puzzle"]
    assert allumees[4] == ["Safe route", "Stops puzzle"]
    assert all(allumees[n] for n in range(1, 6))                    # chaque page allume au moins une boîte
    assert "<script" not in moteur.CSS                               # aucun script : lisible à l'impression


@besoin_e4
def test_tuning_jamais_zero_sur_16_reglages():
    """Page Tuning (D-E6-24) : pour les 16 réglages (fenêtre x part à terre), chaque escale a une règle qui
    la retient, le gros chiffre n'est jamais 0, et le réglage du rapport redonne Palerme 5 101 $ (durée
    minimale). Avant la correction, le gros chiffre valait 0 dans 11 réglages sur 16."""
    from app import calculs
    vus = set()
    for delta in (0.0, 0.5, 1.0, 2.0):
        for part in (0.6, 0.8, 0.9, 1.0):
            res = calculs.audit(delta, part)
            ordre = list(res["q4"].to_id[:-1])
            v = calculs.valeur_heure(res["B"], ordre)
            assert len(v) == 5 and (v.valeur_usd_h > 0).all(), (delta, part, v)
            ved = calculs.chiffre_vedette(v)
            assert ved.valeur_usd_h > 0
            vus.add((ved.port_id, round(float(ved.valeur_usd_h))))
            if (delta, part) == (1.0, 1.0):
                assert ved.port_id == "ITPMO" and ved.regle == "minimum stop"
                assert abs(ved.valeur_usd_h - 5101.49) < 1
    assert len(vus) >= 4                                            # le gros chiffre change avec le réglage


@besoin_tout
@pytest.mark.parametrize("fenetre,terre", [("1", "1"), ("0.5", "1"), ("1", "0.9"), ("2", "0.6")])
def test_page_tuning_par_l_adresse(fenetre, terre):
    """La page Tuning s'ouvre sur le scénario de l'adresse (?fenetre=&terre=) sans exception (D-E6-24)."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(RACINE / "app" / "streamlit_app.py"), default_timeout=300)
    at.query_params["fenetre"], at.query_params["terre"] = fenetre, terre
    at.run()
    at.switch_page("vues/3_Reglages.py")
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    scen = any('class="scenario"' in m.value for m in at.markdown)
    assert scen == ((fenetre, terre) != ("1", "1"))                # cadre « Scenario » hors réglage du rapport
