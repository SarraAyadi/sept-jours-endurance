"""Étape E4 « Régler » : Q-E (flot de Marseille) puis Q-C (audit de l'horaire), sur les données du graphe.

Ce module ne contient AUCUN nouveau modèle : il branche les modèles écrits en E4a
(berthing.py pour Q-E, schedule_audit.py pour Q-C) sur les données réelles.
* Entrées de l'audit lues dans Neo4j : requête Q4 (distances, fenêtres, escales) et
  HORAIRE_PUBLIE (heures UTC des tronçons), au lieu de entrees_provisoires (fichiers de E1).
  Contrôle : les deux sources doivent donner exactement les mêmes chiffres.
* Hs de chaque tronçon : Hs de saison calculé en E3 (resultats/e3/hs_saison_troncons.csv,
  moyenne du Hs moyen journalier du 4 juin au 15 octobre, 30 ans d'ERA5-Ocean) au lieu de
  carburant.hs_defaut_m = 0,5 m (H) (décision D-E3-08).
* Deux chiffres côte à côte (décision D-E4-02) :
  A. « 110 h de mer fixées » : escales à leur durée publiée, mêmes 110 h en mer ; seule la
     répartition des heures entre tronçons change (dans la fenêtre commerciale de ± 1 h, H) ;
  B. « escales raccourcies » : escales jusqu'à leur durée minimale (Q-E) ; BORNE HAUTE, car
     le temps à terre des passagers n'a aucune valeur dans le modèle (limite de 00.12).
* Q5 : chaque variante est écrite dans le graphe (noeud Scenario, relation EVALUATES).

Lien avec le cours
------------------
* Q-E : partie 2, flots (flot maximal, coupe minimale, Ford-Fulkerson) et partie 1, dualité
  (la même PL de flot, dont le dual est la coupe).
* Q-C : partie 1, Programmation Linéaire (formulation, tangentes d'une fonction convexe,
  simplexe par HiGHS), dualité et sensibilité (variables duales = valeur d'une heure,
  complémentarité). Problème de MINIMISATION : avec HiGHS, `pi` se lit directement (5.0 bis).

Utilisation (PowerShell, à la racine du dépôt, environnement virtuel activé, Neo4j lancé)
--------------------------------------------------------------------------------------
    python -m src.models.reglages               # tout : Q-E, Q-C (A et B), sensibilités, Q5
    python -m src.models.reglages --sans-ecrire # sans écrire les Scenario dans le graphe

Sorties : resultats/e4/ (CSV et resume_e4.md). Toutes les heures sont en UTC.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from src.config import RACINE, Config, charger_config
from src.kg import requetes as rq
from src.models import schedule_audit as sa
from src.models.berthing import duree_min_escale, phrase_goulot

FICHIER_HS = Path("resultats") / "e3" / "hs_saison_troncons.csv"
COLONNE_HS = "hs_moy_moyenne_m"              # Hs moyen journalier, moyenne de la saison (D-E3-08)
SCENARIOS_Q5 = {"A": "E4_audit_110h_fixees", "B": "E4_audit_escales_raccourcies"}


class HsSaisonAbsent(FileNotFoundError):
    """Le fichier de E3 manque : message en clair, avec la commande à lancer."""


# --------------------------------------------------------------------------- entrées

def hs_saison(racine: Path = RACINE) -> dict:
    """{« T1 » : Hs de saison (m), …} lu dans resultats/e3/hs_saison_troncons.csv (étape E3)."""
    f = Path(racine) / FICHIER_HS
    if not f.exists():
        raise HsSaisonAbsent(f"{FICHIER_HS} absent : lancer d'abord  python -m src.climate  (étape E3).")
    t = pd.read_csv(f)
    manquants = {f"T{k}" for k in range(1, 7)} - set(t.troncon)
    if manquants or t[COLONNE_HS].isna().any():
        raise ValueError(f"{FICHIER_HS} incomplet (tronçons manquants : {sorted(manquants) or 'aucun'})")
    return {r.troncon: float(getattr(r, COLONNE_HS)) for r in t.itertuples()}


def entrees_graphe(kg, cfg: Config, hs_troncons: dict | None = None) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """(q4, horaire, contrôle) lus dans le graphe ; Hs remplacé par le Hs de saison si fourni.

    Contrôle : Q4 et HORAIRE_PUBLIE doivent redonner exactement entrees_provisoires (fichiers
    de E1) ; sinon le graphe est périmé (relancer python -m src.kg.chargeur).
    """
    q4 = rq.q4_entrees(kg, cfg)                       # sans scénario météo : Hs = hs_defaut (0,5 m, H)
    horaire = rq.horaire_publie(kg, cfg)
    q4_f, hor_f = sa.entrees_provisoires(cfg, cfg.v("graphe.depart_reference"))
    ecart = max(float((q4[c] - q4_f[c]).abs().max()) for c in ("d", "e", "lmax", "stay"))
    memes_ports = list(q4.from_id) == list(q4_f.from_id) and list(q4.to_id) == list(q4_f.to_id)
    n = len(q4)                                       # le départ de La Goulette au retour (croisière suivante) ne sert pas
    memes_heures = (list(horaire.port_id) == list(hor_f.port_id)
                    and (horaire.arrivee_utc[1:] == hor_f.arrivee_utc[1:]).all()
                    and (horaire.depart_utc[:n] == hor_f.depart_utc[:n]).all())
    # Tolérance de 1e-3 (mille ou heure) : un banc d'essai Cypher peut stocker les nombres en simple précision.
    controle = {"ecart_max": ecart, "memes_ports": memes_ports, "memes_heures": bool(memes_heures),
                "identique": bool(memes_ports and memes_heures and ecart < 1e-3)}
    if not controle["identique"]:
        raise ValueError("Le graphe ne redonne pas les fichiers de E1 (Q4 ou horaire) : relancer "
                         "python -m src.kg.chargeur, puis python scripts/verifier_graphe.py")
    q4["hs_source"] = "hs_defaut (H)"
    if hs_troncons:
        q4["hs"] = [float(hs_troncons[f"T{k}"]) for k in q4.seq]
        q4["hs_source"] = "saison E3"
    return q4, horaire, controle


def s_min_ports(cfg: Config, flot: dict, ports) -> dict:
    """Durée minimale d'escale par port : Marseille par le flot (Q-E) ; ailleurs, la règle de config.yaml (H)."""
    if cfg.v("escales.duree_min_autres_ports") == "comme_marseille":
        return {p: flot["s_min_h"] for p in ports}
    s = {p: float(cfg.v("escales.duree_min_autres_ports")) for p in ports}
    s["FRMRS"] = flot["s_min_h"]
    return s


