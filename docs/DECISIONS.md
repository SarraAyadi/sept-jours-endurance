# Journal des décisions du projet « 7 jours d'endurance »

> **À quoi sert ce fichier.** Garder, pour chaque choix du projet, **ce qu'on a décidé, pourquoi, ce qu'on a écarté, qui a décidé** et **ce que ça change dans les chiffres**. Il sert à répondre au jury (« pourquoi avez-vous fait ça ? ») et à écrire le chapitre « méthode » du rapport.
>
> **Règles.** Une décision par entrée, numérotée (`D-<étape>-<numéro>`). Toute valeur inventée ou modélisée est marquée **(H)**. Les sources sont détaillées dans `docs/BIBLIOGRAPHIE.md` (documents, articles, liens) et `data/SOURCES.md` (fichiers de données). Les heures sont en temps universel coordonné (UTC).
>
> **Lien avec les notes.** Le journal complet, au jour le jour, reste la section 00.8 des notes de travail de Sarra (`RO_projet_notes.md`, hors du dépôt depuis le 18 novembre 2026, D-E2-10). Ce fichier-ci en est la version **lisible et justifiée**, mise à jour à chaque étape.
>
> **Qui décide.** « Sarra » = choix fait par Sarra ; « validé par Sarra » = choix proposé lors de l'analyse, puis validé par Sarra ; « choix technique » = choix d'implémentation, noté et signalé.

---

## Étape E1, fin : quais de croisière (18 novembre 2026)

### D-E1-01. World Port Index : copie miroir au format officiel
- **Décision :** utiliser `data/raw/UpdatedPub150.csv` (publication 150 de la NGA, *National Geospatial-Intelligence Agency*), pris sur une copie miroir publique, et le versionner.
- **Pourquoi :** le portail officiel (msi.nga.mil) était en maintenance le 18/11/2026. Le fichier a le format officiel (3 807 ports, 109 colonnes) et contient nos 14 ports par UN/LOCODE (code des Nations unies des lieux).
- **Limite :** date exacte de la copie inconnue (probablement 2024). À remplacer par la version du mois au retour du portail.
- **Qui :** Sarra. **Source :** `data/SOURCES.md`, ligne 5.

### D-E1-02. Ne pas générer `data/ports.csv` avec la profondeur du quai de commerce
- **Décision :** `data/ports.csv` n'est pas généré tant que les quais de croisière ne sont pas relevés.
- **Pourquoi :** le World Port Index (WPI) donne la profondeur du quai de **commerce**. Avec elle, 4 ports de la boucle (La Goulette, Naples, Livourne, Barcelone) et 4 substituts (Toulon, Cagliari, Civitavecchia, Palma) sortent « incompatibles ». C'est faux pour la boucle, puisque le navire y fait escale, et deux de ces substituts (Toulon et Cagliari) sont les réponses de E5a.
- **Qui :** Sarra.

### D-E1-03. Profondeurs des quais de croisière : sources officielles uniquement
- **Décision :** pour les 14 ports, on ne retient que les chiffres publiés par l'**autorité portuaire** ou l'**exploitant du terminal de croisière**, avec le lien et la date. Si rien n'est publié : « inconnu », jamais une valeur inventée.
- **Pourquoi :** règle « données réelles d'abord ». Les sites d'agences de voyage et les annuaires commerciaux recopient des valeurs sans date ni source.
- **Écarté :** les fiches de MedCruise (l'association des ports de croisière de Méditerranée) et les sites de guides de croisière. Ils sont utiles pour orienter la recherche, pas comme source.
- **Qui :** Sarra.

### D-E1-04. Deux sortes de chiffres : profondeur (P) et tirant d'eau admissible (T)
- **Décision :** chaque valeur de quai porte un **type** :
  - **P** = profondeur d'eau au quai ;
  - **T** = tirant d'eau admissible (le tirant d'eau maximal accepté par le port, marge déjà comptée).
