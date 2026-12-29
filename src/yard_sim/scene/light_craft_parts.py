"""Deck-relative fittings used on open motorboats and light craft."""


def deck_height(boat, y):
    return 0.72 + boat.hull_waterline(boat.item_type, y)[1]


def hull_edge(boat, side, y, inset=0.88, rise=0.0):
    return (side * inset * boat.hull_waterline(boat.item_type, y)[0], y, deck_height(boat, y) + rise)


def tube_run(mesh, points, radius, color, sides=6):
    for front, aft in zip(points, points[1:]):
        mesh.add_tube(front, aft, radius, color, sides)


def seat(boat, x, y, width, length, color):
    z = deck_height(boat, y) - 0.08
    boat.m.add_box(x, y, z, width * 0.76, length * 0.65, 0.31, '6A6A68')
    boat.crowned_roof(x, y, z + 0.305, width, length, 0.107, color, 0.13)


def console(boat, x, y, width, height, paint, screen_width):
    m = boat.m
    z = deck_height(boat, y) - 0.06
    m.add_box(x, y, z, width, 0.66, height, paint)
    bottom, top = z + height - 0.03, z + height + 0.40
    yf, ya = y - 0.34, y - 0.16
    left = ((x - screen_width / 2, yf, bottom), (x - screen_width * 0.466, ya, top))
    right = ((x + screen_width / 2, yf, bottom), (x + screen_width * 0.466, ya, top))
    pane = (left[0], right[0], right[1], left[1])
    m.face(pane, '43657C', (0, -1, 0.3))
    m.face(pane, '769797', (0, 1, -0.3))
    tube_run(m, [left[0], left[1], right[1], right[0]], 0.031, 'BACBD4')
    m.add_tube((x, y + 0.32, bottom - 0.15), (x, y + 0.50, bottom - 0.04), 0.13, '465A5F', 9, 0.113)
