# Cranial AR studies for evidence review

An independent research brief prepared for **XRlabs by Rounak Das**, 1 December 2026.

**[Read the brief](https://rounakdas07.github.io/cranial-ar-evidence/)** · [Cleaned CSV](cranial-ar-studies.csv) · [Quality report](data/quality-report.json)

890 public registry records were screened to 11 studies of cranial surgical planning or navigation using augmented, mixed or extended reality. Two have recent registry updates and primary completion expected within 12 months. Five ongoing records need status checks; three completed records need publication follow-up.

No posted registry results or exact-ID PubMed matches were found for these 11 studies. That is a **linkage finding**, not a claim that the studies are unpublished. Two registry-listed publications lack a matching trial ID in the searched PubMed metadata; one is a systematic review. Neither is treated as a verified result of the linked trial.

## Why this question

XRlabs’ [19 October 2026 funding announcement](https://xrlabs.ai/news/xrlabs-seed-funding-playground-global) reports an $8.4m seed round to grow engineering and clinical teams, advance regulatory pathways and expand clinical evidence. Its [technology page](https://xrlabs.ai/technology) describes surgical planning software and a SurgicalOS platform in development, initially focused on cranial microsurgery.

Three possible questions were considered:

1. What are the general benefits of surgical AR? Existing reviews cover this and the team likely knows it.
2. Which endpoints are used in neurosurgical AR research? An existing [evaluation-metrics review](https://pubmed.ncbi.nlm.nih.gov/38146941/) already addresses this.
3. Which registered cranial AR studies should the clinical team review, track or check next? Combining current registry status, dates, design and strict publication linkage produces a practical, maintainable work queue.

Existing reviews and registry search interfaces were checked before building. No equivalent narrowly scoped, dated queue was found in that search; this does not establish that none exists or that XRlabs lacks an internal tracker. The work saves screening and reconciliation effort; it does not claim access to information the company could not obtain itself.

## Reproduce

Python 3.10+; standard library only. The published page is a static HTML file with all data baked in and no JavaScript or external assets.

To rebuild the published HTML from the included cleaned snapshot:

```sh
python scripts/build.py
python -m unittest discover -s tests -v
```

To rerun the full extraction against the live services:

```sh
python scripts/fetch_trials.py
python scripts/fetch_publications.py
python scripts/analyse.py
python scripts/build.py
python -m unittest discover -s tests -v
```

The analysis date is deliberately fixed to 2026-12-01 in `scripts/analyse.py` for this edition. Retrieval timestamps are recorded separately. Live services can revise records; rerunning a download is not a historical reconstruction. Update the analysis date, review the generated findings and revise the edition text before issuing a new edition.

`data/raw/` manifests record queries, source URLs and SHA-256 hashes. Full broad-search responses and PubMed XML are retrieved locally but excluded from git; the repository includes retained registry records, article metadata and the complete screening audit. These support inspection of the published cohort; fetching is required to repeat the broad screen.

## Filters

- Search both ClinicalTrials.gov and ISRCTN for `"augmented reality" OR "mixed reality" OR "extended reality" OR holographic OR neuronavigation`.
- Require a cranial application in title/conditions, AR/MR/XR in title/intervention, and a surgical planning or navigation term. Regular expressions are visible in `scripts/analyse.py`.
- ClinicalTrials.gov uses short intervention names; ISRCTN exposes free-text interventions. Background-only AR mentions do not qualify a ClinicalTrials.gov record.
- Exclude non-operative treatment/rehabilitation, communication/consent, healthy volunteers, training, phantoms and cadavers. VR-only studies are outside scope.
- Closed studies need overall completion on/after 1 December 2021; ongoing studies can have elapsed estimates, which are flagged. One included mixed cranial/spinal cohort is explicitly marked. An older primary completion date alone does not exclude a study with recent overall completion.
- Deduplicate exact registry identifiers and explicit secondary cross-registration IDs. Normalise whitespace. Do not infer missing countries or replace missing values with zero.
- No hand labels or per-study overrides. Zero ISRCTN records passed this edition’s screen. The pipeline fails explicitly if a future retained ISRCTN record requires date/design normalisation, rather than silently excluding or misinterpreting it.

## Ranking and actions

This is a **review-priority score**, not an evidence-quality assessment:

| Component | Points |
|---|---:|
| Posted registry results or exact-ID PubMed article | +4 |
| Randomised allocation in the registry | +3 |
| Last registry update within 365 days | +2 |
| Estimated primary completion within 365 days | +1 |
| Status or publication check needed | −2 |

Equal scores sort by primary completion date, then ID. A status check is needed for ongoing records with unknown status, an elapsed estimated primary date or an update older than 365 days. A closed record without posted results or an exact-ID article needs publication follow-up. Month-only dates are evaluated as intervals. A past estimate is never converted into actual completion.

Randomisation is read from the structured allocation field. Historical controls do not make a study randomised. Listed arms and primary outcomes remain visible so users can assess within-patient comparisons or other design details themselves.

## Publication linkage

PubMed is searched for all retained trial IDs using `[All Fields]`; exact matches are confirmed in the title, abstract or accession metadata, excluding cited references. Registry PMIDs are fetched separately. A registry label of `RESULT` alone is not accepted as proof of a trial-result publication. Review/protocol classifications use titles and PubMed publication types; all other articles require appraisal.

This can miss papers without registry IDs and work outside PubMed. No full literature review, efficacy estimate, site recommendation or regulatory conclusion is implied.

## Contents

- `index.html`: fully rendered research brief, including top three actions, all rows, method and quality sample.
- `cranial-ar-studies.csv`: cleaned downloadable dataset.
- `data/studies.json`: enriched retained rows and score components.
- `data/retained-registry-records.json`: source records for the retained cohort.
- `data/screening-audit.csv`: all 890 decisions and first failed filter.
- `data/quality-report.json`: totals, missingness and seeded random sample of ten kept rows.
- `data/publications.json`: retrieved article metadata and linkage classifications.
- `scripts/`: reproducible retrieval, screening and rendering.
- `tests/`: checks for partial dates, stale estimates, false matches, filter boundaries and output consistency.

Independent work. No affiliation with or endorsement by XRlabs is implied. Source records are investigator-reported and can be revised.
