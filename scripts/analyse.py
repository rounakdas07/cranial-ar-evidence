#!/usr/bin/env python3
"""Deterministic registry screen. No individual study overrides or hand labels."""
import calendar
from collections import Counter
import csv
from datetime import date, timedelta
import gzip
import json
from pathlib import Path
import random
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
RAW, DATA = ROOT / 'data/raw', ROOT / 'data'
AS_OF = date(2026, 12, 1)
CUTOFF = date(2021, 12, 1)
CRANIAL = re.compile(r'\bbrain\w*|\bcranial\b|intracranial|neurosurg|neuronavig|glioma|skull|ventricul|pituitary|meningioma|cerebral|subdural|hydroceph', re.I)
AR = re.compile(r'augmented reality|mixed reality|extended reality|holograph|hololens|magic leap|\bAR[- ](?:based|assisted|guided)', re.I)
SURGICAL = re.compile(r'surg|operativ|craniotom|resection|drain|ventriculostom|neuronavig|navigation|planning', re.I)
NONOPERATIVE = re.compile(r'transcranial magnetic|transcranial direct|\brTMS\b|rehabilitat|vestibular|music therapy|dichoptic', re.I)
CONSENT = re.compile(r'communication|informed consent|patient education|understand.{0,30}risks', re.I)
NONPATIENT = re.compile(r'\bphantom|\bcadaver|healthy volunteers|medical students|surgical trainees', re.I)


