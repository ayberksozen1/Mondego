"""Hull lines and installed machinery for the leisure fleet expansion.

Station triples are longitudinal position, fraction of maximum half-beam and
sheer above the base deck. Bow points down local Y; ten units is one boat length.
"""

import math

from . import craft_leisure_large, craft_leisure_small

# Antifouling, lower topsides, upper topsides, sheer stripe and rubbing strake.
STRIPES = {
    'picnic_launch_5': ('53524B', '7D3937', '8F4440', 'DBCDA9', '77563B'),
    'mahogany_runabout_10': ('50332B', '733E2A', '90482F', 'E1C398', 'C6BCA7'),
    'reef_cat_14': ('434743', 'C3C4B8', 'E0DED2', 'B36A3B', '494C48'),
    'sailing_cat_19': ('545755', 'BABDB4', 'E8E5DB', '5D6361', 'CBC8BA'),
    'gulet_31': ('46382F', '5D4433', '79513A', 'BF9565', '684B38'),
    'classic_yacht_47': ('493E37', '293944', '314656', 'C6A36B', 'DDD8C7'),
}
DECK_COLORS = {
    'picnic_launch_5': 'C4A073',
    'mahogany_runabout_10': 'A86F49',
    'reef_cat_14': 'C3C2B4',
    'sailing_cat_19': 'C9AC85',
    'gulet_31': 'AD855E',
    'classic_yacht_47': 'B99870',
}

# Launch: high bow, rounded afterbody. Runabout: fine entrance, broad transom.
# The two catamarans couple slender individual hulls across a clear tunnel.
# The gulet has a full stern and a raised sheer; the classic tapers to a counter.
LINES = {
    'picnic_launch_5': (
        (-5, 0.04, 0.37),
        (-4.65, 0.43, 0.28),
        (-4, 0.73, 0.19),
        (-3, 0.91, 0.11),
        (-1.6, 0.99, 0.065),
        (0, 1, 0.04),
        (1.6, 0.96, 0.04),
        (3, 0.83, 0.08),
        (4, 0.61, 0.14),
        (4.65, 0.37, 0.21),
        (4.92, 0.17, 0.25),
    ),
    'mahogany_runabout_10': (
        (-5, 0.035, 0.28),
        (-4.65, 0.23, 0.23),
        (-3.85, 0.54, 0.16),
        (-2.8, 0.78, 0.10),
        (-1.3, 0.96, 0.06),
        (0, 1, 0.035),
        (1.5, 0.985, 0.026),
        (3, 0.945, 0.028),
        (4.25, 0.875, 0.044),
        (4.94, 0.77, 0.07),
    ),
    'reef_cat_14': (
        (-5, 0.07, 0.28),
        (-4.65, 0.33, 0.23),
        (-3.9, 0.65, 0.16),
        (-2.8, 0.90, 0.10),
        (-1.6, 0.985, 0.064),
        (0.2, 1, 0.05),
        (2.3, 0.99, 0.05),
        (3.8, 0.94, 0.055),
        (4.94, 0.79, 0.07),
    ),
    'sailing_cat_19': (
        (-5, 0.045, 0.30),
        (-4.6, 0.27, 0.25),
        (-3.8, 0.58, 0.18),
        (-2.75, 0.82, 0.11),
        (-1.4, 0.97, 0.075),
        (0.2, 1, 0.053),
        (1.9, 0.97, 0.03),
        (3.5, 0.88, 0.015),
        (4.35, 0.76, -0.015),
        (4.96, 0.61, -0.04),
    ),
    'gulet_31': (
        (-5, 0.035, 0.41),
        (-4.63, 0.32, 0.32),
        (-3.95, 0.62, 0.22),
        (-2.95, 0.85, 0.13),
        (-1.65, 0.98, 0.08),
        (0, 1, 0.052),
        (1.65, 0.99, 0.065),
        (3, 0.92, 0.11),
        (4, 0.77, 0.19),
        (4.65, 0.55, 0.29),
        (4.94, 0.38, 0.34),
    ),
    'classic_yacht_47': (
        (-5, 0.032, 0.32),
        (-4.7, 0.22, 0.28),
        (-4.1, 0.48, 0.21),
        (-3.25, 0.70, 0.14),
        (-2.15, 0.88, 0.09),
        (-0.95, 0.98, 0.056),
        (0.2, 1, 0.043),
        (1.6, 0.98, 0.04),
        (2.9, 0.88, 0.053),
        (3.85, 0.71, 0.082),
        (4.52, 0.47, 0.12),
        (4.95, 0.22, 0.16),
    ),
}


# Longitudinal rake and rise of the forefoot and afterbody at full depth.
END_SHAPES = {
    'superyacht_55': (0.10, 0.30, 0.16, 0.32, 0.53),
    'navy_flagship_50': (0.82, 0.63, 0.37, 0.49, 0.53),
    'picnic_launch_5': (0.83, 0.69, 0.58, 0.60),
    'mahogany_runabout_10': (0.86, 0.73, 0.13, 0.39),
    'reef_cat_14': (0.38, 0.49, 0.15, 0.41),
    'sailing_cat_19': (0.23, 0.42, 0.39, 0.55),
    'gulet_31': (0.92, 0.76, 0.64, 0.62),
    'classic_yacht_47': (0.82, 0.68, 1.03, 0.82),
}


