"""Public-road service and freight vehicles. Models face local -Y, with the road at z=0."""

from yard_sim.scene.geometry import _HarborMesh


def _shell(mesh, sections, color):
    """Join chamfered transverse sections specified as (y, half-width, floor, roof)."""
    rings = []
    for y, w, floor, roof in sections:
        bevel = min(0.085, (roof - floor) * 0.22)
        rings.append(
            (
                (-w + bevel, y, floor),
                (w - bevel, y, floor),
                (w, y, floor + bevel),
                (w, y, roof - bevel),
                (w - bevel, y, roof),
                (-w + bevel, y, roof),
                (-w, y, roof - bevel),
                (-w, y, floor + bevel),
            )
        )
    mesh.face(rings[0], color)
    mesh.face(rings[-1][::-1], color)
    for a, b in zip(rings, rings[1:]):
        for i in range(8):
            j = (i + 1) % 8
            mesh.face((a[i], b[i], b[j], a[j]), color)


def add_road_wheels(mesh, width, axles, radius):
    for y in axles:
        for side in (-1, 1):
            outer = side * width / 2
            mesh.add_tube((outer - side * 0.22, y, radius), (outer, y, radius), radius, '273239', 16)
            mesh.add_tube((outer, y, radius), (outer + side * 0.020, y, radius), radius * 0.57, 'A4AEAE', 12)
            mesh.add_tube(
                (outer + side * 0.020, y, radius), (outer + side * 0.028, y, radius), radius * 0.29, '566569', 10
            )


def _police(mesh, paint):
    _shell(
        mesh,
        (
            (-2.15, 0.70, 0.38, 0.72),
            (-1.88, 0.85, 0.35, 0.87),
            (-0.94, 0.88, 0.34, 0.92),
            (0.90, 0.88, 0.34, 0.92),
            (1.76, 0.85, 0.36, 0.83),
            (2.12, 0.73, 0.40, 0.77),
        ),
        paint,
    )
    _shell(
        mesh,
        ((-1.10, 0.77, 0.89, 0.92), (-0.55, 0.69, 0.89, 1.43), (0.50, 0.69, 0.89, 1.43), (1.20, 0.77, 0.89, 0.93)),
        '506875',
    )
    _shell(
        mesh,
        ((-0.59, 0.66, 1.40, 1.44), (-0.49, 0.67, 1.40, 1.48), (0.47, 0.67, 1.40, 1.48), (0.56, 0.66, 1.40, 1.44)),
        paint,
    )
    for side in (-1, 1):
        mesh.add_box(side * 0.88, 0.0, 0.52, 0.022, 1.87, 0.27, '244F78')
        for y in (-0.77, -0.32, 0.13, 0.58):
            mesh.add_box(side * 0.895, y, 0.54, 0.012, 0.20, 0.09, 'D9E7DF')
        mesh.add_box(side * 0.698, -0.02, 0.94, 0.025, 0.09, 0.43, '324854')
        mesh.add_tube((side * 0.76, -0.77, 1.03), (side * 0.92, -0.72, 1.07), 0.035, '384B50', 8)
        mesh.add_box(side * 0.94, -0.72, 1.04, 0.14, 0.18, 0.10, paint)
    mesh.add_box(0.0, -2.153, 0.52, 0.78, 0.024, 0.15, '304049')
    mesh.add_box(0.0, 2.125, 0.48, 0.43, 0.024, 0.10, 'EAE7CE')
    add_road_wheels(mesh, 1.83, (-1.33, 1.34), 0.34)


