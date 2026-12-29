"""Upperworks for six naval passenger, rescue, training and harbor support craft."""

import math

from yard_sim.scene.craft_light import _sail
from yard_sim.scene.craft_passenger import bench, glazed_house
from yard_sim.scene.light_craft_parts import console, deck_height, tube_run
from yard_sim.scene.navy_artwork import deck_panel, vent_casing, wheelhouse


def _liberty(boat):
    """Short-range personnel launch with a sheltered helm and open passenger well."""
    m, half = boat.m, boat.half_beam
    width = half * 0.72
    for side in (-1, 1):
        for y in (-1.68, -0.60, 0.46, 1.53, 2.60):
            bench(m, side * 0.55 * half, y, deck_height(boat, y) - 0.006, half * 0.66, 0.53, '7E7E7B')
    console(boat, 0, -2.63, half * 0.72, 0.65, 'A8A6A1', half * 1.05)
    # A bent canopy frame over the front rows leaves the aft boarding space open.
    for y in (-2.85, -0.80, 1.28):
        z = deck_height(boat, y) - 0.018
        for side in (-1, 1):
            m.add_tube((side * width, y, z), (side * width * 0.96, y + 0.10, 2.17), 0.041, 'D6D9C4', 7)
    boat.crowned_roof(0, -0.74, 2.15, width * 2.15, 4.65, 0.158, 'C8CBC6', 0.32)


def _liberty_trim(boat):
    m, half = boat.m, boat.half_beam
    for y in (-1.80, -0.54, 0.71):
        m.add_box(0, y, 2.309, half * 0.73, 0.055, 0.025, '647F7C')
    deck_panel(boat, 3.19, 3.84, half * 0.63, 'BEA27A')
    for s in (-1, 1):
        x = s * half * 0.54
        z = deck_height(boat, 3.48)
        tube_run(
            m, ((x, 3.18, z - 0.03), (x, 3.18, z + 0.38), (x, 3.81, z + 0.38), (x, 3.81, z - 0.03)), 0.025, 'C7D1C9'
        )


def _dispatch(boat):
    half = boat.half_beam
    stations = (
        (-2.75, 0.39, 0.71, 1.10),
        (-1.91, 0.61, 0.72, 1.57),
        (-1.16, 0.71, 0.72, 1.85),
        (-0.28, 0.72, 0.72, 1.91),
        (0.63, 0.67, 0.72, 1.85),
        (1.45, 0.56, 0.72, 1.65),
    )
    glazed_house(
        boat.m, [(y, half * w, z, h) for y, w, z, h in stations], 'BFBDB8', 'DFDDD8', ('4E4E4C', '71716F'), rake=0.42
    )
    for s in (-1, 1):
        bench(boat.m, s * half * 0.43, 2.60, deck_height(boat, 2.60), half * 0.62, 0.60, '737370')
    vent_casing(boat, 0, 3.67, deck_height(boat, 3.67) - 0.02, half * 0.97, 0.87, 0.21, '717F81')


def _dispatch_trim(boat):
    m = boat.m
    # Low, swept cabin and laid-back aerial leave the deck clear for a courier.
    m.add_tube((0, -0.21, 1.90), (0, 0.28, 2.71), 0.026, '697C7F', 7, 0.011)
    for y in (-0.96, -0.35):
        boat.crowned_roof(0, y, 1.855 if y < -0.5 else 1.89, 0.66, 0.33, 0.065, '838381', 0.12)
    z = deck_height(boat, -3.43)
    boat.crowned_roof(0, -3.43, z - 0.015, 0.70, 0.69, 0.082, '878785', 0.18)


def _diving(boat):
    m, half = boat.m, boat.half_beam
    wheelhouse(boat, -1.90, 2.48, half * 1.40, 0.72, 1.22, 'BAB8B3', 'CCD3C6', raked=True)
    deck_panel(boat, -0.15, 3.92, half * 0.81, '898987')
    # A rack of compressed-air cylinders can be loaded from the open work deck.
    m.add_box(-half * 0.42, 0.76, 0.75, 0.70, 1.48, 0.17, '646462')
    for y in (0.22, 0.64, 1.06, 1.45):
        x = -half * 0.42
        m.add_tube((x, y, 0.905), (x, y, 1.56), 0.152, 'CFAD62', 10)
        m.add_tube((x, y, 1.56), (x, y, 1.66), 0.152, 'D7BA7D', 10, 0.069)
        m.add_tube((x, y, 1.65), (x, y, 1.72), 0.057, '505C58', 8)
    for x in (-half * 0.42 - 0.23, -half * 0.42 + 0.23):
        m.add_tube((x, 0.07, 1.22), (x, 1.62, 1.22), 0.029, 'B6C5BF', 6)


