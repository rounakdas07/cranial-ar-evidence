#!/usr/bin/env python3
"""Exact-ID PubMed lookup plus independently labelled registry references."""
from datetime import datetime, timezone
import hashlib
import json
import re
import time
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

from analyse import DATA, RAW, clean, screen
from fetch_trials import get

BASE = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/'


def text(node):
    return clean(' '.join(node.itertext())) if node is not None else ''


def main():
    rows, _, _ = screen()
    ids = sorted(r['id'] for r in rows)
    query = ' OR '.join(identifier + '[All Fields]' for identifier in ids)
    search_url = BASE + 'esearch.fcgi?' + urlencode({'db': 'pubmed', 'term': query, 'retmode': 'json', 'retmax': 1000, 'tool': 'RounakDasEvidenceBrief'})
    body = get(search_url)
    (RAW / 'pubmed-search.json').write_bytes(body)
    result = json.loads(body)['esearchresult']
    assert int(result['count']) == len(result['idlist']), 'Truncated PubMed search'
    ref_ids = {ref['pmid'] for row in rows for ref in row['registry_references'] if ref.get('pmid')}
    pmids = sorted(set(result['idlist']) | ref_ids)
    time.sleep(0.4)
    if pmids:
        fetch_url = BASE + 'efetch.fcgi?' + urlencode({'db': 'pubmed', 'id': ','.join(pmids), 'retmode': 'xml', 'tool': 'RounakDasEvidenceBrief'})
        xml = get(fetch_url)
    else:
        fetch_url, xml = '', b'<PubmedArticleSet/>'
    (RAW / 'pubmed.xml').write_bytes(xml)
    articles = []
    for item in ET.fromstring(xml).findall('PubmedArticle'):
        cit = item.find('MedlineCitation'); article = cit.find('Article')
        pmid = cit.findtext('PMID')
        title = text(article.find('ArticleTitle'))
        abstract = text(article.find('Abstract'))
        datalink = text(article.find('DataBankList'))
        # Exact identifiers only in title, abstract, or registry accession metadata.
        # References citing a trial paper do not create a match.
        match_text = title + ' ' + abstract + ' ' + datalink
        trial_ids = sorted(set(re.findall(r'\b(?:NCT\d{8}|ISRCTN\d{8})\b', match_text, re.I)))
        types = [text(x) for x in article.findall('PublicationTypeList/PublicationType')]
        kinds = ' '.join(types) + ' ' + title
        if re.search(r'\breview\b|meta.analysis', kinds, re.I):
            label = 'Review article'
        elif re.search(r'\bprotocol\b', kinds, re.I):
            label = 'Protocol article'
        else:
            label = 'Article; results require appraisal'
        articles.append({'pmid': pmid, 'url': 'https://pubmed.ncbi.nlm.nih.gov/' + pmid + '/',
                         'title': title, 'journal': text(article.find('Journal/Title')),
                         'publication_date': text(article.find('Journal/JournalIssue/PubDate')),
                         'publication_types': types, 'article_label': label,
                         'trial_ids': trial_ids, 'exact_id_matches': sorted(set(ids) & set(trial_ids)),
                         'match_fields': [name for name, value in [('title', title), ('abstract', abstract), ('accession metadata', datalink)] if any(i in value.upper() for i in ids)]})
    assert set(pmids) == {a['pmid'] for a in articles}, 'PubMed did not return all requested records'
    (DATA / 'publications.json').write_text(json.dumps(articles, indent=2, ensure_ascii=False) + '\n')
    manifest = {'retrieved_at_utc': datetime.now(timezone.utc).isoformat(), 'query': query,
                'searched_trial_ids': ids, 'search_url': search_url, 'search_count': int(result['count']),
                'search_pmids': result['idlist'], 'registry_reference_pmids': sorted(ref_ids),
                'fetch_url': fetch_url, 'search_sha256': hashlib.sha256(body).hexdigest(),
                'xml_sha256': hashlib.sha256(xml).hexdigest()}
    (RAW / 'pubmed-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(articles, indent=2))


if __name__ == '__main__':
    main()