def add_freight_cab(mesh, front, back, width, roof, paint):
    # A raked windshield connects the bonnet to the roof on both cab sizes.
    w = width / 2
    glass_front = front + 0.14
    _shell(
        mesh,
        (
            (front, w - 0.11, 0.47, 1.18),
            (glass_front, w, 0.46, 1.35),
            (back - 0.13, w, 0.48, 1.35),
            (back, w - 0.04, 0.52, 1.35),
        ),
        paint,
    )
    _shell(
        mesh,
        (
            (glass_front, w - 0.055, 1.32, 1.39),
            (front + 0.49, w - 0.08, 1.32, roof - 0.09),
            (back - 0.12, w - 0.08, 1.32, roof - 0.09),
            (back - 0.04, w - 0.08, 1.32, roof - 0.18),
        ),
        '597582',
    )
    _shell(
        mesh,
        (
            (front + 0.44, w - 0.10, roof - 0.12, roof - 0.06),
            (front + 0.52, w - 0.065, roof - 0.12, roof),
            (back - 0.09, w - 0.065, roof - 0.12, roof),
            (back - 0.035, w - 0.075, roof - 0.12, roof - 0.04),
        ),
        paint,
    )
    for side in (-1, 1):
        mesh.add_box(side * (w - 0.075), back - 0.23, 1.34, 0.04, 0.32, roof - 1.43, paint)
        mesh.add_box(side * w, back - 0.48, 1.22, 0.025, 0.21, 0.045, '33464C')
        mesh.add_tube(
            (side * (w - 0.05), front + 0.55, 1.53), (side * (w + 0.07), front + 0.51, 1.67), 0.038, '344850', 8
        )
        mesh.add_box(side * (w + 0.07), front + 0.53, 1.60, 0.085, 0.19, 0.19, '485761')
    mesh.add_box(0.0, front - 0.025, 0.46, width - 0.19, 0.09, 0.16, '536168')
    mesh.add_box(0.0, front - 0.014, 0.66, width * 0.40, 0.03, 0.35, '36484F')
    for z in (0.74, 0.85, 0.96):
        mesh.add_box(0.0, front - 0.033, z, width * 0.36, 0.02, 0.025, 'A7B2B4')


def add_express_flatbed(mesh):
    """Two-axle port delivery truck. The open pallet deck is 1.08 units above the road."""
    paint, navy, steel = 'E3E4DB', '36576A', '647780'
    mesh.add_box(0.0, 0.10, 0.45, 1.52, 5.94, 0.36, '39454B')
    add_freight_cab(mesh, -3.08, -1.35, 2.10, 2.38, paint)
    add_road_wheels(mesh, 2.24, (-2.05, 1.75), 0.48)
    for side in (-1, 1):
        x = side * 1.05
        # Pillars follow the sloping glass, with an inset door window aft.
        mesh.add_tube((side * 0.997, -2.94, 1.34), (side * 0.969, -2.59, 2.29), 0.043, paint, 7)
        mesh.add_box(side * 0.976, -1.56, 1.35, 0.038, 0.34, 0.94, paint)
        mesh.add_box(x, -2.18, 1.04, 0.025, 1.56, 0.12, navy)
        mesh.add_box(side * 0.84, -3.092, 0.99, 0.33, 0.045, 0.15, 'F1E2BB')
        # Side guard and step occupy the clear span between axles.
        mesh.add_box(side * 0.92, -0.08, 0.53, 0.28, 1.72, 0.29, steel)
        mesh.add_box(side * 0.973, -0.92, 0.48, 0.26, 0.53, 0.12, '8B999A')
        mesh.add_box(side * 1.025, 2.34, 0.21, 0.22, 0.07, 0.66, '38444A')
    mesh.add_box(0.0, -3.103, 1.10, 1.14, 0.044, 0.11, navy)
    mesh.add_box(0.0, -3.13, 0.52, 0.43, 0.03, 0.11, 'DCDCCF')

    mesh.add_box(0.0, 0.91, 0.85, 2.18, 4.92, 0.16, steel)
    for plank in range(8):
        mesh.add_box((plank - 3.5) * 0.266, 0.91, 1.01, 0.259, 4.80, 0.07, 'A89578')
    # A rigid headboard behind the cab protects the driver from sliding loads.
    for x in (-1.015, 0.0, 1.015):
        mesh.add_box(x, -1.255, 1.01, 0.075, 0.085, 1.13, steel)
    for z in (1.59, 1.84, 2.07):
        mesh.add_box(0.0, -1.255, z, 2.10, 0.083, 0.066, steel)
    mesh.add_box(0.0, -1.255, 1.07, 2.09, 0.09, 0.46, navy)
    # The low drop-sides are outside the pallet envelope. Hinges and painted
    # markings are attached to the panels and stay clear of both load positions.
    for side in (-1, 1):
        x = side * 1.065
        for y in (-0.11, 2.18):
            mesh.add_box(x, y, 1.07, 0.056, 2.22, 0.34, navy)
            mesh.add_box(x, y, 1.39, 0.07, 2.23, 0.052, 'A4B1AD')
            mesh.add_box(side * 1.095, y, 1.17, 0.013, 2.06, 0.048, 'D9AA54')
            for hinge in (-0.74, 0.74):
                mesh.add_box(side * 1.099, y + hinge, 1.025, 0.04, 0.18, 0.095, steel)
        mesh.add_box(side * 0.83, 3.385, 0.83, 0.31, 0.06, 0.13, 'A64C44')
    mesh.add_box(0.0, 3.32, 1.075, 2.16, 0.08, 0.33, navy)
    mesh.add_box(0.0, 3.32, 1.39, 2.18, 0.09, 0.052, 'A4B1AD')
    for y in (2.76, 3.19):
        mesh.add_box(0.0, y, 0.57, 1.27, 0.12, 0.29, steel)
    mesh.add_box(0.0, 3.19, 0.45, 2.07, 0.16, 0.15, '768489')


