# Project directory layout (discoveryflow)

Defined once, in `scripts/project_layout.py` (unchanged from discoveryflow). The combined wizard imports it; nothing else should
build these paths by hand. A project holds **one question**, either a **site** (named for the place or study) or an
**organism** (named for the taxon); the two are never mixed in one project. The wizard creates the folders for the data you ask
it to look for:

| Data chosen | Folders created under `01_discovery/` | Results go to |
|---|---|---|
| Sequencing runs (SRA) | `sra/`, `literature/` (with `ncbi_ena/`), `reconciliation/` | `sra/combined/` |
| Transcriptomics, proteomics or metabolomics | `multiomics/`, `literature/`, `reconciliation/`, and `02_raw_data/transcriptomics`, `proteomics`, `metabolomics` | `multiomics/combined/` |

Choosing both gives both sets, sharing one `literature/` folder. For an organism the T1-T5 folder is filing only and is never searched.

## The folders above the project

`<T#_category>` is one of five biological contexts (T1 Anthropogenic, T2 Natural Aquatic, T3 Aero & Boundary,
T4 Terrestrial & Ecological, T5 Host-Associated): biological starting points, not pipelines. The middle folder is a
**sub-environment** within that context (for example `geothermal_hot_springs` under T3), chosen from a menu in the wizard. The list is defined once, as `ENVIRONMENTS` in `scripts/project_layout.py` (broad habitats only; specifics go in the project name and search terms). The project folder is named after
the query (a place or site for a site question, the organism for an organism question).

```
<BIOLOGY_FIRST_PROJECTS_ROOT>/<T#_category>/<study_theme>/<project>/
  00_project/              search_request_discovery.tsv   NEXT_STEPS_discovery.md
  01_discovery/            discovery_search.yaml   (the plan, written by the wizard or from a template)
    sra/                   when SRA is searched:  config intermediate combined project_data logs manifests
    multiomics/            when GEO/PRIDE/metabolomics is searched:  config intermediate combined logs manifests
    literature/            config pubmed zotero logs manifests   (+ ncbi_ena when SRA is searched)
    reconciliation/        accession review tables
  02_raw_data/             transcriptomics/ proteomics/ metabolomics/ when those are searched   (SRA reads: filled by later stages)
  03_analysis/  04_analysis_products/  05_applications/  06_reports/  99_logs_manifests/
```

- The single-omics `01_discovery/` is identical to the existing `gujarat_geothermal_hot_springs` project (checked
  folder by folder), so that project is the template.
- The eight top-level folder names come from that project. The wizards create the folders, not what is inside
  `03_analysis/` onwards.
- The wizard asks before replacing a plan, PubMed plan, audit record or next-steps file that already exists.
- Results move between projects through the results vault (`vault_id` and manifest), not through shared folders.

## Where the SRA search files go

All under `<project>/01_discovery/sra/`:

| Folder | Holds | Written by |
|---|---|---|
| `config/` | created by the layout; the combined wizard writes the plan one level up, in `01_discovery/discovery_search.yaml` (templates add `discovery_project.yaml` and `discovery_doi.yaml` there) | the wizard, or `make_discovery_template.py` (you may edit them) |
| `intermediate/` | one CSV per query and platform, e.g. `Q039__ILLUMINA.csv` | `run-discovery` |
| `logs/` | one log per query and platform; the first line records the exact `pysradb` command | `run-discovery` |
| `manifests/` | `search_status.tsv` (FOUND or ZERO_RESULTS per query and platform) and other per-search records | `run-discovery` |
| `combined/` | `<project>_all_results.tsv` (full record) and the two review files | `run-discovery`, then `summarise-sra` |
| `project_data/` | output of the two single-record modes: a study's metadata (`mode: project`) and a paper's accessions (`mode: doi`) | `run-discovery` with `mode: project` or `mode: doi` |

The review files, `<project>_all_results_review_studies.tsv` and `..._review_experiments.tsv`, are made from the full
results and can be recreated at any time. To re-run a search after editing the YAML, clear `intermediate/`, `logs/`,
`manifests/` and `combined/` first; Snakemake otherwise reuses existing outputs.

`00_project/NEXT_STEPS_discovery.md` lists the commands for the project with its real paths filled in.

## Not defined yet

Where the reviewed selection (the studies you keep) is recorded, and where `kingfisher` downloads go within
`02_raw_data/` (SRA reads are filled by later stages).


What goes inside `03_analysis/` and `04_analysis_products/`.
