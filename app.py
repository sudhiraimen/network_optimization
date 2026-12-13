"""Streamlit front end for the supply chain network design model."""
import io
from dataclasses import asdict

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data import CUSTOMERS, DCS, PLANTS
from model import Result, Scenario, solve

st.set_page_config(page_title="Supply Chain Network Optimizer", page_icon="🚚", layout="wide")

COMPONENTS = ["Production", "Outbound freight", "DC fixed", "DC handling", "Inbound freight"]
COMPONENT_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
BLUE, ORANGE, AQUA, GRAY, RED = "#257de0", "#f47230", "#00b894", "#9a9a9a", "#ec4647"
DEFAULTS = Scenario()


@st.cache_data(max_entries=64, show_spinner="Optimizing the network...")
def run(scenario: Scenario) -> Result:
    return solve(scenario)


def money(v: float) -> str:
    sign = "-" if v < 0 else ""
    v = abs(v)
    if v >= 1e6:
        return f"{sign}${v / 1e6:,.2f}M"
    if v >= 1e3:
        return f"{sign}${v / 1e3:,.0f}K"
    return f"{sign}${v:,.0f}"


# ---------------------------------------------------------------- sidebar
def reset_controls():
    for key in [k for k in st.session_state if k.startswith("w_")]:
        del st.session_state[key]
    st.session_state.pop("scenario", None)


def pct(label, key, low, high, help_text=None):
    return st.slider(label, low, high, 100, 5, format="%d%%", key=key, help=help_text) / 100


with st.sidebar:
    st.header("What-if controls")
    with st.form("controls"):
        demand = pct("Customer demand", "w_demand", 50, 200)
        plant_cap = pct("Plant capacity", "w_plant_cap", 50, 150)
        dc_cap = pct("DC capacity", "w_dc_cap", 50, 150)
        fixed = pct("DC fixed cost", "w_fixed", 25, 300)
        freight = pct("Freight rates", "w_freight", 25, 300, "Fuel and carrier price changes")
        max_dcs = st.slider("Maximum open DCs", 1, len(DCS), len(DCS), key="w_max_dcs")
        max_miles = st.slider("Longest allowed delivery (miles)", 200, 3500, 3500, 100,
                              key="w_miles", help="Service-level limit from DC to customer")
        single = st.checkbox("Each customer served by one DC", key="w_single")
        closed_plants = st.multiselect("Plants out of service", PLANTS.plant, key="w_closed_plants")
        forced_open = st.multiselect("DCs that must be open", DCS.dc, key="w_open")
        forced_closed = st.multiselect("DCs that must be closed", DCS.dc, key="w_closed")
        with st.expander("Cost rates"):
            inbound_rate = st.number_input("Inbound $ per unit-mile", 0.0, 1.0,
                                           DEFAULTS.inbound_rate, 0.0005, "%.4f", key="w_in")
            outbound_rate = st.number_input("Outbound $ per unit-mile", 0.0, 1.0,
                                            DEFAULTS.outbound_rate, 0.0005, "%.4f", key="w_out")
            penalty = st.number_input(
                "Penalty per unserved unit ($)", 0.0, 10_000.0, DEFAULTS.unmet_penalty, 10.0,
                key="w_penalty",
                help="If this is below the cost of serving a unit, the model will skip that demand.")
        submitted = st.form_submit_button("Optimize", type="primary", width="stretch")
    st.button("Reset to baseline", on_click=reset_controls, width="stretch")

if submitted:
    st.session_state.scenario = Scenario(
        demand_mult=demand, plant_capacity_mult=plant_cap, dc_capacity_mult=dc_cap,
        fixed_cost_mult=fixed, transport_cost_mult=freight, inbound_rate=inbound_rate,
        outbound_rate=outbound_rate, unmet_penalty=penalty, max_dcs=max_dcs,
        max_miles=float(max_miles), single_sourcing=single,
        closed_plants=tuple(closed_plants), forced_open=tuple(forced_open),
        forced_closed=tuple(forced_closed))

