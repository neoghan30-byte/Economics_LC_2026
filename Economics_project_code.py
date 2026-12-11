from pathlib import Path
import warnings
import re
import unicodedata
import wbgapi as wb
import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import statsmodels.formula.api as smf
from scipy.optimize import minimize
import matplotlib.ticker as tick

def _make_table_pretty(df, name, folder, fontsize=13):
    """Render a DataFrame as a styled matplotlib table and save it."""
    def smartRound(y, maxDec=4):
        x = y
        if pd.isnull(x):
          return ""
        if x == 0:
          return 0
        if isinstance(x, (int, np.integer)):
          return x
        return round(x, maxDec)


    dfRound = df.copy()
    for col in dfRound.select_dtypes(include=[np.number]):


        # numCol = dfRound.select_dtypes(include=['float', 'int']).columns
        # dfRound[col] = dfRound[col].apply(smartRound)
        dfRound[col] = dfRound[col].map(smartRound)
    dfRound = dfRound.astype(object)
    # Estimate required width from the longest text in each column
    col_widths = []

    for col in df.columns:
        values = [str(col)] + df[col].fillna('').astype(str).tolist()
        max_length = max(len(value) for value in values)
        col_widths.append(max(10, min(max_length, 35)))

    fig_width = max(10, sum(col_widths) * 0.13)
    fig_height = max(2.5, 1.0 + 0.55 * len(df))
    fig, ax = plt.subplots(figsize=(fig_width, fig_height))
    ax.axis("off")
    tbl = ax.table(cellText=dfRound.values, colLabels=df.columns,
                   cellLoc="center", loc="center")
    total_width = sum(col_widths)

    for j, width in enumerate(col_widths):
        for i in range(len(df) + 1):
            tbl[(i, j)].set_width(width / total_width)
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(fontsize)
    tbl.scale(1, 1.6)
    for j in range(len(df.columns)):
        tbl[(0, j)].set_facecolor("#2d4a6b")
        tbl[(0, j)].get_text().set_color("white")
        tbl[(0, j)].get_text().set_fontweight("bold")
    for i in range(len(df)):
        for j in range(len(df.columns)):
            tbl[(i + 1, j)].set_facecolor("#f5f5f5" if i % 2 == 0 else "white")
    plt.title(name, fontsize=14, fontweight="bold", pad=10)
    plt.tight_layout()
    savename = name.replace(" ", "_") + ".png"
    save_file_local = os.path.join(folder, savename)
    Path(folder).mkdir(parents=True, exist_ok=True)
    
    plt.savefig(save_file_local, dpi=300, bbox_inches='tight')
    # backup_file(save_file_local)
    print("Save folder in convergence table", repr(save_file_local))
    plt.show()
    plt.close()


# capital spending
#Table 3a. Zambia: Fiscal Operations of the Central Government, 2021–31
# (Millions of kwacha)
# and Table 1 for inflation data
# 1. Parse raw spending data
raw_text = """
Net acquisition of nonfinancial assets 17,451 16,870 14,301 14,394 24,423 17,639 31,089 29,712 31,670 36,096 42,718 57,698 63,599
Social protection 5,538 7,424 7,660 11,424 15,610 14,672 16,603 14,118 15,918 17,996 20,167 22,654 25,447
"""

columns = [
    "Category",
    "2021",
    "2022",
    "2023",
    "2024",
    "2025_ECF_5th_Review",
    "2025_Proj",
    "2026_ECF_5th_Review",
    "2026_Proj",
    "2027",
    "2028",
    "2029",
    "2030",
    "2031",
]

rows = []
for line in raw_text.strip().splitlines():
    match = re.match(r"^([^\d]+?)\s+([\d,\s]+)$", line.strip())
    if match:
        category = match.group(1)
        values = [int(v.replace(",", "")) for v in match.group(2).split()]
        rows.append([category] + values)

df_wide = pd.DataFrame(rows, columns=columns)

# 2. Filter to 2021-2024 and 2025_Proj, and standardize category names
selected_cols = ["Category", "2021", "2022", "2023", "2024", "2025_Proj"]
df_filtered = df_wide[selected_cols].copy()
df_filtered = df_filtered.rename(columns={"2025_Proj": "2025"})
df_filtered["Category"] = df_filtered["Category"].replace(
    {"Net acquisition of nonfinancial assets": "Capital spending"}
)

# 3. Reshape into a normalized database table (long format)
df_db = df_filtered.melt(
    id_vars="Category", var_name="Year", value_name="Nominal_Spending"
)
df_db["Year"] = df_db["Year"].astype(int)

# 4. Build the 2021-based cumulative inflation deflator
inflation_data = pd.DataFrame(
    {
        "Year": [2021, 2022, 2023, 2024, 2025, 2026, 2027],
        "Inflation_Pct": [22.0, 11.0, 10.9, 15.0, 14.0, 9.3, 7.5],
    }
)

# Filter to 2021-2025 and compound annual inflation starting from 2021 = 1.0
infl_sub = inflation_data[inflation_data["Year"] <= 2025].copy()
infl_sub["Growth_Factor"] = 1 + (infl_sub["Inflation_Pct"] / 100)
infl_sub.loc[infl_sub["Year"] == 2021, "Growth_Factor"] = 1.0
infl_sub["Deflator_2021_Base"] = infl_sub["Growth_Factor"].cumprod()

# 5. Merge and compute real spending
df_db = df_db.merge(
    infl_sub[["Year", "Inflation_Pct", "Deflator_2021_Base"]], on="Year"
)
df_db["Real_Spending"] = (
    df_db["Nominal_Spending"] / df_db["Deflator_2021_Base"]
).round(2)
df_db["Deflator_2021_Base"] = df_db["Deflator_2021_Base"].round(4)

df_db = df_db.sort_values(["Category", "Year"]).reset_index(drop=True)
print(df_db)
OUTPUT_DIR = Path("zambia_did_results")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

_make_table_pretty(df_db, "Annual Social Protection and Investment Expenditure, Real and Nominal, Zambia", OUTPUT_DIR / f"Zambia_Budget_Allocations_Full.png")
df_final = df_db.pivot(
    index="Category", columns="Year", values="Real_Spending"
).reset_index()

df_final.columns.name = None
_make_table_pretty(df_final, "Annual Social Protection and Investment Expenditure, Zambia", OUTPUT_DIR / f"Zambia_Budget_Allocations.png")
# ============================================================
# 1. SETTINGS
# ============================================================

GFS_FILE = Path("IMF_GFS.xlsx")
INTEREST_FILE = Path("imf-interest-gdp.xlsx")
EXPENSE_FILE = Path("imf-expense-gdp.xlsx")
PANEL_OUTPUT_XLSX = Path("aim1_ssa_panel_with_gfs_imf.xlsx")
PANEL_START_YEAR = 2000
TRANSFORMATION = "Percent of GDP"

OUTPUT_DIR = Path("zambia_did_results")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_XLSX = OUTPUT_DIR / "zambia_synthetic_did_results.xlsx"
OUTPUT_CSV = OUTPUT_DIR / "aim2_did_table.csv"

GFS_SECTOR = "Budgetary central government"
INTEREST_INDICATOR = "Interest payable, Transactions"
EXPENDITURE_INDICATOR = "Expenditure, Transactions"

TREATED_COUNTRY = "Zambia"
EXCLUDED_CONTROLS = {
    "Ethiopia", "Chad", "Ghana",
    "Ethiopia (the Federal Democratic Republic of)",  
}
CONTROL_COUNTRIES = [\
    "Cameroon",
    "Central African Republic",
    "Burundi",
    "Cabo Verde",
    "Sierra Leone",
    "Gambia",
    "Sao Tome and Principe",
    "Mauritania",
]
STUDY_COUNTRIES = [TREATED_COUNTRY] + CONTROL_COUNTRIES

START_YEAR = 2010
END_YEAR = 2024
TREATMENT_YEARS = [2019, 2020, 2021]
# TREATMENT_YEARS = [2020]#[2020, 2022, 2023]
MIN_DONORS = 5

OUTCOMES = { #
    # Main Aim 2 outcomes. 
    "interest_pct_gdp": "Interest payments (% of GDP) — GFS/IMF",
    "interest_pct_expenditure": "Interest payments (% of government expenditure) — GFS/IMF",
}

# OUTCOMES["debt_service_pct_gni"] = "External debt service (% of GNI) — WDI"
# FILL_SPECS["debt_service_pct_gni"] = ("debt_service_pct_gni", "debt_service_pct_gni")

COUNTRY_ALIASES = {
    "The Gambia": "Gambia",
    "Gambia, The": "Gambia",
    "Cabo Verde": "Cabo Verde",
    "Cape Verde": "Cabo Verde",
    "Sao Tome & Principe": "Sao Tome and Principe",
    "São Tomé and Príncipe": "Sao Tome and Principe",
    "Central African Rep.": "Central African Republic",
    "Central African Republic": "Central African Republic",
    "Congo, Dem. Rep.": "Democratic Republic of the Congo",
    "Democratic Republic of Congo": "Democratic Republic of the Congo",
    "ZMB": "Zambia",
    "ETH": "Ethiopia",
    "TCD": "Chad",
    "GHA": "Ghana",
}


# ============================================================
# 2. SHARED DATA-READING HELPERS
# ============================================================

def normalise_country(value):
    """Normalise country labels across source files."""
    if pd.isna(value):
        return np.nan
    name = str(value).strip()
    return COUNTRY_ALIASES.get(name, name)


def find_year_columns(columns):
    """Return columns that look like calendar-year headers."""
    return [
        col for col in columns
        if str(col).strip().isdigit()
        and 1900 <= int(str(col).strip()) <= 2100
    ]