def _dive_frame(boat):
    m, half = boat.m, boat.half_beam
    for s in (-1, 1):
        x = s * half * 0.74
        for y in (1.66, 3.80):
            z = deck_height(boat, y) - 0.02
            m.add_tube((x, y, z), (x * 0.95, 3.45, 2.57), 0.085, 'D39F52', 8, 0.067)
        m.add_tube((x, 3.80, 0.84), (x, 3.83, 1.19), 0.115, '5E7376', 8)
    m.add_tube((-0.70 * half, 3.45, 2.57), (0.70 * half, 3.45, 2.57), 0.09, 'E4B869', 8)
    m.add_tube((0, 3.45, 2.55), (0, 3.45, 1.82), 0.019, '465B5C', 6)
    # Three broad orange steps lead from the recovery deck into the water.
    for x in (-0.33, 0.33):
        tube_run(m, ((x, 3.84, 1.01), (x, 4.35, 1.09), (x, 4.54, 0.56)), 0.041, 'ADC0BC')
    for i in range(3):
        m.add_tube(
            (-0.33, 4.40 + 0.055 * i, 0.98 - 0.16 * i), (0.33, 4.40 + 0.055 * i, 0.98 - 0.16 * i), 0.045, 'D4A45E', 7
        )
    z = 2.06
    m.add_tube((0, -1.47, z), (0, -1.47, z + 0.46), 0.044, '657B80', 8)
    # International diver-down signal (Alpha), swallowtailed at the fly.
    for a, b, color in ((0, 0.19, 'F5EFDD'), (0.19, 0.41, '406C91')):
        mid = 0.31 if a else b
        outline = (
            (0, -1.47 + a, z + 0.42),
            (0, -1.47 + b, z + 0.42),
            (0, -1.47 + mid, z + 0.32),
            (0, -1.47 + b, z + 0.22),
            (0, -1.47 + a, z + 0.22),
        )
        for side in (-1, 1):
            m.face(outline, color, (side, 0, 0))


def _medical(boat):
    m, half = boat.m, boat.half_beam
    stations = (
        (-2.82, 0.38, 0.72, 1.64),
        (-2.31, 0.65, 0.72, 2.01),
        (-1.65, 0.77, 0.71, 2.16),
        (-0.64, 0.81, 0.71, 2.19),
        (0.44, 0.80, 0.71, 2.17),
        (1.40, 0.77, 0.71, 2.13),
        (2.31, 0.73, 0.71, 2.02),
        (2.80, 0.62, 0.72, 1.96),
    )
    glazed_house(
        m, [(y, half * w, z, h) for y, w, z, h in stations], 'DBE1D9', 'E7ECEB', ('696966', '92928F'), rake=0.32
    )
    # Raised, flat serving panel follows the roof at the patient compartment.
    boat.crowned_roof(0, 0.37, 2.12, half * 1.31, 1.49, 0.100, 'E7EBEB', 0.17)
    m.add_box(0, 0.37, 2.224, 0.28, 1.07, 0.014, 'C95149')
    m.add_box(0, 0.37, 2.225, min(1.0, half), 0.28, 0.015, 'C95149')


