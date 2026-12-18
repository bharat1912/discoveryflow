#!/usr/bin/env python3
# ============================================================
# scripts/make_discovery_template.py   (discoveryflow)
#
# For people who prefer to write the discovery plan by hand instead of using the wizard.
#
#   make   writes three commented templates into <project>/01_discovery/ :
#            discovery_search.yaml    SRA search (all the pysradb options, with commented examples)
#                                     plus commented-out GEO / PRIDE / metabolomics sections
#            discovery_project.yaml   fetch the metadata of ONE study you already know
#            discovery_doi.yaml       find the accessions printed in ONE paper (by DOI)
#          Existing files are never overwritten unless --force is given.
#
#   check  checks a YAML with the same rules run-discovery and the Snakefiles apply (helpers.py and
#          run_discovery.py), WITHOUT searching and WITHOUT creating any folder. It also reports any
#          REPLACE_ placeholder left in the file.
#
#   python3 scripts/make_discovery_template.py make  --project-root /full/path/to/<T#_category>/<sub_environment>/<project>
#   pixi run plan-check /full/path/to/discovery_search.yaml
#   pixi run -e env-both run-discovery /full/path/to/discovery_search.yaml 2
# ============================================================
from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import yaml

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import helpers as H  # noqa: E402
import project_layout as layout  # noqa: E402

PLACEHOLDER = "REPLACE_"

# One line of guidance per pysradb option. WHICH options exist comes from helpers.ALLOWED_SEARCH_FLAGS, so this cannot drift
# from what the workflow accepts; an allowed option with no note here is still listed, with a generic note.
FILTER_NOTES = {
    "max": ("500", "Most records returned per query and platform. NCBI returns best matches first; too low a value can cut off studies."),
    "verbosity": ("3", "Detail level 0-3. 3 = full sample details (needed by summarise_sra_results.py). 'detailed: true' means the same."),
    "detailed": ("true", "true = same as verbosity 3. Use one of detailed or verbosity, not both."),
    "run-description": ("true", "true = run accessions and titles only (same as verbosity 1)."),
    "strategy": ("WGS", "Library strategy. WGS = shotgun (needed for MAGs). Others: AMPLICON, RNA-Seq, WGA, ChIP-Seq, OTHER. ONE value."),
    "source": ("METAGENOMIC", "Library source. METAGENOMIC = community DNA; GENOMIC = isolate or single genome; TRANSCRIPTOMIC; METATRANSCRIPTOMIC; OTHER. ONE value."),
    "selection": ("RANDOM", "Library selection, e.g. RANDOM, PCR, size fractionation. Rarely needed."),
    "layout": ("PAIRED", "SINGLE or PAIRED reads."),
    "organism": ("Homo sapiens", "Scientific name of the sample organism. For site questions usually left out (metagenomes are named e.g. 'hot springs metagenome')."),
    "title": ("hot spring", "Words that must appear in the experiment title."),
    "mbases": ("1000", "Size of the sample in megabases (rounded). Rarely needed."),
    "publication-date": ("01-01-2000:{today}", "dd-mm-yyyy, or start:end. Both ends in dd-mm-yyyy."),
    "accession": ("SRP000000", "One accession. For a known study use discovery_project.yaml instead."),
}
NOT_FOR_COMMON_FILTERS = {"db", "query", "platform", "geo-query", "geo-dataset-type", "geo-entry-type"}
ACTIVE_FILTERS = ["max", "verbosity", "strategy", "source", "publication-date"]


def filter_block(today, question):
    source = "METAGENOMIC" if question == "site" else "GENOMIC"
    active = {"max": "500", "verbosity": "3", "strategy": "WGS", "source": source, "publication-date": f"01-01-2000:{today}"}
    lines = []
    for key in ACTIVE_FILTERS:
        lines.append(f"    # {FILTER_NOTES[key][1]}")
        lines.append(f"    {key}: {active[key]}")
    rest = sorted(n for n in H.ALLOWED_SEARCH_FLAGS if n not in NOT_FOR_COMMON_FILTERS and n not in ACTIVE_FILTERS)
    lines += ["    #", "    # Other filters you can switch on (remove the leading # and edit the value):"]
    for key in rest:
        example, note = FILTER_NOTES.get(key, ("VALUE", "pysradb option accepted by the workflow."))
        lines.append(f"    # {key}: {example.format(today=today)}      # {note}")
    return "\n".join(lines)


