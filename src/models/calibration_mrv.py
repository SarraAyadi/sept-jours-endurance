"""Calibration de F_hotel et k sur les déclarations EU MRV du MSC Meraviglia (méthode de la section 6.4).

EU MRV (Monitoring, Reporting and Verification) : chaque année, les navires de plus de
5 000 GT déclarent à l'Union européenne leur consommation, leurs émissions de CO2 et leur
temps en mer. Les rapports publics par navire se téléchargent sur THETIS-MRV, le site de
l'Agence européenne pour la sécurité maritime (EMSA) : https://mrv.emsa.europa.eu/#public/emission-report
(un fichier Excel par année ; aucune inscription). Ce programme lit ce fichier tel quel.

Méthode (6.4, adaptée le 19 novembre 2026 aux données réelles), pour chaque année déclarée :
    C_berth = CO2 émis à quai / facteur CO2 du gazole marin       (t)  carburant à quai (H : gazole marin)
    C_mer   = consommation totale - C_berth                        (t)  carburant en mer
    H_mer   = temps passé en mer (déclaré)                         (h)
    D       = consommation totale / consommation par mille (déclarée)   (milles)
    v       = D / H_mer                                            (noeuds) vitesse moyenne
    f_mer   = C_mer / H_mer                                        (t/h) consommation horaire en mer
Le modèle de 6.5 dit f_mer = F_hotel + k v^3. Une année donne UNE équation pour deux inconnues :
* avec deux années ou plus, à des vitesses moyennes différentes, F_hotel et k sont estimés
  ensemble par moindres carrés (droite f_mer = F_hotel + k x v^3 ; exacte avec deux années) ;
* avec une seule année, k est calculé à F_hotel fixé (valeur de config.yaml, H).
Les heures passées au port ne sont pas déclarées : l'hypothèse de 6.4 « H_port = 8 760 - H_mer »
est fausse dès que le navire passe une partie de l'année hors d'Europe (2022 : 2 431 h en mer
seulement). F_hotel n'est donc PAS tiré des émissions à quai ; un ordre de grandeur indicatif
est affiché avec H_port = H_mer x 58 / 110 (rythme de la boucle publiée, H).
Limites : moyenne des v^3 > cube de la moyenne (inégalité de Jensen : + 4,5 % sur la boucle
publiée), donc k un peu surestimé ; l'effet des vagues de l'année est compris dans k.

Ce programme NE modifie PAS config.yaml : il affiche les valeurs calibrées et dit de combien
les ordres de grandeur de l'audit (Q-C, E4) bougent. Le choix de les adopter revient à Sarra.

Lien avec le cours : aucun modèle de RO ; c'est l'estimation des paramètres de la fonction
de coût convexe F(t) utilisée par la PL de l'audit (partie 1).

Utilisation (PowerShell, à la racine du dépôt, environnement virtuel activé)
-------------------------------------------------------------------------
    python -m src.models.calibration_mrv --fichier data\\raw\\mrv\\2019-v215-emission-report.xlsx
    (plusieurs fichiers : répéter --fichier ; un fichier .csv convient aussi)
Sortie : resultats/e4/calibration_mrv.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from src.config import CARBURANT_PROVISOIRE, RACINE, Config, charger_config

IMO_MERAVIGLIA = "9760512"
HEURES_AN = 8760.0
# Colonnes cherchées par mots-clés (le format des fichiers change selon l'année) : tous les mots doivent y être.
COLONNES = {
    "imo": [["imo"]],
    "nom": [["name"]],
    "periode": [["reporting period"]],
    "conso_totale_t": [["total fuel consumption"]],
    "co2_total_t": [["total co", "emissions", "[m tonnes]"]],
    "co2_quai_t": [["at berth"]],
    "heures_mer": [["time spent at sea"]],
    "conso_par_mille_kg": [["fuel consumption per distance"]],
}
EXCLURE = ["per transport", "pax", "freight", "laden", "ets", "ch4", "n2o", "co2eq", "co₂eq"]


class FichierMRVIllisible(ValueError):
    """Format inattendu : message en clair avec les colonnes trouvées."""


def _norm(x) -> str:
    return str(x).lower().replace("₂", "2").replace("\n", " ")


def lire_rapport(fichier: Path) -> pd.DataFrame:
    """Le fichier public de THETIS-MRV (Excel ou CSV), ligne d'en-tête retrouvée automatiquement."""
    fichier = Path(fichier)
    if not fichier.exists():
        raise FileNotFoundError(f"Fichier introuvable : {fichier}")
    if fichier.suffix.lower() == ".csv":
        brut = pd.read_csv(fichier, header=None, dtype=str)
    else:
        try:
            brut = pd.read_excel(fichier, header=None, dtype=str)
        except ImportError as e:
            raise ImportError("Lecture des fichiers Excel : lancer  python -m pip install openpyxl") from e
    for i in range(min(20, len(brut))):
        if any("imo" in _norm(v) for v in brut.iloc[i].dropna()):
            t = brut.iloc[i + 1:].copy()
            t.columns = [str(c).strip() for c in brut.iloc[i]]
            t = t.loc[:, ~pd.Index(t.columns).duplicated()]     # en-têtes répétés (fichier 2024) : la première
            return t.reset_index(drop=True)
    raise FichierMRVIllisible(f"{fichier.name} : aucune ligne d'en-tête avec « IMO » dans les 20 premières lignes")


