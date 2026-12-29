# Contributing to Mondego

For a bug report, include the Python version, scenario, seed, expected result and observed result. Cite the source for any change to a model parameter.

## Conventions

- Keep the simulation independent of Panda3D and the system clock.
- Preserve the random stream identifiers so that a given seed reproduces the same draws.
- Write comments, documentation and interface labels in English. Store interface text in [strings.json](src/assets/settings/strings.json).
- Run `python tests/run_all.py --quick` for model changes and `python tests/run_all.py` for interface or release changes. Explain changes to reference results in the pull request.

See the [test guide](tests/README.md) and [experiment guide](experiments/README.md). Contributions use the project's [MIT License](LICENSE).
