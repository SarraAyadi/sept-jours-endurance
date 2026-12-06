# Démonstration du tableau de bord (soutenance du 7 décembre 2026)

> Tableau de bord « mur des stands » : 5 pages, 5 chapitres d'une histoire (`app/`). Écran en anglais, soutenance en français (D-E6-10). Démonstration en direct, **moins de 2 minutes**, **sans réseau extérieur**. Captures d'écran de secours en fin de fichier. Toutes les heures sont en UTC.

## 1. Avant la soutenance

**La veille** (remplit le cache sur le disque : le premier démarrage prend environ 30 s à 1 min) :

```powershell
cd $HOME\projets\sept-jours-endurance; .venv\Scripts\Activate.ps1
docker compose up -d
streamlit run app/streamlit_app.py
```

Ouvrir http://localhost:8501, attendre la fin du préchauffage (« Warming up… »), parcourir les 5 chapitres avec « Next », puis fermer (Ctrl+C dans PowerShell).

**Cinq minutes avant** : mêmes commandes. Le démarrage prend alors quelques secondes. Vérifier dans le cartouche, en haut à droite : « graph ● connected ». Navigateur en plein écran (F11), zoom à 90 % si besoin.

Docker Desktop est installé dans le dossier utilisateur : `Start-Process "$Env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe"`, puis attendre que `docker info` réponde avant `docker compose up -d`.

Si Neo4j ne démarre pas : le tableau de bord marche quand même (il lit les fichiers) ; seules les traces du graphe (Q5, `TRACE_SCENARIO`) et les alertes du Garage sont masquées. Le dire en une phrase.

## 2. Parcours chronométré (environ 1 min 50)

On passe d'un chapitre à l'autre en cliquant un port de la route du voyage, en haut, ou le lien « Next chapter » en bas : le navire MSC MERAVIGLIA navigue du port quitté au nouveau. Il n'y a plus de colonne de gauche. Chaque chapitre : on lit le titre, on montre le gros chiffre et un visuel, puis « Next ». On ne lit pas les chiffres : on raconte le cas. La bande « How the tool thinks » sous le bandeau montre quelle boîte de la chaîne travaille ; la carte « The puzzle » (en bas de page) répond à la question « quel est le problème posé ? » (variables, objectif, contraintes).

