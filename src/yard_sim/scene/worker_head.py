"""Faces and protective headwear for the articulated quay and workshop crew."""

from yard_sim.scene.worker_shapes import WorkerMesh

_LENSES = {
    'hull': 'A6BCC2',
    'laminate': '8BB9B1',
    'electrical': 'B0C7CA',
    'carpentry': 'CCAE7B',
    'fire': '9CC3BA',
    'trial': '96ACBA',
}
RESPIRATOR_ROLES = ('laminate', 'fire')


def _eyewear(mesh, lens):
    """Follow the cheeks around to the temples, leaving the bridge over the nose."""
    for side in (-1, 1):
        for inset, tint, depth in ((0.0, '3E4F53', 0.0), (0.005, lens, 0.0018)):
            stations = (
                (0.008 + inset, 0.127 + inset, 0.170 - inset),
                (0.043, 0.131 + inset, 0.179 - inset),
                (0.079, 0.133 + inset, 0.178 - inset),
                (0.113 - inset, 0.144 + inset, 0.168 - inset),
            )
            edges = []
            for x, bottom, top in stations:
                y = 0.149 - 0.052 * (x / 0.113) ** 2 + depth
                edges.append(((side * x, y, bottom), (side * x, y, top)))
            for (a, b), (c, d) in zip(edges, edges[1:]):
                mesh.face((a, b, d, c) if side > 0 else (c, d, b, a), tint)
        mesh.add_tube((side * 0.109, 0.102, 0.158), (side * 0.121, -0.014, 0.159), 0.005, '465659')
    mesh.add_tube((-0.017, 0.146, 0.161), (0.017, 0.146, 0.161), 0.006, '465659')


def _hard_hat(mesh, color, trim):
    # A thin brim projects further over the face. The shell curves back to the nape.
    mesh.profile(
        (
            (0.214, 0.0, 0.023, 0.149, 0.173),
            (0.220, 0.0, 0.023, 0.163, 0.184),
            (0.226, 0.0, 0.021, 0.162, 0.184),
            (0.231, 0.0, 0.009, 0.153, 0.168),
        ),
        color,
        16,
    )
    mesh.profile(
        (
            (0.224, 0.0, -0.005, 0.150, 0.157),
            (0.252, 0.0, -0.005, 0.157, 0.163),
            (0.278, 0.0, -0.008, 0.152, 0.157),
            (0.304, 0.0, -0.013, 0.133, 0.143),
            (0.325, 0.0, -0.014, 0.095, 0.111),
            (0.335, 0.0, -0.015, 0.048, 0.067),
            (0.338, 0.0, -0.015, 0.014, 0.022),
        ),
        color,
        16,
    )
    mesh.oval((0.0, -0.008, 0.328), (0.024, 0.106, 0.016), color)
    mesh.oval((0.0, -0.162, 0.257), (0.037, 0.007, 0.010), trim, 8)


def hard_hat_band(color):
    """Apply the employment stripe along the shell at the same sixteen meridians."""
    mesh = WorkerMesh()
    mesh.profile(((0.256, 0.0, -0.0055, 0.1577, 0.1636), (0.272, 0.0, -0.0073, 0.1546, 0.1600)), color, 16)
    return mesh


def _peaked_cap(mesh, role, color):
    naval = role in ('naval_patrol', 'captain')
    band = '2D414E' if naval else '3A4F5C'
    mesh.profile(
        ((0.213, 0.0, -0.004, 0.132, 0.145), (0.232, 0.0, -0.004, 0.141, 0.153), (0.254, 0.0, -0.006, 0.143, 0.154)),
        band,
    )
    mesh.oval((0.0, 0.119, 0.216), (0.126, 0.080, 0.012), band, 12)
    width = 0.162 if naval else 0.144
    mesh.profile(
        (
            (0.242, 0.0, -0.009, 0.139, 0.149),
            (0.262, 0.0, -0.014, width, 0.161),
            (0.284, 0.0, -0.020, width * 0.96, 0.149),
            (0.301, 0.0, -0.019, width * 0.75, 0.125),
            (0.311, 0.0, -0.016, 0.058, 0.068),
        ),
        color,
    )
    if naval or role == 'community_police':
        mesh.oval((0.0, 0.147, 0.245), (0.016, 0.005, 0.020), 'C9AE76', 8)
    if role == 'captain':
        # A gold chin strap lies along the cap above the black peak.
        for side in (-1, 1):
            mesh.add_tube((0.0, 0.148, 0.233), (side * 0.076, 0.122, 0.237), 0.006, 'C6A063', 7)
            mesh.add_tube((side * 0.076, 0.122, 0.237), (side * 0.123, 0.065, 0.243), 0.006, 'C6A063', 7)


