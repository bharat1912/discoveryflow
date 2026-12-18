#!/usr/bin/env python3
"""
scripts/project_layout.py

Single source of truth for the Biology-First project directory layout.
Both discovery wizards import this; nothing else should hand-build
these paths.

Canonical layout
----------------
There are TWO kinds of project, never mixed. Each is filed by its own key:

  single-omics (MAGs)  -> named for a site / environment   (e.g. gujarat_geothermal_hot_springs)
  multi-omics          -> named for a taxon                (e.g. fervidobacterium)

<BIOLOGY_FIRST_PROJECTS_ROOT>/<T#_category>/<study_theme>/<project_id>/
    00_project/             search_request_<pathway>.tsv (audit record)
    01_discovery/
      sra/                  SINGLE-OMICS ONLY: config intermediate combined project_data logs manifests
      multiomics/           MULTI-OMICS ONLY:  config intermediate combined logs manifests
      literature/           config pubmed zotero logs manifests   (+ ncbi_ena for single-omics only)
      reconciliation/       accession review tables
    02_raw_data/            multi-omics: transcriptomics/ proteomics/ metabolomics/ (created here)
                            single-omics: filled by later stages (sequence_reads/<site>/ ...)
    03_analysis/  04_analysis_products/  05_applications/  06_reports/  99_logs_manifests/
                            (names from the existing gujarat_geothermal_hot_springs project;
                            their contents are NOT created here)

Single-omics projects match the existing gujarat_geothermal_hot_springs project exactly.
Results move BETWEEN projects through the vault (vault_id + manifest), not through shared folders.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Tuple

CATEGORY_DIRS: Dict[str, str] = {
    "T1": "T1_anthropogenic",
    "T2": "T2_natural_aquatic",
    "T3": "T3_aero_boundary",
    "T4": "T4_terrestrial_ecological",
    "T5": "T5_host_associated",
    "OTHER": "OTHER",
}

# Top-level folders of every Biology-First project (names copied from the existing
# gujarat_geothermal_hot_springs project). Only these are created; what lives inside
# 02_raw_data ... 99_logs_manifests is left to the stage that fills them.
TOP_LEVEL_DIRS = [
    "00_project",
    "01_discovery",
    "02_raw_data",
    "03_analysis",
    "04_analysis_products",
    "05_applications",
    "06_reports",
    "99_logs_manifests",
]

CATEGORY_DIR_RE = re.compile(r"^(T[1-5]_[a-z0-9_]+|OTHER)$")

# pathway -> name of the repository/search directory under it
PATHWAYS: Dict[str, str] = {
    "singleomics": "sra",
    "multiomics": "multiomics",
}

# Directories each Snakefile creates (or expects) under its output_root.
# Created up front so the full structure is visible before any run.
_REPO_SUBDIRS = {
    "singleomics": ["config", "intermediate", "combined", "project_data", "logs", "manifests"],
    "multiomics": ["config", "intermediate", "combined", "logs", "manifests"],
}
_LITERATURE_SUBDIRS = {
    # ncbi_ena links publications to SRA/ENA runs, so it only exists for single-omics
    "singleomics": ["config", "pubmed", "ncbi_ena", "zotero", "logs", "manifests"],
    "multiomics": ["config", "pubmed", "zotero", "logs", "manifests"],
}



# ---------------------------------------------------------------------------------------------------------
# The five biological contexts (T1-T5) and, within each, the sub-environments. The sub-environment becomes
# the MIDDLE FOLDER of a project:  <base>/<T#_category>/<sub_environment>/<project>.
# T1-T5 are biological starting points, not pipelines. Both wizards offer exactly this list, so a folder
# name can never drift between them. To add a sub-environment, add it here and nowhere else.
# ---------------------------------------------------------------------------------------------------------
ENVIRONMENTS = {
    "1": {"code":"T1_ANTHROPOGENIC","label":"T1 Anthropogenic","examples":["Wastewater","Built Environment","Plastisphere","Mine Drainage"]},
    "2": {"code":"T2_NATURAL","label":"T2 Natural Aquatic","examples":["Marine & Coastal","Estuaries","Deep Subsea Floor","Freshwater Systems"]},
    "3": {"code":"T3_AERO_BOUNDARY","label":"T3 Aero & Boundary","examples":["Geothermal & Hot Springs","Glaciers","Hyperarid Deserts","Aerobiome"]},
    "4": {"code":"T4_TERRESTRIAL_ECOLOGICAL","label":"T4 Terrestrial & Ecological","examples":["Agricultural & Rhizosphere","Forest Soils","Deep Terrestrial","Cave Systems"]},
    "5": {"code":"T5_HOST_ASSOCIATED","label":"T5 Host-Associated","examples":["Wildlife Gut Microbiomes","Traditional Food Fermentation","Zoonotic Interfaces","Aquaculture"]},
    "0": {"code":"OTHER","label":"Other / not classified","examples":[]},
}


def sub_environment_slug(label: str) -> str:
    """'Geothermal & Hot Springs' -> 'geothermal_hot_springs' (the middle folder name)."""
    x = re.sub(r"[^A-Za-z0-9_-]+", "_", str(label).strip())
    x = re.sub(r"_+", "_", x).strip("_")
    return (x or "unclassified").lower()


def is_listed_sub_environment(slug: str) -> bool:
    """True if this middle-folder name comes from the shared list (any T1-T5)."""
    return any(sub_environment_slug(x) == slug for env in ENVIRONMENTS.values() for x in env["examples"])


NOT_LISTED_NOTE = (
    "Note: this sub-environment is not in the shared list, so it is used for this project only.\n"
    "  If you will use it again, add it to ENVIRONMENTS in scripts/project_layout.py so both wizards offer it\n"
    "  and the folder name cannot drift."
)

def category_dir_from_code(code: str) -> str:
    """'T3_AERO_BOUNDARY' / 'T3' -> 'T3_aero_boundary'; 'OTHER' -> 'OTHER'."""
    prefix = str(code).strip().split("_")[0].upper()
    if prefix not in CATEGORY_DIRS:
        raise ValueError(
            f"Unknown category code {code!r}. Expected one of: "
            + ", ".join(CATEGORY_DIRS)
        )
    return CATEGORY_DIRS[prefix]


def build_project_root(base, category_dir: str, study_theme: str, project_id: str) -> Path:
    return Path(base).expanduser() / category_dir / study_theme / project_id


def infer_filing_from_root(root: Path) -> Tuple[Optional[str], Optional[str]]:
    """
    Infer (category_dir, study_theme) from an existing project root.

    Returns (None, None) -- never a guess -- when the path does not follow
    <base>/<T#_category>/<study_theme>/<project>. The caller decides what to
    do (warn, fall back, or ask), so a flat or legacy project directory can
    no longer be silently mis-filed under whatever its parent folders happen
    to be called.
    """
    parts = Path(root).parts
    if len(parts) < 3:
        return None, None
    category_dir, study_theme = parts[-3], parts[-2]
    if not CATEGORY_DIR_RE.match(category_dir):
        return None, None
    return category_dir, study_theme


def repository_dir(root: Path, pathway: str) -> Path:
    """01_discovery/sra (single-omics) or 01_discovery/multiomics (multi-omics)."""
    return Path(root) / "01_discovery" / PATHWAYS[pathway]


def literature_dir(root: Path, pathway: str) -> Path:
    """Flat, as in gujarat_geothermal_hot_springs: each project holds one pathway."""
    return Path(root) / "01_discovery" / "literature"


# Standard, small set of multi-omics data types: created up front.
RAW_DATA_SUBDIRS: Dict[str, list] = {
    "singleomics": [],
    "multiomics": ["transcriptomics", "proteomics", "metabolomics"],
}


def other_pathway_present(root: Path, pathway: str) -> bool:
    """True if the project already holds the OTHER pathway (they should be separate projects)."""
    other = "multiomics" if pathway == "singleomics" else "singleomics"
    return repository_dir(Path(root), other).exists()


def ensure_project_tree(root: Path, pathway: str) -> Dict[str, Path]:
    """Create the full skeleton for one pathway and return its key paths."""
    if pathway not in PATHWAYS:
        raise ValueError(f"pathway must be one of {sorted(PATHWAYS)}")
    root = Path(root)
    repo = repository_dir(root, pathway)
    lit = literature_dir(root, pathway)

    for name in TOP_LEVEL_DIRS:
        (root / name).mkdir(parents=True, exist_ok=True)
    for sub in _REPO_SUBDIRS[pathway]:
        (repo / sub).mkdir(parents=True, exist_ok=True)
    for sub in _LITERATURE_SUBDIRS[pathway]:
        (lit / sub).mkdir(parents=True, exist_ok=True)
    (root / "01_discovery" / "reconciliation").mkdir(parents=True, exist_ok=True)
    for sub in RAW_DATA_SUBDIRS[pathway]:
        (root / "02_raw_data" / sub).mkdir(parents=True, exist_ok=True)

    return {
        "root": root,
        "project_dir": root / "00_project",
        "repository_dir": repo,
        "repository_config": repo / "config",
        "literature_dir": lit,
        "literature_config": lit / "config",
        "raw_data_dir": root / "02_raw_data",
    }


def write_next_steps(root, pathway, project_id, search_yaml, pubmed_yaml):
    """00_project/NEXT_STEPS_<pathway>.md: what to review, the exact commands, where results will appear."""
    root = Path(root)
    repo = repository_dir(root, pathway)
    lit = literature_dir(root, pathway)
    if pathway == "singleomics":
        label, env, task = "single-omics, MAG", "env-single", "run-single"
        results = repo / "combined" / f"{project_id}_all_results.tsv"
        plan_name = "SRA search plan"
        review = f"""
