"""Check and score the fourth test collection, group G: public records compiled by the author.

The compilation is `experiments/data/public_yard_data_G.json`. With --fetch the script downloads every source page,
looks for each date the test uses in the forms a page may print it, and writes the result to
`experiments/data/public_yard_data_G_check.csv` (value, source, status and the text around it). Without --fetch it
reads that file. A value found on none of its sources is unverified and left out of the scoring.

Records scored as the other groups (`validate.predict`, calibrated catalogue and the model's time scale): G1, the
first pilot boat, contract to receipt. G2 and G3 enter only if a source fixes their delivery to a day; G4, the 13.6 m
lifeboat (construction start to acceptance, the six phases summed), only if its phase durations are verified. The
naval lifeboat of the stress case is reported, not scored. No source gives the hull material of G1 or of the stress
case, so both are matched in the "work" role pool.

  python experiments/calibration/score_group_g.py OUT [--fetch] [--pages FOLDER [--provenance]] [--archive]

--pages reads pages that the author saved by hand (for sources that refuse automated clients) from FOLDER, named by
the compilation's source codes (R2.pdf, C1.html and so on); a saved summary that is not the source (B1) is not read.
--provenance compares the saved annual reports byte for byte with the charity register's copies and asks the
Internet Archive's availability service for the snapshots the prints cite. --archive also seeks the values in the
Internet Archive snapshots of those pages and writes `experiments/data/public_yard_data_G_archive_check.csv`.
"""

import argparse
import csv
import hashlib
import html
import json
import re
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

from validate import candidates, catalogue, interpolate, predict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import DEFAULT_GAME, REPOSITORY, load_game

DATA = REPOSITORY / 'experiments' / 'data'
COMPILATION = DATA / 'public_yard_data_G.json'
CHECK = DATA / 'public_yard_data_G_check.csv'
ARCHIVE_CHECK = DATA / 'public_yard_data_G_archive_check.csv'
PROVENANCE = DATA / 'public_yard_data_G_provenance.json'
USER_AGENT = 'Mozilla/5.0 (research-client)'
# The report pages the compilation cites, with their neighbours (zero-based).
PDF_PAGES = {
    'P2': (110, 111, 112),
    'P3': (72, 73, 74),
    'R4': (3, 4, 5),
    'R5': (5, 6, 7),
    'R6': (10, 11, 12),
    'R7': (7, 8, 9),
}
# Saved pages that are not the source itself: never read.
NOT_SOURCES = {'B1': "a summary of an index's fields, not the record"}
# Internet Archive snapshots of the pages that refuse automated clients; `id_` asks for the page as archived, without
# the archive's banner.
ARCHIVED = {
    'R1': '20260726234805',
    'R2': '20250906230511',
    'R3': '20250717121948',
    'C1': '2026',
    'C2': '2026',
    'C3': '2026',
}
SHANNON_YEARS = {'R4': 2022, 'R5': 2023, 'R6': 2024, 'R7': 2025}
# The annual reports' document numbers in the charity register (charity 209603), for --provenance.
REGISTER_DOCUMENTS = {'R4': 'A14103345', 'R5': 'A16270594', 'R6': 'A17767049', 'R7': 'A19286126'}
REGISTER_URL = (
    'https://register-of-charities.charitycommission.gov.uk/en/charity-search'
    '?p_p_id=uk_gov_ccew_onereg_charitydetails_web_portlet_CharityDetailsPortlet&p_p_lifecycle=2'
    '&p_p_state=maximized&p_p_mode=view&p_p_resource_id=%2Faccounts-resource&p_p_cacheability=cacheLevelPage'
    '&_uk_gov_ccew_onereg_charitydetails_web_portlet_CharityDetailsPortlet_objectiveId={document}'
    '&_uk_gov_ccew_onereg_charitydetails_web_portlet_CharityDetailsPortlet_priv_r_p_mvcRenderCommandName='
    '%2Faccounts-and-annual-returns'
    '&_uk_gov_ccew_onereg_charitydetails_web_portlet_CharityDetailsPortlet_priv_r_p_organisationNumber=209603'
)

