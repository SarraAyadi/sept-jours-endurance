"""Registre des sources du tableau de bord (D-E6-31) : articles, données, documents officiels, presse, cours.

Une seule liste, reprise de docs/BIBLIOGRAPHIE.md et de data/SOURCES.md (mêmes identifiants : A = article,
D = donnée (numéro de ligne de data/SOURCES.md), P = document officiel d'un port, R = règle ou presse sur
une règle, H = tempête Harry, M = déclarations EU MRV, C = cours, O = outil). Rien n'est inventé : chaque
entrée dit ce qu'on en a repris et sur quelle page. La page « Sources » (annexe) affiche tout ; chaque
chapitre affiche ses propres sources en bas de page ; commun.cite() met une citation cliquable dans un texte.
Textes à l'écran en anglais (D-E6-10).
"""
from __future__ import annotations

# Sections de la page « Sources », dans l'ordre d'affichage : (clé, titre, phrase d'introduction)
SECTIONS = [
    ("articles", "Scientific articles",
     "Papers from the course's reading list: what we took from each, and where it shows in the tool."),
    ("donnees", "Data",
     "Where every number comes from: waves, routes, ports, the ship, the timetable, fuel and prices."),
    ("ports", "Port authorities: cruise berths",
     "Official documents for the depth and length of the cruise berths of the 14 ports (step E1)."),
    ("regles", "Rules, regulations and press about them",
     "The Regulation nodes of the graph: emission areas, carbon market, the protected sea area, the Barcelona tax."),
    ("harry", "Storm Harry: what really happened",
     "The storm of January 2026 and the real decisions of the cruise lines, compared with the tool on page 4."),
    ("cours", "Course material",
     "The operations research course (ESSAI): every model of the tool is tied to one of its chapters."),
    ("outils", "Software",
     "The open-source tools that run the models, the graph and this dashboard."),
]

PAGES = {1: "Garage", 2: "Calendar", 3: "Tuning", 4: "Red flag", 5: "Briefing"}