def project_block(pid, root, cat, sub):
    return f"""project:
  id: {pid}
  project_root: {root}        # absolute path. Output folders (01_discovery/sra and 01_discovery/multiomics) are made inside it.
  filing_category_dir: {cat}
  sub_environment: {sub}
"""


def search_template(pid, root, cat, sub, question, today):
    platform_names = ", ".join(sorted(H.PLATFORM_ALIASES))
    return f"""# DISCOVERY PLAN (discoveryflow), a template written by make_discovery_template.py on {datetime.now().strftime('%d %B %Y')}.
# Fill in the queries, then check it (searches nothing, creates no folders):
#     pixi run plan-check <this file, full path>
# Run it:
#     pixi run -e env-both run-discovery <this file, full path> 2
#
# HOW THE SRA PART BECOMES pysradb COMMANDS
#   One search per query x platform:
#     pysradb search --db sra --query '<text>' --platform <PLATFORM> <the common_filters below>
#   Only each query's id and text are searched; 'category' is a label for you.
#   At most two searches run at once (NCBI allows about three requests a second).
#
# RULES (enforced by scripts/helpers.py before anything is sent)
#   id         letters, digits, _ or -, up to 32 characters, unique (Q001, Q002, ...)
#   text       up to 1000 characters, balanced quotes and brackets, none of:  ;  `  $(  ${{  &&  ||  >  <
#   platforms  ILLUMINA, OXFORD_NANOPORE, PACBIO_SMRT, ION_TORRENT, BGISEQ, DNBSEQ, LS454, ... and friendly names
#              ({platform_names}); MGI = BGISEQ + DNBSEQ. One search per platform.
#   filters    do not put platform, query or db under common_filters. Keys may use _ or - (publication_date = publication-date).
#
# QUOTES IN YAML: an exact phrase needs double quotes INSIDE the text and single quotes around the whole value:
#     text: '"Surat Basin"'          searched as the exact phrase
#     text: "Surat Basin"            WRONG: YAML strips the quotes and the two words are searched separately
# OR groups need brackets so they combine correctly:   text: (bore OR borewell) AND Australia
#
# WHICH KIND OF QUERY
#   a generic habitat word is only useful with a place:   '"hot spring" AND "New Zealand"'
#   a specific name is searched on its own:               '"Surat Basin"'
#   do not combine data-type words with a country:        'metagenome AND Australia' matches nearly everything.
#   The library-source filter below does that job instead.
#
# AFTER EDITING A QUERY, PLATFORM OR FILTER: delete intermediate/, logs/, manifests/ and combined/ in 01_discovery/sra/
# before re-running. Snakemake skips outputs that exist and would silently reuse the old results.
# Delete or comment out a whole section to skip that part of the search.

{project_block(pid, root, cat, sub)}
# site     = a place (who is there, what are they doing)    organism = one taxon (how does it work)
question: {question}

# Notes for yourself and the audit trail; not used to search.
question_context:
  places: []                # e.g. [Australia, New Zealand]
  specific_names: []        # e.g. [Surat Basin, Talaroo]
  positive_controls: []     # accessions you know exist, e.g. [SRX1122679, PRJNA291107]; afterwards check them with
                            #   pixi run python scripts/check_positive_controls.py --yaml <this file>

# -----------------------------------------------------------------------------
# SINGLE-OMICS: sequencing runs in SRA
# -----------------------------------------------------------------------------
mode: search
search:
  database: sra                    # sra | ena | geo   (ena matches plain title phrases only: no AND/OR/quotes)
  queries:
  # --- Replace the placeholder query below. Examples to copy (keep the leading "- id:"): ---
  # - id: Q001
  #   category: specific_name
  #   text: '"Surat Basin"'
  # - id: Q002
  #   category: habitat_AND_place
  #   text: '"hot spring" AND "New Zealand"'
  # - id: Q003
  #   category: habitat
  #   text: (bore OR borewell)
  # - id: Q004
  #   category: known_record          # an accession, to check a known record is reachable
  #   text: SRX1122679
  - id: Q001
    category: my_search
    text: {PLACEHOLDER}YOUR_QUERY_TEXT

  # One search per query per platform. In tests only ILLUMINA (plus DNBSEQ/MGI for some regions) returned metagenomes.
  platforms: [ILLUMINA]
  # platforms: [ILLUMINA, MGI, OXFORD_NANOPORE, PACBIO_SMRT]

  # Filters applied to EVERY query (pysradb search options).
  common_filters:
{filter_block(today, question)}

  output:
    combined_tsv: {pid}_all_results.tsv
    keep_intermediate: true

# -----------------------------------------------------------------------------
# MULTI-OMICS (optional; remove the leading # of a whole block to switch it on).
# These repositories do NOT understand quotes, AND, OR or places: give plain words, one per line.
# -----------------------------------------------------------------------------
# ncbi_email: you@example.org        # required for the GEO search (or set NCBI_EMAIL)
#
# transcriptomics:                   # GEO: NCBI syntax, as in SRA
#   geo:
#     queries:
#       - '"hot spring" AND metatranscriptome'
#     max_records: 100
#
# proteomics:
#   proteomexchange:
#     endpoint: https://www.ebi.ac.uk/pride/ws/archive/v2/search/projects
#     queries:
#       - hot spring
#     max_records: 100
#
# metabolomics:
#   metabolights:
#     endpoint: https://www.ebi.ac.uk/ebisearch/ws/rest/metabolights
#     queries:
#       - hot spring
#     max_records: 100
#   metabolomics_workbench:
#     endpoint: https://www.metabolomicsworkbench.org/rest/study/study_title/{{query}}/summary
#     queries:
#       - hot spring
#     max_records: 100

# Filled in by you after reviewing the results.
user_selection:
  approved_studies: []
"""