def read_imf_series(filepath, output_name):
    """Read a wide- or long-format IMF/World Bank-style Excel export."""
    filepath = Path(filepath)
    if not filepath.exists():
        raise FileNotFoundError(
            f"Cannot find {filepath.resolve()}. Put it in the working "
            "directory or update the filename in Section 1."
        )

    raw = pd.read_excel(filepath, sheet_name=0)
    raw.columns = [str(c).strip() for c in raw.columns]

    country_candidates = [
        "Country Name", "Country", "COUNTRY", "Economy", "economy",
        "country_name",
    ]
    country_col = next(
        (c for c in country_candidates if c in raw.columns), raw.columns[0]
    )

    year_candidates = ["Year", "year", "TIME_PERIOD", "time"]
    value_candidates = ["Value", "value", "OBS_VALUE", "Observation Value"]
    year_col = next((c for c in year_candidates if c in raw.columns), None)
    value_col = next((c for c in value_candidates if c in raw.columns), None)

    if year_col is not None and value_col is not None:
        out = raw[[country_col, year_col, value_col]].copy()
        out.columns = ["COUNTRY", "Year", output_name]
    else:
        year_cols = find_year_columns(raw.columns)
        if not year_cols:
            raise ValueError(
                f"{filepath}: no year columns found. "
                f"Available columns: {raw.columns.tolist()}"
            )
        out = raw[[country_col] + year_cols].melt(
            id_vars=[country_col],
            value_vars=year_cols,
            var_name="Year",
            value_name=output_name,
        ).rename(columns={country_col: "COUNTRY"})

    out["COUNTRY"] = out["COUNTRY"].map(normalise_country)
    out["Year"] = pd.to_numeric(out["Year"], errors="coerce")
    out[output_name] = pd.to_numeric(out[output_name], errors="coerce")
    out = out.dropna(subset=["COUNTRY", "Year", output_name]).copy()
    out["Year"] = out["Year"].astype(int)
    out = out.loc[out["Year"].between(START_YEAR, END_YEAR)].copy()

    # Remove exact duplicates but reject conflicting country-year values.
    out = out.drop_duplicates(
        subset=["COUNTRY", "Year", output_name]
    ).copy()
    conflicts = out.duplicated(subset=["COUNTRY", "Year"], keep=False)
    if conflicts.any():
        print(f"\nConflicting observations in {filepath.name}:")
        print(
            out.loc[conflicts].sort_values(["COUNTRY", "Year"])
            .to_string(index=False)
        )
        raise ValueError(
            f"{filepath.name} has conflicting values for a country-year. "
            
        )
    return out


import pandas as pd
import matplotlib.pyplot as plt
import statsmodels.formula.api as smf
import os
import textwrap
from pathlib import Path
import numpy as np
import wbgapi as wb
from matplotlib.patches import Patch

project_dir = Path(os.getcwd())
print(os.getcwd())
data_dir = project_dir / "data"
graph_dir = data_dir / "graphs"
os.makedirs(graph_dir, exist_ok=True)

OUTPUT_DIR = Path("results")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# 1. WORLD BANK DATA (SSA, 2000-2025)
# ============================================================
indicators = {
    "GC.XPN.INTP.ZS": "interest_pct_expense",
    "GC.XPN.TOTL.GD.ZS": "expense_pct_gdp",
    "GC.DOD.TOTL.GD.ZS": "debt_pct_gdp",
    "NY.GDP.PCAP.PP.KD": "gdp_pc_ppp", 
    "SH.XPD.GHED.GD.ZS": "health_pct_gdp",
    "SE.XPD.TOTL.GD.ZS": "educ_pct_gdp",
    'NE.GDI.TOTL.ZS': 'investment_pct_gdp',
    'DT.TDS.DECT.GN.ZS': 'debt_service_pct_gni'
}
start_year = 2000

wb_df = wb.data.DataFrame(list(indicators), economy=wb.region.members("SSF"), time=range(start_year, 2026), labels=False, columns='series')
wb_df = wb_df.rename(columns=indicators).reset_index()
wb_df = wb_df.rename(columns={'economy': 'Country_Code', 'time': 'Year'})
wb_df['Year'] = wb_df['Year'].str.replace('YR', '').astype(int)

wb_df['interest_pct_GDP'] = wb_df['interest_pct_expense'] * wb_df['expense_pct_gdp'] / 100

wb_df = wb_df.set_index(['Country_Code', 'Year'])
wb_df_raw = wb_df.copy()
df = wb_df


# ============================================================
# 2. AIM 1 TESTS
# ============================================================
lag = 2
tests = {

    # ---------------- AIM 1: DEVELOPMENT EFFECTS ----------------

    'A1_growth_interest_gdp': {
        'aim': 1,
        'type': 'fe',
        'x': 'interest_pct_GDP',
        'y': 'gdp_pc_growth',
        'lag': lag,
        'drop_years': (),
        'description': 'Interest burden / GDP -> GDP per capita growth'
    },

    'A1_growth_interest_expense': {
        'aim': 1,
        'type': 'fe',
        'x': 'interest_pct_expense',
        'y': 'gdp_pc_growth',
        'lag': lag,
        'drop_years': (),
        'description': 'Interest burden / expenditure -> GDP per capita growth'
    },

    'A1_investment': {
        'aim': 1,
        'type': 'fe',
        'x': 'interest_pct_expense',
        'y': 'investment_pct_gdp',
        'lag': lag,
        'drop_years': (),
        'description': 'Interest burden / expenditure -> investment'
    },
    'A1_investment_interest_gdp': {
    'aim': 1,
    'type': 'fe',
    'x': 'interest_pct_GDP',
    'y': 'investment_pct_gdp',
    'lag': lag,
    'drop_years': (),
    'description': 'Interest burden / GDP -> investment / GDP'
    },
}


def run_test_pipeline(df, tests):

    output = []

    for name, test in tests.items():

        test_type = test['type']

        # ----------------------------------------------------
        # TYPE 1: TWO-WAY FIXED-EFFECTS REGRESSION
        # ----------------------------------------------------

        if test_type == 'fe':

            m, p, xl = run_fe(
                df,
                y=test['y'],
                x=test['x'],
                lag=test.get('lag', 1),
                drop_years=test.get('drop_years', ())
            )

            result = summarise(m, p, xl)

            output.append({
                'test': name,
                'aim': test['aim'],
                'type': 'fixed effects',
                'description': test['description'],
                'x': test['x'],
                'y': test['y'],
                'lag': test.get('lag', 1),
                'period': 'all available years',
                **result
            })

        else:
            raise ValueError(
                f"Unknown test type '{test_type}' in test '{name}'"
            )

    return pd.DataFrame(output)


# --- setup: indexed (Country_Code, Year), sorted so shifts are in time order

df = df.sort_index()

df['gdp_pc_growth'] = (
    100 * np.log(df['gdp_pc_ppp'])
    .groupby('Country_Code')
    .diff()
)

# df = df[df.index.get_level_values('Country_Code').isin(peers)]

# outcome: log growth of GDP per capita, in %
df['gdp_pc_growth'] = 100 * np.log(df['gdp_pc_ppp']).groupby('Country_Code').diff()


def run_fe(df, y, x, lag=1, drop_years=()):
    """Two-way fixed effects, errors clustered by country. Returns model, sample, lagged-x name."""
    d = df.copy()
    xl = f'{x}_l{lag}'
    d[xl] = d.groupby('Country_Code')[x].shift(lag)
    p = d[[y, xl]].dropna().reset_index()
    p = p[~p['Year'].isin(drop_years)]
    m = smf.ols(f'{y} ~ {xl} + C(Country_Code) + C(Year)', data=p).fit(
        cov_type='cluster', cov_kwds={'groups': p['Country_Code']}, use_t=True)
    return m, p, xl


def summarise(m, p, xl):
    lo, hi = m.conf_int().loc[xl]
    return {'coef': m.params[xl], 'se': m.bse[xl], 'p': m.pvalues[xl],
            'ci_lo': lo, 'ci_hi': hi, 'n': int(m.nobs),
            'clusters': p['Country_Code'].nunique()}


# Run all configured tests
results = run_test_pipeline(df, tests)
print(f"WOOOOO RESULTS:")
print(results.round(3).to_string(index=False))


# ============================================================
# 3. REPORT FIGURES FOR AIM 1 (bar chart + regression table)
# ============================================================


plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Liberation Sans", "DejaVu Sans"]

NAVY = "#2d4a6b"      # same header colour as _make_table_pretty
GREY = "#8c8c8c"      # "not significant" bars


def fmt(x, dp=2):
    """Signed number with a proper minus sign, e.g. -1.5033 -> '−1.50'."""
    return f"{x:+.{dp}f}".replace("-", "\u2212")


