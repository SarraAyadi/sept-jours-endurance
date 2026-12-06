// =====================================================================================
// « 7 jours d'endurance » : requêtes du sujet, adaptées à la boucle de La Goulette (E2)
//
// Appelées depuis Python (src/kg/requetes.py) avec des paramètres $... ; on peut aussi
// les coller dans Neo4j Browser après  :param ship => 'IMO9760512'  etc.
// Paramètres usuels : $ship = 'IMO9760512', $route = 'BOUCLE_LGN_2026',
//                     $scenario = 'harry' | '2005-01-13' | '2003-01-30'
// Une ligne « // @nom » précède chaque requête (découpage par src/kg/client.py).
// Contrôle : python scripts/verifier_graphe.py (résultats attendus calculés à la main).
// Lien avec le cours : partie 2, point 1 (graphe à attributs), point 2 (parcours : requêtes
// de chemin le long de NEXT et HAS_LEG) ; M4 de 6.7 (conformité : pré-filtrage et statuts).
// =====================================================================================


// ---------------------------------------------------------------------------------
// Q1. Ports compatibles avec les caractéristiques techniques du navire (sujet, 6.6.6)
//     Règle de D-E1-14, identique à compatibilite_q1 (src/data/fetch_ports.py) :
//       profondeur : s.draft_m <= p.max_draft_m (max_draft_m = plus grand tirant d'eau
//                    accepté, marge sous la coque déjà comprise : T ; P - 0,50 m ; chenal / 1,10)
//       longueur   : p.max_loa_unlimited OR p.max_loa_m >= s.loa_m
//     Un port n'est JAMAIS compatible par défaut : donnée manquante => « inconnu ».
//     Contrôle : même résultat que data/ports_q1_apercu.csv (scripts/verifier_graphe.py).
// ---------------------------------------------------------------------------------
// @nom Q1_PORTS_COMPATIBLES
MATCH (s:Ship {id: $ship}), (p:Port)
WITH s, p,
     CASE WHEN p.max_draft_m IS NULL THEN null ELSE s.draft_m <= p.max_draft_m END AS ok_profondeur,
     CASE WHEN p.max_loa_unlimited = true THEN true
          WHEN p.max_loa_m IS NULL THEN null
          ELSE p.max_loa_m >= s.loa_m END AS ok_longueur
RETURN p.id AS id, p.name AS port, p.role AS role,
       CASE WHEN ok_profondeur = false OR ok_longueur = false THEN 'incompatible'
            WHEN ok_profondeur IS NULL OR ok_longueur IS NULL THEN 'inconnu'
            ELSE 'compatible' END AS statut,
       p.max_draft_m - s.draft_m AS marge_profondeur_m,
       CASE WHEN p.max_loa_unlimited = true THEN null ELSE p.max_loa_m - s.loa_m END AS marge_longueur_m,
       p.max_loa_unlimited AS longueur_non_limitee,
       p.max_draft_source AS source_profondeur
ORDER BY statut, id;

// Q1 écrite dans le graphe : COMPATIBLE_WITH (relation calculée de 6.6.1), seulement
// pour les ports compatibles (profondeur et longueur connues et suffisantes).
// @nom Q1_ECRIRE_COMPATIBLE_WITH
MATCH (s:Ship {id: $ship}), (p:Port)
WHERE p.max_draft_m IS NOT NULL AND s.draft_m <= p.max_draft_m
  AND (p.max_loa_unlimited = true OR (p.max_loa_m IS NOT NULL AND p.max_loa_m >= s.loa_m))
MERGE (s)-[c:COMPATIBLE_WITH]->(p)
SET c.margin_draft_m = p.max_draft_m - s.draft_m
RETURN count(c) AS n;


