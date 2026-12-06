# Étape E3 : calendrier climatique (Q-A)

Seuil de confort 2,5 m ; ERA5-Ocean 1996–2025 ; part du tronçon (D-E3-01) ; lissage sur 3 semaines ; intervalles à 95 % par rééchantillonnage des années.

## Contrôle E1.0 (00.11)

- P par mois, 6 cellules d'E1.0 : écart maximal **0,0 point(s)**.
- Contraste hiver / saison (4 juin – 8 oct.) et intervalle : écart maximal **0,0 point(s)**.

## Contraste hiver / saison réelle

| Tronçon | E1.0, 4 juin–8 oct. | E1.0, 4 juin–15 oct. | Part du tronçon, 4 juin–15 oct. |
|---|---|---|---|
| T1 La Goulette → Palerme | 24,1 [20,9 ; 27,5] (saison 2,8 %) | 23,7 [20,5 ; 27,1] (saison 3,1 %) | 17,0 [14,6 ; 19,5] (saison 1,8 %) |
| T2 Palerme → Naples | 15,3 [13,4 ; 17,3] (saison 1,3 %) | 15,0 [13,1 ; 17,0] (saison 1,5 %) | 13,9 [12,0 ; 15,8] (saison 1,4 %) |
| T3 Naples → Livourne | 8,9 [7,3 ; 10,6] (saison 0,7 %) | 8,8 [7,3 ; 10,6] (saison 0,8 %) | 7,6 [6,3 ; 9,0] (saison 1,3 %) |
| T4 Livourne → Marseille | 11,6 [9,7 ; 13,5] (saison 1,4 %) | 11,5 [9,6 ; 13,4] (saison 1,5 %) | 15,2 [13,4 ; 17,0] (saison 3,4 %) |
| T5 Marseille → Barcelone | 22,9 [19,7 ; 26,2] (saison 3,4 %) | 22,4 [19,2 ; 25,7] (saison 3,9 %) | 17,6 [15,3 ; 19,9] (saison 6,3 %) |
| T6 Barcelone → La Goulette | 31,0 [27,4 ; 34,5] (saison 6,1 %) | 30,6 [26,9 ; 34,2] (saison 6,5 %) | 22,0 [19,4 ; 24,6] (saison 4,3 %) |

## Calendrier

- Meilleure semaine : **S33** (à partir du 13/08) : 0,08 tronçon en mer forte par croisière [0,05 ; 0,12].
- Pire semaine : **S5** (à partir du 29/01) : 1,26 [1,02 ; 1,51].
- Saison réelle (S23 à S41) : 0,18 tronçon en moyenne ; de 0,08 à 0,40.
- Semaines navigables sur les 6 tronçons, d'un seul tenant autour de la saison : **S18 à S41**.
- Fenêtre de 19 semaines la plus calme : **S19 à S37** (moyenne 0,157 contre 0,184 pour la saison réelle) ; début retrouvé en S23 dans 0 % des tirages ; intervalle du début : S18 à S21.

## Niveau de la pire semaine de saison, par tronçon (règle « navigable », D-E3-03)

- T1 La Goulette → Palerme : 4,9 %
- T2 Palerme → Naples : 3,9 %
- T3 Naples → Livourne : 2,7 %
- T4 Livourne → Marseille : 8,1 %
- T5 Marseille → Barcelone : 12,1 %
- T6 Barcelone → La Goulette : 10,4 %

## Sensibilité du seuil (± 20 %)

| seuil_m | saison_moyenne | hiver_moyenne | meilleure_semaine | meilleure_valeur | pire_semaine | pire_valeur | fenetre_navigable | semaines_navigables_hors_saison | fenetre_calme | decalage_fenetre_calme | part_tirages_saison |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2,000 | 0,403 | 1,746 | 33 | 0,240 | 48 | 1,948 | 18 à 41 | 5 | 19 à 37 | -4 | 0,000 |
| 2,500 | 0,184 | 1,127 | 33 | 0,085 | 5 | 1,259 | 18 à 41 | 5 | 19 à 37 | -4 | 0,000 |
| 3,000 | 0,081 | 0,684 | 33 | 0,023 | 5 | 0,768 | 17 à 41 | 6 | 18 à 36 | -5 | 0,000 |

## Hs de saison par tronçon (pour Q-C, E4)

| troncon | hs_moy_moyenne_m | hs_moy_mediane_m | hs_moy_p90_m | hs_max_p90_m | n_cellules | jours_cellules |
|---|---|---|---|---|---|---|
| T1 | 0,62 | 0,48 | 1,20 | 1,56 | 3 | 12060 |
| T2 | 0,53 | 0,40 | 1,06 | 1,40 | 3 | 12060 |
| T3 | 0,51 | 0,39 | 1,01 | 1,40 | 5 | 20100 |
| T4 | 0,66 | 0,50 | 1,36 | 1,88 | 4 | 16080 |
| T5 | 0,74 | 0,53 | 1,53 | 2,16 | 3 | 12060 |
| T6 | 0,77 | 0,61 | 1,48 | 1,92 | 8 | 32160 |