- **Règle de compatibilité retenue** (tirant d'eau du navire : 8,75 m) :
  - valeur **T** : compatible si **8,75 m ≤ T** (le port a déjà pris sa marge) ;
  - valeur **P** au quai : compatible si **8,75 + 0,50 = 9,25 m ≤ P** **(H)** ;
  - **chenal d'accès** : marge de 10 % (8,75 × 1,10 = 9,625 m), comme avant.
- **Pourquoi :** le *Guide d'information portuaire* du port de Marseille (§ 8.12, « Clair sous quille ») donne la règle générale : 10 % à 15 % d'eau sous la coque dans les chenaux d'accès, 0,30 m à 0,50 m aux postes. Appliquer 10 % à un quai, et surtout à un tirant d'eau admissible, compte la marge deux fois. On prend 0,50 m, le haut de la fourchette, par prudence.
- **Écarté :** garder 10 % partout (règle du 13/11/2026 dans `fetch_ports.py`), car elle déclare incompatibles des ports où le navire fait escale.
- **Effet :** toutes les valeurs P relevées sont d'au moins 10 m, donc compatibles avec 0,50 m comme avec 10 %. **La règle ne change le verdict que pour La Goulette** (voir D-E1-05).
- **Qui :** validé par Sarra. **Source :** `docs/sources/ports/FRMRS_GPMM_Guide-Info-Portuaire_FR2025-v2.pdf`, p. 62.

### D-E1-05. La Goulette : « tirant d'eau −9 m et −8,8 m » lu comme un tirant d'eau admissible (T) (H)
- **Décision :** les valeurs de l'OMMP (Office de la Marine Marchande et des Ports) pour les 2 postes de croisière (657 m au total) sont traitées comme des **T**, marquées **(H)**, avec la mention « à confirmer auprès de l'OMMP ».
- **Pourquoi :**
  1. **Le fait réel :** lues comme une profondeur, même avec la plus petite marge de Marseille (0,30 m), elles donnent 9,0 − 0,30 = 8,70 m, moins que 8,75 m. La Goulette serait incompatible, alors que le Meraviglia y fait escale chaque semaine en 2026.
  2. **Le vocabulaire :** l'OMMP donne un « tirant d'eau » pour chaque poste, comme le « T.E. admis » du port de Marseille.
- **Limite :** en français, « tirant d'eau » est ambigu (à Toulon, le même mot désigne la profondeur de 10 m et l'admissible de 9 m). Le poste à 8,8 m ne passe qu'à **5 cm** près : point fragile, à annoncer en soutenance.
- **Écarté :** lecture « profondeur » (contredite par l'escale réelle) ; valeur inventée.
- **Qui :** validé par Sarra.

### D-E1-06. Livourne : communiqué de l'exploitant accepté
- **Décision :** retenir **12 m (T)** et des navires de plus de 360 m, d'après le communiqué de Porto di Livorno 2000 (exploitant du terminal de croisière), 2019.
- **Pourquoi :** c'est l'auteur qui fait la source officielle, pas le site qui héberge le document (ici Risposte Turismo). On note les deux dans la bibliographie.
- **Limite :** le communiqué ne nomme pas le poste (« quais du port de commerce »). Les fiches de l'Avvisatore Marittimo de Livourne (poste 43 : 11,5 m ; postes 44 et 45 : 12 m) vont dans le même sens, mais ne sont pas retenues comme source.
- **Qui :** validé par Sarra.

### D-E1-07. Cagliari : longueur maximale « inconnue » au lieu des 304 m du WPI
- **Décision :** longueur maximale du navire = **inconnu** ; remarque : « navire de 346 m accosté au Molo Rinascita le 29/08/2022 (note de presse de la Ville de Cagliari) ». Profondeur : **10,9 m (T)**, Autorité portuaire de la mer de Sardaigne.
- **Pourquoi :** le WPI donne 304 m, moins que le Meraviglia (315,83 m). Mais un navire de 346 m y a accosté : le chiffre du WPI est démenti par les faits. Aucune longueur maximale officielle n'est publiée. La note de la Ville prouve un accostage, ce n'est pas une limite.
- **Effet :** le test de longueur affiche « inconnue » au lieu de « incompatible ».
- **Qui :** validé par Sarra.

### D-E1-08. Barcelone, terminal H (MSC) : valeur du quai Adossat (H)
- **Décision :** **10,2 m (P) (H)**, la plus petite profondeur publiée pour le quai Adossat (terminaux A à E : 10,2 à 12,3 m), avec la mention « terminal H non publié, valeur du quai Adossat ». Longueur : non limitée (fiche de l'Autorité portuaire de Barcelone).
- **Pourquoi :** le terminal H est construit sur le même quai que les terminaux A à E. Prendre la plus petite valeur est le choix prudent. 10,2 m ≥ 9,25 m.
- **Écarté :** « inconnu » (Barcelone, port de la boucle, n'aurait alors aucune valeur de quai).
- **Qui :** validé par Sarra.

### D-E1-09. Marseille : poste 162, 10,90 m (T)
- **Décision :** retenir le **poste 162** (Môle Léon Gourret, gare maritime du terminal MPCT, *Marseille Provence Cruise Terminal*) : **10,90 m (T)**. Les autres postes de croisière, notés pour information : 163 = 14,00 m ; 181 à 186 = 12,50 à 13,00 m. Passe Nord (accès) : 15 m. Longueur : non publiée.
- **Pourquoi :** c'est la plus petite valeur parmi les postes de croisière de la partie Nord, donc le choix prudent. Le poste 160 (8,90 m) n'est pas retenu, car il ne sert pas aux grands paquebots.
- **Source :** *Guide d'information portuaire*, port de Marseille Fos, mis à jour en janvier 2025, valeurs au 30/10/2023 (document fourni par Sarra).
- **Qui :** validé par Sarra.

### D-E1-10. Tarragone : quai Balears extérieur
- **Décision :** **18,00 m (T)**, longueur maximale du navire **362 m**, quai de 461 m.
- **Source :** plan « Características de los muelles », Autorité portuaire de Tarragone, mis à jour le 05/05/2025 (document fourni par Sarra).
- **Qui :** Sarra (document fourni).

### D-E1-11. Bibliographie et documents dans le dépôt
- **Décision :** tous les documents et liens fournis ou utilisés sont listés dans `docs/BIBLIOGRAPHIE.md`, avec **ce qu'on en a repris et où**. Les PDF sont rangés dans `docs/sources/` (dépôt privé).
- **Pourquoi :** la soutenance doit dire ce qui a été repris de chaque article (décision du 12/11/2026) ; le rapport a besoin d'une bibliographie complète.
- **Qui :** Sarra.

### D-E1-12. Intégration : un fichier `data/ports_croisiere.csv` prioritaire sur le WPI (choix « 1 »)
- **Décision :** une ligne par port (poste, valeur, type P ou T, longueur maximale, longueur du quai, chenal officiel, source, lien, dates, (H), remarque). `fetch_ports` le lit et le contrôle : une valeur sans type, sans source ou sans date de relevé arrête le programme.
- **Pourquoi :** les données restent séparées du code, chacune avec sa source, et rien n'est perdu quand on relance `fetch_ports`.
- **Écarté :** valeurs dans `config.yaml` (fait pour les paramètres des modèles, pas pour les données) ; correction à la main de `data/ports.csv` (réécrit à chaque lancement).
- **Qui :** validé par Sarra.

### D-E1-13. Chenal : celui du WPI n'est plus utilisé quand le port publie son quai (choix « a »)
- **Décision :** pour un port présent dans `ports_croisiere.csv`, seul le chenal **officiel** publié par le port compte (La Goulette 12 m, Marseille 15 m, Valence 18,5 m), avec la marge de 10 % (H).
- **Pourquoi :** c'est le commandant du port qui fixe le tirant d'eau admissible, en tenant compte des fonds (guide du port de Marseille). Le chenal du WPI (9,4 m à Barcelone, Palma et Toulon) bloquerait Barcelone, où le navire fait escale chaque semaine. Pour nos 14 ports, les valeurs du WPI tombent toutes sur des paliers de 5 pieds : ce sont probablement des bornes de classes, pas des mesures.
- **Écarté :** garder le chenal du WPI (verdict faux pour Barcelone).
- **Qui :** validé par Sarra.

### D-E1-14. `max_draft_m` = plus grand tirant d'eau de navire accepté ; Q1 devient « 8,75 m ≤ max_draft_m »
- **Décision :** toutes les valeurs sont ramenées à un seul chiffre, le plus petit de : T ; P − 0,50 m ; chenal / 1,10. La requête Q1 compare directement le tirant d'eau du navire à ce chiffre, sans autre marge.
- **Pourquoi :** une seule règle simple, identique en Python et dans Neo4j ; la marge est appliquée une seule fois, au bon endroit.
- **Effet :** la colonne `max_draft_m` change de sens (avant : profondeur limitante, comparée à 8,75 × 1,10). **En E2, la requête Q1 de 6.6.6 doit devenir `s.draft_m <= p.max_draft_m`** et lire `max_loa_unlimited` (longueur « non limitée » : Barcelone, Gênes).
- **Qui :** validé par Sarra.

### D-E1-15. Accès des ports à la grille : part de terre maximale portée de 25 % à 30 % (H)
- **Décision :** `routage.part_terre_acces_max` = 0,30 (au lieu de 0,25).
- **Pourquoi :** avec les coordonnées du WPI, le segment Palerme → nœud nord-ouest (38,5 ; 13,0) passe de 4 à 5 points de terre sur 19 (21 % → 26 %) et l'accès disparaît (même chose à Tarragone). C'est un effet de seuil, pas de géographie : T1 sur la grille passait alors à +10,9 % de `searoute` et le contournement de la tempête de 69,9 à 51,6 milles. À 30 % : contournement 69,6 milles, les six tronçons dans la tolérance du test.
- **Contrepartie :** deux accès de plus (Barcelone vers le sud-ouest, Toulon vers l'ouest), de part de terre comparable.
- **Écarté :** garder 25 % (résultats qui basculent sur un seul point de contrôle).
- **Contrôle de sensibilité (18/11/2026, après la décision) :**

  | Seuil | T1 grille / `searoute` | Contournement de `tempete_sicile` | Phase I à 16 nœuds |
  |---|---|---|---|
  | 25 % (ancien) | +10,9 % | 51,6 milles | 0,22 h |
  | 28 % à 40 % | +1,5 % | 69,6 milles | 1,34 h |

  25 % est le seul seuil qui donne des résultats à part ; de 28 % à 40 %, les résultats de la tempête ne bougent plus. À partir de 32 %, de nouveaux accès traversent davantage de terre (Naples : raccourci de −5,5 % sur T3). 30 % est au milieu de la zone stable.
- **Qui :** validé par Sarra (18/11/2026), sur la base de ce contrôle.

### D-E1-16. Correction : un port n'est jamais un point de passage d'une route
- **Décision :** Dijkstra ne traverse plus les autres ports (`routing.sans_ports_de_passage`, utilisé par `route`, `route_directe`, `ports_inaccessibles`, `distances_ports` et `real_field.distances_calmes`).
- **Pourquoi :** **défaut présent depuis E5a (15/11/2026)** : la route Livourne → Marseille passait par le nœud du port de Toulon et coupait le cap Sicié (276,1 milles au lieu de 284,0 sur l'ancienne grille). Un navire ne traverse pas un port pour aller ailleurs.
- **Effet :** T4 sur la grille = 284,4 milles (+10,7 % de `searoute`). C'est la limite déjà notée en 00.13 : Marseille n'est relié à la grille de 0,5° que par l'ouest. La tolérance du test passe à 11 % pour T4 seulement, avec cette explication. Nouveau test : aucune route ne traverse un port.
- **Qui :** choix technique (correction d'un défaut), signalé à Sarra.

### D-E1-17. Rendu du compte rendu le 7 décembre 2026 : feuille de route resserrée
- **Décision :** nouvelle feuille de route (section 00.6 des notes, elle fait foi) : E2 du 19 au 21 novembre, E3 du 22 au 24, **E4 et E5 en une seule relance** du 25 au 27, E6 du 28 novembre au 1ᵉʳ décembre, E7 du 2 au 6 décembre, rendu le 7.
- **Pourquoi :** date imposée (annoncée par Sarra le 18/11/2026). Le code des modèles est déjà écrit et testé (E4a, E5a à E5d) : il reste à le relancer sur les données réelles, pas à l'écrire.
- **Qui :** date et plan validés par Sarra.

### D-E1-18. Étape E6b (assistant « Radio des stands ») supprimée
- **Décision :** pas d'assistant de briefing ; il passe en perspectives dans le rapport.
- **Pourquoi :** il était optionnel dès le départ (00.6) ; avec un rendu le 7 décembre, la journée qu'il demandait va au rapport.
- **Qui :** validé par Sarra ; réversible si E6 finit en avance.

### D-E1-19. Rejeux réels relancés : mêmes décisions
- **Constat (18/11/2026, machine de Sarra) :** Harry : aucun port fermé, boucle publiée gardée. 2005 : 12 h d'attente à Barcelone, arrivée au plus tôt 4,93 h après l'heure publiée (avant : 4,88 h). 2003 : 10 h, 3,81 h (avant : 3,77 h). Chiffres changés de 0,1 h au plus (notes 00.15 et 00.16).
- **Pourquoi c'est important :** les corrections de E1 (coordonnées réelles, quais de croisière, routage sans port de passage) ne changent aucune conclusion de E5c et E5d.

### D-E1-20. Nouvelle cellule météo de T2 téléchargée
- **Décision :** télécharger la cellule (39,5 ; 13,5) sur 30 ans (téléchargée par Sarra le 18/11/2026).
- **Pourquoi :** coût faible (environ 10 minutes, 29 requêtes) ; sans elle, le classement des pires semaines aurait reposé sur une cellule voisine choisie à 0,002° près.
- **Effet :** 27 cellules ; contrôle E1.0 : 0,0 point ; **pire semaine inchangée (13 janvier 2005)**, devant le 30 janvier 2003.

### D-E1-21. Soutenance le 7 décembre 2026, le jour du rendu
- **Décision :** la soutenance (10 minutes, démonstration en direct) a lieu le 7 décembre 2026, avec le rendu du compte rendu. L'étape E7 (2 au 6 décembre) comprend les diapositives, les captures d'écran de secours et une répétition chronométrée.
- **Qui :** date fixée (annoncée par Sarra le 18/11/2026).

### D-E1-22. Dépôt GitHub : travail présenté au nom de Sarra
- **Décision :** les fichiers, les messages de commit et les auteurs du dépôt ne mentionnent aucun outil d'assistance. Les notes de travail ne sont plus dans le dépôt (D-E2-10).
- **Qui :** Sarra.

---

## Étape E2 : graphe Neo4j (18 au 21 novembre 2026)

### D-E2-01. Pistes de Suo et al. (2026) : `NEXT` entre tronçons ; ni nœuds d'état de la mer, ni priorité entre zones
- **Décision :** les six `Leg` de la route sont chaînés par `NEXT` (T1 → T2 → … → T6), plus `NEXT` de T6 vers T1 (propriété `croisiere_suivante`, escale de 10 h à La Goulette). La boucle se parcourt par une requête de chemin (`PARCOURS_BOUCLE` : 1 594,1 milles, 48 h d'escales entre T1 et T6).
- **Pourquoi :** coût faible ; lien direct avec le parcours de graphe du cours (partie 2) ; reprend l'idée de Suo et al. (événements successifs reliés par `NEXT`).
- **Écarté :** nœuds partagés d'état de la mer (code de l'OMM, Organisation Météorologique Mondiale) : un type de nœud de plus, utile surtout pour le calendrier climatique (E3) ; règle de priorité entre `WeatherZone` : inutile, les 5 rectangles de 6.6.4 sont disjoints (contrôlé par `scripts/verifier_graphe.py`) et Q4 prend déjà le Hs le plus fort des zones traversées.
- **Qui :** validé par Sarra (18/11/2026). **Source :** A1 (`docs/BIBLIOGRAPHIE.md`).

### D-E2-02. Piste de Peng et al. (2024) : relation `TRIGGERED_BY` écrite par Q5
- **Décision :** Q5 écrit le `Scenario`, `EVALUATES` vers la `Route`, et `(Scenario)-[:TRIGGERED_BY {motif}]->(WeatherZone | Regulation | Port)` vers ce qui l'a déclenché. La requête `TRACE_SCENARIO` relit ce chemin et donne les tronçons concernés (page « Drapeau rouge »).
- **Pourquoi :** coût faible ; la décision devient traçable par une requête de chemin, comme la chaîne « situation → réponse » de Peng et al.
- **Effet :** `Scenario`, `EVALUATES` et `TRIGGERED_BY` restent vides jusqu'à E4-E5 (écrits quand les modèles tournent) ; le script de vérification les écrit, les relit, puis les efface.
- **Qui :** validé par Sarra (18/11/2026). **Source :** A2.

### D-E2-03. Zones météo : un nœud par zone et par scénario ; événements réels seulement
- **Décision :** 5 `WeatherZone` de référence (rectangles de 6.6.4, géographie seule, scénario `reference`), plus 5 nœuds par scénario météo réel (`WZ_LION@harry`, `@2005-01-13`, `@2003-01-30`), lus dans les parquets de la grille (E5c). Pour chaque zone : Hs maximal (`hs_m`), Hs moyen et part des valeurs au-delà de 2,5 m, sur les nœuds de mer du rectangle, à toutes les heures de la croisière rejouée (158 h) **(H)**.
- **Pourquoi :** Q3 et Q4 doivent répondre pour un scénario donné ; une propriété par scénario sur un même nœud n'est pas possible proprement dans Neo4j. Le climat sur 30 ans relève de Q-A (E3) : pas de double définition des statistiques.
- **Limite :** prudent (la zone est jugée sur sa pire heure, même si le navire n'y passe pas à cette heure-là) ; le passage réel est traité par Q-D.
- **Écarté :** climat saison et hiver dès E2.
- **Qui :** validé par Sarra (18/11/2026). Paramètres : `config.yaml`, `graphe`.

### D-E2-04. Chargement : CSV préparés en Python, lus par `LOAD CSV` ; graphe reconstruit à chaque chargement
- **Décision :** `src/kg/preparation.py` écrit `data/kg/genere/*.csv` (non versionné) à partir des données du dépôt ; `neo4j/02_load.cypher` les lit par le dossier `data/` monté sur `/import`. `python -m src.kg.chargeur` vide la base, puis recharge tout.
- **Pourquoi :** les fichiers Cypher restent lisibles et exécutables seuls (Neo4j Browser) ; les calculs (heures depuis l'appareillage, parts de tronçon dans les zones) sont faits une fois, en Python, et testés. Reconstruire évite les nœuds périmés.
- **Données ajoutées, chacune avec sa source :** `data/kg/navire.csv` (6.4 ; valeurs de modèle reprises de `config.yaml`), `data/kg/reglementations.csv`, `data/kg/zones_meteo.csv` (6.6.4, H), `data/kg/zones_reglementaires.csv`, `data/kg/zones_polygones.csv`.
- **Qui :** choix technique, signalé à Sarra.

### D-E2-05. Q1 dans Neo4j : même règle que `compatibilite_q1` (D-E1-14)
- **Décision :** compatible si `s.draft_m <= p.max_draft_m` et (`p.max_loa_unlimited` ou `p.max_loa_m >= s.loa_m`) ; une donnée manquante donne « inconnu », jamais « compatible ». Le tirant d'air n'est pas testé (aucun port ne le publie, comme en Python). Q1 est aussi écrite dans le graphe : `COMPATIBLE_WITH`, avec la marge de profondeur.
- **Résultat :** 6 compatibles (Livourne, Barcelone, La Valette, Gênes, Toulon, Tarragone), 8 inconnus (longueur non publiée), aucun incompatible : **identique à `data/ports_q1_apercu.csv`**, port par port, marges comprises.
- **Qui :** validé par Sarra (consigne du 18/11/2026).

### D-E2-06. Q2 : trois chemins dans le graphe, plus les règles du navire
- **Décision :** une règle s'applique à un tronçon si (1) le tronçon traverse sa zone (`CROSSES` vers la `Regulation` : zone ECA, PSSA, comme prévu en 6.6.1) ; (2) il traverse une zone météo où elle s'applique (SOLAS) ; (3) il arrive dans un port où elle s'applique, ou en part si la règle vise aussi le départ (EU ETS : T6 part de Barcelone). Les règles sans géographie (MARPOL global, FuelEU, CII) et les règles générales du navire sont rendues au niveau « navire ».
- **Pourquoi :** la requête Q2 de 6.6.6 ne voyait que les zones météo et le port d'arrivée : elle manquait EU ETS sur T6 et ne pouvait pas porter les zones réglementaires.
- **Écarté :** la restriction de Venise (aucun de nos ports n'est concerné : non chargée) ; le filtre par type de navire (`ship_types` de 6.6.1) : aucune de nos règles n'en a, et Neo4j signalait une propriété inexistante.
- **Qui :** choix technique, signalé à Sarra.

### D-E2-07. Statuts de conformité (M4) et alerte réglementaire
- **Décision :** chaque règle applicable reçoit `SUBJECT_TO.status` (ok, warning, violation) et un motif, selon son mode de contrôle (`data/kg/reglementations.csv`, colonne `controle`) : épurateur (ok), coût compté dans Q-C (EU ETS : ok, couverture 100 % ou 50 %), indicateur non calculé (FuelEU, CII : warning), seuil météo (ok en statique, contrôlé par scénario), mesure volontaire (warning), durée d'escale (taxe), accès au port (même règle que Q1). La requête `ALERTE_REGLEMENTAIRE` liste tout ce qui n'est pas ok, violations en tête.
- **Résultat sur l'horaire publié :** 11 avertissements, aucune violation (FuelEU et CII ; taxe de Barcelone sur T5 ; PSSA sur T3 à T6 ; accès « inconnu » à Palerme, Naples, Marseille et La Goulette).
- **Qui :** choix technique, signalé à Sarra.

### D-E2-08. Taxe de Barcelone (H4) et PSSA de Méditerranée nord-occidentale (H7) : avertissements seulement
- **Décision :** les deux règles sont dans le graphe, sourcées, mais ne produisent qu'un avertissement ; aucun modèle de RO ne les utilise. Les histoires H4 et H7 restent en perspectives (00.5).
- **Taxe de Barcelone :** 11 € par passager pour une escale de moins de 12 h en 2026 (5 € municipaux et 6 € régionaux, depuis avril 2026) ; cible de 30 € (24 € et 6 €), avec un calendrier contradictoire dans la presse (avril 2027, ou progression jusqu'en 2030). **Contradiction signalée avec 6.6.2** (« coût = pax × 30 € ») : le graphe retient 11 € pour la saison 2026.
- **PSSA :** limites officielles (points A à J de l'annexe 1 de MEPC.380(80)), polygone fermé à terre **(H)** ; mesure recommandée : 10 à 13 nœuds là où des cétacés sont signalés, navires de 300 GT et plus.
- **Qui :** Sarra (18/11/2026).

### D-E2-09. Contrôle des requêtes : résultats attendus calculés à la main
- **Décision :** `scripts/verifier_graphe.py` compare chaque requête à un résultat calculé à la main (calculs en commentaire) : inventaire, zones traversées et parts, Q1 (et `ports_q1_apercu.csv`), Q2, alerte, Q3 et Q4 sur un scénario de contrôle aux valeurs de Hs choisies (puis effacé), Q4 contre `entrees_provisoires` (E4a), Q5 et sa trace, parcours par `NEXT`. Sur les scénarios réels, Q3 et Q4 sont comparées à un second calcul en pandas. Les tests automatiques (`tests/test_kg.py`) exécutent aussi le Cypher sur FalkorDB, une base embarquée qui lit le même langage, quand Neo4j n'est pas lancé ; le contrôle qui fait foi reste celui du script sur Neo4j.
- **Qui :** choix technique.

### D-E2-10. Notes de travail et préparation de la soutenance hors du dépôt
- **Décision :** `docs/RO_projet_notes.md` (notes de travail) et `docs/Remarques_soutenance_RO.md` (préparation de l'oral) sont retirés du dépôt (`git rm --cached`) et ajoutés au `.gitignore`. Ils restent sur l'ordinateur de Sarra.
- **Pourquoi :** ce sont des documents personnels, non rendus. Le jury reçoit le code, les tests, le `README.md`, `docs/DECISIONS.md`, `docs/BIBLIOGRAPHIE.md`, l'annexe Phase I et Farkas, puis le rapport LaTeX.
- **Limite :** les anciennes versions restent dans l'historique Git (choix de Sarra : ne pas réécrire l'historique).
- **Qui :** Sarra (18/11/2026).

---

## Étape E3 : calendrier climatique, Q-A (19 au 24 novembre 2026)

### D-E3-01. Valeur d'un tronçon : la part de ses cellules en mer forte
- **Décision :** un jour donné, la valeur d'un tronçon est la **part de ses cellules de route** où le Hs maximal journalier dépasse le seuil de confort (2,5 m, H) ; chaque cellule compte autant. P(Hs > 2,5 m) d'un tronçon = **part attendue du tronçon en mer forte**. Les cellules ajoutées seulement pour le contrôle E1.0 (sans position sur la route) sont écartées, comme dans `worst_week.py`.
- **Pourquoi :** les tronçons ont de 3 à 9 cellules ; la part reste comparable d'un tronçon à l'autre.
- **Écarté :** le pire point du tronçon (maximum sur les cellules : grossit avec le nombre de cellules, T6 pénalisé) ; le point du milieu (continuité avec E1.0, mais ignore 21 cellules sur 27).
- **Effet (19/11/2026, données réelles) :** P en saison (4 juin au 15 octobre) par la part du tronçon, contre la cellule unique d'E1.0 : T1 1,8 % (3,1 %) ; T2 1,4 % (1,5 %) ; T3 1,3 % (0,8 %) ; T4 3,4 % (1,5 %) ; T5 6,3 % (3,9 %) ; T6 4,3 % (6,5 %). Le point du milieu sous-estimait la côte provençale et le golfe du Lion (T4, T5) et surestimait T6.
- **Qui :** Sarra (19/11/2026). **Paramètre :** `climat.agregation_troncon`.

### D-E3-02. Saison en semaines : 23 à 41 (correction du « 23 à 42 »)
- **Décision :** calcul par jour : saison réelle = **4 juin au 15 octobre** (départs du 4 juin au 8 octobre, dernier retour le 15). Calcul par semaine (heatmap, fenêtre) : **semaines 23 à 41**. Le contrôle E1.0 garde la définition d'E1.0 (4 juin au 8 octobre), pour retrouver 00.11.
- **Pourquoi :** avec la définition des semaines d'E1.0 (jours 1 à 7 = semaine 1), la semaine 23 commence le 4 juin et la semaine 41 couvre le 8 au 14 octobre ; **la semaine 42 commence le 15 octobre**, jour où le navire est à quai à La Goulette dès 07:00 UTC. Le « semaines 23 à 42 » noté le 13/11/2026 ajoutait une semaine de trop (15 au 21 octobre). Les semaines 23 à 41 couvrent aussi le « 4 juin au 8 octobre » des départs.
- **Effet :** la saison compte 19 semaines ; c'est aussi la longueur de la fenêtre comparée en D-E3-06. Passer du 8 au 15 octobre (cellules d'E1.0) ne réduit le contraste hiver / saison que de 0,1 à 0,5 point (T5 : 22,9 → 22,4 ; T1 : 24,1 → 23,7) : tous les tronçons gardent leur niveau d'E1.0.
- **Qui :** choix technique (correction d'un décalage d'une semaine), validé par Sarra (19/11/2026). **Paramètre :** `climat.saison`.

### D-E3-03. « Navigable » : pas plus agitée que la pire semaine de la saison
- **Décision :** une semaine est navigable sur un tronçon si sa P(Hs > 2,5 m) lissée ne dépasse pas celle de la **pire semaine de la saison réelle** sur ce tronçon.
- **Pourquoi :** c'est le risque que l'armateur accepte déjà ; aucun seuil inventé.
- **Limite :** par construction, toute la saison est navigable. L'information est dans les semaines **hors saison** qui restent sous ce niveau (marquées d'un cercle sur la heatmap) et dans la suite de semaines navigables sur les 6 tronçons autour de la saison.
- **Écarté :** un seuil fixe de 10 % (H, sans source) ; pas de verdict du tout.
- **Qui :** Sarra (19/11/2026). **Paramètre :** `climat.regle_navigable`.

### D-E3-04. Lissage sur 3 semaines, circulaire, pondéré par les jours
- **Décision :** moyenne mobile centrée (semaine précédente, semaine, semaine suivante) calculée sur les **comptes** (jours au-delà du seuil, jours observés), donc pondérée par le nombre de jours ; la semaine 52 (8 ou 9 jours) touche la semaine 1.
- **Pourquoi :** 210 jours par semaine sur 30 ans : sans lissage, une seule tempête fait bouger une semaine de plusieurs points. Pondérer par les jours évite de donner à la semaine 52 le même poids qu'une autre alors qu'elle est plus longue.
- **Qui :** choix technique. **Paramètre :** `climat.lissage_semaines`. **Contrôle :** test à la main (semaine 1 seule agitée : semaines 52 et 1 lissées à 7/22, semaine 2 à 7/21).

### D-E3-05. Intervalles de confiance : années entières, les mêmes pour les 6 tronçons
- **Décision :** rééchantillonnage des **années** (5 000 tirages, graine 2026, centiles 2,5 et 97,5), comme en E1.0. Chaque tirage utilise **les mêmes années pour les 6 tronçons**.
- **Pourquoi :** une tempête dure plusieurs jours et touche plusieurs tronçons à la fois : tirer des jours ou des tronçons séparément rendrait les intervalles trop étroits. Tirer les mêmes années donne directement l'intervalle de la somme des 6 tronçons (D-E3-06).
- **Qui :** choix technique, dans la continuité de la règle d'E1.0 (12/11/2026). **Paramètre :** `climat.bootstrap`.

### D-E3-06. Lecture : tronçons en mer forte par croisière, fenêtre la plus calme
- **Décision :** pour chaque semaine, somme des 6 probabilités = **nombre attendu de tronçons en mer forte par croisière** (règle de lecture d'E1.0). On en tire la meilleure et la pire semaine avec leur intervalle, et la **fenêtre de 19 semaines la plus calme** (même durée que la saison) ; la part des tirages du bootstrap où cette fenêtre commence en semaine 23 dit si la saison réelle est bien placée.
- **Pourquoi :** répondre à « la saison est-elle bien placée ? » par un chiffre, sans seuil inventé.
- **Résultat (19/11/2026, données réelles, seuil 2,5 m) :** meilleure semaine S33 (13 août) : 0,08 tronçon en mer forte par croisière [0,05 ; 0,12] ; pire semaine S5 (29 janvier) : 1,26 [1,02 ; 1,51] ; saison réelle : 0,18 en moyenne (0,08 à 0,40). Semaines navigables sur les 6 tronçons autour de la saison : S18 à S41 (30 avril au 14 octobre) : 5 semaines de mai passent, aucune après la saison. **Fenêtre la plus calme : S19 à S37 (7 mai au 16 septembre)**, 0,157 contre 0,184 pour la saison réelle (−15 %) ; la saison réelle n'est la plus calme dans aucun tirage (0,02 %) ; début de la fenêtre entre S18 et S21 dans 95 % des tirages. **Lecture : climatiquement, la saison est décalée d'environ 4 semaines vers l'automne.** Robuste au seuil : fenêtre S19 à S37 à 2,0 m, S18 à S36 à 3,0 m.
- **Limite :** l'armateur choisit aussi sa saison pour la demande (vacances scolaires, mer chaude en septembre), que l'outil ne mesure pas : c'est un constat climatique, pas une recommandation commerciale.
- **Qui :** choix technique, signalé à Sarra.

### D-E3-07. Heatmap en niveaux de gris (matplotlib)
- **Décision :** 6 classes de gris (0-2, 2-5, 5-10, 10-20, 20-30, plus de 30 % des jours), saison encadrée d'un trait noir épais, semaines hors saison navigables marquées d'un cercle ; police à empattements ; PDF pour le rapport, PNG pour le tableau de bord. Dépendance ajoutée : `matplotlib`.
- **Pourquoi :** document imprimé en noir et blanc ; 6 niveaux de gris restent distinguables à l'impression. Plotly (déjà installé) demande un moteur de rendu supplémentaire pour exporter une image fixe.
- **Contrôle :** un test vérifie que chaque pixel des figures est gris (rouge = vert = bleu).
- **Qui :** choix technique.

### D-E3-08. Climat sur 30 ans et graphe : pas de nouveaux nœuds `WeatherZone`
- **Décision :** ne pas ajouter de nœuds `WeatherZone` climatiques (par zone et par semaine). Le Hs de saison par tronçon (`resultats/e3/hs_saison_troncons.csv`, Hs moyen journalier) remplacera en E4 la valeur provisoire `carburant.hs_defaut_m` (0,5 m) de l'audit de l'horaire (Q-C).
- **Pourquoi :** (1) les 27 cellules sont sur les routes, pas réparties dans les rectangles des zones (la grille de 386 nœuds n'existe que pour 3 semaines) : un climat « par zone » serait en fait un climat par tronçon renommé ; (2) D-E2-03 évite déjà la double définition des statistiques ; (3) la page « Calendrier » lit directement les sorties de `climate.py`.
- **Si un jour c'est utile :** un scénario `climat_SNN` (semaine NN) chargé comme les scénarios réels, avec pour chaque zone le Hs maximal journalier au 90ᵉ centile des cellules de route situées dans son rectangle ; Q3 et Q4 marcheraient sans changement.
- **Qui :** validé par Sarra (19/11/2026).

### D-E3-09. Calibration EU MRV de F_hotel et k : reportée
- **Constat :** le rapport EU MRV du MSC Meraviglia n'a pas été fourni en E3. F_hotel (2,0 t/h) et k (5,94·10⁻⁴) restent provisoires (H) ; les ordres de grandeur de 00.3 ne changent pas.
- **Qui :** Sarra (consigne : « sinon, dis-le et reporte »).

---

## Étapes E4 et E5 : régler et réagir sur les données réelles (20 au 27 novembre 2026)

### D-E4-01. Entrées de l'audit lues dans le graphe (Q4 et HORAIRE_PUBLIE)
- **Décision :** `src/models/reglages.py` lit les tronçons (distances, fenêtres, escales) par la requête Q4 et les heures UTC par une nouvelle requête `HORAIRE_PUBLIE` (`neo4j/03_queries.cypher`). `entrees_provisoires` (fichiers de E1) ne sert plus que de contrôle : les deux sources doivent donner les mêmes chiffres, sinon le programme s'arrête (« graphe périmé »).
- **Pourquoi :** consigne de E4 ; le graphe devient la source des modèles, comme le demande le sujet, sans changer la formulation M3.
- **Qui :** consigne de Sarra ; requête ajoutée : choix technique.

### D-E4-02. Deux chiffres côte à côte : « 110 h de mer fixées » et « escales raccourcies (borne haute) »
- **Décision :** variante A : chaque escale garde sa durée publiée (contrainte `escale_fix_k`, égalité) et le temps total en mer reste 110 h (contrainte `mer_totale`, égalité) ; seule la répartition des 110 h entre les tronçons change, dans la fenêtre de ± 1 h (H). Variante B : le modèle de E4a (escales jusqu'à leur durée minimale de Q-E).
- **Pourquoi :** A mesure ce que vaut le seul profil de vitesse (le « 1,2 % » attendu en 6.7) ; B est une **borne haute**, car le temps passé à terre par les passagers n'a aucune valeur dans le modèle (limite de 00.12). Montrer les deux évite de vendre B comme un gain réel.
- **Lecture des duals de A :** `mer_totale` = valeur d'une heure de mer de plus sur la boucle (retour une heure plus tard) ; `escale_fix_k` = valeur d'une heure de plus à l'escale k, la suite de l'horaire décalée d'autant. Signe vérifié par différence finie (tests).
- **Qui :** consigne de Sarra ; définition exacte de A **validée par Sarra (19/11/2026)**.

### D-E4-03. Hs de saison par tronçon à la place de 0,5 m (H)
- **Décision :** `hs` de chaque tronçon = moyenne du Hs moyen journalier de la saison réelle (4 juin au 15 octobre, 1996 à 2025), lue dans `resultats/e3/hs_saison_troncons.csv` (colonne `hs_moy_moyenne_m`). Le calcul avec 0,5 m est gardé comme repère (il redonne E4a).
- **Pourquoi :** D-E3-08 ; le Hs moyen décrit la mer typique d'une traversée (le Hs maximal journalier la surestime, limite 2 de 00.18).
- **Qui :** validé par Sarra (D-E3-08, 19/11/2026).

### D-E4-04. Q-E inchangé
- **Constat :** aucune donnée réelle nouvelle sur le terminal de Marseille (capacités toujours (H)) : le flot et la durée minimale de 7,19 h ne changent pas. Q-E n'est pas dans le graphe (aucun nœud imposé ne le porte).

### D-E4-05. Q5 pour l'audit : `Scenario` et `EVALUATES`, sans `TRIGGERED_BY`
- **Décision :** les deux variantes sont écrites dans le graphe (`E4_audit_110h_fixees`, `E4_audit_escales_raccourcies`) avec leurs indicateurs. Pas de `TRIGGERED_BY` : un réglage d'horaire n'est déclenché par aucun événement (zone, règle ou port).
- **Qui :** choix technique.

### D-E4-06. Calibration EU MRV : toujours reportée (remplacée par D-E4-08 et D-E4-09)
- **Constat (20/11/2026) :** les chiffres publics par navire de THETIS-MRV (EMSA) n'ont pas été trouvés pour le MSC Meraviglia (le site public ne s'ouvre pas depuis l'outil de recherche ; aucun rapport ou article ne les reprend). F_hotel = 2,0 t/h et k = 5,94·10⁻⁴ restent (H) ; les ordres de grandeur ne bougent pas.
- **Qui :** consigne de Sarra (« sinon, dis-le et laisse les valeurs (H) »).

### D-E5-01. Un seul programme pour E5 : `src/models/reagir.py`
- **Décision :** pour chaque semaine rejouée (Harry, 13/01/2005, 30/01/2003) et chaque seuil Hs_max, la chaîne de E5a à E5d tourne sans modification : ports fermés F (Q-D), Q-B (PLNE et parcours en profondeur), attente et Phase I sur le retour, Phase I et Farkas tronçon par tronçon, M5, puis Q5.
- **Pourquoi :** les modèles sont écrits et testés ; E5 les relance et compare. Un seul programme, des sorties en CSV pour le tableau de bord (E6).
- **Qui :** choix technique.

### D-E5-02. Données lues dans le graphe pour E5 : Q1 et Q3 ; météo horaire dans les fichiers de la grille
- **Décision :** Q1 (statut des substituts) est lue dans Neo4j et comparée à `data/ports.csv` (doit être identique, D-E2-05) ; Q3 (zones au-delà de Hs_max) fournit les déclencheurs de Q5. La météo heure par heure des 386 nœuds reste dans `data/weather/grille/*.parquet`.
- **Pourquoi :** D-E2-03 : le graphe porte les zones à surveiller ; Q-D dit par où passer, à l'heure de passage. Mettre 111 168 valeurs horaires par semaine dans le graphe n'apporterait rien aux requêtes du sujet.
- **Qui :** choix technique, dans la ligne de D-E2-03 (validée).

### D-E5-03. Sensibilité à Hs_max : 5,0 ; 4,0 ; 3,5 m, et seuil de bascule exact
- **Décision :** les trois seuils de la consigne (`reagir.seuils_hs_max`) ; pour chaque passage, le **seuil de bascule** = plus petit Hs_max qui laisse une route sûre, calculé par un chemin **minimax** (Dijkstra où la longueur d'un chemin est son arête la plus haute).
- **Pourquoi :** trois seuils disent « oui ou non » ; le seuil de bascule dit exactement où la décision change, sans tester d'autres valeurs. Lien direct avec le plus court chemin du cours (partie 2).
- **Qui :** seuils : consigne de Sarra ; seuil de bascule : choix technique.

### D-E5-04. Décisions réelles traduites en passages testables (H)
- **Décision :** `reagir.decisions_reelles` : Silver Muse, La Valette → La Goulette (départ prévu le 19/01/2026 à 17:00 UTC, H) et La Goulette → Cagliari (20/01, 17:00 UTC, H) ; MSC World Europa, Naples → La Valette et Naples → Palerme (20/01, 17:00 UTC, H). Verdict de l'outil : « ouvert » si une route sûre existe à l'heure de départ, sinon « fermé », avec la première heure sûre (attente, E5d). Accord = verdict égal à ce que la compagnie a fait.
- **Pourquoi :** comparer passage par passage, sur nos 14 ports, avec la même règle que F (aucune route sûre), sans seuil d'accostage nouveau (décision du 16/11/2026).
- **Limites à dire :** (1) les compagnies ont décidé sur **prévision** (World Europa : changement confirmé le 17 janvier), l'outil juge avec la **réanalyse** ; (2) heures de départ non publiées (H) ; (3) le World Europa venait de Messine, hors de nos 14 ports : on teste le départ de Naples, où il était réellement le 20 janvier (proxy, H) ; Messine n'est pas évaluée ; (4) Cagliari a aussi été supprimée parce que le Silver Muse est resté à La Valette.
- **Qui :** heures de départ (H) et proxy de Naples **validés par Sarra (19/11/2026)**. **Sources :** H1, H2 (`docs/BIBLIOGRAPHIE.md`).

### D-E5-05. Q-B en E5 sur les distances de la grille
- **Décision :** `reagir.distances_qb = grille` : distances entre ports par Dijkstra sur la grille par mer calme (`routing.distances_ports`), comme prévu en section 7.3 des notes.
- **Pourquoi :** les mêmes distances que Q-D ; en E5a, les décisions étaient les mêmes avec les deux jeux de distances (00.13). Les coûts de Q-B changent donc un peu par rapport à E5c (424 093 USD sans port fermé).
- **Qui :** prévu dans le plan de Sarra (7.3) ; réversible (`provisoires`).

### D-E5-06. Q5 pour les rejeux : `Scenario`, `EVALUATES` et `TRIGGERED_BY`
- **Décision :** un `Scenario` par semaine et par seuil (`E5_harry_hs5.0`, …), avec ses indicateurs (F, retour, attente, retard, décision de Q-B, plans recommandés par M5, accords avec les décisions réelles). `TRIGGERED_BY` vers : les zones de Q3 dont Hs ≥ Hs_max (`WZ_…@scenario`), les ports de F, La Goulette si le retour est impossible. La requête `TRACE_SCENARIO` relit le chemin (page « Drapeau rouge »).
- **Qui :** D-E2-02 (validée), appliquée.

### D-E5-07. Attente vers un autre port que La Goulette
- **Décision :** `real_field.attente_retour` accepte un port d'arrivée (`arrivee`) ; le repère du retard est alors l'arrivée par mer calme à 18 nœuds (H). Sert seulement à la comparaison avec le Silver Muse (attente à La Valette). Sans ce paramètre, rien ne change (tests de E5d inchangés).
- **Qui :** choix technique.

### D-E5-08. Dernière escale fermée : le retour part d'une escale plus tôt, sans Phase I
- **Constat (19/11/2026, machine de Sarra) :** pendant Harry, avec Hs_max = 4,0 m, Barcelone est fermée (son seuil de bascule est 4,04 m) ; le retour part alors de Marseille, et ce tronçon n'existe pas dans l'horaire publié. Le premier lancement s'est arrêté sur ce cas.
- **Décision :** l'attente est calculée depuis la dernière escale ouverte (comme prévu en E5d) ; la Phase I sur l'arrivée à La Goulette n'est **pas** calculée (aucune heure de départ publiée à tester) et une note le dit dans la sortie. Une erreur sur un seuil n'arrête plus les autres : elle est affichée.
- **Limite à dire :** le plan « attendre » de M5 garde Barcelone comme port d'attente ; dans ce cas, il ne correspond pas à la décision de Q-B.
- **Qui :** choix technique (correction), signalé à Sarra.

### D-E4-07. Variante A : seule la valeur d'une heure de mer est présentée
- **Constat (19/11/2026) :** dans la variante A, les duals des escales fixées ne sont pas uniques (PL dégénérée : plusieurs jeux de duals donnent le même optimum). Naples : 4 238 USD sur une machine, 6 036 USD sur l'autre (versions de HiGHS différentes). Le dual de `mer_totale` est le même partout (−592 USD par heure).
- **Décision :** pour A, on ne présente que la valeur d'une heure de mer de plus sur la boucle ; les phrases par escale viennent de la variante B. Lien avec le cours : dégénérescence (3.3, 3.7).
- **Qui :** choix technique, signalé à Sarra.

### D-E5-09. Sensibilité de l'attente à la lecture de la météo
- **Décision :** `python -m src.models.reagir --sensibilite-lecture` recalcule l'attente (retour à La Goulette quand il est impossible ; Silver Muse à La Valette pour Harry) avec cinq lectures : mode « passage » à ± 1, ± 3 (retenu) et ± 6 h ; mode « pire » (toute la traversée, ± 3 h) ; mode « depart » (instantané). Hs_max de `config.yaml` (5,0 m).
- **Pourquoi :** prévu en 7.3 (E5) ; répond à « votre attente dépend-elle de vos choix ? ». Aucun modèle ne change, seul le champ donné à Dijkstra.
- **Qui :** conseillé, accepté par Sarra (19/11/2026).
- **Résultat (19/11/2026, machine de Sarra, Hs_max = 5,0 m)** — attente en heures pour ± 1 / ± 3 (retenu) / ± 6 h en mode « passage », puis mode « pire », puis mode « depart » : Silver Muse à La Valette 30 / **32** / 35 ; pire 32 ; depart 0. 2005 (Barcelone) 10 / **12** / 15 ; pire 33 ; depart 0. 2003 (Barcelone) 8 / **10** / 13 ; pire 28 ; depart 0.
- **Lecture :** la marge pèse environ une heure d'attente par heure de marge ; le mode « pire » double ou triple l'attente ; le mode « depart » ne fait jamais attendre, car la mer est calme au moment du départ et la tempête arrive pendant la traversée : il est trop optimiste, ce qui justifie le mode « passage ». Silver Muse : 34 h réelles au moins, entre ± 3 h (32 h) et ± 6 h (35 h).

### D-E4-08. Calibration EU MRV : programme prêt, fichier à fournir
- **Décision :** `src/models/calibration_mrv.py` lit le rapport public de THETIS-MRV (Excel ou CSV), applique la méthode de 6.4 (F_hotel = carburant à quai / heures au port ; k par la consommation en mer et la vitesse moyenne) et affiche l'effet sur l'audit (horaire publié, A, B). Heures au port (H) = 8 760 − heures en mer. **`config.yaml` n'est pas modifié** : l'adoption des valeurs est un choix de Sarra. Dépendance ajoutée : `openpyxl` (lecture Excel).
- **Contrôle :** un faux rapport construit à la main (5 000 h à 15 nœuds, 2 t/h à quai) redonne F_hotel = 2,00 t/h et k = 5,926·10⁻⁴.
- **Limites :** k un peu surestimé (moyenne des v³ > cube de la moyenne) ; effet des vagues mis dans k ; heures au port (H).
- **Qui :** conseillé, accepté par Sarra (19/11/2026) ; à lancer si le fichier est obtenu.

### D-E4-09. Valeurs calibrées sur l'EU MRV adoptées : F_hotel = 2,648 t/h ; k = 8,767·10⁻⁴
- **Données :** rapports publics THETIS-MRV 2019, 2022, 2023, 2024 téléchargés par Sarra le 19/11/2026 ; le Meraviglia (IMO 9760512) ne figure qu'en **2019** et **2022**. 2019 : 34 361 t, 4 416,6 h en mer, 462,49 kg par mille, 13 582 t de CO₂ à quai. 2022 : 16 174 t, 2 431,3 h en mer, 474,3 kg par mille, 12 362 t de CO₂ à quai.
- **Calcul (méthode de 6.4 adaptée) :** consommation horaire en mer 6,82 t/h à 16,82 nœuds (2019) et 5,07 t/h à 14,03 nœuds (2022) ; droite f_mer = F_hotel + k v³ par ces deux points : **F_hotel = 2,648 t/h, k = 8,767·10⁻⁴** (10,77 t/h à 21 nœuds, contre 7,5 t/h (H)). À vitesse égale, le navire consomme en mer **environ 40 % de plus** que le modèle provisoire.
- **Correction de 6.4 :** l'hypothèse « heures au port = 8 760 − heures en mer » est fausse (en 2022, 2 431 h en mer seulement dans le périmètre européen) : F_hotel n'est pas tiré des émissions à quai. Avec le rythme de la boucle (58 h à quai pour 110 h en mer, H), les émissions à quai donnent 1,8 et 3,0 t/h : 2,65 est entre les deux.
- **Effet (calculé avant adoption, Hs de saison) :** carburant de l'horaire publié 434,5 → **607,9 t** ; coût 519 700 → 716 600 USD ; gain A 0,94 → 1,02 % ; gain B 8,6 → 9,0 % ; mêmes escales saturées (Palerme, Marseille) ; une heure de plus à Palerme 3 674 → 5 101 USD.
- **Une décision change (Q-B, scénario de E5a « Marseille et Toulon fermés »)** : avant, Marseille supprimée ; maintenant, **Marseille remplacée par Gênes et Barcelone supprimée** (le crochet par Barcelone coûte plus de carburant que la pénalité, H). Les trois autres scénarios ne changent pas (Toulon ; Cagliari ; boucle publiée). Seuils de pénalité : Marseille fermé, Toulon dès 28 USD par passager (avant 22) ; Palerme fermé, Cagliari dès 31 USD (avant 28). La décision dépend du rapport carburant / pénalité : à présenter comme tel.
- **Tests :** les tests de contrôle de E4a à E5d gardent les valeurs provisoires (`src.config.CARBURANT_PROVISOIRE`), car leurs résultats ont été calculés à la main avec elles ; les calculs réels lisent `config.yaml`.
- **Limites :** deux années seulement (droite exacte, sans marge d'erreur) ; carburant à quai compté en gazole marin (H) ; k un peu surestimé (moyenne des v³, +4,5 %) ; l'effet des vagues de l'année est dans k.
- **Qui :** Sarra (19/11/2026), sur conseil. **Source :** M1 (`docs/BIBLIOGRAPHIE.md`).

### Résultats de E4 et E5 (19/11/2026, machine de Sarra, Neo4j ; carburant calibré sur l'EU MRV, D-E4-09)

Relancés après la calibration : graphe rechargé (103/103 contrôles), 177 tests réussis et 3 sautés sous Windows. Entre crochets : les chiffres d'avant la calibration (F_hotel = 2,0 t/h, k = 5,94·10⁻⁴, H).

**E4 (`python -m src.models.reglages`).** Q4 et HORAIRE_PUBLIE = fichiers de E1 (écart 0). Hs de saison : T1 0,62 ; T2 0,53 ; T3 0,51 ; T4 0,66 ; T5 0,74 ; T6 0,77 m. Q-E inchangé (7,19 h, H).

| | Horaire publié | A. 110 h de mer fixées | B. Escales raccourcies (borne haute) |
|---|---|---|---|
| Heures en mer / à quai | 110,0 / 48,0 | 110,0 / 48,0 | 120,6 / 38,4 |
| Carburant en mer | 608,0 t [434,5] | 600,6 t [429,5] | 578,9 t [417,0] |
| Coût total | 716 713 USD [519 696] | 709 392 USD [514 789] | 652 229 USD [474 999] |
| Gain par croisière | | 7 321 USD, 1,02 % [4 906 ; 0,94 %] | 64 484 USD, 9,00 % [44 697 ; 8,60 %] |

- Escales saturées (B) : Palerme (+5 101 USD par heure d'escale en plus [3 674]), Marseille (+1 320 USD [703]). A : une heure de mer de plus sur la boucle fait gagner 1 110 USD [592].
- Repère Hs = 0,5 m : 605,7 t publié ; B 577,0 t, gain 64 165 USD. Sensibilité à la fenêtre (± 0 ; 0,5 ; 1 ; 2 h) : A 0 ; 4 102 ; 7 321 ; 11 458 USD ; B 0 ; 35 164 ; 64 484 ; 84 301 USD.

**E5 (`python -m src.models.reagir`).** Q1 (Neo4j) = `data/ports.csv`. Q-B sur les distances de la grille : 610 296 USD sans port fermé [429 380]. **Décisions inchangées** par la calibration :

| Rejeu | Hs_max 5,0 m | 4,0 m | 3,5 m |
|---|---|---|---|
| Harry | aucun port fermé ; boucle publiée | Barcelone et ses 3 substituts fermés : Barcelone supprimée (819 647 USD [661 363]) ; retour depuis Marseille après 18 h d'attente | idem ; 24 h d'attente ; T4 contourné impossible à 16 nœuds (Farkas) |
| 13/01/2005 | 12 h d'attente à Barcelone ; arrivée au plus tôt +4,93 h | 23 h ; +16,47 h | 71 h ; +56,31 h |
| 30/01/2003 | 10 h ; +3,81 h | 24 h ; +16,92 h | 27 h ; +20,17 h |

- Seuils de bascule (Harry) : T4 2,88 ; T5 4,04 ; T6 3,64 m (T1 à T3 sous 1,2 m). 2005 : T6 6,66 m ; 2003 : T6 5,96 m.
- Décisions réelles pendant Harry : Silver Muse, La Valette → La Goulette (fermé sous 5,34 m) et La Goulette → Cagliari (5,20 m) : d'accord aux trois seuils ; attente de l'outil à 5,0 m : 32 h, contre au moins 34 h en réalité. World Europa, Naples → La Valette (fermé sous 4,50 m) : d'accord à 4,0 et 3,5 m seulement ; Naples → Palerme (ouvert jusqu'à 4,60 m) : d'accord à 5,0 m seulement. **Chaque seuil retrouve 3 décisions sur 4 ; aucun ne retrouve les 4** (il faudrait Hs_max < 4,50 m et ≥ 4,60 m), écart de 0,1 m, plus petit que les incertitudes (prévision contre réanalyse, heures (H), Naples à la place de Messine).
- Q5 : 2 Scenario de E4 et 9 de E5 dans le graphe ; TRIGGERED_BY : 4 zones pour Harry à 5,0 m, 10 déclencheurs à 4,0 et 3,5 m, 6 pour 2005 et 2003.
- Q-B, scénarios de E5a (champs d'essai, D-E4-09) : seule change la décision « Marseille et Toulon fermés » (Marseille → Gênes, Barcelone supprimée, au lieu de Marseille supprimée).

---

## Étape E6 : tableau de bord Streamlit, « mur des stands » (19 novembre 2026)

### D-E6-01. Le tableau de bord lit les résultats validés ; il ne relance que les calculs rapides
- **Décision :** les 5 pages lisent `resultats/e3`, `resultats/e4`, `resultats/e5` et le graphe (Q1, Q2, alerte réglementaire, Q4, `Scenario` de Q5, `TRACE_SCENARIO`). Elles relancent les modèles déjà validés seulement quand le calcul prend moins d'une seconde : flot de Marseille et audit de l'horaire (page 3), ports fermés, Q-B, Dijkstra et attente (page 4), M5 (page 5). Aucun modèle n'est réécrit (`app/calculs.py` appelle `src/models`).
- **Contrôle affiché sur chaque page :** le recalcul redonne exactement les sorties validées (page 3 : `cote_a_cote.csv` ; page 4 : F, Q-B, retour et attente de `sensibilite_hs_max.csv` pour les 9 situations ; page 5 : colonnes `m5_*`). Les mêmes contrôles sont des tests (`tests/test_tableau_de_bord.py`).
- **Pourquoi :** le tableau de bord montre les résultats du rapport, pas d'autres chiffres ; recalculer en direct prouve que les modèles tournent vraiment derrière l'écran.
- **Qui :** consigne de l'étape (Sarra), appliquée.

### D-E6-02. Style « écran de chronométrage », lisible en noir et blanc
- **Décision :** encre noire et niveaux de gris ; bleu marine pour les titres ; chiffres à chasse fixe dans des tuiles encadrées ; rouge seulement pour une alerte, toujours avec un mot écrit (« Retour impossible », « Écart »). L'identité d'une série n'est jamais portée par la couleur seule : trait plein ou pointillé, épaisseur, hachures, croix, étiquettes directes.
- **Pourquoi :** consigne (style sobre, impression en noir et blanc).
- **Qui :** consigne de l'étape, appliquée.

### D-E6-03. Démonstration sans réseau extérieur
- **Décision :** aucune carte en ligne (ni tuiles, ni fond de carte téléchargé) : les cartes sont dessinées à partir de la grille maritime de 0,5° du projet (la côte apparaît là où la grille s'arrête). Statistiques d'usage de Streamlit coupées (`.streamlit/config.toml`). Neo4j tourne en local sous Docker. Si Neo4j n'est pas lancé, chaque page lit les fichiers d'entrée du graphe (même contenu, contrôlé en E2 et E4) et le dit dans la barre latérale.
- **Contrôle :** un test vérifie qu'aucune adresse Internet n'est appelée par `app/` ; le navigateur n'a fait aucune requête externe pendant les essais.
- **Qui :** consigne de l'étape, appliquée.

### D-E6-04. Préchauffage au démarrage, cache sur le disque
- **Décision :** au premier affichage, le tableau de bord prépare tout ce qui est lent (3 semaines × 3 seuils : Q-D, Q-B et attente ≈ 1 s chacun ; M5 ≈ 2 s chacun). Les résultats sont gardés sur le disque (cache de Streamlit) avec une empreinte de `config.yaml`, du code de `src/` et de la météo de la grille : si l'un change, le calcul est refait (jamais de résultat périmé).
- **Mesures (19/11/2026, banc d'essai) :** premier démarrage 36 s ; démarrages suivants 3 à 5 s ; chaque page s'affiche ensuite en moins d'une seconde. Parcours des 5 pages, avec changement de semaine : moins de 10 s de calcul au total.
- **Conséquence pratique :** lancer le tableau de bord une fois la veille de la soutenance (remplit le cache), puis 5 minutes avant.
- **Qui :** consigne de l'étape (moins de 2 minutes de bout en bout), appliquée.

### D-E6-05. Navigation : titres avec le terme du sujet, dossier `app/vues`
- **Décision :** navigation par `st.navigation` ; chaque titre garde le terme du sujet à côté du vocabulaire de l'endurance (« 3 · Réglages : audit de l'horaire (Q-C), flot (Q-E) »). Les pages sont dans `app/vues/` et non `app/pages/`.
- **Pourquoi :** un dossier `pages/` est aussi lu automatiquement par Streamlit ; recharger une page par son adresse affichait alors « page introuvable » (constaté pendant les essais).
- **Qui :** choix technique.

### D-E6-06. Une même situation pour les pages 4 et 5, lisible dans l'adresse
- **Décision :** la semaine rejouée et Hs_max choisis sur la page 4 sont repris par la page 5 (et inversement). On peut aussi les donner dans l'adresse : `…/drapeau-rouge?rejeu=harry&hs=4.0`.
- **Pourquoi :** la démonstration passe de « Drapeau rouge » à « Briefing » sans rien refaire ; les captures d'écran de secours sont reproductibles (`docs/DEMONSTRATION.md`).
- **Qui :** choix technique.

### D-E6-07. Page « Drapeau rouge » : le précédent réel tel quel
- **Décision :** les 4 décisions réelles de MSC et de Silversea sont affichées avec, pour chaque seuil, « d'accord » ou « DÉSACCORD » ; la phrase de synthèse (« 3 sur 4 à chaque seuil ; aucun seuil ne retrouve les 4 ») est **calculée** à partir de `comparaison_reelle_harry.csv`, pas écrite à la main. Les limites (prévision contre réanalyse, heures (H), Naples au lieu de Messine) sont écrites sous le tableau.
- **Qui :** consigne de l'étape (« sans l'embellir »), appliquée.

### D-E6-08. Page « Briefing » : pas de plan admissible, pas de recommandation
- **Décision :** quand aucun plan n'est admissible (Harry à 4,0 et 3,5 m, D-E5-08), la page le dit et ne recommande rien. Une fiche de briefing d'une page est affichée et téléchargeable (texte `.md`), à imprimer depuis le navigateur.
- **Qui :** choix technique, dans la ligne de D-E5-08.

### D-E6-09. Page « Réglages » : deux curseurs (H) recalculés en direct
- **Décision :** demi-largeur de la fenêtre commerciale (0 ; 0,5 ; 1 ; 2 h) et part des passagers à terre à Marseille (60 à 100 %). Tout réglage différent de `config.yaml` affiche un cadre « Réglage modifié : chiffres différents de ceux du rapport ».
- **Pourquoi :** répondre en direct aux questions du jury sur les hypothèses (fenêtre nulle : gain nul ; 80 % à terre : escale minimale plus courte).
- **Qui :** choix technique.

### Contradiction relevée en E6 (à corriger dans les notes)
- Fenêtre la plus calme de E3 : la moyenne exacte (0,1574) est **14,2 %** sous celle de la saison réelle (0,1836), et non 15 % comme écrit en 00.18 (calcul fait sur des valeurs arrondies, 0,157 contre 0,184). La page « Calendrier » affiche −14,2 %.

### D-E6-10. Interface en anglais, mots simples ; code, rapport et soutenance en français
- **Décision :** tout ce qui s'affiche est en anglais (titres, phrases, axes, légendes, tuiles), avec des phrases courtes et des mots de tous les jours (« one more hour in port » plutôt que « variable duale »). Les termes techniques (dual, Hs, Phase I, borne haute) ne figurent que dans le bloc « Details ». Nombres au format anglais (12,345.6). Le code reste commenté en français ; le rapport et la soutenance restent en français.
- **Pourquoi :** tableau de bord trop chargé et en français ; le jury doit comprendre l'écran sans lecture technique.
- **Qui :** Sarra (20/11/2026).

### D-E6-11. Termes du sujet et ligne « Cours » retirés de l'écran
- **Décision :** les titres de page ne portent plus le terme du sujet ni les codes Q (« 3 · Tuning ») ; la ligne « Cours : … » disparaît. Le lien modèle ↔ chapitre du cours reste dans le code (docstrings) et dans le rapport ; la règle 00.4 (terme du sujet visible) continue de s'appliquer aux **diapositives** et au **rapport**.
- **Pourquoi :** écran épuré ; « la prof va savoir ça » (Sarra).
- **Qui :** Sarra (20/11/2026). Remplace la partie « titres » de D-E6-05.

### D-E6-12. Mode « histoire » : 5 chapitres, un titre, un gros chiffre
- **Décision :** chaque page est un chapitre (« CHAPTER 3/5 · TUNING ») : un titre accrocheur, **un seul gros chiffre** avec une petite ligne, un ou deux visuels, un bouton « Next » vers le chapitre suivant ; tout le reste (tuiles, tableaux, contrôles, hypothèses, sources) dans **un seul bloc repliable « Details »**. Ordre : Garage (page d'ouverture) → Calendar → Tuning → Red flag → Briefing. Les titres et les gros chiffres des pages Red flag et Briefing sont **calculés** à partir des résultats (jamais écrits à la main) ; ceux des autres pages lisent aussi les fichiers. Aucun vocabulaire automobile : on parle du navire et de sa boucle.
- **Pourquoi :** soutenance de 10 minutes centrée sur les cas, pas sur les nombres ; le tableau de bord raconte l'histoire.
- **Qui :** Sarra (20/11/2026). Remplace D-E6-05 pour l'ordre des pages (le Calendrier n'est plus la page d'ouverture).
- **Correction :** le titre envisagé « six seas » était faux (5 zones de mer, 00.17) : « one loop, six legs, seven days ».

### D-E6-13. Couleurs sobres, toujours lisibles en noir et blanc
- **Décision :** bandeau bleu nuit ; sarcelle = notre plan ; gris = horaire publié ; échelle de l'état de la mer sable → sarcelle → bleu nuit (clarté décroissante, lisible en gris) ; ambre = à surveiller ; rouge = alerte seulement, toujours avec un mot (« RED FLAG », « CLOSED », « UNSAFE »). Chaque couleur qui porte un sens a une clarté différente ou un mot, un motif, une étiquette.
- **Pourquoi :** Sarra veut des couleurs ; l'impression reste en noir et blanc (D-E6-02 conservée pour la lisibilité).
- **Qui :** Sarra (20/11/2026).

### D-E6-14. Vraie carte : côtes de Natural Earth, versionnées, sans réseau
- **Décision :** trait de côte Natural Earth 1:10 m (domaine public), découpé sur la Méditerranée occidentale (2° O à 18° E, 33,5° à 46,5° N), simplifié à 0,01°, versionné dans `data/carte/cote_mediterranee.geojson` (38 Ko ; script `scripts/extraire_cote.py`). Routes : polylignes `searoute` de `data/legs_searoute.csv` ; ports : `data/ports.csv`. Cartes : Garage (la boucle), Calendar (tronçons colorés selon la semaine choisie), Red flag (la mer de la grille et les routes).
- **Pourquoi :** une vraie carte à la place de « la côte là où la grille s'arrête » (D-E6-03), toujours sans tuiles ni téléchargement pendant la démonstration.
- **Qui :** Sarra (20/11/2026).

### D-E6-15. Animations d'un tableau de bord de navigateur
- **Décision :** (1) vagues dans le bandeau, dont la hauteur suit la mer de la page (Hs moyen de saison, Hs médian de la semaine choisie, pire mer de la route directe pendant la tempête) ; (2) chiffres qui défilent jusqu'à leur valeur (≈ 1 s) ; (3) jauge à aiguille de la hauteur des vagues contre la limite choisie (Red flag) ; (4) petit navire (silhouette dessinée, sans logo) qui suit la vraie boucle à ses vraies heures (158 h en 20 s, Garage) ; (5) voyant « RED FLAG » qui clignote seulement quand un port ferme ou que le retour est impossible. Tout est dessiné sur la machine (aucun réseau) ; si Windows demande de réduire les animations, tout reste immobile ; à l'impression, on voit les valeurs finales.
- **Pourquoi :** demande de Sarra (« comme un tableau de bord de pilote ou de navigateur »). La hauteur des vagues est une illustration : le chiffre affiché à côté est le vrai.
- **Qui :** Sarra (20/11/2026).

### D-E6-16. Page Tuning : curseurs dans un bouton « What if »
- **Décision :** les deux curseurs (H) de D-E6-09 (fenêtre ± h, part des passagers à terre) passent dans un bouton « What if » en haut de la page. Tout réglage différent de `config.yaml` affiche « MODIFIED: not the report's figures ».
- **Qui :** choix technique, laissé libre par Sarra (20/11/2026).

### D-E6-17. Pages Red flag et Briefing : la situation choisie en haut de la page
- **Décision :** semaine de tempête et limite de sécurité choisies par des boutons en haut de la page (plus dans la barre latérale) ; la même situation est partagée par les deux pages et reste lisible dans l'adresse (`…/red-flag?rejeu=harry&hs=4.0`, D-E6-06).
- **Qui :** maquette validée par Sarra (20/11/2026).

### D-E6-18. Adresses des pages en anglais
- **Décision :** `/` (Garage), `/calendar`, `/tuning`, `/red-flag`, `/briefing`. Les noms des fichiers de `app/vues/` ne changent pas.
- **Qui :** choix technique, suite de D-E6-10.

### D-E6-19. Scripts des animations encodés ; les 9 situations testées
- **Décision :** chaque script des animations est encodé (base64) et décodé dans le navigateur (`app/animations.encoder_scripts`). Le Garage n'écrit aucun chiffre d'alerte quand Neo4j est hors ligne (il dit seulement combien de règles sont chargées).
- **Pourquoi :** le filtre HTML de Streamlit jetait sans erreur un script qui contient « k<s.cum » ou « <br> » (vagues et carte de la boucle absentes, constaté le 20/11/2026). Un test (`test_red_flag_et_briefing_9_situations`) ouvre les pages 4 et 5 dans les 9 situations, bloc « Details » compris : il a trouvé une erreur sur 2005 à 5,0 m (colonne `blocage` absente du fichier de Phase I), corrigée.
- **Contrôle :** 193 tests réussis, 3 sautés (Neo4j) ; aucune requête vers Internet pendant le parcours des 9 adresses de `docs/DEMONSTRATION.md`.
- **Qui :** choix technique.

---

## Décisions antérieures (8 au 17 novembre 2026), en résumé

> Détail et chiffres : section 00.8 des notes de travail (`RO_projet_notes.md`, hors du dépôt), à la date indiquée.

| Date | Décision | Pourquoi | Qui |
|---|---|---|---|
| 08/11 | Navire MSC Meraviglia, boucle réelle au départ de La Goulette (été 2026) | Un cas réel, documenté, qui part de Tunisie | Sarra |
| 08/11 | PuLP avec HiGHS (CBC en secours) et NetworkX ; pas de Gurobi | Pas de licence à gérer, code reproductible ; HiGHS suffit pour ces tailles | validé par Sarra |
| 08/11 | Neo4j 5 Community en local sous Docker | La démonstration ne dépend pas du réseau de la salle | validé par Sarra |
| 08/11 | Duals de HiGHS lus dans la convention de minimisation (pour un max, y* = −pi) | Constaté sur le TD Q10 (5.0 bis) | choix technique |
| 12/11 | Projet recentré en trois actes : préparer, régler, réagir | Analyse critique (faiblesses F1 à F6) | Sarra |
| 12/11 | Q-A sur 52 semaines et 30 ans (1996 à 2025), au lieu de 10 étés | L'effet du climat d'été sur le carburant est faible (2 à 6 %, H) ; le contraste saisonnier est fort. Confirmé par le test E1.0 (fort sur 5 tronçons sur 6) | Sarra |
| 12/11 | Q-B = choix des escales quand un port ferme (PLNE, Big M) ; Q-C = audit de l'horaire publié (PL, duals) | Utiliser les modèles du cours sur de vraies décisions | Sarra |
| 12/11 | Articles Scopus utilisés et présentés ; assistant « Radio des stands » à base de règles | Consigne de l'enseignante ; rester dans le cours de RO | Sarra |
| 12/11 | Toutes les heures en UTC | Éviter les erreurs de fuseau (Tunisie UTC+1, Europe UTC+2 en été) | Sarra |
| 13/11 | Saison réelle = 4 juin au 15 octobre 2026 (semaines 23 à 42) | Dernier départ le 8 octobre, retour le 15 | validé par Sarra |
| 13/11 | Capacité retenue 5 714 passagers (MSC) ; 5 642 (Wikipédia) en note | Source de l'armateur (dossier de presse du baptême) | validé par Sarra |
| 13/11 | Point de mesure de T3 déplacé en mer (42,0 ; 11,0) (H) | Le milieu du tronçon tombe à terre | choix technique |
| 13/11 | Pas d'apprentissage profond ni de traitement du texte (Peng et al., 2024) | Hors du cours de RO ; nos données sont déjà structurées | Sarra |
| 15/11 | `config.yaml` : fichier unique des paramètres, chaque valeur avec son statut (H ou réel) et sa source | Remplacer les (H) sans toucher aux modèles | validé par Sarra |
| 15/11 | M5 (multi-objectif) appliqué au choix entre plans candidats ; 3 critères, 4 jeux de poids | Périmètre de 00.5 ; comparer des décisions complètes | Sarra |
| 15/11 | Grille de routage à 16 voisins au lieu de 8 | Écart avec `searoute` de −5,0 % à +7,1 % au lieu de +0,3 % à +9,4 % | choix technique |
| 16/11 | Pire semaine = critère « exposition de la boucle » | Une tempête que le navire ne rencontre pas ne compte pas | Sarra |
| 16/11 | Tempête Harry rejouée avec un départ le jeudi 15 janvier 2026 | Le retour tombe pendant les perturbations (19 au 21) | Sarra |
| 16/11 | Hs lu à l'« heure de passage estimée » (± 3 h, H) | La météo change pendant la traversée, sans graphe espace-temps (00.5) | Sarra |
| 16/11 | Ports fermés = inaccessibles au créneau (aucune route sûre) | Aucune hypothèse nouvelle (pas de seuil d'accostage) | Sarra |
| 17/11 | Semaine du 30/01/2003 rejouée en annexe, pas sur scène | Contrôle de robustesse | Sarra |
| 17/11 | Retour impossible : **attendre à Barcelone** (option 1) | Décision réelle des navires (Silver Muse à La Valette, janvier 2026) ; aucun modèle modifié | Sarra |
| 17/11 | Jamais de valeur météo hors de la période téléchargée | Une valeur ramenée en silence fausse les résultats | validé par Sarra |
| 17/11 | Route vérifiée a posteriori à ses vraies heures de passage (choix B) | Le premier rejeu lisait la fin de route 10 à 13 h trop tôt | Sarra |
| 17/11 | Pas de recherche de 1 h, horizon de 72 h (H) | Résolution horaire des données ; sans effet sur les résultats réels | Sarra |

### D-E6-20. Montrer les exercices sans nommer le cours : la chaîne et les cartes « The puzzle »
- **Décision :** (1) sous le bandeau de chaque page, la chaîne des 7 boîtes (Fuel model › Sea calendar › Marseille flow › Timetable puzzle › Safe route › Stops puzzle › Plan choice), celles de la page allumées ; en entier sur le Garage (« How the tool thinks »), chaque flèche disant ce qui passe d'une boîte à la suivante. (2) Sur chaque page, la carte « The puzzle » du modèle : WE CHOOSE (variables), WE WANT (objectif), WE MUST (contraintes), IT USES (données), IT GIVES (résultat), en mots simples, d'après les formulations M1 à M5 et Q-E (section 6.7 des notes). Code : `app/moteur.py`.
- **Pourquoi :** demande de Sarra (21/11/2026) : l'écran montrait les réponses, pas les exercices ; le climat et le carburant n'étaient pas visibles comme données des modèles. La force n° 1 du projet est la chaîne (ce que trouve un modèle devient une donnée ou une règle du suivant : le flot de Marseille donne l'escale minimale de l'horaire). Le nom des chapitres du cours reste dans le code et dans le rapport, pas sur l'écran.
- **Lecture en noir et blanc :** boîte pleine = préparer la saison ; pointillée = réagir à une tempête ; case allumée = fond bleu nuit et texte blanc. HTML et CSS seulement, aucun script.
- **Qui :** choix de Sarra (les deux propositions).

### D-E6-21. La méthode et l'interprétation sur chaque page (« Method », « What it means »)
- **Décision :** chaque carte « The puzzle » se termine par une ligne METHOD (le nom de la méthode et une phrase : maximum flow, linear program, Dijkstra, integer program, weighted sum, bootstrap ; jamais le chapitre du cours). Sous les visuels, un encadré « WHAT IT MEANS » : 2 à 4 puces, chacune = une idée, sa preuve chiffrée, et « → » une piste pour l'exploitant. Tous les chiffres sont calculés par la page à partir des résultats et de `config.yaml`.
- **Pourquoi :** demande de Sarra (21/11/2026) : des interprétations courtes, intelligentes, et un outil « vendable » (qui parle à un armateur). Deux puces sont des calculs nouveaux mais simples, sans modèle nouveau : la capacité au-delà des passerelles (on lève la coupe minimale et on recalcule le flot : 2 400 puis 2 900 passagers par heure ; ensuite autocars, navettes et piétons) et l'effet de 10 % de vitesse sur la courbe calibrée (+17 % par heure, +7 % par mille à 14,9 nœuds).
- **Contrôle :** une phrase fausse a été trouvée et corrigée avant l'envoi : le surcoût de Harry à 4,0 m (209 351 $) n'est pas « surtout la pénalité » ; la pénalité (285 700 $, H) dépasse le surcoût, car sauter Barcelone économise du carburant. Les pistes « → » sont des suggestions, pas des décisions du modèle.
- **Qui :** choix de Sarra.

### D-E6-22. Style « carte marine » ; le navire suit aussi la route sûre de Red flag
- **Décision :** tout le tableau de bord prend l'allure d'une carte marine : papier de carte, cadre à double filet gradué, rose des vents, nom du chapitre en capitales espacées, cartouche (« chart n/5 · datum UTC »), échelle des 5 chapitres comme l'échelle d'une carte, houle en lignes d'encre ; gros chiffres en italique comme des sondes ; « What it means » devient « Notices to mariners » (notes numérotées No. 1, No. 2…, pistes en magenta, la couleur des notes sur les cartes) ; les cartes « The puzzle » deviennent des légendes en cartouche (double filet, points de conduite) ; la chaîne des modèles devient une route à points de passage (rond = saison, losange = tempête). Aucune barre de couleur à gauche, aucune boîte colorée. Police : Georgia et la police serif fournie avec Streamlit (hors ligne). La carte de Red flag est redessinée en SVG (mêmes données que la figure Plotly : houle à l'heure de passage, cases interdites, ports fermés, routes directe et sûre), avec un cadre gradué en degrés, une échelle de 60 milles, et un petit navire qui suit la route sûre ; sans route sûre, il attend au port (halo qui pulse) et la carte l'écrit.
- **Pourquoi :** Sarra (21/11/2026) ne voulait ni l'allure d'un modèle tout fait (barre colorée à gauche, cartes en boîtes), ni un style trop officiel : « fun, mais qui dise recherche ». Elle a choisi, parmi trois univers (explication interactive, carnet de bord, carte marine), la carte marine : elle colle au sujet (un navire, la mer) et reste sobre.
- **Lecture en noir et blanc :** encre sur papier ; à l'impression, le fond devient blanc ; les sens restent portés par des motifs (double filet = plan choisi, pointillé = plan écarté, losange = tempête, croix = case interdite) et par des mots.
- **Qui :** choix de Sarra (style 3).

### D-E6-23. La route du voyage remplace la colonne de gauche ; un prologue ouvre l'histoire
- **Décision :** plus de barre latérale. En haut de chaque page, les 5 chapitres sont 5 ports sur un trait de route (1 · Garage, *meet the ship* ; 2 · Calendar, *choose the season* ; 3 · Tuning, *set the timetable* ; 4 · Red flag, *face the storm* ; 5 · Briefing, *make the call*). Le navire « MSC MERAVIGLIA » est au port du chapitre courant ; un clic sur un port (ou sur « Next chapter » en bas) y mène, et à l'arrivée le navire navigue du port quitté au nouveau (paramètre `de` de l'adresse). La situation de Red flag (`rejeu`, `hs`) voyage dans l'adresse, de page en page. L'état du graphe passe dans le cartouche (« graph ● connected ») ; la durée du préchauffage et la lecture de (H) vont dans la ligne « Source » de « Details ». Le Garage s'ouvre sur un court prologue. Les phrases de développeur à l'écran sont retirées (légende de la silhouette, « Start Neo4j to check them », « Each page shows… »).
- **Pourquoi :** Sarra (22/11/2026) trouvait la colonne de gauche discutable et voulait qu'on découvre l'application comme une histoire, avec le nom du navire. Parmi trois idées (route du voyage, pavillons de signaux, onglets de carnet), elle a choisi la route du voyage.
- **Limite :** un clic recharge la page (nouvelle session Streamlit) : le préchauffage relit le cache du disque (moins d'une seconde) ; la situation de Red flag est gardée par l'adresse.
- **Qui :** choix de Sarra (route du voyage).

### D-E6-24. Tuning : ce que vaut une heure de moins, et la règle qui retient chaque escale ; réglages visibles
- **Constat (Sarra, 22/11/2026) :** en « What if », le gros chiffre valait 0 $ et le graphique n'affichait que des 0 dans 11 réglages sur 16 (fenêtre × part à terre) ; bouger un curseur ne changeait presque rien de visible.
- **Cause (erreur de la refonte E6 bis, pas du modèle) :** la page n'affichait que le dual de la durée minimale d'escale. La page E6 d'origine montrait aussi les duals des fenêtres horaires ; la maquette E6 bis les avait retirés (« Naples, Livourne, Barcelone : 0 »), ce qui était une mauvaise lecture. Une escale ne raccourcit que si le navire part plus tôt ou arrive plus tard ; deux règles l'en empêchent : la durée minimale (le flot de Marseille) et la fenêtre (± h autour de l'heure publiée). Dans le réglage du rapport (± 1 h, 100 %), Palerme et Marseille sont retenues par leur durée minimale : l'erreur restait cachée. Dès qu'un réglage change, ce sont les fenêtres qui retiennent toutes les escales.
- **Décision (option 1, choix de Sarra) :** le graphique devient « What one hour less in port is worth » : les 5 escales, chacune avec la règle qui la retient (barre pleine = durée minimale ; hachurée = fenêtre, « leave 1 h earlier » ou « arrive 1 h later »). Valeur = |dual| de la durée minimale si elle est saturée, sinon le plus grand |dual| des deux règles de fenêtre (`app/calculs.valeur_heure`). Le gros chiffre reste celui du rapport (Palerme, 5 101 $, durée minimale) ; quand aucune durée minimale ne retient plus d'escale, il passe sur l'escale la plus chère retenue par la fenêtre. Une phrase explique le mécanisme à l'écran (escale plus courte → plus de temps en mer → navire plus lent → beaucoup moins de carburant). La durée minimale de Marseille est affichée en gros (elle seule change avec la part à terre) ; une note le dit quand la part à terre ne change rien d'autre. La phrase trompeuse « an extra hour there is free » est retirée.
- **Réglages :** deux rangées de boutons visibles (fenêtre ± 0 / 0,5 / 1 / 2 h ; part à terre 60 à 100 %), valeurs du rapport marquées « report », bouton « Back to the report » ; le scénario voyage dans l'adresse (`/tuning?fenetre=0.5&terre=0.9`). La fenêtre « What if », qui cachait le titre, disparaît.
- **Contrôle :** aucun changement de modèle ni de chiffre du rapport (mêmes duals). Test sur les 16 réglages : chaque escale a une règle qui la retient et une valeur non nulle ; le gros chiffre n'est jamais 0 ; au réglage du rapport, Palerme 5 101 $ (durée minimale). Vérifié aussi en navigateur : chaque clic change le gros chiffre, sa phrase et la durée de Marseille ; « Back to the report » redonne 5 101 $.
- **Exemples :** ± 1 h, 90 % : Naples, 8 581 $ (partir une heure plus tôt ; ex aequo avec Livourne, arriver une heure plus tard ; le graphique et le gros chiffre suivent le même ordre) ; ± 0,5 h : Livourne, 9 559 $ ; ± 2 h, 100 % : Livourne, 7 160 $ (durée minimale).
- **Qui :** choix de Sarra (option 1).

### D-E6-25. Le graphe Neo4j à l'écran : « What the graph knows » (Garage) et « The storm cuts the graph » (Red flag)
- **Demande (Sarra, 23/11/2026) :** l'enseignante veut voir le graphe et entendre ce qu'il dit, et ce qu'on y a remarqué (théorie des graphes, partie 2 du cours). Sarra veut une vue dynamique, dans l'application, et des captures de Neo4j Browser en secours et pour le rapport (plan A).
- **Garage, « What the graph knows » :** le sous-graphe du navire est lu en direct dans Neo4j par une requête nommée nouvelle, `APERCU_GRAPHE` (`neo4j/03_queries.cypher`, `src/kg/requetes.apercu`) : une ligne par arête orientée (Ship, Route, Leg, Port, WeatherZone, Regulation ; ASSIGNED_TO, HAS_LEG, DEPARTS_FROM, ARRIVES_AT, CROSSES, SUBJECT_TO, COMPATIBLE_WITH, APPLIES_TO). Deux vues du même sous-graphe, au choix : « Sea view » (les nœuds sur la vraie carte : ports, tronçons sur leur route, zones de mer en pointillé, zone protégée hachurée, règles en bouées) et « Graph view » (nœuds et flèches orientées comme dans Neo4j Browser, le cycle Port → Leg → Port en anneau orienté comme la carte, un point qui parcourt le cycle, filtres par étiquette avec leur nombre, nombre d'arêtes par type de relation ; un clic sur un nœud garde ses voisins et affiche son degré entrant et sortant). Sans Neo4j, le même sous-graphe est reconstruit à partir des fichiers chargés (`src/kg/preparation.py`), et la page le dit ; seules les SUBJECT_TO, écrites par le graphe lui-même, manquent.
- **« What we noticed in the graph » (calculé, jamais recopié) :** la boucle est un cycle de 6 ports (chaque port : degré entrant = degré sortant = 1 en lisant chaque Leg comme une flèche), 1 594,1 milles et 48 h à quai ; 4 des 5 zones de mer sont partagées par deux tronçons voisins (le golfe du Lion par T4 et T5, autour de Marseille), la mer de Sicile par un seul ; 4 tronçons traversent la zone protégée (T4 et T5 en entier) ; 6 ports sur 14 sont prouvés compatibles, 8 restent « inconnus », le plus serré est La Goulette (0,05 m sous la quille).
- **Red flag, « The storm cuts the graph » :** la grille maritime (388 points, 2 395 à 2 399 arêtes) vue comme un graphe, heure par heure (curseur et bouton Play), avec les mêmes fonctions que la route sûre (`routing.valuer`, `sans_ports_de_passage`) : arêtes ouvertes reliées au navire, ouvertes hors de portée, fermées par la houle, et la coupe (arêtes fermées entre la composante connexe du navire et le reste). Le seuil de bascule est lu sur le chemin « minimax » de l'arbre couvrant minimal (pondéré par la plus haute vague de chaque arête) : La Goulette est reliée exactement quand ce nombre est sous la limite. Quand elle l'est, Dijkstra trace la route. Question posée selon la situation : attente (de la dernière escale à La Goulette, une image par heure essayée par `attente_retour`) ; port de la boucle fermé (du port précédent à ce port) ; sinon le retour à l'heure publiée. `app/calculs.coupures`, préparé au démarrage (≈ 2 s par situation).
- **Constat honnête affiché :** relié ne suffit pas toujours. Pire semaine 2005 à 3,5 m : de 26 à 34 h d'attente, le graphe relie Barcelone à La Goulette, mais la route trouvée dépasse la limite aux vraies heures de passage (contrôle d'`attente_retour`, mode « passage ») ; le navire attend jusqu'à 71 h. La vue le montre (chemin en tirets) et une note l'explique.
- **Contrôles (tests/test_graphe_kg.py) :** comptes du sous-graphe hors ligne ; observations calculées ; sur FalkorDB, APERCU_GRAPHE redonne exactement les arêtes des fichiers, plus les SUBJECT_TO ; sur les 9 situations, relié ⇔ vague minimax ≤ limite à chaque heure, relié = « route_sure » et vérifié = « verifiee » d'`attente_retour`, une seule heure vérifiée, la dernière ; la page Garage s'affiche dans les deux vues, filtres compris. Aucun modèle ni chiffre du rapport modifié.
- **Correction annexe :** `app/animations.py` (carte de Red flag, D-E6-22) contenait une barre oblique inverse dans un f-string, refusée par Python 3.11 (le projet exige 3.11 ou plus). Corrigé ; tous les fichiers compilent sous 3.11 (`ruff check --target-version py311`).
- **Place (choix de Sarra, 23/11/2026) :** les deux vues et leurs interprétations sont dans le bloc « Details » de leur page, en tête ; le reste des pages est inchangé (même parcours de démonstration). Le film de Red flag démarre quand le bloc est ouvert (la carte devient visible).
- **Qui :** choix de Sarra (plan A, vues mer et graphe, dans « Details »).

### D-E6-26. Le graphe des décisions à l'écran : « The decision graph » (Red flag, « Details »)
- **Demande (enseignante, rapportée par Sarra le 27/11/2026) :** des graphes Neo4j comme celui de la boucle, chacun interprété et bien noté (titre, légende, unités, source). Le second graphe retenu par Sarra est le **graphe des décisions** : les nœuds `Scenario` écrits par Q5 et leurs flèches `EVALUATES` et `TRIGGERED_BY`. Sarra veut le voir dans l'application, dans « Details » (les conclusions restent en haut de la page), en anglais, avec son interprétation et son code.
- **Lecture :** requête nommée nouvelle `GRAPHE_DECISIONS` (`neo4j/03_queries.cypher`, `src/kg/requetes.graphe_decisions`), une ligne par flèche sortant d'un scénario ; même contenu que la requête de Neo4j Browser `MATCH p=(sc:Scenario)-[:TRIGGERED_BY|EVALUATES]->(n) RETURN p`. Sans Neo4j, la page lit l'export CSV de Neo4j Browser du 27/11/2026 (`data/neo4j_browser/graphe_decisions_2026-11-27.csv` : 32 nœuds, 71 relations) et le dit.
- **Écran (`app/graphe_decisions.py`, page 4, en tête de « Details » après « The storm cuts the graph ») :** deux vues du même graphe, « By week » (une bande par semaine rejouée : route et La Goulette à gauche, scénarios au milieu, zones avec leur plus haute vague et ports fermés à droite) et « Graph view » (en étoile, comme Neo4j Browser) ; la situation choisie en haut de la page est remplie en bleu nuit ; un clic sur un nœud garde ses voisins et donne son degré entrant et sortant. Puis « What the decision graph says » (calculé), « Every scenario, in detail » (un tableau des 11 scénarios et un menu qui ouvre chacun avec ses flèches et leurs raisons traduites), et « The code behind the decision graph » (4 onglets : `GRAPHE_DECISIONS`, `Q5_ECRIRE_SCENARIO`, la fonction Python `reagir.declencheurs`, la requête de Neo4j Browser). La petite table `TRACE_SCENARIO` de la fin de « Details » est remplacée par ce détail.
- **Ce que dit le graphe (calculé, jamais recopié) :** graphe orienté biparti (11 scénarios sources, 21 cibles puits) ; La Goulette a un degré entrant de 8 : sur 9 situations rejouées, le retour à l'heure publiée est impossible 8 fois (exception : Harry à 5,0 m) ; plus la limite de vagues baisse, plus il y a de flèches et plus l'attente est longue (2005 : 12 h, 23 h, 71 h) ; les 4 ports fermés (Barcelone, Palma, Tarragone, Valence) ne viennent que de Harry à 4,0 et 3,5 m ; une zone en alerte ne coupe pas forcément la route (Harry à 5,0 m : 4 zones au-delà de 5 m, retour à l'heure) ; les 2 audits de E4 ont un degré sortant de 1 (aucun déclencheur : un choix, pas une réaction).
- **Limite écrite à l'écran :** la « plus haute vague de la zone » (Q3) est le maximum sur toute la zone et toute la semaine, pas sur la route : c'est pourquoi une zone en alerte ne coupe pas toujours la route. Les raisons sont écrites en français par les modèles et traduites par la page.
- **Contrôles (`tests/test_graphe_decisions.py`, 8 tests) :** export relu sans perte (71 flèches, 11 scénarios, 21 cibles) ; observations calculées ; traduction des raisons ; les deux vues contiennent tous les nœuds et les 71 flèches ; code affiché ; sur FalkorDB, Q5 écrit deux scénarios et `GRAPHE_DECISIONS` les relit au format de l'export. Bloc rendu dans Streamlit (AppTest) sans erreur, clics compris. Compilé avec Python 3.11. Aucun modèle ni chiffre du rapport modifié.
- **Noms des vues (Sarra, 27/11/2026) :** « By week » et « Graph view » n'étaient pas clairs ; ils deviennent « Decisions, week by week » (expliquer chaque décision) et « As in Neo4j Browser » (la structure, comme la base la dessine : nœuds les plus reliés, La Goulette et la route). Deux phrases au-dessus des boutons disent que c'est le même graphe, à quoi sert chaque vue et comment la lire.
- **Numérotation :** la passation réservait D-E6-26 aux scripts des figures ; ils prendront D-E6-27 s'ils entrent dans le dépôt.
- **Qui :** choix de Sarra (graphe des décisions ; dans « Details » ; en anglais ; avec le code).

### D-E6-27. Une clé de lecture sous chaque visuel : « How to read » et « What it shows »
- **Demande (Sarra, 27/11/2026) :** appliquer à toute l'application le principe de la carte « The storm cuts the graph » : chaque visuel dit comment le lire (ce que veut dire chaque couleur, chaque trait, chaque nombre) et ce qu'il montre ; « pas des paragraphes, une chose facile pour l'œil ».
- **Décision :** un composant commun, `commun.cle_de_lecture(lire, montre)`. À gauche, « How to read » : une ligne par élément dessiné, un petit échantillon (trait plein, pointillé, tirets, rond, losange, cadre, hachures, dégradé, croix, navire…) et quelques mots. À droite, « What it shows » : 1 à 3 constats courts, numérotés, calculés par la page sur les données du visuel (jamais recopiés). Échantillons en CSS seulement, lisibles en noir et blanc ; style carte marine inchangé (filet bleu nuit, petites capitales, numéros en magenta).
- **Revue des 20 visuels :** clé ajoutée ou réécrite sous la carte animée de la boucle, la chaîne des modèles, les deux vues du graphe Neo4j et la courbe de consommation (Garage) ; la carte de chaleur avec la carte de la semaine (constats qui suivent la semaine choisie) et la courbe des 30 ans (Calendar) ; la valeur d'une heure, les deux réseaux de flot, les variables duales et le chronogramme, qui n'avait aucune légende (Tuning) ; la carte de la tempête et sa jauge, « The storm cuts the graph », le graphe des décisions (deux vues), le point de bascule de chaque tronçon et l'attente heure par heure, qui n'avait aucune légende (Red flag) ; les fiches des plans et le nuage des plans (Briefing). Les longues légendes en paragraphe sont remplacées, et la légende automatique de Plotly est retirée là où la clé la remplace (consommation, courbe des 30 ans, chronogramme, attente, nuage des plans ; l’échelle de couleur de la carte de chaleur reste, elle donne les %) ; les encadrés « Notices to mariners » restent (conclusions de la page).
- **Contrôles :** `tests/test_cle_de_lecture.py` (chaque forme a son dessin ; constats numérotés ; chaque page appelle la clé) ; toutes les colonnes lues par les constats vérifiées dans le code qui produit les fichiers ; Garage rendu dans Streamlit sans erreur. Les pages 2 à 5 ont besoin de `resultats/` et de la météo de la grille (sur la machine de Sarra) : à vérifier là. Compilé avec Python 3.11. Aucun modèle ni chiffre du rapport modifié.
- **Qui :** choix de Sarra (format validé : « How to read » et « What it shows », sans paragraphe).

### D-E6-28. Une courte introduction avant chaque graphe : l'application se lit seule
- **Contexte (Sarra, 27/11/2026) :** l'enseignante découvrira l'application **seule**, sans présentation orale ; Sarra présentera le poster à la fin. L'application doit donc se lire d'elle-même.
- **Décision :** avant chaque visuel, une ou deux phrases (`commun.intro`) : ce que montre le visuel, la question à laquelle il répond, et ce qu'on peut y faire (curseur, liste, Play, clic sur un nœud). Le début est en gras ; pas de long paragraphe, pas d'encadré (style carte marine). Avec la clé de lecture de D-E6-27, chaque visuel a désormais trois temps : l'introduction (avant), « How to read » et « What it shows » (après).
- **Où :** les 18 visuels des 5 pages (Garage 4, Calendar 2, Tuning 5, Red flag 5, Briefing 2). Les textes qui doublaient l'introduction sont retirés (« Same data, two views » au Garage ; légende du graphe des décisions fusionnée dans son introduction).
- **Contrôles :** test `test_chaque_graphe_a_une_introduction` ; Garage et graphe des décisions rendus dans Streamlit sans erreur ; compilé avec Python 3.11. Aucun modèle ni chiffre modifié.
- **Qui :** choix de Sarra.

### D-E6-29. Garage : « The week at a glance » sous le navire
- **Constat (Sarra, 27/11/2026) :** sous la photo du navire, un grand vide (la colonne de droite, carte + introduction + clé, est plus haute) ; Sarra veut une présentation plus « stratégique ».
- **Décision :** sous le navire et ses chiffres, le programme de la semaine, en heures UTC : jour, escale, arrivée et départ, la journée entière en mer (T6, 499,8 milles) et le retour à La Goulette ; puis « First cruise: 4 June 2026. The same week repeats every Thursday: 19 departures ». C'est ce que la carte anime à droite : on lit le programme à gauche et on voit le navire le suivre. Tableau à filets fins (style carte marine), port d'attache en gras, journée en mer en italique.
- **Données :** `data/horaire_publie_utc.csv` (première croisière) et `data/legs_searoute.csv` ; rien n'est recopié à la main. Pas de `%-d` dans les dates (refusé sous Windows).
- **Contrôle :** page Garage rendue dans Streamlit (capture) ; compilé avec Python 3.11.
- **Qui :** proposition validée par la demande de Sarra.

### D-E6-30. Un petit cadre « Cypher » sous les deux graphes Neo4j
- **Demande (enseignante, rapportée par Sarra le 27/11/2026) :** montrer, avec chaque graphe Neo4j, le code qui le produit ; petit et sobre.
- **Décision :** `commun.cypher(requete, note)` : un cadre fin bleu nuit, titre « Cypher · paste it in Neo4j Browser », la requête en police à chasse fixe sur quelques lignes, une note d'une ligne. Sous la vue du graphe de la boucle (Garage → Details) : la requête de Neo4j Browser de la figure 1, identifiants écrits en clair (un seul copier-coller, sans `:param`), 21 chemins, 19 nœuds, 28 relations ; la note renvoie à `APERCU_GRAPHE` (extrait complet dessiné par la page). Sous le graphe des décisions (Red flag → Details) : `MATCH p=(sc:Scenario)-[:TRIGGERED_BY|EVALUATES]->(n) RETURN p` ; la note renvoie aux onglets de code de la fin de la section.
- **Détails :** pas de balise `<pre>` (le Markdown de Streamlit la défait) ; pas de retrait en début de ligne (espaces insécables refusés au collage).
- **Contrôle :** sur FalkorDB, la requête du Garage redonne 21 chemins et 19 nœuds (`test_requete_browser_boucle`) ; cadre vu dans Streamlit.
- **Qui :** demande de l'enseignante, choix de Sarra.

### D-E6-31. Les sources dans l'application : une page annexe, un bloc par chapitre, des citations cliquables
- **Demande (Sarra, 28/11/2026) :** l'enseignante veut pouvoir tout vérifier : d'où viennent les données (chaque fichier CSV), les sites, les articles ; et, dans chaque partie de l'application, quel article ou quelle source sert là, cliquable.
- **Choix de Sarra :** une page annexe « Sources », hors de la route des 5 chapitres (lien « Sources and references → » sous la route, sur chaque page).
- **Registre unique :** `app/sources.py`, repris de `docs/BIBLIOGRAPHIE.md` et de `data/SOURCES.md` (mêmes identifiants : A articles, D données (n° de ligne de `data/SOURCES.md`), P ports, R règles et presse, H tempête Harry, M EU MRV, C cours, O outils) ; 53 sources, et 16 fichiers de données avec leur origine et le script qui les a faits. Pour chaque source : référence, lien, date de lecture, ce qu'on en a repris, chapitres où elle sert. Rien d'inventé ; les capacités du terminal de Marseille restent marquées (H) (non publiées).
- **À l'écran :** (1) page « Sources » : comment vérifier un chiffre, 5 compteurs, sommaire, une table par section (référence cliquable ↗, ce qu'on a repris, chapitres cliquables), puis les fichiers de données ; (2) en bas de chaque chapitre, « Sources for this chapter » : ses sources cliquables et ce qu'elles donnent ici (les 14 documents de ports en une ligne) ; (3) dans les introductions, la citation à l'endroit précis (par exemple Peng et al., 2024, sur le graphe des décisions ; Cruise Mummy et CruiseHive sur le précédent réel de Harry ; ERA5-Ocean sur le calendrier ; EU MRV sur la courbe de consommation).
- **Hors ligne :** les liens ne chargent rien (ils s'ouvrent dans un nouvel onglet au clic). Le test `test_aucune_adresse_internet_dans_le_tableau_de_bord` est affiné : adresses permises seulement dans `app/sources.py`, et partout aucune ressource chargée depuis Internet.
- **Contrôles :** `tests/test_sources.py` (registre cohérent, liens en https, chaque citation des pages existe, chaque chapitre a son bloc, la page s'affiche avec ses 53 sources) ; pages vues dans Streamlit.
- **Qui :** choix de Sarra.
- **Complément (Sarra, 28/11/2026) : « d'où on a téléchargé les fichiers ».** Le tableau des fichiers est remplacé par « Where the data comes from », en trois groupes logiques : **Downloaded** (lien exact, date, par un script ou à la main, gardé dans le dépôt ou non et pourquoi : la météo, 300 000 lignes, se retélécharge par les scripts ; les rapports EU MRV sont officiels et libres ; seule la découpe de Natural Earth est gardée), **Typed from documents** (valeurs lues dans un document et recopiées : horaires, quais, fiche navire, règles, prix avec le taux de la BCE, décisions réelles pendant Harry), **Computed by our scripts** (recalculables par n'importe qui). Chaque entrée renvoie à ses sources et aux chapitres où elle sert : on suit la chaîne source → fichier → script → écran, pour retrouver une erreur éventuelle.
- **Complément (Sarra, 28/11/2026) : les données de chaque chapitre, et des liens qui marchent.** En bas de chaque chapitre, sous « Sources for this chapter », une ligne « Data used here » par groupe (Downloaded, Typed from documents, Computed) : chaque fichier mène à son entrée de « Where the data comes from » (ancre). Streamlit dessine la page après son chargement : un lien d'un chapitre vers une ancre de la page « Sources » ne défilait pas (constaté dans le navigateur) ; un petit script attend l'ancre, y va et la souligne un instant. Test : chaque lien interne des 5 chapitres et de la page vise une ancre qui existe. Liens externes : la session de travail ne peut pas ouvrir ces sites ; `scripts/verifier_liens.py` les ouvre depuis la machine de Sarra (50 adresses ; OK, BLOQUÉ = à ouvrir à la main, CASSÉ = à remplacer) et écrit `resultats/verification_liens.csv`.
- **Vérification des liens (Sarra, 28/11/2026, `scripts/verifier_liens.py` puis à la main) :** 38 OK, 9 bloqués aux programmes (s'ouvrent dans un navigateur), 3 en échec. Palerme (P2) s'ouvre dans le navigateur : gardé ; son contenu confirme nos valeurs (Vittorio Veneto Sud 304,5 m et 12 m ; Sammuzzo 371,5 m et 12 m). Gênes (P10) : page retirée, remplacée par la brochure officielle CLIA Cruise Week 2024 ; écart noté (−10 m dans la brochure contre 10,5 m dans notre fichier, lu le 18/11), sans effet sur les résultats (Gênes compatible dans les deux cas). World Port Index (D5) : portail officiel en panne ; le lien mène à la copie GitHub réellement utilisée, l'adresse officielle reste citée.

### D-E6-32. Les scripts des figures Neo4j entrent dans le dépôt (`outils/figures/`)
- **Décision (Sarra, 28/11/2026) :** les 5 scripts qui ont produit les figures des deux graphes Neo4j (figure 1 : la boucle, expliquée et à l'allure de Neo4j Browser ; figure 2 : le graphe des décisions, idem ; plus le lecteur de l'export) sont versionnés dans `outils/figures/`, avec un mode d'emploi (`README.md`). Les deux exports de Neo4j Browser sont dans `data/neo4j_browser/` (boucle du 24/11/2026, décisions du 27/11/2026). Chaque figure se refait d'une commande : traçabilité de l'export à la figure du poster.
- **Corrections :** Python 3.11 (4 barres obliques inverses dans des expressions de f-string de `figure_neo4j.py`, remplacées par des constantes, comme en D-E6-25) ; Windows (plus de chemin de Chrome imposé ; fichiers écrits en UTF-8 ; le PNG est facultatif : sans playwright ou Chromium, le script écrit le SVG et le dit) ; titres « Figure 1 », « Figure 1 bis » (liste « bien noté »).
- **Contrôle :** `tests/test_figures.py` refait les 4 figures (21 chemins ; 19 nœuds et 28 relations ; 32 nœuds et 71 relations) ; figure 1 identique à celle validée le 24/11/2026, titre numéroté en plus. Compilé avec Python 3.11. La page « Sources » cite l'export de la boucle.
- **Qui :** choix de Sarra.

## E8. Tableau de bord en ligne (6 décembre 2026)

Demande de l'enseignante (courriel du 6 décembre 2026) : le tableau de bord final doit être consultable à distance par un lien URL avant le 27 décembre 2026.

### D-E8-01. Version en ligne sur Streamlit Community Cloud, en mode « fichiers » (sans Neo4j)
- **Décision (Sarra, 06/12/2026) :** l'application est publiée depuis ce dépôt (branche `main`, fichier `app/streamlit_app.py`). En ligne, Neo4j n'est pas lancé : l'application bascule d'elle-même sur les fichiers (`app/commun.py`, `_connexion()`), comme en local quand Docker est arrêté. Le Garage l'écrit (« Neo4j offline: rebuilt from data/kg ») ; les deux graphes Neo4j viennent des exports de Neo4j Browser (`data/neo4j_browser/`).
- **Raisons :** gratuit et sans mot de passe à protéger ; déjà testé (6 pages, 0 erreur) ; Neo4j AuraDB Free demanderait de réécrire le chargement (`LOAD CSV` lit `file:///`, absent d'Aura), de relancer E4 et E5 pour écrire les scénarios de Q5, et risquerait une mise en veille au moment de la correction. La démonstration avec Neo4j en direct reste celle de la soutenance (machine de Sarra).
- **Contrôle (sans Neo4j, fichiers de la machine de Sarra) :** 6 pages, 0 exception, 0 fichier manquant ; contrôles « recalcul = fichiers » verts (Calendar : écart E1.0 de 0,0 point ; Tuning : écart maximal 0,0000 ; Red flag et Briefing : égaux à `resultats/e5/sensibilite_hs_max.csv`) ; gros chiffres inchangés (1 594,1 milles ; 4 semaines ; 5 101 USD ; Harry à 5,0 m : drapeau vert ; Harry à 4,0 m : 18 h à Marseille ; 2005 à 5,0 m : 12 h à Barcelone). Premier démarrage : 57 s et 295 Mo de mémoire. Tests : 221 réussis, 6 sautés.

### D-E8-02. Les fichiers lus par l'application entrent dans `main`
- **Décision (Sarra, 06/12/2026) :** `resultats/` (0,5 Mo, sorties de E1.0 à E5) et `data/weather/grille/` (1,2 Mo, météo ERA5-Ocean des 3 semaines rejouées sur les 386 points de la grille) sont versionnés ; deux règles du `.gitignore` changent. Les 30 ans d'ERA5-Ocean (`data/weather/*.parquet`, `era5_ocean_horaire/`, 77 Mo) restent hors du dépôt : l'application ne les relit pas (elle lit les résultats de E3).
- **Raisons :** un seul endroit à tenir à jour (pas de branche de déploiement à resynchroniser) ; le code QR du poster mène au même dépôt. Plus gros fichier ajouté : 0,4 Mo (GitHub bloque au-delà de 100 Mio). Données d'Open-Meteo sous licence CC BY 4.0 : redistribution permise avec attribution (source D1 de la page Sources).
- **Conséquences :** page Sources mise à jour (ces deux entrées passent à « in the repository » ; `tests/test_sources.py` compte 3 fichiers « not kept » au lieu de 4).

### D-E8-03. Python 3.13 sur le serveur ; limites de la version en ligne
- **Décision :** Python 3.13 choisi dans « Advanced settings » à la création de l'application (même version que la machine de travail, 3.13.9, et que le test ; la version ne se change plus sans supprimer et republier l'application).
- **Limites (à dire) :** l'application s'endort après 12 h sans visite ; le premier visiteur la réveille (bouton « Yes, get this app back up! »), puis le préchauffage refait les calculs (environ 1 min, plus sur le serveur partagé). Pas de Neo4j en direct en ligne. Ressources partagées et gratuites, sans garantie de disponibilité.

### D-E8-04. Poster inchangé ; le lien est dans le README
- **Décision (Sarra, 06/12/2026) :** le poster PDF n'est pas recompilé. L'adresse du tableau de bord est ajoutée en tête du `README.md` : le code QR du poster (vers ce dépôt) mène au tableau de bord en un clic. Le courriel à l'enseignante donne aussi le lien.

### D-E8-05. Les documents de cours ne sont plus cités dans le texte des chapitres
- **Décision (Sarra, 06/12/2026) :** les trois citations de cours dans le texte (Tuning : « duality » et « the maximum flow » ; Briefing : « weighted sum ») sont retirées ; les documents de cours ne figurent plus en bas des chapitres, seulement sur la page Sources. Les slides du cours y sont nommées « RO course slides, ESSAI ».
- **Raisons :** citer l'enseignante dans l'application qu'elle évalue n'apporte rien ; la mention du Briefing était fausse : la somme pondérée n'est pas dans les slides (le poster la classe « hors cours »), elle est retirée des usages des slides.
- **Contrôle :** tests de la page Sources et du tableau de bord ; 6 pages sans erreur.

### D-E8-06. Nom de l'enseignante retiré du dépôt ; vérification de la version en ligne
- **Décision (Sarra, 06/12/2026) :** la ligne « Lecturer » est retirée du `README.md` ; dans `docs/BIBLIOGRAPHIE.md`, la référence C1 devient « Slides du cours de RO, ESSAI ». Plus aucun fichier du dépôt ne nomme l'enseignante (contrôlé par recherche dans tout le dépôt).
- **Raisons :** mêmes raisons que D-E8-05. **Limite :** les anciens commits contiennent encore la ligne du README ; l'historique n'est pas réécrit (pas de « force push » pour si peu).
- **Vérification en ligne (06/12/2026) :** https://sept-jours-endurance.streamlit.app s'ouvre dans une fenêtre privée, sans compte ; 6 pages ; Tuning sans citation de cours ; Red flag, Harry à 4,0 m : RED FLAG, 18 h à Marseille. Après un push qui change le code de l'application, le serveur peut garder l'ancienne version : « Manage app », puis « Reboot app ».

### D-E8-07. Le nom de l'autrice en bas de chaque page
- **Décision (Sarra, 06/12/2026) :** une ligne discrète en bas des 6 pages : « Sarra Ayadi · ESSAI, University of Carthage · Statistical Engineering and Data Analysis, 2nd year · Operations Research project, 2026 » (`app/commun.py`, `credit_auteur` ; appelée par `app/streamlit_app.py` après la page, même si la page s'arrête).
- **Raison :** l'application en ligne est notée et consultée sans la soutenance ; elle n'affichait nulle part le nom de son autrice.
- **Contrôle :** la ligne est le dernier élément de chaque page ; 6 pages sans erreur ; tests du tableau de bord.

### D-E8-08. Code QR du poster vers le tableau de bord en ligne (remplace D-E8-04)
- **Décision (Sarra, 06/12/2026) :** le code QR du poster mène désormais à https://sept-jours-endurance.streamlit.app, et non plus à ce dépôt. Sous les références, le poster donne les deux adresses : « Tableau de bord en ligne : sept-jours-endurance.streamlit.app » et « Code : github.com/SarraAyadi/sept-jours-endurance ». Rien d'autre ne change sur le poster (aucun chiffre, aucun texte). Cette décision remplace D-E8-04 (« poster inchangé »).
- **Raison :** le tableau de bord en ligne est un livrable noté, consulté à distance ; le code QR y mène directement, sans passer par le README.
- **Contrôle :** poster recompilé (2 passes), 0 erreur ; hauteurs des colonnes (811, 816 et 811 mm) et plus petit texte (12 pt) inchangés ; code QR décodé depuis le PDF : https://sept-jours-endurance.streamlit.app ; 4,0 cm de côté, 29 modules de 1,38 mm, décodé dans une simulation de photo prise à environ 1,5 m. Une affiche déjà imprimée garde l'ancien code QR (vers ce dépôt, dont le README mène au tableau de bord).
