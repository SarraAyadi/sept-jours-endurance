"""Tests hors ligne de src/data/fetch_ports.py.

Le CSV ci-dessous imite le format du fichier officiel UpdatedPub150.csv (mêmes
noms de colonnes). Ses VALEURS SONT FICTIVES, choisies pour tester les cas
difficiles : code UN/LOCODE avec espace, port absent, port trouvé par son nom,
entrées en double, coordonnées en degrés-minutes, valeurs 0 (= non renseigné),
virgule décimale.

Lancement : python -m pytest tests/test_fetch_ports.py -q   ou   python tests/test_fetch_ports.py
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import pytest

from src.data import fetch_ports as fp

ENTETE = ("OID_,World Port Index Number,Region Name,Main Port Name,Alternate Port Name,UN/LOCODE,"
          "Country Code,World Water Body,Latitude,Longitude,Tidal Range (m),Entrance Width (m),"
          "Channel Depth (m),Anchorage Depth (m),Cargo Pier Depth (m),Oil Terminal Depth (m),"
          "Maximum Vessel Length (m),Maximum Vessel Beam (m),Maximum Vessel Draft (m),Harbor Size,"
          "Harbor Type,Shelter Afforded,Entrance Restriction - Heavy Swell,Overhead Limits")
LIGNES = [
    # Palerme : trouvé par UN/LOCODE « IT PMO » ; longueur max inconnue (0)
    "1,1001,Italy,Palermo,,IT PMO,Italy,Mediterranean Sea,38.1333,13.3667,0,0,12.5,20,11,0,0,0,0,Medium,Coastal,Good,No,N",
    # Naples : tout renseigné, compatible
    "2,1002,Italy,Napoli,Naples,IT NAP,Italy,Tyrrhenian Sea,40.8333,14.2667,0,0,15,30,12.2,0,340,50,10.5,Large,Coastal,Good,No,N",
    # La Goulette : pas de code, trouvée par son nom ; Tunis : même pays, plus loin
    "3,1003,Tunisia,La Goulette,Halq al Wadi,,Tunisia,Gulf of Tunis,36.8167,10.3,0,0,9.5,12,9.4,0,320,0,0,Medium,Coastal,Good,No,N",
    "4,1004,Tunisia,Tunis,,TN TUN,Tunisia,Gulf of Tunis,36.8,10.18,0,0,6,8,6.5,0,180,0,0,Small,Canal,Good,No,N",
    # Gênes : deux entrées avec le même code ; la bonne est « Genova »
    "5,1005,Italy,Genova Sestri Ponente,,IT GOA,Italy,Ligurian Sea,44.42,8.85,0,0,8,10,8,0,200,0,0,Small,Coastal,Good,No,N",
    "6,1006,Italy,Genova,Genoa,IT GOA,Italy,Ligurian Sea,44.4,8.9333,0,0,15,25,15,0,360,0,0,Large,Coastal,Good,No,N",
    # Marseille : coordonnées en degrés-minutes, virgule décimale
    "7,1007,France,Marseille,,FR MRS,France,Mediterranean Sea,43°18'N,5°22'E,0,0,\"14,5\",20,12,0,350,0,0,Large,Coastal,Good,No,N",
    # Toulon : profondeurs inconnues (0)
    "8,1008,France,Toulon,,FR TLN,France,Mediterranean Sea,43.1167,5.9167,0,0,0,0,0,0,0,0,0,Medium,Coastal,Excellent,No,N",
    # Livourne : quai trop peu profond pour le Meraviglia (9 m < 9,625 m)
    "9,1009,Italy,Livorno,Leghorn,IT LIV,Italy,Ligurian Sea,43.55,10.3,0,0,11,15,9,0,330,0,0,Large,Coastal,Good,No,N",
]


def _ecrire(tmp):
    p = Path(tmp) / "data" / "raw"
    p.mkdir(parents=True)
    (p / "UpdatedPub150.csv").write_text(ENTETE + "\n" + "\n".join(LIGNES) + "\n", encoding="utf-8")


def test_extraction_et_q1():
    """Repli sur le WPI seul (pas de data/ports_croisiere.csv) : min(chenal, quai de commerce) / 1,10 (H)."""
    with tempfile.TemporaryDirectory() as tmp:
        _ecrire(tmp)
        fp.main([], racine=Path(tmp))
        ports = pd.read_csv(Path(tmp) / "data" / "ports.csv").set_index("id")
        q1 = pd.read_csv(Path(tmp) / "data" / "ports_q1_apercu.csv").set_index("id")
        assert len(ports) == 14
        assert ports.loc["ITPMO", "wpi_methode"] == "UN/LOCODE"
        assert pd.isna(ports.loc["ITPMO", "max_loa_m"])                     # 0 dans le WPI -> inconnu
        assert q1.loc["ITPMO", "statut_q1"] == "inconnu"
        assert ports.loc["TNLGN", "wpi_methode"].startswith("nom")
        assert ports.loc["TNLGN", "wpi_name"] == "La Goulette"               # pas Tunis
        assert ports.loc["ITGOA", "wpi_name"] == "Genova"                    # pas Sestri Ponente
        assert abs(ports.loc["FRMRS", "lat"] - 43.3) < 1e-6 and abs(ports.loc["FRMRS", "lon"] - 5.36667) < 1e-4
        assert ports.loc["FRMRS", "channel_depth_m"] == 14.5
        # 18/11/2026 : max_draft_m = plus grand tirant d'eau accepté (marge comprise), plus la profondeur brute.
        # Ancien : 12,0 (min(chenal 14,5 ; quai 12)) ; nouveau : 12 / 1,10 = 10,909.
        assert ports.loc["FRMRS", "max_draft_m"] == pytest.approx(12.0 / 1.10, abs=1e-3)
        assert "WPI" in ports.loc["FRMRS", "max_draft_source"]
        assert ports.loc["MTMLA", "wpi_methode"] == "introuvable"
        assert ports.loc["MTMLA", "coord_source"] == "6.6.3 (H)"
        assert q1.loc["FRTLN", "statut_q1"] == "inconnu"
        assert q1.loc["ITNAP", "statut_q1"] == "compatible"
        assert q1.loc["ITLIV", "statut_q1"] == "incompatible"
        # 18/11/2026 : marge = tirant admissible - tirant du navire. Ancien : 9 - 9,625 = -0,625 ; nouveau : 9 / 1,1 - 8,75
        assert abs(q1.loc["ITLIV", "marge_profondeur_m"] - (9 / 1.10 - 8.75)) < 0.01
        assert ports.loc["TNLGN", "eu"] is False or str(ports.loc["TNLGN", "eu"]).lower() == "false"


ENTETE_CROISIERE = ",".join(fp.COLONNES_CROISIERE)
CROISIERE = [
    # Valeur T (tirant d'eau admissible) : prise telle quelle, le chenal du WPI (9,5) n'est plus utilisé
    'TNLGN,La Goulette,postes,8.8,T,,657,,OMMP,lien,non daté,2026-11-18,oui,remarque',
    # Valeur P (profondeur) : moins 0,50 m ; chenal officiel 10,5 / 1,10 = 9,545 plus limitant que 12,2 - 0,5
    'ITNAP,Naples,môles,12.2,P,non limitée,390,10.5,Terminal,lien,2025,2026-11-18,non,',
    # Valeur P trop faible : 9,0 - 0,5 = 8,5 < 8,75 -> incompatible ; longueur publiée 330 m
    'ITLIV,Livourne,quai,9.0,P,330,,,Exploitant,lien,2019,2026-11-18,non,',
    # Longueur vide : « inconnue », même si le WPI en donne une (Gênes : 360 m dans le CSV de test)
    'ITGOA,Gênes,quai,11.0,T,,340,,AdSP,lien,non daté,2026-11-18,non,',
]


def _ecrire_croisiere(tmp, lignes=CROISIERE):
    (Path(tmp) / "data" / "ports_croisiere.csv").write_text(
        ENTETE_CROISIERE + "\n" + "\n".join(lignes) + "\n", encoding="utf-8")


def test_quais_de_croisiere_prioritaires():
    """Règle D-E1-04 : T tel quel ; P - 0,50 m ; chenal officiel / 1,10 ; chenal du WPI ignoré."""
    with tempfile.TemporaryDirectory() as tmp:
        _ecrire(tmp)
        _ecrire_croisiere(tmp)
        fp.main([], racine=Path(tmp))
        ports = pd.read_csv(Path(tmp) / "data" / "ports.csv").set_index("id")
        q1 = pd.read_csv(Path(tmp) / "data" / "ports_q1_apercu.csv").set_index("id")
        assert ports.loc["TNLGN", "max_draft_m"] == pytest.approx(8.8)                  # T, sans marge
        assert "(H)" in ports.loc["TNLGN", "max_draft_source"]                          # hypothese = oui
        assert q1.loc["TNLGN", "statut_q1"] == "inconnu"                                # longueur inconnue
        assert q1.loc["TNLGN", "marge_profondeur_m"] == pytest.approx(0.05)             # 8,80 - 8,75
        assert ports.loc["ITNAP", "max_draft_m"] == pytest.approx(10.5 / 1.10, abs=1e-3)  # le chenal limite
        assert ports.loc["ITNAP", "max_draft_source"].startswith("chenal officiel")
        assert bool(ports.loc["ITNAP", "max_loa_unlimited"]) and pd.isna(ports.loc["ITNAP", "max_loa_m"])
        assert q1.loc["ITNAP", "statut_q1"] == "compatible"                             # longueur non limitée
        assert ports.loc["ITLIV", "max_draft_m"] == pytest.approx(8.5)                  # 9,0 - 0,50
        assert q1.loc["ITLIV", "statut_q1"] == "incompatible"
        assert pd.isna(ports.loc["ITGOA", "max_loa_m"])                                 # pas les 360 m du WPI
        assert ports.loc["ITGOA", "cruise_value_type"] == "T" and ports.loc["ITGOA", "cruise_source"] == "AdSP"
        assert ports.loc["FRMRS", "max_draft_m"] == pytest.approx(12.0 / 1.10, abs=1e-3)  # pas de ligne : repli WPI


def test_quais_de_croisiere_mal_remplis():
    """Type inconnu, valeur sans source ou relevé manquant : arrêt avec un message, rien n'est écrit."""
    with tempfile.TemporaryDirectory() as tmp:
        _ecrire(tmp)
        _ecrire_croisiere(tmp, ['ITNAP,Naples,môles,12.2,X,,,,,lien,2025,,non,'])
        with pytest.raises(SystemExit) as e:
            fp.main([], racine=Path(tmp))
        assert "P ou T" in str(e.value) and "sans source" in str(e.value) and "relevé" in str(e.value)
        assert not (Path(tmp) / "data" / "ports.csv").exists()


