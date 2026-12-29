"""Outfitting and deck profiles for the harbor's light craft."""

from yard_sim.scene import craft_fishing, craft_powerboats
from yard_sim.scene.light_craft_parts import (
    console as _console,
)
from yard_sim.scene.light_craft_parts import (
    deck_height as _deck,
)
from yard_sim.scene.light_craft_parts import (
    hull_edge as _hull_edge,
)
from yard_sim.scene.light_craft_parts import (
    seat as _seat,
)
from yard_sim.scene.light_craft_parts import (
    tube_run as _run,
)


def trim_canoe(mesh, hull_waterline):
    """Make the capped gunwales continuous through the landside handover."""
    stations = (-4.65, -3.84, -2.91, -1.79, 0.0, 1.53, 3.08, 3.92, 4.60)
    for side in (-1, 1):
        rim = []
        for y in stations:
            beam, sheer = hull_waterline('canoe_3', y)
            rim.append((side * 0.976 * beam, y, 0.711 + sheer))
        _run(mesh, rim, 0.024, '8D6947')
    for y, direction in ((-4.39, 1.0), (4.29, -1.0)):
        beam, sheer = hull_waterline('canoe_3', y)
        edge, z = 0.95 * beam, 0.694 + sheer
        _run(
            mesh,
            [
                (-edge, y, z),
                (-0.54 * edge, y + direction * 0.10, z + 0.051),
                (0.54 * edge, y + direction * 0.10, z + 0.051),
                (edge, y, z),
            ],
            0.032,
            '5A5749',
        )


def _pedalo(boat):
    boat._pedalo_fitout()
    m = boat.m
    for x in (-0.87, 0.87):
        boat.crowned_roof(x, 0.66, 1.177, 0.97, 0.87, 0.085, 'B65C3B', 0.20)
        for offset in (-0.17, 0.17):
            # The bearing housings carry the axle above the recessed footwell.
            m.add_box(x + offset, -0.58, 0.995, 0.12, 0.22, 0.118, '71847C')
    for y in (-2.67, -2.39, -2.11, 2.64, 2.92, 3.20):
        m.add_box(0.0, y, 0.998, 2.83, 0.11, 0.047, 'BDAB82')
    for x in (-1.36, 1.36):
        _run(m, [(x, -3.35, 0.96), (x, -3.28, 1.14), (x, -2.86, 1.14), (x, -2.80, 0.97)], 0.047, 'D9E3D4')


def _wood_launch(boat):
    m = boat.m
    for side in (-1, 1):
        _run(
            m,
            [_hull_edge(boat, side, y, 0.894, 0.045) for y in (-4.31, -3.46, -2.50, -1.2, 0.30, 1.91, 3.54, 4.52)],
            0.058,
            'BE976D',
        )
    for y in (-2.78, 1.29, 2.52):
        _seat(boat, 0.0, y, 1.79 if y > 0 else 1.58, 0.51, '926C4C')
    _console(boat, -0.54, -0.48, 0.78, 0.62, 'A5754C', 0.71)
    for y, width in ((-3.85, 1.03), (-3.59, 1.28), (-3.34, 1.42), (3.36, 1.56), (3.64, 1.52)):
        z = _deck(boat, y) - 0.018
        m.add_box(0.0, y, z, width, 0.22, 0.036, 'B98254')
        m.add_box(0.0, y, z + 0.034, width, 0.018, 0.009, 'E6C798')