def shape_ends(shape, x, y, z, sheer):
    """Sweep immersed lines toward midships, leaving the sheer and sling stations in place."""
    bow_rake, bow_rise, stern_rake, stern_rise = shape[:4]
    # The flagships keep their sheer-side contact strip above the raked shell.
    upper = shape[4] if len(shape) > 4 else 0.72
    depth = max(0.0, (upper + sheer - z) / (upper + 0.63 + sheer))
    # Quadratic runout avoids a kink where the parallel midbody ends.
    aft = (max(0.0, y - 2.45) / 2.55) ** 2
    fore = (max(0.0, -y - 2.55) / 2.45) ** 2
    return x, y + depth * (fore * bow_rake - aft * stern_rake), z + depth * (fore * bow_rise + aft * stern_rise)


def artwork(kind):
    if kind in ('picnic_launch_5', 'mahogany_runabout_10', 'reef_cat_14'):
        return craft_leisure_small
    return craft_leisure_large


def palette(vessels):
    """Use the catalogue envelope for both the mesh and the collision calculations."""
    return {
        kind: (
            vessels[kind]['length'],
            5.0 * vessels[kind]['beam'] / vessels[kind]['length'],
            colors[2],
            colors[3],
            DECK_COLORS[kind],
        )
        for kind, colors in STRIPES.items()
    }


def sailing_crossdeck(mesh, center, deck_fitted, deck_color):
    for y in (-3.50, -2.22, -0.45, 1.48, 3.92):
        mesh.add_box(0.0, y, 0.63, center * 2.08, 0.104, 0.16, 'AFADA8')
    if deck_fitted:
        mesh.add_crowned_roof(0.0, 0.94, 0.73, center * 2.16, 6.62, 0.14, deck_color, 0.16)


def machinery(boat):
    """Place motors over their own shafts while open and keep shafts below the hull when fitted."""
    kind = boat.item_type
    twin = boat.TWIN_HULL_TYPES.get(kind)
    if twin:
        shafts = (-twin[0], twin[0])
    elif kind in ('gulet_31', 'classic_yacht_47'):
        shafts = (-boat.half_beam * 0.31, boat.half_beam * 0.31)
    else:
        shafts = (0.0,)
    fit_shafts(boat, shafts, electric=kind in ('picnic_launch_5', 'reef_cat_14'), aft_rake=END_SHAPES[kind][2])


def fit_shafts(boat, shafts, *, electric, aft_rake):
    kind, m = boat.item_type, boat.m
    twin = boat.TWIN_HULL_TYPES.get(kind)
    # Tuck the propeller under the counter; support the exposed shaft on a vee strut.
    prop_y = 3.80 - 0.58 * aft_rake
    prop_z = -0.66 if twin or len(shafts) == 1 else -0.56
    radius = 0.122 if boat.model_length < 20.0 else 0.143
    for x in shafts:
        m.add_tube((x, prop_y - 0.98, -0.28), (x, prop_y, prop_z), 0.035, '667C82', 7)
        for side in (-1, 1):
            m.add_tube((x + side * 0.12, prop_y - 0.34, -0.19), (x, prop_y - 0.13, prop_z + 0.03), 0.028, '6C797A', 6)
        m.add_tube((x, prop_y - 0.11, prop_z + 0.02), (x, prop_y + 0.04, prop_z), 0.052, '9C835F', 7, 0.028)
        for blade in range(3):
            angle = math.tau * blade / 3.0
            root = (x, prop_y, prop_z)
            tip = (x + radius * math.cos(angle), prop_y + 0.016, prop_z + radius * math.sin(angle))
            m.add_tube(root, tip, 0.040, 'A58B65', 5, 0.017)
        if boat.step_value in (2, boat.DRYDOCK_POWERTRAIN):
            width = min(0.53, twin[1] * 1.18 if twin else boat.half_beam * 0.7)
            _, sheer = boat.hull_waterline(kind, 1.78)
            floor = 0.72 + sheer
            m.add_box(x, 1.78, floor, width, 1.08, 0.26, '537D79' if electric else '586B75')
            m.add_box(x, 1.78, floor + 0.26, width * 0.86, 0.98, 0.060, 'A1BCAB' if electric else '9EB1AC')
            for y in (1.47, 1.70, 1.93, 2.12):
                m.add_box(x, y, floor + 0.32, width * 0.77, 0.039, 0.026, '566D72')


def classic_house_frames(boat):
    m = boat.m
    # Rounded end frames and longitudinal roof rails outline the main saloon.
    frames = (
        (-2.37, 0.34),
        (-1.92, 0.61),
        (-1.23, 0.70),
        (-0.42, 0.71),
        (0.43, 0.71),
        (1.25, 0.68),
        (1.92, 0.57),
        (2.22, 0.33),
    )
    for y, half in frames:
        base = 0.72 + boat.hull_waterline(boat.item_type, y)[1]
        for side in (-1, 1):
            m.add_tube((side * half, y, base), (side * half * 0.90, y, 1.45), 0.030, '8D9F9F', 5)
        m.add_tube((-half * 0.90, y, 1.45), (half * 0.90, y, 1.45), 0.035, 'AAB6B0', 5)
    for (y1, w1), (y2, w2) in zip(frames, frames[1:]):
        for side in (-1, 1):
            m.add_tube((side * 0.90 * w1, y1, 1.45), (side * 0.90 * w2, y2, 1.45), 0.029, '7D9198', 5)
