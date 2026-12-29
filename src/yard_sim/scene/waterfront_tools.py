"""Small pieces of working equipment carried by the sea-trial crew."""

from functools import lru_cache

from panda3d.core import NodePath

from yard_sim.scene.worker_shapes import WorkerMesh


@lru_cache(maxsize=1)
def wrist_computer():
    mesh = WorkerMesh()
    mesh.profile(((-0.183, 0.0, 0.003, 0.049, 0.053), (-0.157, 0.0, 0.004, 0.051, 0.056)), '303A3C')
    mesh.oval((0.0, 0.053, -0.169), (0.029, 0.011, 0.026), '445456')
    mesh.oval((0.0, 0.062, -0.169), (0.022, 0.004, 0.019), 'AFCAA6')
    mesh.add_box(-0.004, 0.066, -0.170, 0.019, 0.002, 0.004, '435758')
    return mesh.attach_mesh(NodePath('Dive kit'), 'Wrist dive computer')


@lru_cache(maxsize=1)
def heaving_line():
    # The right palm holds the working end. The other hand takes a bight to its left.
    points = (
        (0.004, 0.003, -0.099),
        (0.011, 0.004, -0.046),
        (0.0, 0.0, 0.0),
        (-0.040, 0.007, -0.045),
        (-0.093, 0.012, -0.072),
        (-0.137, 0.012, -0.076),
        (-0.182, 0.006, -0.047),
        (-0.226, 0.0, 0.0),
        (-0.241, 0.009, -0.058),
        (-0.254, 0.011, -0.127),
        (-0.267, 0.003, -0.187),
    )
    mesh = WorkerMesh()
    for start, end in zip(points, points[1:]):
        mesh.add_tube(start, end, 0.009, 'C8A474', 7)
    mesh.add_tube(points[0], (0.005, 0.003, -0.083), 0.010, '685B50', 7)
    return mesh.attach_mesh(NodePath('Mooring gear'), 'Working bight of heaving line')
