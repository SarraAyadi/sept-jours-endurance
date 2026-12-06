# 7 Days of Endurance: When Climate Drives the Cruise

Operations Research (OR) project, ESSAI (École Supérieure de la Statistique et de l'Analyse de l'Information, Higher School of Statistics and Information Analysis), University of Carthage.
Lecturer: Dr Ines Abdeljaoued-Tej. Individual project. Submission and defence: 7 December 2026.

**Online dashboard: https://sept-jours-endurance.streamlit.app** (5 chapters and a Sources page).
The online version reads the result files of this repository; the live Neo4j graph runs only on the local machine (Docker), so the two Neo4j graphs are shown from their Neo4j Browser exports (D-E8-01).
After 12 hours without a visit, the app goes to sleep: click "Yes, get this app back up!" and wait about one minute while it warms up.

## The idea

A decision-support tool for the **MSC Meraviglia** on its real summer 2026 loop from **La Goulette** (Palermo, Naples, Livorno, Marseille, Barcelona, one day at sea, return; departures every Thursday from 4 June to 8 October 2026).
Thirty years of real wave data (ERA5-Ocean reanalysis from the European Centre for Medium-Range Weather Forecasts, ECMWF, 1996 to 2025, all year round) feed the OR models.
The data is structured in a **Neo4j** knowledge graph and presented in a **Streamlit** dashboard designed as the pit wall of an endurance race.

All times are in Coordinated Universal Time (UTC).

## The three acts and their questions

| Act | Question | Method | Course chapter |
|---|---|---|---|
| **1. Prepare** | **Q-A.** Which weeks of the year are navigable, leg by leg? Is the real season (4 June to 15 October) well placed? | P(Hs > 2.5 m), median, 90th percentile per leg and per week over 30 years; confidence intervals by resampling the years; 52-week calendar (Hs: significant wave height) | Statistics |
| **2. Tune** | **Q-C.** Is the published schedule the right one? What is one hour more or less worth at each port of call? | Linear Programming (LP) audit of the schedule; fuel linearised by tangents; **dual variables = value of one hour per port of call** | Part 1: LP, simplex, duality, sensitivity |
| | **Q-E.** Pit stop: minimum time to disembark and re-embark in Marseille, and where is the bottleneck? | Maximum flow and minimum cut (Ford-Fulkerson), same problem as an LP; result fed into Q-C | Part 2: flows; Part 1: duality |
| **3. React** | **Q-B.** A port closes: which calls to keep, skip or replace, and in what order? | Integer Linear Programming (ILP) with Big M, compatible substitutes; checked by Depth-First Search (DFS) | Part 1: ILP, Big M; Part 2: graph traversal |
| | **Q-D.** Red flag: today's weather turns bad, which way to go? | Dijkstra on a maritime grid weighted by real weather; replay of Storm Harry (16 to 23 January 2026) and of the worst week in 30 years | Part 2: shortest path |

Multi-objective: normalised weighted sum of fuel, duration and comfort, with 4 sets of weights; emissions proportional to fuel; safety as a hard constraint (maximum Hs).

## Progress

| Step | Content | Status |
|---|---|---|
| E0 | Scoping, repository, installation (19/19 on Windows) | Done |
| E1.0 | Climate signal test: Q-A confirmed over 52 weeks | Done |
| E1 | Real data: 30 years of ERA5-Ocean (27 cells), World Port Index, cruise berths of the 14 ports, schedule in UTC | Done |
| E4a | Models for Q-E (Marseille flow) and Q-C (schedule audit LP, duals) on provisional data (H); 16 tests | Done |
| E5a | Models for Q-B (ILP for port-call selection, Big M, depth-first search check) and Q-D (Dijkstra on a 0.5° maritime grid) on provisional data (H); 27 tests | Done |
| E5b | Infeasible schedule: hand-written Phase I and Farkas certificate (`infeasibility.py`), toy example solved by hand (`docs/annexe_phase1_farkas.md`); multi-objective M5: choice between candidate plans (`multiobjective.py`); provisional data (H); 37 tests | Done |
| E5c | Real weather on the grid (`fetch_grid.py`, `worst_week.py`, `real_field.py`), plugged into E5b; 21 tests | Done |
| E5d | Return to La Goulette impossible: wait in Barcelona until the first safe window (repeated Dijkstra), Phase I on the arrival, "wait in Barcelona" plan in M5; 14-day week; never a value outside the period; 12 tests | Done |
| E2 | Neo4j graph, queries Q1 to Q5, regulatory alert (103/103 checks) | Done |
| E3 | Climate calendar (Q-A): `src/climate.py`, 52 weeks × 6 legs, intervals by resampling the years, black-and-white heatmap, threshold sensitivity; 16 tests | Done |
| E4, E5 | Models rerun on real data (Neo4j graph); Harry replay compared with real decisions; fuel calibrated on EU MRV | Done |
| E6 | "Pit wall" dashboard, 5 pages (`app/`), demo in under 2 minutes with no external network (`docs/DEMONSTRATION.md`); 12 tests | Done |
| E7 | A0 poster (replaces the written report) and defence, 7 December 2026 | Poster done |
| E8 | Dashboard online on Streamlit Community Cloud; result files and the grid weather of the 3 replayed weeks versioned (D-E8-01 to D-E8-05) | Done |

