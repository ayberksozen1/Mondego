"""Measure the 32 m double-ended ferry's hull, ramp geometry and drive-through clearance."""

import argparse
import math
from pathlib import Path
from unittest.mock import patch

from verify import TESTS, load_game


def clip_polygon(poly, signed_distance):
    """Keep the portion of a triangle or clipped polygon inside one half-space."""
    result = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        da, db = signed_distance(a), signed_distance(b)
        if da >= 0.0:
            result.append(a)
        if (da < 0.0) != (db < 0.0):
            result.append(a + (b - a) * (da / (da - db)))
    return result


def mesh_triangles(mesh):
    for indices in mesh.faces:
        yield [mesh.vertices[i][0] for i in indices], mesh.vertices[indices[0]][2]


def passage(mesh, profile, scale, half_lane):
    """Sweep both lanes, including every triangle of fixed equipment crossing the boundary."""
    left, right, overhead = -math.inf, math.inf, math.inf
    limiting_left = limiting_right = None
    for tri, material in mesh_triangles(mesh):
        ymin, ymax = min(p.y for p in tri), max(p.y for p in tri)
        for (start, z0), (end, z1) in zip(profile, profile[1:]):
            if ymax < start or ymin > end:
                continue
            slope = (z1 - z0) / (end - start)

            def height(p):
                return (p.z - z0 - slope * (p.y - start)) * scale

            # Road paint, shallow joints and textured steel are part of the driving surface.
            cropped = clip_polygon(tri, lambda p: p.y - start)
            cropped = clip_polygon(cropped, lambda p: end - p.y)
            cropped = clip_polygon(cropped, lambda p: height(p) - 0.12)
            if not cropped:
                continue
            window = clip_polygon(cropped, lambda p: p.x + half_lane)
            window = clip_polygon(window, lambda p: half_lane - p.x)
            if window:
                overhead = min(overhead, *(height(p) for p in window))
            cropped = clip_polygon(cropped, lambda p: 3.65 - height(p))
            if not cropped:
                continue
            low, high = min(p.x for p in cropped), max(p.x for p in cropped)
            if low <= 0.0 <= high:
                return 0.0, 0.0, min(height(p) for p in cropped), material, material
            if high < 0.0 and high > left:
                left, limiting_left = high, material
            if low > 0.0 and low < right:
                right, limiting_right = low, material
    return left * scale, right * scale, overhead, limiting_left, limiting_right


def hull_dimensions(design, scale):
    primer = design('car_ferry', design.PRIMER_HULL).m
    points = [p for p, _, _ in primer.vertices]
    length = (max(p.y for p in points) - min(p.y for p in points)) * scale
    beam = (max(p.x for p in points) - min(p.x for p in points)) * scale
    return length, beam


def ramp_plate(mesh, end):
    # The upper traction face is part of the finished mesh, including both chamfered tips.
    rows = {}
    for p, _, material in mesh.vertices:
        if material == '626561' and p.y * end > 0.0:
            rows.setdefault((round(p.y * end, 5), round(p.z, 5)), []).append(p.x)
    assert rows, ('missing traction plate', end)
    return [(y, z, max(xs) - min(xs)) for (y, z), xs in rows.items()]


def check_ramps(ship, deployed, scale):
    for end in (-1, 1):
        horizontal = sorted(ramp_plate(deployed, end))
        raised = sorted(ramp_plate(ship, end), key=lambda row: row[1])
        hinge_y, hinge_z, hinge_width = horizontal[0]
        tip_y, tip_z, tip_width = horizontal[-1]
        reach = (tip_y - hinge_y) * scale
        assert abs(hinge_y - 5.0) * scale < 0.15 and abs(tip_z - hinge_z) < 0.001
        assert 3.30 < reach < 3.60 and min(row[2] for row in horizontal) * scale >= 5.88
        assert abs(raised[0][0] - hinge_y) < 0.001 and abs(raised[0][1] - hinge_z) < 0.001
        dy, dz = raised[-1][0] - hinge_y, raised[-1][1] - hinge_z
        angle = math.degrees(math.atan2(dz, dy))
        assert 85.0 < angle < 105.0 and abs(math.hypot(dy, dz) * scale - reach) < 0.01
        assert abs(raised[-1][2] - tip_width) < 0.001
    return hinge_y, hinge_z, tip_y, hinge_width * scale, tip_width * scale, reach, angle


