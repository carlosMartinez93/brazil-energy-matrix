"""Smoke tests for the dashboard on the committed real data: it starts, answers the callback and tells a consistent story."""

import importlib.util
from pathlib import Path

import pandas as pd
import pytest
from dash.development.base_component import Component

from src.cmo import monthly_average

RAIZ = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not (RAIZ / "data" / "processed" / "geracao_completa.parquet").exists(),
                                reason="committed data missing")


def textos(no):
    saida = []

    def visitar(x):
        if isinstance(x, (list, tuple)):
            for i in x:
                visitar(i)
        elif isinstance(x, Component):
            visitar(getattr(x, "children", None))
        elif isinstance(x, str):
            saida.append(x)

    visitar(no)
    return saida


@pytest.fixture(scope="module")
def app():
    spec = importlib.util.spec_from_file_location("dashboard_app", RAIZ / "dashboard" / "app.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_monthly_cmo_averages_readings_by_subsystem_and_month():
    raw = pd.DataFrame({
        "id_subsistema": ["SE ", "SE ", "SE ", "S  "],
        "din_instante": ["2021-01-01 00:00:00", "2021-01-31 23:30:00", "2021-02-01 00:00:00", "2021-01-01 00:00:00"],
        "val_cmo": [100.0, 300.0, 50.0, 10.0],
    })
    out = monthly_average(raw).set_index(["subsistema", "data"])
    assert out.loc[("SE", pd.Timestamp("2021-01-01")), "cmo_rs_mwh"] == 200.0
    assert out.loc[("SE", pd.Timestamp("2021-01-01")), "leituras"] == 2
    assert len(out) == 3


def test_headline_numbers_come_from_the_data(app):
    texto = " ".join(textos(app.app.layout))
    assert f"{app.annual_share('Thermal', 2021):.1f}%" in texto
    assert f"R$ {app.annual_cmo(2021):,.0f}/MWh" in texto
    assert app.annual_share("Thermal", 2021) > app.annual_share("Thermal", 2022)
    assert app.annual_cmo(2021) > app.annual_cmo(2022)


def test_callback_returns_three_figures_with_the_same_months_in_both_cost_panels(app):
    custo, anual, sazonal = app.atualizar([2016, 2025])
    hydro, thermal, cost = custo.data
    assert list(pd.DatetimeIndex(hydro.x)) == list(pd.DatetimeIndex(cost.x))
    assert len(thermal.x) == 72  # 2020-2025
    assert [t.name for t in anual.data] == ["Hydro", "Wind", "Solar", "Thermal"]
    assert len(sazonal.data) == 4


def test_period_without_cost_data_says_so(app):
    custo, *_ = app.atualizar([2016, 2018])
    assert any("before 2020" in a.text for a in custo.layout.annotations)


def test_x_axis_uses_whole_years(app):
    _, anual, _ = app.atualizar([2016, 2025])
    assert list(anual.layout.xaxis.tickvals) == list(range(2016, 2026))