# --------------------------------------------------------------------------- les deux variantes

@dataclass
class ResultatE4:
    flot: dict
    q4: pd.DataFrame
    horaire: pd.DataFrame
    controle: dict
    A: sa.ResultatAudit                       # 110 h de mer fixées
    B: sa.ResultatAudit                       # escales raccourcies (borne haute)
    hs_defaut: dict = field(default_factory=dict)   # même calcul avec Hs = 0,5 m : {"A": ..., "B": ...}
    sensibilite: pd.DataFrame = field(default_factory=pd.DataFrame)


def regler(kg, cfg: Config, hs_troncons: dict | None) -> ResultatE4:
    """Q-E puis Q-C (variantes A et B) sur les données du graphe, plus le repère Hs = 0,5 m et la sensibilité."""
    flot = duree_min_escale(cfg)
    q4, horaire, controle = entrees_graphe(kg, cfg, hs_troncons)
    s_min = s_min_ports(cfg, flot, list(q4.to_id[:-1]))
    A = sa.auditer_horaire(q4, horaire, cfg, s_min, escales_fixees=True)
    B = sa.auditer_horaire(q4, horaire, cfg, s_min)
    res = ResultatE4(flot, q4, horaire, controle, A, B)
    q4_05 = q4.assign(hs=float(cfg.v("carburant.hs_defaut_m")))
    res.hs_defaut = {"A": sa.auditer_horaire(q4_05, horaire, cfg, s_min, escales_fixees=True),
                     "B": sa.auditer_horaire(q4_05, horaire, cfg, s_min)}
    lignes = []
    for delta in (0.0, 0.5, 1.0, 2.0):                  # demi-largeur de la fenêtre commerciale (H)
        q4d = q4.assign(e=(q4.e + q4.lmax) / 2 - delta, lmax=(q4.e + q4.lmax) / 2 + delta)
        for cle, fix in (("A", True), ("B", False)):
            r = sa.auditer_horaire(q4d, horaire, cfg, s_min, escales_fixees=fix)
            lignes.append({"delta_h": delta, "variante": cle, "statut": r.statut,
                           "gain_usd": r.totaux.get("gain_usd"), "gain_pct": r.totaux.get("gain_pct"),
                           "carburant_mer_t": r.totaux.get("carburant_mer_audite_t")})
    res.sensibilite = pd.DataFrame(lignes)
    return res


