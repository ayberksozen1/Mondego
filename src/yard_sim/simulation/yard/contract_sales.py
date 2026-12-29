"""Signing contracts: what can block a signature and what signing books."""

import copy
import math

from yard_sim.catalogs.calibration import design_days
from yard_sim.catalogs.campaign import DIFFICULTY_LEVELS, MAX_OPEN_OFFERS
from yard_sim.catalogs.contracts import MARKET_TENDERS, TENDER_OPEN_DAYS
from yard_sim.catalogs.engineering import MARINE_BATTERY_PACKS
from yard_sim.catalogs.facilities import MEGA_YARD, SUBMERSIBLES
from yard_sim.catalogs.materials import ENGINE_MODELS
from yard_sim.catalogs.trades import ROLES
from yard_sim.catalogs.vessels import BASE_REFIT_TYPES, BOAT_TYPES, REFIT_LABEL, REFIT_PROFILES
from yard_sim.resources import localized_text


class ContractSalesOperations:
    """`Game` mixin that turns an accepted offer into a project."""

    def _new_offer(
        self,
        typ=None,
        introductory=False,
        *,
        refit=False,
        vessel_origin_id=None,
        marketing_lead=False,
        tender_program=None,
    ):
        if len(self.offers) >= MAX_OPEN_OFFERS:
            return False
        if tender_program is not None:
            spec = MARKET_TENDERS.get(tender_program) if isinstance(tender_program, str) else None
            if (
                spec is None
                or not self.SEASONAL_MARKET_ENABLED
                or refit
                or introductory
                or marketing_lead
                or not self._is_tender_day(spec, self.day)
                or self.reputation < spec['reputation']
                or self._tender_already_posted(tender_program)
                or typ not in spec['models']
                or not self.hull_fits(typ)
                or self._offer_start_bay(typ) is None
            ):
                return False
        origin = None
        if vessel_origin_id is not None:
            if not refit or introductory or type(vessel_origin_id) is not int:
                return False
            origin = next((row for row in self._eligible_service_vessels() if row['id'] == vessel_origin_id), None)
            if origin is None or typ not in (None, origin['type']):
                return False
            typ = origin['type']
        if typ in SUBMERSIBLES and self.order_research_requirement(typ, refit=refit):
            return False
        if self.naval_boat_type(typ) and not self.hull_fits(typ, refit=refit):
            return False
        if typ is not None and self.naval_gate(typ, refit=refit):
            return False
        rng = self._rng()
        if typ is None:
            if refit:
                kinds = REFIT_PROFILES if self.REFIT_TRAFFIC_ENABLED else BASE_REFIT_TYPES
                listed = {offer['type'] for offer in self.offers if offer.get('refit')}
                eligible_vessels = [
                    k
                    for k in kinds
                    if self.hull_fits(k, refit=True)
                    and (not self.REFIT_TRAFFIC_ENABLED or (k not in listed and self.propulsion_kit({'type': k})[0]))
                ]
                if not eligible_vessels:
                    return False
                typ = rng.choice(eligible_vessels)
            else:
                tier = 0 if self.reputation < 40 else int(self.reputation >= 75) + 1
                eligible_vessels = [k for k in BOAT_TYPES if self.hull_fits(k) and not self.naval_gate(k)]
                weights = self._market_boat_weights(eligible_vessels, tier)
                typ = rng.choices(eligible_vessels, weights=weights)[0]
        boat = BOAT_TYPES[typ]
        if refit and self.REFIT_TRAFFIC_ENABLED and not self.propulsion_kit({'type': typ})[0]:
            return False
        profile = REFIT_PROFILES[typ] if refit else boat
        factor = 0.90 + 0.002 * self.reputation
        drive, _ = self.propulsion_kit({'type': typ})
        ecological = (
            ENGINE_MODELS.get(drive, {}).get('fuel') == 'electric'
            and self.reputation >= 70
            and self.environment_score >= 75
        )
        modifier = 1.0 if introductory else rng.uniform(0.94, 1.13) * (factor + (0.04 if ecological else 0))
        site = self._refit_offer_site(typ) if refit and self.REFIT_TRAFFIC_ENABLED else None
        if site:
            modifier *= 1.17 if site == 'dock' else 1.24
        price = round(profile['price'] * self.price_factor(typ, refit) * modifier / 100) * 100
        tier = (
            localized_text('game.new_offer.tier.1')
            if self.reputation >= 75
            else (
                localized_text('game.new_offer.tier.2')
                if self.reputation >= 40
                else localized_text('game.new_offer.tier.3')
            )
        )
        offer_id = self._id()
        buyer = (
            dict(customer_id=origin['customer_id'], customer_name=origin['customer_name'], returning_customer=True)
            if origin
            else self._choose_customer(offer_id, rng)
        )
        name = f'{REFIT_LABEL} · {boat["name"]}' if refit else boat['name']
        extras = {'refit': True} if refit else {}
        if site:
            extras['refit_site'] = site
        if origin:
            extras['vessel_origin_id'] = origin['id']
        if marketing_lead:
            extras['marketing_lead'] = True
        if tender_program is not None:
            extras['tender_program'] = tender_program
        level = DIFFICULTY_LEVELS[self.difficulty]
        slack = (6 if introductory else rng.randint(0, 5)) + level['due_delta']
        if site in ('slipway', 'drydock'):
            slack += 3
        # Easier levels quote delivery times that leave room for a second project.
        slack += math.ceil(profile['duration'] * level['schedule_allowance'])
        self.offers.append(
            {
                'id': offer_id,
                **buyer,
                **extras,
                **self._work_factor_terms(typ, refit),
                'type': typ,
                'name': name,
                'price': price,
                'due': self.day + max(1, profile['duration'] + slack),
                'offered_day': self.day,
                'expires': self.day
                + (
                    TENDER_OPEN_DAYS - 1
                    if tender_program
                    else 8
                    if refit
                    else 10
                    if introductory
                    else rng.randint(7, 11)
                ),
                'market_tier': localized_text('game.new_offer.append.market_tier.1') if introductory else tier,
                'market_bonus': 0.0 if introductory else round((factor - 1 + (0.04 if ecological else 0)) * 100, 1),
                'offer_reputation': self.reputation,
            }
        )
        if marketing_lead:
            self._log(localized_text('admin_commercial.marketing.found').format(name=name))
        if tender_program is not None:
            self._log(localized_text('market.tender.published').format(program=spec['label'], name=name))
        if refit:
            self.last_refit_offer_day = self.day
            if origin:
                self._log(f'Boat returning for maintenance #{origin["id"]} · {origin["name"]}')
                return True
            self._log(localized_text('game.new_offer.log.1') + boat['name'])
        return True

    def _keep_offer_lead_times(self):
        """An offer quotes its delivery time from signing, so a waiting offer never goes stale.

        A public tender keeps the fixed delivery date its program announced. An offer that appeared
        earlier in this shift, when a finished facility opened its market, was quoted for today."""
        for offer in self.offers:
            if not offer.get('tender_program') and offer.get('offered_day') != self.day:
                offer['due'] += 1

    def contract_signing_blocker(self):
        """Explain why no contract can be signed now, or return an empty string."""
        if not self._check_open():
            return localized_text('game.accept_offer.1')
        if not self.has_next_playable_shift():
            return localized_text('planning.no_next_shift')
        return ''

    def accept_offer(self, offer_id, *, mode='standard', pack=None, payment='standard'):
        """Sign a live offer and collect the contract advance.

        With the design phase on, a new build first spends a share of its quoted period in design and
        procurement, off the slipway, and needs only a place in the design office to sign. A refit, or a
        new build in a yard without the design phase, needs a free berth and starts at once.
        """
        if reason := self.contract_signing_blocker():
            return False, reason
        offer = self._live_offer(offer_id)
        if not offer:
            return False, localized_text('game.accept_offer.2')
        if (program := offer.get('tender_program')) and self.reputation < MARKET_TENDERS[program]['reputation']:
            return False, localized_text('market.tender.reputation').format(score=MARKET_TENDERS[program]['reputation'])
        refit = offer.get('refit', False)
        if reason := self.naval_gate(offer['type'], refit=refit):
            return False, reason
        if not self.hull_fits(offer['type'], refit=refit):
            return False, self.capacity_reason(offer['type'], refit=refit)
        location = self._new_project_location(offer['type'], refit=refit)
        designing = self.design_phase_applies(offer)
        bay = None if designing else self._offer_start_bay(offer['type'], refit=refit)
        if designing and len(self.design_queue) >= self.design_capacity():
            return False, localized_text('contract.design_full').format(count=self.design_capacity())
        if bay is None and not designing:
            if self.mega_required(offer['type']) and self._mega_admission_hold(offer['type'], refit):
                return False, localized_text('mega.admission_wait')
            if location == 'drydock':
                return False, localized_text('mega.dry_busy')
            return False, localized_text('game.accept_offer.3') if refit else localized_text('game.accept_offer.4')
        terms = self.offer_terms(offer_id, mode, payment=payment)
        if terms is None:
            return False, localized_text('game.accept_offer.5')
        projection = self._project_offer(terms, pack=pack) if self.SIGNED_PROJECTIONS or mode == 'rush' else None
        if mode == 'rush' and not self._rush_feasible(projection):
            return False, localized_text('game.accept_offer.6')
        job = copy.deepcopy(terms)
        if reuse := self.series_reuse(job):
            job['serial_reuse'] = reuse
        if refit and self.PRODUCTION_VARIANCE_ENABLED:
            job['refit_survey'] = dict(
                state='waiting', defect='', started_day=0, inspected_day=0, decision_day=0, original_due=job['due']
            )
        if 'customer_id' not in job:
            job.update(self._new_customer(job['id']))
        self._start_billing(job)
        if designing:
            return self._sign_for_design(job, offer, mode, pack, projection)
        self._place_signed_project(job, location, bay, projection=projection)
        self.offers.remove(offer)
        self._money(self.billing_terms(job)['advance'])
        advance_pct = round(self.contract_advance_rate(job) * 100)
        self._log(f'Signed the contract for {job["name"]} and received a {advance_pct}% advance.')
        if mode != 'standard':
            self._log(f'{job["name"]} · The negotiated delivery deadline is day {job["due"]}.')
        if not refit and job['type'] == 'electric' and isinstance(pack, str) and pack in MARINE_BATTERY_PACKS:
            self.configure_battery(offer_id, pack)
        if not getattr(self, 'PROJECTING_DELIVERY', False):
            self._assistant_new_contract(job)
        automatic = self.crew_automation_active()
        if refit:
            if 'refit_movement' in job:
                self._refit_event('refit_arrival', job)
            return True, localized_text('contract.refit_arrived_auto' if automatic else 'game.accept_offer.7')
        return True, localized_text('contract.accepted_auto' if automatic else 'game.accept_offer.8')

    def design_phase_applies(self, offer):
        """Whether signing this offer starts design and procurement instead of a berth."""
        return self.DESIGN_PHASE_ENABLED and not offer.get('refit', False)

    def design_capacity(self):
        """How many signed new builds can be in design and procurement at once: one per building berth."""
        return self.slipways + (MEGA_YARD['dry_berths'] if self.dry_dock_ready else 0)

    def design_days_for(self, kind):
        """Days of design and procurement a new build of this type needs after signing."""
        return design_days(BOAT_TYPES[kind])

    def _sign_for_design(self, job, offer, mode, pack, projection):
        """Book a signed new build into design and procurement and collect its advance."""
        if self.SIGNED_PROJECTIONS:
            job['signed_projection'] = projection.get('signed_numbers')
        ready = self.day + self.design_days_for(job['type'])
        chosen_pack = (
            pack if job['type'] == 'electric' and isinstance(pack, str) and pack in MARINE_BATTERY_PACKS else None
        )
        self.design_queue.append(dict(job=job, signed_day=self.day, design_until=ready, mode=mode, pack=chosen_pack))
        self.offers.remove(offer)
        self._money(self.billing_terms(job)['advance'])
        advance_pct = round(self.contract_advance_rate(job) * 100)
        self._log(f'Signed the contract for {job["name"]} and received a {advance_pct}% advance.')
        if mode != 'standard':
            self._log(f'{job["name"]} · The negotiated delivery deadline is day {job["due"]}.')
        self._log(
            f'{job["name"]} · Design and procurement run until day {ready}; the hull then goes to the first free berth.'
        )
        return True, localized_text('contract.in_design').format(day=ready)

    def design_entry(self, job_id):
        """The design-office record of a signed new build not yet on a berth, or None."""
        return next((entry for entry in self.design_queue if entry['job']['id'] == job_id), None)

    def contract_jobs(self):
        """The signed projects: those in the yard and the new builds still in design and procurement.

        A new build in design is in neither `jobs` nor `offers`, so every check of which customers, repeat orders,
        types or naval contracts are already taken must count it here.
        """
        return self.jobs + [entry['job'] for entry in self.design_queue]

    def designs_in_progress(self):
        """The signed new builds in design and procurement, the earliest due date first."""
        return sorted(self.design_queue, key=lambda item: (item['job']['due'], item['signed_day'], item['job']['id']))

    def _open_designed_projects(self):
        """Move each new build whose design is finished to a free berth, the earliest due date first."""
        for entry in self.designs_in_progress():
            job = entry['job']
            if entry['design_until'] > self.day:
                continue
            bay = self._offer_start_bay(job['type'])
            if bay is None:
                continue
            self.design_queue.remove(entry)
            location = self._new_project_location(job['type'])
            self._place_signed_project(job, location, bay, signed_day=entry['signed_day'])
            job['keel_day'] = self.day
            place = localized_text(
                'contract.design_berth_drydock' if location == 'drydock' else 'contract.design_berth'
            )
            self._log(f'{job["name"]} · {place.format(number=bay + 1)}')
            if entry['pack'] is not None:
                self.configure_battery(job['id'], entry['pack'])
            if not getattr(self, 'PROJECTING_DELIVERY', False):
                self._assistant_new_contract(job)

    def _place_signed_project(self, job, location, bay, *, projection=None, signed_day=None):
        """Put a signed job at its berth with an empty schedule, costs and records, and add it to the yard."""
        refit = job.get('refit', False)
        job.update(
            stage=2 if refit else 0,
            progress=0.0,
            started=False,
            workers=0,
            status='active',
            accepted_day=self.day if signed_day is None else signed_day,
            bay=bay,
            inspection='none',
            location=location,
            engine_installed=refit,
            kit={},
            crew=dict.fromkeys(ROLES, 0),
            costs=self._empty_costs(),
            crane_wait=dict(from_day=self.day + 1, days=0),
            engineer=False,
        )
        if not getattr(self, 'PROJECTING_DELIVERY', False):
            job['acceptance_spend'] = dict(from_day=self.day, retests=0.0, corrections=0.0)
        if location == 'drydock':
            job['mega_build'] = True
        elif refit and self.mega_required(job['type']):
            job['mega_refit'] = True
        if self.PROJECT_SPECIALTIES_ENABLED:
            job['specialty_staff'] = dict(assigned={}, automatic={}, manual=[])
            if self._big_yacht_build(job):
                job['yacht_preflight'] = True
        if site := job.pop('refit_site', None):
            job['refit_movement'] = dict(
                site=site, dock_bay=bay, hauled_day=0, relaunched_day=0, haul_cost=0, return_cost=0
            )
        self.prepare_engineering(job)
        self._prepare_refit_propulsion(job)
        self.prepare_supply_job(job)
        self.prepare_quality_job(job)
        self._new_production_drawing(job)
        if self.SIGNED_PROJECTIONS and projection is not None:
            job['signed_projection'] = projection.get('signed_numbers')
        if not refit:
            self.prepare_hull_job(job)
        self.jobs.append(job)

    @staticmethod
    def _empty_costs():
        return {'materials': 0.0, 'wages': 0.0, 'rework': 0.0, 'survey': 0.0}