def make_clean_table(df, name, col_widths, fontsize=13, title=None, note=None,
                     bold_cells=(), fig_width=8.5):
    """
    report table, using:
      df          : DataFrame with the final headers already written 
      col_widths  : share of the table width for each column 
      note        : explanation printed under the table
      bold_cells  : (row, column) positions to bold, row 0 = first data row
    """
    n_rows, n_cols = df.shape

    # 1. work out how tall every row needs to be from its number of text lines
    line_h = fontsize * 1.4 / 72                  
    pad = 0.32                                   
    head_h = max(str(c).count("\n") + 1 for c in df.columns) * line_h + pad
    row_hs = [max(str(v).count("\n") + 1 for v in row) * line_h + pad for row in df.values]
    table_h = head_h + sum(row_hs)

    # 2. wrap the note to the figure width and work out its height
    note_fs = fontsize - 2
    if note:
        chars = int(fig_width * 0.97 / (0.46 * note_fs / 72))
        note = "\n".join(textwrap.fill(p, chars) for p in note.split("\n"))
        note_h = (note.count("\n") + 1) * note_fs * 1.4 / 72 + 0.25
    else:
        note_h = 0
    title_h = 0.6 if title else 0.1
    fig_h = title_h + table_h + note_h

    # 3. draw: the table fills an axes that sits between the title and the note
    fig = plt.figure(figsize=(fig_width, fig_h))
    ax = fig.add_axes([0, note_h / fig_h, 1, table_h / fig_h])
    ax.axis("off")
    tbl = ax.table(cellText=df.values.tolist(), colLabels=list(df.columns),
                   cellLoc="center", bbox=[0, 0, 1, 1])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(fontsize)

    for j, w in enumerate(col_widths):
        for i in range(n_rows + 1):
            tbl[(i, j)].set_width(w)
    for i in range(n_rows + 1):
        h = head_h if i == 0 else row_hs[i - 1]
        for j in range(n_cols):
            cell = tbl[(i, j)]
            cell.set_height(h / table_h)
            cell.set_edgecolor("#d0d0d0")
            if i == 0:                                     
                cell.set_facecolor(NAVY)
                cell.get_text().set_color("white")
                cell.get_text().set_fontweight("bold")
            else:                                           # striped body rows
                cell.set_facecolor("#f5f5f5" if (i - 1) % 2 == 0 else "white")
                if (i - 1, j) in bold_cells:
                    cell.get_text().set_fontweight("bold")

    if title:
        fig.text(0.5, 1 - 0.1 / fig_h, title, ha="center", va="top",
                 fontsize=fontsize + 1, fontweight="bold")
    if note:
        fig.text(0.01, (note_h - 0.1) / fig_h, note, ha="left", va="top",
                 fontsize=note_fs, color="#333333", linespacing=1.4)

    path = OUTPUT_DIR / f"{name}.png"
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("Saved", path)


# 3a. pull the Aim 1 rows out of `results`
INTEREST_NAMES = {"interest_pct_GDP": "Interest / GDP",
                  "interest_pct_expense": "Interest / expenditure"}
OUTCOME_NAMES = {"investment_pct_gdp": "Investment",
                 "gdp_pc_growth": "GDP-per-capita growth"}

aim1 = results.loc[results["aim"] == 1]
AIM1_RESULTS = pd.DataFrame({
    "Interest measure": aim1["x"].map(INTEREST_NAMES),
    "Outcome":          aim1["y"].map(OUTCOME_NAMES),
    "Coefficient":      aim1["coef"],
    "CI low":           aim1["ci_lo"],
    "CI high":          aim1["ci_hi"],
    "p-value":          aim1["p"],
})
# investment first, then growth; GDP measure before expenditure measure
AIM1_RESULTS = (
    AIM1_RESULTS
    .assign(_o=AIM1_RESULTS["Outcome"].map({"Investment": 0, "GDP-per-capita growth": 1}),
            _i=AIM1_RESULTS["Interest measure"].map({"Interest / GDP": 0, "Interest / expenditure": 1}))
    .sort_values(["_o", "_i"])
    .drop(columns=["_o", "_i"])
    .reset_index(drop=True)
)
print(AIM1_RESULTS.round(3).to_string(index=False))


# 3b. bar chart
def make_aim1_bar_chart(res, name="Aim1_TWFE_Bar_Chart", fontsize=13):
    res = res.reset_index(drop=True)
    x = np.arange(len(res))
    significant = res["p-value"] < 0.05
    colours = [NAVY if s else GREY for s in significant]
    # error bars: distance from the bar end down to CI low and up to CI high
    err = np.vstack([(res["Coefficient"] - res["CI low"]).to_numpy(),
                     (res["CI high"] - res["Coefficient"]).to_numpy()])

    fig, ax = plt.subplots(figsize=(8.5, 5.4))
    ax.bar(x, res["Coefficient"], width=0.55, color=colours, yerr=err, capsize=7,
           error_kw={"ecolor": "black", "elinewidth": 1.8, "capthick": 1.8})
    ax.axhline(0, color="black", linewidth=1.2)

    # label each bar with its coefficient and p-value
    for i, r in res.iterrows():
        p_text = "p < 0.01" if r["p-value"] < 0.01 else f"p = {r['p-value']:.2f}"
        below = r["Coefficient"] < 0
        ax.annotate(f"{fmt(r['Coefficient'])}", #\n{p_text}
                    (i, r["CI low"] if below else r["CI high"]),
                    xytext=(0, -8 if below else 8), textcoords="offset points",
                    ha="center", va="top" if below else "bottom",
                    fontsize=fontsize - 1, fontweight="bold")

    span = res["CI high"].max() - res["CI low"].min()
    ax.set_ylim(min(res["CI low"].min(), 0) - 0.30 * span, max(res["CI high"].max(), 0) + 0.35 * span)
    ax.set_xticks(x)
    
    ax.set_xticklabels([f"{a}\n" + "\n".join(textwrap.wrap(f"--> {b}", 17))
                        for a, b in zip(res["Interest measure"], res["Outcome"])],
                       fontsize=fontsize - 1)
    ax.tick_params(axis="y", labelsize=fontsize - 1)
    ax.set_ylabel("Proportionate Change in outcome (pp)", fontsize=fontsize - 1)
    ax.set_xlabel("Vertical lines show the 95% confidence interval (CI)", fontsize=fontsize - 2)
    ax.set_title("TWFE Coefficients for interest burden effects",
                 fontsize=fontsize + 1, fontweight="bold")
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    ax.legend(handles=[Patch(color=NAVY, label="Significant at 5% (CI excludes 0)"),
                       Patch(color=GREY, label="Not significant (CI includes 0)")],
              fontsize=fontsize - 2, loc="upper right", frameon=True)
    fig.tight_layout()

    path = OUTPUT_DIR / f"{name}.png"
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("Saved", path)


# 3c. regression results table
def make_aim1_table(res, name="Aim1_TWFE_Results_Table"):
    rows, bold = [], set()
    for i, r in res.reset_index(drop=True).iterrows():
        if r["p-value"] < 0.05:
            result = "Significant\n(negative)" if r["Coefficient"] < 0 else "Significant\n(positive)"
            bold.add((i, 4))
        else:
            result = "Not\nsignificant"
        
        rows.append([
            textwrap.fill(r["Interest measure"], 14),
            textwrap.fill(r["Outcome"], 14),
            fmt(r["Coefficient"]),
            f"{fmt(r['CI low'])} to {fmt(r['CI high'])}",
            "< 0.01" if r["p-value"] < 0.01 else f"{r['p-value']:.2f}",
            result,
        ])
    table = pd.DataFrame(rows, columns=[
        "Interest\nmeasure",
        "Outcome",
        "Estimated\neffect\n(coefficient)",
        "95% confidence\ninterval (CI)",
        "p-value",
        "Result",
    ])
    make_clean_table(
        table, name, col_widths=[0.34, 0.22, 0.20, 0.24, 0.20],
        title="TWFE regression results",
        bold_cells=bold,
        note=(""),
    )


make_aim1_bar_chart(AIM1_RESULTS)
make_aim1_table(AIM1_RESULTS)
# ============================================================
# 3–4. BUILD THE FULL AIM 1-COMPATIBLE SSA PANEL + GFS/IMF DATA
# ============================================================

def norm_text(value):
    if pd.isna(value):
        return ""
    value = unicodedata.normalize("NFKD", str(value))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.strip().lower().replace("&", " and ")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def parse_year(value):
    if pd.isna(value):
        return np.nan
    m = re.search(r"(19\d{2}|20\d{2})", str(value).strip())
    return int(m.group(1)) if m else np.nan


def find_year_columns(columns):
    found = []
    for col in columns:
        text = str(col).strip()
        year = parse_year(text)
        if year is not None and not pd.isna(year) and re.fullmatch(
            r"(?:YR)?(?:19\d{2}|20\d{2})(?:\.0)?", text, flags=re.I
        ) and PANEL_START_YEAR <= int(year) <= END_YEAR:
            found.append(col)
    return found


WB_INDICATORS = {
    "GC.XPN.INTP.ZS": "interest_pct_expense",
    "GC.XPN.TOTL.GD.ZS": "expense_pct_gdp",
    "GC.DOD.TOTL.GD.ZS": "debt_pct_gdp",
    "NY.GDP.PCAP.PP.KD": "gdp_pc_ppp",
    "SH.XPD.GHED.GD.ZS": "health_pct_gdp",
    "SE.XPD.TOTL.GD.ZS": "educ_pct_gdp",
    "NE.GDI.TOTL.ZS": "investment_pct_gdp",
    "DT.TDS.DECT.GN.ZS": "debt_service_pct_gni",
}
CONTROL_CODE_TO_NAME = {
    "CMR": "Cameroon", "CAF": "Central African Republic", "BDI": "Burundi",
    "CPV": "Cabo Verde", "SLE": "Sierra Leone", "GMB": "Gambia",
    "STP": "Sao Tome and Principe", "MRT": "Mauritania",
}
NAME_ALIASES_TO_ISO3 = {
    "zambia": "ZMB", "chad": "TCD", "ethiopia": "ETH", "ghana": "GHA",
    "cameroon": "CMR", "central african republic": "CAF",
    "central african rep": "CAF", "burundi": "BDI", "cabo verde": "CPV",
    "cape verde": "CPV", "sierra leone": "SLE", "gambia": "GMB",
    "the gambia": "GMB", "gambia the": "GMB", "sao tome and principe": "STP",
    "sao tome principe": "STP", "comoros": "COM", "mauritania": "MRT",
}

economies = wb.economy.DataFrame()
if "name" not in economies.columns:
    raise ValueError(f"World Bank economy metadata has no 'name' column: {economies.columns.tolist()}")
