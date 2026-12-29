"""Shift planning: the next-shift preview and approval, project manager advice and
the Today list of actions.
"""

import copy
import math

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.safety import (
    EQUIPMENT_WARNING_THRESHOLD,
    FACILITY_MAINTENANCE,
    PLANNED_MAINTENANCE_HOURS,
    SAFETY_WARNING_THRESHOLD,
)
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.presentation.labels import countdown_text, format_number
from yard_sim.resources import localized_text


class ShiftPlannerOperations:
    """`Game` mixin for the next-shift plan and the Today list."""

    def project_manager_quote(self, job):
        """The project manager's quote for a pending change order: (highest fee the customer accepts, extra days), or None."""
        if not self.admin_employed('project_manager') or not self._check_open():
            return None
        request = self.change_order_view(job)
        if (
            request is None
            or request['state'] != 'pending'
            or not self._can_change_scope(job)
            or self.day >= job['due']
        ):
            return None
        remaining = self.eta(job)
        rate = self.production_rate(dict(job, stage=2))
        days = request['default_days']
        if remaining is not None and rate > 0:
            extra_work = math.ceil(request['effort'] / rate)
            spare = job['due'] - self.day - remaining - 1
            need = self.stage_materials(job, 2).get('electronics', 0) + request['units']
            on_hand = self.stock_available('electronics', job['id']) + job['kit'].get('electronics', 0)
            arriving = self._incoming_stage_quantities(job).get('electronics', 0) if job['stage'] == 2 else 0
            missing = need - on_hand - arriving
            procurement = self.supplier_lead_days('electronics', missing) if missing > 0 else 0
            days = min(request['max_days'], max(0, extra_work + procurement + 1 - spare))
        days = min(days, 10**9 - job['due'])
        return self.change_order_limit(job, days), days

    def project_manager_recommendations(self, decisions=None, risks=None):
        """Read-only follow-up suggestions that point to existing production controls."""
        if not self.admin_employed('project_manager') or not self._check_open() or self.operation_stop_reason():
            return []
        if decisions is None:
            decisions = self._work_decisions()
        if risks is None:
            risks = {row['job_id']: row for row in self.report_delay_risks()}
        recommendations = []
        for job in sorted(self.jobs, key=lambda item: (item['due'], item['id'])):
            job_id, due = job['id'], job['due']
            decision, _ = decisions.get(job_id, ('', ''))
            risk = risks.get(job_id)
            tab = 'production'
            if decision == 'delivery':
                kind, priority, section = 'delivery', 12, 0
                title, hint = (
                    localized_text('admin_commercial.pm.deliver'),
                    localized_text('admin_commercial.pm.deliver_hint'),
                )
            elif decision == 'trial_crew':
                kind, priority, tab, section = 'trial_crew', 16, 'crew', 7
                title = localized_text('trial_ui.heading')
                hint = self.trial_crew_blocker(job)
            elif decision in ('survey', 'rework', 'hull', 'hull_repair'):
                kind, priority, section = 'survey', 17 if due <= self.day + 2 else 23, 0
                title = localized_text('admin_commercial.pm.survey')
                hints = {
                    'survey': localized_text('admin_commercial.pm.survey_hint'),
                    'rework': localized_text('admin_commercial.pm.rework_hint'),
                    'hull': localized_text('admin_commercial.pm.hull_hint'),
                    'hull_repair': localized_text('admin_commercial.pm.hull_repair_hint'),
                }
                hint = (
                    localized_text('acceptance.schedule')
                    if decision == 'survey' and self.trial_required(job)
                    else hints[decision]
                )
            elif risk:
                kind, priority = 'delay', 9 if risk['reason'] == 'overdue' else 20
                title = localized_text('admin_commercial.pm.delay')
                reason = risk['reason']
                section = (
                    1 if reason in ('materials', 'arrival') else 0 if reason in ('crew', 'engineer', 'survey') else 4
                )
                if reason == 'crane':
                    tab, section = 'operations', 0
                hints = {
                    'engineer': localized_text('admin_commercial.pm.engineer_hint'),
                    'crew': localized_text('admin_commercial.pm.crew_hint'),
                    'materials': localized_text('admin_commercial.pm.materials_hint'),
                    'arrival': localized_text('admin_commercial.pm.arrival_hint'),
                    'crane': localized_text('admin_commercial.pm.crane_hint'),
                    'survey': localized_text('admin_commercial.pm.survey_timing_hint'),
                }
                hint = hints.get(reason, localized_text('admin_commercial.pm.delay_hint'))
            elif self.project_manager_quote(job) is not None:
                kind, priority, section = 'scope', 21, 6
                title, hint = (
                    localized_text('admin_commercial.pm.scope'),
                    localized_text('admin_commercial.pm.scope_hint'),
                )
            elif job['status'] == 'active' and self.day < due <= self.day + round(
                6 * self.admin_experience_factor('project_manager')
            ):
                kind, priority, section = 'upcoming', 36, 0
                title = localized_text('admin.pm.upcoming')
                hint = localized_text('admin.pm.review')
            else:
                continue
            detail = localized_text('admin_commercial.pm.detail').format(name=job['name'], due=due)
            recommendations.append(
                dict(
                    kind=kind,
                    job_id=job_id,
                    priority=priority,
                    tab=tab,
                    section=section,
                    title=title,
                    detail=detail,
                    hint=hint,
                )
            )
        return recommendations

    def _draft_next_shift(self, skip_crew, skip_orders):
        """Quote purchases now and dispatch from the selected roster next shift."""
        next_day = self.day + 1
        result = dict(
            day=next_day,
            rows=[],
            spending=0.0,
            crew_jobs=0,
            lots=0,
            enabled=False,
            reason='',
            excluded_orders=False,
            assumes_arrivals=False,
            crew_booked=False,
            crew_plan_changed=False,
        )
        if not self.has_next_playable_shift():
            reason = self.operation_stop_reason() or localized_text('planning.no_next_shift')
            result.update(day=None, reason=reason)
            return result, None
        rows = {
            job['id']: dict(
                id=job['id'],
                name=job['name'],
                due=job['due'],
                workers_before=job['workers'],
                workers_after=job['workers'],
                engineer_before=job['engineer'],
                engineer_after=job['engineer'],
                crew_selected=job['id'] not in skip_crew,
                crew_changes=(),
                orders_selected=job['id'] not in skip_orders,
                orders=[],
                spending=0.0,
                excluded_orders=False,
            )
            for job in self._ordered_jobs()
        }
        result['rows'] = list(rows.values())
        if self._first_work_day_after_fire(next_day) > next_day:
            result['reason'] = self.operation_stop_reason(day=next_day)
        if result['reason'] or not rows:
            return result, None

        for key, coverage in self.stock_projection().items():
            for job_id, needed in coverage['projects']:
                for lot in self._material_order_lots(needed):
                    quantity = self._quantity_arriving_within_session(key, lot)
                    if quantity < lot:
                        rows[job_id]['excluded_orders'] = True
                        if rows[job_id]['orders_selected']:
                            result['excluded_orders'] = True
                    if not quantity:
                        continue
                    quote = self.supplier_quote(key, quantity)
                    rows[job_id]['orders'].append(
                        dict(
                            key=key,
                            quantity=quantity,
                            supplier=self.supplier,
                            cost=quote['total'],
                            arrival=quote['arrival'],
                        )
                    )
        for row in rows.values():
            row['spending'] = round(sum(lot['cost'] for lot in row['orders']), 2)
        selected_orders = [row for row in rows.values() if row['orders_selected'] and row['orders']]
        result['spending'] = round(sum(row['spending'] for row in selected_orders), 2)
        result['lots'] = sum(len(row['orders']) for row in selected_orders)
        if selected_orders and result['spending'] > self.cash:
            result['reason'] = 'Selected orders exceed the cash available. Deselect orders to continue.'
            return result, None

        draft = copy.deepcopy(self)
        for row in selected_orders:
            for lot in row['orders']:
                ok, reason = draft.buy_material(lot['key'], lot['quantity'], supplier=lot['supplier'], job_id=row['id'])
                if not ok:
                    result['reason'] = reason
                    return result, None

        result['assumes_arrivals'] = any(lot['arrival'] <= next_day for lot in draft.shipments) or any(
            draft.paint_outsource_pending(job) and job['paint_order']['return_day'] <= next_day for job in draft.jobs
        )
        previous_crew = draft.__dict__.pop('next_shift_crew', None)
        selected_crews = sorted(set(rows).difference(skip_crew))
        if selected_crews:
            draft.next_shift_crew = dict(day=next_day, projects=selected_crews)
        upcoming, stop = draft._forecast_shift_opening()
        if stop:
            result['reason'] = stop
            return result, None
        changes = {row['job_id']: row['crew_changes'] for row in upcoming._dispatch_shift_crew(log=False)}
        for job in upcoming.jobs:
            row = rows[job['id']]
            row['workers_after'], row['engineer_after'] = job['workers'], job['engineer']
            if row['crew_selected'] and job['id'] in changes:
                row['crew_changes'] = changes[job['id']]
                result['crew_jobs'] += 1

        proposed_crew = getattr(draft, 'next_shift_crew', None)
        if not result['crew_jobs'] and previous_crew is None:
            draft.__dict__.pop('next_shift_crew', None)
            proposed_crew = None
            if selected_crews and upcoming.crew_automation_active():
                upcoming.__dict__.pop('next_shift_crew', None)
                upcoming._dispatch_shift_crew(log=False)
                for job in upcoming.jobs:
                    row = rows[job['id']]
                    row['workers_after'], row['engineer_after'] = job['workers'], job['engineer']
        result['crew_plan_changed'] = proposed_crew != previous_crew
        result['crew_booked'] = previous_crew is not None and previous_crew == proposed_crew
        result['enabled'] = bool(result['crew_plan_changed'] or result['lots'])
        if not result['enabled'] and result['excluded_orders']:
            result['reason'] = localized_text('planning.arrival_after_deadline')
        return result, draft

    def prepare_next_shift(self, skip_crew=(), skip_orders=(), *, baseline_forecast=None):
        """Preview a one-off plan without changing the yard or ongoing automation."""
        result, draft = self._draft_next_shift(skip_crew, skip_orders)
        result['revision'] = copy.deepcopy(vars(self))
        result['horizon'] = self.playable_through(self.day + 45)
        if draft is not None and (result['enabled'] or result['crew_booked']):
            job_id = result['rows'][0]['id']
            forecast = self._delivery_path_simulation if baseline_forecast is None else baseline_forecast
            horizon = result['horizon'] - self.day
            baseline = forecast(job_id, horizon, portfolio=True)['portfolio']
            planned = (
                draft._delivery_path_simulation(job_id, horizon, portfolio=True)['portfolio']
                if result['enabled']
                else baseline
            )
            for row in result['rows']:
                row['delivery_before'] = baseline[row['id']]
                row['delivery_after'] = planned[row['id']]
        return result

    def approve_next_shift(self, revision, skip_crew=(), skip_orders=()):
        """Commit the reviewed plan as a single operation. Do not advance the day."""
        if revision != vars(self):
            return False, 'The plan changed. Review the updated plan before approving.'
        result, draft = self._draft_next_shift(skip_crew, skip_orders)
        if not result['enabled']:
            return False, result['reason'] or 'There are no selected changes to approve.'

        for game_field in ('cash', 'next_id', 'shipments', 'stats', '_expense', 'log'):
            setattr(self, game_field, getattr(draft, game_field))
        for job, changes in zip(self.jobs, draft.jobs):
            if 'stock_reserve' in changes:
                job['stock_reserve'] = changes['stock_reserve']
        crew_plan = getattr(draft, 'next_shift_crew', None)
        if crew_plan:
            self.next_shift_crew = crew_plan
        else:
            self.__dict__.pop('next_shift_crew', None)
        message = 'Shift plan approved'
        if result['crew_plan_changed']:
            message += (
                f' · Crew scheduled for day {crew_plan["day"]}' if crew_plan else ' · Scheduled crew plan cleared'
            )
        message += f' · {result["lots"]} material orders · €{format_number(result["spending"], 2)}.'
        self._log(message)
        return True, message

    def today_actions(self, *, limit=3):
        """Rank current decisions and warnings without advancing the simulation."""
        actions = []
        stop = self.operation_stop_reason()
        if not self._check_open():
            tab, section = ('security', 2) if self.inspection['closed'] else ('finance', 0)
            self._add_today_action(actions, 0, 'closed', localized_text('game.today_actions.3'), stop, tab, section)
            return [actions[0][1]]
        self._add_today_emergency(actions, stop)
        if not stop and self.jobs:
            self._add_today_project_actions(actions)
        self._add_today_standing_warnings(actions)
        self._add_today_loan_action(actions)
        self._add_today_crane_maintenance(actions)
        self._add_today_crane_repair(actions, stop)
        self._add_today_facility_maintenance(actions)
        self._add_today_safety_action(actions)
        self._add_today_stock_actions(actions)
        return [action for _, action in sorted(actions, key=lambda entry: entry[0])[:limit]]

    def _add_today_action(
        self,
        actions,
        priority,
        kind,
        title,
        detail,
        tab,
        section=0,
        *,
        job=None,
        date=None,
        hint='',
        urgency='',
        **details,
    ):
        """Append one Today action with its sort key, countdown and urgency label."""
        job_id = job['id'] if job else None
        when = job['due'] if job else self.day if date is None else date
        if not urgency and (job or date is not None):
            urgency = countdown_text(when - self.day)
            # The interface may leave the same date out of the detail when a line is short of room.
            details['countdown_day'] = when
        if not urgency and priority < 20:
            urgency = localized_text('today.now')
        actions.append(
            (
                (priority, when, job_id or 0),
                dict(
                    kind=kind,
                    title=title,
                    detail=detail,
                    tab=tab,
                    section=section,
                    job_id=job_id,
                    hint=hint,
                    urgency=urgency,
                    critical=priority < 20,
                    **details,
                ),
            )
        )

    def _add_today_emergency(self, actions, stop):
        """Add the stopped-yard crisis or today's safety incident, if any."""
        if stop:
            if self.fire_days_remaining():
                self._add_today_action(actions, 0, 'crisis', localized_text('game.today_actions.4'), stop, 'impact', 4)
            else:
                self._add_today_action(actions, 0, 'crisis', localized_text('game.today_actions.5'), stop, 'crew', 3)
        elif self.safety_ledger and self.safety_ledger[-1]['day'] == self.day and self.safety_ledger[-1]['incident']:
            self._add_today_action(
                actions,
                0,
                'incident',
                localized_text('game.today_actions.6'),
                localized_text('game.today_actions.7'),
                'impact',
                3,
            )

    def _add_today_project_actions(self, actions):
        """Add the crane conflict and each project's advice, decisions, waits and deadline warnings."""
        if self.crane_shift_conflict():
            self._add_today_action(
                actions,
                14,
                'crane_conflict',
                localized_text('game.today_actions.8'),
                localized_text('game.today_actions.9'),
                'operations',
                0,
                hint=localized_text('game.today_actions.hint.1'),
            )
        decisions = self._work_decisions()
        risks = {}
        if self.admin_employed('project_manager') or len(decisions) < len(self.jobs):
            risks = {risk['job_id']: risk for risk in self.report_delay_risks()}
        advice = {row['job_id']: row for row in self.project_manager_recommendations(decisions, risks)}
        titles = self._today_decision_titles()
        held_launches = self._today_held_launches()
        for job in self.jobs:
            self._add_today_job_actions(actions, job, decisions, risks, advice, titles, held_launches)

    @staticmethod
    def _today_decision_titles():
        """Titles of the Today lines for each kind of decision a project can wait on."""
        titles = {
            'outsource': localized_text('outsource.title'),
            'drawing': localized_text('eng.drawing_order'),
            'engineer': localized_text('game.today_actions.titles.engineer.1'),
            'delivery': localized_text('game.today_actions.titles.delivery.1'),
            'rework': localized_text('game.today_actions.titles.rework.1'),
            'survey': localized_text('game.today_actions.titles.survey.1'),
            'hull': localized_text('game.today_actions.titles.hull.1'),
            'hull_repair': localized_text('game.today_actions.titles.hull_repair.1'),
            'launch': localized_text('game.today_actions.titles.launch.1'),
            'dock': localized_text('game.today_actions.titles.dock.1'),
            'crew': localized_text('game.today_actions.titles.crew.1'),
            'materials': localized_text('game.today_actions.titles.materials.1'),
            'engine': localized_text('game.today_actions.titles.engine.1'),
            'workshop': localized_text('game.today_actions.titles.workshop.1'),
        }
        titles['refit_survey'] = localized_text('refit.title')
        titles['float_out'] = localized_text('mega.float_out_title')
        titles['trial_crew'] = localized_text('trial_ui.heading')
        titles['project_specialist'] = localized_text('staff.assign_title')
        titles['quality_audit'] = localized_text('quality.audit.title')
        return titles

    def _today_held_launches(self):
        """Projects whose launch waits only on the weather or the tide, with the reason."""
        # A launch that only the forecast or the tide holds needs no decision, but the player should
        # see why it waits and where the next window is (section 10 of the calendar is the planner).
        marine_holds = {
            localized_text('storm.crane_wait'): 'weather',
            localized_text('game.crane_queue.reason.5'): 'weather',
            localized_text('operations.tide_closed'): 'tide',
        }
        return {
            row['job_id']: marine_holds[row['reason']]
            for row in self.crane_queue()
            if row['action'] == 'launch' and row['reason'] in marine_holds
        }

    def _add_today_job_actions(self, actions, job, decisions, risks, advice, titles, held_launches):
        """Add the Today lines for one project, from advice and change orders to its main wait."""
        due = job['due']
        if job['id'] in held_launches:
            self._add_today_action(
                actions,
                36,
                'marine_hold',
                localized_text('today.marine_hold.' + held_launches[job['id']]),
                job['name'] + ' · ' + f'Due day {due}',
                'calendar',
                10,
                job=job,
                hint=localized_text('today.marine_hold.hint'),
            )
        recommendation = advice.get(job['id'])
        kind = recommendation['kind'] if recommendation else None
        decision = decisions.get(job['id'])
        freight = self.stage_freight_bottleneck(job) if not decision or decision[0] == 'materials' else None
        if recommendation is not None and not (kind == 'delay' and (freight or decision)):
            self._add_today_advice(actions, job, recommendation, decision)
        if kind != 'scope' and job.get('change_order', {}).get('state') == 'pending':
            self._add_today_action(
                actions,
                21,
                'change_order',
                localized_text('game.today_actions.10'),
                job['name'],
                'production',
                6,
                job=job,
                hint=localized_text('game.today_actions.hint.2'),
            )
        detail = job['name'] + ' · ' + f'Due day {due}'
        risk = risks.get(job['id'])
        if kind in ('delivery', 'survey', 'trial_crew'):
            return
        if freight:
            self._add_today_freight_wait(actions, job, freight, risk, detail)
            return
        if kind == 'delay' and not decision:
            return
        if decision:
            self._add_today_decision(actions, job, decision, titles, detail)
            return
        if risk:
            self._add_today_deadline(actions, job, detail)

    def _add_today_advice(self, actions, job, recommendation, decision):
        """Add a project manager recommendation, ranked by how close the project's deadline is."""
        due = job['due']
        kind = recommendation['kind']
        priority = recommendation['priority']
        if kind in ('survey', 'delivery'):
            priority = min(priority, 8 if due <= self.day else 15 if due <= self.day + 2 else 34)
        route = {'decision_kind': decision[0]} if kind == 'survey' and decision else {}
        self._add_today_action(
            actions,
            priority,
            'project_manager_' + kind,
            recommendation['title'],
            recommendation['detail'],
            recommendation['tab'],
            recommendation['section'],
            job=job,
            hint=recommendation['hint'],
            **route,
        )

    def _add_today_freight_wait(self, actions, job, freight, risk, detail):
        """Add the line for a project waiting on a material shipment."""
        due = job['due']
        arrival = freight['arrival']
        late_freight = arrival > freight['promised_day']
        title = localized_text('freight.today_delayed') if late_freight else localized_text('freight.today_pending')
        detail_line = localized_text('freight.today_arrival').format(
            material=RESOURCE_INFO[freight['key']]['label'], arrival=arrival
        )
        priority = 10 if arrival > due else 17 if late_freight else 22 if risk else 40
        self._add_today_action(
            actions,
            priority,
            'supply_wait',
            title,
            detail_line,
            'production',
            1,
            job=job,
            hint=detail,
            shipment_id=freight['shipment_id'],
        )

    def _add_today_decision(self, actions, job, decision, titles, detail):
        """Add the line for a project waiting on a player decision, with the panel that resolves it."""
        due = job['due']
        kind, hint = decision
        # A project waiting on the player loses a shift, so it ranks above meter warnings.
        # Queue and crane waits clear on their own and keep their lower place.
        waiting = 34 if kind in ('workshop', 'engine', 'launch') else 16
        priority = 8 if due <= self.day else 15 if due <= self.day + 2 else waiting
        if kind == 'delivery':
            priority = min(12, priority)
        section = 1 if kind == 'materials' else 2 if kind == 'drawing' else 0
        if kind == 'refit_survey':
            section = 6
        elif kind == 'quality_audit':
            section = 5
        panel = 'outsourcing' if kind == 'outsource' else 'production'
        if kind == 'trial_crew':
            panel, section = 'crew', 7
        elif kind == 'project_specialist':
            panel, section = 'crew', 6
        title = titles[kind]
        if kind == 'engineer' and self.crew_automation_active() and not self.free_engineers():
            title = localized_text('today.hire_architect')
        self._add_today_action(actions, priority, kind, title, detail, panel, section, job=job, hint=hint)

    def _add_today_deadline(self, actions, job, detail):
        """Add the overdue or approaching-deadline warning for a project at risk."""
        days = self.day - job['due']
        title = (
            localized_text('game.today_actions.title.3') if days > 0 else localized_text('game.today_actions.title.4')
        )
        hint = f'{days} days late' if days > 0 else ''
        self._add_today_action(
            actions,
            9 if days > 0 else 25,
            'overdue' if days > 0 else 'deadline',
            title,
            detail,
            'production',
            job=job,
            hint=hint,
        )

    def _add_today_standing_warnings(self, actions):
        """Add the environmental protest and negative cash warnings."""
        if self.protest_active:
            self._add_today_action(
                actions,
                7,
                'environment',
                localized_text('game.today_actions.11'),
                f'Environment score {self.environment_score:.0f}/100',
                'impact',
            )
        if self.cash < 0:
            self._add_today_action(
                actions,
                11,
                'cash',
                localized_text('game.today_actions.12'),
                localized_text('game.today_actions.13'),
                'finance',
            )

    def _add_today_loan_action(self, actions):
        """Add the next loan installment when it falls due within three days."""
        installments = self.loan_payment_schedule()
        if installments and installments[0]['day'] <= self.day + 3:
            due = installments[0]['day']
            unpaid = self.loan_principal_due()
            main_item = unpaid or installments[0]['principal']
            if due < self.day:
                title = localized_text('today.loan_overdue')
            elif due == self.day:
                title = localized_text('today.loan_today')
            else:
                title = localized_text('today.loan_due')
            detail = localized_text('today.loan_detail').format(
                day=due, amount=format_number(main_item, 0 if main_item == int(main_item) else 2)
            )
            hint = localized_text('today.loan_cash_short') if self.cash < main_item else ''
            priority = 6 if unpaid else 13 if self.cash < main_item or due <= self.day + 1 else 22
            self._add_today_action(
                actions, priority, 'loan_installment', title, detail, 'finance', 3, date=due, hint=hint
            )

    def _add_today_crane_maintenance(self, actions):
        """Add the scheduled crane maintenance, or a warning when the equipment is worn."""
        plan = self.maintenance_plan
        if plan and plan['day'] <= self.day + 2:
            date = plan['day']
            start, end = CRANE_SHIFT_START, CRANE_SHIFT_START + PLANNED_MAINTENANCE_HOURS
            hint = {
                'funds': localized_text('today_actions.hint.get.funds.1'),
                'closure': localized_text('today_actions.hint.get.closure.1'),
            }.get(plan['reason'], '')
            self._add_today_action(
                actions,
                18 if date <= self.day + 1 else 30,
                'maintenance',
                'Scheduled crane maintenance',
                f'Day {date} · {start:02d}:00–{end:02d}:00',
                'facilities',
                2,
                date=date,
                hint=hint,
            )
        elif self.maintenance < EQUIPMENT_WARNING_THRESHOLD:
            self._add_today_action(
                actions,
                26,
                'equipment',
                localized_text('game.today_actions.14'),
                f'Equipment condition {self.maintenance:.0f}/100',
                'facilities',
                2,
            )

    def _add_today_crane_repair(self, actions, stop):
        """Add a missing crane repair kit or the day of the next crane repair."""
        # A failed crane is repaired only from a kit in stock, so an unordered kit stalls every lift.
        outlook = self.crane_repair_outlook() if self.CRANE_REPAIRS_ENABLED and not stop else None
        if outlook:
            if outlook['kits_needed']:
                # Critical only while a lift is actually stalled; a second working crane keeps lifting.
                stalled = any(row.get('repair_kit_needed') for row in self.crane_queue())
                self._add_today_action(
                    actions,
                    6 if stalled else 23,
                    'crane_repair',
                    localized_text('repair.today_title'),
                    localized_text('repair.today_detail'),
                    'facilities',
                    2,
                    hint=localized_text('repair.today_hint') if stalled else '',
                    maintenance_group='crane_repair',
                )
            elif outlook['repair_day'] is not None:
                self._add_today_action(
                    actions,
                    27,
                    'crane_repair',
                    localized_text('repair.today_due_title'),
                    localized_text('repair.today_due_detail').format(day=outlook['repair_day']),
                    'facilities',
                    2,
                    date=outlook['repair_day'],
                    maintenance_group='crane_repair',
                )

    def _add_today_facility_maintenance(self, actions):
        """Add a line for each facility below its maintenance threshold with no service booked."""
        for group in FACILITY_MAINTENANCE:
            row = self.maintenance_group_view(group)
            if row['condition'] < row['threshold'] and not row['plan']:
                title = localized_text(f'maintenance.today_title.{group}')
                detail = localized_text('maintenance.today_detail').format(
                    condition=format_number(row['condition'], 1), price=format_number(row['cost'])
                )
                self._add_today_action(
                    actions, 24, 'facility_maintenance', title, detail, 'facilities', 2, maintenance_group=group
                )

    def _add_today_safety_action(self, actions):
        """Add the safety warning when the safety score is below its threshold."""
        if self.safety_score < SAFETY_WARNING_THRESHOLD:
            risk = self.incident_risk()
            detail = localized_text('today.safety_detail').format(score=format_number(self.safety_score, 1))
            hint = (
                localized_text('today.safety_risk').format(risk=format_number(risk, 2))
                if risk
                else localized_text('today.safety_review')
            )
            self._add_today_action(
                actions,
                18,
                'safety',
                localized_text('game.today_actions.15'),
                detail,
                'impact',
                6,
                urgency=localized_text('today.before_shift'),
                hint=hint,
            )

    def _add_today_stock_actions(self, actions):
        """Add a line for each material stock alert."""
        for alert in self.stock_alerts():
            key = alert['key']
            mat = RESOURCE_INFO[key]
            available, threshold, expected = (alert[k] for k in ('available', 'threshold', 'expected'))
            covered = alert['state'] == 'inbound'
            label = 'game.today_actions.title.5' if alert['state'] == 'low' else f'inventory.alert.{alert["state"]}'
            title = f'{localized_text(label)} · {mat["label"]}'
            detail = localized_text('inventory.alert.today').format(
                available=format_number(available),
                threshold=format_number(threshold),
                unit=mat['unit'],
                expected=format_number(expected),
            )
            self._add_today_action(
                actions,
                41 if covered else 31,
                'stock',
                title,
                detail,
                'inventory',
                3 if covered else 0,
                material=key,
                hint=localized_text('game.today_actions.hint.3'),
            )

    @staticmethod
    def _copy_dispatch_job(job):
        # The forecast moves stock and material kits while preserving project reports.
        planned = dict(job, kit=job['kit'].copy(), costs=job['costs'].copy())
        planned['crew'] = job['crew'].copy()
        if 'crew_dispatch_state' in job:
            state = job['crew_dispatch_state']
            planned['crew_dispatch_state'] = dict(state, workers=state['workers'].copy())
        if 'stock_reserve' in job:
            planned['stock_reserve'] = job['stock_reserve'].copy()
        if 'returnable_kit' in job:
            planned['returnable_kit'] = {key: lot.copy() for key, lot in job['returnable_kit'].items()}
        if 'intermediate_check' in job:
            planned['intermediate_check'] = job['intermediate_check'].copy()
        if 'quality_trace' in job:
            planned['quality_trace'] = [row.copy() for row in job['quality_trace']]
        if 'quality_audit' in job:
            planned['quality_audit'] = job['quality_audit'].copy()
        if 'refit_movement' in job:
            planned['refit_movement'] = job['refit_movement'].copy()
        if 'specialty_staff' in job:
            planned['specialty_staff'] = copy.deepcopy(job['specialty_staff'])
        return planned

    def _isolate_dispatch_state(self):
        # Copy records that intake, stock allocation, or crane operations may change.
        self.jobs = [self._copy_dispatch_job(job) for job in self.jobs]
        for field in ('inventory', 'stock_value', 'stock_quality', 'shipments', 'supply_totals', 'air_day'):
            setattr(self, field, getattr(self, field).copy())
        self.log, self.yard_events, self.supply_receipts = [], [], []

    def _next_shift_conditions(self):
        """Apply scheduled service on an isolated copy before forecasting shift hazards."""
        plan = copy.copy(self)
        self._prepare_forecast_day(plan, self.day + 1)
        due_crane = self.maintenance_plan and self.maintenance_plan['day'] == plan.day
        due_facility = self.TRACK_FACILITY_MAINTENANCE and any(
            state['plan'] and state['plan']['day'] == plan.day for state in self.facility_maintenance.values()
        )
        if due_crane or due_facility:
            plan.cash = self._cash_after_scheduled_inflows(plan.day)
            plan.facility_maintenance = copy.deepcopy(self.facility_maintenance)
            plan.stats, plan.log, plan.yard_events = self.stats.copy(), [], self.yard_events.copy()
            plan._advance_planned_maintenance()
        return plan

    def _copy_shift_workload(self, *, collect_invoices=False):
        # Dispatch and workshop forecasts need live mutable production data.
        # Existing archive rows are read-only in this one-shift workload pass.
        # Give each preview its own containers for any newly generated records.
        archives = (
            self.history,
            self.weekly_measurements,
            self.industrial_log,
            self.log,
            self.yard_events,
            self.supply_receipts,
            self.safety_ledger,
        )
        if not collect_invoices:
            archives += (self.completed,)
        return copy.deepcopy(self, {id(rows): rows.copy() for rows in archives})
