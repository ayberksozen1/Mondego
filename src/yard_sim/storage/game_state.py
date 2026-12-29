"""Save, restore and validate the complete shipyard state."""

import copy
import json
import math
import os
import tempfile
from hashlib import sha256
from pathlib import Path

from yard_sim.catalogs.campaign import DEVELOPER_CASH_RESERVE, DIFFICULTY_LEVELS, MAX_OPEN_OFFERS, RULESETS
from yard_sim.catalogs.contracts import OFFER_MODES, YARD_FOCUS
from yard_sim.catalogs.engineering import MARINE_BATTERY_PACKS
from yard_sim.catalogs.facilities import (
    BUILDINGS,
    MEGA_YARD,
    SUBMARINE_RESEARCH,
    SUBMERSIBLES,
    UPGRADES,
    YARD_CAPACITY_TIERS,
    YARD_GROWTH_GOALS,
)
from yard_sim.catalogs.management import YARD_DISRUPTIONS
from yard_sim.catalogs.materials import ENGINE_MODELS, RESOURCE_INFO
from yard_sim.catalogs.policies import POLICY_LABELS, POLICY_TOTAL_FIELDS, SHIFTS
from yard_sim.catalogs.safety import (
    CAMPAIGN_SAFETY_BASELINE,
    MAINTENANCE_PLAN_DAYS,
    NON_CAMPAIGN_SAFETY_BASELINE,
    PLANNED_MAINTENANCE_HOURS,
)
from yard_sim.catalogs.scheduling import (
    CRANE_SHIFT_HOURS,
    CRANE_SHIFT_START,
    YARD_CRANES,
    _planning_counters,
)
from yard_sim.catalogs.suppliers import STOCK_THRESHOLD_MAX
from yard_sim.catalogs.sustainability import PERIMETER_PLANTING
from yard_sim.catalogs.trades import (
    INSPECTION_PREMIUM,
    ROLES,
    SCHEDULING_POLICIES,
    ZONE_NAMES,
)
from yard_sim.catalogs.vessels import (
    BOAT_TYPES,
    REFIT_PROFILES,
)
from yard_sim.catalogs.waste import TANKER_LEAD, TANKER_VOLUMES
from yard_sim.presentation.weather import _season_and_date
from yard_sim.resources import localized_text
from yard_sim.storage.schema import campaign_fields, has_save_fields
from yard_sim.weather import WEATHER_FACTORS


def _fail():
    """Reject a save that breaks a bound or a consistency rule."""
    raise ValueError(localized_text('game.validated_dict.fail.1'))


def _number_in(v, low=0, high=1e15):
    """Return whether a value is a finite int or float within the bounds."""
    return type(v) in (float, int) and math.isfinite(v) and low <= v <= high


def _int_in(v, low=0, high=10**10):
    """Return whether a value is an int (not a bool or float) within the bounds."""
    return type(v) is int and low <= v <= high


def _numeric_map(value, keys, bound=1e15):
    """Return whether a mapping has exactly the given keys and bounded non-negative numbers."""
    return isinstance(value, dict) and set(value) == set(keys) and all(_number_in(v, 0, bound) for v in value.values())


def _crew_ok(crew, n):
    """Return whether a crew maps every trade to a head count and adds up to the given total."""
    return (
        isinstance(crew, dict)
        and set(crew) == set(ROLES)
        and all(_int_in(v, 0, 30) for v in crew.values())
        and sum(crew.values()) == n
    )


