# Changelog

All notable changes to discoveryflow are recorded here, newest first.

## 0.5.0 — Initial public release preparation (18 December 2026)

### Added and improved

- Wizard v3.2.6 with integrated biological investigation
  planning and project-specific workflow instructions.
- Independent PubMed and OpenAlex literature searches.
- Conservative bibliographic reconciliation using PMID and DOI.
- Combined RIS export to Zotero, with explicit reporting
  of untitled records excluded from export.
- Multiple-run SRA experiment summarisation.
- Candidate literature-to-molecular-data accession matching.
- Preview and transfer of biological review decisions,
  retaining backups and audit information.
- Approved molecular data acquisition planning and retrieval.
- Revised README, three worked biological investigations,
  and a companion Zotero scientific writing guide.

### Validation

- Wizard v3.2.6 validated during development.
- Three biological investigations demonstrated literature
  and molecular data discovery.
- Selected SRA, GEO and PRIDE downloads tested successfully.
- Interrupted HTTP downloads resumed successfully.
- Selected downloaded files independently checked for integrity.
- 51 regression tests passed against the publication copy:
  - 14 biological review decision transfer tests.
  - 17 SRA multi-run summarisation tests.
  - 20 literature RIS export tests.
- Pixi configuration and lock-file checksums unchanged.
- Original validated Wizard checksum preserved.

### Release boundaries

- Regression tests used the existing Pixi default Python
  environment (Python 3.12.15).
- Not every repository acquisition route or downstream
  analytical workflow has been independently validated.
- Historical biological validation datasets are retained
  separately from the portable regression tests.

## Note (23 Nov 2026)
- Added `docs/REDUNDANT_ORIGINAL_WIZARD.md`: lists the files and tasks used only by the original wizard, kept for now.

## Earlier development notes

- README Workflow 4: status note (SRA/ENA reads by kingfisher as in taxonomy_bundle; GEO, PRIDE, MetaboLights and Metabolomics Workbench downloads written but not yet tested live).

- Removed the old L, S, T, P, M letters from the README glossary (now "Choice B or C" / "Choice C"); `docs/WIZARD_OPTIONS.md` and `DISCOVERY_PLAN.md` say the letters belong to the first wizard, replaced by A, B and C.

- README section 1.8: new table "How the three plain-word archives read your words" (PRIDE: one keyword across project fields, `field==value` filters; MetaboLights: Lucene free-text index over many study fields; Metabolomics Workbench: one field at a time, study title only; Boolean, country and the PRIDE multi-word rule are not documented), with four plain rules. Who-fills-in table rows for these archives made more exact.

- README section 1.6: added a short history of flat files (FASTA: a `>` title line, then the sequence, repeated; the title line as the only key) before the paragraph on linked records.

- README: new section 1.6, "How the databases are organised: what a depositor fills in" (every search is a search of what someone typed; records are linked by accession keys; a table of who fills in what for PubMed, SRA, GEO, PRIDE, MetaboLights, Metabolomics Workbench and Europe PMC; free words against controlled terms; what it means for a search; the uniform tables discoveryflow returns). The old 1.6 and 1.7 are now 1.7 and 1.8, and the links to them were updated.

- Example 3: note that a small field gives small numbers and that this is not a failed search (few groups, clustered records, papers outnumber deposited data); harvest result for the basin's name (11 sample records) added.

- `pixi.toml`, task `profile-harvest`: the seed was wrapped in double quotes by the task, so a quoted phrase such as `'"artesian bore"'` was split and failed (`unrecognized arguments: bore`). The seed is now wrapped in single quotes, so the documented form `pixi run profile-harvest '"bore well"' [max]` works. Found on the first live run of this task.

- README section 1.7: new subsection "Words change: a search is a snapshot of what was known" (misnomers such as `hot spring` for artesian water, words with two meanings such as `Surat`, a database renaming its own qualifier) and a five-step routine: count, read results, harvest the depositors' words, re-run as a new project, date everything.

