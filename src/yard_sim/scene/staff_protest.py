"""The protest crowd at the yard gate."""

import math


class _StaffProtest:
    """Form, move and disperse the protest crowd."""

    def _reset_protest_scene(self):
        self.protest_active_time = 0.0
        self.protest_positions = [None] * len(self.environmental_protesters)
        for person, _, _ in self.environmental_protesters:
            person.object_node.hide()

    def _protest_row_attendance(self, row):
        if self.protest_active_time <= self.PROTEST_FORMATION_SECONDS:
            return self.PROTEST_COLUMNS
        period, offset = self.PROTEST_TURNOVER[row]
        phase = (self.protest_active_time - self.PROTEST_FORMATION_SECONDS + offset) % period
        if 11.0 <= phase < 26.0:
            return 3
        if 6.0 <= phase < 31.0 or 36.0 <= phase < 41.0:
            return 4
        return self.PROTEST_COLUMNS

    def _move_protest_row(self, row, attendance, step):
        first = row * self.PROTEST_COLUMNS
        end = first + self.PROTEST_COLUMNS
        pivot = end - attendance
        entry = self.PROTEST_SIDEWALK_ENTRY
        gap = self.PROTEST_QUEUE_GAP
        positions = self.protest_positions
        # The nearest residents leave first, freeing the way to the public sidewalk.
        ahead = None
        for index in range(first, pivot):
            if positions[index] is None:
                continue
            edge = entry if ahead is None else ahead + gap
            x = max(edge, positions[index] - step)
            positions[index] = ahead = x if x > entry else None
        # The farthest slot fills first and followers wait for safe space at the entrance.
        ahead = None
        for index in range(end - 1, pivot - 1, -1):
            _, home_x, _ = self.environmental_protesters[index]
            limit = home_x if ahead is None else min(home_x, ahead - gap)
            if limit < entry:
                break
            x = positions[index]
            positions[index] = ahead = min(limit, (entry if x is None else x) + step)
        return pivot

    def _sync_protest_scene(self, t, dt, active):
        self.protest_active_time = self.protest_active_time + dt if active else 0.0
        step = dt * self.PROTEST_WALK_SPEED
        row_pivots = tuple(
            self._move_protest_row(row, self._protest_row_attendance(row) if active else 0, step)
            for row in range(len(self.PROTEST_ROWS))
        )
        smooth = self.harbor_scene._ease_motion
        z = self.harbor_scene.SHORE_GROUND_HEIGHT
        reporter = self.protest_attendance.interview_target() if active else None
        for index, (person, home_x, home_y) in enumerate(self.environmental_protesters):
            position = self.protest_positions[index]
            if position is None:
                person.object_node.hide()
                continue
            row, column = divmod(index, self.PROTEST_COLUMNS)
            was_hidden = person.object_node.isHidden()
            settled = smooth(position, home_x - 0.38, home_x)
            shuffle_phase = (t + 3.41 * index) % (8.6 + 0.58 * (index % 4))
            sidestep = smooth(shuffle_phase, 2.47, 3.30) - smooth(shuffle_phase, 6.6, 7.5)
            x = position + (0.18 if column % 2 == 0 else -0.18) * sidestep * settled
            # Sidesteps stay on the outside of each row's walking lane.
            y = home_y + (0.095 if row else -0.095) * sidestep * settled
            is_walking = was_hidden or (dt > 0.0 and math.hypot(person.x - x, person.y - y) > 0.039 * dt)
            wants_spot = index >= row_pivots[row]
            entry_heading = -90.0 if wants_spot else 90.0
            facing = (169.0, 203.0, 177.0, 148.0, 195.0)[column] + 5.0 * math.sin(t * 0.82 + index)
            if reporter and index == len(self.environmental_protesters) - 1:
                facing = math.degrees(math.atan2(x - reporter[0], reporter[1] - y))
            target = facing if wants_spot and position >= home_x - 0.10 else entry_heading
            if was_hidden:
                person.current_heading = entry_heading
            else:
                turn = (target - person.current_heading + 180.0) % 360.0 - 180.0
                person.current_heading += turn * min(1.0, dt * 5.8)
            person.x, person.y = x, y
            person.object_node.setPos(x, y, z)
            person.object_node.setH(person.current_heading)
            person.object_node.show()
            person.protest_sign.show()
            cadence = (6.20, 9.30, 7.75, 11.0)[index % 4]
            chant = (t + index * 1.93) % cadence
            rally = smooth(chant, 0.42, 1.26) * (1.0 - smooth(chant, 2.40, 3.48))
            strength = (0.94, 0.47, 0.81, 0.60)[index % 4]
            holding = 0.12 + strength * 0.87 * rally * settled
            emphasis = (1.0 if column in (1, 4) else 0.31) * rally * settled
            person.visible_activity = 'walk_pose' if is_walking else 'protest_pose'
            person.pose_with_placard(dt, t, is_walking, holding, emphasis)
