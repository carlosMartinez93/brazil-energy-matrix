"""
dashboard/app.py
----------------
How much does Brazil still depend on rain for electricity, and what does it cost?
Dark mode · Year filter · Plotly Dash

Run:
    pip install -r requirements.txt
    python dashboard/app.py
    Open: http://localhost:8050
"""

import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

import dash_bootstrap_components as dbc  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
from dash import Dash, Input, Output, dcc, html  # noqa: E402
from plotly.subplots import make_subplots  # noqa: E402

from src.proveniencia import ORIGEM_ONS_ABERTO, ORIGEM_REAL, ler_manifest  # noqa: E402
from src.regimes import ANO_TRANSICAO, MES_QUEBRA, TEXTO_QUEBRA_CURTO  # noqa: E402

# ---------------------------------------------------------------------------
# Paleta dark mode
# ---------------------------------------------------------------------------

BG_PAGE   = "#0f1117"
BG_CARD   = "#1a1d27"
BG_CARD2  = "#22263a"
BG_FILTER = "#13161f"
BORDER    = "#2a2d3e"
TEXT_PRI  = "#e8eaf0"
TEXT_SEC  = "#8b8fa8"
ACCENT    = "#7c6af7"
PLOT_BG   = "#1a1d27"
GRID_COL  = "#2a2d3e"

# The data files keep the Portuguese source names used by the pipeline; the UI shows English.
NOMES_FONTE = {"Hidráulica": "Hydro", "Eólica": "Wind", "Solar": "Solar", "Termelétrica": "Thermal"}

# Checked for colour-blind separation and contrast on the card background.
CORES_FONTE = {
    "Hydro":   "#3987e5",
    "Wind":    "#199e70",
    "Solar":   "#c98500",
    "Thermal": "#d55181",
}
COR_CMO = "#9085e9"

# Drought year and the normal year after it: the comparison shown at the top.
DRY_YEAR, NEXT_YEAR = 2021, 2022
SUBSYSTEM_REF = "SE"  # Southeast/Center-West, the reference subsystem for cost

NOMES_MESES = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr",
    5: "May", 6: "Jun", 7: "Jul", 8: "Aug",
    9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
}

LAYOUT_BASE = dict(
    plot_bgcolor=PLOT_BG,
    paper_bgcolor=PLOT_BG,
    font=dict(color=TEXT_PRI, family="Inter, system-ui, sans-serif", size=12),
    xaxis=dict(gridcolor=GRID_COL, zerolinecolor=GRID_COL, tickfont=dict(color=TEXT_SEC)),
    yaxis=dict(gridcolor=GRID_COL, zerolinecolor=GRID_COL, tickfont=dict(color=TEXT_SEC)),
    legend=dict(
        bgcolor="rgba(0,0,0,0)", font=dict(color=TEXT_SEC),
        orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
    ),
    margin=dict(l=8, r=8, t=36, b=8),
    hoverlabel=dict(bgcolor=BG_CARD2, font_color=TEXT_PRI, bordercolor=BORDER),
)

# ---------------------------------------------------------------------------
# Dados
# ---------------------------------------------------------------------------

PROC_DIR = Path(__file__).parent.parent / "data" / "processed"


def carregar_dados():
    """
    Lê SOMENTE data/processed/geracao_completa.parquet, e só se o manifest ao lado disser
    que a origem é dado real (ons_bigquery). Não existe gerador de demonstração nem fallback:
    sem dado real e rastreável, o app não sobe.
    """
    arquivo = PROC_DIR / "geracao_completa.parquet"
    if not arquivo.exists():
        raise FileNotFoundError(
            f"{arquivo} não existe. Rode: python src/ingestao.py && python src/transformacao.py"
        )
    manifest = ler_manifest(arquivo, ORIGEM_REAL)  # levanta ProvenienciaError se não for dado real
    df = pd.read_parquet(arquivo)
    df["mes"] = df["mes"].astype(int)
    df["ano"] = df["ano"].astype(int)
    df["fonte"] = df["fonte"].map(NOMES_FONTE)
    return df, manifest




