# 🚚 Cheras Last-Mile Route Optimisation

**How much driving can a small delivery team in Cheras, Kuala Lumpur save by planning its routes
with a solver instead of a rule of thumb?**

A parcel hub in Balakong delivers every day to 40 real drop points in Cheras (malls, hospitals,
a university, a post office and residential areas). I geocoded 51 real locations, built a matrix
of **real road distances** from OpenStreetMap, and compared three ways of planning the same day
across **30 simulated delivery days**.

**Tools:** Python (pandas, NumPy) · Google OR-Tools · OpenStreetMap (Nominatim, OSRM) · Streamlit · Folium · Plotly

![Nearest neighbour vs optimised routes](assets/routes_before_after.png)

---

## Key results

| # | Finding | Evidence |
|---|---------|----------|
| 1 | **Optimised routes drive 24% fewer km than an experienced dispatcher's rule of thumb.** | 149 vs 196 km a day on average; saving between 13% and 31% on every one of the 30 days |
| 2 | **Compared with no planning at all, the saving is 58%.** | Delivering in order-arrival sequence drives 352 km a day |
| 3 | **About 14,100 km and RM 5,100 of diesel saved a year** for one 4-van team, with 4.5 t less CO₂. | 47 km/day × 300 days, 12 L/100 km, RM 3.00/L (assumptions, adjustable) |
| 4 | **The time saved becomes capacity, not cash.** | About 1 van-hour a day is freed. Drivers are paid by the day, so this means more stops per van before another van is needed |
| 5 | **Capacity, not distance, decides the fleet size.** | On day 1 there are 762 parcels: 12 more than 3 vans can carry, so a 4th van goes out with only 51 parcels |

![30-day simulation](assets/simulation_30_days.png)

## The three methods

All three follow the same rules: 250 parcels per van, a maximum shift of 8 hours, and every
van starts and ends at the depot.

| Method | What it does | Plays the role of | Avg km/day |
|---|---|---|---|
| Order sequence | Deliver in the order orders came in; send the van when it is full | No planning | 352 |
| Nearest neighbour | Each van always drives to the closest stop that still fits | An experienced dispatcher | 196 |
| **Optimised** | **OR-Tools CVRP solver with guided local search (3 s per day)** | **Planning software** | **149** |

Nearest neighbour is the fair comparison: it is what a sensible person does without software.
Its weakness is that it is greedy. The last van ends up collecting the "leftover" stops scattered
around the map, which the routes on the left of the map above show clearly.

## How to run

You need [Python](https://www.python.org/downloads/) 3.12 or newer. The data is already in this repo, so there is
nothing else to download.

**1. Get the code** (or click **Code → Download ZIP** on GitHub, unzip it, and open a terminal in that folder)

```bash
git clone https://github.com/edmond1473/cheras-route-optimization.git
cd cheras-route-optimization
```

**2. Install and start**

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Windows (Command Prompt):

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The dashboard opens at http://localhost:8501. If Streamlit asks for an email the first time, just press Enter.
Press `Ctrl+C` in the terminal to stop it.

An internet connection is needed for the map background and for the road shapes of routes that are not cached yet.

## Dashboard

![Dashboard: route map tab](assets/dashboard.jpg)

- **Route map:** before/after maps on real roads for any of the 30 days, KPI cards (km, fuel, van-hours, vans, CO₂) and the route of every van
- **30-day results:** average km per method, saving for each day, and the yearly estimate
- **Method & assumptions**

Every operating and cost assumption (fleet size, van capacity, time per stop, traffic, diesel price,
fuel use, driver cost) can be changed in the sidebar, and the routes are re-planned live.

## Optional: rebuild the data

Not needed to run the dashboard: the results are already in `data/processed/`.

```bash
python src/geocode.py          # place names -> lat/lon (OpenStreetMap Nominatim, cached)
python src/distance_matrix.py  # 52x52 real road km + drive time (OSRM)
python src/simulate.py         # 30 days x 3 methods -> data/processed/simulation.csv
python src/make_charts.py      # README images
```

## Project structure

```
├── app.py                    # Streamlit dashboard
├── src/
│   ├── geocode.py            # geocoding with a Cheras bounding box
│   ├── distance_matrix.py    # OSRM distance/time matrix + sanity check vs straight-line
│   ├── vrp.py                # day generator, the 3 planning methods, cost model
│   ├── simulate.py           # 30-day comparison
│   ├── geometry.py           # road shapes for the map (cached)
│   └── make_charts.py        # README images
├── data/raw/stops.csv        # the 51 drop points + depot (place names)
├── data/processed/           # locations, distance & time matrices, simulation results
└── assets/                   # chart images and dashboard screenshot
```

## Assumptions

| Item | Value | Note |
|---|---|---|
| Stops per day | 40 of 51 | Different random sample each day |
| Parcels per stop | 20–60 (malls, hospitals, university, post office), 5–25 (residential) | Simulated |
| Van capacity | 250 parcels | 1-tonne panel van |
| Max shift | 8 h | Including the drive back to the depot |
| Time per stop | 8 min | Park, find the receiver, hand over |
| Traffic factor | ×1.5 | OSRM times are free-flow |
| Diesel | RM 3.00/L | Unsubsidised estimate; check the current weekly price. Fleets on the subsidised diesel scheme pay less |
| Fuel use | 12 L/100 km | Diesel van in city traffic |

## Method notes and limitations

- **Real roads, not straight lines.** Road km are a median 1.6× the straight-line distance in this
  area (checked in `distance_matrix.py`), so straight-line distance would have been badly wrong.
- **Geocoding was checked by hand.** Names that matched the wrong place (e.g. a hiking trailhead)
  or a place outside Cheras were removed.
- **Robust, not one lucky day.** The saving is between 13% and 31% across all 30 simulated days.
  Running the solver for 15 s instead of 3 s improved results by less than 1%.
- **Traffic** is one average factor, not time-of-day traffic.
- **No delivery time windows** (e.g. mall loading bays before 10 am). OR-Tools supports them; this
  would be the next step.
- **Workload balance:** the solver minimises total km, so van workloads can be uneven (on day 1, one van
  does 2 stops). Adding a balance penalty would even them out at the cost of a few km.
- Parcel volumes are simulated. Locations and road distances are real.

Map data © OpenStreetMap contributors. Routing by OSRM.
