"""Tests de src/models/infeasibility.py (étape E5b : Phase I, certificat de Farkas).

Lancement : python -m pytest tests/test_infeasibility.py -q
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import numpy as np
import pulp
import pytest

from src.config import CARBURANT_PROVISOIRE, charger_config
from src.models import infeasibility as inf
from src.models import routing as ro
from src.models import schedule_audit as sa
from src.models.berthing import duree_min_escale


@pytest.fixture(scope="module")
def cfg():
    return charger_config().avec(CARBURANT_PROVISOIRE)      # repères calculés à la main (H)


@pytest.fixture(scope="module")
def G():
    return ro.charger_grille()


@pytest.fixture(scope="module")
def s_min(cfg):
    return duree_min_escale(cfg)["s_min_h"]


# --- Exemple jouet : mêmes chiffres que la résolution à la main (docs/annexe_phase1_farkas.md) ---

def test_jouet_phase1_comme_a_la_main():
    v, l = inf.exemple_jouet()
    p1 = inf.phase1(v, l)
    assert p1.valeur == pytest.approx(1.0) and not p1.faisable
    assert p1.x == pytest.approx({"A": 15.0, "D": 22.0})
    assert p1.artificielles == pytest.approx({"mer": 1.0})
    assert p1.y == pytest.approx({"mer": 1.0, "escale": 1.0, "depart_tard": -1.0})


def test_jouet_certificat_forme_du_cours():
    v, l = inf.exemple_jouet()
    A, b = inf.matrice_standard(v, l)
    assert A.tolist() == [[1, 0, -1, 0, 0], [-1, 1, 0, -1, 0], [0, 1, 0, 0, 1]] and b.tolist() == [16, 7, 22]
    yc = np.array([-1.0, -1.0, 1.0])                         # trouvé à la main
    assert (A.T @ yc).tolist() == [0, 0, 1, 1, 1] and b @ yc == -1          # Abar^T y_c >= 0, b^T y_c < 0
    cert = inf.certificat_farkas(v, l, inf.phase1(v, l).y)
    assert cert.valide and cert.irreductible and cert.manque == pytest.approx(1.0)
    assert cert.b_yc == pytest.approx(-1.0) and cert.min_At_yc >= 0


def test_signe_des_duals_highs_et_ecriture_du_cours():
    """5.0 bis : HiGHS renvoie pi en convention min ; même pi pour « min somme a » et « max - somme a »."""
    v, l = inf.exemple_jouet()
    pmin, pmax = inf.phase1(v, l, "min"), inf.phase1(v, l, "max")
    assert pmin.signe_pi == 1.0 and pmax.signe_pi == 1.0
    assert pmin.y == pytest.approx(pmax.y) and pmax.valeur == pytest.approx(1.0)
    # Un vecteur de mauvais signe n'est pas un certificat : la vérification numpy le rejette.
    assert not inf.certificat_farkas(v, l, {k: -x for k, x in pmin.y.items()}).valide
    assert not inf.certificat_farkas(v, l, {k: 0.0 for k in pmin.y}).valide


def test_signe_avec_cbc_si_disponible():
    """CBC renvoie le signe opposé sur l'écriture max : l'orientation par dualité forte le corrige."""
    cbc = pulp.PULP_CBC_CMD(msg=False)
    if not cbc.available():
        pytest.skip("CBC absent")
    v, l = inf.exemple_jouet()
    p = inf.phase1(v, l, "max", solveur=cbc)
    assert p.y == pytest.approx({"mer": 1.0, "escale": 1.0, "depart_tard": -1.0})
    assert inf.certificat_farkas(v, l, p.y).valide


def test_jouet_faisable_si_on_donne_une_heure():
    v, l = inf.exemple_jouet()
    l[2].b = 23.0                                            # départ au plus tard à la 23e heure
    assert inf.phase1(v, l).valeur == pytest.approx(0.0, abs=1e-9)


# --- Contrôle : l'horaire faisable de E4a ---

@pytest.mark.parametrize("delta", [0.0, 0.5, 1.0, 2.0])
def test_horaire_publie_phase1_nulle(cfg, s_min, delta):
    q4, hor = sa.entrees_provisoires(cfg, delta_h=delta)
    p1, cert, phrases, lignes = inf.diagnostiquer(q4, hor, cfg, {p: s_min for p in q4.to_id[:-1]})
    assert p1.valeur == pytest.approx(0.0, abs=1e-7) and p1.faisable and cert is None
    assert len(lignes) == 1 + 5 * 6 + 3 * 5                   # mêmes contraintes que l'audit, sans tangentes
    assert "tenable" in phrases[0]


def test_resultats_e4a_inchanges(cfg):
    """Les options ajoutées à auditer_horaire ne changent rien quand on ne les utilise pas (00.12)."""
    res, _, _ = sa.audit_provisoire(cfg)
    assert res.totaux["carburant_mer_audite_t"] == pytest.approx(415.74, abs=0.05)   # 18/11 : 415,6 -> 415,74 (WPI)
    assert res.totaux["cout_audite_usd"] == pytest.approx(473918, abs=1)


# --- Scénarios (H) : contournement de tempete_sicile et vitesse plafonnée ---

def test_contournement_seul_reste_tenable(cfg, G):
    sc, p1, cert, _, _ = inf.diagnostiquer_scenario(cfg, "contournement_seul", G)
    assert sc.detour_nm == pytest.approx(69.63, abs=0.1)      # 18/11 : 69,9 -> 69,63 milles (WPI)
    assert sc.q4.d[0] == pytest.approx(261.5) and p1.faisable and cert is None


def test_16_noeuds_fenetre_d_arrivee(cfg, G):
    sc, p1, cert, phrases, _ = inf.diagnostiquer_scenario(cfg, "mer_forte_16_noeuds", G)
    manque = sc.q4.d[0] / 16.0 - sc.q4.lmax[0]                # 16,34 h de mer, arrivée au plus tard à 15 h
    assert p1.valeur == pytest.approx(manque) and manque == pytest.approx(1.34, abs=0.01)   # 18/11 : 1,28 -> 1,34 h
    assert cert.valide and cert.irreductible and cert.manque == pytest.approx(manque)
    assert set(cert.multiplicateurs) == {"depart", "troncon_1", "vmax_1", "arr_tard_1"}
    assert cert.multiplicateurs["arr_tard_1"] == pytest.approx(-1.0)        # contrainte « <= » : y <= 0
    assert cert.multiplicateurs["vmax_1"] == pytest.approx(1.0)             # contrainte « >= » : y >= 0
    assert any("Palerme au plus tard" in p for p in phrases) and any("1,34 h" in p for p in phrases)


def test_14_noeuds_duree_minimale_et_depart(cfg, G, s_min):
    sc, p1, cert, phrases, _ = inf.diagnostiquer_scenario(cfg, "mer_tres_forte_14_noeuds_retard_tolere", G)
    manque = sc.q4.d[0] / 14.0 + s_min - 24.0                 # mer + escale minimale contre départ <= 24 h
    assert p1.valeur == pytest.approx(manque) and manque == pytest.approx(1.87, abs=0.01)   # 18/11 : 1,80 -> 1,87 h
    assert cert.valide and cert.irreductible
    assert set(cert.multiplicateurs) == {"depart", "troncon_1", "vmax_1", "escale_min_1", "dep_tard_1"}
    assert any("escale de Palerme d'au moins 7,19 h" in p for p in phrases)
    assert sc.delta_depart == {"ITPMO": 1.0}                  # le départ de Palerme reste à +/- 1 h


def test_retard_tolere_rend_l_horaire_tenable_et_auditable(cfg, G):
    sc, p1, cert, _, _ = inf.diagnostiquer_scenario(cfg, "mer_forte_16_noeuds_retard_tolere", G)
    assert p1.faisable
    a = sa.auditer_horaire(sc.q4, sc.horaire, cfg, sc.s_min, v_max_troncon=sc.v_max_troncon,
                           delta_depart=sc.delta_depart)
    assert a.statut == "Optimal" and a.troncons.v_auditee_kn[0] <= 16.0 + 1e-6
    palerme = a.horaire[a.horaire.port_id == "ITPMO"].iloc[0]
    assert palerme.escale_auditee_h >= sc.s_min["ITPMO"] - 1e-6
    assert palerme.depart_audite <= "2026-06-05T17:00Z"       # départ publié 16:00Z + 1 h


def test_seuils_de_vitesse(cfg, G, s_min):
    d = 261.5                                                 # 18/11 : 260,5 -> 261,5 milles (WPI)
    assert inf.seuil_vitesse(cfg, "mer_forte_16_noeuds", G) == pytest.approx(d / 15.0, abs=0.01)             # 17,4 (17,37 -> 17,43)
    assert inf.seuil_vitesse(cfg, "mer_tres_forte_14_noeuds_retard_tolere", G) == pytest.approx(
        d / (24.0 - s_min), abs=0.01)                                                                          # 15,5 (15,50 -> 15,56)


@pytest.mark.parametrize("v", [13.0, 15.0, 15.6, 17.0, 17.5, 20.0])
@pytest.mark.parametrize("nom", ["mer_forte_16_noeuds", "mer_tres_forte_14_noeuds_retard_tolere"])
def test_phase1_et_audit_sont_d_accord(cfg, G, nom, v):
    """Phase I = 0  <=>  l'audit Q-C trouve un optimum (mêmes contraintes) ; sinon certificat valide."""
    sc, p1, cert, _, _ = inf.diagnostiquer_scenario(cfg, nom, G, v_max_kn=v)
    a = sa.auditer_horaire(sc.q4, sc.horaire, cfg, sc.s_min, v_max_troncon=sc.v_max_troncon,
                           delta_depart=sc.delta_depart)
    assert (a.statut == "Optimal") == p1.faisable
    if not p1.faisable:
        assert cert.valide and cert.manque == pytest.approx(p1.valeur)


def test_lever_une_exigence_du_montant_annonce_suffit(cfg, G):
    sc, p1, cert, _, _ = inf.diagnostiquer_scenario(cfg, "mer_forte_16_noeuds", G)
    q4 = sc.q4.copy()
    a_pub = (q4.e[0] + q4.lmax[0]) / 2
    for marge, attendu in ((cert.manque - 0.01, False), (cert.manque + 0.01, True)):
        q4.loc[0, "lmax"], q4.loc[0, "e"] = a_pub + 1 + marge, a_pub - 1 - marge
        ok = inf.diagnostiquer(q4, sc.horaire, cfg, sc.s_min, sc.v_max_troncon, {"ITPMO": 1.0})[0].faisable
        assert ok == attendu