// ---------------------------------------------------------------------------------
// Q2. Contraintes réglementaires applicables au navire sur la route (sujet, 6.6.6)
//     Trois chemins dans le graphe, puis le filtre « navire » (jauge brute minimale de la règle) :
//       - le tronçon traverse une zone réglementaire       (Leg)-[:CROSSES]->(Regulation)
//       - le tronçon traverse une zone météo où la règle s'applique
//                                                           (Leg)-[:CROSSES]->(WeatherZone)<-[:APPLIES_TO]-
//       - le tronçon arrive dans un port où la règle s'applique (ou en part, si la règle
//         vise aussi le départ : EU ETS)                    (Leg)-[:ARRIVES_AT|DEPARTS_FROM]->(Port)<-[:APPLIES_TO]-
//     Plus les règles du navire lui-même (seq = 0, tronçon « navire »).
//     Pas de ORDER BY après UNION (Neo4j 5) : le tri est fait dans src/kg/requetes.py.
// ---------------------------------------------------------------------------------
// @nom Q2_REGLES_APPLICABLES
MATCH (s:Ship {id: $ship})-[:ASSIGNED_TO]->(:Route {id: $route})-[h:HAS_LEG]->(l:Leg)
OPTIONAL MATCH (l)-[:CROSSES]->(reg0:Regulation)
WITH s, l, h, collect(DISTINCT reg0) AS r0
OPTIONAL MATCH (l)-[:CROSSES]->(:WeatherZone {scenario: 'reference'})<-[:APPLIES_TO]-(reg1:Regulation)
WITH s, l, h, r0, collect(DISTINCT reg1) AS r1
OPTIONAL MATCH (l)-[e:ARRIVES_AT|DEPARTS_FROM]->(:Port)<-[:APPLIES_TO]-(reg2:Regulation)
WHERE type(e) = 'ARRIVES_AT' OR reg2.extremite = 'depart_ou_arrivee'
WITH s, l, h, r0, r1, collect(DISTINCT reg2) AS r2
WITH s, l, h, r0 + r1 + r2 AS regs
UNWIND regs AS reg
WITH DISTINCT s, l, h, reg
WHERE (reg.min_gt IS NULL OR s.gt >= reg.min_gt)
RETURN h.seq AS seq, l.troncon AS troncon, reg.id AS regle, reg.name AS nom, reg.type AS type,
       reg.parameter AS parametre, reg.limit_value AS limite, reg.unit AS unite
UNION
MATCH (s:Ship {id: $ship})-[:ASSIGNED_TO]->(:Route {id: $route})
MATCH (reg:Regulation)
WHERE reg.niveau_navire = true
  AND (reg.min_gt IS NULL OR s.gt >= reg.min_gt)
RETURN 0 AS seq, 'navire' AS troncon, reg.id AS regle, reg.name AS nom, reg.type AS type,
       reg.parameter AS parametre, reg.limit_value AS limite, reg.unit AS unite;


// ---------------------------------------------------------------------------------
// M4 (6.7), post-vérification de l'horaire publié : statut de chaque règle applicable,
// écrit dans SUBJECT_TO.status (ok, warning, violation) avec un motif lisible.
// Règle de calcul selon reg.controle (data/kg/reglementations.csv) :
//   epurateur    ok si le navire a un épurateur (MARPOL VI, règle 4), sinon warning (MGO)
//   cout         ok : la règle coûte, et ce coût est compté dans Q-C (EU ETS)
//   non_evalue   warning : indicateur non calculé par le projet (FuelEU, CII)
//   seuil_meteo  ok en statique : contrôlé par scénario (Q3, Q-D)
//   volontaire   warning : mesure recommandée sur la zone traversée (PSSA)
//   duree_escale warning si l'escale d'arrivée dure moins que la limite (taxe de Barcelone)
//   acces_port   même règle que Q1 sur le port d'arrivée : violation, warning si inconnu, ok
// ---------------------------------------------------------------------------------
// @nom M4_STATUTS_NAVIRE
MATCH (s:Ship {id: $ship})
MATCH (reg:Regulation)
WHERE reg.niveau_navire = true
  AND (reg.min_gt IS NULL OR s.gt >= reg.min_gt)