# id : dict(section, court, titre, auteurs, annee, lieu, url, date, repris, ou={page: ce qui sert ici})
SOURCES: dict[str, dict] = {
    # ------------------------------------------------------------------ articles
    "A3": dict(section="articles", court="Deryck et al., 2019",
               titre="Aligning, interoperating, and co-executing air traffic control rules across PSOA RuleML and IDP",
               auteurs="M. Deryck, T. Mitsikas, S. Almpani et al.", annee="2019",
               lieu="Lecture Notes in Computer Science 11784, 52–66. DOI 10.1007/978-3-030-31095-0_4",
               url="https://lirias.kuleuven.be/retrieve/545081", date="read 12 Nov 2026 (author version)",
               repris="Anchor of the project: rules written down formally (our Regulation nodes and the compliance "
                      "check), then an optimisation on top of them.",
               ou={1: "rules and regulatory alerts read from the graph", 3: "rules first, then the linear program"}),
    "A1": dict(section="articles", court="Suo et al., 2026",
               titre="A Knowledge Graph-Driven Framework for Complex Vessel Behavior Recognition and Frequent "
                     "Sequential Pattern Mining Using AIS Data",
               auteurs="Y. Suo, Y. Lin, L. Cui, Q. Mei, S. Fang, G. Li, T. Zhang", annee="2026",
               lieu="Journal of Marine Science and Engineering 14, 1688. Open access (CC BY)",
               url="https://doi.org/10.3390/jmse14181688", date="read Nov 2026",
               repris="Weather is missing from their ship graph (a limit they state): our graph adds it. NEXT "
                      "between legs; thresholds shown as tested choices (± 20%); « why a graph? » answered by "
                      "readability and traceability, not speed.",
               ou={1: "the graph of the loop (NEXT, sea areas)", 2: "rough-sea threshold tested at 2.0 and 3.0 m"}),
    "A2": dict(section="articles", court="Peng et al., 2024",
               titre="Decision support method of ATC special situation disposal based on knowledge graph",
               auteurs="K. Peng, H. Wang, Z. Hou, X. Zeng, T. Luo", annee="2024",
               lieu="Systems Engineering and Electronics 46(12), 4116–4127 (in Chinese). "
                    "DOI 10.12305/j.issn.1001-506X.2024.12.20",
               url="https://www.sys-ele.com/EN/Y2024/V46/I12/4116", date="full text read 13 Nov 2026",
               repris="The situation → response chain: each decision is stored with what triggered it "
                      "(TRIGGERED_BY). Not taken: deep learning, Jaccard matching.",
               ou={4: "the decision graph: Scenario -[TRIGGERED_BY]-> its causes"}),
    "A4": dict(section="articles", court="Phojanamongkolkij et al., 2024",
               titre="Airspace research and development portfolio assessment of Urban Air Mobility using knowledge "
                     "graph data science",
               auteurs="N. Phojanamongkolkij, J. Bonner, I. Levitt", annee="2024",
               lieu="AIAA Aviation Forum. DOI 10.2514/6.2024-3784. Open access (NASA)",
               url="https://ntrs.nasa.gov/api/citations/20240005529/downloads/Aviation_GDS_2024_v2.pdf",
               date="read 12 Nov 2026",
               repris="Read; nothing taken into the models (PageRank only, no optimisation). Cited in the state of "
                      "the art.", ou={}),
    # ------------------------------------------------------------------ données
    "D1": dict(section="donnees", court="ERA5-Ocean (ECMWF) via Open-Meteo",
               titre="ERA5-Ocean wave reanalysis, Marine Weather API", auteurs="ECMWF; Open-Meteo", annee="1996–2026",
               lieu="Significant wave height, hourly, 0.5° grid, model era5_ocean, times in GMT",
               url="https://open-meteo.com/en/docs/marine-weather-api",
               date="downloaded 17 Nov 2026 (each request logged in data/weather/journal_appels.csv)",
               repris="30 years of waves (1996–2025) on the 27 cells of the routes; Storm Harry and the two worst "
                      "weeks hour by hour on the 386 sea points.",
               ou={2: "the 52-week calendar and its uncertainty", 3: "summer waves on each leg (fuel)",
                   4: "the storm weather, the safe route, the waiting"}),
    "D3": dict(section="donnees", court="Open-Meteo terms", titre="Open-Meteo: terms and free limits",
               auteurs="Open-Meteo", annee="", lieu="10,000 calls per day", url="https://open-meteo.com/en/terms",
               date="read 12 Nov 2026", repris="How the 30 years were downloaded within the free limits.", ou={}),
    "D4": dict(section="donnees", court="searoute (Eurostat MARNET)", titre="searoute 1.6.0: sea routes and distances",
               auteurs="Python package, Eurostat MARNET network", annee="", lieu="",
               url="https://pypi.org/project/searoute/", date="13 Nov 2026",
               repris="The real route and length of the 6 legs (1,594.1 nautical miles in all).",
               ou={1: "the loop on the map and its length", 3: "distances of the timetable audit"}),
    "D5": dict(section="donnees", court="World Port Index (NGA)",
               titre="World Port Index, Publication 150 (file UpdatedPub150.csv)", auteurs="US NGA", annee="",
               lieu="official portal msi.nga.mil/Publications/WPI down on 18 and 28 Nov 2026; link: the public copy "
                    "on GitHub that we used (MD5 recorded)",
               url="https://github.com/dnlec/trafico-maritimo-oceanwatch", date="18 Nov 2026",
               repris="Coordinates of the 14 ports (depths replaced by the cruise-berth documents, section P).",
               ou={1: "ports on the map and in the graph"}),
    "D6": dict(section="donnees", court="Wikipedia, MSC Meraviglia", titre="MSC Meraviglia", auteurs="Wikipedia",
               annee="", lieu="", url="https://en.wikipedia.org/wiki/MSC_Meraviglia", date="8 Nov 2026",
               repris="Ship identity, dimensions, speeds, 4,488 guests (double occupancy).",
               ou={1: "the ship's data sheet"}),
    "D7": dict(section="donnees", court="MSC Cruises press kit", titre="MSC Meraviglia christening press area",
               auteurs="MSC Cruises", annee="", lieu="", url="https://mscpressarea.com/christening/MSCMeraviglia/",
               date="13 Nov 2026", repris="Maximum capacity of 5,714 passengers (kept over Wikipedia's 5,642).",
               ou={1: "the ship's data sheet"}),
    "D9": dict(section="donnees", court="The Cruise Web", titre="7 nights WestMed from La Goulette (sales page)",
               auteurs="The Cruise Web", annee="2026", lieu="",
               url="https://cruiseweb.com/cruise-lines/msc-cruises/ship-msc-meraviglia/7-nights-westmed-from-la-goulette-tunisia-africa-1",
               date="13 Nov 2026", repris="The 2026 loop and its departures.", ou={1: "the week at a glance"}),
    "D10": dict(section="donnees", court="allAfrica / La Presse", titre="MSC Meraviglia at La Goulette, summer 2026",
                auteurs="La Presse (Tunisia), via allAfrica", annee="2026", lieu="",
                url="https://fr.allafrica.com/stories/202604040036.html", date="8 Nov 2026",
                repris="Every Thursday from 4 June to 8 October 2026 (19 departures).",
                ou={1: "the week at a glance", 2: "the real season framed on the calendar"}),
    "D12": dict(section="donnees", court="Affordable Tours; Blue Bay Travel", titre="Published port hours (local time)",
                auteurs="Affordable Tours; Blue Bay Travel", annee="2026", lieu="Cruise of 12 Oct 2026; of 15 Oct 2026",
                url="https://www.affordabletours.com/cruises/s/162460261012", date="13 Nov 2026",
                repris="Arrival and departure hours in each port, converted to UTC (110 h at sea).",
                ou={1: "the week at a glance and the moving ship", 3: "the published timetable audited"}),
    "D14": dict(section="donnees", court="IANA time zones", titre="IANA time zone database", auteurs="IANA", annee="",
                lieu="via Python zoneinfo and tzdata", url="https://www.iana.org/time-zones", date="13 Nov 2026",
                repris="Local port hours converted to UTC (Tunisia UTC+1; Italy, France, Spain UTC+2 in summer).",
                ou={1: "all times in UTC"}),
    "M1": dict(section="donnees", court="EMSA THETIS-MRV", titre="EU MRV: public emission reports, per ship",
               auteurs="European Maritime Safety Agency", annee="2019, 2022", lieu="versions 2019-v228, 2022-v241",
               url="https://mrv.emsa.europa.eu/#public/emission-report", date="downloaded 19 Nov 2026",
               repris="The ship's real fuel use in 2019 and 2022: hotel load 2.648 t/h and k = 8.767·10⁻⁴.",
               ou={1: "the fuel curve", 3: "every tonne and dollar of the audit", 5: "fuel and CO₂ of each plan"}),
    "D18": dict(section="donnees", court="Ship & Bunker", titre="Bunker prices, EMEA average",
                auteurs="Ship & Bunker", annee="2026", lieu="Q3 2026: HSFO 626.5, MGO 1,526.5 USD/t",
                url="https://shipandbunker.com/prices/port/AV-EME", date="13 Nov 2026",
                repris="Fuel prices: HSFO at sea, MGO in port.", ou={3: "dollars of the audit"}),
    "D19": dict(section="donnees", court="S&P Global (EU ETS price)", titre="EU ETS allowance price",
                auteurs="S&P Global Commodity Insights", annee="2026", lieu="86.69 €/t CO₂ on 6 Nov 2026",
                url="https://www.spglobal.com/energy/en/news-research/latest-news/energy-transition/110926-eu-cuts-ets-emissions-2-in-2025-as-revenues-hit-432-billion",
                date="13 Nov 2026", repris="Carbon price added to the fuel bill.", ou={3: "cost of the audit"}),
    "D21": dict(section="donnees", court="Marseille cruise terminal (MPCT)", titre="Marseille Provence Cruise Terminal",
                auteurs="MPCT; Grand Port Maritime de Marseille", annee="", lieu="",
                url="https://www.croisiere-mpct.com", date="13–18 Nov 2026",
                repris="The terminal and its berth; gangway and bus capacities are NOT published: orders of "
                       "magnitude (H).", ou={3: "the Marseille flow network (capacities assumed)"}),
    "D23": dict(section="donnees", court="global-land-mask (NOAA GLOBE)", titre="global-land-mask 1.0.0",
                auteurs="T. Karin, after NOAA GLOBE (1 km)", annee="", lieu="",
                url="https://github.com/toddkarin/global-land-mask", date="15 Nov 2026",
                repris="Which 0.5° points are sea: the 386 sea nodes and the edges of the sea graph.",
                ou={4: "the sea graph (Dijkstra, the cut)"}),
    "D28": dict(section="donnees", court="Natural Earth", titre="Natural Earth, Land 1:10 m (public domain)",
                auteurs="Natural Earth", annee="", lieu="", url="https://www.naturalearthdata.com",
                date="20 Nov 2026", repris="The coastline of every map, stored offline.",
                ou={1: "the map of the loop", 2: "the map of the week", 4: "the storm map"}),
    # ------------------------------------------------------------------ ports
    "P1": dict(section="ports", court="OMMP, La Goulette", titre="Port of La Goulette", auteurs="OMMP (Tunisia)",
               annee="undated", lieu="2 cruise berths, 657 m; −9 m and −8.8 m (read as allowed draught, H)",
               url="https://www.ommp.nat.tn/ports/goulette/", date="18 Nov 2026",
               repris="8.8 m allowed for 8.75 m of draught: 5 cm under the keel.", ou={1: "ports that can take the ship"}),
    "P2": dict(section="ports", court="Port of Palermo", titre="Port of Palermo cruise brochure",
               auteurs="Port authority of the Western Sicilian Sea", annee="2019", lieu="",
               url="https://www.adsppalermo.it/sites/default/files/portofpalermocruise2019_0.pdf", date="18 Nov 2026",
               repris="Vittorio Veneto Sud 304.5 m and Sammuzzo 371.5 m, 12 m depth.", ou={1: "ports that can take the ship"}),
    "P3": dict(section="ports", court="Terminal Napoli", titre="Terminal Crociere", auteurs="Terminal Napoli",
               annee="2025 rates", lieu="", url="https://www.terminalnapoli.it/?page_id=59", date="18 Nov 2026",
               repris="Piers 9-10-11: 390 m, 10.67 m depth.", ou={1: "ports that can take the ship"}),
    "P4": dict(section="ports", court="Porto di Livorno 2000", titre="Press release (via Risposte Turismo)",
               auteurs="Porto di Livorno 2000", annee="2019", lieu="",
               url="https://www.risposteturismo.it/wp-content/uploads/2019/09/ComunicatoStampa_Livorno.pdf",
               date="18 Nov 2026", repris="Ships over 360 m and 12 m of draught.", ou={1: "ports that can take the ship"}),
    "P5": dict(section="ports", court="Port of Marseille guide", titre="Guide d'information portuaire, FR 2025 v2",
               auteurs="Grand Port Maritime de Marseille", annee="2025", lieu="file in docs/sources/ports/",
               url=None, date="18 Nov 2026",
               repris="Berth 162: 10.90 m allowed; the under-keel clearance rule (§ 8.12, p. 62).",
               ou={1: "ports that can take the ship"}),
    "P6": dict(section="ports", court="Port of Barcelona", titre="Características muelles y terminales",
               auteurs="Port authority of Barcelona", annee="undated", lieu="",
               url="https://www.portdebarcelona.cat/es/media/577/download", date="18 Nov 2026",
               repris="Adossat A to E: 10.2 to 12.3 m depth, ship length not limited.", ou={1: "ports that can take the ship"}),
    "P7": dict(section="ports", court="Valletta Cruise Port", titre="Cruise and ferry brochure",
               auteurs="Global Ports Holding", annee="2024", lieu="",
               url="https://globalportsholding.com/media/m3xbdtj1/valletta_cruise_port_cruise___ferry_brochure_april_2024.pdf",
               date="18 Nov 2026", repris="Pinto 1-2: 307 and 360 m, 11 m depth (substitute port).",
               ou={1: "substitute ports"}),
    "P8": dict(section="ports", court="Port of Cagliari", titre="Caratteristiche dei porti",
               auteurs="Port authority of the Sea of Sardinia", annee="undated", lieu="",
               url="https://www.adspmaredisardegna.it/en/portale-del-lavoro-portuale/caratteristiche-dei-porti/",
               date="18 Nov 2026", repris="Molo Rinascita: 476 and 449 m, 10.9 m allowed (substitute port).",
               ou={1: "substitute ports"}),
    "P9": dict(section="ports", court="Roma Cruise Terminal", titre="Technical data, Civitavecchia",
               auteurs="Roma Cruise Terminal", annee="undated", lieu="",
               url="https://www.romacruiseterminal.com/joomla/en/cruise-terminals/dati-tecnici-terminal-crociere",
               date="18 Nov 2026", repris="Quays 12, 13, 25: 12.8 to 13.5 m (substitute port).", ou={1: "substitute ports"}),
    "P10": dict(section="ports", court="Ports of Genoa", titre="The Italian Riviera Cruise Destination, CLIA Cruise "
                                                                "Week 2024 (brochure)",
                auteurs="Port authority of the Western Ligurian Sea", annee="2024",
                lieu="replaces the Stazioni Marittime page read on 18 Nov 2026, removed since (404 on 28 Nov 2026)",
                url="https://www.portsofgenoa.com/documenti/pubblicazioni/CLIA_Cruise_Week_2024_-_Brochure.pdf",
                date="18 Nov 2026; brochure read 28 Nov 2026",
                repris="Our file keeps 10.5 m (the 2018 page); the 2024 brochure gives −10 m at Ponte dei Mille. "
                       "Genoa stays compatible either way (10.0 or 9.5 m allowed for 8.75 m). Quays 340 and 290 m.",
                ou={1: "substitute ports"}),
    "P11": dict(section="ports", court="Ports of Toulon", titre="L'offre de la rade de Toulon",
                auteurs="Ports Toulon Provence Méditerranée", annee="undated", lieu="",
                url="https://www.ports-tpm.fr/loffre-de-la-rade-de-toulon/", date="18 Nov 2026",
                repris="Môle d'Armement Nord: 340 m, 9 m allowed (substitute port).", ou={1: "substitute ports"}),
    "P12": dict(section="ports", court="Port of Valencia", titre="Cuadernillo Valencia v1.1",
                auteurs="Port authority of Valencia", annee="2023", lieu="",
                url="https://www.valenciaport.com/wp-content/uploads/CUADERNILLO-VALENCIA-1.1.pdf", date="18 Nov 2026",
                repris="Cruise quays one to four: 1,654 m, 14 m depth (substitute port).", ou={1: "substitute ports"}),
    "P13": dict(section="ports", court="Port of Tarragona", titre="Características de los muelles (plan)",
                auteurs="Port authority of Tarragona", annee="2025", lieu="file in docs/sources/ports/", url=None,
                date="18 Nov 2026", repris="Balears outer quay: 461 m, 18 m allowed (substitute port).",
                ou={1: "substitute ports"}),
    "P14": dict(section="ports", court="Ports of the Balearics", titre="Annual report 2023; instruction 01-25",
                auteurs="Port authority of the Balearics", annee="2024–2025", lieu="",
                url="https://www.portsdebalears.com/sites/default/files/APB%20Memoria%20Anual%202023%20-%20Digital%20%28A3%2912_12_2024%20final%20web_0.pdf",
                date="18 Nov 2026", repris="Palma P181: 285 m, 12 m depth; priority cruise berths (substitute port).",
                ou={1: "substitute ports"}),
    # ------------------------------------------------------------------ règles
    "R0": dict(section="regles", court="REMPEC, Med SOx ECA", titre="Effective application of the Med SOx Emission "
                                                                    "Control Area under MARPOL Annex VI",
               auteurs="REMPEC", annee="2025", lieu="in force 1 May 2025 (resolution MEPC.361(79))",
               url="https://www.rempec.org/en/news-media/rempec-news/effective-application-of-the-med-sox-emission-control-area-under-marpol-annex-vi",
               date="8 Nov 2026", repris="0.10% sulphur in the whole Mediterranean.", ou={1: "rules that apply (Q2)"}),
    "R00": dict(section="regles", court="EU ETS maritime (Danish Business Authority)",
                titre="Inclusion of the maritime sector in the EU ETS", auteurs="Danish Business Authority", annee="",
                lieu="directive (EU) 2023/959; FuelEU Maritime, regulation (EU) 2023/1805",
                url="https://danishbusinessauthority.dk/inclusion-maritime-sector-eu-ets", date="8 Nov 2026",
                repris="Carbon market: 100% of EU legs, 50% of the leg to Tunisia.", ou={1: "rules that apply (Q2)"}),
    "R1": dict(section="regles", court="IMO, MEPC.380(80)", titre="Designation of the North-Western Mediterranean Sea "
                                                                  "as a Particularly Sensitive Sea Area",
               auteurs="International Maritime Organization", annee="2023", lieu="",
               url="https://wwwcdn.imo.org/localresources/en/KnowledgeCentre/IndexofIMOResolutions/MEPCDocuments/MEPC.380(80).pdf",
               date="18 Nov 2026", repris="Limits of the protected sea area (points A to J); 10 to 13 knots advised "
                                         "where whales are reported.",
               ou={1: "the protected sea area (hatched) and its legs"}),
    "R2": dict(section="regles", court="OceanCare", titre="NW-Mediterranean declared as PSSA", auteurs="OceanCare",
               annee="2023", lieu="", url="https://www.oceancare.org/en/stories_and_news/imo-pssa/", date="18 Nov 2026",
               repris="Speed reduction is advised, not compulsory.", ou={1: "the protected sea area"}),
    "R4": dict(section="regles", court="TravelPulse", titre="Barcelona's new tourist tax takes effect",
               auteurs="TravelPulse", annee="2026", lieu="",
               url="https://www.travelpulse.com/news/destinations/barcelona-s-new-tourist-tax-takes-effect-what-travelers-need-to-know",
               date="18 Nov 2026", repris="Cruise guests staying less than 12 h: 11 € since April 2026.",
               ou={1: "the Barcelona tax alert"}),
    "R5": dict(section="regles", court="CruiseMapper", titre="Barcelona moves toward higher cruise tax",
               auteurs="CruiseMapper", annee="2026", lieu="",
               url="https://www.cruisemapper.com/news/16370-barcelona-moves-toward-higher-cruise-tax", date="18 Nov 2026",
               repris="11 € = 5 € city + 6 € region; target 30 €.", ou={1: "the Barcelona tax alert"}),
    "D15": dict(section="regles", court="Skuld (scrubbers in the Med ECA)",
                titre="Use of scrubbers in the Mediterranean Sea Emission Control Area", auteurs="Skuld", annee="",
                lieu="", url="https://www.skuld.com/topics/environment/air-pollution/marpol-annex-vi/use-of-scrubbers-in-the-mediterranean-sea-emission-control-area-med-eca/",
                date="13 Nov 2026", repris="A scrubber is accepted as equal to 0.10% sulphur.",
                ou={1: "rules that apply (scrubber)"}),
    # ------------------------------------------------------------------ Harry
    "H0": dict(section="harry", court="Wikipedia, Storm Harry", titre="Storm Harry", auteurs="Wikipedia", annee="2026",
               lieu="", url="https://en.wikipedia.org/wiki/Storm_Harry", date="8 Nov 2026",
               repris="Dates of the storm: 16 to 23 January 2026.", ou={4: "the Storm Harry replay"}),
    "H1": dict(section="harry", court="Cruise Mummy, January 2026",
               titre="Cyclone Harry forces widespread cruise disruption as MSC and Silversea alter Mediterranean "
                     "itineraries", auteurs="Cruise Mummy", annee="2026", lieu="",
               url="https://www.cruisemummy.co.uk/cyclone-harry-forces-widespread-cruise-disruption-as-msc-and-silversea-alter-mediterranean-itineraries/",
               date="20 Nov 2026", repris="What MSC World Europa and Silver Muse really did (calls replaced, skipped, "
                                         "stays extended).",
               ou={4: "real precedent: the tool against real captains (3 of 4)"}),
    "H2": dict(section="harry", court="CruiseHive, January 2026",
               titre="MSC World Europa blocked from port calls by Mediterranean cyclone", auteurs="CruiseHive",
               annee="2026", lieu="",
               url="https://www.cruisehive.com/msc-world-europa-blocked-from-port-calls-by-mediterranean-cyclone/197869",
               date="20 Nov 2026", repris="Same decisions for World Europa; red alerts in Sicily and Sardinia.",
               ou={4: "real precedent"}),
    # ------------------------------------------------------------------ cours
    "C1": dict(section="cours", court="RO course slides, ESSAI", titre="Recherche opérationnelle (slides)",
               auteurs="ESSAI", annee="2026", lieu="course document", url=None, date="",
               repris="Linear programming, duality, integer programming, graphs, shortest path, flows.",
               ou={3: "linear program and duality; maximum flow", 4: "Dijkstra, connectivity, integer program"}),
    "C2": dict(section="cours", court="TD of linear programming n° 1", titre="TD Programmation linéaire n° 1",
               auteurs="ESSAI", annee="2026", lieu="course document", url=None, date="",
               repris="Exercise Q10 (z* = 90) used to check the solver and the sign of the duals.",
               ou={3: "duals read correctly (HiGHS)"}),
    "C3": dict(section="cours", court="Gonzales, LP, Big M, Phase I, Farkas",
               titre="Programmation linéaire; Big M, Phase I/Phase II, Farkas", auteurs="C. Gonzales", annee="",
               lieu="course document", url=None, date="",
               repris="Phase I by hand, the Farkas certificate, the Big M of the integer program.",
               ou={4: "Phase I and Farkas; Big M in the stop choice"}),
    "C5": dict(section="cours", court="Grandcolas, Bellman-Ford and flows", titre="Plus courts chemins; flots",
               auteurs="S. Grandcolas, Aix-Marseille Université", annee="", lieu="course document", url=None, date="",
               repris="Maximum flow and minimum cut (Ford-Fulkerson).", ou={3: "the Marseille flow and its cut"}),
    # ------------------------------------------------------------------ outils
    "O3": dict(section="outils", court="Neo4j", titre="Neo4j graph database (Cypher, Neo4j Browser)", auteurs="Neo4j",
               annee="5", lieu="", url="https://neo4j.com/docs/", date="",
               repris="Stores the graph; every query of the tool is in neo4j/03_queries.cypher.",
               ou={1: "the graph of the loop", 4: "the decision graph"}),
    "O4": dict(section="outils", court="PuLP and HiGHS", titre="PuLP 3 with the HiGHS solver", auteurs="COIN-OR; HiGHS",
               annee="", lieu="", url="https://coin-or.github.io/pulp/", date="",
               repris="Solves the linear and integer programs, and gives the duals.",
               ou={3: "solves the timetable audit and its duals", 4: "solves the stop choice (integer program)"}),
    "O5": dict(section="outils", court="NetworkX", titre="NetworkX 3", auteurs="NetworkX developers", annee="", lieu="",
               url="https://networkx.org/documentation/stable/", date="",
               repris="Dijkstra, maximum flow and minimum cut, spanning tree, connected components.",
               ou={3: "maximum flow and minimum cut", 4: "Dijkstra, connected parts, spanning tree"}),
    "O1": dict(section="outils", court="Streamlit", titre="Streamlit 1.x documentation", auteurs="Streamlit",
               annee="", lieu="", url="https://docs.streamlit.io", date="19 Nov 2026",
               repris="This dashboard: pages, cache, tests of every page.", ou={}),
    "O2": dict(section="outils", court="Plotly", titre="Plotly for Python", auteurs="Plotly", annee="", lieu="",
               url="https://plotly.com/python/", date="19 Nov 2026",
               repris="Charts with hatched patterns, readable in black and white.", ou={}),
}

