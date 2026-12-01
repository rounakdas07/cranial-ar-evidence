#!/usr/bin/env python3
"""Bake the reviewed registry snapshot into a single, immediately readable page."""
from datetime import date
from html import escape
import json
from pathlib import Path
import shutil

from analyse import ROOT, DATA, AS_OF

REPO = 'https://github.com/rounakdas07/cranial-ar-evidence'
FUNDING = 'https://xrlabs.ai/news/xrlabs-seed-funding-playground-global'
e = escape


def pretty_date(value):
    if not value:
        return 'Not recorded'
    parts = value.split('-')
    d = date(int(parts[0]), int(parts[1]) if len(parts)>1 else 1, int(parts[2]) if len(parts)>2 else 1)
    return d.strftime('%-d %b %Y') if len(parts)>2 else d.strftime('%b %Y') if len(parts)>1 else parts[0]


def sentence_case(value):
    return value.replace('_', ' ').capitalize() if value else 'Not recorded'


def comparison(row):
    if row['randomised']:
        controls = [a['label'] for a in row['arms'] if a['type'] in ('ACTIVE_COMPARATOR', 'NO_INTERVENTION', 'PLACEBO_COMPARATOR', 'SHAM_COMPARATOR')]
        return '<strong>Randomised</strong><span>Comparator: ' + e('; '.join(controls) or 'not recorded') + '</span>'
    if 'non-concurrent' in row['design_description'].lower():
        return '<strong>Single group in registry</strong><span>Historical control described; non-randomised.</span>'
    return '<strong>' + e(sentence_case(row['model'])) + '</strong><span>' + e('; '.join(a['label'] for a in row['arms']) or 'No arm labels recorded') + '</span>'


def source_cell(row):
    exact = ''.join(f'<a href="{e(a["url"])}">PMID {e(a["pmid"])}</a><span>{e(a["article_label"])}</span>' for a in row['articles'])
    if not exact:
        exact = '<span>No exact-ID PubMed match</span>'
    registry = '<span>Registry results posted</span>' if row['registry_results'] else '<span>No registry results posted</span>'
    refs = ''
    for a in row['other_registry_articles']:
        refs += f'<span class="reference-note">Registry reference: <a href="{e(a["url"])}">PMID {e(a["pmid"])}</a>. {e(a["article_label"])}; no trial-ID match.</span>'
    return exact + registry + refs


def date_cell(row):
    flags = []
    if row['elapsed_estimate']:
        flags.append('Estimated date has passed')
    if row['stale']:
        flags.append('Update over a year old')
    if row['status'] == 'UNKNOWN':
        flags.append('Registry status unknown')
    result = '<strong>' + e(pretty_date(row['primary_date'])) + '</strong>'
    result += '<span>Primary completion · ' + e(row['primary_date_type'].lower() or 'type not recorded') + '</span>'
    if row['completion_date'] != row['primary_date']:
        result += '<span>Study completion: ' + e(pretty_date(row['completion_date'])) + ' (' + e(row['completion_date_type'].lower()) + ')</span>'
    result += '<span>' + e(sentence_case(row['status'])) + '</span><span>Updated ' + e(pretty_date(row['updated'])) + '</span>'
    return result + ''.join('<span class="flag">' + e(x) + '</span>' for x in flags)


def table_row(row):
    outcomes = ''.join('<span class="outcome">' + e(x['measure']) + '</span>' for x in row['primary_outcomes'])
    countries = '; '.join(row['countries']) or 'Country not recorded'
    mixed = '<span class="flag">Mixed cranial/spinal cohort</span>' if row['mixed_cranial_spinal'] else ''
    return f'''<tr id="{e(row['id'])}">
      <th scope="row" data-label="Study"><span class="rank">{row['rank']:02d}</span><a class="study-title" href="{e(row['url'])}">{e(row['title'])}</a><span class="identifier">{e(row['id'])}</span><span>{e(row['sponsor'])}</span><span>{e(countries)}</span>{mixed}</th>
      <td data-label="Dates & status">{date_cell(row)}</td>
      <td data-label="Design & primary endpoints">{comparison(row)}<span>Enrolment: {row['enrollment']} ({e(row['enrollment_type'].lower())})</span>{outcomes}</td>
      <td data-label="Evidence & next action"><strong class="action">{e(row['action'])}</strong>{source_cell(row)}<span class="score">Priority score {row['score']}</span></td>
    </tr>'''


