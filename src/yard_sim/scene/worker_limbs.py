"""Clothing and footwear around the yard crew's articulated limb joints."""

from yard_sim.scene.worker_hands import hand_model
from yard_sim.scene.worker_shapes import WorkerMesh


def build_limbs(store, role, civil, skin, fabric, trousers, vest, trim):
    sleeve = WorkerMesh()
    # The sleeve crosses the shoulder pivot. Its raised cap rolls into the
    # jacket when someone reaches for a torch or holds a clipboard.
    sleeve.profile(
        (
            (-0.302, 0, -0.006, 0.048, 0.052),
            (-0.270, 0, -0.009, 0.060, 0.065),
            (-0.193, 0, -0.003, 0.064, 0.071),
            (-0.104, 0, 0.004, 0.079, 0.083),
            (-0.036, 0, 0.004, 0.084, 0.090),
            (0.012, 0, 0.001, 0.080, 0.083),
            (0.054, 0, 0, 0.056, 0.064),
            (0.070, 0, 0, 0.022, 0.027),
        ),
        fabric,
        10,
    )
    if not civil and role not in ('captain', 'deckhand', 'diver'):
        sleeve.profile(((-0.140, 0, 0.001, 0.075, 0.081), (-0.115, 0, 0.003, 0.079, 0.084)), trim, 10)
    if role and not civil and role not in ('captain', 'deckhand'):
        sleeve.oval((0, 0.086, -0.064), (0.039, 0.007, 0.016), vest, 8)
    store('sleeve_mesh', sleeve)

    arm = WorkerMesh()
    # A full elbow under the upper sleeve keeps the hinge covered at deep bends.
    arm.profile(
        (
            (-0.205, 0, 0.002, 0.041, 0.043),
            (-0.160, 0, 0.004, 0.046, 0.050),
            (-0.090, 0, 0.006, 0.061, 0.069),
            (-0.048, 0, 0.001, 0.064, 0.072),
            (-0.009, 0, -0.007, 0.060, 0.066),
            (0.025, 0, -0.010, 0.050, 0.048),
            (0.047, 0, -0.010, 0.025, 0.028),
        ),
        fabric,
        10,
    )
    arm.profile(
        ((-0.201, 0, 0.002, 0.043, 0.046), (-0.177, 0, 0.003, 0.047, 0.050)),
        fabric if civil or role in ('deckhand', 'diver') else trim,
        10,
    )
    if role == 'captain':
        for z, radius in ((-0.168, 0.049), (-0.157, 0.051), (-0.146, 0.053)):
            arm.profile(
                ((z, 0.0, 0.004, radius, radius + 0.005), (z + 0.005, 0.0, 0.004, radius + 0.0008, radius + 0.006)),
                trim,
                10,
            )
    store('forearm', arm)

    thigh = WorkerMesh()
    thigh.profile(
        (
            (-0.433, 0, 0.003, 0.044, 0.049),
            (-0.403, 0, 0.008, 0.069, 0.073),
            (-0.345, 0, 0.013, 0.073, 0.082),
            (-0.253, 0, 0.010, 0.087, 0.094),
            (-0.139, 0, 0, 0.103, 0.109),
            (-0.050, 0, -0.013, 0.111, 0.117),
            (0.029, 0, -0.010, 0.100, 0.102),
        ),
        trousers,
        10,
    )
    # The knee overlay follows the cloth and clears the shin as it rotates.
    if role in ('hull', 'mechanical', 'carpentry', 'construction', 'fire', 'marine_engineer', 'diver'):
        thigh.oval((0, 0.065, -0.356), (0.058, 0.026, 0.068), fabric, 10)
    store('trousers', thigh)

    shin = WorkerMesh()
    shin.profile(
        (
            (-0.363, 0, -0.006, 0.054, 0.058),
            (-0.277, 0, -0.012, 0.060, 0.065),
            (-0.188, 0, -0.017, 0.073, 0.084),
            (-0.123, 0, -0.019, 0.083, 0.091),
            (-0.080, 0, -0.010, 0.083, 0.084),
            (-0.030, 0, 0.003, 0.073, 0.076),
            (0.008, 0, 0.008, 0.065, 0.069),
            (0.028, 0, 0.008, 0.041, 0.043),
        ),
        trousers,
        10,
    )
    if not civil and role not in ('captain', 'deckhand', 'diver'):
        shin.profile(((-0.256, 0, -0.013, 0.065, 0.072), (-0.232, 0, -0.015, 0.069, 0.077)), trim, 10)

    sole, upper = '2D3639', '4F4B46'
    if civil or role in ('guard', 'naval_patrol', 'community_police', 'captain', 'deckhand', 'diver'):
        upper = '384448'
    # The sole defines a flat ground contact. Rings drift back over the
    # instep to form a full toe box, close-fitting heel and ankle opening.
    shin.profile(
        (
            (-0.455, 0, 0.053, 0.076, 0.136),
            (-0.449, 0, 0.052, 0.085, 0.144),
            (-0.430, 0, 0.052, 0.087, 0.144),
            (-0.423, 0, 0.051, 0.082, 0.141),
        ),
        sole,
        12,
    )
    shin.profile(
        (
            (-0.430, 0, 0.052, 0.084, 0.141),
            (-0.408, 0, 0.055, 0.085, 0.141),
            (-0.384, 0, 0.050, 0.082, 0.133),
            (-0.366, 0, 0.021, 0.072, 0.102),
            (-0.336, 0, -0.003, 0.065, 0.077),
            (-0.303, 0, -0.006, 0.064, 0.070),
            (-0.295, 0, -0.006, 0.058, 0.062),
        ),
        upper,
        12,
    )
    shin.profile(((-0.318, 0, -0.006, 0.065, 0.073), (-0.307, 0, -0.006, 0.066, 0.072)), sole, 12)
    store('boot_mesh', shin)

    bare_hands = ('guard', 'safety', 'architect', 'visitor', 'community_police', 'captain')
    if not role or civil or role in bare_hands:
        back = palm = skin
    elif role in ('hull', 'carpentry', 'fire'):
        back, palm = 'D8B88A', 'AE895F'
    elif role == 'electrical':
        back, palm = 'DBAE6F', 'BA8751'
    elif role == 'diver':
        back, palm = '40585B', '354448'
    elif role == 'deckhand':
        back, palm = 'C1A075', '846D52'
    else:
        back, palm = 'ADC3CC', '758E99'
    return tuple(tuple(hand_model(side, gripping, back, palm) for gripping in (False, True)) for side in (-1, 1))