def _cottage(boat):
    m = boat.m
    base, front, aft, half, eave = 0.948, -2.29, 1.50, 1.73, 3.80
    m.add_box(0.0, (front + aft) / 2, base, 2 * half, aft - front, eave - base, 'C7AB79')
    # Timber cladding, a front door, and two full-height panes face the porch.
    for z in (1.22, 1.54, 1.86, 2.18, 2.50, 2.82, 3.14, 3.46):
        for side in (-1, 1):
            m.add_box(side * half, (front + aft) / 2, z, 0.028, aft - front, 0.027, 'AC916B')
        m.add_box(0.0, aft, z, 2 * half, 0.028, 0.027, 'AC916B')
    for x, width in ((-0.85, 0.80), (0.04, 0.77), (0.94, 0.83)):
        m.add_box(x, front - 0.023, 1.04, width, 0.055, 2.26, 'E2D9B6')
        m.add_box(x, front - 0.054, 1.17, width - 0.13, 0.025, 1.99, '50747C')
        m.add_box(x, front - 0.071, 2.03, width - 0.115, 0.012, 0.08, 'C8CBAF')
    for side in (-1, 1):
        m.add_box(side * half, 0.05, 1.86, 0.074, 1.72, 1.21, 'E5DABE')
        m.add_box(side * (half + 0.047), 0.05, 1.96, 0.034, 1.52, 1.01, '456680')
        m.add_box(side * (half + 0.065), 0.05, 1.95, 0.016, 0.079, 1.02, 'D8D5B6')
    roof_front, roof_aft, roof_half = front - 0.29, aft + 0.28, 1.97
    peak = eave + 0.76
    for side in (-1, 1):
        x = side * roof_half
        roof = ((x, roof_front, eave), (x, roof_aft, eave), (0.0, roof_aft, peak), (0.0, roof_front, peak))
        m.face(roof, '7E7E7C' if side > 0 else '80807E', (0, 0, 1))
        m.face(roof, '9F896C', (0, 0, -1))
        m.add_tube((x, roof_front, eave), (x, roof_aft, eave), 0.046, 'D2B787')
        for y in (-1.84, -1.23, -0.62, -0.01, 0.60, 1.21):
            m.add_tube((0.0, y, peak + 0.018), (x, y, eave + 0.018), 0.019, '536F6F')
    for y, direction in ((front, -1), (aft, 1)):
        m.face(((-half, y, eave), (half, y, eave), (0.0, y, peak)), 'BF9D73', (0, direction, 0))
    for x in (-1.46, 1.46):
        m.add_tube((x, -3.69, 0.955), (x, -3.64, 2.95), 0.067, 'B0936C', 7)
        m.add_tube((x, -3.61, 2.91), (x, front, 3.13), 0.058, 'B0936C', 7)
    m.add_hull_prism(
        [(-1.68, -3.81, 2.92), (1.68, -3.81, 2.92), (1.68, front, 3.09), (-1.68, front, 3.09)],
        [(-1.68, -3.81, 3.00), (1.68, -3.81, 3.00), (1.68, front, 3.17), (-1.68, front, 3.17)],
        'C7C5C0',
    )
    for y in (-3.81, -3.57, -3.33, -3.09, -2.85, -2.61, -2.37, 2.37, 2.83, 3.30, 3.74):
        m.add_box(0.0, y, 0.971, boat.half_beam * 1.68, 0.22, 0.047, 'BFA079')


def _home(boat):
    m = boat.m
    base = 0.948
    eave = boat.add_vessel_cabin(-0.60, 5.27, 3.41, base, 2.28, 'C1B5A0', 'DDD6C7')
    for side in (-1, 1):
        x = side * 1.29
        m.add_tube((x, 3.91, base), (x, 3.76, eave - 0.07), 0.072, '8B9F97', 7)
        m.add_tube((x, 1.59, eave - 0.10), (x, 4.04, eave - 0.10), 0.061, '81968D', 7)
    boat.crowned_roof(0.0, 2.91, eave - 0.115, 2.86, 2.58, 0.087, 'D2C5A4', 0.24)
    for x in (-0.59, 0.59):
        # Flush solar laminates sit on low frames in the roof crown.
        m.add_box(x, -0.80, eave - 0.006, 1.03, 1.73, 0.039, 'B7B5B0')
        m.add_box(x, -0.80, eave + 0.025, 0.93, 1.63, 0.036, '4F757E')
        for y in (-1.30, -0.80, -0.30):
            m.add_box(x, y, eave + 0.061, 0.92, 0.026, 0.008, '8DA7A7')
    for y in (2.31, 2.73, 3.15, 3.57, 3.99):
        m.add_box(0.0, y, 0.963, boat.half_beam * 1.62, 0.35, 0.052, 'BA9B73')


def _home_terrace(boat):
    boat._floating_home_fittings()
    if boat.item_type == 'floating_home_11':
        for x in (-0.84, 0.84):
            boat.m.add_box(x, 3.53, 0.975, 0.61, 0.82, 0.22, '819B91')
            boat.crowned_roof(x, 3.53, 1.18, 0.66, 0.85, 0.10, 'DDD3B4', 0.17)