| Temps | Chapitre | Geste | Phrase (en français) |
|---|---|---|---|
| 0:00 | 1 · Garage (page d'ouverture) | Lire le prologue, puis laisser le petit navire faire un bout de boucle | « Le navire, sa vraie boucle au départ de La Goulette, ses vraies heures. » |
| 0:10 | 1 · Garage | Descendre sur « How the tool thinks » | « Sept petits problèmes en chaîne : ce que trouve l'un devient une donnée ou une règle du suivant. » |
| 0:15 | 2 · Calendar | Glisser le curseur de la semaine 41 vers l'été, regarder la carte changer | « Sur 30 ans, la mer dit : commencer en mai, pas en juin. La saison réelle est décalée d'environ 4 semaines. » |
| 0:35 | 3 · Tuning | Le gros chiffre, puis les barres (Palerme, Marseille) | « L'horaire est déjà rapide. Ce qui coûte, c'est le temps à quai : c'est la variable duale. » |
| 0:45 | 3 · Tuning | Le réseau de Marseille (trait rouge) | « Le flot maximal donne l'escale minimale ; le goulot, ce sont les 2 passerelles. » |
| 0:55 | 4 · Red flag | Harry, limite 5.0 m (GREEN FLAG) | « Tempête Harry : la mer est forte, mais tous les ports restent ouverts. » |
| 1:05 | 4 · Red flag | Bouton 4.0 m : RED FLAG, carte du retour, jauge | « Avec une limite plus prudente, Barcelone ferme : on la saute, et on attend une fenêtre sûre à Marseille. » |
| 1:20 | 4 · Red flag | La petite ligne « Real ships » | « Comparé aux vraies décisions des compagnies : 3 sur 4. Je le montre tel quel. » |
| 1:30 | 4 · Red flag | Bouton « Worst week · Jan 2005 », 5.0 m | « La pire semaine des 30 ans : le retour est impossible, on attend à Barcelone. » |
| 1:40 | 5 · Briefing | Les cartes des plans (UNSAFE, CHOSEN) et le vote | « Quand il ne reste qu'un plan sûr, les poids ne choisissent plus rien : la sécurité a déjà décidé. » |

Chaque page s'affiche en moins d'une seconde après le préchauffage. La situation choisie en page 4 est reprise en page 5 (D-E6-06, D-E6-17).

**Si le jury demande le graphe (D-E6-25)** : il est dans « Details », en tête du bloc.
- Garage, « What the graph knows » : « Sea view » puis « Graph view » ; cliquer le nœud Marseille. Phrase : « Les mêmes données, lues en direct dans Neo4j. La boucle est un cycle orienté de 6 ports ; Marseille a un degré entrant de 2. Le golfe du Lion est partagé par ses deux tronçons : une tempête là-bas en touche deux d'affilée. » Les observations calculées suivent (« What we noticed in the graph »).
- Red flag, « The storm cuts the graph » : le film démarre à l'ouverture (ou Play). Phrase : « La mer comme un graphe : la tempête ferme des arêtes. À l'heure prévue, La Goulette n'est pas dans la composante connexe du navire : aucun chemin, Dijkstra n'a rien à chercher. 18 h plus tard, le graphe se reconnecte : c'est l'heure du départ. »

**Si le jury pose une question sur une hypothèse (page Tuning)** : les boutons en haut de la page (fenêtre ± h, part des passagers à terre). Le gros chiffre, sa phrase, le graphique et la durée de Marseille changent ; une ligne « Scenario » rappelle que ce ne sont plus les chiffres du rapport ; « ↺ Back to the report » les remet. Phrase utile : « Une escale ne raccourcit que si le navire part plus tôt ou arrive plus tard ; selon le réglage, c'est la durée minimale ou l'heure publiée qui la retient. » Le détail (tableaux, duals, Phase I, Farkas, trace Neo4j, hypothèses, sources) est dans le bloc « Details » en bas de chaque page.

## 3. Captures d'écran de secours (à refaire en E7, sur la machine de Sarra, Neo4j lancé)

Chaque adresse redonne toujours la même vue (D-E6-06). Capture avec Win+Maj+S, en plein écran, enregistrée dans `report/figures/secours/` sous le nom indiqué. Attendre 2 secondes que les chiffres aient fini de défiler ; pour le Garage, attendre que le navire soit en mer.

| # | Adresse | Ce qu'on doit voir | Fichier |
|---|---|---|---|
| 1 | http://localhost:8501/ | Titre, 1,594.1 nm, navire et carte de la boucle | `p1_garage.png` |
| 2 | http://localhost:8501/calendar | « 4 weeks », carte de chaleur et carte de la semaine 41 | `p2_calendar.png` |
| 3 | http://localhost:8501/tuning | « $5,101 », barres des escales, réseau de Marseille | `p3_tuning.png` |
| 3 bis | http://localhost:8501/tuning?terre=0.9 | « $8,581 », toutes les escales retenues par la fenêtre | `p3_tuning_90.png` |
| 4 | http://localhost:8501/red-flag?rejeu=harry&hs=5.0 | GREEN FLAG, « 0 h », jauge sous la limite | `p4_harry_5m.png` |
| 5 | http://localhost:8501/red-flag?rejeu=harry&hs=4.0 | RED FLAG, « 18 h » à Marseille, carte du retour | `p4_harry_4m.png` |
| 6 | http://localhost:8501/red-flag?rejeu=2005-01-13&hs=5.0 | RED FLAG, attente à Barcelone | `p4_pire_semaine.png` |
| 7 | http://localhost:8501/briefing?rejeu=harry&hs=5.0 | Plusieurs plans sûrs, vote des 4 priorités | `p5_briefing_harry.png` |
| 8 | http://localhost:8501/briefing?rejeu=2005-01-13&hs=5.0 | « 1 safe plan », Wait in Barcelona CHOSEN | `p5_briefing_2005.png` |
| 9 | http://localhost:8501/briefing?rejeu=harry&hs=4.0 | « 0 safe plans » : l'outil ne recommande rien | `p5_briefing_harry_4m.png` |
| 10 | http://localhost:8501/red-flag?rejeu=harry&hs=5.0, bloc « Details » ouvert | Tableau des 4 décisions réelles (MSC, Silversea) | `p4_precedent_reel.png` |
| 1 bis | http://localhost:8501/, « Details » ouvert, « What the graph knows », « Graph view », nœud Marseille cliqué | Le cycle en anneau, Marseille et ses voisins T4, T5 ; « in-degree 2 » | `p1_graphe.png` |
| 5 bis | http://localhost:8501/red-flag?rejeu=harry&hs=4.0, « Details » ouvert, « The storm cuts the graph », curseur au début puis à la fin | La coupe rouge autour de Marseille ; puis la route magenta, « waited 18 h » | `p4_coupe_debut.png`, `p4_coupe_fin.png` |
| 11 bis | http://localhost:7474 (Neo4j Browser), les 3 lignes ci-dessous l'une après l'autre | Le navire, sa route, les 6 tronçons, les ports et les zones de mer | `neo4j_boucle.png` |
| 11 | http://localhost:7474 (Neo4j Browser) : `MATCH p=(s:Scenario {id:'E5_harry_hs4.0'})-[:TRIGGERED_BY]->() RETURN p` | Le scénario et ses 10 déclencheurs | `neo4j_trace_harry_4m.png` |

Requêtes de la capture 11 bis (Neo4j Browser, une ligne à la fois) :

```
:param ship => 'IMO9760512'
:param route => 'BOUCLE_LGN_2026'
MATCH p=(:Ship {id:$ship})-[:ASSIGNED_TO]->(:Route {id:$route})-[:HAS_LEG]->(l:Leg)-[:DEPARTS_FROM|ARRIVES_AT|CROSSES]->(x) WHERE NOT x:Regulation AND (NOT x:WeatherZone OR x.scenario = 'reference') RETURN p
```

## 4. Si quelque chose ne marche pas

| Problème | Réponse |
|---|---|
| Cadre « MISSING FILE » | Relancer la commande indiquée dans le cadre (sorties de E3 à E5) |
| « graph ○ offline » dans le cartouche | `docker compose up -d`, attendre « healthy » (`docker compose ps`), puis recharger la page (F5) |
| Cadre « MISMATCH » | Les résultats ont changé depuis E5 : relancer `python -m src.models.reagir` |
| Les vagues ou le navire ne bougent pas | Windows a l'option « réduire les animations » : les valeurs finales sont affichées, rien n'est faux. Paramètres > Accessibilité > Effets visuels > Effets d'animation |
| Rien ne s'affiche | Passer aux captures de secours |
