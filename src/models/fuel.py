"""Modèle de consommation du navire (section 6.5 de RO_projet_notes.md).

Consommation horaire (loi cubique de l'amirauté, plus la charge hôtelière) :
    F_h(v, Hs) = F_hotel + k * v^3 * (1 + alpha * Hs)          (t/h)
Consommation d'un tronçon de d milles nautiques parcouru en t heures (v = d / t) :
    F(t) = F_hotel * t + k * (1 + alpha * Hs) * d^3 / t^2      (t)
F est CONVEXE en t (somme d'une fonction linéaire et de 1/t^2) : c'est ce qui permet de
la remplacer par ses tangentes dans la Programmation Linéaire (PL) de l'audit de
l'horaire (schedule_audit.py ; cours, partie 1 : formulation d'une PL).

Les paramètres F_hotel, k et alpha sont PROVISOIRES (H) : ils viennent de config.yaml et
seront remplacés en E3 par la calibration sur l'EU MRV (déclarations européennes de
consommation des navires). Ce module ne contient aucune valeur numérique en dur.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModeleCarburant:
    """Paramètres de la loi de consommation."""
    f_hotel: float      # charge hôtelière, t/h
    k: float            # coefficient de propulsion, t/h/noeud^3
    alpha: float        # surconsommation par mètre de Hs, 1/m
    v_min: float        # noeuds
    v_max: float        # noeuds

    @classmethod
    def depuis_config(cls, cfg) -> "ModeleCarburant":
        f_hotel = cfg.v("carburant.f_hotel_tph")
        k = (cfg.v("carburant.f_ref_tph") - f_hotel) / cfg.v("carburant.v_ref_kn") ** 3
        return cls(f_hotel=f_hotel, k=k, alpha=cfg.v("carburant.alpha_par_m"),
                   v_min=cfg.v("navire.v_min_kn"), v_max=cfg.v("navire.v_max_kn"))

    def coefficient(self, d: float, hs: float) -> float:
        """kk = k (1 + alpha Hs) d^3 : le coefficient de 1/t^2 dans F(t)."""
        return self.k * (1 + self.alpha * hs) * d ** 3

    def troncon(self, d: float, t: float, hs: float = 0.0) -> float:
        """Carburant (t) pour d milles nautiques parcourus en t heures, mer de hauteur hs (m)."""
        return self.f_hotel * t + self.coefficient(d, hs) / t ** 2

    def derivee(self, d: float, t: float, hs: float = 0.0) -> float:
        """dF/dt (t/h) : négative tant que le navire va plus vite que la vitesse économique."""
        return self.f_hotel - 2 * self.coefficient(d, hs) / t ** 3

    def vitesse_economique(self, hs: float = 0.0) -> float:
        """Vitesse qui minimise le carburant par mille : v* = (F_hotel / (2 k (1 + alpha Hs)))^(1/3)."""
        return (self.f_hotel / (2 * self.k * (1 + self.alpha * hs))) ** (1 / 3)
