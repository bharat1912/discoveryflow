# discoveryflow: plan (rewritten 26 October 2026; first agreed 19 October)

Purpose of this file: so we do not drift. If a request conflicts with this plan, check here first. The dated decisions are in `docs/ECOSYSTEMS_AND_DECISIONS.md`.

## 1. What discoveryflow is, and what it is not

discoveryflow is **a separate, mandatory pixi ecosystem and the gateway for every biological question**. A biologist searches the published work and the public data for their environment (T1 to T5), reviews and approves what was found, downloads it, and keeps one project folder that records what was asked, found, approved and fetched. This replaces searching websites by hand, where that record is lost.

- It **searches, reviews and downloads.** It does not analyse, assemble, annotate or build anything from the data.
- **Scope reset, 26 October.** Linking the downloaded data to taxonomy_bundle, mycoflow, the vault scripts or the AI orchestrator is parked. No other ecosystem is changed to finish discoveryflow.

## 2. One wizard, three choices

One combined wizard writes the YAML. The biologist picks one question. Each project holds one question.

| Choice | YAML | What it searches |
|---|---|---|
| **MAG** (a site or habitat) | `question: site` | SRA shotgun metagenomes (reads for MAGs), repositories, PubMed |
| **Genus** (an organism) | `question: organism` | SRA isolate genomes, repositories, PubMed |
| **DOI** (a known paper) | `question: doi` plus `mode: doi` | accessions of that paper, via `pysradb doi-to-identifiers` |

Known-accession mode (`mode: project`, one SRP) stays available in the template.

## 3. The flow

```
wizard -> YAML -> run-discovery -> review -> download
                       \-> papers: PubMed -> curator_decision -> Zotero
```

1. `pixi run discovery-wizard` writes the YAML (`01_discovery/discovery_search.yaml`) and the PubMed plan.
2. `check-discovery`, then `run-discovery`: SRA, GEO, PRIDE, MetaboLights and Metabolomics Workbench searches.
3. **Data track:** `summarise-sra` makes the review tables; `download-review` and `multiomics-inventory` do the same for GEO, PRIDE and metabolomics. The biologist types `approved` or `reject` in `download_decision`.
4. **Paper track:** `pubmed-search`, `pubmed-extract-accessions`, `curator_decision`, `zotero-export`. Only papers go to Zotero; data records go to download.
5. **Download:** `download-plan` (lists files and sizes, downloads nothing), then `download-get` (needs `-e env-acquire`). Covers SRA reads, GEO series files, PRIDE files, MetaboLights study files and Metabolomics Workbench mwTab files. Everything is recorded in `99_logs_manifests/download_manifest.tsv`; a stopped run resumes where it stopped; SRA reads are checked against ENA's read count.

Not downloaded yet: MassIVE (not searched either), PRIDE and MetaboLights raw files unless asked for (`--pride-raw`, `--metabolomics-raw`), genomes.

## 4. Rules we decided

- **Many key words, each query specific.** Many queries, each joining two ideas with AND (the choosing-key-words section of the README). Measure each query by size and by reach on known records.
- **Search broad, review after.** Duplicates and locations are handled by the summary script, not by narrowing the search.
- **Known records are the test.** Every project lists accessions that must be found (`positive_controls`).
- **Platform list must suit the question.** Isolates are PacBio (`PACBIO_SMRT`) and sometimes Nanopore; the Illumina + MGI default misses them.
- **Stale results:** after changing queries, platforms or filters, delete `intermediate/`, `logs/`, `manifests/` and `combined/` in the SRA folder. Snakemake skips files that exist.
- **NCBI limits:** about 3 requests a second. `run-discovery` caps SRA searches at 2 at a time. `export NCBI_EMAIL=...` once in `~/.bashrc`.
- **The PubMed and accession tools read title and abstract only.** "No accession found" does not mean no data; use the `doi_hint` column.
- **The biologist decides; the tool proposes.** Nothing is downloaded or sent to Zotero without an explicit answer, and nothing is deleted without agreement (move to `TO_DELETE_LATER`).
- **One download entry point.** New repositories are added as handlers inside `acquire_data.py`, not as extra tools.

## 5. Status (28 October)

**Wizard and PubMed (tested on the workstation, 28 Oct; this is the first wizard, whose letters were replaced in the revised wizard by choices A, B and C):** one menu, WHAT TO SEARCH (`S,T,P,M` databases, `L` PubMed, `A` all), gives three modes: PubMed only, PubMed plus databases, databases only. Years and caps are asked once and written into the YAMLs (PubMed `max_results`, `year_from`, `year_to`; repository `max_records`; GEO queries carry `[PDAT]` years; SRA dates default to the same years). Every mode builds the same project folders. PubMed-only, the years filter and the review and `--force` Zotero routes ran on live NCBI and Europe PMC for the Fervidobacterium project (28 papers, 2020 to 2026). Organism entries with an underscore are refused.

**Status as of 26 October (unchanged):**

**Verified on the workstation:** SRA download with kingfisher and Aspera, GEO (9 of 9), PRIDE (37 of 37), `check-sources` (7 of 7 reachable), `multiomics-inventory`. The MetaboLights listing and the Metabolomics Workbench reply were checked on the workstation.

**Tested offline only:** the metabolomics downloads (mock servers, including a compressed reply), the size-mismatch fix, restart integrity, the read-count check, the mount check.

**Not yet tested live:** the GEO year filter (`[PDAT]`) on a databases-only run, a real MetaboLights and a real Workbench download, `mode: project`, `mode: doi` end to end, the PubMed scripts on live NCBI, `check-controls` when a control is MISSING, `profile-terms` count and harvest, the Europe PMC accession test.

## 6. Decisions on 28 Oct

- **Applications (enzymes, probes, CRISPR) are not a separate search group.** They go in the wizard's *Terms* question (organism AND word, PubMed only), and Zotero's own search finds a word in a title or abstract. No extra script or Zotero label.
- **Output file names stay fixed** (`discovery_search.yaml`, `pubmed_search.yaml`, `pubmed_unique.tsv`) because commands and the README use them. Passes are kept apart by project folder, and the mode is written into the audit file and NEXT_STEPS.
- **Genome search, if added, only lists** (Entrez Assembly); download stays in `taxonomy_bundle` until `acquire_data.py` learns genomes.

## 7. Remaining work, in order

1. **Live test of the metabolomics download** (one MTBLS and one ST study).
2. **MassIVE:** search and download, once one listing or API reply has been looked at.
3. **Audit the stale files** (`PROJECT_LAYOUT.md`, `SRA_DISCOVERY_GUIDE.md`, `README_DOI_SECTION.md`, `README_KEYWORDS_SECTION.md`, v0.5 leftovers; the figures predate the download stage). List first, move to `TO_DELETE_LATER`, delete nothing.
4. **README final** with the validation status; the Aspera setup step still uses taxonomy_bundle's `env-b` and should move into discoveryflow's own environment.
5. **Finish the live tests** listed above.
6. **Clean taxonomy_bundle** of the discovery tools duplicated into discoveryflow (back up and show the difference first).
7. **The first tag** (the rename from the working name is done), a Zenodo DOI, protocols.io; a paper (JOSS) after about six months of use.

Later: genome intake at the gateway; the paper-to-data cross-check (a read-only report).

**Key words from the databases, not from an AI:** `scripts/profile_terms.py` (`count`: records per word in SRA, GEO, BioSample, BioProject and PubMed; `harvest`: the words BioSample records actually use). Put the words that survive into `environment_search_vocabulary.yaml`. Mock-tested only; needs a live run.
