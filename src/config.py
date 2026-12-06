"""Lecture de config.yaml : le fichier unique des paramètres des modèles (étape E4a).

Chaque paramètre de config.yaml est un petit dictionnaire
{valeur, statut ("H" ou "reel"), justification, source}. Ce module donne :

    cfg = charger_config()
    cfg.v("carburant.f_hotel_tph")      -> 2.0            (la valeur)
    cfg.statut("carburant.f_hotel_tph") -> "H"
    cfg.hypotheses()                    -> tableau de toutes les valeurs (H), pour le rapport
    cfg.avec({"escales.delta_fenetre_h": 2.0}) -> copie modifiée (analyses de sensibilité, tests)

Utilisation : python -m src.config      (affiche la liste des hypothèses (H))
"""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[1]


# Paramètres du carburant AVANT la calibration EU MRV (prototype du 8 novembre 2026, (H)). Les tests de
# contrôle de E4a à E5d comparent le code à des résultats calculés à la main avec ces valeurs : ils les
# gardent (charger_config().avec(CARBURANT_PROVISOIRE)). Les calculs réels utilisent config.yaml (D-E4-09).
CARBURANT_PROVISOIRE = {"carburant.f_hotel_tph": 2.0, "carburant.f_ref_tph": 7.5}


class Config:
    """Accès par chemin pointé (« section.parametre ») au contenu de config.yaml."""

    def __init__(self, donnees: dict):
        self._d = donnees

    def _noeud(self, chemin: str) -> dict:
        n = self._d
        for cle in chemin.split("."):
            if not isinstance(n, dict) or cle not in n:
                raise KeyError(f"Paramètre absent de config.yaml : {chemin}")
            n = n[cle]
        return n

    def v(self, chemin: str):
        """Valeur du paramètre."""
        n = self._noeud(chemin)
        return n["valeur"] if isinstance(n, dict) and "valeur" in n else n

    def statut(self, chemin: str) -> str:
        return self._noeud(chemin).get("statut", "")

    def avec(self, changements: dict) -> "Config":
        """Copie de la configuration avec quelques valeurs remplacées (sensibilité, tests)."""
        c = Config(copy.deepcopy(self._d))
        for chemin, valeur in changements.items():
            n = c._noeud(chemin)
            if isinstance(n, dict) and "valeur" in n:
                n["valeur"] = valeur
            else:                                   # nœud sans champ « valeur » (liste d'arcs, par exemple)
                *parents, derniere = chemin.split(".")
                c._noeud(".".join(parents))[derniere] = valeur
        return c

    def hypotheses(self) -> list[dict]:
        """Toutes les entrées de statut (H), avec leur justification : tableau pour le rapport."""
        lignes = []

        def parcourir(n, chemin):
            if isinstance(n, dict):
                if n.get("statut") == "H":
                    lignes.append({"parametre": chemin, "valeur": n.get("valeur", "(réseau de flot)"),
                                   "justification": n.get("justification", ""), "source": n.get("source", "")})
                for cle, enfant in n.items():
                    if isinstance(enfant, dict):
                        parcourir(enfant, f"{chemin}.{cle}" if chemin else cle)

        parcourir(self._d, "")
        return lignes


def charger_config(chemin: Path | str | None = None) -> Config:
    """Lit config.yaml (à la racine du dépôt par défaut)."""
    chemin = Path(chemin) if chemin else RACINE / "config.yaml"
    with open(chemin, encoding="utf-8") as f:
        return Config(yaml.safe_load(f))


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    cfg = charger_config()
    print("Valeurs (H) de config.yaml, à remplacer ou à justifier :")
    for h in cfg.hypotheses():
        print(f"  {h['parametre']:38s} = {h['valeur']}")
