"""Check every record's verbatim quote against its source pages.

Fetches each record's source pages again, turns them into plain text, and keeps the record only if every fragment of
its `quote` (fragments separated by " | ") is found in the text of one of its pages, after the same normalisation of
case, white space, quotation marks and dashes on both sides. A record whose pages cannot be read, or one of whose
fragments is not found, is dropped and listed with the reason.

  python experiments/calibration/verify_quotes.py RECORDS.csv KEPT.csv REPORT.md [--cache DIR]
"""

import argparse
import csv
import hashlib
import html
import re
import time
import urllib.request
from pathlib import Path

USER_AGENT = 'Mozilla/5.0 (research-client)'
TRANSLATE = str.maketrans(
    {
        '\u2018': "'",
        '\u2019': "'",
        '\u201c': '"',
        '\u201d': '"',
        '\u2013': '-',
        '\u2014': '-',
        '\u00a0': ' ',
        '\u2032': "'",
        '\u2033': '"',
        '\u2009': ' ',
        '\u202f': ' ',
    }
)


def normalise(text):
    """Lower case, one kind of quotation mark and dash, white space collapsed."""
    return re.sub(r'\s+', ' ', html.unescape(text).translate(TRANSLATE)).strip().lower()


def page_text(url, cache):
    """The plain text of a page, read once and cached."""
    path = cache / (hashlib.sha256(url.encode()).hexdigest()[:24] + '.html')
    if not path.exists():
        request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(request, timeout=60) as response:
            path.write_bytes(response.read())
        time.sleep(1)
    raw = path.read_text(encoding='utf-8', errors='replace')
    raw = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', raw)
    return normalise(re.sub(r'(?s)<[^>]+>', ' ', raw))


def check(record, cache):
    """None if every fragment is found on one of the record's pages, else the reason."""
    urls = [u.strip() for u in record['source_urls'].split('|') if u.strip()]
    texts = []
    for url in urls:
        try:
            texts.append(page_text(url, cache))
        except Exception as error:
            return f'page not read: {url} ({error.__class__.__name__})'
    for fragment in (f.strip() for f in record['quote'].split(' | ')):
        wanted = normalise(fragment.strip('"').strip())
        if wanted and not any(wanted in text for text in texts):
            return f'fragment not found: "{fragment[:120]}"'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('records', type=Path)
    parser.add_argument('kept', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--cache', type=Path, default=Path('quote_pages'))
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    with open(args.records, newline='', encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle))
    kept, dropped = [], []
    for row in rows:
        reason = check(row, args.cache)
        (dropped if reason else kept).append((row, reason))
    with open(args.kept, 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(row for row, _ in kept)
    lines = [f'Quote check: {len(kept)} of {len(rows)} records kept, {len(dropped)} dropped.', '']
    lines += [f'- {row["record_id"]} {row["vessel_name"]}: {reason}' for row, reason in dropped]
    args.report.write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
