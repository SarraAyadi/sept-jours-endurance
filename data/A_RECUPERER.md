# À récupérer à la main (étape E1)

Ces fichiers ne se téléchargent pas par les scripts : ils sont à récupérer à la main. Pour chaque fichier : note la date du jour dans `data/SOURCES.md` (colonne « Date de relevé »).

## 1. World Port Index : prioritaire, avant de lancer `fetch_climate`
- **Lien :** https://msi.nga.mil/Publications/WPI
- **Quoi :** le fichier `UpdatedPub150.csv` (bouton de téléchargement « CSV » de la publication 150).
- **Où le mettre :** `data/raw/UpdatedPub150.csv`.
- **Fait le 18 novembre 2026 :** portail officiel en maintenance ; copie au format officiel récupérée sur un miroir (GitHub) et versionnée dans le dépôt (source et empreinte dans `data/SOURCES.md`, ligne 5). Plus tard : la remplacer par la version du mois quand le portail revient, puis relancer `fetch_ports`.
- **Ensuite :** `python -m src.data.fetch_ports`, puis `python -m src.data.fetch_climate --plan`.
- **À regarder dans la sortie :** les ports « introuvables » et les avertissements « Incohérence » (un port de la boucle déclaré incompatible : la profondeur du quai de commerce n'est pas celle du quai de croisière, voir le point 4).

## 2. EU MRV : consommation réelle du navire (sert en E3)
- **Lien :** https://mrv.emsa.europa.eu/#public/emission-report
- **Quoi :** pour chaque année disponible, le fichier public complet (bouton de téléchargement de la page « Emission report »), puis la ligne **IMO 9760512**.
- **Années :** celles où le Meraviglia a navigué en Europe : 2018, 2019, 2022 (6.0), plus 2023 à 2025 si la ligne existe. Si une année est absente, le navire n'a pas fait escale dans l'Union européenne cette année-là.
- **Colonnes à garder (toutes si possible), au minimum :** consommation totale de carburant (t) ; émissions totales de CO₂ (t) ; CO₂ émis à quai dans les ports de l'Union (t) ; temps passé en mer (h) ; distance parcourue (nm) ou consommation par distance (kg/nm) ; type de vérificateur et période.
- **Où le mettre :** `data/raw/mrv/` (fichiers d'origine, sans les modifier) et la ligne extraite dans `data/raw/mrv/meraviglia_mrv.csv`.

## 3. Fiche navire : recoupement sur une deuxième source
- **Lien :** https://www.vesselfinder.com/vessels/details/9760512
- **Quoi :** jauge brute (GT), longueur, largeur, tirant d'eau déclaré, pavillon, année. Comparer à 6.4 (Wikipédia) et noter tout écart.
- **Capacité :** voir la question posée dans la conversation E1 (5 714 selon MSC, 5 642 selon Wikipédia ; 5 386 n'apparaît dans aucune source trouvée).

## 4. Quais de croisière : profondeur, longueur, alimentation électrique à quai
- **Fait le 18 novembre 2026 (profondeur et longueur) :** les 14 ports sont dans `data/ports_croisiere.csv` (une source officielle par ligne ; règle P/T, décisions D-E1-03 à D-E1-10 de `docs/DECISIONS.md`). `python -m src.data.fetch_ports` l'utilise à la place du quai de commerce du WPI. Résultat : les 14 ports passent le test de profondeur ; 6 sont « compatibles » (Livourne, Barcelone, La Valette, Gênes, Toulon, Tarragone) et 8 « inconnus » faute de longueur maximale publiée (La Goulette, Palerme, Naples, Marseille, Cagliari, Civitavecchia, Valence, Palma).
- **Reste à faire (facultatif) :** (1) confirmer auprès de l'OMMP (Office de la Marine Marchande et des Ports) que « tirant d'eau −9 m / −8,8 m » est un tirant d'eau admissible (D-E1-05) ; (2) longueur maximale des navires pour les 8 ports « inconnus » si un document officiel la publie ; (3) alimentation électrique à quai et nombre de postes (colonnes `shore_power`, `berths_cruise`), pas encore relevés.
- *Consigne d'origine (13 novembre 2026), gardée pour mémoire :*
Le World Port Index donne la profondeur du quai de **commerce**, pas celle du quai de **croisière**. Pour les 6 ports de la boucle (et les substituts retenus en E5), relève sur le site du port : profondeur au poste de croisière (m), longueur du poste (m), nombre de postes, alimentation électrique à quai (oui ou non, depuis quand).
- Marseille : https://www.croisiere-mpct.com et https://www.marseille-port.fr (aussi pour Q-E : nombre de passerelles, surface du terminal, places d'autocars, débit annoncé en passagers par heure si publié).
- Barcelone : https://www.portdebarcelona.cat (terminaux de croisière du quai Adossat).
- Livourne, Naples, Palerme, La Goulette : sites des autorités portuaires, ou fiches des ports sur https://www.medcruise.com.
- **Où le mettre :** colonnes `max_draft_m`, `max_loa_m`, `shore_power`, `berths_cruise` de `data/ports.csv`, avec la source et la date dans `data/SOURCES.md`.

## 5. Épurateur de fumées du Meraviglia : type exact
- **Quoi :** boucle ouverte, fermée ou hybride. MSC annonce des épurateurs hybrides sur ses navires de 2017 à 2021 ; pour le Meraviglia lui-même, la source précise reste à trouver.
- **Où chercher :** rapport de développement durable de MSC Cruises (section flotte) ; https://www.msccruises.com (pages développement durable).
- **Pourquoi :** si l'épurateur est hybride, le navire peut rester en boucle fermée dans les ports qui interdisent la boucle ouverte (liste ICS, `data/SOURCES.md` ligne 17).

## 6. Liste ICS des ports interdisant la boucle ouverte
- **Lien :** https://www.ics-shipping.org/shipping-fact/updated-list-of-ports-and-sea-areas-that-prohibit-discharges-from-open-loop-scrubbers/
- **Quoi :** pour les 14 ports de 6.6.3 : interdiction oui ou non, date. Servira aux nœuds `Regulation` en E2.

## 7. Prix à figer le jour du calcul
- Carburants : https://shipandbunker.com/prices/port/AV-EME (moyennes trimestrielles VLSFO, HSFO, MGO). Noter le trimestre retenu et la date.
- Quota EU ETS : cours du contrat de décembre (presse financière, ou ICE Endex). Noter la valeur et la date.
- Taux de change USD/EUR du même jour (Banque centrale européenne : https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html).

## 8. Météo réelle sur la grille (étape E5c, 16 novembre 2026) : à lancer avant E5 (1ᵉʳ décembre)
> Budget d'appels partagé avec `fetch_climate` (9 000 par 24 h). **Ne jamais lancer `fetch_grid` et `fetch_climate` en même temps. Le jour où tu lances `fetch_climate`, lance `fetch_grid` AVANT lui.**

| Ordre | Commande (PowerShell, racine du dépôt) | Appels | Durée | Quand |
|---|---|---|---|---|
| 1 | `python -m src.data.fetch_grid --harry --plan` | 0 | immédiat | tout de suite (affiche le budget restant) |
| 2 | `python -m src.data.fetch_grid --harry` | 386 | ≈ 10 min | **tout de suite**, avant le `fetch_climate` du jour |
| 3 | `python -m src.weather.real_field --rejeu harry` | 0 | quelques secondes | après 2 : routes, ports fermés F, Q-B |
| 4 | `python -m src.weather.worst_week` | 0 | quelques secondes | **seulement quand `fetch_climate` a fini les 30 ans** |
| 5 | `python -m src.data.fetch_grid --semaine AAAA-MM-JJ` (date affichée par 4) | 386 | ≈ 10 min | après 4 |
| 6 | `python -m src.weather.real_field --rejeu AAAA-MM-JJ` | 0 | quelques secondes | après 5 |

- Si le script s'arrête sur « Budget du jour atteint », relancer la même commande le lendemain : il reprend.
- Sorties : `data/weather/grille/` (non versionné), `resultats/e5c/`.
- À me renvoyer : la sortie de 3 (et de 4), pour préparer E5.

## 9. Semaines sur 14 jours et attente à Barcelone (étape E5d, 17 novembre 2026)
> Depuis E5d, `--semaine` télécharge du jour J−1 au jour J+12 (14 jours, toujours 1 appel par nœud, donc 386 appels). Les semaines déjà téléchargées sur 9 jours (2005-01-13 et 2003-01-30) sont détectées et retéléchargées par la même commande. Budget : 772 appels pour les deux, sous les 9 000 par 24 h (même règle : jamais en même temps que `fetch_climate`).

| Ordre | Commande (PowerShell, racine du dépôt) | Appels | Durée | Quand |
|---|---|---|---|---|
| 1 | `python -m src.data.fetch_grid --semaine 2005-01-13 --plan` | 0 | immédiat | doit afficher 386 requêtes |
| 2 | `python -m src.data.fetch_grid --semaine 2005-01-13` | 386 | ≈ 10 min | après 1 |
| 3 | `python -m src.data.fetch_grid --semaine 2003-01-30` | 386 | ≈ 10 min | après 2 |
| 4 | `python -m src.weather.real_field --rejeu 2005-01-13` puis `--rejeu 2003-01-30` | 0 | quelques secondes | après 3 : attente à Barcelone |
| 5 | `python -m src.models.infeasibility --rejeu 2005-01-13` puis `--rejeu 2003-01-30` | 0 | quelques secondes | Phase I et Farkas après l'attente |
| 6 | `python -m src.models.multiobjective --rejeu 2005-01-13` puis `--rejeu 2003-01-30` | 0 | quelques secondes | plan « attendre à Barcelone » dans M5 |

- Sorties : `resultats/e5d/attente_<date>.csv` (une ligne par heure de départ essayée).
- À me renvoyer : les sorties de 4, 5 et 6.

## 10. Après les quais de croisière (étape E1, fin, 18 novembre 2026) : à relancer sur ta machine
- **Fait le 18 novembre 2026 (Sarra)** : lignes 1 à 5 ; 127 tests ; mêmes décisions ; 27 cellules ; pire semaine inchangée (2005-01-13).
> Le routage a changé (coordonnées du World Port Index, aucun port comme point de passage, accès des ports à 30 %) : les résultats réels de 00.15 et 00.16 (Harry, 2005, 2003) sont à recalculer. **Aucun nouveau téléchargement nécessaire** : la grille a toujours les mêmes 386 nœuds de mer, les fichiers de `data/weather/grille/` restent valables.

| Ordre | Commande (PowerShell, racine du dépôt) | Appels | Durée | Quand |
|---|---|---|---|---|
| 1 | `git pull` puis `python -m pytest -q` | 0 | 1 min | tout de suite : 127 tests doivent passer |
| 2 | `python -m src.weather.real_field --rejeu harry` puis `--rejeu 2005-01-13` puis `--rejeu 2003-01-30` | 0 | quelques secondes | après 1 : attentes à Barcelone recalculées |
| 3 | `python -m src.models.infeasibility --rejeu 2005-01-13` puis `--rejeu 2003-01-30` | 0 | quelques secondes | après 2 |
| 4 | `python -m src.models.multiobjective --rejeu 2005-01-13` puis `--rejeu 2003-01-30` | 0 | quelques secondes | après 3 |
| 5 (si décidé) | `python -m src.data.fetch_climate` puis `python -m src.data.fetch_climate --verifier-e10` puis `python -m src.weather.worst_week` | ≈ 780 | ≈ 10 min | nouvelle cellule (39,5 ; 13,5) de T2 : 30 requêtes ; **jamais en même temps que `fetch_grid`** |

- À me renvoyer : les sorties de 2, 3 et 4 (et de 5 si lancé), pour mettre à jour 00.15 et 00.16.
