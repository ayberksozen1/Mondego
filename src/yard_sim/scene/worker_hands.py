"""Shared worker hands, in elbow coordinates with the grip centred 0.246 m below the elbow."""

from functools import cache

from panda3d.core import NodePath

from yard_sim.scene.worker_shapes import WorkerMesh


@cache
def hand_model(side, gripping, color, palm=None):
    back = color
    if palm is None:
        palm = back
    mesh = WorkerMesh()
    # The broad face runs from index finger to little finger. Offset the palm
    # towards the back of the hand to leave room for a handle inside the grip.
    mesh.profile(
        (
            (-0.268, side * 0.018, -0.002, 0.018, 0.036),
            (-0.251, side * 0.016, 0, 0.026, 0.047),
            (-0.233, side * 0.014, 0, 0.030, 0.047),
            (-0.211, side * 0.008, 0.002, 0.031, 0.041),
            (-0.189, side * 0.002, 0, 0.030, 0.031),
        ),
        back,
        10,
    )
    if palm != back:
        mesh.oval((-0.010 * side, 0, -0.237), (0.008, 0.039, 0.022), palm, 8)

    for y, length in ((0.034, 0.051), (0.011, 0.058), (-0.012, 0.053), (-0.034, 0.042)):
        knuckle_x = side * 0.019
        if gripping:
            # The first and second phalanges curve around opposing sides of
            # the handle and meet at the underside of the knuckle.
            mesh.profile(
                (
                    (-0.285, -side * 0.004, y, 0, 0),
                    (-0.278, -side * 0.004, y, 0.012, 0.012),
                    (-0.267, side * 0.009, y, 0.013, 0.013),
                    (-0.249, knuckle_x, y, 0.013, 0.012),
                ),
                back,
                7,
            )
            end_z = -0.276 + length * 0.38
            mesh.profile(
                (
                    (-0.283, -side * 0.005, y, 0.008, 0.008),
                    (-0.276, -side * 0.015, y, 0.013, 0.011),
                    (end_z, -side * 0.032, y * 0.91, 0.009, 0.009),
                    (end_z + 0.005, -side * 0.032, y * 0.91, 0, 0),
                ),
                palm,
                7,
            )
        else:
            end_z = -0.255 - length
            mesh.profile(
                (
                    (end_z, -side * 0.006, y * 1.04, 0, 0),
                    (end_z + 0.006, -side * 0.004, y * 1.04, 0.009, 0.009),
                    (-0.255 - length * 0.50, side * 0.011, y, 0.012, 0.012),
                    (-0.249, knuckle_x, y, 0.013, 0.012),
                ),
                back,
                7,
            )
    thumb_joint = (-side * 0.012, 0.054, -0.226)
    thumb_tip = (-side * 0.035, 0.023, -0.244) if gripping else (-side * 0.021, 0.053, -0.253)
    mesh.add_tube((side * 0.008, 0.030, -0.213), thumb_joint, 0.021, back, 7, 0.016)
    mesh.add_tube(thumb_joint, thumb_tip, 0.016, palm, 7, 0.011)
    root = NodePath('Curled hand' if gripping else 'Relaxed hand')
    mesh.attach_mesh(root, 'Palm, thumb and fingers')
    return root
