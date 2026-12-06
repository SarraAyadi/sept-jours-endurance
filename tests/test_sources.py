"""Sources et références (D-E6-31) : un registre cohérent, des liens bien formés, une page qui s'affiche."""
from __future__ import annotations

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]


def test_registre_coherent():
    from app.sources import ORIGINES, PAGES, SECTIONS, SOURCES, par_page
    sections = {k for k, _, _ in SECTIONS}
    for i, s in SOURCES.items():
        assert s["section"] in sections, i
        assert s["court"] and s["titre"] and s["repris"], i
        assert s["url"] is None or s["url"].startswith("https://"), i
        assert set(s["ou"]) <= set(PAGES), i
    assert [g[0] for g in ORIGINES] == ["telecharge", "recopie", "calcule"]
    for _, _, _, entrees in ORIGINES:
        for e in entrees:
            assert set(e["ids"]) <= set(SOURCES) and set(e["pages"]) <= set(PAGES), e["fichiers"]
            assert e["url"] is None or e["url"].startswith("https://"), e["fichiers"]
            assert e["garde"] or e["pourquoi"], e["fichiers"]          # pas gardé : on dit pourquoi
    assert [i for i, _, _ in par_page(1) if i.startswith("D")][:3] == ["D4", "D5", "D6"]     # ordre naturel


def test_citations_des_pages_existent():
    """Chaque commun.cite("X") des pages vise une source du registre ; chaque chapitre a son bloc."""
    from app.sources import SOURCES
    for n, f in enumerate(sorted((RACINE / "app" / "vues").glob("[1-5]_*.py")), start=1):
        texte = f.read_text(encoding="utf-8")
        for appel in re.findall(r"commun\.cite\(([^)]*)\)", texte):
            for i in re.findall(r'"([A-Z]+\d+)"', appel):
                assert i in SOURCES, (f.name, i)
        assert f"commun.sources_chapitre({n})" in texte, f.name


def test_cite_et_bloc(monkeypatch):
    import streamlit as st

    from app import commun
    assert 'href="https://www.sys-ele.com/EN/Y2024/V46/I12/4116"' in commun.cite("A2")
    assert 'target="_blank"' in commun.cite("A2") and "<sup>A2</sup>" in commun.cite("A2")
    assert "<span" in commun.cite("C1")                          # pas de lien pour un cours : pas de faux lien
    pris = []
    monkeypatch.setattr(st, "markdown", lambda x, **k: pris.append(x))
    commun.sources_chapitre(1)
    assert pris[0].count("Port authorities") == 1 and 'href="sources"' in pris[0]


def test_page_sources_s_affiche():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(RACINE / "app" / "vues" / "6_Sources.py"), default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    html = " ".join(m.value for m in at.markdown)
    assert html.count('<tr id="src-') == 53 and "Where the data comes from" in html
    # 3 « not kept » depuis E8 (6/12/2026) : resultats/ et la météo de la grille entrent dans le dépôt (D-E8-01)
    assert html.count("not kept") == 3 and "Downloaded" in html and "Computed by our scripts" in html


def test_chaque_lien_interne_mene_a_une_ancre(monkeypatch):
    """Chaque lien « sources#… » des 5 chapitres (sources et données) vise une ancre qui existe sur la page."""
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    from app import commun
    at = AppTest.from_file(str(RACINE / "app" / "vues" / "6_Sources.py"), default_timeout=60)
    at.run()
    page = " ".join(m.value for m in at.markdown)
    ancres = set(re.findall(r'id="([^"]+)"', page))
    for cible in re.findall(r'href="#([^"]+)"', page):                   # liens internes de la page
        assert cible in ancres, cible
    pris = []
    monkeypatch.setattr(st, "markdown", lambda x, **k: pris.append(x))
    for n in range(1, 6):
        commun.sources_chapitre(n)
    liens = re.findall(r'href="sources#([^"]+)"', " ".join(pris))
    assert len(liens) >= 20
    for cible in liens:
        assert cible in ancres, cible
    assert "Data used here" in pris[1]                                   # le Calendar a ses fichiers
