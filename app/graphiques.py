"""Graphiques du tableau de bord (Plotly) : textes en anglais, couleurs sobres lisibles en noir et blanc.

Règles (D-E6-02, D-E6-13) : chaque couleur qui porte un sens a une clarté différente ou un mot
(sarcelle = notre plan, gris = publié, rouge = alerte avec un mot) ; l'identité d'une série n'est
jamais portée par la couleur seule (motif, épaisseur, trait plein ou pointillé, étiquette directe).
Aucun fond de carte téléchargé : la côte vient de data/carte (Natural Earth, D-E6-14).
"""
from __future__ import annotations

import math

import networkx as nx
import pandas as pd
import plotly.graph_objects as go
from plotly.colors import sample_colorscale

from app import carte
from app.commun import (ECHELLE_MER, FOND, GRIS, GRIS_CLAIR, GRIS_FONCE, MER, NOIR, NUIT, ROUGE, SARCELLE,
                        nb, nom_port, usd)

POLICE = dict(family="Georgia, 'Source Serif Pro', serif", size=13, color=NOIR)   # style carte marine (D-E6-22)
CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"],
          "toImageButtonOptions": {"format": "png", "scale": 2}}


def mise_en_page(fig: go.Figure, hauteur: int = 360, **kw) -> go.Figure:
    """Mise en page commune ; une valeur donnée par la figure (kw) remplace la valeur par défaut."""
    base = dict(height=hauteur, font=POLICE, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="white",
                margin=dict(l=10, r=10, t=36, b=10), hoverlabel=dict(bgcolor="white", font_color=NOIR))
    base.update(kw)
    fig.update_layout(**base)
    fig.update_xaxes(showline=True, linecolor=NOIR, gridcolor=GRIS_CLAIR, zeroline=False, ticks="outside")
    fig.update_yaxes(showline=True, linecolor=NOIR, gridcolor=GRIS_CLAIR, zeroline=False, ticks="outside")
    return fig


def _titre(texte: str) -> dict:
    return dict(text=texte, font=dict(size=15, color=NUIT, family="Georgia, serif"), x=0, xanchor="left")


# --------------------------------------------------------------------------- Q-E : réseau de flot

def _couches(G: nx.DiGraph, s) -> dict:
    """Rang de chaque sommet : plus long chemin depuis la source (le réseau est sans circuit)."""
    rang = {s: 0}
    for n in nx.topological_sort(G):
        for v in G.successors(n):
            rang[v] = max(rang.get(v, 0), rang.get(n, 0) + 1)
    return rang


NOEUDS_EN = {"navire": "ship", "passerelle_avant": "front gangway", "passerelle_arriere": "rear gangway",
             "hall": "terminal hall", "quai_autocars": "coach bays", "arret_navettes": "shuttle stop",
             "sortie_pietons": "walk-out exit", "ville": "city", "controle_surete": "security check"}


def _noeud(n: str) -> str:
    """Nom anglais d'un sommet du réseau de Marseille (config.yaml les écrit en français)."""
    return NOEUDS_EN.get(str(n), str(n).replace("_", " "))


