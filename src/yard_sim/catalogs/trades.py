"""Trades definitions used by the shipyard simulation."""

from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text

TRIAL_CREW_ROLES = {
    'captain': dict(label=localized_text('trial_crew.captain'), wage=185),
    'marine_engineer': dict(label=localized_text('trial_crew.marine_engineer'), wage=155),
    'deckhand': dict(label=localized_text('trial_crew.deckhand'), wage=95),
    'diver': dict(label=localized_text('diver.label'), wage=135),
}


REQUIRED_TRIAL_CREW_ROLES = ('captain', 'marine_engineer', 'deckhand')


DIVER_REFIT_SPEED_BONUS = 0.15


DIVER_TRIAL_FAULT_REDUCTION = 0.25


INSPECTION_PREMIUM = 0.05


ROLES = {
    'hull': {'label': localized_text('roles.hull.label.1')},
    'laminate': {'label': localized_text('roles.laminate.label.1')},
    'mechanical': {'label': localized_text('roles.mechanical.label.1')},
    'electrical': {'label': localized_text('roles.electrical.label.1')},
    'carpentry': {'label': localized_text('roles.carpentry.label.1')},
}


STAGE_ROLES = ('hull', 'mechanical', 'electrical', 'mechanical')


ZONE_NAMES = {
    'workshop': localized_text('zone_names.workshop.1'),
    'berths': localized_text('zone_names.berths.1'),
    'channel': localized_text('zone_names.channel.1'),
}


PROCESS = {
    'service': (
        localized_text('process.service.1'),
        localized_text('process.service.2'),
        localized_text('process.service.3'),
        localized_text('process.service.4'),
    ),
    'fishing': (
        localized_text('process.fishing.1'),
        localized_text('process.fishing.2'),
        localized_text('process.fishing.3'),
        localized_text('process.fishing.4'),
    ),
    'electric': (
        localized_text('process.electric.1'),
        localized_text('process.electric.2'),
        localized_text('process.electric.3'),
        localized_text('process.electric.4'),
    ),
    'patrol': (
        localized_text('process.patrol.1'),
        localized_text('process.patrol.2'),
        localized_text('process.patrol.3'),
        localized_text('process.patrol.4'),
    ),
    'yacht': (
        localized_text('process.yacht.1'),
        localized_text('process.yacht.2'),
        localized_text('process.yacht.3'),
        localized_text('process.yacht.4'),
    ),
    'steel_workboat': (
        localized_text('process.steel_workboat.1'),
        localized_text('process.steel_workboat.2'),
        localized_text('process.steel_workboat.3'),
        localized_text('process.steel_workboat.4'),
    ),
    'wood_launch': (
        localized_text('process.wood_launch.1'),
        localized_text('process.wood_launch.2'),
        localized_text('process.wood_launch.3'),
        localized_text('process.wood_launch.4'),
    ),
    'harbor_rib': (
        localized_text('process.harbor_rib.1'),
        localized_text('process.harbor_rib.2'),
        localized_text('process.harbor_rib.3'),
        localized_text('process.harbor_rib.4'),
    ),
    'day_cruiser': (
        localized_text('process.day_cruiser.1'),
        localized_text('process.day_cruiser.2'),
        localized_text('process.day_cruiser.3'),
        localized_text('process.day_cruiser.4'),
    ),
    'rescue_launch': (
        localized_text('process.rescue_launch.1'),
        localized_text('process.rescue_launch.2'),
        localized_text('process.rescue_launch.3'),
        localized_text('process.rescue_launch.4'),
    ),
    'electric_taxi': (
        localized_text('process.electric_taxi.1'),
        localized_text('process.electric_taxi.2'),
        localized_text('process.electric_taxi.3'),
        localized_text('process.electric_taxi.4'),
    ),
    'coastal_ferry': (
        localized_text('process.coastal_ferry.1'),
        localized_text('process.coastal_ferry.2'),
        localized_text('process.coastal_ferry.3'),
        localized_text('process.coastal_ferry.4'),
    ),
    'harbor_tug': (
        localized_text('process.harbor_tug.1'),
        localized_text('process.harbor_tug.2'),
        localized_text('process.harbor_tug.3'),
        localized_text('process.harbor_tug.4'),
    ),
    'coastal_freighter': (
        localized_text('process.coastal_freighter.1'),
        localized_text('process.coastal_freighter.2'),
        localized_text('process.coastal_freighter.3'),
        localized_text('process.coastal_freighter.4'),
    ),
    'car_ferry': (
        localized_text('process.car_ferry.1'),
        localized_text('process.car_ferry.2'),
        localized_text('process.car_ferry.3'),
        localized_text('process.car_ferry.4'),
    ),
    'fishing_skiff': (
        localized_text('process.fishing_skiff.1'),
        localized_text('process.fishing_skiff.2'),
        localized_text('process.fishing_skiff.3'),
        localized_text('process.fishing_skiff.4'),
    ),
    'motor_yacht_22': (
        localized_text('process.motor_yacht_22.1'),
        localized_text('process.motor_yacht_22.2'),
        localized_text('process.motor_yacht_22.3'),
        localized_text('process.motor_yacht_22.4'),
    ),
    'motor_yacht_28': (
        localized_text('process.motor_yacht_28.1'),
        localized_text('process.motor_yacht_28.2'),
        localized_text('process.motor_yacht_28.3'),
        localized_text('process.motor_yacht_28.4'),
    ),
    'motor_yacht_35': (
        localized_text('process.motor_yacht_35.1'),
        localized_text('process.motor_yacht_35.2'),
        localized_text('process.motor_yacht_35.3'),
        localized_text('process.motor_yacht_35.4'),
    ),
    'electric_cat_9': (
        localized_text('fleet.electric_cat_9.process1'),
        localized_text('fleet.electric_cat_9.process2'),
        localized_text('fleet.electric_cat_9.process3'),
        localized_text('fleet.electric_cat_9.process4'),
    ),
    'pilot_boat_14': (
        localized_text('fleet.pilot_boat_14.process1'),
        localized_text('fleet.pilot_boat_14.process2'),
        localized_text('fleet.pilot_boat_14.process3'),
        localized_text('fleet.pilot_boat_14.process4'),
    ),
    'superyacht_42': (
        localized_text('fleet.superyacht_42.process1'),
        localized_text('fleet.superyacht_42.process2'),
        localized_text('fleet.superyacht_42.process3'),
        localized_text('fleet.superyacht_42.process4'),
    ),
    'superyacht_55': (
        localized_text('fleet.superyacht_55.process1'),
        localized_text('fleet.superyacht_55.process2'),
        localized_text('fleet.superyacht_55.process3'),
        localized_text('fleet.superyacht_55.process4'),
    ),
}


PROCESS.update(
    {key: tuple(stage['name'] for stage in boat['stages']) for key, boat in BOAT_TYPES.items() if key not in PROCESS}
)


SCHEDULING_POLICIES = {
    'manual': localized_text('scheduling_policies.manual.1'),
    'fifo': localized_text('scheduling_policies.fifo.1'),
    'edd': localized_text('scheduling_policies.edd.1'),
    'slack': localized_text('scheduling_policies.slack.1'),
}