def cote_a_cote(res: ResultatE4) -> pd.DataFrame:
    """Tableau « publié / A / B » : les deux chiffres côte à côte (page « Réglages »)."""
    T, A, B = res.A.totaux, res.A.totaux, res.B.totaux
    lignes = [
        ("Heures en mer", T["mer_publie_h"], A["mer_audite_h"], B["mer_audite_h"]),
        ("Heures à quai (5 escales)", T["quai_publie_h"], A["quai_audite_h"], B["quai_audite_h"]),
        ("Carburant en mer (t)", T["carburant_mer_publie_t"], A["carburant_mer_audite_t"], B["carburant_mer_audite_t"]),
        ("Coût en mer (USD)", T["cout_mer_publie_usd"], A["cout_mer_audite_usd"], B["cout_mer_audite_usd"]),
        ("Coût à quai, hors Marseille branché (USD)", T["cout_quai_publie_usd"], A["cout_quai_audite_usd"],
         B["cout_quai_audite_usd"]),
        ("Coût total (USD)", T["cout_publie_usd"], A["cout_audite_usd"], B["cout_audite_usd"]),
        ("Gain par croisière (USD)", 0.0, A["gain_usd"], B["gain_usd"]),
        ("Gain (%)", 0.0, A["gain_pct"], B["gain_pct"]),
    ]
    return pd.DataFrame(lignes, columns=["indicateur", "horaire_publie", "A_110h_mer_fixees",
                                         "B_escales_raccourcies_borne_haute"])


def escales_saturees(r: sa.ResultatAudit) -> list[str]:
    """Ports dont la durée minimale d'escale est saturée avec un dual non nul (relais critiques)."""
    d = r.duals
    if d.empty:
        return []
    s = d[(d.famille == "escale_min") & d.sature & (d.dual_usd_par_h.abs() > 1e-4)]
    return list(s.port_id)


def phrases_saturees(r: sa.ResultatAudit) -> list[str]:
    """Les phrases du commandant pour les seules escales saturées (variante B)."""
    noms = {sa.NOMS_PORTS.get(p, p) for p in escales_saturees(r)}
    return [p for p in r.phrases if p.split(" : ")[0] in noms]


# --------------------------------------------------------------------------- Q5 et sorties

