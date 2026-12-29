"""Hull forms, deck foundations and service fittings for the naval auxiliaries."""

from yard_sim.scene import leisure_hulls

# Hull topsides, sheer stripe, walking deck. Use the catalogue's actual beam.
COLORS = {
    'navy_liberty_8': ('5F635F', 'C9AC83', 'BD9C74'),
    'navy_dispatch_11': ('7B817E', 'B5A587', '898A82'),
    'navy_dive_tender_15': ('6B726D', 'A69579', '747873'),
    'navy_medical_19': ('E2E3D9', '9E3833', '969A91'),
    'navy_training_sail_23': ('656B67', 'C7B596', 'B59974'),
    'navy_harbor_tug_26': ('4D514D', 'C49E62', '777A72'),
    'navy_survey_cat_29': ('858D87', 'C2C5B9', '80837A'),
    'navy_fireboat_32': ('994238', 'D7CCAF', '83867E'),
    'navy_cable_service_35': ('767C78', 'B6A07C', '747670'),
    'navy_buoy_tender_39': ('5F655F', 'C6AE75', '7C7E74'),
    'navy_relief_43': ('858B83', 'B2B5A7', '878B80'),
    'navy_academy_48': ('858984', 'C3BAA2', 'B5A28A'),
}

FAMILIES = {
    'navy_liberty_8': 'launch',
    'navy_dispatch_11': 'fast',
    'navy_dive_tender_15': 'work',
    'navy_medical_19': 'fast',
    'navy_training_sail_23': 'sail',
    'navy_harbor_tug_26': 'tug',
    'navy_survey_cat_29': 'cat',
    'navy_fireboat_32': 'work',
    'navy_cable_service_35': 'cargo',
    'navy_buoy_tender_39': 'cargo',
    'navy_relief_43': 'cargo',
    'navy_academy_48': 'liner',
}

FAMILY_LINES = {
    'launch': leisure_hulls.LINES['picnic_launch_5'],
    'cat': leisure_hulls.LINES['reef_cat_14'],
    'sail': leisure_hulls.LINES['gulet_31'],
    'liner': leisure_hulls.LINES['classic_yacht_47'],
    'fast': (
        (-5, 0.04, 0.32),
        (-4.52, 0.40, 0.26),
        (-3.55, 0.79, 0.18),
        (-2.20, 0.96, 0.095),
        (-0.42, 1.0, 0.049),
        (1.72, 0.99, 0.038),
        (3.50, 0.95, 0.043),
        (4.87, 0.85, 0.063),
    ),
    'tug': (
        (-5, 0.39, 0.33),
        (-4.68, 0.74, 0.29),
        (-3.75, 0.95, 0.23),
        (-2.55, 0.99, 0.18),
        (-0.81, 1.0, 0.15),
        (1.08, 0.99, 0.13),
        (2.80, 0.96, 0.13),
        (4.06, 0.83, 0.14),
        (4.81, 0.59, 0.17),
    ),
    'work': (
        (-5, 0.06, 0.37),
        (-4.50, 0.55, 0.31),
        (-3.69, 0.81, 0.22),
        (-2.30, 0.95, 0.13),
        (-0.83, 1.0, 0.09),
        (0.84, 1.0, 0.07),
        (2.69, 0.99, 0.07),
        (3.92, 0.94, 0.085),
        (4.86, 0.80, 0.095),
    ),
    'cargo': (
        (-5, 0.09, 0.38),
        (-4.65, 0.43, 0.32),
        (-3.86, 0.76, 0.25),
        (-2.68, 0.94, 0.18),
        (-1.35, 1.0, 0.13),
        (1.72, 1.0, 0.10),
        (3.31, 0.98, 0.11),
        (4.19, 0.92, 0.13),
        (4.87, 0.81, 0.15),
    ),
}
RAKE = {
    'launch': (0.88, 0.65, 0.45, 0.58),
    'fast': (0.76, 0.63, 0.17, 0.34),
    'work': (0.68, 0.57, 0.23, 0.39),
    'sail': (0.89, 0.71, 0.65, 0.66),
    'tug': (0.50, 0.46, 0.54, 0.60),
    'cat': (0.35, 0.41, 0.19, 0.38),
    'cargo': (0.74, 0.56, 0.45, 0.55),
    'liner': (0.94, 0.70, 0.80, 0.71),
}
END_SHAPES = {key: RAKE[family] for key, family in FAMILIES.items()}
BIG_FRAMES = frozenset(('navy_cable_service_35', 'navy_buoy_tender_39', 'navy_relief_43', 'navy_academy_48'))


def artwork(kind):
    if kind in (
        'navy_liberty_8',
        'navy_dispatch_11',
        'navy_dive_tender_15',
        'navy_medical_19',
        'navy_training_sail_23',
        'navy_harbor_tug_26',
    ):
        from yard_sim.scene import craft_auxiliary_small

        return craft_auxiliary_small
    from yard_sim.scene import craft_auxiliary_large

    return craft_auxiliary_large


def palette(vessels):
    return {
        key: (vessels[key]['length'], 5.0 * vessels[key]['beam'] / vessels[key]['length'], *colors)
        for key, colors in COLORS.items()
    }


def build_machinery(boat):
    kind = boat.item_type
    if kind == 'navy_dispatch_11':
        for x in (-0.48, 0.48):
            boat._outboard_motor(x, compact=True)
        return
    if kind in ('navy_liberty_8', 'navy_training_sail_23'):
        shafts = (0.0,)
    else:
        offset = boat.TWIN_HULL_TYPES[kind][0] if kind in boat.TWIN_HULL_TYPES else boat.half_beam * 0.31
        shafts = (-offset, offset)
    leisure_hulls.fit_shafts(boat, shafts, electric=kind == 'navy_liberty_8', aft_rake=END_SHAPES[kind][2])


def build_survey_crossdeck(mesh, center, fitted, color):
    for y in (-3.35, -2.05, -0.48, 1.20, 2.82, 4.12):
        mesh.add_box(0.0, y, 0.61, center * 2.15, 0.12, 0.17, '9D9D9B')
    if fitted:
        mesh.add_crowned_roof(0.0, 0.41, 0.737, center * 2.33, 7.72, 0.127, color, 0.30)


def stern_staff(architecture, kind):
    y = 4.08
    width, rise = architecture.hull_waterline(kind, y)
    offset = architecture.TWIN_HULL_TYPES.get(kind, (0.0,))[0]
    return (offset + 0.55 * width, y, 0.72 + rise + 0.31)