def reseau_flot(arcs: list, flot: dict, coupe: list, s, t, titre: str, hauteur: int = 330) -> go.Figure:
    """Réseau de transport de Marseille : « flot / capacité » sur chaque arc. La coupe minimale
    (le goulot, théorème flot max = coupe min, cours 4.G) est en trait épais rouge pointillé ET
    porte le mot LIMIT (lisible en noir et blanc)."""
    G = nx.DiGraph()
    for u, v, c in arcs:
        G.add_edge(u, v, capacity=float(c))
    rang = _couches(G, s)
    par_rang: dict = {}
    for n, r in rang.items():
        par_rang.setdefault(r, []).append(n)
    pos = {}
    for r, noeuds in par_rang.items():
        noeuds.sort()
        for i, n in enumerate(noeuds):
            pos[n] = (r, (len(noeuds) - 1) / 2 - i)
    goulot = {(u, v) for u, v, _ in coupe}
    fig = go.Figure()
    for u, v, c in arcs:
        (x0, y0), (x1, y1) = pos[u], pos[v]
        f = float(flot.get((u, v), 0.0))
        dans_coupe = (u, v) in goulot
        fig.add_trace(go.Scatter(x=[x0, x1], y=[y0, y1], mode="lines", hoverinfo="skip", showlegend=False,
                                 line=dict(color=ROUGE if dans_coupe else (SARCELLE if f > 0 else GRIS_CLAIR),
                                           width=6 if dans_coupe else (3 if f > 0 else 1.6),
                                           dash="dash" if dans_coupe else "solid")))
        fig.add_annotation(x=x0 + 0.86 * (x1 - x0), y=y0 + 0.86 * (y1 - y0), ax=x0 + 0.70 * (x1 - x0),
                           ay=y0 + 0.70 * (y1 - y0), xref="x", yref="y", axref="x", ayref="y", showarrow=True,
                           arrowhead=2, arrowsize=1.3, arrowwidth=1.6, arrowcolor=NOIR if f > 0 else GRIS, text="")
        etiquette = f"{nb(f)} / {nb(c)}" + (" <b>LIMIT</b>" if dans_coupe else "")
        fig.add_annotation(x=x0 + 0.45 * (x1 - x0), y=y0 + 0.45 * (y1 - y0), text=etiquette, showarrow=False,
                           font=dict(size=11, color=ROUGE if dans_coupe else NOIR), bgcolor="white", borderpad=1)
    xs, ys = zip(*[pos[n] for n in G.nodes])
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", hoverinfo="text", text=[_noeud(n) for n in G.nodes],
                             showlegend=False,
                             marker=dict(size=18, color=["white" if n not in (s, t) else NUIT for n in G.nodes],
                                         line=dict(color=NOIR, width=2),
                                         symbol=["square" if n in (s, t) else "circle" for n in G.nodes])))
    for n, (x, y) in pos.items():
        fig.add_annotation(x=x, y=y, yshift=-21, text=_noeud(n), showarrow=False,
                           font=dict(size=12, color=NOIR), bgcolor="white")
    fig.update_xaxes(visible=False, range=[min(xs) - 0.3, max(xs) + 0.3])
    fig.update_yaxes(visible=False, range=[min(ys) - 0.75, max(ys) + 0.5])
    return mise_en_page(fig, hauteur=hauteur, title=_titre(titre))


# --------------------------------------------------------------------------- Q-C : valeur d'une heure d'escale

def barres_heure_escale(duals: pd.DataFrame, ordre: list[str]) -> go.Figure:
    """Ce que coûte UNE heure d'escale de plus, port par port (|dual| de la durée minimale d'escale, B).
    Escale au plancher : barre sarcelle pleine ; escale au-dessus du plancher : 0, écrit en toutes lettres."""
    d = duals[duals.famille == "escale_min"].set_index("port_id")
    val = [abs(float(d.loc[p, "dual_usd_par_h"])) if p in d.index and bool(d.loc[p, "sature"]) else 0.0 for p in ordre]
    noms = [nom_port(p) for p in ordre]
    texte = [usd(v) if v > 1e-6 else "$0 · stop longer than needed" for v in val]
    fig = go.Figure(go.Bar(
        x=val, y=noms, orientation="h", text=texte, textposition="outside", cliponaxis=False,
        marker=dict(color=[SARCELLE if v > 1e-6 else "white" for v in val], line=dict(color=NOIR, width=1.2)),
        hovertemplate="%{y}: %{text} for one more hour in port<extra></extra>"))
    fig.update_yaxes(autorange="reversed", showline=False, ticks="")
    fig.update_xaxes(visible=False, range=[0, max(val + [1.0]) * 1.65])
    return mise_en_page(fig, hauteur=290, showlegend=False, title=_titre("What one more hour in port costs"))


