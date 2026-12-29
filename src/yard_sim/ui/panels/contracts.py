"""Contracts screens and player actions."""

from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.contracts import (
    MARKET_TENDERS,
    NAVAL_DEMAND_RECOVERY_DAYS,
    OFFER_EXTENSION_DAYS,
    OFFER_EXTENSION_DISCOUNT,
    OFFER_RUSH_DAYS,
    SUPPLIER_SCENARIO_DELAY,
    YARD_FOCUS,
)
from yard_sim.catalogs.engineering import MARINE_BATTERY_PACKS
from yard_sim.catalogs.materials import GENERATOR_INSTALLATIONS, GENERATOR_MODELS, RESOURCE_INFO
from yard_sim.catalogs.trades import TRIAL_CREW_ROLES
from yard_sim.catalogs.vessels import BOAT_TYPES, NAVAL_CONTRACT_PRICE_PREMIUM, REFIT_PROFILES
from yard_sim.catalogs.workshops import PROJECT_SPECIALIST_ROLES
from yard_sim.presentation.labels import unit_label
from yard_sim.resources import localized_text
from yard_sim.ui.style import _button_text_width


class ContractsMenu:
    def browser_offers(self):
        """Pin the guide's suggested first build above the yard's normal intake order."""
        g = self.g
        offers = [offer for offer in g.ordered_offers() if offer['expires'] >= g.day]
        suggested = None
        if offers and not g.jobs and self.first_delivery_guide_active() and not g.contract_signing_blocker():
            step = g.first_delivery_step()
            if step['kind'] == 'offer':
                suggested = step['identity']
                offers.sort(key=lambda offer: offer['id'] != suggested)
        return offers, suggested

    def browse_offers(self):
        self.open_offer_details(self.current_offer)

    def open_offer_details(self, offer_id=None, *, automatic_load=False, negotiate=False, readiness_view=None):
        self.h.open(
            'contracts',
            0,
            automatic_load=automatic_load,
            current_offer=offer_id,
            show_specs=None,
            show_customer_data=False,
            offer_comparison_choice=None,
            negotiating_offer=offer_id if negotiate else None,
            market_calendar_open=False,
            market_focus_open=False,
            offer_specialty_id=None,
            offer_readiness_id=offer_id if readiness_view else None,
            offer_readiness_view=readiness_view or 'summary',
            on_open=partial(self.page_positions.pop, 'offer_portfolio', None)
            if readiness_view == 'portfolio'
            else None,
        )

    def offer_finish_estimate(self, offer, mode):
        """Show the expected finish next to the due date, coloured by the schedule risk.

        Under automatic crews the projection shares the crew and the workshops with the
        projects already in the yard. With manual crews it assumes today's free crew stays
        on the project. Random supplier delays and rework after a failed inspection are not in it.
        """
        plan = self.g.offer_readiness(
            offer['id'], pack=self.offer_package(offer['id']), mode=mode, payment=self.offer_payment_terms(offer['id'])
        )
        day, slack = (plan['delivery_day'], plan['slack']) if plan else (None, None)
        if day is None or slack is None:
            text = localized_text('offer.finish_unknown')
        elif slack == 0:
            text = localized_text('offer.finish_due').format(day=day)
        else:
            key = 'offer.finish_spare' if slack > 0 else 'offer.finish_late'
            text = localized_text(key + ('_one' if abs(slack) == 1 else '')).format(day=day, days=abs(slack))
        risk = plan['risk'] if plan and day is not None else None
        tone = {'low': self.positive_color, 'medium': self.warning_color, 'high': self.coral}.get(
            risk, self.muted_color
        )
        # Rush and extended terms print their own note on the right half of this line.
        width = 214 if mode in ('rush', 'extended') else 440
        self.h.fit_label(0, 163, width, text, 13, tone, True, minimum=10)

    def offer_package(self, offer_id):
        return self.battery_offer.get(offer_id)

    def offer_payment_terms(self, offer_id):
        return self.offer_payment_choices.get(offer_id, 'standard')

    def toggle_offer_advance_terms(self, offer_id):
        if self.g._live_offer(offer_id) is not None:
            if self.offer_payment_terms(offer_id) == 'high_advance':
                self.offer_payment_choices.pop(offer_id, None)
            else:
                self.offer_payment_choices[offer_id] = 'high_advance'
        self.h.refresh()

    def sign_offer(self, job_id):
        if reason := self.g.contract_signing_blocker():
            self.h.notice(reason, False)
            return
        terms = dict(
            mode=self.offer_schedule_modes.get(job_id, 'standard'),
            pack=self.offer_package(job_id),
            payment=self.offer_payment_terms(job_id),
        )
        take = partial(self._sign_after_offer_review, job_id, **terms)
        if warning := self.g.ceo_decision_warning('accept_offer', job_id, **terms):
            self.h.open_ceo_warning(warning, take)
        else:
            take()

    def _sign_after_offer_review(self, job_id, **terms):
        ok, message_text = self.g.accept_offer(job_id, **terms)
        if ok:
            self.offer_schedule_modes.pop(job_id, None)
            self.offer_payment_choices.pop(job_id, None)
        if ok and self.g._job(job_id) is not None:
            self.h.app.focus_job(job_id)
            self.open_project_card(job_id)
        else:
            # A new build signed into design stays off the berths, so the contracts screen stays open.
            self.h.refresh()
        self.h.notice(message_text, ok)

    def design_queue_lines(self, y, *, limit=4):
        """List the new builds in design and procurement from height y and return the height below the list."""
        g, h = self.g, self.h
        designs = g.designs_in_progress()
        if not designs:
            return y
        self.display_caption(0, y, localized_text('contract.design_heading'), 16, bold_font=True)
        y += 28
        for entry in designs[:limit]:
            job = entry['job']
            key = 'contract.design_row' if entry['design_until'] > g.day else 'contract.design_waiting'
            text = localized_text(key).format(name=job['name'], day=entry['design_until'], due=job['due'])
            h.fit_label(0, y + 4, 326, text, 13, self.muted_color, True)
            if self.cancellation == job['id']:
                charge = self.format_euros(g.cancellation_charge(job))
                label = localized_text('contract.design_cancel_confirm').format(charge=charge)
                h.button(334, y, 106, 26, label, self.act(g.cancel_job, job['id']), 'danger')
            else:
                cancel = partial(self.select_list_item, 'cancellation', job['id'])
                h.button(334, y, 106, 26, localized_text('contract.design_cancel'), cancel, 'danger')
            y += 32
        return y

    def contracts_panel(self):
        g = self.g
        if self._contracts_subpanel():
            return
        live_entries, suggested = self.browser_offers()
        self._prune_offer_choices(live_entries)
        offer = self.choose_from_list(
            live_entries, 'current_offer', localized_text('menus.contracts.offer.choose.1'), caption_width=105
        )
        if not offer:
            self._no_offers_panel()
            return
        mode = self.offer_schedule_modes.get(offer['id'], 'standard')
        offer = g.offer_terms(offer['id'], mode, payment=self.offer_payment_terms(offer['id']))
        if self.show_specs == offer['id']:
            self.offer_card(offer)
            return
        self._offer_terms_summary(offer, mode)
        self._offer_customer_line(offer, suggested)
        stages, totals = self._offer_project_start(offer)
        start_bay = self._offer_whole_project(offer, stages, totals)
        self._offer_action_buttons(offer, live_entries, start_bay)

    def _contracts_subpanel(self):
        """Draw the open contracts sub-screen, if any, and return whether one was drawn."""
        if self.offer_specialty_id is not None:
            self.offer_specialists_panel(self.offer_specialty_id)
            return True
        if self.market_focus_open:
            self.yard_focus_panel()
            return True
        if self.market_calendar_open:
            self.market_calendar_panel()
            return True
        if self.offer_comparison_choice is not None:
            self.compare_offers_panel()
            return True
        if self.show_customer_data:
            self.customer_pool()
            return True
        if self.negotiating_offer is not None:
            self.offer_negotiation_terms_panel(self.negotiating_offer)
            return True
        if self.offer_readiness_id is not None and self.offer_readiness_id == self.current_offer:
            self.offer_readiness_panel(self.offer_readiness_id)
            return True
        return False

    def _prune_offer_choices(self, live_entries):
        """Forget the schedule, battery and payment choices of offers that are no longer live."""
        ids = {o['id'] for o in live_entries}
        self.offer_schedule_modes = {k: mode for k, mode in self.offer_schedule_modes.items() if k in ids}
        self.battery_offer = {k: pack for k, pack in self.battery_offer.items() if k in ids}
        self.offer_payment_choices = {k: value for k, value in self.offer_payment_choices.items() if k in ids}

    def _no_offers_panel(self):
        """Draw the empty contracts screen with the next day, customers and market buttons."""
        h = self.h
        self.display_caption(0, 10, localized_text('menus.contracts.text_line.1'), 23, bold_font=True)
        self.display_caption(0, 52, localized_text('menus.contracts.text_line.2'), 16, self.muted_color)
        h.button(0, 98, 210, 40, localized_text('menus.contracts.button.1'), h.next_day, 'primary')
        h.button(
            218,
            98,
            222,
            40,
            localized_text('menus.contracts.button.2'),
            partial(self.select_list_item, 'show_customer_data', True),
        )
        h.button(
            0, 150, 440, 38, localized_text('market.title'), partial(h.open, 'contracts', market_calendar_open=True)
        )
        self.design_queue_lines(206)

    def _offer_terms_summary(self, offer, mode):
        """Draw the market button, the offer name, its value, deposit and due date, and its schedule notes."""
        g, h = self.g, self.h
        market = h.button(
            111, 0, 106, 32, localized_text('market.short'), partial(h.open, 'contracts', market_calendar_open=True)
        )
        h.explain_button(market, g.seasonal_market()['label'] + ' · ' + localized_text('market.title'))
        self.project_name(45, offer['name'], 23)
        terms = g.billing_terms(offer)
        milestone_name = (
            localized_text('menus.contracts.milestone.1')
            if offer.get('refit')
            else localized_text('menus.contracts.milestone.2')
        )
        # An offer quotes its delivery time from signing; a public tender keeps a fixed date.
        due_title = 'Delivery due' if offer.get('tender_program') else localized_text('offer.due_if_signed')
        for x, w, title, value in (
            (0, 159, 'Contract value', self.format_euros(offer['price'])),
            (166, 145, 'Deposit at signing', self.format_euros(terms['advance'])),
            (318, 122, due_title, f'Day {offer["due"]}'),
        ):
            h.rect(x, 81, w, 53, self.background_color)
            h.fit_label(x + 8, 86, w - 16, title, 13, self.muted_color)
            h.fit_label(x + 8, 104, w - 16, value, 20, self.foreground_color, True)
        h.fit_label(0, 144, 209, f'Offer expires on day {offer["expires"]}', 15, self.warning_color, True)
        self.offer_finish_estimate(offer, mode)
        milestone = f'{milestone_name} payment {self.format_euros(terms["hull"])}'
        h.fit_label(220, 144, 220, milestone, 14, self.muted_color)
        if mode == 'rush':
            bonus = self.format_euros(g.rush_bonus(offer, offer['due']))
            h.fit_label(220, 162, 220, f'On-time bonus +{bonus}', 12, self.warning_color, True)
        elif mode == 'extended':
            h.fit_label(220, 162, 220, localized_text('menus.contracts.text_line.3'), 12, self.muted_color)

    def _offer_customer_line(self, offer, suggested):
        """Draw the line that names the customer and where the offer came from."""
        g, h = self.g, self.h
        customer_record = offer.get('customer_name') or localized_text('menus.contracts.customer.1')
        profile = (
            localized_text('menus.contracts.profile.1')
            if offer.get('returning_customer')
            else localized_text('menus.contracts.profile.2')
        )
        if offer.get('vessel_origin_id'):
            line = localized_text('menus.contracts.line.format.1').format(
                id=offer['vessel_origin_id'], customer=customer_record.rsplit(' · ', 1)[0]
            )
            if offer.get('marketing_lead'):
                line = localized_text('admin_commercial.marketing.returning').format(id=offer['vessel_origin_id'])
            h.fit_label(0, 181, 246, line, 13, self.positive_color, True, minimum=11)
            # Below the finish estimate's descenders and above the section rule.
            h.button(
                255,
                176,
                185,
                21,
                localized_text('menus.contracts.button.3'),
                partial(self.open_vessel_history, offer['vessel_origin_id']),
            )
        elif program := offer.get('tender_program'):
            line = localized_text('market.tender.sender').format(
                program=MARKET_TENDERS[program]['label'], score=MARKET_TENDERS[program]['reputation']
            )
            h.fit_label(0, 181, 440, line, 13, self.warning_color, True)
        elif g.is_naval_contract(offer):
            line = localized_text('focus.offer').format(premium=round(NAVAL_CONTRACT_PRICE_PREMIUM * 100))
            h.fit_label(0, 181, 440, line, 13, self.warning_color, True)
        elif offer.get('repeat_source_id'):
            line = localized_text('fleet.repeat_sender').format(customer=customer_record)
            h.fit_label(0, 181, 440, line, 13, self.positive_color, True)
        elif order := offer.get('series_order'):
            text = localized_text('series.position').format(index=order['index'], count=order['count'])
            h.fit_label(0, 181, 440, f'{customer_record} · {text}', 13, self.muted_color, True)
        elif offer.get('marketing_lead'):
            h.fit_label(
                0,
                181,
                440,
                localized_text('admin_commercial.marketing.offer').format(customer=customer_record),
                13,
                self.positive_color,
                True,
                minimum=11,
            )
        elif offer.get('refit'):
            self.display_caption(0, 181, localized_text('menus.contracts.text_line.4'), 13, self.positive_color, True)
        elif offer['id'] == suggested:
            h.fit_label(0, 181, 440, f'Suggested first build · {customer_record}', 14, self.positive_color, True)
        else:
            bonus = offer.get('market_bonus', 0)
            signal = '+' if bonus >= 0 else '−'
            line = f'{customer_record} · {profile} · Price adjustment {signal}{self.numeric_text(abs(bonus), 1)}%'
            h.fit_label(0, 181, 440, line, 13, self.muted_color)

    def _offer_project_start(self, offer):
        """Draw the opening stock and free team for the first stage; return the stages and material totals."""
        g, h = self.g, self.h
        self.schedule_rule(198)
        self.heading_row(211, 'PROJECT START')
        stages, opening, totals, available = self.offer_material_requirements(offer)
        shortage = [(key, count - available[key]) for key, count in opening.items() if count > available[key]]
        stock_tone = self.warning_color if shortage else self.positive_color
        h.rect(0, 235, 440, 60, self.background_color)
        h.rect(0, 235, 3, 60, stock_tone)
        if opening:
            key, quantity = shortage[0] if shortage else next(iter(opening.items()))
            mat = RESOURCE_INFO[key]
            h.art(10, 248, 38, 32, 'material', key)
            title = 'Opening stock shortage' if shortage else 'Opening stock ready'
            h.fit_label(56, 243, 179, title, 14, stock_tone, True)
            detail = f'{self.numeric_text(quantity)} {unit_label(mat["unit"], quantity)} {mat["label"]}'
            h.fit_label(56, 265, 181, detail, 13, self.foreground_color)
        else:
            h.fit_label(11, 243, 224, 'First-stage materials', 13, self.muted_color)
            h.fit_label(11, 264, 224, 'None required', 15, self.foreground_color, True)
        h.fit_label(246, 243, 185, 'Project team available', 13, self.muted_color)
        architects = g.free_engineers()
        staff = f'{architects} architect{"s" if architects != 1 else ""} · {g.free_workers()} workers'
        h.fit_label(246, 264, 184, staff, 15, self.foreground_color, True)
        h.button(
            0,
            305,
            135,
            32,
            'Material list',
            partial(h.open, 'contracts', offer_readiness_id=offer['id'], offer_readiness_view='requirements'),
        )
        h.button(
            142,
            305,
            130,
            32,
            localized_text('menus.contracts.button.7'),
            partial(self.select_list_item, 'show_specs', offer['id']),
        )
        self.offer_specialists_button(offer, 305, x=279, width=161, height=32)
        return stages, totals

    def _offer_whole_project(self, offer, stages, totals):
        """Draw the whole-project cost, effort, start location and series buttons; return the start berth."""
        g, h = self.g, self.h
        self.schedule_rule(348)
        self.heading_row(359, 'WHOLE PROJECT')
        if g.admin_employed('purchasing'):
            price_amount = sum(quote['total'] for _, _, quote in g.material_lot_quotes(totals))
        else:
            price_amount = sum(g.material_price(k) * q for k, q in totals.items())
        effort = self.numeric_text(sum(f['effort'] for f in stages), 1)
        h.fit_label(
            0,
            384,
            325,
            f'Materials est. {self.format_euros(price_amount)} · {effort} person-days',
            15,
            self.muted_color,
        )
        reuse = g.series_reuse(offer)
        if reuse:
            h.fit_label(
                329,
                385,
                111,
                localized_text('series.savings').format(percent=g.series_percent(reuse)),
                12,
                self.positive_color,
                True,
            )
        elif offer.get('refit') and g.PRODUCTION_VARIANCE_ENABLED:
            h.fit_label(329, 385, 111, localized_text('refit.diagnostic_note'), 12, self.warning_color, True)
        start_site, start_bay = self.offer_start_location(offer)
        can_request_series = g.can_request_series(offer, 2)
        self.offer_start_caption(offer, start_site, start_bay, width=216 if can_request_series else 440)
        if can_request_series:
            h.fit_label(222, 413, 108, localized_text('series.request'), 12, self.muted_color)
            for count, x in ((2, 330), (3, 387)):
                button = h.button(
                    x,
                    405,
                    53,
                    23,
                    f'×{count}',
                    self.act(g.request_series, offer['id'], count),
                    enabled=g.can_request_series(offer, count),
                )
                if not h.modal:
                    h.explain_button(button, localized_text('series.tip').format(count=count))
        return start_bay

    def _offer_action_buttons(self, offer, live_entries, start_bay):
        """Draw the negotiate, compare, customers, readiness, yard impact and recruitment buttons."""
        g, h = self.g, self.h
        h.button(
            0,
            433,
            142,
            29,
            localized_text('menus.contracts.button.4'),
            partial(h.open, 'contracts', negotiating_offer=offer['id']),
        )
        comparison = h.button(
            149,
            433,
            142,
            29,
            localized_text('menus.contracts.button.5'),
            partial(self.open_offer_comparison, offer['id']),
            enabled=len(live_entries) >= 2,
        )
        if len(live_entries) >= 2:
            h.explain_button(comparison, localized_text('offer.compare_help'))
        h.button(
            298,
            433,
            142,
            29,
            localized_text('menus.contracts.button.6'),
            partial(self.select_list_item, 'show_customer_data', True),
        )
        concurrent = bool(g.jobs or g.completed)
        h.button(
            0,
            471,
            100 if concurrent else 207,
            40,
            'Readiness' if concurrent else localized_text('offer.open'),
            partial(self.open_offer_readiness, offer['id']),
        )
        if concurrent:
            impact = h.button(
                108, 471, 99, 40, 'Yard impact', partial(self.open_offer_portfolio, offer['id']), 'selected'
            )
            h.explain_button(impact, 'Compare delivery dates, cash and crew before signing.')
        self.recruitment_button(offer, start_bay)

    def offer_material_requirements(self, offer):
        design = dict(offer, serial_reuse=self.g.series_reuse(offer))
        if pack := self.offer_package(offer['id']):
            design['engineering'] = dict(design.get('engineering', {}), pack=pack)
        stages = self.g.project_stages(design)
        materials = [self.g.stage_materials(design, stage) for stage in stages]
        totals = {}
        for items in materials:
            for key, quantity in items.items():
                totals[key] = totals.get(key, 0) + quantity
        # Signed stages have first call on physical stock even before a formal reservation.
        _, available, _ = self.g._stage_material_plan()
        return stages, materials[2 if offer.get('refit') else 0], totals, available

    def offer_material_list(self, offer):
        h = self.h
        self.heading_row(8, 'MATERIAL REQUIREMENTS')
        self.project_name(34, offer['name'], 22)
        _, opening, totals, available = self.offer_material_requirements(offer)
        for x, w, title in (
            (38, 177, 'Material'),
            (222, 66, 'Stage 1'),
            (292, 68, 'All stages'),
            (365, 75, 'Short now'),
        ):
            h.fit_label(x, 80, w, title, 13, self.muted_color, True)
        row_height = min(43, 301 / max(1, len(totals)))
        for index, (key, count) in enumerate(totals.items()):
            y = 104 + index * row_height
            mat = RESOURCE_INFO[key]
            if index % 2 == 0:
                h.rect(0, y, 440, row_height - 1, self.background_color)
            art_height = min(28, row_height - 3)
            h.art(3, y + (row_height - art_height) / 2, 31, art_height, 'material', key)
            text_y = y + (row_height - 16) / 2
            h.fit_label(39, text_y, 176, f'{mat["label"]} ({mat["unit"]})', 15, self.foreground_color)
            missing = max(0, count - available[key])
            for x, w, value in ((222, 66, opening.get(key, 0)), (292, 68, count), (365, 75, missing)):
                h.fit_label(
                    x,
                    text_y,
                    w,
                    self.numeric_text(value),
                    15,
                    self.warning_color if x == 365 and missing else self.foreground_color,
                    x == 365 and missing > 0,
                )
        h.label(
            0,
            416,
            'Short now is the whole contract’s requirement after allocating on-hand stock to signed projects.',
            14,
            self.muted_color,
            wrap=437,
        )
        h.button(0, 471, 207, 40, 'Back to offer', h.back)
        self.recruitment_button(offer, self.offer_start_location(offer)[1])

    def offer_start_location(self, offer):
        g = self.g
        refit = offer.get('refit', False)
        boat_type = offer['type']
        site = g._new_project_location(boat_type, refit=refit)
        bay = g._offer_start_bay(boat_type, refit=refit) if g.hull_fits(boat_type, refit=refit) else None
        return site, bay

    def offer_start_caption(self, offer, site, bay, *, width):
        g, h = self.g, self.h
        refit, boat_type = offer.get('refit', False), offer['type']
        if g.design_phase_applies(offer) and g.hull_fits(boat_type, refit=refit):
            # A new build signs into the design office and takes a berth when its design is done.
            free = g.design_capacity() - len(g.design_queue)
            text = localized_text('contract.design_caption').format(
                day=g.day + g.design_days_for(boat_type), free=max(0, free), total=g.design_capacity()
            )
            h.fit_label(0, 414, width, text, 13, self.muted_color if free > 0 else self.warning_color, True)
            return
        site_label = self.OFFER_CAPACITY_LABELS[site]
        if bay is None:
            reason = g.capacity_reason(boat_type, refit=refit)
            if not reason and g.mega_required(boat_type):
                if g._mega_admission_hold(boat_type, refit):
                    reason = 'Waiting for dry dock / Berth 4 transfer'
                elif refit:
                    reason = 'Berth 4 unavailable'
            h.fit_label(0, 414, width, reason or f'No {site_label.lower()} available', 13, self.warning_color, True)
            return
        start = site_label if site == 'drydock' else f'{site_label} {bay + 1}'
        text = f'{start} available'
        if not g.mega_required(boat_type):
            total = g.bays if refit else g.slipways
            free = total - len(g._occupied_positions(site))
            text += f' · {free}/{total} free'
        h.fit_label(0, 414, width, text, 13, self.muted_color, True)

    def open_offer_readiness(self, offer_id):
        self.h.app.auto = False
        self.h.open('contracts', offer_readiness_id=offer_id, offer_readiness_view='summary')

    def open_offer_portfolio(self, offer_id):
        self.h.app.auto = False
        self.open_offer_details(offer_id, readiness_view='portfolio')

    def offer_readiness_panel(self, offer_id):
        g, h = self.g, self.h
        options = dict(
            mode=self.offer_schedule_modes.get(offer_id, 'standard'),
            payment=self.offer_payment_terms(offer_id),
            pack=self.offer_package(offer_id),
        )
        if self.offer_readiness_view == 'requirements':
            offer = (
                g.offer_terms(offer_id, options['mode'], payment=options['payment'])
                if g._live_offer(offer_id)
                else None
            )
            if offer:
                self.offer_material_list(offer)
                return
        if self.offer_readiness_view == 'delay_test':
            self.offer_delay_panel(g.offer_supplier_scenarios(offer_id, **options))
            return
        if self.offer_readiness_view == 'portfolio':
            key = ('offer_portfolio', offer_id, *options.values())
            report = self._planning_preview(
                self._planning_preview_cache(), key, partial(g.offer_portfolio_comparison, offer_id, **options)
            )
            offer = g.offer_terms(offer_id, options['mode'], payment=options['payment'])
            self.offer_portfolio_panel(offer, report)
            return
        plan = g.offer_readiness(offer_id, **options)
        if plan is None:
            self.heading_row(9, localized_text('offer.heading'))
            self.display_caption(0, 47, localized_text('staff.offer_gone'), 16, self.muted_color)
            h.button(0, 471, 440, 40, localized_text('staff.back_offer'), h.back)
            return
        offer = plan['offer']
        if self.offer_readiness_view == 'materials':
            self.offer_readiness_inventory(offer, plan['inventory_plan'])
            return
        self.heading_row(9, localized_text('offer.heading'))
        if g.jobs or g.completed:
            h.button(297, 2, 143, 30, 'Yard impact', partial(self.open_offer_portfolio, offer_id), 'selected')
        self.project_name(31, offer['name'], 22)
        risk = plan['readiness_risk']
        color = (
            self.positive_color
            if risk == 'ready'
            else self.coral
            if risk in ('late', 'blocked')
            else self.warning_color
        )
        status = {
            'ready': localized_text('offer.ready'),
            'warning': localized_text('offer.warning'),
            'late': localized_text('offer.late'),
            'blocked': localized_text('offer.blocked'),
        }[risk]
        h.rect(0, 68, 440, 117, self.background_color)
        h.rect(0, 68, 3, 117, color)
        self.display_caption(10, 78, localized_text('offer.estimated'), 13, self.muted_color)
        self.display_caption(228, 78, localized_text('offer.due'), 13, self.muted_color)
        days = plan['delivery_day']
        if days is None:
            forecast = localized_text('offer.no_date')
        else:
            forecast = f'Day {days}'
        self.display_caption(10, 100, forecast, 18, color, True)
        self.display_caption(
            228, 100, localized_text('offer.day').format(day=offer['due']), 18, self.foreground_color, True
        )
        h.fit_label(10, 128, 208, status, 14, color, True)
        if plan['profit'] is not None:
            profit = f'Direct margin {self.format_euros(plan["profit"])}'
            h.fit_label(228, 128, 202, profit, 14, self.positive_color if plan['profit'] >= 0 else self.coral, True)
        slack = plan['slack']
        if risk == 'blocked' and plan['warnings']:
            note = plan['warnings'][0]
        elif slack is not None and slack < 0:
            note = localized_text('offer.overdue').format(days=-slack)
        elif plan['warnings']:
            note = plan['warnings'][0]
        elif slack is not None:
            note = localized_text('offer.slack').format(days=slack)
        else:
            note = ''
        h.label(10, 151, note, 13, self.muted_color, wrap=421)

        self.heading_row(197, localized_text('offer.locations'))
        hours = localized_text('offer.crane').format(hours=plan['crane_hours'])
        h.fit_label(259, 196, 181, hours, 13, self.muted_color)
        for pos, (site, bay) in enumerate(plan['locations']):
            name = self.OFFER_CAPACITY_LABELS[site]
            caption = (
                localized_text('offer.site_unavailable').format(site=name)
                if bay is None
                else localized_text('offer.site_available').format(site=name, bay=bay + 1)
            )
            h.fit_label(
                pos * 224, 214, 212, caption, 14, self.warning_color if bay is None else self.foreground_color, True
            )
            if site in plan['profit_per_capacity_day']:
                usage = localized_text('offer.use_measure').format(
                    days=plan['capacity_days'][site], amount=self.format_euros(plan['profit_per_capacity_day'][site])
                )
                h.fit_label(pos * 224, 230, 212, usage, 12, self.muted_color)
        self.schedule_rule(244)

        self.heading_row(256, 'CREW')
        engineers = plan['engineers']
        staff = [(localized_text('offer.engineer'), 1, engineers)]
        staff.extend(
            (PROJECT_SPECIALIST_ROLES[role]['label'], needed, free) for role, (needed, free) in plan['staff'].items()
        )
        crew = plan['crew']
        h.fit_label(0, 278, 218, f'{crew} workers available', 14, self.foreground_color if crew else self.warning_color)
        self.offer_specialists_button(offer, 250)
        for index, (name, required, free) in enumerate(staff):
            caption = localized_text('offer.staff_count').format(role=name, free=free, need=required)
            h.fit_label(
                (index % 2) * 224,
                304 + (index // 2) * 22,
                215,
                caption,
                14,
                self.foreground_color if free >= required else self.warning_color,
            )
        if plan['trial_gap']:
            h.fit_label(0, 350, 440, plan['trial_gap'], 13, self.warning_color)
        self.schedule_rule(374)

        orders = sum(bool(item['order']) for item in plan['inventory_plan'].values())
        incoming = sum(bool(item['incoming']) for item in plan['inventory_plan'].values())
        self.heading_row(385, localized_text('offer.materials'))
        note = (
            f'{orders} to order · {incoming} incoming' if orders or incoming else localized_text('offer.material_ready')
        )
        h.fit_label(0, 412, 211, note, 13, self.warning_color if orders or incoming else self.positive_color, True)
        h.button(219, 397, 106, 35, 'Stock ›', partial(h.open, 'contracts', offer_readiness_view='materials'))
        h.button(333, 397, 107, 35, 'Delay test ›', partial(h.open, 'contracts', offer_readiness_view='delay_test'))
        if orders or incoming:
            field = 'order' if orders else 'incoming'
            affected = [(key, item[field]) for key, item in plan['inventory_plan'].items() if item[field]]
            preview = ' · '.join(
                localized_text('offer.material_item').format(
                    name=RESOURCE_INFO[key]['label'],
                    amount=self.numeric_text(quantity),
                    unit=RESOURCE_INFO[key]['unit'],
                )
                for key, quantity in affected[:2]
            )
            h.fit_label(0, 436, 440, preview, 13, self.muted_color)
        buying = plan['buying_cost']
        cash = g.cash + g.billing_terms(offer)['advance'] - buying
        note = f'Stock estimate {self.format_euros(buying)} · Cash if ordered after signing {self.format_euros(cash)}'
        h.fit_label(0, 453, 440, note, 12, self.coral if cash < 0 else self.muted_color, minimum=11)
        h.button(0, 471, 207, 40, localized_text('staff.back_offer'), h.back)
        self.recruitment_button(offer, plan['locations'][0][1])

    def offer_portfolio_panel(self, offer, report):
        h = self.h
        self.heading_row(7, 'YARD IMPACT')
        h.button(0, 471, 207, 40, 'Back', h.back)
        if offer is None or report is None:
            h.label(0, 57, localized_text('staff.offer_gone'), 15, self.muted_color, wrap=435)
            return
        h.button(296, 2, 144, 29, 'Browse offers', partial(self.open_offer_details, offer['id']))
        self.project_name(30, offer['name'], 22)
        if report['blocker']:
            h.label(0, 71, report['blocker'], 16, self.warning_color, wrap=435)
            return

        candidate = report['candidate']
        estimate = candidate['delivery']
        due = candidate['due']
        date = f'New delivery · Day {estimate}' if estimate is not None else 'No date in forecast'
        h.fit_label(
            0,
            61,
            171,
            date,
            14,
            self.warning_color if estimate is None or estimate > due else self.muted_color,
            minimum=10,
        )
        h.fit_label(181, 61, 122, f'Due day {due}', 14, self.foreground_color, True, minimum=10)
        h.fit_label(
            313,
            62,
            127,
            f'Advance {self.format_euros(candidate["advance"])}',
            13,
            self.positive_color,
            True,
            minimum=10,
        )
        rows = report['rows']
        crossed = sum(
            row['before'] is not None and row['after'] is not None and row['before'] <= row['due'] < row['after']
            for row in rows
        )
        lost = sum(row['before'] is not None and row['after'] is None for row in rows)
        delayed = sum(
            row['before'] is not None and row['after'] is not None and row['after'] > row['before'] for row in rows
        )
        without_dates = sum(row['after'] is None for row in rows)
        left, right = report['baseline'], report['accepted']
        if crossed:
            summary = (
                'One more delivery is projected late.'
                if crossed == 1
                else f'{crossed} more deliveries are projected late.'
            )
        elif lost:
            summary = (
                'Signing removes one delivery estimate.' if lost == 1 else f'Signing removes {lost} delivery estimates.'
            )
        elif delayed:
            summary = (
                'One existing delivery moves later.' if delayed == 1 else f'{delayed} existing deliveries move later.'
            )
        elif right['cash']['minimum'] < 0:
            summary = 'Projected cash falls below zero.'
        elif without_dates:
            summary = 'Some existing deliveries still need a date.'
        elif rows:
            summary = 'Existing deliveries keep their dates or move earlier.'
        else:
            summary = 'This would be the only open project.'
        h.fit_label(
            0,
            82,
            440,
            summary,
            15,
            self.warning_color if crossed or lost or delayed or right['cash']['minimum'] < 0 else self.foreground_color,
            True,
        )

        h.fit_label(173, 109, 125, 'Keep plan', 14, self.muted_color, True)
        h.fit_label(309, 109, 131, 'Sign offer', 14, self.accent_color, True)
        low_color = (
            self.coral
            if right['cash']['minimum'] < 0
            else (self.warning_color if right['cash']['minimum'] < left['cash']['minimum'] else self.foreground_color)
        )
        for y, key, title, color in (
            (131, 'opening', 'Cash today', self.foreground_color),
            (156, 'minimum', 'Lowest cash', low_color),
        ):
            h.rect(0, y - 2, 440, 23, self.background_color)
            self.offer_impact_cells(
                y, title, self.format_euros(left['cash'][key]), self.format_euros(right['cash'][key]), color
            )
        cash_days = [branch['cash']['last_day'] for branch in (left, right)]
        coverage = (
            f'Cash through day {cash_days[0]}'
            if cash_days[0] == cash_days[1]
            else f'Cash ends day {cash_days[0]} / day {cash_days[1]}'
        )
        keep_end, sign_end = left['mode_end'], right['mode_end']
        if keep_end and sign_end and keep_end['day'] == sign_end['day']:
            timing = f'Timed game ends on day {keep_end["day"]}'
        elif keep_end or sign_end:
            keep_day = f'day {keep_end["day"]}' if keep_end else '—'
            sign_day = f'day {sign_end["day"]}' if sign_end else '—'
            timing = f'Timed game ends · Keep {keep_day} / Sign {sign_day}'
        else:
            timing = f'Delivery forecast through day {report["through_day"]}'
        h.fit_label(0, 180, 440, f'{coverage} · {timing}', 12, self.muted_color)

        self.offer_impact_projects(rows)
        self.offer_impact_resources(candidate, rows, left.get('next_shift'), right.get('next_shift'))
        staffing = (
            'Uses your Auto-crew rules.'
            if report['staffing'] == 'standing_automation'
            else 'Uses spare staff for the new job.'
        )
        h.fit_label(
            0, 434, 440, f'{staffing} Uses booked supplies and routine checks.', 12, self.muted_color, minimum=10
        )
        h.fit_label(
            0,
            452,
            440,
            'Weather follows the forecast. Unexpected events can change these estimates.',
            12,
            self.muted_color,
            minimum=10,
        )
        _, start_bay = self.offer_start_location(offer)
        self.recruitment_button(offer, start_bay)

    def offer_impact_cells(self, y, label, before, after, color):
        h = self.h
        h.fit_label(6, y, 161, label, 13, self.muted_color, True, minimum=11)
        h.fit_label(173, y, 125, before, 14, self.foreground_color)
        h.fit_label(309, y, 129, after, 14, color, True)

    def offer_impact_projects(self, rows):
        h = self.h
        self.schedule_rule(200)
        self.heading_row(207, 'EXISTING PROJECTS')
        if not rows:
            h.fit_label(0, 233, 440, 'No open projects to reschedule.', 13, self.muted_color)
            return
        for x, title, width in ((0, 'Project', 179), (185, 'Due', 58), (248, 'Keep plan', 91), (346, 'Sign offer', 94)):
            h.fit_label(x, 227, width, title, 12, self.muted_color, True)
        rows = sorted(
            rows,
            key=lambda row: (
                row['before'] is None or (row['after'] is not None and row['after'] <= row['before']),
                row['after'] is not None and row['after'] <= row['due'],
                row['due'],
                row['id'],
            ),
        )
        first = self.draw_pagination('offer_portfolio', len(rows), 3, y=313) if len(rows) > 3 else 0
        for index, row in enumerate(rows[first : first + 3]):
            y = 249 + index * 21
            before, after, due = row['before'], row['after'], row['due']
            color = (
                self.coral
                if after is not None and after > due
                else self.warning_color
                if after is None or (before is not None and after > before)
                else self.foreground_color
            )
            h.fit_label(0, y, 178, row['name'], 13, self.foreground_color)
            h.fit_label(185, y, 57, f'Day {due}', 13, self.muted_color)
            h.fit_label(
                248,
                y,
                92,
                f'Day {before}' if before is not None else 'No date',
                13,
                self.coral if before is not None and before > due else self.foreground_color,
            )
            h.fit_label(346, y, 94, f'Day {after}' if after is not None else 'No date', 13, color, True)

    def offer_impact_resources(self, candidate, rows, left, right):
        h = self.h
        self.schedule_rule(350)
        self.heading_row(356, 'NEXT SHIFT')
        if left and right:
            a, b = left['resources'], right['resources']
            self.offer_impact_cells(
                376,
                'Free crew / architects',
                f'{a["workers_free"]} / {a["engineers_free"]}',
                f'{b["workers_free"]} / {b["engineers_free"]}',
                self.foreground_color,
            )
            self.offer_impact_cells(
                395,
                'Crane / workshop hours',
                f'{a["crane_hours"]:.1f} / {a["workshop_hours"]:.1f}',
                f'{b["crane_hours"]:.1f} / {b["workshop_hours"]:.1f}',
                self.foreground_color,
            )
        before = left['blockers'] if left else {}
        after = right['blockers'] if right else {}
        affected = next(
            (
                row
                for row in rows
                if row['before'] is not None
                and (row['after'] is None or row['after'] > row['before'])
                and row['id'] in after
                and after[row['id']] != before.get(row['id'])
            ),
            None,
        )
        if affected:
            subject, reason = affected['name'], after[affected['id']]['text']
        else:
            subject = 'New job'
            reason = (
                candidate['blocker']
                if candidate['blocker_kind'] == 'timed_end'
                else (after.get(candidate['id'], {}).get('text') or candidate['blocker'])
            )
        if reason:
            h.fit_label(0, 413, 440, f'{subject} · {reason}', 12, self.warning_color, minimum=10)
        elif not (left and right):
            h.fit_label(0, 380, 440, 'No next shift in the forecast.', 13, self.muted_color)

    def offer_delay_panel(self, scenarios):
        h = self.h
        self.heading_row(9, 'SUPPLIER DELAY TEST')
        h.button(0, 471, 440, 40, 'Back to readiness', h.back, 'primary')
        if not scenarios:
            self.display_caption(0, 66, localized_text('staff.offer_gone'), 16, self.muted_color)
            return
        offer, lot = scenarios['offer'], scenarios['lot']
        base, delayed = scenarios['base'], scenarios['delayed']
        self.project_name(31, offer['name'], 22)
        if base['delivery_day'] is None:
            h.label(0, 77, 'Resolve the project blockers to estimate delivery.', 15, self.warning_color, wrap=435)
            if base['blockers']:
                h.label(0, 116, base['blockers'][0], 14, self.muted_color, wrap=435)
            return
        if lot:
            material = RESOURCE_INFO[lot['key']]['label']
            source = {'shipment': 'On order', 'prepaid': 'Prepaid release', 'purchase': 'Planned order'}[lot['source']]
            summary = f'{source} · {material} · Day {lot["arrival"]} → Day {lot["delayed_arrival"]}'
        else:
            summary = 'Available stock meets this plan. There is no supplier lot to delay.'
        h.label(0, 70, summary, 15, self.muted_color, wrap=435)
        self.schedule_rule(113)
        for x, title in ((158, 'As planned'), (300, f'{SUPPLIER_SCENARIO_DELAY}-day delay')):
            h.fit_label(x, 124, 138, title, 15, self.foreground_color, True)
        for y, title in ((158, 'Delivery'), (199, 'Direct margin'), (240, 'Lowest cash')):
            h.rect(0, y - 4, 440, 36, self.background_color)
            h.fit_label(7, y, 143, title, 14, self.muted_color)
        for x, plan in ((158, base), (300, delayed)):
            day = plan['delivery_day'] if plan else None
            if day is None:
                self.display_caption(x, 158, 'No estimate' if plan else '—', 14, self.muted_color)
                for y in (199, 240):
                    self.display_caption(x, y, '—', 14, self.muted_color)
                continue
            h.fit_label(
                x, 158, 134, f'Day {day}', 16, self.coral if day > offer['due'] else self.foreground_color, True
            )
            for y, key in ((199, 'profit'), (240, 'low_balance')):
                amount = plan[key]
                h.fit_label(
                    x, y, 134, self.format_euros(amount), 16, self.coral if amount < 0 else self.foreground_color, True
                )
            h.fit_label(x, 258, 134, f'Day {plan["low_day"]}', 12, self.muted_color)
        if delayed and delayed['delivery_day'] is None and delayed['blockers']:
            h.label(0, 291, delayed['blockers'][0], 13, self.warning_color, wrap=435)
        elif delayed and delayed['delivery_day'] == base['delivery_day']:
            self.display_caption(0, 291, 'Same delivery date in both plans.', 13, self.muted_color)
        h.label(
            0,
            337,
            f"Cash through day {scenarios['cash_through']}. Includes today's advance and orders, "
            'running costs, fees and scheduled payments.',
            13,
            self.muted_color,
            wrap=435,
        )
        h.label(
            0,
            387,
            'Estimates assume staff are assigned, other arrivals stay on plan, and new invoices '
            'are paid on time. Future orders and unbilled receipts for other projects are outside the forecast.',
            13,
            self.muted_color,
            wrap=435,
        )

    def offer_readiness_inventory(self, offer, materials):
        h = self.h
        self.heading_row(9, localized_text('offer.materials'))
        self.project_name(31, offer['name'], 22)
        for x, width, key in (
            (0, 213, 'offer.material_name'),
            (221, 54, 'offer.material_stock'),
            (281, 86, 'offer.material_incoming'),
            (373, 67, 'offer.material_order'),
        ):
            h.fit_label(x, 70, width, localized_text(key), 13, self.muted_color, True, minimum=10)
        step = min(28.0, 333.0 / max(1, len(materials)))
        rows = sorted(materials.items(), key=lambda item: (not item[1]['order'], not item[1]['incoming'], item[0]))
        for index, (key, row) in enumerate(rows):
            y = 96 + index * step
            name, unit = RESOURCE_INFO[key]['label'], RESOURCE_INFO[key]['unit']
            if index % 2 == 0:
                h.rect(0, y - 2, 440, step - 2, self.background_color)
            h.fit_label(5, y, 209, f'{name} ({unit})', 14, self.foreground_color)
            self.display_caption(221, y, self.numeric_text(row['stock']), 14, self.muted_color)
            eta = self.numeric_text(row['incoming'])
            if row['arrival'] is not None:
                eta = localized_text('offer.material_eta').format(quantity=eta, day=row['arrival'])
            h.fit_label(281, y, 87, eta, 14, self.warning_color if row['incoming'] else self.muted_color)
            self.display_caption(
                373,
                y,
                self.numeric_text(row['order']),
                14,
                self.warning_color if row['order'] else self.muted_color,
                True,
            )
        h.label(0, 433, localized_text('offer.stock_note'), 13, self.muted_color, wrap=438)
        h.button(0, 471, 440, 40, localized_text('offer.summary_back'), h.back, 'primary')

    def offer_specialists_button(self, offer, y, *, x=222, width=218, height=26):
        g, h = self.g, self.h
        if not g.PROJECT_SPECIALTIES_ENABLED or not g._project_specialist_phases(offer):
            return
        shortages = g.offer_specialty_shortages(offer)
        button = h.button(
            x,
            y,
            width,
            height,
            localized_text('staff.offer_button'),
            partial(h.open, 'contracts', offer_specialty_id=offer['id']),
            'gold' if shortages else 'normal',
        )
        if shortages:
            missing = ', '.join(
                f'{count} × {PROJECT_SPECIALIST_ROLES[role]["label"]}' for role, count in shortages.items()
            )
            h.explain_button(button, localized_text('staff.offer_shortages').format(roles=missing))

    def offer_specialists_panel(self, offer_id):
        g, h = self.g, self.h
        offer = g._live_offer(offer_id)
        heading = localized_text('staff.offer_title')
        self.heading_row(9, heading)
        h.button(0, 467, 440, 39, localized_text('staff.back_offer'), h.back, 'primary')
        if not offer:
            h.label(0, 52, localized_text('staff.offer_gone'), 16, self.muted_color, wrap=438)
            return
        self.project_name(36, offer['name'], 22)
        h.label(0, 73, localized_text('staff.offer_help'), 14, self.muted_color, wrap=436)
        phase_names = (
            localized_text('menus.project_summary.tab_titles.1'),
            localized_text('menus.project_summary.tab_titles.2'),
            localized_text('menus.project_summary.tab_titles.3'),
            localized_text('menus.project_summary.tab_titles.4'),
        )
        phases = g._project_specialist_phases(offer)
        order = ('industrial_design', 'interior', 'mechanical')
        rows = [
            (role, [(phase_names[phase], needs[role]) for phase, needs in phases.items() if role in needs])
            for role in order
        ]
        for index, (role, requirements) in enumerate((role, counts) for role, counts in rows if counts):
            y = 124 + index * 91
            spec = PROJECT_SPECIALIST_ROLES[role]
            free = g.free_project_specialists(role)
            selected = partial(self.open_project_specialists, None, role, offer_id=offer_id)
            h.rect(0, y, 440, 81, self.background_color)
            h.button(4, y + 5, 76, 71, '', selected, 'nav')
            h.art(5, y + 6, 74, 69, *self.PROJECT_SPECIALIST_ART[role])
            h.fit_label(89, y + 6, 208, spec['label'], 17, self.foreground_color, True)
            counts = '  ·  '.join(
                localized_text('staff.phase_count').format(phase=phase, count=count) for phase, count in requirements
            )
            phases_label = h.fit_label(89, y + 55, 344, counts, 13, self.muted_color)
            missing = max(count for _, count in requirements) - free
            availability = localized_text('staff.free').format(count=free)
            h.fit_label(89, y + 32, 205, availability, 13, self.warning_color if missing > 0 else self.positive_color)
            button = h.button(
                305, y + 5, 129, 35, localized_text('staff.open_role'), selected, 'gold' if missing > 0 else 'normal'
            )
            if phases_label.node().getText() != counts:
                h.explain_button(button, counts)

    def market_calendar_panel(self):
        g, h = self.g, self.h
        season = g.seasonal_market()
        self.heading_row(0, localized_text('market.title'))
        self.display_caption(0, 29, season['label'], 25, self.foreground_color, True)
        self.display_caption(
            0,
            64,
            localized_text('market.leisure').format(factor=self.numeric_text(season['leisure_weight'], 2)),
            15,
            self.muted_color,
        )
        self.display_caption(
            0, 88, localized_text('market.maintenance').format(days=season['refit_interval']), 15, self.muted_color
        )
        self.display_caption(
            0, 111, localized_text('market.change_day').format(day=season['until'] + 1), 13, self.muted_color
        )
        self.schedule_rule(137)
        self.heading_row(150, localized_text('market.tender.title'))
        for index, row in enumerate(g.tender_schedule()):
            y = 181 + index * 119
            h.rect(0, y, 440, 107, self.background_color)
            self.display_caption(10, y + 7, row['label'], 17, self.foreground_color, True)
            self.display_caption(
                10,
                y + 35,
                localized_text('market.tender.round').format(day=row['next_day'], score=row['reputation']),
                13,
                self.muted_color,
            )
            active = row['offer']
            if active:
                caption = localized_text('market.tender.active').format(day=active['expires'], name=active['name'])
                h.fit_label(10, y + 72, 302, caption, 13, self.muted_color, True)
                h.button(
                    319,
                    y + 63,
                    112,
                    32,
                    localized_text('market.tender.open'),
                    partial(self.open_offer_details, active['id']),
                )
            else:
                if g.reputation < row['reputation']:
                    caption = localized_text('market.tender.reputation').format(score=row['reputation'])
                elif row['model'] is None:
                    caption = localized_text('market.tender.capacity')
                else:
                    caption = localized_text('market.tender.model').format(name=BOAT_TYPES[row['model']]['name'])
                h.fit_label(10, y + 70, 419, caption, 14, self.muted_color)
        h.label(0, 419, localized_text('market.tender.guide'), 13, self.muted_color, wrap=434)
        h.button(0, 467, 215, 39, localized_text('market.back'), h.back, 'primary')
        h.button(225, 467, 215, 39, localized_text('focus.open'), self.open_yard_focus)

    def naval_requirement_link(self, boat_type, *, refit=False, catalogue=False):
        reason = self.g.naval_gate(boat_type, refit=refit)
        if not reason:
            return None
        if self.g.naval_focus_blocker(boat_type):
            return localized_text('focus.open'), self.open_yard_focus, reason
        label = localized_text('security.catalogue' if catalogue else 'security.short')
        return label, self.open_yard_security, reason

    def open_yard_focus(self):
        self.h.open('contracts', 0, market_focus_open=True, offer_specialty_id=None)

    def yard_focus_panel(self):
        g, h = self.g, self.h
        view = g.yard_focus_view()
        self.heading_row(0, localized_text('focus.heading'))
        self.display_caption(
            0, 27, localized_text('focus.current').format(focus=view['label']), 22, self.foreground_color, True
        )
        reduction = round((1.0 - view['response']) * 100)
        pressure = (
            localized_text('focus.leisure_pressure').format(reduction=self.numeric_text(reduction, 0))
            if reduction > 0
            else localized_text('focus.leisure_pressure_none')
        )
        self.display_caption(0, 61, pressure, 14, self.muted_color)
        if view['next_naval'] is not None:
            self.display_caption(
                0, 84, localized_text('focus.next_naval').format(day=view['next_naval']), 14, self.muted_color
            )
        else:
            self.display_caption(0, 84, localized_text('focus.civil.blocker'), 14, self.muted_color)
        for i, (key, rule) in enumerate(YARD_FOCUS.items()):
            y = 119 + 88 * i
            current = g.yard_focus == key
            h.button(
                0, y, 440, 81, '', self.act(g.set_yard_focus, key), 'selected' if current else 'normal', g._check_open()
            )
            self.display_caption(
                11, y + 8, rule['label'], 18, self.accent_color if current else self.foreground_color, True
            )
            self.display_caption(
                370, y + 12, localized_text('focus.selected') if current else '›', 12, self.accent_color
            )
            h.label(11, y + 35, rule['detail'], 13, self.muted_color, wrap=416)
        h.label(
            0,
            393,
            localized_text('focus.impact').format(days=NAVAL_DEMAND_RECOVERY_DAYS),
            13,
            self.muted_color,
            wrap=435,
        )
        h.button(0, 467, 440, 39, 'Back', h.back, 'primary')

    def choose_offer_terms(self, offer_id, mode):
        choices = self.g.offer_choices(
            offer_id, pack=self.offer_package(offer_id), payment=self.offer_payment_terms(offer_id)
        )
        if not any(row['mode'] == mode and row['available'] for row in choices):
            self.h.notice(localized_text('menus.choose_offer_term.notice.1'), False)
            return
        if mode == 'standard':
            self.offer_schedule_modes.pop(offer_id, None)
        else:
            self.offer_schedule_modes[offer_id] = mode
        self.h.back()

    def offer_negotiation_terms_panel(self, offer_id):
        g, h = self.g, self.h
        payment = self.offer_payment_terms(offer_id)
        choices = g.offer_choices(offer_id, pack=self.offer_package(offer_id), payment=payment)
        if not choices:
            self.project_name(26, localized_text('menus.offer_terms.project_name.1'), 23)
            h.button(0, 82, 205, 38, localized_text('menus.offer_terms.button.1'), h.back)
            return
        original = choices[0]['offer']
        self.project_name(8, original['name'], 22)
        self.display_caption(
            0, 41, f'{original["customer_name"]} · Offer expires on day {original["expires"]}', 13, self.muted_color
        )
        self.heading_row(73, localized_text('menus.offer_terms.heading.1'))
        h.fit_label(0, 93, 440, localized_text('menus.offer_terms.text_line.1'), 14, self.muted_color)
        missing = choices[0]['projection'].get('trial_crew_missing', ())
        if missing:
            roles = ', '.join(TRIAL_CREW_ROLES[role]['label'] for role in missing)
            text = localized_text('trial_ui.offer_forecast').format(roles=roles)
            h.fit_label(0, 109, 440, text, 12, self.warning_color, minimum=10)
        selected = self.offer_schedule_modes.get(offer_id, 'standard')
        names = {
            'standard': localized_text('menus.offer_terms.names.standard.1'),
            'rush': localized_text('menus.offer_terms.names.rush.1'),
            'extended': localized_text('menus.offer_terms.names.extended.1'),
        }
        for i, row in enumerate(choices):
            mode, offer, plan = row['mode'], row['offer'], row['projection']
            y = 132 + i * 101
            self.schedule_rule(y - 6)
            h.button(
                0,
                y,
                172,
                32,
                names[mode],
                partial(self.choose_offer_terms, offer_id, mode),
                'selected' if selected == mode else 'normal',
                row['available'],
            )
            self.display_caption(183, y + 8, f'Due day {offer["due"]}', 14, bold_font=True)
            h.label(440, y + 7, self.format_euros(offer['price']), 16, self.foreground_color, True).node().setAlign(
                TextNode.ARight
            )
            if mode == 'rush':
                bonus = self.format_euros(g.rush_bonus(offer, offer['due']))
                detail = f'{OFFER_RUSH_DAYS} days earlier · +{bonus} for on-time delivery.'
            elif mode == 'extended':
                legal_grade = offer['negotiation'].get('legal_grade')
                if legal_grade:
                    detail = localized_text('legal.offer_note').format(
                        days=OFFER_EXTENSION_DAYS,
                        percent=self.numeric_text(g.lawyer_extension_discount(legal_grade) * 100, 2),
                    )
                else:
                    detail = f'{OFFER_EXTENSION_DAYS} extra days · {OFFER_EXTENSION_DISCOUNT * 100:.0f}% off the contract value.'
            else:
                detail = localized_text('menus.offer_terms.detail.1')
            h.label(0, y + 39, detail, 14, self.foreground_color, wrap=438)
            delivery = plan['delivery_day']
            if not row['available']:
                note = localized_text('menus.offer_terms.note.1')
                if plan['blockers']:
                    note += ' ' + plan['blockers'][0]
                elif delivery is not None:
                    note += f' Estimated delivery on day {delivery}.'
                color_value = self.warning_color
            else:
                note = (
                    f'Estimated delivery on day {delivery}.'
                    if delivery is not None
                    else localized_text('menus.offer_terms.note.2')
                )
                color_value = self.muted_color
            h.label(0, y + 61, note, 13, color_value, wrap=438)
        h.label(0, 432, localized_text('menus.offer_terms.label.1'), 13, self.muted_color, wrap=436)
        h.button(0, 467, 210, 38, localized_text('menus.offer_terms.button.2'), h.back)
        h.button(
            224,
            467,
            216,
            38,
            localized_text('menus.offer_terms.button.3'),
            partial(self.toggle_offer_advance_terms, offer_id),
            'selected' if payment == 'high_advance' else 'normal',
        )

    def open_offer_comparison(self, first_entry):
        available_items = [o for o in self.g.ordered_offers() if o['expires'] >= self.g.day]
        current = next((o for o in available_items if o['id'] == first_entry), None)
        if current is None or len(available_items) < 2:
            return
        available_alternatives = [o for o in available_items if o['id'] != first_entry]
        second_entry = next(
            (o for o in available_alternatives if bool(o.get('refit')) != bool(current.get('refit'))),
            available_alternatives[0],
        )
        self.h.open('contracts', offer_comparison_choice=(first_entry, second_entry['id']))

    def change_comparison_offer(self, side_index, current_offer):
        ids = list(self.offer_comparison_choice)
        ids[side_index] = current_offer
        self.offer_comparison_choice = tuple(ids)
        self.h.refresh()

    def compare_offers_panel(self):
        g, h = self.g, self.h
        available_items = [o['id'] for o in g.ordered_offers() if o['expires'] >= g.day]
        if len(available_items) < 2:
            h.label(0, 42, localized_text('menus.compare_offers.label.1'), 18, self.muted_color, wrap=437)
            h.button(0, 120, 214, 37, localized_text('menus.compare_offers.button.1'), h.back, 'primary')
            return
        ids = list(self.offer_comparison_choice)
        has_expired = False
        for side, key in enumerate(ids):
            if key not in available_items or key == ids[1 - side]:
                ids[side] = next(k for k in available_items if k != ids[1 - side])
                has_expired = True
        self.offer_comparison_choice = tuple(ids)
        h.label(0, 6, localized_text('offer.assumptions'), 13, self.muted_color, wrap=439)
        if has_expired:
            self.display_caption(0, 36, localized_text('menus.compare_offers.text_line.1'), 12, self.warning_color)
        h.rect(220, 53, 1, 380, self.line_row)
        for side, key in enumerate(ids):
            option_group = [k for k in available_items if k != ids[1 - side]]
            self.offer_comparison_column(side, key, option_group)
        h.fit_label(0, 443, 440, localized_text('offer.capacity_note'), 11, self.muted_color, minimum=10)

    def offer_comparison_column(self, side_index, item_key, option_group):
        g, h = self.g, self.h
        mode = self.offer_schedule_modes.get(item_key, 'standard')
        data = g.offer_readiness(
            item_key, pack=self.offer_package(item_key), mode=mode, payment=self.offer_payment_terms(item_key)
        )
        offer = data['offer']
        x = side_index * 225
        pos = option_group.index(item_key)
        for dx, direction_arrow, neighboring_entry in ((0, '‹', pos - 1), (183, '›', pos + 1)):
            h.button(
                x + dx,
                53,
                32,
                28,
                direction_arrow,
                partial(self.change_comparison_offer, side_index, option_group[neighboring_entry % len(option_group)]),
                enabled=len(option_group) > 1,
            )
        h.centered(x + 38, 61, 139, f'{"AB"[side_index]} · {pos + 1}/{len(option_group)}', 13, self.muted_color, True)
        h.fit_label(x, 88, 213, BOAT_TYPES[offer['type']]['name'], 16, self.foreground_color, True)
        kind = (
            localized_text('menus.compare_offers.type.1')
            if offer.get('refit')
            else localized_text('menus.compare_offers.type.2')
        )
        kind = {
            'rush': localized_text('compare_offers.type.get.rush.1'),
            'extended': localized_text('compare_offers.type.get.extended.1'),
        }.get(mode, kind)
        # The due day is drawn on its own so that a long kind can never cut off the date.
        due = h.label(x + 214, 111, localized_text('project.due').format(day=offer['due']), 13, self.muted_color, True)
        due.node().setAlign(TextNode.ARight)
        due_width = _button_text_width(h.fonts[1], due.node().getText()) * 13
        h.fit_label(x, 111, 206 - due_width, kind, 13, self.muted_color, True)
        self.display_caption(x, 135, localized_text('menus.compare_offers.text_line.2'), 13, self.muted_color)
        profit = data['profit']
        profit_color = self.muted_color if profit is None else self.positive_color if profit >= 0 else self.coral
        h.fit_label(x, 151, 213, '—' if profit is None else self.format_euros(profit), 21, profit_color, True)
        delivery = (
            localized_text('offer.no_delivery')
            if data['delivery_day'] is None
            else localized_text('offer.delivery').format(
                date=localized_text('offer.day').format(day=data['delivery_day'])
            )
        )
        h.fit_label(x, 183, 213, delivery, 14, self.foreground_color, True)
        risk = 'blocked' if data['readiness_risk'] == 'blocked' else data['risk']
        risk_labels = {
            'low': localized_text('menus.compare_offers.risks.low.1'),
            'medium': localized_text('menus.compare_offers.risks.medium.1'),
            'high': localized_text('menus.compare_offers.risks.high.1'),
            'blocked': localized_text('menus.compare_offers.risks.blocked.1'),
        }
        risk_color = {
            'low': self.positive_color,
            'medium': self.warning_color,
            'high': self.coral,
            'blocked': self.coral,
        }[risk]
        self.display_caption(x, 203, localized_text('offer.risk').format(risk=risk_labels[risk]), 13, risk_color)
        slack = data['slack']
        if slack is not None:
            timing = (
                localized_text('offer.buffer_days').format(days=slack)
                if slack > 0
                else localized_text('offer.late_days').format(days=-slack)
                if slack < 0
                else localized_text('menus.compare_offers.deadline.1')
            )
            self.display_caption(x, 220, timing, 12, risk_color)
        self.display_caption(x, 245, localized_text('offer.capacity'), 12, self.muted_color, True)
        if not data['capacity_days']:
            self.display_caption(x, 270, localized_text('offer.capacity_pending'), 13, self.warning_color)
        for i, (site, days) in enumerate(data['capacity_days'].items()):
            y = 264 + i * 34
            label = localized_text('offer.usage').format(site=self.OFFER_CAPACITY_LABELS[site], days=days)
            h.fit_label(x, y, 212, label, 14, self.foreground_color, True)
            if site in data['profit_per_capacity_day']:
                rate = localized_text('offer.daily').format(
                    amount=self.format_euros(data['profit_per_capacity_day'][site])
                )
                h.fit_label(x, y + 17, 211, rate, 13, profit_color)
        hours = localized_text('offer.crane').format(hours=data['crane_hours'])
        h.fit_label(x, 337, 214, hours, 14, self.foreground_color, True)
        remaining = [
            f'{RESOURCE_INFO[key]["label"]} · {self.numeric_text(units)} {RESOURCE_INFO[key]["unit"]}'
            for key, units in data['shortages'].items()
        ]
        material = (
            localized_text('offer.material_orders').format(count=len(remaining))
            if remaining
            else localized_text('offer.no_orders')
        )
        h.fit_label(x, 363, 215, material, 13, self.warning_color if remaining else self.positive_color)
        warnings = list(data['warnings'])
        if data['crane_maintenance'] is not None:
            warnings.append(f'Crane maintenance · Day {data["crane_maintenance"]}')
        note = warnings[0] if warnings else localized_text('menus.compare_offers.text_line.6')
        h.fit_label(x, 389, 215, note, 13, self.warning_color if warnings else self.muted_color, minimum=10)
        if len(warnings) > 1:
            h.fit_label(
                x,
                422,
                214,
                localized_text('offer.other_warnings').format(count=len(warnings) - 1),
                11,
                self.warning_color,
            )
        button = h.button(
            x, 465, 215, 25, localized_text('menus.compare_offers.button.2'), partial(self.open_offer_details, item_key)
        )
        if remaining or warnings:
            h.explain_button(button, '\n'.join([material, *remaining, *warnings]))

    def contract_details(self, j):
        g, h = self.g, self.h
        a = g.project_accounts(j)
        inspection_title = (
            localized_text('refit.inspection_handling')
            if 'refit_movement' in j
            else localized_text('outsource.inspect_and_external')
            if 'outsourcing' in a
            else localized_text('menus.contract_details.data.6')
        )
        inspection_cost = a['survey'] + a['rework'] + a.get('outsourcing', 0.0) + a.get('refit_handling', 0.0)
        data = [
            (localized_text('menus.contract_details.data.1'), j['price']),
            (localized_text('menus.contract_details.data.2'), a['received']),
            (localized_text('menus.contract_details.data.3'), a['outstanding']),
            (localized_text('menus.contract_details.data.4'), a['materials']),
            (localized_text('menus.contract_details.data.5'), a['wages']),
            (inspection_title, inspection_cost),
            (localized_text('menus.contract_details.data.7'), a['penalty']),
            (localized_text('menus.contract_details.data.8'), a['expected_profit']),
        ]
        for i, (name, value) in enumerate(data):
            y = 163 + 27 * i
            h.fit_label(0, y, 250, name, 15, self.muted_color)
            amount = (
                self.format_euros(value, 2)
                if value is not None
                else localized_text('menus.contract_details.text_line.1')
            )
            h.fit_label(260, y, 180, amount, 16, self.positive_color if i == 7 else self.foreground_color, i == 7)
        self.schedule_rule(384)
        self.display_caption(0, 396, localized_text('menus.contract_details.text_line.2'), 13, self.muted_color)
        if blocker := g.refit_cancellation_blocker(j):
            h.fit_label(0, 421, 440, blocker, 15, self.warning_color)
            h.button(0, 467, 215, 40, localized_text('menus.contract_details.button.3'), partial(h.focus_job, j['id']))
            h.button(223, 467, 217, 40, localized_text('menus.contract_details.button.4'), None, 'danger', False)
        elif self.cancellation == j['id']:
            charge = self.format_euros(g.cancellation_charge(j), 2)
            h.fit_label(0, 420, 440, f'Confirm cancellation charge of {charge}?', 17, self.coral, True)
            h.button(
                0,
                467,
                212,
                40,
                localized_text('menus.contract_details.button.1'),
                partial(self.select_list_item, 'cancellation', None),
            )
            h.button(
                220,
                467,
                220,
                40,
                localized_text('menus.contract_details.button.2'),
                self.act(g.cancel_job, j['id']),
                'danger',
            )
        else:
            h.button(0, 467, 215, 40, localized_text('menus.contract_details.button.3'), partial(h.focus_job, j['id']))
            h.button(
                223,
                467,
                217,
                40,
                localized_text('menus.contract_details.button.4'),
                partial(self.select_list_item, 'cancellation', j['id']),
                'danger',
            )

    def prepare_configuration(self, j):
        if self.project_configuration != j['id']:
            self.project_configuration = j['id']
            self.configured_terms = self.offer_package(j['id']) or self.g.engineering_view(j)['pack']

    def choose_battery(self, pack):
        if self.g._live_offer(self.project_configuration) is not None:
            self.battery_offer[self.project_configuration] = pack
        self.select_list_item('configured_terms', pack)

    def battery_buttons(self, y):
        for i, (k, d) in enumerate(MARINE_BATTERY_PACKS.items()):
            self.h.button(
                i * 149,
                y,
                142,
                32,
                d['label'],
                partial(self.choose_battery, k),
                'selected' if k == self.configured_terms else 'normal',
            )

    def engine_description(self, profile_data):
        if profile_data['drive'] is None:
            return profile_data['drive_label']
        display_caption = f'{profile_data["drive_quantity"]} × {profile_data["drive_label"]}'
        if profile_data['drive_rated_kw'] is not None:
            display_caption += f' · Total rated power {profile_data["drive_rated_kw"]} kW'
        return display_caption

    def offer_card(self, o):
        g, h = self.g, self.h
        self.prepare_configuration(o)
        d = g.engineering_view(o, self.configured_terms)
        electric_drive = o['type'] == 'electric'
        self.project_name(46, o['name'], 22)
        summary = REFIT_PROFILES[o['type']]['work'] if o.get('refit') else d['brief']
        self.h.fit_paragraph(0, 79, summary, 14, self.muted_color, wrap=438, max_lines=2)
        self.display_caption(0, 111, self.engine_description(d), 14, self.foreground_color, True)
        if not o.get('refit') and (generator_model := GENERATOR_INSTALLATIONS.get(o['type'])):
            model = GENERATOR_MODELS[generator_model]
            self.display_caption(
                0,
                207,
                f'Onboard power · {RESOURCE_INFO[generator_model]["label"]} · {model["power_kw"]} kW',
                14,
                self.muted_color,
            )
        if electric_drive and o.get('refit'):
            self.heading_row(139, localized_text('menus.offer_sheet.heading.1'))
            self.display_caption(0, 174, f'{d["capacity"]} kWh', 16, self.foreground_color, True)
        elif electric_drive:
            self.heading_row(132, localized_text('menus.offer_sheet.heading.2'))
            self.battery_buttons(158)
            self.display_caption(
                0,
                198,
                f'{d["capacity"]} kWh   ·   {self.numeric_text(d["pack_mass_kg"])} kg   ·   {self.format_euros(d["battery_cost"])}',
                16,
                self.foreground_color,
                True,
            )
            self.display_caption(0, 227, localized_text('menus.offer_sheet.text_line.1'), 14, self.muted_color)
        elif d['drive'] is None:
            self.heading_row(139, localized_text('menus.offer_sheet.heading.3'))
            speed_kind = localized_text('boat.home.speed') if d['towed'] else 'Cruise speed'
            self.display_caption(
                0,
                174,
                f'{self.numeric_text(d["mass_kg"])} kg   ·   {speed_kind} {self.numeric_text(d["cruise_kn"], 1)} kn',
                16,
                self.muted_color,
            )
            hint = localized_text('boat.crew_target').format(workers=self.g.hull_crew_limit(o['type']))
            self.display_caption(0, 204, hint, 14, self.muted_color)
        else:
            self.heading_row(139, localized_text('menus.offer_sheet.heading.3'))
            self.display_caption(
                0,
                174,
                f'{self.numeric_text(d["mass_kg"])} kg   ·   {self.numeric_text(d["power_kw"])} kW   ·   Cruise speed {self.numeric_text(d["cruise_kn"])} kn',
                16,
                self.muted_color,
            )
        if options := g.project_insurance_options(o):
            # Short plan names keep both premiums visible on one line.
            quotes = ' · '.join(
                f'{localized_text("insurance.short." + row["plan"])} {self.format_euros(row["premium"])}'
                for row in options
            )
            h.fit_label(
                0,
                245,
                440,
                localized_text('offer.insurance_estimates').format(quotes=quotes),
                13,
                self.muted_color,
                minimum=11,
            )
        self.yard_objectives_panel(d, 270)
        refit = o.get('refit', False)
        note = g.capacity_reason(o['type'], refit=refit) or (
            localized_text('menus.offer_sheet.note.1') if refit else localized_text('menus.offer_sheet.note.2')
        )
        if o.get('refit_site') and g.hull_fits(o['type'], refit=True):
            route = {
                'dock': localized_text('refit.route_dock'),
                'slipway': localized_text('refit.route_slipway'),
                'drydock': localized_text('refit.route_drydock'),
            }[o['refit_site']]
            note = localized_text('refit.timeline').format(route=route)
        h.label(
            0,
            418,
            note,
            14,
            self.warning_color if not g.hull_fits(o['type'], refit=refit) else self.muted_color,
            wrap=437,
        )
        _, start_bay = self.offer_start_location(o)
        h.button(
            0,
            471,
            207,
            40,
            localized_text('menus.offer_sheet.button.1'),
            partial(self.select_list_item, 'show_specs', None),
        )
        self.recruitment_button(o, start_bay)

    def customer_pool(self):
        g, h = self.g, self.h
        m = g.market_outlook()
        h.art(0, 0, 115, 83, 'sketch', 'loyalty')
        self.display_caption(128, 0, localized_text('menus.customers.text_line.1'), 13, self.muted_color, True)
        self.display_caption(128, 25, f'Demand {self.numeric_text(m["score"], 0)}/100', 22, bold_font=True)
        if g.admin_employed('marketing') or any(offer.get('marketing_lead') for offer in g.offers):
            caption = localized_text('admin_commercial.marketing.capacity').format(capacity=m['capacity'])
            self.display_caption(128, 57, caption, 14, self.muted_color)
        else:
            self.display_caption(128, 57, f'Up to {m["capacity"]} open offers', 14, self.muted_color)
        h.bar(0, 96, 440, 7, m['score'] / 100, self.accent_color)
        self.display_caption(0, 119, f'New offers every {m["interval"]} days', 16, bold_font=True)
        h.label(0, 153, localized_text('menus.customers.label.1'), 15, self.muted_color, wrap=433)
        self.schedule_rule(212)
        average_value = m['average_satisfaction']
        self.heading_row(233, localized_text('menus.customers.heading.1'))
        self.display_caption(
            0,
            262,
            'No reviews yet'
            if average_value is None
            else f'Average satisfaction {self.numeric_text(average_value, 0)}/100',
            20,
            bold_font=True,
        )
        reviewed_checks = [j for j in reversed(g.completed) if j.get('satisfaction') is not None]
        start = (
            self.draw_pagination('customer_ratings', len(reviewed_checks), 3, y=411) if len(reviewed_checks) > 3 else 0
        )
        for i, j in enumerate(reviewed_checks[start : start + 3]):
            y = 303 + i * 32
            self.display_caption(
                0, y, j.get('customer_name', localized_text('menus.customers.text_line.get.1')), 14, self.muted_color
            )
            self.display_caption(
                234,
                y,
                f'Day {j["delivered_day"]} · {self.numeric_text(j["satisfaction"], 0)}/100',
                14,
                self.positive_color,
                True,
            )
        h.button(
            0,
            467,
            440,
            39,
            localized_text('menus.customers.button.1'),
            partial(self.select_list_item, 'show_customer_data', False),
            'primary',
        )
