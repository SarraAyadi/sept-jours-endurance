"""Tests de src/models/berthing.py (Q-E : flot maximal et coupe minimale à Marseille).

Lancement : python -m pytest tests/test_berthing.py -q
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import pytest

from src.config import charger_config
from src.models import berthing as b

# Exemple du cours de S. Grandcolas (notes 4.G, résultat vérifié en 5.4) : flot maximum 17,
# coupe minimale {s, a, b, c} / {d, t} formée des arcs s->d (2), b->d (4), b->t (1), c->d (10).
ARCS_COURS = [("s", "a", 12), ("s", "b", 4), ("s", "c", 3), ("s", "d", 2), ("a", "b", 3), ("a", "c", 15),
              ("b", "c", 17), ("b", "d", 4), ("b", "t", 1), ("c", "d", 10), ("d", "t", 21)]


def test_exemple_du_cours_networkx_et_pl():
    G = b.construire_reseau(ARCS_COURS)
    r_nx, r_pl = b.flot_max_networkx(G, "s", "t"), b.flot_max_pl(G, "s", "t")
    assert r_nx.valeur == pytest.approx(17) and r_pl.valeur == pytest.approx(17)
    assert r_nx.cote_source == {"s", "a", "b", "c"}
    attendu = [("b", "d", 4.0), ("b", "t", 1.0), ("c", "d", 10.0), ("s", "d", 2.0)]
    assert r_nx.coupe == attendu
    assert r_pl.coupe == attendu                       # le dual de la PL désigne la même coupe
    assert r_nx.capacite_coupe == pytest.approx(17)


def test_signe_des_duals_highs_sur_un_max():
    """Problème max : y = -pi doit être >= 0, et valoir 0 ou 1 sur cet exemple (5.0 bis)."""
    G = b.construire_reseau(ARCS_COURS)
    r = b.flot_max_pl(G, "s", "t")
    assert all(y > -1e-7 for y in r.duals.values())
    assert all(min(abs(y), abs(y - 1)) < 1e-7 for y in r.duals.values())
    # Dualité forte : somme des capacités x duals = valeur du flot.
    assert sum(G[u][v]["capacity"] * y for (u, v), y in r.duals.items()) == pytest.approx(17)


def test_conservation_et_capacites():
    cfg = charger_config()
    for sens in ("debarquement", "embarquement"):
        G = b.construire_reseau(cfg.v(f"marseille.{sens}.arcs"))
        s, t = cfg.v(f"marseille.{sens}.source_noeud"), cfg.v(f"marseille.{sens}.puits_noeud")
        for r in (b.flot_max_networkx(G, s, t), b.flot_max_pl(G, s, t)):
            for (u, v), f in r.flot.items():
                assert -1e-7 <= f <= G[u][v]["capacity"] + 1e-7
            for n in G.nodes:
                if n not in (s, t):
                    entrant = sum(f for (u, v), f in r.flot.items() if v == n)
                    sortant = sum(f for (u, v), f in r.flot.items() if u == n)
                    assert entrant == pytest.approx(sortant)


def test_marseille_memes_valeurs_et_goulots():
    cfg = charger_config()
    deb_nx, deb_pl = b.resoudre_reseau(cfg, "debarquement")
    emb_nx, emb_pl = b.resoudre_reseau(cfg, "embarquement")
    assert deb_nx.valeur == pytest.approx(deb_pl.valeur) == pytest.approx(2400)
    assert emb_nx.valeur == pytest.approx(emb_pl.valeur) == pytest.approx(1500)
    assert deb_nx.coupe == deb_pl.coupe == [("navire", "passerelle_arriere", 1200.0),
                                            ("navire", "passerelle_avant", 1200.0)]
    assert emb_nx.coupe == emb_pl.coupe == [("hall", "controle_surete", 1500.0)]


def test_duree_min_escale_formule():
    cfg = charger_config()
    r = b.duree_min_escale(cfg)
    assert r["s_min_h"] == pytest.approx(5714 / 2400 + 5714 / 1500 + 1.0)      # 7,19 h
    # Moins de passagers à terre : durée plus courte, mêmes goulots.
    r2 = b.duree_min_escale(cfg.avec({"escales.part_passagers_a_terre": 0.8}))
    assert r2["s_min_h"] == pytest.approx(0.8 * 5714 / 2400 + 0.8 * 5714 / 1500 + 1.0)
    assert r2["coupe_deb"] == r["coupe_deb"]


def test_troisieme_passerelle_deplace_le_goulot():
    """Élargir le goulot augmente le flot jusqu'à la coupe suivante ; élargir ailleurs ne change rien."""
    cfg = charger_config()
    arcs = cfg.v("marseille.debarquement.arcs")
    plus = arcs + [["navire", "passerelle_milieu", 1200], ["passerelle_milieu", "hall", 1500]]
    r = b.resoudre_reseau(cfg.avec({"marseille.debarquement.arcs": plus}), "debarquement")[0]
    assert r.valeur == pytest.approx(2900)             # nouveau goulot : les départs vers la ville
    assert {(u, v) for u, v, _ in r.coupe} == {("quai_autocars", "ville"), ("arret_navettes", "ville"),
                                               ("sortie_pietons", "ville")}
    autocars = [[u, v, 3000 if (u, v) == ("quai_autocars", "ville") else c] for u, v, c in arcs]
    r = b.resoudre_reseau(cfg.avec({"marseille.debarquement.arcs": autocars}), "debarquement")[0]
    assert r.valeur == pytest.approx(2400)             # hors du goulot : aucun gain


def test_reseau_invalide():
    with pytest.raises(ValueError):
        b.construire_reseau([("a", "b", 5), ("b", "a", 3)])      # arcs symétriques
    with pytest.raises(ValueError):
        b.construire_reseau([("a", "b", 0)])                     # capacité nulle


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
