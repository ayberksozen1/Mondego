"""Calibration of the new-build catalogue against open build records.

The constants come from the calibration records of `experiments/calibration` (targets from `derive_calibration.py`);
the records kept for validation were not used. Refits keep their own profiles and are not changed.

The game runs on the catalogue's pace, about RESEARCH_TIME_SCALE times faster than real yards; the research
experiments run the same model at that time scale, so that their days are calendar days.
"""

# Share of the contract period, from signing to delivery, spent on design and procurement before construction
# starts: median of the 11 calibration records with both dates (interquartile range 0.23 to 0.49). The
# project waits this share of its quoted period before it can take a slipway, and its work content is
# reduced by the same share, so that design and construction together still fill the quoted period.
DESIGN_SHARE = 0.32
# Share of a new build's work done before launch, on the slipway: medians of 0.70 (government) and 0.88
# (commercial) of the construction time in the calibration records; the catalogue uses 0.75.
PRELAUNCH_WORK_SHARE = 0.75
# Real contract-to-delivery time over the catalogue's quoted period: 6.1 for government and 4.7 for commercial
# calibration records (medians), so naval programmes take 6.1 / 4.7 = 1.30 times as long as commercial
# builds of the same quoted period.
NAVAL_TIME_FACTOR = 1.30
# Real contract-to-delivery time over the catalogue's quoted period for commercial builds (median 4.7, 9 to
# 55 m, with little change in length: log-log slope 0.18). The research experiments multiply work content,
# design time, supplier lead times, quoted periods and order spacing by this factor.
RESEARCH_TIME_SCALE = 4.7
# Workers one hull can take in the simulation ruleset, per metre of length overall: the median of the crew-to-length
# ratios of four builds in the open labour records (experiments/data/open_engineering/labour_L.csv: 6 on 17.3 m, 13 on
# 25.9 m, about 15 on 26 m and about 23 on 33.2 m).
HULL_CREW_PER_METRE = 0.54

# Work-content factor per new-build design under the simulation ruleset: it multiplies the work of every stage so that
# a build alone in the yard of the scheduling study, under the crew limit, takes the build part of its quoted period.
# Fitted by experiments/calibration/fit_work_content.py; a design not listed keeps 1.
SIMULATION_WORK_FACTORS = {
    'bathyscaphe_10': 1.92,
    'buoy_tender_24': 2.34,
    'campus_research_17': 1.98,
    'canoe_3': 0.29,
    'car_ferry': 3.11,
    'classic_yacht_47': 1.95,
    'coastal_ferry': 2.07,
    'coastal_freighter': 2.83,
    'coastal_patrol_13': 1.76,
    'crew_cat_18': 2.21,
    'day_cruiser': 1.62,
    'dive_boat_15': 1.97,
    'dive_boat_7': 1.53,
    'dock_tug_17': 1.88,
    'electric': 1.44,
    'electric_cat_9': 1.57,
    'electric_taxi': 1.40,
    'fireboat_21': 2.11,
    'fishing': 1.53,
    'fishing_skiff': 1.42,
    'floating_home_11': 1.95,
    'floating_home_6': 1.48,
    'gulet_31': 2.84,
    'harbor_rib': 1.27,
    'harbor_tug': 2.29,
    'mahogany_runabout_10': 1.67,
    'motor_yacht_22': 2.22,
    'motor_yacht_28': 2.59,
    'motor_yacht_35': 2.87,
    'navy_academy_48': 2.82,
    'navy_buoy_tender_39': 2.82,
    'navy_cable_service_35': 2.82,
    'navy_dispatch_11': 2.17,
    'navy_dive_tender_15': 1.95,
    'navy_fireboat_32': 2.82,
    'navy_flagship_50': 2.82,
    'navy_fleet_logistics_46': 2.82,
    'navy_harbor_tug_26': 2.46,
    'navy_hospital_36': 2.82,
    'navy_liberty_8': 1.50,
    'navy_logistics_32': 2.89,
    'navy_medical_19': 2.01,
    'navy_ocean_research_41': 2.82,
    'navy_patrol_16': 1.92,
    'navy_patrol_24': 2.30,
    'navy_relief_43': 2.82,
    'navy_rescue_34': 2.82,
    'navy_sub_25': 2.46,
    'navy_support_44': 2.82,
    'navy_survey_29': 2.74,
    'navy_survey_cat_29': 2.76,
    'navy_training_26': 2.46,
    'navy_training_sail_23': 2.28,
    'patrol': 1.51,
    'pedalo_4': 1.77,
    'picnic_launch_5': 1.42,
    'pilot_boat_14': 1.97,
    'racing_dinghy': 2.21,
    'reef_cat_14': 2.15,
    'rescue_launch': 1.66,
    'research_vessel_48': 3.11,
    'sailing_cat_19': 2.31,
    'sailing_yacht_12': 2.03,
    'sea_ambulance_12': 1.58,
    'service': 1.32,
    'steel_workboat': 1.92,
    'superyacht_42': 1.95,
    'superyacht_55': 1.95,
    'tourist_sub_16': 1.95,
    'training_dinghy': 0.80,
    'wood_launch': 1.39,
    'yacht': 1.65,
}

