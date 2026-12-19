"""Render a static, self-contained HTML dashboard from the dbt marts.

The output is published to GitHub Pages by the daily workflow, so anyone can see the
pipeline's latest results without running it.
"""

from __future__ import annotations

import html
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import plotly.graph_objects as go

# Validated categorical order (CVD-safe for adjacent pairs), sequential blue ramp.
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
SEQ_BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"
CATEGORY_ORDER = ["Wind", "Solar", "Hydro", "Nuclear", "Fossil", "Other renewables", "Storage"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _layout(fig: go.Figure, title: str, y_title: str, height: int = 380) -> go.Figure:
    fig.update_layout(
        title={"text": title, "x": 0, "font": {"size": 16, "color": TEXT}},
        height=height,
        margin={"l": 60, "r": 20, "t": 56, "b": 40},
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font={"family": "Inter, system-ui, sans-serif", "color": TEXT_2, "size": 12},
        hovermode="x unified",
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 1, "xanchor": "right"},
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, ticks="outside", tickcolor=GRID)
    fig.update_yaxes(title=y_title, gridcolor=GRID, zeroline=True, zerolinecolor="#bbbbbb")
    return fig


def _query(con: duckdb.DuckDBPyConnection, sql: str) -> pd.DataFrame:
    return con.execute(sql).df()


