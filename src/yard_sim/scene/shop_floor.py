"""Positions at the working face of each equipped shop, relative to its shutter."""

# Offset along the front, depth behind the shutter, direction toward the work.
# The shallow carpentry floor uses the right-hand end of its fixed saw bench.
_POSTS = {
    'painting': ((-0.52, 0.47, -38.0), (1.66, 1.22, 90.0), (-0.47, 0.47, -38.0)),
    'fabrication': ((0.38, 0.70, -32.0),) * 3,
    'carpentry': ((1.68, 0.69, 90.0),) * 3,
    'workshop': ((-0.65, 1.05, 48.0),) * 3,
}

# Fit the existing hand-held tool and sample onto the installed table.
# Workpiece heights are in world units above the modelled bay floor.
_TABLE_HEIGHTS = {'painting': (0.99, 0.90, 0.90), 'fabrication': (0.834,) * 3, 'carpentry': (0.78,) * 3}

PREP_TRADES = {'laminate': 'painting', 'hull': 'fabrication', 'carpentry': 'carpentry'}
SHOP_ACTIONS = ('shop_prep', 'shop_work')


def post(doors, station):
    key, index = station
    x, y = doors.threshold(key, index)
    side, depth, heading = _POSTS[key][index]
    return (x + side, y + depth), heading


def apron(doors, station):
    key, index = station
    x, y = doors.threshold(key, index)
    side = _POSTS[key][index][0]
    # The upper row connects to the continuous pedestrian lane along y=24.
    return x + side, y - 0.78


def table_height(station):
    heights = _TABLE_HEIGHTS.get(station[0])
    return heights[station[1]] if heights else None