def _medical_fittings(boat):
    m, half = boat.m, boat.half_beam
    # A high-visibility folding stretcher on two floor locks right outside the aft door.
    z = deck_height(boat, 3.48)
    for y in (3.13, 3.85):
        m.add_box(0, y, z - 0.015, 0.53, 0.13, 0.14, '687B7E')
    boat.crowned_roof(0, 3.49, z + 0.118, 0.67, 1.23, 0.085, 'DDA358', 0.15)
    for y in (3.28, 3.73):
        m.add_box(0, y, z + 0.204, 0.54, 0.066, 0.028, '465E69')
    for s in (-1, 1):
        x = s * 0.48 * half
        m.add_box(x, -1.45, 2.115, 0.21, 0.43, 0.075, '718C91')
        m.add_box(x, -1.45, 2.19, 0.18, 0.38, 0.078, '4A88A8')

        # Paint the side compartment panel and cross onto the sloping cabin sides.
        def surface(y, level, lift):
            t = (y - 0.44) / 0.96
            width = (0.80 - 0.03 * t) * half
            if level <= 0.67:
                ratio = 0.975 + (0.923 - 0.975) * (level - 0.28) / 0.39
            else:
                ratio = 0.923 + (0.89 - 0.923) * (level - 0.67) / 0.14
            return (s * (width * ratio + lift), y, 0.71 + level * (1.46 - 0.04 * t))

        for front, aft, low, high, tint, lift in (
            (0.48, 1.37, 0.265, 0.82, 'E7E8DA', 0.012),
            (0.837, 1.013, 0.32, 0.76, 'B84642', 0.019),
            (0.64, 1.21, 0.49, 0.59, 'B84642', 0.022),
        ):
            cuts = [low] + ([0.67] if low < 0.67 < high else []) + [high]
            for a, b in zip(cuts, cuts[1:]):
                m.face(
                    (surface(front, a, lift), surface(aft, a, lift), surface(aft, b, lift), surface(front, b, lift)),
                    tint,
                    (s, 0, 0.1),
                )
    m.add_tube((0, -0.46, 2.19), (0, -0.37, 2.73), 0.023, '7A898B', 7, 0.010)


def _ketch(boat):
    m, half = boat.m, boat.half_beam
    boat.crowned_roof(0, 0.20, 0.74, half * 1.26, 2.71, 0.39, 'CDD3D2', 0.24)
    for s in (-1, 1):
        for y in (-0.50, 0.0, 0.50, 0.96):
            m.add_box(s * 0.56 * half, y, 0.945, 0.093, 0.23, 0.095, '506F79')
        bench(m, s * half * 0.45, 2.99, deck_height(boat, 2.99), half * 0.55, 0.65, 'B39163')
    for y, head, end in ((-1.42, 6.42, 1.23), (1.70, 4.79, 4.03)):
        m.add_tube((0, y, deck_height(boat, y) - 0.05), (0, y + 0.13, head), 0.067, 'C6C9BC', 9, 0.032)
        m.add_tube((0, y + 0.033, 1.80), (0.17, end, 1.72), 0.049, '889B9D', 8, 0.032)


def _ketch_sails(boat):
    m = boat.m
    for y, head, end in ((-1.42, 6.42, 1.23), (1.70, 4.79, 4.03)):
        panels = []
        for t in (0.0, 0.20, 0.46, 0.74, 0.995):
            luff = (0.014, y + 0.032 + t * 0.096, 1.82 + t * (head - 1.84))
            leech = (0.15 * (1 - t), end + (y + 0.13 - end) * t, 1.75 + t * (head - 1.78))
            panels.append((luff, leech, 0.24 * math.sin(math.pi * t)))
        _sail(m, panels, (('828280', '537B85'), ('E8E8D6', 'D5DDCF'), ('F0EAD8', 'D8DBCB'), ('E8EAD9', 'D7DECF')), (2,))
        for s in (-1, 1):
            x = s * 0.79 * boat.hull_waterline(boat.item_type, y + 0.28)[0]
            m.add_tube((x, y + 0.28, deck_height(boat, y + 0.28)), (0, y + 0.12, head - 0.17), 0.018, 'A0A09D', 5)
    y, z = -4.34, deck_height(boat, -4.34)
    m.add_tube((0, y, z - 0.03), (0, -1.29, 6.33), 0.020, '889A96', 6)
    jib = (
        ((-0.022, y + 0.04, z + 0.10), (-0.11, -1.50, 1.68), 0.040),
        ((-0.022, -3.18, 2.96), (-0.14, -1.48, 3.38), 0.146),
        ((-0.022, -1.52, 5.91), (-0.030, -1.34, 5.91), 0.010),
    )
    _sail(m, jib, (('E7E5E0', 'C4D0C8'), ('EAEBDD', 'D0D9CF')), (1,))


