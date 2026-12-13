import pytest

from model import Scenario, solve


def check_balance(r):
    """Nothing is created or lost, and no capacity is exceeded."""
    into = r.inbound.groupby("dc").units.sum()
    out = r.outbound.groupby("dc").units.sum()
    for dc in r.open_dcs:
        assert into.get(dc, 0) == pytest.approx(out.get(dc, 0), abs=2)
    assert r.outbound.units.sum() + r.unmet.units.sum() == pytest.approx(r.total_demand, abs=2)
    assert (r.plant_use.units <= r.plant_use.capacity + 1).all()
    assert (r.dc_use.units <= r.dc_use.capacity + 1).all()
    assert set(r.outbound.dc) <= set(r.open_dcs)


def test_baseline_serves_everything():
    r = solve()
    check_balance(r)
    assert r.status == "optimal"
    assert r.service_level == pytest.approx(1.0)


def test_max_dcs_and_forced_choices():
    r = solve(Scenario(max_dcs=3, forced_open=("Denver, CO",), forced_closed=("Dallas, TX",)))
    check_balance(r)
    assert len(r.open_dcs) <= 3
    assert "Denver, CO" in r.open_dcs and "Dallas, TX" not in r.open_dcs
    assert sum(r.costs.values()) >= sum(solve().costs.values())


def test_single_sourcing():
    r = solve(Scenario(single_sourcing=True, demand_mult=1.4))
    check_balance(r)
    assert not r.outbound.customer.duplicated().any()


def test_delivery_limit_and_shortage():
    r = solve(Scenario(max_miles=300))
    check_balance(r)
    assert (r.outbound.miles <= 300).all()
    assert r.service_level < 1


def test_plant_outage_and_high_demand():
    r = solve(Scenario(demand_mult=2.0, closed_plants=("Waco, TX",)))
    check_balance(r)
    assert r.service_level < 1
    assert r.plant_use.set_index("plant").units["Waco, TX"] == 0


def test_conflicting_choices_are_rejected():
    with pytest.raises(ValueError):
        solve(Scenario(forced_open=("Reno, NV",), forced_closed=("Reno, NV",)))