def price_chart(monthly: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for col, name, color in [
        ("spot_avg_eur_mwh", "Day-ahead spot", SERIES[0]),
        ("pvpc_avg_eur_mwh", "PVPC (regulated tariff)", SERIES[1]),
    ]:
        fig.add_scatter(
            x=monthly.month_start,
            y=monthly[col],
            name=name,
            mode="lines",
            line={"width": 2, "color": color},
            hovertemplate="%{y:.1f} €/MWh<extra>" + name + "</extra>",
        )
    return _layout(fig, "Monthly average electricity price", "€/MWh")


def mix_chart(mix: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    cats = [c for c in CATEGORY_ORDER if c in mix.columns] + [
        c for c in mix.columns if c not in CATEGORY_ORDER and c != "month_start"
    ]
    for i, cat in enumerate(cats):
        fig.add_scatter(
            x=mix.month_start,
            y=mix[cat],
            name=cat,
            stackgroup="mix",
            mode="lines",
            line={"width": 0.5, "color": "#ffffff"},
            fillcolor=SERIES[i % len(SERIES)],
            hovertemplate="%{y:.1%}<extra>" + cat + "</extra>",
        )
    fig = _layout(fig, "Generation mix by source (share of monthly output)", "Share", 420)
    fig.update_yaxes(tickformat=".0%", range=[0, 1])
    return fig


def duck_curve_chart(hourly: pd.DataFrame) -> go.Figure:
    pivot = hourly.pivot(index="hour_of_day", columns="month", values="spot").sort_index()
    fig = go.Figure(
        go.Heatmap(
            z=pivot.values,
            x=[MONTHS[m - 1] for m in pivot.columns],
            y=pivot.index,
            colorscale=[[i / (len(SEQ_BLUE) - 1), c] for i, c in enumerate(SEQ_BLUE)],
            colorbar={"title": "€/MWh"},
            xgap=2,
            ygap=2,
            hovertemplate="%{x}, %{y}:00 → %{z:.1f} €/MWh<extra></extra>",
        )
    )
    fig = _layout(
        fig,
        "The 'duck curve': average spot price by hour and month (last 12 months)",
        "Hour of day (local)",
        480,
    )
    fig.update_layout(hovermode="closest")
    fig.update_yaxes(autorange="reversed", dtick=2, zeroline=False, gridcolor="rgba(0,0,0,0)")
    return fig


def scatter_chart(daily: pd.DataFrame) -> tuple[go.Figure, float, float]:
    d = daily.dropna(subset=["renewable_share", "spot_avg_eur_mwh"])
    slope, intercept = np.polyfit(d.renewable_share, d.spot_avg_eur_mwh, 1)
    r = float(np.corrcoef(d.renewable_share, d.spot_avg_eur_mwh)[0, 1])
    fig = go.Figure()
    fig.add_scatter(
        x=d.renewable_share,
        y=d.spot_avg_eur_mwh,
        mode="markers",
        name="Day",
        marker={
            "size": 8,
            "color": SERIES[0],
            "opacity": 0.45,
            "line": {"width": 1, "color": "#ffffff"},
        },
        customdata=d.date_day.astype(str),
        hovertemplate="%{customdata}<br>Renewables %{x:.0%}<br>%{y:.1f} €/MWh<extra></extra>",
    )
    xs = np.linspace(d.renewable_share.min(), d.renewable_share.max(), 50)
    fig.add_scatter(
        x=xs,
        y=slope * xs + intercept,
        mode="lines",
        name="Linear fit",
        line={"width": 2, "color": SERIES[1]},
        hoverinfo="skip",
    )
    fig = _layout(
        fig,
        f"Daily spot price vs. renewable share, last 12 months (Pearson r = {r:.2f})",
        "€/MWh",
        420,
    )
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(title="Renewable share of generation", tickformat=".0%")
    # slope is €/MWh per 100 percentage points → per 10 pp:
    return fig, r, slope / 10


def negative_hours_chart(monthly: pd.DataFrame) -> go.Figure:
    fig = go.Figure(
        go.Bar(
            x=monthly.month_start,
            y=monthly.zero_or_negative_hours,
            name="Hours",
            marker={"color": SERIES[2], "line": {"width": 0}},
            hovertemplate="%{y} hours<extra></extra>",
        )
    )
    fig = _layout(fig, "Hours per month with a zero or negative spot price", "Hours", 340)
    fig.update_layout(bargap=0.15)
    return fig


def _tile(label: str, value: str, note: str) -> str:
    return (
        f'<div class="tile"><div class="label">{html.escape(label)}</div>'
        f'<div class="value">{html.escape(value)}</div>'
        f'<div class="note">{html.escape(note)}</div></div>'
    )


def build_report(warehouse: Path, out_dir: Path, inline_js: bool = False) -> Path:
    """Write index.html + CSV. `inline_js` embeds plotly.js for fully offline viewing."""
    con = duckdb.connect(str(warehouse))
    monthly = _query(con, "select * from marts.mart_market_monthly order by month_start")
    daily = _query(con, "select * from marts.fct_market_daily order by date_day")
    mix = _query(
        con,
        """
        select date_trunc('month', date_day)::date as month_start, category,
               sum(greatest(generation_mwh, 0)) as mwh
        from marts.fct_generation_daily group by all
        """,
    )
    mix = mix.pivot(index="month_start", columns="category", values="mwh").fillna(0)
    mix = mix.div(mix.sum(axis=1), axis=0).reset_index()
    hourly = _query(
        con,
        """
        select month(hour_local) as month, hour_of_day, avg(spot_eur_mwh) as spot
        from marts.fct_prices_hourly
        where hour_local >= (select max(hour_local) from marts.fct_prices_hourly)
                            - interval 12 month
        group by all
        """,
    )
    span = con.execute(
        "select min(date_day), max(date_day) from marts.fct_market_daily"
    ).fetchall()[0]
    con.close()

    last12 = daily[daily.date_day > daily.date_day.max() - pd.Timedelta(days=365)]
    w = last12.generation_mwh
    # Last 12 months only: across 2022 the gas crisis dominates prices and would swamp the effect.
    scatter, r, per10 = scatter_chart(last12)
    tiles = "".join(
        [
            _tile(
                "Avg spot price, last 12 months",
                f"{last12.spot_avg_eur_mwh.mean():.1f} €/MWh",
                f"PVPC: {last12.pvpc_avg_eur_mwh.mean():.1f} €/MWh",
            ),
            _tile(
                "Renewable share, last 12 months",
                f"{(last12.renewable_share * w).sum() / w.sum():.1%}",
                f"Solar {(last12.solar_share * w).sum() / w.sum():.1%} · "
                f"Wind {(last12.wind_share * w).sum() / w.sum():.1%}",
            ),
            _tile(
                "Carbon intensity, last 12 months",
                f"{1000 * last12.emissions_tco2.sum() / w.sum():.0f} gCO₂/kWh",
                "Emissions / total generation",
            ),
            _tile(
                "Hours at zero or negative price, last 12 months",
                f"{int(last12.zero_or_negative_hours.sum()):,}",
                f"Each +10 pp of renewables ≈ {per10:+.1f} €/MWh",
            ),
        ]
    )
    ren12 = (last12.renewable_share * w).sum() / w.sum()
    headline = (
        f"Renewables supplied {ren12:.0%} of Spain's electricity in the last 12 months, "
        f"and {int(last12.zero_or_negative_hours.sum()):,} hours cleared at zero or below"
    )
    figs = [
        price_chart(monthly),
        mix_chart(mix),
        duck_curve_chart(hourly),
        scatter,
        negative_hours_chart(monthly),
    ]
    charts = "\n".join(
        f'<section class="card">{f.to_html(full_html=False, include_plotlyjs=False)}</section>'
        for f in figs
    )
    table_cols = {
        "month_start": "Month",
        "spot_avg_eur_mwh": "Spot €/MWh",
        "pvpc_avg_eur_mwh": "PVPC €/MWh",
        "renewable_share": "Renewables",
        "demand_twh": "Demand TWh",
        "carbon_intensity_g_kwh": "gCO₂/kWh",
        "zero_or_negative_hours": "Hours ≤ 0 €",
    }
    table = (
        monthly[list(table_cols)]
        .rename(columns=table_cols)
        .sort_values("Month", ascending=False)
        .to_html(
            index=False,
            border=0,
            classes="data",
            float_format=lambda v: f"{v:,.2f}",
            formatters={"Renewables": "{:.1%}".format},
        )
    )
    generated = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    if inline_js:
        from plotly.offline import get_plotlyjs

        # plotly.js has one raw U+FFFD inside a regex; escape it so the file is clean UTF-8 text.
        script = "<script>" + get_plotlyjs().replace("\ufffd", "\\ufffd") + "</script>"
    else:
        script = '<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>'
    page = TEMPLATE.format(
        start=span[0],
        end=span[1],
        generated=generated,
        tiles=tiles,
        charts=charts,
        table=table,
        headline=html.escape(headline),
    ).replace("<!--PLOTLY-->", script)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "index.html"
    out.write_text(page, encoding="utf-8")
    monthly.to_csv(out_dir / "market_monthly.csv", index=False)
    return out


TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Spanish electricity market</title>
<meta name="claude:search" content="Daily-refreshed dashboard of the Spanish electricity \
market: day-ahead and regulated prices, generation mix, the solar duck curve, emissions and \
zero-price hours, built from Red Electrica open data by an automated data pipeline.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet"\n href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@600;700\
&family=Inter:wght@400;500;600&display=swap">
<!--PLOTLY-->
<style>
  :root {{ --green:#00463c; --lime:#e6f5c8; --coral:#ff6f59; --ink:#191919; --ink2:#5c5c5c;
           --line:#e3e3e3; color-scheme: light; }}
  * {{ box-sizing: border-box; min-width: 0; }}
  body {{ margin:0; font: 16px/1.55 Inter, system-ui, sans-serif; color:var(--ink);
         background:#fff; overflow-x: clip; }}
  .wrap {{ max-width: 1240px; margin: 0 auto; padding: 0 20px; }}
  header {{ background: var(--green); color: #fff; padding: 40px 0 32px; }}
  .kicker {{ color: var(--lime); font-weight: 500; margin: 0 0 10px; }}
  h1 {{ font: 700 clamp(30px, 4.4vw, 50px)/1.06 "Inter Tight", Inter, sans-serif;
        margin: 0 0 14px; max-width: 22ch; }}
  .sub {{ color: #cfe3dc; margin: 0 0 28px; max-width: 70ch; }}
  .tiles {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            border-top: 1px solid rgba(255,255,255,.25); }}
  .tile {{ padding: 16px 16px 4px 0; }}
  .label {{ font-size: 14px; color: #cfe3dc; }}
  .value {{ font: 700 32px/1.15 "Inter Tight", Inter, sans-serif; margin: 6px 0 2px;
            color: var(--lime); }}
  .note {{ font-size: 14px; color: #cfe3dc; }}
  main {{ padding: 24px 0 64px; }}
  .card {{ border-bottom: 1px solid var(--line); padding: 16px 0; }}
  details {{ margin-top: 24px; }}
  summary {{ cursor: pointer; font-weight: 600; min-height: 44px; display: flex;
             align-items: center; }}
  .scroll {{ overflow-x: auto; }}
  table.data {{ border-collapse: collapse; width: 100%; font-size: 14px; }}
  table.data th, table.data td {{ padding: 6px 10px; text-align: right; white-space: nowrap;
                                  border-bottom: 1px solid var(--line); }}
  table.data th:first-child, table.data td:first-child {{ text-align: left; }}
  footer {{ color: var(--ink2); font-size: 14px; border-top: 4px solid var(--green);
            padding: 16px 0 40px; }}
  a {{ color: #0b6b5c; }}
</style>
</head>
<body>
<header><div class="wrap">
  <p class="kicker">Spanish electricity market · {start} to {end}</p>
  <h1>{headline}</h1>
  <p class="sub">Prices, generation mix and emissions, rebuilt every morning from the
     Red Eléctrica open-data API by an automated ELT pipeline (Python, DuckDB, dbt).</p>
  <div class="tiles">{tiles}</div>
</div></header>
<main class="wrap">
  {charts}
  <details><summary>Monthly data table</summary><div class="scroll">{table}</div>
    <p><a href="market_monthly.csv">Download CSV</a></p></details>
</main>
<footer><div class="wrap">Source: Red Eléctrica de España, REData API (apidatos.ree.es).
  Generated {generated}.</div></footer>
</body>
</html>
"""