class PersistenceOperations:
    """`Game` mixin that converts a campaign to and from its save format, checks a
    loaded save and reads and writes save files.
    """

    def to_dict(self):
        """The whole campaign as a JSON-compatible dictionary with the save format version."""
        data = copy.deepcopy(campaign_fields(vars(self)))
        data['version'] = type(self).VERSION
        return data

    @classmethod
    def from_dict(cls, data):
        """Build a campaign from save data: detach the session extras, then validate."""
        try:
            harbor_minute = None
            if isinstance(data, dict) and type(data.get('version')) is int:
                if data['version'] != cls.VERSION:
                    raise ValueError(
                        localized_text('save.unsupported_format').format(found=data['version'], expected=cls.VERSION)
                    )
                data, harbor_minute = cls._split_session_extras(data)
            game = cls._validated_dict(data)
            if harbor_minute is not None:
                game._saved_harbor_clock = game.day, harbor_minute
            return game
        except (KeyError, IndexError, TypeError, AttributeError, StopIteration, OverflowError, RecursionError) as exc:
            raise ValueError(localized_text('game.from_dict.1')) from exc

    @classmethod
    def _split_session_extras(cls, data):
        """Detach the checkpoint list and harbour clock stored beside the campaign fields."""
        harbor_minute = None
        if 'manual_save_checkpoints' in data or 'harbor_clock_minute' in data:
            data = data.copy()
            data.pop('manual_save_checkpoints', None)
            if 'harbor_clock_minute' in data:
                harbor_minute = cls._validate_harbor_minute(data.pop('harbor_clock_minute'))
        return data, harbor_minute

    @classmethod
    def _validated_dict(cls, data):
        "Load JSON after validating bounds and consistency."
        if (
            not isinstance(data, dict)
            or not _int_in(data.get('version'), cls.VERSION, cls.VERSION)
            or not has_save_fields(data, cls)
        ):
            _fail()
        cls._validate_campaign_options(data)
        cls._validate_calendar_and_counters(data)
        cls._validate_yard_basics(data)
        cls._validate_policy_totals_and_weather(data)
        cls._validate_inventory(data)
        cls._validate_upgrades_and_stats(data)
        cls._validate_record_lists(data)
        ids = cls._contract_ids(data)
        ids += cls._design_queue_ids(data)
        cls._validate_berth_occupancy(data)
        cls._validate_shipments_and_ids(data, ids)
        cls._validate_log_and_history(data)
        result = cls.__new__(cls)
        vars(result).update(copy.deepcopy(campaign_fields(data)))
        result._validate_restored_records()
        if not result._timed_session_consistent() or not result._yard_performance_consistent():
            _fail()
        if result.TIDE_SCHEDULING_ENABLED:
            result.current = result._opening_tidal_current()
        return result

    @staticmethod
    def _validate_campaign_options(data):
        """Check the optional campaign settings: developer mode, shift override, goals and style."""
        if 'developer_mode' in data and (data['developer_mode'] is not True or data.get('timed_session') is not None):
            _fail()
        if 'scheduled_shift' in data:
            shift_override = data['scheduled_shift']
            if not isinstance(shift_override, str) or shift_override not in SHIFTS or shift_override == data['shift']:
                _fail()
        if 'first_delivery_guide_paused' in data and type(data['first_delivery_guide_paused']) is not bool:
            _fail()
        if 'growth_goal' in data and (
            not isinstance(data['growth_goal'], str) or data['growth_goal'] not in YARD_GROWTH_GOALS
        ):
            _fail()
        if 'yard_focus' in data and (not isinstance(data['yard_focus'], str) or data['yard_focus'] not in YARD_FOCUS):
            _fail()
        if 'difficulty_level' in data:
            difficulty = data['difficulty_level']
            if not isinstance(difficulty, str) or difficulty not in DIFFICULTY_LEVELS:
                _fail()
        if 'lighthouse_style' in data and not _int_in(data['lighthouse_style'], 0, 3):
            _fail()
        if 'ruleset' in data and (not isinstance(data['ruleset'], str) or data['ruleset'] not in RULESETS):
            _fail()

    @classmethod
    def _validate_calendar_and_counters(cls, data):
        """Check the day, seed, planting dates, serial numbers and the approved next-shift crew."""
        if not _int_in(data['day'], 1, 10000000) or not _int_in(data['seed'], -(10**12), 10**12):
            _fail()
        if 'planting_days' in data:
            dates = data['planting_days']
            if (
                not isinstance(dates, list)
                or len(dates) > len(PERIMETER_PLANTING)
                or not all(_int_in(day, 1, data['day']) for day in dates)
                or dates != sorted(dates)
            ):
                _fail()
        if not _int_in(data['last_refit_offer_day'], 0, data['day']):
            _fail()
        if not _int_in(data['serial'], 0, 10**9) or not _int_in(data['next_id'], 1, 10**9):
            _fail()
        if 'next_shift_crew' in data:
            approved = data['next_shift_crew']
            if (
                not isinstance(approved, dict)
                or set(approved) != {'day', 'projects'}
                or not _int_in(approved['day'], data['day'] + 1, data['day'] + 1)
            ):
                _fail()
            projects = approved['projects']
            if (
                not isinstance(projects, list)
                or not 1 <= len(projects) <= 6 + int(cls.MEGA_YARD_ENABLED)
                or not all(_int_in(ident, 1, data['next_id'] - 1) for ident in projects)
                or projects != sorted(set(projects))
            ):
                _fail()

    @classmethod
    def _validate_yard_basics(cls, data):
        """Check cash, debt, workforce, berths, policies, pollution and the buildings."""
        if not _number_in(data['cash'], -(10**15), 10**15) or not _number_in(data['debt'], 0, 400000):
            _fail()
        if data.get('developer_mode') and data['cash'] < DEVELOPER_CASH_RESERVE:
            _fail()
        if (
            not _int_in(data['workers'], 1, 30)
            or not _int_in(data['bays'], 2, 4)
            or not _int_in(data['reputation'], 0, 100)
        ):
            _fail()
        if data['shift'] not in SHIFTS:
            _fail()
        if data['safety_baseline'] not in (NON_CAMPAIGN_SAFETY_BASELINE, CAMPAIGN_SAFETY_BASELINE):
            _fail()
        if data['safety'] not in POLICY_LABELS['safety'] or data['environment'] not in POLICY_LABELS['environment']:
            _fail()
        if not _number_in(data['pollution'], 0, 100):
            _fail()
        if not isinstance(data['buildings'], dict) or set(data['buildings']) != set(BUILDINGS):
            _fail()
        if not all(_int_in(value, 0, BUILDINGS[key]['max_level']) for key, value in data['buildings'].items()):
            _fail()
        if not cls._support_buildings_consistent(data['support_buildings'], data['day']):
            _fail()

    @staticmethod
    def _validate_policy_totals_and_weather(data):
        """Check the policy totals against the elapsed days, the bankruptcy flag and the weather."""
        totals = data['policy_totals']
        if not isinstance(totals, dict) or totals.keys() != set(POLICY_TOTAL_FIELDS):
            _fail()
        elapsed = data['day'] - 1
        if not _int_in(totals['unsafe_days'], 0, elapsed):
            _fail()
        if not _int_in(totals['incidents'], 0, elapsed):
            _fail()
        if not _int_in(totals['savings'], 0, (120 + 40 * 30 + 240) * elapsed):
            _fail()
        if not _int_in(totals['restoration_cost'], 0, 450 * elapsed):
            _fail()
        if not _int_in(totals['reputation_lost'], 0, 4 * elapsed) or not _int_in(
            totals['reputation_gained'], 0, elapsed
        ):
            _fail()
        if type(data['bankrupt']) is not bool:
            _fail()
        if data['weather'] not in WEATHER_FACTORS or data['weather_factor'] != WEATHER_FACTORS[data['weather']]:
            _fail()
        if data['weather'] == 'snow' and _season_and_date(data['day'])[0] != 'winter':
            _fail()

    @staticmethod
    def _validate_inventory(data):
        """Check the stock ledgers and the reorder thresholds."""
        if not all(isinstance(data[field], dict) for field in ('inventory', 'stock_value', 'stock_quality')):
            _fail()
        if set(data['inventory']) != set(RESOURCE_INFO):
            _fail()
        if not all(_int_in(v, 0, 10**12) for v in data['inventory'].values()):
            _fail()
        thresholds = data['stock_thresholds']
        if (
            not isinstance(thresholds, dict)
            or set(thresholds) - set(RESOURCE_INFO)
            or not all(_int_in(limit, 1, STOCK_THRESHOLD_MAX) for limit in thresholds.values())
        ):
            _fail()

    @staticmethod
    def _validate_upgrades_and_stats(data):
        """Check the upgrade levels, the delivery statistics and the day's income and expense."""
        if not isinstance(data['upgrades'], dict) or set(data['upgrades']) != set(UPGRADES):
            _fail()
        if not all(_int_in(data['upgrades'][k], 0, UPGRADES[k]['max_level']) for k in UPGRADES):
            _fail()
        if data['bays'] != 2 + data['upgrades']['bay']:
            _fail()
        if not isinstance(data['stats'], dict) or set(data['stats']) != {'delivered', 'revenue', 'expenses', 'late'}:
            _fail()
        if not all(_number_in(v, 0, 10**15) for v in data['stats'].values()):
            _fail()
        if not _int_in(data['stats']['delivered'], 0, 10**9) or not _int_in(
            data['stats']['late'], 0, data['stats']['delivered']
        ):
            _fail()
        for key in ('_income', '_expense'):
            if not _number_in(data[key], 0, 10**15):
                _fail()

    @classmethod
    def _validate_record_lists(cls, data):
        """Check that each record list is a list of dictionaries within its length limit."""
        for key, limit in (
            ('offers', MAX_OPEN_OFFERS),
            ('jobs', 6 + int(cls.MEGA_YARD_ENABLED)),
            ('shipments', 10000),
            ('completed', 100000),
            ('log', 120),
            ('history', 180),
        ):
            if not isinstance(data[key], list) or len(data[key]) > limit:
                _fail()
            if not all(isinstance(item, dict) for item in data[key]):
                _fail()

    @classmethod
    def _contract_ids(cls, data):
        """Check every offer, active job and completed job and return their ids in order."""
        ids = []
        for key in ('offers', 'jobs', 'completed'):
            for item in data[key]:
                cls._validate_contract_identity(data, item)
                ids.append(item['id'])
                cls._validate_contract_terms(key, item)
                if 'work_factor' in item and data.get('ruleset') != 'simulation':
                    _fail()
                if key != 'offers':
                    cls._validate_job_progress(data, key, item)
                    if key == 'completed':
                        cls._validate_delivery_record(data, item)
        return ids

    @classmethod
    def _design_queue_ids(cls, data):
        """Check the signed new builds in design and procurement and return their ids."""
        if not cls.DESIGN_PHASE_ENABLED:
            if 'design_queue' in data:
                _fail()
            return []
        queue = data['design_queue']
        if not isinstance(queue, list) or len(queue) > cls.slipways + MEGA_YARD['dry_berths']:
            _fail()
        ids = []
        for entry in queue:
            if not isinstance(entry, dict) or set(entry) != {'job', 'signed_day', 'design_until', 'mode', 'pack'}:
                _fail()
            job = entry['job']
            if not isinstance(job, dict):
                _fail()
            cls._validate_contract_identity(data, job)
            cls._validate_contract_terms('design', job)
            if job.get('refit') or job['type'] not in BOAT_TYPES or 'customer_id' not in job or 'billing' not in job:
                _fail()
            if not _int_in(entry['signed_day'], 1, data['day']) or not _int_in(
                entry['design_until'], entry['signed_day'] + 1, entry['signed_day'] + 400
            ):
                _fail()
            if entry['mode'] not in OFFER_MODES or entry['pack'] not in (None, *MARINE_BATTERY_PACKS):
                _fail()
            if not cls._signed_projection_consistent(job.get('signed_projection'), entry['signed_day']):
                _fail()
            ids.append(job['id'])
        return ids

    @staticmethod
    def _validate_contract_identity(data, item):
        """Check a contract's required fields, id, dates and market terms."""
        required = {'id', 'type', 'name', 'price', 'due', 'expires'}
        if not required <= set(item):
            _fail()
        if not _int_in(item['id'], 1, data['next_id'] - 1):
            _fail()
        for date_key in ('offered_day', 'release_day'):
            if date_key in item and not _int_in(item[date_key], 1, 10**9):
                _fail()
        market_fields = {'market_tier', 'market_bonus', 'offer_reputation'}
        if market_fields & set(item):
            if not market_fields <= set(item):
                _fail()
            if not isinstance(item['market_tier'], str) or len(item['market_tier']) > 60:
                _fail()
            if not _number_in(item['market_bonus'], -10, 14) or not _int_in(item['offer_reputation'], 0, 100):
                _fail()

    @staticmethod
    def _validate_contract_terms(key, item):
        """Check a contract's vessel, refit terms, price and dates, and the fields offers must not carry."""
        if item['type'] not in BOAT_TYPES or not isinstance(item['name'], str) or len(item['name']) > 120:
            _fail()
        if 'refit' in item and (item['refit'] is not True or item['type'] not in REFIT_PROFILES):
            _fail()
        if 'refit_site' in item and (
            key != 'offers' or not item.get('refit') or item['refit_site'] not in ('dock', 'slipway', 'drydock')
        ):
            _fail()
        if key == 'offers' and 'refit_movement' in item:
            _fail()
        if (
            not _number_in(item['price'], 1, 10**9)
            or not _int_in(item['due'], 1, 10**9)
            or not _int_in(item['expires'], 1, 10**9)
        ):
            _fail()
        if key == 'offers' and 'signed_projection' in item:
            _fail()
        if (
            key == 'offers'
            and {'duration_trace', 'intermediate_check', 'quality_trace', 'quality_audit', 'superyacht_quality'}
            & item.keys()
        ):
            _fail()
        if key == 'offers' and {'mega_build', 'mega_refit', 'float_out_day'} & item.keys():
            _fail()
        if key == 'offers' and 'delivery_extension' in item:
            _fail()
        if key == 'offers' and 'acceptance_spend' in item:
            _fail()
        if 'work_factor' in item and (item.get('refit') or not _number_in(item['work_factor'], 0.1, 5)):
            _fail()

    @classmethod
    def _validate_job_progress(cls, data, key, item):
        """Check an accepted job's berth, inspection, stage, crew, projections and progress."""
        required_job = {
            'stage',
            'progress',
            'started',
            'workers',
            'status',
            'accepted_day',
            'bay',
            'inspection',
        }
        if not required_job <= set(item):
            _fail()
        if key == 'jobs' or item['bay'] is not None:
            if not _int_in(item['bay'], 0, data['bays'] - 1):
                _fail()
        if item['inspection'] not in ('none', 'pending', 'passed'):
            _fail()
        if item['status'] not in ('active', 'ready') or type(item['started']) is not bool:
            _fail()
        if (
            not _int_in(item['stage'], 0, 4)
            or not _int_in(item['workers'], 0, 30)
            or not _int_in(item['accepted_day'], 1, data['day'])
        ):
            _fail()
        if not cls._signed_projection_consistent(item.get('signed_projection'), item['accepted_day']):
            _fail()
        last_day = item.get('delivered_day', data['day']) if key == 'completed' else data['day']
        if 'delivery_extension' in item and (
            type(last_day) is not int or not cls._delivery_extension_consistent(item, last_day)
        ):
            _fail()
        if 'duration_trace' in item and not cls._duration_trace_consistent(item, last_day):
            _fail()
        if 'intermediate_check' in item and not cls._intermediate_consistent(item, last_day):
            _fail()
        if not _number_in(item['progress'], 0, 1000):
            _fail()
        if item['status'] == 'active':
            if item['inspection'] != 'none':
                _fail()
            if item['stage'] >= 4 or item['progress'] > cls.project_stages(item)[item['stage']]['effort']:
                _fail()
            if not item['started'] and item['progress'] != 0:
                _fail()
        elif item['stage'] != 4 or item['workers'] != 0 or item['progress'] != 0 or item['started']:
            _fail()

    @classmethod
    def _validate_delivery_record(cls, data, item):
        """Check a completed job's delivery day, late penalty and inspection premium."""
        if item['status'] != 'ready' or not {'delivered_day', 'penalty', 'premium'} <= set(item):
            _fail()
        if item['inspection'] == 'pending':
            _fail()
        if not _int_in(item['delivered_day'], item['accepted_day'], data['day']):
            _fail()
        if not _number_in(item['penalty'], 0, round(item['price'] * 0.2, 2)):
            _fail()
        earned = item['inspection'] == 'passed' and item['delivered_day'] <= cls.performance_due(item)
        expected_premium = round(item['price'] * INSPECTION_PREMIUM, 2) if earned else 0
        if not _number_in(item['premium'], expected_premium, expected_premium):
            _fail()

    @classmethod
    def _validate_berth_occupancy(cls, data):
        """Check that jobs occupy distinct berths within the yard's capacity and crew."""
        if len({(j['location'], j['bay']) for j in data['jobs']}) != len(data['jobs']):
            _fail()
        if (
            len(data['jobs']) > data['bays'] + cls.slipways + int(any(j['location'] == 'drydock' for j in data['jobs']))
            or sum(j['workers'] for j in data['jobs']) > data['workers']
        ):
            _fail()
        if data['stats']['delivered'] != len(data['completed']):
            _fail()

    @staticmethod
    def _validate_shipments_and_ids(data, ids):
        """Check the material shipments and that no id is used twice."""
        for item in data['shipments']:
            if not {'id', 'key', 'quantity', 'arrival', 'cost'} <= set(item):
                _fail()
            if not _int_in(item['id'], 1, data['next_id'] - 1):
                _fail()
            ids.append(item['id'])
            if (
                item['key'] not in RESOURCE_INFO
                or not _int_in(item['quantity'], 1, 100000)
                or not _int_in(item['arrival'], data['day'] + 1, 10**9)
                or not _number_in(item['cost'], 0, 10**12)
            ):
                _fail()
        if len(set(ids)) != len(ids):
            _fail()

    @classmethod
    def _validate_log_and_history(cls, data):
        """Check the yard log and the daily cash history."""
        for item in data['log']:
            if (
                not {'day', 'text'} <= set(item)
                or not _int_in(item['day'], 1, data['day'])
                or not isinstance(item['text'], str)
                or len(item['text']) > 1000
            ):
                _fail()
        for item in data['history']:
            if not {'day', 'cash', 'income', 'expense'} <= set(item) or not _int_in(item['day'], 1, data['day']):
                _fail()
            if (
                not _number_in(item['cash'], -(10**15), 10**15)
                or not _number_in(item['income'], 0, 10**15)
                or not _number_in(item['expense'], 0, 10**15)
            ):
                _fail()
            if 'shift_notes' in item and not cls._shift_notes_valid(item['shift_notes'], item['day'], data['next_id']):
                _fail()

    def _validate_restored_records(self):
        """Check the restored yard's cross-field consistency rules."""
        if not self._crane_repairs_consistent() or not self._bank_deposit_consistent():
            _fail()
        if not self._yard_assistant_consistent():
            _fail()
        if not self._loan_schedule_consistent() or not self._labor_disputes_consistent():
            _fail()
        research_days = [row['day'] for row in self.history if 'research_observation' in row]
        if research_days != sorted(set(research_days)) or not all(
            self._research_observation_consistent(row) for row in self.history
        ):
            _fail()
        if not self._yard_records_consistent() or not self._weekly_consistent():
            _fail()
        if not self._shift_recap_consistent():
            _fail()

    @staticmethod
    def _validate_harbor_minute(minute):
        if type(minute) is not int or not 0 <= minute < 1440:
            raise ValueError(localized_text('game.load.2'))
        return minute

    def saved_harbor_minute(self):
        """The harbour clock's minute saved with today's campaign, or the start of the crane shift."""
        day, minute = getattr(self, '_saved_harbor_clock', (None, None))
        return minute if self.day == day else CRANE_SHIFT_START * 60

    def save(self, path, *, manual_checkpoints=None, harbor_minute=None):
        """Write the campaign to a JSON file atomically, with its manual checkpoints and harbour clock."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                'w', encoding='utf-8', dir=path.parent, prefix=path.name + '.', suffix='.tmp', delete=False
            ) as handle:
                temporary = Path(handle.name)
                state = self.to_dict()
                minute = (
                    self.saved_harbor_minute() if harbor_minute is None else self._validate_harbor_minute(harbor_minute)
                )
                if minute != CRANE_SHIFT_START * 60:
                    state['harbor_clock_minute'] = minute
                if manual_checkpoints is not None:
                    state['manual_save_checkpoints'] = manual_checkpoints
                json.dump(state, handle, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
                handle.flush()
                if os.fstat(handle.fileno()).st_size > self.MAX_SAVE_BYTES:
                    raise ValueError(localized_text('game.load.1'))
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()

    @classmethod
    def load(cls, path):
        """Read a campaign from a save file."""
        return cls.load_with_manual_checkpoints(path)[0]

    @classmethod
    def load_with_manual_checkpoints(cls, path):
        """Read a save and its optional manual checkpoint references in one operation."""
        game, checkpoints, _ = cls.read_save_revision(path)
        return game, checkpoints

    @classmethod
    def read_save_revision(cls, path):
        """Validate one file image and identify the exact bytes that produced the yard."""
        try:
            with Path(path).open('rb') as handle:
                size = os.fstat(handle.fileno()).st_size
                if size > cls.MAX_SAVE_BYTES:
                    raise ValueError(localized_text('game.load.1'))
                data = handle.read(size)
                if len(data) != size or handle.read(1):
                    raise ValueError(localized_text('game.load.2'))
            revision = sha256(data).digest()
            text = data.decode('utf-8')
            del data
            state = json.loads(text)
            del text
            checkpoints = state.get('manual_save_checkpoints') if isinstance(state, dict) else None
            return cls.from_dict(state), checkpoints, revision
        except (KeyError, TypeError, OverflowError, RecursionError, json.JSONDecodeError) as exc:
            raise ValueError(localized_text('game.load.2')) from exc

    def _yard_records_consistent(self):
        """Check the yard's records area by area."""
        return (
            self._service_records_consistent()
            and self._yard_systems_consistent()
            and self._planning_totals_consistent()
            and self._upkeep_consistent()
            and self._pollution_and_stock_consistent()
            and self._job_records_consistent()
            and self._shared_resources_consistent()
            and self._crane_bookings_consistent()
            and self._yard_events_consistent()
            and self._safety_ledger_consistent()
        )

    def _service_records_consistent(self):
        """Check the waste station, economy start, trial crew, charging station and management."""
        if not self._waste_station_consistent():
            return False
        if self.ECONOMY_ENABLED and (type(self.economy_since) is not int or not 1 <= self.economy_since <= self.day):
            return False
        if not self._trial_crew_consistent():
            return False
        if not self._charging_station_consistent():
            return False
        if not self._leadership_consistent():
            return False
        if not self._admin_consistent():
            return False
        return bool(self._management_delegation_consistent(self.management_delegation))

    def _yard_systems_consistent(self):
        """Check the yard subsystems, capacity tiers, mega yard, facility orders and research."""
        if not (
            self._sustainable_consistent()
            and self._protection_consistent()
            and self._supply_consistent()
            and self._commercial_consistent()
            and self._workshops_consistent()
            and self._quality_environment_consistent()
        ):
            return False
        if not self._naval_security_consistent():
            return False
        if (
            not isinstance(self.yard_capacity_levels, dict)
            or set(self.yard_capacity_levels) != set(YARD_CAPACITY_TIERS)
            or not all(_int_in(n, 0, 2) for n in self.yard_capacity_levels.values())
        ):
            return False
        if not self._mega_state_consistent() or not self._breakwater_consistent():
            return False
        if not self._facility_orders_consistent():
            return False
        return bool(self._research_program_consistent())

    def _planning_totals_consistent(self):
        """Check the scheduling policy and the planning counters against the elapsed days."""
        if self.scheduling_policy not in SCHEDULING_POLICIES:
            return False
        if self.scheduling_policy != 'manual' and (self.priority_id or self.crane_reservation):
            return False
        totals = self.planning_totals
        if not isinstance(totals, dict) or set(totals) != set(_planning_counters()):
            return False
        if not all(_int_in(v) for v in totals.values()):
            return False
        days = totals['days']
        if days >= self.day or totals['crane_busy_days'] > days or totals['crane_wait_job_days'] > 6 * days:
            return False
        if (
            not totals['crane_hours_used']
            <= totals['crane_hours_available']
            <= YARD_CRANES * max(CRANE_SHIFT_HOURS.values()) * days
        ):
            return False
        if totals['crane_wind_wait_job_days'] > totals['crane_wait_job_days']:
            return False
        if totals['slipway_capacity_days'] != self.slipways * days:
            return False
        if not (2 * days <= totals['dock_capacity_days'] <= self.bays * days):
            return False
        return not any(totals[key + '_occupied_days'] > totals[key + '_capacity_days'] for key in ('dock', 'slipway'))

    def _upkeep_consistent(self):
        """Check fatigue, maintenance dates, facility upkeep, waterspouts and the maintenance plan."""
        if not (
            _number_in(self.fatigue, 0, 100)
            and _number_in(self.maintenance, 0, 100)
            and _int_in(self.service_day, 0, self.day)
        ):
            return False
        if not _int_in(self.planned_maintenance_day, 0, self.service_day):
            return False
        if not _int_in(self.maintenance_delay_days, 0, self.day - 1):
            return False
        if not self._facility_maintenance_consistent() or not self._waterspout_consistent():
            return False
        plan = self.maintenance_plan
        return not (
            plan is not None
            and (
                not isinstance(plan, dict)
                or set(plan) != {'day', 'reason'}
                or not _int_in(plan['day'], self.day + 1, self.day + MAINTENANCE_PLAN_DAYS)
                or plan['reason'] not in ('', 'funds', 'closure')
            )
        )

    def _pollution_and_stock_consistent(self):
        """Check zone and dock pollution, stock values, specialists, the priority job and refit berths."""
        if not _numeric_map(self.zones, ZONE_NAMES, 100) or self.current not in ('flood', 'ebb'):
            return False
        if abs(self.pollution - sum(self.zones.values()) / 3) > 0.006:
            return False
        if (
            not isinstance(self.dock_pollution, list)
            or len(self.dock_pollution) != 4
            or not all(_number_in(v, 0, 100) for v in self.dock_pollution)
        ):
            return False
        if not _numeric_map(self.stock_value, RESOURCE_INFO) or not _crew_ok(self.specialists, self.workers):
            return False
        if any(v != 0 and self.inventory[k] == 0 for k, v in self.stock_value.items()):
            return False
        if not _int_in(self.priority_id) or (self.priority_id and not self._job(self.priority_id)):
            return False
        return bool(self._refit_berths_consistent())

    def _job_records_consistent(self):
        """Check every active and completed job."""
        for j in self.jobs + self.completed:
            if not (
                self._job_placement_consistent(j) and self._job_kit_consistent(j) and self._job_accounts_consistent(j)
            ):
                return False
        return True

    def _job_placement_consistent(self, j):
        """Check a job's location, research, refit stage, crew, engineering and engine installation."""
        if j['location'] not in ('slipway', 'dock', 'drydock') or type(j['engine_installed']) is not bool:
            return False
        signed = j.get('signed_efforts')
        if signed is not None and (
            j.get('refit')
            or not isinstance(signed, list)
            or len(signed) != 4
            or not all(_number_in(effort, 0.01, 10**6) for effort in signed)
        ):
            return False
        # A new build that went through design took its berth after the signing day.
        if 'keel_day' in j and not _int_in(j['keel_day'], j['accepted_day'] + 1, j.get('delivered_day', self.day)):
            return False
        refit = j.get('refit', False)
        if j['type'] in SUBMERSIBLES and (
            self.order_research_requirement(j['type'], refit=refit)
            or self.research_program['completed'][SUBMARINE_RESEARCH] > j['accepted_day']
        ):
            return False
        if refit and (j['stage'] < 2 or j.get('hull_test') is not None):
            return False
        if not self._refit_movement_consistent(j):
            return False
        if not self._mega_job_consistent(j) or not self._hull_fits_existing_job(j):
            return False
        if (
            not _crew_ok(j['crew'], j['workers'])
            or not self.validate_engineering(j)
            or not self._drawing_consistent(j)
            or not self._hull_job_consistent(j)
        ):
            return False
        launch_stage = self.land_launch_stage(j)
        on_slipway = j['location'] == 'slipway'
        if on_slipway and (
            not _int_in(j['bay'], 0, self.slipways - 1)
            or (
                not refit
                and (
                    j['stage'] > launch_stage or j['engine_installed'] or (j['stage'] == launch_stage and j['started'])
                )
            )
        ):
            return False
        if j['stage'] == 0 and (j['engine_installed'] or j['location'] == 'dock'):
            return False
        needs_engine = j['stage'] >= 2 or (j['stage'] == 1 and j['started'])
        return not (needs_engine and not j['engine_installed'] and not (on_slipway and launch_stage > 1))

    def _job_kit_consistent(self, j):
        """Check the materials kitted for a job's current stage."""
        if not isinstance(j['kit'], dict) or set(j['kit']) - set(RESOURCE_INFO):
            return False
        if any(not _int_in(q, 1, 10**8) for q in j['kit'].values()):
            return False
        if (j['status'] == 'ready' or j['started']) and j['kit']:
            return False
        if j['kit']:
            req = self.stage_materials(j, j['stage'])
            if any(q > req.get(k, 0) for k, q in j['kit'].items()):
                return False
        return True

    def _job_accounts_consistent(self, j):
        """Check a job's costs, acceptance spending, warranty, paint order and crane waiting days."""
        if not _numeric_map(j['costs'], self._empty_costs()):
            return False
        if 'acceptance_spend' in j:
            spend = j['acceptance_spend']
            if (
                not isinstance(spend, dict)
                or set(spend) != {'from_day', 'retests', 'corrections'}
                or not _int_in(spend['from_day'], j['accepted_day'], j.get('delivered_day', self.day))
                or type(spend['retests']) not in (int, float)
                or not 0.0 <= spend['retests'] <= round(j['costs']['survey'], 2)
                or type(spend['corrections']) not in (int, float)
                or not 0.0 <= spend['corrections'] <= round(j['costs']['rework'], 2)
            ):
                return False
        if not self._delivery_warranty_consistent(j) or not self._paint_order_consistent(j):
            return False
        if 'crane_wait' in j:
            wait = j['crane_wait']
            if not isinstance(wait, dict) or set(wait) != {'from_day', 'days'}:
                return False
            last_day = j.get('delivered_day', self.day)
            if not _int_in(wait['from_day'], j['accepted_day'] + 1, last_day + 1):
                return False
            if not _int_in(wait['days'], 0, last_day - wait['from_day'] + 1):
                return False
        return True

    def _shared_resources_consistent(self):
        """Check the paint queue, waste tanker, marine claims, project policies and free specialists."""
        if not self._paint_queue_consistent() or not self._waste_tanker_consistent():
            return False
        if not self._marine_claims_consistent() or not self._project_policies_consistent():
            return False
        return not any(n < 0 for n in self.free_specialists().values())

    def _crane_bookings_consistent(self):
        """Check the crane reservation and the pinned crane job for the next shift."""
        r = self.crane_reservation
        if r is not None and (
            not isinstance(r, dict)
            or set(r) != {'job_id', 'action'}
            or not self._job(r['job_id'])
            or self._crane_action(self._job(r['job_id'])) != r['action']
            or r['action'] not in ('engine', 'launch')
        ):
            return False
        priority = self.crane_shift_priority
        if priority is not None:
            if (
                not isinstance(priority, dict)
                or set(priority) != {'day', 'job_id', 'action'}
                or not _int_in(priority['day'], self.day + 1, self.day + 1)
                or not _int_in(priority['job_id'], 1)
                or priority['action'] not in ('engine', 'launch')
            ):
                return False
            pinned = self._job(priority['job_id'])
            if pinned is None or self._crane_action(pinned) != priority['action']:
                return False
        return True

    def _yard_events_consistent(self):
        """Check the yard event list: serial numbers, order and each event."""
        if not _int_in(self.event_serial) or not isinstance(self.yard_events, list) or len(self.yard_events) > 180:
            return False
        previous = 0
        for e in self.yard_events:
            if not self._yard_event_consistent(e, previous):
                return False
            previous = e['id']
        return True

    def _yard_event_consistent(self, e, previous):
        """Check one yard event against its kind, place, timing and the yard's facilities."""
        return (
            self._event_identity_consistent(e, previous)
            and self._refit_event_consistent(e)
            and self._event_fields_consistent(e)
            and self._hazard_event_consistent(e)
            and self._crane_event_consistent(e)
            and self._dry_dock_event_consistent(e)
        )

    def _event_identity_consistent(self, e, previous):
        """Check an event's id, day, kind, location and zone."""
        if (
            not isinstance(e, dict)
            or not _int_in(e['id'], previous + 1, self.event_serial)
            or not _int_in(e['day'], 1, self.day)
        ):
            return False
        if e['kind'] not in (
            'truck',
            'forklift',
            'launch',
            'engine',
            'transfer',
            'spill',
            'cleanup',
            'incident',
            'maintenance',
            'maintenance_deferred',
            'crane_breakdown',
            'yard_disruption',
            'transit_delay',
            'crane_repair',
            'float_out',
            'drydock_engine',
            'waterspout',
            'waste_tanker',
            'cyber_incident',
            'refit_arrival',
            'refit_haul',
            'refit_relaunch',
            'refit_departure',
        ):
            return False
        return not (e['location'] not in ('yard', 'slipway', 'dock', 'drydock') or e['zone'] not in ZONE_NAMES)

    @staticmethod
    def _refit_event_consistent(e):
        """Check the berths, moves and crane hours of a refit vessel's arrival, haul, relaunch or departure."""
        kind = e['kind']
        if kind in ('refit_arrival', 'refit_haul', 'refit_relaunch', 'refit_departure'):
            if not e['job_id'] or e['resource'] not in REFIT_PROFILES or e['zone'] != 'berths':
                return False
            origin = e.get('from_location')
            if kind == 'refit_arrival' and (origin is not None or e['location'] != 'dock' or e['from_bay'] != -1):
                return False
            if kind == 'refit_departure' and (origin != 'dock' or e['location'] != 'dock' or e['from_bay'] != e['bay']):
                return False
            if kind in ('refit_haul', 'refit_relaunch'):
                land, water = (e['location'], origin) if kind == 'refit_haul' else (origin, e['location'])
                if (
                    land not in ('slipway', 'drydock')
                    or water != 'dock'
                    or e['from_bay'] < 0
                    or not _int_in(
                        e.get('start_hour'), CRANE_SHIFT_START, CRANE_SHIFT_START + max(CRANE_SHIFT_HOURS.values())
                    )
                    or not _int_in(
                        e.get('end_hour'), e['start_hour'] + 1, CRANE_SHIFT_START + max(CRANE_SHIFT_HOURS.values())
                    )
                ):
                    return False
        return True

    @staticmethod
    def _event_fields_consistent(e):
        """Check an event's berths, job, quantity, text fields and shipment reference."""
        if not (_int_in(e['bay'], -1, 3) and _int_in(e['from_bay'], -1, 3) and _int_in(e['job_id'])):
            return False
        if not _number_in(e['quantity']) or not isinstance(e['detail'], str) or len(e['detail']) > 400:
            return False
        if not isinstance(e['resource'], str) or len(e['resource']) > 40:
            return False
        return not ('shipment_id' in e and (e['kind'] != 'transit_delay' or not _int_in(e['shipment_id'], 1)))

    def _hazard_event_consistent(self, e):
        """Check cyber incidents, waste tanker calls, waterspouts and yard disruptions."""
        if e['kind'] == 'cyber_incident' and (
            e['day'] < 2
            or e['resource'] != 'digital_records'
            or e['zone'] != 'workshop'
            or e['location'] != 'yard'
            or e['job_id']
            or e['bay'] != -1
            or e['from_bay'] != -1
            or not 0.0 < e['quantity'] <= 6000.0
        ):
            return False
        if e['kind'] == 'waste_tanker' and (
            not self.WASTE_TANKER_ENABLED
            or e['day'] < 1 + min(TANKER_LEAD.values())
            or e['resource'] != 'waste'
            or e['zone'] != 'channel'
            or e['job_id'] != 0
            or e['location'] != 'yard'
            or e['bay'] != -1
            or e['from_bay'] != -1
            or not _number_in(e['quantity'], 0.0, max(TANKER_VOLUMES))
        ):
            return False
        if e['kind'] == 'waterspout':
            state = self.waterspout_state
            if (
                not state
                or not 2 <= e['day'] <= state['last_day']
                or e['resource'] != 'site'
                or e['zone'] != 'channel'
                or e['job_id'] != 0
                or e['location'] != 'yard'
                or e['bay'] != -1
                or e['from_bay'] != -1
                or not _number_in(e['quantity'], 0.0, 40.0)
            ):
                return False
        if e['kind'] == 'yard_disruption':
            spec = YARD_DISRUPTIONS.get(e['resource'])
            if spec is None or e['zone'] != spec['zone'] or not _number_in(e['quantity'], 0, spec['amount']):
                return False
        return True

    @staticmethod
    def _crane_event_consistent(e):
        """Check an event's crane numbers and crane-shift hours."""
        if 'crane' in e and (e['kind'] not in ('launch', 'engine') or not _int_in(e['crane'], 1, YARD_CRANES)):
            return False
        if 'cranes' in e:
            failed = e['cranes']
            if (
                e['kind'] != 'crane_breakdown'
                or not isinstance(failed, list)
                or not failed
                or not all(_int_in(crane, 1, YARD_CRANES) for crane in failed)
                or failed != sorted(set(failed))
            ):
                return False
        if 'start_hour' in e or 'end_hour' in e:
            last_hour = CRANE_SHIFT_START + max(CRANE_SHIFT_HOURS.values())
            if e['kind'] not in (
                'launch',
                'engine',
                'maintenance',
                'float_out',
                'drydock_engine',
                'refit_haul',
                'refit_relaunch',
            ):
                return False
            if not _int_in(e.get('start_hour'), CRANE_SHIFT_START, last_hour - 1):
                return False
            if not _int_in(e.get('end_hour'), e['start_hour'] + 1, last_hour):
                return False
            if e['kind'] == 'maintenance' and (
                e['resource'] != 'planned'
                or e['start_hour'] != CRANE_SHIFT_START
                or e['end_hour'] != CRANE_SHIFT_START + PLANNED_MAINTENANCE_HOURS
            ):
                return False
        return True

    def _dry_dock_event_consistent(self, e):
        """Check events at the dry dock, dry-dock engine installs and float-outs."""
        if e['location'] == 'drydock' and (not self.dry_dock_ready or e['bay'] != 0):
            return False
        if e['kind'] == 'drydock_engine' and (
            e['location'] != 'drydock'
            or e['zone'] != 'workshop'
            or not e['job_id']
            or e['resource'] not in ENGINE_MODELS
            or type(e['quantity']) is not int
            or not 1 <= e['quantity'] <= 4
            or e.get('end_hour', 0) - e.get('start_hour', 0) != 1 + 2 * e['quantity']
        ):
            return False
        return not (
            e['kind'] == 'float_out'
            and (
                not self.dry_dock_ready
                or e['day'] < self.mega_dry_dock['ready_day']
                or e['bay'] != MEGA_YARD['fitout_berth']
                or e['from_bay'] != 0
                or e['location'] != 'dock'
                or not e['job_id']
                or e.get('end_hour', 0) - e.get('start_hour', 0) != MEGA_YARD['float_out_hours']
            )
        )

    def _safety_ledger_consistent(self):
        """Check the daily safety ledger."""
        if not isinstance(self.safety_ledger, list) or len(self.safety_ledger) > 120:
            return False
        last_day = 0
        for row in self.safety_ledger:
            if not isinstance(row, dict) or not _int_in(row['day'], last_day + 1, self.day):
                return False
            if type(row['incident']) is not bool or not _number_in(row['risk'], 0, 100):
                return False
            if not all(_number_in(row[k]) for k in ('lost_hours', 'incident_cost', 'cleanup_cost')):
                return False
            last_day = row['day']
        return True
