# Mondego

Mondego simulates a fictional shipyard at Figueira da Foz, Portugal. Projects share crews, workshops, a crane, slipways and berths. Weather and tides determine when crews can launch vessels, float them out of dry dock, perform heavy lifts and run sea trials.

Version 1.0.0 includes a discrete-day simulation, a 3D management game and the experiments for *Simulating weather- and tide-constrained marine operations in a multi-project shipyard*.

[User guide](docs/USER_GUIDE.md) · [Experiments](experiments/README.md) · [Tests](tests/README.md) · [Architecture](docs/ARCHITECTURE.md)

## Run the game

Use Python 3.11–3.13 on a desktop with a graphics display. Run these commands in the folder containing this README.

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python src/mondego.py
```

On Windows, use `.venv\Scripts\python.exe` in place of `.venv/bin/python`. Start with [your first delivery](docs/USER_GUIDE.md#your-first-delivery) to learn how to hire a crew, order materials and schedule work.

## Reproduce the study

The simulation, rule checks and scheduling experiment use the Python standard library. Run these commands from the same folder.

```sh
python tests/run_all.py --quick
python experiments/verify_reproduction.py --season summer
```

The first command runs 22 reference replays and 31 rule checks. The second runs the summer scheduling study and compares six output files with their recorded checksums. Use `--season all` for all four starting seasons.

The [experiment guide](experiments/README.md#commands-for-each-result) lists commands, inputs, dependencies and outputs for each analysis. The [calibration protocol](experiments/calibration/PROTOCOL.md) records the criteria for selecting data and testing the model. The [test guide](tests/README.md) covers the 67 interface checks and the reproducible build.

## Use the model

The simulation compares scheduling and capacity decisions for a yard with 72 vessel designs. Its weather and tide inputs describe the port. Yard staffing, costs and operating limits are model assumptions unless documented otherwise. The results describe the simulated yard and do not predict delivery dates for a particular builder.

| Directory | Contents |
|---|---|
| [src/yard_sim](src/yard_sim/) | Simulation rules, vessel catalogues, scheduling and 3D client |
| [src/assets](src/assets/) | Graphics, audio, interface text and weather data |
| [experiments](experiments/) | Scenarios, input data, analysis scripts and reference checksums |
| [tests](tests/) | Reference campaigns, rule checks and interface tests |

## Citation

> Sözen, A. (2026). *Mondego: a reproducible simulation of weather- and tide-constrained marine operations in a multi-project shipyard, with an interactive 3D client* (Version 1.0.0) [Computer software].

Ayberk Sözen ([ORCID 0000-0002-9657-5567](https://orcid.org/0000-0002-9657-5567)), University of Coimbra, ISISE, ARISE, Department of Civil Engineering, Coimbra, Portugal; ayberk.sozen@dec.uc.pt.

See [CITATION.cff](CITATION.cff) for machine-readable citation details.

## License

The software is released under the [MIT License](LICENSE), copyright (c) 2026 Ayberk Sözen. The licence covers the source code and the game's own art and text. The synthesized music and sound effects are dedicated to the public domain under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), as [`audio.py`](src/yard_sim/audio.py) states. Data from other sources keep their own licences: the weather profile derived from CERRA is licensed under CC BY 4.0, and copies must keep the credit given under [Data and credits](#data-and-credits).

## Data and credits

- **Weather:** the daily weather profile samples 10,957 complete daily records, 1991 to 2020, from the Copernicus Climate Change Service (C3S) European Regional Reanalysis (CERRA), [doi:10.24381/cds.622a565a](https://doi.org/10.24381/cds.622a565a), retrieved and aggregated by [Open-Meteo](https://open-meteo.com/). The data are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The profile contains modified Copernicus Climate Change Service information, 1991 to 2020; neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains. Fog frequencies come from observations at Barra do Mondego, 1954 to 1980, reported in the Port of Figueira da Foz environmental study. [`figueira_weather_source.txt`](src/assets/settings/figueira_weather_source.txt) records the sources, the query and the transformations.
- **Experiment data:** [`experiments/data/`](experiments/data/README.md) holds records used only by the experiments: the ERA5-Ocean wave reanalysis off Figueira da Foz (daily and hourly), hourly CERRA gusts, the CERRA weather of the ports of Rotterdam and Genoa, and a modelled sea-level record off the port. Its README gives the source, query, licence and credit of each.
- **Tides:** the tide model uses the seasonal levels of the Port of Figueira da Foz 2026 tide tables and the spring and neap ranges of the Instituto Hidrográfico (Portugal). The [user guide](docs/USER_GUIDE.md#time-weather-and-the-harbor) links both sources.
