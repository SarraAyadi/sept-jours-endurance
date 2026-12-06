# Figures des graphes Neo4j (rapport, poster et soutenance)

Ces scripts redessinent les deux graphes Neo4j **à partir de l'export CSV de Neo4j Browser**, sans rien ajouter (D-E6-32). Ils servent au poster ; l'application, elle, dessine les mêmes graphes en direct.

| Figure | Script | Export (dans `data/neo4j_browser/`) | Requête de Neo4j Browser |
|---|---|---|---|
| 1. Le sous-graphe de la boucle, expliqué | `figure_neo4j.py` | `graphe_boucle_2026-11-24.csv` | cadre « Cypher » du Garage (`app/graphe_kg.REQUETE_BROWSER`) |
| 1 bis. La boucle, allure Neo4j Browser (clair, sombre) | `figure_neo4j_browser.py` | idem | idem |
| 2. Le graphe des décisions, expliqué | `figure_neo4j_decisions.py` | `graphe_decisions_2026-11-27.csv` | `MATCH p=(sc:Scenario)-[:TRIGGERED_BY\|EVALUATES]->(n) RETURN p` |
| 2 bis. Les décisions, allure Neo4j Browser (clair, sombre) | `figure_neo4j_decisions_browser.py` | idem | idem |

`lecture_decisions.py` lit l'export du graphe des décisions (utilisé par les deux scripts de la figure 2).

## Refaire les figures (PowerShell, racine du dépôt, environnement activé)

```powershell
python outils/figures/figure_neo4j.py data/neo4j_browser/graphe_boucle_2026-11-24.csv neo4j_boucle_explique.png
python outils/figures/figure_neo4j_browser.py data/neo4j_browser/graphe_boucle_2026-11-24.csv neo4j_browser_clair.png
python outils/figures/figure_neo4j_browser.py data/neo4j_browser/graphe_boucle_2026-11-24.csv neo4j_browser_sombre.png sombre
python outils/figures/figure_neo4j_decisions.py data/neo4j_browser/graphe_decisions_2026-11-27.csv neo4j_decisions_explique.png
python outils/figures/figure_neo4j_decisions_browser.py data/neo4j_browser/graphe_decisions_2026-11-27.csv neo4j_decisions_browser_clair.png
python outils/figures/figure_neo4j_decisions_browser.py data/neo4j_browser/graphe_decisions_2026-11-27.csv neo4j_decisions_browser_sombre.png sombre
```

Chaque script écrit d'abord le **SVG** (s'ouvre dans un navigateur), puis le **PNG** si `playwright` et Chromium sont installés (`pip install playwright` puis `playwright install chromium`) ; sinon il le dit et s'arrête là.

## Nouvel export

Dans Neo4j Browser : coller la requête, puis le bouton de téléchargement du résultat, « Export CSV ». Ranger le fichier dans `data/neo4j_browser/` avec sa date, et relancer la commande.

Les figures sont des **redessins** de l'export, pas des captures d'écran : la preuve « c'est bien Neo4j » est la démonstration en direct (« Read live from Neo4j ») ou une capture réelle de Neo4j Browser.