scenario = st.session_state.get("scenario", DEFAULTS)
st.session_state.setdefault("saved", {})

# ---------------------------------------------------------------- header and KPIs
st.title("Supply Chain Network Optimizer")
st.caption("Which distribution centers should be open, and who should ship to whom, "
           "to serve customers at the lowest annual cost? Sample data for a fictional company.")

try:
    baseline = run(DEFAULTS)
    result = run(scenario)
except (ValueError, RuntimeError) as err:
    st.error(str(err))
    st.stop()

changed = scenario != DEFAULTS


def delta(now, base, fmt):
    if not changed or abs(now - base) < 1e-9:
        return None
    text = fmt(now - base)
    return text if text.startswith("-") else f"+{text}"


k = st.columns(5)
k[0].metric("Annual cost", money(result.operating_cost),
            delta(result.operating_cost, baseline.operating_cost, money), delta_color="inverse")
k[1].metric("Cost per unit", f"${result.cost_per_unit:,.2f}",
            delta(result.cost_per_unit, baseline.cost_per_unit, lambda v: f"{v:.2f}"),
            delta_color="inverse")
k[2].metric("Open DCs", len(result.open_dcs),
            delta(len(result.open_dcs), len(baseline.open_dcs), lambda v: f"{v:d}"),
            delta_color="off")
k[3].metric("Demand served", f"{result.service_level:.1%}",
            delta(result.service_level * 100, baseline.service_level * 100,
                  lambda v: f"{v:.1f} pts"))
k[4].metric("Avg delivery miles", f"{result.avg_delivery_miles:,.0f}",
            delta(result.avg_delivery_miles, baseline.avg_delivery_miles, lambda v: f"{v:,.0f}"),
            delta_color="inverse")
if changed:
    st.caption("Changes are measured against the baseline (all controls at their defaults).")
if len(result.unmet):
    st.warning(f"{result.unmet.units.sum():,.0f} units cannot be served profitably or within the "
               "limits. See the red markers on the map. Annual cost leaves out unserved demand, "
               "so compare cost per unit.")
if result.status != "optimal":
    st.info("The solver hit its time limit. This is a good solution, but not proven optimal.")