# D'où viennent les données (D-E6-31) : la chaîne source -> fichier -> script -> écran, en trois groupes.
# Chaque entrée : fichiers, d'où (texte, lien ou None), date, comment, gardé dans le dépôt ?, ids, chapitres.
ORIGINES = [
    ("telecharge", "Downloaded", "Files fetched from the internet, by a script or by hand.", [
        dict(fichiers="data/weather/*.parquet", de="Open-Meteo marine API (ERA5-Ocean)",
             url="https://open-meteo.com/en/docs/marine-weather-api", date="17 Nov 2026",
             comment="30 years on the 27 cells of the legs, by src/data/fetch_climate.py "
             "(marine-api.open-meteo.com/v1/marine)",
             garde=False, pourquoi="about 300,000 rows; the scripts download them again; every call is logged",
             ids=["D1"], pages=[2, 3]),
        dict(fichiers="data/weather/grille/*.parquet", de="Open-Meteo marine API (ERA5-Ocean)",
             url="https://open-meteo.com/en/docs/marine-weather-api", date="17 Nov 2026",
             comment="the 3 replayed storm weeks on the 386 sea points of the grid, by src/data/fetch_grid.py; "
             "data licensed CC BY 4.0",
             garde=True, pourquoi="1.2 MB, kept since 6 Dec 2026 so that the online dashboard can read them",
             ids=["D1"], pages=[4, 5]),
        dict(fichiers="data/raw/UpdatedPub150.csv", de="World Port Index, public copy on GitHub",
             url="https://github.com/dnlec/trafico-maritimo-oceanwatch", date="18 Nov 2026",
             comment="by hand: the official NGA portal was under maintenance (MD5 recorded in data/SOURCES.md)",
             garde=True, pourquoi="", ids=["D5"], pages=[1]),
        dict(fichiers="data/raw/mrv/ (4 Excel files)", de="EMSA THETIS-MRV public reports",
             url="https://mrv.emsa.europa.eu/#public/emission-report", date="19 Nov 2026",
             comment="by hand, versions 2019, 2022, 2023, 2024; read by src/models/calibration_mrv.py",
             garde=False, pourquoi="official files, free to download again", ids=["M1"], pages=[1, 3, 5]),
        dict(fichiers="ne_10m_land.geojson → data/carte/cote_mediterranee.geojson", de="Natural Earth on GitHub",
             url="https://github.com/nvkelso/natural-earth-vector", date="20 Nov 2026",
             comment="by hand, then cut to the western Mediterranean by scripts/extraire_cote.py",
             garde=True, pourquoi="only the cut is kept (38 KB)", ids=["D28"], pages=[1, 2, 4]),
        dict(fichiers="docs/sources/ports/ (2 PDF)", de="Port of Marseille guide; Port of Tarragona plan", url=None,
             date="18 Nov 2026", comment="given by Sarra (not online as a direct link)", garde=True, pourquoi="",
             ids=["P5", "P13"], pages=[1]),
        dict(fichiers="Python packages searoute, global-land-mask", de="PyPI and GitHub",
             url="https://pypi.org/project/searoute/", date="13–15 Nov 2026",
             comment="pip install; they compute the sea routes and the sea mask", garde=False,
             pourquoi="installed, not stored; their results are kept", ids=["D4", "D23"], pages=[1, 4]),
    ]),
    ("recopie", "Typed from documents", "Values read on a web page or in a document, then written into a file.", [
        dict(fichiers="data/horaire_publie_local.csv", de="cruise sales pages", url=None, date="13 Nov 2026",
             comment="published port hours, local time", garde=True, pourquoi="", ids=["D12", "D9", "D10"],
             pages=[1, 3]),
        dict(fichiers="data/ports_croisiere.csv", de="16 port authority documents", url=None, date="18 Nov 2026",
             comment="depth, length and type of each cruise berth, one link per row in the file", garde=True,
             pourquoi="", ids=[f"P{k}" for k in range(1, 15)], pages=[1]),
        dict(fichiers="data/kg/navire.csv", de="Wikipedia; MSC press kit", url=None, date="8–13 Nov 2026",
             comment="the ship's data sheet; values marked (H) live in config.yaml", garde=True, pourquoi="",
             ids=["D6", "D7"], pages=[1]),
        dict(fichiers="data/kg/reglementations.csv, data/kg/zones_polygones.csv", de="IMO, REMPEC, EU, press",
             url=None, date="18 Nov 2026", comment="one row per rule, with its source; PSSA points A to J",
             garde=True, pourquoi="", ids=["R0", "R00", "R1", "R4", "R5", "D15"], pages=[1]),
        dict(fichiers="config.yaml (prices)", de="Ship & Bunker; S&P Global; ECB reference rate",
             url="https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html",
             date="13 Nov 2026", comment="fuel prices, carbon price, euro to dollar", garde=True, pourquoi="",
             ids=["D18", "D19"], pages=[3]),
        dict(fichiers="config.yaml (real decisions during Harry)", de="cruise press, January 2026", url=None,
             date="20 Nov 2026", comment="what MSC and Silversea did, as 4 testable passages", garde=True,
             pourquoi="", ids=["H1", "H2"], pages=[4]),
    ]),
    ("calcule", "Computed by our scripts", "Anyone can run them again and get the same files.", [
        dict(fichiers="data/horaire_publie_utc.csv, data/troncons_horaire_utc.csv", de="src/data/horaire_utc.py",
             url=None, date="13 Nov 2026", comment="local hours → UTC with the IANA time zones", garde=True,
             pourquoi="", ids=["D14"], pages=[1, 3]),
        dict(fichiers="data/legs_searoute.csv", de="src/data/fetch_climate.py --plan", url=None, date="18 Nov 2026",
             comment="route and length of the 6 legs (searoute, World Port Index coordinates)", garde=True,
             pourquoi="", ids=["D4", "D5"], pages=[1, 3]),
        dict(fichiers="data/ports.csv, data/ports_q1_apercu.csv", de="src/data/fetch_ports.py", url=None,
             date="18 Nov 2026", comment="the 14 ports and which ones can take the ship (Q1)", garde=True,
             pourquoi="", ids=["D5"], pages=[1]),
        dict(fichiers="data/waypoints.csv, data/waypoints_next.csv", de="src/models/routing.py --grille", url=None,
             date="15–18 Nov 2026", comment="the sea graph: 386 sea points, 14 ports and their edges", garde=True,
             pourquoi="", ids=["D23"], pages=[4]),
        dict(fichiers="data/kg/zones_meteo.csv", de="no source: 5 approximate rectangles (H)", url=None,
             date="13 Nov 2026", comment="the sea areas of the graph", garde=True, pourquoi="", ids=[], pages=[1, 4]),
        dict(fichiers="data/neo4j_browser/graphe_boucle_2026-11-24.csv", de="Neo4j Browser export", url=None,
             date="24 Nov 2026", comment="the graph of the loop (19 nodes, 28 relations); redrawn as Figure 1 by "
             "outils/figures/", garde=True, pourquoi="", ids=["O3"], pages=[1]),
        dict(fichiers="data/neo4j_browser/graphe_decisions_2026-11-27.csv", de="Neo4j Browser export", url=None,
             date="27 Nov 2026", comment="the decision graph, used when Neo4j is off", garde=True, pourquoi="",
             ids=["O3"], pages=[4]),
        dict(fichiers="resultats/", de="python -m src.climate, src.models.reglages, src.models.reagir", url=None,
             date="19 Nov 2026", comment="every result shown on the five chapters; the commands rebuild them in "
             "minutes", garde=True,
             pourquoi="0.5 MB, kept since 6 Dec 2026 so that the online dashboard can read them", ids=[],
             pages=[2, 3, 4, 5]),
    ]),
]


