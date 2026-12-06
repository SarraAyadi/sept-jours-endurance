

def sortie_utf8() -> None:
    """Force la sortie des programmes en UTF-8 (Windows, 17 novembre 2026).

    Sous Windows, quand la sortie est redirigée (`python -m ... | Out-File`), Python écrit
    en cp1252, qui ne connaît pas « → » ni « ≤ » : UnicodeEncodeError. Appelée au lancement
    de chaque programme ; sans effet sur les calculs ni sur les tests.
    """
    import sys
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8", errors="replace")