# ---------------------------------------------------------------- charts
def network_map(r: Result, show_in: bool, show_out: bool) -> go.Figure:
    plants = PLANTS.set_index("plant")
    dcs = DCS.set_index("dc")
    cust = CUSTOMERS.set_index("customer")
    fig = go.Figure()

    def lines(flows, a_col, a_table, b_col, b_table, color, name, dash):
        if flows.empty:
            return
        top = flows.units.max()
        in_legend = False
        # Three width classes keep the number of map traces small.
        for low, high, width in [(0, .15, .8), (.15, .5, 2), (.5, 1.01, 4)]:
            part = flows[(flows.units > low * top) & (flows.units <= high * top)]
            if part.empty:
                continue
            lat, lon = [], []
            for row in part.itertuples():
                a, b = getattr(row, a_col), getattr(row, b_col)
                lat += [a_table.lat[a], b_table.lat[b], None]
                lon += [a_table.lon[a], b_table.lon[b], None]
            fig.add_trace(go.Scattergeo(
                lat=lat, lon=lon, mode="lines", line=dict(width=width, color=color, dash=dash),
                name=name, legendgroup=name, showlegend=not in_legend, hoverinfo="skip", opacity=0.7))
            in_legend = True

    if show_in:
        lines(r.inbound, "plant", plants, "dc", dcs, BLUE, "Plant → DC", "dot")
    if show_out:
        lines(r.outbound, "dc", dcs, "customer", cust, GRAY, "DC → customer", "solid")

    def points(table, names, label, color, symbol, size, hover):
        fig.add_trace(go.Scattergeo(
            lat=[table.lat[n] for n in names], lon=[table.lon[n] for n in names],
            mode="markers", name=label, text=[hover(n) for n in names],
            hovertemplate="%{text}<extra></extra>",
            marker=dict(size=size, color=color, symbol=symbol,
                        line=dict(width=1.5, color="white"))))

    demand_now = {c: cust.demand[c] * scenario.demand_mult for c in cust.index}
    biggest = max(demand_now.values())
    points(cust, list(cust.index), "Customer", AQUA, "circle",
           [7 + 14 * (demand_now[c] / biggest) ** 0.5 for c in cust.index],
           lambda c: f"<b>{c}</b><br>Demand: {demand_now[c]:,.0f} units")
    points(dcs, [d for d in dcs.index if d not in r.open_dcs], "Closed DC site", GRAY,
           "diamond-open", 9, lambda d: f"<b>{d}</b><br>Not used")
    use = r.dc_use.set_index("dc")
    points(dcs, r.open_dcs, "Open DC", ORANGE, "diamond", 17,
           lambda d: f"<b>{d}</b><br>{use.units[d]:,.0f} units "
                     f"({use.utilization[d]:.0%} of capacity)")
    pu = r.plant_use.set_index("plant")
    points(plants, list(plants.index), "Plant", BLUE, "square", 14,
           lambda p: f"<b>{p}</b><br>{pu.units[p]:,.0f} of {pu.capacity[p]:,.0f} units")
    if len(r.unmet):
        short = r.unmet.set_index("customer").units
        points(cust, list(short.index), "Unserved demand", RED, "x", 12,
               lambda c: f"<b>{c}</b><br>{short[c]:,.0f} units not served")

    fig.update_geos(scope="usa", showland=True, landcolor="#f4f4f2", subunitcolor="#dddddd")
    fig.update_layout(height=580, margin=dict(l=0, r=0, t=0, b=0),
                      legend=dict(orientation="h", y=0, x=0.5, xanchor="center"))
    return fig


