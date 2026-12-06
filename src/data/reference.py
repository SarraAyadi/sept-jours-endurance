"""Données de référence partagées par les scripts de l'étape E1.

Ports : liste de la section 6.6.3 de RO_projet_notes.md (14 ports).
Les coordonnées ci-dessous sont APPROXIMATIVES (H) : elles servent seulement
de repli tant que data/ports.csv (World Port Index, fetch_ports.py) n'existe pas.

Boucle réelle : La Goulette -> Palerme -> Naples -> Livourne -> Marseille
-> Barcelone -> (journée en mer) -> La Goulette (section 6.0).
"""

# id (UN/LOCODE), nom, pays, lat, lon (H, 6.6.3), UE, rôle, motif de nom (WPI)
PORTS_6_6_3 = [
    ("TNLGN", "Tunis-La Goulette", "Tunisie", 36.81, 10.31, False, "boucle", r"GOULETTE|HALQ|TUNIS"),
    ("ITPMO", "Palerme", "Italie", 38.13, 13.37, True, "boucle", r"PALERMO"),
    ("ITNAP", "Naples", "Italie", 40.84, 14.26, True, "boucle", r"NAPOLI|NAPLES"),
    ("ITLIV", "Livourne", "Italie", 43.55, 10.30, True, "boucle", r"LIVORNO|LEGHORN"),
    ("FRMRS", "Marseille", "France", 43.30, 5.36, True, "boucle", r"MARSEILLE"),
    ("ESBCN", "Barcelone", "Espagne", 41.35, 2.17, True, "boucle", r"BARCELONA"),
    ("MTMLA", "La Valette", "Malte", 35.90, 14.51, True, "substitut", r"VALLETTA|VALETTA|MARSAXLOKK"),
    ("ITCAG", "Cagliari", "Italie", 39.21, 9.11, True, "substitut", r"CAGLIARI"),
    ("ITCVV", "Civitavecchia", "Italie", 42.09, 11.79, True, "substitut", r"CIVITAVECCHIA"),
    ("ITGOA", "Gênes", "Italie", 44.41, 8.92, True, "substitut", r"GENOVA|GENOA"),
    ("FRTLN", "Toulon", "France", 43.11, 5.93, True, "substitut", r"TOULON"),
    ("ESVLC", "Valence", "Espagne", 39.45, -0.32, True, "substitut", r"VALENCIA"),
    ("ESTAR", "Tarragone", "Espagne", 41.10, 1.23, True, "substitut", r"TARRAGONA"),
    ("ESPMI", "Palma de Majorque", "Espagne", 39.56, 2.64, True, "substitut", r"PALMA"),
]

# Pays tels qu'ils apparaissent dans la colonne « Country Code » du WPI
# (le fichier officiel écrit le nom du pays en toutes lettres, en anglais).
PAYS_WPI = {"Tunisie": "TUNISIA", "Italie": "ITALY", "France": "FRANCE",
            "Espagne": "SPAIN", "Malte": "MALTA"}

BOUCLE = ["TNLGN", "ITPMO", "ITNAP", "ITLIV", "FRMRS", "ESBCN", "TNLGN"]

# Tronçons T1 à T6 (même numérotation qu'en E1.0, 00.11)
TRONCONS = {f"T{i + 1}": (BOUCLE[i], BOUCLE[i + 1]) for i in range(6)}

# Cellules ERA5-Ocean renvoyées par l'interface au test E1.0
# (resultats/e1_0/resume_e1_0.md). Elles sont ajoutées d'office à
# l'échantillon pour pouvoir recontrôler les chiffres de 00.11.
CELLULES_E10 = {
    "T1": (37.5, 12.0),
    "T2": (39.5, 14.0),
    "T3": (42.0, 11.0),
    "T4": (43.5, 8.0),
    "T5": (42.5, 3.5),
    "T6": (39.0, 6.5),
}

# P(Hs > 2,5 m) par mois (%) obtenue en E1.0 (00.11), pour le contrôle croisé.
P_E10_MOIS = {
    "T1": [27.1, 26.2, 19.6, 15.6, 7.2, 2.4, 2.4, 1.1, 4.7, 9.0, 23.0, 27.3],
    "T2": [17.1, 15.6, 11.3, 5.3, 2.8, 0.4, 0.5, 0.4, 3.2, 4.6, 15.8, 17.0],
    "T3": [9.2, 8.5, 5.8, 2.4, 0.5, 0.2, 0.2, 0.4, 1.7, 3.3, 10.8, 11.1],
    "T4": [13.4, 11.3, 9.9, 5.6, 1.7, 0.6, 0.8, 1.0, 2.3, 6.9, 13.2, 14.1],
    "T5": [27.3, 25.5, 18.0, 10.9, 5.8, 3.1, 2.5, 1.6, 4.9, 13.1, 23.6, 26.0],
    "T6": [37.6, 34.7, 27.2, 18.8, 11.0, 4.3, 4.7, 3.9, 9.1, 16.6, 34.0, 38.8],
}

# Navire (section 6.4) : valeurs réelles utiles au filtre Q1
NAVIRE = {"id": "IMO9760512", "name": "MSC Meraviglia", "draft_m": 8.75,
          "loa_m": 315.83, "beam_m": 43.0, "air_draft_m": 65.0}

# Contraste hiver (décembre à février) / saison réelle (4 juin au 8 octobre) obtenu en
# E1.0 (00.11) : P hiver (%), P saison (%), écart (points), bornes de l'intervalle de
# confiance à 95 % (rééchantillonnage des années, 5 000 tirages, graine 2026).
# Sert au contrôle de src/climate.py (étape E3).
CONTRASTE_E10 = {
    "T1": (26.9, 2.8, 24.1, 20.9, 27.5),
    "T2": (16.6, 1.3, 15.3, 13.4, 17.3),
    "T3": (9.6, 0.7, 8.9, 7.3, 10.6),
    "T4": (13.0, 1.4, 11.6, 9.7, 13.5),
    "T5": (26.3, 3.4, 22.9, 19.7, 26.2),
    "T6": (37.1, 6.1, 31.0, 27.4, 34.5),
}