WITH s, reg,
     CASE reg.controle
       WHEN 'epurateur' THEN CASE WHEN s.scrubber = true THEN 'ok' ELSE 'warning' END
       WHEN 'cout' THEN 'ok'
       WHEN 'non_evalue' THEN 'warning'
       WHEN 'seuil_meteo' THEN 'ok'
       ELSE 'warning' END AS statut,
     CASE reg.controle
       WHEN 'epurateur' THEN CASE WHEN s.scrubber = true
            THEN 'épurateur à bord : fioul lourd admis (MARPOL VI, règle 4) ; type de boucle à confirmer'
            ELSE "pas d'épurateur : gazole marin obligatoire" END
       WHEN 'cout' THEN "coût des quotas compté dans l'audit de l'horaire (Q-C)"
       WHEN 'non_evalue' THEN 'indicateur non calculé par le projet'
       WHEN 'seuil_meteo' THEN 'seuil de sécurité contrôlé par scénario (Q3, Q-D)'
       ELSE 'contrôle non défini' END AS motif
MERGE (s)-[st:SUBJECT_TO]->(reg)
SET st.status = statut, st.motif = motif
RETURN count(st) AS n;

// @nom M4_STATUTS_TRONCONS
MATCH (s:Ship {id: $ship})-[:ASSIGNED_TO]->(:Route {id: $route})-[h:HAS_LEG]->(l:Leg)
OPTIONAL MATCH (l)-[:CROSSES]->(reg0:Regulation)
WITH s, l, h, collect(DISTINCT reg0) AS r0
OPTIONAL MATCH (l)-[:CROSSES]->(:WeatherZone {scenario: 'reference'})<-[:APPLIES_TO]-(reg1:Regulation)
WITH s, l, h, r0, collect(DISTINCT reg1) AS r1
OPTIONAL MATCH (l)-[e:ARRIVES_AT|DEPARTS_FROM]->(:Port)<-[:APPLIES_TO]-(reg2:Regulation)
WHERE type(e) = 'ARRIVES_AT' OR reg2.extremite = 'depart_ou_arrivee'
WITH s, l, h, r0, r1, collect(DISTINCT reg2) AS r2
WITH s, l, h, r0 + r1 + r2 AS regs
UNWIND regs AS reg
WITH DISTINCT s, l, reg
WHERE (reg.min_gt IS NULL OR s.gt >= reg.min_gt)
MATCH (l)-[:DEPARTS_FROM]->(a:Port)
MATCH (l)-[:ARRIVES_AT]->(b:Port)
WITH s, l, reg, a, b,
     b.max_draft_m IS NOT NULL AND s.draft_m > b.max_draft_m AS trop_profond,
     b.max_loa_unlimited <> true AND b.max_loa_m IS NOT NULL AND b.max_loa_m < s.loa_m AS trop_long,
     b.max_draft_m IS NULL OR (b.max_loa_unlimited <> true AND b.max_loa_m IS NULL) AS inconnu
