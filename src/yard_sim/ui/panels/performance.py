"""Performance screens and player actions."""

import textwrap
from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.engineering import MARINE_BATTERY_PACKS, trial_report_label
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.performance import YARD_WAIT_LABELS
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p


class PerformanceMenu:
    def open_yard_performance(self, cause=None):
        def reset_projects():
            self.page_positions['yard_report_projects'] = 0

        self.h.open('yard-performance', yard_report_cause=cause, on_open=reset_projects)

    @staticmethod
    def _project_days_text(count):
        return f'{format_number(count)} project-day{"s" if count != 1 else ""}'

    def yard_performance_panel(self):
        h = self.h
        report = self.g.yard_performance_report()
        measured = report['measured']
        if not report['shifts']:
            self.heading_row(8, 'LAST 30 COMPLETED SHIFTS')
            h.label(0, 40, 'Advance one shift to start tracking yard performance.', 16, self.muted_color, wrap=440)
            return

        self.heading_row(8, f'DAYS {report["first_day"]}–{report["last_day"]}')
        covered = f'{measured} of {report["shifts"]} shifts measured'
        if measured < report['shifts']:
            covered += ' · Unrecorded shifts are excluded'
        h.fit_label(0, 31, 440, covered, 14, self.muted_color)
        selected = next((row for row in report['causes'] if row['cause'] == self.yard_report_cause), None)
        if selected is not None:
            self.yard_performance_projects(selected)
            return

        berth_use = (
            '—'
            if not measured
            else f'{report["berth_used"] / report["berth_capacity"]:.0%} · '
            f'{report["berth_used"]}/{report["berth_capacity"]} berth-days'
        )
        metrics = (
            ('Crane waiting', self._project_days_text(report['crane_wait']) if measured else '—'),
            ('Berth occupancy', berth_use),
            ('Late delivery penalties', self.format_euros(report['delay_penalties'], 2)),
            ('Recorded rework costs', self.format_euros(report['rework'], 2) if measured or report['rework'] else '—'),
        )
        for index, (label, value) in enumerate(metrics):
            x, y = (index % 2) * 225, 62 + (index // 2) * 70
            h.rect(x, y, 215, 61, self.background_color)
            h.fit_label(x + 10, y + 8, 195, label, 14, self.muted_color)
            h.fit_label(x + 10, y + 30, 195, value, 17, self.foreground_color, True)
        self.heading_row(211, 'MAIN REASONS PROJECTS WAITED')
        if not report['causes']:
            h.label(0, 241, 'No waits were recorded in the measured shifts.', 15, self.muted_color, wrap=440)
        for index, row in enumerate(report['causes'][:4]):
            y = 236 + index * 55
            style = 'primary' if index == 0 else 'normal'
            ink = p.BUTTON_STYLES[style][3]
            widget = h.button(0, y, 440, 48, '', partial(self.open_yard_performance, row['cause']), style)
            h.fit_label(11, y + 7, 397, YARD_WAIT_LABELS[row['cause']], 15, ink, True)
            h.fit_label(
                11, y + 26, 397, self._project_days_text(row['days']), 13, ink if index == 0 else self.muted_color
            )
            h.label(411, y + 10, '›', 20, ink if index == 0 else self.accent_color, True)
            h.explain_button(widget, 'Open affected projects')
        h.label(
            0,
            469,
            'A project-day counts one project waiting for one shift. Multiple projects can wait on the same day.',
            13,
            self.muted_color,
            wrap=440,
        )

    def yard_performance_projects(self, reason):
        h = self.h
        title = YARD_WAIT_LABELS[reason['cause']]
        h.fit_label(0, 65, 440, title, 21, self.foreground_color, True)
        h.fit_label(0, 94, 440, self._project_days_text(reason['days']), 14, self.muted_color)
        projects = reason['projects']
        page_size = 5
        start = (
            self.draw_pagination('yard_report_projects', len(projects), page_size) if len(projects) > page_size else 0
        )
        states = {
            'active': ('Open project', self.open_project_card),
            'delivered': ('Open delivery', self.open_delivery_summary),
            'closed': ('No longer active', None),
        }
        for offset, project in enumerate(projects[start : start + page_size]):
            y = 124 + offset * 64
            caption, action = states[project['state']]
            h.rect(0, y, 440, 56, self.background_color)
            h.fit_label(9, y + 7, 278, project['name'], 15, self.foreground_color, True)
            h.fit_label(9, y + 28, 278, self._project_days_text(project['days']), 13, self.muted_color)
            if action is None:
                h.fit_label(300, y + 18, 131, caption, 14, self.muted_color)
            else:
                h.button(297, y + 10, 134, 36, caption, partial(action, project['id']))

    def yard_overview_panel(self):
        g, h = self.g, self.h
        if not g._check_open():
            title = (
                localized_text('menus.yard_summary.title.1')
                if g.inspection['closed']
                else localized_text('menus.yard_summary.title.2')
            )
        else:
            title = localized_text('menus.yard_summary.title.3')
        self.display_caption(0, 57, title, 25, bold_font=True)
        self.display_caption(0, 100, f'Day {g.day}', 16, self.muted_color)
        cash = (
            (localized_text('dev.finance.funding'), localized_text('dev.finance.unlimited'))
            if getattr(g, 'developer_mode', False)
            else (localized_text('menus.yard_summary.data.2'), self.format_euros(g.cash - g.debt))
        )
        data = (
            (localized_text('menus.yard_summary.data.1'), self.numeric_text(g.stats['delivered'])),
            cash,
            (localized_text('menus.yard_summary.data.3'), f'{g.reputation}/100'),
            (localized_text('menus.yard_summary.data.4'), f'{self.numeric_text(g.environment_score, 1)}/100'),
            (localized_text('menus.yard_summary.data.5'), self.numeric_text(len(g.jobs))),
            (localized_text('menus.yard_summary.data.6'), self.numeric_text(g.stats['late'])),
        )
        for i, (name, field_value) in enumerate(data):
            y = 150 + i * 47
            self.display_caption(0, y, name, 16, bold_font=True)
            h.label(435, y, field_value, 16, self.foreground_color, True).node().setAlign(TextNode.ARight)
            self.schedule_rule(y + 30)
        h.button(0, 468, 440, 38, localized_text('menus.yard_summary.button.1'), h.open_status)

    def open_vessel_history(self, origin_id):
        self.h.open('journal', 3, vessel_history_id=origin_id, vessel_history_page=0)

    def change_vessel_history(self, origin_id):
        self.vessel_history_id, self.vessel_history_page = origin_id, 0
        self.h.refresh()

    def draw_vessel_history(self, page):
        self.vessel_history_page = page
        self.h.refresh()

    def open_fleet_offer(self, offer_id):
        self.open_offer_details(offer_id)

    def request_fleet_service(self, origin_id):
        ok, message = self.g.request_vessel_service(origin_id)
        if ok:
            self.open_fleet_offer(self.g.vessel_service_history(origin_id)['service']['id'])
        self.h.notice(message, ok)

    def vessel_history_details(self):
        g, h = self.g, self.h
        originals = [row['id'] for row in reversed(g.completed) if not row.get('refit')]
        if not originals:
            self.display_caption(0, 70, localized_text('menus.vessel_history.text_line.1'), 17, self.muted_color)
            return
        if self.vessel_history_id not in originals:
            self.vessel_history_id, self.vessel_history_page = originals[0], 0
        ident = self.vessel_history_id
        index = originals.index(ident)
        data = g.vessel_service_history(ident)
        h.button(
            0,
            49,
            112,
            31,
            localized_text('menus.vessel_history.button.1'),
            partial(self.change_vessel_history, originals[max(0, index - 1)]),
            enabled=index > 0,
        )
        h.centered(
            114,
            55,
            212,
            localized_text('menus.vessel_history.centered.format.1').format(ident=ident),
            15,
            self.foreground_color,
            True,
        )
        h.button(
            328,
            49,
            112,
            31,
            localized_text('menus.vessel_history.button.2'),
            partial(self.change_vessel_history, originals[min(len(originals) - 1, index + 1)]),
            enabled=index + 1 < len(originals),
        )
        self.schedule_rule(90)
        self.heading_row(101, localized_text('menus.vessel_history.heading.1'))
        self.project_name(125, data['name'], 22)
        customer = data['customer']
        if data['customer_score'] is not None:
            score = localized_text('fleet.customer_score').format(score=self.numeric_text(data['customer_score'], 1))
            customer += f' · {score}'
        h.fit_label(0, 155, 440, customer, 14, self.muted_color)
        propulsion_unit = data['motor']
        propulsion_description = (
            f'{data["motors"]} × {RESOURCE_INFO[propulsion_unit]["label"]}'
            if propulsion_unit
            else BOAT_TYPES[data['type']]['propulsion']
        )
        if data['battery'] is not None:
            propulsion_description += f' · {MARINE_BATTERY_PACKS[data["battery"]]["capacity"]} kWh'
        self.display_caption(0, 179, propulsion_description, 15, self.foreground_color, True)
        self.schedule_rule(205)
        service = data['service']
        states = {
            'upcoming': localized_text('fleet.service_upcoming'),
            'due': localized_text('fleet.service_due'),
            'offer': localized_text('fleet.service_offer'),
            'project': localized_text('fleet.service_project'),
            'capacity': localized_text('fleet.service_capacity'),
            'client_busy': localized_text('fleet.service_client_busy'),
            'queue': localized_text('fleet.service_queue'),
            'unavailable': localized_text('fleet.service_unavailable'),
        }
        actions = {
            'due': (localized_text('fleet.request_button'), partial(self.request_fleet_service, ident)),
            'offer': (localized_text('fleet.open_offer'), partial(self.open_fleet_offer, service['id'])),
            'project': (localized_text('fleet.open_service'), partial(self.open_project_card, service['id'])),
        }
        action = actions.get(service['state'])
        service_text = states[service['state']].format(**service)
        h.fit_label(0, 220, 255 if action else 440, service_text, 14, self.foreground_color, True)
        if action:
            h.button(267, 211, 173, 31, *action, 'primary')
        warranty = data['warranty']
        warranty_labels = {
            'covered': localized_text('fleet.warranty_covered'),
            'expired': localized_text('fleet.warranty_expired'),
            'repaired': localized_text('fleet.warranty_repaired'),
            'archive': localized_text('fleet.warranty_archive'),
        }
        self.display_caption(0, 258, warranty_labels[warranty['state']].format(**warranty), 14, self.muted_color)
        self.schedule_rule(284)
        events = data['events']
        pages = (len(events) - 1) // 3 + 1
        page = min(self.vessel_history_page, pages - 1)
        titles = {
            'delivery': localized_text('fleet.original_construction'),
            'service': localized_text('menus.vessel_history.titles.service.1'),
            'repair': localized_text('menus.vessel_history.titles.repair.1'),
            'repeat': localized_text('fleet.repeat_title'),
        }
        destinations = {
            'delivery': self.open_delivery_summary,
            'project': self.open_project_card,
            'offer': self.open_fleet_offer,
        }
        for i, event in enumerate(events[page * 3 : page * 3 + 3]):
            y = 296 + i * 51
            target = destinations[event.get('destination', 'delivery')]
            h.button(0, y, 440, 44, '', partial(target, event['job_id']), 'nav')
            self.display_caption(10, y + 4, titles[event['kind']], 14, bold_font=True)
            detail = localized_text('menus.vessel_history.detail.format.1').format(**event)
            if event['kind'] == 'repair':
                detail += localized_text('menus.vessel_history.format.1').format(
                    value=self.format_euros(event['cost'], 2)
                )
            elif event['kind'] == 'repeat':
                detail += f' · {self.format_euros(event["price"])}'
            elif event['rework']:
                detail += localized_text('menus.vessel_history.format.2').format(
                    value=self.format_euros(event['rework'], 2)
                )
            label = h.label(10, y + 23, detail, 12, self.muted_color)
            label.setScale(min(12, 397 / max(1, label.node().getWidth())))
            self.display_caption(418, y + 9, '›', 15, self.accent_color)
        if pages > 1:
            h.button(
                0,
                465,
                112,
                37,
                localized_text('menus.vessel_history.button.3'),
                partial(self.draw_vessel_history, page - 1),
                enabled=page > 0,
            )
            h.centered(114, 476, 212, f'{page + 1} / {pages}', 14, self.muted_color)
            h.button(
                328,
                465,
                112,
                37,
                localized_text('menus.vessel_history.button.4'),
                partial(self.draw_vessel_history, page + 1),
                enabled=page + 1 < pages,
            )

    def diary_panel(self):
        g = self.g
        sec = self.menu_tabs(
            'journal',
            [
                localized_text('menus.journal.section.tab_labels.1'),
                localized_text('menus.journal.section.tab_labels.2'),
                localized_text('menus.journal.section.tab_labels.3'),
                localized_text('menus.journal.section.tab_labels.4'),
                localized_text('marine.menu'),
            ],
        )
        if sec == 4:
            self.marine_incident_panel()
            return
        if sec == 3:
            self.vessel_history_details()
            return
        if sec == 2:
            self.yard_journal()
            return
        if sec == 1:
            delivery = next((j for j in g.completed if j['id'] == self.summary_delivery_id), None)
            if delivery:
                self.delivery_summary_panel(delivery)
                return
            finished_records = list(reversed(g.completed))
            if not finished_records:
                self.display_caption(0, 65, localized_text('menus.journal.text_line.1'), 21, bold_font=True)
                self.display_caption(0, 109, localized_text('menus.journal.text_line.2'), 15, self.muted_color)
                return
            start = self.draw_pagination('delivery_records', len(finished_records), 4)
            for i, j in enumerate(finished_records[start : start + 4]):
                y = 56 + i * 97
                self.h.art(0, y - 4, 63, 52, 'vessel', j['type'])
                self.display_caption(72, y, j['name'], 17, bold_font=True)
                self.display_caption(
                    72,
                    y + 29,
                    f'Delivered day {j["delivered_day"]} · Due day {j["due"]}   ·   {self.format_euros(j["price"])}',
                    15,
                    self.muted_color,
                )
                self.display_caption(
                    0,
                    y + 55,
                    (localized_text('menus.journal.text_line.3') + self.format_euros(j['penalty']))
                    if j['penalty']
                    else localized_text('menus.journal.text_line.4'),
                    14,
                    self.warning_color if j['penalty'] else self.positive_color,
                )
                if j.get('quality_work', 0) > 0:
                    self.display_caption(
                        195, y + 55, f'Quality {g.job_quality(j):.1f}/100', 14, self.positive_color, True
                    )
                self.h.button(
                    346,
                    y + 49,
                    94,
                    29,
                    localized_text('menus.journal.button.1'),
                    partial(self.open_delivery_summary, j['id']),
                )
                self.schedule_rule(y + 80)
            return
        records = list(reversed(g.log))
        start = self.draw_pagination('journal', len(records), 4)
        for i, r in enumerate(records[start : start + 4]):
            y = 57 + i * 99
            self.display_caption(0, y, f'DAY {r["day"]:03}', 13, self.muted_color, True)
            rows = textwrap.wrap(r['text'], width=50) or ['']
            self.draw_paragraph(0, y + 23, rows[:3], 15, self.foreground_color, 19)
            self.schedule_rule(y + 84)

    def yard_objectives_panel(self, d, y):
        h = self.h
        h.fit_label(0, y, 203, localized_text('menus.goals_board.text_line.1'), 14, self.muted_color, True)
        h.fit_label(210, y, 104, localized_text('menus.goals_board.text_line.2'), 14, self.muted_color, True)
        h.fit_label(321, y, 119, localized_text('menus.goals_board.text_line.3'), 14, self.muted_color, True)
        fields = [
            ('speed_kn', localized_text('menus.goals_board.fields.1'), 'kn'),
            ('turn_deg_s', localized_text('menus.goals_board.fields.2'), '°/s'),
            ('range_nm', localized_text('menus.goals_board.fields.3'), localized_text('menus.goals_board.fields.4')),
            (
                'consumption',
                localized_text('menus.goals_board.fields.5'),
                trial_report_label(d['unit']).replace('nautical miles', 'NM'),
            ),
        ]
        if d['drive'] is None:
            fields = fields[:2]
            if d['towed']:
                fields[0] = ('speed_kn', localized_text('boat.home.speed'), 'kn')
        for i, (key, label, unit) in enumerate(fields):
            yy = y + 25 + 26 * i
            minimum_value = key != 'consumption'
            v, target = d[key], d['targets'][key]
            ok = v >= target if minimum_value else v <= target
            h.fit_label(0, yy, 203, label, 14, self.foreground_color, minimum=11)
            value = f'{self.numeric_text(v, 2)} {unit}'
            limit = f'{"≥" if minimum_value else "≤"} {self.numeric_text(target, 2)} {unit}'
            h.fit_label(210, yy, 104, value, 14, self.positive_color if ok else self.coral, minimum=10)
            h.fit_label(321, yy, 119, limit, 13, self.muted_color, minimum=10)
