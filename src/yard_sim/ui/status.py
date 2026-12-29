"""Status markers above harbor objects, with their tooltips and click actions."""

from functools import partial

from panda3d.core import Point2, Point3

from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text
from yard_sim.scene.project_work import _project_visual_phase
from yard_sim.ui import palette as p


class _YardStatusMarkers:
    """Project badges whose screen positions follow the orthographic camera."""

    WIDTH, HEIGHT = 173, 57
    LIMIT = 4
    PHASE_LABELS = {
        'assembly': ('Hull assembly', p.MUTED),
        'machinery': ('Machinery', p.INFO),
        'painting': ('Painting', '#653E2A'),
        'outfit': ('Outfitting', '#4C414E'),
        'acceptance': ('Final checks', p.SUCCESS),
        'offsite': ('At paint contractor', '#653E2A'),
    }
    LABELS = {
        'active': localized_text('yard_scene.update_occupancy.get.1'),
        # The phase line already reads Delivery; say what the player can do next.
        'delivery': localized_text('yard.ready_handover'),
        'engineer': localized_text('yard.staff'),
        'project_specialist': localized_text('yard.staff'),
        'attendance': localized_text('yard.crew'),
        'crew': localized_text('yard.crew'),
        'materials': localized_text('yard.materials'),
        'shipment': localized_text('yard.shipment'),
        'crane': localized_text('project.world.crane'),
        'crane_repair': localized_text('repair.world'),
        'dock': localized_text('project.world.dock'),
        'workshop': localized_text('project.world.shop'),
        'drawing': localized_text('yard.drawing'),
        'quality': localized_text('yard.quality'),
        'quality_audit': localized_text('yard.quality'),
        'survey': localized_text('yard.acceptance'),
        'trial_crew': localized_text('yard.trial_crew'),
        'refit_survey': localized_text('yard.refit'),
    }

    def __init__(self, hud):
        self.hud = hud
        self.enabled = True
        self.nodes = []
        self.bounds = []

    def _phase(self, job):
        h = self.hud
        game = h.game
        phase = _project_visual_phase(game, job)
        if job['status'] == 'ready' or game._crane_action(job) == 'launch':
            return h.yard_menu.project_stage_label(job), p.SUCCESS
        if job.get('refit') and game.refit_survey_blocker(job):
            return localized_text('project.stage_survey'), p.WARNING
        return self.PHASE_LABELS.get(phase) or (h.yard_menu.project_stage_label(job), p.INFO)

    def rebuild(self, berth_sign=None):
        h = self.hud
        self.nodes.clear()
        self.bounds.clear()
        self.selected_berth_sign = berth_sign
        if not self.enabled or h.modal or h.app.worker_focus or h.app.launch_focus is not None:
            return
        selected = h._displayed_project()
        if h.tab and selected is None:
            return
        blockers = h.project_blockers
        jobs = (
            (selected,)
            if selected is not None
            else sorted(
                h.game.jobs,
                key=lambda job: (
                    not (blockers[job['id']]['waiting'] or job['status'] == 'ready'),
                    job['due'],
                    job['id'],
                ),
            )
        )
        original = h.layer
        for job in jobs:
            status = blockers[job['id']]
            state = status['kind']
            color = p.WARNING if status['waiting'] else p.SUCCESS if state == 'delivery' else p.INFO
            node = original.attachNewNode('Yard project label')
            h.layer = node
            width, height = self.WIDTH, self.HEIGHT
            h.rect(2, 3, width, height, p.SHADOW + 'A0')
            h.rect(0, 0, width, height, p.BASE + 'F8')
            h.rect(0, 0, 2.5, height, color)
            h.fit_label(9, 4, width - 33, job['name'], 13, p.TEXT, True, minimum=10)
            phase, phase_color = self._phase(job)
            h.rect(9, 24, 5, 6, phase_color)
            h.fit_label(19, 20, width - 39, phase, 11, phase_color, True, minimum=10)
            text = self.LABELS.get(state, localized_text('project.world.waiting'))
            if status.get('crane_hour') is not None:
                text = localized_text('project.world.slot').format(hour=status['crane_hour'])
            elif state == 'refit_survey' and status['text'] == h.game.refit_movement_blocker(job).rstrip('.'):
                # The refit is waiting to move between berths, not for an inspection.
                text = localized_text('refit.move_title')
            elif state == 'dock' and status.get('drydock') and not status['waiting']:
                # A booked float-out is not waiting for a berth: show its start hour.
                slot = h.game.mega_float_out_plan(job)['slot']
                if slot:
                    text = localized_text('yard.float_out_slot').format(hour=int(slot[0]))
            h.fit_label(9, 37, width - 26, text, 11, color, True, minimum=10)
            if selected is None:
                h.label(width - 17, 10, '›', 18, color, True)
            pin = node.attachNewNode('Worksite pin')
            h.layer = pin
            h.rect(-0.65, height, 1.3, 9, color)
            h.rect(-2.25, height + 8, 4.5, 4.5, color)
            self.nodes.append((job, node, pin))
        h.layer = original
        self.place()

    @staticmethod
    def _intersects(first, second):
        x, y, width, height = first
        rx, ry, rw, rh = second
        margin = 5
        return x < rx + rw + margin and x + width + margin > rx and y < ry + rh + margin and y + height + margin > ry

    def place(self):
        h = self.hud
        self.bounds.clear()
        if not self.nodes:
            return
        app = h.app
        blocked = list(h.hot)
        if h.tab:
            blocked.append((h.panel_x, h.panel_y, h.panel_w, h.panel_h))
        width, height = self.WIDTH, self.HEIGHT
        film = Point2()
        for job, node, pin in self.nodes:
            node.hide()
            if len(self.bounds) >= self.LIMIT:
                continue
            position = app.vessel_scene.worksite_label_position(job['id'])
            if position is None:
                continue
            x, y, z = position
            elevation = max(3.0, min(9.0, BOAT_TYPES[job['type']]['length'] * 0.17))
            anchor = app.cam.getRelativePoint(app.render, Point3(x, y, z + elevation))
            if anchor.y <= 0 or not app.port_lens.project(anchor, film):
                continue
            center = (film.x + 1) * h.w / 2
            top = (1 - film.y) * h.h / 2 - height - 12
            if top < 78 or top + height + 12 > h.navigation_y - 6:
                continue
            for offset in (0.5, 0.28, 0.72, 0.12, 0.88):
                # Let the label avoid the HUD while its pin stays over the vessel.
                left = center - width * offset
                if left < 10 or left + width > h.w - 10:
                    continue
                footprint = (left, top, width, height + 12)
                if any(self._intersects(footprint, other) for other in blocked):
                    continue
                self.bounds.append((job['id'], (left, top, width, height)))
                blocked.append(footprint)
                node.setPos(left, 0, -top)
                pin.setX(width * offset)
                node.show()
                break
        # A visible project badge carries the berth status. Restore the world
        # sign when the badge cannot be placed after a camera move.
        if self.selected_berth_sign is not None:
            if self.bounds:
                self.selected_berth_sign.hide()
            else:
                self.selected_berth_sign.show()

    def at(self, pos):
        if pos is None or self.hud.modal or self.hud.tab:
            return None
        x, y = pos
        return next(
            (
                jid
                for jid, (left, top, width, height) in self.bounds
                if left <= x <= left + width and top <= y <= top + height
            ),
            None,
        )

    def activate(self, pos):
        h = self.hud
        jid = self.at(pos)
        if jid is None or h.game._job(jid) is None:
            return False
        h._activate_button(partial(h.select_job, jid))
        return True

    def tooltip(self, pos):
        h = self.hud
        job = h.game._job(self.at(pos))
        if job is not None:
            status = h.project_blockers[job['id']]['text']
            phase, _ = self._phase(job)
            return f'{job["name"]}\n{phase} · {status}\n{localized_text("yard.open_project")}'
        return None