def _tug(boat):
    m, half = boat.m, boat.half_beam
    foot = wheelhouse(boat, -0.28, 3.06, half * 1.43, 0.715, 0.65, 'B1AFAA', 'BEBD9F')
    wheelhouse(boat, -0.97, 1.80, half * 1.31, foot - 0.045, 0.85, 'CCCAC5', 'D3C9AB')
    for side in (-1, 1):
        x = side * half * 0.45
        m.add_tube((x, 0.93, foot - 0.07), (x, 1.17, 2.45), 0.176, 'BD955B', 10, 0.148)
        m.add_tube((x, 1.17, 2.45), (x, 1.21, 2.62), 0.148, '4D5554', 10)
    z = deck_height(boat, 2.36)
    for x in (-0.43, 0.43):
        m.add_box(x, 2.36, z - 0.012, 0.16, 0.49, 0.45, '728181')
    m.add_tube((-0.45, 2.36, z + 0.34), (0.45, 2.36, z + 0.34), 0.210, '936D49', 12)
    for x in (-0.42, 0.42):
        m.add_tube((x - 0.035, 2.36, z + 0.34), (x + 0.035, 2.36, z + 0.34), 0.272, '5E7475', 12)


def _tug_fenders(boat):
    m = boat.m
    # Curved bow fendering follows the hull below the sheer; band ends turn back toward the deck.
    for z, rad in ((0.42, 0.125), (0.61, 0.115)):
        nose = []
        for side in (-1, 1):
            for y in (
                (-3.18, -3.73, -4.23, -4.58, -4.83, -4.98) if side < 0 else (-4.98, -4.83, -4.58, -4.23, -3.73, -3.18)
            ):
                width, high = boat.hull_waterline(boat.item_type, y)
                nose.append((side * (width * 0.913), y, z + high))
        tube_run(m, nose, rad, '3C3F40', 7)
    for side in (-1, 1):
        for y in (1.8, 2.60, 3.40):
            width, high = boat.hull_waterline(boat.item_type, y)
            x = side * width * 0.917
            m.add_tube((x, y, 0.29 + high), (x, y, 0.67 + high), 0.127, '404D50', 8)
    for side in (-1, 1):
        x = side * 0.29
        m.add_tube((x, 3.82, deck_height(boat, 3.82) - 0.01), (x, 3.82, 1.15), 0.13, '617A80', 8)
    m.add_tube((-0.37, 3.82, 1.15), (0.37, 3.82, 1.15), 0.105, '8B9B93', 8)
    mast_y, roof = -0.95, 2.41
    for s in (-1, 1):
        m.add_tube((s * 0.24, mast_y - 0.22, roof - 0.015), (s * 0.058, mast_y, roof + 0.66), 0.038, '819299', 7)
    m.add_tube((-0.43, mast_y, roof + 0.66), (0.43, mast_y, roof + 0.66), 0.038, 'A9A7A2', 7)
    m.add_tube((0, mast_y, roof + 0.65), (0, mast_y + 0.042, roof + 1.01), 0.030, '698089', 7, 0.014)
    for x in (-0.43, 0.43):
        z = deck_height(boat, -3.47)
        m.add_tube((x, -3.47, z - 0.015), (x, -3.47, z + 0.23), 0.10, '526569', 8)
        m.add_tube((x, -3.63, z + 0.22), (x, -3.31, z + 0.22), 0.067, '798385', 8)


_DECKS = {
    'navy_liberty_8': _liberty,
    'navy_dispatch_11': _dispatch,
    'navy_dive_tender_15': _diving,
    'navy_medical_19': _medical,
    'navy_training_sail_23': _ketch,
    'navy_harbor_tug_26': _tug,
}
_FITTINGS = {
    'navy_liberty_8': _liberty_trim,
    'navy_dispatch_11': _dispatch_trim,
    'navy_dive_tender_15': _dive_frame,
    'navy_medical_19': _medical_fittings,
    'navy_training_sail_23': _ketch_sails,
    'navy_harbor_tug_26': _tug_fenders,
}


def build_deck(boat):
    _DECKS[boat.item_type](boat)


def add_fittings(boat):
    _FITTINGS[boat.item_type](boat)
