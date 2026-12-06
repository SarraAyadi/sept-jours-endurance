"""Tests de la calibration EU MRV (F_hotel et k), sur un faux rapport THETIS-MRV calculé à la main.

Deux années fictives du même navire, avec F_hotel = 2,5 t/h et k = 8e-4 t/h/noeud³ :
    année A : 5 000 h en mer à 15 noeuds (75 000 milles) ; en mer 2,5 + 8e-4 x 3 375 = 5,2 t/h, soit 26 000 t ;
              3 760 h à quai à 2,5 t/h = 9 400 t ; total 35 400 t ; 472 kg par mille.
    année B : 3 000 h en mer à 12 noeuds (36 000 milles) ; en mer 2,5 + 8e-4 x 1 728 = 3,8824 t/h,
              soit 11 647,2 t ; 2 000 h à quai = 5 000 t ; total 16 647,2 t ; 462,42 kg par mille.
CO2 à quai = carburant à quai x 3,206 (gazole marin). La droite f_mer = F_hotel + k v³ passe par
les deux années : elle doit redonner F_hotel = 2,5 et k = 8e-4. Avec la seule année A et
F_hotel fixé à 2,0 (config.yaml) : k = (5,2 - 2,0) / 3 375 = 9,481e-4.

Lancement : python -m pytest tests/test_calibration_mrv.py -q
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import pandas as pd
import pytest

from src.config import CARBURANT_PROVISOIRE, charger_config
from src.models import calibration_mrv as cm

ENTETE = ["IMO Number", "Name", "Ship type", "Reporting Period", "Total fuel consumption [m tonnes]",
          "Fuel consumptions assigned to On laden [m tonnes]", "Total CO₂ emissions [m tonnes]",
          "CO₂ emissions which occurred within ports under a MS jurisdiction at berth [m tonnes]",
          "Annual Total time spent at sea [hours]", "Annual average Fuel consumption per distance [kg / n mile]",
          "Annual average Fuel consumption per transport work (pax) [g / pax · n miles]", "IMO Number"]


def ligne(annee, total, quai_t, h_mer, distance):
    return ["9760512", "MSC MERAVIGLIA", "Passenger ship", annee, str(total), "", str(total * 3.114),
            str(quai_t * 3.206), str(h_mer), str(total * 1000 / distance), "50", "doublon"]


def faux_rapport(dossier: Path, deux_annees: bool = True, suffixe: str = ".csv") -> Path:
    """Deux lignes de titre, l'en-tête (avec une colonne répétée, comme en 2024), le navire et un autre."""
    lignes = [["Monitoring, reporting and verification", *[""] * 11], ["Version 1", *[""] * 11], ENTETE,
              ligne("2019", 35400, 9400, 5000, 75000)]
    if deux_annees:
        lignes.append(ligne("2022", 16647.2, 5000, 3000, 36000))
    lignes.append(["1234567", "AUTRE", "Passenger ship", "2019", "1000", "", "3114", "100", "100", "10", "5", ""])
    f = dossier / f"rapport{suffixe}"
    t = pd.DataFrame(lignes)
    t.to_csv(f, index=False, header=False) if suffixe == ".csv" else t.to_excel(f, index=False, header=False)
    return f


@pytest.fixture(scope="module")
def cfg():
    return charger_config().avec(CARBURANT_PROVISOIRE)      # repères calculés à la main (H)


def test_une_annee_k_a_f_hotel_fixe(cfg, tmp_path):
    sel, col = cm.lignes_navire(cm.lire_rapport(faux_rapport(tmp_path, deux_annees=False)))
    assert len(sel) == 1 and col["heures_mer"] == "Annual Total time spent at sea [hours]"
    r = cm.calibrer(sel.iloc[0].to_dict(), cfg)
    assert r["vitesse_moyenne_kn"] == pytest.approx(15.0)
    assert r["conso_mer_tph"] == pytest.approx(5.2)
    assert r["k_a_f_hotel_fixe"] == pytest.approx(3.2 / 3375)
    aj = cm.ajuster(pd.DataFrame([r]), cfg)
    assert aj["f_hotel_tph"] == 2.0 and aj["k"] == pytest.approx(3.2 / 3375)


def test_deux_annees_redonnent_f_hotel_et_k(cfg, tmp_path):
    sel, _ = cm.lignes_navire(cm.lire_rapport(faux_rapport(tmp_path)))
    res = pd.DataFrame([cm.calibrer(r, cfg) for r in sel.to_dict("records")])
    assert list(res.vitesse_moyenne_kn.round(6)) == [15.0, 12.0]
    aj = cm.ajuster(res, cfg)
    assert aj["f_hotel_tph"] == pytest.approx(2.5) and aj["k"] == pytest.approx(8e-4)
    assert "moindres carrés" in aj["methode"]


def test_excel_lu_comme_le_csv(cfg, tmp_path):
    pytest.importorskip("openpyxl")
    sel, _ = cm.lignes_navire(cm.lire_rapport(faux_rapport(tmp_path, suffixe=".xlsx")))
    assert len(sel) == 2


def test_programme_principal_sans_toucher_a_config(cfg, tmp_path, capsys):
    avant = (RACINE / "config.yaml").read_text(encoding="utf-8")
    assert cm.main(["--fichier", str(faux_rapport(tmp_path))], racine=tmp_path) == 0
    out = capsys.readouterr().out
    assert "F_hotel = 2.500 t/h" in out and "config.yaml n'est pas modifié" in out
    eff = pd.read_csv(tmp_path / "resultats" / "e4" / "calibration_mrv_effet.csv")
    assert len(eff) == 3 and eff.k.iloc[1] == pytest.approx(8e-4)
    assert eff.f_hotel_tph.iloc[0] == 2.0 and eff.f_hotel_tph.iloc[2] == 2.0       # provisoire ; k seul à 2,0
    assert (RACINE / "config.yaml").read_text(encoding="utf-8") == avant


def test_messages_clairs(cfg, tmp_path, capsys):
    assert cm.main(["--fichier", str(tmp_path / "absent.xlsx")], racine=tmp_path) == 1
    assert "introuvable" in capsys.readouterr().out
    f = tmp_path / "vide.csv"
    pd.DataFrame([["a", "b"], ["1", "2"]]).to_csv(f, index=False, header=False)
    assert cm.main(["--fichier", str(f)], racine=tmp_path) == 1
    assert "IMO" in capsys.readouterr().out