def project_template(pid, root, cat, sub, question):
    return f"""# KNOWN STUDY METADATA (discoveryflow), a template written by make_discovery_template.py.
# Fetches the full metadata of ONE study you already know. Nothing is searched.
# Check:  pixi run plan-check <this file, full path>
# Run:    pixi run -e env-both run-discovery <this file, full path>
# Runs:   pysradb metadata <accession> [--detailed] --saveto <project>/01_discovery/sra/project_data/<output>
# Keep this in its own YAML: with a 'search:' section too, 'mode:' decides which one runs.

{project_block(pid, root, cat, sub)}
question: {question}

mode: project
project_fetch:
  accession: {PLACEHOLDER}SRP_ACCESSION      # a study (SRP/ERP/DRP), e.g. SRP061718. Not an experiment (SRX) or BioProject (PRJNA)
  detailed: true                              # true = full sample details
  # output: SRP061718_metadata.csv            # optional file name; default <accession>_metadata.csv
"""


def doi_template(pid, root, cat, sub, question):
    return f"""# PAPER DOI TO ACCESSIONS (discoveryflow), a template written by make_discovery_template.py.
# For a paper you already know. Nothing is searched in SRA.
# Check:  pixi run plan-check <this file, full path>
# Run:    pixi run -e env-both run-discovery <this file, full path>
# Runs:   pysradb doi-to-identifiers <doi> --saveto <project>/01_discovery/sra/project_data/<output>
#
# HOW IT WORKS (pysradb 2.5.1): the DOI is looked up in PubMed for its PMID and PMC ID, the full text is downloaded from
# PubMed Central, and accession numbers (SRP, GSE, ...) printed in it are extracted.
# LIMITS: the paper must be in PubMed Central (open access); only accessions written in the text are found, so a paper that
# reports a BioProject may give no SRP. One DOI per file: for several papers, copy this file.
# Keep this in its own YAML: with a 'search:' section too, 'mode:' decides which one runs.

{project_block(pid, root, cat, sub)}
question: doi

mode: doi
doi_conversion:
  doi: {PLACEHOLDER}DOI          # e.g. 10.1038/s41564-017-0012-7   (no https://doi.org/ in front)
  # output: doi_identifiers.tsv  # optional file name; default doi_identifiers.tsv
"""


# ------------------------------------------------------------------------------------------------------------- check
SRA_SECTIONS = {"search": "search", "project_fetch": "project", "doi_conversion": "doi"}