def colonnes(t: pd.DataFrame) -> dict:
    """{nom interne : nom de la colonne du fichier}, par mots-clés ; erreur claire s'il en manque."""
    trouvees, manquantes = {}, []
    for cle, variantes in COLONNES.items():
        cand = [c for c in t.columns for mots in variantes
                if all(m in _norm(c) for m in mots) and not any(x in _norm(c) for x in EXCLURE if x not in mots)]
        if cle == "co2_total_t":
            cand = [c for c in cand if "per" not in _norm(c) and "from" not in _norm(c) and "berth" not in _norm(c)]
        if cand:
            trouvees[cle] = cand[0]
        elif cle not in ("nom", "co2_total_t"):
            manquantes.append(cle)
    if manquantes:
        raise FichierMRVIllisible(f"Colonnes introuvables : {manquantes}. Colonnes du fichier : {list(t.columns)}")
    return trouvees


def lignes_navire(t: pd.DataFrame, imo: str = IMO_MERAVIGLIA) -> tuple[pd.DataFrame, dict]:
    col = colonnes(t)
    imos = t[col["imo"]].astype(str).str.replace(r"\.0$", "", regex=True).str.strip()
    sel = t[imos == str(imo)].copy()
    out = pd.DataFrame({k: sel[c].values for k, c in col.items()})
    for k in ("conso_totale_t", "co2_total_t", "co2_quai_t", "heures_mer", "conso_par_mille_kg"):
        if k in out:
            out[k] = pd.to_numeric(out[k].astype(str).str.replace(",", ".").str.replace(" ", ""), errors="coerce")
    return out, col


RAPPORT_QUAI_MER = 58.0 / 110.0         # heures à quai / heures en mer de la boucle publiée (H, indicatif)


def calibrer(l: dict, cfg: Config) -> dict:
    """Mesures d'une année déclarée (dictionnaire de lignes_navire) ; k à F_hotel fixé (config.yaml)."""
    co2_mgo = cfg.v("carburant.co2_mgo_t_par_t")
    f_hotel = cfg.v("carburant.f_hotel_tph")
    k_actuel = (cfg.v("carburant.f_ref_tph") - f_hotel) / cfg.v("carburant.v_ref_kn") ** 3
    c_berth = l["co2_quai_t"] / co2_mgo
    c_mer = l["conso_totale_t"] - c_berth
    h_mer = l["heures_mer"]
    distance = l["conso_totale_t"] * 1000.0 / l["conso_par_mille_kg"]
    v = distance / h_mer
    f_mer = c_mer / h_mer
    modele = f_hotel + k_actuel * v ** 3
    return {"periode": l.get("periode"), "conso_totale_t": l["conso_totale_t"], "conso_quai_t": c_berth,
            "conso_mer_t": c_mer, "heures_mer": h_mer, "distance_nm": distance, "vitesse_moyenne_kn": v,
            "conso_mer_tph": f_mer, "modele_actuel_tph": modele, "ecart_modele_pct": 100 * (f_mer / modele - 1),
            "k_a_f_hotel_fixe": (f_mer - f_hotel) / v ** 3,
            "f_hotel_indicatif_tph": c_berth / (h_mer * RAPPORT_QUAI_MER)}