def _yacht_deck(boat):
    boat._sailing_yacht_deck()
    m = boat.m
    for side in (-1, 1):
        _run(m, [_hull_edge(boat, side, y, 0.86, 0.028) for y in (0.81, 1.57, 2.34, 3.10, 3.91)], 0.040, 'AD9874', 7)
    boat.crowned_roof(0.0, -2.22, _deck(boat, -2.22) - 0.032, 0.68, 0.71, 0.084, '79908D', 0.13)


def _sail(mesh, sections, cloth, seams):
    """Loft each sail panel across a cambered middle seam."""
    rows = []
    for front, aft, draft in sections:
        middle = tuple(a + (b - a) * 0.40 for a, b in zip(front, aft))
        rows.append((front, (middle[0] + draft, middle[1], middle[2]), aft))
    for i, (lower, upper) in enumerate(zip(rows, rows[1:])):
        positive, negative = cloth[i]
        for j in (0, 1):
            panel = (lower[j], lower[j + 1], upper[j + 1], upper[j])
            mesh.face(panel, positive, (1, 0, 0))
            mesh.face(panel, negative, (-1, 0, 0))
    for i in seams:
        _run(mesh, rows[i], 0.016, 'B1BBA7')
    return rows


def _dinghy_sail(boat):
    m = boat.m
    if boat.item_type == 'training_dinghy':
        peak = (0.48, 2.32, 11.05)
        m.add_tube((-0.09, -1.54, 3.94), (0.395, 2.30, 11.04), 0.054, '9E7C57', 7)
        m.add_tube((-0.09, -1.54, 3.94), (0.016, -1.51, 3.97), 0.033, '6D7B72', 6)
        m.add_tube((0.395, 2.30, 11.04), peak, 0.028, 'BEA478', 6)
        sections = (
            ((0.02, -1.54, 2.89), (0.459, 3.66, 2.60), 0.025),
            ((0.02, -1.54, 3.51), (0.453, 3.54, 3.20), 0.116),
            ((0.02, -1.52, 5.04), (0.44, 3.34, 4.82), 0.24),
            ((0.02, -1.49, 7.19), (0.45, 2.95, 7.10), 0.24),
            ((0.02, -1.45, 10.31), peak, 0.071),
        )
        cloth = (('AA724D', '9D6B4E'), ('D6A561', 'BA955D'), ('EFEDE8', 'C0D0D9'), ('ECEAE5', 'BDCFD7'))
        for y, z in ((-1.511, 3.92), (-1.497, 5.36), (-1.476, 6.99), (-1.453, 8.52), (-1.435, 9.97)):
            m.add_tube((-0.065, y + 0.012, z), (0.078, y, z), 0.026, '9D8F76', 6)
    else:
        sections = (
            ((0.02, -1.54, 2.89), (0.477, 3.67, 2.60), 0.017),
            ((0.02, -1.54, 3.62), (0.46, 3.32, 3.48), 0.105),
            ((0.02, -1.53, 5.15), (0.42, 2.51, 5.00), 0.24),
            ((0.02, -1.50, 6.76), (0.37, 1.54, 6.63), 0.23),
            ((0.02, -1.47, 8.94), (0.31, 0.60, 8.90), 0.139),
            ((0.02, -1.43, 12.14), (0.03, -1.41, 12.13), 0.003),
        )
        cloth = (
            ('E4E8DE', 'CFD9D2'),
            ('A7583F', '55828F'),
            ('EAE8E3', 'D7E1D9'),
            ('F0EEE9', 'D6D9C8'),
            ('E8EDDD', 'CDD8CE'),
        )
        _run(m, [(0.0, y, z) for (x, y, z), _, _ in sections], 0.067, 'B0C7CA', 8)
    rows = _sail(m, sections, cloth, (1, 2, 3))
    for i in (0, -1):
        _fore, middle, aft = rows[i]
        if i == 0:
            m.add_tube((0.415, 3.65, 2.592), aft, 0.029, '6A7E7C', 7)
        for side in (-1, 1):
            point = (aft[0] + side * 0.012, aft[1], aft[2])
            inward = (
                aft[0] + side * 0.012 + (middle[0] - aft[0]) * 0.26,
                aft[1] + (middle[1] - aft[1]) * 0.26,
                aft[2] + (middle[2] - aft[2]) * 0.26,
            )
            along = rows[1 if i == 0 else -2][2]
            up_edge = tuple(a + (b - a) * 0.22 for a, b in zip(point, along))
            m.face(
                (point, inward, up_edge), 'A4AE96' if boat.item_type == 'training_dinghy' else 'A0B4B4', (side, 0, 0)
            )


