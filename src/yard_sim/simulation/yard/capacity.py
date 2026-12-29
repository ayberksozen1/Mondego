"""Yard capacity: slipway, berth and mega-yard tiers, the hulls they fit and the
growth plan.
"""

import copy

from yard_sim.catalogs.facilities import (
    DRYDOCK_RESEARCH_LEVEL,
    FACILITY_CONSTRUCTION_DAYS,
    MEGA_YARD,
    SUBMERSIBLES,
    UPGRADES,
    YARD_CAPACITY_LABELS,
    YARD_CAPACITY_TIERS,
    YARD_GROWTH_GOALS,
    _minimum_yard_capacity,
)
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text


class CapacityOperations:
    """`Game` mixin for yard capacity and the growth plan."""

    def yard_capacity(self, key):
        """Return the current tier of a yard capacity kind."""
        return YARD_CAPACITY_TIERS[key][self.yard_capacity_levels[key]]

    @classmethod
    def mega_required(cls, item_type):
        """Return whether a hull type is too long for anything but the mega dry dock."""
        spec = BOAT_TYPES.get(item_type)
        return bool(cls.MEGA_YARD_ENABLED and spec and spec['length'] > MEGA_YARD['min_length'])

    @property
    def dry_dock_ready(self):
        """Whether the mega dry dock has been built."""
        return bool(self.mega_dry_dock and self.day >= self.mega_dry_dock['ready_day'])

    def mega_requirement_status(self):
        """Return (requirement, current, required) rows for ordering the mega dry dock."""
        spec = MEGA_YARD
        rows = (
            ('day', self.day, spec['day']),
            ('deliveries', self.stats['delivered'], spec['deliveries']),
            ('reputation', self.reputation, spec['reputation']),
            ('berths', self.bays, spec['fitout_berth'] + 1),
            ('dock', self.yard_capacity_levels['dock'], spec['dock_level']),
        )
        if self.GROWTH_GATES_ENABLED:
            rows += (('research', self.research_level, DRYDOCK_RESEARCH_LEVEL),)
        return rows

    def mega_requirements(self):
        """Return the labels of the mega dry dock requirements not yet met."""
        labels = {
            'day': localized_text('mega.req.day'),
            'deliveries': localized_text('mega.req.deliveries'),
            'reputation': localized_text('mega.req.reputation'),
            'berths': localized_text('mega.req.berths'),
            'dock': localized_text('mega.req.dock_level'),
            'research': localized_text('growth.research_mega'),
        }
        return [
            labels[key].format(value=required)
            for key, current, required in self.mega_requirement_status()
            if current < required
        ]

    def capacity_shortfalls(self, item_type, *, refit=False):
        """Return the capacity kinds too small for a hull type, with the level each needs.

        The level is None when no tier fits the hull; a refit only needs the dock.
        """
        missing = {}
        for key, level in self.yard_capacity_levels.items():
            if refit and key != 'dock':
                continue
            minimum = _minimum_yard_capacity(item_type, key)
            if minimum is None or level < minimum:
                missing[key] = minimum
        return missing

    def hull_fits(self, item_type, *, refit=False):
        """Return whether the yard can take a hull type, by research, capacity or the mega dry dock."""
        if self.order_research_requirement(item_type, refit=refit):
            return False
        if self.mega_required(item_type):
            return self.dry_dock_ready and self._dry_dock_design_fits(item_type)
        return item_type in BOAT_TYPES and not self.capacity_shortfalls(item_type, refit=refit)

    def capacity_reason(self, item_type, *, refit=False):
        """Explain why the yard cannot take a hull type, or return an empty string."""
        if item_type in SUBMERSIBLES and (reason := self.order_research_requirement(item_type, refit=refit)):
            return reason
        if self.mega_required(item_type):
            if not self._dry_dock_design_fits(item_type):
                return localized_text('mega.oversize')
            if not self.dry_dock_ready:
                if self.mega_dry_dock:
                    return localized_text('mega.until').format(day=self.mega_dry_dock['ready_day'])
                return localized_text('mega.required')
            return self.flagship_research_requirement(item_type, refit=refit)
        reasons = []
        for key, level in self.capacity_shortfalls(item_type, refit=refit).items():
            label = YARD_CAPACITY_LABELS[key]
            reasons.append(f'{label} stage {level}' if level is not None else f'{label} exceeds shipyard limits')
        return localized_text('game.capacity_reason.1') + ', '.join(reasons) if reasons else ''

    def buy_yard_capacity(self, key):
        """Order the next tier of a yard capacity kind."""
        if not self._check_open():
            return False, localized_text('game.buy_yard_capacity.1')
        if key not in YARD_CAPACITY_TIERS:
            return False, localized_text('game.buy_yard_capacity.2')
        level = self.yard_capacity_levels[key] + 1
        stages = YARD_CAPACITY_TIERS[key]
        if level == len(stages):
            return False, localized_text('game.buy_yard_capacity.3')
        if pending := self._facility_order('capacity', key):
            return False, self._facility_order_pending('capacity', key, pending)
        cost = stages[level]['cost']
        if self.cash < cost:
            return False, localized_text('game.buy_yard_capacity.4')
        return self._order_facility('capacity', key, cost)

    @staticmethod
    def growth_yard_name(goal):
        """Return the display name of a growth goal: the dry dock or a hull type."""
        return localized_text('growth.drydock') if goal == 'drydock' else BOAT_TYPES[goal]['name']

    def set_growth_goal(self, goal):
        """Pin a growth goal, or unpin it with None."""
        if goal is None:
            self.__dict__.pop('growth_goal', None)
            return True, localized_text('growth.unpinned_notice')
        if not isinstance(goal, str) or goal not in YARD_GROWTH_GOALS:
            return False, localized_text('growth.unavailable')
        self.growth_goal = goal
        return True, localized_text('growth.pinned_notice').format(goal=self.growth_yard_name(goal))

    def yard_growth_progress(self, goal):
        """Return the progress rows towards a growth goal, its next step and whether it is complete."""
        building = goal == 'drydock'
        delivered = not building and any(job['type'] == goal and not job.get('refit') for job in self.completed)
        complete = self.dry_dock_ready if building else delivered
        rows = []
        if complete:
            rows.append(('drydock' if building else 'delivery', 1, 1))
        elif building or self.mega_required(goal):
            if self.mega_dry_dock is None:
                rows.extend(self.mega_requirement_status())
                rows.append(('cash', self.cash, MEGA_YARD['cost']))
            rows.append(('drydock', int(self.dry_dock_ready), 1))
        else:
            for key, current in self.yard_capacity_levels.items():
                minimum = _minimum_yard_capacity(goal, key)
                if minimum:
                    rows.append((key, current, minimum))
        if not building and not complete:
            rows.append(('delivery', 0, 1))
        priority = (
            *YARD_CAPACITY_TIERS,
            'berths',
            'research',
            'deliveries',
            'reputation',
            'day',
            'cash',
            'drydock',
            'delivery',
        )
        missing = {key for key, current, target in rows if current < target}
        next_step = next((key for key in priority if key in missing), None)
        return dict(
            goal=goal,
            name=self.growth_yard_name(goal),
            rows=rows,
            next_step=next_step,
            complete=complete,
            done=len(rows) - len(missing),
        )

    def yard_capacity_investment(self, key, target):
        """Preview capacity and regulatory gates on a read-only yard projection."""
        if type(target) is not int:
            return None
        after = copy.copy(self)
        pending = None
        if key == 'drydock' and self.MEGA_YARD_ENABLED and self.mega_dry_dock is None and target == 1:
            current, cost, days = 0, MEGA_YARD['cost'], MEGA_YARD['build_days']
            after.mega_dry_dock = dict(ordered_day=self.day, ready_day=self.day)
            prerequisites = self.mega_requirements()
            considered = (kind for kind in BOAT_TYPES if self.mega_required(kind) and self._dry_dock_design_fits(kind))
        elif key in YARD_CAPACITY_TIERS:
            current = self.yard_capacity_levels[key]
            stages = YARD_CAPACITY_TIERS[key]
            if not current < target < len(stages):
                return None
            pending = self._facility_order('capacity', key)
            cost = sum(tier['cost'] for tier in stages[current + 1 : target + 1])
            days = sum(FACILITY_CONSTRUCTION_DAYS['capacity'][key][current:target])
            if pending:
                days += pending['ready_day'] - self.day - FACILITY_CONSTRUCTION_DAYS['capacity'][key][current]
            after.yard_capacity_levels = self.yard_capacity_levels | {key: target}
            prerequisites = (
                [self._facility_order_pending('capacity', key, pending)]
                if pending
                else [localized_text('menus.yard_capacity.explain_button.format.1').format(level=current + 1)]
                if target > current + 1
                else []
            )
            considered = (
                kind
                for kind in BOAT_TYPES
                if not self.mega_required(kind)
                and (minimum := _minimum_yard_capacity(kind, key)) is not None
                and current < minimum <= target
            )
        else:
            return None

        if not pending and (deadline := self.investment_deadline_reason(self.day + days)):
            prerequisites.append(deadline)
        boats = [(kind, after.capacity_reason(kind) or after.naval_gate(kind)) for kind in considered]
        boats.sort(key=lambda row: (bool(row[1]), BOAT_TYPES[row[0]]['length'], BOAT_TYPES[row[0]]['name']))
        expense = cost - YARD_CAPACITY_TIERS[key][current + 1]['cost'] if pending else cost
        return dict(
            current=current,
            target=target,
            days=days,
            cost=cost,
            cash_after=self.cash - expense,
            ready_day=pending['ready_day'] if pending else 0,
            requirements=prerequisites,
            boats=boats,
            unlocked=sum(not reason for _, reason in boats),
            can_buy=self._check_open() and not prerequisites and self.cash >= cost,
        )

    def upgrade_cost(self, key):
        """Return the price of the next level of an equipment upgrade."""
        if key not in UPGRADES:
            raise ValueError(localized_text('game.upgrade_cost.1'))
        return int(UPGRADES[key]['base_cost'] * 1.6 ** self.upgrades[key])
