# Annexe : un horaire impossible résolu à la main (Phase I et lemme de Farkas)

> Étape E5b (15 novembre 2026). Exemple jouet pour l'annexe du rapport ; à recopier en LaTeX en E7.
> Cours : Programmation Linéaire (PL), partie 1 ; Phase I / Phase II et lemme de Farkas (C. Gonzales).
> Le même exemple est dans le code (`src/models/infeasibility.py`, fonction `exemple_jouet`) et les
> chiffres ci-dessous sont contrôlés par `tests/test_infeasibility.py`.

## 1. Le problème

Une traversée, une escale. Heures comptées depuis l'appareillage. Variables : A = heure d'arrivée,
D = heure de départ de l'escale ; A, D ≥ 0.

| | Contrainte | Sens pour le commandant |
|---|---|---|
| (1) | A ≥ 16 | mer forte : la traversée dure au moins 16 h |
| (2) | D − A ≥ 7 | escale d'au moins 7 h (débarquer et rembarquer) |
| (3) | D ≤ 22 | départ au plus tard à la 22ᵉ heure |

C'est la forme réduite du scénario « mer très forte » du projet (18,61 h de mer, 7,19 h d'escale,
départ au plus tard à la 24ᵉ heure), avec des nombres ronds.

## 2. Forme standard et variables artificielles

Variables d'excédent s₁, s₂ (contraintes ≥), variable d'écart s₃ (contrainte ≤) :

```
 A      − s1           = 16
−A + D       − s2      = 7
     D            + s3 = 22        A, D, s1, s2, s3 ≥ 0
```

La base évidente (s₁, s₂, s₃) n'est pas réalisable : s₁ = −16, s₂ = −7. On ajoute une variable
artificielle a₁, a₂ ≥ 0 aux lignes (1) et (2) (b ≥ 0, donc coefficient +1). La ligne (3) n'en a pas
besoin : son écart s₃ = 22 convient (remarque du cours).

```
 A      − s1 + a1      = 16
−A + D       − s2 + a2 = 7
     D            + s3 = 22
```

**Phase I :** min a₁ + a₂, écrit comme dans le cours max w = −a₁ − a₂.

## 3. Simplexe (dictionnaires)

**Dictionnaire 1.** Base (a₁, a₂, s₃) = (16, 7, 22).

```
a1 = 16 − A + s1
a2 = 7 + A − D + s2
s3 = 22 − D
w  = −23 + D − s1 − s2
```

D entre (seul coefficient positif). Rapports : a₂ : 7 ; s₃ : 22. **a₂ sort.**

**Dictionnaire 2.** D = 7 + A + s₂ − a₂.

```
a1 = 16 − A + s1
D  = 7 + A + s2 − a2
s3 = 15 − A − s2 + a2
w  = −16 + A − s1 − a2
```

A entre. Rapports : a₁ : 16 ; s₃ : 15. **s₃ sort.**

**Dictionnaire 3.** A = 15 − s₂ + a₂ − s₃.

```
A  = 15 − s2 + a2 − s3
D  = 22 − s3
a1 = 1 + s1 + s2 − a2 + s3
w  = −1 − s1 − s2 − s3
```

Tous les coefficients de w sont ≤ 0 : optimum. **w\* = −1, donc min (a₁ + a₂) = 1 > 0.**

**Conclusion (proposition du cours) : le problème d'origine n'a pas de solution réalisable.** La
meilleure tentative est A = 15, D = 22, et il reste a₁ = 1 : il manque une heure à la traversée.

## 4. Le certificat de Farkas

Dans le dernier dictionnaire, s₁, s₂ et s₃ ont le coefficient −1 dans w : les trois contraintes
entrent avec le même poids dans la preuve. On les additionne, (3) écrite −D ≥ −22 :

```
(1)   A      ≥ 16
(2)  −A + D  ≥ 7
(3)      −D  ≥ −22
-----------------
somme    0   ≥ 1      impossible
```

**Dans la forme du cours.** Lemme de Farkas : « (Mx ≥ 0 ⇒ cᵀx ≥ 0) ⟺ il existe v ≥ 0 tel que
vᵀM = cᵀ ». On pose Ā la matrice de la forme standard (colonnes A, D, s₁, s₂, s₃), b = (16, 7, 22),
puis M = Āᵀ, c = b, v = (A, D, s₁, s₂, s₃).

```
      A   D  s1  s2  s3
Ā = [ 1   0  −1   0   0 ]        b = (16, 7, 22)
    [−1   1   0  −1   0 ]
    [ 0   1   0   0   1 ]
```

L'énoncé de droite (« il existe v ≥ 0 tel que Āv = b ») dit que l'horaire est réalisable. Il est
faux si l'énoncé de gauche est faux, c'est-à-dire s'il existe y tel que Āᵀy ≥ 0 et bᵀy < 0.
Avec **y = (−1, −1, 1)** :

- Āᵀy = (−1 + 1 ; −1 + 1 ; 1 ; 1 ; 1) = (0, 0, 1, 1, 1) ≥ 0 ;
- bᵀy = −16 − 7 + 22 = **−1 < 0**.

Le certificat se vérifie par un produit de matrices, sans solveur.

**Lien avec la dualité.** Le dual de la Phase I (min a₁ + a₂) a pour optimum y\* = (1, 1, −1) et
bᵀy\* = 16 + 7 − 22 = 1 = valeur de la Phase I (dualité forte). Le certificat est y = −y\*.

**Signe avec le solveur (notes 5.0 bis).** HiGHS, appelé par PuLP, renvoie `pi` = (1, 1, −1) que la
Phase I soit écrite « min a₁ + a₂ » ou « max −a₁ − a₂ » (convention de minimisation). CBC renvoie
(−1, −1, 1) pour l'écriture max. Le code oriente donc y par la dualité forte (bᵀy = valeur de la
Phase I) avant de vérifier le certificat.

## 5. Lecture pour le commandant

« Seize heures de mer, sept heures d'escale, départ au plus tard à la vingt-deuxième heure : il
manque une heure. Il suffit de lever une seule de ces trois exigences d'une heure : aller plus vite
(15 h de mer), raccourcir l'escale (6 h) ou partir une heure plus tard (23ᵉ heure). »

Vérification : avec D ≤ 23, la Phase I vaut 0 (A = 16, D = 23).