- Example 3: new section explaining that Great Artesian Basin water is artesian (pressure from the recharge area to mound springs and flowing bores), not volcanic, so `hot spring` is a country-wide line and not a basin line, and naming words to try (`mound spring`, `artesian`, `flowing bore`).

- Example 3: the four studies of the 25 Nov 2026 run listed with their recorded locations. The hot-spring AND Australia line found two reads studies (27 experiments) that the basin names missed; without it, the only reads study was one experiment. Notes that a study found by `Australia` needs checking against the basin.

- Example 3: live result of 25 Nov 2026 added (SRA 39 experiments in 4 studies; PubMed 155 unique papers from 28 searches; accession step 14 full-text only, 26 Europe PMC hits). The October run is kept for comparison.

- Wizard: a line you write with your own brackets, such as `("hot spring" OR "hot springs") AND Australia`, is now kept exactly as typed. Before, it gained an extra outer pair of brackets, `((...) AND Australia)`, which meant the same but was not what you typed. The PubMed lines built from it (`... AND metatranscriptomics`) are changed in the same way. A line with OR and no brackets is still wrapped, as before. Example 3: expected plan corrected (7 or 28 PubMed searches depending on step 8; the `_2` project name).

- Example 3: the seven search lines are now written in the table cell itself, one per line, as well as in the box below it (the cell had been reduced to a pointer to the box).

- Example 3: the lines to type are now shown in a box, one per line, because a comma copied from the table cell joined two lines into one search. A seventh line, `("hot spring" OR "hot springs") AND Australia`, was added, with a note to press Enter at the suggested-words prompt.

- README section 1.7: field tags checked against NCBI's own field lists (GEO has TITL, DESC, INST, MESH; SRA has TITL, WORD, ALL and no abstract or address field). A tag a database does not have is ignored silently, which broadens the search. New table of tags per database with counts; the SRA and GEO rows of the country table corrected (GEO: description text, `[TITL]` 0, `[INST]` 4 of 21; SRA: `[Title/Abstract]` equals `[TITL]`).

- README section 1.7: GEO row measured (river 82,253; India 21; Iceland 1; New Zealand 34), so a country word works in GEO and removes more than 99.9% of the records.

- README section 1.7: table "Which part of the record does a country word search?" (PubMed: everything including authors' addresses; SRA: the depositor's text; GEO: not measured yet; PRIDE, MetaboLights, Workbench: not searched with a country).

- README section 1.7, rules on country words: corrected. A plain country word in PubMed is a mix of authors' addresses and the paper's text, and the mix depends on the country (USA 892 of 937 address matches; Iceland 44 of 123 address, 85 title/abstract, 51 MeSH). In SRA the tags `[AD]`, `[mh]` and `[tiab]` are ignored, while the long form `[Title/Abstract]` is applied.

- README section 3, "What to search: three choices": rewritten in plain terms (what each choice does, when to use it, what you get, what you run, what it costs) in place of a table of plan files. The bullet on places no longer says SRA "does not store the country in its searchable text" (a country word does narrow SRA records, as measured); the list heading now says "Three things to know", as it lists three.