## 4. Review the results (single-omics)

The combined results file has hundreds of columns and repeats a record once for every query that found it. To get a short
review copy, with duplicates merged and the useful columns first, run this from the discoveryflow folder after the search:

```bash
pixi run -e env-single python scripts/summarise_sra_results.py --results {results}
```

It writes two new files next to the results (the original is not changed):

- `..._review_experiments.tsv`: one row per experiment. Records that are genomes assembled from another metagenome are
  flagged DERIVED_MAG, with the parent accession, and sorted to the bottom.
- `..._review_studies.tsv`: one row per study, with the queries that found it. Start here.
"""
        moved = "5"
    else:
        label, env, task = "multi-omics", "env-multi", "run-multi"
        results = repo / "combined" / f"{project_id}_multiomics_results.tsv"
        plan_name = "Multi-omics repository search plan"
        review = ""
        moved = "4"
    text = f"""# Next steps: {project_id} ({label})

Written by the {pathway} wizard on {datetime.now().strftime('%d %B %Y')}. **Nothing has been searched yet.**

Project folder: `{root}`

## 1. Review and edit before running

These are plain-text files. Open them and delete or edit anything you do not want searched.

- {plan_name}: `{search_yaml}`
- PubMed search plan: `{pubmed_yaml}`
- A record of what you asked, for the audit trail: `{root / '00_project' / ('search_request_' + pathway + '.tsv')}`

## 2. Run

Run these from the discoveryflow folder (the one containing `pixi.toml`):

```bash
pixi run -e {env} {task} {search_yaml}
pixi run pubmed-search {pubmed_yaml}
```

## 3. Where the results will appear

- Repository results: `{results}`
- PubMed results: `{lit / 'pubmed' / 'pubmed_unique.tsv'}`

The searches only list records. Nothing is downloaded. Review the results yourself and decide what to keep.

{review}
## {moved}. If you move this folder

The YAML files contain the full path shown above. After moving the folder, replace the old path with the new one in
both YAML files, or run the wizard again with `--project-root`.
"""
    out = root / "00_project" / f"NEXT_STEPS_{pathway}.md"
    out.write_text(text, encoding="utf-8")
    return out