def cost_chart(results: dict) -> go.Figure:
    fig = go.Figure()
    for comp, color in zip(COMPONENTS, COMPONENT_COLORS):
        fig.add_bar(y=list(results), x=[r.costs[comp] for r in results.values()], name=comp,
                    orientation="h", marker=dict(color=color, line=dict(width=2, color="white")),
                    hovertemplate="%{y}<br>" + comp + ": $%{x:,.0f}<extra></extra>")
    fig.update_layout(barmode="stack", height=130 + 55 * len(results),
                      margin=dict(l=0, r=0, t=10, b=0), xaxis_tickprefix="$",
                      yaxis_autorange="reversed",
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", traceorder="normal"))
    return fig


def utilization_chart(df: pd.DataFrame, name_col: str) -> go.Figure:
    fig = go.Figure(go.Bar(
        y=df[name_col], x=df.utilization, orientation="h", marker_color=BLUE,
        text=[f"{u:.0%}" for u in df.utilization], textposition="outside", cliponaxis=False,
        customdata=df[["units", "capacity"]],
        hovertemplate="%{y}<br>%{customdata[0]:,.0f} of %{customdata[1]:,.0f} units<extra></extra>"))
    fig.update_layout(height=80 + 36 * len(df), margin=dict(l=0, r=40, t=0, b=0),
                      xaxis=dict(range=[0, 1.12], tickformat=".0%"), yaxis_autorange="reversed")
    return fig


# ---------------------------------------------------------------- export
def to_excel(r: Result, s: Scenario) -> bytes:
    summary = pd.DataFrame(
        list(r.costs.items())
        + [("Annual operating cost", r.operating_cost), ("Cost per unit", r.cost_per_unit),
           ("Demand served", r.service_level), ("Average delivery miles", r.avg_delivery_miles)],
        columns=["measure", "value"])
    assumptions = pd.DataFrame(
        [(k_, ", ".join(v) if isinstance(v, tuple) else v) for k_, v in asdict(s).items()],
        columns=["setting", "value"])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, df in [("Summary", summary), ("Assumptions", assumptions),
                         ("DC use", r.dc_use), ("Plant use", r.plant_use),
                         ("Plant to DC", r.inbound), ("DC to customer", r.outbound),
                         ("Unserved", r.unmet)]:
            df.to_excel(writer, sheet_name=name, index=False)
    return buf.getvalue()


tab_map, tab_cost, tab_compare, tab_data = st.tabs(
    ["Network map", "Costs and utilization", "Compare scenarios", "Data and export"])

with tab_map:
    c1, c2 = st.columns(2)
    show_in = c1.toggle("Show plant → DC flows", value=True)
    show_out = c2.toggle("Show DC → customer flows", value=True)
    st.plotly_chart(network_map(result, show_in, show_out), width="stretch")

with tab_cost:
    st.subheader("Annual cost breakdown")
    shown = {"Baseline": baseline, "Current": result} if changed else {"Baseline": baseline}
    st.plotly_chart(cost_chart(shown), width="stretch")
    st.dataframe(
        pd.DataFrame({n: {c: money(r.costs[c]) for c in COMPONENTS} for n, r in shown.items()}),
        width="stretch")
    left, right = st.columns(2)
    with left:
        st.subheader("Plant utilization")
        st.plotly_chart(utilization_chart(result.plant_use, "plant"), width="stretch")
    with right:
        st.subheader("DC utilization")
        st.plotly_chart(utilization_chart(result.dc_use, "dc"), width="stretch")

with tab_compare:
    st.write("Set the controls, click **Optimize**, then save the result under a name.")
    with st.form("save", clear_on_submit=True):
        name = st.text_input("Scenario name", placeholder="e.g. Demand +30%")
        if st.form_submit_button("Save current scenario"):
            label = name.strip() or f"Scenario {len(st.session_state.saved) + 1}"
            if label == "Baseline":
                label = "Baseline (saved)"
            st.session_state.saved[label] = scenario

    compared = {"Baseline": baseline}
    compared.update({n: run(s) for n, s in st.session_state.saved.items()})
    table = pd.DataFrame({
        n: {
            "Annual cost": money(r.operating_cost),
            "Change vs baseline": money(r.operating_cost - baseline.operating_cost),
            "Cost per unit": f"${r.cost_per_unit:,.2f}",
            "Demand served": f"{r.service_level:.1%}",
            "Open DCs": str(len(r.open_dcs)),
            "Avg delivery miles": f"{r.avg_delivery_miles:,.0f}",
        } for n, r in compared.items()})
    st.dataframe(table, width="stretch")
    st.plotly_chart(cost_chart(compared), width="stretch", key="compare_costs")
    st.subheader("Which DCs are open")
    st.dataframe(
        pd.DataFrame({n: ["Open" if d in r.open_dcs else "–" for d in DCS.dc]
                      for n, r in compared.items()}, index=DCS.dc),
        width="stretch")
    if st.session_state.saved:
        c1, c2 = st.columns(2)
        c1.download_button("Download comparison (CSV)", table.to_csv(), "scenario_comparison.csv",
                           "text/csv")
        c2.button("Clear saved scenarios", on_click=st.session_state.saved.clear)

with tab_data:
    st.download_button(
        "Download current solution (Excel)", to_excel(result, scenario), "network_solution.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
    st.subheader("Shipments to customers")
    st.dataframe(result.outbound.round(0), width="stretch", hide_index=True)
    st.subheader("Shipments from plants to DCs")
    st.dataframe(result.inbound.round(0), width="stretch", hide_index=True)
    with st.expander("Input data"):
        for title, df in [("Plants", PLANTS), ("Candidate DCs", DCS), ("Customers", CUSTOMERS)]:
            st.markdown(f"**{title}**")
            st.dataframe(df, width="stretch", hide_index=True)
