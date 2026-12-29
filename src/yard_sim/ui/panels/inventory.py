"""Inventory screens and player actions."""

from dataclasses import dataclass
from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.materials import (
    CRANE_SPARE,
    ENGINE_FUEL_LABELS,
    ENGINE_MODELS,
    GENERATOR_MODELS,
    RESOURCE_INFO,
)
from yard_sim.catalogs.suppliers import (
    CUTTING_RATES,
    MATERIAL_ORDER_MAX,
    STOCK_THRESHOLD_MAX,
    SUPPLIERS,
    SUPPLY_AUTOMATION_MAX,
)
from yard_sim.resources import localized_text
from yard_sim.ui.style import _button_text_width


@dataclass(eq=False)
class SplitOrderDraft:
    """Navigation views of one purchase share its edits and submission status."""

    material: str
    quantity: int
    first_quantity: int
    first_supplier: str = 'fast'
    second_supplier: str = 'cheap'
    submitted: bool = False

    def terms(self):
        return self.material, self.quantity, self.first_supplier, self.first_quantity, self.second_supplier


class InventoryMenu:
    def open_project_materials(self):
        self.h.open('production', 1, show_repair_kit=True)

    def materials_plan_panel(self, j):
        g = self.g
        h = self.h
        customer_order, pending_arrival = g.stage_supply(j)
        h.button(
            0,
            160,
            212,
            31,
            localized_text('menus.materials_plan.button.1')
            if j.get('refit')
            else localized_text('menus.materials_plan.button.2'),
            partial(self.select_list_item, 'show_repair_kit', False),
            'normal' if self.show_repair_kit else 'selected',
        )
        h.button(
            220,
            160,
            220,
            31,
            localized_text('menus.materials_plan.button.3'),
            partial(self.select_list_item, 'show_repair_kit', True),
            'selected' if self.show_repair_kit else 'normal',
        )
        if not self.show_repair_kit:
            start = 2 if j.get('refit') else 0
            build_phases = g.project_stages(j)
            for i, step_value in enumerate(g.process_steps(j)[start:], start):
                y = 211 + (i - start) * 53
                color_value = (
                    self.positive_color
                    if i < j['stage']
                    else (self.warning_color if i == j['stage'] else self.muted_color)
                )
                self.display_caption(0, y, f'{i - start + 1:02}', 15, color_value, True)
                description = h.label(43, y, step_value, 15, color_value, i == j['stage'], wrap=397)
                bar_y = y + (40 if description.node().getNumRows() > 1 else 26)
                h.bar(
                    43,
                    bar_y,
                    397,
                    5,
                    1 if i < j['stage'] else (j['progress'] / build_phases[i]['effort'] if i == j['stage'] else 0),
                    color_value,
                )
        else:
            if j['status'] == 'active':
                phase = j['stage']
                req = g.stage_materials(j, phase)
                self.display_caption(0, 211, g.project_stages(j)[phase]['name'], 19, bold_font=True)
                self.display_caption(
                    0, 248, localized_text('menus.materials_plan.text_line.1'), 13, self.muted_color, True
                )
                columns = (
                    (156, 59, 'Need'),
                    (217, 51, 'In kit'),
                    (271, 57, 'Held'),
                    (332, 48, 'Free'),
                    (384, 56, 'To order'),
                )
                for x, width, title in columns:
                    h.fit_label(x, 248, width, title, 13, self.muted_color, True)
                for i, (key, required) in enumerate(req.items()):
                    y = 273 + i * min(26, 108 // max(1, len(req) - 1))
                    material = RESOURCE_INFO[key]
                    h.fit_label(0, y, 150, f'{material["label"]} ({material["unit"]})', 14, self.foreground_color)
                    kit = required if j['started'] else j['kit'].get(key, 0)
                    missing = customer_order.get(key, 0)
                    values = (required, kit, g.stock_reserved(key, j['id']), g.stock_available(key), missing)
                    for (x, width, _), value in zip(columns, values):
                        highlight = x == columns[-1][0] and missing > 0
                        h.fit_label(
                            x,
                            y,
                            width,
                            self.numeric_text(value),
                            14,
                            self.warning_color if highlight else self.foreground_color,
                            highlight,
                        )
                if not req:
                    self.display_caption(
                        0, 284, localized_text('menus.materials_plan.text_line.2'), 15, self.muted_color
                    )
                elif not j['started']:
                    h.button(
                        0,
                        391,
                        440,
                        31,
                        localized_text('menus.materials_plan.button.4'),
                        self.act(g.reserve_stage_stock, j['id']),
                        enabled=g._check_open() and bool(g.stage_reservable_stock(j)),
                    )
            else:
                self.display_caption(
                    0, 223, localized_text('menus.materials_plan.text_line.3'), 18, self.positive_color, True
                )
        stage_items = g.stage_materials(j, j['stage']) if j['status'] == 'active' else {}
        focus = next(iter(customer_order or stage_items), self.material)
        h.button(
            265,
            467,
            175,
            40,
            localized_text('menus.materials_plan.button.7'),
            partial(self.change_section, 'inventory', 0, material=focus),
        )
        if g.drawing_blocker(j):
            reason = g.drawing_status(j)['deadline_reason'] or g.drawing_blocker_text(j)
            h.fit_label(0, 432, 440, reason, 14, self.warning_color)
            h.button(0, 467, 257, 40, localized_text('eng.drawing_open'), self.open_project_engineering, 'primary')
            return
        terms = g.stage_order_terms(customer_order, stage=j['stage'])
        field_value = terms['total']
        supplier = SUPPLIERS[g.supplier]
        freight = g.stage_freight_bottleneck(j) if pending_arrival is not None or g.timed_session else None
        shipping_control = partial(self.open_today_freight, j['id'], freight['shipment_id']) if freight else None
        shipment = max(
            (item for item in g._stage_shipments(j) if item['replacement'] and not item.get('expedited')),
            key=lambda item: item['arrival'],
            default=None,
        )
        if shipment and self.show_repair_kit:
            h.button(
                0,
                426,
                440,
                31,
                localized_text('menus.materials_plan.button.5'),
                partial(self.compare_shipments, shipment['id']),
                'selected',
            )
        elif customer_order and freight and not g.arrival_within_session(freight['arrival']):
            h.button(0, 426, 440, 31, localized_text('today.action.shipping'), shipping_control)
        elif not customer_order and pending_arrival:
            message = localized_text('logistics.stage_pending').format(day=pending_arrival)
            self.display_caption(0, 432, message, 14, self.muted_color)
        elif customer_order:
            eta = terms['arrival']
            h.fit_label(0, 435, 263, f'{supplier["label"]} · ETA day {eta}', 14, self.muted_color)
            h.button(
                271,
                426,
                169,
                31,
                'Compare suppliers',
                partial(self.change_section, 'inventory', 2, supplier_project_id=j['id']),
            )
        elif j['status'] == 'active' and not j['started']:
            h.fit_label(0, 435, 440, 'This stage is covered by stock or its material kit.', 14, self.muted_color)
        if freight is not None and not customer_order:
            h.button(0, 467, 257, 40, localized_text('today.action.shipping'), shipping_control, 'primary')
        elif customer_order:
            h.button(
                0,
                467,
                257,
                40,
                localized_text('menus.materials_plan.button.6') + self.format_euros(field_value, 2),
                self.act(g.buy_stage_materials, j['id'], terms['order']),
                'primary',
                terms['eligible'],
                disabled_help=h.material_order_help(terms),
            )
        else:
            reason = (
                localized_text('logistics.stage_pending').format(day=pending_arrival)
                if pending_arrival is not None
                else 'This stage has no uncovered material requirements.'
            )
            h.button(0, 467, 257, 40, 'Kit covered', None, enabled=False, disabled_help=(reason, None))

    def choose_material(self, k):
        self.material = k
        self.stock_threshold_draft = None
        self.h.refresh()

    def quantity_value(self, field_value):
        self.order_quantities[self.material] = min(MATERIAL_ORDER_MAX, max(1, int(field_value)))
        self.h.refresh()

    def material_choice(self, x, y, width, height, key, current, choose):
        h = self.h
        name = RESOURCE_INFO[key]['label']
        button = h.button(x, y, width, height, '', partial(choose, key), 'catalogue-filter')
        h.art(x + 5, y + 2, 37, height - 4, 'material', key)
        caption_x, caption_width = x + 45, width - 49
        if _button_text_width(h.fonts[1], name) * 12 <= caption_width:
            h.fit_label(caption_x, y + (height - 13) / 2, caption_width, name, 13, self.foreground_color, True)
        else:
            longest_word = max(_button_text_width(h.fonts[1], word) for word in name.split())
            size = min(12, (caption_width - 2) / longest_word)
            h.label(caption_x, y + 2, name, size, self.foreground_color, True, wrap=caption_width)
        if key == current:
            h.rect(x, y, 3, height, self.accent_color)
        h.explain_button(button, name)

    def material_picker(self):
        h = self.h
        propulsion_units = self.material in ENGINE_MODELS
        generators = self.material in GENERATOR_MODELS
        job_categories = (
            (localized_text('menus.material_picker.categories.1'), 'aluminium', not (propulsion_units or generators)),
            (localized_text('menus.material_picker.categories.2'), 'engine', propulsion_units),
            (localized_text('menus.material_picker.categories.3'), next(iter(GENERATOR_MODELS)), generators),
        )
        for i, (title, key, active) in enumerate(job_categories):
            h.button(
                i * 149, 45, 142, 29, title, partial(self.choose_material, key), 'selected' if active else 'normal'
            )
        if propulsion_units:
            engine_fuel_type = ENGINE_MODELS[self.material]['fuel']
            available_groups = {c: [k for k, m in ENGINE_MODELS.items() if m['fuel'] == c] for c in ENGINE_FUEL_LABELS}
            for i, (menu_group, group_options) in enumerate(available_groups.items()):
                caption_text = (
                    ENGINE_FUEL_LABELS[menu_group]
                    if menu_group != 'gasoline'
                    else localized_text('menus.material_picker.display_label.1')
                )
                h.button(
                    i * 149,
                    80,
                    142,
                    24,
                    caption_text,
                    partial(self.choose_material, group_options[0]),
                    'selected' if menu_group == engine_fuel_type else 'normal',
                )
            keys = available_groups[engine_fuel_type]
            cols, horizontal_step, width = (3, 149, 142) if len(keys) > 4 else (2, 224, 216)
            option_group = [
                (key, i % cols * horizontal_step, 110 + i // cols * 34, width) for i, key in enumerate(keys)
            ]
        elif generators:
            option_group = [(key, i * 149, 95, 142) for i, key in enumerate(GENERATOR_MODELS)]
        else:
            order = (
                'steel',
                'aluminium',
                'wood',
                'composite',
                'coatings',
                'battery',
                'electronics',
                'fittings',
                CRANE_SPARE,
            )
            option_group = [(key, i % 3 * 149, 80 + i // 3 * 34, 142) for i, key in enumerate(order)]
        for key, x, y, width in option_group:
            self.material_choice(x, y, width, 31, key, self.material, self.choose_material)
        return propulsion_units, generators

    def change_stock_limit(self, value):
        self.stock_threshold_draft = min(STOCK_THRESHOLD_MAX, max(1, value))
        self.h.refresh()

    def apply_stock_limit(self, key, value):
        self.stock_threshold_draft = None
        self.h.action(self.g.set_stock_threshold, key, value)

    def open_stock_alert(self, key=None):
        self.h.open('inventory', 3, material=key or self.material, stock_alert_edit=True, stock_threshold_draft=None)

    def stock_alert_label(self, state):
        color = {
            'ready': self.positive_color,
            'inbound': self.warning_color,
            'projected': self.warning_color,
            'low': self.coral,
        }[state]
        return localized_text(f'inventory.alert.{state}'), color

    def stock_alerts_panel(self):
        g, h = self.g, self.h
        rows = g.stock_threshold_rows()
        short = sum(row['state'] in ('low', 'projected') for row in rows)
        inbound = sum(row['state'] == 'inbound' for row in rows)
        self.heading_row(49, 'STOCK ALERTS')
        summary = f'{short} to replenish · {inbound} covered by arrivals' if rows else 'No minimum stock levels set'
        h.fit_label(0, 74, 440, summary, 20, self.foreground_color, True)
        note = (
            'Projected stock accounts for jobs and incoming supplies.'
            if rows
            else 'Set a minimum for a material to receive a stock alert.'
        )
        h.fit_label(0, 102, 440, note, 14, self.muted_color)
        start = self.draw_pagination('stock_alerts', len(rows), 4, y=411) if len(rows) > 4 else 0
        for index, row in enumerate(rows[start : start + 4]):
            key, state = row['key'], row['state']
            resource = RESOURCE_INFO[key]
            y = 132 + index * 68
            status, color = self.stock_alert_label(state)
            h.rect(0, y, 440, 61, self.background_color)
            h.button(0, y, 440 if state == 'ready' else 308, 61, '', partial(self.open_stock_alert, key), 'nav')
            if state == 'inbound' and not row['inbound']:
                status = 'Covered by prepaid lots'
            h.art(4, y + 7, 47, 45, 'material', key)
            h.fit_label(59, y + 6, 235, resource['label'], 16, self.foreground_color, True)
            h.fit_label(59, y + 28, 255, status, 13, color, True)
            unit = resource['unit']
            h.fit_label(
                59,
                y + 44,
                375,
                f'Free {self.numeric_text(row["available"])} · Projected {self.numeric_text(row["expected"])} · Minimum {self.numeric_text(row["threshold"])} {unit}',
                12,
                self.muted_color,
            )
            if state in ('low', 'projected'):
                h.button(313, y + 8, 120, 29, 'Review order', partial(self.review_stock_shortage, key))
            elif state == 'inbound':
                if row['inbound']:
                    h.button(
                        313,
                        y + 8,
                        120,
                        29,
                        'View arrivals',
                        partial(self.change_section, 'inventory', 1, show_receipts=False),
                    )
                else:
                    h.button(313, y + 8, 120, 29, 'View agreement', partial(self.open_supply_agreements, key))
            else:
                h.fit_label(336, y + 12, 98, 'Edit minimum ›', 12, self.muted_color)
        h.button(0, 468, 215, 39, localized_text('inventory.alert.add'), self.open_stock_alert, 'primary')
        h.button(
            224, 468, 216, 39, localized_text('inventory.alert.auto'), partial(self.change_section, 'inventory', 4)
        )

    def review_stock_shortage(self, key):
        row = next((r for r in self.g.stock_purchase_plan() if r['key'] == key), None)
        if row:
            self.adjust_suggested_order(key, row['quantity'])
        else:
            self.h.notice('Incoming supplies and available stock cover this minimum.')

    def stock_limits_panel(self):
        g, h = self.g, self.h
        key = self.material
        mat = RESOURCE_INFO[key]
        unit = mat['unit']
        current = g.stock_thresholds.get(key, 0)
        draft = self.stock_threshold_draft or current or self.material_list[key][0]
        available = g.stock_available(key)
        expected = g.stock_projection((key,))[key]['expected']
        self.schedule_rule(188)
        self.display_caption(0, 200, mat['label'], 19, bold_font=True)
        metrics = (
            (0, localized_text('menus.reorder_levels.metrics.1'), available),
            (224, localized_text('inventory.alert.expected'), expected),
        )
        for x, label, amount in metrics:
            h.rect(x, 235, 216, 55, self.background_color)
            h.label(x + 11, 245, label, 11, self.muted_color, bold=True)
            h.label(x + 11, 265, f'{self.numeric_text(amount)} {unit}', 16, self.foreground_color, bold=True)
        if current:
            state, color = self.stock_alert_label(g.stock_threshold_state(available, expected, current))
            saved_minimum = localized_text('inventory.alert.saved').format(
                state=state, value=self.numeric_text(current), unit=unit
            )
            h.fit_label(0, 304, 285, saved_minimum, 14, color)
        else:
            self.display_caption(0, 304, localized_text('menus.reorder_levels.text_line.2'), 14, self.muted_color)
        h.button(
            294,
            300,
            146,
            28,
            localized_text('inventory.alert.back'),
            partial(self.change_section, 'inventory', 3, returning_to_menu=True),
        )
        self.schedule_rule(333)
        self.heading_row(348, localized_text('menus.reorder_levels.heading.1'))
        self.display_caption(0, 374, f'{self.numeric_text(draft)} {unit}', 18, bold_font=True)
        step = max(5, self.material_list[key][0])
        for i, delta in enumerate((-step, -1, 1, step)):
            h.button(
                161 + i * 71,
                367,
                66,
                30,
                f'{delta:+g}',
                partial(self.change_stock_limit, draft + delta),
                enabled=draft > 1 if delta < 0 else draft < STOCK_THRESHOLD_MAX,
            )
        for i, amount in enumerate(self.material_list[key]):
            h.button(
                112 * i,
                405,
                104,
                30,
                f'{self.numeric_text(amount)} {unit}',
                partial(self.change_stock_limit, amount),
                'selected' if amount == draft else 'normal',
            )
        h.button(
            0,
            464,
            216,
            40,
            localized_text('menus.reorder_levels.button.1'),
            partial(self.apply_stock_limit, key, draft),
            'primary',
            g._check_open() and draft != current,
        )
        h.button(
            224,
            464,
            216,
            40,
            localized_text('menus.reorder_levels.button.2'),
            partial(self.apply_stock_limit, key, 0),
            enabled=g._check_open() and bool(current),
        )

    def open_split_order(self, key, quantity):
        draft = SplitOrderDraft(key, quantity, max(1, quantity // 4))
        self.h.open('inventory', 0, split_order_draft=draft)

    def change_split_supplier(self, index, supplier):
        if index == 0:
            self.split_order_draft.first_supplier = supplier
        else:
            self.split_order_draft.second_supplier = supplier
        self.h.refresh()

    def change_split_quantity(self, delta):
        draft = self.split_order_draft
        draft.first_quantity = min(draft.quantity - 1, max(1, draft.first_quantity + delta))
        self.h.refresh()

    def confirm_split_order(self, draft, expected_quote):
        if self is not self.h.yard_menu or draft is not self.split_order_draft or draft.submitted:
            return
        ok, message = self.g.buy_material_split(*draft.terms(), expected_quote=expected_quote)
        if ok:
            draft.submitted = True
            self.h.back()
            if self.split_order_draft is draft:
                self.split_order_draft = None
        self.h.notice(message, ok)

    def split_order_panel(self):
        h, g = self.h, self.g
        draft = self.split_order_draft
        key, quantity, first, units, second = draft.terms()
        material = RESOURCE_INFO[key]
        unit = material['unit']
        supplier_quote = g.split_supplier_quote(key, quantity, first, units, second)
        quote = g.material_order_terms(supplier_quote)
        total = self.format_euros(quote['total'], 2)
        self.heading_row(49, localized_text('menus.split_purchase.heading.1'))
        self.project_name(71, f'{material["label"]} · {self.numeric_text(quantity)} {unit}', 22)
        h.label(0, 108, localized_text('menus.split_purchase.label.1'), 14, self.muted_color, wrap=435)
        for index, (heading, lot, other) in enumerate(
            zip(
                (localized_text('menus.split_purchase.1'), localized_text('menus.split_purchase.2')),
                quote['lots'],
                (second, first),
            )
        ):
            x = 224 * index
            h.rect(x, 139, 216, 187, self.background_color)
            self.display_caption(x + 11, 148, heading, 13, self.foreground_color, True)
            for i, (supplier, details) in enumerate(SUPPLIERS.items()):
                h.button(
                    x + 11,
                    174 + i * 29,
                    194,
                    25,
                    details['label'],
                    partial(self.change_split_supplier, index, supplier),
                    'selected' if supplier == lot['supplier'] else 'normal',
                    enabled=supplier != other,
                )
            line = f'{self.numeric_text(lot["quantity"])} {unit} · {self.format_euros(lot["total"], 2)}'
            cost = h.label(x + 11, 266, line, 15, self.foreground_color, True)
            cost.setScale(min(15, 194 / max(1, cost.node().getWidth())))
            self.display_caption(
                x + 11,
                296,
                localized_text('menus.split_purchase.text_line.format.1').format(day=lot['arrival']),
                15,
                self.muted_color,
            )
        self.display_caption(0, 345, localized_text('menus.split_purchase.text_line.1'), 13, self.muted_color)
        self.display_caption(0, 368, f'{self.numeric_text(units)} {unit}', 18, bold_font=True)
        step = max(2, quantity // 10)
        for i, delta in enumerate((-step, -1, 1, step)):
            h.button(
                162 + i * 71,
                359,
                65,
                31,
                f'{delta:+d}',
                partial(self.change_split_quantity, delta),
                enabled=units > 1 if delta < 0 else units < quantity - 1,
            )
        self.schedule_rule(405)
        self.display_caption(0, 416, localized_text('menus.split_purchase.text_line.2'), 14, self.muted_color)
        price = h.label(440, 413, total, 20, self.positive_color if quote['affordable'] else self.warning_color, True)
        price.node().setAlign(TextNode.ARight)
        price.setScale(min(20, 225 / max(1, price.node().getWidth())))
        if quote['reason']:
            h.fit_label(0, 442, 440, quote['reason'], 13, self.warning_color)
        h.button(0, 467, 212, 40, localized_text('menus.split_purchase.button.1'), h.back)
        h.button(
            224,
            467,
            216,
            40,
            localized_text('menus.split_purchase.button.2'),
            partial(self.confirm_split_order, draft, supplier_quote),
            'primary',
            quote['eligible'],
            disabled_help=h.material_order_help(quote),
        )

    def automatic_purchasing_panel(self):
        g, h = self.g, self.h
        rows = g.stock_purchase_plan()
        if self.stock_automation_pick is not None:
            selected = next((row for row in rows if row['key'] == self.stock_automation_pick), None)
            self.auto_purchase_details(selected)
            return
        state = g.supply_automation
        limit = state['limit']
        manager = g.management_purchase_limit()
        effective = g.effective_supply_automation_limit()
        h.rect(0, 47, 440, 136, self.background_color)
        h.fit_label(11, 57, 239, localized_text('inventory.auto.budget'), 13, self.muted_color, True)
        auto_state = localized_text('inventory.auto.on' if effective else 'inventory.auto.off')
        h.fit_label(276, 57, 153, auto_state, 13, self.positive_color if effective else self.muted_color, True)
        daily_limit = (
            localized_text('inventory.auto.per_day').format(amount=self.format_euros(limit))
            if limit
            else localized_text('inventory.auto.budget_off')
        )
        h.fit_label(11, 83, 208, daily_limit, 22, self.foreground_color, True)
        h.button(
            237,
            79,
            90,
            29,
            '−€1,000',
            self.act(g.set_supply_automation, max(0, limit - 1000)),
            enabled=limit > 0 and g._check_open(),
        )
        h.button(
            337,
            79,
            92,
            29,
            '+€1,000',
            self.act(g.set_supply_automation, min(SUPPLY_AUTOMATION_MAX, limit + 1000)),
            enabled=limit < SUPPLY_AUTOMATION_MAX and g._check_open(),
        )
        for i, value in enumerate((0, 1000, 5000, 20000)):
            h.button(
                11 + i * 107,
                117,
                97,
                26,
                self.format_euros(value) if value else localized_text('menus.automatic_orders.button.1'),
                self.act(g.set_supply_automation, value),
                'selected' if limit == value else 'normal',
                g._check_open(),
            )
        if manager:
            budget = localized_text('inventory.auto.delegated').format(
                manager=self.format_euros(manager), effective=self.format_euros(effective)
            )
        else:
            budget = localized_text('inventory.auto.timing')
        h.fit_label(11, 156, 418, budget, 13, self.muted_color)
        if state['last_day']:
            total = sum(row['total'] for row in state['ordered'])
            recent = localized_text('inventory.auto.last_run').format(
                day=state['last_day'],
                count=len(state['ordered']),
                spent=self.format_euros(total, 2),
                missing=state['unfilled'],
            )
        else:
            recent = localized_text('inventory.auto.none_yet')
        h.fit_label(0, 194, 440, recent, 13, self.muted_color, minimum=10)
        if g.timed_session:
            cutoff = (
                localized_text('planning.auto_deadline').format(day=g.last_playable_day)
                if g.has_next_playable_shift()
                else localized_text('planning.no_next_shift')
            )
            h.fit_label(0, 212, 440, cutoff, 12, self.muted_color)
        self.heading_row(228, localized_text('inventory.auto.plan'))
        h.fit_label(0, 248, 440, localized_text('inventory.auto.priority'), 13, self.muted_color)
        if not rows:
            h.label(0, 288, localized_text('menus.automatic_orders.label.2'), 16, self.foreground_color, wrap=438)
        else:
            start = self.draw_pagination('automatic_purchasing', len(rows), 3, y=430) if len(rows) > 3 else 0
            for i, row in enumerate(rows[start : start + 3]):
                key = row['key']
                y = 273 + i * 51
                resource = RESOURCE_INFO[key]
                quote = row['quote']
                title = f'{resource["label"]} · {self.numeric_text(row["quantity"])} {resource["unit"]}'
                purpose = (
                    localized_text('menus.automatic_orders.purpose.1')
                    if row['projects']
                    else localized_text('menus.automatic_orders.purpose.2')
                )
                summary = localized_text('menus.automatic_orders.summary.format.1').format(
                    purpose=purpose, cost=self.format_euros(quote['total']), day=quote['arrival']
                )
                self.draw_card(
                    0,
                    y,
                    440,
                    46,
                    'material',
                    key,
                    title,
                    partial(h.open, 'inventory', 4, stock_automation_pick=key),
                    detail_note=summary,
                    artwork_width=52,
                )
        h.button(0, 468, 215, 39, localized_text('inventory.auto.alerts'), partial(self.change_section, 'inventory', 3))

    def auto_purchase_details(self, row):
        g, h = self.g, self.h
        self.heading_row(50, localized_text('menus.automatic_order_details.heading.1'))
        h.button(0, 468, 216, 39, localized_text('menus.automatic_order_details.button.1'), h.back)
        if row is None:
            self.display_caption(
                0, 104, localized_text('menus.automatic_order_details.text_line.1'), 15, self.muted_color
            )
            return
        key = row['key']
        resource = RESOURCE_INFO[key]
        self.project_name(76, f'{resource["label"]} · {self.numeric_text(row["quantity"])} {resource["unit"]}', 22)
        h.label(0, 113, localized_text('menus.automatic_order_details.label.1'), 13, self.muted_color, wrap=438)
        if row['projects']:
            job = g._job(row['projects'][0][0])
            if job is not None:
                project = localized_text('menus.automatic_order_details.project.format.1').format(id=job['id'])
                h.button(0, 151, 440, 34, project, partial(h.open, 'production', 1, current_project=job['id']))
        self.schedule_rule(202)
        choices = [(g.supplier, localized_text('menus.automatic_order_details.choices.1'))]
        if g.supplier != 'fast':
            choices.append(('fast', localized_text('menus.automatic_order_details.append.1')))
        for i, (supplier, caption) in enumerate(choices):
            supplier_quote = g.supplier_quote(key, row['quantity'], supplier)
            quote = g.material_order_terms(supplier_quote)
            y = 220 + 91 * i
            self.display_caption(0, y, f'{caption} · {SUPPLIERS[supplier]["label"]}', 16, bold_font=True)
            cost, arrival = self.format_euros(quote['total'], 2), quote['arrival']
            self.display_caption(
                0,
                y + 23,
                localized_text('menus.automatic_order_details.text_line.format.1').format(cost=cost, day=arrival),
                14,
                self.muted_color,
            )
            expected_terms = (row['quantity'], supplier_quote)
            order = partial(self.confirm_suggested_order, key, supplier, expected_terms)
            h.button(
                269,
                y + 24,
                171,
                34,
                localized_text('menus.automatic_order_details.button.2'),
                order,
                'primary',
                quote['eligible'],
                disabled_help=h.material_order_help(quote),
            )
            if quote['reason']:
                h.fit_label(0, y + 61, 440, quote['reason'], 13, self.warning_color)
        h.button(
            224,
            468,
            216,
            39,
            localized_text('menus.automatic_order_details.button.3'),
            partial(self.adjust_suggested_order, key, row['quantity']),
        )

    def confirm_suggested_order(self, key, supplier, expected_terms):
        if (
            self is not self.h.yard_menu
            or self.h.tab != 'inventory'
            or self.section_positions['inventory'] != 4
            or self.stock_automation_pick != key
        ):
            return
        ok, message = self.g.buy_suggested_material(key, supplier, expected_terms=expected_terms)
        if ok:
            self.h.back()
        self.h.notice(message, ok)

    def adjust_suggested_order(self, key, quantity):
        self.order_quantities[key] = min(MATERIAL_ORDER_MAX, max(1, quantity))
        self.change_section('inventory', 0, material=key)

    def cutting_scrap_panel(self):
        g, h = self.g, self.h
        self.heading_row(56, localized_text('cutting.heading'))
        h.label(0, 83, localized_text('cutting.help'), 14, self.muted_color, wrap=435)
        for index, material in enumerate(CUTTING_RATES):
            view = g.cutting_view(material)
            y = 137 + 119 * index
            h.rect(0, y, 440, 108, self.background_color)
            h.fit_label(11, y + 9, 418, RESOURCE_INFO[material]['label'], 17, self.foreground_color, True)
            mass = localized_text('cutting.mass').format(
                drawn=self.numeric_text(view['drawn']), used=self.numeric_text(view['used'])
            )
            h.fit_label(11, y + 33, 418, mass, 13, self.muted_color)
            stock = localized_text('cutting.stock').format(
                offcuts=self.numeric_text(view['offcuts']), reused=self.numeric_text(view['reused'])
            )
            h.fit_label(11, y + 55, 418, stock, 13, self.muted_color)
            scrap = localized_text('cutting.scrap').format(scrap=self.numeric_text(view['scrap']))
            h.fit_label(11, y + 80, 180, scrap, 13, self.muted_color)
            caption = localized_text('cutting.sell').format(price=self.format_euros(view['sale_value'], 2))
            h.button(
                198,
                y + 73,
                231,
                27,
                caption,
                self.act(g.sell_cutting_scrap, material),
                'primary',
                g._check_open() and bool(view['scrap']),
            )

    def material_market_panel(self):
        g, h = self.g, self.h
        key = self.material
        mat = RESOURCE_INFO[key]
        quantity = self.order_quantities[key]
        view = g.material_market_view(key, quantity)
        self.heading_row(54, localized_text('economy.market_title'))
        h.fit_label(0, 82, 440, mat['label'], 24, self.foreground_color, True)
        count = localized_text('economy.market_lot').format(
            quantity=self.numeric_text(quantity), unit=mat['unit'], supplier=SUPPLIERS[g.supplier]['label']
        )
        h.fit_label(0, 123, 440, count, 15, self.muted_color)
        for index, (caption, quote, color) in enumerate(
            (
                (
                    localized_text('economy.previous').format(day=view['previous_day']),
                    view['previous'],
                    self.muted_color,
                ),
                (localized_text('economy.today').format(day=g.day), view['today'], self.foreground_color),
                (localized_text('economy.forecast').format(day=g.day + 7), view['forecast'], self.warning_color),
            )
        ):
            y = 161 + index * 68
            h.rect(0, y, 440, 57, self.background_color)
            h.fit_label(10, y + 6, 202, caption, 15, color, True, minimum=10)
            unit = localized_text('economy.market_unit').format(
                price=self.format_euros(quote['unit_price'], 2), unit=mat['unit']
            )
            h.fit_label(10, y + 29, 202, unit, 14, self.muted_color)
            h.fit_label(
                222, y + 8, 204, self.format_euros(quote['total'], 2), 16, self.foreground_color, True, minimum=10
            )
            if index:
                arrival = localized_text('economy.market_arrival').format(day=quote['arrival'])
                self.display_caption(222, y + 31, arrival, 13, self.muted_color)
        delay = localized_text('economy.market_note')
        h.label(0, 383, delay, 14, self.muted_color, wrap=438)
        h.button(0, 468, 209, 38, localized_text('crane.back'), h.back)
        h.button(
            219,
            468,
            221,
            38,
            localized_text('economy.compare_suppliers'),
            partial(self.change_section, 'inventory', 2),
            'primary',
        )

    def inventory_navigation(self, section):
        h = self.h
        tools = self.INVENTORY_TOOLS_SECTION
        active = tools if section in (2, 5, self.SUPPLY_AGREEMENTS_SECTION) else section
        tabs = (
            (0, 75, localized_text('inventory.tab.buy')),
            (1, 98, localized_text('inventory.tab.shipments')),
            (3, 97, localized_text('menus.inventory.section.tab_labels.3')),
            (4, 87, localized_text('menus.inventory.section.tab_labels.4')),
            (tools, 63, localized_text('inventory.tab.tools')),
        )
        x = 0
        for target, width, label in tabs:
            chosen = target == active
            h.button(
                x,
                0,
                width,
                32,
                label,
                partial(self.change_section, 'inventory', target),
                'selected' if chosen else 'normal',
            )
            if chosen:
                self.active_tab_rule(x, 32, width)
            x += width + 5

    def inventory_tools_panel(self):
        g = self.g
        self.heading_row(49, localized_text('inventory.tools.heading'))
        tools = (
            (
                'sketch',
                self.supplier_illustration(g.supplier),
                localized_text('menus.inventory.section.tab_labels.2'),
                localized_text('inventory.tools.suppliers'),
                partial(self.change_section, 'inventory', 2),
            ),
            (
                'supply_art',
                'offcuts',
                localized_text('cutting.tab'),
                localized_text('inventory.tools.offcuts'),
                partial(self.change_section, 'inventory', 5),
            ),
            (
                'supply_art',
                'agreement',
                localized_text('inventory.tools.agreements'),
                localized_text('inventory.tools.agreements_note'),
                self.open_supply_agreements,
            ),
        )
        for index, (kind, variant, title, detail, action) in enumerate(tools):
            self.draw_card(
                0, 83 + index * 92, 440, 78, kind, variant, title + ' ›', action, detail_note=detail, artwork_width=94
            )

    def inventory_panel(self):
        sec = self.section_positions.get('inventory', 0)
        self.inventory_navigation(sec)
        if sec == self.INVENTORY_TOOLS_SECTION:
            self.inventory_tools_panel()
            return
        if sec == self.SUPPLY_AGREEMENTS_SECTION:
            self.supply_agreements_panel()
            return
        if sec == 5:
            self.cutting_scrap_panel()
            return
        if sec == 4:
            self.automatic_purchasing_panel()
            return
        if sec == 3:
            if self.stock_alert_edit:
                self.material_picker()
                self.stock_limits_panel()
            else:
                self.stock_alerts_panel()
            return
        if sec == 2:
            self.suppliers_panel()
            return
        if sec == 1:
            if self.shipment_pick is None:
                self.shipment_tracking_panel()
            else:
                self.shipment_options_panel(self.shipment_pick)
            return
        if sec == 0 and self.split_order_draft is not None:
            self.split_order_panel()
            return
        if sec == 0 and self.material_market_open:
            self.material_market_panel()
            return
        self.material_picker()
        self.purchase_review_panel()

    def purchase_review_panel(self):
        g, h = self.g, self.h
        key = self.material
        item = RESOURCE_INFO[key]
        unit, quantity = item['unit'], self.order_quantities[key]
        supplier_quote = g.supplier_quote(key, quantity)
        quote = g.material_order_terms(supplier_quote)
        h.rect(0, 184, 440, 58, self.background_color)
        h.art(4, 188, 54, 49, 'material', key)
        model = ENGINE_MODELS.get(key) or GENERATOR_MODELS.get(key)
        title = item['label']
        if model:
            fuel = ENGINE_FUEL_LABELS[model['fuel']] if key in ENGINE_MODELS else 'Diesel generator'
            title += f' · {model["power_kw"]} kW {fuel}'
        h.fit_label(67, 191, 367, title, 18, self.foreground_color, True)
        summary = (
            f'Free {self.numeric_text(g.stock_available(key))} · Reserved {self.numeric_text(g.stock_reserved(key))}'
            f' · Incoming {self.numeric_text(g.incoming_stock(key))} {unit}'
        )
        h.fit_label(67, 218, 367, summary, 13, self.muted_color)

        h.fit_label(0, 255, 155, 'Order quantity', 13, self.muted_color, True)
        h.fit_label(0, 274, 154, f'{self.numeric_text(quantity)} {unit}', 21, self.foreground_color, True)
        step = max(5, self.material_list[key][0])
        for i, delta in enumerate((-step, -1, 1, step)):
            target = quantity + delta
            label = (
                'Min'
                if delta < -1 and target < 1
                else 'Max'
                if delta > 1 and target > MATERIAL_ORDER_MAX
                else f'{delta:+g}'
            )
            h.button(
                162 + 71 * i,
                262,
                65,
                32,
                label,
                partial(self.quantity_value, target),
                enabled=quantity > 1 if delta < 0 else quantity < MATERIAL_ORDER_MAX,
            )
        for i, amount in enumerate(self.material_list[key]):
            h.button(
                112 * i,
                304,
                104,
                29,
                f'{self.numeric_text(amount)} {unit}',
                partial(self.quantity_value, amount),
                'selected' if quantity == amount else 'normal',
            )

        self.schedule_rule(344)
        h.fit_label(0, 357, 283, SUPPLIERS[g.supplier]['label'], 17, self.foreground_color, True)
        h.button(287, 351, 153, 32, 'Compare suppliers', partial(self.change_section, 'inventory', 2))
        arrival = f'ETA day {quote["arrival"]}'
        if 'latest_arrival' in quote:
            arrival += f'–{quote["latest_arrival"]} · Delay risk {self.numeric_text(100 * quote["delay_chance"])}%'
        h.fit_label(
            0, 386, 440, f'{self.format_euros(quote["unit_price"], 2)} / {unit} · {arrival}', 16, self.foreground_color
        )
        details = f'Defect risk {self.numeric_text(100 * quote["defect_rate"], 1)}% · Batch quality {quote["quality"]:.0f}/100'
        if quote.get('bulk_savings'):
            details += f' · Saves {self.format_euros(quote["bulk_savings"], 2)}'
        h.fit_label(0, 408, 440, details, 13, self.muted_color)
        if quote['reason']:
            h.fit_label(0, 439, 287, quote['reason'], 13, self.warning_color, True)
        elif g.inventory[key]:
            h.fit_label(0, 438, 277, f'Stock quality {g.stock_quality[key]:.0f}/100', 13, self.muted_color)
        h.button(
            292,
            431,
            148,
            26,
            localized_text('economy.market_open'),
            partial(h.open, 'inventory', 0, material_market_open=True),
        )
        h.button(
            0,
            467,
            280,
            40,
            localized_text('menus.inventory.button.2') + self.format_euros(quote['total'], 2),
            self.act(partial(g.buy_material, supplier=g.supplier, expected_quote=supplier_quote), key, quantity),
            'primary',
            quote['eligible'],
            disabled_help=h.material_order_help(quote),
        )
        h.button(
            289,
            467,
            151,
            40,
            localized_text('menus.inventory.button.3'),
            partial(self.open_split_order, key, quantity),
            enabled=quantity >= 2,
            disabled_help=('Choose at least two units to split a purchase.', None),
        )

    def open_cutting_recovery(self):
        self.h.open('impact', 1)
