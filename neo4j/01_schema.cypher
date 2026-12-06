// =====================================================================================
// « 7 jours d'endurance » : schéma du graphe de connaissances (étape E2, 18 novembre 2026)
// Neo4j 5 Community. Exécuté par : python -m src.kg.chargeur (ou collé dans Neo4j Browser).
// Chaque instruction est précédée d'une ligne « // @nom » : c'est ainsi que le chargeur
// découpe le fichier. IF NOT EXISTS : on peut relancer le fichier sans erreur.
//
// Noeuds imposés par le sujet : Ship, Port, Regulation, WeatherZone, Route, Leg.
// Ajouts : Waypoint (grille de routage M1), Scenario (résultats écrits par Q5).
// Lien avec le cours : partie 2, point 1 (graphe orienté à attributs) ; la contrainte
// d'unicité garantit qu'un sommet n'existe qu'une fois (identifiant = UN/LOCODE, IMO...).
// =====================================================================================

// @nom ship_id
CREATE CONSTRAINT ship_id IF NOT EXISTS FOR (s:Ship) REQUIRE s.id IS UNIQUE;

// @nom port_id
CREATE CONSTRAINT port_id IF NOT EXISTS FOR (p:Port) REQUIRE p.id IS UNIQUE;

// @nom reg_id
CREATE CONSTRAINT reg_id IF NOT EXISTS FOR (r:Regulation) REQUIRE r.id IS UNIQUE;

// @nom wz_id
CREATE CONSTRAINT wz_id IF NOT EXISTS FOR (w:WeatherZone) REQUIRE w.id IS UNIQUE;

// @nom route_id
CREATE CONSTRAINT route_id IF NOT EXISTS FOR (r:Route) REQUIRE r.id IS UNIQUE;

// @nom leg_id
CREATE CONSTRAINT leg_id IF NOT EXISTS FOR (l:Leg) REQUIRE l.id IS UNIQUE;

// @nom waypoint_id
CREATE CONSTRAINT waypoint_id IF NOT EXISTS FOR (w:Waypoint) REQUIRE w.id IS UNIQUE;

// @nom scenario_id
CREATE CONSTRAINT scenario_id IF NOT EXISTS FOR (s:Scenario) REQUIRE s.id IS UNIQUE;

// Index de recherche : les requêtes Q3 et Q4 filtrent les zones par scénario,
// la requête d'alerte filtre les règles par type.
// @nom wz_scenario
CREATE INDEX wz_scenario IF NOT EXISTS FOR (w:WeatherZone) ON (w.scenario);

// @nom wz_zone
CREATE INDEX wz_zone IF NOT EXISTS FOR (w:WeatherZone) ON (w.zone_id);

// @nom reg_type
CREATE INDEX reg_type IF NOT EXISTS FOR (r:Regulation) ON (r.type);

// @nom leg_seq
CREATE INDEX leg_seq IF NOT EXISTS FOR (l:Leg) ON (l.seq);
