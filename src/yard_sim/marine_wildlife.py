"""Water-quality rule used by harbor wildlife and the water monitoring screen."""

DOLPHIN_POLLUTION_LIMIT = 20


def clean_dolphin_water(game):
    """Both the outer channel and the harbor average must meet the game's clean-water limit."""
    return max(game.pollution, game.zones['channel']) <= DOLPHIN_POLLUTION_LIMIT
