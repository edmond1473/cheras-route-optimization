"""
Route planning logic: one delivery day, three ways to plan it, and the cost of each plan.

1. Order sequence    - "no planning": stops are delivered in the order the orders came in,
                       a van leaves when it is full. This is what happens without a dispatcher.
2. Nearest neighbour - "experienced dispatcher": each van always drives to the closest stop
                       that still fits. A common rule of thumb; a fair, realistic baseline.
3. Optimised         - Google OR-Tools vehicle routing solver (CVRP with a shift-length limit).

All three plans obey the same rules: van capacity, a maximum shift length, and every van
starts and ends at the depot.
"""

from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np
import pandas as pd
from ortools.routing import enums_pb2
from ortools.routing.python import routing

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"

BIG_TYPES = {"mall", "hospital", "university", "post office"}


@dataclass
class Settings:
    """Operating assumptions. All of them can be changed in the dashboard."""
    stops_per_day: int = 40
    fleet_size: int = 5              # vans available at the depot
    van_capacity: int = 250          # parcels per van (1-tonne panel van)
    service_min: float = 8.0         # minutes to park + hand over at each stop
    shift_hours: float = 8.0         # max time a van may be out, incl. return to depot
    traffic_factor: float = 1.5      # OSRM times are free-flow; KL traffic is slower
    fuel_l_per_100km: float = 12.0   # diesel van in stop-and-go city driving
    fuel_price_rm: float = 3.00      # RM per litre diesel (unsubsidised, check current price)
    driver_rm_per_hour: float = 12.0 # driver wage incl. overhead
    co2_kg_per_litre: float = 2.68   # diesel combustion factor
    working_days: int = 300          # delivery days per year
    solver_seconds: int = 5


@dataclass
class Plan:
    method: str
    routes: list                      # list of lists of matrix indices, depot (0) at both ends
    route_km: list = field(default_factory=list)
    route_min: list = field(default_factory=list)
    route_load: list = field(default_factory=list)
    unserved: list = field(default_factory=list)

    @property
    def total_km(self):
        return float(sum(self.route_km))

    @property
    def total_hours(self):
        return float(sum(self.route_min)) / 60

    @property
    def vans_used(self):
        return len(self.routes)


# ---------------------------------------------------------------- data

def load_network():
    loc = pd.read_csv(PROC / "locations.csv")
    km = pd.read_csv(PROC / "distance_km.csv", index_col=0).loc[loc.stop_id, loc.stop_id].values
    mins = pd.read_csv(PROC / "duration_min.csv", index_col=0).loc[loc.stop_id, loc.stop_id].values
    return loc, km, mins


def make_day(loc: pd.DataFrame, seed: int, n_stops: int) -> pd.DataFrame:
    """One simulated delivery day: which stops get parcels, how many, and in which order
    the orders arrived. Malls, hospitals, the university and the post office receive more."""
    rng = np.random.default_rng(seed)
    pool = loc[loc.type != "depot"]
    picked = pool.sample(n=min(n_stops, len(pool)), random_state=seed).copy()
    big = picked.type.isin(BIG_TYPES)
    picked["parcels"] = np.where(big, rng.integers(20, 61, len(picked)),
                                 rng.integers(5, 26, len(picked)))
    picked = picked.sample(frac=1, random_state=seed + 1)          # order arrival sequence
    picked["order_seq"] = range(1, len(picked) + 1)
    depot = loc[loc.type == "depot"].assign(parcels=0, order_seq=0)
    return pd.concat([depot, picked], ignore_index=True)


def sub_matrices(day: pd.DataFrame, loc: pd.DataFrame, km, mins):
    """Distance / time matrices for just today's locations (row 0 = depot)."""
    idx = loc.reset_index().set_index("stop_id").loc[day.stop_id, "index"].values
    return km[np.ix_(idx, idx)], mins[np.ix_(idx, idx)]


# ---------------------------------------------------------------- shared helpers

def _route_stats(route, km, travel_min, demand, s: Settings):
    dist = sum(km[a, b] for a, b in zip(route, route[1:]))
    t = sum(travel_min[a, b] for a, b in zip(route, route[1:])) + s.service_min * (len(route) - 2)
    load = int(sum(demand[i] for i in route))
    return dist, t, load


def _finish(method, routes, km, travel_min, demand, s, unserved=()):
    p = Plan(method=method, routes=[r for r in routes if len(r) > 2], unserved=list(unserved))
    for r in p.routes:
        d, t, l = _route_stats(r, km, travel_min, demand, s)
        p.route_km.append(d)
        p.route_min.append(t)
        p.route_load.append(l)
    return p


