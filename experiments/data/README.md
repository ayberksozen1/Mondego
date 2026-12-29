# Data for the sensitivity experiments

These records are inputs to experiments only. The game itself reads the Figueira da Foz weather record in
`src/assets/settings/figueira_weather.csv` and draws its offshore sea from the synthetic sampler in
`src/yard_sim/weather.py`.

| File | Content | Used by |
|---|---|---|
| `cascais_sea_level_1991_2005.csv.gz` | Hourly sea level (`sea_level_m`, m above the gauge's zero; empty where missing) of the Cascais tide gauge, University of Hawaii Sea Level Center station 209, research-quality file `h209a.csv`, with the time in GMT (`time_gmt`), 1991-01-01 00:00 to 2005-12-31 23:00, 131,496 hours, 13,216 missing, gzip-compressed | `tide_gauge_check.py` |
| `stations/montereal_isd_hourly.csv.gz` | Monte Real (USAF 085400, 39.83 N, 8.89 W) hourly reports of the NOAA Integrated Surface Database, 1999-2020: the mean wind speed of the reports within 10 minutes of each UTC hour (m/s), the highest reported gust of the hour (m/s, empty when none) and whether fog (present weather 41-49) was reported, as `calibration/station_data.py` derives them | `calibration/station_check.py` |
| `stations/ghcn_coimbra_prcp.csv`, `stations/ghcn_cernache_prcp.csv` | Daily precipitation (mm) of GHCN-Daily stations PO000008549 (Coimbra, 1991-2010) and POM00008548 (Coimbra/Cernache, 1996-2020), values without a quality flag | `calibration/station_check.py` |
| `stations/cerra_montereal_hourly.csv.gz`, `stations/cerra_yard_hourly.csv.gz` | Hourly 10 m wind speed and gust (m/s) of the CERRA reanalysis at the cells of Monte Real (39.816 N, 8.892 W) and of the yard (40.171 N, 8.867 W), GMT, 1999-2020, from the Open-Meteo archive service | `calibration/station_check.py` |
| `stations/ovar_isd_hourly.csv.gz` | Ovar (LPOV, USAF 085581, 40.92 N, 8.65 W, about 3 km from the coast) hourly reports of the NOAA Integrated Surface Database, 2004-2020 (from 25 May 2004), in the same form as Monte Real's | `calibration/station_check.py` |
| `stations/cerra_ovar_hourly.csv.gz` | Hourly 10 m wind speed and gust (m/s) of the CERRA reanalysis at Ovar's cell (40.913 N, 8.629 W), GMT, 2004-2020, from the Open-Meteo archive service | `calibration/station_check.py` |
| `stations/cerra_coimbra_daily_rain.csv`, `stations/cerra_cernache_daily_rain.csv`, `stations/cerra_yard_daily_rain.csv` | Daily CERRA precipitation (mm, GMT days) at the two Coimbra stations' cells and the yard's, 1991-2020, from the Open-Meteo archive service | `calibration/station_check.py` |
| `figueira_waves.csv` | Daily maximum significant wave height (`hs_max_m`, m) and daily maximum mean wave period (`period_max_s`, s; not the peak period) of the ERA5-Ocean wave reanalysis at its 0.5° grid point 40.0 N, 9.0 W (requested 40.15 N, 9.00 W), off Figueira da Foz, 1991-01-01 to 2020-12-31, 10,958 days, none missing | `scenarios/seasonal_metocean_waves.json` (scenario option `wave_record`) |
| `figueira_waves_hourly.csv.gz` | Hourly significant wave height (`hs_m`, m) and mean wave period (`period_s`, s) of the same ERA5-Ocean grid point, 40.0 N, 9.0 W, with the time in GMT (`time_gmt`), 1991-01-01 00:00 to 2020-12-31 23:00, 262,992 hours, none missing, gzip-compressed. Each date's highest hour equals `hs_max_m` of `figueira_waves.csv` on all 10,958 dates | `scenarios/seasonal_metocean_waves_hourly.json` and `scenarios/seasonal_metocean_waves_trial_ittc_hourly.json` (option `wave_record_hourly`) |
| `rotterdam_weather.csv` | Daily CERRA weather at the Port of Rotterdam (requested 51.95 N, 4.05 E; returned grid cell 51.914 N, 4.071 E), 1991-2020, 10,958 days, none missing | `scenarios/seasonal_rotterdam.json` (option `weather_record`) |
| `genoa_weather.csv` | Daily CERRA weather at the Port of Genoa (requested 44.40 N, 8.92 E; returned grid cell 44.416 N, 8.896 E), 1991-2020, 10,958 days, none missing | `scenarios/seasonal_genoa.json` (option `weather_record`) |
| `figueira_gusts_hourly.csv.gz` | Hourly 10 m wind gust (`gust_kmh`, km/h; the maximum of the preceding hour) of the CERRA reanalysis at the grid cell of `figueira_weather.csv` (40.171 N, 8.867 W; requested 40.15 N, 8.86 W), local time Europe/Lisbon (`time_local`), 1991-01-01 00:00 to 2020-12-31 23:00, 262,992 hours, none missing, gzip-compressed. Each date's highest hour equals `gust_kmh` of `figueira_weather.csv` on all its 10,957 dates | source of `figueira_weather_shift_gusts.csv` |
| `figueira_weather_shift_gusts.csv` | `figueira_weather.csv` with each day's `gust_kmh` replaced by the highest hourly gust of the hours ending 09:00 to 16:00 local time, the 8-hour shift from 08:00; every other column unchanged, 10,957 days. With the game's limits of 50 and 75 km/h, 977 days have strong wind and 52 a storm, against 1,371 and 99 by the 24-hour maximum | `scenarios/seasonal_shift_gusts.json` and `scenarios/seasonal_metocean_shift_gusts.json` (option `weather_record`) |
| `figueira_sea_level_2025.csv` | Hourly modelled sea level (`sea_level_m`, m, relative to mean sea level) of the Open-Meteo Marine Weather API at its grid cell 40.125 N, 8.875 W (requested 40.15 N, 8.90 W), off Figueira da Foz, 2025-01-01 00:00 to 2025-12-31 23:00 GMT, 8,760 hours, 264 missing (29 January to 8 February, left blank) | `tide_phase_check.py` |
| `eurostat_shipbuilding.csv` | Eurostat structural business statistics, dataset `sbs_ovw_act`, for Portugal (`PT`) and the EU (`EU27_2020`), building of ships and floating structures (NACE `C3011`) and of pleasure and sporting boats (`C3012`), 2021-2023: employee benefits expense per hour worked (€), employee benefits expense and value of output (million €), gross operating rate (%), enterprises and persons employed per enterprise; 67 values, 5 not published | `sector_costs.py` |
| `open_build_records.csv` | Dated build records of 137 new builds of 8.8 to 55 m delivered 2006-2026 (contract, construction start, launch and delivery dates, length, hull material, contract value), each with its sources and verbatim quotes; split by a hash of the record id into calibration and validation (`calibration/PROTOCOL.md`) | `calibration/compare_open_data.py`, `derive_calibration.py`, `validate.py` |
| `open_build_records_E.csv` | A second collection of 77 build records (group E), test records only, with the same columns plus `operator` (government or commercial) and `class_in_first_collection` | `calibration/score_group_e.py` |
| `open_build_records_F.csv` | A third collection of 12 build records, commercial craft of 7 to 25 m (group F), with the same columns as group E | `calibration/score_group_f.py` |
| `public_yard_data_G.json`, `public_yard_data_G_check.csv`, `public_yard_data_G_archive_check.csv`, `public_yard_data_G_provenance.json` | Public records of service craft compiled by the author (group G), each value's check against its source and against Internet Archive snapshots, and the checksums of the annual reports used | `calibration/score_group_g.py` |
| `yard_replay_Y.csv` | The order books of three builders (Y1 to Y3) from 2016 to 2026 (group Y), one row per hull, with the build-record columns plus the builder's hull number, the contractual delivery date, the dates the order and the delivery were first announced (`contract_announced_on`, `delivery_reported_on`) and `in_earlier_collection` | `calibration/replay_yard.py` |
| `yard_replay_Y1_events.csv` | Each event of each Y1 hull in the replay window, with its first and last possible date, precision, source and quote | `calibration/y1_event_runs.py` |
| `yard_replay_Y1_events_entry46.csv` | The same file as it stood at entries 46 and 47 of the protocol, before the author's further sources of entry 48; the replays of those two entries read it | `calibration/y1_event_runs.py` |
| `yard_replay_Y1_refits.csv` | Four refits the builder reported | `calibration/replay_yard.py --refits` |
| `yard_replay_Y1_workforce_osha.csv` | The builder's yearly employees and hours worked, 2016-2025, from the OSHA Form 300A summaries, with each source file's checksum | `calibration/replay_yard.py --workforce-profile` |
| `yard_replay_Y1_shift_postings.csv` | Eleven of the builder's job postings, 2017-2023, with their stated shifts and hours | evidence for the five-day week of the replay |
| `us_naics336611_production_share.csv` | Production workers' share of employees in US ship building and repairing (NAICS 336611), Census Bureau, through FRED | `calibration/replay_yard.py --production-share` |
| `ted_award_notices_T.json` | The 127 EU award notices for ships and boats (TED search API, eForms) with a winner and a contract concluded by 30 June 2024: buyer, winner, contract conclusion dates, lot title and description in the original language, quantity and value | `public_contracts_T.csv` (group T, protocol entry 16) |
| `nearshore_api/*.json.gz` | The Open-Meteo Marine Weather API's answers for 2023-2025 hourly significant wave height at the cell nearest to 40.15 N, 8.93 W of DWD EWAM, Meteo-France MFWAM and ECMWF WAM, and of ERA5-Ocean at 40.0 N, 9.0 W, identified by their grid cells (SHA-256 in `figueira_waves_hourly_nearshore.json`) | `calibration/nearshore_waves.py`, `calibration/nearshore_crossval.py` |
| `figueira_waves_hourly_nearshore.csv.gz`, `figueira_waves_hourly_nearshore.json` | The 1991-2020 hourly ERA5-Ocean record mapped season by season onto EWAM's heights 3 km off the port entrance, and the mapping's percentiles and input checksums | `_nearshore` scenarios |
| `figueira_waves_hourly_nearshore_fit2023_2024.csv.gz`, `figueira_waves_hourly_nearshore_fit2023_2025.csv.gz`, `figueira_waves_hourly_nearshore_fit2024_2025.csv.gz`, `figueira_waves_hourly_nearshore_folds.json` | The same record with the mapping fitted on two of the three years, and each fit's percentiles | `_nearshore_fit` scenarios; written by `calibration/nearshore_folds.py` |
| `cascais_tide_record.csv.gz` | The Cascais record in the form of the option `tide_record`: hourly level (`level_m`, m above the model's chart datum), with missing hours filled by the year's nine-constituent prediction (`filled` = 1) and each year's mean set to the model's | `_tide_record` scenarios; written by `tide_gauge_check.py --write-record` |
| `figueira_gauge_896-296/` | Unmodified CoverageJSON (gzip) of the Instituto Hidrografico tide gauge Figueira da Foz - C (896-296), five-minute L2 sea level relative to the Portuguese chart datum, 3-15 December 2026; CC BY-NC 4.0, see the folder's `LICENSE.md` (not covered by the software's MIT License) | `figueira_gauge_check.py` |
| `figueira_bar_state_2012_2016.csv` | Days of each month, 1 January 2012 to 14 July 2016, on which the bar of the Port of Figueira da Foz was restricted for vessels under 11 m, restricted for vessels under 35 m, closed, or open: transcribed from Annex I (Tables 1 to 5) of the report of the working group "Segurança e Navegabilidade da Barra do Porto da Figueira da Foz" (Despacho da Ministra do Mar n.º 5489/2016; October 2016), published on portugal.gov.pt (read 22 December 2026). Facts from a public report; the file's header gives the address and the two inconsistencies of the printed tables | `bar_state.py` (entry 59) |
| `bar_state.json` | Output of `bar_state.py --check` and `--predict`: the limits at which the wave records close as often as each state of the bar, the monthly correlations, each design's limit and the predictions of entry 59, written before the runs | `bar_state.py --scenarios`, `--compare` |
| `ratio_generality.json` | The predictions of entries 56 and 58, written and committed before the runs they concern: each yard's stays, the wait, the ratio and the predicted addition | `ratio_generality.py --compare` |
| `channel_depth_query.json` | Output of `channel_depth.py --query`: for each design, shoaling, shift and return check, the share of the days of four model years without a launch slot and without a sea-trial departure (entry 57) | Supplementary material |
| `public_contracts_T_notices.csv` | The classification of those 127 notices (kept as a contract for new vessels of 7 to 55 m or not, with the reason) | `public_contracts_T.csv` |
| `public_contracts_T.csv` | Group T: one row per vessel of the 36 kept contracts (74 vessels), with the TED contract date, length, type and the delivery date or delivery report found in the trade press | `calibration/PROTOCOL.md`, entry 16 |
| `open_engineering/labour_L.csv` | Group L: 59 published labour figures (person-hours per vessel, crew on one hull, yard workforce and output, hours per unit), each with a verbatim quote | `calibration/PROTOCOL.md`, entry 15 |
| `open_engineering/prices.csv`, `open_engineering/weights.csv`, `open_engineering/manhours.csv`, `open_engineering/material_prices.csv` | Published contract values, vessel weights, person-hours and material prices, each with its source and a quote | `calibration/derive_calibration.py` and `fit_prices.py` (prices and weights); the others are kept as collected |

The two weather records have the columns and units of `figueira_weather.csv`: daily maximum temperature (°C),
precipitation (mm), mean cloud cover (%), maximum 10 m gust (km/h) and snowfall (cm). Only the daily weather
moves to the other port; fog, port snow and the tide stay those of Figueira da Foz.

## Sources and licence

The weather, wave and sea-level records were retrieved from Open-Meteo (Zippenfenig, 2023) and converted to CSV,
with the columns renamed; no value was changed, except in `figueira_weather_shift_gusts.csv`, which is derived from
the hourly gusts as the table describes.

- Waves: the ERA5-Ocean wave reanalysis of ECMWF and the Copernicus Climate Change Service (hourly, 0.5° grid,
  1940 to present; Copernicus Climate Change Service, 2018), retrieved through the Open-Meteo Marine Weather API, whose
  other marine models start in 2021 or later, so that the default model returns ERA5-Ocean for 1991-2020. Daily
  variables `wave_height_max` (the day's highest hourly significant wave height, not the highest single wave) and
  `wave_period_max` (the day's highest hourly mean wave period), time zone Europe/Lisbon.
  `https://marine-api.open-meteo.com/v1/marine?latitude=40.15&longitude=-9.0&start_date=1991-01-01&end_date=2020-12-31&daily=wave_height_max,wave_period_max,swell_wave_height_max&timezone=Europe%2FLisbon`
  The request also asked for `swell_wave_height_max`, which ERA5-Ocean does not provide through the API. The grid
  point lies at sea about 20 km south-west of the harbour mouth; at 0.5° the grid stands for the regional offshore
  wave climate and resolves no coastal shelter, so it describes neither the harbour nor its bar.
- Hourly waves: the same reanalysis and grid point, hourly variables `wave_height` and `wave_period`, with the model
  named explicitly (without `models=era5_ocean` the API now returns a finer model that has no data before 2021). The
  response came in GMT (UTC offset 0); three ten-year requests were joined and the columns renamed.
  `https://marine-api.open-meteo.com/v1/marine?latitude=40.15&longitude=-9.0&hourly=wave_height,wave_period&models=era5_ocean&start_date=1991-01-01&end_date=2000-12-31&timezone=Europe%2FLisbon&format=csv`
  and the same for 2001-2010 and 2011-2020. Offshore at this grid point the significant wave height averages 1.86 m;
  it stays under 0.9 m through a 4-hour window of an 8-hour shift on 7.6 % of days, and under 0.55 m on 0.3 %.
- Hourly gusts: Open-Meteo Historical Weather API, CERRA model, hourly variable `wind_gusts_10m`, time zone
  Europe/Lisbon, in six five-year requests that were joined and the columns renamed:
  `https://archive-api.open-meteo.com/v1/archive?latitude=40.15&longitude=-8.86&start_date=1991-01-01&end_date=1995-12-31&hourly=wind_gusts_10m&models=cerra&timezone=Europe%2FLisbon&format=csv`
  and the same for 1996-2000 to 2016-2020. The shift record keeps the dates of `figueira_weather.csv`, which leaves
  out 2009-12-31 for a missing temperature.
- Sea level: Open-Meteo Marine Weather API, hourly variable `sea_level_height_msl`, which includes the tide; the
  response came in GMT (UTC offset 0) with no daylight-saving steps.
  `https://marine-api.open-meteo.com/v1/marine?latitude=40.15&longitude=-8.90&hourly=sea_level_height_msl&start_date=2025-01-01&end_date=2025-12-31&timezone=Europe%2FLisbon&format=csv`
  A grid cell farther offshore (40.125 N, 9.042 W) gives the same phase and ranges within 0.02 m.
- Weather: Open-Meteo Historical Weather API, CERRA model (Copernicus Climate Change Service European Regional
  Reanalysis, 5.5 km grid; https://doi.org/10.24381/cds.622a565a), with the daily variables of
  `src/assets/settings/figueira_weather_source.txt`, at the coordinates above, in the local time zone
  (Europe/Amsterdam, Europe/Rome).

Open-Meteo data are published under the Creative Commons Attribution 4.0 International licence
(https://creativecommons.org/licenses/by/4.0/). Contains modified Copernicus Climate Change Service
information, 1991-2020. Neither the European Commission nor ECMWF is responsible for any use that may be made
of the Copernicus information or data it contains.

Copernicus Climate Change Service, 2018. ERA5 hourly data on single levels from 1940 to present. Copernicus Climate
Change Service (C3S) Climate Data Store (CDS). https://doi.org/10.24381/cds.adbb2d47

Zippenfenig, P., 2023. Open-Meteo.com Weather API. Zenodo. https://doi.org/10.5281/zenodo.7970649

## Eurostat statistics

The Eurostat values were retrieved on 14 December 2026 (dataset last updated 30 September 2026) from the
dissemination API, in long format with the columns `geo`, `nace_r2`, `indicator`, `year` and `value`; no value was changed.
`https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/sbs_ovw_act?format=JSON&lang=EN&geo=PT&geo=EU27_2020&nace_r2=C3011&nace_r2=C3012&indic_sbs=EXPN_SAL_BEN_HW_EUR&indic_sbs=EXPN_SAL_BEN_MEUR&indic_sbs=VAL_OUT_MEUR&indic_sbs=GOR_PC&indic_sbs=EMP_ENT_NR&indic_sbs=ENT_NR&time=2021&time=2022&time=2023`
Eurostat data may be reused with acknowledgement of the source (https://doi.org/10.2908/SBS_OVW_ACT).

## Other sources

- Station records: NOAA Integrated Surface Database (Smith et al., 2011), `https://noaa-isd-pds.s3.amazonaws.com/data/YEAR/085400-99999-YEAR.gz`, and GHCN-Daily (Menne et al., 2012), `https://noaa-ghcn-pds.s3.amazonaws.com/csv/by_station/STATION.csv`, both public domain; prepared by `calibration/station_data.py`.
- Tide gauge: University of Hawaii Sea Level Center, research-quality hourly data (Caldwell, P. C., M. A. Merrifield, P. R. Thompson (2015), Sea level measured by tide gauges from global oceans - the Joint Archive for Sea Level holdings (NCEI Accession 0019568), Version 5.5, NOAA National Centers for Environmental Information, doi:10.7289/V5V40S7W), `https://uhslc.soest.hawaii.edu/data/csv/rqds/atlantic/hourly/h209a.csv`, converted from millimetres to metres and to ISO time stamps.
- Port tide gauge: Instituto Hidrografico (Portugal), OGC API collection `tide_obs_nrt`, station 896-296, `https://ogcapi.hidrografico.pt/collections/tide_obs_nrt/instances/l2/locations/896-296`; Creative Commons Attribution-NonCommercial 4.0 International.