def _cargo(mesh, front, rear, width, roof):
    floor = 1.02
    _shell(
        mesh,
        (
            (front, width / 2 - 0.025, floor, roof - 0.02),
            (front + 0.07, width / 2, floor, roof),
            (rear - 0.07, width / 2, floor, roof),
            (rear, width / 2 - 0.025, floor, roof - 0.02),
        ),
        'D6D9D0',
    )
    center, length = (rear + front) / 2, rear - front
    for side in (-1, 1):
        for z in (floor + 0.055, roof - 0.09):
            mesh.add_box(side * width / 2, center, z, 0.035, length - 0.10, 0.065, '98A6A7')
        for fraction in (0.12, 0.37, 0.62, 0.87):
            mesh.add_box(
                side * width / 2, front + fraction * length, floor + 0.14, 0.016, 0.028, roof - floor - 0.30, 'B4BFBC'
            )
        mesh.add_box(side * width / 2, center, floor + 0.19, 0.025, length - 0.22, 0.055, 'BC9D60')
        mesh.add_box(
            side * width * 0.235, rear + 0.014, floor + 0.1, width * 0.45, 0.032, roof - floor - 0.23, 'B7C2C0'
        )
        mesh.add_tube(
            (side * width * 0.13, rear + 0.044, floor + 0.19),
            (side * width * 0.13, rear + 0.044, roof - 0.21),
            0.024,
            '78878C',
            7,
        )


def _pumper(mesh):
    add_freight_cab(mesh, -2.87, -0.57, 2.01, 2.24, 'B84239')
    _shell(
        mesh,
        ((-0.50, 1.00, 0.75, 2.10), (-0.43, 1.025, 0.75, 2.14), (2.77, 1.025, 0.75, 2.14), (2.86, 1.00, 0.75, 2.10)),
        'B54137',
    )
    for side in (-1, 1):
        for y in (0.22, 1.69):
            mesh.add_box(side * 1.03, y, 0.93, 0.035, 1.24, 0.94, 'A3B0AF')
            for z in (1.08, 1.24, 1.40, 1.56, 1.72):
                mesh.add_box(side * 1.054, y, z, 0.014, 1.17, 0.029, '79898B')
        mesh.add_box(side * 1.027, 1.13, 1.94, 0.025, 3.00, 0.09, 'EBC567')
        mesh.add_box(side * 0.98, -1.62, 1.03, 0.095, 1.90, 0.095, 'F0CF78')
        mesh.add_tube((side * 0.37, -0.31, 2.32), (side * 0.37, 2.73, 2.32), 0.040, 'CFD3C9', 8)
    for y in (-0.15, 0.20, 0.55, 0.90, 1.25, 1.60, 1.95, 2.30, 2.65):
        mesh.add_tube((-0.37, y, 2.32), (0.37, y, 2.32), 0.036, 'D7DBC9', 8)
    for y in (-0.14, 2.50):
        mesh.add_box(0.0, y, 2.14, 0.90, 0.13, 0.16, '637477')