def _greedy(order_fn, method, day, km, mins, s: Settings):
    """Build routes van by van. order_fn(current, candidates) picks the next stop."""
    demand = day.parcels.values
    travel = mins * s.traffic_factor
    shift = s.shift_hours * 60
    todo = list(range(1, len(day)))
    routes = []
    while todo and len(routes) < s.fleet_size:
        cur, load, t, route = 0, 0, 0.0, [0]
        while True:
            fits = [j for j in todo if load + demand[j] <= s.van_capacity
                    and t + travel[cur, j] + s.service_min + travel[j, 0] <= shift]
            if not fits:
                break
            j = order_fn(cur, fits)
            t += travel[cur, j] + s.service_min
            load += demand[j]
            route.append(j)
            todo.remove(j)
            cur = j
        route.append(0)
        if len(route) == 2:          # a single stop does not fit an empty van: give up on it
            break
        routes.append(route)
    return _finish(method, routes, km, travel, demand, s, unserved=todo)


# ---------------------------------------------------------------- the three methods

def plan_order_sequence(day, km, mins, s: Settings):
    """Deliver strictly in the order the orders came in; send the van when it is full or
    out of time, then start loading the next one."""
    demand = day.parcels.values
    travel = mins * s.traffic_factor
    shift = s.shift_hours * 60
    queue = list(day.sort_values("order_seq").index[1:])  # skip depot
    routes, route, load, t, cur = [], [0], 0, 0.0, 0
    for n_done, j in enumerate(queue):
        fits = (load + demand[j] <= s.van_capacity and
                t + travel[cur, j] + s.service_min + travel[j, 0] <= shift)
        if not fits:                      # van is full / out of time: send it, start the next
            routes.append(route + [0])
            if len(routes) == s.fleet_size:   # no vans left: the rest wait for tomorrow
                return _finish("Order sequence", routes, km, travel, demand, s,
                               unserved=queue[n_done:])
            route, load, t, cur = [0], 0, 0.0, 0
        t += travel[cur, j] + s.service_min
        load += demand[j]
        route.append(j)
        cur = j
    routes.append(route + [0])
    return _finish("Order sequence", routes, km, travel, demand, s)


def plan_nearest_neighbour(day, km, mins, s: Settings):
    return _greedy(lambda cur, fits: min(fits, key=lambda j: km[cur, j]),
                   "Nearest neighbour", day, km, mins, s)


def plan_optimised(day, km, mins, s: Settings):
    demand = day.parcels.values
    travel = mins * s.traffic_factor
    n, vans = len(day), s.fleet_size
    manager = routing.IndexManager(n, vans, 0)
    model = routing.Model(manager)

    # Objective: total road distance (metres)
    dist_cb = model.register_transit_matrix(np.rint(km * 1000).astype(int).tolist())
    model.set_arc_cost_evaluator_of_all_vehicles(dist_cb)

    # Capacity: parcels per van
    demand_cb = model.register_unary_transit_vector(demand.astype(int).tolist())
    model.add_dimension_with_vehicle_capacity(demand_cb, 0, [s.van_capacity] * vans, True, "Load")

    # Shift length: driving time (with traffic) + service time at the stop we leave (seconds)
    time_s = travel * 60
    time_s[1:, :] += s.service_min * 60
    time_cb = model.register_transit_matrix(np.rint(time_s).astype(int).tolist())
    model.add_dimension(time_cb, 0, int(s.shift_hours * 3600), True, "Time")

    # If the fleet is too small, allow a stop to be skipped, but at a huge penalty (1,000 km),
    # so the solver serves every stop it possibly can
    for node in range(1, n):
        model.add_disjunction([manager.node_to_index(node)], 1_000_000)

    params = routing.default_routing_search_parameters()
    params.first_solution_strategy = enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    params.local_search_metaheuristic = enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    params.time_limit.seconds = s.solver_seconds
    sol = model.solve_with_parameters(params)
    if sol is None:
        return _finish("Optimised", [], km, travel, demand, s, unserved=list(range(1, n)))

    routes = []
    for v in range(vans):
        idx, r = model.start(v), []
        while not model.is_end(idx):
            r.append(manager.index_to_node(idx))
            idx = sol.value(model.next_var(idx))
        routes.append(r + [0])
    served = {i for r in routes for i in r}
    return _finish("Optimised", routes, km, travel, demand, s,
                   unserved=[i for i in range(1, n) if i not in served])


# ---------------------------------------------------------------- money

def plan_costs(p: Plan, s: Settings) -> dict:
    litres = p.total_km * s.fuel_l_per_100km / 100
    fuel = litres * s.fuel_price_rm
    driver = p.total_hours * s.driver_rm_per_hour
    return dict(method=p.method, vans=p.vans_used, km=p.total_km, hours=p.total_hours,
                litres=litres, fuel_rm=fuel, driver_rm=driver, total_rm=fuel + driver,
                co2_kg=litres * s.co2_kg_per_litre, longest_shift_h=max(p.route_min, default=0) / 60,
                unserved=len(p.unserved))


def plan_all(day, km, mins, s: Settings):
    return [plan_order_sequence(day, km, mins, s),
            plan_nearest_neighbour(day, km, mins, s),
            plan_optimised(day, km, mins, s)]


def settings_dict(s: Settings):
    return asdict(s)
