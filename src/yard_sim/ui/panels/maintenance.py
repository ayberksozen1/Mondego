"""Maintenance screens and player actions."""

import copy
from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.materials import CRANE_SPARE
from yard_sim.catalogs.safety import (
    EQUIPMENT_SERVICE_COST,
    EQUIPMENT_SERVICE_RESTORE,
    EQUIPMENT_WARNING_THRESHOLD,
    FACILITY_MAINTENANCE,
    MAINTENANCE_PLAN_DAYS,
    PLANNED_MAINTENANCE_HOURS,
    SAFETY_WARNING_THRESHOLD,
    WORKSHOP_SERVICE_HOURS,
)
from yard_sim.catalogs.scheduling import CRANE_REPAIR_HOURS, CRANE_SHIFT_START
from yard_sim.resources import localized_text


class MaintenanceMenu:
    def open_equipment_maintenance(self, group, day=None):
        self.h.open('facilities', 2, maintenance_group=group, maintenance_pick=day)

    def maintenance_date_control(self, y, booked):
        g, h = self.g, self.h
        if not g.has_next_playable_shift():
            reason = g.operation_stop_reason() if not g._check_open() else localized_text('planning.no_next_shift')
            h.fit_label(0, y + 7, 440, reason, 14, self.warning_color)
            return None
        first, last = g.day + 1, g.playable_through(g.day + MAINTENANCE_PLAN_DAYS)
        day = max(first, min(last, self.maintenance_pick or booked or first))
        h.button(
            0,
            y,
            135,
            33,
            localized_text('menus.maintenance.button.2'),
            partial(self.select_list_item, 'maintenance_pick', day - 1),
            enabled=day > first,
        )
        h.centered(137, y + 7, 166, localized_text('maintenance.day').format(day=day), 16, self.foreground_color, True)
        h.button(
            305,
            y,
            135,
            33,
            localized_text('menus.maintenance.button.3'),
            partial(self.select_list_item, 'maintenance_pick', day + 1),
            enabled=day < last,
        )
        return day

    def maintenance_panel(self):
        group = self.maintenance_group
        if group == 'crane':
            self.crane_maintenance_panel()
            return
        if group == 'crane_repair':
            self.crane_repair_panel()
            return
        if group in FACILITY_MAINTENANCE:
            self.workshop_maintenance_panel(group)
            return

        g, h = self.g, self.h
        self.heading_row(54, localized_text('maintenance.overview'))
        self.display_caption(
            0,
            79,
            localized_text('maintenance.overall').format(condition=self.numeric_text(g.maintenance_score, 1)),
            17,
            bold_font=True,
        )
        cards = (
            (
                'crane',
                localized_text('maintenance.crane'),
                ('operation', 'crane'),
                localized_text('maintenance.crane_summary'),
            ),
            (
                'workshop',
                FACILITY_MAINTENANCE['workshop']['label'],
                ('workshop_art', ('fabrication', g.shop_levels['fabrication'])),
                localized_text('maintenance.workshop_summary'),
            ),
            (
                'site',
                FACILITY_MAINTENANCE['site']['label'],
                ('environment', 'water'),
                localized_text('maintenance.site_summary'),
            ),
        )
        damage = g.waterspout_damage
        for index, (key, label, art, summary) in enumerate(cards):
            y = 117 + index * 107
            row = g.maintenance_group_view(key)
            h.rect(0, y, 440, 98, self.background_color)
            h.art(5, y + 6, 75, 84, *art)
            self.display_caption(91, y + 9, label, 17, bold_font=True)
            score = localized_text('maintenance.condition').format(condition=self.numeric_text(row['condition'], 1))
            h.label(
                427,
                y + 11,
                score,
                14,
                self.warning_color if row['condition'] <= row['threshold'] else self.positive_color,
                True,
            ).node().setAlign(TextNode.ARight)
            affected = key in damage
            if affected:
                summary = localized_text('waterspout.damage').format(points=self.numeric_text(damage[key], 1))
            h.label(91, y + 37, summary, 12, self.warning_color if affected else self.muted_color, wrap=336)
            if plan := row['plan']:
                text_key = 'maintenance.booked' if g.arrival_within_session(plan['day']) else 'maintenance.old_booking'
                marker = localized_text(text_key).format(day=plan['day'])
            else:
                marker = self.format_euros(row['cost'])
            h.fit_label(91, y + 72, 182, marker, 13, self.warning_color if plan else self.muted_color)
            details = localized_text('waterspout.detail') if affected else localized_text('maintenance.details')
            h.button(280, y + 63, 149, 27, details, partial(self.open_equipment_maintenance, key))
        h.label(0, 457, localized_text('maintenance.overall_note'), 13, self.muted_color, wrap=436)

    def workshop_maintenance_panel(self, group):
        g, h = self.g, self.h
        row, spec = g.maintenance_group_view(group), FACILITY_MAINTENANCE[group]
        plan = row['plan']
        booked = plan['day'] if plan else 0
        ready = g._check_open()
        workshop = group == 'workshop'
        self.heading_row(50, spec['label'].upper())
        self.indicator_entry(79, localized_text('maintenance.condition_heading'), row['condition'], row['threshold'])
        if workshop:
            change = 100 * (1 - g.workshop_condition_factor())
            effect = localized_text('maintenance.workshop_effect').format(percent=self.numeric_text(change, 1))
        else:
            change = 100 * (g.site_condition_factor() - 1)
            effect = localized_text('maintenance.site_effect').format(percent=self.numeric_text(change, 1))
        self.display_caption(0, 135, effect, 15, self.warning_color if change else self.muted_color)
        self.display_caption(
            0,
            160,
            spec['skill'] + ' · ' + localized_text('maintenance.restore').format(points=spec['restore']),
            13,
            self.muted_color,
        )
        damage = g.waterspout_damage.get(group, 0.0)
        if damage:
            diagnosis = localized_text('waterspout.damage').format(points=self.numeric_text(damage, 1))
            self.display_caption(0, 186, diagnosis, 13, self.warning_color)
            purchase = localized_text('waterspout.repair').format(price=self.format_euros(row['cost']))
        else:
            self.display_caption(
                0,
                186,
                localized_text('maintenance.last').format(day=row['service_day'])
                if row['service_day']
                else localized_text('menus.maintenance.latest.1'),
                13,
                self.muted_color,
            )
            purchase = localized_text('maintenance.service_now').format(price=self.format_euros(row['cost']))
        h.button(0, 211, 440, 34, purchase, self.act(g.service_maintenance_group, group), enabled=row['can_service'])
        self.schedule_rule(259)
        self.heading_row(275, localized_text('maintenance.reserve_title'))
        if plan and not g.arrival_within_session(booked):
            label = localized_text('maintenance.old_booking').format(day=booked)
            self.display_caption(0, 299, label, 14, self.warning_color)
        elif plan:
            detail = localized_text('maintenance.booked').format(day=booked)
            if plan['reason']:
                detail += ' · ' + (
                    localized_text('maintenance.wait_funds')
                    if plan['reason'] == 'funds'
                    else localized_text('maintenance.wait_closure')
                )
            self.display_caption(0, 299, detail, 14, self.warning_color)
        elif g.has_next_playable_shift():
            self.display_caption(0, 299, localized_text('menus.maintenance.text_line.1'), 14, self.muted_color)
        day = self.maintenance_date_control(326, booked)
        hold = (
            localized_text('maintenance.workshop_hold').format(hours=WORKSHOP_SERVICE_HOURS)
            if workshop
            else localized_text('maintenance.site_hold')
        )
        serviced = copy.copy(g)
        serviced.facility_maintenance = g.facility_maintenance.copy()
        serviced.facility_maintenance[group] = dict(
            g.facility_maintenance[group], condition=min(100.0, row['condition'] + spec['restore'])
        )
        if workshop:
            comparison = localized_text('maintenance.workshop_comparison').format(
                saved=WORKSHOP_SERVICE_HOURS,
                before=self.numeric_text(100 * g.workshop_condition_factor(), 1),
                after=self.numeric_text(100 * serviced.workshop_condition_factor(), 1),
            )
        else:
            comparison = localized_text('maintenance.site_comparison').format(
                before=self.numeric_text(100 * g.site_condition_factor(), 1),
                after=self.numeric_text(100 * serviced.site_condition_factor(), 1),
            )
        h.label(0, 363, hold, 13, self.muted_color, wrap=437)
        h.label(0, 391, comparison, 13, self.muted_color, wrap=437)
        if plan:
            h.button(
                0,
                421,
                440,
                27,
                localized_text('menus.maintenance.button.5'),
                self.act(g.cancel_maintenance_group, group),
                enabled=ready,
            )
        h.button(0, 466, 155, 39, localized_text('maintenance.back'), h.back)
        label = localized_text('maintenance.reserve').format(price=self.format_euros(row['cost']))
        h.button(
            165,
            466,
            275,
            39,
            label,
            self.act(g.plan_maintenance_group, group, day),
            'primary',
            enabled=day is not None and day != booked,
        )

    def crane_repair_panel(self):
        g, h = self.g, self.h
        self.heading_row(53, localized_text('repair.title'))
        self.display_caption(
            0, 79, localized_text('repair.stock').format(stock=g.inventory[CRANE_SPARE]), 18, bold_font=True
        )
        shipments = [item for item in g.shipments if item['key'] == CRANE_SPARE]
        if shipments:
            eta = min(item['arrival'] for item in shipments)
            inbound = localized_text('repair.inbound').format(
                units=sum(item['quantity'] for item in shipments), day=eta
            )
        else:
            inbound = localized_text('repair.no_inbound')
        self.display_caption(0, 108, inbound, 14, self.muted_color)
        for lane in range(1, g.crane_count + 1):
            forecast = g.crane_repair_forecast(g.day + 1, lane)
            if forecast['status'] == 'available':
                message, color = localized_text('repair.operational'), self.positive_color
            elif forecast['status'] == 'repaired':
                message, color = (
                    localized_text('repair.applied').format(day=forecast['repair_day']),
                    self.positive_color,
                )
            elif forecast['repair_day'] is not None:
                day = forecast['repair_day']
                start = CRANE_SHIFT_START + g.crane_maintenance_hold(day) * (lane == 1)
                message = localized_text('repair.eta').format(day=day, time=start + CRANE_REPAIR_HOURS)
                color = self.warning_color
            elif g.inventory[CRANE_SPARE] or shipments:
                message, color = localized_text('repair.wait_shift'), self.warning_color
            else:
                message, color = localized_text('repair.waiting'), self.coral
            y = 148 + (lane - 1) * 50
            h.rect(0, y, 440, 43, self.background_color)
            self.display_caption(12, y + 9, localized_text('repair.lane').format(crane=lane), 15, bold_font=True)
            self.display_caption(93, y + 10, message, 14, color)
        self.schedule_rule(251)
        self.heading_row(269, localized_text('repair.buy_title'))
        for index, (key, label) in enumerate(
            (('reliable', localized_text('repair.order_standard')), ('fast', localized_text('repair.order_fast')))
        ):
            y = 300 + index * 46
            quote = g.material_order_terms(g.supplier_quote(CRANE_SPARE, 1, key))
            text = localized_text('repair.quote').format(cost=self.format_euros(quote['total']), day=quote['arrival'])
            self.display_caption(8, y + 8, text, 14, self.warning_color if quote['reason'] else self.muted_color)
            h.button(
                239,
                y,
                201,
                34,
                label,
                self.act(g.buy_crane_spare, key),
                'primary' if index else 'normal',
                quote['eligible'],
                disabled_help=h.material_order_help(quote),
            )
        h.label(
            0, 398, localized_text('repair.explainer').format(hours=CRANE_REPAIR_HOURS), 13, self.muted_color, wrap=438
        )
        h.button(0, 463, 440, 36, localized_text('repair.return'), h.back)

    def crane_maintenance_panel(self):
        g, h = self.g, self.h
        cost = EQUIPMENT_SERVICE_COST
        plan = g.maintenance_plan
        booked = plan['day'] if plan else 0
        ready = g._check_open()
        self.heading_row(50, localized_text('maintenance.crane_title'))
        self.indicator_entry(
            78, localized_text('maintenance.crane_condition'), g.maintenance, EQUIPMENT_WARNING_THRESHOLD
        )
        self.indicator_entry(
            124, localized_text('menus.maintenance.indicator.2'), g.safety_score, SAFETY_WARNING_THRESHOLD
        )
        latest = (
            f'Last maintenance · Day {g.service_day}' if g.service_day else localized_text('menus.maintenance.latest.1')
        )
        self.display_caption(0, 171, latest, 15, bold_font=True)
        h.button(
            0,
            197,
            440,
            34,
            localized_text('menus.maintenance.button.1') + self.format_euros(cost),
            self.act(g.service_equipment),
            enabled=ready and g.cash >= cost and g.maintenance < 100 and g.service_day != g.day,
        )
        self.schedule_rule(244)
        self.heading_row(260, localized_text('menus.maintenance.heading.2'))
        h.button(
            245,
            252,
            195,
            27,
            localized_text('repair.entry'),
            partial(self.open_equipment_maintenance, 'crane_repair'),
            'gold' if g._pending_crane_faults() else 'normal',
        )
        if plan and not g.arrival_within_session(booked):
            label = localized_text('maintenance.old_booking').format(day=booked)
            self.display_caption(0, 284, label, 15, self.warning_color)
        elif plan:
            state = f'Scheduled maintenance · Day {booked}'
            reason = {
                'funds': localized_text('maintenance.reason.get.funds.1'),
                'closure': localized_text('maintenance.reason.get.closure.1'),
            }.get(plan['reason'])
            self.display_caption(
                0,
                284,
                state + (' · ' + reason if reason else ''),
                15,
                self.warning_color if reason else self.positive_color,
            )
        elif g.has_next_playable_shift():
            self.display_caption(0, 284, localized_text('menus.maintenance.text_line.1'), 15, self.muted_color)
        day = self.maintenance_date_control(309, booked)
        if day is not None:
            hours = g.crane_count * g.crane_shift_hours(day) - PLANNED_MAINTENANCE_HOURS
            start, end = CRANE_SHIFT_START, CRANE_SHIFT_START + PLANNED_MAINTENANCE_HOURS
            self.display_caption(
                0,
                357,
                localized_text('crane.maintenance_capacity').format(start=start, end=end, hours=hours),
                15,
                self.muted_color,
            )
        risk = self.numeric_text(g.crane_breakdown_risk(), 1)
        self.display_caption(
            0,
            381,
            localized_text('crane.per_lane_risk').format(risk=risk),
            14,
            self.coral if g.maintenance < EQUIPMENT_WARNING_THRESHOLD else self.muted_color,
        )
        serviced = copy.copy(g)
        serviced.maintenance = min(100.0, g.maintenance + EQUIPMENT_SERVICE_RESTORE)
        serviced.maintenance_delay_days = 0
        h.label(
            0,
            402,
            localized_text('maintenance.crane_comparison').format(
                price=self.format_euros(cost),
                saved=PLANNED_MAINTENANCE_HOURS,
                risk=self.numeric_text(serviced.crane_breakdown_risk(), 1),
            ),
            13,
            self.muted_color,
            wrap=437,
        )
        if day is not None:
            h.button(
                0,
                433,
                440,
                24,
                localized_text('menus.maintenance.button.4'),
                partial(h.open, 'calendar', 1, calendar_service_day=day, calendar_page_pick=0),
            )
        action = localized_text('menus.maintenance.action.1') if plan else localized_text('menus.maintenance.action.2')
        h.button(
            0,
            461,
            253 if plan else 440,
            38,
            action,
            self.act(g.plan_maintenance, day),
            'primary',
            day is not None and day != booked,
        )
        if plan:
            h.button(
                262,
                461,
                178,
                38,
                localized_text('menus.maintenance.button.5'),
                self.act(g.cancel_maintenance),
                enabled=ready,
            )