def _ambulance(mesh):
    add_freight_cab(mesh, -2.53, -0.82, 1.78, 1.94, 'F6F1DF')
    _shell(
        mesh,
        ((-0.79, 0.88, 0.59, 2.05), (-0.49, 0.995, 0.59, 2.39), (2.38, 0.995, 0.59, 2.39), (2.52, 0.94, 0.66, 2.24)),
        'F1EEDD',
    )
    for side in (-1, 1):
        mesh.add_box(side * 0.998, 0.92, 0.79, 0.023, 2.83, 0.21, 'E89C44')
        mesh.add_box(side * 0.999, 0.78, 1.52, 0.028, 0.78, 0.23, 'B9483D')
        mesh.add_box(side * 0.999, 0.78, 1.26, 0.030, 0.23, 0.76, 'B9483D')
        mesh.add_box(side * 0.999, 1.82, 1.64, 0.025, 0.55, 0.37, '64818B')
        mesh.add_box(side * 0.47, 2.54, 0.87, 0.82, 0.035, 1.23, 'E8E8D6')
        mesh.add_box(side * 0.47, 2.566, 1.68, 0.62, 0.025, 0.35, '607782')
    mesh.add_box(0.0, 1.54, 2.39, 0.85, 0.51, 0.10, 'B2C0BC')


def build_road_vehicle(parent, kind, paint, harbor):
    """Build opaque geometry. Return dimensions and attachment positions for road lights."""
    mesh = _HarborMesh()
    if kind == 'police':
        _police(mesh, paint)
        width, length, front, rear = 1.83, 4.27, -2.15, 2.12
        lamp_height, beacon_y, beacon_z = 0.68, -0.08, 1.54
        for side in (-1, 1):
            harbor._add_scene_text(
                'POLICE', (side * 0.899, 0.02, 0.66), 0.15, 'F8F9E8', hpr=(side * 90.0, 0.0, 0.0), parent_node=parent
            )
    else:
        if kind == 'fire_engine':
            width, length, front, rear = 2.09, 5.73, -2.87, 2.86
            axles, radius = (-1.83, 1.79), 0.46
            lamp_height, beacon_y, beacon_z = 0.90, -1.48, 2.30
            _pumper(mesh)
        elif kind == 'ambulance':
            width, length, front, rear = 2.00, 5.05, -2.53, 2.52
            axles, radius = (-1.58, 1.49), 0.40
            lamp_height, beacon_y, beacon_z = 0.88, 0.04, 2.45
            _ambulance(mesh)
        elif kind == 'box_truck':
            width, length, front, rear = 2.04, 6.52, -3.26, 3.26
            axles, radius = (-2.23, 1.89), 0.46
            lamp_height, beacon_y, beacon_z = 0.88, None, None
            add_freight_cab(mesh, front, -1.28, 1.94, 2.23, paint)
            _cargo(mesh, -1.13, rear, 2.02, 2.80)
        elif kind == 'semi':
            width, length, front, rear = 2.16, 9.20, -4.60, 4.60
            axles, radius = (-3.57, -1.37, 2.86, 3.83), 0.46
            lamp_height, beacon_y, beacon_z = 0.87, None, None
            add_freight_cab(mesh, front, -2.48, 2.00, 2.38, paint)
            _shell(mesh, ((-3.98, 0.83, 2.30, 2.40), (-3.48, 0.88, 2.30, 2.69), (-2.56, 0.88, 2.30, 2.72)), paint)
            _cargo(mesh, -1.98, rear, 2.12, 2.94)
            mesh.add_box(0.0, -2.16, 0.65, 0.82, 0.77, 0.29, '34444A')
            mesh.add_box(0.0, 0.04, 0.67, 1.51, 1.97, 0.31, '718082')
        else:
            raise ValueError(f'Unsupported road vehicle: {kind}')
        mesh.add_box(0.0, (front + rear) / 2, 0.39, width * 0.72, length - 0.18, 0.35, '394951')
        mesh.add_box(0.0, rear - 0.07, 0.60, width - 0.12, 0.19, 0.37, '536268')
        add_road_wheels(mesh, width, axles, radius)
    if beacon_y is not None:
        mesh.add_box(0.0, beacon_y, beacon_z - 0.07, width * 0.82, 0.31, 0.07, '394951')
    mesh.attach_mesh(parent, 'Body, cab, glazing and axles')
    return dict(
        width=width,
        length=length,
        front=front,
        rear=rear,
        lamp_height=lamp_height,
        beacon_y=beacon_y,
        beacon_z=beacon_z,
    )
