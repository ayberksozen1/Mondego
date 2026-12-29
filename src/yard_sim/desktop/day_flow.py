"""Advancing the days: next day, automatic play and the decisions that pause it."""

from functools import partial

from yard_sim.catalogs.safety import (
    EQUIPMENT_WARNING_THRESHOLD,
    SAFETY_WARNING_THRESHOLD,
    YARD_CALENDAR_DAYS,
)
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.catalogs.sustainability import STRIKE_SATISFACTION_THRESHOLD
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text


class _AppDayFlow:
    """Advance the campaign day by day and pause for the decisions the player must take."""

    def next_day(self, muted_state=False, *, decision=False):
        """Advance the campaign one day, animate its launches and report its news to the player."""
        held = self._day_advance_blocked(muted_state, decision)
        if held is not None:
            return held
        baseline = self._day_report_baseline()
        ok, msg, shifted, previous_sounds = self._advance_game_day()
        news = self._game_day_news(ok)
        if ok:
            self.yard_audio.after_day(self.game, previous_sounds)
        news.update(self._new_day_events(baseline['event_marker']))
        msg = self._play_launch_moves(news['launch_moves'], msg)
        if self.hud.show_mode_result_if_finished():
            return True
        auto_reached_deadline = self.auto and shifted and self.game.day == self.game.last_playable_day
        if auto_reached_deadline:
            self.auto = False
        if self._report_day_alarms(baseline, news):
            return True
        return self._report_day_news(baseline, news, ok, msg, muted_state, decision, auto_reached_deadline)

    def _day_advance_blocked(self, muted_state, decision):
        """Return what next_day should return when the day cannot advance now, or None when it can."""
        if self.hud.yard_menu.in_crane_practice():
            return False
        if not self.normal_view():
            return False
        if self.hud.show_mode_result_if_finished():
            return True
        if muted_state and not decision and self._pause_for_change_order():
            return True
        if muted_state and self.game.day == self.game.last_playable_day:
            self.auto = False
            if not self._pause_for_project_decision():
                self.hud.notice(localized_text('advance.last_day'))
            return True
        if muted_state and self.game.crane_shift_conflict():
            self.auto = False
            self.hud.open('operations', 0, automatic_load=True, show_crane_shift_details=True, crane_priority_pick=None)
            self.hud.notice(localized_text('yard_app.next_day.notice.2'))
            return True
        return None

    def _day_report_baseline(self):
        """Record the yard state that the day's report compares against after the shift."""
        return dict(
            previous=(self.game.bankrupt, self.game.inspection['closed']),
            event_marker=self.game.event_serial,
            protest=self.game.protest_active,
            refit=self.game.last_refit_offer_day,
            incidents=self.game.policy_totals['incidents'],
            inspection=(
                self.game.inspection['deadline'],
                self.game.inspection['fines'],
                self.game.inspection['closed'],
                self.game.last_theft_day,
            ),
            industrial=(self.game.utility_totals['fires'], self.game.utility_totals['strikes']),
        )

    def _advance_game_day(self):
        """Advance the game one day, reset the harbour clock and save the checkpoint."""
        previous_sounds = self.yard_audio.before_day(self.game)
        previous_day = self.game.day
        shift_mode = self.game._shift_on(self.game.day + 1)
        facilities = self._facility_levels()
        last_minute = self.harbor_clock_minute()
        ok, msg = self.game.advance_day()
        shifted = ok and self.game.day > previous_day
        if shifted:
            self._set_harbor_clock(0.0 if last_minute == 1439 else float(CRANE_SHIFT_START))
            self._queue_completed_facilities(facilities)
            self.yard_staff.note_shift_transition(self.game, shift_mode)
        # The deadline ends the campaign without advancing the calendar.
        if shifted or self.game.session_finished:
            self.save_checkpoint()
        return ok, msg, shifted, previous_sounds

    def _game_day_news(self, ok):
        """Collect the warranty claims, marine case, certificate, union notice and tender of the new day."""
        warranty_items = self.game.warranty_claims(self.game.day, self.game.day) if ok else []
        marine_news = self.game.marine_case_news() if ok else None
        certificate = self.game.naval_security_status()['certificate'] if ok else None
        union_news = self.game.union_notice() if ok else None
        tender = (
            next(
                (
                    offer
                    for offer in self.game.offers
                    if offer.get('tender_program') and offer.get('offered_day') == self.game.day
                ),
                None,
            )
            if ok
            else None
        )
        return dict(
            warranty_items=warranty_items,
            marine_news=marine_news,
            certificate=certificate,
            union_news=union_news,
            tender=tender,
        )

    def _new_day_events(self, last_event_marker):
        """Pick the launches and the latest yard events of each reported kind logged during the day."""
        launch_moves = [
            ev for ev in self.game.yard_events if ev['id'] > last_event_marker and ev['kind'] in ('launch', 'float_out')
        ]
        maintenance_news = next(
            (
                ev
                for ev in reversed(self.game.yard_events)
                if ev['id'] > last_event_marker
                and ev['kind'] in ('maintenance', 'maintenance_deferred', 'crane_breakdown', 'crane_repair')
            ),
            None,
        )
        waterspout_news = next(
            (
                ev
                for ev in reversed(self.game.yard_events)
                if ev['id'] > last_event_marker and ev['kind'] == 'waterspout'
            ),
            None,
        )
        disruption_news = next(
            (
                ev
                for ev in reversed(self.game.yard_events)
                if ev['id'] > last_event_marker and ev['kind'] == 'yard_disruption'
            ),
            None,
        )
        transit_news = next(
            (
                event
                for event in reversed(self.game.yard_events)
                if event['id'] > last_event_marker and event['kind'] == 'transit_delay'
            ),
            None,
        )
        cyber_news = next(
            (
                event
                for event in reversed(self.game.yard_events)
                if event['id'] > last_event_marker and event['kind'] == 'cyber_incident'
            ),
            None,
        )
        return dict(
            launch_moves=launch_moves,
            maintenance_news=maintenance_news,
            waterspout_news=waterspout_news,
            disruption_news=disruption_news,
            transit_news=transit_news,
            cyber_news=cyber_news,
        )

    def _play_launch_moves(self, launch_moves, msg):
        """Animate the day's launches, follow the relevant one and return the day's message."""
        for ev in launch_moves:
            start = self.vessel_scene.start_float_out if ev['kind'] == 'float_out' else self.vessel_scene.start_launch
            start(ev['job_id'], self.game, from_bay=ev['from_bay'])
        if launch_moves and self.worker_focus is None:
            panel = self.hud.tab
            using_crane = panel == 'operations' and self.hud.yard_menu.section_positions.get('operations', 0) == 0
            active_worksite = panel == 'production' and self.hud.yard_menu.section_positions.get('production', 0) == 0
            focused_item = (
                launch_moves[0]
                if not panel or using_crane
                else (
                    next((ev for ev in launch_moves if ev['job_id'] == self.hud.yard_menu.current_project), None)
                    if active_worksite
                    else None
                )
            )
            if focused_item:
                if using_crane:
                    self.hud.open('', automatic_load=True)
                self.watch_launch(focused_item['job_id'], preserve_construction=True)
                if focused_item['kind'] == 'float_out':
                    msg = localized_text('fleet.launch.drydock_notice').format(bay=focused_item['bay'] + 1)
                else:
                    msg = localized_text('fleet.launch.cradle_notice').format(
                        cradle=focused_item['from_bay'] + 1, bay=focused_item['bay'] + 1
                    )
        return msg

    def _report_day_alarms(self, baseline, news):
        """Stop for and report the day's alarms, from inspections and fires to waterspouts; True if any."""
        after_value = (self.game.bankrupt, self.game.inspection['closed'])
        industrial_after = (self.game.utility_totals['fires'], self.game.utility_totals['strikes'])
        inspection_after = (
            self.game.inspection['deadline'],
            self.game.inspection['fines'],
            self.game.inspection['closed'],
            self.game.last_theft_day,
        )
        inspection_before = baseline['inspection']
        industrial_before = baseline['industrial']
        union_news = news['union_news']
        cyber_news = news['cyber_news']
        marine_news = news['marine_news']
        if inspection_after != inspection_before:
            self.auto = False
            environmental = inspection_after[:3] != inspection_before[:3]
            self.hud.open('security', 2 if environmental else 1, automatic_load=True)
            kinds = ('warning', 'fine', 'compliance') if environmental else ('theft',)
            notice = next(e for e in reversed(self.game.protection_events) if e['kind'] in kinds)
            self.hud.notice(notice['text'], False)
            if not environmental:
                self.watch_theft(preserve_construction=True)
        elif union_news and industrial_after[0] == industrial_before[0]:
            self.auto = False
            self.hud.open('crew', 3, automatic_load=True)
            self.hud.notice(union_news['text'], False)
        elif industrial_after != industrial_before:
            self.auto = False
            if industrial_after[0] > industrial_before[0] and not self.hud.tab:
                self.watch_fire(preserve_construction=True)
            else:
                self.hud.open('impact', 4, automatic_load=True)
            self.hud.notice(self.game.operation_stop_reason(), False)
        elif after_value != baseline['previous']:
            self.auto = False
            self.hud.open('finance', 1, automatic_load=True)
            msg = self.game.log[-1]['text']
            self.hud.notice(msg, self.game._check_open())
        elif self.game.policy_totals['incidents'] != baseline['incidents']:
            self.auto = False
            self._report_new_incident()
        elif cyber_news:
            self.auto = False
            self.hud.open('impact', 8, automatic_load=True)
            self.hud.notice(cyber_news['detail'], False)
        elif marine_news:
            self.auto = False
            self.hud.open('journal', 4, automatic_load=True, marine_case_pick=marine_news['job_id'])
            self.hud.notice(marine_news['message'], False)
        elif self.game.protest_active and not baseline['protest']:
            self.auto = False
            if not self.hud.tab:
                self.focus_protest()
            else:
                self.hud.open('impact', 0, automatic_load=True)
            self.hud.notice(localized_text('yard_app.next_day.notice.4'), False)
        elif news['waterspout_news']:
            self.auto = False
            if not self.hud.tab and self.worker_focus is None and self.launch_focus is None:
                self.focus_sea_weather(preserve_construction=True)
            self.hud.notice(news['waterspout_news']['detail'], False)
        else:
            return False
        return True

    def _report_new_incident(self):
        """Open the labour case of a workplace injury, or the incident list when there is none."""
        injury_case = self.game.workplace_injury_case()
        if injury_case:
            self.hud.open(
                'crew',
                self.hud.yard_menu.LABOR_CASE_SECTION,
                automatic_load=True,
                labor_case_pick=injury_case['id'],
            )
            self.hud.notice(localized_text('accident.labor_notice'), False)
        else:
            self.hud.open('impact', 3, automatic_load=True)
            self.hud.notice(localized_text('yard_app.next_day.notice.3'), False)

    def _report_day_news(self, baseline, news, ok, msg, muted_state, decision, auto_reached_deadline):
        """Report the day's lesser news, or its plain outcome, and return what next_day returns."""
        disruption_news = news['disruption_news']
        transit_news = news['transit_news']
        maintenance_news = news['maintenance_news']
        tender = news['tender']
        certificate = news['certificate']
        if disruption_news:
            self.auto = False
            self.hud.notice(disruption_news['detail'], False)
        elif transit_news:
            self.auto = False
            if decision:
                self._open_delayed_supply(transit_news)
            self.hud.notice(transit_news['detail'], False)
        elif news['warranty_items']:
            self.auto = False
            self._report_warranty_claims(news['warranty_items'])
        elif maintenance_news and (maintenance_news['kind'] != 'maintenance' or not muted_state):
            completed = maintenance_news['kind'] in ('maintenance', 'crane_repair')
            if not completed:
                self.auto = False
            self.hud.notice(maintenance_news['detail'], completed)
            return not completed
        elif tender:
            self.auto = False
            self.hud.yard_menu.open_offer_details(tender['id'], automatic_load=True)
            self.hud.notice(localized_text('tender.arrival_notice').format(name=tender['name'], day=tender['expires']))
        elif certificate and certificate['issued_day'] == self.game.day:
            self.auto = False
            self.hud.open('facilities', self.hud.yard_menu.NAVAL_SECURITY_SECTION, automatic_load=True)
            self.hud.notice(localized_text('security.certificate_notice'))
        elif self.game.last_refit_offer_day != baseline['refit']:
            self.auto = False
            self.hud.notice(localized_text('yard_app.next_day.notice.5'))
        elif ok and muted_state and not decision and self._pause_for_change_order():
            return True
        elif ok and not decision and self._pause_for_acceptance(sea_only=True):
            self.auto = False
        elif auto_reached_deadline:
            self.hud.notice(localized_text('advance.last_day'))
        elif not muted_state or not ok:
            self.hud.notice(msg, ok)
            return not ok
        else:
            if not decision:
                self.hud.refresh()
            return False
        return True

    def _report_warranty_claims(self, warranty_items):
        """Open the delivery summary of the latest warranty claim and announce the repairs paid."""
        notification_item = warranty_items[-1]
        self.hud.open(
            'journal',
            1,
            automatic_load=True,
            summary_delivery_id=notification_item['job_id'],
            show_delivery_budget=False,
            show_delivery_time=False,
        )
        if len(warranty_items) == 1:
            display_caption = self.game.warranty_claim_message(
                notification_item['name'], notification_item['cost'], notification_item['reputation_lost']
            )
        else:
            price_amount = sum(log_entry['cost'] for log_entry in warranty_items)
            display_caption = f'{len(warranty_items)} warranty repairs paid. Total {self.hud.yard_menu.format_euros(price_amount, 2)}.'
        self.hud.notice(display_caption, False)

    def _open_delayed_supply(self, event):
        """Open the delayed commitment without guessing an unrelated delivery."""
        g = self.game
        shipment_id = event.get('shipment_id')
        delayed = {
            lot['id']
            for lot in g.shipments
            if (
                lot.get('promised_day') == g.day < lot['arrival']
                and (shipment_id is None or lot['id'] == shipment_id)
                and lot['key'] == event['resource']
                and lot['quantity'] == event['quantity']
                and lot.get('job_id', 0) == event['job_id']
            )
        }
        if delayed:
            for job in g._ordered_jobs():
                if event['job_id'] and job['id'] != event['job_id']:
                    continue
                freight = g.stage_freight_bottleneck(job)
                if freight and freight['shipment_id'] in delayed:
                    self.hud.yard_menu.open_today_freight(job['id'], freight['shipment_id'], automatic_load=True)
                    return
            self.hud.yard_menu.open_calendar_shipment(min(delayed), automatic_load=True)
        else:
            self.hud.open('inventory', 1, automatic_load=True, show_receipts=False, shipment_pick=None)

    def _pause_for_change_order(self):
        """A customer request can expire as soon as the next shift starts fit-out."""
        game = self.game
        if not game._check_open():
            return False
        for job in game._ordered_jobs():
            if job.get('change_order', {}).get('state') == 'pending':
                self.auto = False
                self.hud.yard_menu.open_project_card(job['id'], 6, automatic_load=True)
                self.hud.notice(localized_text('advance.customer_request').format(name=job['name']))
                return True
        return False

    def _pause_for_project_decision(self):
        g, h = self.game, self.hud
        if not g.jobs:
            return False
        if self._pause_for_change_order():
            return True
        # The dry dock handles float-out on the first suitable shift.
        passive = {'launch', 'engine', 'dock', 'workshop', 'float_out'}
        for job_id, (kind, hint) in g._work_decisions().items():
            if kind in passive:
                continue
            if kind in ('engineer', 'project_specialist', 'materials'):
                h.open(
                    'production',
                    0,
                    automatic_load=True,
                    on_open=partial(h.yard_menu.select_job, job_id),
                    project_decision_id=job_id,
                )
            elif kind == 'quality_audit':
                h.yard_menu.open_stage_quality(job_id, automatic_load=True)
            elif kind == 'crew':
                h.open('crew', 1, automatic_load=True, staff_job_id=job_id, crew_dispatch_open=False)
            elif kind == 'trial_crew':
                h.open(
                    'crew', h.yard_menu.TRIAL_CREW_SECTION, automatic_load=True, trial_job_id=job_id, trial_role=None
                )
            elif kind == 'outsource':
                h.open('outsourcing', 0, automatic_load=True, on_open=partial(h.yard_menu.select_job, job_id))
            elif kind in ('survey', 'rework'):
                h.yard_menu.open_acceptance_decision(job_id, rework=kind == 'rework', automatic_load=True)
            else:
                section = {'drawing': 2, 'refit_survey': 6}.get(kind, 0)
                h.yard_menu.open_project_card(job_id, section, automatic_load=True)
            h.notice(hint)
            return True
        return False

    def _pause_for_acceptance(self, *, sea_only=False):
        g, h = self.game, self.hud
        for job in g.jobs:
            reports = job['engineering']['reports']
            if not reports or reports[-1]['day'] != g.day:
                continue
            if sea_only and reports[-1]['source'] != 'sea_trial':
                continue
            h.yard_menu.open_acceptance_decision(job['id'], automatic_load=True)
            passed = reports[-1]['passed']
            message = (
                localized_text('advance.acceptance_passed') if passed else localized_text('advance.acceptance_failed')
            )
            h.notice(message.format(name=job['name']), passed)
            return True
        return False

    def _pause_for_trial_delay(self):
        g, h = self.game, self.hud
        if not g.history or g.history[-1]['day'] != g.day:
            return False
        for index, event in enumerate(g.history[-1].get('shift_notes', ())):
            if (
                event['kind'] != 'test_delay'
                or not event['trial']
                or event['reason'] not in ('storm', 'wind', 'swell', 'visibility', 'tide')
            ):
                continue
            day = event['next_day']
            if day is not None and day > g.day:
                first = g.day + ((day - g.day) // YARD_CALENDAR_DAYS) * YARD_CALENDAR_DAYS
                h.open(
                    'calendar',
                    0,
                    automatic_load=True,
                    calendar_first_day=first,
                    calendar_day_pick=day,
                    calendar_page_pick=0,
                    agenda_filter='tests',
                )
                timing = localized_text('shift.rescheduled').format(day=day)
            else:
                h.open(
                    'today',
                    1,
                    automatic_load=True,
                    shift_review_day=g.day,
                    shift_review_view='events',
                    page_positions={'shift_review_events': index // h.yard_menu.SHIFT_REVIEW_EVENT_ROWS},
                )
                timing = g._acceptance_deadline_message() if g.timed_session else localized_text('shift.awaiting_slot')
            job = g._job(event['job'])
            title = job['name'] if job else localized_text('shift.sea_trial')
            reason = h.yard_menu.SHIFT_DELAY_REASONS[event['reason']]
            h.notice(f'{title} · {reason} · {timing}', False)
            return True
        return False

    def advance_until_decision(self):
        """Advance ordinary shifts until a decision, an event, or the small step limit."""
        if not self.normal_view() or self.hud.yard_menu.in_crane_practice():
            return
        g, h = self.game, self.hud
        self.auto = False
        if h.show_mode_result_if_finished():
            return
        if g.last_playable_day == g.day:
            self.next_day(muted_state=True, decision=True)
            return
        if stop := g.operation_stop_reason():
            if g._check_open():
                tab, section = ('crew', 3) if g.strike else ('impact', 4)
                h.open(tab, section, automatic_load=True)
            h.notice(stop, False)
            return
        if self.vessel_scene.refit_transfer_panel:
            h.notice(localized_text('yard_app.advance_until_decision.notice.2'), False)
            return
        if self.vessel_scene.refit_transfers.work_movement_pending(g):
            h.notice(localized_text('advance.refit_moving'), False)
            return
        if self._pause_for_project_decision():
            return

        start = g.day
        buckets = ('poor', 'fair', 'good')
        limits = (
            (
                'safety_score',
                SAFETY_WARNING_THRESHOLD,
                'impact',
                6,
                localized_text('yard_app.advance_until_decision.limits.1'),
            ),
            (
                'worker_satisfaction',
                STRIKE_SATISFACTION_THRESHOLD,
                'crew',
                3,
                localized_text('yard_app.advance_until_decision.limits.2'),
            ),
            (
                'maintenance_score',
                EQUIPMENT_WARNING_THRESHOLD,
                'facilities',
                2,
                localized_text('yard_app.advance_until_decision.limits.3'),
            ),
        )
        for _ in range(self.DECISION_DAY_LIMIT):
            previous_day, previous_event, cash = g.day, g.event_serial, g.cash
            construction = g.facility_construction_sites()
            old_finance = g.financial_condition()[0]
            scores = [getattr(g, metric) for metric, *_ in limits]
            if self.next_day(muted_state=True, decision=True) or g.day <= previous_day:
                return
            if self._pause_for_acceptance():
                return
            if self._pause_for_trial_delay():
                return
            current_finance, runway = g.financial_condition()
            if cash >= 0 > g.cash or buckets.index(current_finance) < buckets.index(old_finance):
                h.open('finance', 0, automatic_load=True, cash_projection_open=False, cash_projection_motor=None)
                message = (
                    localized_text('yard_app.advance_until_decision.limits.4')
                    if g.cash < 0
                    else localized_text('advance.liquidity').format(days=format_number(runway, 1))
                )
                h.notice(message, False)
                return
            for before, (metric, limit, tab, section, message) in zip(scores, limits):
                if before >= limit > getattr(g, metric):
                    options = {'maintenance_group': None, 'maintenance_pick': None} if tab == 'facilities' else {}
                    h.open(tab, section, automatic_load=True, **options)
                    h.notice(message, False)
                    return
            events = [event for event in g.yard_events if event['id'] > previous_event]
            movements = ('float_out', *self.vessel_scene.refit_transfers.WORK_MOVEMENTS)
            transfer = next((event for event in events if event['kind'] in movements), None)
            if transfer is not None:
                h.notice(transfer['detail'])
                return
            kinds = {event['kind'] for event in events}
            if kinds & {'launch', 'engine'}:
                h.notice(localized_text('yard_app.advance_until_decision.notice.3'))
                return
            opened = [
                site
                for site in construction
                if site['ready_day'] <= g.day and g.facility_construction_site(site['kind'], site['key']) is None
            ]
            if opened:
                key = 'site.completed_one' if len(opened) == 1 else 'site.completed_many'
                h.notice(localized_text(key).format(name=opened[0]['name'], count=len(opened)))
                return
            if self._pause_for_project_decision():
                return
            if 'truck' in kinds:
                h.open('inventory', 1, automatic_load=True, show_receipts=True, shipment_pick=None)
                h.notice(localized_text('yard_app.advance_until_decision.notice.4'))
                return
            if g.mode_status()['days_left'] == 0:
                h.notice(localized_text('advance.last_day'))
                return
        h.notice(localized_text('advance.quiet').format(days=g.day - start))

    def toggle_auto(self):
        if self.hud.yard_menu.in_crane_practice():
            return
        if self.normal_view() and self.game.has_next_playable_shift():
            self.auto = not self.auto
            self.hud.refresh()

    def set_speed(self, velocity_value):
        if self.normal_view() and not self.game.session_finished:
            self.speed = velocity_value
            self.hud.refresh()

    def cycle_speed(self):
        self.set_speed({1: 2, 2: 4, 4: 1}[self.speed])