- README section 1.7 and Example 5: the two questions are now called "the overview question" and "the data question" (they were "Question A" and "Question B", which clashed with the wizard's step 4 choices A, B and C).

- README section 1.7: new subsection "A country or place word: what it does", with real counts for Iceland, New Zealand, Australia, Yellowstone and the USA, the second-word example (`volcanic`), and six rules (spelling variants in brackets; a plain country word in PubMed mostly matches the authors' addresses, 892 of 937; PubMed tags behave differently in SRA; prefer a named place; a word match is not a classification; narrow afterwards).

- README section 1.7: states that PubMed counts papers and the SRA counts records (experiments), so the two numbers are not comparable; `summarise-sra` gives the number of unique studies.

- Example 3: states that the Surat Basin is in Queensland and part of the Great Artesian Basin (coal seam gas and oil fields, hence formation water); the India remark now refers only to the word `Surat` alone. Adds a note that `"coal seamgas"` (typo) finds nothing.

- Example 4: new section "What analysis could follow from this result", with seven levels from reading the paper to comparing across studies, and cautions. It states that discoveryflow does not analyse the data and that none of it was run.

- Example 4: the project name is now `mondal_2024` (first author and year of the Lotus Pond paper, read from its page before the wizard is run). `parks_2017` belonged to the previous DOI. The "Link to example 3" section now says that the Parks 2017 paper is not in PubMed Central, so this route cannot read it.

- Wizard step 3 for a paper (DOI): the DOI is now checked with one small PubMed lookup. A DOI PubMed does not know (cut short, or a typo) is refused and asked again; you can still accept it with "Use it anyway?" (for example a preprint). If PubMed cannot be reached, the DOI is accepted as typed with a warning. Before, a cut-short DOI passed and the run found nothing without saying why.
- `resolve-doi` now prints `run-discovery-v2` (it printed the original `run-discovery`) for the study plan files.
- Example 4: live result added (Lotus Pond: 4 accessions, one study, SRP064704).

- Example 4 now uses the Lotus Pond paper (10.1371/journal.pone.0310595, open access in PubMed Central). The DOI shown as a format hint in the wizard prompt (10.1038/s41564-017-0012-7) is not in PubMed Central: a live run on 25 Nov 2026 found its PubMed record but read no text and found no accessions. The sheet explains this.

- README section 1.7 now begins with "Ask the question first": an overview of the topic, answered by PubMed (Question A), against the actual studies and data, to read or to analyse yourself, answered by SRA and the other archives (Question B), with real SRA counts (15 against 684 for Indian rivers). Example 5 opens with the same table. The section was renamed, so its link changed.

- README section 1.7 and Example 5: PubMed tags in SRA, tested. `[AD]` is silently ignored by SRA (same 684 records as the plain word); `[Title/Abstract]` is applied and narrows (152). The "not tested" wording was replaced with these results.

- README: new section 1.7, "Writing your words: AND, OR, quotes and brackets": what each tool does, the missing-bracket trap with real counts (808 against 157,163 SRA records), separate lines against one line, and which databases read them (PRIDE, MetaboLights and Metabolomics Workbench do not: the wizard strips quotes and brackets, splits OR, and leaves out lines with AND). Linked from section 1.6, wizard step 3 and the examples README.
- Example 5: step 7 row now says that lines with AND are left out of the plain-word archives, and the `India[AD]` note no longer claims SRA rejects it (not tested).

- The wizard menu now says `T2 Natural Aquatic` (it said `T2 Natural`), matching the folder `T2_natural_aquatic` and the README. Docs updated to match.
- README: new short section explaining platform, library source and library strategy, why Example 2 uses METATRANSCRIPTOMIC and RNA-Seq, and that the step 6 filter and the step 8 PubMed word are different things.
- Example 2 sheet: live result from 24 Nov 2026 added, and a note that the results file name contains your own project name. Example 5 sheet: the accession file is `reconciliation/accession_review.tsv`, as the wizard prints it.

- `search_word_counts.py`: a line you write with AND, OR, NOT, quotes, brackets or parentheses is now sent exactly as typed. Before, it was wrapped in quotes and searched as one phrase, which gave 0 in SRA for `river AND resistome` (724 when sent correctly).
- New `scripts/sra_country_check.py`: counts SRA records for each search you give, split by platform (Illumina, Ion Torrent) and library type (WGS, RNA-Seq, metatranscriptomic). Counts only; saves nothing unless `--out` is given. Used for the country test in Example 5.

- New `examples/5_complex_survey/FILL_IN.md` (river resistome, choice C): how to write the words, a table of word patterns for a complex study (environment, process, data type, country, polluted site and treatment process), live counts from the river run, and how to narrow a wide survey. Counts for the country and wastewater patterns are not yet recorded. Listed in `examples/README.md` and the main README.

- `pubmed-search`: a single search can now carry its own `max_results:` in `pubmed_search.yaml` (1 to 10,000), so one broad word can keep a small maximum while another is collected in full. The common maximum applies to all other searches.

- Folder name for family T2 is now `T2_natural_aquatic`, matching the standard folders already in use (it was `T2_natural`, which created a second, unrelated T2 folder). The other four family names are unchanged.

- Wizard step 3 (site words): after the list of searches, a reminder that each line is a separate search, and that two words need AND on one line to be required together. Found in a live run, where `river` and `resistome` on two lines gave 110,393 PubMed papers for `river` alone.

- `examples/README.md`: new "Start here: do the examples first" section with a before-you-start checklist (folders, Pixi, the two environments the examples need, checks, NCBI email) and an explanation of how Parts A to D, wizard steps, stages and steps fit together. The outdated shortcut instructions were replaced.

- The shortcut lines the wizard prints now begin with `export`, so programs started from the shell (Python code that reads `D`) can see them too.

- `pubmed-extract-accessions` now stops, and changes nothing, when its output already holds your `curator_decision` entries. Running it a second time used to replace the table and erase the review. It still re-runs freely before any decision is entered.

- The wizard's last screen now prints the two shortcut lines (`R=` and `D=`) with the real project folder, and the commands to run, in order, with their paths. The example sheets and the README tell the reader to copy those lines, so nobody types a placeholder path. Examples 2 to 4 now describe each run step as it comes.

- The four worked examples (`examples/`) rewritten for the revised wizard: prompts with their step numbers, the answers to type, the expected final plan, and the revised commands (`discovery-wizard-v2`, `check-discovery-v2`, `run-discovery-v2`). Each sheet's answers were run through the wizard to confirm the plan. Counts from the original wizard are kept and labelled; they have to be re-recorded on a live run.

- README rewritten for the revised wizard: a short guide to each of its nine steps with a flowchart (Figure 5), the approved step 3 text unchanged, a new section 1.6 (what each database understands, how years and limits work, zero results), A, B and C in place of the old letters, the three workflow figures redrawn with the revised commands, the glossary updated, and the stale old-wizard rules removed. The old wizard's example sheets and technical reference carry a note that they still describe it.

- After test round 5 (18 of 18 steps passed): the run summary names PRIDE correctly (it said `proteomexchange`) and also gives the SRA record total; `check-sources` words a retried server error plainly; the DOI plan says "the paper with this DOI"; the guard text avoids the word "committed"; NEXT_STEPS for a site question explains `summarise-sra-places` and no longer has stray spaces or empty lines; the by-hand template's category is `my_search`; the PubMed note says `epub_year` can be empty and a paper is in range if either year is; the year check says a second try can take up to 5 minutes.

- After test round 4: removed a stray test project (`hot_springs_omics/`) that had been committed by mistake; the wizard refuses a projects base folder inside the program folder, asks before accepting a short relative name, and stops politely (no traceback) when answers run out; `check_year_filters.py` retries once and reports a server fault as "NO ANSWER" in plain words; the run summary lists searches that found nothing and the records per archive; NEXT_STEPS section 5 starts with `pubmed-search` and gives the full all-papers command; `zotero-export` prints only "Nothing to export yet" when nothing is reviewed; the accession-extraction summary explains its counts; DOI plan wording, "(filing only, not searched)", `category` placeholder as a note, `check-search-words` verdict explained, PubMed limits written with thousands separators, plan files comment `verbosity` and `suggested_terms`; the GEO date filter is marked as confirmed.

- After test round 3: the other-omics workflow waits 180 s for MetaboLights (was 90) and says in one plain sentence when an archive was too slow; `check-sources` also allows 180 s; `check_year_filters.py` prints a waiting line and shows record numbers with YYYY-MM-DD dates; `check-multi` ends in OK and the `check-sources` description names GEO; wizard screens show filters as plain lines, name the archives, spell out MAG, number the DOI question as step 3, confirm which words were removed, say that option C adds three PubMed searches, and suggest "No restriction" as the library source for an organism question; `accession_review.tsv` gains a 40th column, `epub_year`; `zotero-export` with nothing reviewed says "Nothing to export yet" and exits 0; the README splits the Zotero commands; NEXT_STEPS gains a papers section; `plan-check` and `plan-template` use correct plurals and `run-discovery-v2`; `check-search-words` states what each form alone misses, as the wizard does.

- After test round 2: `check-single` is now `scripts/check_single.py` (pixi's shell rejected the two redirects); `check_sources.py` prints a waiting line, the total time over both tries and allows 120 s for MetaboLights; the PubMed table gains an `epub_year` column and the run explains online versus print year and newest-first; the wizard has fixed step numbers matching the guide, explains MGI's two platform names, says the SRA dates are pre-filled, uses correct singular and plural, names the pixi tasks in its "Next:" lines, gives GEO the singular-or-plural pair, and does not save the NCBI address in the plan when `NCBI_EMAIL` is set; `check-search-words` adds a plain sentence per phrase.

- `check_search_words.py` header no longer claims a cause for large PubMed counts with no SRA records (the cause is unconfirmed).

- `check_sources.py` now asks a failed source once more after a few seconds and allows the MetaboLights search 90 seconds; `repository_search.py` allows MetaboLights 90 seconds and one retry after a timeout (found in the boundary test of 22 November 2026). The EDirect "new version available" notice no longer appears in `check-single`.
- Revised wizard `combined_discovery_wizard_v2.py` with `run_discovery_v2.py`, `repository_search.py` and `Snakefile_multiomics_v2.smk`, added beside the original wizard (draft, under test): nine steps, one year rule for every database, papers always searched, search words written as `"x" OR "xs"`, a delete-only review of the words, new maximum defaults (PubMed 5,000, SRA 5,000), a check after each run for searches cut short, and numbered project names (`_2`, `_3`) instead of overwriting.
- `scripts/search_word_counts.py` (editable, standalone) and `scripts/check_search_words.py` count what search words find in PubMed and SRA; `scripts/check_year_filters.py` tests the year filters on PRIDE, MetaboLights and Metabolomics Workbench.
- `docs/WIZARD_V2_STEPS.md` and `docs/SEARCH_WORD_COUNTS.md` document the revised wizard and the word-count script.
- First public release in preparation (November 2026).
- README rewritten in two parts: the collection's main README (rationale, ecosystems, installation) and this README (discoveryflow only).
- Figure 2 redrawn with the final ecosystem names: `taxonomyflow` (repository still `taxonomy_bundle`) and `magflow` (folder still `mycoflow`).
- Download boundary stated: discoveryflow downloads reads and other raw data; genome assemblies are listed and are downloaded by taxonomyflow. `--include-derived` explained.
- Added `CITATION.cff`, `LICENSE` (MIT), `TOOLS_AND_CREDITS.md`, `make_tools_table.py` and `USE_OF_AI.md`.
- Section 2 rewritten as an introduction to papers (PubMed, Europe PMC, DOI), data archives, accession prefixes and a glossary.
- Figure 5 added: the wizard's prompts in order, with menu numbers and defaults.
- Installation (section 7) reordered to follow Figure 3: storage, Pixi, five environments, checks (now including `check-sources`), NCBI email, test search words. Figures 3 (Part I) and 4 (Part II) added.
- The four section 9 routes renamed Workflow 1 to 4, so they no longer clash with Part I and Part II; the workflow figures were re-rendered with the new titles.
- Section 2 corrected: SRA and ENA hold reads only in their read archives; genome assemblies are `GCA_` (GenBank, ENA, DDBJ) and `GCF_` (RefSeq, NCBI only); assembly versions explained.
- Reorganised: databases explained first (section 1), then what discoveryflow is for (section 2). A structured glossary (groups A to H) is Appendix A, with a pointer at the start.
- Examples 2 to 4: walkthroughs being finished.

- Wording: year filtering for PRIDE, MetaboLights and Metabolomics Workbench is not yet sent by discoveryflow, although the archives can filter (PRIDE) or return a date to filter afterwards (Metabolomics Workbench). Live test and implementation planned.
