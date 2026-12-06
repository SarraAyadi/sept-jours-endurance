"""Clé de lecture sous chaque visuel (D-E6-27) : échantillons dessinés, constats numérotés, pas de paragraphe."""
from __future__ import annotations

import re

FORMES = ["trait", "epais", "fin", "tirets", "points", "rond", "rond-plein", "double", "carre-plein", "cadre",
          "cadre-tirets", "cadre-double", "losange", "losange-vide", "ellipse", "hachures", "triangle", "navire",
          "croix", "fleche", "texte:4.0"]


def test_cle_de_lecture(monkeypatch):
    import streamlit as st

    from app import commun
    pris = []
    monkeypatch.setattr(st, "markdown", lambda x, **k: pris.append(x))
    commun.cle_de_lecture([(f, "#16324f", f"meaning of {f}") for f in FORMES] + [("degrade", "#fff,#000", "scale")],
                          ["one <b>short</b> line", "a second line"])
    commun.cle_de_lecture([("trait", "#2a6f73", "only a key")])
    html, seule = pris
    assert html.count('class="cle-l"') == len(FORMES) + 1 and html.count("<li>") == 2
    assert "How to read" in html and "What it shows" in html
    assert 'class="cle seule"' in seule and "What it shows" not in seule
    for f in FORMES[:-3]:                                    # chaque forme a son propre dessin
        assert re.search(r'<span class="cle-e"><i style="[^"]+"></i></span><span>meaning of ' + re.escape(f), html), f


def test_pages_ont_une_cle():
    """Chaque page appelle la clé de lecture sous ses visuels."""
    from pathlib import Path
    racine = Path(__file__).resolve().parents[1] / "app" / "vues"
    attendu = {"1_Garage.py": 5, "2_Calendrier.py": 2, "3_Reglages.py": 5, "4_Drapeau_rouge.py": 5, "5_Briefing.py": 2}
    for f, n in attendu.items():
        assert (racine / f).read_text(encoding="utf-8").count("commun.cle_de_lecture(") >= n, f


def test_chaque_graphe_a_une_introduction():
    """D-E6-28 : une ou deux phrases avant chaque visuel, pour qui découvre l'application seul."""
    from pathlib import Path
    racine = Path(__file__).resolve().parents[1] / "app" / "vues"
    attendu = {"1_Garage.py": 4, "2_Calendrier.py": 2, "3_Reglages.py": 5, "4_Drapeau_rouge.py": 5, "5_Briefing.py": 2}
    for f, n in attendu.items():
        assert (racine / f).read_text(encoding="utf-8").count("commun.intro(") >= n, f