def clean(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def bounds(value):
    """Preserve partial dates as intervals; never invent day-level certainty."""
    if not value:
        return None, None
    parts = [int(x) for x in value[:10].split('-')]
    y = parts[0]
    m = parts[1] if len(parts) > 1 else 1
    lower = date(y, m, parts[2] if len(parts) > 2 else 1)
    upper = date(y, parts[1] if len(parts) > 1 else 12,
                 parts[2] if len(parts) > 2 else calendar.monthrange(y, parts[1] if len(parts) > 1 else 12)[1])
    return lower, upper


def ct_row(study):
    p = study['protocolSection']
    i, s = p['identificationModule'], p['statusModule']
    a, d = p.get('armsInterventionsModule', {}), p.get('designModule', {})
    title = clean(i.get('briefTitle'))
    names = [clean(x.get('name')) for x in a.get('interventions', [])]
    conditions = [clean(x) for x in p.get('conditionsModule', {}).get('conditions', [])]
    pc, co = s.get('primaryCompletionDateStruct', {}), s.get('completionDateStruct', {})
    info, en = d.get('designInfo', {}), d.get('enrollmentInfo', {})
    return {
        'id': i['nctId'], 'source': 'ClinicalTrials.gov', 'url': 'https://clinicaltrials.gov/study/' + i['nctId'],
        'title': title, 'conditions': conditions, 'intervention_names': names,
        'focus_text': title + ' ' + ' '.join(names), 'cranial_text': title + ' ' + ' '.join(conditions),
        'healthy_volunteers': p.get('eligibilityModule', {}).get('healthyVolunteers'),
        'status': s.get('overallStatus', 'NOT_RECORDED'),
        'primary_date': pc.get('date', ''), 'primary_date_type': pc.get('type', ''),
        'completion_date': co.get('date', ''), 'completion_date_type': co.get('type', ''),
        'updated': s.get('lastUpdatePostDateStruct', {}).get('date', ''),
        'first_posted': s.get('studyFirstPostDateStruct', {}).get('date', ''),
        'enrollment': en.get('count'), 'enrollment_type': en.get('type', ''),
        'study_type': d.get('studyType', ''), 'allocation': info.get('allocation', ''),
        'model': info.get('interventionModel', info.get('observationalModel', '')),
        'design_description': clean(info.get('interventionModelDescription')),
        'arms': [{'label': clean(x.get('label')), 'type': x.get('type', ''), 'description': clean(x.get('description'))} for x in a.get('armGroups', [])],
        'primary_outcomes': [{'measure': clean(x.get('measure')), 'time_frame': clean(x.get('timeFrame'))} for x in p.get('outcomesModule', {}).get('primaryOutcomes', [])],
        'countries': sorted({x['country'] for x in p.get('contactsLocationsModule', {}).get('locations', []) if x.get('country')}),
        'sponsor': clean(p.get('sponsorCollaboratorsModule', {}).get('leadSponsor', {}).get('name')),
        'registry_results': bool(study.get('hasResults')),
        'registry_references': p.get('referencesModule', {}).get('references', []),
        'secondary_ids': [clean(x.get('id')).upper() for x in i.get('secondaryIdInfos', [])],
    }


def isrctn_rows():
    root = ET.parse(RAW / 'isrctn.xml').getroot()
    for element in root.iter():
        element.tag = element.tag.split('}')[-1]
    trials = root.findall('fullTrial/trial')
    assert len(trials) == int(root.attrib['totalCount']), 'Truncated ISRCTN download'
    rows = []
    for t in trials:
        identifier = t.attrib['publicIdentifierCanonical']
        title = clean(t.findtext('trialDescription/title'))
        scientific = clean(t.findtext('trialDescription/scientificTitle'))
        conditions = [clean(x.text) for x in t.findall('conditions/condition/description')]
        interventions = [clean(x.text) for x in t.findall('interventions/intervention/description')]
        # ISRCTN exposes free-text interventions, not CT.gov's short intervention-name field.
        focus = title + ' ' + scientific + ' ' + ' '.join(interventions)
        rows.append({'id': identifier, 'source': 'ISRCTN', 'url': 'https://www.isrctn.com/' + identifier,
                     'title': title, 'conditions': conditions, 'focus_text': focus,
                     'cranial_text': title + ' ' + scientific + ' ' + ' '.join(conditions),
                     'healthy_volunteers': None, 'first_posted': '', 'secondary_ids': [],
                     'status': 'NOT_NORMALISED', 'completion_date': '', 'completion_date_type': ''})
    return rows


def exclusion(row):
    if not row['id'] or not row['title']:
        return 'Missing identifier or title'
    if not CRANIAL.search(row['cranial_text']):
        return 'No cranial condition or application in title/conditions'
    if not AR.search(row['focus_text']):
        return 'No AR/MR/XR application in title or intervention'
    if NONOPERATIVE.search(row['focus_text']):
        return 'Non-operative therapy or rehabilitation'
    if CONSENT.search(row['title']):
        return 'Patient communication or consent focus'
    if row.get('healthy_volunteers') is True or NONPATIENT.search(row['title']):
        return 'Healthy volunteer, training, phantom or cadaver focus'
    if not SURGICAL.search(row['focus_text']):
        return 'No surgical planning or navigation application'
    if row['first_posted'] and bounds(row['first_posted'])[0] > AS_OF:
        return 'First posted after the analysis date'
    if row['status'] in ('COMPLETED', 'TERMINATED', 'WITHDRAWN'):
        if not row['completion_date']:
            return 'Closed study without a completion date'
        if bounds(row['completion_date'])[1] < CUTOFF:
            return 'Study completion before 1 December 2021'
    return None


def screen():
    manifest = json.loads((RAW / 'clinicaltrials-manifest.json').read_text())
    studies = []
    for page in manifest['pages']:
        studies.extend(json.loads(gzip.decompress((RAW / page['file']).read_bytes()))['studies'])
    assert len(studies) == manifest['reported_total']
    rows = [ct_row(x) for x in studies] + isrctn_rows()
    seen, kept, audit = set(), [], []
    for row in sorted(rows, key=lambda x: (x['source'] != 'ClinicalTrials.gov', x['id'])):
        ids = {row['id'], *re.findall(r'NCT\d{8}|ISRCTN\d{8}', ' '.join(row.get('secondary_ids', [])))}
        reason = 'Duplicate registry identifier or explicit cross-registration' if ids & seen else exclusion(row)
        seen.update(ids)
        audit.append({'id': row['id'], 'source': row['source'], 'title': row['title'],
                      'decision': 'drop' if reason else 'keep', 'reason': reason or 'All criteria met', 'url': row['url']})
        if not reason:
            kept.append(row)
    # Fail rather than silently omit metadata if a future ISRCTN record passes the screen.
    assert all(x['source'] == 'ClinicalTrials.gov' for x in kept), 'Add full ISRCTN date/design normalisation before including a retained record'
    return kept, audit, studies


def enrich(row, publications):
    row = dict(row)
    update = bounds(row['updated'])[1]
    row['stale'] = update is None or (AS_OF - update).days > 365
    lower, upper = bounds(row['primary_date'])
    closed = row['status'] in ('COMPLETED', 'TERMINATED', 'WITHDRAWN')
    row['elapsed_estimate'] = bool(not closed and upper and upper < AS_OF and row['primary_date_type'] == 'ESTIMATED')
    row['due_12_months'] = bool(not closed and lower and upper >= AS_OF and lower <= AS_OF + timedelta(days=365))
    row['needs_status_check'] = not closed and (row['stale'] or row['elapsed_estimate'] or row['status'] == 'UNKNOWN')
    row['randomised'] = row['allocation'] == 'RANDOMIZED'
    row['articles'] = [x for x in publications if row['id'] in x.get('trial_ids', [])]
    row['other_registry_articles'] = [x for x in publications if x['pmid'] in {r.get('pmid') for r in row['registry_references']} and row['id'] not in x.get('trial_ids', [])]
    row['needs_publication_check'] = closed and not row['articles'] and not row['registry_results']
    row['needs_record_check'] = row['needs_status_check'] or row['needs_publication_check']
    row['mixed_cranial_spinal'] = bool(re.search(r'\bspinal\b|\bspine\b', row['title'], re.I))
    # Review priority, not quality of evidence. Independent and additive components.
    row['score_parts'] = {
        'exact_id_article_or_posted_results': 4 if row['articles'] or row['registry_results'] else 0,
        'randomised_design': 3 if row['randomised'] else 0,
        'updated_within_365_days': 2 if not row['stale'] else 0,
        'primary_completion_within_12_months': 1 if row['due_12_months'] else 0,
        'record_check_needed': -2 if row['needs_record_check'] else 0,
    }
    row['score'] = sum(row['score_parts'].values())
    if row['articles'] or row['registry_results']:
        row['action'] = 'Read linked evidence'
        row['reason'] = 'Exact registry-ID article or posted results located; appraise the methods and findings.'
    elif row['needs_status_check']:
        row['action'] = 'Verify with investigators'
        row['reason'] = 'Confirm recruitment and completion dates before using this record for planning.'
    elif row['needs_publication_check']:
        row['action'] = 'Check publication links'
        row['reason'] = 'Completed record without an exact-ID PubMed match or posted registry results; ask for the report.'
    elif row['due_12_months']:
        row['action'] = 'Track the next readout'
        row['reason'] = 'Recent registry update and primary completion expected within 12 months.'
    else:
        row['action'] = 'Keep under observation'
        row['reason'] = 'Recent registry update; primary completion is more than 12 months away.'
    return row


def write_csv(path, rows, fields):
    with path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    rows, audit, raw_studies = screen()
    pub_path = DATA / 'publications.json'
    publications = json.loads(pub_path.read_text()) if pub_path.exists() else []
    rows = [enrich(r, publications) for r in rows]
    rows.sort(key=lambda r: (-r['score'], r['primary_date'] or '9999', r['id']))
    for rank, row in enumerate(rows, 1):
        row['rank'] = rank
        row.pop('focus_text'); row.pop('cranial_text')
    (DATA / 'studies.json').write_text(json.dumps(rows, indent=2, ensure_ascii=False) + '\n')
    write_csv(DATA / 'screening-audit.csv', audit, list(audit[0]))
    kept_ids = {r['id'] for r in rows}
    (DATA / 'retained-registry-records.json').write_text(json.dumps([s for s in raw_studies if s['protocolSection']['identificationModule']['nctId'] in kept_ids], indent=2) + '\n')
    fields = ['rank','id','title','score','action','reason','status','primary_date','primary_date_type',
              'completion_date','completion_date_type','updated','stale','elapsed_estimate','enrollment','enrollment_type',
              'study_type','allocation','model','design_description','arms','primary_outcomes','countries','sponsor',
              'registry_results','exact_id_pmids','other_registry_pmids','url']
    csv_rows = []
    for row in rows:
        export = {k: row.get(k, '') for k in fields}
        for k in ('arms','primary_outcomes','countries'):
            export[k] = json.dumps(row[k], ensure_ascii=False)
        export['exact_id_pmids'] = '; '.join(x['pmid'] for x in row['articles'])
        export['other_registry_pmids'] = '; '.join(x['pmid'] for x in row['other_registry_articles'])
        csv_rows.append(export)
    write_csv(ROOT / 'cranial-ar-studies.csv', csv_rows, fields)
    sample = random.Random(20261201).sample(rows, min(10, len(rows)))
    report = {'as_of': AS_OF.isoformat(), 'pulled': len(audit), 'source_counts': dict(Counter(x['source'] for x in audit)),
              'kept': len(rows), 'dropped': len(audit)-len(rows),
              'drop_reasons_first_failure': dict(Counter(x['reason'] for x in audit if x['decision'] == 'drop')),
              'quality': {'blank_primary_dates': sum(not r['primary_date'] for r in rows),
                          'blank_last_updates': sum(not r['updated'] for r in rows),
                          'missing_enrollment': sum(r['enrollment'] is None for r in rows),
                          'missing_country_lists': sum(not r['countries'] for r in rows),
                          'exact_id_article_studies': sum(bool(r['articles']) for r in rows),
                          'registry_results_studies': sum(r['registry_results'] for r in rows),
                          'status_checks': sum(r['needs_status_check'] for r in rows),
                          'publication_checks': sum(r['needs_publication_check'] for r in rows),
                          'record_checks': sum(r['needs_record_check'] for r in rows),
                          'fresh_near_term_studies': sum(r['due_12_months'] and not r['needs_status_check'] for r in rows),
                          'randomised_studies': sum(r['randomised'] for r in rows)},
              'random_seed': 20261201, 'random_kept_rows': [{'id': r['id'], 'title': r['title'], 'status': r['status'], 'primary_date': r['primary_date'], 'url': r['url']} for r in sample]}
    (DATA / 'quality-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
