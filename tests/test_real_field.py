"""Tests de src/weather/real_field.py et du branchement de la météo réelle (aucun accès réseau).

La météo « réelle » est fabriquée : un fichier au format de fetch_grid (data/weather/grille/
harry_2026.parquet) écrit dans un dossier temporaire, sur la vraie grille de 386 noeuds.
Contrôle principal : une météo réelle égale, à toute heure, au champ analytique
`tempete_sicile` doit redonner EXACTEMENT les résultats de E5b (00.14).

Lancement : python -m pytest tests/test_real_field.py -q
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import numpy as np
import pandas as pd
import pytest

from src.config import CARBURANT_PROVISOIRE, charger_config
from src.models import call_selection as cs
from src.models import infeasibility as inf
from src.models import multiobjective as mo
from src.models import routing as ro
from src.weather import real_field as rf

HEURES = pd.date_range("2026-01-14", "2026-01-25 23:00", freq="h")      # période de fetch_grid --harry
T0 = pd.Timestamp("2026-01-15 17:00")                                  # appareillage rejoué (UTC)


@pytest.fixture(scope="module")
def cfg():
    return charger_config().avec(CARBURANT_PROVISOIRE)      # repères calculés à la main (H)


@pytest.fixture(scope="module")
def G():
    return ro.charger_grille()


def ecrire_meteo(dossier: Path, hs: pd.DataFrame, periode: str = "harry_2026"):
    """Écrit un tableau heure x noeud au format long de fetch_grid."""
    (dossier / "data" / "weather" / "grille").mkdir(parents=True, exist_ok=True)
    t = hs.rename_axis(index="time_utc", columns="noeud").stack().rename("hs_m").reset_index()
    t["dir_deg"], t["tp_s"] = 270.0, 6.0
    t[["noeud", "time_utc", "hs_m", "dir_deg", "tp_s"]].to_parquet(
        dossier / "data" / "weather" / "grille" / f"{periode}.parquet", index=False)


def meteo_constante(champ: dict) -> pd.DataFrame:
    return pd.DataFrame({n: np.full(len(HEURES), v) for n, v in champ.items()}, index=HEURES)


@pytest.fixture()
def racine(tmp_path, monkeypatch):
    """Dossier temporaire lu à la place du dépôt pour la météo de la grille."""
    monkeypatch.setattr(rf, "DOSSIER_RACINE", tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "troncons_horaire_utc.csv").write_bytes(
        (RACINE / "data" / "troncons_horaire_utc.csv").read_bytes())
    return tmp_path


# --- rejeu et lecture ---

def test_rejeu_periode_et_depart(cfg, racine):
    assert rf.rejeu(cfg, "harry") == ("harry_2026", T0)
    assert rf.rejeu(cfg, "reel:harry") == ("harry_2026", T0)
    assert rf.rejeu(cfg, "2003-12-04") == ("semaine_2003-12-04", pd.Timestamp("2003-12-04 17:00"))
    with pytest.raises(KeyError):
        rf.rejeu(cfg, "tempete_inconnue")


def test_meteo_absente_donne_la_commande(cfg, G, racine):
    with pytest.raises(rf.MeteoAbsente, match="fetch_grid --harry"):
        rf.charger_meteo("harry_2026", G)
    with pytest.raises(rf.MeteoAbsente, match="fetch_grid --semaine 2003-12-04"):
        ro.champ_scenario(G, cfg, "reel:2003-12-04", "TNLGN")


def test_noeuds_sans_donnee_completes_par_le_voisin(cfg, G, racine):
    calme = ro.champ_provisoire(G, cfg, "calme")
    hs = meteo_constante(calme)
    hs["W_38.5_12.5"] = hs["W_38.5_11.5"] = 4.0               # les deux voisins les plus proches (23,5 milles)
    ecrire_meteo(racine, hs.drop(columns=["W_38.5_12.0", "W_35.0_15.0"]))
    m = rf.charger_meteo("harry_2026", G)
    assert m.hs.shape == (12 * 24, 386) and set(m.remplis) == {"W_38.5_12.0", "W_35.0_15.0"}
    assert m.remplis["W_38.5_12.0"] in ("W_38.5_12.5", "W_38.5_11.5") and (m.hs["W_38.5_12.0"] == 4.0).all()


# --- champ d'un tronçon : heure de passage ---

def test_heure_de_passage_calculee_a_la_main(cfg, G, racine):
    """Un grain de 6 m dure une heure à un noeud : il ne compte que si le navire y passe à ± 3 h."""
    n = "W_38.0_12.0"
    d = rf.distances_calmes(G, "TNLGN")[n]
    v = cfg.v("planification.v_kn")
    h_passage = 24 + 17 + d / v                                  # indice dans la série (début le 14 à 00:00)
    hs = meteo_constante(ro.champ_provisoire(G, cfg, "calme"))
    hs.iloc[round(h_passage) + 6, hs.columns.get_loc(n)] = 6.0   # 6 h après le passage
    ecrire_meteo(racine, hs)
    m = rf.charger_meteo("harry_2026", G)
    champ = lambda **k: rf.champ_troncon(G, cfg, m, T0, "TNLGN", 0.0, "ITPMO", **k)[n]
    assert champ() == 0.5                                        # mode passage, marge 3 h : le grain arrive après
    assert champ(marge_h=7.0) == 6.0
    assert champ(mode="pire") == 6.0                             # 6 h après le passage, encore pendant la traversée
    assert champ(mode="depart") == 0.5
    # le tronçon suivant part 23 h plus tard : le grain est passé depuis longtemps
    assert rf.champ_troncon(G, cfg, m, T0, "ITPMO", 23.0, "ITNAP")[n] == 0.5
    with pytest.raises(ValueError, match="hors de la période"):
        rf.champ_troncon(G, cfg, m, T0, "TNLGN", 300.0)
    with pytest.raises(ValueError, match="Mode inconnu"):
        rf.champ_troncon(G, cfg, m, T0, "TNLGN", mode="moyenne")


# --- branchement : météo réelle égale au champ analytique -> résultats de E5b inchangés ---

def test_champ_scenario_noms(cfg, G, racine):
    assert ro.champ_scenario(G, cfg, "tempete_sicile") == ro.champ_provisoire(G, cfg, "tempete_sicile")
    ecrire_meteo(racine, meteo_constante(ro.champ_provisoire(G, cfg, "tempete_sicile")))
    assert ro.champ_scenario(G, cfg, "reel:harry", "TNLGN", 0.0, "ITPMO") == ro.champ_provisoire(G, cfg, "tempete_sicile")
    with pytest.raises(ValueError):
        ro.champ_scenario(G, cfg, "reel:harry")


def test_infaisabilite_sur_meteo_reelle_redonne_00_14(cfg, G, racine):
    ecrire_meteo(racine, meteo_constante(ro.champ_provisoire(G, cfg, "tempete_sicile")))
    cfg2, nom = rf.scenario_infaisabilite(cfg, "harry", ("TNLGN", "ITPMO"), v_max_kn=16.0)
    sc, p1, cert, phrases, _ = inf.diagnostiquer_scenario(cfg2, nom, G)
    ref, p1_ref, *_ = inf.diagnostiquer_scenario(cfg, "mer_forte_16_noeuds", G)
    assert sc.detour_nm == pytest.approx(69.63, abs=0.1) and sc.detour_nm == pytest.approx(ref.detour_nm)
    assert p1.valeur == pytest.approx(1.34, abs=0.01) and p1.valeur == pytest.approx(p1_ref.valeur)
    assert cert.valide and any("1,34 h" in p for p in phrases)
    # sans plafond de vitesse : tenable, comme en 00.14
    cfg3, nom3 = rf.scenario_infaisabilite(cfg, "harry", ("TNLGN", "ITPMO"))
    assert inf.diagnostiquer_scenario(cfg3, nom3, G)[1].faisable
    assert set(cfg.v("infaisabilite.scenarios")) < set(cfg2.v("infaisabilite.scenarios"))   # cfg d'origine intacte


def test_m5_sur_meteo_reelle_redonne_00_14(cfg, G, racine):
    ecrire_meteo(racine, meteo_constante(ro.champ_provisoire(G, cfg, "tempete_sicile")))
    sit = {**cfg.v("multiobjectif.situation"), "champ": "reel:harry"}       # mêmes 36 h que la situation (H)
    reel = {p.nom: p for p in mo.plans_candidats(cfg, G, sit)}
    prov = {p.nom: p for p in mo.plans_candidats(cfg, G)}
    for nom, p in prov.items():
        assert reel[nom].admissible == p.admissible
        if p.admissible:
            assert reel[nom].carburant_t == pytest.approx(p.carburant_t)
            assert reel[nom].confort_h == pytest.approx(p.confort_h)
    assert reel["contournement_retard"].carburant_t == pytest.approx(510.53, abs=0.05)   # 18/11 : 510,2 -> 510,53 t


# --- ports fermés ---

def test_ports_fermes_mer_calme(cfg, G, racine):
    ecrire_meteo(racine, meteo_constante(ro.champ_provisoire(G, cfg, "calme")))
    fermes, detail, retour = rf.ports_fermes(G, cfg, "harry")
    assert fermes == [] and retour and detail.accessible.all()
    assert len(detail) == 15 and list(detail.creneau.unique()) == ["ITPMO", "ITNAP", "ITLIV", "FRMRS", "ESBCN"]
    assert (detail.detour_nm.abs() < 1e-6).all()
    assert list(detail.origine.unique()) == ["TNLGN", "ITPMO", "ITNAP", "ITLIV", "FRMRS"]


def test_palerme_ferme_le_jour_de_son_creneau_seulement(cfg, G, racine):
    """7 m aux abords de Palerme du 15 au 16 janvier : Palerme fermé ; la même mer le 20 ne ferme rien."""
    abords = list(G.neighbors("ITPMO"))
    for jours, attendu in ((slice("2026-01-15", "2026-01-16"), ["ITPMO"]), (slice("2026-01-20", "2026-01-20"), [])):
        hs = meteo_constante(ro.champ_provisoire(G, cfg, "calme"))
        hs.loc[jours, abords] = 7.0
        ecrire_meteo(racine, hs)
        fermes, detail, retour = rf.ports_fermes(G, cfg, "harry")
        assert fermes == attendu and retour
        if attendu:
            d = detail.set_index("candidat")
            assert not d.loc["ITPMO", "accessible"] and d.loc["ITCAG@ITPMO", "accessible"]
            assert d.loc["ITPMO", "hs_acces_escale_max_m"] == 7.0
            # Palerme sautée : le créneau de Naples se juge depuis La Goulette, départ à 17:00 UTC
            assert d.loc["ITNAP", "origine"] == "TNLGN" and d.loc["ITNAP", "depart_utc"] == "2026-01-15T17:00Z"
            # F passe tel quel à Q-B : la PLNE remplace Palerme par Cagliari (00.13)
            inst, plne, dfs, _ = cs.resoudre_scenario(cfg, fermes)
            assert plne.remplacees == {"ITPMO": "ITCAG@ITPMO"} and plne.objectif == pytest.approx(dfs.objectif)
            sit = rf.situation_m5(cfg, "harry", fermes, detail)
            assert sit["port_menace"] == "ITPMO" and sit["champ"] == "reel:harry" and sit["duree_h"] == float("inf")


def test_programme_principal(cfg, G, racine, capsys):
    ecrire_meteo(racine, meteo_constante(ro.champ_provisoire(G, cfg, "tempete_sicile")))
    assert rf.main(["--rejeu", "harry"]) == 0
    sortie = capsys.readouterr().out
    assert "F = aucun" in sortie and "La Valette" in sortie and "contournement" in sortie
    assert (racine / "resultats" / "e5c" / "ports_fermes_harry.csv").exists()
    assert rf.main(["--rejeu", "2003-12-04"]) == 1                       # semaine pas encore téléchargée


def test_option_rejeu_des_programmes_de_e5b(cfg, G, racine, capsys):
    """python -m src.models.infeasibility --rejeu harry et python -m src.models.multiobjective --rejeu harry."""
    assert inf.main(["--rejeu", "harry"]) == 1 and mo.main(["--rejeu", "harry"]) == 1     # météo pas téléchargée
    assert capsys.readouterr().out.count("python -m src.data.fetch_grid --harry") == 2
    ecrire_meteo(racine, meteo_constante(ro.champ_provisoire(G, cfg, "tempete_sicile")))
    assert inf.main(["--rejeu", "harry"]) == 0
    sortie = capsys.readouterr().out
    assert "TNLGN -> ITPMO : contournement +69.6 milles ; plafond de 16 noeuds (H)" in sortie and "1,34 h" in sortie
    assert "ITLIV -> FRMRS : route directe sûre" in sortie
    assert mo.main(["--rejeu", "harry"]) in (0, None)
    assert "M5 sur la météo réelle" in capsys.readouterr().out