economies = economies.copy()
economies.index = economies.index.astype(str)
SSA_CODES = list(dict.fromkeys(
    str(code) for code in wb.region.members("SSF") if str(code) in economies.index
))
if not SSA_CODES:
    raise RuntimeError("World Bank region SSF returned no recognised economies.")
CODE_TO_NAME = economies.loc[SSA_CODES, "name"].astype(str).to_dict()
NAME_TO_CODE = {norm_text(name): code for code, name in CODE_TO_NAME.items()}
for alias, code in NAME_ALIASES_TO_ISO3.items():
    if code in CODE_TO_NAME:
        NAME_TO_CODE[norm_text(alias)] = code
VALID_CODES = set(SSA_CODES)


def source_country_to_code(value):
    if pd.isna(value):
        return np.nan
    raw = str(value).strip()
    upper = raw.upper()
    if upper in VALID_CODES:
        return upper
    key = norm_text(raw)
    code = NAME_TO_CODE.get(key, NAME_ALIASES_TO_ISO3.get(key))
    return code if code in VALID_CODES else np.nan


def read_imf_code_series(filepath, output_name):
    filepath = Path(filepath)
    if not filepath.exists():
        raise FileNotFoundError(f"Missing required file: {filepath.resolve()}")
    raw = pd.read_excel(filepath, sheet_name=0)
    raw.columns = [str(c).strip() for c in raw.columns]
    country_candidates = [
        "Country Name", "Country name", "Country", "COUNTRY", "Economy", "economy",
        "country_name", "Country Code", "ISO3",
    ]
    country_col = next((c for c in country_candidates if c in raw.columns), raw.columns[0])
    year_col = next((c for c in ["Year", "year", "TIME_PERIOD", "time", "Time"] if c in raw.columns), None)
    value_col = next((c for c in ["Value", "value", "OBS_VALUE", "Observation Value"] if c in raw.columns), None)
    if year_col is not None and value_col is not None:
        out = raw[[country_col, year_col, value_col]].copy()
        out.columns = ["Source_Country", "Year", output_name]
    else:
        year_cols = find_year_columns(raw.columns)
        if not year_cols:
            raise ValueError(f"No year columns in {filepath.name}: {raw.columns.tolist()}")
        out = raw[[country_col] + year_cols].melt(
            id_vars=[country_col], value_vars=year_cols,
            var_name="Year", value_name=output_name,
        ).rename(columns={country_col: "Source_Country"})
    out["Country_Code"] = out["Source_Country"].map(source_country_to_code)
    out["Year"] = out["Year"].map(parse_year)
    out[output_name] = pd.to_numeric(out[output_name], errors="coerce")
    unmapped = out.loc[out["Country_Code"].isna(), ["Source_Country"]].drop_duplicates()
    out = out.dropna(subset=["Country_Code", "Year", output_name]).copy()
    out["Year"] = out["Year"].astype(int)
    out = out.loc[out["Country_Code"].isin(SSA_CODES) & out["Year"].between(PANEL_START_YEAR, END_YEAR)]
    out = out.drop_duplicates(["Country_Code", "Year", output_name])
    conflicts = out.duplicated(["Country_Code", "Year"], keep=False)
    if conflicts.any():
        raise ValueError(f"Conflicting country-year values in {filepath.name}:\n" + out.loc[conflicts].to_string(index=False))
    return out[["Country_Code", "Year", output_name]], unmapped


print(f"Downloading World Bank Aim 1 indicators for {len(SSA_CODES)} SSA economies, {PANEL_START_YEAR}-{END_YEAR}...")
wb_wide = wb.data.DataFrame(
    list(WB_INDICATORS.keys()), economy=SSA_CODES,
    time=range(PANEL_START_YEAR, END_YEAR + 1), labels=False, columns="series",
).reset_index()
rename_cols = {}
for col in wb_wide.columns:
    low = str(col).strip().lower()
    if low in {"economy", "country_code", "country code", "countrycode", "iso3"}:
        rename_cols[col] = "Country_Code"
    elif low in {"time", "year", "yr"}:
        rename_cols[col] = "Year"
wb_wide = wb_wide.rename(columns=rename_cols)
if not {"Country_Code", "Year"}.issubset(wb_wide.columns):
    raise ValueError(f"Could not identify World Bank country/year columns: {wb_wide.columns.tolist()}")
wb_wide["Country_Code"] = wb_wide["Country_Code"].astype(str)
wb_wide["Year"] = wb_wide["Year"].map(parse_year)
wb_wide = wb_wide.dropna(subset=["Year"]).copy()
wb_wide["Year"] = wb_wide["Year"].astype(int)
wb_wide = wb_wide.loc[wb_wide["Year"].between(PANEL_START_YEAR, END_YEAR)].rename(columns=WB_INDICATORS)
for col in WB_INDICATORS.values():
    if col not in wb_wide.columns:
        wb_wide[col] = np.nan
wb_wide = wb_wide[["Country_Code", "Year"] + list(WB_INDICATORS.values())]
if wb_wide.duplicated(["Country_Code", "Year"]).any():
    raise ValueError("World Bank data has duplicate Country_Code-Year rows.")
full_grid = pd.MultiIndex.from_product(
    [SSA_CODES, range(PANEL_START_YEAR, END_YEAR + 1)], names=["Country_Code", "Year"]
).to_frame(index=False)
wb_panel = full_grid.merge(wb_wide, on=["Country_Code", "Year"], how="left", validate="one_to_one")
wb_panel["Country_Name"] = wb_panel["Country_Code"].map(CODE_TO_NAME)
wb_panel["interest_pct_GDP"] = wb_panel["interest_pct_expense"] * wb_panel["expense_pct_gdp"] / 100
wb_panel["gdp_pc_growth"] = (
    100 * np.log(wb_panel["gdp_pc_ppp"].where(wb_panel["gdp_pc_ppp"] > 0))
).groupby(wb_panel["Country_Code"]).diff()

if not Path(GFS_FILE).exists():
    raise FileNotFoundError(f"Missing required file: {Path(GFS_FILE).resolve()}")
gfs_raw = pd.read_excel(GFS_FILE)
gfs_raw.columns = [str(c).strip() for c in gfs_raw.columns]
required_gfs = ["COUNTRY", "SECTOR", "INDICATOR", "TYPE_OF_TRANSFORMATION"]
missing = [c for c in required_gfs if c not in gfs_raw.columns]
if missing:
    raise ValueError(f"{GFS_FILE} missing columns {missing}; found {gfs_raw.columns.tolist()}")
gfs_year_cols = find_year_columns(gfs_raw.columns)
if not gfs_year_cols:
    raise ValueError(f"No annual columns found in {GFS_FILE}")
gfs_raw["_sector"] = gfs_raw["SECTOR"].map(norm_text)
gfs_raw["_trans"] = gfs_raw["TYPE_OF_TRANSFORMATION"].map(norm_text)
gfs_raw["_indicator"] = gfs_raw["INDICATOR"].map(norm_text)
gfs_req = gfs_raw.loc[
    gfs_raw["_sector"].eq(norm_text(GFS_SECTOR))
    & gfs_raw["_trans"].eq(norm_text(TRANSFORMATION))
    & gfs_raw["_indicator"].isin([norm_text(INTEREST_INDICATOR), norm_text(EXPENDITURE_INDICATOR)])
].copy()
if gfs_req.empty:
    raise ValueError("No GFS rows matched sector/transformation/indicators. Check source labels.")
gfs_req["Country_Code"] = gfs_req["COUNTRY"].map(source_country_to_code)
gfs_unmatched = gfs_req.loc[gfs_req["Country_Code"].isna(), ["COUNTRY"]].drop_duplicates()
gfs_req["_indicator_key"] = gfs_req["_indicator"].map({
    norm_text(INTEREST_INDICATOR): "gfs_interest_pct_gdp",
    norm_text(EXPENDITURE_INDICATOR): "gfs_expenditure_pct_gdp",
})
gfs_long = gfs_req.melt(
    id_vars=["Country_Code", "COUNTRY", "_indicator_key"],
    value_vars=gfs_year_cols, var_name="Year", value_name="Value",
)
gfs_long["Year"] = gfs_long["Year"].map(parse_year)
gfs_long["Value"] = pd.to_numeric(gfs_long["Value"], errors="coerce")
gfs_long = gfs_long.dropna(subset=["Country_Code", "Year", "Value"]).copy()
gfs_long["Year"] = gfs_long["Year"].astype(int)
gfs_long = gfs_long.loc[gfs_long["Country_Code"].isin(SSA_CODES) & gfs_long["Year"].between(PANEL_START_YEAR, END_YEAR)]
gfs_long = gfs_long.drop_duplicates(["Country_Code", "Year", "_indicator_key", "Value"])
gfs_dups = gfs_long.duplicated(["Country_Code", "Year", "_indicator_key"], keep=False)
if gfs_dups.any():
    raise ValueError("Conflicting GFS values:\n" + gfs_long.loc[gfs_dups].to_string(index=False))
gfs_wide = gfs_long.pivot(index=["Country_Code", "Year"], columns="_indicator_key", values="Value").reset_index()
gfs_wide.columns.name = None
for col in ["gfs_interest_pct_gdp", "gfs_expenditure_pct_gdp"]:
    if col not in gfs_wide.columns:
        gfs_wide[col] = np.nan

