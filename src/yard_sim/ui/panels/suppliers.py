"""Suppliers screens and player actions."""

from copy import copy
from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.suppliers import SUPPLIERS, SUPPLY_AGREEMENT_LOT_SIZES, SUPPLY_AGREEMENT_LOTS
from yard_sim.resources import localized_text


class SuppliersMenu:
    def open_supply_agreements(self, key=None):
        material = key if key in SUPPLY_AGREEMENT_LOT_SIZES else self.agreement_material
        self.h.open('inventory', self.SUPPLY_AGREEMENTS_SECTION, agreement_material=material, agreement_project_index=0)

    def choose_agreement_material(self, key):
        self.agreement_material = key
        self.agreement_size_index = 0
        self.agreement_project_index = 0
        self.h.refresh()

    def supply_agreements_panel(self):
        g, h = self.g, self.h
        key = self.agreement_material
        art = ('supply_art', 'agreement')
        preview = h.button(0, 40, 46, 29, '', partial(h.enlarge, *art))
        h.art(1, 41, 44, 27, *art)
        h.explain_button(preview, 'Fixed-price agreements')
        h.fit_label(56, 48, 382, 'FIXED-PRICE SUPPLY', 13, self.foreground_color, True)
        for index, resource in enumerate(SUPPLY_AGREEMENT_LOT_SIZES):
            self.material_choice(
                149 * (index % 3), 74 + 32 * (index // 3), 142, 30, resource, key, self.choose_agreement_material
            )
        self.schedule_rule(203)
        record = g.supply_agreement(key)
        if record and record['remaining']:
            self.active_supply_agreement_panel(key, record)
        else:
            self.supply_agreement_quote_panel(key, record)

    def supply_agreement_quote_panel(self, key, previous):
        g, h = self.g, self.h
        unit = RESOURCE_INFO[key]['unit']
        sizes = SUPPLY_AGREEMENT_LOT_SIZES[key]
        size = sizes[self.agreement_size_index]
        quote = g.supply_agreement_quote(key, size)
        caption = (
            'Previous agreement fully released · Choose a new lot size' if previous else 'Choose a standard lot size'
        )
        h.fit_label(0, 216, 440, caption, 14, self.muted_color)
        for index, quantity in enumerate(sizes):
            h.button(
                224 * index,
                237,
                216,
                30,
                f'{self.numeric_text(quantity)} {unit}',
                partial(self.select_list_item, 'agreement_size_index', index),
                'selected' if size == quantity else 'normal',
            )
        supplier = SUPPLIERS[quote['supplier']]['label']
        h.fit_label(
            0,
            283,
            440,
            f'{supplier} · {SUPPLY_AGREEMENT_LOTS} lots · '
            f'Minimum {self.numeric_text(quote["units"])} {unit} · Ends day {quote["end_day"]}',
            14,
            self.foreground_color,
            True,
        )
        values = (
            ('Equivalent spot today', quote['spot_total'], self.muted_color),
            ('Fixed total paid now', quote['total'], self.foreground_color),
            ('Cash after signing', quote['cash_after'], self.coral if quote['cash_after'] < 0 else self.positive_color),
        )
        for index, (label, amount, color) in enumerate(values):
            y = 308 + 23 * index
            h.fit_label(0, y, 224, label, 14, color)
            h.fit_label(235, y, 205, self.format_euros(amount, 2), 15, color, True)
        unit_price = self.format_euros(quote['unit_price'], 2)
        h.fit_label(
            0, 381, 440, f'Fixed price {unit_price} / {unit} · About 2% lock premium', 14, self.muted_color, minimum=10
        )
        arrival = quote['arrival']
        h.fit_label(
            0, 410, 440, f'Standard arrival on day {arrival} if released today.', 14, self.muted_color, minimum=10
        )
        deadline_reason = quote['deadline_reason']
        h.fit_label(
            0,
            437,
            440,
            deadline_reason or 'Unused prepaid units ship automatically on the end date.',
            14,
            self.warning_color if deadline_reason else self.muted_color,
            minimum=10,
        )
        sign = h.button(
            0,
            472,
            440,
            38,
            'Sign and prepay',
            self.act(g.sign_supply_agreement, key, size, quote['day'], quote['supplier'], quote['total']),
            'primary',
            g._check_open() and not deadline_reason and quote['cash_after'] >= 0,
        )
        if deadline_reason:
            h.explain_button(sign, deadline_reason)
        elif quote['cash_after'] < 0:
            h.explain_button(sign, 'Available cash cannot cover the minimum commitment.')

    def active_supply_agreement_panel(self, key, record):
        g, h = self.g, self.h
        unit = RESOURCE_INFO[key]['unit']
        size = min(record['lot_size'], record['remaining'])
        supplier = SUPPLIERS[record['supplier']]['label']
        h.fit_label(
            0,
            217,
            440,
            f'{supplier} · Signed day {record["signed_day"]} · Ends day {record["end_day"]}',
            14,
            self.foreground_color,
            True,
        )
        paid = self.format_euros(record['paid'], 2)
        h.fit_label(
            0,
            243,
            440,
            f'Paid {paid} · {self.numeric_text(record["remaining"])} / '
            f'{self.numeric_text(record["units"])} {unit} left',
            15,
            self.foreground_color,
            True,
        )
        fixed = self.format_euros(round(record['unit_price'] * record['lot_size'], 2), 2)
        spot = self.format_euros(record['spot'], 2)
        h.fit_label(0, 269, 440, f'Per standard lot · Fixed {fixed} · Spot today {spot}', 14, self.muted_color)
        on_time = g.arrival_within_session(g.day + g.supplier_lead_days(key, size, record['supplier']))
        h.button(
            0,
            296,
            440,
            38,
            f'Release to inventory · {self.numeric_text(size)} {unit}',
            self.act(g.release_supply_agreement, key),
            'primary',
            g._check_open() and on_time,
        )
        if not on_time:
            h.fit_label(0, 335, 440, localized_text('planning.arrival_after_deadline'), 13, self.warning_color)
        jobs = g.supply_agreement_project_options(key)
        if jobs:
            index = min(self.agreement_project_index, len(jobs) - 1)
            job_id, name, quantity = jobs[index]
            h.fit_label(0, 350, 440, f'#{job_id} · {name}', 15, self.foreground_color, True)
            h.button(
                0,
                376,
                56,
                34,
                '‹',
                partial(self.select_list_item, 'agreement_project_index', index - 1),
                enabled=index > 0,
            )
            h.button(
                62,
                376,
                56,
                34,
                '›',
                partial(self.select_list_item, 'agreement_project_index', index + 1),
                enabled=index + 1 < len(jobs),
            )
            on_time = g.arrival_within_session(g.day + g.supplier_lead_days(key, quantity, record['supplier']))
            release = h.button(
                127,
                376,
                313,
                34,
                f'Release to project · {self.numeric_text(quantity)} {unit}',
                self.act(g.release_supply_agreement, key, job_id),
                enabled=g._check_open() and on_time,
            )
            if not on_time:
                h.explain_button(release, localized_text('planning.arrival_after_deadline'))
        else:
            h.fit_label(0, 358, 440, 'No active project currently needs this material.', 14, self.muted_color)
        h.label(
            0,
            438,
            'Standard release is prepaid. Optional rush freight costs extra. '
            'Any unused balance ships to inventory when the agreement ends.',
            14,
            self.muted_color,
            wrap=438,
        )

    @staticmethod
    def supplier_illustration(item_key):
        return {'cheap': 'supplier_economy', 'fast': 'supplier_fast', 'reliable': 'supplier_reliable'}[item_key]

    def _project_supplier_quote(self, job, supplier):
        # A faster spot order can beat a prepaid lot that covers a slower order.
        # Evaluate each alternative using the same planning path as project checkout.
        quote_game = copy(self.g)
        quote_game.supplier = supplier
        missing, covered_day = quote_game.stage_supply(job)
        lots = [quote for _, _, quote in quote_game.material_lot_quotes(missing)]
        return (
            round(sum(lot['total'] for lot in lots), 2),
            max((lot['arrival'] for lot in lots), default=covered_day),
            max((lot.get('latest_arrival', lot['arrival']) for lot in lots), default=covered_day),
        )

    def suppliers_panel(self):
        g, h = self.g, self.h
        if self.supplier_history_pick is not None:
            self.supplier_history_panel(self.supplier_history_pick)
            return
        project_id = self.supplier_project_id
        job = g._job(project_id) if project_id is not None else None
        if project_id is not None and (not job or job['status'] != 'active'):
            self.heading_row(53, 'PROJECT SUPPLIES')
            self.display_caption(0, 94, 'This project no longer needs materials.', 18)
            h.button(0, 467, 216, 39, 'Back', h.back, 'primary')
            return
        key = self.material
        quantity = self.order_quantities[key]
        item = RESOURCE_INFO[key]
        self.heading_row(49, 'PROJECT SUPPLIER QUOTES' if job else 'SUPPLIER QUOTES')
        title = (
            f'#{project_id} · {job["name"]}'
            if job
            else f'{item["label"]} · {self.numeric_text(quantity)} {item["unit"]}'
        )
        h.fit_label(0, 74, 440, title, 21, self.foreground_color, True)
        h.fit_label(0, 102, 440, 'Choosing a supplier changes the default for future orders.', 14, self.muted_color)
        for index, (supplier, profile) in enumerate(SUPPLIERS.items()):
            if job:
                total, day, latest = self._project_supplier_quote(job, supplier)
            else:
                quote = g.supplier_quote(key, quantity, supplier)
                total, day = quote['total'], quote['arrival']
                latest = quote.get('latest_arrival', day)
            selected = supplier == g.supplier
            y = 131 + 93 * index
            h.rect(0, y, 440, 84, self.background_color)
            if selected:
                h.rect(0, y, 4, 84, self.accent_color)
            h.art(7, y + 11, 58, 60, 'sketch', self.supplier_illustration(supplier))
            h.fit_label(74, y + 8, 245, profile['label'], 17, self.foreground_color, True)
            eta = f'ETA day {day}' if day else 'Already covered'
            if latest and latest != day:
                eta += f'–{latest}'
            h.fit_label(74, y + 34, 249, f'{self.format_euros(total, 2)} · {eta}', 14, self.foreground_color, True)
            defect = self.numeric_text(profile['defect_rate'] * 100, 1)
            h.fit_label(
                74, y + 57, 245, f'Defect risk {defect}% · Quality {profile["quality"]}/100', 13, self.muted_color
            )
            if selected:
                h.fit_label(345, y + 16, 86, 'Selected', 14, self.accent_color, True)
            else:
                choose = h.button(
                    326, y + 7, 107, 30, 'Choose', self.act(g.set_supplier, supplier), enabled=g._check_open()
                )
                h.explain_button(choose, f'Use {profile["label"]} for future orders.')
            h.button(326, y + 47, 107, 27, 'History', partial(h.open, 'inventory', 2, supplier_history_pick=supplier))
        note = (
            'Quotes cover the missing lots for this stage.'
            if job
            else 'Quotes include the current price and any volume discount.'
        )
        h.fit_label(0, 421, 440, note, 14, self.muted_color)
        if job:
            h.button(
                0,
                467,
                217,
                39,
                'Review project kit',
                partial(
                    h.open, 'production', 1, current_project=project_id, show_repair_kit=True, returning_to_menu=True
                ),
                'primary',
            )
        else:
            h.button(
                0,
                467,
                217,
                39,
                'Review order',
                partial(self.change_section, 'inventory', 0, returning_to_menu=True),
                'primary',
            )
        h.button(
            226,
            467,
            214,
            39,
            localized_text('menus.suppliers.button.3'),
            partial(h.open, 'upgrade', selected_upgrade='procurement'),
        )

    def supplier_history_panel(self, item_key):
        g, h = self.g, self.h
        report = g.supplier_performance(item_key)
        label = SUPPLIERS[item_key]['label']
        orders = report['orders']
        self.heading_row(49, localized_text('menus.supplier_history.heading.1'))
        self.display_caption(0, 77, label, 24, bold_font=True)
        h.label(0, 113, localized_text('menus.supplier_history.label.1'), 13, self.muted_color, wrap=438)
        if not orders:
            self.display_caption(0, 180, localized_text('menus.supplier_history.text_line.1'), 18, bold_font=True)
            h.label(0, 212, localized_text('menus.supplier_history.label.2'), 14, self.muted_color, wrap=438)
        else:
            for x, caption, number, total in (
                (0, localized_text('menus.supplier_history.1'), report['on_time'], report['completed']),
                (224, localized_text('menus.supplier_history.2'), report['defect_free'], len(orders)),
            ):
                h.rect(x, 146, 216, 62, self.background_color)
                self.display_caption(x + 12, 154, caption, 13, self.muted_color)
                self.display_caption(
                    x + 12, 172, f'{number} / {total}' if total else '—', 20, self.positive_color, True
                )
            for index, row in enumerate(orders):
                y = 221 + index * 47
                material = RESOURCE_INFO[row['key']]
                title = f'{material["label"]} · {self.numeric_text(row["quantity"])} {material["unit"]}'
                tag = (
                    localized_text('menus.supplier_history.tag.1')
                    if 0 < row['completed_day'] <= row['promised_day']
                    else localized_text('menus.supplier_history.tag.2')
                    if not row['completed_day']
                    else localized_text('menus.supplier_history.tag.3')
                )
                tone = (
                    self.positive_color
                    if 0 < row['completed_day'] <= row['promised_day']
                    else self.warning_color
                    if not row['completed_day']
                    else self.coral
                )
                text = h.label(0, y, title, 14, self.foreground_color, True)
                text.setScale(min(14, 302 / max(1, text.node().getWidth())))
                h.label(440, y, tag, 13, tone, True).node().setAlign(TextNode.ARight)
                timing = localized_text('freight.history_dates').format(
                    promised=row['promised_day'], received=row['received_day']
                )
                if row['completed_day'] and row['completed_day'] != row['received_day']:
                    timing += ' · ' + localized_text('freight.complete').format(day=row['completed_day'])
                rejected = self.numeric_text(row['rejected'])
                defect = (
                    localized_text('menus.supplier_history.defect.1')
                    if not row['rejected']
                    else f'Defective {rejected}'
                )
                h.fit_label(0, y + 19, 438, timing + ' · ' + defect, 12, self.muted_color, minimum=10)
                self.schedule_rule(y + 40)
        h.button(0, 467, 216, 39, localized_text('menus.supplier_history.button.1'), h.back, 'primary')

    def compare_shipments(self, shipment_id):
        self.h.open('inventory', 1, show_receipts=False, shipment_pick=shipment_id)

    def expedite_shipment(self, shipment_id):
        ok, message = self.g.expedite_warranty_shipment(shipment_id)
        if ok:
            self.h.back()
        self.h.notice(message, ok)

    def shipment_options_panel(self, shipment_id):
        g, h = self.g, self.h
        options = g.warranty_supply_options(shipment_id)
        if options is None:
            self.display_caption(0, 58, localized_text('menus.shipment_options.text_line.1'), 20, bold_font=True)
            h.label(0, 101, localized_text('menus.shipment_options.label.1'), 15, self.muted_color, wrap=438)
            h.button(0, 466, 211, 40, localized_text('menus.shipment_options.button.1'), h.back, 'primary')
            return

        material = RESOURCE_INFO[options['key']]
        job = g._job(options['job'])
        quantity = self.numeric_text(options['quantity'])
        supplier = SUPPLIERS[options['supplier']]['label']
        self.heading_row(50, localized_text('menus.shipment_options.heading.1'))
        self.project_name(72, material['label'], 23)
        h.label(0, 106, f'{quantity} {material["unit"]} · Supplier {supplier}', 14, self.muted_color, wrap=438)
        h.label(0, 135, job['name'], 15, self.foreground_color, True, wrap=438)

        self._shipment_column(
            0, localized_text('menus.shipment_options.shipment_column.1'), options['wait_day'], 0, options['wait_stage']
        )
        self._shipment_column(
            224,
            localized_text('menus.shipment_options.shipment_column.2'),
            options['priority_day'],
            options['fee'],
            options['priority_stage'],
        )
        h.label(0, 329, localized_text('menus.shipment_options.label.2'), 14, self.muted_color, wrap=436)
        if options['wait_stage'] is None:
            h.label(0, 370, localized_text('menus.shipment_options.label.3'), 13, self.muted_color, wrap=436)
        reason = g.warranty_dispatch_message(options['reason'])
        if reason:
            h.label(0, 410, reason, 14, self.warning_color, wrap=436)
        h.button(0, 466, 216, 40, localized_text('menus.shipment_options.button.2'), h.back, 'primary')
        h.button(
            224,
            466,
            216,
            40,
            localized_text('menus.shipment_options.button.3') + self.format_euros(options['fee'], 2),
            partial(self.expedite_shipment, shipment_id),
            enabled=not reason,
        )

    def _shipment_column(self, x, title, date, fee, stage_date):
        h = self.h
        h.rect(x, 173, 216, 139, self.background_color)
        self.display_caption(x + 10, 184, title, 15, self.foreground_color, True)
        date_node = h.label(x + 10, 215, f'Estimated arrival on day {date}', 17, self.foreground_color, True)
        date_node.setScale(min(17, 196 / max(1, date_node.node().getWidth())))
        price = self.format_euros(fee, 2)
        cost_node = h.label(x + 10, 245, f'Extra charge {price}', 14, self.muted_color)
        cost_node.setScale(min(14, 196 / max(1, cost_node.node().getWidth())))
        ready = (
            f'Stage materials arrive on day {stage_date}'
            if stage_date is not None
            else localized_text('menus.shipment_column.ready.1')
        )
        h.label(x + 10, 276, ready, 13, self.muted_color, wrap=196)

    def shipment_tracking_panel(self):
        g, h = self.g, self.h
        h.button(
            0,
            45,
            216,
            31,
            localized_text('menus.transit.button.1'),
            partial(self.select_list_item, 'show_receipts', False),
            'normal' if self.show_receipts else 'selected',
        )
        h.button(
            224,
            45,
            216,
            31,
            localized_text('menus.transit.button.2'),
            partial(self.select_list_item, 'show_receipts', True),
            'selected' if self.show_receipts else 'normal',
        )
        if self.show_receipts:
            rows = list(reversed(g.supply_receipts))
            if not rows:
                self.display_caption(0, 111, localized_text('menus.transit.text_line.1'), 17, self.muted_color)
                return
            inc = self.draw_pagination('stock_receipts', len(rows), 4)
            for i, row in enumerate(rows[inc : inc + 4]):
                y = 95 + 88 * i
                h.art(0, y, 64, 56, 'material', row['key'])
                self.display_caption(76, y, RESOURCE_INFO[row['key']]['label'], 17, bold_font=True)
                self.display_caption(
                    76,
                    y + 25,
                    f'Day {row["day"]} · Accepted {row["accepted"]} · Rejected {row["rejected"]}',
                    14,
                    self.coral if row['rejected'] else self.muted_color,
                )
                self.display_caption(76, y + 49, f'Batch quality {row["quality"]:.0f}/100', 13, self.muted_color)
                self.schedule_rule(y + 75)
            return
        in_transit_lots = sorted(g.shipments, key=lambda s: (s['arrival'], s['id']))
        if not in_transit_lots:
            self.display_caption(0, 106, localized_text('menus.transit.text_line.2'), 22, bold_font=True)
            self.draw_paragraph(
                0, 146, [localized_text('menus.transit.paragraph.1'), localized_text('menus.transit.paragraph.2')]
            )
            return
        start = self.draw_pagination('shipments', len(in_transit_lots), 4)
        for i, shipment in enumerate(in_transit_lots[start : start + 4]):
            y = 96 + 89 * i
            m = RESOURCE_INFO[shipment['key']]
            self.h.art(0, y, 62, 54, 'material', shipment['key'])
            h.fit_label(72, y, 190, m['label'], 19, self.foreground_color, True)
            promised = shipment.get('promised_day')
            estimate = localized_text('freight.eta').format(day=shipment['arrival'])
            color = self.coral if promised and shipment['arrival'] > promised else self.warning_color
            date = h.fit_label(440, y + 2, 170, estimate, 14, color, True, minimum=10)
            date.node().setAlign(TextNode.ARight)
            units = f'{self.numeric_text(shipment["quantity"])} {m["unit"]}'
            amount = units if shipment['replacement'] else units + '   ·   ' + self.format_euros(shipment['cost'], 2)
            h.fit_label(72, y + 30, 190 if promised else 360, amount, 15, self.muted_color)
            if promised:
                original = localized_text('freight.promise').format(day=promised)
                caption = h.fit_label(440, y + 29, 170, original, 13, self.muted_color)
                caption.node().setAlign(TextNode.ARight)
            origin = SUPPLIERS.get(shipment.get('supplier'), {}).get(
                'label', localized_text('menus.transit.origin.get.1')
            )
            selected_mode = (
                localized_text('menus.transit.mode.1')
                if shipment.get('expedited')
                else (localized_text('menus.transit.mode.2') if shipment['replacement'] else '')
            )
            assigned_job = g._job(shipment.get('job_id'))
            destination = (
                f' · {self.worksite_label(assigned_job)}'
                if assigned_job
                else localized_text('menus.transit.destination.1')
            )
            can_open = assigned_job and shipment['replacement'] and not shipment.get('expedited')
            screen_caption = h.label(72, y + 51, origin + selected_mode + destination, 12, self.warning_color)
            width = 243 if can_open else 362
            screen_caption.setScale(min(12, width / max(1, screen_caption.node().getWidth())))
            if can_open:
                h.button(
                    324,
                    y + 40,
                    116,
                    29,
                    localized_text('menus.transit.button.3'),
                    partial(self.compare_shipments, shipment['id']),
                )
            self.schedule_rule(y + 71)