def barres_heure_moins(v: pd.DataFrame) -> go.Figure:
    """Ce que vaut UNE heure d'escale de moins, port par port (D-E6-24), triée. Barre pleine (sarcelle) :
    l'escale est retenue par sa durée minimale (les passerelles) ; hachurée (gris) : par l'heure publiée
    (partir plus tôt, arriver plus tard). Le motif et le mot écrit portent le sens (lisible en gris)."""
    v = v.sort_values("valeur_usd_h", ascending=False, kind="stable").iloc[::-1]   # même ordre que le gros chiffre
    plein = v.famille == "escale_min"
    mots = {"minimum stop": "held by its minimum stop", "leave earlier": "window: leave 1 h earlier",
            "arrive later": "window: arrive 1 h later", "nothing": "nothing holds it"}
    fig = go.Figure(go.Bar(
        x=v.valeur_usd_h, y=[nom_port(p) for p in v.port_id], orientation="h", cliponaxis=False,
        text=[f"{usd(x)} · {mots[r]}" for x, r in zip(v.valeur_usd_h, v.regle)], textposition="outside",
        marker=dict(color=[SARCELLE if n else GRIS_CLAIR for n in plein], line=dict(color=NOIR, width=1.2),
                    pattern=dict(shape=["" if n else "/" for n in plein], fgcolor=GRIS_FONCE)),
        hovertemplate="%{y}: %{text}<extra></extra>"))
    fig.update_yaxes(showline=False, ticks="")
    fig.update_xaxes(visible=False, range=[0, max(list(v.valeur_usd_h) + [1.0]) * 2.1])
    return mise_en_page(fig, hauteur=290, showlegend=False, title=_titre("What one hour less in port is worth"))


def chronogramme(horaire: pd.DataFrame) -> go.Figure:
    """Escales publiées (barre blanche bordée) et auditées B (barre sarcelle), port par port, en UTC."""
    h = horaire[horaire.seq.between(1, len(horaire) - 2)].copy()
    lignes = []
    for r in h.itertuples():
        nom = nom_port(r.port_id)
        lignes.append((nom, "published", r.arrivee_publiee, r.depart_publie, r.escale_publiee_h))
        lignes.append((nom, "tuned (B)", r.arrivee_auditee, r.depart_audite, r.escale_auditee_h))
    fig = go.Figure()
    for statut, couleur in (("published", "white"), ("tuned (B)", SARCELLE)):
        sel = [l for l in lignes if l[1] == statut]
        debut = [pd.Timestamp(l[2]).tz_localize(None) for l in sel]
        fin = [pd.Timestamp(l[3]).tz_localize(None) for l in sel]
        fig.add_trace(go.Bar(
            y=[l[0] for l in sel], x=[(b - a).total_seconds() * 1000 for a, b in zip(debut, fin)], base=debut,
            orientation="h", name=f"stop, {statut}", marker=dict(color=couleur, line=dict(color=NOIR, width=1.5)),
            text=[f"{nb(l[4], 2)} h" for l in sel], textposition="inside", insidetextanchor="middle",
            textfont=dict(color=NOIR if couleur == "white" else "white", size=13),
            hovertemplate="%{y}: %{base|%d %b %H:%M} → +%{text}<extra>" + statut + "</extra>"))
    fig.update_layout(barmode="group", bargap=0.2, bargroupgap=0.05, showlegend=False)   # clé de lecture sous le graphique (D-E6-27)
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(type="date", tickformat="%d %b<br>%H:%M", dtick=12 * 3600 * 1000, title_text="UTC")
    return mise_en_page(fig, hauteur=420)


def barres_duals(d: pd.DataFrame) -> go.Figure:
    """Toutes les contraintes saturées de B (|variable duale|, USD par heure). Sarcelle : durée minimale
    d'escale (le flot de Q-E) ; gris hachuré : fenêtres d'arrivée et de départ (± h, H)."""
    libelles = {"escale_min": "minimum stop", "arr_tard": "latest arrival", "arr_tot": "earliest arrival",
                "dep_tot": "earliest departure", "dep_tard": "latest departure"}
    d = d.copy()
    d["valeur"] = d.dual_usd_par_h.abs()
    d["etiquette"] = [f"{nom_port(p)}: {libelles.get(f, f)}" for p, f in zip(d.port_id, d.famille)]
    d = d.sort_values("valeur")
    plein = d.famille == "escale_min"
    fig = go.Figure(go.Bar(
        x=d.valeur, y=d.etiquette, orientation="h", text=[usd(v) for v in d.valeur], textposition="outside",
        marker=dict(color=[SARCELLE if n else GRIS_CLAIR for n in plein], line=dict(color=NOIR, width=1),
                    pattern=dict(shape=["" if n else "/" for n in plein], fgcolor=GRIS_FONCE)),
        hovertemplate="%{y}<br>%{x:,.0f} USD per hour<extra></extra>"))
    fig.update_xaxes(title_text="USD per hour (absolute value of the dual variable)",
                     range=[0, float(d.valeur.max()) * 1.2])
    return mise_en_page(fig, hauteur=40 + 26 * len(d), showlegend=False)