def load_cmo() -> pd.DataFrame:
    """Monthly CMO for the reference subsystem. Same provenance rule as the generation data."""
    arquivo = PROC_DIR / "cmo_mensal.parquet"
    if not arquivo.exists():
        raise FileNotFoundError(f"{arquivo} is missing. Run: python src/cmo.py")
    ler_manifest(arquivo, ORIGEM_ONS_ABERTO)
    df = pd.read_parquet(arquivo)
    return df[df["subsistema"] == SUBSYSTEM_REF].sort_values("data")


df_raw, MANIFEST = carregar_dados()
df_cmo = load_cmo()
anos_disp = [int(a) for a in sorted(df_raw["ano"].unique())]


def annual_share(fonte: str, ano: int) -> float:
    year = df_raw[df_raw["ano"] == ano]
    return float(year[year["fonte"] == fonte]["geracao_gwh"].sum() / year["geracao_gwh"].sum() * 100)


def annual_cmo(ano: int) -> float:
    """Time-weighted annual mean: months weighted by their number of half-hour readings."""
    year = df_cmo[df_cmo["data"].dt.year == ano]
    return float((year["cmo_rs_mwh"] * year["leituras"]).sum() / year["leituras"].sum())


# ---------------------------------------------------------------------------
# Estilos
# ---------------------------------------------------------------------------

CARD_STYLE = {
    "background": BG_CARD, "border": f"1px solid {BORDER}",
    "borderRadius": "12px", "padding": "16px 20px", "height": "100%",
}
CARD_HDR = {
    "color": TEXT_SEC, "fontSize": "12px", "fontWeight": "500",
    "letterSpacing": "0.06em", "textTransform": "uppercase", "marginBottom": "12px",
}
LABEL_ST = {
    "color": TEXT_SEC, "fontSize": "12px", "fontWeight": "500",
    "marginBottom": "6px", "display": "block",
}
DROP_ST = {"backgroundColor": BG_CARD2, "border": f"1px solid {BORDER}", "borderRadius": "8px"}

# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def _stat(titulo, valor, sub, cor):
    return dbc.Col(
        html.Div(style={**CARD_STYLE, "borderTop": f"3px solid {cor}"}, children=[
            html.P(titulo, style={"color": TEXT_SEC, "fontSize": "13px", "margin": "0 0 4px"}),
            html.H3(valor, style={"color": TEXT_PRI, "margin": "0 0 4px", "fontSize": "26px", "fontWeight": "600"}),
            html.P(sub, style={"color": TEXT_SEC, "fontSize": "12px", "margin": 0}),
        ]),
        md=4,
    )


def _answer():
    """The headline and its evidence. Fixed: it does not change with the year filter."""
    thermal_dry, thermal_next = annual_share("Thermal", DRY_YEAR), annual_share("Thermal", NEXT_YEAR)
    cmo_dry, cmo_next = annual_cmo(DRY_YEAR), annual_cmo(NEXT_YEAR)
    last = max(anos_disp)
    return html.Div([
        html.H2("Brazil still depends on rain, and a dry year is expensive",
                style={"color": TEXT_PRI, "fontSize": "24px", "fontWeight": "600", "margin": "0 0 8px"}),
        html.P(f"In {DRY_YEAR}, a drought year, thermal plants supplied {thermal_dry:.1f}% of generation and the "
               f"marginal cost averaged R$ {cmo_dry:,.0f}/MWh. In {NEXT_YEAR} it was {thermal_next:.1f}% "
               f"and R$ {cmo_next:,.0f}/MWh.",
               style={"color": TEXT_PRI, "fontSize": "15px", "marginBottom": "16px"}),
        dbc.Row([
            _stat(f"Thermal share, {DRY_YEAR}", f"{thermal_dry:.1f}%",
                  f"{thermal_next:.1f}% in {NEXT_YEAR}", CORES_FONTE["Thermal"]),
            _stat(f"Marginal cost, {DRY_YEAR} (R$/MWh)", f"{cmo_dry:,.0f}",
                  f"{cmo_next:,.0f} in {NEXT_YEAR} · Southeast/Center-West", COR_CMO),
            _stat(f"Hydro share, {last}", f"{annual_share('Hydro', last):.1f}%",
                  "still the largest source", CORES_FONTE["Hydro"]),
        ], className="g-3"),
    ], style={"marginBottom": "24px"})


