"""Catalogue illustrations and activity cards drawn throughout the menus."""

import base64

from panda3d.core import (
    CardMaker,
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    NodePath,
    PNMImage,
    Point2,
    StringStream,
    Texture,
    TransparencyAttrib,
)

from yard_sim.catalogs.facilities import SUPPORT_BUILDINGS
from yard_sim.catalogs.policies import SHIFTS
from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS
from yard_sim.catalogs.trades import ROLES
from yard_sim.resources import localized_text
from yard_sim.ui.artwork import (
    _GALLERY_ATLASES,
    _GALLERY_REGIONS,
    _MANAGEMENT_ATLAS_REGIONS,
    _OPERATIONS_PANEL_REGIONS,
    _PANELS_THEMES,
    _STAFF_ATLAS_INDEX,
    _YARD_THEMES,
)
from yard_sim.ui.palette import ART_PAPER
from yard_sim.ui.research_art_regions import RESEARCH_ART_REGIONS


class YardGallery:
    """Draw catalogue illustrations and activity cards throughout the menus."""

    SCENE_PALETTES = {
        # Shadow and daylight on the surface behind each illustration.
        'operation': ('57564E', '7D7B71'),
        'vessel': ('565957', '7D807B'),
        'material': ('615C51', '847D6F'),
        'building': ('5C594F', '807C70'),
        'environment': ('515447', '777B68'),
        'safety': ('655B49', '8C7E63'),
        'finance': ('696359', '938D7C'),
        'journal': ('736C5C', '9B927E'),
        'certificate_card': ('726A58', 'A09883'),
        'route': ('575952', '7F8077'),
        'help': ('645F54', '8A8376'),
        'harbor': ('565853', '7D7E74'),
    }
    SCENE_CATEGORIES = {
        'operations': 'operation',
        'boat': 'vessel',
        'vessel_catalogue': 'vessel',
        'contracts': 'vessel',
        'production': 'vessel',
        'resource': 'material',
        'yard_staff': 'person',
        'worker': 'person',
        'crew': 'person',
        'project_activities': 'building',
        'certificate': 'certificate_card',
        'trial': 'sea',
        'voyage_index': 'route',
        'travel': 'route',
    }
    PORTRAIT_KEYS = {
        'admin_role': ('admin-role', 'accountant'),
        'project_specialist': ('project-specialist', 'mechanical'),
        'technical_role': ('technical-role', 'hull'),
        'sea_crew': ('sea-crew', 'captain'),
        'career': ('career', 'hull-intern'),
    }

    def __init__(self, hud):
        self.hud = hud
        self.bottom_profiles = {}
        self.frame_panels = {}
        self.atlas_textures = {}

    @staticmethod
    def _atlas_variant_key(kind, variant):
        item_key = str(kind).lower()
        item_key = YardGallery.SCENE_CATEGORIES.get(item_key, item_key)
        if item_key == 'lighthouse':
            return 'building', f'lighthouse-{variant or 0}'
        if item_key == 'facility_art':
            return 'building', variant
        if item_key == 'yard_board':
            return _YARD_THEMES[variant], f'yard-board-{variant}'
        if item_key == 'research_tech':
            item = f'research-topic-{variant}'
            return ('research', item) if item in RESEARCH_ART_REGIONS else ('building', 'campus-research-1')
        if item_key == 'finance_art':
            return 'finance', f'finance-books-{variant}'
        if item_key == 'operations_art':
            key = f'operation-panel-{variant}'
            return 'operation', key if key in _OPERATIONS_PANEL_REGIONS else 'operation-crane'
        if item_key == 'panel_art':
            if variant == 'capacity':
                return 'building', 'panel-wide-capacity'
            return _PANELS_THEMES[variant], f'panel-{variant}'
        if item_key in YardGallery.PORTRAIT_KEYS:
            prefix, default = YardGallery.PORTRAIT_KEYS[item_key]
            if item_key == 'career' and isinstance(variant, (list, tuple)) and len(variant) == 2:
                variant = f'{variant[0]}-{variant[1]}'
            item = f'{prefix}-{variant}'
            return 'crew_portrait', item if item in _GALLERY_REGIONS else f'{prefix}-{default}'
        if item_key == 'crew_activity':
            item = f'crew-{variant}'
            theme_choice = 'finance' if variant == 'wages' else 'crew_portrait'
            return theme_choice, item if item in _STAFF_ATLAS_INDEX else 'crew-hiring'
        if item_key == 'supply_art':
            item = f'supply-{variant}'
            return 'material', item if item in _GALLERY_REGIONS else 'supply-production'
        if item_key == 'workshop_art':
            workshop, level = variant if isinstance(variant, (tuple, list)) else (variant, 1)
            key = f'{workshop}-workshop-{level}'
            return 'building', key if key in _GALLERY_REGIONS else 'fabrication-workshop-1'
        if item_key == 'painting_workshop':
            return 'building', f'painting-workshop-{variant}'
        if item_key == 'support_facility':
            key, level = variant if isinstance(variant, (tuple, list)) else (variant, 1)
            if key not in SUPPORT_BUILDINGS:
                key = 'research'
            level = max(1, min(len(SUPPORT_BUILDINGS[key]['levels']), level)) if type(level) is int else 1
            return 'building', f'campus-{key}-{level}'
        upgrade_level = 0
        if isinstance(variant, (tuple, list)) and variant:
            if len(variant) > 1:
                try:
                    upgrade_level = max(0, min(2, int(variant[1])))
                except (ValueError, TypeError):
                    upgrade_level = 0
            variant = variant[0]
        v = str(variant or '').lower()
        if item_key == 'v13dock':
            return 'building', 'infra-dock-' + (v if v in ('0', '1', '2', '3') else '0')
        if item_key == 'green_installation':
            return 'building', 'green-' + (v if v in GREEN_INSTALLATIONS else 'treatment')
        if item_key == 'v13shift':
            return 'operation', 'infra-shift-' + (v if v in SHIFTS else 'normal')
        if item_key == 'sketch':
            if v in ('paint', 'workshop'):
                return 'building', 'painting-workshop-1' if v == 'paint' else 'fabrication-workshop-1'
            name = 'sketch-' + v
            theme_choice = {
                'quality': 'certificate_card',
                'invoice': 'finance',
                'loyalty': 'vessel',
                'leave': 'person',
                'intern': 'person',
                'air': 'environment',
                'tree_planting': 'environment',
            }.get(v, 'operation')
            return (theme_choice, name) if name in _MANAGEMENT_ATLAS_REGIONS else ('harbor', 'harbor')
        if item_key == 'operation':
            v = {'travel_lift': 'crane', 'forklift': 'logistics'}.get(v, v)
            return item_key, 'operation-' + (v if v in ('crane', 'logistics', 'truck') else 'crane')
        if item_key in ('vessel', 'material'):
            name = f'{item_key}-{v}'
            if name in _GALLERY_REGIONS:
                return item_key, name
            return item_key, 'vessel-service' if item_key == 'vessel' else 'material-aluminium'
        if item_key == 'person':
            if v in ROLES:
                return 'crew_portrait', f'technical-role-{v}'
            role = {
                'engineer': 'technical-role-naval_engineer',
                'safety': 'technical-role-safety',
                'foreman': 'career-hull-senior',
                'welder': 'technical-role-hull',
                'worker': 'technical-role-hull',
            }.get(v)
            if role:
                return 'crew_portrait', role
            return 'crew_portrait', 'crew-safety_training' if v == 'training' else 'crew-hiring'
        if item_key in ('building', 'inventory'):
            if item_key == 'inventory':
                v = 'inventory'
            v = {
                'warehouse': 'inventory',
                'office': 'administration',
                'officebuilding': 'administration',
                'docks': 'dock',
                'bay': 'dock',
            }.get(v, v)
            if v == 'crane':
                upgrade_level = 0
            return 'building', 'building-' + (
                v if v in ('workshop', 'inventory', 'administration', 'crane', 'dock') else 'workshop'
            ) + str(upgrade_level)
        if item_key == 'environment':
            v = {
                'normal': 'clean',
                'water': 'clean',
                'restoration': 'recycling',
                'recovery': 'recycling',
                'reduced': 'polluted',
            }.get(v, v)
            return item_key, 'environment-' + (v if v in ('clean', 'polluted', 'recycling', 'energy') else 'clean')
        if item_key == 'safety':
            return item_key, 'risk' if v in ('reduced', 'risk') else 'safety'
        if item_key == 'sea':
            return 'environment', 'environment-sea'
        return (item_key, item_key) if item_key in YardGallery.SCENE_PALETTES else ('harbor', 'harbor')

    def _load_scene_art(self, atlas):
        if atlas not in self.atlas_textures:
            data, _ = _GALLERY_ATLASES[atlas]
            rendered_image = PNMImage()
            if not rendered_image.read(StringStream(base64.b85decode(data)), 'gallery.png'):
                raise RuntimeError(localized_text('yard_gallery.load_image.1'))
            if not self.hud.app.win.getGsg().getSupportsTexNonPow2():
                # The artwork rectangles use a top-left origin. Extend only
                # the right and bottom so the rectangles keep their coordinates.
                width, height = rendered_image.getXSize(), rendered_image.getYSize()
                right, bottom = Texture.upToPower2(width) - width, Texture.upToPower2(height) - height
                if right or bottom:
                    rendered_image.expandBorder(0, right, bottom, 0, (0, 0, 0, 0))
            atlas_texture = Texture('Shipyard thumbnails')
            atlas_texture.load(rendered_image)
            atlas_texture.setMinfilter(Texture.FTLinearMipmapLinear)
            atlas_texture.setMagfilter(Texture.FTLinear)
            atlas_texture.setWrapU(Texture.WMClamp)
            atlas_texture.setWrapV(Texture.WMClamp)
            self.atlas_textures[atlas] = atlas_texture, rendered_image.getXSize(), rendered_image.getYSize()
        return self.atlas_textures[atlas]

    def _atlas_card_backdrop(self, theme_choice):
        if theme_choice in self.bottom_profiles:
            return self.bottom_profiles[theme_choice]
        shadow, daylight = map(bytes.fromhex, self.SCENE_PALETTES[theme_choice])
        data = GeomVertexData('Gallery backdrop', GeomVertexFormat.getV3c4(), Geom.UHStatic)
        pos = GeomVertexWriter(data, 'vertex')
        color = GeomVertexWriter(data, 'color')
        # A matte surface in diffuse light from the upper left. The object and
        # any contact shadow belong to its own illustration.
        for x, y, light in ((0, 0, 1), (1, 0, 0.60), (0, 1, 0.40), (1, 1, 0)):
            pos.addData3(x, 0, -y)
            rgb = [(lo + (hi - lo) * light) / 255 for lo, hi in zip(shadow, daylight)]
            color.addData4(*rgb, 1)
        tris = GeomTriangles(Geom.UHStatic)
        tris.addVertices(0, 3, 1)
        tris.addVertices(0, 2, 3)
        mesh = Geom(data)
        mesh.addPrimitive(tris)
        node = GeomNode('Studio lighting')
        node.addGeom(mesh)
        model_template = NodePath(node)
        model_template.setTwoSided(True)
        self.bottom_profiles[theme_choice] = model_template
        return model_template

    def draw(self, x, y, w, h, kind, variant=None):
        if w <= 0 or h <= 0:
            return None
        theme_choice, key = self._atlas_variant_key(kind, variant)
        atlas, (px, py, width, height) = _GALLERY_REGIONS[key]
        building = theme_choice == 'building' and key != 'certificate'
        studio_card = (
            building
            or theme_choice in ('person', 'crew_portrait', 'material', 'research')
            or atlas.endswith('_portraits')
            or key.startswith('vessel-')
        )
        if studio_card:
            self.hud.rect(x, y, w, h, ART_PAPER)
        else:
            background_color = self._atlas_card_backdrop(theme_choice).copyTo(self.hud.layer)
            background_color.setScale(w, 1, h)
            self.hud._place(background_color, x, y)
        if key not in self.frame_panels:
            atlas_texture, aw, ah = self._load_scene_art(atlas)
            cm = CardMaker('Illustration ' + key)
            cm.setFrame(0, 1, -1, 0)
            cm.setUvRange(
                Point2((px + 0.5) / aw, 1 - (py + height - 0.5) / ah),
                Point2((px + width - 0.5) / aw, 1 - (py + 0.5) / ah),
            )
            model_template = NodePath(cm.generate())
            model_template.setTexture(atlas_texture)
            model_template.setTransparency(TransparencyAttrib.MAlpha)
            self.frame_panels[key] = model_template
        portrait = theme_choice == 'crew_portrait'
        fit = min(w / width, h / height) if portrait else min(w * 0.92 / width, h * 0.91 / height)
        dw, dh = width * fit, height * fit
        scene_object = self.frame_panels[key].copyTo(self.hud.layer)
        scene_object.setScale(dw, 1, dh)
        top = y + h - dh if portrait else y + (h - dh) / 2
        return self.hud._place(scene_object, x + (w - dw) / 2, top)