def ecrire_q5(kg, cfg: Config, res: ResultatE4) -> int:
    """Q5 : un Scenario par variante, relié à la Route (EVALUATES). Pas de TRIGGERED_BY :
    un réglage d'horaire n'est déclenché par aucun événement (D-E4-05). Renvoie le nombre écrit."""
    n = 0
    for cle, r in (("A", res.A), ("B", res.B)):
        T = r.totaux
        kpis = {"etape": "E4", "question": "Q-C", "variante": T["variante"], "statut": r.statut,
                "carburant_mer_t": round(T["carburant_mer_audite_t"], 2), "cout_usd": round(T["cout_audite_usd"], 0),
                "gain_usd": round(T["gain_usd"], 0), "gain_pct": round(T["gain_pct"], 2),
                "mer_h": round(T["mer_audite_h"], 2), "quai_h": round(T["quai_audite_h"], 2),
                "escales_saturees": " ".join(escales_saturees(r)) or "aucune", "hs_source": str(res.q4.hs_source.iloc[0]),
                "s_min_marseille_h": round(res.flot["s_min_h"], 2)}
        rq.q5_ecrire(kg, cfg, SCENARIOS_Q5[cle], kpis, [])
        n += 1
    return n


def ecrire_sorties(res: ResultatE4, racine: Path = RACINE) -> Path:
    out = Path(racine) / "resultats" / "e4"
    out.mkdir(parents=True, exist_ok=True)
    opt = {"index": False, "float_format": "%.4f"}
    cote_a_cote(res).to_csv(out / "cote_a_cote.csv", **opt)
    res.q4.to_csv(out / "entrees_q4_graphe.csv", **opt)
    for cle, r in (("A", res.A), ("B", res.B)):
        r.horaire.to_csv(out / f"horaire_{cle}.csv", **opt)
        r.troncons.round(4).to_csv(out / f"troncons_{cle}.csv", **opt)
        r.duals.to_csv(out / f"duals_{cle}.csv", **opt)
    res.sensibilite.to_csv(out / "sensibilite_fenetre.csv", **opt)
    (out / "resume_e4.md").write_text(resume(res), encoding="utf-8")
    return out


def _n(x, d=1):
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def resume(res: ResultatE4) -> str:
    A, B = res.A.totaux, res.B.totaux
    hs = ", ".join(f"T{k} {_n(h, 2)}" for k, h in zip(res.q4.seq, res.q4.hs))
    l = ["# Étape E4 : régler (Q-E, Q-C) sur les données du graphe", "",
         f"Entrées : Q4 et HORAIRE_PUBLIE (Neo4j), identiques aux fichiers de E1 (écart {res.controle['ecart_max']:.1e}).",
         f"Hs par tronçon ({res.q4.hs_source.iloc[0]}) : {hs} m.", "",
         f"Q-E : {phrase_goulot(res.flot)}", "",
         "| Indicateur | Horaire publié | A. 110 h de mer fixées | B. Escales raccourcies (borne haute) |",
         "|---|---|---|---|"]
    for r in cote_a_cote(res).itertuples():
        d = 2 if "%" in r.indicateur else 1 if "(t)" in r.indicateur or "Heures" in r.indicateur else 0
        l.append(f"| {r.indicateur} | {_n(r.horaire_publie, d)} | {_n(r.A_110h_mer_fixees, d)} | "
                 f"{_n(r.B_escales_raccourcies_borne_haute, d)} |")
    l += ["", "Escales saturées (variante B) : " + (", ".join(escales_saturees(res.B)) or "aucune"), ""]
    l += [f"- {p}" for p in phrases_saturees(res.B)]
    l += ["", "Variante A :"] + [f"- {p}" for p in res.A.phrases if p.startswith("Boucle")]
    a05, b05 = res.hs_defaut["A"].totaux, res.hs_defaut["B"].totaux
    l += ["", f"Repère Hs = 0,5 m (H, E4a) : publié {_n(a05['carburant_mer_publie_t'])} t ; "
          f"A {_n(a05['carburant_mer_audite_t'])} t, gain {_n(a05['gain_usd'], 0)} USD ; "
          f"B {_n(b05['carburant_mer_audite_t'])} t, gain {_n(b05['gain_usd'], 0)} USD.", ""]
    return "\n".join(l) + "\n"