def ajuster(annees: pd.DataFrame, cfg: Config) -> dict:
    """F_hotel et k : moindres carrés sur f_mer = F_hotel + k v^3 (au moins deux vitesses différentes) ;
    sinon k à F_hotel fixé. Renvoie {"f_hotel_tph", "k", "methode"}."""
    x, y = annees.vitesse_moyenne_kn.to_numpy() ** 3, annees.conso_mer_tph.to_numpy()
    if len(annees) >= 2 and x.max() - x.min() > 1e-6:
        k = float(((x - x.mean()) * (y - y.mean())).sum() / ((x - x.mean()) ** 2).sum())
        f = float(y.mean() - k * x.mean())
        if f > 0 and k > 0:
            return {"f_hotel_tph": f, "k": k, "methode": f"droite sur {len(annees)} années (moindres carrés)"}
    return {"f_hotel_tph": cfg.v("carburant.f_hotel_tph"), "k": float(annees.k_a_f_hotel_fixe.median()),
            "methode": "k à F_hotel fixé (config.yaml, H)"}


def cfg_calibree(cfg: Config, f_hotel: float, k: float) -> Config:
    """config.yaml avec F_hotel et k remplacés (k passe par f_ref = f_hotel + k x v_ref^3, comme fuel.py)."""
    v_ref = cfg.v("carburant.v_ref_kn")
    return cfg.avec({"carburant.f_hotel_tph": f_hotel, "carburant.f_ref_tph": f_hotel + k * v_ref ** 3})


def effet_audit(cfg: Config, jeux: dict, racine: Path = RACINE) -> pd.DataFrame:
    """De combien les ordres de grandeur de E4 bougent : horaire publié, A et B, pour chaque jeu de paramètres."""
    from src.models import schedule_audit as sa
    from src.models.berthing import duree_min_escale
    from src.models import reglages as rg
    q4, hor = sa.entrees_provisoires(cfg)
    try:
        hs = rg.hs_saison(racine)
        q4["hs"] = [hs[f"T{k}"] for k in q4.seq]
    except FileNotFoundError:
        pass                                     # sans les sorties de E3 : Hs = 0,5 m (H)
    lignes = []
    for nom, c in jeux.items():
        s = rg.s_min_ports(c, duree_min_escale(c), list(q4.to_id[:-1]))
        a = sa.auditer_horaire(q4, hor, c, s, escales_fixees=True)
        b = sa.auditer_horaire(q4, hor, c, s)
        sat = b.duals[(b.duals.famille == "escale_min") & b.duals.sature].set_index("port_id").dual_usd_par_h
        lignes.append({"parametres": nom, "f_hotel_tph": c.v("carburant.f_hotel_tph"),
                       "k": (c.v("carburant.f_ref_tph") - c.v("carburant.f_hotel_tph")) / c.v("carburant.v_ref_kn") ** 3,
                       "carburant_publie_t": a.totaux["carburant_mer_publie_t"],
                       "cout_publie_usd": a.totaux["cout_publie_usd"],
                       "gain_A_usd": a.totaux["gain_usd"], "gain_A_pct": a.totaux["gain_pct"],
                       "gain_B_usd": b.totaux["gain_usd"], "gain_B_pct": b.totaux["gain_pct"],
                       "escales_saturees_B": " ".join(rg.escales_saturees(b)) or "aucune",
                       "heure_escale_palerme_usd": float(sat.get("ITPMO", float("nan")))})
    return pd.DataFrame(lignes)


