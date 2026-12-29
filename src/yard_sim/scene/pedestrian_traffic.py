"""Ground-plane clearance for pedestrians and freight vehicles in the yard."""

import math


def _footprint(x, y, heading, sections):
    """Place clearance discs measured along the vehicle's forward axis."""
    angle = math.radians(heading)
    forward_x, forward_y = math.sin(angle), -math.cos(angle)
    return tuple((x + offset * forward_x, y + offset * forward_y, radius**2) for offset, radius in sections)


def truck_footprint(x, y, heading):
    # The cab and flatbed occupy 6.6 m of road, while walkers can pass the sides.
    return _footprint(x, y, heading, ((0.0, 1.55), (1.3, 1.55), (2.6, 1.55), (-1.3, 1.55), (-2.6, 1.55)))


def warehouse_forklift_footprint(x, y, heading, reach, loaded):
    # The lowered tines still project past the chassis when the pallet is gone.
    sections = ((0.0, 1.8), (reach, 1.36)) if loaded else ((0.0, 1.28), (reach, 0.81))
    return _footprint(x, y, heading, sections)


def shuttle_footprint(x, y, heading, loaded):
    return _footprint(x, y, heading, ((0.0, 1.17), (1.18, 0.96 if loaded else 0.79)))


def blocking_disc(traffic, x, y, dx, dy):
    """Find a disc the walking step enters, allowing a walker already inside to leave."""
    length2 = dx * dx + dy * dy
    for disc in traffic:
        cx, cy, radius2 = disc
        ax, ay = cx - x, cy - y
        projection = ax * dx + ay * dy
        if projection <= 0.0:
            continue
        limit = min(radius2, ax * ax + ay * ay)
        fraction = 1.0 if projection >= length2 else projection / length2
        ax -= fraction * dx
        ay -= fraction * dy
        if ax * ax + ay * ay < limit - 1e-9:
            return disc
    return None


def traffic_blocks(traffic, x, y, origin=None):
    """Test a standing position or the whole step from origin to that position."""
    if origin is not None and origin != (x, y):
        return blocking_disc(traffic, *origin, x - origin[0], y - origin[1]) is not None
    for cx, cy, radius2 in traffic:
        dx, dy = x - cx, y - cy
        if dx * dx + dy * dy < radius2:
            return True
    return False


def passing_side(traffic, blocker, x, y, ux, uy):
    """Choose the shorter side around the connected outline in the walker's way."""
    discs = [(cx - x, cy - y, math.sqrt(radius2)) for cx, cy, radius2 in traffic if (cx, cy, radius2) != blocker]
    outline = [(blocker[0] - x, blocker[1] - y, math.sqrt(blocker[2]))]
    for ax, ay, ar in outline:
        for disc in discs[:]:
            bx, by, br = disc
            if (ax - bx) ** 2 + (ay - by) ** 2 <= (ar + br) ** 2:
                outline.append(disc)
                discs.remove(disc)
    # Positive lateral distance is to the walker's right.
    right = max(dx * uy - dy * ux + r for dx, dy, r in outline)
    left = max(dy * ux - dx * uy + r for dx, dy, r in outline)
    return 1 if right <= left else -1