MONTHS_EN = [
    'January',
    'February',
    'March',
    'April',
    'May',
    'June',
    'July',
    'August',
    'September',
    'October',
    'November',
    'December',
]
MONTHS_PT = [
    'janeiro',
    'fevereiro',
    'março',
    'abril',
    'maio',
    'junho',
    'julho',
    'agosto',
    'setembro',
    'outubro',
    'novembro',
    'dezembro',
]

# The dates the test uses: (record, field, ISO date, sources that should give it).
DATES = (
    ('G1', 'contract', '2020-09-15', ('W1',)),
    ('G1', 'receipt after trials', '2021-11-19', ('W3',)),
    ('G2', 'contract', '2020-09-09', ('S1',)),
    ('G3', 'contract', '2020-10-15', ('B1',)),
    ('G3', 'delivery announcement (upper bound)', '2022-06-04', ('B3',)),
    ('stress', 'contract', '2017-02-21', ('P1', 'P2', 'P3')),
    ('stress', 'handover', '2021-12-16', ('P4', 'P3')),
)
# Values without a single date: (record, field, pattern, sources).
VALUES = (
    ('G1', 'length 15 m', r'15[- ]?met', ('W2', 'W3')),
    ('stress', 'length 15 m', r'15 metros', ('P4',)),
    ('stress', 'handover on Thursday 16 December', r'quinta-feira, 16 de dezembro', ('P4',)),
    ('stress', 'page dated 17 December 2021', r'17 de dezembro de 2021', ('P4',)),
    (
        'G4',
        'six phases (12, 12, 7, 12, 12, 7 weeks)',
        r'Duration:\s*12 weeks.*?Duration:\s*12 weeks.*?Duration:\s*7 weeks.*?Duration:\s*12 weeks.*?'
        r'Duration:\s*12 weeks.*?Duration:\s*7 weeks',
        ('R2',),
    ),
    ('G4', 'overall 17 months', r'17[- ]month', ('R2',)),
    ('G4', 'length 13.6 m', r'Length:\s*13\.6\s?m', ('R1',)),
    ('G4', 'composite hull', r'Hull, deck and wheelhouse are constructed of\s+composite', ('R1',)),
    (
        'series 13.6 m',
        'two hull fit-out positions',
        r'Hull Fit-?out Slot 1.*Hull Fit-?out Slot 2|Hull Fit-?out Slot 2.*Hull Fit-?out Slot 1',
        ('R3',),
    ),
    ('series 13.6 m', 'target of six a year', r'six of these all-\s*weather lifeboats every year', ('R3',)),
    *(('series 13.6 m', f'four new in {y}', r'four\s+new\s+Shannon', (code,)) for code, y in SHANNON_YEARS.items()),
    ('series 19 m', '20 vessels, 10 per shipyard', r'20\s+in\s+total\s+\(10\s+per\s+shipyard\)', ('C1',)),
    ('series 19 m', 'deliveries by year', r'delivered\s+in\s+2017', ('C1',)),
    ('series 19 m', 'length 19 m', r'19\s+metres\s+in\s+length', ('C2',)),
)


def date_forms(iso):
    y, m, d = (int(x) for x in iso.split('-'))
    suffix = {1: 'st', 2: 'nd', 3: 'rd', 21: 'st', 22: 'nd', 23: 'rd', 31: 'st'}.get(d, 'th')
    en, pt = MONTHS_EN[m - 1], MONTHS_PT[m - 1]
    return (
        iso,
        f'{d:02d}.{m:02d}.{y}',
        f'{d:02d}/{m:02d}/{y}',
        f'{d:02d}-{m:02d}-{y}',
        f'{d} {en} {y}',
        f'{d}{suffix} {en} {y}',
        f'{en} {d}, {y}',
        f'{en} {d}{suffix} {y}',
        f'{en[:3]} {d}, {y}',
        f'{d} de {pt} de {y}',
    )


def page_text(path, code):
    data = path.read_bytes()
    if data[:4] == b'%PDF':
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = PDF_PAGES.get(code, range(len(reader.pages)))
        return ' '.join(reader.pages[i].extract_text() or '' for i in pages if i < len(reader.pages))
    text = data.decode('utf-8', 'ignore')
    if 'Just a moment...' in text or 'Attention Required! | Cloudflare' in text:
        return None  # a bot challenge, not the page
    text = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', text, flags=re.DOTALL)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', text)))


