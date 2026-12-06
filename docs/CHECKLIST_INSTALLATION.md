# Checklist d'installation : « 7 jours d'endurance »

Cocher chaque ligne dans l'ordre. Sous Windows, utiliser PowerShell ; remplacer `python3` par `py -3.11` hors de l'environnement virtuel.
Les numéros de version exacts peuvent différer : ce qui compte est indiqué dans la colonne « Attendu ».

## A. Python

| ☐ | Commande | Attendu | Si ça échoue |
|---|---|---|---|
| ☐ A1 | `python3 --version` (Windows : `py -3.11 --version`) | `Python 3.11.x` ou plus (3.12, 3.13) | Installer Python 3.11+ depuis python.org (Windows : cocher « Add python.exe to PATH ») |
| ☐ A2 | `python3 -m venv .venv` | aucun message, un dossier `.venv/` apparaît | Linux : `sudo apt install python3-venv` |
| ☐ A3 | `source .venv/bin/activate` (Windows : `.venv\Scripts\Activate.ps1`) | l'invite commence par `(.venv)` | Windows : `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, puis réessayer |
| ☐ A4 | `python -m pip install -r requirements.txt` | se termine par `Successfully installed …` sans ligne `ERROR` | Vérifier que `(.venv)` est actif, puis relancer |
| ☐ A5 | `python -m pip check` | `No broken requirements found.` | Relancer A4 |
| ☐ A6 | `python -c "import pulp; print(pulp.__version__)"` | `3.x.y` (3.2 ou plus, **pas 4**) | `python -m pip install "pulp>=3.2,<4"` |
| ☐ A7 | `python -c "import pulp; print(pulp.HiGHS(msg=False).available())"` | `True` | `python -m pip install highspy` |

## B. Git

| ☐ | Commande | Attendu | Si ça échoue |
|---|---|---|---|
| ☐ B1 | `git --version` | `git version 2.x` | Installer depuis git-scm.com |
| ☐ B2 | `git config user.name` puis `git config user.email` | ton nom, puis ton adresse | `git config --global user.name "Prénom Nom"` (idem pour `user.email`) |
| ☐ B3 | `git status` (dans le dossier du dépôt) | `On branch main` (ou `Sur la branche main`) | Le dossier n'est pas un dépôt : `git init -b main` |
| ☐ B4 | `git check-ignore .env` | affiche `.env` | Le fichier `.gitignore` manque : le copier à la racine |
| ☐ B5 | `git remote -v` | deux lignes `origin https://github.com/…` | `git remote add origin https://github.com/<compte>/sept-jours-endurance.git` |

**Point de sécurité (B4) :** le fichier `.env` contient le mot de passe. Il ne doit jamais apparaître dans `git status` comme fichier à ajouter.

## C. Docker

| ☐ | Commande | Attendu | Si ça échoue |
|---|---|---|---|
| ☐ C1 | `docker --version` | `Docker version 2x.x` | Installer Docker Desktop |
| ☐ C2 | `docker compose version` | `Docker Compose version v2.x` ou plus | Mettre à jour Docker Desktop (ne pas utiliser l'ancien `docker-compose` avec tiret) |
| ☐ C3 | `docker run --rm hello-world` | un message contenant `Hello from Docker!` | `Cannot connect to the Docker daemon` : lancer Docker Desktop et attendre qu'il soit prêt |

## D. Neo4j (dans Docker)

| ☐ | Commande | Attendu | Si ça échoue |
|---|---|---|---|
| ☐ D1 | `cp .env.example .env` (Windows : `copy .env.example .env`), puis modifier le mot de passe | fichier `.env` présent, mot de passe de 8 caractères ou plus | — |
| ☐ D2 | `docker compose config --quiet` | aucun message | `required variable NEO4J_PASSWORD is missing` : le `.env` manque ou est mal nommé (pas `.env.txt`) |
| ☐ D3 | `docker compose up -d` | `Container neo4j-endurance Started` (le premier lancement télécharge l'image, environ 600 Mo) | `port is already allocated` : un autre Neo4j tourne (Neo4j Desktop ?), l'arrêter |
| ☐ D4 | `docker compose ps` (après environ 30 s) | colonne STATUS : `Up … (healthy)` | `(unhealthy)` ou `Restarting` : voir D5 |
| ☐ D5 | `docker compose logs neo4j --tail 20` | une ligne contenant `Started.` | Mot de passe trop court, ou mémoire insuffisante : lire la dernière erreur |
| ☐ D6 | Ouvrir http://localhost:7474 dans le navigateur | page de connexion de Neo4j Browser | Vérifier D4 |
| ☐ D7 | Se connecter (utilisateur `neo4j`, mot de passe du `.env`), puis taper `RETURN 1` | un tableau avec la valeur `1` | Si tu as changé le mot de passe après le premier lancement : `docker compose down -v`, puis D3 |
| ☐ D8 | `docker compose exec neo4j ls /import` | `SOURCES.md  raw  weather` (le contenu de `data/`) | Le dossier `data/` n'est pas monté : lancer la commande depuis la racine du dépôt |

**Attention (D7) :** Neo4j enregistre le mot de passe au premier démarrage. Changer ensuite le `.env` ne suffit pas : il faut effacer la base avec `docker compose down -v` (sans danger tant qu'aucune donnée n'est chargée).

## E. Contrôle global du projet

| ☐ | Commande | Attendu |
|---|---|---|
| ☐ E1 | `python scripts/verifier_installation.py` | `=== 19/19 tests réussis ===` |

Ce script contrôle : la version de Python ; les 13 paquets ; PuLP en 3.x ; le solveur HiGHS sur le TD Q10 (z* = 90, y* = (1 ; 2)) ; Dijkstra avec NetworkX sur le graphe du cours (A–B–E–F = 30) ; la connexion à Neo4j 5 ; la lecture de `data/SOURCES.md` par `LOAD CSV`.
Sans Neo4j démarré : `python scripts/verifier_installation.py --sans-neo4j` doit afficher `17/17`.
