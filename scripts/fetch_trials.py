#!/usr/bin/env python3
"""Retrieve full, public trial records; never label individual studies by hand."""
import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data' / 'raw'
QUERY = '"augmented reality" OR "mixed reality" OR "extended reality" OR holographic OR neuronavigation'
BASE = 'https://clinicaltrials.gov/api/v2/studies'


def get(url):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'RounakDas-ResearchBrief/1.0'})
            with urllib.request.urlopen(req, timeout=45) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code < 500 and exc.code != 429:
                raise
            if attempt == 2:
                raise
        except (TimeoutError, urllib.error.URLError):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    pages, token, number = [], None, 0
    while True:
        number += 1
        params = {'query.term': QUERY, 'format': 'json', 'pageSize': 1000, 'countTotal': 'true'}
        if token:
            params['pageToken'] = token
        url = BASE + '?' + urllib.parse.urlencode(params)
        body = get(url)
        data = json.loads(body)
        name = f'clinicaltrials-{number:03d}.json.gz'
        (RAW / name).write_bytes(gzip.compress(body, mtime=0))
        pages.append({'file': name, 'url': url, 'records': len(data['studies']),
                      'sha256_uncompressed': hashlib.sha256(body).hexdigest()})
        print(f'ClinicalTrials.gov page {number}: {len(data["studies"])} records', flush=True)
        token = data.get('nextPageToken')
        if not token:
            break
    manifest = {'as_of': '2026-12-01', 'retrieved_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                'query': QUERY, 'source': BASE, 'reported_total': data['totalCount'],
                'downloaded_records': sum(p['records'] for p in pages), 'pages': pages}
    (RAW / 'clinicaltrials-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    assert manifest['reported_total'] == manifest['downloaded_records'], 'Incomplete ClinicalTrials.gov download'
    fetch_isrctn()


def fetch_isrctn():
    url = 'https://www.isrctn.com/api/query/format/default?' + urllib.parse.urlencode({'q': QUERY, 'limit': 100})
    body = get(url)
    root = ET.fromstring(body)
    for element in root.iter():
        element.tag = element.tag.split('}')[-1]
    count = len(root.findall('fullTrial/trial'))
    assert count == int(root.attrib['totalCount']), 'ISRCTN limit reached: split the query before proceeding'
    (RAW / 'isrctn.xml').write_bytes(body)
    manifest = {'source': 'ISRCTN', 'query': QUERY, 'url': url, 'records': count,
                'retrieved_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                'sha256': hashlib.sha256(body).hexdigest()}
    (RAW / 'isrctn-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(f'ISRCTN: {count} records', flush=True)


if __name__ == '__main__':
    main()
