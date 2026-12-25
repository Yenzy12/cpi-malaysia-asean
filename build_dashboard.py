"""
build_dashboard.py
------------------
Malaysia's Fight Against Corruption Compared with ASEAN (2012-2025)
DSC651 Data Representation and Reporting Techniques - Group Project

What this script does (reproducible pipeline):
  1. Reads Transparency International's CPI 2025 results workbook (data/CPI2025_Results.xlsx).
  2. Filters the 11 ASEAN member states (Timor-Leste joined in Oct 2025).
  3. Cleans / reshapes the data and derives measures (change, ASEAN average, deviation of
     each source from the composite score, ASEAN rank).
  4. Writes the processed tables + a data dictionary to data/processed/.
  5. Builds every chart in Python with Plotly and exports them (plus the headline numbers)
     to assets/data.js, which index.html renders.

Run:
    pip install pandas plotly python-calamine
    python build_dashboard.py

Note: the TI workbook is saved in "Strict Open XML" format, which openpyxl cannot read,
so we use the calamine engine.
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "CPI2025_Results.xlsx"
OUT_DATA = ROOT / "data" / "processed"
OUT_ASSETS = ROOT / "assets"
OUT_DATA.mkdir(parents=True, exist_ok=True)
OUT_ASSETS.mkdir(parents=True, exist_ok=True)

# --------------------------------------------------------------------------------------
# 0. Constants
# --------------------------------------------------------------------------------------
ASEAN = {
    "BRN": "Brunei", "KHM": "Cambodia", "IDN": "Indonesia", "LAO": "Laos",
    "MYS": "Malaysia", "MMR": "Myanmar", "PHL": "Philippines", "SGP": "Singapore",
    "THA": "Thailand", "VNM": "Vietnam", "TLS": "Timor-Leste",
}
YEARS = list(range(2012, 2026))

# Palette - validated with the dataviz validator on the wine surface #22081a
# (lightness band, chroma, CVD separation incl. all pairs, normal-vision floor, contrast: all PASS)
GOLD = "#c98d16"      # Malaysia (focus entity) - songket gold
TEAL = "#169c92"      # selected comparator / improvement / "kinder than CPI"
VIOLET = "#a47ff2"    # decline / "harsher than CPI"
GREY = "#80697a"      # context countries
GREY_LIGHT = "#bb9fab"
WHITE = "#f6e6dc"     # reference lines (ASEAN average)
INK = "#fbf1ea"
INK_2 = "#d2b8bf"
SURF = "#22081a"
GRID = "rgba(255,232,222,0.08)"
FONT = "'Mona Sans', 'Segoe UI', system-ui, sans-serif"
COND = "'Mona Condensed', 'Mona Sans', 'Arial Narrow', sans-serif"

ISO2 = {"BRN": "bn", "KHM": "kh", "IDN": "id", "LAO": "la", "MYS": "my", "MMR": "mm",
        "PHL": "ph", "SGP": "sg", "THA": "th", "VNM": "vn", "TLS": "tl"}

SOURCE_SHORT = {
    "African Development Bank CPIA": "AfDB CPIA",
    "Bertelsmann Foundation Sustainable Governance Index": "Bertelsmann SGI",
    "Bertelsmann Foundation Transformation Index": "Bertelsmann BTI",
    "Economist Intelligence Unit Country Ratings": "EIU Country Ratings",
    "Freedom House Nations In Transit": "Freedom House NIT",
    "Freedom House Nations in Transit": "Freedom House NIT",
    "Global Insights Country Risk Ratings": "S&P Global Insight",
    "IMD World Competitiveness Yearbook": "IMD World Competitiveness",
    "PERC Asia Risk Guide": "PERC Asia Risk Guide",
    "PRS International Country Risk Guide": "PRS ICRG",
    "Varieties of Democracy Project": "V-Dem",
    "World Bank CPIA": "World Bank CPIA",
    "World Economic Forum EOS": "WEF Executive Opinion Survey",
    "World Justice Project Rule of Law Index": "WJP Rule of Law Index",
    "Transparency International Bribe Payers Survey": "TI Bribe Payers Survey",
}


def read(sheet: str, header: int = 3) -> pd.DataFrame:
    df = pd.read_excel(RAW, sheet_name=sheet, header=header, engine="calamine")
    df.columns = [str(c).strip() for c in df.columns]
    return df


# --------------------------------------------------------------------------------------
# 1. Load
# --------------------------------------------------------------------------------------
hist = read("CPI Historical")                     # long: country-year, 2012-2025
cpi25 = read("CPI2025")                           # 2025 wide incl. 2025 source scores
sig = read("Significant Changes since 2012 ")     # TI's statistically significant changes

hist = hist.rename(columns={"Country / Territory": "country_raw"})
hist = hist[hist["ISO3"].notna() & hist["Year"].notna()].copy()
hist["Year"] = hist["Year"].astype(int)
hist = hist[hist["Year"].between(2012, 2025)]

# global context per year (all countries scored)
glob = (hist.dropna(subset=["CPI score"])
        .groupby("Year").agg(global_avg=("CPI score", "mean"), n_countries=("CPI score", "size"))
        .reset_index())

# --------------------------------------------------------------------------------------
# 2. Filter + clean ASEAN
# --------------------------------------------------------------------------------------
a = hist[hist["ISO3"].isin(ASEAN)].copy()
a["country"] = a["ISO3"].map(ASEAN)
keep = {"country": "country", "ISO3": "iso3", "Year": "year", "Region": "ti_region",
        "CPI score": "cpi_score", "Rank": "global_rank", "Standard error": "standard_error",
        "Number of sources": "n_sources", "Lower CI": "lower_ci", "Upper CI": "upper_ci"}
panel = a[list(keep)].rename(columns=keep)

# complete the panel (11 countries x 14 years) so missing years are explicit
full = pd.MultiIndex.from_product([sorted(ASEAN), YEARS], names=["iso3", "year"]).to_frame(index=False)
panel = full.merge(panel.drop(columns="country"), on=["iso3", "year"], how="left")
panel["country"] = panel["iso3"].map(ASEAN)
panel["ti_region"] = panel["ti_region"].fillna("AP")
panel["score_available"] = panel["cpi_score"].notna()
panel = panel.merge(glob, left_on="year", right_on="Year", how="left").drop(columns="Year")
panel["asean_member_since"] = np.where(panel["iso3"] == "TLS", 2025,
                                       np.where(panel["iso3"].isin(["KHM"]), 1999,
                                       np.where(panel["iso3"].isin(["MMR", "LAO"]), 1997,
                                       np.where(panel["iso3"] == "VNM", 1995,
                                       np.where(panel["iso3"] == "BRN", 1984, 1967)))))

# derived: ASEAN average (countries with a score that year) and ASEAN rank
panel["asean_avg"] = panel.groupby("year")["cpi_score"].transform("mean")
panel["asean_rank"] = panel.groupby("year")["cpi_score"].rank(ascending=False, method="min")
panel["asean_n"] = panel.groupby("year")["cpi_score"].transform("count")
panel["gap_to_asean_avg"] = panel["cpi_score"] - panel["asean_avg"]
base12 = panel[panel.year == 2012].set_index("iso3")["cpi_score"]
panel["change_since_2012"] = panel["cpi_score"] - panel["iso3"].map(base12)
panel = panel[["country", "iso3", "year", "ti_region", "asean_member_since", "cpi_score",
               "score_available", "global_rank", "n_countries", "standard_error", "n_sources",
               "lower_ci", "upper_ci", "asean_avg", "asean_rank", "asean_n", "gap_to_asean_avg",
               "global_avg", "change_since_2012"]].sort_values(["country", "year"])
panel.to_csv(OUT_DATA / "asean_cpi_2012_2025.csv", index=False, float_format="%.3f")

# --------------------------------------------------------------------------------------
# 3. Source-level data (the 13 underlying data sources) - long format, ASEAN
# --------------------------------------------------------------------------------------
src_cols = [c for c in hist.columns if c in SOURCE_SHORT]
sl = a.melt(id_vars=["country", "ISO3", "Year", "CPI score"], value_vars=src_cols,
            var_name="source", value_name="source_score").dropna(subset=["source_score"])
sl = sl.rename(columns={"ISO3": "iso3", "Year": "year", "CPI score": "cpi_score"})
sl["source_short"] = sl["source"].map(SOURCE_SHORT)
sl["deviation_from_cpi"] = sl["source_score"] - sl["cpi_score"]
sl = sl.sort_values(["country", "year", "source_short"])
sl.to_csv(OUT_DATA / "asean_cpi_sources_long.csv", index=False, float_format="%.3f")

# 2025 source scores: cross-check historical sheet against the CPI2025 sheet
c25 = cpi25[cpi25["ISO3"].isin(ASEAN)]
chk = sl[(sl.year == 2025) & (sl.iso3 == "MYS")].set_index("source_short")["source_score"].round(2)
src25_cols = [c for c in cpi25.columns if c in SOURCE_SHORT]
chk2 = (c25[c25.ISO3 == "MYS"][src25_cols].T.iloc[:, 0].dropna()
        .rename(index=SOURCE_SHORT).round(2))
assert set(chk.index) == set(chk2.index) and (chk.sort_index() - chk2.sort_index()).abs().max() < 0.01, \
    "2025 source scores differ between sheets"

# --------------------------------------------------------------------------------------
# 4. Headline numbers (all text numbers on the page come from here)
# --------------------------------------------------------------------------------------
P = panel.set_index(["iso3", "year"])
mys = panel[panel.iso3 == "MYS"].set_index("year")
m25 = mys.loc[2025]
peak_year = int(mys["cpi_score"].idxmax())
low_val = mys["cpi_score"].min()
low_years = [int(y) for y in mys.index[mys["cpi_score"] == low_val]]
asean25 = panel[panel.year == 2025].dropna(subset=["cpi_score"]).sort_values("cpi_score", ascending=False)
m_src25 = sl[(sl.iso3 == "MYS") & (sl.year == 2025)].sort_values("source_score")


def first_last_change(iso, start):
    s = P.loc[iso]["cpi_score"]
    if pd.isna(s.get(start)):
        return None
    return float(s[2025] - s[start])


changes12 = {ASEAN[i]: first_last_change(i, 2012) for i in ASEAN}
changes12 = {k: v for k, v in changes12.items() if v is not None}
best = max(changes12, key=changes12.get)
worst = min(changes12, key=changes12.get)
sig_a = sig[sig["ISO3"].isin(ASEAN)][["Country", "ISO3", "CPI2025", "Reference Year",
                                      "CPI score for reference year", "Direction of Change",
                                      "Category"]]
mmr_peak_year = int(P.loc["MMR"]["cpi_score"].idxmax())

stats = {
    "mys_2025": int(m25.cpi_score), "mys_2012": int(mys.loc[2012, "cpi_score"]),
    "mys_change": int(m25.cpi_score - mys.loc[2012, "cpi_score"]),
    "mys_rank_2025": int(m25.global_rank), "mys_rank_2012": int(mys.loc[2012, "global_rank"]),
    "n_countries_2025": int(m25.n_countries), "n_countries_2012": int(mys.loc[2012, "n_countries"]),
    "mys_peak": int(mys["cpi_score"].max()), "mys_peak_year": peak_year,
    "mys_low": int(low_val), "mys_low_years": low_years,
    "mys_ci_low": round(float(m25.lower_ci), 1), "mys_ci_high": round(float(m25.upper_ci), 1),
    "mys_sources_2025": int(m25.n_sources),
    "mys_mean_2012_2025": round(float(mys["cpi_score"].mean()), 1),
    "mys_range_years": f"{int(mys['cpi_score'].min())}-{int(mys['cpi_score'].max())}",
    "mys_asean_rank_2025": int(m25.asean_rank), "asean_n_2025": int(m25.asean_n),
    "asean_avg_2025": round(float(m25.asean_avg), 1),
    "asean_avg_2012": round(float(mys.loc[2012, "asean_avg"]), 1),
    "global_avg_2025": round(float(m25.global_avg), 1),
    "ap_avg_2025": 45,
    "mys_gap_asean_2025": round(float(m25.gap_to_asean_avg), 1),
    "sgp_2025": int(P.loc[("SGP", 2025), "cpi_score"]),
    "brn_2025": int(P.loc[("BRN", 2025), "cpi_score"]),
    "gap_to_sgp": int(P.loc[("SGP", 2025), "cpi_score"] - m25.cpi_score),
    "lead_over_tls": int(m25.cpi_score - P.loc[("TLS", 2025), "cpi_score"]),
    "top_asean": asean25.iloc[0].country, "bottom_asean": asean25.iloc[-1].country,
    "bottom_asean_score": int(asean25.iloc[-1].cpi_score),
    "src_low_name": m_src25.iloc[0].source_short, "src_low": round(float(m_src25.iloc[0].source_score), 1),
    "src_high_name": m_src25.iloc[-1].source_short, "src_high": round(float(m_src25.iloc[-1].source_score), 1),
    "src_spread": round(float(m_src25.iloc[-1].source_score - m_src25.iloc[0].source_score), 1),
    "src_below_cpi": int((m_src25.source_score < m25.cpi_score).sum()),
    "best_country": best, "best_change": int(changes12[best]),
    "worst_country": worst, "worst_change": int(changes12[worst]),
    "changes12": {k: int(v) for k, v in sorted(changes12.items(), key=lambda kv: -kv[1])},
    "mmr_peak": int(P.loc["MMR"]["cpi_score"].max()), "mmr_peak_year": mmr_peak_year,
    "mmr_2025": int(P.loc[("MMR", 2025), "cpi_score"]),
    "significant": sig_a.to_dict(orient="records"),
    "brunei_missing_years": [int(y) for y in P.loc["BRN"].index[P.loc["BRN"]["cpi_score"].isna()]],
    "rows_panel": int(len(panel)), "rows_scored": int(panel["score_available"].sum()),
    "rows_sources": int(len(sl)),
}
# PERC every year (is it persistently the harshest?)
perc = sl[(sl.iso3 == "MYS") & (sl.source_short == "PERC Asia Risk Guide")].set_index("year")["source_score"]
stats["perc_below_cpi_years"] = int((perc < mys.loc[perc.index, "cpi_score"]).sum())
stats["perc_years"] = int(perc.size)

# 3D hero data: score matrix ordered by 2025 score
order = list(asean25.country) + [ASEAN[i] for i in ASEAN if ASEAN[i] not in set(asean25.country)]
mat = panel.pivot(index="country", columns="year", values="cpi_score").loc[order]
stats["matrix"] = {"countries": order, "years": YEARS,
                   "scores": [[None if pd.isna(v) else int(v) for v in row] for row in mat.values]}

# --------------------------------------------------------------------------------------
# 5. Data dictionary
# --------------------------------------------------------------------------------------
dictionary = [
    ("country", "string", "asean_cpi_2012_2025.csv", "Country name (short form, e.g. 'Brunei', 'Laos')."),
    ("iso3", "string", "both", "ISO 3166-1 alpha-3 country code; join key."),
    ("year", "integer", "both", "CPI edition year (2012-2025). 2012 is the first year of the current, comparable methodology."),
    ("ti_region", "string", "asean_cpi_2012_2025.csv", "TI region code. All ASEAN states are 'AP' (Asia Pacific)."),
    ("asean_member_since", "integer", "asean_cpi_2012_2025.csv", "Year of ASEAN accession (Timor-Leste = 2025)."),
    ("cpi_score", "integer (0-100)", "both", "Corruption Perceptions Index score: 0 = highly corrupt, 100 = very clean. Empty when TI had < 3 sources."),
    ("score_available", "boolean", "asean_cpi_2012_2025.csv", "False where TI did not publish a score (Brunei in some years)."),
    ("global_rank", "integer", "asean_cpi_2012_2025.csv", "Rank among all scored countries that year (1 = cleanest). Depends on how many countries are scored."),
    ("n_countries", "integer", "asean_cpi_2012_2025.csv", "Number of countries scored globally that year (derived)."),
    ("standard_error", "float", "asean_cpi_2012_2025.csv", "Standard error of the CPI score (spread of the underlying sources)."),
    ("n_sources", "integer", "asean_cpi_2012_2025.csv", "Number of independent data sources used for the score (min. 3)."),
    ("lower_ci / upper_ci", "float", "asean_cpi_2012_2025.csv", "Lower / upper bound of TI's 90% confidence interval for the score."),
    ("asean_avg", "float", "asean_cpi_2012_2025.csv", "Derived: mean CPI score of ASEAN countries with a score that year."),
    ("asean_rank", "integer", "asean_cpi_2012_2025.csv", "Derived: rank within ASEAN that year (1 = cleanest; ties share the rank)."),
    ("asean_n", "integer", "asean_cpi_2012_2025.csv", "Derived: number of ASEAN countries with a score that year."),
    ("gap_to_asean_avg", "float", "asean_cpi_2012_2025.csv", "Derived: cpi_score - asean_avg (points)."),
    ("global_avg", "float", "asean_cpi_2012_2025.csv", "Derived: mean CPI score of all scored countries that year."),
    ("change_since_2012", "integer", "asean_cpi_2012_2025.csv", "Derived: cpi_score - 2012 score (points)."),
    ("source / source_short", "string", "asean_cpi_sources_long.csv", "Name of the underlying data source (full / abbreviated)."),
    ("source_score", "float (0-100)", "asean_cpi_sources_long.csv", "The source's assessment, rescaled by TI to the 0-100 CPI scale."),
    ("deviation_from_cpi", "float", "asean_cpi_sources_long.csv", "Derived: source_score - cpi_score. Negative = this source is harsher than the composite."),
]
pd.DataFrame(dictionary, columns=["variable", "data_type", "file", "description"]).to_csv(
    OUT_DATA / "data_dictionary.csv", index=False)
stats["dictionary"] = [dict(zip(["variable", "type", "file", "description"], r)) for r in dictionary]

# --------------------------------------------------------------------------------------
# 6. Charts (Plotly, Python)
# --------------------------------------------------------------------------------------
import base64

FLAG_DIR = OUT_ASSETS / "flags"
C2ISO = {v: k for k, v in ASEAN.items()}
FLAG = {}
for iso, c in ASEAN.items():
    fp = FLAG_DIR / f"{ISO2[iso]}.png"
    if fp.exists():
        FLAG[c] = "data:image/png;base64," + base64.b64encode(fp.read_bytes()).decode()
stats["iso2"] = {c: ISO2[i] for i, c in ASEAN.items()}
stats["iso2_by_iso3"], stats["name_by_iso3"] = dict(ISO2), dict(ASEAN)


def flags_y(countries, size=0.46):
    """Flag images next to the category labels of a horizontal chart (y = country)."""
    return [dict(source=FLAG[c], xref="paper", yref="y", x=-0.012, y=c, sizex=0.032, sizey=size,
                 xanchor="right", yanchor="middle", sizing="contain", layer="above")
            for c in countries if c in FLAG]


def base_layout(height=420, **kw):
    lay = dict(
        height=height, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, color=INK_2, size=13.5),
        margin=dict(l=56, r=24, t=24, b=48),
        hoverlabel=dict(bgcolor="#3a1429", bordercolor="rgba(240,182,58,0.55)",
                        font=dict(family=FONT, color=INK, size=13.5), align="left"),
        xaxis=dict(gridcolor=GRID, zeroline=False, linecolor="rgba(255,255,255,0.14)",
                   tickfont=dict(family=COND, size=13.5), showspikes=False, ticks="outside",
                   tickcolor="rgba(255,255,255,0.14)", ticklen=4),
        yaxis=dict(gridcolor=GRID, zeroline=False, linecolor="rgba(255,255,255,0.14)",
                   tickfont=dict(family=COND, size=13.5)),
        legend=dict(orientation="h", y=1.08, x=0, font=dict(color=INK_2, size=13.5, family=COND),
                    bgcolor="rgba(0,0,0,0)"),
        hovermode="closest",
        modebar=dict(bgcolor="rgba(0,0,0,0)", color="rgba(255,255,255,0.35)", activecolor=GOLD),
    )
    lay.update(kw)
    return lay


MENU = dict(bgcolor="#3a1429", bordercolor="rgba(255,255,255,0.16)",
            font=dict(color=INK, size=13.5, family=COND))
LABEL_BG = "rgba(34,8,26,0.86)"
FLAG_GAP = " " * 3 + " "  # room for the flag between the label and the axis
charts = {}

# ---- Q1a: Malaysia trend with 90% CI, ASEAN avg and global avg ------------------------
m = mys.reset_index()
f = go.Figure()
f.add_trace(go.Scatter(x=m.year, y=m.upper_ci, mode="lines", line=dict(width=0), hoverinfo="skip",
                       showlegend=False))
f.add_trace(go.Scatter(x=m.year, y=m.lower_ci, mode="lines", line=dict(width=0), fill="tonexty",
                       fillcolor="rgba(240,182,58,0.13)", name="Margin of error (90%)",
                       hoverinfo="skip"))
f.add_trace(go.Scatter(x=m.year, y=m.global_avg.round(1), mode="lines", name="World average",
                       line=dict(color=GREY_LIGHT, width=1.5, dash="dot"),
                       hovertemplate="World average: <b>%{y:.1f}</b><extra></extra>"))
f.add_trace(go.Scatter(x=m.year, y=m.asean_avg.round(1), mode="lines", name="ASEAN average",
                       line=dict(color=WHITE, width=1.6, dash="dash"),
                       hovertemplate="ASEAN average: <b>%{y:.1f}</b><extra></extra>"))
yoy = m.cpi_score.diff()
f.add_trace(go.Scatter(
    x=m.year, y=m.cpi_score, mode="lines+markers", name="Malaysia CPI score",
    line=dict(color=GOLD, width=3, shape="linear"),
    marker=dict(size=10, color=GOLD, line=dict(color=SURF, width=2.5)),
    customdata=np.stack([m.global_rank, m.n_countries, m.lower_ci.round(1), m.upper_ci.round(1),
                         m.n_sources, m.asean_rank, m.asean_n,
                         [("–" if pd.isna(v) else f"{v:+.0f}") for v in yoy],
                         m.gap_to_asean_avg.round(1)], axis=1),
    hovertemplate=("<b>Malaysia: %{y}</b> / 100  (%{customdata[7]} vs previous year)"
                   "<br>90% CI %{customdata[2]}–%{customdata[3]} · %{customdata[4]} sources"
                   "<br>Global rank %{customdata[0]} of %{customdata[1]} · ASEAN rank %{customdata[5]} of %{customdata[6]}"
                   "<br>Gap to ASEAN average: +%{customdata[8]}<extra></extra>")))
f.add_hline(y=stats["mys_2012"], line=dict(color="rgba(240,182,58,0.35)", width=1, dash="dot"))
f.add_annotation(x=2025.35, y=stats["mys_2012"], text="2012 baseline", showarrow=False, xanchor="right",
                 yanchor="top", font=dict(color="rgba(240,190,90,0.95)", size=12.5, family=COND))
ann = [(2012, stats["mys_2012"], f"2012: {stats['mys_2012']}", -34),
       (peak_year, stats["mys_peak"], f"Peak {peak_year}: {stats['mys_peak']}", -38),
       (2025, stats["mys_2025"], f"2025: {stats['mys_2025']}", -38)]
for y_, v, t, ay in ann:
    f.add_annotation(x=y_, y=v, text=t, showarrow=True, arrowhead=0, arrowcolor=GOLD, arrowwidth=1.2,
                     ax=26 if y_ == 2012 else 0, ay=ay, font=dict(color=INK, size=13.5, family=COND), bgcolor=LABEL_BG,
                     bordercolor="rgba(240,182,58,0.6)", borderwidth=1, borderpad=4)
groups, cur = [], [low_years[0]]
for ly in low_years[1:]:
    if ly == cur[-1] + 1:
        cur.append(ly)
    else:
        groups.append(cur); cur = [ly]
groups.append(cur)
for g in groups:
    lbl = f"Low: {int(low_val)}" + (f" ({g[0]}–{str(g[-1])[2:]})" if len(g) > 1 else f" ({g[0]})")
    f.add_annotation(x=sum(g) / len(g), y=low_val, text=lbl, showarrow=True, arrowhead=0,
                     arrowcolor=GREY_LIGHT, ax=0, ay=34, font=dict(color=INK_2, size=12.5, family=COND),
                     bgcolor=LABEL_BG)
# end labels for the reference lines
for yv, t, col in [(float(m.asean_avg.iloc[-1]), f"ASEAN avg {m.asean_avg.iloc[-1]:.1f}", WHITE),
                   (float(m.global_avg.iloc[-1]), f"World avg {m.global_avg.iloc[-1]:.1f}", GREY_LIGHT)]:
    f.add_annotation(x=2025, y=yv, text=t, showarrow=False, xanchor="left", xshift=8,
                     yshift=-7 if "ASEAN" in t else 7, font=dict(color=col, size=12.5, family=COND))
f.update_layout(**base_layout(440, margin=dict(l=56, r=96, t=56, b=44), hovermode="x unified",
                             legend=dict(orientation="h", y=1.13, x=0, font=dict(color=INK_2, size=13.5, family=COND))))
f.update_yaxes(range=[25, 62], title=dict(text="Score  (↑ higher = cleaner)", font=dict(size=12.5)))
f.update_xaxes(dtick=1, range=[2011.6, 2025.4], showspikes=True, spikemode="across", spikethickness=1,
               spikecolor="rgba(255,255,255,0.25)", spikedash="solid")
charts["q1_trend"] = f

# ---- Q1b: year-on-year change ----------------------------------------------------------
d = m.assign(yoy=yoy).dropna(subset=["yoy"])
f = go.Figure(go.Bar(
    x=d.year, y=d.yoy, marker=dict(color=[TEAL if v > 0 else VIOLET if v < 0 else GREY for v in d.yoy],
                                   cornerradius=4, line=dict(color=SURF, width=2)),
    text=[f"{v:+.0f}" if v else "0" for v in d.yoy], textposition="outside",
    textfont=dict(family=COND, color=INK, size=13.5), cliponaxis=False,
    customdata=np.stack([d.cpi_score - d.yoy, d.cpi_score], axis=1),
    hovertemplate="<b>%{x}</b><br>%{customdata[0]} → %{customdata[1]}  (<b>%{y:+}</b> points)<extra></extra>"))
f.add_hline(y=0, line=dict(color="rgba(255,255,255,0.35)", width=1))
rises, falls = int((d.yoy > 0).sum()), int((d.yoy < 0).sum())
stats["mys_yoy_up"], stats["mys_yoy_down"], stats["mys_yoy_flat"] = rises, falls, int((d.yoy == 0).sum())
stats["mys_yoy_max"] = int(d.yoy.abs().max())
f.update_layout(**base_layout(400, margin=dict(l=56, r=24, t=24, b=44), bargap=0.35))
f.update_yaxes(range=[-7.5, 7.5], dtick=2, title=dict(text="Change vs last year (↑ up · ↓ down)", font=dict(size=12.5)))
f.update_xaxes(dtick=1, range=[2012.4, 2025.6])
charts["q1_yoy"] = f

# ---- Q1c: global rank (separate chart - no dual axis) ----------------------------------
f = go.Figure()
f.add_trace(go.Scatter(
    x=m.year, y=m.global_rank, mode="lines+markers+text", line=dict(color=GOLD, width=2.4),
    fill="tozeroy", fillcolor="rgba(240,182,58,0.06)",
    marker=dict(size=9, color=GOLD, line=dict(color=SURF, width=2)),
    text=[str(int(v)) if y_ in (2012, 2017, 2019, 2025) else "" for y_, v in zip(m.year, m.global_rank)],
    textposition=["bottom center" if y_ == 2017 else "top center" for y_ in m.year], textfont=dict(family=COND, color=INK, size=13.5),
    customdata=np.stack([m.n_countries, m.cpi_score], axis=1),
    hovertemplate="<b>%{x}</b><br>Global rank <b>%{y}</b> of %{customdata[0]}<br>CPI score %{customdata[1]}<extra></extra>",
    showlegend=False))
f.update_layout(**base_layout(400, margin=dict(l=56, r=24, t=24, b=44)))
f.update_yaxes(range=[70, 42], title=dict(text="World rank  (↑ higher on chart = better)", font=dict(size=12.5)))
f.update_xaxes(dtick=1, range=[2011.6, 2025.4])
charts["q1_rank"] = f

# ---- Q2a: ASEAN 2025 ranked bars with CI + flags --------------------------------------
r = asean25.sort_values("cpi_score")
cols = [GOLD if c == "Malaysia" else GREY for c in r.country]
f = go.Figure()
f.add_trace(go.Bar(
    y=r.country, x=r.cpi_score, orientation="h", marker=dict(color=cols, cornerradius=4,
                                                            line=dict(color=SURF, width=2)),
    error_x=dict(type="data", symmetric=False, array=(r.upper_ci - r.cpi_score).round(1),
                 arrayminus=(r.cpi_score - r.lower_ci).round(1), color="rgba(237,237,240,0.5)",
                 thickness=1.2, width=3),
    text=[f"{int(v)}" for v in r.cpi_score], textposition="none", cliponaxis=False,
    customdata=np.stack([r.global_rank, r.lower_ci.round(1), r.upper_ci.round(1), r.n_sources,
                         r.asean_member_since, r.asean_rank, (r.cpi_score - stats["mys_2025"]).astype(int)], axis=1),
    hovertext=r.country,
    hovertemplate=("<b>%{hovertext}</b>, ASEAN #%{customdata[5]}<br>CPI 2025: <b>%{text}</b>  (%{customdata[6]:+} vs Malaysia)"
                   "<br>90% CI: %{customdata[1]}–%{customdata[2]}"
                   "<br>Global rank: %{customdata[0]} of " + str(stats["n_countries_2025"]) +
                   "<br>Sources: %{customdata[3]} · ASEAN member since %{customdata[4]}<extra></extra>"),
    showlegend=False))
# scores as their own text layer, because Plotly shrinks text placed inside thin bars
for part, col in [(r[r.country != "Malaysia"], INK), (r[r.country == "Malaysia"], SURF)]:
    f.add_trace(go.Scatter(
        x=[1] * len(part), y=part.country, mode="text", text=[f"<b>{int(v)}</b>" for v in part.cpi_score],
        textposition="middle right", textfont=dict(family=COND, size=14, color=col), hoverinfo="skip", showlegend=False))
f.update_yaxes(categoryorder="array", categoryarray=list(r.country))
for xv, lbl, col, dash, yshift in [(stats["asean_avg_2025"], f"ASEAN avg {stats['asean_avg_2025']}", WHITE, "dash", 0),
                                   (stats["global_avg_2025"], f"World avg {stats['global_avg_2025']}", GREY_LIGHT, "dot", 1),
                                   (45, "Asia-Pacific avg 45", GREY_LIGHT, "dashdot", 2)]:
    f.add_vline(x=xv, line=dict(color=col, width=1.4, dash=dash))
    f.add_annotation(x=xv, y=1.02 + 0.06 * yshift, yref="paper", text=lbl, yanchor="bottom", showarrow=False,
                     xanchor="left", xshift=4, font=dict(color=col, size=12.5, family=COND))
f.update_layout(**base_layout(490, margin=dict(l=128, r=40, t=84, b=44), bargap=0.3,
                             images=flags_y(r.country)))
f.update_xaxes(range=[0, 100], title=dict(text="2025 score  (→ further right = cleaner)", font=dict(size=12.5)))
f.update_yaxes(tickfont=dict(family=FONT, size=13, color=INK), gridcolor="rgba(0,0,0,0)", ticksuffix=FLAG_GAP)
charts["q2_rank"] = f

# ---- shared: comparator styling for multi-country line charts ---------------------------
countries = list(order)  # sorted by 2025 score


def style_for(cmp):
    colors, widths, ops, msz = [], [], [], []
    for c in countries:
        if c == "Malaysia":
            colors.append(GOLD); widths.append(3.2); ops.append(1); msz.append(8)
        elif c == cmp:
            colors.append(TEAL); widths.append(2.8); ops.append(1); msz.append(8)
        else:
            colors.append(GREY); widths.append(1.3); ops.append(0.4 if cmp else 0.7); msz.append(5)
    return colors, widths, ops, msz


def comparator_menu(fig, default, extra_layout, y=1.15):
    btns = []
    for cmp in [None] + [c for c in countries if c != "Malaysia"]:
        colors, widths, ops, msz = style_for(cmp)
        btns.append(dict(label=("Compare: " + cmp) if cmp else "No comparison", method="update",
                         args=[{"line.color": colors, "line.width": widths, "opacity": ops,
                                "marker.size": msz, "marker.color": colors}, extra_layout(cmp)]))
    colors, widths, ops, msz = style_for(default)
    for i, tr in enumerate(fig.data[:len(countries)]):
        tr.line.color, tr.line.width, tr.opacity = colors[i], widths[i], ops[i]
        tr.marker.size, tr.marker.color = msz[i], colors[i]
    fig.update_layout(updatemenus=[dict(type="dropdown", buttons=btns, x=0, xanchor="left", y=y, yanchor="top",
                                        active=1 + [c for c in countries if c != "Malaysia"].index(default),
                                        pad=dict(l=4, r=4, t=2, b=2), **MENU)])
    fig.update_layout(**extra_layout(default))


# ---- Q2b: all ASEAN trends, Malaysia gold, selectable comparator ------------------------
last = panel[panel.year == 2025].set_index("country")
default_cmp = "Singapore"
f = go.Figure()
for c in countries:
    d = panel[panel.country == c]
    f.add_trace(go.Scatter(
        x=d.year, y=d.cpi_score, mode="lines+markers", name=c, connectgaps=False,
        customdata=np.stack([d.asean_rank.fillna(0).astype(int), d.asean_n, d.global_rank.fillna(0).astype(int),
                             (d.cpi_score - mys.cpi_score.values).round(0)], axis=1),
        hovertemplate=(f"<b>{c}</b> %{{x}}: <b>%{{y}}</b><br>ASEAN rank %{{customdata[0]}} of %{{customdata[1]}}"
                       + ("" if c == "Malaysia" else "<br>%{customdata[3]:+} vs Malaysia") + "<extra></extra>"),
        showlegend=False))


def trend_labels(cmp):
    out, imgs = [], []
    for c, col in [("Malaysia", GOLD), (cmp, TEAL)]:
        if not c:
            continue
        yv = float(last.loc[c, "cpi_score"])
        out.append(dict(x=2025, y=yv, xanchor="left", xshift=62, showarrow=False,
                        text=f"<b>{c}</b> {int(yv)}", font=dict(color=INK, size=13.5, family=COND),
                        bgcolor=LABEL_BG, bordercolor=col, borderwidth=1, borderpad=3))
        imgs.append(dict(source=FLAG[c], xref="paper", yref="y", x=1.012, y=yv, sizex=0.04, sizey=4.5,
                         xanchor="left", yanchor="middle", sizing="contain", layer="above"))
    return {"annotations": out, "images": imgs}


f.update_layout(**base_layout(480, margin=dict(l=56, r=150, t=60, b=44)))
comparator_menu(f, default_cmp, trend_labels)
f.update_yaxes(range=[0, 100], title=dict(text="Score  (↑ higher = cleaner)", font=dict(size=12.5)))
f.update_xaxes(dtick=1, range=[2011.6, 2025.4])
charts["q2_trends"] = f
stats["q2_compare_default"] = default_cmp

# ---- Q2c: ASEAN position over time (bump chart) ----------------------------------------
pos = panel.dropna(subset=["cpi_score"]).copy()
pos["pos"] = (pos.sort_values(["year", "cpi_score", "country"], ascending=[True, False, True])
              .groupby("year").cumcount() + 1)
pos = pos.sort_values(["country", "year"])
full_pos = panel[["country", "year"]].merge(pos[["country", "year", "pos", "cpi_score", "asean_rank", "asean_n"]],
                                            on=["country", "year"], how="left")
f = go.Figure()
for c in countries:
    d = full_pos[full_pos.country == c]
    f.add_trace(go.Scatter(
        x=d.year, y=d.pos, mode="lines+markers", name=c, connectgaps=False, line=dict(shape="spline", smoothing=0.6),
        customdata=np.stack([d.cpi_score.fillna(0).astype(int), d.asean_rank.fillna(0).astype(int), d.asean_n.fillna(0).astype(int)], axis=1),
        hovertemplate=f"<b>{c}</b> %{{x}}<br>Position %{{y}} in ASEAN (official rank %{{customdata[1]}} of %{{customdata[2]}})<br>CPI %{{customdata[0]}}<extra></extra>",
        showlegend=False))
end_pos = full_pos[full_pos.year == 2025].set_index("country")
start_pos = full_pos[full_pos.year == 2012].set_index("country")


def bump_labels(cmp):
    ann, imgs = [], []
    for c in countries:
        hi = c in ("Malaysia", cmp)
        col = GOLD if c == "Malaysia" else (TEAL if c == cmp else INK_2)
        for yr, tbl, xa, xs in [(2025, end_pos, "left", 56)]:
            p_ = tbl.loc[c, "pos"]
            if pd.isna(p_):
                continue
            ann.append(dict(x=yr, y=float(p_), text=(f"<b>{c}</b>" if hi else c) if yr == 2025 else f"{int(p_)}",
                            showarrow=False, xanchor=xa, xshift=xs, font=dict(color=col if hi else INK_2, size=13.5, family=COND)))
            if yr == 2025:
                imgs.append(dict(source=FLAG[c], xref="paper", yref="y", x=1.012, y=float(p_), sizex=0.04, sizey=0.5,
                                 xanchor="left", yanchor="middle", sizing="contain", layer="above",
                                 opacity=1 if hi or not cmp else 0.55))
    return {"annotations": ann, "images": imgs}


f.update_layout(**base_layout(480, margin=dict(l=40, r=150, t=60, b=44)))
comparator_menu(f, "Vietnam", bump_labels)
f.update_yaxes(autorange=False, range=[11.6, 0.4], dtick=1, title=dict(text="Place in ASEAN  (1st = cleanest)", font=dict(size=12.5)),
               gridcolor="rgba(255,255,255,0.03)")
f.update_xaxes(dtick=1, range=[2011.6, 2025.3])
charts["q2_bump"] = f

# ---- Q2d: Malaysia's gap to the ASEAN average and to Singapore (same unit: points) ------
sg = P.loc["SGP"]["cpi_score"]
gap = mys.assign(to_sgp=(mys.cpi_score - sg.values)).reset_index()
f = go.Figure()
f.add_trace(go.Bar(x=gap.year, y=gap.gap_to_asean_avg.round(1), name="Lead over ASEAN average",
                   marker=dict(color=GOLD, cornerradius=4, line=dict(color=SURF, width=2)), opacity=0.9,
                   text=[f"+{v:.1f}" if y_ in (2012, int(gap.year[gap.gap_to_asean_avg.idxmax()]), int(gap.year[gap.gap_to_asean_avg.idxmin()]), 2025) else ""
                         for y_, v in zip(gap.year, gap.gap_to_asean_avg)],
                   textposition="outside", textfont=dict(family=COND, color=INK, size=13.5), cliponaxis=False,
                   customdata=np.stack([gap.cpi_score, gap.asean_avg.round(1), gap.asean_n], axis=1),
                   hovertemplate="<b>%{x}</b><br>Malaysia %{customdata[0]} vs ASEAN avg %{customdata[1]} (%{customdata[2]} countries)<br>Lead: <b>%{y:+.1f}</b> points<extra></extra>"))
stats["gap_asean_2012"] = round(float(gap.gap_to_asean_avg.iloc[0]), 1)
stats["gap_asean_max"] = round(float(gap.gap_to_asean_avg.max()), 1)
stats["gap_asean_max_year"] = int(gap.year[gap.gap_to_asean_avg.idxmax()])
f.update_layout(**base_layout(420, margin=dict(l=56, r=24, t=40, b=44), bargap=0.3, showlegend=False))
f.update_yaxes(range=[0, max(16, float(gap.gap_to_asean_avg.max()) + 3)], title=dict(text="Points Malaysia is above the ASEAN average", font=dict(size=12.5)))
f.update_xaxes(dtick=1, range=[2011.4, 2025.6])
charts["q2_gap"] = f

# ---- Q2e: heatmap country x year (single-hue ramp) + flags ----------------------------
hm = mat.copy()
txt = hm.map(lambda v: "–" if pd.isna(v) else str(int(v)))
asean_rank_mat = panel.pivot(index="country", columns="year", values="asean_rank").loc[order]
f = go.Figure(go.Heatmap(
    z=hm.values, x=[str(y) for y in YEARS], y=order, zmin=10, zmax=90,
    colorscale=[[0, "#3a1229"], [0.2, "#5a2540"], [0.4, "#74394f"], [0.68, "#98616f"], [0.86, "#e3c6c1"], [1, "#f9ebe3"]],
    text=txt.values, texttemplate="%{text}", textfont=dict(family=COND, size=13.5),
    customdata=asean_rank_mat.values,
    hovertemplate="<b>%{y}</b> %{x}<br>CPI: <b>%{z}</b><br>ASEAN rank: %{customdata}<extra></extra>",
    xgap=3, ygap=3, colorbar=dict(title=dict(text="CPI", font=dict(size=12.5)), thickness=8, len=0.9,
                                  tickfont=dict(family=COND, size=12.5), outlinewidth=0)))
f.update_layout(**base_layout(470, margin=dict(l=128, r=24, t=16, b=40), images=flags_y(order, 0.42)))
f.update_yaxes(autorange="reversed", tickfont=dict(family=FONT, size=13, color=INK), gridcolor="rgba(0,0,0,0)",
               ticksuffix=FLAG_GAP)
f.update_xaxes(gridcolor="rgba(0,0,0,0)", side="bottom")
mi = order.index("Malaysia")
f.add_shape(type="rect", x0=-0.5, x1=len(YEARS) - 0.5, y0=mi - 0.5, y1=mi + 0.5,
            line=dict(color=GOLD, width=2.2), xref="x", yref="y")
charts["q2_heatmap"] = f

# ---- Q3a: data sources 2025 (selectable ASEAN country, default Malaysia) ---------------
f = go.Figure()
countries_src = [c for c in order if c in set(sl[sl.year == 2025].country)]
vis_index, shapes_for, ann_for = {}, {}, {}
for c in countries_src:
    d = sl[(sl.country == c) & (sl.year == 2025)].sort_values("source_score")
    cpi = float(d.cpi_score.iloc[0])
    row = panel[(panel.country == c) & (panel.year == 2025)].iloc[0]
    cols = [TEAL if v >= cpi else VIOLET for v in d.source_score]
    start = len(f.data)
    xs, ys = [], []
    for v, s in zip(d.source_score, d.source_short):
        xs += [cpi, v, None]; ys += [s, s, None]
    f.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color="rgba(237,237,240,0.28)", width=2),
                           hoverinfo="skip", showlegend=False, visible=(c == "Malaysia")))
    f.add_trace(go.Scatter(
        x=d.source_score.round(1), y=d.source_short, mode="markers+text",
        marker=dict(size=15, color=cols, line=dict(color=SURF, width=2.5)),
        text=[f"{v:.1f}" for v in d.source_score], textposition=["middle left" if v < cpi else "middle right" for v in d.source_score],
        textfont=dict(family=COND, color=INK, size=13.5),
        customdata=np.stack([d.deviation_from_cpi.round(1), d.source], axis=1),
        hovertemplate=(f"<b>%{{y}}</b><br><i>%{{customdata[1]}}</i><br>{c} 2025 source score: <b>%{{x}}</b>"
                       f"<br>Composite CPI: {int(cpi)} · difference <b>%{{customdata[0]:+}}</b> points<extra></extra>"),
        showlegend=False, visible=(c == "Malaysia"), cliponaxis=False))
    vis_index[c] = (start, start + 1)
    shapes_for[c] = [
        dict(type="rect", x0=row.lower_ci, x1=row.upper_ci, y0=0, y1=1, yref="paper", xref="x",
             fillcolor="rgba(240,182,58,0.12)", line=dict(width=0), layer="below"),
        dict(type="line", x0=cpi, x1=cpi, y0=0, y1=1, yref="paper", xref="x", line=dict(color=GOLD, width=2)),
    ]
    n_below = int((d.source_score < cpi).sum())
    ann_for[c] = [dict(x=cpi, y=1.02, yref="paper", text=f"{c} CPI {int(cpi)}, 90% CI {row.lower_ci:.1f}–{row.upper_ci:.1f}. {n_below} of {len(d)} sources below",
                       showarrow=False, font=dict(color=GOLD, size=13.5, family=COND), xanchor="center", yanchor="bottom")]
btns = []
for c in countries_src:
    vis = [False] * len(f.data)
    for i in vis_index[c]:
        vis[i] = True
    btns.append(dict(label=c, method="update", args=[{"visible": vis}, {"shapes": shapes_for[c], "annotations": ann_for[c]}]))
f.update_layout(**base_layout(460, margin=dict(l=200, r=56, t=78, b=44)),
                shapes=shapes_for["Malaysia"], annotations=ann_for["Malaysia"],
                updatemenus=[dict(type="dropdown", buttons=btns, x=-0.01, xanchor="right", y=1.2, yanchor="top",
                                  active=countries_src.index("Malaysia"), **MENU)])
f.update_xaxes(range=[0, 100], title=dict(text="Score given by each source  (→ further right = kinder to Malaysia)", font=dict(size=12.5)))
f.update_yaxes(tickfont=dict(family=FONT, size=13.5, color=INK), gridcolor="rgba(255,255,255,0.03)")
charts["q3_sources"] = f

# ---- Q3b: how wide is the disagreement each year? (range of Malaysia's source scores) ---
ms = sl[sl.iso3 == "MYS"]
yr = ms.groupby("year").agg(lo=("source_score", "min"), hi=("source_score", "max"), n=("source_score", "size")).reset_index()
lo_name = ms.loc[ms.groupby("year").source_score.idxmin()].set_index("year").source_short
hi_name = ms.loc[ms.groupby("year").source_score.idxmax()].set_index("year").source_short
yr["lo_name"], yr["hi_name"] = yr.year.map(lo_name), yr.year.map(hi_name)
yr = yr.merge(m[["year", "cpi_score"]], on="year")
f = go.Figure()
f.add_trace(go.Bar(x=yr.year, y=yr.hi - yr.lo, base=yr.lo, marker=dict(color="rgba(237,237,240,0.09)",
                   line=dict(color="rgba(237,237,240,0.28)", width=1), cornerradius=4), name="Range of all sources",
                   hoverinfo="skip"))
f.add_trace(go.Scatter(x=ms.year, y=ms.source_score.round(1), mode="markers", name="One source",
                       marker=dict(size=6, color="rgba(237,237,240,0.45)"), customdata=ms.source_short,
                       hovertemplate="%{customdata} %{x}: %{y}<extra></extra>"))
f.add_trace(go.Scatter(x=yr.year, y=yr.lo.round(1), mode="markers", name="Lowest source",
                       marker=dict(size=10, color=VIOLET, symbol="triangle-down", line=dict(color=SURF, width=1.5)),
                       customdata=np.stack([yr.lo_name, yr.n], axis=1),
                       hovertemplate="<b>%{x}</b> lowest: %{customdata[0]} <b>%{y}</b><extra></extra>"))
f.add_trace(go.Scatter(x=yr.year, y=yr.hi.round(1), mode="markers", name="Highest source",
                       marker=dict(size=10, color=TEAL, symbol="triangle-up", line=dict(color=SURF, width=1.5)),
                       customdata=np.stack([yr.hi_name, yr.n, (yr.hi - yr.lo).round(1)], axis=1),
                       hovertemplate="<b>%{x}</b> highest: %{customdata[0]} <b>%{y}</b><br>Spread %{customdata[2]} points across %{customdata[1]} sources<extra></extra>"))
f.add_trace(go.Scatter(x=yr.year, y=yr.cpi_score, mode="lines+markers", name="Malaysia CPI",
                       line=dict(color=GOLD, width=2.6), marker=dict(size=8, color=GOLD, line=dict(color=SURF, width=2)),
                       hovertemplate="<b>%{x}</b> CPI: <b>%{y}</b><extra></extra>"))
stats["spread_min"], stats["spread_max"] = round(float((yr.hi - yr.lo).min()), 1), round(float((yr.hi - yr.lo).max()), 1)
f.update_layout(**base_layout(440, margin=dict(l=56, r=24, t=56, b=44), bargap=0.45,
                             legend=dict(orientation="h", y=1.12, x=0, font=dict(color=INK_2, size=13.5, family=COND))))
f.update_yaxes(range=[20, 80], title=dict(text="Score given by the sources", font=dict(size=12.5)))
f.update_xaxes(dtick=1, range=[2011.4, 2025.6])
charts["q3_spread"] = f

# ---- Q3c: Malaysia source deviation heatmap over time ---------------------------------
srcs = (sorted(set(ms.source_short) - set(ms[ms.year == 2025].source_short)) +
        ms[ms.year == 2025].sort_values("source_score").source_short.tolist())
dev = ms.pivot(index="source_short", columns="year", values="deviation_from_cpi").reindex(index=srcs, columns=YEARS)
raw = ms.pivot(index="source_short", columns="year", values="source_score").reindex(index=srcs, columns=YEARS)
txt = raw.map(lambda v: "" if pd.isna(v) else f"{v:.0f}")
f = go.Figure(go.Heatmap(
    z=dev.values, x=[str(y) for y in YEARS], y=srcs, zmid=0, zmin=-15, zmax=15,
    colorscale=[[0, "#8a5fe6"], [0.25, "#6a45b8"], [0.5, "#43303c"], [0.75, "#0f6f69"], [1, "#138f86"]],
    text=txt.values, texttemplate="%{text}", textfont=dict(family=COND, size=12.5, color=INK),
    customdata=raw.round(1).values,
    hovertemplate="<b>%{y}</b> %{x}<br>Source score: %{customdata}<br>Difference from Malaysia's CPI: <b>%{z:+.1f}</b><extra></extra>",
    xgap=3, ygap=3, colorbar=dict(title=dict(text="vs CPI", font=dict(size=12.5)), thickness=8, len=0.9,
                                  tickfont=dict(family=COND, size=12.5), outlinewidth=0)))
f.update_layout(**base_layout(440, margin=dict(l=200, r=24, t=16, b=40)))
f.update_yaxes(tickfont=dict(family=FONT, size=13.5, color=INK), gridcolor="rgba(0,0,0,0)")
f.update_xaxes(gridcolor="rgba(0,0,0,0)")
charts["q3_heatmap"] = f

# ---- Q4a: change since 2012 ranked bar (diverging) + flags -----------------------------
sig_note = {r_["ISO3"]: f"{r_['Category']}: {r_['Direction of Change']:+d} since {r_['Reference Year']} (statistically significant, TI)"
            for r_ in stats["significant"]}
ch = pd.Series(stats["changes12"]).sort_values()
# hatch only where TI's significant change points the same way as the 2012 -> 2025 change
sig_dir = {r_["ISO3"]: np.sign(r_["Direction of Change"]) for r_ in stats["significant"]}
s12 = {c: int(P.loc[(C2ISO[c], 2012), "cpi_score"]) for c in ch.index}
f = go.Figure(go.Bar(
    y=ch.index, x=ch.values, orientation="h",
    marker=dict(color=[GOLD if c == "Malaysia" else (TEAL if v > 0 else VIOLET if v < 0 else GREY_LIGHT) for c, v in ch.items()],
                cornerradius=4, line=dict(color=SURF, width=2),
                pattern=dict(shape=["/" if sig_dir.get(C2ISO[c], 0) * v > 0 else "" for c, v in ch.items()], fgcolor="rgba(34,8,26,0.55)", size=7, solidity=0.25, fillmode="overlay")),
    text=[f"{v:+d}" for v in ch.values], textposition="outside", textfont=dict(family=COND, color=INK, size=13),
    cliponaxis=False,
    customdata=np.stack([[sig_note.get(C2ISO[c], "Not flagged as statistically significant by TI") for c in ch.index],
                         [s12[c] for c in ch.index], [s12[c] + int(v) for c, v in ch.items()]], axis=1),
    hovertemplate="<b>%{y}</b><br>%{customdata[1]} (2012) → %{customdata[2]} (2025): <b>%{x:+}</b> points<br><i>%{customdata[0]}</i><extra></extra>"))
f.add_vline(x=0, line=dict(color="rgba(255,255,255,0.4)", width=1))
f.add_annotation(x=1, y=1.02, xref="paper", yref="paper", xanchor="right", yanchor="bottom", showarrow=False,
                 text="▨ hatched = TI marks the change as statistically significant (reference year in hover)", font=dict(color=INK_2, size=12.5, family=COND))
f.update_layout(**base_layout(450, margin=dict(l=128, r=40, t=36, b=44), bargap=0.3, images=flags_y(ch.index)))
f.update_xaxes(range=[-8, 16], title=dict(text="Points gained or lost, 2012 → 2025  (← worse · better →)", font=dict(size=12.5)), dtick=2)
f.update_yaxes(tickfont=dict(family=FONT, size=13, color=INK), gridcolor="rgba(0,0,0,0)", ticksuffix=FLAG_GAP)
charts["q4_change"] = f

# ---- Q4b: dumbbell change chart with period selector + flags --------------------------
periods = [(2012, "Since 2012"), (2016, "10 years"), (2021, "5 years"), (2024, "1 year")]
f = go.Figure()
per_traces, per_layout = {}, {}
for p, lbl in periods:
    rows = []
    for iso, c in ASEAN.items():
        s0, s1 = P.loc[(iso, p), "cpi_score"], P.loc[(iso, 2025), "cpi_score"]
        if pd.isna(s0) or pd.isna(s1):
            continue
        rows.append((c, iso, s0, s1, s1 - s0))
    d = pd.DataFrame(rows, columns=["country", "iso3", "s0", "s1", "chg"]).sort_values(["chg", "s1"])
    start = len(f.data)
    for sign, col in [(1, TEAL), (-1, VIOLET), (0, GREY_LIGHT)]:
        sub = d[np.sign(d.chg) == sign]
        xs, ys = [], []
        for _, rr in sub.iterrows():
            xs += [rr.s0, rr.s1, None]; ys += [rr.country, rr.country, None]
        f.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=col, width=5), opacity=0.75, hoverinfo="skip",
                               showlegend=False, visible=(p == 2012)))
    f.add_trace(go.Scatter(x=d.s0, y=d.country, mode="markers", name=f"Start-year score",
                           marker=dict(size=13.5, color=SURF, line=dict(color=GREY_LIGHT, width=2)),
                           hovertemplate=f"<b>%{{y}}</b><br>{p}: %{{x}}<extra></extra>", visible=(p == 2012)))
    notes = [sig_note.get(i, "Not flagged as statistically significant by TI") for i in d.iso3]
    f.add_trace(go.Scatter(
        x=d.s1, y=d.country, mode="markers+text", name="2025 score",
        marker=dict(size=14, color=[GOLD if c == "Malaysia" else (TEAL if v > 0 else VIOLET if v < 0 else GREY_LIGHT)
                                    for c, v in zip(d.country, d.chg)], line=dict(color=SURF, width=2)),
        text=[f"{v:+.0f}" for v in d.chg], textposition=["middle right" if v >= 0 else "middle left" for v in d.chg],
        textfont=dict(family=COND, color=INK, size=13),
        customdata=np.stack([d.s0, d.chg, notes], axis=1),
        hovertemplate=(f"<b>%{{y}}</b><br>{p}: %{{customdata[0]}} → 2025: <b>%{{x}}</b>"
                       "<br>Change: <b>%{customdata[1]:+}</b> points<br><i>%{customdata[2]}</i><extra></extra>"),
        visible=(p == 2012), cliponaxis=False))
    per_traces[p] = list(range(start, len(f.data)))
    per_layout[p] = {"yaxis.categoryarray": list(d.country), "yaxis.categoryorder": "array",
                     "images": flags_y(d.country)}
btns = []
for p, lbl in periods:
    vis = [i in per_traces[p] for i in range(len(f.data))]
    btns.append(dict(label=lbl, method="update", args=[{"visible": vis}, per_layout[p]]))
f.update_layout(**base_layout(470, margin=dict(l=128, r=40, t=64, b=44), images=per_layout[2012]["images"],
                             legend=dict(orientation="h", x=1, xanchor="right", y=1.13, font=dict(color=INK_2, family=COND))),
                updatemenus=[dict(type="buttons", direction="right", buttons=btns, x=0, xanchor="left", y=1.15,
                                  yanchor="top", active=0, showactive=True, **MENU)])
f.update_yaxes(categoryorder="array", categoryarray=per_layout[2012]["yaxis.categoryarray"],
               tickfont=dict(family=FONT, size=13, color=INK), gridcolor="rgba(0,0,0,0)", ticksuffix=FLAG_GAP)
f.update_xaxes(range=[0, 100], title=dict(text="Score:  ○ start year  →  ● 2025   (number = points gained or lost)", font=dict(size=12.5)))
charts["q4_dumbbell"] = f

# ---- Q4c: peak vs 2025 - how far below its own best is each country? -------------------
rows = []
for iso, c in ASEAN.items():
    s = P.loc[iso]["cpi_score"].dropna()
    rows.append((c, int(s.max()), int(s.idxmax()), int(s[2025]), int(s[2025] - s.max())))
pk = pd.DataFrame(rows, columns=["country", "peak", "peak_year", "s25", "drop"]).sort_values(["drop", "s25"], ascending=[False, True])
f = go.Figure()
xs, ys = [], []
for _, rr in pk.iterrows():
    xs += [rr.peak, rr.s25, None]; ys += [rr.country, rr.country, None]
f.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=VIOLET, width=5), opacity=0.6, hoverinfo="skip", showlegend=False))
f.add_trace(go.Scatter(x=pk.peak, y=pk.country, mode="markers+text", name="Best score 2012–2025",
                       marker=dict(size=13.5, color=SURF, line=dict(color=WHITE, width=2)),
                       text=[str(v) for v in pk.peak_year], textposition="middle right",
                       textfont=dict(family=COND, color=INK_2, size=12.5),
                       customdata=pk.peak_year, hovertemplate="<b>%{y}</b><br>Best: %{x} in %{customdata}<extra></extra>"))
f.add_trace(go.Scatter(x=pk.s25, y=pk.country, mode="markers+text", name="2025 score",
                       marker=dict(size=14, color=[GOLD if c == "Malaysia" else (GREY_LIGHT if dd == 0 else VIOLET) for c, dd in zip(pk.country, pk["drop"])],
                                   line=dict(color=SURF, width=2)),
                       text=[("at peak" if dd == 0 else f"{dd:+d}") for dd in pk["drop"]], textposition="middle left",
                       textfont=dict(family=COND, color=INK, size=13.5),
                       customdata=np.stack([pk.peak, pk.peak_year, pk["drop"]], axis=1),
                       hovertemplate="<b>%{y}</b><br>2025: <b>%{x}</b><br>Best: %{customdata[0]} (%{customdata[1]}) · <b>%{customdata[2]}</b> points from best<extra></extra>",
                       cliponaxis=False))
stats["n_at_peak"] = int((pk["drop"] == 0).sum())
f.update_layout(**base_layout(450, margin=dict(l=128, r=40, t=44, b=44), images=flags_y(pk.country),
                             legend=dict(orientation="h", x=1, xanchor="right", y=1.1, font=dict(color=INK_2, family=COND))))
f.update_yaxes(categoryorder="array", categoryarray=list(pk.country), tickfont=dict(family=FONT, size=13, color=INK),
               gridcolor="rgba(0,0,0,0)", ticksuffix=FLAG_GAP)
f.update_xaxes(range=[0, 100], title=dict(text="Score:  ○ best year  →  ● 2025", font=dict(size=12.5)))
charts["q4_peak"] = f

# ---- Intro: the 0-100 scale, explained with five reference points ---------------------
pts_ = [("Myanmar", int(P.loc[("MMR", 2025), "cpi_score"]), "Lowest in ASEAN", GREY_LIGHT, -1),
        ("ASEAN average", stats["asean_avg_2025"], "", WHITE, 1),
        ("World average", stats["global_avg_2025"], "", GREY_LIGHT, -1),
        ("Malaysia", stats["mys_2025"], "", GOLD, 1),
        ("Singapore", stats["sgp_2025"], "Best in ASEAN", GREY_LIGHT, -1)]
f = go.Figure()
# the scale itself: 50 thin segments from dark (corrupt) to light (clean)
for k in range(50):
    lo, hi = (72, 24, 50), (249, 235, 227)
    g = [int(a_ + (b_ - a_) * k / 49) for a_, b_ in zip(lo, hi)]
    f.add_shape(type="rect", x0=k * 2, x1=k * 2 + 2, y0=-0.22, y1=0.22, line=dict(width=0),
                fillcolor=f"rgb({g[0]},{g[1]},{g[2]})", layer="below")
for xv, t, xa in [(0, "<b>0</b> · very corrupt", "left"), (100, "very clean · <b>100</b>", "right")]:
    f.add_annotation(x=xv, y=0.3, text=t, showarrow=False, yanchor="bottom", xanchor=xa, font=dict(color=INK_2, size=13, family=COND))
f.add_shape(type="line", x0=50, x1=50, y0=-0.22, y1=0.22, line=dict(color="rgba(34,8,26,0.7)", width=1.5, dash="dot"))
f.add_annotation(x=50, y=-0.22, text="50 = halfway", showarrow=False, yanchor="top", xanchor="center", yshift=-2,
                 font=dict(color=INK_2, size=12.5, family=COND))
for name, v, note, col, side in pts_:
    big = name == "Malaysia"
    f.add_trace(go.Scatter(x=[v], y=[0], mode="markers", showlegend=False,
                           marker=dict(size=22 if big else 13, color=col, symbol="diamond" if big else "circle",
                                       line=dict(color=SURF, width=3)),
                           hovertemplate=f"<b>{name}</b>: {v}<extra></extra>"))
    lbl = f"<b>{name}</b>  {v}" + (f"<br><span style='font-size:12px'>{note}</span>" if note else "")
    f.add_annotation(x=v, y=0, text=lbl, showarrow=True, arrowhead=0, arrowcolor=col, arrowwidth=1.4,
                     ax=0, ay=-74 * side if not big else -100, yanchor="bottom" if side > 0 or big else "top",
                     font=dict(color=INK if big else INK_2, size=17 if big else 13, family=FONT if big else COND),
                     bgcolor=LABEL_BG, bordercolor=col if big else "rgba(255,255,255,0.15)", borderwidth=1, borderpad=6)
f.update_layout(**base_layout(330, margin=dict(l=30, r=30, t=10, b=10), hovermode="closest"))
f.update_xaxes(range=[-3, 103], visible=False)
f.update_yaxes(range=[-1.3, 1.5], visible=False)
charts["intro_scale"] = f

# --------------------------------------------------------------------------------------
# 7. Export to assets/data.js
# --------------------------------------------------------------------------------------
payload_charts = {k: json.loads(pio.to_json(v, validate=True, remove_uids=True)) for k, v in charts.items()}
stats_json = json.loads(pd.Series(stats).to_json(force_ascii=False))
js = ("/* AUTO-GENERATED by build_dashboard.py - do not edit by hand. */\n"
      f"window.CHARTS = {json.dumps(payload_charts, separators=(',', ':'))};\n"
      f"window.STATS = {json.dumps(stats_json, separators=(',', ':'), ensure_ascii=False)};\n")
(OUT_ASSETS / "data.js").write_text(js, encoding="utf-8")

print("Panel rows:", len(panel), "| scored:", stats["rows_scored"], "| source rows:", len(sl))
print("Malaysia 2012 -> 2025:", stats["mys_2012"], "->", stats["mys_2025"], f"({stats['mys_change']:+d})")
print("ASEAN 2025 rank:", stats["mys_asean_rank_2025"], "of", stats["asean_n_2025"], "| ASEAN avg", stats["asean_avg_2025"])
print("Sources 2025 low/high:", stats["src_low_name"], stats["src_low"], "/", stats["src_high_name"], stats["src_high"])
print("Best/worst since 2012:", stats["best_country"], stats["best_change"], "/", stats["worst_country"], stats["worst_change"])
print("Charts:", ", ".join(charts))
print("Wrote", OUT_ASSETS / "data.js")
