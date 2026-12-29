"""Staff rendering for the 3D harbor."""

from panda3d.core import Point2, Point3

from yard_sim.catalogs.trades import ROLES
from yard_sim.resources import localized_text
from yard_sim.scene import shop_floor
from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.protest_attendance import ProtestAttendance
from yard_sim.scene.quayside import QuayOperations
from yard_sim.scene.staff_activities import _StaffActivities
from yard_sim.scene.staff_assignments import _StaffAssignments
from yard_sim.scene.staff_models import _StaffModels
from yard_sim.scene.staff_pedestrians import _StaffPedestrians
from yard_sim.scene.staff_protest import _StaffProtest
from yard_sim.scene.staff_roster import _StaffRoster
from yard_sim.scene.staff_routes import _StaffRoutes
from yard_sim.scene.theft import _TheftScene
from yard_sim.scene.worker import _YardWorker


class YardStaffScene(
    _StaffModels, _StaffRoster, _StaffAssignments, _StaffActivities, _StaffRoutes, _StaffProtest, _StaffPedestrians
):
    "Crew representatives move across the quay and between workstations."

    SCENE_STAFF_LIMIT = 30
    # Keep walkers on the seaward side of loaded forklifts travelling along the quay.
    QUAY_WALKWAY_Y = QuayOperations.FORKLIFT_EXIT[1] - 2.20
    DRY_DOCK_ACCESS = (32.8, 26.38)
    DEEP_PIER_LANE_OFFSET = 0.92
    SHIFT_WALK_SPEED = {'economy': 0.88, 'normal': 1.0, 'intensive': 1.12}
    PREPARATION_SITES = {
        'hull': (-30.55, 10.45, 4),
        'laminate': (-32.35, 13.70, 4),
        'mechanical': (-6.90, 10.10, 4),
        'electrical': (4.68, 3.93, 3),
        'carpentry': (27.02, 10.25, 3),
    }
    PREPARATION_WALK = {
        'hull': (-30.55, 12.10, 4),
        'laminate': (-32.90, 15.35, 4),
        'mechanical': (-6.45, 5.28, 4),
        'electrical': (7.30, 3.55, 4),
        'carpentry': (27.57, 12.76, 2),
    }
    STANDING_STEP = 0.84
    PREPARATION_CAPACITY = 8
    VISITOR_ROUTES = (
        # The verge east of the office stays between the full row of carpentry bays and the truck lane.
        (
            'liaison',
            'Port liaison',
            'Harbor office',
            ((28.10, 15.75), (28.10, 18.05)),
            'Checking harbor notices',
            'visitor',
        ),
        (
            'supplier',
            'Supplier representative',
            'Receiving area',
            ((12.85, 14.15), (12.85, 16.85)),
            'Waiting for a delivery',
            'logistics',
        ),
        (
            'customer',
            'Customer representative',
            'Quay walkway',
            ((-10.15, 5.98), (-7.36, 5.98)),
            'Visiting the yard',
            'visitor',
        ),
        (
            'courier',
            'Document courier',
            'Workshop entrance',
            ((-29.85, 9.22), (-27.48, 9.22)),
            'Carrying work folders',
            'visitor',
        ),
    )
    NAVAL_PATROL_ROUTES = (((19.2, 6.0), (21.9, 6.0)), ((23.2, 6.0), (25.9, 6.0)))
    ARCHITECT_REPRESENTATIVES = 4
    RESEARCH_REPRESENTATIVES = 2
    # The public sidewalk is north of the entrance fence. Keep both the curb
    # and the checkpoint approach free while residents gather on the west side.
    PROTEST_ROWS = ((19.90, 49.70), (20.51, 50.53))
    PROTEST_COLUMNS = 5
    PROTEST_SPACING = 1.42
    PROTEST_SIDEWALK_ENTRY = 16.65
    PROTEST_QUEUE_GAP = 1.14
    PROTEST_WALK_SPEED = 1.46
    PROTEST_FORMATION_SECONDS = 12.0
    PROTEST_TURNOVER = ((43.0, 0.0), (49.0, 4.7))
    PROTEST_VIEW_POINT = (23.85, 49.98, 2.36)
    SHIFT_OPENING_SECONDS = 4.4
    BREAK_START_SECONDS = 8.0
    BREAK_DWELL_SECONDS = 4.6
    BREAK_MAX_SECONDS = 46.0
    CAMPUS_PATH_Y = 36.20

    def __init__(self, app, harbor_scene):
        self.app = app
        self.harbor_scene = harbor_scene
        self.scene_root_node = harbor_scene.scene_root_node.attachNewNode('Workers and signs')
        self.part_templates = [self._create_mesh(i) for i in range(4)]
        self.civilian_templates = [self._create_mesh(i, civil=True) for i in range(4)]
        self.strike_placard = _YardWorker.make_placard(
            harbor_scene, localized_text('yard_worker.init.text_line.1'), 0.85, 'E5DEC0', '954D3F'
        )
        self.crew_panel = []
        self.scene_staff = {}
        self.workwear_templates = {}
        self.theft_scene = _TheftScene(self)
        self.protection_officers = [_YardWorker(self, 70 + i, role='safety' if i == 0 else 'guard') for i in range(3)]
        for i, p in enumerate(self.protection_officers):
            self.harbor_scene._add_scene_text(
                localized_text('yard_people.init.text_line.1')
                if i == 0
                else localized_text('yard_people.init.text_line.2'),
                (0, 0, 2.2),
                0.13,
                'F5E8BF',
                parent_node=p.object_node,
            )
            p.object_node.hide()
        self.protest_attendance = ProtestAttendance(self)
        self.current_state = None
        self.yard_game = None
        self.activity_plan = {}
        self.activity_plan_until = -1.0
        self.shift_day = None
        self.shift_started = 0.0
        self.executed_shift = None
        self.shift_breaks = {}
        self.next_break = 0.0
        messages = (
            localized_text('yard_people.init.messages.1'),
            localized_text('yard_people.init.messages.2'),
            localized_text('yard_people.init.messages.3'),
        )
        self.environmental_protesters = []
        for row, (x, y) in enumerate(self.PROTEST_ROWS):
            for column in range(self.PROTEST_COLUMNS):
                index = row * self.PROTEST_COLUMNS + column
                person = _YardWorker(self, 100 + index, messages[index % len(messages)])
                person.object_node.hide()
                self.environmental_protesters.append((person, x + column * self.PROTEST_SPACING, y))
        self._reset_protest_scene()
        self.worksite_markers = []
        for b in range(4):
            m = _HarborMesh()
            # Moveable marker for access to the work area.
            m.add_box(0, 0, 0, 0.28, 0.28, 0.055, '4B5050')
            m.add_tube((0, 0, 0.05), (0, 0, 0.64), 0.095, 'DB7842', 8, 0.062)
            m.add_tube((0, 0, 0.34), (0, 0, 0.44), 0.084, 'FFF0CF', 8, 0.079)
            node = m.attach_mesh(self.scene_root_node, 'Workstation marker ' + str(b + 1))
            node.setPos(self._dock_walkway_x(b) - 0.79, 2.55, 1.71)
            self.worksite_markers.append(node)

    def _dock_walkway_x(self, b):
        return self.harbor_scene.pontoon_x(b)

    def inspect(self, index, g):
        if not isinstance(index, int) or not 0 <= index < len(self.crew_panel):
            return None
        p = self.crew_panel[index]
        if p.duty_assignment is None or p.object_node.isHidden():
            return None
        name = (
            self._WORKER_GIVEN_NAMES[p.n % len(self._WORKER_GIVEN_NAMES)]
            + ' '
            + self._WORKER_SURNAMES[(p.n * 3 + p.n // len(self._WORKER_GIVEN_NAMES)) % len(self._WORKER_SURNAMES)]
        )
        if p.scene_role is not None:
            assignment = p.scene_assignment
            job = self.yard_projects.get(assignment['job_id'])
            activity = assignment['activity']
            if p.yielding_to_traffic:
                activity = localized_text('npc.traffic')
            elif p.is_walking:
                activity = localized_text('npc.on_route').format(activity=activity)
            return dict(
                name=name,
                trade=assignment['trade'],
                activity=activity,
                location=assignment['location'],
                project=job['name'] if job else localized_text('yard_people.inspect.project.1'),
                progress=g.progress_fraction(job) if job else 0.0,
                blocker='',
                job_id=job['id'] if job else None,
            )
        _, loc, b, _, jid = p.duty_assignment
        j = self.yard_projects.get(jid)
        _, visible_activity, blocker_caption = self._crew_activity_pose(p)
        if p.is_walking:
            visible_activity = localized_text('npc.on_route').format(activity=visible_activity)
        location = localized_text('yard_people.inspect.location_text.1')
        if loc == 'slipway':
            location = f'{localized_text("yard_app.update_tooltip.location.1")} {b + 1:02d}'
        elif loc == 'dock':
            location = f'{localized_text("yard_app.update_tooltip.location.2")} {b + 1:02d}'
        elif loc == 'drydock':
            location = localized_text('growth_ui.land_dry_dock')
        if p.current_intent[0] in ('fire', 'incident'):
            location = localized_text('npc.assembly')
        elif p.current_intent[0] == 'receive':
            location = localized_text('npc.receiving_area')
        elif p.current_intent[0] == 'meal_break' and not p.target_point:
            location = 'Canteen' if p.current_intent[1][0] == 'canteen' else 'Café'
        visible_designation = {
            'temporary_assignment': localized_text('inspect.role_name.get.temporary.1'),
            'intern_assignment': localized_text('inspect.role_name.get.intern.1'),
        }.get(p.category_pick)
        crew_trade_panel = ROLES[p.trade]['label']
        if visible_designation:
            crew_trade_panel = visible_designation + ' · ' + crew_trade_panel
        if p.workshop_inside:
            key, index = p.workshop_inside
            shop_name = self.harbor_scene.SHOP_DISPLAY_NAMES.get(key, 'Shipbuilding hall')
            location = f'{shop_name} · bay {index + 1}'
        return dict(
            name=name,
            trade=crew_trade_panel,
            activity=visible_activity,
            location=location,
            project=j['name'] if j else localized_text('yard_people.inspect.project.1'),
            progress=g.progress_fraction(j) if j else 0.0,
            blocker=blocker_caption,
            job_id=j['id'] if j else None,
        )

    def pick(self, mouse):
        "Hit-test the projected silhouette in screen pixels at the current zoom."
        if mouse is None or self.scene_root_node.isHidden():
            return None
        w, h = self.app.interface_size()
        view_lens = self.app.camNode.getLens()
        hits = []
        for p in self.crew_panel:
            if not p.duty_assignment or p.object_node.isHidden():
                continue
            base = self.app.cam.getRelativePoint(p.object_node, Point3(0, 0, 0))
            top_offset = self.app.cam.getRelativePoint(p.object_node, Point3(0, 0, 1.87))
            a, b = Point2(), Point2()
            if base.y <= 0 or not view_lens.project(base, a) or not view_lens.project(top_offset, b):
                continue
            height = abs(b.y - a.y) * h / 2
            dx = (mouse.x - (a.x + b.x) / 2) * w / 2
            dy = (mouse.y - (a.y + b.y) / 2) * h / 2
            if abs(dx) <= max(4, 0.25 * height) and abs(dy) <= max(5, 0.57 * height):
                hits.append((dx * dx + dy * dy * 0.12, base.y, p.n))
        return min(hits)[2] if hits else None

    def update(self, t, dt, game):
        self.theft_scene.update(t, dt, game)
        if self.yard_game is not game:
            self.protest_attendance.reset()
        for i, p in enumerate(self.protection_officers):
            if i == 1 and 'guard' in self.protest_attendance.responding:
                continue
            active = game._check_open() and (game.safety_expert if i == 0 else game.guard_count >= i)
            p.object_node.show() if active else p.object_node.hide()
            if active:
                x, y, z, heading, walking = self._protection_position(i, t, game)
                p.object_node.setPos(x, y, z)
                p.object_node.setH(heading)
                handheld = 'rugged_tablet' if i == 0 and not walking and not game.fire_days_remaining() else None
                p.pose_worker(dt, t, walking, 'walk_pose' if walking else 'review_pose', handheld=handheld)
        if self.yard_game is not game:
            for p in self.crew_panel:
                p.object_node.removeNode()
            self.crew_panel = []
            self.scene_staff.clear()
            self.current_state = self.previous_operation_layout = None
            self.activity_plan_until = -1.0
            self.yard_game = game
            self.shift_day = None
            self.shift_breaks.clear()
            self.next_break = t + self.BREAK_START_SECONDS
            if self.executed_shift and self.executed_shift[0] is not game:
                self.executed_shift = None
            self._reset_protest_scene()
        self._sync_protest_scene(t, dt, game.protest_active)
        self.yard_projects = {j['id']: j for j in game.jobs}
        reduced_safety = game.safety == 'reduced'
        attendance_records = tuple(
            (
                row['role'],
                row.get('kind'),
                row['start'],
                row['end'],
                game._absence_slot(row) if 'worker' in row else None,
            )
            for row in game.absences + game.temporary_staff
            if row['start'] <= game.day <= row['end']
        )
        career_roster = tuple(tuple(game.career_counts(role).values()) for role in game.specialists)
        current_state = (
            career_roster,
            attendance_records,
            tuple(game.backup_roles.values()),
            game.admin_employed('hr'),
            game.bays,
            reduced_safety,
            tuple(
                (j['id'], j['location'], j['bay'], tuple(j['crew'].values()), j['stage'], j['status'])
                for j in game.jobs
            ),
        )
        scene_state_changed = self.current_state != current_state
        if scene_state_changed:
            self._dispatch_staff(game)
            for b, node in enumerate(self.worksite_markers):
                node.show() if b < game.bays and not reduced_safety else node.hide()
            self.current_state = current_state
        workstations = tuple(tuple(game.shop_usage[key]) for key in self.harbor_scene.WORKSHOP_SITES)
        visual_capacity = tuple(self.harbor_scene.capacity_level_panel(key) for key in game.yard_capacity_levels)
        shutdown = workstations, visual_capacity, game.dry_dock_ready
        nova_rota = self.previous_operation_layout != shutdown
        if nova_rota:
            self.previous_operation_layout = shutdown
            for i, signal in enumerate(self.worksite_markers):
                signal.setX(self._dock_walkway_x(i) - 0.79)
        shipment_tracking_panel, vehicle_clearance, freight_load = self._update_shift_traffic()
        vessel_scene = getattr(self.app, 'vessel_scene', None)
        active_movements = tuple(jid for jid in self.yard_projects if vessel_scene and vessel_scene.motion_for(jid))
        propulsion_unit = self.harbor_scene.operations_panel.ongoing_engine_lift
        if propulsion_unit:
            active_movements += (propulsion_unit['lift_event']['job_id'],)
        construction_sites = tuple(self.harbor_scene.facility_construction_scene.active)
        signal = (
            game.day,
            active_movements,
            freight_load,
            game.weather,
            bool(game.fire_days_remaining()),
            game.strike,
            game._check_open(),
            getattr(self.app, 'ambient_people_limit', None),
            construction_sites,
        )
        if (
            scene_state_changed
            or nova_rota
            or not dt
            or t >= self.activity_plan_until
            or signal != getattr(self, 'shift_scene_signature', None)
        ):
            self.shift_scene_signature = signal
            self.activity_plan = self._schedule_staff_movement(game, active_movements, freight_load)
            self._reconcile_scene_staff(game, freight_load)
            self.activity_plan_until = t + 0.35
        doors = self.harbor_scene.workshop_doors
        self.shop_shift_open = doors.on_shift(game)
        bookings = doors.frame_stations(game)
        self.active_shop_bookings = bookings
        self.active_shop_posts = {}
        for station, jid in sorted(bookings.items(), key=lambda row: row[0][0] == 'workshop'):
            if station[0] != 'warehouse':
                self.active_shop_posts.setdefault(jid, []).append(station)
        self._update_shift_life(t, game)
        self.protest_attendance.prepare(game, t, dt)
        self._prepare_pedestrians(game)
        self._recover_pedestrian_overlaps(game, shipment_tracking_panel, vehicle_clearance)
        self.protest_attendance.update(game, t, dt, shipment_tracking_panel)
        for p in self.crew_panel:
            if not p.duty_assignment or p.object_node.isHidden():
                continue
            if p.scene_role is not None:
                self._animate_scene_staff(p, game, t, dt, shipment_tracking_panel)
                continue
            current_intent = self._shift_intent(p, self._crew_activity_intent(p, game), t)
            if p.current_intent != current_intent or nova_rota:
                p.current_intent = current_intent
                if p.initial_shift_position:
                    # An opened or loaded game represents a shift already in progress.
                    if current_intent[0] in shop_floor.SHOP_ACTIONS:
                        p.workshop_inside = p.workshop_target = current_intent[1]
                        (p.x, p.y), p.current_heading = shop_floor.post(doors, p.workshop_inside)
                    elif (
                        p.current_project is not None
                        and p.duty_assignment[1] == 'slipway'
                        and current_intent[0] == 'work'
                    ):
                        p.x, p.y = self._crew_activity_destination(p)
                    self._pedestrian_place(p, p.x, p.y, self._crew_ground_height(p, game))
                    p.initial_shift_position = False
                p.activity_step = 0
                self._route_crew_member(p)
            self._animate_crew_worker(p, game, t, dt, shipment_tracking_panel)
