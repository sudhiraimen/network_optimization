"""Capacitated facility location / network flow model (plants -> DCs -> customers).

Solved as a mixed-integer linear program with PuLP and the HiGHS solver.
No Streamlit code here, so the model can be tested and reused on its own.
"""
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

import pandas as pd
import pulp

from data import CUSTOMERS, DCS, PLANTS

ROAD_FACTOR = 1.2  # road miles are roughly 20% longer than straight-line miles


@dataclass(frozen=True)
class Scenario:
    """Everything a user can change. Frozen so it can be hashed and cached."""

    demand_mult: float = 1.0
    plant_capacity_mult: float = 1.0
    dc_capacity_mult: float = 1.0
    fixed_cost_mult: float = 1.0
    transport_cost_mult: float = 1.0
    inbound_rate: float = 0.0035  # $ per unit-mile, plant -> DC (full truckload)
    outbound_rate: float = 0.0090  # $ per unit-mile, DC -> customer
    unmet_penalty: float = 100.0  # $ per unit of demand not served
    max_dcs: int = len(DCS)
    max_miles: float = 3500.0  # longest allowed DC -> customer delivery
    single_sourcing: bool = False
    closed_plants: tuple = ()
    forced_open: tuple = ()
    forced_closed: tuple = ()


@dataclass
class Result:
    status: str  # "optimal" or "feasible" (time limit reached)
    costs: dict  # component -> $ per year (includes unmet-demand penalty)
    open_dcs: list
    inbound: pd.DataFrame  # plant, dc, units, miles, cost
    outbound: pd.DataFrame  # dc, customer, units, miles, cost
    plant_use: pd.DataFrame
    dc_use: pd.DataFrame
    unmet: pd.DataFrame  # customer, units
    total_demand: float

    @property
    def operating_cost(self) -> float:
        """Real spend: excludes the modeling penalty for unmet demand."""
        return sum(v for k, v in self.costs.items() if k != "Unmet-demand penalty")

    @property
    def served_units(self) -> float:
        return self.total_demand - self.unmet["units"].sum()

    @property
    def service_level(self) -> float:
        return self.served_units / self.total_demand if self.total_demand else 1.0

    @property
    def cost_per_unit(self) -> float:
        return self.operating_cost / self.served_units if self.served_units else 0.0

    @property
    def avg_delivery_miles(self) -> float:
        units = self.outbound["units"].sum()
        return (self.outbound["units"] * self.outbound["miles"]).sum() / units if units else 0.0


def road_miles(lat1, lon1, lat2, lon2) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 3958.8 * asin(sqrt(h)) * ROAD_FACTOR