# --------------------------------------------------------------------------- carte de la mer (page 4)

def carte_mer(G: nx.Graph, hs: dict | None, hs_max: float | None, routes: list | None = None,
              ports: list | None = None, titre: str = "", hauteur: int = 520,
              fermes: set | None = None) -> go.Figure:
    """Carte de la mer pendant la tempête : cases de la grille de 0,5° colorées par Hs (sable = calme,
    bleu nuit = forte) sur la vraie côte ; croix sur les cases au-delà de la limite (interdites).

    routes : [(points [(lat, lon)], nom, style)] avec style « sure », « directe » ou « attente ».
    """
    mer = [(n, a) for n, a in G.nodes(data=True) if a.get("type") != "port"]
    lat = [a["lat"] for _, a in mer]
    lon = [a["lon"] for _, a in mer]
    fig = go.Figure()
    xs, ys = sorted(set(lon)), sorted(set(lat))
    ix, iy = {x: i for i, x in enumerate(xs)}, {y: i for i, y in enumerate(ys)}
    z = [[float("nan")] * len(xs) for _ in ys]
    val = [hs.get(n, float("nan")) if hs is not None else 0.0 for n, _ in mer]
    for x, y, v in zip(lon, lat, val):
        z[iy[y]][ix[x]] = v
    if hs is not None:
        fig.add_trace(go.Heatmap(
            x=xs, y=ys, z=z, zmin=0, zmax=8, showscale=True, hoverongaps=False, xgap=0, ygap=0,
            colorscale=ECHELLE_MER, opacity=0.92,
            colorbar=dict(title="Waves (m)", thickness=12, len=0.7),
            hovertemplate="%{y:.1f}° N, %{x:.1f}° E<br>waves %{z:.1f} m<extra></extra>"))
    carte.ajouter_terre(fig)
    if hs is not None and hs_max is not None:
        dang = [(x, y) for x, y, v in zip(lon, lat, val) if not math.isnan(v) and v > hs_max]
        if dang:
            fig.add_trace(go.Scatter(x=[p[0] for p in dang], y=[p[1] for p in dang], mode="markers",
                                     name=f"waves above {nb(hs_max, 1)} m: no-go", hoverinfo="skip",
                                     marker=dict(symbol="x-thin", size=8, line=dict(color="white", width=1.8))))
    styles = {"sure": dict(color=SARCELLE, width=4, dash="solid"),
              "directe": dict(color=GRIS_FONCE, width=2.2, dash="dot"),
              "attente": dict(color=SARCELLE, width=4, dash="solid")}
    for points, nom, style in routes or []:
        if not points:
            continue
        y, x = zip(*points)
        fig.add_trace(go.Scatter(x=x, y=y, mode="lines", hoverinfo="skip", showlegend=False,
                                 line=dict(color="white", width=styles[style]["width"] + 3)))
        fig.add_trace(go.Scatter(x=x, y=y, mode="lines", name=nom, line=styles[style], hoverinfo="name"))
    fermes = fermes or set()
    for p in ports or []:
        if p not in G:
            continue
        a = G.nodes[p]
        ferme = p in fermes
        fig.add_trace(go.Scatter(
            x=[a["lon"]], y=[a["lat"]], mode="markers+text",
            text=[f"<b>{nom_port(p)} · CLOSED</b>" if ferme else nom_port(p)],
            textposition="top center", showlegend=False, hoverinfo="text",
            textfont=dict(size=12, color=ROUGE if ferme else NOIR),
            marker=dict(size=13 if ferme else 10, symbol="x" if ferme else "circle",
                        color=ROUGE if ferme else "white", line=dict(color=NOIR, width=1.5))))
    cadre = (min(lon) - 0.3, max(lon) + 0.3, min(lat) - 0.3, max(lat) + 0.3)
    carte.axes_carte(fig, cadre, mer=MER)
    return mise_en_page(fig, hauteur=hauteur, title=_titre(titre) if titre else None,
                        legend=dict(orientation="h", y=-0.04, x=0, bgcolor="rgba(255,255,255,0.85)"),
                        plot_bgcolor=MER)


