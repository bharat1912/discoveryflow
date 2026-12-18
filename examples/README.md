# Worked-investigation evidence excerpts

These are selected **actual archived outputs** from the December 2026 Discoveryflow investigations and exporter v0.2 validation runs. They accompany [the three worked investigations](../docs/WORKED_INVESTIGATIONS.md).

They are teaching excerpts, **not full executable projects, acquisition inputs, raw data, or import-ready RIS libraries**. Do not overwrite your own result files with these tables. Recreate the investigation using your own project directory and the Wizard, and generate your own RIS files for Zotero.

| Investigation | SRA experiment rows | Reconciled literature records | RIS records |
|---|---:|---:|---:|
| 1: geothermal hot springs | 1,563 | 2,479 | 2,476 |
| 2: cultured Fervidobacterium | 9 | 215 | 215 |
| 3: Fervidobacterium keratin degradation | 8 | 41 | 41 |

## Included files

- `release_evidence/exercise_1/`, `exercise_2/` and `exercise_3/`: actual SRA experiment review rows projected onto selected accession and technical metadata columns. Where available, candidate literature-link tables are also projected. These remain candidate associations, not verified biological links.
- Exercise 2 additionally includes selected identifiers and query-status columns from the 97 PubMed and 214 OpenAlex source records.
- Each exercise includes its original exporter validation summary JSON, unchanged. Relative paths and hashes **inside** those summaries refer to the historical validation files, not files supplied in this public excerpt.
- `release_evidence/MANIFEST.tsv` records source archive members, transformations, row counts and source/output SHA-256 digests.

## Scope and reuse

The source is the privately retained author-review archive, not a new database search. The column projections preserve rows and selected values, not original file-level checksums or all fields. We intentionally omit full abstracts, full RIS libraries, publication text, detailed free-text sample metadata, original replay YAMLs containing local paths, and raw molecular files. Recreate queries to obtain current results; source databases and their terms may change. Cite the original studies and data services, and respect applicable resource-specific terms. The software licence does not grant rights to third-party material.