WITH s, l, reg, a, b,
     CASE reg.controle
       WHEN 'epurateur' THEN CASE WHEN s.scrubber = true THEN 'ok' ELSE 'warning' END
       WHEN 'cout' THEN 'ok'
       WHEN 'non_evalue' THEN 'warning'
       WHEN 'seuil_meteo' THEN 'ok'
       WHEN 'volontaire' THEN 'warning'
       WHEN 'duree_escale' THEN CASE WHEN l.stay_h < reg.limit_value THEN 'warning' ELSE 'ok' END
       WHEN 'acces_port' THEN CASE WHEN trop_profond OR trop_long THEN 'violation'
                                   WHEN inconnu THEN 'warning' ELSE 'ok' END
       ELSE 'warning' END AS statut,
     CASE reg.controle
       WHEN 'epurateur' THEN 'épurateur à bord : fioul lourd en mer, gazole marin à quai'
       WHEN 'cout' THEN CASE WHEN a.eu = true AND b.eu = true
            THEN "couverture 100 % (deux ports de l'UE) ; coût compté dans Q-C"
            ELSE 'couverture 50 % (port hors UE) ; coût compté dans Q-C' END
       WHEN 'non_evalue' THEN 'indicateur non calculé par le projet'
       WHEN 'seuil_meteo' THEN 'seuil de sécurité contrôlé par scénario (Q3, Q-D)'
       WHEN 'volontaire' THEN 'zone traversée : réduire à 10-13 noeuds si des cétacés sont signalés (mesure recommandée)'
       WHEN 'duree_escale' THEN CASE WHEN l.stay_h < reg.limit_value
            THEN 'escale de ' + toString(l.stay_h) + ' h, moins de ' + toString(reg.limit_value)
                 + ' h : taxe de ' + toString(reg.montant_eur_pax) + ' EUR par passager, non comptée dans Q-C'
            ELSE 'escale assez longue : taxe non due' END
       WHEN 'acces_port' THEN CASE
            WHEN trop_profond THEN "profondeur insuffisante au port d'arrivée"
            WHEN trop_long THEN "navire trop long pour le port d'arrivée"
            WHEN inconnu THEN 'longueur ou profondeur admise non publiée par le port (Q1 : inconnu)'
            ELSE 'port compatible (Q1)' END
       ELSE 'contrôle non défini' END AS motif,
     CASE WHEN reg.controle = 'cout' THEN
          CASE WHEN a.eu = true AND b.eu = true THEN 1.0 ELSE 0.5 END ELSE null END AS couverture
MERGE (l)-[st:SUBJECT_TO]->(reg)
SET st.status = statut, st.motif = motif, st.couverture = couverture
RETURN count(st) AS n;


// ---------------------------------------------------------------------------------
// ALERTE RÉGLEMENTAIRE (page « Garage » du tableau de bord) : tout ce qui n'est pas ok.
// gravite : 0 = violation, 1 = warning (tri dans src/kg/requetes.py).
// ---------------------------------------------------------------------------------
// @nom ALERTE_REGLEMENTAIRE
MATCH (s:Ship {id: $ship})-[:ASSIGNED_TO]->(:Route {id: $route})-[h:HAS_LEG]->(l:Leg)-[st:SUBJECT_TO]->(reg:Regulation)
WHERE st.status <> 'ok'
RETURN h.seq AS seq, l.troncon AS troncon, reg.id AS regle, reg.name AS nom, reg.type AS type,
       st.status AS statut, st.motif AS motif,
       CASE st.status WHEN 'violation' THEN 0 ELSE 1 END AS gravite
UNION
MATCH (s:Ship {id: $ship})-[:ASSIGNED_TO]->(:Route {id: $route})
MATCH (s)-[st:SUBJECT_TO]->(reg:Regulation)
WHERE st.status <> 'ok'
RETURN 0 AS seq, 'navire' AS troncon, reg.id AS regle, reg.name AS nom, reg.type AS type,
       st.status AS statut, st.motif AS motif,
       CASE st.status WHEN 'violation' THEN 0 ELSE 1 END AS gravite;


// ---------------------------------------------------------------------------------
// Q3. Zones météo sensibles traversées dans un scénario (sujet, 6.6.6)
//     Hs de la zone >= seuil de confort du navire : INCONFORT ; >= Hs_max : DANGER.
// ---------------------------------------------------------------------------------
// @nom Q3_ZONES_SENSIBLES
MATCH (s:Ship {id: $ship})-[:ASSIGNED_TO]->(:Route {id: $route})-[h:HAS_LEG]->(l:Leg)
MATCH (l)-[c:CROSSES]->(w:WeatherZone {scenario: $scenario})
WHERE w.hs_m >= s.hs_comfort_m
RETURN h.seq AS seq, l.troncon AS troncon, w.zone_id AS zone, w.name AS nom,
       w.hs_m AS hs_m, w.hs_mean_m AS hs_moyen_m, w.part_inconfort AS part_inconfort, c.share AS part_troncon,
       CASE WHEN w.hs_m >= s.hs_max_m THEN 'DANGER' ELSE 'INCONFORT' END AS niveau
ORDER BY hs_m DESC, seq;


