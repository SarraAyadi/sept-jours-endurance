// =====================================================================================
// « 7 jours d'endurance » : chargement du graphe depuis les CSV réels (étape E2)
//
// Les fichiers data/kg/genere/*.csv sont écrits par src/kg/preparation.py à partir des
// données du dépôt (horaire publié en UTC, distances searoute, ports, règles sourcées,
// rectangles des zones). Neo4j les lit par le dossier data/ monté sur /import
// (docker-compose.yml) : 'file:///kg/genere/ports.csv' = data/kg/genere/ports.csv.
//
// Ordre : python -m src.kg.chargeur  (prépare les CSV, vide la base, exécute ce fichier,
// écrit les zones des scénarios météo, puis les statuts de conformité : 03_queries.cypher).
// Une ligne « // @nom » précède chaque instruction (découpage par le chargeur).
// Valeur vide dans un CSV = donnée inconnue : la propriété n'est pas créée (jamais 0).
// =====================================================================================

// ---------- Noeud Ship (imposé) : le MSC Meraviglia (6.4 et config.yaml) ----------
// @nom navire
LOAD CSV WITH HEADERS FROM 'file:///kg/genere/navire.csv' AS row
MERGE (s:Ship {id: row.id})
SET s.imo = toInteger(row.imo), s.name = row.name, s.type = row.type,
    s.gt = toFloat(row.gt), s.loa_m = toFloat(row.loa_m), s.beam_m = toFloat(row.beam_m),
    s.draft_m = toFloat(row.draft_m), s.air_draft_m = toFloat(row.air_draft_m),
    s.pax_double = toInteger(row.pax_double), s.pax_max = toInteger(row.pax_max),
    s.crew = toInteger(row.crew), s.v_service_kn = toFloat(row.v_service_kn),
    s.v_max_kn = toFloat(row.v_max_kn), s.v_min_kn = toFloat(row.v_min_kn),
    s.power_mw = toFloat(row.power_mw), s.scrubber = row.scrubber = 'true',
    s.shore_power = row.shore_power = 'true', s.fuel_hotel_tph = toFloat(row.fuel_hotel_tph),
    s.hs_comfort_m = toFloat(row.hs_comfort_m), s.hs_max_m = toFloat(row.hs_max_m),
    s.proprietes_h = split(row.proprietes_h, ';');

// ---------- Noeuds Port (imposés) : 14 ports de data/ports.csv (E1 : World Port Index et quais
// de croisière). max_draft_m = plus grand tirant d'eau accepté, marge comprise (D-E1-14). ----------
// @nom ports
LOAD CSV WITH HEADERS FROM 'file:///kg/genere/ports.csv' AS row
MERGE (p:Port {id: row.id})
SET p.name = row.name, p.country = row.country, p.role = row.role,
    p.lat = toFloat(row.lat), p.lon = toFloat(row.lon), p.eu = row.eu = 'true',
    p.max_draft_m = toFloat(row.max_draft_m), p.max_loa_m = toFloat(row.max_loa_m),
    p.max_loa_unlimited = row.max_loa_unlimited = 'true',
    p.max_air_draft_m = toFloat(row.max_air_draft_m), p.berths_cruise = toInteger(row.berths_cruise),
    p.shore_power = row.shore_power = 'true', p.shore_power_source = row.shore_power_source,
    p.max_draft_source = row.max_draft_source, p.coord_source = row.coord_source,
    p.cruise_berth = row.cruise_berth, p.cruise_value_m = toFloat(row.cruise_value_m),
    p.cruise_value_type = row.cruise_value_type, p.cruise_quay_length_m = toFloat(row.cruise_quay_length_m),
    p.official_channel_m = toFloat(row.official_channel_m), p.cruise_source = row.cruise_source,
    p.cruise_link = row.cruise_link, p.cruise_published = row.cruise_published,
    p.cruise_surveyed = row.cruise_surveyed, p.cruise_hypothesis = row.cruise_hypothesis,
    p.cruise_note = row.cruise_note;

// ---------- Noeuds Regulation (imposés) : data/kg/reglementations.csv ----------
// @nom reglementations
LOAD CSV WITH HEADERS FROM 'file:///kg/genere/reglementations.csv' AS row
MERGE (r:Regulation {id: row.id})
SET r.name = row.name, r.scope = row.scope, r.type = row.type, r.parameter = row.parameter,
    r.limit_value = toFloat(row.limit_value), r.unit = row.unit, r.min_gt = toFloat(row.min_gt),
    r.in_force_since = row.in_force_since, r.controle = row.controle,
    r.niveau_navire = row.niveau_navire = 'true',
    r.extremite = CASE WHEN row.extremite = '' THEN null ELSE row.extremite END,
    r.zone = CASE WHEN row.zone = '' THEN null ELSE row.zone END,
    r.montant_eur_pax = toFloat(row.montant_eur_pax),
    r.montant_cible_eur_pax = toFloat(row.montant_cible_eur_pax),
    r.statut = row.statut, r.source = row.source, r.remarque = row.remarque;

// ---------- Noeuds WeatherZone (imposés) : les 5 rectangles de 6.6.4 ----------
// Scénario « reference » = géographie seule, sans Hs. Les zones des scénarios météo
// réels (Harry, 2005, 2003) sont écrites ensuite par la requête ZONES_SCENARIO_ECRIRE.
// @nom zones_reference
LOAD CSV WITH HEADERS FROM 'file:///kg/genere/zones.csv' AS row
MERGE (w:WeatherZone {id: row.id})
SET w.zone_id = row.zone_id, w.name = row.name, w.scenario = row.scenario,
    w.lat_min = toFloat(row.lat_min), w.lat_max = toFloat(row.lat_max),
    w.lon_min = toFloat(row.lon_min), w.lon_max = toFloat(row.lon_max),
    w.phenomene = row.phenomene, w.statut = row.statut, w.source = row.source;

