"""Research and technology: research levels and their effects, research staff,
computing and technology scores.
"""

import math

from yard_sim.catalogs.facilities import (
    CIVIL_SUBMERSIBLES,
    FLAGSHIP_BUILD_TYPE,
    FLAGSHIP_RESEARCH_LEVEL,
    NAVAL_FLAGSHIP_BUILD_TYPE,
    RESEARCH_COMPUTER_BOOST,
    RESEARCH_COMPUTER_COST,
    RESEARCH_COMPUTER_LEVEL,
    RESEARCH_ENGINEER_DAILY_WAGE,
    RESEARCH_ENGINEER_HIRE_COST,
    RESEARCH_STAFF_POWER,
    RESEARCH_TECHNOLOGIES,
    SUBMARINE_RESEARCH,
    SUBMARINE_RESEARCH_LEVEL,
    SUBMERSIBLES,
    TECHNOLOGY_SCORE_LIMIT,
)
from yard_sim.catalogs.waste import WASTE_RECYCLING_TIERS
from yard_sim.resources import localized_text


class ResearchOperations:
    """`Game` mixin for research and technology."""

    @property
    def research_level(self):
        """Level of the research facility."""
        return self.support_buildings['research']['level']

    def research_effect(self, key):
        """Return the effect of a researched technology, 0.0 until it is completed."""
        state = self.research_program
        if self.RESEARCH_PROGRAM_ENABLED and state and key in state['completed']:
            return RESEARCH_TECHNOLOGIES[key]['effect']
        return 0.0

    @property
    def technology_score(self):
        """Points of the completed technologies, capped at the technology score limit."""
        state = self.research_program
        if not self.RESEARCH_PROGRAM_ENABLED or not state:
            return 0
        total = sum(RESEARCH_TECHNOLOGIES[key]['points'] for key in state['completed'])
        return min(TECHNOLOGY_SCORE_LIMIT, total)

    def waste_technology_effects(self):
        """Return the waste reduction and recycling bonus of the researched technologies."""
        return dict(
            generation_reduction=self.research_effect('waste_prevention'),
            recycling_bonus=self.research_effect('advanced_recycling'),
        )

    def _research_utility_observation(self, actual, *, stopped=False):
        energy = self.research_effect('energy_management')
        water = self.research_effect('water_reuse')
        baseline = (
            self.utility_projection(energy_effect=0.0, water_effect=0.0, stopped=stopped) if energy or water else actual
        )
        target_energy = RESEARCH_TECHNOLOGIES['energy_management']['effect']
        target_water = RESEARCH_TECHNOLOGIES['water_reuse']['effect']
        with_research = (
            actual
            if energy == target_energy and water == target_water
            else self.utility_projection(energy_effect=target_energy, water_effect=target_water, stopped=stopped)
        )
        energy_bill = baseline['energy_cost'] + baseline['waste_opex']
        efficient_bill = with_research['energy_cost'] + with_research['waste_opex']
        return {
            'energy_kwh': round(max(0.0, baseline['demand_kwh'] - with_research['demand_kwh']), 3),
            'energy_eur': round(max(0.0, energy_bill - efficient_bill), 2),
            'water_m3': round(max(0.0, baseline['water_m3'] - with_research['water_m3']), 3),
            'water_eur': round(max(0.0, baseline['water_cost'] - with_research['water_cost']), 2),
        }

    def _research_waste_observation(self, generated_before, recycled_before):
        if not self.WASTE_STATION_ENABLED:
            return dict(waste_kg=0.0, waste_generated_total=0.0, recycling_kg=0.0, recycling_level=0)
        state = self.waste_station
        generation = (state['generated'] - generated_before) / (1.0 - self.research_effect('waste_prevention'))
        prevention = round(max(0.0, generation * RESEARCH_TECHNOLOGIES['waste_prevention']['effect']), 2)
        level = state['recycling']
        extra = 0.0
        if level:
            # Stock immediately before today's treatment, after deliveries and collections.
            received = state['storage'] + state['recycled'] - recycled_before
            base_rate = WASTE_RECYCLING_TIERS[level]['rate']
            upgraded_rate = base_rate + RESEARCH_TECHNOLOGIES['advanced_recycling']['effect']
            extra = round(max(0.0, min(received, upgraded_rate) - min(received, base_rate)), 2)
        return dict(
            waste_kg=prevention, waste_generated_total=state['generated'], recycling_kg=extra, recycling_level=level
        )

    def _research_observation_consistent(self, history_row):
        if 'research_observation' not in history_row:
            return True  # Only the shifts of the estimate window keep a metered observation.
        row = history_row['research_observation']
        if (
            not self.RESEARCH_PROGRAM_ENABLED
            or not max(2, self.day - self.RESEARCH_ESTIMATE_DAYS + 1) <= history_row['day'] <= self.day
            or not isinstance(row, dict)
            or set(row)
            != {
                'energy_kwh',
                'energy_eur',
                'water_m3',
                'water_eur',
                'waste_kg',
                'waste_generated_total',
                'recycling_kg',
                'recycling_level',
            }
        ):
            return False
        level = row['recycling_level']
        if type(level) is not int or not 0 <= level <= self.waste_recycling_level:
            return False
        if not all(
            type(value) in (float, int) and math.isfinite(value) and 0 <= value <= 1e12 for value in row.values()
        ):
            return False
        generated = self.waste_station['generated'] if self.WASTE_STATION_ENABLED else 0.0
        return row['waste_kg'] <= row['waste_generated_total'] <= generated and row['recycling_kg'] <= (
            RESEARCH_TECHNOLOGIES['advanced_recycling']['effect'] if level else 0
        )

    def _research_payback_cost(self, tech):
        record = tech['result']
        if record is not None and record['total'] is not None:
            return record['total'], 'actual'
        if tech['estimated_total'] is not None and not tech['completed_day']:
            return tech['estimated_total'], 'assigned'
        if not (tech['completed_day'] or tech['active']):
            days = self.research_calendar_days(tech['key'], 1)
            return tech['cost'] + self._research_future_wages(1, days), 'one_engineer'
        return None, None

    def research_benefit_estimate(self, key):
        """Project one project's marginal benefit over 30 days at the recorded pace."""
        tech = self.technology_status(key)
        investment, cost_basis = self._research_payback_cost(tech)
        days = self.RESEARCH_ESTIMATE_DAYS
        minimum = self.RESEARCH_ESTIMATE_MIN_DAYS
        result = dict(
            key=key,
            status='unmeasured',
            window_days=days,
            minimum_days=minimum,
            observed_days=0,
            first_day=None,
            last_day=None,
            amount=None,
            unit=None,
            saving_eur=None,
            investment_eur=investment,
            cost_basis=cost_basis,
            payback_days=None,
        )
        if key not in self.RESEARCH_ESTIMATE_FIELDS or not self.RESEARCH_PROGRAM_ENABLED:
            return result
        field, unit, bill = self.RESEARCH_ESTIMATE_FIELDS[key]
        result['unit'] = unit
        if (key in ('waste_prevention', 'advanced_recycling') and not self.WASTE_STATION_ENABLED) or (
            key == 'advanced_recycling' and not self.waste_recycling_level
        ):
            return dict(result, status='facility_required')
        rows = [
            (row['day'], row['research_observation'])
            for row in self.history[-days:]
            if row['day'] > self.day - days and 'research_observation' in row
        ]
        if key == 'advanced_recycling':
            rows = [(day, row) for day, row in rows if row['recycling_level'] == self.waste_recycling_level]
        observed = len(rows)
        result['observed_days'] = observed
        if rows:
            result.update(first_day=rows[0][0], last_day=rows[-1][0])
        if observed < minimum:
            return dict(result, status='insufficient')
        amount = round(sum(row[field] for _, row in rows) * days / observed, 2)
        daily_saving = sum(row[bill] for _, row in rows) / observed if bill else None
        saving = round(daily_saving * days, 2) if daily_saving is not None else None
        payback = math.ceil(investment / daily_saving) if daily_saving and investment is not None else None
        return dict(result, status='estimated', amount=amount, saving_eur=saving, payback_days=payback)

    @staticmethod
    def _new_research_program():
        return dict(engineers=0, assigned=0, completed={}, records={}, active=None)

    def research_engineer_wage(self, *, day=None):
        """Return a research engineer's daily wage, today or on a given day."""
        return self.inflated_wage(RESEARCH_ENGINEER_DAILY_WAGE, day=day)

    def research_daily_wage(self):
        """Return the daily wages of all research engineers."""
        state = self.research_program
        return round(state['engineers'] * self.research_engineer_wage(), 2) if state else 0.0

    def research_computer_status(self):
        """Return the research computer's installation day, price, boost and whether it can be bought."""
        state = self.research_program
        installed = state.get('computer_day') if state else None
        reason = ''
        if not self.RESEARCH_PROGRAM_ENABLED or not self._check_open():
            reason = localized_text('research.unavailable')
        elif installed:
            reason = localized_text('research.computer.active').format(day=installed)
        elif self.research_level < RESEARCH_COMPUTER_LEVEL:
            reason = localized_text('research.computer.level_required').format(level=RESEARCH_COMPUTER_LEVEL)
        elif self.cash < RESEARCH_COMPUTER_COST:
            reason = localized_text('research.computer.funds')
        return dict(
            installed_day=installed,
            cost=RESEARCH_COMPUTER_COST,
            level=RESEARCH_COMPUTER_LEVEL,
            boost=RESEARCH_COMPUTER_BOOST,
            can_buy=not reason,
            reason=reason,
        )

    def buy_research_computer(self):
        """Buy the research computer."""
        computer = self.research_computer_status()
        if not computer['can_buy']:
            return False, computer['reason']
        self._money(-computer['cost'])
        if self.research_program is None:
            self.research_program = self._new_research_program()
        self.research_program['computer_day'] = self.day
        message = localized_text('research.computer.purchased')
        self._log(message)
        return True, message

    @staticmethod
    def _research_shift_power(engineers, boosted):
        base = RESEARCH_STAFF_POWER[engineers]
        return base * (100 + RESEARCH_COMPUTER_BOOST) // 100 if boosted else base

    def research_duration(self, key, engineers=1, *, remaining=False, with_computer=None):
        """Working shifts under a constant assignment, excluding future interruptions."""
        units = RESEARCH_TECHNOLOGIES[key]['days'] * 100
        if type(engineers) is not int or not 0 <= engineers < len(RESEARCH_STAFF_POWER):
            raise ValueError(localized_text('research.assign.invalid'))
        state = self.research_program
        if with_computer is None:
            with_computer = bool(state and state.get('computer_day'))
        rate = self._research_shift_power(engineers, with_computer)
        if not rate:
            return None
        active = state['active'] if state else None
        if remaining and active and active['tech'] == key:
            units = active['work_total'] - active['work_done']
        return (units + rate - 1) // rate

    def research_calendar_days(self, key, engineers=1, *, remaining=False):
        """Elapsed days at this staffing level, including shifts already closed for repairs."""
        shifts = self.research_duration(key, engineers, remaining=remaining)
        if shifts is None:
            return None
        first_shift = self._first_work_day_after_fire(self.day + 1)
        return first_shift - (self.day + 1) + shifts

    def _research_future_wages(self, engineers, shifts):
        if shifts is None:
            return None
        return round(
            sum(self.research_engineer_wage(day=self.day + shift) * engineers for shift in range(1, shifts + 1)), 2
        )

    def technology_status(self, key):
        """Return a technology's state, estimated duration and cost, credited points and whether it can be started."""
        spec = RESEARCH_TECHNOLOGIES[key]
        state = self.research_program
        completed = state['completed'].get(key, 0) if state else 0
        active = state['active'] if state else None
        assigned = state['assigned'] if state else 0
        selected = bool(active and active['tech'] == key)
        estimated_days = self.research_calendar_days(key, assigned, remaining=selected)
        if not self.RESEARCH_PROGRAM_ENABLED or not self._check_open():
            reason = localized_text('research.unavailable')
        elif completed:
            reason = localized_text('research.completed_on').format(day=completed)
        elif active:
            days = self.research_calendar_days(active['tech'], assigned, remaining=True)
            reason = (
                localized_text('research.busy').format(day=self.day + days)
                if days is not None
                else localized_text('research.busy_paused')
            )
        elif self.research_level < spec['level']:
            reason = localized_text('research.facility').format(level=spec['level'])
        elif not state or not state['engineers']:
            reason = localized_text('research.engineer_required')
        elif not assigned:
            reason = localized_text('research.assignment_required')
        elif deadline := self.investment_deadline_reason(self.day + estimated_days):
            reason = deadline
        elif self.cash < spec['cost']:
            reason = localized_text('research.funds')
        else:
            reason = ''
        estimated_labor = self._research_future_wages(assigned, estimated_days)
        estimated_total = None
        if selected and estimated_labor is not None:
            estimated_total = round(active['cost'] + active['labor_cost'] + estimated_labor, 2)
        elif not selected and estimated_labor is not None:
            estimated_total = round(spec['cost'] + estimated_labor, 2)
        result = state['records'].get(key) if state else None
        points_total_before = self.technology_score
        if completed:
            points_total_before = sum(
                RESEARCH_TECHNOLOGIES[other]['points'] for other, day in state['completed'].items() if day < completed
            )
        credited_points = max(0, min(spec['points'], TECHNOLOGY_SCORE_LIMIT - points_total_before))
        return dict(
            spec,
            key=key,
            completed_day=completed,
            active=selected,
            engineers=assigned,
            credited_points=credited_points,
            base_days=spec['days'],
            estimated_days=estimated_days,
            estimated_labor=estimated_labor,
            estimated_total=estimated_total,
            result=result.copy() if result else None,
            reason=reason,
            can_start=not reason,
        )

    def research_status(self):
        """Return the research program's staff, wages, active topic and the status of every technology."""
        state = self.research_program
        hired = state['engineers'] if state else 0
        assigned = state['assigned'] if state else 0
        active = state['active'] if state else None
        capacity = min(self.research_level, len(RESEARCH_STAFF_POWER) - 1)
        operating = self.RESEARCH_PROGRAM_ENABLED and self._check_open()
        technologies = tuple(self.technology_status(key) for key in RESEARCH_TECHNOLOGIES)
        if active:
            topic = next(item for item in technologies if item['active'])
            latest = self.safety_ledger[-1] if self.safety_ledger else None
            days = topic['estimated_days']
            paused = (
                not assigned
                or bool(self.operation_stop_reason())
                or bool(latest and latest['day'] == self.day and latest['incident'])
            )
            active = dict(
                active,
                days_left=days,
                ready_day=self.day + days if days is not None else None,
                paused=paused,
                progress=active['work_done'] / active['work_total'],
                estimated_total=topic['estimated_total'],
            )
        can_hire = operating and hired < capacity and self.cash >= RESEARCH_ENGINEER_HIRE_COST
        can_dismiss = bool(operating and hired and (active is None or assigned < hired))
        return dict(
            engineer=bool(hired),
            hired=hired,
            assigned=assigned,
            idle=hired - assigned,
            capacity=capacity,
            wage=self.research_engineer_wage(),
            hire_cost=RESEARCH_ENGINEER_HIRE_COST,
            daily_wage=self.research_daily_wage(),
            can_hire=can_hire,
            can_dismiss=can_dismiss,
            can_assign=bool(operating and hired),
            centre_level=self.research_level,
            active=active,
            technology_score=getattr(self, 'technology_score', 0),
            technologies=technologies,
            computer=self.research_computer_status(),
        )

    def hire_research_engineer(self):
        """Hire a research engineer, paying the hiring cost; the first one is assigned at once."""
        if not self.RESEARCH_PROGRAM_ENABLED or not self._check_open():
            return False, localized_text('research.unavailable')
        if self.research_level < 1:
            return False, localized_text('research.facility').format(level=1)
        state = self.research_program
        hired = state['engineers'] if state else 0
        if hired >= min(self.research_level, len(RESEARCH_STAFF_POWER) - 1):
            return False, localized_text('research.capacity')
        if self.cash < RESEARCH_ENGINEER_HIRE_COST:
            return False, localized_text('research.funds')
        self._money(-RESEARCH_ENGINEER_HIRE_COST)
        if state is None:
            state = self.research_program = self._new_research_program()
        state['engineers'] += 1
        if not hired:
            state['assigned'] = 1
        message = localized_text('research.hired')
        self._log(message)
        return True, message

    def dismiss_research_engineer(self):
        """Dismiss an idle research engineer."""
        state = self.research_program
        if (
            not self.RESEARCH_PROGRAM_ENABLED
            or not self._check_open()
            or not state
            or not state['engineers']
            or (state['active'] and state['assigned'] == state['engineers'])
        ):
            return False, localized_text('research.dismiss_idle')
        state['engineers'] -= 1
        state['assigned'] = min(state['assigned'], state['engineers'])
        if not state['engineers'] and not state['active'] and not state['completed'] and not state.get('computer_day'):
            del self.research_program
        message = localized_text('research.dismissed')
        self._log(message)
        return True, self._register_labor_dismissal('research', 'research', '', self.research_engineer_wage(), message)

    def assign_research_engineers(self, count):
        """Set how many research engineers work on research."""
        state = self.research_program
        if (
            not self.RESEARCH_PROGRAM_ENABLED
            or not self._check_open()
            or not state
            or type(count) is not int
            or not 0 <= count <= state['engineers']
        ):
            return False, localized_text('research.assign.invalid')
        state['assigned'] = count
        message = localized_text('research.assigned').format(count=count)
        self._log(message)
        return True, message

    def start_research(self, key):
        """Start researching a technology, paying its cost."""
        if not isinstance(key, str) or key not in RESEARCH_TECHNOLOGIES:
            return False, localized_text('research.unknown_topic')
        topic = self.technology_status(key)
        if not topic['can_start']:
            return False, topic['reason']
        self._money(-topic['cost'])
        self.research_program['active'] = dict(
            tech=key,
            started_day=self.day,
            last_day=self.day,
            work_done=0,
            work_total=topic['base_days'] * 100,
            cost=topic['cost'],
            labor_cost=0.0,
            work_shifts=0,
        )
        message = localized_text('research.started').format(
            topic=topic['label'], day=self.day + topic['estimated_days']
        )
        self._log(message)
        return True, message

    def _advance_research(self, *, stopped=False):
        state = self.research_program
        if not self.RESEARCH_PROGRAM_ENABLED or not state or not state['active']:
            return
        active = state['active']
        if self.day <= active['last_day']:
            return
        active['last_day'] = self.day
        assigned = state['assigned']
        active['labor_cost'] = round(active['labor_cost'] + assigned * self.research_engineer_wage(), 2)
        if stopped or not assigned:
            return
        purchase_day = state.get('computer_day')
        active['work_done'] += self._research_shift_power(
            assigned, purchase_day is not None and purchase_day < self.day
        )
        active['work_shifts'] += 1
        if active['work_done'] >= active['work_total']:
            key = active['tech']
            state['active'] = None
            state['completed'][key] = self.day
            state['records'][key] = dict(
                started_day=active['started_day'],
                completed_day=self.day,
                duration_days=self.day - active['started_day'],
                work_shifts=active['work_shifts'],
                cost=active['cost'],
                labor_cost=active['labor_cost'],
                total=round(active['cost'] + active['labor_cost'], 2),
            )
            message = localized_text('research.ready').format(topic=RESEARCH_TECHNOLOGIES[key]['label'])
            self._log(message)

    @staticmethod
    def _research_money_valid(amount):
        return type(amount) in (int, float) and math.isfinite(amount) and 0 <= amount <= 10**15

    def _research_record_consistent(self, row, date, minimum, last_completion):
        fields = {'started_day', 'completed_day', 'duration_days', 'work_shifts', 'cost', 'labor_cost', 'total'}
        if not isinstance(row, dict) or set(row) != fields:
            return False
        started, ended, elapsed, shifts = (
            row[key] for key in ('started_day', 'completed_day', 'duration_days', 'work_shifts')
        )
        if (
            not all(type(value) is int for value in (started, ended, elapsed, shifts))
            or not last_completion <= started < ended == date
            or elapsed != date - started
            or not minimum <= shifts <= elapsed
            or not self._research_money_valid(row['cost'])
        ):
            return False
        labor = row['labor_cost']
        return (
            self._research_money_valid(labor)
            and self._research_money_valid(row['total'])
            and row['total'] == round(row['cost'] + labor, 2)
        )

    def _possible_research_work(self, capacity, shifts, started, through, purchase_day):
        boosted = min(shifts, max(0, through - max(started, purchase_day))) if purchase_day else 0
        return (
            self._research_shift_power(capacity, False) * (shifts - boosted)
            + self._research_shift_power(capacity, True) * boosted
        )

    def _research_program_consistent(self):
        state = self.research_program
        if state is None:
            return True
        if (
            not self.RESEARCH_PROGRAM_ENABLED
            or not isinstance(state, dict)
            or set(state) - {'computer_day'} != {'engineers', 'assigned', 'completed', 'records', 'active'}
        ):
            return False
        hired, assigned, completed, records, active = (
            state[key] for key in ('engineers', 'assigned', 'completed', 'records', 'active')
        )
        capacity = min(self.research_level, len(RESEARCH_STAFF_POWER) - 1)
        if (
            not capacity
            or type(hired) is not int
            or type(assigned) is not int
            or not 0 <= assigned <= hired <= capacity
            or not isinstance(completed, dict)
            or not isinstance(records, dict)
            or not set(records) <= set(completed)
            or any(key not in RESEARCH_TECHNOLOGIES or type(day) is not int for key, day in completed.items())
        ):
            return False
        purchase_day = state.get('computer_day')
        if 'computer_day' in state and (
            type(purchase_day) is not int
            or not 1 <= purchase_day <= self.day
            or self.research_level < RESEARCH_COMPUTER_LEVEL
        ):
            return False
        last_completion = 1
        for key, day in sorted(completed.items(), key=lambda entry: entry[1]):
            topic = RESEARCH_TECHNOLOGIES[key]
            if capacity < topic['level'] or not last_completion < day <= self.day:
                return False
            if key in records:
                record = records[key]
                if (
                    not self._research_record_consistent(record, day, 1, last_completion)
                    or self._possible_research_work(
                        capacity, record['work_shifts'], record['started_day'], day, purchase_day
                    )
                    < topic['days'] * 100
                ):
                    return False
            elif day < last_completion + self.research_duration(key, capacity, with_computer=False):
                return False
            last_completion = day
        if active is None:
            return bool(hired or completed or purchase_day)
        fields = {'tech', 'started_day', 'last_day', 'work_done', 'work_total', 'work_shifts', 'cost', 'labor_cost'}
        if not isinstance(active, dict) or set(active) != fields:
            return False
        key, started, last, done, total, shifts = (
            active[field] for field in ('tech', 'started_day', 'last_day', 'work_done', 'work_total', 'work_shifts')
        )
        if (
            not isinstance(key, str)
            or key in completed
            or key not in RESEARCH_TECHNOLOGIES
            or not all(type(value) is int for value in (started, last, done, total, shifts))
        ):
            return False
        topic = RESEARCH_TECHNOLOGIES[key]
        return (
            capacity >= topic['level']
            and last_completion <= started <= last == self.day
            and total == topic['days'] * 100
            and 0 <= done < total
            and 0 <= shifts <= last - started
            and 100 * shifts <= done <= self._possible_research_work(capacity, shifts, started, last, purchase_day)
            and self._research_money_valid(active['cost'])
            and self._research_money_valid(active['labor_cost'])
        )

    def flagship_research_requirement(self, item_type, *, refit=False):
        """Explain why a flagship cannot be ordered at the current research level, or return an empty string."""
        if (
            self.GROWTH_GATES_ENABLED
            and not refit
            and item_type in (FLAGSHIP_BUILD_TYPE, NAVAL_FLAGSHIP_BUILD_TYPE)
            and self.research_level < FLAGSHIP_RESEARCH_LEVEL
        ):
            state = self.support_buildings['research']
            if item_type == NAVAL_FLAGSHIP_BUILD_TYPE:
                if state['ready_day'] and state['level'] == FLAGSHIP_RESEARCH_LEVEL - 1:
                    return localized_text('boat.navy_flagship.research_wait').format(
                        level=FLAGSHIP_RESEARCH_LEVEL, day=state['ready_day']
                    )
                return localized_text('boat.navy_flagship.research').format(level=FLAGSHIP_RESEARCH_LEVEL)
            if state['ready_day'] and state['level'] == FLAGSHIP_RESEARCH_LEVEL - 1:
                return localized_text('growth.research_flagship_wait').format(
                    level=FLAGSHIP_RESEARCH_LEVEL, day=state['ready_day']
                )
            return localized_text('growth.research_flagship').format(level=FLAGSHIP_RESEARCH_LEVEL)
        return ''

    def order_research_requirement(self, item_type, *, refit=False):
        """Explain what research a hull type still needs before it can be ordered, or return an empty string."""
        if item_type not in SUBMERSIBLES:
            return self.flagship_research_requirement(item_type, refit=refit)
        if not self.RESEARCH_PROGRAM_ENABLED:
            return localized_text('research.unavailable')
        if self.research_level < SUBMARINE_RESEARCH_LEVEL:
            if item_type in CIVIL_SUBMERSIBLES:
                return localized_text('boat.submersible.centre').format(level=SUBMARINE_RESEARCH_LEVEL)
            return localized_text('naval.research.centre').format(level=SUBMARINE_RESEARCH_LEVEL)
        if not self.research_effect(SUBMARINE_RESEARCH):
            if item_type in CIVIL_SUBMERSIBLES:
                return localized_text('boat.submersible.required')
            return localized_text('naval.research.required')
        return ''
