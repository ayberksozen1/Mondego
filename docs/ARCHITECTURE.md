# Architecture

This document describes how the code of Mondego is organised and why. It is written for researchers who want to check, extend or reuse the simulation, and for anyone who changes the game. The [README](../README.md) gives the overview, [tests/README.md](../tests/README.md) the verification and [experiments/README.md](../experiments/README.md) the measurements.

## Two layers

```
src/
├── mondego.py             launcher: the 3D game, or the analysis commands
└── yard_sim/
    ├── game.py            Game: one campaign, composed from the simulation mixins     ┐
    ├── simulation/        the rules, one mixin per area of the yard                   │
    │   └── yard/          rules for yard operations, staffing, the assistant…         │
    ├── catalogs/          data: vessels, materials, suppliers, roles, balance         │  model layer
    ├── storage/           saves: format, validation, checkpoints                      │  (standard library only)
    ├── analysis/          scheduling experiments and field validation                 │
    ├── presentation/      numbers and dates as text                                   │
    ├── weather.py, coastal_climate.py, tides.py, daylight.py, sea_trials.py …         ┘
    ├── application.py     ShipyardApp: window, frame loop and harbor clock           ┐
    ├── ui/                YardHUD and the management panels                           │  client
    ├── scene/             HarborScene: the 3D harbor, vessels, people, traffic        │  (Panda3D)
    ├── audio.py           YardAudio: ambience and effects                             │
    └── desktop/           window fitting, camera, controls, day advance, saves        ┘
```

The **model layer** holds the state of a campaign and every rule that changes it. It uses only the Python standard library. The **client** draws the campaign with Panda3D and turns clicks and the passing of time into calls on the model.

The dependency runs one way: the client imports the model, never the reverse. [`tests/check_architecture_logic.py`](../tests/check_architecture_logic.py) enforces the rule in two ways. It reads every source file of the model layer and rejects any import of Panda3D or of a client module, even inside a function. It then plays a short campaign in a fresh interpreter in which Panda3D cannot be imported. Because of this rule, the simulation can run in tests, experiments and other programs without a graphics stack, and its behaviour does not depend on the frame rate or the window.

## The `Game` object

`yard_sim.game.Game` holds one campaign. Its state is plain data in instance attributes: numbers, strings, lists and dictionaries that convert directly to JSON. The rules are methods, grouped by area into 41 mixin classes (the two largest, `ContractOperations` and `Procurement`, are themselves composed of six mixins each):

| Package | Mixins (examples) | Area |
|---|---|---|
| `simulation/` | `ContractOperations` (market, terms, refit surveys, change orders, insurance, warranty and claims), `Procurement` (agreements, automation, stock issue, orders, freight, deliveries), `WorkshopOperations`, `NavalEngineering`, `HullInspection`, `FinanceOperations`, `Sustainability`, `EnvironmentalCompliance`, `EnvironmentalQuality` | Contracts and invoicing, purchasing and shipments, workshop stations and queues, design, inspection and acceptance, finance, environment |
| `simulation/yard/` | `ShiftOpeningOperations`, `ShiftEventOperations`, `WorkforceOperations`, `CraneScheduleOperations`, `DryDockOperations`, `MaintenanceOperations`, `LaborRelationsOperations`, `ResearchOperations`, `YardAssistantOperations`, `DeliveryForecastOperations`, `ProjectDecisionsOperations` … | The shift, events and incidents, staffing, the crane, the dry dock, maintenance, labor relations, research, the yard assistant, forecasts and decision support |
| `storage/` | `PersistenceOperations` | Converting a campaign to and from its save format |

Each mixin's docstring states its area. The mixins share the campaign's attributes and call one another through `self`. They are a way to keep each area of the rules in its own file; they are not independent components.

The methods fall into three kinds:

- **Player actions**, such as `accept_offer`, `assign_workers`, `buy_stage_materials` or `deliver_job`, change the campaign and return `(ok, message)`. When an action is not allowed, it returns `False` with the reason the interface shows, and leaves the campaign as it was. The interface changes the campaign only through these methods. The one exception is the first-delivery guide's pause switch, an interface preference saved with the campaign.
- **Views**, such as `offer_readiness`, `project_blocker`, `engineering_view`, `today_actions` or `financial_condition`, compute what the interface displays and change nothing.
- **Internal steps**, whose names start with an underscore, carry out the shift.

