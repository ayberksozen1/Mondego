"""Environment screens and player actions."""

from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.management import LAWYER_CORRECTION_DAYS, YARD_DISRUPTIONS
from yard_sim.catalogs.policies import POLICY_LABELS
from yard_sim.catalogs.safety import (
    ENVIRONMENT_FINES,
    ENVIRONMENT_LIMIT,
    EQUIPMENT_WARNING_THRESHOLD,
    PROTEST_THRESHOLD,
    SAFETY_WARNING_THRESHOLD,
)
from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS, PERIMETER_PLANTING, STRIKE_SATISFACTION_THRESHOLD
from yard_sim.catalogs.waste import TANKER_VOLUMES
from yard_sim.marine_wildlife import DOLPHIN_POLLUTION_LIMIT, clean_dolphin_water
from yard_sim.resources import localized_text
from yard_sim.weather import WIND_GENERATION_INDEX


class EnvironmentMenu:
    PLANTING_SECTION = 9

    def waste_panel(self):
        section = self.menu_tabs('waste', (localized_text('waste_ui.station'), localized_text('waste_ui.tanker')))
        if section:
            self.waste_tanker_panel()
        else:
            self.waste_storage_panel()

    def waste_storage_panel(self):
        g, h = self.g, self.h
        status = g.waste_station_view()
        if not status['enabled']:
            self.display_caption(0, 55, localized_text('waste_ui.unavailable'), 16, self.muted_color)
            return
        stored, maximum, overflow = (status[key] for key in ('storage', 'capacity', 'overflow'))
        fill = min(1.0, stored / maximum)
        color = self.coral if overflow else self.warning_color if fill >= 0.8 else self.positive_color
        self.heading_row(48, localized_text('waste_ui.store'))
        volume_value = localized_text('waste_ui.volume').format(
            stored=self.numeric_text(stored, 1), capacity=self.numeric_text(maximum)
        )
        h.fit_label(0, 71, 440, volume_value, 28, color, True)
        h.bar(0, 112, 440, 7, fill, color)
        if overflow:
            text = localized_text('waste_ui.overflow').format(amount=self.numeric_text(overflow, 1))
        elif fill >= 0.8:
            text = localized_text('waste_ui.near_full')
        else:
            text = localized_text('waste_ui.space')
        h.label(0, 135, text, 14, color if overflow else self.muted_color, wrap=437)
        daily = localized_text('waste_ui.daily').format(
            generated=self.numeric_text(status['generated'], 1), recycled=self.numeric_text(status['recycled'], 1)
        )
        h.fit_label(0, 174, 440, daily, 14, self.muted_color)
        if overflow and status['next_fine_day']:
            fine = localized_text('waste_ui.fine_due').format(day=status['next_fine_day'])
            h.fit_label(0, 196, 440, fine, 14, self.warning_color, True)
        elif status['last_fine_day']:
            fine = localized_text('waste_ui.last_fine').format(value=self.format_euros(status['fine_cost']))
            h.fit_label(0, 196, 440, fine, 14, self.coral, True)
        next_storage = status['station_upgrade']
        capacity = (
            localized_text('waste_ui.next_storage').format(capacity=self.numeric_text(next_storage['capacity']))
            if next_storage
            else ''
        )
        self._waste_improvement(
            229,
            'waste-station',
            localized_text('waste_ui.storage_improvement'),
            status['level'],
            3,
            next_storage,
            status['station_ready_day'],
            g.expand_waste_station,
            localized_text('waste_ui.expand'),
            capacity,
        )
        rate = localized_text('waste_ui.rate').format(rate=self.numeric_text(status['daily_recycling'], 1))
        build = (
            localized_text('waste_ui.build_recycle')
            if not status['recycling']
            else localized_text('waste_ui.upgrade_recycle')
        )
        self._waste_improvement(
            349,
            'recycling',
            localized_text('waste_ui.recycle'),
            status['recycling'],
            2,
            status['recycling_upgrade'],
            status['recycling_ready_day'],
            g.upgrade_waste_recycling,
            build,
            rate,
        )

    def _waste_improvement(self, y, illustration, title, level, limit, quote, ready_day, action, button_label, detail):
        h = self.h
        h.rect(0, y, 440, 104, self.background_color)
        h.art(5, y + 5, 65, 44, 'facility_art', f'{illustration}-{max(1, level)}')
        h.fit_label(81, y + 8, 228, title, 18, self.foreground_color, True)
        stage = localized_text('waste_ui.stage').format(level=level, limit=limit)
        level_text = h.fit_label(429, y + 9, 135, stage, 14, self.muted_color)
        level_text.node().setAlign(TextNode.ARight)
        if detail:
            h.fit_label(81, y + 33, 348, detail, 13, self.muted_color)
        if ready_day:
            pending = localized_text('waste_ui.upgrade_pending').format(day=ready_day)
            self.display_caption(11, y + 66, pending, 14, self.warning_color, True)
            return
        if quote is None:
            self.display_caption(11, y + 66, localized_text('waste_ui.max'), 14, self.positive_color, True)
            return
        terms = localized_text('waste_ui.investment').format(cost=self.format_euros(quote['cost']), days=quote['days'])
        h.fit_label(11, y + 66, 240, terms, 14, self.muted_color)
        button = h.button(246, y + 59, 183, 34, button_label, self.act(action), 'primary', quote['enabled'])
        h.explain_button(button, quote['reason'])

    def waste_tanker_panel(self):
        g, h = self.g, self.h
        status = g.waste_tanker_status()
        self.heading_row(48, localized_text('waste_ui.service'))
        stock = localized_text('waste_ui.ready_amount').format(amount=self.numeric_text(g.waste_storage, 1))
        self.display_caption(0, 72, stock, 20, bold_font=True)
        if status is None:
            message = localized_text('waste_ui.service_info')
        elif status['state'] == 'complete':
            message = localized_text('waste_ui.collected').format(
                amount=self.numeric_text(status['collected'], 1), day=status['completed_day']
            )
        elif (expected := g._tanker_forecast_day(status['arrival_day'])) is None:
            message = (
                localized_text('tanker.after_deadline').format(day=g.last_playable_day)
                if g.last_playable_day is not None
                else localized_text('tanker.booked_waiting')
            )
        else:
            detail = localized_text('waste_ui.tanker_weather') if status['state'] == 'weather' else ''
            message = (
                localized_text('waste_ui.booked').format(amount=self.numeric_text(status['volume']), day=expected)
                + ' '
                + detail
            )
        h.label(0, 105, message, 14, self.muted_color, wrap=438)
        self.schedule_rule(158)
        for index, capacity in enumerate(TANKER_VOLUMES):
            quote = g.waste_tanker_quote(capacity)
            y = 178 + index * 87
            h.rect(0, y, 440, 76, self.background_color)
            self.display_caption(
                11,
                y + 9,
                localized_text('waste_ui.tanker_size').format(amount=self.numeric_text(capacity)),
                17,
                self.foreground_color,
                True,
            )
            cost = self.format_euros(quote['cost'])
            expected = quote['forecast_day']
            terms = (
                localized_text('waste_ui.tanker_terms').format(cost=cost, days=expected - g.day)
                if expected is not None
                else localized_text('tanker.no_window').format(cost=cost)
            )
            h.fit_label(11, y + 43, 257, terms, 14, self.muted_color)
            book = h.button(
                275,
                y + 25,
                153,
                34,
                localized_text('waste_ui.call'),
                self.act(g.order_waste_tanker, capacity),
                'primary',
                quote['enabled'],
            )
            h.explain_button(book, quote['reason'])
        if h.app.vessel_scene.waste_tanker.watch_position is not None:
            h.button(0, 452, 211, 36, localized_text('waste_ui.watch'), h.app.focus_waste_tanker)

    def impact_panel(self):
        g = self.g
        if self.section_positions.get('impact', 0) == self.PLANTING_SECTION:
            self.tree_planting_panel()
            return
        if self.section_positions.get('impact', 0) == 8:
            self.incident_risk_panel()
            return
        sec = self._impact_section_tabs()
        subpanel = {
            7: self.electricity_impact_panel,
            0: self.yard_state_panel,
            5: self.atmospheric_scene,
            4: self.emergency_labels,
            3: self.occurrence_rows,
            2: self.impact_balance_panel,
        }.get(sec)
        if subpanel:
            subpanel()
            return
        evaluated_effects = g.policy_effects()
        if sec == 6:
            is_active, option_group, policy_domain = self._safety_policy_options()
        else:
            is_active, option_group, policy_domain = self._environment_policy_options()
        self._policy_option_cards(sec, is_active, option_group, policy_domain)
        if sec == 6:
            self._safety_policy_details()
        else:
            self._harbor_pollution_details()
        self._policy_balance_summary(sec, evaluated_effects)

    def _impact_section_tabs(self):
        """Draw the impact section tabs and return the selected section."""
        return self.menu_tabs(
            'impact',
            [
                localized_text('menus.impact.section.tab_labels.1'),
                localized_text('menus.impact.section.tab_labels.2'),
                localized_text('menus.impact.section.tab_labels.3'),
                localized_text('menus.impact.section.tab_labels.4'),
                localized_text('menus.impact.section.tab_labels.5'),
                localized_text('menus.impact.section.tab_labels.6'),
                localized_text('menus.impact.section.tab_labels.7'),
                localized_text('menus.impact.section.tab_labels.8'),
            ],
        )

    def _safety_policy_options(self):
        """Draw the safety policy heading and return the active mode, options and domain."""
        g = self.g
        savings_total = self.format_euros(g.safety_daily_savings('reduced'))
        average_value = self.format_euros(g.safety_daily_savings('medium'))
        is_active = g.safety
        option_group = [
            (
                'normal',
                localized_text('menus.impact.options.1'),
                localized_text('menus.impact.options.2'),
                'safety',
                'normal',
            ),
            (
                'medium',
                localized_text('menus.impact.options.3'),
                f'Daily savings {average_value}. Some safety measures are reduced.',
                'safety',
                'normal',
            ),
            (
                'reduced',
                localized_text('menus.impact.options.4'),
                f'Daily savings {savings_total}. Reputation falls by 1 point per day.',
                'safety',
                'reduced',
            ),
        ]
        self.heading_row(54, localized_text('menus.impact.heading.1'))
        policy_domain = 'safety'
        return is_active, option_group, policy_domain

    def _environment_policy_options(self):
        """Draw the environment policy heading and return the active mode, options and domain."""
        g = self.g
        is_active = g.environment
        option_group = [
            (
                'normal',
                POLICY_LABELS['environment']['normal'],
                localized_text('menus.impact.options.5'),
                'environment',
                'clean',
            ),
            (
                'reduced',
                localized_text('menus.impact.options.6'),
                localized_text('menus.impact.options.7'),
                'environment',
                'polluted',
            ),
            (
                'restoration',
                localized_text('menus.impact.options.8'),
                localized_text('menus.impact.options.9'),
                'environment',
                'recycling',
            ),
        ]
        self.heading_row(54, localized_text('menus.impact.heading.2'))
        policy_domain = 'environment'
        return is_active, option_group, policy_domain

    def _policy_option_cards(self, sec, is_active, option_group, policy_domain):
        """Draw one selectable card per policy option."""
        g = self.g
        start, step_value, height = (78, 54, 49) if sec == 6 else (82, 75, 66)
        for i, (selected_mode, name, description_text, kind, change) in enumerate(option_group):
            self.draw_card(
                0,
                start + i * step_value,
                440,
                height,
                kind,
                change,
                name,
                self.act(g.set_policy, policy_domain, selected_mode),
                is_active == selected_mode,
                description_text,
                g._check_open(),
                71,
            )

    def _safety_policy_details(self):
        """Draw the safety score, accident exposure, related links and recovery note."""
        g = self.g
        self.indicator_entry(243, localized_text('menus.impact.indicator.1'), g.safety_score, SAFETY_WARNING_THRESHOLD)
        e = g.risk_exposure()
        self.display_caption(
            0, 286, f'Estimated accident risk {self.numeric_text(g.incident_risk(e), 2)}%', 15, self.muted_color
        )
        self.display_caption(
            0,
            312,
            f'{self.numeric_text(e["crew"], 1)} crew-hours · {self.numeric_text(e["crane"], 1)} crane-hours',
            14,
            self.muted_color,
        )
        self.display_caption(
            0,
            338,
            f'Reduced protection for {g.policy_totals["unsafe_days"]} days  ·  Accidents {g.policy_totals["incidents"]}',
            14,
            self.warning_color,
        )
        self.h.button(
            0, 364, 139, 32, localized_text('menus.impact.button.1'), partial(self.open_yard_menu, 'facilities', 2)
        )
        self.h.button(
            147,
            364,
            146,
            32,
            localized_text('menus.impact.button.2'),
            partial(self.open_yard_menu, 'security', 0),
            'primary',
        )
        self.h.button(
            301,
            364,
            139,
            32,
            localized_text('clinic.safety.link'),
            partial(self.h.open, 'facilities', 6, support_choice='clinic'),
        )
        cases = sum(row['kind'] == 'injury' and row['end'] >= g.day for row in g.absences)
        recovery = localized_text('clinic.safety.recovery').format(days=g.clinic_recovery_days(e['day']), workers=cases)
        risk_bonus = 1 - g.health_staff_effects(e['day'])['accident_factor']
        if risk_bonus:
            recovery = localized_text('health.safety.summary').format(
                days=g.clinic_recovery_days(e['day']), workers=cases, risk=self.numeric_text(100 * risk_bonus, 1)
            )
        self.h.label(0, 398, recovery, 12, self.muted_color, wrap=438)

    def _harbor_pollution_details(self):
        """Draw the harbor water pollution reading and the wildlife note."""
        g = self.g
        self.display_caption(0, 319, 'Harbor water pollution', 18, bold_font=True)
        reading = self.h.fit_label(
            440,
            319,
            140,
            f'{self.numeric_text(g.pollution, 1)}/100',
            17,
            self.warning_color if g.pollution > 35 else self.positive_color,
            True,
        )
        reading.node().setAlign(TextNode.ARight)
        self.h.bar(0, 342, 440, 7, g.pollution / 100, self.warning_color if g.pollution > 35 else self.positive_color)
        wildlife = (
            'Dolphins may visit in calm seas'
            if clean_dolphin_water(g)
            else f'Dolphins need both readings at {DOLPHIN_POLLUTION_LIMIT} or lower'
        )
        self.h.fit_label(
            0, 354, 440, f'Channel {self.numeric_text(g.zones["channel"], 1)}/100 · {wildlife}', 13, self.muted_color
        )
        self.h.button(0, 374, 440, 30, localized_text('menus.impact.button.3'), partial(self.open_harbor_operations, 3))

    def _policy_balance_summary(self, sec, evaluated_effects):
        """Draw the daily balance and reputation effect of the active policies."""
        self.schedule_rule(429 if sec == 6 else 415)
        self.heading_row(433, localized_text('menus.impact.heading.3'))
        balance = evaluated_effects['net_savings']
        rep = evaluated_effects['reputation']
        self.display_caption(
            0,
            463,
            (localized_text('menus.impact.text_line.2') + self.format_euros(balance))
            if balance >= 0
            else (localized_text('menus.impact.text_line.3') + self.format_euros(-balance)),
            16,
            self.positive_color if balance >= 0 else self.warning_color,
            True,
        )
        self.display_caption(254, 463, f'Reputation {rep:+g}', 16, self.coral if rep < 0 else self.positive_color, True)
        if sec == 6:
            self.display_caption(0, 492, localized_text('menus.impact.text_line.4'), 13, self.muted_color)

    def electricity_impact_panel(self):
        g, h = self.g, self.h
        energy_readings = g.utility_projection()
        grid_emissions, avoided_emissions = g.electricity_emissions(energy_readings)
        plant_emissions = g.waste_emissions(energy_readings)
        _, total_avoided_emissions = g.electricity_emissions(g.utility_totals)

        self.heading_row(48, localized_text('menus.electricity.heading.1'))
        source_items = (
            (localized_text('menus.electricity.sources.1'), 'demand_kwh'),
            (localized_text('menus.electricity.sources.2'), 'used_kwh'),
            (localized_text('menus.electricity.sources.3'), 'waste_used_kwh'),
            (localized_text('menus.electricity.sources.4'), 'grid_kwh'),
        )
        for i, (caption_text, key) in enumerate(source_items):
            y = 73 + i * 23
            field_value = self.numeric_text(energy_readings[key], 1)
            if key == 'used_kwh':
                field_value += ' / ' + self.numeric_text(energy_readings['generated_kwh'], 1)
            field_value += ' kWh'
            if key == 'grid_kwh':
                field_value += ' · ' + self.format_euros(energy_readings['energy_cost'], 2)
            self.display_caption(0, y, caption_text, 14)
            h.label(
                440, y, field_value, 15, self.positive_color if key == 'used_kwh' else self.foreground_color, True
            ).node().setAlign(TextNode.ARight)
        self.schedule_rule(163)

        self.heading_row(177, localized_text('menus.electricity.heading.2'))
        values = dict(
            grid=grid_emissions, waste=plant_emissions, total=grid_emissions + plant_emissions, wind=avoided_emissions
        )
        rows = (
            (localized_text('menus.electricity.rows.1'), 'grid'),
            (localized_text('menus.electricity.rows.2'), 'waste'),
            (localized_text('menus.electricity.rows.3'), 'total'),
            (localized_text('menus.electricity.rows.4'), 'wind'),
        )
        for i, (caption_text, key) in enumerate(rows):
            y = 201 + i * 21
            color_value = (
                self.positive_color
                if key == 'wind'
                else self.coral
                if key == 'waste' and plant_emissions
                else self.foreground_color
            )
            self.display_caption(0, y, caption_text, 14)
            h.label(440, y, self.numeric_text(values[key], 1) + ' kg CO₂e', 15, color_value, True).node().setAlign(
                TextNode.ARight
            )
        self.display_caption(
            0,
            287,
            localized_text('menus.electricity.text_line.1')
            + ' · '
            + self.numeric_text(total_avoided_emissions, 1)
            + ' kg CO₂e',
            12,
            self.muted_color,
        )
        self.schedule_rule(310)

        self.heading_row(321, localized_text('menus.electricity.heading.3'))
        wind = GREEN_INSTALLATIONS['wind']
        minimum_value, _, maximum_value = wind['generation']
        detail = (
            f'{minimum_value:g}–{maximum_value:g} kWh/day · '
            + self.format_euros(wind['opex'])
            + localized_text('menus.electricity.detail_text.1')
        )
        self.electric_vessel_card(346, 'wind', detail)
        waste_installation_spec = GREEN_INSTALLATIONS['waste']
        operation = self.format_euros(waste_installation_spec['unit_cost'], 3) + '/kWh'
        detail = f'{waste_installation_spec["capacity"]:g} kWh/day · ' + operation
        self.electric_vessel_card(423, 'waste', detail)

    def electric_vessel_card(self, y, key, detail_note):
        g, h = self.g, self.h
        spec, state = GREEN_INSTALLATIONS[key], g.green[key]
        deadline = ''
        h.rect(0, y, 440, 70, self.background_color)
        h.rect(0, y, 3, 70, self.positive_color if key == 'wind' else self.coral)
        self.display_caption(13, y + 5, spec['label'], 16, bold_font=True)
        if not state['ordered_day']:
            current_state = localized_text('menus.electric_card.status.1') + f' · {spec["days"]} days'
            caption_text = localized_text('menus.electric_card.display_label.1') + self.format_euros(spec['cost'])
            callback = self.act(g.buy_green, key)
            deadline = g.investment_deadline_reason(g.day + spec['days'])
            control_enabled = g._check_open() and not deadline and g.cash >= spec['cost']
        elif not g.green_ready(key):
            current_state = self.facility_status(key)
            caption_text = localized_text('menus.electric_card.display_label.2')
            callback, control_enabled = h.next_day, g._check_open()
        else:
            current_state = self.facility_status(key)
            switch_on, switch_off = (
                (localized_text('menus.electric_card.1'), localized_text('menus.electric_card.2'))
                if key == 'wind'
                else (localized_text('menus.electric_card.3'), localized_text('menus.electric_card.4'))
            )
            caption_text = switch_off if state['enabled'] else switch_on
            callback, control_enabled = self.act(g.toggle_green, key), g._check_open()
        # Both lines share the card's height with the button on the right: keep them left of it.
        h.fit_label(13, y + 28, 262, detail_note, 13, self.muted_color)
        if key == 'waste':
            h.label(428, y + 7, localized_text('menus.electric_card.5'), 12, self.coral, True).node().setAlign(
                TextNode.ARight
            )
        h.fit_label(13, y + 48, 262, current_state, 12, self.coral if key == 'waste' else self.muted_color, minimum=11)
        control = h.button(
            283,
            y + 24,
            145,
            34,
            caption_text,
            callback,
            'primary' if not state['ordered_day'] and key == 'wind' else 'normal',
            control_enabled,
        )
        h.explain_button(control, deadline)

    def incident_risk_panel(self):
        g, h = self.g, self.h
        self.heading_row(8, localized_text('risk.heading'))
        h.label(0, 32, localized_text('risk.intro'), 13, self.muted_color, wrap=430)
        self.heading_row(74, localized_text('risk.yard'))
        risks = g.yard_disruption_risks()
        total = localized_text('risk.total').format(risk=self.numeric_text(sum(risks.values()), 2))
        h.label(440, 74, total, 13, self.foreground_color, True).node().setAlign(TextNode.ARight)
        for index, (kind, risk) in enumerate(risks.items()):
            spec = YARD_DISRUPTIONS[kind]
            y = 99 + index * 41
            if not index % 2:
                h.rect(0, y - 2, 440, 39, self.background_color)
            h.art(0, y + 1, 36, 33, 'yard_board', kind)
            self.display_caption(44, y, spec['label'], 15, self.foreground_color, True)
            h.label(
                433,
                y,
                f'{self.numeric_text(risk, 2)}%',
                15,
                self.warning_color if risk >= 2 else self.muted_color,
                True,
            ).node().setAlign(TextNode.ARight)
            h.fit_label(44, y + 20, 385, spec['tip'], 12, self.muted_color)
        self.schedule_rule(269)
        self.heading_row(284, localized_text('risk.known'))
        e = g.risk_exposure()
        old = (
            (localized_text('risk.fire'), g.fire_risk(e)),
            (localized_text('risk.accident'), g.incident_risk(e)),
            (localized_text('risk.crane'), g._next_shift_conditions().crane_breakdown_risk()),
            (localized_text('risk.strike'), g.strike_risk()),
            (localized_text('risk.theft'), g.theft_risk()),
            (localized_text('cyber.risk'), g.cyber_risk()),
        )
        for index, (label, probability) in enumerate(old):
            y = 307 + (index // 2) * 26
            x = (index % 2) * 226
            h.fit_label(x, y, 149, label, 13, self.muted_color, minimum=11)
            h.label(
                x + 214, y, f'{self.numeric_text(probability, 2)}%', 13, self.foreground_color, True
            ).node().setAlign(TextNode.ARight)
        h.label(0, 396, localized_text('risk.recent_rule'), 13, self.muted_color, wrap=430)
        self.display_caption(
            0,
            438,
            localized_text('cyber.score').format(score=g.information_security_score),
            14,
            self.foreground_color,
            True,
        )
        h.button(
            275,
            431,
            165,
            30,
            localized_text('cyber.staff'),
            partial(h.open, 'administration', 0, admin_pick='it_specialist', admin_grade_pick=None),
        )
        h.button(0, 466, 141, 36, localized_text('risk.maintenance'), partial(h.open, 'facilities', 2))
        h.button(
            149,
            466,
            141,
            36,
            localized_text('risk.treatment'),
            partial(h.open, 'facilities', 3, green_choice='treatment'),
        )
        h.button(298, 466, 142, 36, localized_text('risk.air'), partial(h.open, 'impact', 5))

    def tree_planting_panel(self):
        g, h = self.g, self.h
        level = len(g.planting_days)
        h.button(0, 0, 100, 32, '‹ Impact', partial(h.open, 'impact', 0, returning_to_menu=True))
        h.fit_label(112, 5, 220, 'Tree planting', 19, self.foreground_color, True)
        h.fit_label(342, 7, 96, f'{level} / {len(PERIMETER_PLANTING)} planted', 14, self.muted_color)

        h.label(0, 47, 'Environment bonus', 15, self.foreground_color, True)
        h.label(224, 47, 'Local air filtration', 15, self.foreground_color, True)
        h.fit_label(0, 70, 216, f'+{self.numeric_text(g.planting_bonus(), 2)} points', 18, self.positive_color, True)
        rate = self.numeric_text(g.planting_air_capacity(), 2)
        h.fit_label(224, 70, 216, f'Up to {rate} units / shift', 18, self.positive_color, True)
        h.fit_label(
            0, 101, 440, 'Each belt grows independently. Rates below are for mature trees.', 14, self.muted_color
        )

        for tier, stage in enumerate(PERIMETER_PLANTING, 1):
            y = 131 + (tier - 1) * 117
            h.rect(0, y, 440, 109, self.background_color)
            h.fit_label(12, y + 7, 418, f'{tier}. {stage["label"]}', 18, self.foreground_color, True)
            terms = (
                f'{stage["days"]} days to grow · +{stage["points"]} environment pts'
                f' · {self.numeric_text(stage["air_removal"], 2)} air units/shift'
            )
            h.fit_label(12, y + 33, 416, terms, 14, self.muted_color)
            if level >= tier:
                progress = g.planting_growth(tier)
                planted = g.planting_days[tier - 1]
                maturity = planted + stage['days']
                status = 'Mature' if g.day >= maturity else f'Mature on day {maturity}'
                h.fit_label(12, y + 62, 340, f'Planted day {planted} · {status}', 15, self.foreground_color)
                h.label(428, y + 62, f'{progress:.0%}', 15, self.positive_color, True).node().setAlign(TextNode.ARight)
                h.bar(12, y + 88, 416, 7, progress, self.positive_color)
            else:
                h.fit_label(12, y + 59, 205, self.format_euros(stage['cost']), 18, self.foreground_color, True)
                next_tier = tier == level + 1
                can_afford = g.cash >= stage['cost']
                button = h.button(
                    230,
                    y + 58,
                    198,
                    37,
                    f'Plant tier {tier}',
                    self.act(g.plant_perimeter, tier),
                    'primary',
                    next_tier and can_afford and g._check_open(),
                )
                if not next_tier:
                    requirement = f'Requires tier {tier - 1}'
                    h.explain_button(button, requirement)
                    h.fit_label(12, y + 83, 210, requirement, 13, self.muted_color)
                elif not can_afford:
                    h.explain_button(button, *h._money_for_button(stage['cost']))
                    h.fit_label(12, y + 83, 213, self.investment_cash_text(stage['cost']), 13, self.warning_color)

    def yard_state_panel(self):
        g, h = self.g, self.h
        self.indicator_entry(
            50, localized_text('menus.yard_status.indicator.1'), g.environment_score, PROTEST_THRESHOLD
        )
        h.fit_label(
            0,
            91,
            277,
            f'Water quality {int(g.water_score)}/100 · Air quality {int(g.air_score)}/100',
            14,
            self.muted_color,
        )
        h.button(287, 85, 153, 28, 'Tree planting ›', partial(h.open, 'impact', self.PLANTING_SECTION))
        if g.protest_active:
            h.fit_label(0, 120, 287, f'Protest until environment reaches {PROTEST_THRESHOLD}/100', 15, self.coral, True)
            h.button(297, 113, 143, 30, localized_text('menus.yard_status.button.1'), h.open_protest, 'danger')
        else:
            self.display_caption(
                0,
                120,
                f'Residents protest if the environment score drops below {PROTEST_THRESHOLD}/100.',
                14,
                self.muted_color,
            )
        destinations = [
            ('menus.impact.section.tab_labels.2', partial(self.change_section, 'impact', 1)),
            ('menus.impact.section.tab_labels.6', partial(self.change_section, 'impact', 5)),
            ('menus.impact.section.tab_labels.8', partial(self.change_section, 'impact', 7)),
        ]
        if g.WASTE_STATION_ENABLED:
            destinations.append(('waste_ui.title', h.open_waste_station))
        gap = 8
        width = (440 - gap * (len(destinations) - 1)) / len(destinations)
        for index, (caption, action) in enumerate(destinations):
            h.button(index * (width + gap), 152, width, 32, localized_text(caption), action)
        self.schedule_rule(198)
        self.indicator_entry(
            211, localized_text('menus.yard_status.indicator.2'), g.worker_satisfaction, STRIKE_SATISFACTION_THRESHOLD
        )
        if g.strike:
            labor_status = localized_text('union.status_strike')
        elif g.workers_union['notice_day']:
            labor_status = localized_text('union.status_bargaining')
        elif g.workers_union['warning_day']:
            labor_status = localized_text('union.status_warning')
        else:
            labor_status = f'Strike risk this shift {self.numeric_text(g.strike_risk(), 0)}%'
        h.fit_label(0, 251, 254, labor_status, 14, self.coral if g.strike else self.muted_color)
        h.button(266, 244, 174, 30, localized_text('menus.yard_status.button.5'), self.show_wages)
        self.schedule_rule(286)
        self.indicator_entry(
            300, localized_text('menus.yard_status.indicator.3'), g.safety_score, SAFETY_WARNING_THRESHOLD
        )
        self.display_caption(
            0, 340, f'Accident risk this shift {self.numeric_text(g.incident_risk(), 1)}%', 14, self.muted_color
        )
        h.button(
            266, 333, 174, 30, localized_text('menus.yard_status.button.6'), partial(self.change_section, 'impact', 6)
        )
        self.schedule_rule(375)
        self.indicator_entry(
            389, localized_text('menus.yard_status.indicator.4'), g.maintenance_score, EQUIPMENT_WARNING_THRESHOLD
        )
        self.display_caption(0, 431, localized_text('menus.yard_status.text_line.2'), 14, self.muted_color)
        h.button(
            266,
            424,
            174,
            30,
            localized_text('menus.yard_status.button.7'),
            partial(self.open_yard_menu, 'facilities', 2),
        )
        self.display_caption(0, 475, f'Shipyard reputation {g.reputation}/100', 14, self.muted_color)
        h.button(232, 464, 208, 33, localized_text('risk.link'), partial(h.open, 'impact', 8))

    def impact_balance_panel(self):
        g, h = self.g, self.h
        costs = g.policy_totals
        self.heading_row(57, localized_text('menus.impact_balance.heading.1'))
        rows = [
            (localized_text('menus.impact_balance.rows.1'), self.format_euros(costs['savings']), self.positive_color),
            (
                localized_text('menus.impact_balance.rows.2'),
                self.format_euros(costs['restoration_cost']),
                self.warning_color,
            ),
            (
                localized_text('menus.impact_balance.rows.3'),
                self.format_euros(costs['savings'] - costs['restoration_cost']),
                self.foreground_color,
            ),
            (localized_text('menus.impact_balance.rows.4'), self.numeric_text(costs['reputation_lost']), self.coral),
            (
                localized_text('menus.impact_balance.rows.5'),
                self.numeric_text(costs['reputation_gained']),
                self.positive_color,
            ),
            (localized_text('menus.impact_balance.rows.6'), self.numeric_text(costs['incidents']), self.warning_color),
        ]
        for i, (caption_text, field_value, color_value) in enumerate(rows):
            y = 97 + i * 43
            self.display_caption(0, y, caption_text, 16)
            self.display_caption(299, y, field_value, 16, color_value, True)
            self.schedule_rule(y + 29)
        for x, caption, value, color in (
            (0, localized_text('menus.impact.text_line.1'), g.pollution, self.warning_color),
            (228, localized_text('menus.air_quality.text_line.1'), g.air_pollution, self.coral),
        ):
            h.fit_label(x, 371, 212, caption, 16, self.muted_color, True)
            h.fit_label(x, 398, 212, f'{self.numeric_text(value, 0)}/100', 21, self.foreground_color, True)
            h.bar(x, 434, 212, 8, value / 100, color)
        h.button(
            0, 469, 214, 38, localized_text('menus.impact_balance.button.1'), partial(self.change_section, 'impact', 1)
        )
        h.button(
            222,
            469,
            218,
            38,
            localized_text('menus.impact_balance.button.2'),
            partial(self.change_section, 'impact', 5),
        )

    def green_facilities_panel(self):
        g, h = self.g, self.h
        choice = getattr(self, 'green_choice', 'treatment')
        for i, (key, spec) in enumerate(GREEN_INSTALLATIONS.items()):
            subtitle = self.facility_status(key)
            self.draw_card(
                0,
                50 + i * 61,
                440,
                55,
                'green_installation',
                key,
                spec['label'],
                partial(self.select_list_item, 'green_choice', key),
                choice == key,
                subtitle,
                True,
                82,
            )
        if choice == 'treatment':
            body = localized_text('menus.green_facilities.body.1')
        elif choice == 'wind':
            body = localized_text('menus.green_facilities.body.2')
        else:
            body = localized_text('menus.green_facilities.body.3')
        h.label(0, 236, body, 15, self.muted_color, wrap=434)
        u = g.utility_projection()
        self.schedule_rule(290)
        self.heading_row(301, localized_text('menus.green_facilities.heading.1'))
        for i, (label, k) in enumerate(
            (
                (localized_text('menus.green_facilities.1'), 'demand_kwh'),
                (localized_text('menus.green_facilities.2'), 'used_kwh'),
                (localized_text('menus.green_facilities.3'), 'waste_used_kwh'),
                (localized_text('menus.green_facilities.4'), 'grid_kwh'),
            )
        ):
            y = 329 + i * 24
            self.display_caption(0, y, label, 15)
            self.display_caption(
                272,
                y,
                f'{self.numeric_text(u[k], 0)} kWh',
                16,
                self.positive_color if k == 'used_kwh' else self.foreground_color,
                True,
            )
        self.display_caption(
            0,
            433,
            f'Grid {self.format_euros(u["energy_cost"], 2)}   ·   Operations {self.format_euros(u["opex"], 2)}/day',
            14,
            self.muted_color,
        )
        self.installation_buttons(choice, localized_text('menus.green_facilities.installation_buttons.1'))

    def facility_status(self, key):
        g = self.g
        spec, state = GREEN_INSTALLATIONS[key], g.green[key]
        if not state['ordered_day']:
            return self.format_euros(spec['cost']) + ' · ' + f'{spec["days"]} days to build'
        if not g.green_ready(key):
            return f'Under construction · Opens on day {state["ready_day"]}'
        if not state['enabled']:
            return localized_text('menus.facility_status.3')
        if key == 'wind' and g.weather not in WIND_GENERATION_INDEX:
            return localized_text('utility.wind_weather_hold')
        if key == 'waste' and not g.utility_projection()['waste_used_kwh']:
            return localized_text('menus.facility_status.1')
        return localized_text('menus.facility_status.2')

    def installation_buttons(self, key, panel_renderer, proceed_action=None):
        g, h = self.g, self.h
        spec, state = GREEN_INSTALLATIONS[key], g.green[key]
        if not state['ordered_day']:
            deadline = g.investment_deadline_reason(g.day + spec['days'])
            order = h.button(
                0,
                469,
                440,
                38,
                panel_renderer + ' · ' + self.format_euros(spec['cost']),
                self.act(g.buy_green, key),
                'primary',
                g._check_open() and not deadline and g.cash >= spec['cost'],
            )
            if deadline:
                h.explain_button(order, deadline)
            elif g._check_open() and g.cash < spec['cost']:
                self.investment_cash_hint(order, spec['cost'], 451)
        elif not g.green_ready(key):
            h.button(
                0, 469, 145, 38, localized_text('menus.installation_buttons.button.1'), partial(h.app.focus_green, key)
            )
            h.button(
                153,
                469,
                287,
                38,
                proceed_action or localized_text('menus.shift_summary.button.1'),
                h.next_day,
                'normal',
                g._check_open(),
            )
        else:
            h.button(
                0, 469, 145, 38, localized_text('menus.installation_buttons.button.1'), partial(h.app.focus_green, key)
            )
            h.button(
                153,
                469,
                287,
                38,
                localized_text('menus.installation_buttons.button.2')
                if state['enabled']
                else localized_text('menus.installation_buttons.button.3'),
                self.act(g.toggle_green, key),
                'normal',
                g._check_open(),
            )

    def environmental_inspection_panel(self):
        g, h = self.g, self.h
        self.heading_row(51, localized_text('menus.regulatory_inspection.heading.1'))
        self.display_caption(
            0,
            79,
            f'Environment {self.numeric_text(g.environment_score, 0)} / 100',
            27,
            self.coral if g.environment_score < ENVIRONMENT_LIMIT else self.positive_color,
            True,
        )
        h.label(0, 122, g.environment_notice(), 15, self.muted_color, wrap=433)
        self.display_caption(0, 192, localized_text('menus.regulatory_inspection.text_line.1'), 15, bold_font=True)
        for i in range(len(ENVIRONMENT_FINES)):
            amount = g.environment_fine_amount(i)
            y = 230 + i * 40
            self.display_caption(0, y, f'Fine {i + 1}', 16, self.muted_color)
            self.display_caption(
                155,
                y,
                self.format_euros(amount),
                17,
                self.coral if g.inspection['fines'] > i else self.foreground_color,
                True,
            )
            if i == 2:
                self.display_caption(
                    285, y, localized_text('menus.regulatory_inspection.text_line.2'), 14, self.coral, True
                )
        self.display_caption(0, 368, f'Fines paid {self.format_euros(g.inspection["total"])}', 15, self.warning_color)
        if g.admin_employed('lawyer') and not g.inspection['closed']:
            chance = g.lawyer_correction_chance()
            if chance:
                note = localized_text('legal.chance').format(
                    chance=self.numeric_text(100 * chance, 1), days=LAWYER_CORRECTION_DAYS
                )
            elif g.inspection.get('legal_appeal_used'):
                note = localized_text('legal.used')
            else:
                note = localized_text('legal.evidence')
            h.fit_label(0, 389, 436, note, 12, self.muted_color, minimum=9.5)
        h.label(
            0,
            404,
            f'Water {self.numeric_text(g.water_score)}/100 · Air {self.numeric_text(g.air_score)}/100. '
            'Inspections use the lower rating plus the tree planting contribution, up to 100.',
            14,
            self.muted_color,
            wrap=435,
        )
        if g.inspection['closed']:
            h.button(0, 467, 440, 39, localized_text('menus.regulatory_inspection.button.1'), h.restart, 'gold')
        else:
            h.button(
                0,
                467,
                214,
                39,
                localized_text('menus.regulatory_inspection.button.2'),
                partial(self.open_cutting_recovery),
                'primary',
            )
            h.button(
                222,
                467,
                218,
                39,
                localized_text('menus.regulatory_inspection.button.3'),
                partial(self.open_yard_menu, 'impact', 5),
            )

    def atmospheric_scene(self):
        g, h = self.g, self.h
        h.art(0, 52, 120, 86, 'sketch', 'air')
        self.display_caption(135, 59, localized_text('menus.air_quality.text_line.1'), 19, bold_font=True)
        self.display_caption(135, 90, f'{self.numeric_text(g.air_pollution, 1)} / 100', 25, self.warning_color, True)
        h.bar(0, 157, 440, 8, g.air_pollution / 100, self.coral)
        self.display_caption(
            0,
            187,
            f'Air quality {self.numeric_text(g.air_score, 0)}/100   ·   Water quality {self.numeric_text(g.water_score, 0)}/100',
            15,
            self.muted_color,
        )
        canopy = self.numeric_text(g.planting_air_capacity(), 2)
        h.fit_label(0, 211, 278, f'Tree canopy · Up to {canopy} local units/shift', 14, self.muted_color)
        h.button(291, 202, 149, 29, 'Tree planting ›', partial(h.open, 'impact', self.PLANTING_SECTION))
        self.heading_row(239, localized_text('menus.air_quality.heading.1'))
        current_state = (
            localized_text('menus.air_quality.status.1')
            if g.air_filter
            else localized_text('menus.air_quality.status.2')
            if g.air_filter_installed
            else localized_text('menus.air_quality.status.3')
        )
        self.display_caption(0, 268, current_state, 21, bold_font=True)
        h.label(0, 306, localized_text('menus.air_quality.label.1'), 15, self.muted_color, wrap=435)
        row = g.air_day
        if g.charging_station_active:
            avoided = self.numeric_text(row['charging_avoided'], 2)
            text = localized_text('charging.last_shift').format(avoided=avoided)
            h.fit_label(0, 355, 286, text, 13, self.muted_color)
            h.button(296, 348, 144, 30, localized_text('charging.title'), self.open_charging_station)
        self.display_caption(
            0,
            386,
            f'Last shift · Production {self.numeric_text(row["process"], 1)}   ·   Traffic {self.numeric_text(row["traffic"], 1)}   ·   Fire {self.numeric_text(row["fire"], 1)}',
            14,
            self.muted_color,
        )
        trees = row.get('tree_removal', 0.0)
        dispersed = max(0.0, row['removed'] - trees)
        h.fit_label(
            0,
            414,
            440,
            f'Filter {self.numeric_text(row["captured"], 2)} · '
            f'Dispersed {self.numeric_text(dispersed, 2)} · Trees {self.numeric_text(trees, 2)} units',
            14,
            self.muted_color,
        )
        self.display_caption(
            0,
            442,
            localized_text('menus.air_quality.text_line.2')
            + ' · '
            + self.numeric_text(row['waste'], 1)
            + ' '
            + localized_text('menus.air_quality.text_line.3'),
            14,
            self.coral if row['waste'] else self.muted_color,
        )
        action = (
            (
                localized_text('menus.air_quality.suggested_action.1')
                if g.air_filter
                else localized_text('menus.air_quality.suggested_action.2')
            )
            if g.air_filter_installed
            else localized_text('menus.air_quality.suggested_action.3')
        )
        h.button(
            0,
            467,
            440,
            39,
            action,
            self.act(g.set_air_filter, not g.air_filter),
            'primary',
            g._check_open() and (g.air_filter_installed or g.cash >= 18000),
        )
