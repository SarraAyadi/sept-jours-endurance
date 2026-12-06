# Bibliographie et documents utilisés

> **À quoi sert ce fichier.** Lister **tous** les documents, articles et liens du projet, et dire pour chacun **ce qu'on en a repris et où**. Il sert à la bibliographie du rapport et à la soutenance (« ce qu'on a repris de chaque article »).
>
> **Ce qui n'est pas ici.** Les fichiers de données (ERA5-Ocean, World Port Index, horaires, prix) sont décrits dans `data/SOURCES.md`, une ligne par source. Les choix faits à partir de ces documents sont dans `docs/DECISIONS.md`.
>
> **Où sont les fichiers.** Les PDF fournis par Sarra sont rangés dans `docs/sources/` (dépôt privé, pour usage dans le projet). Les supports de cours et les fiches de lecture sont dans le dossier de travail du projet (hors dépôt).
>
> **Dates.** « Publié » = date du document ; « relevé » = jour où on l'a lu.
>
> **Dans le tableau de bord.** Les mêmes sources, avec les mêmes identifiants, sont affichées et cliquables : page annexe « Sources » et bas de chaque chapitre (`app/sources.py`, D-E6-31). Garder les deux listes à jour ensemble.

---

## 1. Articles scientifiques

| # | Référence | Accès | Ce qu'on en a repris | Où dans le projet |
|---|---|---|---|---|
| A1 | Y. Suo, Y. Lin, L. Cui, Q. Mei, S. Fang, G. Li, T. Zhang, « A Knowledge Graph-Driven Framework for Complex Vessel Behavior Recognition and Frequent Sequential Pattern Mining Using AIS Data », *Journal of Marine Science and Engineering*, 14, 1688, 2026. https://doi.org/10.3390/jmse14181688 | Libre (licence CC BY). PDF dans le dossier de travail du projet | **Argument de positionnement** : vent, courant et marée absents de leur graphe (limite qu'ils reconnaissent). Relation `NEXT` entre tronçons. Seuils présentés comme des choix testés à ± 20 %. Idée d'**ablation** (optimiser sans puis avec le climat). Réponse honnête à « pourquoi Neo4j ? » (lisibilité et traçabilité, pas la vitesse) | Introduction, état de l'art, E2 (schéma), validation (notes, section 8.2) |
| A2 | K. Peng, H. Wang, Z. Hou, X. Zeng, T. Luo, « Decision support method of ATC special situation disposal based on knowledge graph », *Systems Engineering and Electronics*, 46(12), 4116-4127, 2024 (en chinois). DOI 10.12305/j.issn.1001-506X.2024.12.20. https://www.sys-ele.com/EN/Y2024/V46/I12/4116 | Texte intégral obtenu par Sarra, lu le 13/11/2026. Fiche de lecture : `Article_Peng_2024_KG_ATC.md` (dossier de travail) | **Aide à la décision en deux étages** (règles d'abord, graphe en secours) : ancrage de l'assistant « Radio des stands ». Constats pour le positionnement : météo absente du schéma ; la « décision » y est retrouvée par similarité, pas calculée. **Non repris :** apprentissage profond, fusion par coefficient de Jaccard | E6b (section 9), état de l'art (notes, section 8.5) |
| A3 | Deryck, Mitsikas, Almpani et al., « Aligning, interoperating, and co-executing air traffic control rules across PSOA RuleML and IDP », LNCS 11784, 52-66, 2019. DOI 10.1007/978-3-030-31095-0_4 | Libre (version auteur) : https://lirias.kuleuven.be/retrieve/545081 ; lu le 12/11/2026 | **Ancrage du projet** : des règles formalisées (nos nœuds `Regulation`, M4), puis une optimisation (chez eux l'ordre d'atterrissage) | E2, M4, état de l'art (notes, section 8.3) |
| A4 | Phojanamongkolkij, Bonner, Levitt, « Airspace research and development portfolio assessment of Urban Air Mobility using knowledge graph data science », AIAA Aviation, 2024. DOI 10.2514/6.2024-3784 | Libre (NASA) : https://ntrs.nasa.gov/api/citations/20240005529/downloads/Aviation_GDS_2024_v2.pdf ; lu le 12/11/2026 | Rien de repris dans les modèles (un seul algorithme, PageRank, hors du cours ; aucune optimisation). Cité dans l'état de l'art | État de l'art |
| A5 à A8 | Liu et al. (2026, *IEEE IoT Journal*) ; Huang et DeLaurentis (2025, AIAA) ; Jiang et Wang (2026, SPIE) ; Wang et al. (2026, RAITS) ; Jing et al. (2025, AIAA). Références complètes en section 8.3 des notes | Pas trouvés en accès libre (Jing : rapport FAA libre, https://rosap.ntl.bts.gov/view/dot/93350) | **Rien repris à ce jour** (non lus) | — |

## 2. Supports de cours (dossier de travail du projet)

| # | Document | Ce qu'on en a repris | Où |
|---|---|---|---|
| C1 | Slides de RO, Dr I. Abdeljaoued-Tej (`Cours_SlidesRO_Abdeljaoued-Tej.md`) | Plan du cours, forme standard, graphes | Toutes les étapes ; annexe « couverture du cours » |
| C2 | TD de Programmation Linéaire n° 1 (`TD_Programmation_lineaire_1.md`) | TD Q10 (z* = 90, y* = (1 ; 2)) pour contrôler PuLP et le signe des duals de HiGHS | Installation (E0), 5.0 bis |
| C3 | C. Gonzales, cours de PL et cours Big M, Phase I et Phase II, Farkas | Phase I écrite à la main, certificat de Farkas, Big M | E5b (`infeasibility.py`), E5a (PLNE) |
| C4 | Notebook du simplexe (`linprog`, PuLP) ; solveurs GLPK et lp_solve | Choix et pièges des solveurs | E0, section 5 |
| C5 | S. Grandcolas (Aix-Marseille Université), Bellman-Ford et flots | Exemples recalculés ; flot maximal et coupe minimale | E4a (Q-E), notes 4.F et 4.G |

## 3. Documents officiels des ports : quais de croisière (relevés le 18/11/2026)

> Utilisés pour la profondeur et la longueur des postes de croisière des 14 ports (étape E1, décisions D-E1-03 à D-E1-10). Type : **P** = profondeur au quai ; **T** = tirant d'eau admissible.

| # | Port | Auteur, document | Publié | Lien ou fichier | Ce qu'on en a repris |
|---|---|---|---|---|---|
| P1 | La Goulette | OMMP (Office de la Marine Marchande et des Ports), page du port | non daté | https://www.ommp.nat.tn/ports/goulette/ | 2 postes de croisière, 657 m ; −9 m et −8,8 m (lus comme T, H) ; chenal extérieur −12 m |
| P2 | Palerme | Autorité portuaire de la mer de Sicile occidentale, brochure croisière | 2019 | https://www.adsppalermo.it/sites/default/files/portofpalermocruise2019_0.pdf | Vittorio Veneto Sud 304,5 m, 12 m (P) ; Sammuzzo 371,5 m, 12 m (P) |
| P3 | Naples | Terminal Napoli (exploitant), page « Terminal Crociere » | tarifs 2025 | https://www.terminalnapoli.it/?page_id=59 | 7 postes, 1 100 m, 11 m au plus ; môles 9-10-11 : 390 m, 10,67 m (P) |
| P4 | Livourne | Porto di Livorno 2000 (exploitant), communiqué ; hébergé par Risposte Turismo | 2019 | https://www.risposteturismo.it/wp-content/uploads/2019/09/ComunicatoStampa_Livorno.pdf | Navires > 360 m, 12 m (T) |
| P5 | Marseille | Grand Port Maritime de Marseille, *Guide d'information portuaire*, version FR 2025 v2 (fourni par Sarra) | mis à jour en janvier 2025 (valeurs au 30/10/2023) | `docs/sources/ports/FRMRS_GPMM_Guide-Info-Portuaire_FR2025-v2.pdf` | Poste 162 : 10,90 m (T) ; 163 : 14,00 ; 181 à 186 : 12,50 à 13,00 ; passe Nord 15 m ; **règle du clair sous quille (§ 8.12, p. 62)** |
| P6 | Barcelone | Autorité portuaire de Barcelone, fiche « Características muelles y terminales » | non daté (avant le terminal H) | https://www.portdebarcelona.cat/es/media/577/download | Adossat A à E : 10,2 à 12,3 m (P), longueur non limitée |
| P7 | La Valette | Valletta Cruise Port (Global Ports Holding), brochure croisière et ferry | avril 2024 | https://globalportsholding.com/media/m3xbdtj1/valletta_cruise_port_cruise___ferry_brochure_april_2024.pdf | Pinto 1-2 : 307 m, 360 m, 11 m (P) ; Pinto 4-5 : 450 m, 11 à 12 m |
| P8 | Cagliari | Autorité portuaire de la mer de Sardaigne, « Caratteristiche dei porti » | non daté | https://www.adspmaredisardegna.it/en/portale-del-lavoro-portuale/caratteristiche-dei-porti/ | Molo Rinascita : 476 et 449 m, 10,9 m (T) |
| P8b | Cagliari | Ville de Cagliari, note de presse « Cagliari, città di crociere » | 29/08/2022 | https://www.comune.cagliari.it/portale/resources/cms/documents/Cagliari_Cruise_Port__nota_stampa_29aug22_vf.pdf | Fait : navire de 346 m accosté au Molo Rinascita (pas une limite) |
| P9 | Civitavecchia | Roma Cruise Terminal (exploitant), données techniques | non daté | https://www.romacruiseterminal.com/joomla/en/cruise-terminals/dati-tecnici-terminal-crociere | Quais 12 : 560 m, 12,8 m ; 13 : 795 m, 13,5 m ; 25 : 700 m, 13,5 m (P) |
| P10 | Gênes | Autorité portuaire de la mer Ligure occidentale, page Stazioni Marittime | non daté | https://portsofgenoa.com/en/port-basins/genoa-basins/basins-staz-mar-cruises-ge.html (**page retirée : 404 le 28/11/2026**) ; remplacée par la brochure « The Italian Riviera Cruise Destination », CLIA Cruise Week 2024 : https://www.portsofgenoa.com/documenti/pubblicazioni/CLIA_Cruise_Week_2024_-_Brochure.pdf | 10,5 m au plus (P), longueur non limitée ; Ponte dei Mille 340 et 290 m. **Écart (28/11/2026)** : la brochure 2024 donne −10 m au Ponte dei Mille ; `data/ports_croisiere.csv` garde 10,5 m (lu le 18/11) ; Gênes reste compatible dans les deux cas (10,0 ou 9,5 m admis pour 8,75 m) |
| P11 | Toulon | Ports Toulon Provence Méditerranée, « L'offre de la rade de Toulon » ; Var Provence Cruise Club, informations techniques | non datés | https://www.ports-tpm.fr/loffre-de-la-rade-de-toulon/ ; https://www.varprovence-cruise.com/fr/docks/welcome-to-our-port/toulon/technical-information-2-2/ | Môle d'Armement Nord : 340 m, 10 m (P) ; tirant d'eau admis 9 m (T) ; longueur max 340 m |
| P12 | Valence | Autorité portuaire de Valence, « Cuadernillo Valencia » v1.1 | révisé le 01/11/2023 | https://www.valenciaport.com/wp-content/uploads/CUADERNILLO-VALENCIA-1.1.pdf | Quais Cruceros uno à cuatro : 1 654 m, 14 m (P) ; chenal −18,5 m |
| P13 | Tarragone | Autorité portuaire de Tarragone, plan « Características de los muelles » (fourni par Sarra) | 05/05/2025 | `docs/sources/ports/ESTAR_APT_Planimetria_2025-05-05.pdf` | Balears extérieur : 461 m, 362 m max, 18,00 m (T) |
| P14 | Palma | Autorité portuaire des Baléares, rapport annuel 2023 | 12/12/2024 | https://www.portsdebalears.com/sites/default/files/APB%20Memoria%20Anual%202023%20-%20Digital%20%28A3%2912_12_2024%20final%20web_0.pdf | Poste P181 : 285 m (445 m avec ducs-d'Albe), 12 m (P) ; Dique del Oeste 1ʳᵉ ligne : 360 m, 12 m |
| P14b | Palma | Autorité portuaire des Baléares, instruction 01-25 (croisières) | signée le 18/03/2025 | https://portsdebalears.com/sites/default/files/INSTRUCCI%C3%93N%2001-25_Cruceros%20Tur%C3%ADsticos_Determinados%20muelles_PMI_imprimible.pdf | Postes prioritaires pour les croisières : P181 et P120 |

**Consultés mais non retenus comme source** (pas officiels, ou pas datés) : fiches de MedCruise (association des ports de croisière de Méditerranée) ; Avvisatore Marittimo de Livourne ; sites de guides de croisière (CruiseMapper, deck7) ; presse spécialisée (Shipping Italy, Mer et Marine), qui sert seulement à comprendre (par exemple : 10 m d'eau moins 1 m de pied de pilote = 9 m admis à Toulon).

## 4. Textes réglementaires et presse : règles du graphe (étape E2, relevés le 18/11/2026)

> Utilisés pour les nœuds `Regulation` du graphe (`data/kg/reglementations.csv`, `data/kg/zones_polygones.csv`), décisions D-E2-07 et D-E2-08. Les textes déjà cités en 6.14 des notes (zone ECA de Méditerranée, MEPC.361(79) ; EU ETS, directive (UE) 2023/959 ; FuelEU Maritime, règlement (UE) 2023/1805) sont repris tels quels.

| # | Auteur, document | Publié | Lien | Ce qu'on en a repris |
|---|---|---|---|---|
| R1 | OMI (Organisation maritime internationale), résolution MEPC.380(80), « Designation of the North-Western Mediterranean Sea as a Particularly Sensitive Sea Area » | adoptée le 07/07/2023 | https://wwwcdn.imo.org/localresources/en/KnowledgeCentre/IndexofIMOResolutions/MEPCDocuments/MEPC.380(80).pdf | Annexe 1 : points A à J de la limite (WGS84), de H à I le long de la côte sarde ; annexe 4 : mesures recommandées, 10 à 13 nœuds là où des cétacés sont signalés, navires de 300 GT et plus |
| R2 | OceanCare, communiqué « NW-Mediterranean Declared as PSSA to Protect Whales from Ship Strikes » | 06/07/2023 | https://www.oceancare.org/en/stories_and_news/imo-pssa/ | La PSSA couvre les eaux entre Valence et Gênes ; la réduction de vitesse n'est pas obligatoire |
| R3 | Steamship Mutual (assureur maritime), « North West Mediterranean Sea – PSSA » | 2023 | https://steamshipmutual.com/north-west-mediterranean-sea-particularly-sensitive-sea-area-nw-med-pssa | Couverture : sanctuaire Pelagos et corridor espagnol de migration des cétacés |
| R4 | TravelPulse, « Barcelona's New Tourist Tax Takes Effect » | 12/04/2026 | https://www.travelpulse.com/news/destinations/barcelona-s-new-tourist-tax-takes-effect-what-travelers-need-to-know | Croisiéristes en escale de moins de 12 h : 11 € depuis avril 2026 |
| R5 | CruiseMapper, « Barcelona moves toward higher cruise tax » | 23/06/2026 | https://www.cruisemapper.com/news/16370-barcelona-moves-toward-higher-cruise-tax | 11 € = 5 € municipaux + 6 € régionaux ; cible 30 € (24 € + 6 €), escales de moins de 12 h seulement |
| R6 | Cruise Industry News, « Barcelona Approves 24 Euro Tax for Cruise Passengers » | 20/07/2026 | https://cruiseindustrynews.com/cruise-news/2026/07/barcelona-approves-24-euro-tax-for-cruise-passengers/ | Vote de juillet 2026 (déjà cité en 6.6.2) |
| R7 | Ara, « Barcelona endorses charging 30 euros to cruise passengers in transit starting in 2030 » | 22/09/2026 | https://en.ara.cat/society/barcelona-endorses-charging-30-euros-to-cruise-passengers-in-transit-starting-in-2030_1_5857782.html | Hausse progressive (18 € dès 2027, 30 € en 2030) |
| R8 | Catalan News, « Barcelona to increase tourist tax for cruise passengers in transit » | 25/09/2026 | https://www.catalannews.com/society-science/item/barcelona-to-increase-tourist-tax-for-cruise-passengers-in-transit | Approbation initiale ; de 5 € à 24 € d'ici 2030 (part municipale) |
| R9 | The Olive Press, « Barcelona to more than quadruple tourist tax for cruise ship day-trippers » | 26/09/2026 | https://theolivepress.es/spain-news/2026/09/26/barcelona-cruise-ships-tourist-tax | 24 € dès avril 2027, 30 € en 2030 : calendrier différent de R7 et R8 (contradiction notée en D-E2-08) |

## 5. Presse : décisions réelles des compagnies pendant la tempête Harry (étape E5, relevées le 20/11/2026)

> Utilisées pour `reagir.decisions_reelles` (`config.yaml`) et la comparaison de la page « Drapeau rouge » (D-E5-04). Déjà citées en 6.14 des notes.

| # | Auteur, document | Publié | Lien | Ce qu'on en a repris |
|---|---|---|---|---|
| H1 | Cruise Mummy, « Cyclone Harry forces widespread cruise disruption as MSC and Silversea alter Mediterranean itineraries » | janvier 2026 | https://www.cruisemummy.co.uk/cyclone-harry-forces-widespread-cruise-disruption-as-msc-and-silversea-alter-mediterranean-itineraries/ | MSC World Europa : Messine (20/01) remplacée par Naples, La Valette (21/01) par Palerme ; changement annoncé le 16, confirmé le 17. Silver Muse : escale de nuit à La Valette (18-19/01) prolongée, encore à quai le 21/01 à 4 h (houle d'environ 4,7 m) ; La Goulette (20/01) et Cagliari (21/01) supprimées ; Valence (23/01) et Barcelone (24/01) maintenues |
| H2 | CruiseHive, « MSC World Europa blocked from port calls by Mediterranean cyclone » | janvier 2026 | https://www.cruisehive.com/msc-world-europa-blocked-from-port-calls-by-mediterranean-cyclone/197869 | Mêmes décisions pour le World Europa ; alertes rouges en Sicile, Sardaigne et Calabre, abaissées à orange le 21/01 au matin ; houle jusqu'à 9 m (presse, non utilisée dans les modèles) |
| M1 | EMSA, THETIS-MRV, rapports publics par navire (« EU MRV Publication of information »), versions 2019-v228, 2022-v241, 2023-v92, 2024-v255 | 2026 | https://mrv.emsa.europa.eu/#public/emission-report | Téléchargés par Sarra le 19/11/2026 (`data/raw/mrv/`, hors dépôt). MSC Meraviglia présent en 2019 et 2022 seulement : consommation, heures en mer, consommation par mille, CO₂ à quai → F_hotel = 2,648 t/h et k = 8,767·10⁻⁴ (D-E4-09) |

## 6. Outils du tableau de bord (étape E6, relevés le 19/11/2026)

| # | Document | Lien | Ce qu'on en a repris |
|---|---|---|---|
| O1 | Streamlit, documentation officielle (version 1.67) : `st.navigation` et `st.Page`, `st.cache_data` (`persist="disk"`), `st.cache_resource`, `st.query_params`, `streamlit.testing.v1.AppTest` | https://docs.streamlit.io | Navigation à 5 pages avec titres libres, préchauffage et cache sur le disque, situation dans l'adresse, tests automatiques des pages (D-E6-04 à D-E6-06) |
| O2 | Plotly pour Python, documentation officielle (version 7) : `Heatmap`, `Scatter`, `Bar` (motifs de remplissage) | https://plotly.com/python/ | Cartes sur la grille sans fond téléchargé, heatmap du calendrier, motifs hachurés pour l'impression en noir et blanc (D-E6-02, D-E6-03) |

---

## Journal d'utilisation

> Une ligne à chaque fois qu'un document sert à une décision ou à un chiffre.

| Date | Document | Utilisé pour | Décision |
|---|---|---|---|
| 18/11/2026 | P1 à P14b | Profondeur et longueur des postes de croisière des 14 ports | D-E1-03 à D-E1-10 |
| 18/11/2026 | P5, § 8.12 | Règle de marge : T sans marge, P + 0,50 m au quai, 10 % au chenal | D-E1-04 |
| 18/11/2026 | A1 (Suo et al.) | `NEXT` entre les tronçons d'une route ; nœuds d'état de la mer et priorité entre zones écartés | D-E2-01 |
| 18/11/2026 | A2 (Peng et al.) | Relation `TRIGGERED_BY` du scénario vers son déclencheur, écrite par Q5 ; requête de trace | D-E2-02 |
| 18/11/2026 | R1 à R3 | Limites officielles et mesures de la PSSA de Méditerranée nord-occidentale | D-E2-08 |
| 18/11/2026 | R4 à R9 | Montant 2026 (11 €) et cible (30 €) de la taxe de Barcelone ; contradiction avec 6.6.2 | D-E2-08 |
| 19/11/2026 | A1 (Suo et al.) | Seuils présentés comme des choix opérationnels et testés à ± 20 % : seuil de confort de Q-A à 2,0 et 3,0 m | `climat.sensibilite_seuil` (consigne de E3) |
| 19/11/2026 | `data/SOURCES.md`, ligne 1 (ERA5-Ocean, 1996 à 2025) | Calendrier climatique 52 semaines × 6 tronçons, intervalles, contrôle E1.0 | D-E3-01 à D-E3-06 |
| 20/11/2026 | `resultats/e3/hs_saison_troncons.csv` (E3, ERA5-Ocean) | Hs de chaque tronçon de l'audit Q-C à la place de 0,5 m (H) | D-E4-03 |
| 20/11/2026 | H1, H2 (presse, tempête Harry) | Décisions réelles traduites en 4 passages testables, comparées à l'outil | D-E5-04 |
| 19/11/2026 | M1 (THETIS-MRV) | Calibration de F_hotel et k, adoptée dans `config.yaml` | D-E4-08, D-E4-09 |
| 19/11/2026 | O1, O2 (Streamlit, Plotly) | Tableau de bord à 5 pages, cartes et graphiques en noir et blanc | D-E6-01 à D-E6-09 |
| 19/11/2026 | H1, H2 (presse, tempête Harry) | Tableau « précédent réel » de la page « Drapeau rouge » | D-E6-07 |