def solve(s: Scenario = Scenario(), time_limit: int = 30) -> Result:
    both = set(s.forced_open) & set(s.forced_closed)
    if both:
        raise ValueError(f"A DC cannot be forced both open and closed: {', '.join(sorted(both))}")
    if len(s.forced_open) > s.max_dcs:
        raise ValueError("More DCs are forced open than the maximum number of DCs allows.")

    plants = PLANTS.set_index("plant")
    dcs = DCS.set_index("dc")
    cust = CUSTOMERS.set_index("customer")
    demand = {c: float(round(cust.demand[c] * s.demand_mult)) for c in cust.index}
    supply = {p: 0.0 if p in s.closed_plants else plants.capacity[p] * s.plant_capacity_mult
              for p in plants.index}
    dc_cap = {d: dcs.capacity[d] * s.dc_capacity_mult for d in dcs.index}

    in_miles = {(p, d): road_miles(plants.lat[p], plants.lon[p], dcs.lat[d], dcs.lon[d])
                for p in plants.index for d in dcs.index}
    out_miles = {(d, c): road_miles(dcs.lat[d], dcs.lon[d], cust.lat[c], cust.lon[c])
                 for d in dcs.index for c in cust.index}
    in_rate = s.inbound_rate * s.transport_cost_mult
    out_rate = s.outbound_rate * s.transport_cost_mult
    arcs = [a for a, m in out_miles.items() if m <= s.max_miles]  # service-distance limit

    model = pulp.LpProblem("network_design", pulp.LpMinimize)
    x = {(p, d): model.add_variable(f"in_{i}_{j}", 0)
         for i, p in enumerate(plants.index) for j, d in enumerate(dcs.index)}
    is_open = {d: model.add_variable(f"open_{j}", 0, 1, pulp.LpBinary)
               for j, d in enumerate(dcs.index)}
    unmet = {c: model.add_variable(f"unmet_{k}", 0, demand[c]) for k, c in enumerate(cust.index)}

    if s.single_sourcing:  # each customer is served by exactly one DC, or not at all
        assign = {a: model.add_variable(f"assign_{n}", 0, 1, pulp.LpBinary)
                  for n, a in enumerate(arcs)}
        skip = {c: model.add_variable(f"skip_{k}", 0, 1, pulp.LpBinary)
                for k, c in enumerate(cust.index)}
        y = {(d, c): demand[c] * assign[d, c] for d, c in arcs}
        for c in cust.index:
            model += pulp.lpSum(assign[a] for a in arcs if a[1] == c) + skip[c] == 1
            model += unmet[c] == demand[c] * skip[c]
        for d, c in arcs:
            model += assign[d, c] <= is_open[d]
    else:
        y = {(d, c): model.add_variable(f"out_{n}", 0) for n, (d, c) in enumerate(arcs)}
        for c in cust.index:
            model += pulp.lpSum(y[a] for a in arcs if a[1] == c) + unmet[c] == demand[c]
        for d, c in arcs:
            model += y[d, c] <= demand[c] * is_open[d]  # tightens the LP relaxation

    model += (
        pulp.lpSum(dcs.fixed_cost[d] * s.fixed_cost_mult * is_open[d] for d in dcs.index)
        + pulp.lpSum((plants.unit_cost[p] + in_rate * in_miles[p, d]) * x[p, d] for p, d in x)
        + pulp.lpSum((dcs.handling_cost[d] + out_rate * out_miles[d, c]) * y[d, c] for d, c in arcs)
        + pulp.lpSum(s.unmet_penalty * unmet[c] for c in cust.index)
    )

    for p in plants.index:
        model += pulp.lpSum(x[p, d] for d in dcs.index) <= supply[p]
    for d in dcs.index:
        inflow = pulp.lpSum(x[p, d] for p in plants.index)
        model += inflow == pulp.lpSum(y[a] for a in arcs if a[0] == d)
        model += inflow <= dc_cap[d] * is_open[d]
    model += pulp.lpSum(is_open.values()) <= s.max_dcs
    for d in s.forced_open:
        model += is_open[d] == 1
    for d in s.forced_closed:
        model += is_open[d] == 0

    stats = model.solve(pulp.HiGHS(msg=False, timeLimit=time_limit, gapRel=0.001))
    if not stats.has_solution:
        raise RuntimeError("No solution found. Try relaxing the constraints.")

    def val(v):
        return float(pulp.value(v) or 0.0)

    inbound = pd.DataFrame(
        [(p, d, val(v), in_miles[p, d], val(v) * in_rate * in_miles[p, d])
         for (p, d), v in x.items() if val(v) > 0.5],
        columns=["plant", "dc", "units", "miles", "cost"],
    )
    outbound = pd.DataFrame(
        [(d, c, val(v), out_miles[d, c], val(v) * out_rate * out_miles[d, c])
         for (d, c), v in y.items() if val(v) > 0.5],
        columns=["dc", "customer", "units", "miles", "cost"],
    )
    open_dcs = [d for d in dcs.index if val(is_open[d]) > 0.5]
    unmet_df = pd.DataFrame(
        [(c, val(v)) for c, v in unmet.items() if val(v) > 0.5], columns=["customer", "units"]
    )

    made = inbound.groupby("plant")["units"].sum()
    handled = inbound.groupby("dc")["units"].sum()
    plant_use = pd.DataFrame(
        [(p, made.get(p, 0.0), supply[p], made.get(p, 0.0) / supply[p] if supply[p] else 0.0)
         for p in plants.index],
        columns=["plant", "units", "capacity", "utilization"],
    )
    dc_use = pd.DataFrame(
        [(d, handled.get(d, 0.0), dc_cap[d], handled.get(d, 0.0) / dc_cap[d]) for d in open_dcs],
        columns=["dc", "units", "capacity", "utilization"],
    )
    costs = {
        "DC fixed": sum(dcs.fixed_cost[d] * s.fixed_cost_mult for d in open_dcs),
        "Production": sum(u * plants.unit_cost[p] for p, u in made.items()),
        "Inbound freight": inbound["cost"].sum(),
        "DC handling": sum(u * dcs.handling_cost[d] for d, u in handled.items()),
        "Outbound freight": outbound["cost"].sum(),
        "Unmet-demand penalty": unmet_df["units"].sum() * s.unmet_penalty,
    }
    return Result(
        status="optimal" if stats.status == pulp.LpSolveStatus.Optimal else "feasible",
        costs={k: float(v) for k, v in costs.items()},
        open_dcs=open_dcs,
        inbound=inbound,
        outbound=outbound,
        plant_use=plant_use,
        dc_use=dc_use,
        unmet=unmet_df,
        total_demand=sum(demand.values()),
    )