def test_vraies_valeurs_des_14_ports():
    """Fichier réel du dépôt (18/11/2026) : les 14 ports passent le test de profondeur."""
    racine = Path(__file__).resolve().parents[1]
    c = fp.lire_croisiere(racine / "data" / "ports_croisiere.csv")
    assert len(c) == 14 and set(c.type_valeur) <= {"P", "T"}
    for pid, q in c.iterrows():
        t = fp.tirant_admissible(q.valeur_m, q.type_valeur)
        if pd.notna(q.chenal_officiel_m):
            t = min(t, q.chenal_officiel_m / fp.PIED_DE_PILOTE)
        assert t >= 8.75, pid
    assert c.loc["TNLGN", "valeur_m"] == 8.8 and c.loc["TNLGN", "hypothese"] == "oui"       # D-E1-05
    assert c.loc["ESBCN", "longueur_max_m"] == fp.SANS_LIMITE                                 # D-E1-08
    assert pd.isna(c.loc["ITCAG", "longueur_max_m"])                                          # D-E1-07


def test_coordonnees():
    assert fp.coordonnee("43.3") == 43.3
    assert fp.coordonnee("43,3") == 43.3
    assert abs(fp.coordonnee("43°18'N") - 43.3) < 1e-9
    assert abs(fp.coordonnee("0°19'W") + 0.31667) < 1e-4
    assert pd.isna(fp.coordonnee(""))


if __name__ == "__main__":
    for nom, f in list(globals().items()):
        if nom.startswith("test_"):
            f()
            print(f"OK  {nom}")
