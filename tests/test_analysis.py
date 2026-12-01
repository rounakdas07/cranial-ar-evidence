import copy
import csv
from datetime import date
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from analyse import bounds, ct_row, enrich, exclusion


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads((ROOT / 'data/retained-registry-records.json').read_text())
        cls.rows = json.loads((ROOT / 'data/studies.json').read_text())
        cls.pubs = json.loads((ROOT / 'data/publications.json').read_text())
        cls.base = ct_row(cls.raw[0])

    def test_partial_dates_are_intervals(self):
        self.assertEqual(bounds('2026-12'), (date(2026,12,1),date(2026,12,31)))
        self.assertEqual(bounds('2024-02')[1], date(2024,2,29))
        self.assertEqual(bounds('2026')[1], date(2026,12,31))

    def test_month_of_analysis_is_not_elapsed(self):
        r = copy.deepcopy(self.base)
        r.update(status='RECRUITING', primary_date='2026-12', primary_date_type='ESTIMATED', updated='2026-11-20')
        r = enrich(r, [])
        self.assertFalse(r['elapsed_estimate'])
        self.assertTrue(r['due_12_months'])

    def test_elapsed_estimate_does_not_change_status(self):
        r = copy.deepcopy(self.base)
        r.update(status='RECRUITING', primary_date='2025-12', primary_date_type='ESTIMATED')
        out = enrich(r, [])
        self.assertEqual(out['status'], 'RECRUITING')
        self.assertTrue(out['needs_status_check'])
        self.assertEqual(out['action'], 'Verify with investigators')

    def test_old_primary_but_recent_overall_completion_is_retained(self):
        r = copy.deepcopy(self.base)
        r.update(status='COMPLETED', primary_date='2019-01-18', completion_date='2022-07-14')
        self.assertIsNone(exclusion(r))
        r['completion_date'] = '2021-06-01'
        self.assertEqual(exclusion(r), 'Study completion before 1 December 2021')

    def test_nonoperative_ar_is_excluded(self):
        r = copy.deepcopy(self.base)
        r.update(focus_text='Mixed reality neuronavigation for transcranial magnetic stimulation', cranial_text='Brain stimulation')
        self.assertEqual(exclusion(r), 'Non-operative therapy or rehabilitation')

    def test_consent_is_excluded(self):
        r = copy.deepcopy(self.base)
        r.update(title='AR to understand the risks of brain surgery', focus_text='Augmented reality in brain surgery', cranial_text='Brain surgery')
        self.assertEqual(exclusion(r), 'Patient communication or consent focus')

    def test_background_only_ar_is_excluded(self):
        r = copy.deepcopy(self.base)
        r.update(title='Brain surgery ultrasound', focus_text='Brain surgery ultrasound', cranial_text='Brain tumour')
        self.assertEqual(exclusion(r), 'No AR/MR/XR application in title or intervention')

    def test_healthy_volunteers_are_excluded(self):
        r = copy.deepcopy(self.base); r['healthy_volunteers'] = True
        self.assertEqual(exclusion(r), 'Healthy volunteer, training, phantom or cadaver focus')

    def test_registry_result_reference_is_not_an_exact_id_match(self):
        r = copy.deepcopy(self.base)
        r['registry_references'] = [{'pmid': '123', 'type': 'RESULT'}]
        out = enrich(r, [{'pmid':'123','trial_ids':[],'article_label':'Review article'}])
        self.assertEqual(out['articles'], [])
        self.assertEqual(len(out['other_registry_articles']), 1)
        self.assertEqual(out['score_parts']['exact_id_article_or_posted_results'], 0)

    def test_completed_record_asks_for_publication_not_recruitment(self):
        r = copy.deepcopy(self.base)
        r.update(status='COMPLETED', registry_results=False, registry_references=[])
        out = enrich(r, [])
        self.assertFalse(out['needs_status_check'])
        self.assertEqual(out['action'], 'Check publication links')

    def test_randomisation_uses_structured_allocation(self):
        r = copy.deepcopy(self.base)
        r.update(allocation='NA', design_description='Historical non-concurrent controls', model='SINGLE_GROUP')
        self.assertFalse(enrich(r, [])['randomised'])

    def test_audit_reconciles_and_csv_matches(self):
        with (ROOT / 'data/screening-audit.csv').open() as f: audit = list(csv.DictReader(f))
        with (ROOT / 'cranial-ar-studies.csv').open() as f: cleaned = list(csv.DictReader(f))
        q = json.loads((ROOT / 'data/quality-report.json').read_text())
        self.assertEqual(len(audit), q['pulled'])
        self.assertEqual(q['kept'] + sum(q['drop_reasons_first_failure'].values()), q['pulled'])
        expected = {r['id'] for r in audit if r['decision']=='keep'}
        self.assertEqual(expected, {r['id'] for r in self.rows})
        self.assertEqual(expected, {r['id'] for r in cleaned})
        self.assertEqual(len(expected),len(cleaned))
        self.assertEqual(len(q['random_kept_rows']), min(10,len(expected)))

    def test_scores_and_order(self):
        for row in self.rows:
            self.assertEqual(row['score'],sum(row['score_parts'].values()))
        self.assertEqual(self.rows,sorted(self.rows,key=lambda r:(-r['score'],r['primary_date'] or '9999',r['id'])))

    def test_page_has_all_data_without_javascript(self):
        content = (ROOT / 'index.html').read_text()
        for row in self.rows:
            self.assertIn('id="'+row['id']+'"', content)
            self.assertIn(row['url'], content)
        self.assertNotIn('<script',content)
        self.assertNotIn('Loading',content)
        class Links(HTMLParser):
            def __init__(self): super().__init__(); self.downloads=[]
            def handle_starttag(self, tag, attrs):
                attrs=dict(attrs)
                if tag=='a' and 'download' in attrs:self.downloads.append(attrs['href'])
        p=Links();p.feed(content)
        self.assertEqual(p.downloads,['cranial-ar-studies.csv'])


if __name__ == '__main__':
    unittest.main()
