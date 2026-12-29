"""Interpolation for harbor motion on the animation clock."""


def ease_motion(field_value, a, b):
    """Ease from zero to one over the interval from a to b."""
    u = max(0.0, min(1.0, (field_value - a) / (b - a)))
    return u * u * (3.0 - 2.0 * u)