def _yacht_rig(boat):
    mast = (0.017, -0.19, 8.55)
    main = (
        ((0.02, -0.40, 2.31), (0.22, 3.63, 2.05), 0.031),
        ((0.02, -0.35, 4.08), (0.30, 2.73, 3.93), 0.27),
        ((0.02, -0.27, 6.24), (0.22, 1.29, 6.15), 0.19),
        (mast, (0.033, -0.16, 8.53), 0.003),
    )
    jib = (
        ((-0.04, -4.09, 1.0), (-0.24, -1.26, 1.91), 0.023),
        ((-0.03, -2.88, 3.30), (-0.17, -1.20, 3.73), 0.16),
        ((-0.02, -1.50, 5.89), (-0.12, -0.65, 6.15), 0.106),
        ((-0.007, -0.24, 8.31), (-0.016, -0.20, 8.30), 0.003),
    )
    _sail(boat.m, main, (('E0E6E6', 'D0D9CD'), ('F0EBDD', 'D0D9CE'), ('F2ECD9', 'D7DFD0')), (1, 2))
    _sail(boat.m, jib, (('DFDDD8', 'BCCFC5'), ('E7E8D6', 'CFDBCE'), ('EDE8D7', 'DFE2D2')), (1,))
    boat.m.add_tube((0.0, -0.20, 8.46), (0.0, -4.12, 1.0), 0.027, 'B1AFAA', 6)
    boat.m.add_tube((0.0, -0.20, 8.45), (0.0, 4.18, 0.94), 0.025, 'B1AFAA', 6)


def _navigation_lights(boat):
    if boat.item_type == 'harbor_rib':
        boat.m.add_tube((0.0, 3.55, 2.70), (0.0, 3.55, 2.82), 0.068, 'EFE9CC', 8)
    for side in (-1, 1):
        if boat.item_type == 'harbor_rib':
            x, y, z = side * 0.425, -0.97, _deck(boat, -0.77) + 1.045
        elif boat.item_type == 'day_cruiser':
            x, y, z = side * 1.005, -0.55, 3.055
        else:
            x, y, z = _hull_edge(boat, side, -0.86, 0.80, -0.06)
        boat.m.add_box(x, y, z, 0.17, 0.23, 0.17, '657D7D')
        boat.m.add_box(x, y, z + 0.17, 0.17, 0.23, 0.08, boat.sidelight_color(x))


_STRUCTURES = {
    'canoe_3': lambda boat: boat._canoe_fitout(),
    'training_dinghy': lambda boat: boat._dinghy_deck(),
    'racing_dinghy': lambda boat: boat._dinghy_deck(),
    'pedalo_4': _pedalo,
    'fishing_skiff': craft_fishing.skiff_seating,
    'wood_launch': _wood_launch,
    'harbor_rib': craft_powerboats.rigid_inflatable,
    'day_cruiser': craft_powerboats.day_cruiser,
    'floating_home_6': _cottage,
    'floating_home_11': _home,
    'sailing_yacht_12': _yacht_deck,
}
_OUTFITTING = {
    'fishing_skiff': craft_fishing.skiff_outfit,
    'training_dinghy': _dinghy_sail,
    'racing_dinghy': _dinghy_sail,
    'floating_home_6': _home_terrace,
    'floating_home_11': _home_terrace,
    'sailing_yacht_12': _yacht_rig,
}
_LIGHTED = {'fishing_skiff', 'wood_launch', 'harbor_rib', 'day_cruiser', 'sailing_yacht_12'}


def draw_light_craft(boat, *, outfitting=False):
    build = _STRUCTURES.get(boat.item_type)
    if build is None:
        return False
    if not outfitting:
        build(boat)
        return True
    details = _OUTFITTING.get(boat.item_type)
    if details is not None:
        details(boat)
    if boat.item_type in _LIGHTED:
        _navigation_lights(boat)
    return True