# --------------------------------------------------------------------------- Q-D : seuil de bascule et attente

def barres_bascule(b: pd.DataFrame, hs_max: float) -> go.Figure:
    """Seuil de bascule de chaque tronçon (plus petit Hs_max qui laisse une route sûre, chemin minimax).
    Trait vertical : la limite choisie. Barre hachurée rouge + mot CLOSED : tronçon sans route sûre."""
    b = b.copy()
    b["etiquette"] = [f"{t} {nom_port(o)} → {nom_port(a)}" for t, o, a in zip(b.troncon, b.from_id, b.to_id)]
    ferme = b.seuil_bascule_m > hs_max
    fig = go.Figure(go.Bar(
        x=b.seuil_bascule_m, y=b.etiquette, orientation="h",
        text=[f"{nb(v, 2)} m" + ("  CLOSED" if f else "") for v, f in zip(b.seuil_bascule_m, ferme)],
        textposition="outside",
        marker=dict(color=[ROUGE if f else "white" for f in ferme], line=dict(color=NOIR, width=1.2),
                    pattern=dict(shape=["x" if f else "" for f in ferme], fgcolor="white")),
        hovertemplate="%{y}<br>safe route from a limit of %{x:.2f} m<extra></extra>"))
    fig.add_vline(x=hs_max, line=dict(color=NOIR, width=2.5, dash="dash"))
    fig.add_annotation(x=hs_max, y=1.02, yref="paper", text=f"limit {nb(hs_max, 1)} m", showarrow=False,
                       font=dict(size=12, color=NOIR), bgcolor="white", yanchor="bottom")
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title_text="tipping point (m): below it, no safe route",
                     range=[0, max(float(b.seuil_bascule_m.max()), hs_max) * 1.45])
    return mise_en_page(fig, hauteur=290, showlegend=False)


def bande_attente(essais: pd.DataFrame, origine: str, hs_max: float) -> go.Figure:
    """Dijkstra répété heure par heure (E5d) : croix = aucune route sûre ; rond sarcelle = première
    heure où une route sûre existe et tient à ses vraies heures de passage (départ retenu)."""
    e = essais.copy()
    e["ok"] = e.route_sure.astype(bool) & e.verifiee.astype(bool)
    premier = e[e.ok].attente_h.min() if e.ok.any() else None
    e = e[e.attente_h <= (premier + 6 if premier is not None else e.attente_h.max())]
    fig = go.Figure()
    for ok, nom, symb, coul in ((False, "no safe route yet", "x-thin", NOIR),
                                (True, "safe route found", "circle", SARCELLE)):
        s = e[e.ok == ok]
        fig.add_trace(go.Scatter(x=s.attente_h, y=[0] * len(s), mode="markers", name=nom,
                                 marker=dict(symbol=symb, size=11, color=coul, line=dict(color=coul, width=2)),
                                 customdata=s.depart_utc, hovertemplate="leave %{customdata}<extra></extra>"))
    if premier is not None:
        fig.add_vline(x=premier, line=dict(color=SARCELLE, width=2.5))
        fig.add_annotation(x=premier, y=0.35, text=f"leave after {nb(premier)} h", showarrow=False,
                           bgcolor="white", font=dict(size=12))
    fig.update_yaxes(visible=False, range=[-0.5, 0.6])
    fig.update_xaxes(title_text=f"hours waiting in {nom_port(origine)} (tested every hour)")
    return mise_en_page(fig, hauteur=190, showlegend=False)   # clé de lecture sous le graphique (D-E6-27)


# --------------------------------------------------------------------------- Q-A : calendrier climatique

