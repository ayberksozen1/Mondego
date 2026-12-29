"""Sign offers as a player does: a new build spends its design and procurement days off the berths first."""

import contextlib
from unittest import mock


def place_designs(yard, *identities, limit=400):
    """Advance the days until the named signed new builds, or all of them, have taken a berth."""

    def waiting():
        queue = getattr(yard, 'design_queue', ())
        return [entry for entry in queue if not identities or entry['job']['id'] in identities]

    first_day = yard.day
    while waiting():
        assert yard.day < first_day + limit, 'A signed new build never found a free berth.'
        ok, message = yard.advance_day()
        assert ok, message


def sign_and_place(yard, identity, **terms):
    """Sign an offer and, if it goes to design first, advance until its hull is on a berth.

    Returns the result of the signing, so callers check it as they would check ``accept_offer``.
    """
    result = yard.accept_offer(identity, **terms)
    if result[0]:
        place_designs(yard, identity)
    return result


def without_design(game_class):
    """The game class with the design phase off, for a scenario that needs its hull on a berth the day it signs.

    The analysis yards switch the phase off the same way, through ``DESIGN_PHASE_ENABLED``. A save of the
    full game with nothing in design loads into this class; its empty design queue is left out.
    """

    def from_dict(cls, data):
        if isinstance(data, dict) and data.get('design_queue') == []:
            data = {key: value for key, value in data.items() if key != 'design_queue'}
        return super(without, cls).from_dict(data)

    attributes = {
        'DESIGN_PHASE_ENABLED': False,
        '__module__': game_class.__module__,
        'from_dict': classmethod(from_dict),
    }
    without = type(game_class.__name__, (game_class,), attributes)
    return without


class _ModuleWithoutDesign:
    """Serve every name of the game module except ``Game``, which has the design phase off."""

    def __init__(self, module):
        self._module = module
        self.Game = without_design(module.Game)

    def __getattr__(self, name):
        return getattr(self._module, name)


def module_without_design(module):
    """A view of the game module whose ``Game`` has the design phase off; the module itself is unchanged."""
    return _ModuleWithoutDesign(module)


def application_without_design(module):
    """Keep the design phase off in the games the application starts itself, for a module view without it.

    Returns a context manager; for the game module itself it changes nothing.
    """
    if not isinstance(module, _ModuleWithoutDesign):
        return contextlib.nullcontext()
    return mock.patch.object(module._module.Game, 'DESIGN_PHASE_ENABLED', False)
