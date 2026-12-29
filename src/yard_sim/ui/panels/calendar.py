"""Calendar screens and player actions."""

import copy
from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.safety import FACILITY_MAINTENANCE, MAINTENANCE_PLAN_DAYS, YARD_CALENDAR_DAYS
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.catalogs.suppliers import SUPPLIERS
from yard_sim.catalogs.trades import SCHEDULING_POLICIES
from yard_sim.catalogs.workshops import PROJECT_SPECIALIST_ROLES, SHOP_TYPES
from yard_sim.coastal_climate import PORT_SNOW_TYPES
from yard_sim.presentation.labels import display_weather
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p
from yard_sim.ui.panels.climate_guide import hourly_tide, tide_guide, weather_effects, weather_guide


class CalendarMenu:
    HOURLY_TIDE_SECTION = 9
    MARINE_PLAN_SECTION = 10
    MARINE_RECORD_SECTION = 11

    @staticmethod
    def worksite_label(j):
        if j['location'] == 'drydock':
            return localized_text('mega.dry_dock')
        visible_designation = (
            localized_text('menus.station.role_name.1')
            if j['location'] == 'slipway'
            else localized_text('menus.station.role_name.2')
        )
        return f'{visible_designation} {j["bay"] + 1:02}'

    def move_calendar(self, first_value, selected_date=None, current_page_position=0):
        self.calendar_first_day, self.calendar_day_pick, self.calendar_page_pick = (
            first_value,
            selected_date,
            current_page_position,
        )
        if self.h.message == localized_text('calendar.no_later'):
            self.h.message = ''
        self.h.refresh()

    def set_calendar_filter(self, event_filter):
        self.agenda_filter = event_filter
        self.move_calendar(self.calendar_first_day, self.calendar_day_pick)

    @staticmethod
    def calendar_event_count(row, event_filter):
        deliveries = len(row['due'])
        arrivals = len(row['arrivals'])
        tests = len(row['sea_trials']) + len(row['technical_inspections']) + len(row['quality_checks'])
        work = (
            len(row['crane'])
            + len(row['workshops'])
            + len(row['float_out'])
            + len(row['refit_transfers'])
            + bool(row['maintenance'] or row['maintenance_reason'])
            + len(row['facility_services'])
            + len(row['construction'])
        )
        return {
            'all': deliveries + arrivals + tests + work,
            'deliveries': deliveries,
            'arrivals': arrivals,
            'tests': tests,
            'work': work,
        }[event_filter]

    def next_calendar_event(self, after):
        g = self.g
        event_filter = self.agenda_filter
        last_date = g.calendar_last_week() + YARD_CALENDAR_DAYS - 1
        operating_end = g._calendar_work_through(last_date)
        forecast_until = min(g.day + MAINTENANCE_PLAN_DAYS + YARD_CALENDAR_DAYS - 1, operating_end)
        booked = []
        if event_filter in ('all', 'deliveries'):
            booked.extend(job['due'] for job in g.jobs)
        if event_filter in ('all', 'arrivals'):
            booked.extend(shipment['arrival'] for shipment in g.shipments)
        if event_filter in ('all', 'tests'):
            booked.extend(day for day, *_ in g._quality_inspection_bookings() if forecast_until < day <= operating_end)
        if event_filter in ('all', 'work'):
            booked.extend(
                site['ready_day'] for site in g.facility_construction_sites() if site['ready_day'] <= operating_end
            )
        next_day = min((day for day in booked if day > after), default=None)
        if event_filter in ('all', 'work', 'tests'):
            end = min(forecast_until, next_day - 1) if next_day is not None else forecast_until
            if after < end:
                first = g.day + ((after + 1 - g.day) // YARD_CALENDAR_DAYS) * YARD_CALENDAR_DAYS
                cache = self._planning_preview_cache()
                for week in range(first, end + 1, YARD_CALENDAR_DAYS):
                    rows = self._planning_preview(cache, ('calendar', week), partial(g.yard_calendar, week))
                    match = next(
                        (
                            row['day']
                            for row in rows
                            if after < row['day'] <= end and self.calendar_event_count(row, event_filter)
                        ),
                        None,
                    )
                    if match is not None:
                        next_day = match
                        break
        if next_day is None:
            self.h.notice(localized_text('calendar.no_later'), False)
            return
        first = g.day + ((next_day - g.day) // YARD_CALENDAR_DAYS) * YARD_CALENDAR_DAYS
        self.move_calendar(first, next_day)

    def calendar_event_controls(self, day):
        h = self.h
        choices = (
            (0, 44, 'all', localized_text('calendar.all')),
            (48, 81, 'deliveries', localized_text('calendar.deliveries')),
            (133, 71, 'arrivals', localized_text('calendar.arrivals')),
            (208, 50, 'tests', localized_text('calendar.tests')),
            (262, 55, 'work', localized_text('calendar.work')),
        )
        for x, width, event_filter, title in choices:
            h.button(
                x,
                176,
                width,
                27,
                title,
                partial(self.set_calendar_filter, event_filter),
                'selected' if self.agenda_filter == event_filter else 'normal',
            )
        next_event = h.button(
            329, 176, 111, 27, localized_text('calendar.next'), partial(self.next_calendar_event, day)
        )
        h.explain_button(next_event, localized_text('calendar.next_hint'))

    def open_critical_path(self, job_id=None):
        h = self.h
        if h.tab == 'calendar' and self.section_positions.get('calendar') == 2:
            if not h.modal:
                self.critical_job = job_id
                self.calendar_page_pick = 0
                h.refresh()
            return
        h.open('calendar', 2, critical_job=job_id, calendar_page_pick=0)

    def _planning_preview_cache(self):
        # A saved snapshot avoids stale projections after nested orders or job state change.
        game = self.g
        if self._planning_game is not game or self._planning_state != vars(game):
            self._planning_game = game
            self._planning_state = copy.deepcopy(vars(game))
            self._planning_previews.clear()
        return self._planning_previews

    @staticmethod
    def _planning_preview(cache, key, compute):
        if key not in cache:
            result = compute()
            if len(cache) >= 12:
                cache.pop(next(iter(cache)))
            cache[key] = result
        return cache[key]

    def _critical_report(self, job_id):
        return self._planning_preview(
            self._planning_preview_cache(), ('critical', job_id), partial(self.g.critical_path, job_id)
        )

    def calendar_critical_path(self):
        g, h = self.g, self.h
        jobs = sorted(g.jobs, key=lambda row: (row['due'], row['id']))
        self.display_caption(0, 6, localized_text('path.title'), 20, bold_font=True)
        if not jobs:
            h.label(0, 53, localized_text('path.none'), 15, self.muted_color, wrap=435)
            return
        index = next((i for i, job in enumerate(jobs) if job['id'] == self.critical_job), 0)
        job = jobs[index]
        if self.critical_job != job['id']:
            self.critical_job = job['id']
            self.calendar_page_pick = 0
        h.button(0, 37, 32, 30, '‹', partial(self.open_critical_path, jobs[max(0, index - 1)]['id']), enabled=index > 0)
        name = f'#{job["id"]} · {job["name"]}'
        h.fit_label(45, 41, 347, name, 17, self.foreground_color, True)
        h.button(
            408,
            37,
            32,
            30,
            '›',
            partial(self.open_critical_path, jobs[min(index + 1, len(jobs) - 1)]['id']),
            enabled=index + 1 < len(jobs),
        )
        report = self._critical_report(job['id'])
        delivery, due = report['delivery_day'], report['due']
        headline = (
            localized_text('path.unknown_date').format(due=due)
            if delivery is None
            else localized_text('path.date').format(delivery=delivery, due=due)
        )
        self.display_caption(
            0, 80, headline, 15, self.warning_color if delivery is None or delivery > due else self.positive_color, True
        )
        h.label(0, 108, localized_text('path.assumption'), 13, self.muted_color, wrap=430)
        self.schedule_rule(153)
        if delivery is None:
            message = report['blocker'] or localized_text('path.horizon').format(days=report['horizon'])
            h.label(0, 175, message, 16, self.warning_color, wrap=438)
        elif report['rows']:
            self.heading_row(165, localized_text('path.heading'))
            rows = report['rows']
            page_count = (len(rows) + 3) // 4
            page = min(self.calendar_page_pick, page_count - 1)
            for row_index, row in enumerate(rows[page * 4 : page * 4 + 4]):
                self._critical_path_row(190 + row_index * 53, row)
            if page_count > 1:
                h.button(344, 410, 27, 24, '‹', partial(self.change_review_page, page - 1), enabled=page > 0)
                h.centered(
                    371,
                    414,
                    42,
                    localized_text('path.paging').format(page=page + 1, count=page_count),
                    11,
                    self.muted_color,
                    True,
                )
                h.button(
                    413, 410, 27, 24, '›', partial(self.change_review_page, page + 1), enabled=page + 1 < page_count
                )
            if report['omitted_shipments']:
                self.display_caption(
                    0,
                    413,
                    localized_text('path.order_limit').format(count=report['omitted_shipments']),
                    11,
                    self.muted_color,
                )
        else:
            self.display_caption(0, 175, localized_text('path.already_ready'), 15)
        h.button(
            0, 456, 210, 35, localized_text('path.open_job'), partial(self.open_project_card, job['id']), 'primary'
        )
        can_outsource = getattr(g, 'can_offer_paint_outsource', None)
        if hasattr(self, 'open_outsource_options') and (
            job.get('paint_order') or (can_outsource and can_outsource(job))
        ):
            h.button(
                230, 456, 210, 35, localized_text('path.open_offer'), partial(self.open_outsource_options, job['id'])
            )

    def _critical_path_row(self, y, row):
        h = self.h
        caption = (
            localized_text('path.shipment').format(name=row['label'], id=row['shipment_id'])
            if row['kind'] == 'shipment'
            else row['label']
        )
        date = localized_text('path.row_date').format(date=row['day'])
        late, early = row['late_by'], row['early_by']
        if late is None:
            effect = localized_text('path.up_unknown')
        elif late > 0:
            effect = localized_text('path.shifted').format(days=late)
        elif late < 0:
            effect = localized_text('path.delay_improves').format(days=-late)
        elif row['slack_capped']:
            effect = localized_text('path.slack_min').format(days=row['slack'])
        else:
            effect = localized_text('path.slack').format(days=row['slack'])
        if early is not None:
            effect += ' · ' + (
                localized_text('path.advance').format(days=early) if early else localized_text('path.no_advance')
            )
        if row['shipment_id'] is not None:
            h.button(0, y, 440, 47, '', partial(self.open_calendar_shipment, row['shipment_id']), 'nav')
        else:
            h.rect(0, y, 440, 47, self.background_color)
        h.rect(0, y, 3, 47, self.warning_color if not row['slack'] else self.line_row)
        h.fit_label(10, y + 4, 340, caption, 14, self.foreground_color, True)
        note = h.fit_label(429, y + 4, 76, date, 13, self.muted_color)
        note.node().setAlign(TextNode.ARight)
        h.fit_label(10, y + 25, 419, effect, 13, self.warning_color if not row['slack'] else self.muted_color)

    def yard_calendar_panel(self):
        section = self.section_positions.get('calendar', 0)
        if section == self.CLIMATE_GUIDE_SECTION:
            return weather_guide(self)
        if section == self.WEATHER_EFFECTS_SECTION:
            return weather_effects(self)
        if section == self.TIDE_GUIDE_SECTION:
            return tide_guide(self)
        if section == self.HOURLY_TIDE_SECTION:
            return hourly_tide(self)
        if section == self.MARINE_PLAN_SECTION:
            return self.marine_plan_panel()
        if section == self.MARINE_RECORD_SECTION:
            return self.marine_record_panel()
        if self.section_positions.get('calendar', 0) == self.WEATHER_FORECAST_SECTION:
            self.marine_forecast_panel()
            return None
        if self.section_positions.get('calendar', 0) == 4:
            self.calendar_project_priority()
            return None
        if self.section_positions.get('calendar', 0) == 3:
            self.calendar_projects()
            return None
        if self.section_positions.get('calendar', 0) == 2:
            self.calendar_critical_path()
            return None
        if self.section_positions.get('calendar', 0) == 1:
            self.calendar_review()
            return None
        g, h = self.g, self.h
        today = g.day
        last = g.calendar_last_week()
        first = min(last, max(today, self.calendar_first_day or today))
        days = self._planning_preview(
            self._planning_preview_cache(), ('calendar', first), partial(g.yard_calendar, first)
        )
        end_value = days[-1]['day']
        day = self.calendar_day_pick
        if day is None or not first <= day <= end_value:
            day = first
            self.calendar_day_pick = None
            self.calendar_page_pick = 0
        self.calendar_first_day = first
        h.fit_label(0, 5, 149, f'Days {first}–{end_value}', 19, self.foreground_color, True)
        h.button(155, 0, 145, 28, localized_text('schedule.open'), self.open_project_calendar, 'primary')
        h.button(306, 0, 134, 28, localized_text('path.title'), self.open_critical_path, 'primary')
        h.button(
            0,
            34,
            143,
            31,
            localized_text('menus.calendar.button.1'),
            partial(self.move_calendar, max(today, first - YARD_CALENDAR_DAYS)),
            enabled=first > today,
        )
        h.button(
            149,
            34,
            142,
            31,
            localized_text('menus.calendar.button.2'),
            partial(self.move_calendar, today, today),
            enabled=day != today,
        )
        h.button(
            297,
            34,
            143,
            31,
            localized_text('menus.calendar.button.3'),
            partial(self.move_calendar, min(last, first + YARD_CALENDAR_DAYS)),
            enabled=first < last,
        )
        for i, row in enumerate(days):
            x = i * 63
            data = row['day']
            docked = row['docks']
            occupancy = f'{len(docked)}/{row["capacity"]}' if docked is not None else '—'
            events = self.calendar_event_count(row, self.agenda_filter)
            h.button(
                x, 78, 60, 65, '', partial(self.move_calendar, first, data), 'selected' if data == day else 'normal'
            )
            h.centered(
                x,
                85,
                60,
                localized_text('menus.calendar.centered.1') if data == today else str(data),
                13,
                self.foreground_color,
                True,
            )
            h.centered(x, 104, 60, occupancy, 14, self.foreground_color, True)
            count = (
                localized_text('calendar.one_event')
                if events == 1
                else localized_text('calendar.event_count').format(count=events)
            )
            h.centered(x, 124, 60, count, 10, self.warning_color if events else self.muted_color)
        self.display_caption(0, 153, localized_text('menus.calendar.text_line.1'), 12, self.muted_color)
        self.calendar_event_controls(day)
        self.schedule_rule(211)
        row = days[day - first]
        current_state = (
            localized_text('menus.calendar.status.1') if row['estimated'] else localized_text('menus.calendar.status.2')
        )
        if row['docks'] is None:
            current_state = localized_text('menus.calendar.status.3')
        self.heading_row(219, f'DAY {day} · {current_state}')
        if not g.arrival_within_session(day):
            caption = localized_text('work.after_deadline').format(day=g.last_playable_day)
        else:
            caption = localized_text(
                'menus.calendar.caption.1' if row['docks'] is not None else 'menus.calendar.caption.2'
            )
        h.label(0, 242, caption, 12, self.muted_color, wrap=439)
        details = self.calendar_details(row, self.agenda_filter)
        for index, (title, detail, action, visual_style) in enumerate(
            self.calendar_page(details, partial(self.move_calendar, first, day))
        ):
            y = 278 + 45 * index
            self._agenda_item(y, title, detail, action, visual_style)
        if not details:
            self.display_caption(0, 288, localized_text('calendar.no_matches'), 15, self.muted_color)
        return None

    def open_marine_forecast(self):
        self.h.open('calendar', self.WEATHER_FORECAST_SECTION)

    def open_marine_plan(self, job_id=None):
        fields = {} if job_id is None else dict(marine_plan_job=job_id)
        self.h.open('calendar', self.MARINE_PLAN_SECTION, **fields)

    def open_marine_record(self):
        self.h.open('calendar', self.MARINE_RECORD_SECTION)

    def step_marine_plan(self, step):
        ids = [job['id'] for job in self.g.marine_plan_projects()]
        if ids:
            index = ids.index(self.marine_plan_job) if self.marine_plan_job in ids else 0
            self.marine_plan_job = ids[(index + step) % len(ids)]
        self.h.refresh()

    def _marine_plan_cell(self, row, cell, kind):
        """Text and colour of one launch or trial cell of the window planner."""
        if cell is None:
            return localized_text('marine_plan.not_needed'), self.muted_color
        if not row['in_session']:
            return localized_text('marine_plan.after_deadline'), self.muted_color
        if cell['state'] == 'open':
            text = (
                localized_text('marine_plan.window').format(start=cell['start'], end=cell['end'])
                if kind == 'launch'
                else localized_text('marine_plan.trial.open').format(hour=cell['hour'])
            )
            return text, self.positive_color
        return localized_text(
            f'marine_plan.{"state" if kind == "launch" else "trial"}.{cell["state"]}'
        ), self.warning_color

    def marine_plan_panel(self):
        g, h = self.g, self.h
        plan = g.marine_window_plan(self.marine_plan_job)
        h.button(0, 0, 170, 32, localized_text('marine_plan.back'), self.open_marine_forecast)
        h.button(296, 0, 144, 32, localized_text('marine_plan.record_button'), self.open_marine_record)
        projects = plan['projects']
        if not projects:
            self.heading_row(48, localized_text('marine_plan.title'))
            h.label(0, 82, localized_text('marine_plan.none'), 15, self.muted_color, wrap=436)
            return
        self.marine_plan_job = plan['job_id']
        index = next(i for i, row in enumerate(projects) if row['id'] == plan['job_id'])
        several = len(projects) > 1
        h.button(
            0, 42, 34, 30, localized_text('marine_plan.previous'), partial(self.step_marine_plan, -1), enabled=several
        )
        h.button(
            406, 42, 34, 30, localized_text('marine_plan.next'), partial(self.step_marine_plan, 1), enabled=several
        )
        title = localized_text('marine_plan.project').format(name=plan['name'], index=index + 1, count=len(projects))
        h.fit_label(42, 48, 356, title, 15, self.foreground_color, True)
        draught = self.numeric_text(plan['draught'], 2)
        if plan['departure']:
            key = 'launch_detail' if plan['departure'] == 'launch' else 'float_detail'
            detail = localized_text(f'marine_plan.{key}').format(
                hours=plan['lift_hours'], draught=draught, depth=self.numeric_text(plan['depth'], 2)
            )
        else:
            detail = localized_text('marine_plan.afloat_detail').format(draught=draught)
        h.fit_label(0, 80, 440, detail, 13, self.muted_color)
        self.heading_row(104, localized_text('marine_plan.title'))
        launch_column = 'float_out' if plan['departure'] == 'float_out' else 'launch'
        columns = ((8, 70, 'day'), (82, 118, 'weather'), (204, 114, launch_column), (322, 114, 'trial'))
        for x, width, key in columns:
            h.fit_label(x, 129, width, localized_text(f'marine_plan.column.{key}'), 11, self.muted_color, True)
        for index, row in enumerate(plan['rows']):
            y = 148 + index * 38
            h.rect(0, y, 440, 35, self.background_color)
            day = localized_text('weather.day').format(day=row['day'])
            launch = self._marine_plan_cell(row, row['launch'], 'launch')
            trial = self._marine_plan_cell(row, row['trial'], 'trial')
            values = (
                (day, self.foreground_color),
                (display_weather(row['weather']), self.foreground_color),
                launch,
                trial,
            )
            for (x, width, key), (caption, ink) in zip(columns, values):
                h.fit_label(x, y + 9, width, caption, 13, ink, key in ('launch', 'float_out', 'trial'), minimum=10)
        h.label(0, 418, localized_text('marine_plan.note'), 12, self.muted_color, wrap=436)

    def _marine_record_view(self):
        key = (id(self.g), self.g.day)
        if getattr(self, '_marine_record_key', None) != key:
            self._marine_record_key, self._marine_record_value = key, self.g.marine_record()
        return self._marine_record_value

    def marine_record_panel(self):
        h = self.h
        h.button(0, 0, 170, 32, localized_text('marine_record.back'), self.open_marine_plan)
        record = self._marine_record_view()
        self.heading_row(48, localized_text('marine_record.title').format(days=record['days']))
        if not record['days']:
            h.label(0, 82, localized_text('marine_record.none'), 15, self.muted_color, wrap=436)
            return
        rows = [(key, record[key], True) for key in ('storm', 'strong_winds', 'fog', 'trial_blocked')]
        rows += [
            ('crane_wind', record['crane_wind_job_days'], False),
            ('crane_wait', record['crane_wait_job_days'], False),
        ]
        for index, (key, value, share) in enumerate(rows):
            y = 78 + index * 46
            h.rect(0, y, 440, 42, self.background_color)
            h.fit_label(10, y + 5, 330, localized_text(f'marine_record.{key}'), 14, self.foreground_color, True)
            count = h.fit_label(430, y + 5, 80, str(value), 15, self.foreground_color, True)
            count.node().setAlign(TextNode.ARight)
            if share:
                percent = self.numeric_text(100 * value / record['days'], 1)
                h.fit_label(
                    10, y + 24, 330, localized_text('marine_record.share').format(share=percent), 12, self.muted_color
                )
        h.label(0, 78 + len(rows) * 46 + 6, localized_text('marine_record.note'), 12, self.muted_color, wrap=436)

    def open_hourly_tide(self):
        self.h.open('calendar', self.HOURLY_TIDE_SECTION)

    def marine_forecast_panel(self):
        g, h = self.g, self.h
        today = g.marine_conditions()
        h.button(
            0, 0, 125, 32, localized_text('weather.calendar'), partial(h.open, 'calendar', 0, returning_to_menu=True)
        )
        h.fit_label(138, 7, 150, localized_text('weather.title'), 17, self.foreground_color, True)
        h.button(296, 0, 144, 32, localized_text('marine_plan.button'), self.open_marine_plan)
        h.rect(0, 43, 440, 147, self.background_color)
        date = localized_text('weather.today').format(day=today['day'], season=today['season_label'])
        high = f'Daily high {today["temperature_c"]:.0f} °C'
        h.fit_label(12, 51, 215, date, 14, self.muted_color)
        h.fit_label(
            230,
            51,
            198,
            high + (' · Heat' if today['hot'] else ''),
            14,
            self.warning_color if today['hot'] else self.muted_color,
        )
        snow = today['snow_kind']
        sky = snow if snow in PORT_SNOW_TYPES else today['sky']
        conditions = [display_weather(sky)]
        if today['weather'] != sky:
            conditions.append(today['weather_label'])
        h.fit_label(12, 73, 416, ' · '.join(conditions), 21, self.foreground_color, True)
        details = [f'{today["sea_label"]} sea', f'Peak gust {today["gust_kmh"]:.0f} km/h']
        if today['morning_fog'] and today['weather'] != 'fog':
            details.append('Morning fog until 10:00')
        h.fit_label(12, 98, 416, ' · '.join(details), 12, self.muted_color)
        for x, name in ((12, 'offshore'), (227, 'harbor')):
            h.fit_label(x, 119, 201, localized_text(f'weather.{name}_waves'), 13, self.muted_color)
            height = localized_text('weather.wave_height').format(height=self.numeric_text(today[f'{name}_hs'], 1))
            h.fit_label(x, 135, 201, height, 21, self.foreground_color, True)
        status = self.marine_trial_status(today)
        if reason := self.marine_trial_reason(today):
            status += ' · ' + reason
        text = localized_text('weather.trial_status').format(status=status)
        h.fit_label(12, 165, 416, text, 13, self.warning_color if today['trial_blocked'] else self.muted_color)

        self.heading_row(204, localized_text('weather.forecast_heading'))
        columns = (
            (8, 68, 'day'),
            (82, 133, 'weather'),
            (221, 62, 'offshore'),
            (289, 60, 'harbor'),
            (355, 77, 'trials'),
        )
        for x, width, key in columns:
            h.fit_label(x, 229, width, localized_text(f'weather.column.{key}'), 11, self.muted_color, True)
        for index in range(4):
            day = today['day'] + index + 1
            row = g.marine_conditions(day, forecast=True)
            y = 248 + index * 42
            h.rect(0, y, 440, 39, self.background_color)
            color = self.warning_color if row['trial_blocked'] else self.positive_color
            snow = row['snow_kind']
            seasonal_snow = snow in PORT_SNOW_TYPES
            values = (
                (
                    localized_text('weather.tomorrow') if index == 0 else localized_text('weather.day').format(day=day),
                    self.foreground_color,
                ),
                (display_weather(snow) if seasonal_snow else row['weather_label'], self.foreground_color),
                (
                    localized_text('weather.wave_height').format(height=self.numeric_text(row['offshore_hs'], 1)),
                    self.foreground_color,
                ),
                (
                    localized_text('weather.wave_height').format(height=self.numeric_text(row['harbor_hs'], 1)),
                    self.foreground_color,
                ),
                (self.marine_trial_status(row), color),
            )
            for (x, width, key), (caption, ink) in zip(columns, values):
                has_detail = (
                    key == 'weather' or (key == 'day' and index == 0) or (key == 'trials' and row['trial_reason'])
                )
                h.fit_label(x, y + (3 if has_detail else 10), width, caption, 13, ink, key == 'trials', minimum=10)
            if not index:
                date = localized_text('weather.day').format(day=day)
                h.fit_label(8, y + 21, 68, date, 11, self.muted_color, minimum=9)
            outlook = f'High {row["temperature_c"]:.0f} °C'
            if seasonal_snow and row['weather'] != snow:
                outlook += ' · ' + row['weather_label']
            elif row['morning_fog'] and row['weather'] != 'fog':
                outlook += ' · AM fog'
            elif not seasonal_snow and row['sky'] != row['weather']:
                outlook += ' · ' + row['sky_label']
            h.fit_label(82, y + 21, 133, outlook, 11, self.muted_color, minimum=9)
            if reason := self.marine_trial_reason(row):
                h.fit_label(355, y + 21, 77, reason, 11, self.muted_color, minimum=9)
        opening = g.tide_status(hour=8.0)
        turning = 'high' if opening['next_high'] else 'low'
        minute = round(opening['next_hour'] * 60) % 1440
        h.fit_label(
            0,
            420,
            293,
            f'08:00 tide · {opening["height"]:.2f} m · {turning} at {minute // 60:02}:{minute % 60:02}',
            14,
            self.foreground_color,
        )
        h.button(301, 414, 139, 28, 'Hourly tide', self.open_hourly_tide)
        h.label(0, 444, localized_text('weather.forecast_note'), 12, self.muted_color, wrap=436)
        waterspout = self.h.app.harbor_scene.current_waterspout(g)
        caption = localized_text('weather.watch_waterspout' if waterspout else 'weather.watch_waves')
        h.button(0, 474, 194, 33, caption, h.app.focus_sea_weather, 'primary')
        h.button(200, 474, 240, 33, 'Climate guide', partial(h.open, 'calendar', self.CLIMATE_GUIDE_SECTION))

    def open_project_calendar(self):
        self.h.open('calendar', 3, calendar_page_pick=0)

    def open_project_priority(self, job_id):
        self.h.app.auto = False
        self.h.open('calendar', 4, shared_priority_job=job_id, calendar_page_pick=0)

    def calendar_projects(self):
        g, h = self.g, self.h
        last = g.calendar_last_week()
        first = min(last, max(g.day, self.calendar_first_day or g.day))
        week = self._planning_preview(
            self._planning_preview_cache(), ('shared_calendar', first), partial(g.shared_project_calendar, first)
        )
        self.calendar_first_day = first
        day = self.calendar_day_pick
        if day is None or not first <= day <= week[-1][0]:
            day = first
            self.calendar_day_pick = day
            self.calendar_page_pick = 0
        h.fit_label(0, 5, 196, localized_text('schedule.open'), 21, self.foreground_color, True)
        h.button(
            208,
            0,
            112,
            28,
            localized_text('schedule.daily'),
            partial(h.open, 'calendar', 0, returning_to_menu=True, calendar_page_pick=0),
        )
        h.button(327, 0, 113, 28, localized_text('path.title'), self.open_critical_path)
        h.button(
            0,
            37,
            143,
            31,
            localized_text('menus.calendar.button.1'),
            partial(self.move_calendar, max(g.day, first - YARD_CALENDAR_DAYS)),
            enabled=first > g.day,
        )
        h.button(
            149,
            37,
            142,
            31,
            localized_text('menus.calendar.button.2'),
            partial(self.move_calendar, g.day, g.day),
            enabled=day != g.day,
        )
        h.button(
            297,
            37,
            143,
            31,
            localized_text('menus.calendar.button.3'),
            partial(self.move_calendar, min(last, first + YARD_CALENDAR_DAYS)),
            enabled=first < last,
        )
        for index, (date, entries) in enumerate(week):
            x = index * 63
            h.button(
                x, 82, 60, 53, '', partial(self.move_calendar, first, date), 'selected' if date == day else 'normal'
            )
            caption = localized_text('menus.calendar.centered.1') if date == g.day else str(date)
            h.centered(x, 88, 60, caption, 14, self.foreground_color, True)
            count = '—'
            if entries is not None:
                number = len(entries)
                label = 'schedule.one_project' if number == 1 else 'schedule.count'
                count = localized_text(label).format(count=number)
            h.centered(x + 4, 111, 52, count, 12, self.muted_color)
        entries = week[day - first][1]
        status = (
            'menus.calendar.status.3'
            if entries is None
            else 'menus.calendar.status.2'
            if day == g.day
            else 'menus.calendar.status.1'
        )
        h.fit_label(
            0,
            149,
            440,
            localized_text('schedule.resources').format(day=day, state=localized_text(status)),
            13,
            self.muted_color,
            True,
        )
        if entries is None:
            caption = (
                localized_text('schedule.calendar_limit')
                if g.arrival_within_session(day)
                else localized_text('work.after_deadline').format(day=g.last_playable_day)
            )
            h.label(0, 190, caption, 15, self.muted_color, wrap=430)
            return
        if not entries:
            h.label(0, 190, localized_text('schedule.none'), 15, self.muted_color, wrap=430)
            return
        for index, row in enumerate(self.calendar_page(entries, partial(self.move_calendar, first, day))):
            self.calendar_project_resources(173 + index * 64, row)
        h.fit_label(0, 442, 440, localized_text('schedule.calendar_assumptions'), 12, self.muted_color, minimum=10)

    def calendar_project_resources(self, y, row):
        g, h = self.g, self.h
        job = g._job(row['id'])
        link = h.button(0, y, 440, 59, '', partial(self.open_project_card, row['id']), 'nav', enabled=job is not None)
        title = f'#{row["id"]} · {row["name"]}'
        h.fit_label(9, y + 5, 287, title, 15, self.foreground_color, True)
        preview = h.button(
            303,
            y + 5,
            128,
            26,
            localized_text('schedule.preview_short'),
            partial(self.open_project_priority, row['id']),
            'normal',
            enabled=job is not None,
        )
        h.explain_button(preview, localized_text('schedule.preview'))
        location = self.worksite_label(row)
        if row['reserved'] is not None:
            location += ' · ' + localized_text('refit.calendar_reserved').format(berth=row['reserved'] + 1)
        slots = ' · '.join(self._crane_slot_text(*slot) for slot in row['crane'])
        if not slots:
            slots = localized_text('schedule.no_crane')
        place = f'{location} · {slots}'
        h.fit_label(9, y + 25, 288, place, 12, self.muted_color, minimum=10)
        team = [
            localized_text('schedule.crew').format(present=row['crew'], assigned=row['assigned']),
            localized_text('menus.engineers.status.1')
            if row['engineer']
            else localized_text('menus.engineers.status.2'),
        ]
        for role, assigned, required in row['roles']:
            label = PROJECT_SPECIALIST_ROLES[role]['label']
            team.append(f'{label} {assigned}/{required}' if required else f'{label} {assigned}')
        staff = ' · '.join(team)
        missing_staff = not row['engineer'] or any(assigned < required for _, assigned, required in row['roles'])
        h.fit_label(9, y + 41, 420, staff, 12, self.warning_color if missing_staff else self.muted_color, minimum=10)
        if job is not None:
            h.explain_button(link, f'{title}\n{place}\n{staff}')

    def calendar_project_priority(self):
        g, h = self.g, self.h
        ident = self.shared_priority_job
        report = self._planning_preview(
            self._planning_preview_cache(), ('shared_priority', ident), partial(g.shared_priority_preview, ident)
        )
        self.display_caption(0, 5, localized_text('schedule.preview_title'), 19, bold_font=True)
        if report is None:
            h.label(0, 58, localized_text('schedule.priority_unavailable'), 15, self.warning_color, wrap=430)
            h.button(0, 466, 440, 38, localized_text('crane.back'), h.back)
            return
        rows = report['rows']
        h.fit_label(0, 46, 440, f'#{ident} · {rows[0]["name"]}', 20, self.foreground_color, True)
        policy = SCHEDULING_POLICIES[g.scheduling_policy]
        change = localized_text('schedule.policy').format(
            day=g.day + 1, before=policy, after=SCHEDULING_POLICIES['manual']
        )
        h.fit_label(0, 79, 440, change, 14, self.muted_color, True)
        h.label(
            0,
            105,
            localized_text('schedule.preview_assumptions').format(horizon=report['horizon']),
            13,
            self.muted_color,
            wrap=438,
        )
        self.schedule_rule(148)
        self.heading_row(157, localized_text('schedule.effect_title'))
        pages = max(1, (len(rows) + 3) // 4)
        page = min(self.calendar_page_pick, pages - 1)
        for index, row in enumerate(rows[page * 4 : page * 4 + 4]):
            self.calendar_priority_preview(180 + index * 59, row)
        if pages > 1:
            self.display_caption(
                0, 427, localized_text('path.paging').format(page=page + 1, count=pages), 13, self.muted_color
            )
            h.button(
                225,
                417,
                101,
                29,
                localized_text('menus.calendar_page.button.1'),
                partial(self.change_review_page, page - 1),
                enabled=page > 0,
            )
            h.button(
                336,
                417,
                104,
                29,
                localized_text('menus.calendar_page.button.2'),
                partial(self.change_review_page, page + 1),
                enabled=page + 1 < pages,
            )
        h.button(0, 466, 209, 38, localized_text('crane.back'), h.back)
        caption = localized_text('schedule.priority_active') if report['active'] else localized_text('schedule.confirm')
        save_priority = self.act_with_impact(
            localized_text('calendar.priority_saved'),
            ident,
            g.apply_shared_project_priority,
            ident,
            horizon=report['horizon'],
        )
        h.button(221, 466, 219, 38, caption, save_priority, 'primary', enabled=g._check_open() and not report['active'])

    def calendar_priority_preview(self, y, row):
        h = self.h
        before, after = row['before'], row['after']
        edge = self.line_row
        if before is None or after is None:
            effect = localized_text('schedule.uncertain')
        elif after < before:
            effect = localized_text('schedule.early').format(days=before - after)
            edge = self.positive_color
        elif after > before:
            effect = localized_text('schedule.late').format(days=after - before)
            edge = self.warning_color
        else:
            effect = localized_text('schedule.no_change')
        h.rect(0, y, 440, 54, self.background_color)
        h.rect(0, y, 3, 54, edge)
        title = f'#{row["id"]} · {row["name"]}'
        h.fit_label(9, y + 5, 278, title, 15, self.foreground_color, True)
        h.fit_label(295, y + 6, 136, effect, 13, self.muted_color if edge == self.line_row else edge, True)
        unknown = localized_text('schedule.unknown')
        dates = localized_text('schedule.dates').format(
            before=before if before is not None else unknown,
            after=after if after is not None else unknown,
            due=row['due'],
        )
        h.fit_label(9, y + 30, 421, dates, 13, self.muted_color)

    def calendar_details(self, row, event_filter='all'):
        details = []
        self._calendar_test_details(row, details)
        self._calendar_quality_details(row, details)
        self._calendar_float_out_details(row, details)
        self._calendar_maintenance_details(row, details)
        self._calendar_construction_details(row, details)
        self._calendar_service_details(row, details)
        self._calendar_due_details(row, details)
        self._calendar_arrival_details(row, details)
        self._calendar_refit_transfer_details(row, details)
        self._calendar_crane_details(row, details)
        self._calendar_workshop_details(row, details)
        self._calendar_berth_details(row, details)
        return [entry[1:] for entry in details if event_filter in ('all', entry[0])]

    def _calendar_test_details(self, row, details):
        """Append the sea trials and technical inspections of the day."""
        for tests, scheduled_label, result_label in (
            (row['sea_trials'], 'schedule.sea_trial', 'shift.sea_trial'),
            (row['technical_inspections'], 'shift.inspection', 'shift.inspection'),
        ):
            for test in tests:
                job_id = test['id']
                action = (
                    partial(self.open_project_card, job_id, 2)
                    if self.g._job(job_id)
                    else partial(self.open_delivery_archive, job_id)
                )
                if 'passed' in test:
                    status = localized_text(
                        'menus.report.text_line.1' if test['passed'] else 'menus.report.text_line.2'
                    )
                    heading = f'{localized_text(result_label)} · {status}'
                else:
                    heading = localized_text(scheduled_label)
                details.append(('tests', heading, test['name'], action, 'normal'))

    def _calendar_quality_details(self, row, details):
        """Append the hull tests, stage audits and their repairs."""
        quality_labels = {
            'hull_test': localized_text('calendar.hull_test'),
            'hull_repair': localized_text('calendar.hull_repair'),
            'phase_audit': localized_text('calendar.phase_audit'),
            'phase_repair': localized_text('calendar.phase_repair'),
        }
        for test in row['quality_checks']:
            job_id, kind = test['id'], test['kind']
            if not self.g._job(job_id):
                action = partial(self.open_delivery_archive, job_id)
            elif kind in ('hull_test', 'hull_repair'):
                action = partial(self.open_project_card, job_id, 5)
            else:
                action = partial(self.open_stage_quality, job_id)
            if 'passed' in test:
                status = localized_text('menus.report.text_line.1' if test['passed'] else 'menus.report.text_line.2')
            else:
                status = localized_text(
                    'menus.calendar_details.status.2' if test['actual'] else 'menus.calendar_details.status.1'
                )
            details.append(('tests', f'{quality_labels[kind]} · {status}', test['name'], action, 'normal'))

    def _calendar_float_out_details(self, row, details):
        """Append the planned and completed float-outs."""
        for event in row['float_out']:
            start, end = event['slot']
            status = (
                localized_text('schedule.float_out_actual')
                if event['actual']
                else localized_text('schedule.float_out_plan')
            )
            detail = f'{start:02d}:00–{end:02d}:00 · {event["name"]}'
            details.append(('work', status, detail, partial(self.open_project_card, event['id']), 'normal'))

    def _calendar_maintenance_details(self, row, details):
        """Append the crane maintenance slot or the reason it may not happen."""
        h = self.h
        if row['maintenance']:
            day = row['day']
            current_state = (
                localized_text('menus.calendar_details.status.1')
                if row['estimated']
                else localized_text('menus.calendar_details.status.2')
            )
            end_value = CRANE_SHIFT_START + row['maintenance']
            details.append(
                (
                    'work',
                    localized_text('menus.calendar_details.append.1'),
                    f'{CRANE_SHIFT_START:02d}:00–{end_value:02d}:00 · {current_state}',
                    partial(h.open, 'facilities', 2, maintenance_pick=day, maintenance_group='crane'),
                    'gold',
                )
            )
        elif row['maintenance_reason']:
            message = {
                'funds': 'Forecast · Insufficient funds may delay maintenance.',
                'closure': 'Forecast · A closure may delay maintenance.',
                'unneeded': 'Forecast · No maintenance due.',
            }[row['maintenance_reason']]
            details.append(
                (
                    'work',
                    localized_text('menus.calendar_details.append.2'),
                    message,
                    partial(h.open, 'facilities', 2, maintenance_pick=row['day'], maintenance_group='crane'),
                    'normal',
                )
            )

    def _calendar_construction_details(self, row, details):
        """Append the construction sites that open on the day."""
        for site in row['construction']:
            details.append(
                (
                    'work',
                    localized_text('site.calendar_opening'),
                    site['name'],
                    partial(self.open_construction_site, site['kind'], site['key']),
                    'gold',
                )
            )

    def _calendar_service_details(self, row, details):
        """Append the facility maintenance services."""
        for service in row['facility_services']:
            group = service['group']
            title = localized_text('maintenance.calendar_entry').format(group=FACILITY_MAINTENANCE[group]['label'])
            status = service['status']
            if status in ('actual', 'expected'):
                state = localized_text(
                    'menus.calendar_details.status.2' if status == 'actual' else 'menus.calendar_details.status.1'
                )
                detail = f'{state} · {self.format_euros(service["cost"])}'
            else:
                detail = {
                    'closure': localized_text('calendar.service_closure'),
                    'funds': localized_text('calendar.service_funds'),
                    'unneeded': localized_text('calendar.service_unneeded'),
                }[status]
            details.append(
                (
                    'work',
                    title,
                    detail,
                    partial(self.open_equipment_maintenance, group, row['day']),
                    'gold' if status in ('actual', 'expected') else 'normal',
                )
            )

    def _calendar_due_details(self, row, details):
        """Append the projects due for delivery."""
        for job in row['due']:
            details.append(
                (
                    'deliveries',
                    localized_text('menus.calendar_details.append.3'),
                    job['name'],
                    partial(self.open_project_card, job['id']),
                    'normal',
                )
            )

    def _calendar_arrival_details(self, row, details):
        """Append the expected and received material shipments."""
        for shipment in row['arrivals']:
            material = RESOURCE_INFO[shipment['key']]
            qty = self.numeric_text(shipment['quantity'])
            supplier_name = SUPPLIERS.get(shipment['supplier'], {}).get('label', '')
            quantity_text = f'{qty} {material["unit"]}'
            if 'receipt_index' in shipment:
                title = f'Received · {material["label"]}'
                quantity_text = f'{self.numeric_text(shipment["accepted"])} {material["unit"]} accepted'
                if shipment['rejected']:
                    quantity_text += f' · {self.numeric_text(shipment["rejected"])} {material["unit"]} rejected'
                action = partial(
                    self.h.open,
                    'inventory',
                    1,
                    show_receipts=True,
                    shipment_pick=None,
                    page_positions=(('stock_receipts', shipment['receipt_index'] // 4),),
                )
            else:
                title = f'Arrival · {material["label"]}'
                action = partial(self.open_calendar_shipment, shipment['id'])
            detail = f'{quantity_text} · {supplier_name}' if supplier_name else quantity_text
            details.append(('arrivals', title, detail, action, 'normal'))

    def _calendar_refit_transfer_details(self, row, details):
        """Append the refit haul-outs and relaunches."""
        for transfer in (*row['refit_transfers'], *row['crane']):
            if transfer['action'] not in ('refit_haul', 'refit_relaunch'):
                continue
            title = (
                localized_text('refit.calendar_haul')
                if transfer['action'] == 'refit_haul'
                else localized_text('refit.calendar_relaunch')
            )
            state = (
                localized_text('refit.calendar_actual')
                if transfer['actual']
                else localized_text('refit.calendar_expected')
            )
            start, end = transfer['start_hour'], transfer['end_hour']
            detail = f'{state} · {start:02d}:00–{end:02d}:00 · {transfer["name"]}'
            details_action = (
                partial(self.open_project_card, transfer['job_id']) if self.g._job(transfer['job_id']) else None
            )
            details.append(('work', title, detail, details_action, 'normal'))

    def _calendar_crane_details(self, row, details):
        """Append the other crane operations."""
        for crane in row['crane']:
            if crane['action'] in ('refit_haul', 'refit_relaunch'):
                continue
            slot = crane['start_hour'], crane['end_hour']
            job_id = crane['job_id']
            operation = self._agenda_operation(crane['action'])
            title = localized_text('crane.operation').format(crane=crane['crane'], operation=operation)
            detail = f'{crane["name"]} · {slot[0]:02d}:00–{slot[1]:02d}:00'
            action = partial(self.open_project_card, job_id)
            if crane.get('actual'):
                title = localized_text('calendar.actual_crane').format(crane=crane['crane'], operation=operation)
                detail = f'{localized_text("refit.calendar_actual")} · {detail}'
                if not self.g._job(job_id):
                    action = (
                        partial(self.open_delivery_summary, job_id)
                        if any(job['id'] == job_id for job in self.g.completed)
                        else None
                    )
            if window := crane.get('tide_window'):
                title += ' · ' + localized_text('operations.tide_window').format(start=window[0], end=window[1])
            details.append(('work', title, detail, action, 'normal'))

    def _calendar_workshop_details(self, row, details):
        """Append the workshop slots and waits."""
        for task in row['workshops']:
            shop = SHOP_TYPES[task['shop']]['label']
            reason = task['reason']
            if reason:
                title = localized_text('workshop.wait').format(shop=shop)
                text = self._workshop_wait_label(reason)
            else:
                title = localized_text('workshop.slot').format(shop=shop, station=task['station'])
                text = '–'.join(self._workshop_time(task[key]) for key in ('start_hour', 'end_hour'))
            job_id = task['job_id']
            detail = f'{text} · #{job_id} {task["name"]}'
            action = None
            if self.g._job(job_id):
                action = partial(self.open_project_card, job_id)
            elif any(job['id'] == job_id for job in self.g.completed):
                action = partial(self.open_delivery_summary, job_id)
            details.append(('work', title, detail, action, 'normal'))

    def _calendar_berth_details(self, row, details):
        """Append the occupied and reserved berths."""
        for bay, job_id, name in row['docks'] or ():
            title = (
                localized_text('refit.calendar_reserved').format(berth=bay + 1)
                if job_id in row['refit_reservations']
                else f'Berth {bay + 1:02} · Occupied'
            )
            details.append(('berths', title, name, partial(self.open_project_card, job_id), 'selected'))

    @staticmethod
    def _workshop_time(hour):
        minutes = round(hour * 60)
        return f'{minutes // 60:02}:{minutes % 60:02}'

    @staticmethod
    def _workshop_wait_label(reason):
        labels = {
            'crew': localized_text('workshop.crew'),
            'materials': localized_text('workshop.materials'),
            'capacity': localized_text('workshop.capacity'),
            'maintenance': localized_text('workshop.maintenance'),
            'inspection': localized_text('workshop.inspection'),
            'closed': localized_text('workshop.closed'),
            'disruption': localized_text('workshop.disruption'),
        }
        return labels[reason]

    def open_calendar_shipment(self, shipment_id, *, automatic_load=False):
        in_transit_lots = sorted(self.g.shipments, key=lambda s: (s['arrival'], s['id']))
        idx = next((i for i, s in enumerate(in_transit_lots) if s['id'] == shipment_id), 0)
        self.h.open(
            'inventory',
            1,
            automatic_load=automatic_load,
            show_receipts=False,
            shipment_pick=None,
            page_positions=(('shipments', idx // 4),),
        )

    @staticmethod
    def _agenda_operation(action):
        if action == 'refit_haul':
            return localized_text('refit.calendar_haul')
        if action == 'refit_relaunch':
            return localized_text('refit.calendar_relaunch')
        return (
            localized_text('menus.calendar_operation.1')
            if action == 'launch'
            else localized_text('menus.calendar_operation.2')
        )

    def _agenda_item(self, y, heading_text, detail_note, action_callback, visual_style):
        h = self.h
        color_value = p.BUTTON_STYLES[visual_style][3] if action_callback is not None else p.DISABLED_FG
        h.button(0, y, 440, 43, '', action_callback, visual_style, enabled=action_callback is not None)
        for ym, text, size, bold in ((y + 5, heading_text, 13, True), (y + 23, detail_note, 12, False)):
            node = h.label(10, ym, text, size, color_value, bold)
            node.setScale(min(size, 397 / max(1, node.node().getWidth())))
        if action_callback is not None:
            self.display_caption(418, y + 10, '›', 17, color_value)

    def calendar_page(self, listed_entries, action_callback):
        pages = max(1, (len(listed_entries) + 3) // 4)
        current = min(self.calendar_page_pick, pages - 1)
        if pages > 1:
            self.display_caption(0, 474, f'Page {current + 1}/{pages}', 13, self.muted_color)
            self.h.button(
                226,
                466,
                103,
                31,
                localized_text('menus.calendar_page.button.1'),
                partial(action_callback, current - 1),
                enabled=current > 0,
            )
            self.h.button(
                337,
                466,
                103,
                31,
                localized_text('menus.calendar_page.button.2'),
                partial(action_callback, current + 1),
                enabled=current + 1 < pages,
            )
        return listed_entries[current * 4 : (current + 1) * 4]

    def change_review_page(self, current_page_position):
        self.calendar_page_pick = current_page_position
        self.h.refresh()

    def calendar_review(self):
        g = self.g
        day = self.calendar_service_day
        self.display_caption(0, 10, localized_text('menus.calendar_review.text_line.1'), 19, bold_font=True)
        if not day or not g.day < day <= g.day + MAINTENANCE_PLAN_DAYS:
            self.display_caption(0, 63, localized_text('menus.calendar_review.text_line.2'), 15, self.warning_color)
            return
        if not g.arrival_within_session(day):
            self.display_caption(0, 63, localized_text('maintenance.after_deadline'), 15, self.warning_color)
            return
        booked = g.maintenance_plan['day'] if g.maintenance_plan else None
        origin = f'Day {booked}' if booked else localized_text('menus.calendar_review.origin.1')
        self.display_caption(0, 51, f'{origin} → Day {day}', 16, self.foreground_color, True)
        self.h.label(0, 84, localized_text('menus.calendar_review.label.1'), 14, self.muted_color, wrap=434)
        self.schedule_rule(135)
        requested_changes = g.maintenance_schedule_impact(day)
        self.heading_row(150, localized_text('menus.calendar_review.heading.1'))
        if not requested_changes:
            self.display_caption(0, 181, localized_text('menus.calendar_review.text_line.3'), 15, self.muted_color)
            return
        for i, row in enumerate(self.calendar_page(requested_changes, self.change_review_page)):
            y = 177 + 67 * i
            title = self._agenda_operation(row['action']) + ' · ' + row['name']
            prior_value, after_value = (
                self.calendar_timetable(row[key], row[key + '_crane']) for key in ('before', 'after')
            )
            self._agenda_item(
                y, title, f'{prior_value} → {after_value}', partial(self.open_project_card, row['job_id']), 'normal'
            )

    def calendar_timetable(self, slot, crane):
        if slot is None:
            return localized_text('menus.calendar_hours.1')
        day, start, end_value = slot
        return localized_text('crane.calendar_slot').format(
            day=day, slot=self._crane_slot_text(crane, start, end_value)
        )