def heatmap_calendrier(s: pd.DataFrame, saison: tuple, semaine: int | None = None) -> go.Figure:
    """Mer forte (P(Hs > 2,5 m), lissée sur 3 semaines) par tronçon et par semaine.
    Cadre noir : saison réelle ; cadre sarcelle : semaine choisie au curseur."""
    tr = list(dict.fromkeys(s.troncon))
    noms = {t: f"{t} {n}" for t, n in zip(s.troncon, s.nom)}
    noms = {t: _ports_titre(n) for t, n in noms.items()}
    sem = sorted(s.semaine.unique())
    idx = s.set_index(["troncon", "semaine"])
    z = [[float(idx.loc[(t, w), "p_pct"]) for w in sem] for t in tr]
    txt = [[f"Week {w} (from {_date_en(idx.loc[(t, w), 'debut'])})<br>rough sea {nb(idx.loc[(t, w), 'p_pct'], 1)}% "
            f"of the time [{nb(idx.loc[(t, w), 'ic_bas'], 1)}; {nb(idx.loc[(t, w), 'ic_haut'], 1)}]" for w in sem]
           for t in tr]
    fig = go.Figure(go.Heatmap(
        x=sem, y=[noms[t] for t in tr], z=z, text=txt, hovertemplate="%{y}<br>%{text}<extra></extra>",
        colorscale=ECHELLE_MER, zmin=0, xgap=1, ygap=2,
        colorbar=dict(title="Rough sea<br>(% of time)", thickness=12, len=0.9)))
    fig.add_shape(type="rect", x0=saison[0] - 0.5, x1=saison[1] + 0.5, y0=-0.5, y1=len(tr) - 0.5,
                  line=dict(color=NOIR, width=3))
    fig.add_annotation(x=(saison[0] + saison[1]) / 2, y=-0.5, yanchor="bottom", showarrow=False,
                       text="real season", font=dict(size=12, color=NOIR), bgcolor="rgba(255,255,255,0.8)")
    if semaine is not None:
        fig.add_shape(type="rect", x0=semaine - 0.5, x1=semaine + 0.5, y0=-0.62, y1=len(tr) - 0.38,
                      line=dict(color=SARCELLE, width=3.5))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title_text="week of the year", dtick=4, showgrid=False)
    return mise_en_page(fig, hauteur=380, title=_titre("Rough sea, week by week"))


def _ports_titre(n: str) -> str:
    from app.commun import ports_en
    return ports_en(n)


def _date_en(jj_mm: str) -> str:
    """« 13/08 » -> « 13 Aug »."""
    try:
        j, m = str(jj_mm).split("/")
        return f"{int(j)} {['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][int(m) - 1]}"
    except ValueError:
        return str(jj_mm)


def carte_semaine(s: pd.DataFrame, semaine: int, hauteur: int = 380) -> go.Figure:
    """La boucle sur la vraie côte ; chaque tronçon coloré selon sa mer forte pendant la semaine choisie
    (même échelle que la carte de chaleur) et étiqueté en clair (lisible en noir et blanc)."""
    zmax = float(s.p_pct.max())
    w = s[s.semaine == semaine].set_index("troncon")
    fig = go.Figure()
    carte.ajouter_terre(fig, carte.CADRE_BOUCLE)
    tr = carte.troncons()
    for r in tr.itertuples():
        p = float(w.loc[r.troncon, "p_pct"])
        coul = sample_colorscale(ECHELLE_MER, [min(1.0, p / zmax)])[0]
        lat, lon = zip(*r.points)
        fig.add_trace(go.Scatter(x=lon, y=lat, mode="lines", hoverinfo="skip", showlegend=False,
                                 line=dict(color=NOIR, width=9)))
        fig.add_trace(go.Scatter(x=lon, y=lat, mode="lines", showlegend=False, line=dict(color=coul, width=6),
                                 hovertemplate=f"{r.troncon} {nom_port(r.from_id)} → {nom_port(r.to_id)}<br>"
                                               f"rough sea {nb(p, 1)}% of the time<extra></extra>"))
        k = len(r.points) // 2
        fig.add_annotation(x=r.points[k][1], y=r.points[k][0], text=f"<b>{r.troncon}</b> {nb(p, 0)}%",
                           showarrow=False, bgcolor="white", bordercolor=NOIR, borderwidth=1, font=dict(size=11))
    pp = carte.ports().set_index("id")
    boucle = ["TNLGN", "ITPMO", "ITNAP", "ITLIV", "FRMRS", "ESBCN"]
    fig.add_trace(go.Scatter(x=[pp.loc[p, "lon"] for p in boucle], y=[pp.loc[p, "lat"] for p in boucle],
                             mode="markers+text", text=[nom_port(p) for p in boucle], textposition="bottom right",
                             marker=dict(size=10, color="white", line=dict(color=NOIR, width=2)),
                             textfont=dict(size=12), hoverinfo="skip", showlegend=False))
    carte.axes_carte(fig)
    return mise_en_page(fig, hauteur=hauteur, title=_titre(f"The loop in week {semaine}"),
                        margin=dict(l=4, r=4, t=36, b=4))