// ---------- Noeud Route (imposé) et ASSIGNED_TO (ajout) ----------
// @nom route
LOAD CSV WITH HEADERS FROM 'file:///kg/genere/route.csv' AS row
MATCH (s:Ship {id: row.ship_id})
MERGE (r:Route {id: row.id})
SET r.name = row.name, r.start_port = row.start_port, r.duration_h = toFloat(row.duration_h),
    r.mer_h = toFloat(row.mer_h), r.distance_nm = toFloat(row.distance_nm), r.scenario = row.scenario,
    r.departs = split(row.departs, ';'), r.n_departs = toInteger(row.n_departs), r.source = row.source
MERGE (s)-[:ASSIGNED_TO]->(r);

// ---------- Noeuds Leg (imposés), HAS_LEG (ajout), DEPARTS_FROM et ARRIVES_AT (imposées) ----------
// Heures comptées depuis l'appareillage de La Goulette (UTC) ; fenêtre = heure publiée ± delta (H).
// @nom troncons
LOAD CSV WITH HEADERS FROM 'file:///kg/genere/troncons.csv' AS row
MATCH (r:Route {id: row.route_id})
MATCH (a:Port {id: row.from_id})
MATCH (b:Port {id: row.to_id})
MERGE (l:Leg {id: row.id})
SET l.troncon = row.troncon, l.seq = toInteger(row.seq), l.distance_nm = toFloat(row.distance_nm),
    l.depart_publie_h = toFloat(row.depart_publie_h), l.arrivee_publiee_h = toFloat(row.arrivee_publiee_h),
    l.mer_h = toFloat(row.mer_h), l.planned_speed_kn = toFloat(row.planned_speed_kn),
    l.eta_window_start_h = toFloat(row.eta_window_start_h), l.eta_window_end_h = toFloat(row.eta_window_end_h),
    l.stay_h = toFloat(row.stay_h), l.depart_utc = row.depart_utc, l.arrivee_utc = row.arrivee_utc
MERGE (r)-[h:HAS_LEG]->(l)
SET h.seq = toInteger(row.seq)
MERGE (l)-[:DEPARTS_FROM]->(a)
MERGE (l)-[:ARRIVES_AT]->(b);

// ---------- NEXT entre tronçons (piste de Suo et al., décision du 18 novembre 2026) ----------
// @nom next_troncons
LOAD CSV WITH HEADERS FROM 'file:///kg/genere/next_troncons.csv' AS row
MATCH (a:Leg {id: row.from_id})
MATCH (b:Leg {id: row.to_id})
MERGE (a)-[n:NEXT]->(b)
SET n.port_id = row.port_id, n.escale_h = toFloat(row.escale_h),
    n.croisiere_suivante = row.croisiere_suivante = 'true';

// ---------- CROSSES (imposée) : tronçon -> zone météo, avec la part du tronçon (share) ----------
// @nom crosses_zones
LOAD CSV WITH HEADERS FROM 'file:///kg/genere/croisements.csv' AS row
WITH row WHERE row.cible_label = 'WeatherZone'
MATCH (l:Leg {id: row.leg_id})
MATCH (w:WeatherZone {id: row.cible_id})
MERGE (l)-[c:CROSSES]->(w)
SET c.share = toFloat(row.share);

// ---------- CROSSES (imposée) : tronçon -> zone réglementaire (ECA, PSSA) ----------
// @nom crosses_regles
LOAD CSV WITH HEADERS FROM 'file:///kg/genere/croisements.csv' AS row
WITH row WHERE row.cible_label = 'Regulation'
MATCH (l:Leg {id: row.leg_id})
MATCH (r:Regulation {id: row.cible_id})
MERGE (l)-[c:CROSSES]->(r)
SET c.share = toFloat(row.share);

// ---------- APPLIES_TO (imposée) : champ d'application géographique des règles ----------
// @nom applies_ports
LOAD CSV WITH HEADERS FROM 'file:///kg/genere/applique.csv' AS row
WITH row WHERE row.cible_label = 'Port'
MATCH (r:Regulation {id: row.reg_id})
MATCH (p:Port {id: row.cible_id})
MERGE (r)-[:APPLIES_TO]->(p);

// @nom applies_zones
LOAD CSV WITH HEADERS FROM 'file:///kg/genere/applique.csv' AS row
WITH row WHERE row.cible_label = 'WeatherZone'
MATCH (r:Regulation {id: row.reg_id})
MATCH (w:WeatherZone {id: row.cible_id})
MERGE (r)-[:APPLIES_TO]->(w);

// ---------- Waypoint et NEXT (ajouts) : grille de routage M1 (data/waypoints*.csv, E5a) ----------
// @nom waypoints
LOAD CSV WITH HEADERS FROM 'file:///waypoints.csv' AS row
MERGE (w:Waypoint {id: row.id})
SET w.lat = toFloat(row.lat), w.lon = toFloat(row.lon), w.type = row.type;

// @nom waypoints_ports
MATCH (w:Waypoint {type: 'port'})
MATCH (p:Port)
WHERE p.id = w.id
MERGE (w)-[:IS_PORT]->(p);

// Arêtes de la grille : une seule direction dans le fichier ; le graphe de routage est
// non orienté (les requêtes lisent NEXT dans les deux sens).
// @nom waypoints_next
LOAD CSV WITH HEADERS FROM 'file:///waypoints_next.csv' AS row
MATCH (a:Waypoint {id: row.from_id})
MATCH (b:Waypoint {id: row.to_id})
MERGE (a)-[n:NEXT]->(b)
SET n.distance_nm = toFloat(row.distance_nm), n.type = row.type;