// ---------------------------------------------------------------------------------
// Q4. Données d'entrée des modèles de RO (format attendu par schedule_audit.py)
//     Hs d'un tronçon = la plus forte des zones traversées dans le scénario (prudence) ;
//     $hs_defaut si aucune zone du scénario n'a de valeur (config.yaml, carburant.hs_defaut_m).
// ---------------------------------------------------------------------------------
// @nom Q4_ENTREES_MODELES
MATCH (:Route {id: $route})-[h:HAS_LEG]->(l:Leg)
MATCH (l)-[:DEPARTS_FROM]->(a:Port)
MATCH (l)-[:ARRIVES_AT]->(b:Port)
OPTIONAL MATCH (l)-[:CROSSES]->(w:WeatherZone {scenario: $scenario})
WITH h, l, a, b, max(w.hs_m) AS hs_zone
RETURN h.seq AS seq, a.id AS from_id, b.id AS to_id, l.distance_nm AS d,
       l.eta_window_start_h AS e, l.eta_window_end_h AS lmax, l.stay_h AS stay,
       coalesce(hs_zone, $hs_defaut) AS hs
ORDER BY seq;

// Horaire publié lu dans le graphe (étape E4) : heures UTC des tronçons, pour l'audit Q-C.
// Avec Q4, il remplace entièrement les fichiers de E1 (entrees_provisoires de schedule_audit.py).
// @nom HORAIRE_PUBLIE
MATCH (:Route {id: $route})-[h:HAS_LEG]->(l:Leg)
MATCH (l)-[:DEPARTS_FROM]->(a:Port)
MATCH (l)-[:ARRIVES_AT]->(b:Port)
RETURN h.seq AS seq, a.id AS from_id, b.id AS to_id, l.depart_utc AS depart_utc,
       l.arrivee_utc AS arrivee_utc, l.stay_h AS stay
ORDER BY seq;


// ---------------------------------------------------------------------------------
// Zones d'un scénario météo : écriture (chargeur, et contrôle du script de vérification).
// $zones : liste de {zone_id, hs_m, hs_mean_m, part_inconfort, n_noeuds, periode_debut,
// periode_fin, source}. Chaque zone du scénario reprend le rectangle de sa zone de
// référence, et chaque CROSSES de référence est recopié avec la même part.
// ---------------------------------------------------------------------------------
// @nom ZONES_SCENARIO_ECRIRE
UNWIND $zones AS z
MATCH (ref:WeatherZone {id: z.zone_id, scenario: 'reference'})
MERGE (w:WeatherZone {id: z.zone_id + '@' + $scenario})
SET w.zone_id = z.zone_id, w.name = ref.name, w.scenario = $scenario,
    w.lat_min = ref.lat_min, w.lat_max = ref.lat_max, w.lon_min = ref.lon_min, w.lon_max = ref.lon_max,
    w.hs_m = z.hs_m, w.hs_mean_m = z.hs_mean_m, w.part_inconfort = z.part_inconfort,
    w.n_noeuds = z.n_noeuds, w.periode_debut = z.periode_debut, w.periode_fin = z.periode_fin,
    w.source = z.source
WITH ref, w
MATCH (l:Leg)-[c:CROSSES]->(ref)
MERGE (l)-[c2:CROSSES]->(w)
SET c2.share = c.share
RETURN count(DISTINCT w) AS zones, count(c2) AS crosses;

// @nom ZONES_SCENARIO_SUPPRIMER
MATCH (w:WeatherZone {scenario: $scenario})
WHERE $scenario <> 'reference'
DETACH DELETE w;