def courbe_calendrier(t: pd.DataFrame, saison: tuple, calme: tuple) -> go.Figure:
    """Nombre attendu de tronçons en mer forte par croisière (somme des 6 P), intervalle à 95 %."""
    fig = go.Figure()
    fig.add_vrect(x0=saison[0] - 0.5, x1=saison[1] + 0.5, fillcolor=FOND, line_width=0, layer="below")
    fig.add_trace(go.Scatter(x=list(t.semaine) + list(t.semaine[::-1]), y=list(t.ic_haut) + list(t.ic_bas[::-1]),
                             fill="toself", fillcolor="rgba(42,111,115,0.18)", line=dict(width=0), hoverinfo="skip",
                             name="95% interval (years resampled)"))
    fig.add_trace(go.Scatter(x=t.semaine, y=t.troncons_mer_forte, mode="lines+markers", name="calendar",
                             line=dict(color=NUIT, width=2), marker=dict(size=4),
                             customdata=list(zip(t.ic_bas, t.ic_haut)),
                             hovertemplate="Week %{x}: %{y:.2f} [%{customdata[0]:.2f}; %{customdata[1]:.2f}]"
                                           "<extra></extra>"))
    b, p = t.loc[t.troncons_mer_forte.idxmin()], t.loc[t.troncons_mer_forte.idxmax()]
    for r, mot in ((b, "calmest"), (p, "roughest")):
        fig.add_annotation(x=r.semaine, y=r.troncons_mer_forte, text=f"{mot}: week {int(r.semaine)}",
                           showarrow=True, arrowhead=0, ay=-35 if mot == "roughest" else -45, bgcolor="white")
    y0 = float(t.ic_haut.max()) * 1.08
    fig.add_shape(type="line", x0=calme[0] - 0.5, x1=calme[1] + 0.5, y0=y0, y1=y0, line=dict(color=SARCELLE, width=4))
    fig.add_annotation(x=(calme[0] + calme[1]) / 2, y=y0, yanchor="bottom", showarrow=False,
                       text=f"calmest 19 weeks: week {calme[0]} to {calme[1]}")
    fig.add_annotation(x=(saison[0] + saison[1]) / 2, y=y0 * 0.88, showarrow=False, text="real season (grey)",
                       font=dict(size=11, color=GRIS_FONCE))
    fig.update_xaxes(title_text="week of the year", dtick=4, range=[0.5, 52.5])
    fig.update_yaxes(title_text="legs in rough sea per cruise", rangemode="tozero")
    return mise_en_page(fig, hauteur=340, showlegend=False)   # clé de lecture sous le graphique (D-E6-27)


# --------------------------------------------------------------------------- M5 : plans comparés