# Price factor per new-build design under the simulation ruleset: it multiplies the price of every new build offered
# under that ruleset. Least squares of ln(contract value per vessel / catalogue price) on ln(length) over the nine
# calibration-split records with a value (2025 euros; experiments/calibration/fit_prices.py): ln f = 2.707 - 0.591 ln
# L, held at its value at 12 m below 12 m and at 55 m above. Refits keep their prices.
SIMULATION_PRICE_FACTORS = {
    'bathyscaphe_10': 3.45,
    'buoy_tender_24': 2.29,
    'campus_research_17': 2.81,
    'canoe_3': 3.45,
    'car_ferry': 1.93,
    'classic_yacht_47': 1.54,
    'coastal_ferry': 2.55,
    'coastal_freighter': 2.05,
    'coastal_patrol_13': 3.29,
    'crew_cat_18': 2.71,
    'day_cruiser': 3.45,
    'dive_boat_15': 3.02,
    'dive_boat_7': 3.45,
    'dock_tug_17': 2.81,
    'electric': 3.45,
    'electric_cat_9': 3.45,
    'electric_taxi': 3.45,
    'fireboat_21': 2.48,
    'fishing': 3.45,
    'fishing_skiff': 3.45,
    'floating_home_11': 3.45,
    'floating_home_6': 3.45,
    'gulet_31': 1.97,
    'harbor_rib': 3.45,
    'harbor_tug': 2.41,
    'mahogany_runabout_10': 3.45,
    'motor_yacht_22': 2.41,
    'motor_yacht_28': 2.09,
    'motor_yacht_35': 1.83,
    'navy_academy_48': 1.52,
    'navy_buoy_tender_39': 1.72,
    'navy_cable_service_35': 1.83,
    'navy_dispatch_11': 3.45,
    'navy_dive_tender_15': 3.02,
    'navy_fireboat_32': 1.93,
    'navy_flagship_50': 1.48,
    'navy_fleet_logistics_46': 1.56,
    'navy_harbor_tug_26': 2.18,
    'navy_hospital_36': 1.80,
    'navy_liberty_8': 3.45,
    'navy_logistics_32': 1.93,
    'navy_medical_19': 2.63,
    'navy_ocean_research_41': 1.67,
    'navy_patrol_16': 2.91,
    'navy_patrol_24': 2.29,
    'navy_relief_43': 1.62,
    'navy_rescue_34': 1.86,
    'navy_sub_25': 2.23,
    'navy_support_44': 1.60,
    'navy_survey_29': 2.05,
    'navy_survey_cat_29': 2.05,
    'navy_training_26': 2.18,
    'navy_training_sail_23': 2.35,
    'patrol': 3.45,
    'pedalo_4': 3.45,
    'picnic_launch_5': 3.45,
    'pilot_boat_14': 3.15,
    'racing_dinghy': 3.45,
    'reef_cat_14': 3.15,
    'rescue_launch': 3.45,
    'research_vessel_48': 1.52,
    'sailing_cat_19': 2.63,
    'sailing_yacht_12': 3.45,
    'sea_ambulance_12': 3.45,
    'service': 3.45,
    'steel_workboat': 3.15,
    'superyacht_42': 1.64,
    'superyacht_55': 1.40,
    'tourist_sub_16': 2.91,
    'training_dinghy': 3.45,
    'wood_launch': 3.45,
    'yacht': 2.91,
}


def calibrate_new_builds(boat_types):
    """Apply the calibration to every design of a catalogue in place; return the uncalibrated values.

    Naval designs get NAVAL_TIME_FACTOR on their quoted period and work content. Every design's work content
    is reduced by DESIGN_SHARE and split so that the hull stage, worked on the slipway before launch, holds
    PRELAUNCH_WORK_SHARE of it, the later stages sharing the rest in their original proportions.
    """
    original = {}
    for key, boat in boat_types.items():
        stages = boat['stages']
        original[key] = dict(duration=boat['duration'], efforts=tuple(s['effort'] for s in stages))
        factor = NAVAL_TIME_FACTOR if boat.get('naval_order') else 1.0
        boat['duration'] = max(1, round(boat['duration'] * factor))
        total = sum(s['effort'] for s in stages) * factor * (1 - DESIGN_SHARE)
        later = sum(s['effort'] for s in stages[1:])
        new = [total * PRELAUNCH_WORK_SHARE]
        for stage in stages[1:]:
            share = stage['effort'] / later if later else 1 / (len(stages) - 1)
            new.append(total * (1 - PRELAUNCH_WORK_SHARE) * share)
        for stage, effort in zip(stages, new):
            stage['effort'] = round(effort, 2)
    return original


def design_days(boat, time_scale=1.0):
    """Days of design and procurement after signing before a new build can take a slipway."""
    return max(1, round(DESIGN_SHARE * boat['duration'] * time_scale))
