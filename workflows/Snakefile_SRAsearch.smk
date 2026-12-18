# ============================================================
# Snakefile_SRAsearch.smk
# Reproducible single-omics SRA / ENA metadata discovery workflow
# Author: Bharat K. C. Patel
# Design target: pysradb 2.5.1
# discoveryflow: outputs go to <project_root>/01_discovery/sra
# Normally started by scripts/run_discovery.py with the combined
# discovery YAML (pixi run -e env-both run-discovery <yaml>).
# ============================================================

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.append(os.getcwd())
from scripts.helpers import (
    build_search_args,
    ensure_within,
    format_command,
    pathway_output_root,
    slugify,
    validate_identifier,
    validate_platforms,
    validate_query_text,
)

#configfile: "config/config_SRAsearch.yaml"
#configfile: "config/india_extreme_environment.yaml"

MODE = config.get("mode")
if MODE not in {"search", "project", "doi"}:
    raise ValueError("config 'mode' must be exactly one of: search, project, doi")

PROJECT_CONFIG = config.get("project", {})
PROJECT_ID = validate_identifier(PROJECT_CONFIG.get("id", "sra_project"), kind="project")

# Every search belongs to a project folder. discoveryflow: the output folder is
# derived from project_root as <project_root>/01_discovery/sra, so one YAML can
# drive both the SRA and the multi-omics pathways without their results mixing.
OUTPUT_ROOT = pathway_output_root(PROJECT_CONFIG, "sra")
INTERMEDIATE_DIR = OUTPUT_ROOT / "intermediate"
COMBINED_DIR = OUTPUT_ROOT / "combined"
PROJECT_DATA_DIR = OUTPUT_ROOT / "project_data"
LOG_DIR = OUTPUT_ROOT / "logs"
MANIFEST_DIR = OUTPUT_ROOT / "manifests"


for directory in [INTERMEDIATE_DIR, COMBINED_DIR, PROJECT_DATA_DIR, LOG_DIR, MANIFEST_DIR]:
    ensure_within(OUTPUT_ROOT, directory)
    directory.mkdir(parents=True, exist_ok=True)


