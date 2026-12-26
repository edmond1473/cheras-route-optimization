"""
Step 4 - Interactive route optimisation dashboard (Cheras, Kuala Lumpur).

Run:  .venv/bin/streamlit run app.py
"""

import sys
from dataclasses import astuple, replace
from pathlib import Path

import folium
import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit_folium import st_folium

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT / "src"))
from geometry import road_path  # noqa: E402
from vrp import (PROC, Settings, load_network, make_day, plan_nearest_neighbour,  # noqa: E402
                 plan_optimised, plan_order_sequence, plan_costs, sub_matrices)

# Validated colour-blind-safe categorical palette (same family as project 1)
VAN_COLOURS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
METHOD_COLOURS = {"Order sequence": "#c2c2c2", "Nearest neighbour": "#f47230", "Optimised": "#257de0"}
METHODS = ["Order sequence", "Nearest neighbour", "Optimised"]
PLANNERS = {"Order sequence": plan_order_sequence, "Nearest neighbour": plan_nearest_neighbour,
            "Optimised": plan_optimised}

st.set_page_config(page_title="Cheras Route Optimisation", page_icon="🚚", layout="wide")


@st.cache_data
def network():
    return load_network()


@st.cache_data
def simulation():
    return pd.read_csv(PROC / "simulation.csv")


@st.cache_data(show_spinner="Planning routes…")
def plan_day(day_no: int, s_tuple: tuple, method: str):
    s = Settings(*s_tuple)
    loc, km, mins = network()
    day = make_day(loc, seed=day_no, n_stops=s.stops_per_day)
    dk, dm = sub_matrices(day, loc, km, mins)
    return day, PLANNERS[method](day, dk, dm, s)


def style(fig, height=320):
    fig.update_layout(
        template="plotly_white", height=height, margin=dict(l=10, r=10, t=40, b=10),
        font=dict(family="system-ui, -apple-system, Segoe UI, sans-serif", color="#191919"),
        title_font=dict(size=15), showlegend=False, hoverlabel=dict(bgcolor="white"), bargap=0.4,
    )
    fig.update_xaxes(gridcolor="#e7e7e7", linecolor="#c2c2c2", title_font_color="#666666")
    fig.update_yaxes(gridcolor="#e7e7e7", linecolor="#c2c2c2", title_font_color="#666666")
    fig.update_traces(cliponaxis=False, selector=dict(type="bar"))
    return fig


def route_map(day, plan, height=480):
    depot = day.iloc[0]
    m = folium.Map(location=[3.075, 101.75], zoom_start=12, tiles=None, control_scale=True)
    # Greyscale basemap so the coloured van routes stand out from the road colours
    folium.TileLayer("OpenStreetMap", class_name="grey-tiles").add_to(m)
    m.get_root().header.add_child(folium.Element(
        "<style>.grey-tiles{filter:grayscale(1) contrast(.85) brightness(1.05);}</style>"))
    for v, (route, km_, mins_, load) in enumerate(zip(plan.routes, plan.route_km,
                                                      plan.route_min, plan.route_load)):
        colour = VAN_COLOURS[v % len(VAN_COLOURS)]
        pts = [(day.lat.iat[i], day.lon.iat[i]) for i in route]
        folium.PolyLine(road_path(pts), color=colour, weight=3, opacity=0.85,
                        tooltip=f"Van {v + 1}: {len(route) - 2} stops, {load} parcels, "
                                f"{km_:.1f} km, {mins_ / 60:.1f} h").add_to(m)
        for seq, i in enumerate(route[1:-1], start=1):
            r = day.iloc[i]
            folium.CircleMarker(
                (r.lat, r.lon), radius=6, color="white", weight=2, fill=True, fill_color=colour,
                fill_opacity=1,
                tooltip=f"<b>{r['name']}</b><br>Van {v + 1}, stop {seq}<br>{r.parcels} parcels",
            ).add_to(m)
    folium.Marker((depot.lat, depot.lon), tooltip=f"<b>{depot['name']}</b>",
                  icon=folium.Icon(color="black", icon="home")).add_to(m)
    m.fit_bounds([[day.lat.min(), day.lon.min()], [day.lat.max(), day.lon.max()]], padding=(10, 10))
    return m


def rm_delta(x):
    """'-RM 22' (Streamlit reads the leading sign to pick the arrow and colour)."""
    return f"{'-' if x < 0 else '+'}RM {abs(x):,.0f}"