def saved_pages(sources, folder):
    """Each source's text from pages saved by hand as FOLDER/<code>.pdf, .html or .htm, or None when none is saved."""
    texts = {}
    for code in sources:
        if code in NOT_SOURCES:
            texts[code] = None
            continue
        found = [p for ext in ('pdf', 'html', 'htm') for p in folder.glob(f'{code}.{ext}')]
        texts[code] = page_text(found[0], code) if found else None
    return texts


def archived(sources):
    """The Internet Archive snapshot of each page in ARCHIVED, as sources for `fetch`."""
    return {
        code: dict(url=f'https://web.archive.org/web/{stamp}id_/{sources[code]["url"]}')
        for code, stamp in ARCHIVED.items()
    }


def _download(url, out):
    result = subprocess.run(
        ['curl', '-s', '-L', '-m', '300', '-A', USER_AGENT, '-o', str(out), '-w', '%{http_code}', url],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() == '200' and out.exists()


def provenance(sources, folder):
    """Where the saved pages came from: each annual report against the charity register's copy (SHA-256), and
    whether the Internet Archive lists a snapshot of each archived page at the time the print gives."""
    reports = {}
    with tempfile.TemporaryDirectory() as tmp:
        for code, document in REGISTER_DOCUMENTS.items():
            saved = folder / f'{code}.pdf'
            out = Path(tmp) / code
            # A large report can come back cut short: up to three tries, then the copy is compared as it came.
            ok = False
            for _ in range(3):
                ok = saved.exists() and _download(REGISTER_URL.format(document=document), out)
                if ok and out.stat().st_size == saved.stat().st_size:
                    break
            reports[code] = dict(
                register_document=document,
                saved_sha256=hashlib.sha256(saved.read_bytes()).hexdigest() if saved.exists() else None,
                identical_to_register=ok and out.read_bytes() == saved.read_bytes(),
            )
        snapshots = {}
        for code, stamp in ARCHIVED.items():
            out = Path(tmp) / f'{code}.json'
            query = urllib.parse.urlencode(dict(url=sources[code]['url'], timestamp=stamp))
            closest = None
            if _download(f'https://archive.org/wayback/available?{query}', out):
                closest = json.loads(out.read_text()).get('archived_snapshots', {}).get('closest')
            snapshots[code] = dict(
                print_gives=stamp if len(stamp) > 4 else None,
                closest=closest and closest.get('timestamp'),
                status=closest and closest.get('status'),
            )
    return dict(annual_reports=reports, archive_snapshots=snapshots)


def deliveries_by_year(text):
    """The hulls a page lists as delivered in each year ("CCGS A and CCGS B delivered in 2025")."""
    counts = {}
    start = text.find('Delivery and acceptance')
    text = text[start:] if start >= 0 else text
    for m in re.finditer(r'((?:(?!delivered\s+in).)*?)delivered\s+in\s+(20\d\d)', text, flags=re.DOTALL):
        counts[int(m.group(2))] = counts.get(int(m.group(2)), 0) + len(re.findall(r'CCGS', m.group(1)))
    return dict(sorted(counts.items()))


def fetch(sources):
    """Each source's text, or None when the page could not be read."""
    texts = {}
    with tempfile.TemporaryDirectory() as tmp:
        for code, source in sources.items():
            out = Path(tmp) / code
            result = subprocess.run(
                [
                    'curl',
                    '-s',
                    '-L',
                    '-m',
                    '300',
                    '-A',
                    USER_AGENT,
                    '-o',
                    str(out),
                    '-w',
                    '%{http_code}',
                    source['url'],
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            ok = result.stdout.strip() == '200' and out.exists()
            texts[code] = page_text(out, code) if ok else None
    return texts


def around(text, start, end, width=90):
    return text[max(0, start - width) : end + width].strip()


def check(texts, via):
    """One row per value and source: found, not found or source not readable, with how the page was read."""
    rows = []
    for record, field, iso, codes in DATES:
        for code in codes:
            text = texts.get(code)
            row = dict(
                record=record, field=field, value=iso, source=code, status='source not readable', context='', via=''
            )
            if text is not None:
                row['via'] = via.get(code, '')
                low = text.lower()
                hit = next((f for f in date_forms(iso) if f.lower() in low), None)
                row['status'] = 'found' if hit else 'not found'
                if hit:
                    i = low.index(hit.lower())
                    row['context'] = around(text, i, i + len(hit))
            rows.append(row)
    for record, field, pattern, codes in VALUES:
        for code in codes:
            text = texts.get(code)
            row = dict(
                record=record, field=field, value=pattern, source=code, status='source not readable', context='', via=''
            )
            if text is not None:
                row['via'] = via.get(code, '')
                m = re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL)
                row['status'] = 'found' if m else 'not found'
                if m:
                    row['context'] = around(text, m.start(), m.end())
            rows.append(row)
    if texts.get('C1'):
        for year, count in deliveries_by_year(texts['C1']).items():
            rows.append(
                dict(
                    record='series 19 m',
                    field=f'deliveries listed for {year}',
                    value=count,
                    source='C1',
                    status='found',
                    context='',
                    via=via.get('C1', ''),
                )
            )
    return rows


def verified(rows, record, field):
    return any(r['record'] == record and r['field'] == field and r['status'] == 'found' for r in rows)


def record_for(record_id, group, operator, type_class, contract, delivery):
    return dict(
        record_id=record_id,
        group=group,
        operator=operator,
        type_class=type_class,
        length_m='15',
        hull_material='',
        contract_date=contract,
        delivery_date=delivery,
        start_date='',
        stated_duration_days='',
        duration_event_pair='',
        notes='',
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('--fetch', action='store_true', help='download the sources and rewrite the check file')
    parser.add_argument(
        '--archive',
        action='store_true',
        help='also seek the values in the Internet Archive snapshots of the pages that refuse automated clients',
    )
    parser.add_argument(
        '--provenance',
        action='store_true',
        help='with --pages: compare the saved annual reports with the charity register and list the archive snapshots',
    )
    parser.add_argument(
        '--pages',
        type=Path,
        help='with --fetch: a folder of pages saved by hand (<code>.pdf or .html), read in place of a source the '
        'download could not read',
    )
    args = parser.parse_args(argv)
    compilation = json.loads(COMPILATION.read_text())
    if args.fetch:
        texts = fetch(compilation['sources'])
        via = {code: 'download' for code, text in texts.items() if text is not None}
        if args.pages:
            for code, text in saved_pages(compilation['sources'], args.pages).items():
                if texts.get(code) is None and text is not None:
                    texts[code] = text
                    via[code] = 'saved page'
        rows = check(texts, via)
        with open(CHECK, 'w', newline='', encoding='utf-8') as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    with open(CHECK, newline='', encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh))
    archive_rows = None
    if args.archive:
        wanted = set(ARCHIVED)
        archive_rows = [
            r
            for r in check(fetch(archived(compilation['sources'])), dict.fromkeys(ARCHIVED, 'Internet Archive'))
            if r['source'] in wanted
        ]
        with open(ARCHIVE_CHECK, 'w', newline='', encoding='utf-8') as fh:
            writer = csv.DictWriter(fh, fieldnames=list(archive_rows[0]))
            writer.writeheader()
            writer.writerows(archive_rows)

    origin = None
    if args.provenance and args.pages:
        origin = provenance(compilation['sources'], args.pages)
        PROVENANCE.write_text(json.dumps(origin, indent=2) + '\n')
    designs, time_scale, design_share = catalogue(load_game(DEFAULT_GAME))
    scored, left_out = [], []
    if verified(rows, 'G1', 'contract') and verified(rows, 'G1', 'receipt after trials'):
        scored.append(record_for('G1', 'E', 'commercial', 'pilot', '2020-09-15', '2021-11-19'))
    else:
        left_out.append(('G1', 'dates not verified'))
    left_out.append(('G2', 'no source fixes the delivery to a day (early January 2022)'))
    left_out.append(('G3', 'the delivery is an announcement bound, not a date'))
    g4 = None
    if all(verified(rows, 'G4', f) for f in ('six phases (12, 12, 7, 12, 12, 7 weeks)', 'length 13.6 m')):
        # Construction start to acceptance is the six phases summed; the hull is composite if R1 says so, otherwise
        # the record is matched in its role pool.
        material = 'composite' if verified(rows, 'G4', 'composite hull') else None
        quoted = interpolate(candidates(designs, 'work', material), 13.6, 'quoted_calibrated')
        observed = 7 * (12 + 12 + 7 + 12 + 12 + 7)
        g4 = dict(
            record_id='G4',
            length_m=13.6,
            hull_material=material,
            observed_start_to_delivery=observed,
            calibrated_start_to_delivery=round(quoted * time_scale * (1 - design_share), 1),
            published_overall_months=17 if verified(rows, 'G4', 'overall 17 months') else None,
        )
        g4['ratio'] = round(g4['calibrated_start_to_delivery'] / observed, 3)
    else:
        left_out.append(('G4', 'phase durations not verified: the sources could not be read'))
    predictions = [predict(r, designs, None, time_scale, design_share) for r in scored]
    for p in predictions:
        p['ratio'] = round(p['calibrated_contract_to_delivery'] / p['observed_contract_to_delivery'], 3)
        # Descriptive, not stated in advance: the prediction at the largest time scale the robustness ensemble samples.
        p['at_time_scale_8_25'] = round(p['calibrated_contract_to_delivery'] * 8.25 / time_scale, 1)
    stress = None
    # The handover page gives the weekday and day without the year; its own date fixes the year (16 December 2021
    # was a Thursday).
    handover = verified(rows, 'stress', 'handover') or (
        verified(rows, 'stress', 'handover on Thursday 16 December')
        and verified(rows, 'stress', 'page dated 17 December 2021')
    )
    if verified(rows, 'stress', 'contract') and handover:
        stress = predict(
            record_for('stress', 'A', 'government', 'sar', '2017-02-21', '2021-12-16'),
            designs,
            None,
            time_scale,
            design_share,
        )
        stress['ratio'] = round(stress['calibrated_contract_to_delivery'] / stress['observed_contract_to_delivery'], 3)
    lifeboat_years = [y for y in SHANNON_YEARS.values() if verified(rows, 'series 13.6 m', f'four new in {y}')]
    listed = {
        int(r['field'].rsplit(' ', 1)[1]): int(r['value'])
        for r in rows
        if r['record'] == 'series 19 m' and r['field'].startswith('deliveries listed for')
    }
    published = dict(
        series_13_6_m=dict(
            four_new_a_year_in=lifeboat_years,
            hull_fit_out_positions=2 if verified(rows, 'series 13.6 m', 'two hull fit-out positions') else None,
            target_per_year=6 if verified(rows, 'series 13.6 m', 'target of six a year') else None,
        ),
        series_19_m=dict(
            deliveries_listed_by_year=listed,
            hulls=sum(listed.values()),
            per_yard_and_year=round(sum(listed.values()) / 2 / len(listed), 2) if listed else None,
            ten_per_yard=verified(rows, 'series 19 m', '20 vessels, 10 per shipyard'),
        ),
    )
    throughput_verified = bool(lifeboat_years) and bool(listed)
    result = dict(
        sources_checked=len({r['source'] for r in rows}),
        values=dict(
            found=sum(r['status'] == 'found' for r in rows),
            not_found=sum(r['status'] == 'not found' for r in rows),
            source_not_readable=sum(r['status'] == 'source not readable' for r in rows),
        ),
        unreadable_sources=sorted({r['source'] for r in rows if r['status'] == 'source not readable'}),
        scored=predictions,
        g4_phases=g4,
        left_out=left_out,
        median_ratio=None if len(predictions) < 3 else 'see decision 8',
        stress_case=stress,
        throughput='compared' if throughput_verified else 'not compared: the published rates could not be verified',
        published_rates=published,
        provenance=origin,
        archive_check=None
        if archive_rows is None
        else dict(
            found=sum(r['status'] == 'found' for r in archive_rows),
            not_found=[f'{r["source"]}: {r["field"]}' for r in archive_rows if r['status'] == 'not found'],
            not_readable=sorted({r['source'] for r in archive_rows if r['status'] == 'source not readable'}),
        ),
        model_time_scale=time_scale,
    )
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'group_G.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