def run_logged(command, log_path):
    """Run a command without a shell and retain stdout/stderr in one log."""
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as handle:
        handle.write("COMMAND: " + format_command(command) + "\n\n")
        completed = subprocess.run(
            command,
            stdout=handle,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        handle.write(f"\nEXIT_STATUS: {completed.returncode}\n")
    if completed.returncode != 0:
        raise RuntimeError(
            f"Command failed with exit status {completed.returncode}. See {log_path}"
        )


if MODE == "search":
    SEARCH = config.get("search", {})
    DATABASE = str(SEARCH.get("database", "sra")).lower()
    QUERY_ITEMS = SEARCH.get("queries", [])
    if not QUERY_ITEMS:
        raise ValueError("search.queries must contain at least one query")

    QUERIES = {}
    for item in QUERY_ITEMS:
        query_id = validate_identifier(item["id"], kind="query")
        if query_id in QUERIES:
            raise ValueError(f"Duplicate query id: {query_id}")
        QUERIES[query_id] = validate_query_text(item["text"])

    QUERY_IDS = list(QUERIES)
    PLATFORMS = validate_platforms(SEARCH.get("platforms", []))
    COMMON_FILTERS = dict(SEARCH.get("common_filters", {}))
    if "platform" in COMMON_FILTERS:
        raise ValueError("Remove platform from search.common_filters; use search.platforms")
    if "query" in COMMON_FILTERS:
        raise ValueError("Remove query from search.common_filters; use search.queries")
    if "db" in COMMON_FILTERS:
        raise ValueError("Remove db from search.common_filters; use search.database")

    OUTPUT_CONFIG = SEARCH.get("output", {})
    COMBINED_NAME = OUTPUT_CONFIG.get("combined_tsv", f"{PROJECT_ID}_all_results.tsv")
    COMBINED_FILE = COMBINED_DIR / COMBINED_NAME
    KEEP_INTERMEDIATE = bool(OUTPUT_CONFIG.get("keep_intermediate", True))

    PAIRS = [(query_id, platform) for query_id in QUERY_IDS for platform in PLATFORMS]

    # Check every query x platform search before any job runs, so a YAML typo
    # (bad date, misspelt strategy, ENA Boolean query, ...) stops the workflow
    # at the start with a clear message and nothing is sent to NCBI/ENA.
    for _query_id, _platform in PAIRS:
        try:
            build_search_args({
                "db": DATABASE,
                "query": QUERIES[_query_id],
                "platform": _platform,
                **COMMON_FILTERS,
            })
        except ValueError as exc:
            raise ValueError(f"Search {_query_id} / {_platform}: {exc}") from None

    def intermediate_file(query_id, platform):
        return INTERMEDIATE_DIR / f"{query_id}__{slugify(platform)}.csv"

    def search_log(query_id, platform):
        return LOG_DIR / f"{query_id}__{slugify(platform)}.log"

    INTERMEDIATE_FILES = [str(intermediate_file(q, p)) for q, p in PAIRS]
    MANIFEST_FILE = MANIFEST_DIR / "query_platform_manifest.tsv"
    VERSION_FILE = MANIFEST_DIR / "pysradb_version.txt"

    rule all:
        input:
            str(COMBINED_FILE),
            str(MANIFEST_FILE),
            str(VERSION_FILE)

    rule record_pysradb_version:
        output:
            str(VERSION_FILE)
        run:
            command = ["pysradb", "--version"]
            completed = subprocess.run(command, capture_output=True, text=True, check=True)
            Path(output[0]).write_text(
                (completed.stdout or completed.stderr).strip() + "\n",
                encoding="utf-8",
            )

    rule write_search_manifest:
        output:
            str(MANIFEST_FILE)
        run:
            with open(output[0], "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, delimiter="\t")
                writer.writerow([
                    "query_id",
                    "query_text",
                    "requested_platform",
                    "intermediate_file",
                ])
                for query_id, platform in PAIRS:
                    writer.writerow([
                        query_id,
                        QUERIES[query_id],
                        platform,
                        intermediate_file(query_id, platform),
                    ])

    rule search_one_query_platform:
        output:
            str(INTERMEDIATE_DIR / "{query_id}__{platform}.csv")
        log:
            str(LOG_DIR / "{query_id}__{platform}.log")
        wildcard_constraints:
            query_id="(?:" + "|".join(QUERY_IDS) + ")",
            platform="(?:" + "|".join(PLATFORMS) + ")"
        # NCBI allows ~3 requests/s without an API key, and pysradb 2.5.1 does
        # not retry refused (HTTP 429) requests. Each search takes one "ncbi"
        # slot; cap parallel searches with: snakemake ... --resources ncbi=2
        resources:
            ncbi=1
        run:
            query_text = QUERIES[wildcards.query_id]
            filters = {
                "db": DATABASE,
                "query": query_text,
                "platform": wildcards.platform,
                **COMMON_FILTERS,
            }
            command = ["pysradb", "search", *build_search_args(filters), "--saveto", output[0]]
            run_logged(command, log[0])
            if not Path(output[0]).exists():
                raise RuntimeError(f"pysradb did not create expected output: {output[0]}")

    rule combine_search_results:
        input:
            INTERMEDIATE_FILES,
            manifest=str(MANIFEST_FILE)
        output:
            str(COMBINED_FILE)
        run:
            frames = []
            status_rows = []
            for query_id, platform in PAIRS:
                path = intermediate_file(query_id, platform)
                if not path.exists() or path.stat().st_size == 0:
                    status_rows.append((query_id, platform, 0, "ZERO_RESULTS"))
                    continue

                try:
                    frame = pd.read_csv(path, low_memory=False)
                except pd.errors.EmptyDataError:
                    status_rows.append((query_id, platform, 0, "ZERO_RESULTS"))
                    continue

                frame.insert(0, "query_id", query_id)
                frame.insert(1, "query_text", QUERIES[query_id])
                frame.insert(2, "requested_platform", platform)
                frame.insert(3, "source_file", str(path))
                frames.append(frame)
                status_rows.append((query_id, platform, len(frame), "FOUND" if len(frame) else "ZERO_RESULTS"))

            status_file = MANIFEST_DIR / "search_status.tsv"
            pd.DataFrame(
                status_rows,
                columns=["query_id", "requested_platform", "rows_found", "status"],
            ).to_csv(status_file, sep="\t", index=False)

            if not frames:
                pd.DataFrame(
                    columns=["query_id", "query_text", "requested_platform", "source_file"]
                ).to_csv(output[0], sep="\t", index=False)
            else:
                combined = pd.concat(frames, ignore_index=True, sort=False)

                accession_candidates = [
                    "run_accession",
                    "experiment_accession",
                    "study_accession",
                    "sample_accession",
                    "accession",
                ]
                key = next((column for column in accession_candidates if column in combined.columns), None)

                # Preserve all retrieval provenance. Exact duplicate rows are removed;
                # records found by different queries/platform searches remain traceable.
                combined = combined.drop_duplicates()
                if key:
                    combined = combined.sort_values([key, "query_id", "requested_platform"])
                combined.to_csv(output[0], sep="\t", index=False)

            if not KEEP_INTERMEDIATE:
                for path in map(Path, input[:-1]):
                    path.unlink(missing_ok=True)

elif MODE == "project":
    PROJECT_FETCH = config.get("project_fetch", {})
    ACCESSION = PROJECT_FETCH.get("accession")
    if not ACCESSION:
        raise ValueError("project_fetch.accession is required in project mode")
    OUTPUT_NAME = PROJECT_FETCH.get("output", f"{slugify(ACCESSION)}_metadata.csv")
    PROJECT_OUTPUT = PROJECT_DATA_DIR / OUTPUT_NAME
    PROJECT_LOG = LOG_DIR / "project_metadata.log"

    rule all:
        input:
            str(PROJECT_OUTPUT)

    rule fetch_project_metadata:
        output:
            str(PROJECT_OUTPUT)
        log:
            str(PROJECT_LOG)
        run:
            command = ["pysradb", "metadata", str(ACCESSION)]
            if PROJECT_FETCH.get("detailed", False):
                command.append("--detailed")
            command.extend(["--saveto", output[0]])
            run_logged(command, log[0])

elif MODE == "doi":
    DOI_CONFIG = config.get("doi_conversion", {})
    DOI = DOI_CONFIG.get("doi")
    if not DOI:
        raise ValueError("doi_conversion.doi is required in doi mode")
    OUTPUT_NAME = DOI_CONFIG.get("output", "doi_identifiers.tsv")
    DOI_OUTPUT = PROJECT_DATA_DIR / OUTPUT_NAME
    DOI_LOG = LOG_DIR / "doi_conversion.log"

    rule all:
        input:
            str(DOI_OUTPUT)

    rule doi_to_identifiers:
        output:
            str(DOI_OUTPUT)
        log:
            str(DOI_LOG)
        run:
            command = ["pysradb", "doi-to-identifiers", str(DOI), "--saveto", output[0]]
            run_logged(command, log[0])
