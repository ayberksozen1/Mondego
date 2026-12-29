"""Where the scene staff work: construction sites, sea-trial posts and their reconciliation each shift."""

import math

from yard_sim.catalogs.trades import TRIAL_CREW_ROLES
from yard_sim.resources import localized_text
from yard_sim.scene.quayside import QuayOperations
from yard_sim.weather import SEVERE_WEATHER


class _StaffAssignments:
    """Assign the scene staff to their posts and animate them there."""

    SITE_WORK = {
        'prepare': ('review_pose', 'clipboard'),
        'foundation': ('measure_pose', None),
        'structure': ('weld_pose', None),
        'finish': ('inspect_pose', 'clipboard'),
    }

    CONSTRUCTION_CREW_LIMIT = 12

    def _scene_staff_assignments(self, game, cargo):
        """Build a visual-only roster for outdoor support teams and visitors."""
        assignments = {}
        if self.activity_plan['activity_mode'] != 'normal' or game.weather == 'storm':
            return assignments
        jobs = sorted(self.yard_projects.values(), key=lambda job: job['id'])

        def add(
            key,
            outfit,
            trade,
            location,
            stops,
            activity,
            *,
            job=None,
            action='review_pose',
            campus=False,
            handheld=None,
            facing=None,
        ):
            assignments[key] = dict(
                outfit=outfit,
                trade=trade,
                location=location,
                stops=stops,
                activity=activity,
                job_id=job['id'] if job else None,
                action=action,
                campus=campus,
                handheld=handheld,
                facing=facing,
            )

        # Contractor figures work on their own sites. They do not use the ship crews' assignments.
        harbor = self.harbor_scene
        staffed = 0
        for identity, site in self.app._facility_worksites():
            spots = site.get('crew', ())
            if not spots or staffed >= self.CONSTRUCTION_CREW_LIMIT:
                continue
            x, y = spots[0]
            tx, ty, _ = site['target']
            phase = site['phase']
            if identity[0] != 'dry_dock':
                # Fast advancement may commission the building before we draw
                # its finish phase. Keep every stage outside the future wall.
                y = site['bounds'][1][0] - 0.72
                if phase == 'finish':
                    x = tx
            action, handheld = self.SITE_WORK[phase]
            add(
                ('construction', identity),
                'construction',
                localized_text('site.crew'),
                site['name'],
                ((x, y),),
                localized_text(f'site.work.{phase}'),
                action=action,
                handheld=handheld,
                campus=y >= harbor.ROAD_RAMP_END_Y,
                facing=math.degrees(math.atan2(x - tx, ty - y)),
            )
            staffed += 1

        for bay, canoe, activity in self.app.vessel_scene.canoe_berth_activity(self.app.elapsed):
            x = self._dock_walkway_x(bay)
            y = self.harbor_scene.bay_position(bay)[1]
            location = f'Pontoon {bay + 1:02d}'
            task = 'Handling the shore line'
            if activity == 'departure':
                # The stern line clears after the line assigned to this worker.
                task = (
                    'Casting off the mooring lines'
                    if self.app.vessel_scene.canoe_shore_line(bay)
                    else 'Watching the vessel depart'
                )
            add(
                ('canoe_line', bay),
                'logistics',
                'Mooring crew',
                location,
                ((x - 0.04, y + 1.04),),
                task,
                job=canoe,
                action='mooring_pose',
            )
            if activity != 'incoming':
                add(
                    ('canoe_handover', bay),
                    'visitor',
                    'Handover representative',
                    location,
                    ((x - 0.03, y + 2.51),),
                    'Checking the delivery paperwork',
                    job=canoe,
                    action='review_pose',
                    handheld='clipboard',
                )

        if game.naval_security_status()['active']:
            for slot, stops in enumerate(self.NAVAL_PATROL_ROUTES):
                add(
                    ('naval_patrol', slot),
                    'naval_patrol',
                    localized_text('patrol.role'),
                    localized_text('patrol.location'),
                    stops,
                    localized_text('patrol.activity'),
                    action='inspect_pose',
                )

        assigned = [job for job in jobs if job['engineer']]
        for slot in range(min(game.engineers, self.ARCHITECT_REPRESENTATIVES)):
            job = assigned[slot] if slot < len(assigned) else None
            facing = None
            if job is None:
                worksite, location = (15.03 + slot * 0.98, QuayOperations.EAST_APRON_SOUTH - 0.17), 'Harbor office'
            elif job['location'] == 'slipway':
                bay = job['bay']
                x, y, _ = harbor.cradle_position(bay)
                # Review drawings from the apron next to the assigned cradle.
                worksite = x + 5.25, y - 1.10
                location = f'{localized_text("yard_app.update_tooltip.location.1")} {bay + 1:02d}'
                facing = 90.0
            else:
                worksite, location = self._staff_observation_point(job, slot)
            x, y = worksite
            # Keep observation stops out of the workshop and shelter exit lanes.
            if job is None:
                # The strip between the expanded office and the freight lane is narrow.
                end = x + 0.32, QuayOperations.EAST_APRON_SOUTH
            else:
                end = (x, y + 0.46) if job['location'] == 'slipway' else (x + 0.52, y)
            add(
                ('architect', slot),
                'architect',
                localized_text('engineer.ship'),
                location,
                ((x, y), end),
                'Reviewing project drawings' if job else 'Checking work orders',
                job=job,
                handheld='design_tablet',
                facing=facing,
            )

        if game.weather not in SEVERE_WEATHER:
            self._add_trial_posts(game, jobs, add)

        research = game.research_program
        if research and game.research_level:
            for slot in range(min(research['engineers'], self.RESEARCH_REPRESENTATIVES)):
                x = -27.4 + slot * 1.78
                add(
                    ('research', slot),
                    'architect',
                    'R&D engineer',
                    'Research campus',
                    ((x, 37.98), (x + 0.57, 38.05)),
                    'Reviewing research results' if research['active'] else 'Preparing lab work',
                    campus=True,
                    handheld='design_tablet',
                )

        limit = getattr(self.app, 'ambient_people_limit', len(self.VISITOR_ROUTES))
        if game.weather in SEVERE_WEATHER or game.weather in ('light_rain', 'heavy_rain'):
            limit = min(limit, 2)
        for key, title, location, stops, activity, outfit in self.VISITOR_ROUTES[:limit]:
            handheld = {'liaison': 'clipboard', 'courier': 'document_wallet'}.get(key)
            if key == 'supplier' and cargo is not None:
                activity = 'Checking an incoming shipment'
                handheld = 'rugged_tablet'
            add(('visiting', key), outfit, f'Visiting staff · {title}', location, stops, activity, handheld=handheld)
        return assignments

    def _add_trial_posts(self, game, jobs, add):
        booked = sorted(
            (job for job in jobs if job['engineering']['survey_due']),
            key=lambda job: (job['engineering']['survey_due'], job['id']),
        )
        for station, (role, info) in enumerate(TRIAL_CREW_ROLES.items()):
            count = game.trial_crew.get(role, 0)
            if not count:
                continue
            if role == 'diver':
                # A diver may be reserved well before launch. Hull checks take place
                # at the wet berth or alongside a hauled-out service vessel.
                work = [
                    job
                    for job in jobs
                    if game.trial_diver_assigned(job) and (job['location'] == 'dock' or job.get('refit'))
                ]
            else:
                work = [job for job in booked if role in game.trial_crew_requirements(job)]
                if work:
                    earliest = work[0]['engineering']['survey_due']
                    work = [job for job in work if job['engineering']['survey_due'] == earliest]
            by_id = {job['id']: job for job in work[:count]}
            # Keep assigned people at their own stations when a colleague is
            # released. The simulation stores counts, not named crew identities.
            roster = {}
            for key, actor in self.scene_staff.items():
                if key[:2] == ('trial', role) and not actor.object_node.isHidden() and actor.current_project in by_id:
                    roster[key] = by_id.pop(actor.current_project)
            open_jobs = iter(by_id.values())
            for i in range(count):
                if len(roster) == count:
                    break
                key = ('trial', role, i) if i else ('trial', role)
                if key not in roster:
                    roster[key] = next(open_jobs, None)
            for key, job in roster.items():
                i = key[2] if len(key) == 3 else 0
                if job is None:
                    point = (27.22 + station * 0.95, 3.84 + i * 0.98)
                    location, facing = 'Sea trial check-in', -140.0
                    activity = localized_text('diver.npc_gear') if role == 'diver' else 'Checking trial equipment'
                    action, handheld = 'inspect_pose', None
                else:
                    point, location, facing = self._trial_post(job, station)
                    activity, action, handheld = self.TRIAL_DUTIES[role]
                    if role == 'diver' and job['location'] != 'dock':
                        activity = 'Checking gear beside the hauled-out hull'
                add(
                    key,
                    role,
                    info['label'],
                    location,
                    (point,),
                    activity,
                    job=job,
                    action=action,
                    handheld=handheld,
                    facing=facing,
                )

    TRIAL_DUTIES = {
        'captain': ('Reviewing the trial passage plan', 'review_pose', 'clipboard'),
        'marine_engineer': ('Checking the propulsion test sheet', 'review_pose', 'rugged_tablet'),
        'deckhand': ('Checking the mooring line', 'line_check_pose', None),
        'diver': ('Checking dive equipment beside the hull', 'dive_gauge_pose', None),
    }

    def _trial_post(self, job, station):
        harbor = self.harbor_scene
        bay = job['bay']
        if job['location'] == 'slipway':
            x, y, _ = harbor.cradle_position(bay)
            return (x + 5.25, y + 1.12 * station), f'Slipway {bay + 1:02d}', 90.0
        if job['location'] == 'drydock':
            return (harbor.DRY_DOCK_X - 7.40, -4.1 + 1.15 * station), 'Dry dock service walkway', -90.0
        if harbor.berth_site(job, bay) == 'deep_berth':
            # Cross between piles and bollards, keeping the inshore traffic lane open.
            dy = (0.90, -1.60, 3.20, -4.50)[station]
            return (harbor.DEEP_PIER_X + self.DEEP_PIER_LANE_OFFSET, harbor.MEGA_QUAY[1] + dy), 'Deep-water pier', -90.0
        y = harbor.bay_position(bay)[1]
        dy = (1.66, -0.71, 2.85, -1.99)[station]
        return (harbor.pontoon_x(bay) + 0.21, y + dy), f'Pontoon {bay + 1:02d}', -90.0

    def _reconcile_scene_staff(self, game, cargo):
        level = self.harbor_scene.capacity_level_panel('dock')
        previous_level = getattr(self, '_trial_dock_level', level)
        self._trial_dock_level = level
        assignments = self._scene_staff_assignments(game, cargo)
        for key, worker in self.scene_staff.items():
            if level != previous_level and key[0] == 'trial' and worker.y < 2.2:
                # The renderer replaces the whole finger pier on upgrade. Preserve
                # lateral footing, then calculate the route on the commissioned layout.
                for bay in range(game.bays):
                    old_x = self.harbor_scene.pontoon_x(bay, dock_level=previous_level)
                    if abs(worker.x - old_x) <= 0.51:
                        worker.x += self.harbor_scene.pontoon_x(bay, dock_level=level) - old_x
                        break
            if key not in assignments:
                if (
                    key[0] == 'construction'
                    and key[1][0] != 'dry_dock'
                    and not worker.object_node.isHidden()
                    and self.activity_plan['activity_mode'] == 'normal'
                    and game.weather != 'storm'
                    and game.facility_construction_site(*key[1]) is None
                ):
                    if 'leave_by' not in worker.scene_assignment:
                        self._leave_construction_site(worker)
                    continue
                worker.object_node.hide()
                worker.duty_assignment = None
        for key, assignment in assignments.items():
            worker = self.scene_staff.get(key)
            if worker is None:
                spawn = assignment['stops'][0]
                if key[0] == 'canoe_line' and assignment['activity'] == 'Handling the shore line':
                    launch = self.app.vessel_scene.motion_for(assignment['job_id'])
                    if launch:
                        spawn = (spawn[0], -0.44)
                worker = self._create_crew_member(assignment['outfit'], 0, spawn=spawn)
                worker.scene_role = key
                worker.scene_assignment = None
                self.scene_staff[key] = worker
            previous = worker.scene_assignment
            pier_changed = key[0] == 'trial' and previous_level != level
            if (
                previous is None
                or previous['stops'] != assignment['stops']
                or worker.object_node.isHidden()
                or pier_changed
            ):
                worker.scene_assignment = assignment
                worker.activity_step = int(previous is None and key[0] == 'naval_patrol')
                self._route_scene_staff(worker)
            else:
                worker.scene_assignment = assignment
            worker.current_project = assignment['job_id']
            # These roles have a clickable profile and do not join the model's trade roster.
            worker.duty_assignment = ('scene_role', 'quay', 0, 0, worker.current_project)
            worker.object_node.show()

    def _leave_construction_site(self, worker):
        assignment = worker.scene_assignment
        x, y = assignment['stops'][0]
        approach = self.harbor_scene.ROAD_RAMP_END_Y + 0.22 if assignment['campus'] else 4.1
        destination = x, max(approach, y - 1.9)
        worker.scene_assignment = dict(
            assignment,
            stops=(destination,),
            action='walk_pose',
            activity=localized_text('site.crew_leaving'),
            handheld=None,
            facing=None,
            leave_by=self.app.elapsed + 7.0,
        )
        self._set_worker_route(worker, (destination,), destination)

    def _route_scene_staff(self, worker):
        stops = worker.scene_assignment['stops']
        destination = stops[worker.activity_step % len(stops)]
        origin = worker.x, worker.y
        route = []
        if worker.scene_role[0] == 'trial':
            route = self._quay_route(origin, destination) if math.dist(origin, destination) > 0.04 else []
        elif not worker.scene_assignment['campus'] and math.dist(origin, destination) > 4.0:
            route.extend(self._plan_land_route(origin, destination))
        self._set_worker_route(worker, route + [destination], destination)

    def _animate_scene_staff(self, worker, game, t, dt, traffic):
        assignment = worker.scene_assignment
        if 'leave_by' in assignment and (not worker.target_point or t >= assignment['leave_by']):
            worker.object_node.hide()
            worker.duty_assignment = None
            return
        worker.is_walking = worker.yielding_to_traffic = False
        if worker.target_point:
            worker.is_walking = self._pedestrian_step(worker, dt, self.SHIFT_WALK_SPEED[game.shift], traffic)
        else:
            worker.wait_time += dt
            if worker.wait_time >= 3.75 + 0.66 * (worker.n % 5):
                worker.activity_step += 1
                self._route_scene_staff(worker)
        ground = (
            self.harbor_scene.SHORE_GROUND_HEIGHT if assignment['campus'] else self._crew_ground_height(worker, game)
        )
        worker.object_node.setPos(worker.x, worker.y, ground)
        task = 'walk_pose' if worker.is_walking else assignment['action']
        facing = -90.0 if task == 'mooring_pose' else assignment['facing']
        if facing is not None and not worker.is_walking:
            worker.current_heading += ((facing - worker.current_heading + 180.0) % 360.0 - 180.0) * min(1.0, dt * 7.0)
        worker.object_node.setH(worker.current_heading)
        worker.visible_activity = task
        handheld = assignment['handheld']
        if worker.yielding_to_traffic and handheld != 'document_wallet':
            handheld = None
        if assignment['action'] == 'mooring_pose':
            fleet = self.app.vessel_scene
            line = (
                fleet.canoe_shore_line(worker.scene_role[1])
                if task == 'mooring_pose' and not worker.target_point
                else None
            )
            worker.visible_activity, grip = worker.pose_mooring(dt, t, worker.is_walking, line)
            if line is not None:
                fleet.hold_canoe_line(worker.scene_role[1], grip, line=line)
        else:
            worker.pose_worker(dt, t, worker.is_walking, task, handheld=handheld)
