"""Field validation (`--validate-field`): compare observed order completion days with
the results of a fixed-portfolio scheduling experiment.
"""

import csv
import hashlib
import json
import math
import shutil
import statistics
import tempfile
from pathlib import Path

from yard_sim.analysis.experiments import _EnglishArgumentParser
from yard_sim.resources import localized_text

_PORTFOLIO_COLUMNS = ('id', 'vessel_type', 'arrival_day', 'due_day')


_FIELD_OBSERVATION_COLUMNS = (*_PORTFOLIO_COLUMNS, 'observed_delivery_day')


def _read_field_table(traveled_path, required_columns):
    "Read experiment exports, separated by commas or by semicolons as spreadsheets write them."
    with traveled_path.open(encoding='utf-8-sig', newline='') as input_value:
        first = input_value.readline()
        csv_separator = ';' if first.count(';') > first.count(',') else ','
        input_value.seek(0)
        csv_reader = csv.DictReader(input_value, delimiter=csv_separator)
        names = list(csv_reader.fieldnames or [])
        missing_fields = set(required_columns) - set(names)
        if missing_fields or len(set(names)) != len(names):
            raise ValueError(
                f'{traveled_path.name} has an invalid header. Required columns: {", ".join(required_columns)}.'
            )
        rows = list(csv_reader)
    if any(None in line_row or any(line_row[item_key] is None for item_key in required_columns) for line_row in rows):
        raise ValueError(f'A row in {traveled_path.name} has the wrong number of columns.')
    return rows


def _write_field_table(traveled_path, heading_row, display_lines):
    with traveled_path.open('x', encoding='utf-8-sig', newline='') as output_stream:
        csv_writer = csv.DictWriter(output_stream, fieldnames=heading_row, delimiter=';')
        csv_writer.writeheader()
        csv_writer.writerows(display_lines)


def _order_identity(line_row):
    return (
        str(line_row['id']).strip(),
        str(line_row['vessel_type']).strip(),
        int(line_row['arrival_day']),
        int(line_row['due_day']),
    )