// ---------------------------------------------------------------------------------
// Q5. Écriture d'un résultat de scénario (comparaison dans le tableau de bord), plus la
//     relation vers ce qui l'a déclenché (piste de Peng et al., décision du 18 novembre
//     2026) : (Scenario)-[:TRIGGERED_BY {motif}]->(WeatherZone | Regulation | Port).
//     $kpis : dictionnaire d'indicateurs (nombres ou textes) ; $declencheurs : liste de
//     {id, motif}. Un déclencheur introuvable est simplement ignoré (compté dans la sortie).
// ---------------------------------------------------------------------------------
// @nom Q5_ECRIRE_SCENARIO
MERGE (sc:Scenario {id: $sid})
SET sc += $kpis
WITH sc
MATCH (r:Route {id: $route})
MERGE (sc)-[:EVALUATES]->(r)
WITH sc
UNWIND $declencheurs AS d
MATCH (n)
WHERE (n:WeatherZone OR n:Regulation OR n:Port) AND n.id = d.id
MERGE (sc)-[t:TRIGGERED_BY]->(n)
SET t.motif = d.motif
RETURN count(t) AS declencheurs_ecrits;

// Trace d'un scénario : ce qui l'a déclenché, et les tronçons concernés (requête de chemin
// pour la page « Drapeau rouge » et la trace de l'assistant de briefing, section 9).
// @nom TRACE_SCENARIO
MATCH (sc:Scenario {id: $sid})-[t:TRIGGERED_BY]->(n)
OPTIONAL MATCH (l:Leg)-[:CROSSES|ARRIVES_AT|SUBJECT_TO]->(n)
WITH sc, t, n, l ORDER BY l.seq
RETURN sc.id AS scenario, labels(n)[0] AS type, n.id AS declencheur, t.motif AS motif,
       collect(DISTINCT l.troncon) AS troncons
ORDER BY declencheur;

// Graphe des décisions (page « Red flag », D-E6-26) : chaque scénario et ses flèches sortantes,
// EVALUATES vers la route, TRIGGERED_BY vers ce qui l'a déclenché (zone, port, règle). Même
// contenu que la requête de Neo4j Browser « MATCH p=(sc:Scenario)-[:TRIGGERED_BY|EVALUATES]->(n) RETURN p »,
// une ligne par flèche. Graphe orienté biparti : les scénarios sont des sources, le reste des puits.
// @nom GRAPHE_DECISIONS
MATCH (sc:Scenario)-[r:TRIGGERED_BY|EVALUATES]->(n)
RETURN sc.id AS scenario, properties(sc) AS kpis, type(r) AS rel, r.motif AS motif,
       labels(n)[0] AS type, n.id AS cible, n.name AS nom
ORDER BY scenario, rel, cible;

// @nom SCENARIO_SUPPRIMER
MATCH (sc:Scenario {id: $sid})
DETACH DELETE sc;


// ---------------------------------------------------------------------------------
// PARCOURS DE LA BOUCLE par NEXT (piste de Suo et al.) : partie 2, parcours de graphe.
// Depuis le premier tronçon, 5 arcs NEXT mènent au dernier ; distances et escales sommées.
// ---------------------------------------------------------------------------------
// @nom PARCOURS_BOUCLE
MATCH (:Route {id: $route})-[:HAS_LEG {seq: 1}]->(t1:Leg)
MATCH p = (t1)-[:NEXT*5]->(fin:Leg)
RETURN [x IN nodes(p) | x.troncon] AS troncons,
       reduce(d = 0.0, x IN nodes(p) | d + x.distance_nm) AS distance_nm,
       reduce(e = 0.0, k IN relationships(p) | e + k.escale_h) AS escales_h,
       fin.troncon AS dernier;

// @nom BOUCLE_FERMEE
MATCH (a:Leg)-[n:NEXT {croisiere_suivante: true}]->(b:Leg)
RETURN a.troncon AS de, b.troncon AS vers, n.port_id AS port, n.escale_h AS escale_h;


// ---------------------------------------------------------------------------------
// INVENTAIRE : nombre de noeuds par étiquette et de relations par type (script de contrôle).
// ---------------------------------------------------------------------------------
// @nom INVENTAIRE_NOEUDS
MATCH (n)
RETURN labels(n)[0] AS etiquette, count(*) AS n
ORDER BY etiquette;

// @nom INVENTAIRE_RELATIONS
MATCH ()-[r]->()
RETURN type(r) AS relation, count(*) AS n
ORDER BY relation;

// @nom TOUT_SUPPRIMER
MATCH (n)
DETACH DELETE n;

