"""
Step 3 - Simulate 30 delivery days and measure how much the optimiser saves.

One good day could be luck, so every day gets a different set of 40 stops (out of 51) and
different parcel counts. Each day is planned three ways (see vrp.py) under the same rules.

Run:  .venv/bin/python src/simulate.py
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.append(str(Path(__file__).resolve().parent))
from vrp import PROC, Settings, load_network, make_day, plan_all, plan_costs, sub_matrices  # noqa: E402

N_DAYS = 30


def main():
    loc, km, mins = load_network()
    s = Settings(solver_seconds=3)
    rows = []
    for d in range(1, N_DAYS + 1):
        day = make_day(loc, seed=d, n_stops=s.stops_per_day)
        dk, dm = sub_matrices(day, loc, km, mins)
        for p in plan_all(day, dk, dm, s):
            rows.append(dict(day=d, parcels=int(day.parcels.sum()), **plan_costs(p, s)))
        print(f"day {d:2d} done", end="\r")

    sim = pd.DataFrame(rows)
    sim.to_csv(PROC / "simulation.csv", index=False)

    w = sim.pivot(index="day", columns="method", values="km")
    fuel = sim.pivot(index="day", columns="method", values="fuel_rm")
    unserved = int(sim.unserved.sum())
    vs_nn = 1 - w["Optimised"] / w["Nearest neighbour"]
    vs_seq = 1 - w["Optimised"] / w["Order sequence"]

    print(f"\n{N_DAYS} simulated days, {s.stops_per_day} stops/day, avg "
          f"{sim.groupby('day').parcels.first().mean():.0f} parcels/day, unserved stops: {unserved}")
    print("\nAverage per day:")
    print(sim.groupby("method")[["vans", "km", "hours", "litres", "fuel_rm", "co2_kg",
                                 "longest_shift_h"]].mean().round(1).to_string())
    print(f"\nkm saved vs nearest neighbour: mean {vs_nn.mean():.1%}, "
          f"min {vs_nn.min():.1%}, max {vs_nn.max():.1%}")
    print(f"km saved vs order sequence:    mean {vs_seq.mean():.1%}, "
          f"min {vs_seq.min():.1%}, max {vs_seq.max():.1%}")
    km_day = (w["Nearest neighbour"] - w["Optimised"]).mean()
    rm_day = (fuel["Nearest neighbour"] - fuel["Optimised"]).mean()
    print(f"\nvs nearest neighbour: {km_day:.0f} km/day, RM {rm_day:.0f}/day fuel -> "
          f"{km_day * s.working_days:,.0f} km and RM {rm_day * s.working_days:,.0f} fuel per year "
          f"({s.working_days} days)")


if __name__ == "__main__":
    main()
