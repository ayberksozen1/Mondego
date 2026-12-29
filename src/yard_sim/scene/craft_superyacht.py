"""Close-up deck fittings for the larger civilian yachts."""

from yard_sim.scene.navy_artwork import boarding_boat


def aft_stairs(vessel):
    mesh = vessel.m
    # A transom stair runs from the upper terrace to the aft swimming deck.
    for side in (-1, 1):
        rail = []
        for step in range(8):
            y = 2.69 + 0.192 * step
            aft = 0.72 + vessel.hull_waterline(vessel.item_type, y + 0.106)[1]
            fore = 0.72 + vessel.hull_waterline(vessel.item_type, y - 0.106)[1]
            base, top = min(aft, fore) - 0.024, 1.418 - 0.083 * step
            mesh.add_box(side * 0.635, y, base, 0.255, 0.216, top - base, 'A78467')
            mesh.add_box(side * 0.635, y, top, 0.267, 0.205, 0.019, 'DBBE8F')
            if step in (0, 3, 5, 7):
                x = side * 0.757
                rail.append((x, y, top + 0.239))
                mesh.add_tube((x, y, top), rail[-1], 0.016, '9DB2B1', 6)
        for a, b in zip(rail, rail[1:]):
            mesh.add_tube(a, b, 0.021, 'D5DACE', 7)


def sky_canopy(vessel):
    """Low rounded wind shade with a white brow and two swept support legs."""
    mesh = vessel.m
    outline = (
        (-0.29, -0.92),
        (0.29, -0.92),
        (0.50, -0.70),
        (0.55, -0.37),
        (0.53, 0.34),
        (0.42, 0.80),
        (0.24, 0.91),
        (-0.24, 0.91),
        (-0.42, 0.80),
        (-0.53, 0.34),
        (-0.55, -0.37),
        (-0.50, -0.70),
    )
    lip = [(x, y, 2.788 + 0.038 * (y + 0.92)) for x, y in outline]
    crown = [(x * 0.86, y * 0.91, z + 0.047) for x, y, z in lip]
    mesh.add_hull_prism(lip, crown, 'C4D5D2', '77939C')
    for side in (-1, 1):
        foot = (
            (side * 0.43, 0.48, 2.59),
            (side * 0.37, 0.45, 2.59),
            (side * 0.39, 0.55, 2.59),
            (side * 0.45, 0.60, 2.59),
        )
        end = (
            (side * 0.45, -0.03, 2.835),
            (side * 0.38, -0.07, 2.835),
            (side * 0.39, 0.24, 2.835),
            (side * 0.46, 0.31, 2.835),
        )
        mesh.add_hull_prism(foot, end, 'BDD0CD', 'D5DDDA')


def stowed_tender(vessel, center, cradle, length, width, finish):
    # Tie the two cradle feet to the hull's actual sheer, below the open boat.
    for fraction in (-0.24, 0.26):
        y = center + length * fraction
        deck = 0.72 + vessel.hull_waterline(vessel.item_type, y)[1]
        bottom = min(deck - 0.018, cradle - 0.017)
        vessel.m.add_box(0.0, y, bottom, width * 0.82, 0.14, cradle - bottom + 0.008, '708785')
    boarding_boat(vessel, 0.0, center, cradle, length, width, finish)
