"""Scripts des figures Neo4j (D-E6-32) : ils relisent les exports de Neo4j Browser et redonnent les figures."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
B = RACINE / "data" / "neo4j_browser" / "graphe_boucle_2026-11-24.csv"
D = RACINE / "data" / "neo4j_browser" / "graphe_decisions_2026-11-27.csv"


@pytest.mark.parametrize("script, export, attendu", [
    ("figure_neo4j.py", B, "21 arêtes"),
    ("figure_neo4j_browser.py", B, "19 nœuds, 28 relations"),
    ("figure_neo4j_decisions.py", D, "32 nœuds, 71 relations"),
    ("figure_neo4j_decisions_browser.py", D, "32 nœuds, 71 relations"),
])
def test_figure(script, export, attendu, tmp_path):
    sortie = tmp_path / "figure.png"
    r = subprocess.run([sys.executable, str(RACINE / "outils" / "figures" / script), str(export), str(sortie)],
                       capture_output=True, text=True, encoding="utf-8", timeout=180,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})            # console Windows : UTF-8
    assert r.returncode == 0, r.stderr
    assert attendu in r.stdout
    svg = sortie.with_suffix(".svg").read_text(encoding="utf-8")
    assert svg.startswith("<svg") and "Figure" in svg