// ---------------------------------------------------------------------------------
// APERÇU DU GRAPHE (tableau de bord, page Garage, E6 bis, D-E6-25) : le sous-graphe du navire
// et de sa boucle, relation par relation (une ligne = une arête orientée a -[rel]-> b).
// Nœuds et relations imposés par le sujet (Ship, Port, Regulation, WeatherZone, Route, Leg ;
// DEPARTS_FROM, ARRIVES_AT, CROSSES, SUBJECT_TO, APPLIES_TO), plus ASSIGNED_TO, HAS_LEG et
// COMPATIBLE_WITH (Q1). Zones de référence seulement (pas les copies des scénarios) ; la grille
// (Waypoint, NEXT : 400 nœuds) est montrée à part, page Red flag.
// Dans Neo4j Browser : :param ship => 'IMO9760512' ; :param route => 'BOUCLE_LGN_2026'.
// Pour la vue Browser, remplacer chaque RETURN par RETURN a, r, b (même filtre).
// ---------------------------------------------------------------------------------
// @nom APERCU_GRAPHE
MATCH (a:Ship {id: $ship})-[r:ASSIGNED_TO]->(b:Route {id: $route})
RETURN 'Ship' AS a_type, a.id AS a_id, a.name AS a_nom, type(r) AS rel, 'Route' AS b_type, b.id AS b_id,
       b.name AS b_nom, null AS part
UNION ALL
MATCH (a:Route {id: $route})-[r:HAS_LEG]->(b:Leg)
RETURN 'Route' AS a_type, a.id AS a_id, a.name AS a_nom, type(r) AS rel, 'Leg' AS b_type, b.id AS b_id,
       b.troncon AS b_nom, null AS part
UNION ALL
MATCH (:Route {id: $route})-[:HAS_LEG]->(a:Leg)-[r:DEPARTS_FROM|ARRIVES_AT]->(b:Port)
RETURN 'Leg' AS a_type, a.id AS a_id, a.troncon AS a_nom, type(r) AS rel, 'Port' AS b_type, b.id AS b_id,
       b.name AS b_nom, null AS part
UNION ALL
MATCH (:Route {id: $route})-[:HAS_LEG]->(a:Leg)-[r:CROSSES]->(b:WeatherZone {scenario: 'reference'})
RETURN 'Leg' AS a_type, a.id AS a_id, a.troncon AS a_nom, type(r) AS rel, 'WeatherZone' AS b_type, b.id AS b_id,
       b.name AS b_nom, r.share AS part
UNION ALL
MATCH (:Route {id: $route})-[:HAS_LEG]->(a:Leg)-[r:CROSSES|SUBJECT_TO]->(b:Regulation)
RETURN 'Leg' AS a_type, a.id AS a_id, a.troncon AS a_nom, type(r) AS rel, 'Regulation' AS b_type, b.id AS b_id,
       b.name AS b_nom, r.share AS part
UNION ALL
MATCH (a:Ship {id: $ship})-[r:SUBJECT_TO|COMPATIBLE_WITH]->(b)
RETURN 'Ship' AS a_type, a.id AS a_id, a.name AS a_nom, type(r) AS rel, labels(b)[0] AS b_type, b.id AS b_id,
       b.name AS b_nom, null AS part
UNION ALL
MATCH (:Route {id: $route})-[:HAS_LEG]->(:Leg)-[:DEPARTS_FROM]->(p:Port)
WITH DISTINCT p
MATCH (a:Regulation)-[r:APPLIES_TO]->(p)
RETURN 'Regulation' AS a_type, a.id AS a_id, a.name AS a_nom, type(r) AS rel, 'Port' AS b_type, p.id AS b_id,
       p.name AS b_nom, null AS part
UNION ALL
MATCH (a:Regulation)-[r:APPLIES_TO]->(b:WeatherZone {scenario: 'reference'})
RETURN 'Regulation' AS a_type, a.id AS a_id, a.name AS a_nom, type(r) AS rel, 'WeatherZone' AS b_type,
       b.id AS b_id, b.name AS b_nom, null AS part;
