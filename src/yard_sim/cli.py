"""Run the desktop game or its standard-library analysis commands."""

import sys
from pathlib import Path

from . import SHIPYARD_NAME, __version__


def main(argv=None):
    """Run the command line: the 3D game without arguments, or --version, --experiment or --validate-field."""
    args = sys.argv[1:] if argv is None else argv
    if args:
        command = args[0]
        if command == '--version' and len(args) == 1:
            print(f'{SHIPYARD_NAME} {__version__}')
            return 0
        if command == '--experiment':
            from .analysis.experiments import experiment_cli

            return experiment_cli(args[1:])
        if command == '--validate-field':
            from .analysis.validation import field_validation_cli

            return field_validation_cli(args[1:])
        launcher = Path(sys.argv[0]).name
        program = (
            'python -m yard_sim'
            if launcher == '__main__.py'
            else f'python {launcher}'
            if launcher.endswith('.py')
            else launcher
        )
        usage = (
            f'Usage: {program} [--version | --experiment | --validate-field]\n'
            'Run without options to launch the 3D game. '
            'Use --experiment --help or --validate-field --help for analysis options.'
        )
        if command in ('--help', '-h'):
            print(usage)
            return 0
        print(usage, file=sys.stderr)
        return 2

    try:
        from .application import ShipyardApp
    except ModuleNotFoundError as exc:
        if (exc.name or '').split('.')[0] not in ('panda3d', 'direct'):
            raise
        raise SystemExit(
            'Install Panda3D in the Python environment that runs the game. '
            'In Thonny, open Tools > Manage packages and install panda3d. '
            'From a terminal, run python -m pip install panda3d.'
        ) from exc
    ShipyardApp().run()
    return 0
