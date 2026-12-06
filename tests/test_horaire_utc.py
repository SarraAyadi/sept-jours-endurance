"""Test de src/data/horaire_utc.py : conversion en UTC et totaux de 00.8 (110 h en mer, 58 h à quai).

Lancement : python -m pytest tests/test_horaire_utc.py -q
"""
import shutil
import sys
import tempfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import pandas as pd

from src.data import horaire_utc as hu


def test_horaire_utc():
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "data").mkdir()
        shutil.copy(RACINE / "data" / "horaire_publie_local.csv", Path(tmp) / "data")
        hu.main([], racine=Path(tmp))
        tr = pd.read_csv(Path(tmp) / "data" / "troncons_horaire_utc.csv")
        esc = pd.read_csv(Path(tmp) / "data" / "horaire_publie_utc.csv")
        assert tr.depart_croisiere.nunique() == 19                       # 4 juin au 8 octobre 2026
        assert (tr.groupby("depart_croisiere").mer_h.sum() == 110).all()
        assert (esc.groupby("depart_croisiere").escale_h.sum() == 58).all()
        t1 = tr[(tr.depart_croisiere == "2026-06-04") & (tr.troncon == "T1")].iloc[0]
        assert t1.depart_utc == "2026-06-04T17:00Z" and t1.arrivee_utc == "2026-06-05T07:00Z"   # 18:00 Tunis, 09:00 Palerme
        assert (esc[esc.port_id != "TNLGN"].decalage_utc_h == 2).all()    # heure d'été toute la saison
        assert (esc[esc.port_id == "TNLGN"].decalage_utc_h == 1).all()


if __name__ == "__main__":
    test_horaire_utc()
    print("OK  test_horaire_utc")
