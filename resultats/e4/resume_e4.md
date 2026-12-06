# Étape E4 : régler (Q-E, Q-C) sur les données du graphe

Entrées : Q4 et HORAIRE_PUBLIE (Neo4j), identiques aux fichiers de E1 (écart 0.0e+00).
Hs par tronçon (saison E3) : T1 0,62, T2 0,53, T3 0,51, T4 0,66, T5 0,74, T6 0,77 m.

Q-E : Débarquement : 2400 passagers par heure au mieux ; goulot : navire -> passerelle_arriere (1200), navire -> passerelle_avant (1200).
Embarquement : 1500 passagers par heure au mieux ; goulot : hall -> controle_surete (1500).
Pour 5714 passagers : 2.38 h pour descendre, 3.81 h pour remonter, 1.00 h d'opérations fixes : escale d'au moins 7.19 h (H).
Élargir un arc qui n'est pas dans le goulot ne fait pas gagner une minute.

| Indicateur | Horaire publié | A. 110 h de mer fixées | B. Escales raccourcies (borne haute) |
|---|---|---|---|
| Heures en mer | 110,0 | 110,0 | 120,6 |
| Heures à quai (5 escales) | 48,0 | 48,0 | 38,4 |
| Carburant en mer (t) | 608,0 | 600,6 | 578,9 |
| Coût en mer (USD) | 526 982 | 519 661 | 500 492 |
| Coût à quai, hors Marseille branché (USD) | 189 731 | 189 731 | 151 737 |
| Coût total (USD) | 716 713 | 709 392 | 652 229 |
| Gain par croisière (USD) | 0 | 7 321 | 64 484 |
| Gain (%) | 0,00 | 1,02 | 9,00 |

Escales saturées (variante B) : ITPMO, FRMRS

- Palerme : l'escale est à son plancher de 7,19 h (débarquement et embarquement) : chaque heure d'escale ajoutée ici coûte 5 101 USD ; on accoste à la dernière heure permise (08:00Z) : le droit d'arriver une heure plus tard vaudrait 513 USD par croisière.
- Marseille : l'escale est à son plancher de 7,19 h (débarquement et embarquement) : chaque heure d'escale ajoutée ici coûte 1 320 USD ; on accoste à la dernière heure permise (09:00Z) : le droit d'arriver une heure plus tard vaudrait 1 663 USD par croisière.

Variante A :
- Boucle : les 110 h de mer sont tenues ; une heure de mer de plus (retour à La Goulette une heure plus tard) ferait gagner 1 110 USD par croisière.

Repère Hs = 0,5 m (H, E4a) : publié 605,7 t ; A 598,3 t, gain 7 302 USD ; B 577,0 t, gain 64 165 USD.