## Project structure

Items marked (E7) will be created at the corresponding step. File and folder names are kept in French, as in the code.

```
sept-jours-endurance/
├── README.md
├── requirements.txt
├── docker-compose.yml           # Neo4j 5, ports 7474 and 7687, data/ mounted on /import
├── .env.example                 # template for .env (Neo4j password), to copy
├── .gitignore
├── config.yaml                  # (E4a) single parameter file; every (H) value is justified and sourced there
├── pytest.ini
├── data/                        # mounted in Neo4j: LOAD CSV reads 'file:///ports.csv'
│   ├── SOURCES.md               # source and date of each dataset
│   ├── A_RECUPERER.md           # data to download by hand (WPI, EU MRV, berths…)
│   ├── horaire_publie_local.csv # published schedule, local times
│   ├── horaire_publie_utc.csv   # same schedule in UTC (19 departures)
│   ├── troncons_horaire_utc.csv # 6 legs: departure, arrival, duration in UTC
│   ├── legs_searoute.csv        # searoute sea distances (Eurostat MARNET network)
│   ├── ports.csv                # produced by fetch_ports (World Port Index)
│   ├── waypoints.csv            # (E5a) 0.5° maritime grid: sea nodes and ports
│   ├── waypoints_next.csv       # (E5a) grid edges (distance, cells crossed)
│   ├── kg/                      # (E2) ship, sourced rules, weather and regulatory zones (genere/: not versioned)
│   ├── raw/                     # raw downloads (not versioned)
│   ├── cache/                   # Open-Meteo request cache (not versioned)
│   └── weather/                 # ERA5-Ocean as .parquet (not versioned)
├── src/
│   ├── data/                    # (E1) data preparation
│   │   ├── reference.py         # ports, legs, shared constants
│   │   ├── fetch_climate.py     # ERA5-Ocean download (Open-Meteo)
│   │   ├── fetch_grid.py        # ERA5-Ocean on the 386 grid nodes (E5c)
│   │   ├── fetch_ports.py       # extraction of the 14 ports from the World Port Index, query Q1 in Python
│   │   └── horaire_utc.py       # published schedule converted to UTC
│   ├── config.py                                            # (E4a) reads config.yaml, lists the (H) assumptions
│   ├── kg/          client.py                               # (E2) Neo4j connection, reads .cypher files
│   │                preparation.py                          # (E2) CSVs ready for LOAD CSV (data/kg/genere/)
│   │                chargeur.py                             # (E2) end-to-end graph construction
│   │                requetes.py                             # (E2) Q1 to Q5, regulatory alert, from Python
│   ├── climate.py                                           # (E3) Q-A: climate calendar, heatmap, E1.0 check
│   ├── models/      fuel.py                                 # (E4a) consumption F(t, Hs); provisional parameters, calibrated on EU MRV in E3
│   │                berthing.py                             # (E4a) Q-E: maximum flow, minimum cut
│   │                schedule_audit.py                       # (E4a) Q-C: schedule audit LP, duals
│   │                call_selection.py                       # (E5a) Q-B: ILP, Big M, DFS check
│   │                routing.py                              # (E5a) Q-D: Dijkstra on maritime grid
│   │                infeasibility.py                        # (E5b) Phase I, Farkas certificate
│   │                multiobjective.py                       # (E5b) M5: payoff table, weighted sum
│   │                reglages.py                             # (E4) Q-E and Q-C on the graph, two variants
│   │                reagir.py                               # (E5) real replays, Hs_max, real decisions, Q5
│   │                calibration_mrv.py                      # (E4) F_hotel and k from EU MRV reports
│   ├── weather/                                             # (empty: replaced by src/data/)
├── neo4j/                       # (E2) 01_schema.cypher, 02_load.cypher, 03_queries.cypher
├── .streamlit/config.toml       # (E6) Streamlit settings: no external connection
├── app/                         # (E6) "pit wall" dashboard
│   ├── streamlit_app.py         # entry point: navigation, warm-up
│   ├── commun.py                # style, reading results and the graph, French number format
│   ├── calculs.py               # fast recalculations (call src/models, nothing new)
│   ├── graphiques.py            # black-and-white charts and maps (Plotly, no downloaded basemap)
│   ├── prechauffage.py          # everything slow, done at startup
│   └── vues/   1_Garage.py  2_Calendrier.py  3_Reglages.py  4_Drapeau_rouge.py  5_Briefing.py
├── tests/                       # unit tests (pytest)
├── scripts/
│   ├── verifier_installation.py # installation check
│   ├── verifier_graphe.py       # (E2) checks Neo4j queries against hand-computed results
│   └── test_signal_climat.py    # E1.0: climate signal test (outputs in resultats/)
├── notebooks/                   # explorations
├── docs/
│   └── CHECKLIST_INSTALLATION.md
└── report/                      # (E7) LaTeX report and figures
```