`Game.new_free_game(difficulty, seed, mode, objective, ruleset)` starts a campaign; `ruleset='simulation'` limits the crew of one hull (`Game.hull_crew_limit`), and a save records it only then. `Game.advance_day()` runs one shift.

## One shift

`advance_day` runs the steps of a shift in a fixed order:

1. **Checks.** A timed session that has ended, or a yard closed by the authorities, cannot advance. Experiment inputs (`forcing`, below) are validated before any random stream moves.
2. **The assistant's bookings.** When the yard assistant is on, it books routine work as the player's clicks would.
3. **Opening the shift.** The day's weather, tide and shift events are drawn. A fire, a strike or another industrial stop can halt the shift. Automatic crews staff the projects.
4. **Incident risk.** The risk follows from exposure, safety training, fatigue and conditions. An accident stops production for the day.
5. **Costs.** Utilities and wages for the whole workforce are posted, and a yard disruption may be drawn.
6. **Production.** Workshops turn staffed hours into progress on each project's current stage, consuming materials. The crane lifts engines and launches hulls in its booked order.
7. **Records.** Work durations, the causes of lost days and the planning counters are recorded.
8. **Environment.** Waste, water and air quality, policies, protests and environmental inspections are updated.
9. **Engineering.** Drawings, inspections, rework, sea trials and acceptance advance. Research advances. Equipment wears with use.
10. **Market.** Expired offers leave and the market adds new ones. Refit surveys, change orders, warranty and marine claims advance.
11. **Finance.** Loan installments fall due, labor disputes advance and the assistant closes the day. A yard whose cash falls below −€50,000 is bankrupt.
12. **History.** A row with the day's cash, income and expenses is added to the history.
13. **Designs.** A signed new build whose design and procurement are finished takes the first free berth, the earliest due date first, and is worked from the next shift.

## Randomness and reproducibility

The model draws no random number from global state and never reads the wall clock. Each draw comes from a generator created for that draw, seeded by the campaign seed and by keys that identify the draw:

```python
random.Random(self.seed + self.day * 75001921 + 173)  # the day's weather
random.Random(f'refit-survey/{self.seed}/{job["id"]}')  # one refit survey's findings
```

The scheduling model uses fixed stream identifiers. Changing an identifier changes the draws for a given seed.

A draw therefore depends on the seed, the day or the entity it concerns, and its purpose. It does not depend on how many other draws came before. A player decision changes only the draws it is about. Two campaigns with the same seed face the same weather and events, whatever their decisions, so they can be compared pair by pair. New offers and the accident draw instead use a counter that is saved with the campaign (`Game._rng`), so a loaded campaign continues exactly as the original would have. The experiments fix the accident draw and close the market.

`advance_day(forcing=...)` lets an experiment fix the external conditions of a shift. The accepted keys are the weather (`weather_factor`), the accident draw (`incident_draw`), the draws for theft, cyber incidents, waterspouts, fires, strikes and breakdowns, an outside `subsidy`, and `market_closed`. The scheduling experiments use this to run every scheduling rule under the same conditions.

The analysis classes switch off features that would add noise unrelated to a study. `ExperimentalYard` in `analysis/experiments.py`, for example, switches off labor disputes, the seasonal market and hourly workshops, through class attributes such as `LABOR_DISPUTES_ENABLED`.

These guarantees cover the model. The 3D client animates by the wall clock, except under [`experiments/interface_exploration.py`](../experiments/interface_exploration.py), which sets a fixed frame clock so that its clicks repeat.

## Saves

`Game.to_dict()` gives the whole campaign as a JSON-compatible dictionary, and `Game.from_dict()` restores it. `save()` and `load()` write and read it as a JSON file.