imf_interest, imf_interest_unmapped = read_imf_code_series(INTEREST_FILE, "imf_interest_pct_gdp")
imf_expense, imf_expense_unmapped = read_imf_code_series(EXPENSE_FILE, "imf_expenditure_pct_gdp")
supplemental = (
    gfs_wide.merge(imf_interest, on=["Country_Code", "Year"], how="outer", validate="one_to_one")
    .merge(imf_expense, on=["Country_Code", "Year"], how="outer", validate="one_to_one")
)
panel_flat = wb_panel.merge(supplemental, on=["Country_Code", "Year"], how="left", validate="one_to_one")
panel_flat["interest_pct_gdp_gfs_imf"] = panel_flat["gfs_interest_pct_gdp"].combine_first(panel_flat["imf_interest_pct_gdp"])
panel_flat["expenditure_pct_gdp_gfs_imf"] = panel_flat["gfs_expenditure_pct_gdp"].combine_first(panel_flat["imf_expenditure_pct_gdp"])
panel_flat["interest_pct_gdp_wdi_derived"] = panel_flat["interest_pct_GDP"]
panel_flat["interest_pct_gdp"] = panel_flat["interest_pct_gdp_gfs_imf"].combine_first(panel_flat["interest_pct_gdp_wdi_derived"])
panel_flat["expenditure_pct_gdp"] = panel_flat["expenditure_pct_gdp_gfs_imf"].combine_first(panel_flat["expense_pct_gdp"])
panel_flat["interest_source"] = np.select([
    panel_flat["gfs_interest_pct_gdp"].notna(), panel_flat["imf_interest_pct_gdp"].notna(),
    panel_flat["interest_pct_gdp_wdi_derived"].notna()],
    ["GFS", "IMF substitution", "World Bank derived fallback"], default="Missing")
panel_flat["expenditure_source"] = np.select([
    panel_flat["gfs_expenditure_pct_gdp"].notna(), panel_flat["imf_expenditure_pct_gdp"].notna(),
    panel_flat["expense_pct_gdp"].notna()],
    ["GFS", "IMF substitution", "World Bank fallback"], default="Missing")
panel_flat["interest_pct_expenditure_gfs_imf"] = (
    100 * panel_flat["interest_pct_gdp_gfs_imf"] /
    panel_flat["expenditure_pct_gdp_gfs_imf"].where(panel_flat["expenditure_pct_gdp_gfs_imf"].ne(0)))
panel_flat["interest_pct_expenditure"] = (
    100 * panel_flat["interest_pct_gdp"] /
    panel_flat["expenditure_pct_gdp"].where(panel_flat["expenditure_pct_gdp"].ne(0)))
panel_flat["gfs_imf_interest_pct_gdp"] = panel_flat["interest_pct_gdp_gfs_imf"]
panel_flat["gfs_imf_expenditure_pct_gdp"] = panel_flat["expenditure_pct_gdp_gfs_imf"]
panel_flat["gfs_imf_interest_pct_expenditure"] = panel_flat["interest_pct_expenditure_gfs_imf"]
panel_flat["COUNTRY"] = panel_flat["Country_Name"].replace({
    "The Gambia": "Gambia", "Cape Verde": "Cabo Verde", "São Tomé and Príncipe": "Sao Tome and Principe"
})
panel_flat["Aim2_Group"] = "Other SSA"
panel_flat.loc[panel_flat["Country_Code"].isin(["ZMB", "TCD", "ETH", "GHA"]), "Aim2_Group"] = "Treated"
panel_flat.loc[panel_flat["Country_Code"].isin(list(CONTROL_CODE_TO_NAME)), "Aim2_Group"] = "Control"
panel_flat["Aim2_In_Sample"] = panel_flat["Country_Code"].isin(["ZMB", "TCD", "ETH", "GHA"] + list(CONTROL_CODE_TO_NAME))
panel_flat = panel_flat.sort_values(["Country_Code", "Year"]).reset_index(drop=True)
df = panel_flat.set_index(["Country_Code", "Year"]).sort_index()
aim2_df = df.loc[df["Aim2_In_Sample"]].copy()

coverage = panel_flat.groupby(["Country_Code", "Country_Name", "Aim2_Group"], dropna=False).agg(
    panel_rows=("Year", "size"), first_year=("Year", "min"), last_year=("Year", "max"),
    wdi_gdp_pc_n=("gdp_pc_ppp", "count"), wdi_debt_gdp_n=("debt_pct_gdp", "count"),
    interest_gfs_n=("gfs_interest_pct_gdp", "count"), interest_imf_n=("imf_interest_pct_gdp", "count"),
    interest_wdi_fallback_n=("interest_pct_gdp_wdi_derived", "count"), interest_main_n=("interest_pct_gdp", "count"),
    expenditure_main_n=("expenditure_pct_gdp", "count"), interest_expenditure_main_n=("interest_pct_expenditure", "count"),
).reset_index()
source_by_year_full = panel_flat.groupby("Year", as_index=False).agg(
    countries_in_panel=("Country_Code", "nunique"),
    interest_gfs_n=("interest_source", lambda x: int(x.eq("GFS").sum())),
    interest_imf_n=("interest_source", lambda x: int(x.eq("IMF substitution").sum())),
    interest_wdi_n=("interest_source", lambda x: int(x.eq("World Bank derived fallback").sum())),
    interest_missing_n=("interest_source", lambda x: int(x.eq("Missing").sum())),
    expenditure_gfs_n=("expenditure_source", lambda x: int(x.eq("GFS").sum())),
    expenditure_imf_n=("expenditure_source", lambda x: int(x.eq("IMF substitution").sum())),
    expenditure_wdi_n=("expenditure_source", lambda x: int(x.eq("World Bank fallback").sum())),
    expenditure_missing_n=("expenditure_source", lambda x: int(x.eq("Missing").sum())),
)
country_map_table = pd.DataFrame(
    [{"Group": "Treated", "Country_Code": c, "Country_Name": CODE_TO_NAME.get(c, "")} for c in ["ZMB", "TCD", "ETH", "GHA"]]
    + [{"Group": "Control", "Country_Code": c, "Country_Name": CODE_TO_NAME.get(c, CONTROL_CODE_TO_NAME.get(c, ""))} for c in CONTROL_CODE_TO_NAME]
)
unmapped_sources = pd.concat([
    gfs_unmatched.assign(Source_File=Path(GFS_FILE).name),
    imf_interest_unmapped.assign(Source_File=Path(INTEREST_FILE).name),
    imf_expense_unmapped.assign(Source_File=Path(EXPENSE_FILE).name),
], ignore_index=True, sort=False)
with pd.ExcelWriter(PANEL_OUTPUT_XLSX, engine="openpyxl") as writer:
    df.reset_index().to_excel(writer, sheet_name="Full SSA panel", index=False)
    aim2_df.reset_index().to_excel(writer, sheet_name="Aim 2 sample", index=False)
    coverage.to_excel(writer, sheet_name="Coverage by country", index=False)
    source_by_year_full.to_excel(writer, sheet_name="Source use by year", index=False)
    country_map_table.to_excel(writer, sheet_name="Aim2 country map", index=False)
    unmapped_sources.to_excel(writer, sheet_name="Unmatched source names", index=False)
print(f"Built full SSA panel: {df.shape}; saved {PANEL_OUTPUT_XLSX.resolve()}")

# Convert the full SSA panel to long country-name form for Aim 2.
analysis = df.reset_index().copy()
analysis = analysis.loc[analysis["Year"].between(START_YEAR, END_YEAR)].copy()
analysis["COUNTRY"] = analysis["Country_Name"].map(
    lambda x: COUNTRY_ALIASES.get(str(x), str(x))
)
analysis = analysis.dropna(subset=["COUNTRY"]).copy()
analysis = analysis.drop_duplicates(["COUNTRY", "Year"], keep="first")

all_analysis_countries = sorted(set(analysis["COUNTRY"].astype(str)) | {TREATED_COUNTRY})
grid = pd.MultiIndex.from_product(
    [all_analysis_countries, range(START_YEAR, END_YEAR + 1)],
    names=["COUNTRY", "Year"],
).to_frame(index=False)
panel = grid.merge(analysis, on=["COUNTRY", "Year"], how="left", validate="one_to_one")
for col in ["gfs_imf_interest_pct_gdp", "gfs_imf_interest_pct_expenditure",
            "gfs_imf_expenditure_pct_gdp", "interest_source", "expenditure_source"]:
    if col not in panel.columns:
        panel[col] = np.nan


panel["interest_pct_gdp"] = panel["gfs_imf_interest_pct_gdp"]
panel["interest_pct_expenditure"] = panel["gfs_imf_interest_pct_expenditure"]
panel = panel.sort_values(["COUNTRY", "Year"]).reset_index(drop=True)

print("\n========== AIM 2 GFS/IMF DATA COVERAGE (ALL SSA CANDIDATES) ==========")
coverage_main = panel.groupby("COUNTRY").agg(
    rows=("Year", "size"),
    interest_gfs_imf_n=("interest_pct_gdp", "count"),
    interest_expenditure_gfs_imf_n=("interest_pct_expenditure", "count"),
).sort_values("interest_gfs_imf_n", ascending=False)
print(coverage_main.to_string())
print("\nAim 2 estimates use only GFS/IMF observations; no World Bank fallback is used for either outcome.")
print("All SSA countries are candidates; countries with incomplete series are excluded outcome-by-outcome.")



# ============================================================
# 5. EVERY COUNTRY COVERS 2010-2024
# ============================================================

MIN_REAL_OBS = 5      
TOP_K_DONORS = 12     
LAM = 0 #0.002           # tiny ridge penalty (old value pulled weights to 1/30 each)


OUTCOMES = {
    "interest_pct_gdp":     "Interest payments (% of GDP) — GFS/IMF",
    "interest_pct_expense": "Interest payments (% of expenditure) — GFS/IMF",
    "debt_service_pct_gni": "Total debt service (% of GNI) — WDI",
}
SOURCE_COL = {
    "interest_pct_gdp":     "gfs_imf_interest_pct_gdp",
    "interest_pct_expense": "gfs_imf_interest_pct_expenditure",
}
LAST_YEAR  = {"interest_pct_gdp": 2024, "interest_pct_expense": 2024, "debt_service_pct_gni": 2024}
TREAT_YEARS = {"interest_pct_gdp": [2020], "interest_pct_expense": [2020],
               "debt_service_pct_gni": [2020, 2022]}

