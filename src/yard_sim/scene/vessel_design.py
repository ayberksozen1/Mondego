"""Vessel design rendering for the 3D harbor."""

import math

from yard_sim.catalogs.facilities import (
    CIVIL_SUBMERSIBLES,
    LARGE_NAVAL_SERVICE_TYPES,
    NAVAL_FLAGSHIP_BUILD_TYPE,
)
from yard_sim.catalogs.vessels import BOAT_TYPES, FLOATING_HOMES, MOTORLESS_BOATS, SAILING_DINGHIES
from yard_sim.scene import (
    auxiliary_hulls,
    craft_fishing,
    craft_flagship_yacht,
    craft_flagships,
    craft_leisure_small,
    craft_passenger,
    craft_vehicle_ferry,
    leisure_hulls,
)
from yard_sim.scene.craft_light import draw_light_craft
from yard_sim.scene.craft_workboats import build_workboat_fittings, build_workboat_superstructure
from yard_sim.scene.vessel_decks import _LeisureDecks
from yard_sim.scene.vessel_mesh import _VesselMesh
from yard_sim.scene.vessel_navy import _NavalDesign
from yard_sim.scene.vessel_stations import _HullStations
from yard_sim.scene.vessel_submarines import _SubmarineDesign


class _NavalArchitecture(_HullStations, _LeisureDecks, _SubmarineDesign, _NavalDesign):
    "Hull with separate keel, bilge, rubbing strake, sheer strake, and sheer line."

    MODEL_PALETTE = {
        # Scene length in meters, normalized half-beam, hull color, trim color, and deck color.
        'service': (8.1, 1.66, '373D39', 'D98129', '878A80'),
        'fishing': (10.3, 1.79, '973D31', 'ECD9B9', 'A98059'),
        'electric': (9.3, 1.99, 'E6E4DC', 'BC733D', 'B8B3A7'),
        'patrol': (12.0, 1.51, '3A4B57', 'D39F42', '757775'),
        'yacht': (15.6, 1.36, 'E7E2D6', '736A61', 'C19C70'),
        'steel_workboat': (14.0, 1.73, '7C807E', 'C69732', '6E7069'),
        'wood_launch': (8.2, 1.47, '8F5034', 'E2C196', 'B07549'),
        'harbor_rib': (6.0, 1.875, '313331', 'CF6A31', '92928B'),
        'day_cruiser': (8.5, 1.647, '783F3E', 'E4D8C1', 'D3CBB8'),
        'rescue_launch': (10.5, 1.595, 'CC5D24', 'E2CF76', '62635D'),
        'electric_taxi': (7.5, 1.627, 'F0EBDF', '8A383D', 'BCA88E'),
        'coastal_ferry': (20.0, 1.50, '383C43', 'B64E3D', 'ADA99A'),
        'harbor_tug': (22.0, 1.545, '373630', 'D49636', '766056'),
        'coastal_freighter': (29.0, 1.379, '71392E', 'E9DDC3', '9F6646'),
        'car_ferry': (32.0, 1.438, '903F32', 'DAA935', '787970'),
        'fishing_skiff': (5.0, 1.86, 'ABB0AE', '743C31', 'B1A894'),
        'motor_yacht_22': (22.0, 1.295, 'E8DFCB', '6D5E50', 'B08761'),
        'motor_yacht_28': (28.0, 1.184, 'E9E7DF', '545651', 'BE9A74'),
        'motor_yacht_35': (35.0, 1.121, 'EEEDE5', 'AD9C80', 'C8A77C'),
        'electric_cat_9': (9.0, 2.111, 'DBDAD0', '495455', 'B8B5AB'),
        'pilot_boat_14': (14.0, 1.518, '35343A', 'E2772E', '939186'),
        'superyacht_42': (42.0, 1.048, '46494A', 'C0AB8B', 'AD8F6A'),
        'superyacht_55': (55.0, 0.918, '22374B', 'CDB57C', 'C3A177'),
        'canoe_3': (3.0, 1.40, '973F32', '4D473C', '73513A'),
        'pedalo_4': (4.0, 2.0875, 'D2A236', '9D412E', 'E9DCC1'),
        'sailing_yacht_12': (12.0, 1.55, 'ECE9DF', '324653', 'B99A71'),
        'crew_cat_18': (18.0, 1.744, 'C5682E', 'ECBC6B', '83847D'),
        'buoy_tender_24': (24.0, 1.53125, '454642', 'C58D2D', '77796D'),
        'research_vessel_48': (48.0, 1.03125, '8E443A', 'D4C79F', '84837A'),
        'floating_home_6': (6.0, 2.617, '463D32', 'CC9D69', 'A17956'),
        'floating_home_11': (11.0, 2.136, '464844', 'BAAC8F', 'A88B66'),
        'dive_boat_7': (7.0, 1.893, 'E0DCCC', 'AB4432', 'A5A499'),
        'dive_boat_15': (15.0, 1.65, 'B2B5B0', 'BE642D', '80847E'),
        'training_dinghy': (2.30, 2.4565, 'E3DEC9', 'CB964B', 'CEB890'),
        'racing_dinghy': (4.23, 1.6194, 'D9D9CE', '994E36', 'C9C6B8'),
        'coastal_patrol_13': (13.0, 1.308, 'E4E2D8', '994632', '8A8C85'),
        'dock_tug_17': (17.0, 1.559, '514539', 'D2A757', '866C55'),
        'fireboat_21': (21.0, 1.452, 'A73129', 'E7C49B', '72736D'),
        'sea_ambulance_12': (12.0, 1.458, 'EDEBE0', 'AB302A', 'A8A9A1'),
        'campus_research_17': (17.0, 1.412, 'EBE7DA', '344D59', 'A7A69B'),
        'navy_patrol_16': (16.0, 1.3125, '737976', 'A1A4A0', '636563'),
        'navy_patrol_24': (24.0, 6.2 / 4.8, '666B6B', '949996', '5C5F5E'),
        'navy_training_26': (26.0, 6.8 / 5.2, '8A8D87', 'B2A18B', 'A99172'),
        'navy_logistics_32': (32.0, 1.375, '7C7E78', 'C3A779', '6E716B'),
        'navy_survey_29': (29.0, 7.4 / 5.8, '929791', 'D0B68A', '757971'),
        'navy_rescue_34': (34.0, 9.2 / 6.8, '797E7A', 'BD7048', '797D75'),
        'navy_support_44': (44.0, 10.5 / 8.8, '737878', 'A1A5A1', '616663'),
        'navy_hospital_36': (36.0, 9.3 / 7.2, 'E9E8DB', 'AB3937', '989B8F'),
        'navy_ocean_research_41': (41.0, 9.4 / 8.2, '858985', 'C6AA72', '6B716E'),
        'navy_fleet_logistics_46': (46.0, 10.9 / 9.2, '757974', 'B89E75', '6B6D66'),
        NAVAL_FLAGSHIP_BUILD_TYPE: (50.0, 1.075, '8C908C', 'B9BCB5', '6C706D'),
        'navy_sub_25': (25.0, 0.96, '323434', '696D69', '424544'),
        'tourist_sub_16': (16.0, 1.08125, 'F0DD8E', 'BD934F', 'E3D6AC'),
        'bathyscaphe_10': (10.0, 1.99, 'CF922F', '454948', 'C6AE87'),
        'pilot': (10.5, 1.78, '303839', 'DE6B28', 'BAA585'),
        **leisure_hulls.palette(BOAT_TYPES),
        **auxiliary_hulls.palette(BOAT_TYPES),
    }
    NAVAL_SURFACE_TYPES = {
        'navy_patrol_16',
        'navy_patrol_24',
        'navy_training_26',
        'navy_logistics_32',
        'navy_survey_29',
        'navy_rescue_34',
        'navy_support_44',
    } | LARGE_NAVAL_SERVICE_TYPES
    RAKED_ENDS = {**leisure_hulls.END_SHAPES, **auxiliary_hulls.END_SHAPES}
    NAVY_BRIDGES = {
        'navy_patrol_16': (-0.66, 2.83, 1.82, 0.84, 0.83, 'ABA9A4', 'BAB8B3'),
        'navy_patrol_24': (-0.81, 3.89, 1.95, 0.85, 0.80, 'A4A29D', 'C2C0BB'),
        'navy_training_26': (-1.71, 2.70, 1.84, 0.89, 0.98, 'D4D2CD', 'CBBF9E'),
        'navy_logistics_32': (2.54, 3.10, 2.07, 0.92, 0.92, 'C7C5C0', 'BCBAB5'),
        'navy_survey_29': (-1.30, 3.31, 1.89, 0.86, 0.99, 'D1CFCA', 'C7C5C0'),
        'navy_rescue_34': (-0.79, 4.13, 2.06, 0.87, 0.84, 'D2D0CB', 'E1DFDA'),
        'navy_support_44': (-0.71, 4.13, 1.98, 0.88, 0.73, 'C1BFBA', 'C8C6C1'),
        'navy_hospital_36': (-0.55, 5.98, 1.98, 0.93, 0.72, 'E1E7E7', 'D9D7D2'),
        'navy_ocean_research_41': (-1.62, 4.01, 2.01, 0.89, 0.81, 'C9C7C2', 'B8B6B1'),
        'navy_fleet_logistics_46': (2.57, 3.29, 2.04, 0.95, 0.96, 'C1BFBA', 'B1AFAA'),
    }
    # Normalized artwork coordinates shared with the cosmetic animation layer.
    NAVY_RADAR_ANCHORS = {
        'navy_patrol_16': (0.0, -0.55, 2.33),
        'navy_patrol_24': (0.0, -0.90, 2.95),
        'navy_training_26': (0.0, -1.48, 2.45),
        'navy_logistics_32': (0.0, 2.68, 2.70),
        'navy_survey_29': (0.0, -1.11, 2.53),
        'navy_rescue_34': (0.0, -0.74, 2.97),
        'navy_support_44': (0.0, -0.62, 3.00),
        'navy_hospital_36': (0.0, -1.41, 2.91),
        'navy_ocean_research_41': (0.0, -1.88, 3.08),
        'navy_fleet_logistics_46': (0.0, 2.60, 3.20),
        NAVAL_FLAGSHIP_BUILD_TYPE: (0.0, -0.94, 3.37),
    }
    PRIMER_HULL, DRYDOCK_POWERTRAIN, DECK_FRAMING = 5, 6, 7
    CIVIL_WORKBOATS = {'coastal_patrol_13', 'dock_tug_17', 'fireboat_21', 'sea_ambulance_12', 'campus_research_17'}
    FLAT_BOTTOM_HULL_TYPES = {
        'steel_workboat',
        'coastal_ferry',
        'harbor_tug',
        'coastal_freighter',
        'car_ferry',
        'pedalo_4',
        'buoy_tender_24',
        'research_vessel_48',
        'training_dinghy',
        'dock_tug_17',
        'navy_logistics_32',
        'navy_support_44',
        'navy_hospital_36',
        'navy_fleet_logistics_46',
    } | FLOATING_HOMES
    OPEN_HULL_TYPES = {'canoe_3', 'fishing_skiff'} | SAILING_DINGHIES
    OUTBOARD_HULL_TYPES = {
        'harbor_rib': (0.0,),
        'day_cruiser': (0.0,),
        'rescue_launch': (-0.58, 0.58),
        'fishing_skiff': (0.0,),
        'dive_boat_7': (0.0,),
        'sea_ambulance_12': (-0.57, 0.57),
    }
    TWIN_HULL_TYPES = {
        'electric': (1.16, 0.63),
        'electric_taxi': (0.95, 0.677),
        'electric_cat_9': (1.36, 0.68),
        'pedalo_4': (1.14, 0.9475),
        'crew_cat_18': (1.055, 0.689),
        'floating_home_6': (1.81, 0.755),
        'floating_home_11': (1.462, 0.663),
    }
    for _kind, _center in (('reef_cat_14', 1.44), ('sailing_cat_19', 1.46), ('navy_survey_cat_29', 1.15)):
        TWIN_HULL_TYPES[_kind] = (_center, MODEL_PALETTE[_kind][1] - _center)
    del _kind, _center
    DECK_FRAME_TYPES = frozenset(('superyacht_55', 'classic_yacht_47', NAVAL_FLAGSHIP_BUILD_TYPE))
    DECK_FRAME_TYPES |= auxiliary_hulls.BIG_FRAMES
    STEEL_COLOR = '646461'
    HANDRAIL_COLOR = 'E6E4DF'
    RUBBER_COLOR = '2D302D'
    GLASS_COLOR = '454849'
    IVORY_COLOR = 'E5E8E6'

    def __init__(self, item_type, step_value, pack='normal'):
        self.pack = pack
        self.item_type, self.step_value = item_type, step_value
        self.model_length, self.half_beam, self.foreground_color, self.detail_note, self.vessel_deck = (
            self.MODEL_PALETTE[item_type]
        )
        self.m = _VesselMesh()
        if item_type == 'navy_sub_25':
            self._submarine_hull(self.m, self.half_beam, self.foreground_color, step_value)
        elif item_type in CIVIL_SUBMERSIBLES:
            self._civil_submersible_hull(self.m, item_type, step_value)
        elif item_type in self.TWIN_HULL_TYPES:
            center, beam_width = self.TWIN_HULL_TYPES[item_type]
            for x in (-center, center):
                self.hull_shell(x, beam_width)
            self.build_crossdeck(self.m, item_type, deck_fitted=step_value >= 2)
        else:
            self.hull_shell(0, self.half_beam)
        if item_type == 'sailing_yacht_12' and step_value >= 2:
            self._sailing_keel()
        if step_value == self.PRIMER_HULL:
            return
        if step_value >= 2:
            self.add_deck_machinery()
        if step_value == self.DRYDOCK_POWERTRAIN:
            return
        if step_value == self.DECK_FRAMING:
            if item_type == 'superyacht_55':
                craft_flagship_yacht.deck_frames(self)
            elif item_type == NAVAL_FLAGSHIP_BUILD_TYPE:
                craft_flagships.deck_frames(self)
            elif item_type == 'classic_yacht_47':
                leisure_hulls.classic_house_frames(self)
            elif item_type in auxiliary_hulls.BIG_FRAMES:
                from yard_sim.scene import craft_auxiliary_large

                craft_auxiliary_large.build_frames(self)
            return
        if step_value >= 3:
            self.build_superstructure()
        if step_value >= 4:
            self.outfitting_scene()

    @staticmethod
    def hull_section_outline(width_value, section_height, flat_bottom=False, background_color=-0.35):
        # V-section with four hull strakes, a light sheer strake, and a rubbing strake.
        if flat_bottom:
            return (
                (0, background_color),
                (0.91 * width_value, background_color),
                (0.97 * width_value, 0.16),
                (width_value, 0.53 + section_height),
                (width_value * 0.99, 0.625 + section_height),
                (width_value * 0.98, 0.72 + section_height),
            )
        return (
            (0, -0.63),
            (0.71 * width_value, -0.22),
            (0.95 * width_value, 0.24),
            (width_value, 0.53 + section_height),
            (width_value * 0.99, 0.625 + section_height),
            (width_value * 0.98, 0.72 + section_height),
        )

    @classmethod
    def keel_height(cls, item_type):
        if item_type in FLOATING_HOMES:
            return -0.84 if item_type == 'floating_home_6' else -0.66
        return -0.35 if item_type in cls.FLAT_BOTTOM_HULL_TYPES and item_type != 'research_vessel_48' else -0.63

    @classmethod
    def navy_radar_anchor(cls, item_type):
        return cls.NAVY_RADAR_ANCHORS.get(item_type)

    @staticmethod
    def sidelight_color(x):
        # All vessel models point down local Y, so positive X is port.
        return 'EE5352' if x > 0.0 else '63EA88'

    def _rail_sidelight(self, posts):
        x, y, z = min(posts, key=lambda top: abs(top[1] + 2.0))
        size = min(1.0, 18.0 / self.model_length)
        self.m.add_box(x, y, z, 0.16 * size, 0.21 * size, 0.08 * size, self.sidelight_color(x))

    @classmethod
    def hull_station_table(cls, item_type):
        if item_type in auxiliary_hulls.FAMILIES:
            return auxiliary_hulls.FAMILY_LINES[auxiliary_hulls.FAMILIES[item_type]]
        if item_type in leisure_hulls.LINES:
            return leisure_hulls.LINES[item_type]
        if item_type == 'navy_sub_25':
            return cls.SUBMARINE_HULL_STATIONS
        if item_type == 'tourist_sub_16':
            return cls.TOURIST_SUBMERSIBLE_STATIONS
        if item_type == 'bathyscaphe_10':
            return cls.BATHYSCAPHE_STATIONS
        if item_type in ('navy_patrol_24', NAVAL_FLAGSHIP_BUILD_TYPE):
            return cls.ESCORT_HULL_STATIONS
        if item_type == 'navy_hospital_36':
            return cls.HOSPITAL_SHIP_STATIONS
        if item_type in ('navy_logistics_32', 'navy_fleet_logistics_46', 'navy_support_44'):
            return cls.NAVAL_CARGO_HULL_STATIONS
        if item_type in cls.NAVAL_SURFACE_TYPES:
            return cls.PATROL_HULL_STATIONS
        if item_type in FLOATING_HOMES:
            return cls.PONTOON_HULL_STATIONS
        if item_type == 'training_dinghy':
            return cls.TRAINING_DINGHY_HULL_STATIONS
        if item_type == 'racing_dinghy':
            return cls.RACING_DINGHY_HULL_STATIONS
        if item_type == 'superyacht_55':
            return cls.FLAGSHIP_HULL_STATIONS
        if item_type == 'motor_yacht_35':
            return cls.TRIPLE_DECK_HULL_STATIONS
        if item_type == 'superyacht_42':
            return cls.EXPEDITION_HULL_STATIONS
        if item_type == 'canoe_3':
            return cls.CANOE_HULL_STATIONS
        if item_type == 'sailing_yacht_12':
            return cls.SAILING_YACHT_HULL_STATIONS
        if item_type == 'car_ferry':
            return cls.VEHICLE_FERRY_STATIONS
        if item_type in ('dock_tug_17', 'harbor_tug'):
            return cls.TUG_HULL_STATIONS
        if item_type == 'coastal_freighter':
            return cls.FREIGHTER_HULL_STATIONS
        return cls.PASSENGER_FERRY_STATIONS if item_type in cls.FLAT_BOTTOM_HULL_TYPES else cls.HULL_STATIONS

    @classmethod
    def hull_waterline(cls, item_type, y):
        stations = cls.hull_station_table(item_type)
        radius = cls.TWIN_HULL_TYPES.get(item_type, (0.0, cls.MODEL_PALETTE[item_type][1]))[1]
        for a, b in zip(stations, stations[1:]):
            if y <= b[0]:
                u = max(0.0, (y - a[0]) / (b[0] - a[0]))
                return radius * (a[1] + u * (b[1] - a[1])), a[2] + u * (b[2] - a[2])
        return radius * stations[-1][1], stations[-1][2]

    def hull_shell(self, cx, beam_width):
        foreground_color = self.foreground_color
        m = self.m
        colors = ('8a4940', foreground_color, foreground_color, 'e6d9b5', self.RUBBER_COLOR)
        if self.item_type == 'wood_launch':
            colors = ('744834', '9B6140', foreground_color, 'C6C9C1', '6E4A38')
        if self.item_type == 'superyacht_55':
            colors = ('6F332C', foreground_color, foreground_color, self.detail_note, foreground_color)
        elif self.item_type == 'motor_yacht_35':
            colors = ('585855', 'B6B9B2', foreground_color, 'CECEBF', 'E2E1D7')
        elif self.item_type == 'superyacht_42':
            colors = ('754C44', '505451', foreground_color, 'B9B9AB', '343A3A')
        elif self.item_type == 'car_ferry':
            colors = ('75483F', '783E32', foreground_color, 'DA9671', '324B50')
        elif self.item_type == 'canoe_3':
            colors = ('6D4839', foreground_color, foreground_color, 'DFC19C', '745541')
        elif self.item_type == 'pedalo_4':
            colors = ('454849', 'B16E2F', foreground_color, 'D0D6AF', 'D8D7AE')
        elif self.item_type == 'sailing_yacht_12':
            colors = ('595B55', 'E7E9D9', foreground_color, '437B83', 'D1DED7')
        elif self.item_type in auxiliary_hulls.COLORS:
            colors = ('50504D', foreground_color, foreground_color, self.detail_note, '585856')
        elif self.item_type in self.NAVAL_SURFACE_TYPES:
            colors = ('534F52', foreground_color, foreground_color, self.detail_note, '646462')
            if self.item_type == NAVAL_FLAGSHIP_BUILD_TYPE:
                colors = ('4F4F4C', '797E78', foreground_color, 'ACAFA6', '666B69')
            elif self.item_type == 'navy_hospital_36':
                colors = ('5B5B58', '686866', foreground_color, self.detail_note, 'E0E5D9')
        elif self.item_type in leisure_hulls.STRIPES:
            colors = leisure_hulls.STRIPES[self.item_type]
        elif self.item_type == 'sea_ambulance_12':
            colors = ('464A48', 'C8CBC4', foreground_color, 'B44837', 'E5E3D6')
        deck_color = self.vessel_deck
        if self.step_value in (self.PRIMER_HULL, self.DRYDOCK_POWERTRAIN, self.DECK_FRAMING):
            foreground_color = '8E918C'
            colors = ('575A58', '767875', foreground_color, 'A9ABA3', 'BCBEB4')
            deck_color = 'ACADA3'
        cross_section_rings = []
        for y, beam_fraction, section_height in self.hull_station_table(self.item_type):
            sec = self.hull_section_outline(
                beam_fraction * beam_width,
                section_height,
                self.item_type in self.FLAT_BOTTOM_HULL_TYPES,
                self.keel_height(self.item_type),
            )
            sides = [[(cx + s * x, y, z) for x, z in sec] for s in (-1, 1)]
            if self.item_type in self.RAKED_ENDS:
                sides = [
                    [
                        leisure_hulls.shape_ends(self.RAKED_ENDS[self.item_type], *point, section_height)
                        for point in side
                    ]
                    for side in sides
                ]
            cross_section_rings.append(sides)
        if self.step_value <= 1:
            for i, sides in enumerate(cross_section_rings):
                for side_index in sides:
                    for a, b in zip(side_index, side_index[1:3]):
                        m.add_tube(a, b, 0.07, '765d50', 5)
                    m.add_tube(side_index[2], side_index[-1], 0.065, 'c58c60', 5)
                    if i:
                        previous = cross_section_rings[i - 1][0 if side_index is sides[0] else 1]
                        for k in (0, 2, 5):
                            if k == 0 and side_index is sides[1]:
                                continue
                            m.add_tube(previous[k], side_index[k], 0.07 if k == 0 else 0.04, 'a28669', 5)
                m.add_tube(sides[0][-1], sides[1][-1], 0.04, 'b18e68', 5)
        contour_segments = len(cross_section_rings) - 1
        # Show the frames during the first half of the hull construction stage.
        start = contour_segments if self.step_value == 0 else (3 if self.step_value == 1 else 0)
        if start < contour_segments:
            for side_index, side in enumerate((-1, 1)):
                for k, color in enumerate(colors):
                    m.add_strake(
                        ((ring[side_index][k], ring[side_index][k + 1]) for ring in cross_section_rings[start:]),
                        color,
                        (side, 0, -0.1),
                    )
        for i in range(start, contour_segments):
            if self.item_type in ('canoe_3', 'fishing_skiff'):
                # A separate opaque sole bridges the submerged keel.
                continue
            if self.item_type in self.OPEN_HULL_TYPES:
                pale = ('C0BA9F', 'CFCDC8')
                for side in (0, 1):
                    a, b = cross_section_rings[i][side], cross_section_rings[i + 1][side]
                    for k in (0, 1, 2, 3, 4):
                        # The dinghy sole sits above the bilge. A low keel lining
                        # intersects the horizontal water shadow when the boat heels.
                        lining = [
                            (x * 0.965, y, max(0.055, z + 0.048) if z < 0.25 else z)
                            for x, y, z in (a[k], b[k], b[k + 1], a[k + 1])
                        ]
                        m.face(lining, pale[k >= 3], (1 - 2 * side, 0, 0.28))
            else:
                m.face(
                    (
                        cross_section_rings[i][0][-1],
                        cross_section_rings[i][1][-1],
                        cross_section_rings[i + 1][1][-1],
                        cross_section_rings[i + 1][0][-1],
                    ),
                    deck_color,
                    (0, 0, 1),
                )
        if start < contour_segments:
            for i, normal in ((-1, (0, 1, 0)), (start, (0, -1, 0))):
                left_edge, starboard_edge = cross_section_rings[i]
                closed = left_edge[::-1] + starboard_edge[1:]
                # Radial triangles prevent degenerate normals at the transom.
                center = (cx, left_edge[0][1], 0.12)
                if self.item_type in self.RAKED_ENDS:
                    center = tuple(sum(axis) / len(closed) for axis in zip(*closed))
                for a, b in zip(closed, closed[1:] + closed[:1]):
                    m.face((center, a, b), foreground_color, normal)
        if self.item_type == 'canoe_3' and self.step_value >= 2:
            self._canoe_interior(m)
        elif self.item_type == 'fishing_skiff' and self.step_value >= 2:
            craft_fishing.skiff_liner(
                m, self, primer=self.step_value in (self.PRIMER_HULL, self.DRYDOCK_POWERTRAIN, self.DECK_FRAMING)
            )

    @classmethod
    def _canoe_interior(cls, mesh, *, construction=False):
        # The planks form a shallow watertight sole inside the open boat. In
        # scene units it stays above the sea shader, reflections and wake plane.
        finish = ('AC7B4C', 'D6AB75', 'AE7E54') if construction else ('D3AB76', 'E3BF88', 'AF865C')
        floor_height = 0.046
        half_beam = cls.MODEL_PALETTE['canoe_3'][1]
        top_width, top_rise = (1.0, 0.71) if construction else (0.98, 0.72)
        rings = []
        for y, fraction, sheer in cls.CANOE_HULL_STATIONS:
            width = half_beam * fraction
            inside = (
                (0.57 * width, floor_height),
                (0.82 * width, 0.249),
                (0.94 * width, 0.59 + sheer),
                (0.945 * width, top_rise + sheer),
            )
            rings.append((y, width, top_rise + sheer, inside))
        for fore, aft in zip(rings, rings[1:]):
            y0, beam0, cap0, inner0 = fore
            y1, beam1, cap1, inner1 = aft
            for side in (-1, 1):
                for rail, ((a, z0), (b, z1)) in enumerate(zip(inner0, inner1)):
                    if rail == len(inner0) - 1:
                        mesh.face(
                            (
                                (side * a, y0, z0),
                                (side * b, y1, z1),
                                (side * beam1 * top_width, y1, cap1),
                                (side * beam0 * top_width, y0, cap0),
                            ),
                            finish[2],
                            (0, 0, 1),
                        )
                    else:
                        aa, up0 = inner0[rail + 1]
                        bb, up1 = inner1[rail + 1]
                        mesh.face(
                            ((side * a, y0, z0), (side * b, y1, z1), (side * bb, y1, up1), (side * aa, y0, up0)),
                            finish[rail % 2],
                            (-side, 0, 0.22),
                        )
            for slat in range(7):
                a, b = -1.0 + 2.0 * slat / 7.0, -1.0 + 2.0 * (slat + 1) / 7.0
                mesh.face(
                    (
                        (a * inner0[0][0], y0, floor_height),
                        (b * inner0[0][0], y0, floor_height),
                        (b * inner1[0][0], y1, floor_height),
                        (a * inner1[0][0], y1, floor_height),
                    ),
                    finish[slat % 2],
                    (0, 0, 1),
                )
        for ring, side in ((rings[0], 1), (rings[-1], -1)):
            y, _, _, inner = ring
            rim = tuple((-x, y, z) for x, z in reversed(inner)) + tuple((x, y, z) for x, z in inner)
            mesh.face(rim, finish[0], (0, side, 0))

    @classmethod
    def build_crossdeck(cls, mesh, kind, *, deck_fitted):
        """Use the same joining structure on the building berth and afloat."""
        _, half_beam, _, _, deck_color = cls.MODEL_PALETTE[kind]
        if kind == 'navy_survey_cat_29':
            auxiliary_hulls.build_survey_crossdeck(mesh, cls.TWIN_HULL_TYPES[kind][0], deck_fitted, deck_color)
            return
        if kind == 'reef_cat_14':
            craft_leisure_small.build_reef_crossdeck(mesh, deck_fitted, deck_color)
            return
        if kind == 'sailing_cat_19':
            leisure_hulls.sailing_crossdeck(mesh, cls.TWIN_HULL_TYPES[kind][0], deck_fitted, deck_color)
            return
        if deck_fitted and kind in FLOATING_HOMES:
            mesh.add_crowned_roof(0.0, 0.0, 0.815, half_beam * 1.975, 9.60, 0.18, deck_color, 0.28)
            return
        if deck_fitted and kind == 'pedalo_4':
            mesh.add_crowned_roof(0.0, 0.06, 0.816, 3.66, 7.58, 0.20, 'E8D39D', 0.30)
            return
        scale = 1.15 if kind == 'crew_cat_18' else 1.0
        span = cls.TWIN_HULL_TYPES[kind][0] if kind in FLOATING_HOMES or kind == 'pedalo_4' else 1.19 * scale
        for y in (-2.6, -0.7, 1.4, 3.55):
            mesh.add_tube((-span, y, 0.65), (span, y, 0.65), 0.095, cls.STEEL_COLOR)
        if deck_fitted:
            mesh.add_box(0.0, 0.5, 0.67, 2.87 * scale, 6.8, 0.18, deck_color)

    def add_deck_machinery(self):
        if self.item_type in auxiliary_hulls.COLORS:
            auxiliary_hulls.build_machinery(self)
            return
        if self.item_type in leisure_hulls.LINES:
            leisure_hulls.machinery(self)
            return
        m = self.m
        if self.item_type == 'navy_sub_25':
            if self.step_value in (2, self.DRYDOCK_POWERTRAIN):
                for y in (-0.62, 0.03, 0.68):
                    m.add_box(0.0, y, 0.642, 0.53, 0.46, 0.144, '80988D')
            return
        if self.item_type in CIVIL_SUBMERSIBLES:
            if self.step_value in (2, self.DRYDOCK_POWERTRAIN):
                z = 0.79 if self.item_type == 'tourist_sub_16' else 1.40
                for y in (-0.48, 0.43, 1.36):
                    m.add_box(0.0, y, z, 0.61, 0.45, 0.15, '7D9693')
            return
        if self.item_type in MOTORLESS_BOATS:
            return
        if self.item_type == 'car_ferry':
            craft_vehicle_ferry.fit_machinery(self)
            return
        if self.item_type == 'fishing_skiff':
            self._outboard_motor(0.0, compact=True)
            return
        if self.item_type in ('superyacht_55', NAVAL_FLAGSHIP_BUILD_TYPE):
            spacing = 0.32 * self.half_beam
            leisure_hulls.fit_shafts(
                self, (-spacing, spacing), electric=False, aft_rake=self.RAKED_ENDS[self.item_type][2]
            )
            return
        if self.item_type == 'electric':
            # Add aft access hatches and modules while preserving the catalog hull.
            quantity = {'leve': 1, 'normal': 2, 'longo': 3}.get(self.pack, 2)
            for side in (-1, 1):
                for i in range(quantity):
                    x = side * 0.74
                    y = 3.89 - i * 0.47
                    m.add_box(x, y, 0.85, 0.61, 0.36, 0.22, '557C79')
                    m.add_box(x, y, 1.07, 0.64, 0.38, 0.055, 'A7CDA0')
                    m.add_box(x - 0.16, y, 1.125, 0.065, 0.11, 0.035, 'D9B858')
                    m.add_box(x + 0.16, y, 1.125, 0.065, 0.11, 0.035, '55788A')
        if self.step_value in (2, self.DRYDOCK_POWERTRAIN):
            m.add_box(0, 0.95, 0.86, 1.13, 1.65, 0.51, self.STEEL_COLOR)
            for y in (0.36, 0.75, 1.14, 1.53):
                m.add_box(0, y, 1.37, 1.05, 0.095, 0.07, self.HANDRAIL_COLOR)
        if self.item_type in self.OUTBOARD_HULL_TYPES:
            compact = self.item_type in ('harbor_rib', 'fishing_skiff')
            for x in self.OUTBOARD_HULL_TYPES[self.item_type]:
                self._outboard_motor(x, compact)
        elif self.item_type == 'pilot':
            for x in (-0.64, 0.64):
                m.add_box(x, 4.65, 0.23, 0.50, 0.56, 0.71, self.RUBBER_COLOR)
                m.add_box(x, 4.76, 0.94, 0.54, 0.49, 0.13, '476270')
                m.add_tube((x, 4.8, 0.55), (x, 4.98, -0.20), 0.085, self.STEEL_COLOR)
        elif self.item_type not in ('wood_launch', 'steel_workboat', 'sailing_yacht_12'):
            sides = {
                'crew_cat_18': (-1.055, 1.055),
                'service': (0.0,),
                'coastal_patrol_13': (0.0,),
                'campus_research_17': (0.0,),
            }.get(self.item_type, (-0.60, 0.60))
            for x in sides:
                m.add_tube((x, 3.9, -0.06), (x, 4.7, -0.34), 0.075, self.STEEL_COLOR)
        else:
            m.add_tube((0, 3.92, -0.07), (0, 4.70, -0.34), 0.069, self.STEEL_COLOR)
        if self.item_type == 'yacht':
            for y in (-3.95, -3.5, -3.08, 2.8, 3.1, 3.4, 3.7, 4.0):
                self.m.add_box(0, y, 0.86, 0.91 if y < 0 else 1.92, 0.027, 0.016, '8a6758')

    def _outboard_motor(self, x, compact):
        m = self.m
        half = 0.215 if compact else 0.285
        top = 1.02 if compact else 1.10
        # A bracket joins the transom to the swivel leg below the engine cowling.
        m.add_box(x, 4.70, 0.44, half * 1.35, 0.29, 0.22, '697777')
        m.add_tube((x, 4.83, 0.77), (x, 4.98, -0.18), half * 0.52, '475659', 8, 0.075)
        lower = self.m.rounded_corners(x, 4.59, 5.03, half * 0.78, 0.65, 0.10)
        belt = self.m.rounded_corners(x, 4.52, 5.10, half, top - 0.13, 0.15)
        cap = self.m.rounded_corners(x, 4.57, 5.03, half * 0.84, top, 0.14)
        m.add_hull_prism(lower, belt, '35444A')
        m.add_hull_prism(belt, cap, '65777B', self.detail_note)
        m.add_tube((x, 4.93, -0.16), (x, 5.13, -0.16), 0.075, '788A8A', 8)
        for i in range(3):
            angle = i * math.tau / 3.0

            def blade(radius, sweep, y):
                return (x + radius * math.cos(angle + sweep), y, -0.16 + radius * math.sin(angle + sweep))

            blade_face = (
                blade(0.045, 0.0, 5.11),
                blade(0.145, 0.26, 5.14),
                blade(0.15, 0.83, 5.10),
                blade(0.055, 0.91, 5.07),
            )
            m.face(blade_face, 'B3AA88', (0, 1, 0))
            m.face(blade_face, '7F806D', (0, -1, 0))

    def add_vessel_cabin(self, yc, model_span, width_value, z, height_value, color_value, roof_color, *, xc=0.0):
        # The windshield leans back from its sill; each flat pane fits between
        # solid mullions. Curved corner pillars carry the roof around the bridge.
        m = self.m
        front, aft = yc - model_span / 2, yc + model_span / 2
        half = width_value / 2
        radius = min(width_value * 0.16, model_span * 0.11)
        rake = min(0.30, model_span * 0.095, height_value * 0.31)
        sill, lintel = z + height_value * 0.26, z + height_value * 0.88
        eave = z + height_value
        bottom = self.m.rounded_corners(xc, front, aft, half, z, radius)
        lower = self.m.rounded_corners(xc, front, aft, half, sill, radius)
        upper = self.m.rounded_corners(xc, front + rake, aft - rake * 0.30, half * 0.89, lintel, radius * 0.86)
        top = self.m.rounded_corners(xc, front + rake, aft - rake * 0.30, half * 0.89, eave, radius * 0.86)
        m.add_hull_prism(bottom, lower, color_value)
        m.add_hull_prism(upper, top, color_value)

        def pane_point(p, q, t):
            return tuple(v + (w - v) * t for v, w in zip(p, q))

        for i, a in enumerate(lower):
            j = (i + 1) % len(lower)
            b, c, d = lower[j], upper[j], upper[i]
            outward = ((a[0] + b[0]) / 2 - xc, (a[1] + b[1]) / 2 - yc, 0.1)
            if (i + 1) % 4:
                m.face((a, b, c, d), color_value, outward)
                continue
            span = math.dist(a, b)
            count = max(1, min(6, round(span / max(0.80, height_value * 1.25))))
            margin = min(0.22, 0.038 * count / span)
            for pane in range(count):
                left = pane / count
                for u, v, color in (
                    (0.0, margin, color_value),
                    (margin, 1.0 - margin, self.GLASS_COLOR),
                    (1.0 - margin, 1.0, color_value),
                ):
                    p, q = left + u / count, left + v / count
                    m.face(
                        (pane_point(a, b, p), pane_point(a, b, q), pane_point(d, c, q), pane_point(d, c, p)),
                        color,
                        outward,
                    )
        self.crowned_roof(xc, yc + 0.07, eave, width_value + 0.17, model_span + 0.11, 0.12, roof_color)
        return eave + 0.12

    @staticmethod
    def _beveled_outline_corners(x, front, aft, half, z, cut):
        return [
            (x - half + cut, front, z),
            (x + half - cut, front, z),
            (x + half, front + cut, z),
            (x + half, aft - cut, z),
            (x + half - cut, aft, z),
            (x - half + cut, aft, z),
            (x - half, aft - cut, z),
            (x - half, front + cut, z),
        ]

    def crowned_roof(self, x, y, z, width, length, height, color, cut=0.17):
        self.m.add_crowned_roof(x, y, z, width, length, height, color, cut)

    def build_superstructure(self):
        if self.item_type in auxiliary_hulls.COLORS:
            auxiliary_hulls.artwork(self.item_type).build_deck(self)
            return
        if self.item_type in leisure_hulls.LINES:
            leisure_hulls.artwork(self.item_type).build_deck(self)
            return
        if draw_light_craft(self) or build_workboat_superstructure(self):
            return
        kind = self.item_type
        if kind == NAVAL_FLAGSHIP_BUILD_TYPE:
            craft_flagships.support_deck(self)
        elif kind in self.NAVAL_SURFACE_TYPES:
            self._navy_service_deck()
        elif kind == 'navy_sub_25':
            self._submarine_deck()
        elif kind in CIVIL_SUBMERSIBLES:
            self._civil_submersible_deck()
        elif kind in ('motor_yacht_22', 'motor_yacht_28', 'motor_yacht_35'):
            self.large_yacht_deck()
        elif kind == 'yacht':
            craft_passenger.express_yacht(self)
        elif kind == 'coastal_ferry':
            craft_passenger.passenger_ferry(self)
        elif kind == 'car_ferry':
            craft_vehicle_ferry.build_deck(self)
        elif kind == 'superyacht_42':
            self._expedition_deck()
        elif kind == 'superyacht_55':
            craft_flagship_yacht.build_deck(self)
        else:
            raise ValueError(f'No superstructure for {kind!r}')

    def buoy_trim_ring(self, s, x, y, z, tube_radius):
        for i in range(12):
            a, b = math.pi * i / 6, math.pi * (i + 1) / 6
            self.m.add_tube(
                (s * x, y + tube_radius * math.cos(a), z + tube_radius * math.sin(a)),
                (s * x, y + tube_radius * math.cos(b), z + tube_radius * math.sin(b)),
                0.064,
                'ede9d9' if i % 3 == 0 else 'ee853c',
                5,
            )

    def _build_hull_portholes(self, positions, z=0.56, length=0.24):
        for y in positions:
            radius, _ = self.hull_waterline(self.item_type, y)
            for s in (-1, 1):
                self.m.add_box(s * radius * 0.993, y, z, 0.030, length, 0.082, '2D4857')

    def _passenger_fittings(self):
        # End-use fittings remain visible on compact harbour and catalogue views.
        kind, m = self.item_type, self.m
        if kind in ('yacht', 'motor_yacht_22', 'motor_yacht_28', 'motor_yacht_35', 'superyacht_42'):
            self._build_hull_portholes(
                (-0.92, -0.25, 0.42, 1.09, 1.75), length=0.29 if kind == 'motor_yacht_35' else 0.19
            )
        elif kind == 'coastal_ferry':
            # Passenger boarding doors and paired life raft canisters.
            for s in (-1, 1):
                m.add_box(s * 1.227, 1.95, 0.924, 0.029, 0.49, 0.57, 'BACCC1')
                m.add_box(s * 1.249, 1.95, 1.21, 0.018, 0.34, 0.19, '46646F')
                for y in (2.43, 2.86):
                    m.add_box(s * 0.99, y, 1.77, 0.27, 0.12, 0.17, '82908B')
                m.add_tube((s * 0.99, 2.30, 1.98), (s * 0.99, 3.00, 1.98), 0.115, 'E8DBBB', 9)

    def outfitting_scene(self):
        if self.item_type in auxiliary_hulls.COLORS:
            auxiliary_hulls.artwork(self.item_type).add_fittings(self)
            self._navy_service_fittings()
            return
        if self.item_type in leisure_hulls.LINES:
            leisure_hulls.artwork(self.item_type).add_fittings(self)
            return
        if draw_light_craft(self, outfitting=True) or build_workboat_fittings(self):
            return
        if self.item_type == 'car_ferry':
            craft_vehicle_ferry.fit_out(self)
            return
        if self.item_type == 'superyacht_55':
            craft_flagship_yacht.add_fittings(self)
            return
        if self.item_type == NAVAL_FLAGSHIP_BUILD_TYPE:
            craft_flagships.support_fittings(self)
            return
        m = self.m
        kind, metal = self.item_type, self.HANDRAIL_COLOR
        if kind in self.NAVAL_SURFACE_TYPES:
            self._navy_service_fittings()
            return
        if kind == 'navy_sub_25':
            self._submarine_fittings()
            return
        if kind in CIVIL_SUBMERSIBLES:
            self._civil_submersible_fittings()
            return
        rail_height = {'superyacht_42': 0.237, 'motor_yacht_35': 0.221}.get(kind, 0.41)
        for s in (-1, 1):
            row = []
            for y, normalized_fraction, section_height in self.hull_station_table(kind)[1:]:
                x = s * self.half_beam * normalized_fraction * 0.92
                height = 0.72 + section_height
                row.append((x, y, height + rail_height))
                m.add_tube((x, y, height - 0.025), row[-1], 0.030, metal, 5)
            for a, b in zip(row, row[1:]):
                m.add_tube(a, b, 0.035, metal, 5)
            self._rail_sidelight(row)
        y, section_height = {
            'yacht': (-0.62, 1.73),
            'motor_yacht_22': (0.02, 2.42),
            'motor_yacht_28': (-0.64, 2.48),
            'motor_yacht_35': (-0.52, 2.885),
            'superyacht_42': (-1.09, 2.39),
            'coastal_ferry': (-1.70, 2.48),
        }[kind]
        x = 0.0
        height = {'motor_yacht_35': 0.47, 'superyacht_42': 0.76}.get(kind, 1.0)
        m.add_tube((x, y + 0.38, section_height), (x, y + 0.62, section_height + 0.93 * height), 0.056, metal)
        m.add_tube(
            (x - 0.34, y + 0.54, section_height + 0.70 * height),
            (x + 0.34, y + 0.54, section_height + 0.70 * height),
            0.041,
            self.RUBBER_COLOR,
        )
        m.add_tube(
            (x, y + 0.61, section_height + 0.89 * height),
            (x, y + 0.68, section_height + 1.33 * height),
            0.025,
            self.STEEL_COLOR,
            5,
        )
        m.add_box(x, y + 0.57, section_height + 0.92 * height, 0.58, 0.15, 0.075, metal)
        for x in (-0.55, 0.55):
            m.add_tube((x, 4.18, 0.85), (x, 4.18, 0.99), 0.078, self.STEEL_COLOR, 7)
        self._passenger_fittings()