def check_yaml(path: Path):
    problems, notes = [], []
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"YAML could not be read: {exc}"], notes
    if not isinstance(cfg, dict):
        return ["The file is empty or not a YAML mapping."], notes

    def placeholders(obj, where=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                placeholders(v, f"{where}.{k}" if where else str(k))
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                placeholders(v, f"{where}[{i}]")
        elif isinstance(obj, str) and PLACEHOLDER in obj and where.endswith(".category"):
            notes.append(f"{where}: 'category' is only a label for you and is never searched; you may leave it as it is.")
        elif isinstance(obj, str) and PLACEHOLDER in obj:
            problems.append(f"{where}: still contains placeholder text ({obj})")
    placeholders(cfg)

    project = cfg.get("project") or {}
    try:
        H.validate_identifier(project.get("id", ""), kind="project")
    except ValueError as exc:
        problems.append(f"project.id: {exc}")
    for pathway in ("sra", "multiomics"):       # same function the workflows use; creates nothing
        try:
            H.pathway_output_root(project, pathway)
        except ValueError as exc:
            problems.append(str(exc))
            break

    question = str(cfg.get("question", "")).strip().lower()
    if question not in ("site", "organism", "doi"):
        problems.append("Add 'question: site', 'question: organism' or 'question: doi'.")
    if question == "doi" and not (cfg.get("doi_conversion") or cfg.get("project_fetch")):
        problems.append("'question: doi' needs a doi_conversion: section (or a project_fetch: section for a study found in the paper).")

    present = [k for k in SRA_SECTIONS if cfg.get(k)]
    multi = [k for k in ("transcriptomics", "proteomics", "metabolomics") if cfg.get(k)]
    if not present and not multi:
        problems.append("Nothing to search: add a 'search:' section and/or transcriptomics, proteomics or metabolomics.")
    mode = cfg.get("mode")
    if present:
        if mode is None and len(present) > 1:
            problems.append(f"The YAML has {', '.join(present)}; add 'mode:' (search, project or doi).")
        mode = mode or SRA_SECTIONS[present[0]]
        if mode not in SRA_SECTIONS.values():
            problems.append("mode must be exactly one of: search, project, doi")
        else:
            needed = [k for k, v in SRA_SECTIONS.items() if v == mode][0]
            if needed not in present:
                problems.append(f"mode: {mode} needs a '{needed}:' section, which is missing.")
            others = [k for k in present if k != needed]
            if others and not problems:
                notes.append(f"mode: {mode} runs only '{needed}'; {', '.join(others)} is ignored.")

    if mode == "search" and cfg.get("search"):
        s = cfg["search"]
        db = str(s.get("database", "sra")).lower()
        queries = s.get("queries") or []
        if not queries:
            problems.append("search.queries is empty.")
        platforms = []
        try:
            platforms = H.validate_platforms(s.get("platforms", []))
        except ValueError as exc:
            problems.append(str(exc))
        filters = dict(s.get("common_filters") or {})
        for bad in ("platform", "query", "db"):
            if bad in filters:
                problems.append(f"remove '{bad}' from common_filters")
        for key in ("source", "strategy"):
            if key in cfg:
                problems.append(f"'{key}' is at the top level, where the workflow ignores it. Put it under search.common_filters")
        seen = set()
        for q in queries:
            qid, text = str(q.get("id", "")), q.get("text", "")
            try:
                H.validate_identifier(qid, kind="query")
            except ValueError as exc:
                problems.append(str(exc))
            if qid in seen:
                problems.append(f"duplicate query id {qid}")
            seen.add(qid)
            for platform in platforms or [None]:
                args = {"db": db, "query": text, **{k: v for k, v in filters.items() if k not in ("platform", "query", "db")}}
                if platform:
                    args["platform"] = platform
                try:
                    H.build_search_args(args)
                except ValueError as exc:
                    problems.append(f"{qid}{' / ' + platform if platform else ''}: {exc}")
                    break
            if isinstance(text, str) and '"' not in text and " " in text.strip() and not re.search(r"\b(AND|OR|NOT)\b", text):
                notes.append(f"{qid}: '{text}' has several words and no quotes, so the words are searched separately. "
                             f"Use '\"{text}\"' for an exact phrase.")
        if not filters.get("source"):
            notes.append("no 'source' filter: isolates and every other source are included, so results will be much larger.")
        if not filters.get("strategy"):
            notes.append("no 'strategy' filter: amplicon (16S) records will dominate environmental searches.")
        if platforms:
            nq, npf, nt = len(queries), len(platforms), len(queries) * len(platforms)
            notes.append(f"{nq} {'query' if nq == 1 else 'queries'} x {npf} {'platform' if npf == 1 else 'platforms'} = {nt} {'search' if nt == 1 else 'searches'}.")
    elif mode == "project":
        acc = str((cfg.get("project_fetch") or {}).get("accession", ""))
        if PLACEHOLDER not in acc and not re.match(r"^[SED]RP\d+$", acc):
            problems.append(f"project_fetch.accession '{acc}' should be a study accession such as SRP061718.")
    elif mode == "doi":
        doi = str((cfg.get("doi_conversion") or {}).get("doi", ""))
        if PLACEHOLDER not in doi and not re.match(r"^10\.\d{4,9}/\S+$", doi):
            problems.append(f"doi_conversion.doi '{doi}' should look like 10.1038/s41564-017-0012-7 (no https://doi.org/).")

    if cfg.get("transcriptomics") and not (cfg.get("ncbi_email") or os.environ.get("NCBI_EMAIL")):
        problems.append("transcriptomics (GEO) needs 'ncbi_email:' in the YAML or the NCBI_EMAIL environment variable.")
    for layer in ("proteomics", "metabolomics"):
        for repo, block in (cfg.get(layer) or {}).items():
            for text in (block or {}).get("queries", []) or []:
                if re.search(r'["()\[\]]|\b(AND|OR|NOT)\b', str(text)):
                    notes.append(f"{layer}/{repo}: '{text}' uses quotes, brackets or AND/OR. These repositories do not "
                                 "understand them (a live test found nothing); use plain words.")
            if block and not block.get("endpoint"):
                notes.append(f"{layer}/{repo}: no endpoint given.")
    return problems, notes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make", help="write the three YAML templates")
    m.add_argument("--project-root", required=True)
    m.add_argument("--question", choices=["site", "organism"], default="site")
    m.add_argument("--force", action="store_true", help="overwrite templates that already exist")
    c = sub.add_parser("check", help="check a YAML with the workflows' rules (searches nothing, creates nothing)")
    c.add_argument("--yaml", required=True)
    a = ap.parse_args()

    if a.cmd == "check":
        problems, notes = check_yaml(Path(a.yaml).expanduser())
        for n in notes:
            print("note:   ", n)
        for p in problems:
            print("PROBLEM:", p)
        print("\nOK: the YAML passes the checks." if not problems else f"\n{len(problems)} problem(s). Fix them before running.")
        sys.exit(1 if problems else 0)

    root = Path(os.path.abspath(Path(a.project_root).expanduser()))
    pid = root.name
    cat, sub_env = layout.infer_filing_from_root(root)
    if cat is None:
        print("WARNING: project root does not follow <base>/<T#_category>/<sub_environment>/<project>; filing fields set to 'unclassified'.")
        cat, sub_env = "OTHER", "unclassified"
    layout.ensure_project_tree(root, "singleomics")
    out_dir = root / "01_discovery"
    today = datetime.now().strftime("%d-%m-%Y")
    files = {
        "discovery_search.yaml": search_template(pid, root, cat, sub_env, a.question, today),
        "discovery_project.yaml": project_template(pid, root, cat, sub_env, a.question),
        "discovery_doi.yaml": doi_template(pid, root, cat, sub_env, a.question),
    }
    for name, text in files.items():
        path = out_dir / name
        if path.exists() and not a.force:
            print(f"SKIPPED (exists, use --force to overwrite): {path}")
            continue
        path.write_text(text, encoding="utf-8")
        print(f"Wrote {path}")
    print("\nNext: edit the template, then check it:")
    print(f"  pixi run plan-check {out_dir / 'discovery_search.yaml'}")
    print("Then run (from the discoveryflow folder):")
    print(f"  pixi run -e env-both run-discovery-v2 {out_dir / 'discovery_search.yaml'} 2")


if __name__ == "__main__":
    main()