def _watch_cap(mesh, color):
    mesh.profile(
        (
            (0.197, 0.0, -0.005, 0.130, 0.144),
            (0.223, 0.0, -0.005, 0.136, 0.150),
            (0.250, 0.0, -0.011, 0.129, 0.142),
            (0.273, 0.0, -0.016, 0.109, 0.125),
            (0.294, 0.0, -0.023, 0.076, 0.091),
            (0.305, 0.0, -0.028, 0.035, 0.043),
        ),
        color,
        16,
    )
    mesh.profile(
        (
            (0.182, 0.0, -0.005, 0.126, 0.143),
            (0.188, 0.0, -0.005, 0.136, 0.150),
            (0.213, 0.0, -0.005, 0.138, 0.151),
            (0.221, 0.0, -0.006, 0.133, 0.148),
        ),
        '975639',
        16,
    )


def _dive_hood(mesh, color):
    # The low sections close behind the ears but leave the face and jaw exposed.
    mesh.profile(
        (
            (0.025, 0.0, -0.043, 0.074, 0.076),
            (0.061, 0.0, -0.045, 0.098, 0.087),
            (0.101, 0.0, -0.046, 0.114, 0.096),
            (0.140, 0.0, -0.041, 0.125, 0.106),
            (0.177, 0.0, -0.031, 0.126, 0.119),
            (0.205, 0.0, -0.010, 0.128, 0.145),
            (0.229, 0.0, -0.010, 0.126, 0.145),
            (0.252, 0.0, -0.014, 0.112, 0.133),
            (0.273, 0.0, -0.014, 0.088, 0.102),
            (0.287, 0.0, -0.013, 0.034, 0.047),
        ),
        color,
        16,
    )
    # At dockside the mask is raised. Its rim, gasket and side strap are separate
    # from the eyes below so the face still reads when the crew member turns.
    mesh.profile(((0.203, 0.0, -0.006, 0.131, 0.146), (0.218, 0.0, -0.009, 0.131, 0.148)), '59736D', 16)
    mesh.oval((0.0, 0.130, 0.222), (0.116, 0.025, 0.033), '283B3D', 14)
    for side in (-1, 1):
        x = side * 0.054
        mesh.oval((x, 0.131, 0.222), (0.062, 0.021, 0.034), '192D31', 12)
        mesh.oval((x, 0.146, 0.223), (0.050, 0.013, 0.024), '70A4AE', 12)
        mesh.add_tube((side * 0.090, 0.146, 0.232), (side * 0.052, 0.157, 0.239), 0.003, 'A4C8C5', 6)
    mesh.oval((0.0, 0.143, 0.212), (0.014, 0.016, 0.014), '344B4C', 8)


def _hair(mesh, style, color):
    # Moving the low sections towards the nape gives an unbroken curved hairline
    # that rises over the temples and keeps the eyebrows exposed.
    part = (0.003, -0.003, 0.005, -0.004)[style]
    mesh.profile(
        (
            (0.102, 0.0, -0.068, 0.069, 0.074),
            (0.127, 0.0, -0.059, 0.099, 0.102),
            (0.151, 0.0, -0.049, 0.114, 0.117),
            (0.178, 0.0, -0.033, 0.124, 0.132),
            (0.202, part, -0.012, 0.130, 0.149),
            (0.224, part, -0.009, 0.128, 0.149),
            (0.249, 0.0, -0.012, 0.114, 0.134),
            (0.269, -0.004, -0.012, 0.082, 0.098),
            (0.281, -0.006, -0.009, 0.030, 0.047),
        ),
        color,
        16,
    )
    # The nape joins the hairline from inside the cut.
    if style == 1:
        mesh.oval((0.018, -0.135, 0.111), (0.047, 0.041, 0.054), color, 8)
    elif style == 3:
        for side in (-1, 1):
            mesh.oval((side * 0.103, -0.047, 0.148), (0.029, 0.057, 0.065), color, 8)


def _add_respirator(mesh):
    mesh.profile(
        (
            (0.037, 0.0, 0.116, 0.025, 0.017),
            (0.054, 0.0, 0.127, 0.049, 0.030),
            (0.080, 0.0, 0.129, 0.073, 0.045),
            (0.102, 0.0, 0.131, 0.068, 0.045),
            (0.118, 0.0, 0.135, 0.045, 0.038),
            (0.139, 0.0, 0.132, 0.020, 0.025),
        ),
        'CFD7C8',
        12,
    )
    for side in (-1, 1):
        joint = (side * 0.069, 0.159, 0.079)
        mesh.add_tube((side * 0.053, 0.139, 0.078), joint, 0.024, '475C60', 10)
        mesh.add_tube(joint, (side * 0.078, 0.184, 0.080), 0.031, '6C8889', 10, 0.032)
        mesh.add_tube((side * 0.078, 0.184, 0.080), (side * 0.080, 0.190, 0.080), 0.032, '97ABAA', 10, 0.027)
        mesh.add_tube((side * 0.060, 0.119, 0.100), (side * 0.113, 0.028, 0.116), 0.006, '67736E', 6)
        mesh.add_tube((side * 0.113, 0.028, 0.116), (side * 0.113, -0.039, 0.133), 0.006, '67736E', 6)