- **Format.** The save format has its own version number, `Game.VERSION` (27 in version 1.0.0), separate from the software version. [`storage/schema.py`](../src/yard_sim/storage/schema.py) lists the fields of the save format.
- **Validation.** Loading ([`storage/game_state.py`](../src/yard_sim/storage/game_state.py)) checks every field's type and range and refuses a malformed or oversized file (over 64 MiB) with a message, instead of starting a broken campaign. A save whose format number is not `Game.VERSION` is refused with a message that names both numbers.
- **Reference saves.** The saves in [`tests/saves/`](../tests/saves/) are the starting points of the replays that begin late in a campaign.
- **Checkpoints.** [`storage/history.py`](../src/yard_sim/storage/history.py) keeps the rolling daily checkpoints behind the load screen.

## Text and assets

All text that the player reads comes from [`src/assets/settings/strings.json`](../src/assets/settings/strings.json) through `resources.localized_text(key)`. Art atlases and sounds are stored as base85 text files (`.b85`) in `src/assets/`. [`tools/research_art.py`](../tools/research_art.py) renders the research artwork with the game's mesh builder and writes `atlas/research.b85` and its regions module. Like the source, they then pass through text tools, archives and version control unchanged. In the source tree the assets sit beside the package, in `src/assets`; a copy installed with pip carries them inside it, as `yard_sim/assets`, and `resources.py` looks in both places. Weather and other model inputs are data files in `src/assets/settings/`, with their sources documented beside them.

## The client

- **`ShipyardApp`** ([`application.py`](../src/yard_sim/application.py)) is the Panda3D application. It opens the window, runs the frame loop and keeps the harbor clock; its camera, controls, day advance and saves are mixins in [`desktop/`](../src/yard_sim/desktop/). To advance a day it calls `Game.advance_day()`, then turns the result into notices, sounds and scene events, and saves a checkpoint.
- **`YardHUD`** ([`ui/hud.py`](../src/yard_sim/ui/hud.py)) draws the interface from mixins in `ui/hud_*.py`: widgets, top bar, Today card, overview, panel frame, dialogs, modes, trial replay and navigation. `YardMenus` ([`ui/menus.py`](../src/yard_sim/ui/menus.py)) composes the management screens from 27 panel mixins in [`ui/panels/`](../src/yard_sim/ui/panels/). A panel reads the campaign when it draws and calls player actions when a button is pressed. It keeps only interface state, such as the open tab, the selection or the scroll position.
- **`HarborScene`** ([`scene/harbor.py`](../src/yard_sim/scene/harbor.py)) builds the 3D harbor from code: the yard, the vessels at each stage, the workers, the traffic, the water, the weather and the lights. Its parts are mixins in `scene/harbor_*.py`, one per area of the yard (dry dock, defences, water, landscape, workshops, cranes, support buildings, sustainability, security); the staff (`scene/staff_*.py`) and the vessel designs (`scene/vessel_*.py`) are split the same way.
- **`YardAudio`** ([`audio.py`](../src/yard_sim/audio.py)) plays the ambience and the effects that follow the weather and the day's events.

## The launcher and the module-level API

`src/mondego.py` is the launcher. Run as a script, it starts the 3D game, or with `--version`, `--experiment` or `--validate-field` the command-line tools of [`cli.py`](../src/yard_sim/cli.py). These tools never import the client. Imported as a module, it offers the main names of the package, such as `mondego.Game`, resolved from the modules that own them on first use (PEP 562, [`api.py`](../src/yard_sim/api.py)). The tests use this to load the source tree and a single-file release in the same way.

## Build and release

Run `python -B build.py --release-dir dist` to build both files in `dist/Mondego-1.0.0/`. The release contains

- a **single-file game**, such as `Mondego-1.0.0.py`, which carries the package and the assets inside one Python script and imports them from memory;
- an **editable ZIP** with the source, the assets, the documentation, the tests and the experiments.

The build is reproducible: the same source gives the same bytes, whatever the file dates, the line endings or the operating system's metadata files. [`tests/check_release.py`](../tests/check_release.py) and [`tests/check_distribution.py`](../tests/check_distribution.py) check this, and that the single-file game behaves like the source tree.
