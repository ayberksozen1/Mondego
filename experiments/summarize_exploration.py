"""Tabulate one or more interface exploration runs.

For each directory given, every run below it (each folder with an issues.jsonl) is counted
together: clicks and days, findings by kind, layout faults by kind, and three measures of
shortened captions:

  distinct      different shortened captions that were shown
  cut figure    shortened captions that show a figure the full text does not hold, such as
                "€2,267,6…" for "€2,267,658"
  silent gap    shortened captions that leave out a ' · ' part holding a figure without an
                ellipsis, such as a material list that drops an item without a trace

Example:
  python experiments/summarize_exploration.py results/explore
"""

import argparse
import collections
import json
import re
from pathlib import Path

FIGURE = re.compile(r'[0-9€]')


def caption_measures(full, shown):
    """(shows a cut figure, leaves out a figure part silently) for one shortened caption."""
    words = set(full.replace(' · ', ' ').split())
    cut = any(FIGURE.search(word) and word not in words for word in shown.replace('…', ' ').replace(' · ', ' ').split())
    kept = shown.split(' · ')
    lost = [part for part in full.split(' · ') if part not in kept and FIGURE.search(part)]
    # A message cut at a full stop keeps whole sentences; only lists of ' · ' parts count here.
    silent = '…' not in shown and ' · ' in full and bool(lost)
    return cut, silent


def summarize(directory):
    kinds, layout = collections.Counter(), collections.Counter()
    shown, cut, silent, runs = set(), set(), set(), 0
    clicks = days = 0
    for issues in sorted(Path(directory).rglob('issues.jsonl')):
        runs += 1
        summary = issues.with_name('summary.json')
        if summary.exists():
            data = json.loads(summary.read_text(encoding='utf-8'))
            clicks, days = clicks + data['clicks'], days + data['days']
        for line in issues.read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            kinds[row['kind']] += 1
            if row['kind'] == 'layout':
                layout[row['detail']['issue']] += 1
            elif row['kind'] == 'cut':
                text = row['detail']['shown']
                shown.add(text)
                is_cut, is_silent = caption_measures(row['detail']['full'], text)
                if is_cut:
                    cut.add(text)
                if is_silent:
                    silent.add(text)
    return dict(
        runs=runs,
        clicks=clicks,
        days=days,
        findings=dict(sorted(kinds.items())),
        layout=dict(sorted(layout.items())),
        shortened=len(shown),
        cut_figure=len(cut),
        silent_gap=len(silent),
        examples=sorted(cut | silent)[:10],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('directories', nargs='+', type=Path)
    parser.add_argument('--json', action='store_true', help='print JSON instead of a table')
    args = parser.parse_args()
    results = {str(directory): summarize(directory) for directory in args.directories}
    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return
    errors = ('exception', 'invariant', 'soft-lock?', 'refused')
    print(
        '| Runs | Clicks | Days | Errors* | Shortened (distinct) | Cut figure | Silent gap '
        '| Truncation flags | Tiny-text flags | Other layout faults | Directory |'
    )
    print('|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|')
    for directory, r in results.items():
        other = sum(count for kind, count in r['layout'].items() if kind not in ('text-truncated', 'text-tiny'))
        print(
            f'| {r["runs"]} | {r["clicks"]:,} | {r["days"]:,} | {sum(r["findings"].get(k, 0) for k in errors)} '
            f'| {r["shortened"]} | {r["cut_figure"]} | {r["silent_gap"]} | {r["layout"].get("text-truncated", 0)} '
            f'| {r["layout"].get("text-tiny", 0)} | {other} | {directory} |'
        )
    print('\n*Errors: exceptions, impossible values, days that would not advance and refused actions.')


if __name__ == '__main__':
    main()