def check_running_surface(mesh, half_width, scale):
    # Cross-sections of the actual carriageway and traction plates must cover
    # both lanes. An empty gap between ramp and hull has no collision to sweep.
    surface = [tri for tri, material in mesh_triangles(mesh) if material in ('535650', '626561')]
    breaks = sorted({p.y for tri in surface for p in tri})
    assert len(breaks) >= 5
    for start, end in zip(breaks, breaks[1:]):
        if end - start < 1e-6:
            continue
        for frac in (0.001, 0.5, 0.999):
            y = start + frac * (end - start)
            spans = []
            for tri in surface:
                xs = [
                    a.x + (b.x - a.x) * (y - a.y) / (b.y - a.y)
                    for a, b in zip(tri, tri[1:] + tri[:1])
                    if min(a.y, b.y) < y < max(a.y, b.y)
                ]
                if xs:
                    spans.append((min(xs), max(xs)))
            covered = -half_width
            for low, high in sorted(spans):
                if low > covered + 1e-5:
                    break
                covered = max(covered, high)
            assert covered >= half_width, ('missing road surface', y * scale, covered * scale)


def check(game):
    design = game._NavalArchitecture
    catalog = game.BOAT_TYPES['car_ferry']
    scale = design.MODEL_PALETTE['car_ferry'][0] / 10.0
    length, beam = hull_dimensions(design, scale)
    assert abs(length - catalog['length']) < 0.02, ('model length', length, catalog['length'])
    assert abs(beam - catalog['beam']) < 0.02, ('model beam', beam, catalog['beam'])

    from yard_sim.scene import craft_vehicle_ferry

    # Only the leaf angle changes. Both full production entry points still emit
    # their ordinary side furniture, stairs, wheelhouse, mooring gear and rails.
    build_deck = craft_vehicle_ferry.build_deck

    def lowered(vessel):
        build_deck(vessel, ramp_angle=0.0)

    for stage in (0, 1, 2, design.PRIMER_HULL, design.DRYDOCK_POWERTRAIN):
        early = design('car_ferry', stage).m
        assert all(material != '626561' for _, _, material in early.vertices), stage
    for stage in (3, 4):
        ship = design('car_ferry', stage).m
        with patch.object(craft_vehicle_ferry, 'build_deck', lowered):
            deployed = design('car_ferry', stage).m
        hy, hz, tip, wide, narrow, reach, angle = check_ramps(ship, deployed, scale)
        interior = [(y, 0.72 + sheer + 0.006) for y, _, sheer in design.hull_station_table('car_ferry') if abs(y) < hy]
        profile = [(-tip, hz), (-hy, hz), *interior, (hy, hz), (tip, hz)]
        required = 2.944
        check_running_surface(deployed, required / scale, scale)
        left, right, headroom, lmat, rmat = passage(deployed, profile, scale, required / scale)
        assert left <= -required and right >= required, (stage, 'fixed obstacles', left, right, lmat, rmat)
        assert headroom >= 3.65, (stage, 'lowest object across both lanes', headroom)
        assert math.isfinite(headroom), (stage, 'wheelhouse wing is missing')
    print(
        f'PASS hull {length:.3f} x {beam:.3f} m; ramp width {wide:.3f} m at hinge, '
        f'{narrow:.3f} m at tip; reach {reach:.3f} m; stowed {angle:.1f} degrees'
    )
    print(
        f'PASS measured fixed boundaries x = {left:.3f}, {right:.3f} m at 3.65 m headroom; '
        f'open height across {2 * required:.3f} m = {headroom:.3f} m'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    check(load_game(args.game.resolve()))
