"""Tableau de bord « mur des stands » : 5 pages, 5 chapitres d'une histoire (étapes E6 et E6 bis).

Lancement (PowerShell, à la racine du dépôt, environnement virtuel activé ; Neo4j lancé si possible) :
    streamlit run app/streamlit_app.py
puis http://localhost:8501. Sans réseau extérieur : tout est lu sur la machine.

E6 bis : écran en anglais avec des mots simples (D-E6-10) ; titres sans terme du sujet (D-E6-11) ;
ordre de l'histoire Garage → Calendar → Tuning → Red flag → Briefing, le Garage ouvre (D-E6-12) ;
adresses en anglais (D-E6-18). Au démarrage, tout ce qui est lent est préparé une fois
(préchauffage) : les pages répondent ensuite immédiatement pendant la démonstration.
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="7 days of endurance · MSC Meraviglia", layout="wide", initial_sidebar_state="collapsed")

from app import commun, prechauffage  # noqa: E402

PAGES = [st.Page(fichier, title=f"{n} · {nom}", url_path=adresse or "garage", default=(n == 1))
         for n, nom, fichier, adresse in commun.CHAPITRES]
PAGES.append(st.Page("vues/6_Sources.py", title="Sources", url_path="sources"))   # annexe hors de la route (D-E6-31)

nav = st.navigation(PAGES, position="hidden")          # la route du voyage sert de menu (D-E6-23)
st.session_state["_page_courante"] = nav.url_path       # sert à app/commun.situation (pages 4 et 5)

if "prechauffage_s" not in st.session_state:
    with st.spinner("Warming up: reading results, the graph and the storm weather..."):
        st.session_state["prechauffage_s"] = prechauffage.prechauffer()
commun.pied_de_page()
try:
    nav.run()
finally:
    commun.credit_auteur()        # E8 (D-E8-07) : l'autrice en bas de chaque page, même si la page s'arrête
