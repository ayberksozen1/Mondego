"""The contract market: customers, the yard focus, naval tenders, vessel services and the offers of each day."""

from yard_sim.catalogs.campaign import MAX_OPEN_OFFERS
from yard_sim.catalogs.contracts import (
    LEISURE_MARKET_TYPES,
    MARKET_SEASONS,
    MARKET_TENDERS,
    MARKET_YEAR_DAYS,
    MARKETING_LEAD_INTERVAL,
    NAVAL_DEMAND_RECOVERY_DAYS,
    YARD_FOCUS,
)
from yard_sim.catalogs.vessels import (
    BOAT_TYPES,
    MARKET_WEIGHTS,
    REFIT_OFFER_DELAY,
    REFIT_OFFER_INTERVAL,
    REFIT_PROFILES,
    REPEAT_CUSTOMER_MIN_SCORE,
    REPEAT_CUSTOMER_ROTATION,
    REPEAT_CUSTOMER_WAIT,
    VESSEL_SERVICE_INTERVAL,
)
from yard_sim.resources import localized_text


class ContractMarket:
    """Generate the market of each day: customers, tenders, service requests and offers."""

    _SHIPOWNERS = (
        'Mar da Figueira',
        'Atlântico Sul',
        'Cooperativa da Foz',
        'Linha de Mar',
        'Estrela do Norte',
        'Ria Navegação',
        'Horizonte Azul',
        'Barra Marítima',
    )

    def _init_commercial(self):
        self.customer_book = {}
        self.marine_claims = []

    @classmethod
    def _new_customer(cls, identifier):
        name = cls._SHIPOWNERS[(identifier - 1) % len(cls._SHIPOWNERS)]
        return dict(customer_id=identifier, customer_name=f'{name} · {identifier}', returning_customer=False)

    def _choose_customer(self, offer_id, rng):
        # A customer returns after a satisfactory delivery.
        # They need to close their existing offer or contract before requesting another.
        busy = {row.get('customer_id') for row in self.offers + self.contract_jobs()}
        eligible = [
            (int(key), buyer)
            for key, buyer in sorted(self.customer_book.items())
            if buyer['last_score'] >= 75 and int(key) not in busy
        ]
        if eligible and rng.random() < 0.12 + 0.004 * self.market_outlook()['score']:
            key, buyer = rng.choices(eligible, weights=[b['last_score'] - 65 for _, b in eligible])[0]
            return dict(customer_id=key, customer_name=buyer['name'], returning_customer=True)
        return self._new_customer(offer_id)

    def market_outlook(self):
        """The market score from reputation, satisfaction and environment, with the offer capacity and interval."""
        recent = [j['satisfaction'] for j in self.completed[-8:] if j.get('satisfaction') is not None]
        average = sum(recent) / len(recent) if recent else None
        score = round(0.50 * self.reputation + 0.30 * (average if recent else 60) + 0.20 * self.environment_score, 1)
        return dict(
            score=score,
            capacity=min(7, 2 + int(score // 20)),
            interval=1 if score >= 80 else 2 if score >= 60 else 3 if score >= 40 else 4,
            average_satisfaction=None if average is None else round(average, 1),
        )

    def seasonal_market(self, day=None):
        """The market season of a day (today by default) with its leisure weight, refit interval and last day."""
        day = self.day if day is None else day
        year, date = divmod(day - 1, MARKET_YEAR_DAYS)
        key, last_day, leisure, refit, label = next(row for row in MARKET_SEASONS if date < row[1])
        return dict(
            key=key, label=label, leisure_weight=leisure, refit_interval=refit, until=year * MARKET_YEAR_DAYS + last_day
        )

    @staticmethod
    def naval_boat_type(kind):
        """Whether a vessel type is a naval order."""
        return bool(BOAT_TYPES.get(kind, {}).get('naval_order'))

    @classmethod
    def is_naval_contract(cls, row):
        """Whether an offer or contract is a naval newbuild rather than a refit or civil vessel."""
        return not row.get('refit') and cls.naval_boat_type(row['type'])

    def naval_focus_blocker(self, item_type):
        """The reason a civil yard focus rules out a naval vessel type, or an empty string when it does not."""
        if self.NAVAL_MARKET_RULES_ENABLED and self.yard_focus == 'civil' and self.naval_boat_type(item_type):
            return localized_text('focus.civil.blocker')
        return ''

    def set_yard_focus(self, focus):
        """Change the yard focus between civil and naval markets."""
        if (
            not self.NAVAL_MARKET_RULES_ENABLED
            or not self._check_open()
            or not isinstance(focus, str)
            or focus not in YARD_FOCUS
        ):
            return False, localized_text('focus.unavailable')
        if focus == self.yard_focus:
            return True, localized_text('focus.current').format(focus=YARD_FOCUS[focus]['label'])
        self.yard_focus = focus
        message = localized_text('focus.changed').format(focus=YARD_FOCUS[focus]['label'])
        self._log(message)
        return True, message

    @staticmethod
    def _naval_market_load(row):
        return max(0.55, min(1.65, BOAT_TYPES[row['type']]['length'] / 25.0))

    def naval_leisure_factor(self):
        """Demand lost to the active portfolio, recovering after recent deliveries."""
        if not self.NAVAL_MARKET_RULES_ENABLED:
            return 1.0
        load = sum(self._naval_market_load(row) for row in self.contract_jobs() if self.is_naval_contract(row))
        for row in reversed(self.completed):
            age = self.day - row['delivered_day']
            if age >= NAVAL_DEMAND_RECOVERY_DAYS:
                break
            if self.is_naval_contract(row):
                load += self._naval_market_load(row) * (1.0 - age / NAVAL_DEMAND_RECOVERY_DAYS)
        return max(0.43, 1.0 - 0.25 * load)

    def yard_focus_view(self):
        """The current yard focus rule with the leisure demand response and the day of the next naval request."""
        rule = YARD_FOCUS[self.yard_focus]
        interval = rule['navy_interval']
        return dict(
            key=self.yard_focus,
            **rule,
            response=self.naval_leisure_factor(),
            next_naval=self.day + interval - self.day % interval if interval else None,
        )

    def _market_boat_weights(self, kinds, tier):
        leisure = self.seasonal_market()['leisure_weight'] if self.SEASONAL_MARKET_ENABLED else 1.0
        naval = 1.0
        if self.NAVAL_MARKET_RULES_ENABLED:
            rule = YARD_FOCUS[self.yard_focus]
            leisure *= rule['leisure'] * self.naval_leisure_factor()
            naval = rule['naval_weight']
        return [
            MARKET_WEIGHTS[key][tier]
            * (leisure if key in LEISURE_MARKET_TYPES else naval if self.naval_boat_type(key) else 1.0)
            for key in kinds
        ]

    def _naval_procurement_day(self):
        if not self.NAVAL_MARKET_RULES_ENABLED:
            return False
        interval = YARD_FOCUS[self.yard_focus]['navy_interval']
        if (
            not interval
            or self.day % interval
            or len(self.offers) >= MAX_OPEN_OFFERS
            or any(self.is_naval_contract(row) for row in self.offers)
        ):
            return False
        candidates = [
            kind
            for kind in BOAT_TYPES
            if self.naval_boat_type(kind)
            and self.hull_fits(kind)
            and not self.naval_gate(kind)
            and self._offer_start_bay(kind) is not None
        ]
        if not candidates:
            return False
        # Rotate through eligible requests on planned dates to expose newly unlocked designs.
        return self._new_offer(candidates[(self.day // interval - 1) % len(candidates)])

    @staticmethod
    def _is_tender_day(spec, day):
        return day >= spec['first_day'] and (day - spec['first_day']) % spec['interval'] == 0

    def _tender_candidate(self, spec, day=None):
        day = self.day if day is None else day
        models = spec['models']
        order = max(0, (day - spec['first_day']) // spec['interval']) % len(models)
        return next(
            (
                kind
                for kind in models[order:] + models[:order]
                if self.hull_fits(kind) and self._offer_start_bay(kind) is not None
            ),
            None,
        )

    def tender_schedule(self, day=None):
        """One row per tender programme with its next date, reputation requirement, likely model and any open offer."""
        day = self.day if day is None else day
        current = {offer['tender_program']: offer for offer in self.offers if offer.get('tender_program')}
        rows = []
        for key, spec in MARKET_TENDERS.items():
            first, interval = spec['first_day'], spec['interval']
            next_day = first + interval * max(0, (day - first) // interval + 1)
            offer = current.get(key)
            rows.append(
                dict(
                    key=key,
                    label=spec['label'],
                    next_day=next_day,
                    reputation=spec['reputation'],
                    model=self._tender_candidate(spec, next_day),
                    offer=offer if offer and offer['offered_day'] <= day <= offer['expires'] else None,
                )
            )
        return rows

    def _scheduled_tender_market_day(self):
        if not self.SEASONAL_MARKET_ENABLED:
            return
        for key, spec in MARKET_TENDERS.items():
            if (
                self._is_tender_day(spec, self.day)
                and self.reputation >= spec['reputation']
                and (kind := self._tender_candidate(spec))
            ):
                self._new_offer(kind, tender_program=key)

    def _tender_already_posted(self, program):
        return any(
            row.get('tender_program') == program and row.get('offered_day') == self.day
            for row in self.offers + self.contract_jobs() + self.completed
        )

    def _ordinary_offer_count(self):
        return sum(not offer.get('marketing_lead') and not offer.get('tender_program') for offer in self.offers)

    def _eligible_service_vessels(self):
        if not self.VESSEL_SERVICES_ENABLED:
            return []
        busy = self.offers + self.contract_jobs()
        busy_vessels = {row.get('vessel_origin_id') for row in busy}
        busy_customers = {row['customer_id'] for row in busy}
        last_service = {
            row['vessel_origin_id']: row['delivered_day'] for row in self.completed if 'vessel_origin_id' in row
        }
        eligible = []
        for boat in self.completed:
            if (
                boat.get('refit')
                or boat['satisfaction'] is None
                or boat['id'] in busy_vessels
                or boat['customer_id'] in busy_customers
                or not self.hull_fits(boat['type'], refit=True)
            ):
                continue
            if self.REFIT_TRAFFIC_ENABLED and not self.propulsion_kit(boat)[0]:
                continue
            latest = last_service.get(boat['id'], boat['delivered_day'])
            if self.day >= latest + VESSEL_SERVICE_INTERVAL:
                eligible.append(boat)
        return eligible

    def _next_service_origin(self):
        """Give the available boat waiting longest for service the next refit slot."""
        latest = {row['vessel_origin_id']: row['delivered_day'] for row in self.completed if 'vessel_origin_id' in row}
        first = min(
            self._eligible_service_vessels(),
            default=None,
            key=lambda row: (latest.get(row['id'], row['delivered_day']), row['id']),
        )
        return first['id'] if first else None

    def _return_customer_market_day(self):
        """A satisfied client can buy another vessel on a weekly market rotation."""
        if (
            not self.VESSEL_SERVICES_ENABLED
            or not self._check_open()
            or getattr(self, 'PROJECTING_DELIVERY', False)
            or self.day % REPEAT_CUSTOMER_ROTATION
            or any('repeat_source_id' in row for row in self.offers)
        ):
            return False
        ordinary = sum(not row.get('marketing_lead') and not row.get('tender_program') for row in self.offers)
        if ordinary >= self.market_outlook()['capacity']:
            return False
        occupied = self.offers + self.contract_jobs()
        busy = {row['customer_id'] for row in occupied}
        used = {row.get('repeat_source_id') for row in self.completed + occupied}
        latest = {}
        for row in self.completed:
            if row['satisfaction'] is not None:
                latest[row['customer_id']] = row
        candidates = (
            row
            for client, row in latest.items()
            if client not in busy
            and row['id'] not in used
            and row['satisfaction'] >= REPEAT_CUSTOMER_MIN_SCORE
            and row['delivered_day'] + REPEAT_CUSTOMER_WAIT <= self.day
            and self.hull_fits(row['type'])
        )
        for source in sorted(candidates, key=lambda row: (row['delivered_day'], -row['satisfaction'], row['id'])):
            if self._new_offer(typ=source['type']):
                offer = self.offers[-1]
                offer.update(
                    customer_id=source['customer_id'],
                    customer_name=source['customer_name'],
                    returning_customer=True,
                    repeat_source_id=source['id'],
                )
                self._log(
                    localized_text('fleet.repeat_arrived').format(customer=offer['customer_name'], name=offer['name'])
                )
                return True
        return False

    def _fleet_service_status(self, original, due):
        ident = original['id']
        for state, records in (('project', self.jobs), ('offer', self.offers)):
            entry = next((row for row in records if row.get('vessel_origin_id') == ident), None)
            if entry:
                return dict(state=state, id=entry['id'], day=due)
        if (
            not self.VESSEL_SERVICES_ENABLED
            or original['satisfaction'] is None
            or (self.REFIT_TRAFFIC_ENABLED and not self.propulsion_kit(original)[0])
        ):
            state = 'unavailable'
        elif self.day < due:
            state = 'upcoming'
        elif not self.hull_fits(original['type'], refit=True):
            state = 'capacity'
        elif any(row['customer_id'] == original['customer_id'] for row in self.offers + self.contract_jobs()):
            state = 'client_busy'
        elif (
            not self._check_open()
            or len(self.offers) >= MAX_OPEN_OFFERS
            or sum(not row.get('marketing_lead') and not row.get('tender_program') for row in self.offers)
            >= self.market_outlook()['capacity'] + 1
            or (self.last_refit_offer_day and self.day < self.last_refit_offer_day + 4)
        ):
            state = 'queue'
        else:
            state = 'due'
        return dict(state=state, id=None, day=due)

    def request_vessel_service(self, origin_id):
        """Ask a delivered vessel's owner for a service refit offer when its service is due."""
        if type(origin_id) is not int or not (profile := self.vessel_service_history(origin_id)):
            return False, localized_text('fleet.request_blocked')
        if profile['service']['state'] != 'due' or not self._new_offer(refit=True, vessel_origin_id=origin_id):
            return False, localized_text('fleet.request_blocked')
        return True, localized_text('fleet.requested')

    def _prepare_refit_propulsion(self, job):
        origin_id = job.get('vessel_origin_id')
        if origin_id is None:
            return
        original = next(row for row in self.completed if row['id'] == origin_id)
        job['engineering']['pack'] = original['engineering']['pack']

    def vessel_service_history(self, origin_id):
        """The service record of a delivered vessel: its specification, service and warranty state and events.

        Returns None when no delivered newbuild has that id.
        """
        original = next((row for row in self.completed if row['id'] == origin_id and not row.get('refit')), None)
        if original is None:
            return None
        completed = [original] + [row for row in self.completed if row.get('vessel_origin_id') == origin_id]
        origin_orders = {row['id'] for row in completed}
        events = []
        for row in completed:
            events.append(
                dict(
                    kind='service' if row.get('refit') else 'delivery',
                    day=row['delivered_day'],
                    job_id=row['id'],
                    rework=row['costs']['rework'],
                )
            )
            warranty = row.get('warranty')
            if warranty and warranty['claim_day']:
                events.append(dict(kind='repair', day=warranty['claim_day'], job_id=row['id'], cost=warranty['cost']))
        for rows, destination in ((self.completed, 'delivery'), (self.jobs, 'project'), (self.offers, 'offer')):
            for row in rows:
                if row.get('repeat_source_id') in origin_orders:
                    events.append(
                        dict(
                            kind='repeat',
                            day=row.get('delivered_day', row['offered_day']),
                            job_id=row['id'],
                            destination=destination,
                            price=row['price'],
                        )
                    )
        propulsion_unit, motors = self.propulsion_kit(original)
        due = completed[-1]['delivered_day'] + VESSEL_SERVICE_INTERVAL
        satisfaction = self.customer_book.get(str(original['customer_id']), {}).get('last_score')
        return dict(
            id=origin_id,
            name=original['name'],
            customer=original['customer_name'],
            type=original['type'],
            motor=propulsion_unit,
            motors=motors,
            battery=original['engineering']['pack'] if original['type'] == 'electric' else None,
            earliest_day=due,
            service=self._fleet_service_status(original, due),
            warranty=self.warranty_status(original),
            customer_score=satisfaction,
            events=sorted(events, key=lambda row: (row['day'], row['job_id']), reverse=True),
        )

    def _vessel_links_consistent(self):
        originals = {row['id']: row for row in self.completed if not row.get('refit')}
        latest = {key: row['delivered_day'] for key, row in originals.items()}
        in_service = set()
        for group in (self.completed, self.jobs, self.offers):
            for row in group:
                if 'vessel_origin_id' not in row:
                    continue
                key, offered = row['vessel_origin_id'], row.get('offered_day')
                if type(key) is not int or key not in originals or row.get('refit') is not True:
                    return False
                origin = originals[key]
                if (
                    origin['satisfaction'] is None
                    or row['type'] != origin['type']
                    or row['id'] <= key
                    or row['customer_id'] != origin['customer_id']
                    or row['customer_name'] != origin['customer_name']
                    or type(offered) is not int
                    or not latest[key] + VESSEL_SERVICE_INTERVAL <= offered <= self.day
                ):
                    return False
                if group is not self.offers and (
                    not offered <= row['accepted_day'] or row['engineering']['pack'] != origin['engineering']['pack']
                ):
                    return False
                if group is self.completed:
                    latest[key] = row['delivered_day']
                else:
                    if key in in_service:
                        return False
                    in_service.add(key)
        return True

    def _repeat_customer_links_consistent(self):
        delivered = {row['id']: row for row in self.completed}
        used = set()
        for row in self.completed + self.contract_jobs() + self.offers:
            if 'repeat_source_id' not in row:
                continue
            key, day = row['repeat_source_id'], row.get('offered_day')
            if type(key) is not int or type(day) is not int or key in used or key >= row['id']:
                return False
            source = delivered.get(key)
            if (
                source is None
                or source['satisfaction'] is None
                or row.get('refit')
                or not row['returning_customer']
                or not source['delivered_day'] + REPEAT_CUSTOMER_WAIT <= day <= self.day
                or day % REPEAT_CUSTOMER_ROTATION
                or source['satisfaction'] < REPEAT_CUSTOMER_MIN_SCORE
                or row['customer_id'] != source['customer_id']
                or row['type'] != source['type']
            ):
                return False
            used.add(key)
        return True

    def _marketing_candidate(self, boat_type, original=None):
        profile = REFIT_PROFILES[boat_type] if original else BOAT_TYPES[boat_type]
        # Qualify leads at the low end of the ordinary price and deadline ranges.
        factor = 0.94 * (0.90 + 0.002 * self.reputation)
        candidate = dict(
            id=self.next_id,
            type=boat_type,
            price=round(profile['price'] * factor / 100) * 100,
            due=self.day + profile['duration'],
        )
        if original:
            candidate.update(refit=True, vessel_origin_id=original['id'])
        estimate = self._project_offer(candidate)
        margin, delivery = estimate['profit'], estimate['delivery_day']
        if estimate['blockers'] or margin is None or margin <= 0 or estimate['slack'] < 0:
            return None
        return margin / (delivery - self.day)

    def _marketing_market_day(self):
        experience = self.admin_experience_factor('marketing')
        if not experience:
            return
        interval = max(4, round(MARKETING_LEAD_INTERVAL / experience))
        if (
            not self._check_open()
            or self.day % interval
            or self._ordinary_offer_count() >= self.market_outlook()['capacity'] + 1
            or any(offer.get('marketing_lead') for offer in self.offers)
            or not self.free_engineers()
            or not self.free_workers()
            or self.operation_stop_reason()
        ):
            return

        if self._free_position('dock') is not None:
            returning = self._eligible_service_vessels()
            qualified = ((self._marketing_candidate(boat['type'], boat), boat) for boat in returning[-4:])
            best = max(((score, boat['id']) for score, boat in qualified if score is not None), default=None)
            if best is not None:
                self._new_offer(refit=True, vessel_origin_id=best[1], marketing_lead=True)
                return

        existing = {offer['type'] for offer in self.offers if not offer.get('refit')}
        candidates = (
            key
            for key in BOAT_TYPES
            if key not in existing
            and self.hull_fits(key)
            and not self.naval_gate(key)
            and self._offer_start_bay(key) is not None
        )
        qualified = ((self._marketing_candidate(key), key) for key in candidates)
        best = max(((score, key) for score, key in qualified if score is not None), default=None)
        if best is not None:
            self._new_offer(typ=best[1], marketing_lead=True)

    def _market_day(self):
        self._scheduled_tender_market_day()
        self._naval_procurement_day()
        self._return_customer_market_day()
        self._regular_market_day()
        self._marketing_market_day()

    def _regular_market_day(self):
        demand = self.market_outlook()
        if self.day % demand['interval']:
            return
        arrivals = 2 if demand['score'] >= 75 else 1
        vacancies = min(arrivals, demand['capacity'] - self._ordinary_offer_count())
        if vacancies <= 0:
            return
        season = self.seasonal_market() if self.SEASONAL_MARKET_ENABLED else None
        refit_interval = season['refit_interval'] if season else REFIT_OFFER_INTERVAL
        first_delivery = self.completed and self.day >= self.completed[0]['delivered_day'] + REFIT_OFFER_DELAY
        if (
            (first_delivery or (season and season['key'] == 'service'))
            and (not self.last_refit_offer_day or self.day - self.last_refit_offer_day >= refit_interval)
            and not any(offer.get('refit') for offer in self.offers)
        ):
            origin = self._next_service_origin()
            if self._new_offer(refit=True, vessel_origin_id=origin):
                vacancies -= 1
        for _ in range(vacancies):
            self._new_offer()

    def _live_offer(self, offer_id):
        return next((offer for offer in self.offers if offer['id'] == offer_id and offer['expires'] >= self.day), None)