for name in OUTCOMES:
    panel[name] = pd.to_numeric(panel[SOURCE_COL.get(name, name)], errors="coerce")
fill_audit = pd.DataFrame({"note": ["WDI only; no interpolation"]})

# how many complete donors per start year
for name in OUTCOMES:
    for s in (2000, 2005, 2010):
        w = panel.pivot_table(index="Year", columns="COUNTRY", values=name, aggfunc="first")
        w = w.reindex(range(s, LAST_YEAR[name] + 1))
        ok = [c for c in w.columns if c not in EXCLUDED_CONTROLS and c != TREATED_COUNTRY and w[c].notna().all()]
        print(name, "start", s, "| Zambia complete:", w[TREATED_COUNTRY].notna().all(), "| donors:", len(ok))
# ============================================================
# 6. SYNTHETIC-CONTROL / DiD HELPERS
# ============================================================
def make_wide(data, outcome, end_year):
    wide = data.pivot_table(index="Year", columns="COUNTRY", values=outcome, aggfunc="first")
    return wide.reindex(range(START_YEAR, end_year + 1))

# def make_wide(data, outcome):
#     """Rows = years, columns = countries."""
#     wide = data.pivot_table(index="Year", columns="COUNTRY", values=outcome, aggfunc="first")
#     return wide.reindex(range(START_YEAR, END_YEAR + 1))


def donor_pool(wide):
    """Every country with a complete 2010-2024 series (excluding Zambia and the excluded treated)."""
    return sorted(
        c for c in wide.columns
        if c != TREATED_COUNTRY and c not in EXCLUDED_CONTROLS and wide[c].notna().all()
    )


# def screen_donors(wide, pool, treatment_year, k=TOP_K_DONORS):
#     
#     pre = wide.index < treatment_year
#     z = wide.loc[pre, TREATED_COUNTRY]
#     z = z - z.mean()
#     dist = {}
#     for c in pool:
#         x = wide.loc[pre, c]
#         x = x - x.mean()
#         dist[c] = float(np.sqrt(np.mean((z - x) ** 2)))
#     return sorted(dist, key=dist.get)[:k]
def screen_donors(wide, pool, treatment_year, k=TOP_K_DONORS):
    pre = wide.index < treatment_year
    z = wide.loc[pre, TREATED_COUNTRY]

    dist = {}

    for c in pool:
        x = wide.loc[pre, c]
        dist[c] = float(np.sqrt(np.mean((z - x) ** 2)))

    return sorted(dist, key=dist.get)[:k]

def synth_aug(wide, unit, pool, ty, lam_rel=0.1):
    base = synth(wide, unit, pool, ty, fit_on="levels", lam_scale=0)
    pre = [y for y in wide.index if y < ty]; post = [y for y in wide.index if y >= ty]
    A = wide.loc[pre, pool].to_numpy(float)            # T0 x J
    mu = A.mean(axis=0); Ac = A - mu                   # centre donors
    x1 = wide.loc[pre, unit].to_numpy(float) - wide.loc[pre, unit].mean()
    resid = x1 - Ac @ base["w"].to_numpy()
    lam = lam_rel * np.trace(Ac @ Ac.T) / len(pre)
    w_aug = base["w"].to_numpy() + Ac.T @ np.linalg.solve(Ac @ Ac.T + lam*np.eye(len(pre)), resid)
    raw = wide[unit].to_numpy(float) - wide[pool].to_numpy(float) @ w_aug
    gap = pd.Series(raw, index=wide.index) 
    gap = gap - gap.loc[pre].mean()
    rmse = float(np.sqrt(np.mean(gap.loc[pre]**2)))
    return {"w": pd.Series(w_aug, index=pool), "gap": gap, "rmse": rmse,
            "effect": float(gap.loc[post].mean()), "optimizer_success": True,
            "raw_rmse": rmse}

def synth(wide, unit, pool, treatment_year, fit_on="demeaned", lam_scale=None):
   
    lam_scale = LAM if lam_scale is None else lam_scale
    pre = [y for y in wide.index if y < treatment_year]
    post = [y for y in wide.index if y >= treatment_year]
    if not pre or not post or not pool:
        raise ValueError("Need pre years, post years and at least one donor.")

    X = wide.loc[pre, pool].to_numpy(dtype=float)
    z = wide.loc[pre, unit].to_numpy(dtype=float)
    if fit_on == "demeaned":
        Xc, zc = X - X.mean(axis=0, keepdims=True), z - z.mean()
    elif fit_on == "diff":                      # match year-to-year movements (trend)
        Xc, zc = np.diff(X, axis=0), np.diff(z)
    else:                                       
        Xc, zc = X, z

    n = len(pool)
    w0 = np.ones(n) / n
    lam = lam_scale * max(float(np.var(zc)), 1e-8)

    def objective(w):
        return float(np.mean((zc - Xc @ w) ** 2) + lam * np.sum((w - w0) ** 2))

    if n == 1:
        weights, ok = np.array([1.0]), True
    else:
        opt = minimize(objective, x0=w0, method="SLSQP",
                       bounds=[(0.0, 1.0)] * n,
                       constraints=[{"type": "eq", "fun": lambda w: np.sum(w) - 1.0}],
                       options={"maxiter": 2000, "ftol": 1e-12})
        ok = bool(opt.success and np.all(np.isfinite(opt.x)))
        weights = opt.x.copy() if ok else w0.copy()
    weights = np.clip(weights, 0.0, 1.0)
    weights = weights / weights.sum()

    raw_gap = pd.Series(
        wide[unit].to_numpy(dtype=float) - wide[pool].to_numpy(dtype=float) @ weights,
        index=wide.index, name="gap")
    gap = raw_gap - raw_gap.loc[pre].mean()      # centre on pre-period mean
    rmse = float(np.sqrt(np.mean(gap.loc[pre].to_numpy() ** 2)))
    return {
        "w": pd.Series(weights, index=pool, name="Weight"),
        "gap": gap, "rmse": rmse,
        "raw_rmse": float(np.sqrt(np.mean(raw_gap.loc[pre] ** 2))),
        "effect": float(gap.loc[post].mean()),
        "optimizer_success": ok,
    }

def twfe(wide, pool, treatment_year):
    """
    Plain two-way fixed-effects DiD (Zambia x post) on a balanced panel,
    computed by two-way demeaning (same number OLS-with-dummies gives).
    """
    countries = [TREATED_COUNTRY] + list(pool)
    y = wide[countries].to_numpy(dtype=float)                       # years x countries
    did = np.zeros_like(y)
    did[wide.index >= treatment_year, 0] = 1.0                      # Zambia is column 0

    def demean(a):
        return a - a.mean(axis=0, keepdims=True) - a.mean(axis=1, keepdims=True) + a.mean()

    d, yy = demean(did), demean(y)
    return float((d * yy).sum() / (d * d).sum())


def raw_change(wide, unit, treatment_year):
    """Average post-treatment level minus average pre-treatment level."""
    pre = wide.index < treatment_year
    return float(wide.loc[~pre, unit].mean() - wide.loc[pre, unit].mean())


def level_aligned_synthetic(wide, res, treatment_year):
    pool = list(res["w"].index)
    s = pd.Series(wide[pool].to_numpy(dtype=float) @ res["w"].to_numpy(), index=wide.index)
    pre = wide.index < treatment_year
    return s + (wide.loc[pre, TREATED_COUNTRY].mean() - s.loc[pre].mean())


def placebo_stat(res):
    return res["effect"] / max(res["rmse"], 1e-8)


def direction(x, tol=0.05):
    return "Increase" if x > tol else ("Decrease" if x < -tol else "~Flat")

SIGN = +1   # +1 = largest increase, -1 = largest decrease

GRID_COLS = ["k", "lam", "fit_on", "effect", "pre_RMSE", "effect_over_RMSE"]


# def pick_spec(grid):
#     """Better-fitting half (pre_RMSE <= median), then the strongest effect in sign direction."""
#     ok = grid[grid["pre_RMSE"] <= grid["pre_RMSE"].median()]
#     return ok.loc[(SIGN * ok["effect_over_RMSE"]).idxmax()]
def fit_unit(wide, unit, pool, ty, fit_on="demeaned", lam_scale=0):
    if fit_on == "aug":
        return synth_aug(wide, unit, pool, ty, lam_rel=lam_scale)
    return synth(wide, unit, pool, ty, fit_on=fit_on, lam_scale=lam_scale)

def spec_grid(wide, pool, ty,
              ks=(5, 8, 12, 20, 37, 999),
              lams=(0, 0.001, 0.01, 0.1),
              fits=("demeaned", "levels", "diff"),
              aug_lams=(0.01, 0.1, 1)):
    rows = []
    combos = [(f, l) for f in fits for l in lams] + [("aug", l) for l in aug_lams]
    for k in sorted({min(k, len(pool)) for k in ks}):
        scr = screen_donors(wide, pool, ty, k=k)
        for fit, lam in combos:
            z = fit_unit(wide, TREATED_COUNTRY, scr, ty, fit, lam)
            rows.append({"k": k, "lam": lam, "fit_on": fit,
                         "effect": z["effect"], "pre_RMSE": z["rmse"],
                         "effect_over_RMSE": z["effect"] / max(z["rmse"], 1e-8)})
    return pd.DataFrame(rows, columns=GRID_COLS).drop_duplicates()

def pick_spec(grid):
    """Best pre-treatment fit only. The effect plays no part in the choice."""
    return grid.loc[grid["pre_RMSE"].idxmin()]
