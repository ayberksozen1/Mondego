# Tests

The checks in this folder show that a build of Mondego behaves as recorded. They run against the source tree by default, and against an installed copy or a single-file release with `--game PATH`. A single-file release carries its package under a private name; `load_game` in `verify.py` then serves `yard_sim` from that package, so a check that imports `yard_sim` by name tests the release's own code.

```sh
python tests/run_all.py                 # every check; about 4 minutes on four cores
python tests/run_all.py --quick         # reference replays and rule checks, about 20 seconds
python tests/run_all.py --only harbor   # the interface checks whose name contains "harbor"
python tests/run_all.py --game dist/Mondego-1.0.0/Mondego-1.0.0.py   # a single-file release built with build.py
```

`run_all.py` prints one line per check and keeps each check's full output in a log folder, which it names at the end. It exits with status 0 only when every check that ran passed. Each interface check is also a script that runs on its own, for example `python tests/check_menu_session_3d.py`. The replays and rule checks run through `python tests/verify.py`.

## What is checked

| Part | Files | What it shows | Needs |
|---|---|---|---|
| Reference replays | 22 `check_NAME.py`, with `expected/NAME.json` and some starting saves from `saves/` | A seeded scenario or a saved campaign gives exactly the recorded result: cash, dates, stock, invoices, routes, save contents | Python |
| Rule checks | 31 `check_*_logic.py` | A rule of the simulation holds in play, such as invoicing, staffing, tides or the yard assistant. `check_architecture_logic.py` keeps the model layer free of Panda3D, and `check_packaging_logic.py` keeps `pyproject.toml` in step with the source tree. | Python |
| Interface checks | 67 `check_*_3d.py` | Real clicks in the real interface do what they should, and the 3D harbor is built correctly: hiring, saving, menus, the first-delivery guide, vessels, people, lights, weather | Panda3D |
| Release checks | `check_release.py`, `check_distribution.py` | A release rebuilds byte for byte from its own ZIP, and the single-file game behaves like the source | Python |

`verify.py` runs the reference replays and then the rule checks. Several rule checks share the scenario helpers in `check_vessel_replay.py`. Each check's docstring says what it covers.

A signed new build first spends its design and procurement days off the berths. `signing.py` holds the helpers the checks sign with: `sign_and_place` signs an offer and advances the days until its hull is on a berth. `module_without_design(module)` gives a view of the game with the design phase off, for scenarios timed on fixed days from signing.

The four saves in `saves/` start the replays that begin late in a campaign. Each new build in them carries its own stage work content (the optional project field `signed_efforts`), so their replays do not depend on the catalogue's calibrated work content.

The interface checks open an offscreen window through Panda3D's headless OpenGL display (`p3headlessgl`), so they need no screen. They are tested on Linux with Mesa's EGL and the DejaVu fonts; the captions they expect were measured with these fonts, and other fonts shorten some captions differently. On Ubuntu, `apt install libegl1 libegl-mesa0 libgl1-mesa-dri fonts-dejavu-core` provides both. The other checks need only the standard library of Python 3.11 or later.

`check_distribution.py` checks a published release folder, not the source tree. Run it after building a release:

```sh
python build.py --release-dir dist
python tests/check_distribution.py --game dist/Mondego-1.0.0/Mondego-1.0.0.py
```

## When a check fails

A replay prints the difference between the reference and the observed result. If the change is a bug, fix the code. If the change is intended, for example a corrected rule, record the new result and explain it in the commit message:

```sh
python tests/verify.py --update quote
```

`--update` keeps the layout of a file written with `json.dumps(indent=2)`.

## Adding a check

- **A rule of the simulation:** add `check_TOPIC_logic.py` with a function `check(game)`, where `game` is the loaded launcher module; `verify.py` finds it by its name. Raise `AssertionError` with a message that says what went wrong. Start the campaign from a seed, such as `game.Game.new_free_game('normal', seed=3)`, so the check is deterministic.
- **A recorded result:** add `check_NAME.py` with `check(game, save_path)` returning a JSON-compatible result, add `NAME` to the list in `verify.py`, and record the reference with `--update NAME`.
- **The interface or the 3D harbor:** add `check_TOPIC_3d.py`, a script that accepts `--game`, opens the offscreen window and exits with a non-zero status on failure. Click through the interface rather than calling game methods directly, so the check covers what a player can do.