def _chart_card(titulo, graph_id, altura, note=None):
    children = [html.P(titulo, style=CARD_HDR),
                dcc.Graph(id=graph_id, style={"height": altura}, config={"displayModeBar": False})]
    if note:
        children.append(html.P(note, style={"color": TEXT_SEC, "fontSize": "12px", "margin": "8px 0 0"}))
    return html.Div(style={**CARD_STYLE, "marginBottom": "24px"}, children=children)


app = Dash(
    __name__,
    external_stylesheets=[
        dbc.themes.CYBORG,
        "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap",
    ],
    title="Does Brazil still depend on rain?",
)
server = app.server  # WSGI entry point for gunicorn

app.index_string = (
    "<!DOCTYPE html><html>"
    "<head>{%metas%}<title>{%title%}</title>{%favicon%}{%css%}</head>"
    f"<body style='background:{BG_PAGE};margin:0;'>"
    "{%app_entry%}<footer>{%config%}{%scripts%}{%renderer%}</footer>"
    "</body></html>"
)

app.layout = html.Div(
    style={"background": BG_PAGE, "minHeight": "100vh", "fontFamily": "Inter, system-ui, sans-serif"},
    children=[
        html.Div(style={"background": BG_CARD, "borderBottom": f"1px solid {BORDER}",
                        "padding": "20px 32px 16px", "marginBottom": "24px"}, children=[
            html.H1("How much does Brazil still depend on rain?",
                    style={"margin": 0, "fontSize": "22px", "fontWeight": "600", "color": TEXT_PRI}),
            html.P(f"Electricity generation and marginal cost · National Interconnected System (SIN) · "
                   f"{min(anos_disp)}–{max(anos_disp)} · Source: ONS open data",
                   style={"margin": 0, "fontSize": "13px", "color": TEXT_SEC}),
        ]),
        html.Div(style={"padding": "0 24px 40px", "maxWidth": "1200px", "margin": "0 auto"}, children=[
            _answer(),
            html.Div(style={"marginBottom": "24px"}, children=[
                html.Label("Period shown in the charts (year)", style=LABEL_ST),
                dcc.RangeSlider(
                    id="filtro-ano", min=min(anos_disp), max=max(anos_disp), step=1,
                    value=[min(anos_disp), max(anos_disp)],
                    marks={a: {"label": str(a), "style": {"color": TEXT_SEC, "fontSize": "11px"}} for a in anos_disp[::3]},  # fits a phone
                ),
            ]),
            _chart_card(
                "When thermal plants run more, what happens to cost?", "grafico-custo", "520px",
                "Marginal operation cost (CMO) is the cost of producing one more MWh. It is not what appears on a bill. "
                "Half-hourly CMO starts in 2020. Cost also depends on fuel prices and reservoir levels, "
                "so the two lines do not move one to one. " + TEXTO_QUEBRA_CURTO,
            ),
            _chart_card("Generation by source (TWh per year)", "grafico-anual", "360px",
                        "Biomass and nuclear are inside Thermal. SIN operational data can differ from national balances."),
            _chart_card("Rainy and dry season: average monthly generation (GWh)", "grafico-sazonalidade", "300px"),
            html.P("Carlos Henrique · Data Analyst · github.com/carlosMartinez93/brazil-energy-matrix",
                   style={"textAlign": "center", "color": TEXT_SEC, "fontSize": "12px"}),
        ]),
    ],
)

# ---------------------------------------------------------------------------
# Callback
# ---------------------------------------------------------------------------

@app.callback(
    [Output("grafico-custo", "figure"), Output("grafico-anual", "figure"), Output("grafico-sazonalidade", "figure")],
    Input("filtro-ano", "value"),
)
def atualizar(intervalo_anos):
    ano_ini, ano_fim = int(intervalo_anos[0]), int(intervalo_anos[1])
    df = df_raw[df_raw["ano"].between(ano_ini, ano_fim)]
    return _fig_cost(df, ano_ini, ano_fim), _fig_annual(df, ano_ini, ano_fim), _fig_season(df)