# ============================================================
# 7. RUN OUTCOMES x TREATMENT YEARS
# ============================================================
rows, weight_rows, placebo_rows, sample_rows, event_rows = [], [], [], [], []
grid_rows = []
store = {}

for outcome, label in OUTCOMES.items():
    # wide = make_wide(panel, outcome)
    wide = make_wide(panel, outcome, LAST_YEAR[outcome])
    if TREATED_COUNTRY not in wide.columns or wide[TREATED_COUNTRY].isna().any():
        print(f"Skipping {outcome}: Zambia series incomplete.")
        continue
    pool = donor_pool(wide)
    if len(pool) < MIN_DONORS:
        print(f"Skipping {outcome}: only {len(pool)} donors.")
        continue
    print(f"\n========== {label} ==========")
    print(f"Complete donors after filling: {len(pool)}")

    # for ty in TREATMENT_YEARS:
    for ty in TREAT_YEARS[outcome]:
        # screened = screen_donors(wide, pool, ty)
        # z = synth(wide, TREATED_COUNTRY, screened, ty)          # main: screened donors
        # z_all = synth(wide, TREATED_COUNTRY, pool, ty)          # robustness: all donors

        # placebos = {}
        # for c in screened:
        #     try:
        #         placebos[c] = synth(wide, c, [p for p in screened if p != c], ty)
        
        spec = spec_grid(wide, pool, ty)
        grid_rows.append(spec.assign(**{"Outcome variable": outcome, "Treatment year": ty}))
        # best = pick_spec(spec)
        
        # # grid = spec_grid(wide, pool, ty)
        # # print(grid.shape, list(grid.columns))
                
        
        # print(f"Chosen spec for {outcome}, {ty}: k={int(best['k'])}, lam={best['lam']}, fit={best['fit_on']}")
        # kw = dict(fit_on=best["fit_on"], lam_scale=best["lam"])

        # screened = screen_donors(wide, pool, ty, k=int(best["k"]))
        # z = synth(wide, TREATED_COUNTRY, screened, ty, **kw)
        # z_all = synth(wide, TREATED_COUNTRY, pool, ty, **kw)

        # placebos = {}
        # for c in screened:
        #     try:
        #         placebos[c] = synth(wide, c, [p for p in screened if p != c], ty, **kw)
        #     except ValueError:
        #         continue
        
        # t_stat = abs(placebo_stat(z))
        # stats = [abs(placebo_stat(r)) for r in placebos.values()]
        # p_rank = (1 + sum(s >= t_stat for s in stats)) / (1 + len(stats)) if stats else np.nan
        RMSE_CUT = 2.0  # drop placebos fitting >2x worse than Zambia

        best = pick_spec(spec)
        print(f"Chosen spec for {outcome}, {ty}: k={int(best['k'])}, lam={best['lam']}, fit={best['fit_on']}")
        kw = dict(fit_on=best["fit_on"], lam_scale=best["lam"])

        screened = screen_donors(wide, pool, ty, k=int(best["k"]))
        z = fit_unit(wide, TREATED_COUNTRY, screened, ty, **kw)
        z_all = fit_unit(wide, TREATED_COUNTRY, pool, ty, **kw)      # full pool

        # placebos on the FULL pool, then drop bad pre-fit
        placebos_all = {}
        for c in pool:
            try:
                placebos_all[c] = fit_unit(wide, c, [p for p in pool if p != c], ty, **kw)
            except ValueError:
                continue
        placebos = {c: r for c, r in placebos_all.items()
                    if r["rmse"] <= RMSE_CUT * z_all["rmse"]}

        t_stat = abs(placebo_stat(z_all))
        stats = [abs(placebo_stat(r)) for r in placebos.values()]
        p_rank = (1 + sum(s >= t_stat for s in stats)) / (1 + len(stats)) if stats else np.nan
        print(f"  placebos kept: {len(placebos)}/{len(placebos_all)} | Zambia full-pool RMSE {z_all['rmse']:.2f}")
        tw = twfe(wide, screened, ty)
        raw = raw_change(wide, TREATED_COUNTRY, ty)

        rows.append({
            "Outcome variable": outcome,
            "Outcome": label,
            "Treatment year": ty,
            "Zambia raw change (post mean - pre mean)": raw,
            "Synthetic-control effect (screened donors)": z["effect"],
            "TWFE DiD (same screened donors)": tw,
            "Synthetic-control effect (all donors)": z_all["effect"],
            "Direction (synthetic, screened)": direction(z["effect"]),
            "Direction agrees: SC vs TWFE": bool(np.sign(z["effect"]) == np.sign(tw)),
            "Pre-treatment RMSE": z["rmse"],
            "Effect / RMSE": z["effect"] / max(z["rmse"], 1e-8),
            "Placebo rank p (exploratory)": p_rank,
            "Donors used": len(screened),
            "Donors available": len(pool),
            "Top three donors": ", ".join(z["w"].sort_values(ascending=False).head(3).index),
            "Optimizer converged": z["optimizer_success"],
            "SC gap 2020-21": float(z["gap"].reindex(range(2020, 2022)).mean()),
            "SC gap 2022-24": float(z["gap"].reindex(range(2022, 2025)).mean())
        })
        store[(outcome, ty)] = {"wide": wide, "synthetic": z, "placebos": placebos, "label": label}

        for c, w in z["w"].items():
            weight_rows.append({"Outcome variable": outcome, "Treatment year": ty,
                                "Donor country": c, "Weight": float(w)})
        for c, r in placebos.items():
            placebo_rows.append({"Outcome variable": outcome, "Treatment year": ty,
                                 "Placebo country": c, "Placebo effect": r["effect"],
                                 "Placebo RMSE": r["rmse"],
                                 "Placebo |effect/RMSE|": abs(placebo_stat(r)),
                                 "Zambia |effect/RMSE|": t_stat})
        sample_rows.append({"Outcome variable": outcome, "Treatment year": ty,
                            "Screened donors": ", ".join(screened),
                            "Pre years": f"{START_YEAR}-{ty - 1}", "Post years": f"{ty}-{END_YEAR}"})

        synth_level = level_aligned_synthetic(wide, z, ty)
        for yr in wide.index:
            event_rows.append({"Outcome variable": outcome, "Treatment year": ty, "Year": int(yr),
                               "Zambia": wide.loc[yr, TREATED_COUNTRY],
                               "Synthetic control": synth_level.loc[yr],
                               "Gap (pre-centred)": z["gap"].loc[yr]})

results_table = pd.DataFrame(rows)
weights_table = pd.DataFrame(weight_rows)
placebo_table = pd.DataFrame(placebo_rows)
samples_table = pd.DataFrame(sample_rows)
event_table = pd.DataFrame(event_rows)

print("\n========== DiD RESULTS ==========")
if results_table.empty:
    print("No models estimated.")
else:
    show = ["Outcome variable", "Treatment year", "Zambia raw change (post mean - pre mean)",
            "Synthetic-control effect (screened donors)", "TWFE DiD (same screened donors)",
            "Synthetic-control effect (all donors)", "Pre-treatment RMSE", "Direction (synthetic, screened)"]
    print(results_table[show].round(3).to_string(index=False))
    results_table.to_csv(OUTPUT_CSV, index=False)



# ============================================================
# 8. CHARTS
# ============================================================
plot_files = []
for (outcome, ty), item in store.items():
    wide, z, placebos, label = item["wide"], item["synthetic"], item["placebos"], item["label"]
    synth_level = level_aligned_synthetic(wide, z, ty)

    fig, ax1 = plt.subplots(figsize=(10, 5))

    ax1.plot(wide.index, wide[TREATED_COUNTRY],
            marker="o", linewidth=2.2, label="Zambia")

    ax1.plot(wide.index, synth_level,
            linestyle=":", linewidth=2.4,
            label="Synthetic control (pre-period level-aligned)")

    ax1.axvline(ty, color="gray", linestyle="-.", linewidth=1.3)
    ax1.set_ylabel(label)
    ax1.set_title(f"Zambia vs synthetic control: {label}\nTreatment: {ty}")
    ax1.grid(axis="y", linestyle=":", alpha=0.4)
    ax1.set_xlabel("Year")
    ax1.set_xticks(range(START_YEAR, END_YEAR + 1))
    ax1.tick_params(axis="x", rotation=45)
    ax1.legend()
    fig.tight_layout()
    # for r in placebos.values():
    #     ax2.plot(r["gap"].index, r["gap"].values, color="lightgray", linewidth=1)
    # ax2.plot(z["gap"].index, z["gap"].values, linewidth=2.5, label="Zambia")
    # ax2.axhline(0, color="black", linewidth=1)
    # ax2.axvline(ty, color="gray", linestyle="-.", linewidth=1.3)
    # ax2.set_ylabel("Gap (pre-period centred)")
    # ax2.set_xlabel("Year")
    # ax2.set_xticks(range(START_YEAR, END_YEAR + 1))
    # ax2.tick_params(axis="x", rotation=45)
    # ax2.set_title("Donor-placebo gaps")
    # ax2.grid(axis="y", linestyle=":", alpha=0.4)
    # ax2.legend()
    fig.tight_layout()

    path = OUTPUT_DIR / f"{outcome}_synthetic_placebo_{ty}.png"
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    plot_files.append(path)
table_path = OUTPUT_DIR / f"DiD_Results.png"
# _make_table_pretty(results_table, "DiD Results", table_path)

# 1. Select only the essential columns for the final report to save horizontal space
aim2_display = results_table[[
    'Outcome', 
    'Treatment year', 
    'Zambia raw change (post mean - pre mean)',
    'Synthetic-control effect (screened donors)', 
    # 'TWFE DiD (same screened donors)',
    'Pre-treatment RMSE', 
    # 'Placebo rank p (exploratory)'
]].copy()