def ancre(e: dict) -> str:
    """Ancre HTML d'une entrée de ORIGINES (lien depuis le bas d'un chapitre vers la page « Sources »)."""
    import re
    return "f-" + re.sub(r"[^a-z0-9]+", "-", e["fichiers"].lower()).strip("-")[:48]


def donnees_par_page(numero: int) -> list[tuple[str, str, dict]]:
    """Les fichiers de données d'un chapitre : (groupe, mot court, entrée), dans l'ordre des groupes."""
    mots = {"telecharge": "downloaded", "recopie": "typed from documents", "calcule": "computed"}
    return [(g, mots[g], e) for g, _, _, entrees in ORIGINES for e in entrees if numero in e["pages"]]


def cle_naturelle(i: str) -> tuple:
    """« D4 » avant « D10 » ; « R0 » avant « R00 » avant « R1 »."""
    import re
    m = re.match(r"([A-Z]+)(\d+)", i)
    return (m.group(1), int(m.group(2)), len(i)) if m else (i, 0, 0)


def par_page(numero: int) -> list[tuple[str, dict, str]]:
    """Les sources d'un chapitre : (id, source, ce qui sert ici), articles d'abord, ordre naturel."""
    ordre = [s[0] for s in SECTIONS]
    # E8 (D-E8-05) : les documents de cours restent sur la page « Sources », pas en bas des chapitres.
    out = [(i, s, s["ou"][numero]) for i, s in SOURCES.items() if numero in s["ou"] and s["section"] != "cours"]
    return sorted(out, key=lambda x: (ordre.index(x[1]["section"]), cle_naturelle(x[0])))
