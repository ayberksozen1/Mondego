# Experiments

These scripts run Mondego automatically and measure what happens; the [checks](../tests/README.md) assert recorded results instead. Every random choice comes from a seeded generator and the simulation never reads the wall clock, so the same version, seeds and options give the same output.

- [Setup](#setup)
- [Checking your copy against the reported results](#checking-your-copy-against-the-reported-results)
- [The scheduling experiment](#the-scheduling-experiment): command, output files, scenario options
- [Commands for each result](#commands-for-each-result)
- [The replay of one yard's order book](#the-replay-of-one-yards-order-book)
- [Protocol entries](#protocol-entries)
- [Data sources and licences](#data-sources-and-licences)
- [Writing a new experiment](#writing-a-new-experiment)

## Setup

Run everything from the repository root. The simulation and the analysis scripts need only Python 3.11 or later. Four things need more: `interface_exploration.py` and `layout_audit.py` need Panda3D, `sobol_indices.py` and `sobol_stability.py` need SALib and NumPy (`python -m pip install SALib`), `statistics_checks.py` needs SciPy, and the options that fetch sources need a network connection and, for some, `curl`.

Most scripts explain their options with `--help`. `station_data.py`, `station_check.py`, `make_y1_events.py`, the `y1_*.py` scripts, `more_seeds.py` and `independent_recompute.py` take positional arguments only and have no `--help`; their docstrings describe them. Many scripts measure the source tree by default and a single-file release with `--game dist/Mondego-1.0.0/Mondego-1.0.0.py`. The examples write to `results/`, which git ignores.

The reported numbers were measured with version 1.0.0 on Linux, with Python 3.13 (the scheduling experiments) or 3.12 (the rest) and Panda3D 1.10.16. Times are for one core unless stated.

## Checking your copy against the reported results

```sh
python experiments/verify_reproduction.py --season summer    # or --season all
```

This runs the study for that starting season and compares the SHA-256 digest of each output file with [`reference/seasonal_scheduling.json`](reference/seasonal_scheduling.json). A season takes about 5 minutes; `all` runs the four in parallel.

## The scheduling experiment

One run of a scenario compares FIFO, earliest due date (EDD) and least slack at two, three and four outfitting berths: nine cases per replication, all with the same orders, productivity draws, weather and random events.

```sh
SEASONAL() {   # SEASONAL SCENARIO [OPTION ...]
  name=$1; shift
  for season in spring summer autumn winter; do
    python src/mondego.py --experiment --runs 30 --seed 1 \
      --scenario experiments/scenarios/$name.json \
      --start-season $season --output results/$name/$season "$@"
  done
}
SEASONAL seasonal_scheduling
```

The rest of this guide uses this Bash function. A season takes 4 to 10 minutes, and the four can run at once. Runs with a horizon of 6,000 days take longer under strict wave limits. The command-line options `--weather`, `--start-season`, `--ruleset`, `--crew-per-metre` and `--opening-cash` override the scenario file.

The study (`seasonal_scheduling`) should give 265.2, 241.7 and 284.0 days of tardiness per order for FIFO, EDD and least slack with three berths, averaged over the four seasons.

### Output files

Each run writes a folder `experiment_*` with eight files.

| File | Content |
|---|---|
| `runs.csv` | One row per case: outcome, tardiness, margin, use of the slipway, berths and crane, held crane jobs and sea trials, tide closures |
| `orders.csv` | One row per order and case: arrival, admission, due and delivery days |
| `summary.csv` | Means of each case over the replications |
| `pairs.csv` | Paired differences between cases |
| `portfolio.csv` | The orders of each replication |
| `calendar.csv` | The daily weather and random draws of each replication |
| `scenario.json` | The scenario as run; it can be passed back to `--scenario` |
| `manifest.json` | Software version, save format, Python version, first seed, replications, weather options and SHA-256 digests of the source |

### Scenario options

A scenario is a JSON file whose keys override these defaults. Any other key is refused, and every value is checked for type and range before a run starts. [`scenarios/seasonal_scheduling.json`](scenarios/seasonal_scheduling.json) is the study; the other files change only the keys that define their variant.

| Option | Default | Meaning |
|---|---|---|
| `name`, `source` | `Small reference shipyard`, `Structural assumptions for educational purposes` | Labels written to the results (1 to 500 characters) |
| `horizon_days` | 180 | Last day of a case, up to 7,300. The study uses 1,716, the deep hulls 2,538, the mixed portfolio 3,000 and the runs under strict sea-trial limits 6,000 |
| `workers` | 18 | Production workers |
| `shift` | `normal` | `economy` (6 hours), `normal` (8) or `intensive` (10) |
| `wage_policy`, `safety_policy`, `environment_policy` | `normal` | The yard's policies; the study uses the `restoration` environmental policy |
| `opening_cash_eur` | 2,500,000 | Cash on day 1 |
| `supplier`, `supplier_lead_days` | `reliable`, `[2, 5]` | The supplier and the range of its lead times in days |
| `workshops` | level 1 each | Workshop levels, for example `{"fabrication": 2}`; the fabrication level is the number of fabrication stations |
| `apprentices`, `trade_training`, `green_investments`, `guards`, `cameras`, `safety_training`, `safety_specialist`, `extraction_system` | none | Staff and investments made before day 1 |
| `weather_model` | `synthetic` | `synthetic`, or `seasonal` for CERRA reanalysis days of each season |
| `weather_probabilities` | `[0.75, 0.18, 0.07]` | Shares of clear weather, light rain and strong wind under `synthetic` |
| `start_season` | `spring` | Season of day 1 with seasonal weather |
| `weather_sequence` | `independent` | `independent` daily draws, or `historical_years`, which replays one whole reanalysis year (1 March to 28 February) per model year |
| `weather_effects` | `all` | `all`, `holds` (wind holds only), `pace` (slower work only) or `none` |
| `weather_loss_scale` | 1 | Multiplies each weather state's loss of production, 0 to 3 |
| `wind_limits_kmh` | `[50, 75]` | Daily maximum gust from which a day counts as strong wind and as a storm |
| `weather_record` | none | Another daily weather record, a CSV file in the format of `src/assets/settings/figueira_weather.csv`. Needs seasonal weather; fog, port snow and the tide stay those of Figueira da Foz |
| `metocean_rules` | false | Tide windows, sea trials, storms and sea conditions. Needs seasonal weather |
| `wave_record` | none | A daily wave record (`date`, `hs_max_m`, `period_max_s`) that sets each day's offshore sea from the date of its weather day. Needs the marine rules |
| `trial_wave_limit_m` | none (2.4 m) | Offshore significant wave height from which sea trials are held, 0.1 to 4.0 m; `"ittc"` for 2.25√(L/100) m, with L the hull length; or a mapping that names a limit for every design of the portfolio. Needs the marine rules |
| `wave_record_hourly` | none | The hours behind the wave record (`time_gmt`, `hs_m`; CSV, plain or gzip). A trial then sails only if the wave height stays under its limit in every hour of a window that starts at its departure and ends within the shift. Needs `wave_record` |
| `trial_window_hours` | 4 | Length of that window, 1 to 6 hours |
| `tide_record` | none | An hourly sea-level record (`time_gmt`, `level_m` above the model's chart datum) in place of the model's tide, in the launch and trial-departure checks and the hours aground. Needs seasonal weather |
| `drying_berths` | false | A hull at an outfitting berth may take the ground at low water, and its hours aground are counted |
| `dock_level` | none | 0, 1 or 2 raises the berths' depth class (2.0, 2.7 or 3.4 m) above the one the portfolio needs |
| `channel_shoaling_m` | 0 | The water a hull moves through, from the launch basin to the port entrance, is this much shallower than the berths (0 to 2 m). It enters the tide check of launches and sea-trial departures; hulls alongside keep the berths' depth. A parametric case, not a port's bathymetry. Needs the marine rules |
| `trial_return_tide` | false | A sea trial sails only if there is also enough water when it comes back, `trial_window_hours` after its departure. Needs `wave_record_hourly` |
| `summer_time` | `model_year` | The days on which the yard's clock keeps summer time: counted from the first day of the run, as the model's tide counts them, or `calendar` for the dates of the run's own calendar. Runs that start in spring are the same under both (protocol entry 64) |
| `productivity_variation`, `stage_productivity` | 0.12, `[1, 1, 1, 1]` | Spread of the orders' productivity factors, and a factor for each stage |
| `material_prices` | the game's base prices | Price of each material |
| `order_portfolio` | generated | A fixed list of orders |
| `portfolio_vessels` | eleven reference designs | Designs of the generated portfolio, each ordered twice |
| `portfolio_refits` | none | Designs that come in once each as refits: afloat, to an outfitting berth, without a design phase or slipway time |
| `order_arrival_stretch` | 1 | Multiplies the arrival day of each order after the first five |
| `time_scale` | 4.7 | Calendar days per day of the catalogue's pace, 1 to 10: multiplies the work content, design time, supplier lead times, quoted periods and the spacing of generated orders. 1 is the game's pace |
| `slipways` | 2 | Slipway positions, 1 to 6. The layouts with a third position also set `"workshops": {"fabrication": 3}` |
| `environmental_inspections` | true | False drops the inspections, so that no case ends before every order is delivered (false in the study) |
| `ruleset` | `game` | `game`, or `simulation`, with a crew limit per hull, calibrated work content and calibrated prices (the study) |
| `hull_crew_per_metre` | none (0.54) | Workers per metre of hull length, 0.05 to 5, under the simulation rules |
| `crew_limit`, `work_factors` | true | False switches off the crew limit or the work-content factors, under the simulation rules |
| `rules` | `["fifo", "edd", "slack"]` | The dispatching rules to run, in order; `"spt"`, shortest processing time, is an exploratory fourth rule |
| `priority_order` | none | A list of order ids served first to last, in place of the rule's order |

## Commands for each result

Section numbers are those of the article. JSON outputs hold the numbers with their 95 % intervals.

### Decision support and robustness of the program (Section 6.1)

| Result | Command | Output | Time |
|---|---|---|---|
| Whole campaigns of a naive and a careful player | `scripted_player.py`, below | `games.jsonl`, `summary.json` | about 1 s per game |
| Delivery forecast at signing against delivery | `forecast_accuracy.py`, below | `contracts.csv`, `games.jsonl`, `summary.json` | 40 s on four cores |
| Staffing advice against what the next shift does | `advice_consistency.py`, below | the JSON file | 3 s |
| Random player actions, with save-and-load checks | `action_fuzz.py`, below | `issues.jsonl`, `summary.json` | seconds |
| Random clicks in the real interface | `interface_exploration.py`, below | one folder per run; `summarize_exploration.py` prints the tables | 7 min per run |

```sh
python experiments/scripted_player.py results/player --difficulties easy,normal,hard,expert --seeds 1-30
python experiments/scripted_player.py results/careful --difficulties easy,normal,hard,expert --seeds 1-30 --careful
python experiments/forecast_accuracy.py results/forecast --difficulties easy,normal,hard,expert --seeds 1-30
python experiments/advice_consistency.py --seeds 1-20 --days 45 --out results/advice.json
python experiments/action_fuzz.py results/fuzz --seeds 1,2 --difficulties normal,hard --days 220

python experiments/interface_exploration.py results/explore/a --seed 31 --difficulty normal --size 1280x720
python experiments/interface_exploration.py results/explore/b --seed 32 --difficulty easy --size 1024x640
python experiments/interface_exploration.py results/explore/c --seed 33 --difficulty hard --size 1920x1080
python experiments/interface_exploration.py results/explore/d --seed 34 --difficulty normal --size 1366x768 --assistant off
python experiments/summarize_exploration.py results/explore
```

The scripted player keeps at most two projects open for 200 days. The naive player signs the first contract that can start; the careful one signs only contracts forecast on time. The exploration draws offscreen (`p3headlessgl`, Linux with EGL) with the rules of [`layout_audit.py`](layout_audit.py); its layout counts depend on the fonts, here the DejaVu fonts of Ubuntu 24.04. Expected: 1,610 contracts in the forecast test, no contradiction in the advice test, no error in the last two.

### Expected behaviour, queueing theory and published values (Sections 6.3 and 6.5)

```sh
python experiments/model_checks.py results/model_checks --seeds 1-30 \
  --scenario experiments/scenarios/seasonal_scheduling.json
python experiments/queue_check.py results/queue_check --seeds 1-20 --gaps 46,56,70,93,139 \
  --scenario experiments/scenarios/seasonal_scheduling.json
python experiments/labour_shares.py results/labour_shares
python experiments/sector_costs.py results/sector_costs --results results --rule edd --berths 3
python experiments/weather_persistence.py results/weather_persistence
```

`model_checks.py` runs six tests whose result is known in advance (`results.json`; 4 minutes on two cores). `queue_check.py` sets the slipway queue against queueing approximations at five loads (`runs.csv`, `summary.json`; a few minutes on four cores); a run that runs out of cash is counted and left out, five of the 100 here. `labour_shares.py` compares the split of the work and the learning over a series with a European yard's (`designs.csv`, `summary.json`), and `sector_costs.py` compares the study's wages and cash with Eurostat statistics (`summary.json`; needs the seasonal study). `weather_persistence.py` compares spells of launch-holding wind with independent daily draws (`wind_persistence.csv`, `spells.csv`). These last three take about a second.

### Calibration and tests of durations and prices (Section 6.3)

The [protocol summary](calibration/PROTOCOL.md) describes the record selection, calibration and validation criteria. The [data catalogue](data/README.md) lists the sources.

```sh
python experiments/calibration/model_build_times.py results/build_times --seeds 1-5 --ruleset simulation
python experiments/calibration/score_group_e.py results/group_E
python experiments/calibration/score_group_f.py results/group_f
python experiments/calibration/score_group_g.py results/group_g --fetch
python experiments/calibration/baseline_durations.py results/baseline_durations.json
python experiments/calibration/throughput_g.py results/throughput_13.6.json --length 13.6 --material composite
python experiments/calibration/throughput_g.py results/throughput_19.json --length 19
python experiments/calibration/fit_work_content.py results/work_content_fit
python experiments/calibration/fit_prices.py fit results/price_fit
python experiments/calibration/fit_prices.py score results/price_fit
for season in spring summer autumn winter; do
  python src/mondego.py --experiment --runs 30 --seed 1 --ruleset game \
    --scenario experiments/scenarios/seasonal_scheduling.json \
    --start-season $season --output results/seasonal_scheduling_game/$season
done
python experiments/calibration/compare_rulesets.py results/seasonal_scheduling_game results/seasonal_scheduling results/rulesets.json
```

- `model_build_times.py` measures each design built alone (`build_times.csv`). Three scripts then work on such a file for the catalogue before calibration, which the repository does not include: `compare_open_data.py BUILD_TIMES.csv OUT` and `derive_calibration.py BUILD_TIMES.csv OUT` set it against the calibration records, and `validate.py BUILD_TIMES.csv OUT` scores the held-out records under the uncalibrated and the calibrated catalogue. The calibrated scores need only the current catalogue.
- `score_group_e.py`, `score_group_f.py` and `score_group_g.py` score the three further collections of build records: 77 builds of 13 to 53 m, commercial craft of 7 to 25 m, and public records of service craft. `verify_quotes.py` fetches the sources of new records and checks their quotes.
- `baseline_durations.py` compares the model with a regression on length. `throughput_g.py` gives the yard's yearly output of one design built in series.
- `fit_work_content.py` fits the work-content factors of the simulation rules (4 minutes on four cores) and `fit_prices.py` the price factors, with a test on held-out contract values.

### Weather, tide and waves against observations (Sections 6.2 and 7.6)

```sh
python experiments/calibration/station_check.py results/station_check.json
python experiments/tide_gauge_check.py results/tide_gauge_check
python experiments/figueira_gauge_check.py results/figueira_gauge.json
python experiments/tide_phase_check.py results/tide_phase_check
python experiments/calibration/nearshore_crossval.py results/nearshore_crossval.json
SEASONAL seasonal_metocean_tide_record
SEASONAL seasonal_deep_metocean_tide_record
SEASONAL seasonal_deep_short_metocean_tide_record
python experiments/tide_record_pairs.py results/tide_record_pairs.json \
  results/seasonal_metocean results/seasonal_metocean_tide_record \
  results/seasonal_deep_metocean results/seasonal_deep_metocean_tide_record \
  results/seasonal_deep_short_metocean results/seasonal_deep_short_metocean_tide_record
```

`station_check.py` compares CERRA with the Monte Real, Ovar and Coimbra stations. `tide_gauge_check.py` compares the model's tide with the Cascais gauge; with `--write-record FILE` it writes the hourly record that the three `_tide_record` scenarios read. `tide_record_pairs.py` pairs those with the same scenarios under the model's tide, which Sections 7.4 and 7.5 below run. `figueira_gauge_check.py` uses the port's own gauge, `tide_phase_check.py` a year of modelled sea level, and `nearshore_crossval.py` cross-validates the nearshore wave mapping by year. Each check takes seconds to a few minutes. `python experiments/calibration/station_data.py CACHE_DIR [POINT ...]` downloads the station and CERRA records again and rewrites `experiments/data/stations/`; no result needs it.

### Rules, berths and slipway (Section 7.2)

```sh
SEASONAL seasonal_scheduling
for name in seasonal_slipways3 seasonal_slipways3_fab2 seasonal_fab3 seasonal_one_station \
    seasonal_spt seasonal_decomp_none seasonal_decomp_crew seasonal_decomp_work; do SEASONAL $name; done
python experiments/paper_tables.py results
python experiments/variant_pairs.py results/slipway_pairs.json \
  results/seasonal_scheduling results/seasonal_slipways3_fab2 \
  results/seasonal_slipways3 results/seasonal_slipways3_fab2 \
  results/seasonal_scheduling results/seasonal_fab3
python experiments/censored_tardiness.py results/decomp.json results/seasonal_decomp_none \
  results/seasonal_decomp_crew results/seasonal_decomp_work results/seasonal_scheduling
python experiments/admission_search.py results/admission --seeds 1-30 --berths 3 \
  --evaluations 400 --scenario experiments/scenarios/seasonal_scheduling.json --start-season spring
```

`paper_tables.py` reads the scenario folders and writes `paper_tables.json` and `paper_tables.txt`: every number of Sections 7.2 to 7.5 and the deep hulls of Section 7.6, except those of the scripts named separately here. It skips folders that are missing. `variant_pairs.py` takes the third slipway position and its fabrication station apart. The `decomp` scenarios switch off the crew limit, the work-content factors or both. `admission_search.py` searches for the best admission order with perfect information (`results.csv`, `summary.json`; 8 minutes per replication, and seeds can be split over several runs).

### Sensitivity (Section 7.3)

```sh
python experiments/sensitivity_screening.py results/morris --trajectories 100 \
  --scenario experiments/scenarios/seasonal_scheduling.json --rule edd --berths 3
python experiments/sensitivity_screening.py results/morris_fifo --trajectories 100 \
  --scenario experiments/scenarios/seasonal_scheduling.json --rule fifo --berths 2
python experiments/sobol_indices.py results/sobol --samples 256 \
  --scenario experiments/scenarios/seasonal_scheduling.json --rule edd --berths 3
python experiments/sobol_stability.py results/sobol/results.csv results/sobol_stability.json --sizes 64 128 256
```

The Morris screening makes 900 runs (`runs.csv`, `effects.csv`, `summary.json`; 4 minutes on four cores) and the Sobol analysis 2,048 (`results.csv`, `indices.json`; about 10 minutes on four cores).

### Weather, order load and robustness (Section 7.4)

```sh
for name in seasonal_metocean seasonal_arrivals_x2 seasonal_arrivals_x3 seasonal_arrivals_x4 seasonal_arrivals_x5 \
    seasonal_weather_years seasonal_metocean_weather_years \
    seasonal_weather_holds seasonal_weather_pace seasonal_weather_none seasonal_weather_loss_x2 \
    seasonal_outdoor000 seasonal_outdoor025 seasonal_outdoor050 seasonal_outdoor075 \
    seasonal_metocean_wind40 seasonal_metocean_wind60 seasonal_shift_gusts seasonal_metocean_shift_gusts \
    seasonal_rotterdam seasonal_genoa seasonal_durations_x133 seasonal_mixed seasonal_mixed_metocean; do
  SEASONAL $name
done
python experiments/paper_tables.py results
python experiments/crane_wind_holds.py results/wind_holds --runs 30 --seed 1 \
  --scenario experiments/scenarios/seasonal_scheduling.json
python experiments/robustness_ensemble.py results/robustness --sets 200 \
  --scenario experiments/scenarios/seasonal_scheduling.json
```

`censored_tardiness.py OUT.json FOLDER ...` summarises the `outdoor` scenarios, which scale the weather's loss of production by the share of work done outdoors. `crane_wind_holds.py` counts the crane launches and engine lifts held by wind, by season (`holds.csv`, `summary.json`; 5 minutes on four cores). `robustness_ensemble.py` samples 200 parameter sets within the calibration's uncertainty (`runs.csv`, `sets.csv`, `summary.json`; 3,600 runs, 25 minutes on four cores).

### Sea-trial wave limits (Section 7.5)

```sh
SEASONAL seasonal_metocean_waves
SEASONAL seasonal_metocean_trial_ittc
SEASONAL seasonal_metocean_waves_hourly --opening-cash 1000000000
SEASONAL seasonal_metocean_waves_trial_ittc --opening-cash 1000000000
SEASONAL seasonal_metocean_waves_trial_ittc_hourly --opening-cash 1000000000
W=seasonal_metocean_waves
for name in ${W}_hourly_limit21 ${W}_hourly_limit18 ${W}_hourly_limit15 ${W}_hourly_limit12 ${W}_hourly_limit10 \
    ${W}_hourly_limit09 ${W}_hourly_limit075 ${W}_hourly_limit06 ${W}_hourly_limit06_long \
    ${W}_trial_ittc_long ${W}_trial_ittc_hourly_long ${W}_trial_ittc_hourly_long_nearshore; do SEASONAL $name; done
for i in 01 02 03 04 05 06 07 08 09 10; do SEASONAL ${W}_trial_ittc_hourly_perm$i; done
python experiments/censored_tardiness.py results/wave_limits.json results/${W}_hourly \
  results/${W}_hourly_limit{21,18,15,12,10,09,075,06,06_long} \
  results/${W}_trial_ittc{,_hourly,_long,_hourly_long,_hourly_long_nearshore}
python experiments/limit_permutations.py results/limit_permutations.json \
  results/${W}_trial_ittc_hourly_long results/${W}_trial_ittc_hourly_perm*
```

`limit21` to `limit06` are limits of 2.1 to 0.6 m for every vessel; `seasonal_metocean_waves_hourly` is the 2.4 m case. At 0.6 m and under the ITTC-derived limits some runs end before every order is delivered, and the `_long` scenarios carry them to the end. `censored_tardiness.py` counts the undelivered orders. The `_perm` scenarios shuffle the length-scaled limits among the designs. Pass `--opening-cash` as shown, because these runs would otherwise exhaust the registered cash; the other scenario files already set it.

### A third berth or a third slipway position (Section 7.5)

`capacity_layouts.py OUT.json LIMIT:TWO_POSITIONS:THREE_POSITIONS ...` reads pairs of result folders and compares the two additions and their interaction. Run the seasonal command for the scenarios named here first.

```sh
W=seasonal_metocean_waves_hourly
for limit in 24 12 10 09 075 06; do
  SEASONAL ${W}_limit${limit}_slipways3
  SEASONAL ${W}_limit${limit}_nearshore
  SEASONAL ${W}_limit${limit}_slipways3_nearshore
done
for limit in 24 09 075 06; do for wave in "" _nearshore; do
  SEASONAL ${W}_limit${limit}${wave}_x4
  SEASONAL ${W}_limit${limit}_slipways3${wave}_x4
done; done
R=results/$W
python experiments/capacity_layouts.py results/capacity_layouts.json 2.4:$R:${R}_limit24_slipways3 \
  1.2:${R}_limit12:${R}_limit12_slipways3 1.0:${R}_limit10:${R}_limit10_slipways3 \
  0.9:${R}_limit09:${R}_limit09_slipways3 0.75:${R}_limit075:${R}_limit075_slipways3 \
  0.6:${R}_limit06_long:${R}_limit06_slipways3
N=nearshore
python experiments/capacity_layouts.py results/nearshore_layouts.json \
  2.4:${R}_limit24_$N:${R}_limit24_slipways3_$N 1.2:${R}_limit12_$N:${R}_limit12_slipways3_$N \
  1.0:${R}_limit10_$N:${R}_limit10_slipways3_$N 0.9:${R}_limit09_$N:${R}_limit09_slipways3_$N \
  0.75:${R}_limit075_$N:${R}_limit075_slipways3_$N 0.6:${R}_limit06_$N:${R}_limit06_slipways3_$N
for wave in "" _nearshore; do
  python experiments/capacity_layouts.py results/capacity_layouts${wave}_x4.json \
    2.4:${R}_limit24${wave}_x4:${R}_limit24_slipways3${wave}_x4 0.9:${R}_limit09${wave}_x4:${R}_limit09_slipways3${wave}_x4 \
    0.75:${R}_limit075${wave}_x4:${R}_limit075_slipways3${wave}_x4 0.6:${R}_limit06${wave}_x4:${R}_limit06_slipways3${wave}_x4
done
```

The `_nearshore` scenarios use the wave record mapped onto a nearshore model, and the `_x4` scenarios spread the later orders fourfold, a lighter load. The mapping is rebuilt with

```sh
python experiments/calibration/nearshore_waves.py --from-files experiments/data/nearshore_api
python experiments/calibration/nearshore_waves.py --scenarios
python experiments/calibration/nearshore_folds.py
```

`nearshore_folds.py` fits it on two of the three years at a time and writes the twelve `_nearshore_fitYEAR_YEAR` scenarios. To repeat the comparison with those records:

```sh
for fit in fit2023_2024 fit2023_2025 fit2024_2025; do
  for limit in 06 075; do
    SEASONAL ${W}_limit${limit}_nearshore_$fit
    SEASONAL ${W}_limit${limit}_slipways3_nearshore_$fit
  done
  python experiments/capacity_layouts.py results/nearshore_fold_layouts_$fit.json \
    0.6:${R}_limit06_nearshore_$fit:${R}_limit06_slipways3_nearshore_$fit \
    0.75:${R}_limit075_nearshore_$fit:${R}_limit075_slipways3_nearshore_$fit
done
```

#### The yard's clock in runs that start in another season

The yard's clock keeps summer time on days 30 to 239 counted from the first day of a run, as the model's tide counts them. A run that starts in summer, autumn or winter therefore changes its clock on other dates than the calendar's, and reads the tide and the hours of the sea-trial window one hour early or late on those days. The scenario option `"summer_time": "calendar"` keeps summer time on the calendar's dates; the four `_calendar_clock` scenarios set it (protocol entry 64):

```sh
for name in ${W} ${W}_limit06_nearshore ${W}_limit06_slipways3_nearshore seasonal_deep_short_metocean; do
  SEASONAL ${name}_calendar_clock
done
python experiments/variant_pairs.py results/calendar_clock_pairs.json \
  $R ${R}_calendar_clock \
  results/seasonal_deep_short_metocean results/seasonal_deep_short_metocean_calendar_clock \
  ${R}_limit06_nearshore ${R}_limit06_nearshore_calendar_clock \
  ${R}_limit06_slipways3_nearshore ${R}_limit06_slipways3_nearshore_calendar_clock
python experiments/capacity_layouts.py results/calendar_clock_layouts.json \
  0.6:${R}_limit06_nearshore:${R}_limit06_slipways3_nearshore \
  0.6_calendar_clock:${R}_limit06_nearshore_calendar_clock:${R}_limit06_slipways3_nearshore_calendar_clock
```

The spring runs repeat exactly. Mean tardiness changes by at most 0.01 days per order at the reference limits and 0.04 with deep hulls on 6-hour shifts. At 0.6 m nearshore it changes by −0.2 ± 0.9 to −1.6 ± 1.5 days per order with two slipway positions and by −0.2 ± 0.8 to −1.5 ± 1.7 with three; a third berth then saves 11.6 ± 2.8 days per order instead of 12.5 ± 2.7, and the third position stays ahead of it by 46.8 ± 6.6 instead of 45.9 ± 6.4. The published runs keep the model's clock, which is the default.

#### Why the ranking turns: the load ratio

`capacity_ratio.py` divides the time a vessel holds a berth, its wait for a trial day included, by the time a hull holds a slipway position, each per position. The wait comes from the wave record alone. The script writes the scenario files of the runs that tested the ratio, with whole reanalysis years or at two stricter nearshore limits, and sets the measured differences beside the predicted signs.

```sh
python experiments/capacity_ratio.py --predict results/capacity_ratio_predicted.json
for name in $(python experiments/capacity_ratio.py --scenarios); do SEASONAL $name; done
python experiments/capacity_ratio.py --compare results/capacity_ratio.json results
python experiments/capacity_ratio.py --cost results/capacity_ratio_cost.json results
```

The comparison also reads the runs of the previous two sections, with the offshore run at 0.6 m from its `_long` folder. `--cost` gives what each limit adds to tardiness on whole years with three berths, and what the third berth saves there.

#### The ratio in other yards, with other trial windows and with the bar's frequencies

`ratio_generality.py` keeps the ratio and its two limits and asks whether they name the better addition in seven other yards (fewer workers, one position, a different share of the work afloat, smaller and larger hulls, and a yard that combines several changes), each under three sea-trial treatments, and in the study's yard with trial windows of 2 and 6 hours. Each yard's stays come from its own run at 2.4 m, which is made first; the predictions are then written and committed before any other run (entries 56 and 58). `bar_state.py` does the same for limits that close as often as the port's bar did (entry 59, below).

```sh
for name in $(python experiments/ratio_generality.py --scenarios | head -7); do SEASONAL $name; done
python experiments/ratio_generality.py --predict experiments/data/ratio_generality.json results
for name in $(python experiments/ratio_generality.py --scenarios | tail -n +8); do SEASONAL $name; done
python experiments/ratio_generality.py --compare results/ratio_generality.json results
```

`independent_recompute.py` recomputes sixteen of the paired differences of Section 7.5 from the `orders.csv` files with code that shares nothing with the other scripts (`python experiments/independent_recompute.py results`, standard library only). It also looks for missing seeds, missing seasons and duplicate rows. It is a second implementation by the same project, not an audit by a third party.

`review_sensitivity.py` (entries 61 and 62) runs two sensitivity checks of the capacity comparison with the ratio and its limits unchanged: the nearshore whole-year comparison at 0.5 and 0.6 m on the three records whose mapping is fitted to two of the three years 2023 to 2025, and the study's yard with a crew limit of 0.40 and 0.68 workers per metre under the three sea-trial treatments of entry 56. Its use follows `ratio_generality.py`: `--scenarios`, then the first two scenarios, `--predict`, the other scenarios and `--compare`. `sobol_seed_share.py` (entry 63) runs the first 16 base samples of the stored Sobol design with all 30 seeds and gives the variance over the seeds as a share of the design's variance (`python experiments/sobol_seed_share.py results/sobol/results.csv results/sobol_seed_share.json --scenario experiments/scenarios/seasonal_scheduling.json`). Results. With the mapping fitted to any two of the three years, C − B with two berths is −22.5 ± 9.3, −17.5 ± 8.8 and −16.6 ± 8.2 days per order at 0.6 m and +23.1 ± 12.1, +32.2 ± 9.8 and +28.6 ± 12.4 at 0.5 m; at 0.5 m the record fitted to 2023 and 2024 opens the same days as the reference record, so its run repeats the reference. With a crew limit of 0.40 and 0.68 workers per metre, C − B is −122.8 ± 5.2 and −39.3 ± 4.2 at 2.4 m offshore (−69.5 ± 4.1 with 0.54), −69.1 ± 8.4 and +6.4 ± 7.0 at 0.6 m nearshore on whole years (−16.6 ± 8.5), and +33.5 ± 18.1 and +85.3 ± 14.1 at 0.75 m offshore on whole years (+70.3 ± 14.4). All 14 predictions of the ratio in the two checks hold; they are reported beside the 57 and not added to them. The seeds give 14.6 % of the variance of the Sobol design (10 to 23 % at single points).

`statistics_checks.py` (entry 60) gives the median and maximum tardiness of a run's orders and the share delivered on time, the main contrasts on each half of the seeds, and the predicted comparisons read with Bonferroni intervals. It needs SciPy.

Results. In the seven other yards, 33 of the 42 comparisons carry a prediction: 30 hold, 1 fails and 2 are undecided (Wilson interval of the share that hold, 76.4 to 96.9 %). The failure is in the yard of small hulls at 0.75 m offshore with three berths (ratio 0.99, berth predicted, position ahead by 15.4 ± 9.9 days per order). The two undecided are in the two yards with larger hulls at ratios of 0.63 and 0.65, and they stay undecided with 60 seeds (`more_seeds.py`, −2.7 ± 7.6 and −3.3 ± 5.9 days per order; the second results folder holds the same scenarios run with `--runs 30 --seed 31`). In the open range the ranking turns at a ratio that differs between yards. With trial windows of 2 and 6 hours, all 5 predictions hold; with the limits by vessel length, all 4. With Bonferroni intervals, 52 of the 57 predictions of entries 55, 56, 58 and 59 still leave out zero (55 unadjusted).

### The port's bar and a channel shallower than the berths (Sections 6.2 and 7.6)

```sh
python experiments/bar_state.py --check experiments/data/bar_state.json
python experiments/bar_state.py --scenarios experiments/data/bar_state.json
python experiments/bar_state.py --predict experiments/data/bar_state.json
for name in bar_state_limits bar_state_limits_slipways3 bar_state_limits_years bar_state_limits_years_slipways3; do
  SEASONAL $name; done
cp experiments/data/bar_state.json results/bar_state.json   # --compare reads the predictions and adds the results
python experiments/bar_state.py --compare results/bar_state.json results
python experiments/channel_depth.py --query experiments/data/channel_depth_query.json
for name in $(python experiments/channel_depth.py --scenarios); do SEASONAL $name; done
python experiments/channel_depth.py --compare results/channel_depth.json results
python experiments/statistics_checks.py results/statistics_checks.json results \
  results/capacity_ratio.json results/ratio_generality.json results/bar_state.json
```

`statistics_checks.py` comes last because it reads the three comparison files written above.

`bar_state.py --check` sets the days on which the harbour master restricted or closed the bar from 2012 to mid-2016 (`data/figueira_bar_state_2012_2016.csv`, from a government report) beside the days without a sea-trial window in the wave records, and finds the limit that closes as often as each state of the bar. The scenarios give each design the limit of its length class. The model has no bar: these runs borrow how often it was restricted, not why.

`channel_depth.py` makes the way out of the port shallower than the berths by 0.25 to 1.0 m (`channel_shoaling_m`) and asks a sea trial to find water again when it returns (`trial_return_tide`), on shifts of 6, 8 and 10 hours. `--query` counts the days without a launch slot or a trial departure for each design without a simulation. These are parametric cases, not the bathymetry of the port. In the runs no shoaling raised tardiness by as much as one day per order (0.18 ± 0.06 days at 0.75 m, 0.76 to 0.79 ± 0.26 at 1.0 m), and C − B stayed at −69 to −73 days per order. The two 10-hour scenarios give no usable run: the 10-hour shift is the model's intensive shift, a strike begins that the experiment does not settle, and 21 of the 22 orders stay undelivered, so for that shift only the direct count stands.

### Tide windows and deep hulls (Section 7.6)

```sh
python experiments/tide_operability.py results/tide_operability --years 4
python experiments/tide_operability.py results/tide_operability_32min --years 4 --offset-minutes 32
for name in seasonal_deep seasonal_deep_metocean seasonal_deep_short seasonal_deep_short_metocean \
    seasonal_deep_afloat_short seasonal_deep_afloat_short_metocean; do SEASONAL $name; done
```

`tide_operability.py` gives the share of days without a launch or sea-trial slot by under-keel margin and shift (45 seconds); the second command moves the tide 32 minutes later. The deep-hull scenarios use drying berths, or in the `_afloat` pair berths one class deeper. `paper_tables.py` reads the first four, and the hours aground are in `runs.csv` and `orders.csv`.

### The saved campaign for the face-validity review

```sh
python experiments/review_save.py results/review/mondego.json
```

This plays a Normal Free Play campaign to the start of day 189, saves it, and writes a description to `mondego.summary.json`. To open it, copy it to `~/Mondego/mondego.json`, which replaces any manual save there, and choose **Load game**.

## The replay of one yard's order book

[`replay_yard.py`](calibration/replay_yard.py) runs the order book of a real builder (Y1 in the data) through the simulated yard and scores 15 hulls on the period from order announcement to delivery. Each hull is built as the nearest catalogue design. A run writes `hulls.csv` and `score.json` in 25 to 40 seconds on four cores. The protocol states agreement if the median ratio of simulated to reported period lies between 0.8 and 1.25 and the rank correlation is at least 0.5.

First, the registered set-up, the capacity runs and the split by announcement date:

```sh
RECORDS=experiments/data/yard_replay_Y.csv
replay() { python experiments/calibration/replay_yard.py "$1" Y1 "$2" --rule fifo --workers 4 "${@:3}"; }
replay $RECORDS results/replay_Y1                       # the game's rules
for W in 12 18 24 30; do for S in 2 3; do
  replay $RECORDS results/replay/w${W}_s${S} --ruleset simulation --slipways $S --yard-workers $W
done; done
python experiments/calibration/replay_capacity.py results/replay_capacity.json results/replay/w*_s*
python experiments/calibration/replay_periods.py results/replay_periods.json \
  results/replay/w18_s2 results/replay/w24_s2 results/replay/w30_s2
```

Then the specifications of the table below. The folder names matter, because `y1_table.py` reads them.

```sh
C=experiments/calibration
EVENTS=experiments/data/yard_replay_Y1_events.csv
EVENTS46=experiments/data/yard_replay_Y1_events_entry46.csv   # the dates as they stood at entries 46 and 47
SIM="--ruleset simulation"
D=results/replay_Y1_dates                               # dates re-checked in open sources
replay $RECORDS $D/reference $SIM
python $C/make_y1_events.py $RECORDS $D/reference/hulls.csv $D/base_events.csv
python $C/y1_event_runs.py $RECORDS $D/base_events.csv $EVENTS46 $D/csv
for RUN in earliest latest rechecked_earliest rechecked_latest; do
  replay $D/csv/yard_replay_Y_$RUN.csv $D/$RUN $SIM
done

P=results/replay_Y1_inprogress                          # hulls in the yard enter with their remaining work
replay $RECORDS $P/primary $SIM --in-progress remaining
replay $RECORDS $P/bound_left_out $SIM --in-progress left-out
for E in earliest latest; do
  replay $D/csv/yard_replay_Y_rechecked_$E.csv $P/rechecked_$E $SIM --in-progress remaining
done

B=results/replay_Y1_d48                                 # further sources, capacity, workforce and calendar
python $C/y1_event_runs.py $RECORDS $D/base_events.csv $EVENTS $B/csv_without_025 Y1-025
python $C/y1_event_runs.py $RECORDS $D/base_events.csv $EVENTS $B/csv_with_025
SIM="--ruleset simulation --in-progress remaining"
FULL="$SIM --refits experiments/data/yard_replay_Y1_refits.csv"
PROFILE="--workforce-profile experiments/data/yard_replay_Y1_workforce_osha.csv"
HOURS="--slipways 4 $PROFILE --workforce-measure hours"
for E in earliest latest; do
  R=$B/csv_with_025/yard_replay_Y_rechecked_$E.csv
  replay $B/csv_without_025/yard_replay_Y_rechecked_$E.csv $B/step1_$E $SIM
  replay $R $B/step2_$E $SIM
  replay $R $B/step3_$E $FULL
  replay $R $B/d49_pos4_$E $FULL --slipways 4
  replay $R $B/d49_pos4_w30_$E $FULL --slipways 4 --yard-workers 30
  replay $R $B/d54_d50_hours_pos4_$E $FULL $HOURS
  replay $R $B/d54_d50_employees_pos4_$E $FULL --slipways 4 $PROFILE --workforce-measure employees
  replay $R $B/d54_d50_hours_pos2_$E $FULL $PROFILE --workforce-measure hours
  replay $R $B/d51_a_week5_pos4_$E $FULL --slipways 4 --work-week 5
  replay $R $B/d54_d51_b_week5_hours_pos4_$E $FULL $HOURS --work-week 5
  replay $R $B/d54_d51_c_week5_keep_hours_pos4_$E $FULL $HOURS --work-week 5 --keep-work-content
  replay $R $B/d54_d51_d_share_hours_pos4_$E $FULL $HOURS \
    --production-share experiments/data/us_naics336611_production_share.csv
  replay $R $B/d54_d52_c1_hold2019_$E $FULL $HOURS --workforce-from 2019
  replay $R $B/d54_d52_c2_from2019_$E $FULL $HOURS --workforce-from 2019 --workforce-from-mode renormalise
  replay $R $B/d54_d52_d_closure0321_$E $FULL $HOURS --closure 2020-03-21:2020-04-03
  replay $R $B/d54_d52_d_closure0331_$E $FULL $HOURS --closure 2020-03-31:2020-04-13
  replay $R $B/d54_d53_closure0321_keep_$E $FULL $HOURS --closure 2020-03-21:2020-04-03 --closure-keep-work
  replay $R $B/d54_d53_closure0331_keep_$E $FULL $HOURS --closure 2020-03-31:2020-04-13 --closure-keep-work
done
python $C/y1_table.py $B                                # y1_replay_table.csv and .json
```

`y1_event_summary.py OUT.json NAME=RUN_DIR ...` and `y1_robustness.py OUT.json NAME=RUN_DIR ... --hulls ID,ID,...` give the measures and the leave-one-out results of any set of these folders. The scored hulls are Y1-015 to Y1-024 and Y1-026 to Y1-030.

Every specification, in 30 replications of the 15 hulls. Two values are for every date at its first and at its last possible day. Brackets are 95 % bootstrap intervals, MAE and RMSE are in days, "Within 1.5" is the share of hulls within a factor 1.5, and "LOO" counts, of the 15 sets that leave one hull out, those that meet the agreement. "No." is the protocol entry. The rows from 46 on are exploratory.

| Specification | No. | Median ratio | Within 1.5 | Spearman | MAE | RMSE | LOO | Agreement |
|---|---|---|---|---|---|---|---|---|
| Simulation rules, registered set-up: 18 workers, two positions | 10, 18 | 3.00 (1.58–4.49) | 20 % | −0.45 (−0.82 to 0.08) | 992 | 1,070 | 0 | not met |
| Dates re-checked in open sources | 46 | 2.83 (1.49–4.23) / 2.95 (1.56–4.41) | 27 % / 13 % | −0.39 (−0.81 to 0.18) / −0.45 (−0.85 to 0.11) | 921 / 976 | 999 / 1,055 | 0 / 0 | not met |
| Hulls in the yard enter with their remaining work | 47 | 1.23 (0.52–1.43) | 40 % | −0.35 (−0.77 to 0.22) | 326 | 360 | 0 | not met |
| The same, re-checked dates | 47 | 1.11 (0.46–1.47) / 1.19 (0.52–1.45) | 33 % / 40 % | −0.30 (−0.75 to 0.28) / −0.33 (−0.79 to 0.25) | 326 / 325 | 366 / 361 | 0 / 0 | not met |
| Builder’s own order and delivery dates | 48 | 1.08 (0.45–1.58) / 1.15 (0.48–1.51) | 27 % / 33 % | −0.36 (−0.78 to 0.20) / −0.37 (−0.81 to 0.20) | 334 / 329 | 379 / 370 | 0 / 0 | not met |
| Plus the crew transfer vessel | 48 | 1.08 (0.65–1.58) / 1.15 (0.71–1.51) | 33 % / 60 % | −0.01 (−0.50 to 0.48) / −0.06 (−0.54 to 0.45) | 272 / 267 | 311 / 308 | 0 / 0 | not met |
| Plus four refits | 48 | 1.20 (0.74–1.65) / 1.25 (0.82–1.58) | 53 % / 53 % | 0.16 (−0.38 to 0.61) / 0.22 (−0.31 to 0.64) | 257 / 253 | 290 / 292 | 0 / 0 | not met |
| Four building positions, 18 workers | 49 | 1.25 (0.88–2.03) / 1.43 (0.96–1.92) | 47 % / 53 % | 0.44 (−0.13 to 0.81) / 0.45 (−0.15 to 0.82) | 256 / 275 | 309 / 339 | 3 / 0 | not met |
| Four positions, 30 workers | 49 | 0.42 (0.31–0.75) / 0.42 (0.30–0.70) | 40 % / 33 % | 0.55 (0.01 to 0.89) / 0.45 (−0.13 to 0.83) | 351 / 363 | 446 / 453 | 0 / 0 | not met |
| Workforce following the yearly hours | 50 | 1.14 (0.74–1.56) / 1.23 (0.83–1.65) | 53 % / 60 % | 0.52 (0.02 to 0.80) / 0.54 (0.05 to 0.83) | 213 / 215 | 242 / 249 | 9 / 6 | met at both ends |
| Workforce following the yearly employees | 50 | 1.06 (0.75–1.50) / 1.17 (0.83–1.68) | 60 % / 60 % | 0.64 (0.17 to 0.88) / 0.52 (−0.01 to 0.86) | 195 / 204 | 227 / 235 | 15 / 7 | met at both ends |
| Yearly hours, two positions | 50 | 1.09 (0.84–1.49) / 1.33 (0.96–1.49) | 60 % / 67 % | 0.64 (0.19 to 0.93) / 0.65 (0.18 to 0.95) | 190 / 190 | 227 / 237 | 15 / 8 | first day only |
| Five-day week, 18 workers | 51 | 1.26 (0.90–2.03) / 1.44 (0.98–1.92) | 47 % / 53 % | 0.42 (−0.14 to 0.80) / 0.45 (−0.14 to 0.80) | 253 / 275 | 309 / 342 | 3 / 0 | not met |
| Five-day week, yearly hours | 51 | 1.18 (0.76–1.56) / 1.29 (0.85–1.64) | 53 % / 60 % | 0.54 (0.04 to 0.82) / 0.54 (0.03 to 0.83) | 217 / 223 | 246 / 260 | 11 / 4 | first day only |
| Check: five-day week with the work unchanged | 51 | 3.02 (1.57–4.16) / 3.05 (1.59–4.78) | 13 % / 7 % | 0.04 (−0.51 to 0.54) / −0.16 (−0.63 to 0.38) | 939 / 999 | 1,019 / 1,078 | 0 / 0 | not met |
| Yearly hours × national production share | 51 | 1.10 (0.74–1.53) / 1.19 (0.80–1.59) | 47 % / 53 % | 0.57 (0.12 to 0.83) / 0.51 (0.01 to 0.82) | 210 / 213 | 242 / 245 | 13 / 7 | met at both ends |
| 2017–2018 at the 2019 workforce | 52 | 1.89 (1.26–2.60) / 2.07 (1.37–2.90) | 47 % / 47 % | 0.55 (0.09 to 0.86) / 0.53 (−0.01 to 0.83) | 412 / 486 | 467 / 540 | 0 / 0 | not met |
| Profile from the 2019–2025 records alone | 52 | 0.92 (0.67–1.46) / 1.08 (0.76–1.62) | 53 % / 53 % | 0.31 (−0.29 to 0.71) / 0.33 (−0.23 to 0.73) | 255 / 256 | 285 / 287 | 0 / 0 | not met |
| Two-week closure from 21 March 2020 | 52 | 1.15 (0.76–1.61) / 1.29 (0.84–1.72) | 53 % / 60 % | 0.54 (0.06 to 0.81) / 0.54 (0.03 to 0.83) | 221 / 222 | 251 / 257 | 11 / 5 | first day only |
| Two-week closure from 31 March 2020 | 52 | 1.15 (0.76–1.60) / 1.30 (0.85–1.72) | 53 % / 60 % | 0.54 (0.06 to 0.81) / 0.54 (0.03 to 0.83) | 219 / 222 | 248 / 257 | 11 / 5 | first day only |
| Closure from 21 March, the year’s work kept | 53 | 1.15 (0.76–1.60) / 1.28 (0.85–1.73) | 53 % / 60 % | 0.53 (0.04 to 0.81) / 0.49 (−0.01 to 0.80) | 220 / 227 | 249 / 264 | 12 / 3 | first day only |
| Closure from 31 March, the year’s work kept | 53 | 1.15 (0.76–1.60) / 1.29 (0.85–1.72) | 53 % / 60 % | 0.53 (0.04 to 0.81) / 0.49 (−0.02 to 0.79) | 220 / 227 | 249 / 264 | 12 / 3 | first day only |

## Protocol entries

The numbers below refer to the [method index](calibration/PROTOCOL.md#method-index). Analyses specified after related results had been seen are exploratory.

| Section | Test or result | Script or scenarios | Entries |
|---|---|---|---|
| 6.3 | CERRA against the Monte Real, Ovar and Coimbra stations | `station_check.py` | 28, 31 |
| 6.3 | Calibration to open build records and its held-out test | `derive_calibration.py`, `validate.py` | 1 to 6 |
| 6.3 | 77 further builds of 13 to 53 m | `score_group_e.py` | 7 to 9 |
| 6.3 | Commercial craft of 7 to 25 m | `score_group_f.py` | 29 |
| 6.3 | Public records of service craft | `score_group_g.py`, `throughput_g.py` | 39 |
| 6.3 | Length regression as a reference predictor | `baseline_durations.py` | 42, 43 |
| 6.3 | Published labour figures; dates of public contracts | `labour_L.csv`, `public_contracts_T.csv` | 15, 16 |
| 6.3 | Crew limit of 0.54 workers per metre of length | `compare_rulesets.py` | 17 |
| 6.3 | Work-content factors | `fit_work_content.py` | 18 |
| 6.3 | Price factors | `fit_prices.py` | 20 |
| 6.3 | Replay of a real builder's order book | `replay_yard.py` | 10 to 14 |
| 6.3 | Replay by workers and slipway positions; split by announcement date (exploratory) | `replay_capacity.py`, `replay_periods.py` | 24, 33 |
| 6.3 | Replay with re-checked dates, remaining work, further sources, four positions, yearly workforce, five-day week, closure (exploratory) | `y1_table.py` | 46 to 53 |
| 6.3 | Crew allocation in replays with annual workforce changes (exploratory) | `replay_yard.py` | 54 |
| 6.3 | Cascais gauge; measured tide in the model; the port's gauge | `tide_gauge_check.py`, `tide_record_pairs.py`, `figueira_gauge_check.py` | 30, 32, 42 |
| 7 | Opening cash of the scheduling runs | `--opening-cash` | 19, 20, 25, 38 |
| 7.2 | Crew limit and work content taken apart | `seasonal_decomp_*` | 22 |
| 7.2 | Shortest processing time (exploratory) | `seasonal_spt` | 23 |
| 7.2 | Third slipway position and its fabrication station | `variant_pairs.py` | 37 |
| 7.3 | Stability of the Sobol indices | `sobol_stability.py` | 38 |
| 7.4 | Order load | `seasonal_arrivals_x*` | 21 |
| 7.4 | Share of outdoor work | `seasonal_outdoor*` | 26 |
| 7.5 | One sea-trial limit for every vessel | `*_limit*` | 25, 34, 36 |
| 7.5 | ITTC-derived limits to completion; shuffled among the designs | `*_ittc_*long`, `limit_permutations.py` | 35, 38 |
| 7.5 | A third berth against a third slipway position | `capacity_layouts.py` | 40 |
| 7.5 | Interaction of the two (exploratory) | `capacity_layouts.py` | 44 |
| 7.5 | Nearshore waves: mapping, cross-validation, other fitting years | `nearshore_waves.py`, `nearshore_crossval.py`, `nearshore_folds.py` | 41, 42, 43 |
| 7.5 | The layouts at a lighter load | `*_x4` | 45 |
| 7.5 | Berth-to-slipway load ratio, whole reanalysis years, nearshore limits of 0.5 and 0.45 m | `capacity_ratio.py` | 55 |
| 7.5 | The ratio in seven other yards and with trial windows of 2 and 6 hours | `ratio_generality.py` | 56, 58 |
| 6.2, 7.5 | The port's record of its bar against the wave records; limits with its frequencies | `bar_state.py` | 59 |
| 7 | Median, maximum and on-time share; halves of the seeds; Bonferroni intervals | `statistics_checks.py` | 60 |
| 7.5 | Nearshore mapping fitted to two of three years; crew limit of 0.40 and 0.68 workers per metre | `review_sensitivity.py` | 61, 62 |
| 7.3 | The seeds' share of the variance in the Sobol design | `sobol_seed_share.py` | 63 |
| 7.6 | A channel shallower than the berths, the trial's return, shift length | `channel_depth.py` | 57 |
| 7.6 | Deep hulls at berths built for 2.0 m (exploratory) | `seasonal_deep*` | 27 |
| 7.6 | Tide moved 32 minutes later | `tide_operability.py` | 43 |
| 7.5, S3.3 | Model-year and calendar-based summer time | `variant_pairs.py`, `capacity_layouts.py` | 64 |

## Data sources and licences

[`data/README.md`](data/README.md) lists every file with its source, coverage and use. In short:

| Data | Source | Licence |
|---|---|---|
| Wind, rain and gusts, Figueira da Foz, Rotterdam, Genoa and the station cells | CERRA (Copernicus Climate Change Service), through Open-Meteo | CC BY 4.0 |
| Offshore waves, 1991–2020 | ERA5-Ocean (ECMWF, Copernicus), through Open-Meteo | CC BY 4.0 |
| Nearshore waves and modelled sea level | DWD EWAM, Météo-France and ECMWF models, through Open-Meteo | CC BY 4.0 |
| Wind and rain stations | NOAA Integrated Surface Database and GHCN-Daily | public domain |
| Cascais tide gauge | University of Hawaii Sea Level Center | see `data/README.md` |
| State of the bar of the port, by month, 2012 to mid-2016 | Report of a Portuguese government working group (2016), Annex I | facts transcribed from a public report; see `data/README.md` |
| Figueira da Foz tide gauge | Instituto Hidrográfico, Portugal | CC BY-NC 4.0, not covered by the software's licence |
| Shipbuilding statistics, price indices and exchange rates | Eurostat | see `data/README.md` |
| Build records, contracts, order books, prices and labour figures | Facts from the public sources cited in each row, with a short quote | see `data/README.md` |

## Writing a new experiment

- Load the game with `common.load_game(args.game)`, so that the script can measure a release build as well as the source tree.
- Take every random choice from a seeded generator, with the seed on the command line.
- Write the raw results and a `summary.json` that records the version (`common.game_version`) and the options.
- Call the public `Game` methods that a player's clicks call. A script that reads internal state should say so in a comment, as `advice_consistency.py` does.