def route_table(day, plan):
    rows = []
    for v, (route, km_, mins_, load) in enumerate(zip(plan.routes, plan.route_km,
                                                      plan.route_min, plan.route_load)):
        names = [day["name"].iat[i] for i in route[1:-1]]
        rows.append({"Van": v + 1, "Stops": len(names), "Parcels": load, "Km": round(km_, 1),
                     "Hours": round(mins_ / 60, 1), "Route": " → ".join(names)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- sidebar
d = Settings()
st.sidebar.header("Delivery day")
day_no = st.sidebar.slider("Simulated day", 1, 30, 1,
                           help="Each day has a different set of stops and parcel counts")
baseline = st.sidebar.radio("Compare the optimiser with", ["Nearest neighbour", "Order sequence"],
                            help="Nearest neighbour = an experienced dispatcher's rule of thumb. "
                                 "Order sequence = no planning at all.")

with st.sidebar.expander("Operations", expanded=False):
    stops = st.slider("Stops per day", 20, 51, d.stops_per_day)
    fleet = st.slider("Vans available", 2, 8, d.fleet_size)
    cap = st.slider("Van capacity (parcels)", 150, 400, d.van_capacity, 10)
    svc = st.slider("Minutes per stop", 3, 20, int(d.service_min))
    shift = st.slider("Max shift (hours)", 4.0, 10.0, d.shift_hours, 0.5)
    traffic = st.slider("Traffic factor", 1.0, 2.5, d.traffic_factor, 0.1,
                        help="Road-network times are free-flow. 1.5 = trips take 50% longer.")
with st.sidebar.expander("Costs", expanded=False):
    fuel_price = st.number_input("Diesel price (RM / litre)", 1.0, 6.0, d.fuel_price_rm, 0.05,
                                 help="Assumption. Check the current weekly price.")
    l_100 = st.slider("Fuel use (litres / 100 km)", 8.0, 16.0, d.fuel_l_per_100km, 0.5)
    driver = st.slider("Driver cost (RM / hour)", 8.0, 25.0, d.driver_rm_per_hour, 1.0)

s = replace(d, stops_per_day=stops, fleet_size=fleet, van_capacity=cap, service_min=float(svc),
            shift_hours=shift, traffic_factor=traffic, fuel_price_rm=fuel_price,
            fuel_l_per_100km=l_100, driver_rm_per_hour=driver, solver_seconds=3)
# Cost sliders do not change the routes, so leave them out of the planning cache key
plan_key = astuple(replace(s, fuel_price_rm=d.fuel_price_rm, fuel_l_per_100km=d.fuel_l_per_100km,
                           driver_rm_per_hour=d.driver_rm_per_hour))
st.sidebar.caption("Map data © OpenStreetMap contributors · Routing: OSRM · Solver: Google OR-Tools")

# ---------------------------------------------------------------- header
st.title("🚚 Cheras Last-Mile Route Optimisation")
st.markdown("**How much driving can a small delivery team in Cheras save by planning routes "
            "with a solver instead of a rule of thumb?** Real addresses, real road distances, "
            "one depot in Balakong.")

tab_map, tab_sim, tab_method = st.tabs(["Route map", "30-day results", "Method & assumptions"])

# ---------------------------------------------------------------- tab 1
with tab_map:
    day, base_plan = plan_day(day_no, plan_key, baseline)
    _, opt_plan = plan_day(day_no, plan_key, "Optimised")
    b, o = plan_costs(base_plan, s), plan_costs(opt_plan, s)

    if o["unserved"] or b["unserved"]:
        st.error(f"Not every stop fits with these settings (unserved: optimised {o['unserved']}, "
                 f"{baseline.lower()} {b['unserved']}). Add vans, capacity or shift hours. "
                 f"While stops are left out, the km comparison below is not like-for-like.")

    st.caption(f"Day {day_no}: {len(day) - 1} stops, {int(day.parcels.sum())} parcels. "
               f"Deltas compare the optimised plan with **{baseline.lower()}**.")
    # Horizontal container: cards wrap on narrow screens instead of cutting numbers off
    k = st.container(horizontal=True, gap="medium")
    k.metric("Road km", f"{o['km']:.0f}", f"{o['km'] - b['km']:+.0f} km ({o['km'] / b['km'] - 1:+.0%})",
             delta_color="inverse", width="content")
    k.metric("Fuel cost", f"RM {o['fuel_rm']:.0f}", rm_delta(o['fuel_rm'] - b['fuel_rm']),
             delta_color="inverse", width="content")
    k.metric("Van hours", f"{o['hours']:.1f}", f"{o['hours'] - b['hours']:+.1f} h",
             delta_color="inverse", width="content")
    k.metric("Vans used", o["vans"], f"{o['vans'] - b['vans']:+d}" if o["vans"] != b["vans"] else "same",
             delta_color="inverse" if o["vans"] != b["vans"] else "off",
             delta_arrow="auto" if o["vans"] != b["vans"] else "off", width="content")
    k.metric("CO₂", f"{o['co2_kg']:.0f} kg", f"{o['co2_kg'] - b['co2_kg']:+.0f} kg",
             delta_color="inverse", width="content")

    left, right = st.columns(2)
    with left:
        st.subheader(f"Before: {baseline.lower()}")
        st.caption(f"{b['km']:.0f} km · {b['vans']} vans · longest shift {b['longest_shift_h']:.1f} h")
        st_folium(route_map(day, base_plan), height=480, use_container_width=True,
                  returned_objects=[], key=f"base-{day_no}-{baseline}")
    with right:
        st.subheader("After: optimised")
        st.caption(f"{o['km']:.0f} km · {o['vans']} vans · longest shift {o['longest_shift_h']:.1f} h")
        st_folium(route_map(day, opt_plan), height=480, use_container_width=True,
                  returned_objects=[], key=f"opt-{day_no}")
    st.caption("Each colour is one van. Hover a line or a stop for details. The black house is the depot.")

    st.subheader("Optimised plan, van by van")
    st.dataframe(route_table(day, opt_plan), hide_index=True, width="stretch",
                 column_config={"Route": st.column_config.TextColumn(width="large")})
    with st.expander(f"{baseline} plan, van by van"):
        st.dataframe(route_table(day, base_plan), hide_index=True, width="stretch")

# ---------------------------------------------------------------- tab 2
with tab_sim:
    sim = simulation()
    n_days = sim.day.nunique()
    # Costs are recalculated from the simulated km / hours, so the cost sliders apply here too
    sim = sim.assign(fuel_rm=sim.km * s.fuel_l_per_100km / 100 * s.fuel_price_rm,
                     driver_rm=sim.hours * s.driver_rm_per_hour)
    avg = sim.groupby("method")[["km", "hours", "fuel_rm", "co2_kg", "vans"]].mean().reindex(METHODS)
    wide = sim.pivot(index="day", columns="method", values="km")
    save = (1 - wide["Optimised"] / wide[baseline]).rename("saving")

    km_yr = (avg.loc[baseline, "km"] - avg.loc["Optimised", "km"]) * s.working_days
    rm_yr = (avg.loc[baseline, "fuel_rm"] - avg.loc["Optimised", "fuel_rm"]) * s.working_days
    h_yr = (avg.loc[baseline, "hours"] - avg.loc["Optimised", "hours"]) * s.working_days
    co2_yr = (avg.loc[baseline, "co2_kg"] - avg.loc["Optimised", "co2_kg"]) * s.working_days / 1000

    st.caption(f"{n_days} simulated days, each with {Settings().stops_per_day} stops and its own "
               f"parcel counts, run with the default operations settings. Compared with "
               f"**{baseline.lower()}**. Yearly figures assume {s.working_days} delivery days.")
    # Horizontal container: cards wrap on narrow screens instead of cutting numbers off
    k = st.container(horizontal=True, gap="medium")
    k.metric("Km saved per day", f"{save.mean():.0%}",
             f"range {save.min():.0%} to {save.max():.0%}", delta_color="off",
             delta_arrow="off", width="content")
    k.metric("Km saved per year", f"{km_yr:,.0f} km", width="content")
    k.metric("Fuel saved per year", f"RM {rm_yr:,.0f}",
             f"at RM {s.fuel_price_rm:.2f}/L, {s.fuel_l_per_100km:g} L/100 km",
             delta_color="off", delta_arrow="off", width="content")
    k.metric("CO₂ avoided per year", f"{co2_yr:.1f} t", width="content")

    c1, c2 = st.columns(2)
    with c1:
        fig = px.bar(avg.reset_index(), x="km", y="method", orientation="h", color="method",
                     color_discrete_map=METHOD_COLOURS, text=avg["km"].round(0).astype(int),
                     title="Average road km per day", labels={"km": "km per day", "method": ""})
        fig.update_traces(textposition="outside", hovertemplate="%{y}: %{x:.0f} km<extra></extra>")
        fig.update_yaxes(categoryorder="array", categoryarray=METHODS[::-1])
        # Fixed pixel margin so the longest bar's value label still fits when the chart is narrow
        st.plotly_chart(style(fig).update_layout(margin=dict(r=45)), width="stretch")
    with c2:
        df = save.reset_index()
        fig = px.bar(df, x="day", y="saving", title=f"Km saved each day vs {baseline.lower()}",
                     labels={"day": "Simulated day", "saving": "Km saved"},
                     color_discrete_sequence=[METHOD_COLOURS["Optimised"]])
        fig.add_hline(y=save.mean(), line_dash="dot", line_color="#666666",
                      annotation_text=f"avg {save.mean():.0%}", annotation_position="right",
                      annotation_font_color="#666666")
        fig.update_yaxes(tickformat=".0%", rangemode="tozero")
        fig.update_traces(hovertemplate="Day %{x}: %{y:.1%} fewer km<extra></extra>")
        st.plotly_chart(style(fig).update_layout(margin=dict(r=60)), width="stretch")

    st.subheader("Average day")
    table = avg.rename(columns={"km": "Km", "hours": "Van hours", "fuel_rm": "Fuel (RM)",
                                "co2_kg": "CO₂ (kg)", "vans": "Vans"}).round(1)
    st.dataframe(table, width="stretch")
    st.info(f"**Where the money is.** Fuel saving is the cash number: about **RM {rm_yr:,.0f} a "
            f"year** for this one team. The ~{h_yr:,.0f} van-hours saved a year usually do not "
            f"become cash, because drivers are paid by the day. They become capacity: the same "
            f"vans can take more stops before the fleet needs another van and driver.")

# ---------------------------------------------------------------- tab 3
with tab_method:
    loc, _, _ = network()
    st.markdown(f"""
### The problem
A parcel hub in the Taming Jaya industrial area (Balakong) delivers every day to **{s.stops_per_day}
of {len(loc) - 1} real drop points** in Cheras: malls, hospitals, UCSI University, a post office and
residential areas. Each van can carry **{d.van_capacity} parcels**, may be out for at most
**{d.shift_hours:g} hours** and must start and end at the depot. This is a *Capacitated Vehicle
Routing Problem* (CVRP).

### Data
- **Locations:** {len(loc)} place names geocoded with OpenStreetMap Nominatim, then checked by hand.
  Wrong or far-away matches were removed.
- **Distances:** a full {len(loc)}×{len(loc)} matrix of **real road distances and driving times**
  from OSRM (OpenStreetMap road network). Road km are a median **1.6×** the straight-line km in this area,
  so straight-line distance would have been badly wrong.
- **Parcels:** simulated. Malls, hospitals, the university and the post office get 20–60 parcels;
  residential areas get 5–25. Each day uses a different random sample, so results are not one lucky day.

### Three ways to plan the same day
| Method | What it does | Plays the role of |
|---|---|---|
| Order sequence | Deliver in the order orders came in; send the van when it is full | No planning |
| Nearest neighbour | Each van always drives to the closest stop that still fits | An experienced dispatcher |
| Optimised | Google OR-Tools routing solver, guided local search, 3 s per day | Planning software |

All three follow the same capacity and shift rules, so the comparison is fair.

### Assumptions (change them in the sidebar)
| Item | Default | Note |
|---|---|---|
| Traffic factor | ×{d.traffic_factor} | OSRM times are free-flow |
| Time per stop | {d.service_min:g} min | Park, find the receiver, hand over |
| Diesel price | RM {d.fuel_price_rm:.2f}/L | Unsubsidised estimate. Fleets on the subsidised diesel scheme pay less |
| Fuel use | {d.fuel_l_per_100km:g} L/100 km | Diesel panel van, stop-and-go city driving |
| Driver cost | RM {d.driver_rm_per_hour:g}/h | Wage plus overhead |
| CO₂ | {d.co2_kg_per_litre} kg/L | Diesel combustion factor |
| Working days | {d.working_days}/year | |

### Limitations
- Traffic is one average factor, not time-of-day traffic. Peak-hour jams on Jalan Cheras and the
  Cheras–Kajang Highway would change the times but not the main conclusion.
- No delivery time windows (e.g. "mall loading bay only before 10 am"). OR-Tools supports them;
  they would be the next step.
- The solver stops after 3 seconds. Longer runs improved the result by less than 1% in tests.
""")