def afficher(res: ResultatE4) -> None:
    pd.set_option("display.width", 220, "display.max_columns", 20, "display.float_format", "{:.2f}".format)
    c = res.controle
    print("E4 : régler (Q-E, Q-C) sur les données du graphe ; heures en UTC ; paramètres (H) de config.yaml.")
    print(f"Contrôle : Q4 et HORAIRE_PUBLIE (Neo4j) = fichiers de E1 : {'oui' if c['identique'] else 'NON'} "
          f"(écart maximal {c['ecart_max']:.1e}).")
    print("Hs par tronçon (" + str(res.q4.hs_source.iloc[0]) + ") : "
          + ", ".join(f"T{k} {h:.2f} m" for k, h in zip(res.q4.seq, res.q4.hs)))
    print(f"\nQ-E, flot de Marseille : {phrase_goulot(res.flot)}\n")
    print("Q-C, les deux chiffres côte à côte :")
    print(cote_a_cote(res).to_string(index=False), "\n")
    for cle, r in (("A. 110 h de mer fixées", res.A), ("B. Escales raccourcies (borne haute)", res.B)):
        print(f"{cle} : vitesses par tronçon")
        print(r.troncons[["troncon", "d_nm", "t_publie_h", "t_audite_h", "v_publiee_kn", "v_auditee_kn",
                          "carburant_publie_t", "carburant_audite_t", "attente_h"]].to_string(index=False), "\n")
        sat = r.duals[r.duals.sature & (r.duals.dual_usd_par_h.abs() > 1e-4)]
        print("Contraintes saturées et variables duales (USD par heure ; problème min, pi lu directement) :")
        print(sat[["contrainte", "port_id", "libelle", "dual_usd_par_h"]].to_string(index=False))
        if "dual_mer_totale_usd_par_h" in r.totaux:
            print(f"  mer_totale (110 h) : {r.totaux['dual_mer_totale_usd_par_h']:+.2f} USD par heure")
        print()
    print("Escales saturées (variante B) : " + (", ".join(escales_saturees(res.B)) or "aucune"))
    print("Lecture pour le commandant (une phrase par escale saturée, variante B) :")
    for p in phrases_saturees(res.B):
        print(" -", p)
    print("Lecture pour le commandant (variante A) :")
    for p in res.A.phrases:
        print(" -", p)
    a05, b05 = res.hs_defaut["A"].totaux, res.hs_defaut["B"].totaux
    print(f"\nRepère Hs = 0,5 m partout (H, E4a) : publié {_n(a05['carburant_mer_publie_t'])} t ; "
          f"A {_n(a05['carburant_mer_audite_t'])} t (gain {_n(a05['gain_usd'], 0)} USD) ; "
          f"B {_n(b05['carburant_mer_audite_t'])} t (gain {_n(b05['gain_usd'], 0)} USD)")
    print("\nSensibilité à la demi-largeur de la fenêtre commerciale (H) :")
    print(res.sensibilite.to_string(index=False))


def main(argv=None, kg=None, racine: Path = RACINE) -> int:
    ap = argparse.ArgumentParser(description="E4 : Q-E puis Q-C sur les données du graphe Neo4j.")
    ap.add_argument("--sans-ecrire", action="store_true", help="n'écrit pas les Scenario (Q5) dans le graphe")
    a = ap.parse_args(argv)
    cfg = charger_config()
    try:
        hs = hs_saison(racine)
    except HsSaisonAbsent as e:
        print(e)
        return 1
    fermer = kg is None
    if kg is None:
        from src.kg.client import KG, ConnexionImpossible
        try:
            kg = KG()
        except ConnexionImpossible as e:
            print(e)
            return 1
    try:
        res = regler(kg, cfg, hs)
        afficher(res)
        out = ecrire_sorties(res, racine)
        print(f"\nSorties : {out.relative_to(racine)}")
        if not a.sans_ecrire:
            n = ecrire_q5(kg, cfg, res)
            print(f"Q5 : {n} Scenario écrits dans le graphe ({', '.join(SCENARIOS_Q5.values())}), reliés à la Route.")
    finally:
        if fermer:
            kg.close()
    return 0


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    sys.exit(main())
