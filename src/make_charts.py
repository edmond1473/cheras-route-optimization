"""
Step 5 - Static images for the README (assets/*.png).

Run:  .venv/bin/python src/make_charts.py
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

sys.path.append(str(Path(__file__).resolve().parent))
from geometry import road_path  # noqa: E402
from vrp import (PROC, ROOT, Settings, load_network, make_day, plan_costs,  # noqa: E402
                 plan_nearest_neighbour, plan_optimised, sub_matrices)

VAN_COLOURS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
METHOD_COLOURS = {"Order sequence": "#c2c2c2", "Nearest neighbour": "#f47230", "Optimised": "#257de0"}
ASSETS = ROOT / "assets"
plt.rcParams.update({"font.family": "sans-serif", "font.size": 10, "axes.edgecolor": "#c2c2c2",
                     "axes.labelcolor": "#666666", "xtick.color": "#666666", "ytick.color": "#666666",
                     "text.color": "#191919"})


def route_maps(day_no=1):
    loc, km, mins = load_network()
    s = Settings()
    day = make_day(loc, day_no, s.stops_per_day)
    dk, dm = sub_matrices(day, loc, km, mins)
    plans = [plan_nearest_neighbour(day, dk, dm, s), plan_optimised(day, dk, dm, s)]
    fig, axes = plt.subplots(1, 2, figsize=(12, 6.2), sharex=True, sharey=True)
    for ax, p in zip(axes, plans):
        c = plan_costs(p, s)
        for v, r in enumerate(p.routes):
            path = road_path([(day.lat.iat[i], day.lon.iat[i]) for i in r])
            ax.plot([q[1] for q in path], [q[0] for q in path], color=VAN_COLOURS[v], lw=1.8,
                    label=f"Van {v + 1}")
            stops = day.iloc[r[1:-1]]
            ax.scatter(stops.lon, stops.lat, s=34, color=VAN_COLOURS[v], edgecolor="white",
                       linewidth=1.2, zorder=3)
        ax.scatter(day.lon.iat[0], day.lat.iat[0], marker="s", s=90, color="#191919", zorder=4)
        ax.annotate("Depot (Balakong)", (day.lon.iat[0], day.lat.iat[0]), xytext=(8, -4),
                    textcoords="offset points", fontsize=9)
        title = "Nearest neighbour (dispatcher rule of thumb)" if p.method != "Optimised" \
            else "Optimised (OR-Tools)"
        ax.set_title(f"{title}\n{c['km']:.0f} km · {c['vans']} vans · RM {c['fuel_rm']:.0f} fuel",
                     fontsize=11, loc="left")
        ax.set_aspect(1 / 0.9986)       # cos(3.07°): keeps the map undistorted
        ax.set_xticks([]); ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_color("#e7e7e7")
    axes[1].legend(loc="upper right", frameon=False, fontsize=9)
    fig.suptitle(f"Cheras, simulated day {day_no}: same {len(day) - 1} stops, same vans, "
                 "real road routes", x=0.01, ha="left", fontsize=13, fontweight="bold")
    fig.text(0.01, 0.01, "Map data © OpenStreetMap contributors · routing: OSRM",
             fontsize=8, color="#666666")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(ASSETS / "routes_before_after.png", dpi=150)
    plt.close(fig)


def simulation_chart():
    sim = pd.read_csv(PROC / "simulation.csv")
    order = ["Order sequence", "Nearest neighbour", "Optimised"]
    avg = sim.groupby("method").km.mean().reindex(order)
    w = sim.pivot(index="day", columns="method", values="km")
    save = 1 - w["Optimised"] / w["Nearest neighbour"]

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4), gridspec_kw={"width_ratios": [1, 1.4]})
    bars = a1.barh(order[::-1], avg[order[::-1]], color=[METHOD_COLOURS[m] for m in order[::-1]],
                   height=0.5)
    for b, v in zip(bars, avg[order[::-1]]):
        a1.text(v + 5, b.get_y() + b.get_height() / 2, f"{v:.0f} km", va="center")
    a1.set_xlim(0, avg.max() * 1.18)
    a1.set_title("Average road km per day (30 days)", loc="left", fontsize=11)
    a1.grid(axis="x", color="#e7e7e7"); a1.set_axisbelow(True)

    a2.bar(save.index, save.values, color=METHOD_COLOURS["Optimised"], width=0.6)
    a2.axhline(save.mean(), color="#666666", ls=":", lw=1.2)
    a2.text(30.6, save.mean(), f"average\n{save.mean():.0%}", color="#666666", va="center", fontsize=9)
    a2.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0%}"))
    a2.set_title("Km saved each day vs nearest neighbour", loc="left", fontsize=11)
    a2.set_xlabel("Simulated day")
    a2.grid(axis="y", color="#e7e7e7"); a2.set_axisbelow(True)
    for ax in (a1, a2):
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(ASSETS / "simulation_30_days.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    ASSETS.mkdir(exist_ok=True)
    route_maps()
    simulation_chart()
    print("Saved charts to", ASSETS)