def nuage_plans(plans: list, noms: dict, pareto: list) -> go.Figure:
    """Plans admissibles dans le plan (carburant, inconfort) ; rond plein : non dominé (Pareto)."""
    a = sorted([p for p in plans if p["admissible"]], key=lambda p: p["carburant_t"])
    ecart_y = max((max(p["confort_h"] for p in a) - min(p["confort_h"] for p in a)) if a else 0, 1.0)
    position = {}
    for i, p in enumerate(a):
        voisins = sum(1 for q in a[:i] if abs(q["confort_h"] - p["confort_h"]) < 0.08 * ecart_y)
        position[p["nom"]] = "top center" if voisins % 2 == 0 else "bottom center"
    fig = go.Figure()
    for dom in (False, True):
        s = [p for p in a if (p["nom"] in pareto) != dom]
        if not s:
            continue
        fig.add_trace(go.Scatter(
            x=[p["carburant_t"] for p in s], y=[p["confort_h"] for p in s], mode="markers+text",
            name="not beaten (Pareto)" if not dom else "beaten by another plan",
            text=[noms.get(p["nom"], p["nom"]) for p in s],
            customdata=[nb(p["retard_h"], 1) for p in s],
            textposition=[position[p["nom"]] for p in s], textfont=dict(size=11),
            marker=dict(size=13, symbol="circle" if not dom else "circle-open", color=SARCELLE if not dom else NOIR,
                        line=dict(color=NOIR, width=2)),
            hovertemplate="%{text}<br>%{x:.1f} t · %{y:.1f} h · late %{customdata} h<extra></extra>"))
    if a:
        x0, x1 = min(p["carburant_t"] for p in a), max(p["carburant_t"] for p in a)
        y0, y1 = min(p["confort_h"] for p in a), max(p["confort_h"] for p in a)
        dx, dy = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
        fig.update_xaxes(range=[x0 - 0.35 * dx, x1 + 0.35 * dx])
        fig.update_yaxes(range=[y0 - 0.25 * dy, y1 + 0.25 * dy])
    fig.update_xaxes(title_text="fuel (t), lower is better")
    fig.update_yaxes(title_text="discomfort and lost port time (h)")
    return mise_en_page(fig, hauteur=340, showlegend=False)   # clé de lecture sous le graphique (D-E6-27)


# --------------------------------------------------------------------------- Garage : courbe de consommation

def courbe_carburant(calibre, provisoire, mrv: pd.DataFrame, v_publiees: tuple, hs: float = 0.0) -> go.Figure:
    """Consommation horaire en mer F(v) = F_hotel + k v³ (1 + α Hs) : modèle calibré sur l'EU MRV (trait plein),
    modèle provisoire (H) du 8 novembre (pointillé), déclarations EU MRV 2019 et 2022 (losanges)."""
    import numpy as np
    v = np.linspace(calibre.v_min, calibre.v_max, 60)
    fig = go.Figure()
    fig.add_vrect(x0=v_publiees[0], x1=v_publiees[1], fillcolor=FOND, line_width=0, layer="below")
    fig.add_annotation(x=sum(v_publiees) / 2, y=1, yref="paper", yanchor="top", showarrow=False,
                       text="speeds of the published timetable", font=dict(size=11, color=GRIS_FONCE))
    for m, nom, style in ((calibre, "calibrated on EU MRV reports", dict(color=SARCELLE, width=3)),
                          (provisoire, "first guess (H), before 19 Nov", dict(color=GRIS_FONCE, width=2, dash="dot"))):
        f = m.f_hotel + m.k * v ** 3 * (1 + m.alpha * hs)
        fig.add_trace(go.Scatter(x=v, y=f, mode="lines", name=nom, line=style,
                                 hovertemplate="%{x:.1f} knots: %{y:.2f} t/h<extra>" + nom + "</extra>"))
    fig.add_trace(go.Scatter(x=mrv.vitesse_moyenne_kn, y=mrv.conso_mer_tph, mode="markers+text",
                             name="EU MRV reports (THETIS-MRV)", text=[str(p) for p in mrv.periode],
                             textposition="top left", marker=dict(symbol="diamond", size=12, color="white",
                                                                  line=dict(color=NOIR, width=2)),
                             hovertemplate="%{text}: %{y:.2f} t/h at %{x:.2f} knots<extra></extra>"))
    fig.update_xaxes(title_text="speed (knots)")
    fig.update_yaxes(title_text="fuel at sea (t/h)", rangemode="tozero")
    return mise_en_page(fig, hauteur=340, showlegend=False)   # clé de lecture sous le graphique (D-E6-27)
