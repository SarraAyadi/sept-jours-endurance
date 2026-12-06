# Étape E5 : réagir sur la météo réelle (Q-B, Q-D)

| Rejeu | Hs_max (m) | F | Retour à l'heure publiée | Attente (h) | Arrivée au plus tôt (h) | Q-B |
|---|---|---|---|---|---|---|
| harry | 5,0 | aucun | possible | – | – | boucle publiée |
| harry | 4,0 | ESBCN ESPMI ESTAR ESVLC | impossible | 18 | – | Barcelone supprimée |
| harry | 3,5 | ESBCN ESPMI ESTAR ESVLC | impossible | 24 | – | Barcelone supprimée |
| 2005-01-13 | 5,0 | aucun | impossible | 12 | +4,93 | boucle publiée |
| 2005-01-13 | 4,0 | aucun | impossible | 23 | +16,47 | boucle publiée |
| 2005-01-13 | 3,5 | aucun | impossible | 71 | +56,31 | boucle publiée |
| 2003-01-30 | 5,0 | aucun | impossible | 10 | +3,81 | boucle publiée |
| 2003-01-30 | 4,0 | aucun | impossible | 24 | +16,92 | boucle publiée |
| 2003-01-30 | 3,5 | aucun | impossible | 27 | +20,17 | boucle publiée |

- harry, Hs_max = 4,0 m : Phase I du retour non calculée : départ de Marseille, tronçon hors de l'horaire publié (dernière escale prévue fermée).
- harry, Hs_max = 3,5 m : Phase I du retour non calculée : départ de Marseille, tronçon hors de l'horaire publié (dernière escale prévue fermée).

Seuil de bascule par tronçon, à l'heure publiée (m) : l'outil ferme le passage sous cette valeur.

| Rejeu | T1 | T2 | T3 | T4 | T5 | T6 |
|---|---|---|---|---|---|---|
| harry | 0,90 | 0,60 | 1,16 | 2,88 | 4,04 | 3,64 |
| 2005-01-13 | 0,70 | 0,56 | 0,98 | 0,60 | 0,46 | 6,66 |
| 2003-01-30 | 2,78 | 2,10 | 2,12 | 2,28 | 2,66 | 5,96 |

## Décisions réelles pendant Harry (sans embellir)

- Silver Muse (Silversea), La Valette → Tunis-La Goulette (départ 2026-01-19T17:00Z, H) : la compagnie a renoncé à ce passage. L'outil le ferme dès que Hs_max est sous 5,34 m : d'accord avec Hs_max = 5,0, 4,0, 3,5 m. Attente de l'outil à Hs_max = 5,0 m : 32 h, contre au moins 34 h en réalité.
- Silver Muse (Silversea), Tunis-La Goulette → Cagliari (départ 2026-01-20T17:00Z, H) : la compagnie a renoncé à ce passage. L'outil le ferme dès que Hs_max est sous 5,20 m : d'accord avec Hs_max = 5,0, 4,0, 3,5 m.
- MSC World Europa (MSC), Naples → La Valette (départ 2026-01-20T17:00Z, H) : la compagnie a renoncé à ce passage. L'outil le ferme dès que Hs_max est sous 4,50 m : d'accord avec Hs_max = 4,0, 3,5 m.
- MSC World Europa (MSC), Naples → Palerme (départ 2026-01-20T17:00Z, H) : la compagnie a fait ce passage. L'outil le garde ouvert tant que Hs_max ≥ 4,60 m : d'accord avec Hs_max = 5,0 m.