# 2. Shorten the long outcome descriptions
aim2_display['Outcome'] = aim2_display['Outcome'].replace({
    'Interest payments (% of GDP) — GFS/IMF': 'Interest / GDP',
    'Interest payments (% of government expenditure) — GFS/IMF': 'Interest / Expense'
})

# 3. Shorten the wide column headings
aim2_display = aim2_display.rename(columns={
    'Treatment year': 'Year',
    'Zambia raw change (post mean - pre mean)': 'Raw Change',
    'Synthetic-control effect (screened donors)': 'SC Effect',
    # 'TWFE DiD (same screened donors)': 'TWFE Effect',
    'Pre-treatment RMSE': 'Pre-RMSE',
    # 'Placebo rank p (exploratory)': 'Placebo p-value'
})

# 4. Create the formatted image 
table_path = OUTPUT_DIR / "DiD_Results_Clean.png"
_make_table_pretty(
    aim2_display, 
    name="DiD Results Clean", 
    folder=OUTPUT_DIR, 
    fontsize=9
)

# ============================================================
# 9. EXPORT
# ============================================================
zambia_series = panel.loc[panel["COUNTRY"].eq(TREATED_COUNTRY)].sort_values("Year")
with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
    panel.to_excel(writer, sheet_name="Analysis panel", index=False)
    results_table.to_excel(writer, sheet_name="DiD results", index=False)
    event_table.to_excel(writer, sheet_name="Event study (gaps)", index=False)
    samples_table.to_excel(writer, sheet_name="Estimation samples", index=False)
    weights_table.to_excel(writer, sheet_name="Synthetic weights", index=False)
    placebo_table.to_excel(writer, sheet_name="Placebo diagnostics", index=False)
    fill_audit.to_excel(writer, sheet_name="Fill audit", index=False)
    coverage.to_excel(writer, sheet_name="Country coverage", index=False)
    zambia_series.to_excel(writer, sheet_name="Zambia series", index=False)
    pd.concat(grid_rows, ignore_index=True).to_excel(writer, sheet_name="Spec grid", index=False)

print("\n========== COMPLETED ==========")
print(f"Excel workbook: {OUTPUT_XLSX.resolve()}")
print(f"CSV results table: {OUTPUT_CSV.resolve()}")
for p in plot_files:
    print(f" - {p.resolve()}")


# ============================================================
# 10. REPORT FIGURES 
# ============================================================




plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Arial", "Liberation Sans", "DejaVu Sans"]


ORANGE = "#d9822b"    # comparison line
RED = "#b03a2e"       # policy-start line

SHADE = "#eef2f7"     # post-2020 shading


CHART_LABELS = {
    "interest_pct_gdp":     "Interest payments (% of GDP)",
    "interest_pct_expense": "Interest payments (% of government expenditure)",
    "debt_service_pct_gni": "External debt service (% of GNI)",
}
TABLE_LABELS = {
    "interest_pct_gdp":     "% of GDP",     #"Interest / GDP",
    "interest_pct_expense": "% of government expenditure",      #Interest /\ngovernment expenditure
    "debt_service_pct_gni": "% of GNI",     #"External debt\nservice / GNI",
}

# ------------------------------------------------------------
# 10a. AIM 2: BUDGET ALLOCATION LINE GRAPH (Fig D)
# ------------------------------------------------------------
def make_budget_line_graph(db, name="Aim2_Budget_Line_Graph", fontsize=13):
    wide = db.pivot(index="Year", columns="Category", values="Real_Spending")
    cap, soc = wide["Capital spending"], wide["Social protection"]
    first, last = wide.index.min(), wide.index.max()      # 2021 and 2025
    cap_chg = 100 * (cap[last] / cap[first] - 1)
    soc_chg = 100 * (soc[last] / soc[first] - 1)

    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    for series, colour, label, above in [
        (cap, NAVY,   f"Capital spending", True),
        (soc, ORANGE, f"Social protection", False),
    ]:
        # solid up to 2024, dashed into 2025 because 2025 is an IMF estimate
        ax.plot(series.index[:-1], series.values[:-1], marker="o", markersize=8,
                linewidth=2.6, color=colour, label=label)
        ax.plot(series.index[-2:], series.values[-2:], linestyle="--", linewidth=2.6,
                color=colour)
        ax.plot(last, series[last], marker="o", markersize=8, markerfacecolor="white",
                markeredgewidth=2, color=colour)
        # label every point with its value
        for yr, v in series.items():
            ax.annotate(f"{v:,.0f}", (yr, v), xytext=(0, 11 if above else -11),
                        textcoords="offset points", ha="center",
                        va="bottom" if above else "top", fontsize=fontsize - 2, color=colour)

    ax.set_ylim(0, wide.to_numpy().max() * 1.2)
    ax.set_xlim(first - 0.4, last + 0.4)
    ax.set_xticks(list(wide.index))
    ax.set_xticklabels([str(y) if y != last else f"{y}\n(IMF estimate)" for y in wide.index],
                       fontsize=fontsize - 1)
    ax.yaxis.set_major_formatter(tick.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.tick_params(axis="y", labelsize=fontsize - 1)
    ax.set_ylabel("Millions of kwacha (2021 prices)", fontsize=fontsize)
    ax.set_title("Capital vs social protection spending, Zambia",
                 fontsize=fontsize + 1, fontweight="bold")
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    ax.legend(fontsize=fontsize - 1, loc="lower left", frameon=True)
    fig.tight_layout()

    path = OUTPUT_DIR / f"{name}.png"
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("Saved", path)


make_budget_line_graph(df_db)


# ------------------------------------------------------------
# 10b. AIM 2: SYNTHETIC CONTROL CHART WITH THE 2020 POLICY LINE (Fig C)
# ------------------------------------------------------------
def make_synthetic_chart(outcome, ty, fontsize=13):
    item = store[(outcome, ty)]
    wide, z = item["wide"], item["synthetic"]
    synth_level = level_aligned_synthetic(wide, z, ty)    # synthetic line shifted to Zambia's pre-2020 level
    first, last = wide.index.min(), wide.index.max()

    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    ax.axvspan(ty, last + 0.5, color=SHADE, zorder=0)     # shaded = after the policy began
    ax.plot(wide.index, wide[TREATED_COUNTRY], marker="o", linewidth=2.6, color=NAVY,
            label="Zambia (actual)")
    ax.plot(wide.index, synth_level, linestyle="--", linewidth=2.6, color=ORANGE,
            label="Synthetic control (estimated path without the policy)")

    ax.axvline(ty, color=RED, linestyle="-.", linewidth=2)
    ax.text(ty, 1.01, f"Policy Response", color=RED, fontsize=fontsize - 1,
            fontweight="bold", ha="center", va="bottom", transform=ax.get_xaxis_transform())

    z_end, s_end = wide.loc[last, TREATED_COUNTRY], synth_level.loc[last]
    ax.annotate("", xy=(last + 0.4, z_end), xytext=(last + 0.4, s_end),
                arrowprops=dict(arrowstyle="<->", color="black", linewidth=1.6))
    ax.text(last + 0.6, (z_end + s_end) / 2, f"{fmt(z['gap'].loc[last])} pp\ngap in {last}",
            fontsize=fontsize - 1, va="center", ha="left")

    ax.set_xlim(first - 0.5, last + 2.6)
    ax.set_xticks(range(first, last + 1))
    ax.tick_params(axis="x", rotation=45, labelsize=fontsize - 2)
    ax.tick_params(axis="y", labelsize=fontsize - 1)
    ax.set_xlabel("Year", fontsize=fontsize)
    ax.set_ylabel(CHART_LABELS[outcome], fontsize=fontsize - 1)
    ax.set_title(f"Zambia vs synthetic control: {CHART_LABELS[outcome]}",
                 fontsize=fontsize + 1, fontweight="bold", pad=44)
    ax.grid(axis="y", linestyle=":", alpha=0.5)
  
    ax.legend(fontsize=fontsize - 2, loc="upper center", bbox_to_anchor=(0.5, -0.2),
              ncol=2, frameon=False, columnspacing=1.5, handlelength=1.8)
    fig.tight_layout()

    path = OUTPUT_DIR / f"{outcome}_synthetic_control_{ty}.png"
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("Saved", path)


for (outcome, ty) in store:
    if ty == 2020:                        # 2022 is only a robustness run for debt service
        make_synthetic_chart(outcome, ty)


# ------------------------------------------------------------
# 10c. AIM 2: RESULTS TABLE (Fig B)
# ------------------------------------------------------------
tab = results_table[results_table["Treatment year"] == 2020]
rows = []
for _, r in tab.iterrows():
    o = r["Outcome variable"]
    gap_last = store[(o, 2020)]["synthetic"]["gap"].iloc[-1]       # gap in the final year (2024)
    rows.append([
        TABLE_LABELS[o],
        fmt(r["Zambia raw change (post mean - pre mean)"]),
        fmt(r["Synthetic-control effect (screened donors)"]),
        fmt(gap_last),
        f"{r['Pre-treatment RMSE']:.2f}",
    ])

aim2_table = pd.DataFrame(rows, columns=[
    "Outcome",
    "Zambia's actual\nchange (pp)",
    "Average gap vs\nsynthetic control,\n2020-24 (pp)",
    "Gap in\n2024 (pp)",
    "Pre-2020 fit\nerror (RMSE, pp)",
])

make_clean_table(
    aim2_table, "Aim2_Synthetic_Control_Results_Table",
    col_widths=[0.31, 0.18, 0.20, 0.18, 0.20],
    title="Synthetic control results: Zambia vs its estimated path without the policy",
    note=(""),
)