Out of scope (future work in the report): Mistral wind in Marseille, Barcelona tourist tax and Pelagos Sanctuary (present in the graph as simple warnings only, D-E2-08), port congestion; real-time AIS (Automatic Identification System); time-expanded graph; full ε-constraint method; rule-based briefing assistant (former step E6b, removed, D-E1-18).

## Requirements

| Tool | Version | Role |
|---|---|---|
| Python | 3.11 or later | models, statistics, dashboard |
| Docker Desktop (or Docker Engine) with Docker Compose | Compose v2 | runs Neo4j 5 without installing it |
| Git | recent | GitHub repository |
| Web browser | recent | Neo4j Browser and Streamlit |

About 2 GB of disk space for the Neo4j image and the Python environment, plus about 70 MB for the ERA5-Ocean cache.

## Installation

Run these commands from the repository folder.

**1. Get the repository**
```bash
git clone https://github.com/SarraAyadi/sept-jours-endurance.git
cd sept-jours-endurance
```

**2. Python environment**
```bash
# Windows (PowerShell)
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
```
then, in both cases:
```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

**3. Neo4j password**
```bash
copy .env.example .env      # macOS / Linux: cp .env.example .env
```
Open `.env` and replace `changer-ce-mot-de-passe` (at least 8 characters).

**4. Start Neo4j**
```bash
docker compose up -d
docker compose ps           # wait for the "healthy" status (about 30 s)
```

**5. Check**
```bash
python scripts/verifier_installation.py
```
Expected output: `=== 19/19 tests réussis ===` ("19/19 tests passed"; `17/17` with `--sans-neo4j`). Details of the checks are in `docs/CHECKLIST_INSTALLATION.md`.

## Running

| Action | Command |
|---|---|
| Start Neo4j | `docker compose up -d` |
| Open Neo4j Browser | http://localhost:7474 (user `neo4j`, password from `.env`) |
| Tests | `python -m pytest` |
| Neo4j graph: build (E2) | `python -m src.kg.chargeur` (after `docker compose up -d`) |
| Neo4j graph: check the queries (E2) | `python scripts/verifier_graphe.py` (`--charger` to rebuild first) |
| Q-A: climate calendar, heatmap, E1.0 check (E3) | `python -m src.climate` (outputs in `resultats/e3/`) |
| Q-E: Marseille flow (E4a) | `python -m src.models.berthing` |
| Q-C: schedule audit and duals (E4a) | `python -m src.models.schedule_audit` |
| Q-B: port-call selection when a port closes (E5a) | `python -m src.models.call_selection` |
| Q-D: weather routing with Dijkstra (E5a) | `python -m src.models.routing` |
| Infeasible schedule: Phase I and Farkas certificate (E5b) | `python -m src.models.infeasibility` |
| M5: multi-objective choice between candidate plans (E5b) | `python -m src.models.multiobjective` |
| E4: Q-E then Q-C on the graph, two variants side by side | `python -m src.models.reglages` (Neo4j running; outputs in `resultats/e4/`) |
| E5: real replays, sensitivity to Hs_max, real decisions, Q5 | `python -m src.models.reagir` (Neo4j running; outputs in `resultats/e5/`) |
| E5: waiting time depending on how the weather is read (modes, margins) | `python -m src.models.reagir --sensibilite-lecture` (no Neo4j needed) |
| Calibration of F_hotel and k on EU MRV | `python -m src.models.calibration_mrv --fichier <THETIS-MRV report .xlsx>` (does not modify `config.yaml`) |
| Rebuild the maritime grid (after `fetch_ports`) | `python -m pip install global-land-mask`, then `python -m src.models.routing --grille` |
| List of (H) assumptions | `python -m src.config` |
| Dashboard (E6) | `streamlit run app/streamlit_app.py`, then http://localhost:8501 (Neo4j running if possible; walkthrough and backup screenshots: `docs/DEMONSTRATION.md`) |
| Stop Neo4j (database is kept) | `docker compose down` |
| Delete everything, database included | `docker compose down -v` |

## Real data (step E1)

Order to follow (details and links in `data/A_RECUPERER.md`):

| Step | Command | Output |
|---|---|---|
| 1. Download the World Port Index by hand | into `data/raw/UpdatedPub150.csv` | — |
| 2. Extract the 14 ports | `python -m src.data.fetch_ports` | `data/ports.csv`, `data/ports_q1_apercu.csv` |
| 3. Plan the download | `python -m src.data.fetch_climate --plan` | routes, 26 ERA5 cells, number of requests |
| 4. Download ERA5-Ocean (once a day, 3 days) | `python -m src.data.fetch_climate` | `data/weather/*.parquet` |
| 5. Storm Harry | `python -m src.data.fetch_climate --harry` | hourly Hs from 14 to 25 January 2026 |
| 6. Cross-check with E1.0 | `python -m src.data.fetch_climate --verifier-e10` | expected gap ≤ 0.1 point |
| 7. Real weather on the grid (E5c) | `python -m src.data.fetch_grid --harry` then `python -m src.weather.real_field --rejeu harry` | 386 calls, ≈ 10 min; run BEFORE `fetch_climate` that day (`data/A_RECUPERER.md`, item 8) |
| 8. Worst week in 30 years (E5c) | `python -m src.weather.worst_week` then `python -m src.data.fetch_grid --semaine YYYY-MM-DD` | after the 30-year download is complete; 14 days since E5d (386 calls) |
| 9. Waiting in Barcelona (E5d) | `python -m src.weather.real_field --rejeu YYYY-MM-DD`, then `python -m src.models.infeasibility --rejeu YYYY-MM-DD` | `data/A_RECUPERER.md`, item 9 |
| Schedule in UTC (already done) | `python -m src.data.horaire_utc` | `data/horaire_publie_utc.csv`, `data/troncons_horaire_utc.csv` |

The ERA5-Ocean script respects Open-Meteo's free-tier limits (10,000 calls per day): it stops by itself when the daily budget is reached and resumes where it left off.

## Technical notes

- **PuLP is pinned to version 3.x** (`pulp>=3.2,<4`): version 4 changed its interface.
- **Sign of dual variables with HiGHS**: PuLP returns duals in the minimisation convention, even for a maximisation problem. For a max, the course's shadow price is `-constraint.pi` (checked on TD Q10: `pi = (-1, -2)`, y* = (1; 2)). For a minimisation problem (Q-C), nothing changes.
- **ERA5-Ocean via Open-Meteo**: always set `models=era5_ocean` (otherwise the API uses forecast models) and `timezone=GMT`.
- Every modelled value is marked **(H)** in `config.yaml` and in the report, with its justification.

## Main sources

Ship: Wikipedia, MSC and VesselFinder (IMO 9760512). Itinerary: allAfrica / La Presse (April 2026), CruiseMapper. Weather: Open-Meteo Marine API (ERA5-Ocean reanalysis). Ports: World Port Index (NGA, National Geospatial-Intelligence Agency). Distances: `searoute` (Eurostat MARNET network). Fuel consumption: EMSA (European Maritime Safety Agency), THETIS-MRV. Prices: Ship & Bunker. Full list in `data/SOURCES.md`.