def main(argv=None, racine: Path = RACINE) -> int:
    ap = argparse.ArgumentParser(description="Calibration de F_hotel et k sur les rapports EU MRV (THETIS-MRV).")
    ap.add_argument("--fichier", action="append", required=True, help="rapport public de THETIS-MRV (.xlsx ou .csv)")
    ap.add_argument("--imo", default=IMO_MERAVIGLIA, help="numéro OMI du navire (défaut : MSC Meraviglia)")
    a = ap.parse_args(argv)
    cfg = charger_config()
    annees = []
    for f in a.fichier:
        try:
            t = lire_rapport(Path(f))
            sel, col = lignes_navire(t, a.imo)
        except (FileNotFoundError, ImportError, FichierMRVIllisible) as e:
            print(e)
            return 1
        print(f"{Path(f).name} : colonnes utilisées : " + " ; ".join(f"{k} = « {c} »" for k, c in col.items()))
        if sel.empty:
            print(f"  Navire {a.imo} absent de ce fichier.")
            continue
        for r in sel.to_dict("records"):
            if any(pd.isna(r.get(k)) for k in ("conso_totale_t", "co2_quai_t", "heures_mer", "conso_par_mille_kg")):
                print(f"  {r.get('periode')} : valeur manquante, année écartée.")
                continue
            annees.append(calibrer(r, cfg.avec(CARBURANT_PROVISOIRE)))   # écart mesuré au modèle d'avant (H)
    if not annees:
        print("Aucune année exploitable : F_hotel et k restent (H).")
        return 1
    res = pd.DataFrame(annees)
    pd.set_option("display.width", 220, "display.max_columns", 20, "display.float_format", "{:.4g}".format)
    print("\nMesures par année (carburant à quai = CO2 à quai / 3,206, H) :")
    print(res.to_string(index=False))
    aj = ajuster(res, cfg.avec(CARBURANT_PROVISOIRE))
    f_hotel, k = aj["f_hotel_tph"], aj["k"]
    prov = cfg.avec(CARBURANT_PROVISOIRE)
    f0 = prov.v("carburant.f_hotel_tph")
    k0 = (prov.v("carburant.f_ref_tph") - f0) / prov.v("carburant.v_ref_kn") ** 3
    print(f"\nCalibration ({aj['methode']}) : F_hotel = {f_hotel:.3f} t/h ; k = {k:.4e} t/h/noeud³ ; "
          f"consommation à 21 noeuds = {f_hotel + k * 21 ** 3:.2f} t/h. Valeurs provisoires d'avant (H) : "
          f"{f0:.1f} t/h ; {k0:.3e} ; {f0 + k0 * 21 ** 3:.1f} t/h. config.yaml contient : "
          f"{cfg.v('carburant.f_hotel_tph')} t/h.")
    k_fixe = float(((res.conso_mer_tph - f0) / res.vitesse_moyenne_kn ** 3).median())
    print(f"Avec F_hotel fixé à {f0:.1f} t/h (valeur provisoire, H) : k = {k_fixe:.3e} (médiane des années).")
    jeux = {"provisoire (H, avant calibration)": prov,
            f"calibré EU MRV ({aj['methode']})": cfg_calibree(cfg, f_hotel, k),
            f"k seul (F_hotel = {f0:.1f}, H)": cfg_calibree(cfg, f0, k_fixe)}
    eff = effet_audit(cfg, jeux, racine)
    print("\nEffet sur l'audit de l'horaire (E4) :")
    print(eff.to_string(index=False))
    out = Path(racine) / "resultats" / "e4"
    out.mkdir(parents=True, exist_ok=True)
    res.to_csv(out / "calibration_mrv.csv", index=False, float_format="%.6g")
    eff.to_csv(out / "calibration_mrv_effet.csv", index=False, float_format="%.4f")
    print("\nSorties : resultats/e4/calibration_mrv.csv et calibration_mrv_effet.csv. config.yaml n'est pas modifié.")
    return 0


if __name__ == "__main__":
    from src import sortie_utf8
    sortie_utf8()                       # sortie en UTF-8 sous Windows (| Out-File)
    sys.exit(main())