def compare_field_data(
    study_directory,
    berth_count,
    schedule_rule,
    *,
    model_mesh=None,
    observation_records=None,
    source_collection=None,
    route_destination=None,
):
    """Compare each mean forecast with one observed order.

    The researcher supplies the grouping label. Keep the existing set of orders and use the original parameters and missing values."""
    study_directory = Path(study_directory).expanduser()
    scenario_file = study_directory / 'scenario.json'
    experiment_scenario = json.loads(scenario_file.read_text(encoding='utf-8-sig'))
    order_portfolio = experiment_scenario.get('order_portfolio')
    if not isinstance(order_portfolio, list) or not order_portfolio:
        raise ValueError(localized_text('compare_field_results.1'))
    order_identities = [_order_identity(assigned_job) for assigned_job in order_portfolio]
    records = {item_key[0]: item_key for item_key in order_identities}
    if len(records) != len(order_portfolio):
        raise ValueError(localized_text('compare_field_results.2'))
    terms = {'rule': schedule_rule, 'berths': str(berth_count)}

    def selected_index(line_row):
        return all(line_row[k] == v for k, v in terms.items())

    experiment_runs = _read_field_table(study_directory / 'runs.csv', ('rule', 'berths', 'seed'))
    replication_seeds = [line_row['seed'] for line_row in experiment_runs if selected_index(line_row)]
    if not replication_seeds or len(set(replication_seeds)) != len(replication_seeds):
        raise ValueError(localized_text('compare_field_results.3'))
    if model_mesh is not None:
        if observation_records is not None or source_collection is not None:
            raise ValueError(localized_text('compare_field_results.4'))
        rows = [dict(zip(_PORTFOLIO_COLUMNS, item_key), observed_delivery_day='') for item_key in order_identities]
        path = Path(model_mesh).expanduser()
        _write_field_table(path, _FIELD_OBSERVATION_COLUMNS, rows)
        return {'template': str(path.resolve()), 'order_count': len(rows)}
    if observation_records is None or source_collection not in ('calibration', 'test'):
        raise ValueError(localized_text('compare_field_results.5'))
    obs_path = Path(observation_records).expanduser()
    field_observations = {}

    def verify_input_key(line_row):
        item_key = _order_identity(line_row)
        if records.get(item_key[0]) != item_key:
            raise ValueError(
                f'The order ID, type, arrival day, or due day for order {item_key[0]} does not match the portfolio.'
            )
        return item_key

    for line_row in _read_field_table(obs_path, _FIELD_OBSERVATION_COLUMNS):
        entry_code, _, input_value, _ = verify_input_key(line_row)
        if entry_code in field_observations:
            raise ValueError(f'Order {entry_code} has multiple field observations.')
        display_caption = line_row['observed_delivery_day'].strip()
        delivery = int(display_caption) if display_caption else None
        if delivery is not None and delivery < input_value:
            raise ValueError(f'The observed delivery day for order {entry_code} precedes its arrival.')
        field_observations[entry_code] = delivery
    if set(field_observations) != set(records):
        raise ValueError(localized_text('compare_field_results.6'))
    prediction_file = study_directory / 'orders.csv'
    prediction_columns = (*_PORTFOLIO_COLUMNS, 'rule', 'berths', 'seed', 'delivery_day')
    simulated_deliveries = {entry_code: {} for entry_code in records}
    expected_seeds = set(replication_seeds)
    for line_row in _read_field_table(prediction_file, prediction_columns):
        if not selected_index(line_row):
            continue
        entry_code, _, input_value, _ = verify_input_key(line_row)
        random_seed_value = line_row['seed']
        values = simulated_deliveries[entry_code]
        if random_seed_value not in expected_seeds or random_seed_value in values:
            raise ValueError(f'The prediction for order {entry_code} has an unexpected or duplicate replication.')
        display_caption = line_row['delivery_day'].strip()
        delivery = int(display_caption) if display_caption else None
        if delivery is not None and delivery < input_value:
            raise ValueError(f'The simulated delivery day for order {entry_code} precedes its arrival.')
        values[random_seed_value] = delivery
    if any(set(decision_dates) != expected_seeds for decision_dates in simulated_deliveries.values()):
        raise ValueError(localized_text('compare_field_results.7'))
    observed_differences, details = [], []
    for entry_code, kind, input_value, lead_time in order_identities:
        decision_dates = simulated_deliveries[entry_code].values()
        project_deadlines = [
            selected_date - input_value for selected_date in decision_dates if selected_date is not None
        ]
        observed_value = field_observations[entry_code]
        is_complete = len(project_deadlines) == len(replication_seeds)
        predicted_duration = statistics.mean(project_deadlines) if is_complete else None
        error_detail = None
        if observed_value is not None and is_complete:
            error_detail = predicted_duration - (observed_value - input_value)
            observed_differences.append(error_detail)
        details.append(
            dict(
                id=entry_code,
                vessel_type=kind,
                arrival_day=input_value,
                due_day=lead_time,
                total_replications=len(replication_seeds),
                delivered_replications=len(project_deadlines),
                has_observation=int(observed_value is not None),
                complete_prediction=int(is_complete),
                observed_duration_days=observed_value - input_value if observed_value is not None else '',
                mean_predicted_duration_days=round(predicted_duration, 4) if is_complete else '',
                predicted_minus_observed_days=round(error_detail, 4) if error_detail is not None else '',
            )
        )
    n = len(observed_differences)
    result_value = dict(
        data_set=source_collection,
        rule=schedule_rule,
        berths=berth_count,
        replication_count=len(replication_seeds),
        portfolio_size=len(order_portfolio),
        observed_orders=sum(r['has_observation'] for r in details),
        orders_with_complete_predictions=sum(r['complete_prediction'] for r in details),
        comparable_orders=n,
        coverage_pct=round(100 * n / len(order_portfolio), 3),
        bias_days=round(statistics.mean(observed_differences), 4) if n else None,
        mae_days=round(statistics.mean(abs(v) for v in observed_differences), 4) if n else None,
        rmse_days=round(math.sqrt(statistics.mean(v * v for v in observed_differences)), 4) if n else None,
        definition=localized_text('compare_field_results.result.definition.1'),
        criterion=localized_text('compare_field_results.result.criterion.1'),
        scenario_sha256=hashlib.sha256(scenario_file.read_bytes()).hexdigest(),
        observations_sha256=hashlib.sha256(obs_path.read_bytes()).hexdigest(),
        predictions_sha256=hashlib.sha256(prediction_file.read_bytes()).hexdigest(),
    )
    base = Path(route_destination).expanduser() if route_destination else study_directory
    base.mkdir(parents=True, exist_ok=True)
    # Separate comparison runs in unique folders and write only complete reports.
    folder_path = Path(tempfile.mkdtemp(prefix=f'field_{source_collection}_{schedule_rule}_{berth_count}b_', dir=base))
    try:
        _write_field_table(folder_path / 'order_errors.csv', tuple(details[0]), details)
        (folder_path / 'field_summary.json').write_text(
            json.dumps(result_value, ensure_ascii=False, indent=2), encoding='utf-8'
        )
    except BaseException:
        shutil.rmtree(folder_path, ignore_errors=True)
        raise
    return dict(result_value, directory=str(folder_path.resolve()))


def field_validation_cli(argv=None):
    """Run the --validate-field command: compare observed delivery days with an experiment's results."""
    p = _EnglishArgumentParser(
        '--validate-field',
        'Compare observed order completion times with scheduling experiment results. Use '
        'the fixed order portfolio and specify the observed scheduling rule and number of '
        'berths.',
    )
    p.add_argument(
        '--study', required=True, metavar='DIRECTORY', help='Results directory from a fixed-portfolio --experiment run.'
    )
    p.add_argument('--berths', required=True, type=int, choices=(2, 3, 4), help='Number of berths in the field study.')
    p.add_argument(
        '--rule',
        required=True,
        choices=('fifo', 'edd', 'slack'),
        help='Scheduling rule. fifo uses order of arrival, edd uses the earliest due date, and slack uses the least time remaining after the projected work.',
    )
    option_group = p.add_mutually_exclusive_group(required=True)
    option_group.add_argument(
        '--template', metavar='CSV', help='Create a blank CSV template for observed delivery days.'
    )
    option_group.add_argument(
        '--observations', metavar='CSV', help="Observed delivery days on the scenario's day scale."
    )
    p.add_argument('--set', choices=('calibration', 'test'), help=localized_text('validation_cli.add_argument.help.1'))
    p.add_argument(
        '--output', metavar='DIRECTORY', help='Results directory. Defaults to a subdirectory of the experiment results.'
    )
    args = p.parse_args(argv)
    try:
        result_value = compare_field_data(
            args.study,
            args.berths,
            args.rule,
            model_mesh=args.template,
            observation_records=args.observations,
            source_collection=args.set,
            route_destination=args.output,
        )
    except (OSError, ValueError, TypeError, KeyError, csv.Error) as exc:
        p.exit(2, f'Field comparison failed. {exc}\n')
    print(json.dumps(result_value, ensure_ascii=False, indent=2))
    return 0
