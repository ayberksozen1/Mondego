"""Coastal turf and the mown verge of the public road."""

import math

from panda3d.core import (
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    PNMImage,
    StringStream,
    Texture,
)

from yard_sim.resources import _read_media


def build_grass_surface(parent, shoreline, elevation, road_y):
    """Cover the original flat land with continuous world-aligned turf."""
    road_edge = road_y + 2.85
    mesh = GeomVertexData('Turf', GeomVertexFormat.getV3n3c4t2(), Geom.UHStatic)
    positions = GeomVertexWriter(mesh, 'vertex')
    normals = GeomVertexWriter(mesh, 'normal')
    colors = GeomVertexWriter(mesh, 'color')
    uvs = GeomVertexWriter(mesh, 'texcoord')
    triangles = GeomTriangles(Geom.UHStatic)
    for col, (x, shore_y) in enumerate(shoreline):
        # The verge gradually blends into the meadow. All vertices stay flush
        # with the original land, including beneath future buildings and paths.
        verge_width = 1.8 + 0.46 * math.sin(x * 0.15) + 0.29 * math.cos(x * 0.37)
        rows = (
            shore_y,
            (shore_y + road_y) / 2,
            road_y - 3.2,
            road_edge,
            road_edge + verge_width,
            road_edge + verge_width + 2.7,
            road_edge + 13,
            road_edge + 27,
            road_edge + 46,
            road_edge + 72,
            road_edge + 104,
            road_edge + 149,
            270.0,
        )
        for row, y in enumerate(rows):
            verge = 1.0 if row == 3 else 0.65 if row == 4 else 0.0
            field = 1.8 * math.sin(x * 0.096 + y * 0.065) + 1.6 * math.cos(x * 0.039 - y * 0.147)
            positions.addData3f(x, y, elevation)
            normals.addData3f(0, 0, 1)
            colors.addData4f(
                (181 + field - 13 * verge) / 255, (195 + field - 9 * verge) / 255, (170 + field - 11 * verge) / 255, 1
            )
            uvs.addData2f(x / 32.0, y / 32.0)
            if col and row:
                back = col * len(rows) + row
                left = back - len(rows)
                triangles.addVertices(left - 1, back - 1, back)
                triangles.addVertices(left - 1, back, left)

    surface = Geom(mesh)
    surface.addPrimitive(triangles)
    node = GeomNode('Seasonal coastal grass')
    node.addGeom(surface)
    turf = parent.attachNewNode(node)

    image = PNMImage()
    if not image.read(StringStream(_read_media('terrain/coastal-grass.png', binary=True)), 'coastal-grass.png'):
        raise ValueError('Cannot read the coastal grass texture')
    texture = Texture('Coastal turf')
    texture.load(image)
    texture.setWrapU(Texture.WMRepeat)
    texture.setWrapV(Texture.WMRepeat)
    texture.setMinfilter(Texture.FTLinearMipmapLinear)
    texture.setMagfilter(Texture.FTLinear)
    texture.setAnisotropicDegree(4)
    turf.setTexture(texture)
    return turf