def _fig_cost(df, ano_ini, ano_fim):
    """Two panels on one time axis: thermal and hydro share on top, cost below (never a dual axis)."""
    monthly = df.pivot_table(index="data", columns="fonte", values="geracao_gwh", aggfunc="sum")
    share = monthly.div(monthly.sum(axis=1), axis=0) * 100
    cost = df_cmo[df_cmo["data"].dt.year.between(ano_ini, ano_fim)]
    # both panels cover the same months, so the eye can compare them
    if len(cost):
        share = share[share.index >= cost["data"].min()]

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12, row_heights=[0.55, 0.45],
                        subplot_titles=("Share of generation (%)", "Marginal cost, Southeast/Center-West (R$/MWh)"))
    for fonte in ("Hydro", "Thermal"):
        fig.add_trace(go.Scatter(x=share.index, y=share[fonte], name=fonte, mode="lines",
                                 line=dict(color=CORES_FONTE[fonte], width=2),
                                 hovertemplate="%{y:.1f}%"), row=1, col=1)
    fig.add_trace(go.Bar(x=cost["data"], y=cost["cmo_rs_mwh"], name="Marginal cost", marker_color=COR_CMO,
                         showlegend=False, hovertemplate="R$ %{y:,.0f}/MWh"), row=2, col=1)

    fig.update_layout(**{k: v for k, v in LAYOUT_BASE.items() if k not in ("xaxis", "yaxis")},
                      hovermode="x unified")
    fig.update_layout(margin=dict(l=8, r=8, t=56, b=8), legend=dict(y=1.08))
    fig.update_xaxes(gridcolor=GRID_COL, tickfont=dict(color=TEXT_SEC), hoverformat="%b %Y")
    fig.update_yaxes(gridcolor=GRID_COL, tickfont=dict(color=TEXT_SEC), rangemode="tozero")
    fig.update_annotations(font=dict(size=12, color=TEXT_SEC))
    if len(share) and share.index.min() < pd.Timestamp(MES_QUEBRA) < share.index.max():
        fig.add_vline(x=pd.Timestamp(MES_QUEBRA), line_dash="dot", line_color=TEXT_SEC, line_width=1)
    if cost.empty:
        fig.add_annotation(text="No half-hourly cost data before 2020", x=0.5, y=0.2, xref="paper", yref="paper",
                           showarrow=False, font=dict(color=TEXT_SEC))
    return fig


def _fig_annual(df, ano_ini, ano_fim):
    annual = df.groupby(["ano", "fonte"])["geracao_gwh"].sum().reset_index()
    annual["twh"] = annual["geracao_gwh"] / 1000
    fig = px.bar(annual, x="ano", y="twh", color="fonte", color_discrete_map=CORES_FONTE,
                 category_orders={"fonte": list(CORES_FONTE)}, labels={"twh": "TWh", "ano": "Year", "fonte": "Source"})
    fig.update_traces(marker_line=dict(color=BG_CARD, width=1.5), hovertemplate="%{x}: %{y:,.0f} TWh")
    fig.update_layout(**LAYOUT_BASE)
    _eixo_ano(fig, ano_ini, ano_fim)
    return fig


def _fig_season(df):
    season = df.groupby(["mes", "fonte"])["geracao_gwh"].mean().reset_index().sort_values("mes")
    season["nome_mes"] = season["mes"].map(NOMES_MESES)
    fig = px.line(season, x="nome_mes", y="geracao_gwh", color="fonte", color_discrete_map=CORES_FONTE, markers=True,
                  category_orders={"fonte": list(CORES_FONTE)},
                  labels={"geracao_gwh": "Average GWh", "nome_mes": "Month", "fonte": "Source"})
    fig.update_traces(line=dict(width=2), marker=dict(size=8))
    fig.update_layout(**LAYOUT_BASE)
    return fig


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _eixo_ano(fig, ano_ini, ano_fim):
    """Integer year ticks (no '2,022.5') and the 2023 series-break marker when it is in range."""
    fig.update_xaxes(tickmode="array", tickvals=list(range(ano_ini, ano_fim + 1)), tickformat="d")
    if ano_ini <= ANO_TRANSICAO <= ano_fim and ano_fim > ano_ini:
        fig.add_vline(x=ANO_TRANSICAO, line_dash="dot", line_color=TEXT_SEC, line_width=1)


if __name__ == "__main__":
    app.run(debug=os.getenv("DASH_DEBUG") == "1", port=8050)