def main():
    rows = json.loads((DATA / 'studies.json').read_text())
    q = json.loads((DATA / 'quality-report.json').read_text())
    facts = q['quality']
    top = rows[:3]
    assert [r['action'] for r in top] == ['Track the next readout', 'Track the next readout', 'Verify with investigators']
    summary = (f"Screening {q['pulled']:,} registry records found {len(rows)} relevant cranial AR studies, including "
               f"{facts['fresh_near_term_studies']} with recent updates and primary completion expected within a year. "
               "Track Seoul’s navigation study and Brainlab’s planning study; first verify Shanghai’s randomised comparison. "
               "Five ongoing records need status checks and three completed studies need publication follow-up; "
               "no posted registry results or exact-ID PubMed matches were found. "
               "This queue supports XRlabs’ funded expansion of clinical evidence.")

    recs = []
    for r in top:
        if r['needs_status_check']:
            why = 'A randomised comparison against ' + '; '.join(a['label'] for a in r['arms'] if a['type'] == 'ACTIVE_COMPARATOR') + '; the registry still says not yet recruiting and was last updated ' + pretty_date(r['updated']) + '.'
        else:
            why = 'Primary completion expected ' + pretty_date(r['primary_date']) + '; measures ' + '; '.join(o['measure'] for o in r['primary_outcomes']) + '.'
        recs.append(f'<li><span class="recommendation-date">{e(pretty_date(r["primary_date"]))}</span><div><a href="#{e(r["id"])}">{e(r["action"])} · {e(r["sponsor"])}</a><p>{e(why)}</p></div></li>')
    drop_rows = ''.join(f'<tr><th scope="row">{e(reason)}</th><td>{count:,}</td></tr>' for reason, count in q['drop_reasons_first_failure'].items())
    sample_rows = ''.join(f'<tr><th scope="row"><a href="{e(r["url"])}">{e(r["id"])}</a></th><td>{e(r["title"])}</td><td>{e(sentence_case(r["status"]))}</td></tr>' for r in q['random_kept_rows'])
    html = f'''<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>11 cranial AR studies, ranked for evidence review | Prepared for XRlabs</title>
<meta name="description" content="890 registry records screened to 11 cranial AR studies. Two upcoming completion dates to track, five status checks and three publication follow-ups. Prepared for XRlabs by Rounak Das.">
<meta property="og:title" content="11 cranial AR studies, ranked for evidence review">
<meta property="og:description" content="A sourced research brief for XRlabs: what to track next, what needs checking, and why.">
<meta name="theme-color" content="#8b3e2f">
<style>
:root{{--ink:#242320;--muted:#655f59;--rule:#d9d5ce;--accent:#8b3e2f;--paper:#fff;}}
*{{box-sizing:border-box}}html{{scroll-behavior:auto}}body{{margin:0;background:var(--paper);color:var(--ink);font:17px/1.55 Georgia,'Times New Roman',serif}}a{{color:var(--accent);text-decoration-thickness:1px;text-underline-offset:3px}}a:hover{{text-decoration-thickness:2px}}a:focus-visible{{outline:2px solid var(--accent);outline-offset:4px}}.page{{max-width:1250px;margin:0 auto;padding:42px 52px 56px}}.edition{{margin:0 0 22px;font-size:13px;letter-spacing:.03em;color:var(--muted);border-bottom:1px solid var(--ink);padding-bottom:14px}}h1{{font-size:clamp(34px,4.3vw,57px);font-weight:400;line-height:1.09;max-width:950px;margin:0 0 24px;letter-spacing:-.025em}}.lede{{font-size:20px;line-height:1.6;max-width:1000px;margin:0 0 16px}}.context{{font-size:14px;color:var(--muted);max-width:980px;margin:0 0 28px}}h2{{font-size:25px;line-height:1.2;font-weight:400;margin:0 0 12px}}h3{{font-size:19px;font-weight:400;margin:24px 0 8px}}.recommendations{{list-style:none;counter-reset:recommendations;margin:0 0 34px;padding:0;border-top:1px solid var(--ink)}}.recommendations li{{display:grid;grid-template-columns:134px 1fr;gap:24px;padding:17px 0;border-bottom:1px solid var(--rule)}}.recommendation-date{{font-size:16px;color:var(--accent)}}.recommendations a{{font-size:18px}}.recommendations p{{margin:4px 0 0;font-size:15px;color:var(--muted);max-width:900px}}.table-intro{{display:flex;align-items:baseline;justify-content:space-between;gap:20px;margin-top:36px}}.table-intro p{{margin:0 0 14px;font-size:14px;color:var(--muted)}}table{{width:100%;border-collapse:collapse;text-align:left}}caption{{text-align:left;font-size:14px;color:var(--muted);padding:0 0 14px}}.studies{{table-layout:fixed;font-size:14px;line-height:1.45}}.studies thead th{{font-size:12px;letter-spacing:.04em;text-transform:uppercase;font-weight:400;padding:11px 18px 11px 0;border-top:1px solid var(--ink);border-bottom:1px solid var(--ink);vertical-align:bottom}}.studies th:first-child{{width:32%}}.studies th:nth-child(2){{width:20%}}.studies th:nth-child(3){{width:28%}}.studies th:nth-child(4){{width:20%}}.studies tbody th,.studies td{{vertical-align:top;font-weight:400;padding:21px 20px 24px 0;border-bottom:1px solid var(--rule);overflow-wrap:anywhere}}.studies tbody tr{{scroll-margin-top:18px}}.studies tbody th{{position:relative;padding-left:33px}}.rank{{position:absolute;left:0;top:22px;font-size:13px;color:var(--muted)}}.studies span{{display:block;margin-top:5px}}.studies .rank{{margin:0}}.study-title{{font-size:17px;line-height:1.3;display:block}}.identifier{{font-size:12px;letter-spacing:.03em;margin-top:10px!important}}.studies strong{{font-weight:400;font-size:15px}}.studies .action{{color:var(--accent)}}.flag{{color:var(--accent);font-style:italic}}.outcome{{border-left:1px solid var(--rule);padding-left:9px;margin-top:11px!important}}.score{{font-size:12px;color:var(--muted);margin-top:12px!important}}.reference-note{{font-size:12px;margin-top:10px!important}}.interpretation{{font-size:14px;color:var(--muted);margin:18px 0 34px;max-width:980px}}.method{{border-top:1px solid var(--ink);padding-top:24px}}.method-grid{{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:56px}}.method p,.method li{{font-size:15px;margin:0 0 12px}}.method ul{{padding-left:20px}}.audit{{font-size:14px;margin-bottom:20px}}.audit th{{font-weight:400}}.audit th,.audit td{{padding:7px 0;border-bottom:1px solid var(--rule)}}.audit td:last-child{{text-align:right;padding-left:15px}}.audit tr.total th,.audit tr.total td{{font-weight:bold}}.sample{{font-size:13px;margin-bottom:26px}}.sample th,.sample td{{font-weight:400;vertical-align:top;padding:9px 13px 9px 0;border-bottom:1px solid var(--rule)}}.sample th{{white-space:nowrap}}.sample td:last-child{{width:145px}}.author{{border-top:1px solid var(--ink);margin-top:30px;padding-top:20px;max-width:100%}}.author p{{max-width:850px;font-size:15px}}.download{{display:inline-block;margin-top:12px;font-size:16px}}.footnote{{font-size:12px;color:var(--muted);margin:24px 0 0}}
@media(max-width:760px){{.page{{padding:25px 22px 35px}}.edition{{font-size:12px;line-height:1.5;margin-bottom:20px}}h1{{font-size:37px}}.lede{{font-size:18px}}.recommendations li{{grid-template-columns:1fr;gap:4px;padding:16px 0}}.recommendations a{{font-size:17px}}.recommendations p{{font-size:14px}}.recommendation-date{{font-size:14px}}.table-intro{{display:block}}.studies,.studies tbody,.studies tr,.studies th,.studies td{{display:block;width:100%!important}}.studies caption{{display:block;width:100%}}.studies thead{{display:none}}.studies tbody tr{{border-top:1px solid var(--ink);padding:19px 0}}.studies tbody th,.studies td{{border:0;padding:10px 0;font-size:15px}}.studies tbody th{{padding:0 0 12px 32px}}.rank{{top:2px}}.study-title{{font-size:20px}}.studies td::before{{content:attr(data-label);display:block;color:var(--muted);font-size:12px;letter-spacing:.04em;text-transform:uppercase;border-bottom:1px solid var(--rule);padding-bottom:5px;margin-bottom:8px}}.method-grid{{grid-template-columns:1fr;gap:8px}}.sample{{font-size:12px}}.sample th,.sample td{{padding-right:8px}}.sample td:last-child{{width:auto}}.sample th{{white-space:normal;overflow-wrap:anywhere;width:29%}}.footnote{{line-height:1.6}}}}
@media(prefers-reduced-motion:reduce){{html{{scroll-behavior:auto}}}}
@media print{{.page{{max-width:none;padding:0}}body{{font-size:11pt}}.studies{{font-size:9pt}}a{{color:#242320}}tr{{break-inside:avoid}}.download{{display:none}}}}
</style>
</head><body><main class="page">
<header><p class="edition">Prepared for XRlabs by Rounak Das · 1 December 2026 · Independent research brief</p>
<h1>11 cranial AR studies,<br>ranked for evidence review</h1>
<p class="lede">{e(summary)}</p>
<p class="context">Company context: XRlabs’ <a href="{FUNDING}">$8.4m seed announcement</a> names clinical evidence and UK, European and US regulatory pathways as uses of funding. This is a public registry watchlist, not a clinical evaluation of XRlabs’ products.</p></header>
<section aria-labelledby="next"><h2 id="next">Three actions to take first</h2><ol class="recommendations">{''.join(recs)}</ol></section>
<section aria-labelledby="queue"><div class="table-intro"><h2 id="queue">The evidence review queue</h2><p>{facts['randomised_studies']} randomised studies · {facts['record_checks']} records needing follow-up</p></div>
<table class="studies"><caption>Ranked by the rule below. Dates are primary completion dates; estimated dates are plans, not confirmed readouts. All rows link to the original registry.</caption><thead><tr><th scope="col">Study / sponsor</th><th scope="col">Dates / status</th><th scope="col">Design / primary endpoints</th><th scope="col">Evidence / next action</th></tr></thead><tbody>{''.join(table_row(r) for r in rows)}</tbody></table>
<p class="interpretation"><strong>Read the gaps carefully.</strong> “No exact-ID PubMed match” means that this automated lookup found no article carrying the registry identifier in the searched metadata. It does not mean that the study is unpublished. A registry reference may be background literature, even when the registry calls it a result.</p></section>
<section class="method" aria-labelledby="method"><h2 id="method">Method and limits</h2><div class="method-grid"><div>
<h3>Sources and scope</h3><p>Retrieved on 1 December 2026 from <a href="https://clinicaltrials.gov/">ClinicalTrials.gov</a>, <a href="https://www.isrctn.com/">ISRCTN</a> and <a href="https://pubmed.ncbi.nlm.nih.gov/">PubMed</a>. Registry query: “augmented reality” OR “mixed reality” OR “extended reality” OR holographic OR neuronavigation. All countries were eligible; no patient-level data were used.</p>
<p>The script requires a cranial condition or application in the title/conditions, an AR/MR/XR term in the title or intervention, and a surgical planning/navigation term. It excludes non-operative treatment, rehabilitation, patient communication, healthy volunteers, training, phantoms and cadavers. Closed studies must have overall completion on or after 1 December 2021; ongoing records remain eligible even when their estimated dates have passed. One mixed cranial/spinal cohort is explicitly marked.</p>
<p>For ClinicalTrials.gov, intervention names are used rather than background descriptions. ISRCTN provides free-text interventions. Duplicate identifiers and explicit cross-registration IDs are removed. Whitespace is normalised; missing values remain “not recorded”. No study-specific overrides or manual labels are used.</p>
<h3>Priority score</h3><p>+4 for posted registry results or an exact-ID PubMed article; +3 for randomised allocation; +2 for a registry update within 365 days; +1 for estimated primary completion within the next 365 days; −2 when an ongoing record needs a status check or a completed record needs publication follow-up. Equal scores sort by primary completion date, then registry ID.</p>
<p>A status check is triggered by an unknown status, an update over 365 days old, or an elapsed estimated primary completion date. A completed record without posted results or an exact-ID article triggers publication follow-up. Month-only dates are evaluated as intervals; December 2026 is not treated as elapsed on 1 December. Scores prioritise review work, not clinical quality or regulatory suitability.</p>
<h3>Publication matching</h3><p>Each retained registry ID is searched in PubMed. A match requires the exact ID in the article title, abstract or accession metadata; references citing another article do not count. Registry PMIDs are fetched separately and displayed as references when no ID match exists. Review and protocol titles/publication types are labelled automatically, and any other article still requires appraisal.</p>
<h3>What this cannot establish</h3><p>This is a narrow, reproducible watchlist, not a systematic review. It misses unregistered work, records outside these registries, studies with unrecognised terminology, and papers without trial IDs. VR-only work and AR mentioned solely in background prose are excluded. Registry status, enrolment and dates are investigator-reported; planned enrolment is not treated as actual recruitment. Brainlab’s record includes a survey group, and the mixed cranial/spinal study does not give a cranial-only enrolment total.</p>
<p>There are two retained records without country lists; country is not inferred from the sponsor. Primary endpoints are displayed as registered, without claiming that their results validate XRlabs’ platform. These are research leads, not confirmed commercial partners.</p>
<p><a href="{REPO}">Reproducible scripts, source snapshots and screening audit</a></p>
</div><aside aria-label="Data quality report"><h3>Quality report</h3><table class="audit"><tbody>
<tr><th scope="row">ClinicalTrials.gov records pulled</th><td>861</td></tr><tr><th scope="row">ISRCTN records pulled</th><td>29</td></tr><tr class="total"><th scope="row">Total records screened</th><td>890</td></tr>{drop_rows}<tr><th scope="row">Duplicates removed</th><td>0</td></tr><tr class="total"><th scope="row">Records retained</th><td>11</td></tr></tbody></table>
<p>Drop reasons are mutually exclusive and assigned at the first failed rule. All 11 retained records are from ClinicalTrials.gov; none of the 29 ISRCTN records met the complete filter.</p>
<table class="audit"><tbody><tr><th scope="row">Missing primary dates</th><td>0</td></tr><tr><th scope="row">Missing last updates</th><td>0</td></tr><tr><th scope="row">Missing enrolment</th><td>0</td></tr><tr><th scope="row">Missing country lists</th><td>2</td></tr><tr><th scope="row">Exact-ID PubMed matches</th><td>0</td></tr><tr><th scope="row">Posted registry results</th><td>0</td></tr></tbody></table>
<p>Eight records need follow-up: five ongoing records need status checks; three completed records need publication checks. Absence of a link is not evidence of absence of a publication.</p></aside></div>
<h3>Ten randomly selected retained rows for spot-checking</h3><p>Sampled without replacement using seed 20261201. Open the registry to check eligibility, dates and design against the table.</p><table class="sample"><thead><tr><th scope="col">Registry ID</th><th scope="col">Registered study title</th><th scope="col">Registry status</th></tr></thead><tbody>{sample_rows}</tbody></table></section>
<footer class="author"><h2>About the author</h2><p>I’m Rounak Das, a second-year medical student at Nottingham, a published co-author on NHS cancer dataset research and an AI Research Lead Intern at OncoFlow AI. I built this to reduce the work of checking emerging cranial AR evidence while learning from the clinical questions XRlabs is tackling.</p><a class="download" href="cranial-ar-studies.csv" download>Download the cleaned CSV · 11 studies</a><p class="footnote">Independent work prepared for XRlabs; no affiliation or endorsement implied. Snapshot: 1 December 2026.</p></footer>
</main></body></html>'''
    (ROOT / 'index.html').write_text(html, encoding='utf-8')
    dist = ROOT / 'dist'; dist.mkdir(exist_ok=True)
    for name in ('index.html', 'cranial-ar-studies.csv'):
        shutil.copyfile(ROOT / name, dist / name)
    print(f'Built {len(rows)} fully rendered study rows; {len(html):,} characters')


if __name__ == '__main__':
    main()