def paint_respirator():
    mesh = WorkerMesh()
    _add_respirator(mesh)
    return mesh


def worker_head(style, civil, role, skin, headwear, trim):
    mesh = WorkerMesh()
    jaw = (0.089, 0.081, 0.085, 0.094)[style]
    mesh.profile(
        (
            (0.013, 0.0, 0.037, 0.038, 0.046),
            (0.026, 0.0, 0.032, 0.062, 0.072),
            (0.050, 0.0, 0.024, jaw, 0.094),
            (0.084, 0.0, 0.013, 0.103, 0.111),
            (0.119, 0.0, 0.005, 0.119, 0.126),
            (0.150, 0.0, 0.001, 0.120, 0.132),
            (0.182, 0.0, -0.003, 0.118, 0.136),
            (0.212, 0.0, -0.006, 0.121, 0.139),
            (0.237, 0.0, -0.011, 0.114, 0.133),
            (0.256, 0.0, -0.012, 0.090, 0.113),
            (0.270, 0.0, -0.010, 0.050, 0.065),
        ),
        skin,
        16,
    )
    for side in (-1, 1):
        mesh.oval((side * 0.116, -0.010, 0.127), (0.018, 0.027, 0.038), skin, 8)

    lens = _LENSES.get(role)
    if lens:
        _eyewear(mesh, lens)
    else:
        brow = ('584034', '493730', '59443A', '47382F')[style]
        for side in (-1, 1):
            # Keep the whites subdued at the scale of a crew card.
            lid = (
                (side * 0.026, 0.130, 0.149),
                (side * 0.043, 0.127, 0.155),
                (side * 0.054, 0.122, 0.155),
                (side * 0.070, 0.113, 0.151),
                (side * 0.052, 0.123, 0.146),
                (side * 0.043, 0.127, 0.146),
            )
            mesh.face(lid if side > 0 else lid[::-1], 'C9B6A6')
            mesh.oval((side * 0.048, 0.126, 0.151), (0.0070, 0.0028, 0.0055), '463E38', 8)
            mesh.add_tube((side * 0.028, 0.130, 0.169), (side * 0.049, 0.123, 0.174), 0.004, brow, 7, 0.005)
            mesh.add_tube((side * 0.049, 0.123, 0.174), (side * 0.070, 0.110, 0.170), 0.005, brow, 7, 0.002)

    if role in RESPIRATOR_ROLES:
        _add_respirator(mesh)
    else:
        mesh.profile(
            (
                (0.095, 0.0, 0.128, 0.010, 0.007),
                (0.101, 0.0, 0.136, 0.021, 0.014),
                (0.108, 0.0, 0.143, 0.024, 0.018),
                (0.115, 0.0, 0.144, 0.021, 0.020),
                (0.124, 0.0, 0.138, 0.016, 0.018),
                (0.141, 0.0, 0.130, 0.012, 0.013),
                (0.160, 0.0, 0.127, 0.010, 0.006),
            ),
            skin,
            12,
        )
        mouth = ('94664F', '735345', '946E58', '83583F')[style]
        mesh.oval((0.0, 0.123, 0.077), (0.029, 0.006, 0.0045), mouth, 8)

    if civil:
        _hair(mesh, style, headwear)
    elif role in ('guard', 'community_police', 'naval_patrol', 'captain'):
        _peaked_cap(mesh, role, headwear)
    elif role == 'deckhand':
        _watch_cap(mesh, headwear)
    elif role == 'diver':
        _dive_hood(mesh, headwear)
    else:
        _hard_hat(mesh, headwear, trim)
    if role in ('hull', 'carpentry', 'marine_engineer'):
        for side in (-1, 1):
            mesh.oval((side * 0.131, -0.013, 0.136), (0.029, 0.042, 0.057), '405461', 10)
            mesh.oval((side * 0.153, -0.013, 0.136), (0.013, 0.029, 0.040), '7B8273', 8)
    if role == 'guard':
        mesh.oval((0.126, -0.009, 0.143), (0.016, 0.015, 0.026), '405461', 8)
    return mesh
