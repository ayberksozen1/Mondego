"""Buildings and support facilities: upgrades, construction time and sites, and their
effects on the yard.
"""

from yard_sim.catalogs.campaign import MAX_OPEN_OFFERS
from yard_sim.catalogs.facilities import (
    BUILDINGS,
    FACILITY_CONSTRUCTION_DAYS,
    FACILITY_CONSTRUCTION_PHASES,
    SUPPORT_BUILDINGS,
    UPGRADES,
    YARD_CAPACITY_LABELS,
)
from yard_sim.catalogs.quality import CHARGING_BUILD_DAYS, CHARGING_STATION_COST
from yard_sim.catalogs.safety import NAVAL_SECURITY_SPECS
from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.catalogs.waste import WASTE_RECYCLING_TIERS, WASTE_STATION_TIERS
from yard_sim.catalogs.workshops import SHOP_TYPES
from yard_sim.resources import localized_text


class FacilitiesOperations:
    """`Game` mixin for buildings, upgrades and support facilities."""

    def buy_upgrade(self, key):
        """Buy the next level of an equipment upgrade; an extra berth is ordered as construction work."""
        if not self._check_open():
            return False, localized_text('game.buy_upgrade.1')
        if key not in UPGRADES:
            return False, 'Unknown upgrade.'
        if self.upgrades[key] >= UPGRADES[key]['max_level']:
            return False, localized_text('game.buy_upgrade.2')
        if key == 'bay' and (pending := self._facility_order('berth', key)):
            return False, self._facility_order_pending('berth', key, pending)
        cost = self.upgrade_cost(key)
        if self.cash < cost:
            return False, localized_text('game.buy_upgrade.3')
        if key == 'bay':
            return self._order_facility('berth', key, cost)
        self._money(-cost)
        self.upgrades[key] += 1
        self._log(f'{UPGRADES[key]["name"]} upgraded to level {self.upgrades[key]}.')
        return True, localized_text('game.buy_upgrade.4')

    def building_cost(self, key):
        """Return the price of a building's next level."""
        if key not in BUILDINGS:
            raise ValueError(localized_text('game.building_cost.1'))
        return round(BUILDINGS[key]['base_cost'] * 1.6 ** self.buildings[key])

    def upgrade_building(self, key):
        """Order the next level of a building, paying its cost."""
        if not self._check_open():
            return False, localized_text('game.upgrade_building.1')
        if key not in BUILDINGS:
            return False, localized_text('game.upgrade_building.2')
        if self.buildings[key] >= BUILDINGS[key]['max_level']:
            return False, localized_text('game.upgrade_building.3')
        if pending := self._facility_order('building', key):
            return False, self._facility_order_pending('building', key, pending)
        cost = self.building_cost(key)
        if self.cash < cost:
            return False, localized_text('game.upgrade_building.4')
        return self._order_facility('building', key, cost)

    def _facility_order(self, kind, key):
        return (self.facility_orders or {}).get(kind, {}).get(key)

    @staticmethod
    def _facility_levels_field(kind):
        return {
            'building': 'buildings',
            'shop': 'shop_levels',
            'capacity': 'yard_capacity_levels',
            'berth': 'upgrades',
        }[kind]

    def _facility_tier_number(self, kind, key):
        level = getattr(self, self._facility_levels_field(kind))[key]
        return level + 1

    def _facility_days_for(self, kind, key):
        tiers = FACILITY_CONSTRUCTION_DAYS.get(kind, {}).get(key, ())
        if not tiers:
            return 0
        index = self._facility_tier_number(kind, key) - 1 - int(kind == 'shop')
        return tiers[index] if 0 <= index < len(tiers) else 0

    def facility_construction_duration(self, kind, key):
        "Duration in days for the next obtainable core, workshop, capacity or berth tier."
        if kind == 'berth':
            return self._facility_days_for(kind, 'bay') if key == self.bays else 0
        return self._facility_days_for(kind, key)

    def _facility_order_name(self, kind, key):
        if kind == 'berth':
            return localized_text('construction.berth').format(number=self.bays + 1)
        if kind == 'building':
            return BUILDINGS[key]['name']
        if kind == 'shop':
            return SHOP_TYPES[key]['label']
        return YARD_CAPACITY_LABELS[key]

    def _facility_order_pending(self, kind, key, order):
        return localized_text('construction.pending').format(
            name=self._facility_order_name(kind, key), day=order['ready_day']
        )

    def _order_facility(self, kind, key, cost):
        ready_day = self.day + self._facility_days_for(kind, key)
        if reason := self.investment_deadline_reason(ready_day):
            return False, reason
        orders = self.facility_orders or {}
        self._money(-cost)
        updated = {**orders.get(kind, {}), key: dict(ordered_day=self.day, ready_day=ready_day)}
        self.facility_orders = {**orders, kind: updated}
        message = localized_text('construction.ordered').format(
            name=self._facility_order_name(kind, key), day=ready_day
        )
        self._log(message)
        return True, message

    def _advance_facility_orders(self, *, announce=False, ready_through=None):
        "Commission paid work at the shift boundary, using copies for forecast branches."
        if not self.facility_orders:
            return
        through = self.day if ready_through is None else ready_through
        remaining = {}
        for kind, group in self.facility_orders.items():
            for key, order in group.items():
                if order['ready_day'] > through:
                    remaining.setdefault(kind, {})[key] = order
                    continue
                field = self._facility_levels_field(kind)
                level = self._facility_tier_number(kind, key)
                name = self._facility_order_name(kind, key)
                locked = (
                    {boat for boat in BOAT_TYPES if not self.hull_fits(boat)}
                    if announce and kind == 'capacity' and len(self.offers) < MAX_OPEN_OFFERS
                    else ()
                )
                setattr(self, field, {**getattr(self, field), key: level})
                if kind == 'berth':
                    self.bays += 1
                if announce:
                    unlock = next((boat for boat in BOAT_TYPES if boat in locked and self.hull_fits(boat)), None)
                    if unlock is not None:
                        self._new_offer(unlock)
                    caption = 'construction.berth_ready' if kind == 'berth' else 'construction.ready'
                    self._log(localized_text(caption).format(name=name, level=level))
        if remaining:
            self.facility_orders = remaining
        else:
            self.__dict__.pop('facility_orders', None)

    def _facility_orders_consistent(self):
        orders = self.facility_orders
        if orders is None:
            return 'facility_orders' not in self.__dict__
        if not isinstance(orders, dict) or not orders or not orders.keys() <= FACILITY_CONSTRUCTION_DAYS.keys():
            return False
        for kind, group in orders.items():
            if not isinstance(group, dict) or not group or not group.keys() <= FACILITY_CONSTRUCTION_DAYS[kind].keys():
                return False
            for key, order in group.items():
                if not isinstance(order, dict) or order.keys() != {'ordered_day', 'ready_day'}:
                    return False
                ordered, ready = order['ordered_day'], order['ready_day']
                if type(ordered) is not int or type(ready) is not int or not 1 <= ordered <= self.day < ready:
                    return False
                if ready - ordered != self._facility_days_for(kind, key):
                    return False
        return True

    def facility_construction_sites(self):
        "Return underway physical work with a common day and progress representation."
        sites = []

        def add(kind, key, level, name, ordered, ready):
            if 0 < ordered <= self.day < ready:
                progress = (self.day - ordered) / (ready - ordered)
                phase = FACILITY_CONSTRUCTION_PHASES[int(progress * len(FACILITY_CONSTRUCTION_PHASES))]
                sites.append(
                    dict(
                        kind=kind,
                        key=key,
                        level=level,
                        name=name,
                        ordered_day=ordered,
                        ready_day=ready,
                        phase=phase,
                        progress=progress,
                    )
                )

        for kind, group in (self.facility_orders or {}).items():
            for key, order in group.items():
                site_key, level = (self.bays, 1) if kind == 'berth' else (key, self._facility_tier_number(kind, key))
                add(
                    kind,
                    site_key,
                    level,
                    self._facility_order_name(kind, key),
                    order['ordered_day'],
                    order['ready_day'],
                )
        for key, state in self.support_buildings.items():
            ready = state['ready_day']
            if ready > self.day:
                spec = SUPPORT_BUILDINGS[key]
                add(
                    'support',
                    key,
                    state['level'] + 1,
                    spec['label'],
                    ready - spec['levels'][state['level']]['days'],
                    ready,
                )
        for key, state in self.green.items():
            add('green', key, 1, GREEN_INSTALLATIONS[key]['label'], state['ordered_day'], state['ready_day'])
        for key, title in [('guardhouse', 'security.guardhouse'), ('fence', 'security.fence')]:
            ordered = (self.naval_security or {}).get(key, 0)
            add('security', key, 1, localized_text(title), ordered, ordered + NAVAL_SECURITY_SPECS[key][1])
        if self.WASTE_STATION_ENABLED:
            for key, level, tiers, title in (
                ('station', self.waste_station_level + 1, WASTE_STATION_TIERS, 'waste.station'),
                ('recycling', self.waste_recycling_level + 1, WASTE_RECYCLING_TIERS, 'waste.recycling'),
            ):
                ready = self.waste_station[key + '_ready_day']
                if ready > self.day:
                    spec = tiers[level - int(key == 'station')]
                    add('waste_station', key, level, localized_text(title), ready - spec['days'], ready)
        if site := self.charging_station:
            add('charging', None, 1, localized_text('charging.title'), site['ordered_day'], site['ready_day'])
        if site := self.harbour_breakwater:
            add(
                'breakwater',
                None,
                site['target'],
                localized_text('breakwater_ui.title'),
                site['ordered_day'],
                site['ready_day'],
            )
        if site := self.mega_dry_dock:
            add('dry_dock', None, 1, localized_text('mega.title'), site['ordered_day'], site['ready_day'])
        sites.sort(key=lambda site: (site['ready_day'], site['kind'], site['name']))
        return sites

    def facility_construction_site(self, kind, key=None):
        """Return the construction site underway for a facility kind and key, or None."""
        return next(
            (site for site in self.facility_construction_sites() if site['kind'] == kind and site['key'] == key), None
        )

    @staticmethod
    def _new_support_buildings(*, default_social=False):
        ready = {'canteen', 'parking'} if default_social else set()
        return {key: {'level': int(key in ready), 'ready_day': 0} for key in SUPPORT_BUILDINGS}

    @staticmethod
    def _support_buildings_consistent(states, day):
        if not isinstance(states, dict) or set(states) != set(SUPPORT_BUILDINGS):
            return False
        for key, state in states.items():
            if not isinstance(state, dict) or set(state) != {'level', 'ready_day'}:
                return False
            level, ready = state['level'], state['ready_day']
            spec = SUPPORT_BUILDINGS[key]
            if type(level) is not int or not 0 <= level <= len(spec['levels']):
                return False
            if type(ready) is not int:
                return False
            if ready != 0 and (level == len(spec['levels']) or not day < ready <= day + spec['levels'][level]['days']):
                return False
        return True

    def _staff_coverage(self, profile):
        capacity = profile.get('staff_capacity', self.workers)
        return min(1.0, capacity / max(1, self.workers))

    def support_effects(self):
        """Return the combined effects of the open support buildings, scaled by staff coverage where it applies."""
        effects = dict(production_bonus=0.0, savings=0, upkeep=0, satisfaction=0, rehabilitation=0.0)
        for key, state in self.support_buildings.items():
            if not state['level']:
                continue
            profile = SUPPORT_BUILDINGS[key]['levels'][state['level'] - 1]
            coverage = self._staff_coverage(profile)
            for name in effects:
                factor = coverage if name in ('satisfaction', 'rehabilitation') else 1
                effects[name] += profile.get(name, 0) * factor
        return effects

    @property
    def charging_station_active(self):
        """Whether the charging station is built and the car park is open."""
        return bool(
            self.CHARGING_STATION_ENABLED
            and self.charging_station
            and self.day >= self.charging_station['ready_day']
            and self.support_buildings['parking']['level']
        )

    def charging_station_blocker(self):
        """Explain why the charging station cannot be installed, or return an empty string."""
        if not self.CHARGING_STATION_ENABLED or not self._check_open():
            return localized_text('charging.unavailable')
        if not self.support_buildings['parking']['level']:
            return localized_text('charging.needs_parking')
        if self.charging_station_active:
            return localized_text('charging.active')
        if self.charging_station:
            return localized_text('charging.pending').format(day=self.charging_station['ready_day'])
        if reason := self.investment_deadline_reason(self.day + CHARGING_BUILD_DAYS):
            return reason
        if self.cash < CHARGING_STATION_COST:
            return localized_text('game.build_support.4')
        return ''

    def install_charging_station(self):
        """Order the charging station, paying its cost."""
        if blocker := self.charging_station_blocker():
            return False, blocker
        ready_day = self.day + CHARGING_BUILD_DAYS
        self._money(-CHARGING_STATION_COST)
        self.charging_station = dict(ordered_day=self.day, ready_day=ready_day)
        message = localized_text('charging.pending').format(day=ready_day)
        self._log(message)
        return True, message

    def _charging_station_consistent(self):
        station = getattr(self, 'charging_station', None)
        if station is None:
            return not self.air_day.get('charging_avoided')
        if not self.CHARGING_STATION_ENABLED or not isinstance(station, dict):
            return False
        if station.keys() != {'ordered_day', 'ready_day'} or not self.support_buildings['parking']['level']:
            return False
        ordered, ready = station['ordered_day'], station['ready_day']
        return (
            type(ordered) is int
            and type(ready) is int
            and 1 <= ordered <= self.day
            and ready == ordered + CHARGING_BUILD_DAYS
            and (ready <= self.day or not self.air_day.get('charging_avoided'))
        )

    def build_support(self, key):
        """Invest in the next level of a support building, which opens after its construction time."""
        if not self._check_open() or not isinstance(key, str) or key not in SUPPORT_BUILDINGS:
            return False, localized_text('game.build_support.1')
        state = self.support_buildings[key]
        spec = SUPPORT_BUILDINGS[key]
        if state['ready_day']:
            return False, localized_text('game.build_support.2')
        if state['level'] == len(spec['levels']):
            return False, localized_text('game.build_support.3')
        level = spec['levels'][state['level']]
        ready_day = self.day + level['days']
        if reason := self.investment_deadline_reason(ready_day):
            return False, reason
        if self.cash < level['cost']:
            return False, localized_text('game.build_support.4')
        self._money(-level['cost'])
        state['ready_day'] = ready_day
        name, ready = spec['label'], state['ready_day']
        result = f'Invested in {name}. It opens on day {ready}.'
        self._log(result)
        return True, result

    def _advance_support_buildings(self):
        for key, state in self.support_buildings.items():
            if state['ready_day'] != self.day:
                continue
            state['level'] += 1
            state['ready_day'] = 0
            spec = SUPPORT_BUILDINGS[key]
            level = state['level']
            reputation = spec['levels'][level - 1].get('reputation', 0)
            self.reputation = min(100, self.reputation + reputation)
            self._log(f'{spec["label"]} is now operational at level {level}.')
