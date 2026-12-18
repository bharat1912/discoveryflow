# ============================================================
# Snakefile_multiomics.smk
# Biology-First multi-omics REPOSITORY DISCOVERY
#
# Searches:
#   - GEO / NCBI GDS            (transcriptomics)
#   - PRIDE / ProteomeXchange   (proteomics)
#   - Metabolomics Workbench    (metabolomics)
#   - MetaboLights              (metabolomics)
#
# PubMed is intentionally NOT searched here. Literature discovery is a
# separate sister route executed with scripts/literature/search_pubmed.py.
#
# This Snakefile performs SEARCH / DISCOVERY only. It does not download
# transcriptomic, proteomic or metabolomic datasets. Dataset acquisition
# follows human review and belongs under 02_raw_data/.
#
# discoveryflow: outputs go to
#   <project_root>/01_discovery/multiomics/{intermediate,combined,logs,manifests}
# Normally started by scripts/run_discovery.py with the combined
# discovery YAML (pixi run -e env-both run-discovery <yaml>).
# ============================================================

import csv
import json
import subprocess
import sys
from pathlib import Path

import os

import requests
import yaml

sys.path.append(os.getcwd())
from scripts.helpers import pathway_output_root, validate_identifier

PROJECT = config.get("project", {})
PROJECT_ID = validate_identifier(PROJECT.get("id", "multiomics_project"), kind="project")

# Every search belongs to a project folder. discoveryflow: the output folder is
# derived from project_root as <project_root>/01_discovery/multiomics, so one
# YAML can drive both pathways without their results mixing.
OUTPUT_ROOT = pathway_output_root(PROJECT, "multiomics")

INTERMEDIATE_DIR = OUTPUT_ROOT / "intermediate"
COMBINED_DIR = OUTPUT_ROOT / "combined"
LOG_DIR = OUTPUT_ROOT / "logs"
MANIFEST_DIR = OUTPUT_ROOT / "manifests"

for directory in [INTERMEDIATE_DIR, COMBINED_DIR, LOG_DIR, MANIFEST_DIR]:
    directory.mkdir(parents=True, exist_ok=True)


def run_logged(fn, log_path, *args, **kwargs):
    """
    Same principle as Snakefile_SRAsearch.smk's run_logged(): every
    attempt is logged with a clear exit status, and a failure is a
    failure -- it is not swallowed so the workflow can limp onward with
    an empty result silently standing in for "nothing found."
    """
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    # Append, so a repository searched with several queries keeps one log
    # entry per query (the rule clears the log before its first query).
    query = args[0] if args else ""
    try:
        result = fn(*args, **kwargs)
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"QUERY: {query}\nSTATUS: OK\nRESULT_COUNT: {len(result)}\n\n")
        return result
    except Exception as exc:
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"QUERY: {query}\nSTATUS: FAILED\nERROR: {exc}\n\n")
        raise RuntimeError(
            f"Multiomics search step failed. See {log_path}: {exc}"
        )


# ---------------------------------------------------------------------
# Per-repository search functions
# ---------------------------------------------------------------------


def search_geo_one(query, email, max_records):
    """Search NCBI GDS, then look up each hit so the table shows what it is (accession,
    title, organism, samples, linked PubMed ids) instead of a bare internal number."""
    from Bio import Entrez

    Entrez.email = email
    handle = Entrez.esearch(db="gds", term=query, retmax=max_records)
    result = Entrez.read(handle)
    handle.close()
    ids = result.get("IdList", [])
    details = geo_summaries(ids)
    rows = []
    for gid in ids:
        d = details.get(str(gid), {})
        rows.append({
            "gds_id": gid,
            "query": query,
            "accession": d.get("accession", ""),
            "title": d.get("title", ""),
            "organism": d.get("taxon", ""),
            "record_type": d.get("entrytype", ""),
            "study_type": d.get("gdstype", ""),
            "n_samples": d.get("n_samples", ""),
            "pubmed_ids": d.get("pubmed_ids", ""),
            "note": "NCBI GDS search hit" if d else "NCBI GDS search hit; summary lookup failed, open the GDS id at ncbi.nlm.nih.gov/gds",
        })
    return rows


def _plain(value):
    """Biopython wraps numbers and strings (IntegerElement, StringElement); return plain text."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ";".join(_plain(v) for v in value)
    if isinstance(value, int):
        return str(int(value))
    return str(value)


def geo_summaries(ids, batch=100):
    """{gds_id: {accession, title, taxon, ...}} from Entrez esummary, in batches."""
    from Bio import Entrez

    out = {}
    ids = [str(i) for i in ids]
    for start in range(0, len(ids), batch):
        chunk = ids[start:start + batch]
        try:
            handle = Entrez.esummary(db="gds", id=",".join(chunk))
            records = Entrez.read(handle)
            handle.close()
        except Exception:
            continue   # the row is still kept; its note says the lookup failed
        for rec in records:
            gid = str(rec.get("Id", ""))
            acc = _plain(rec.get("Accession", ""))
            if not acc and rec.get("GSE"):
                acc = "GSE" + _plain(rec["GSE"])
            out[gid] = {
                "accession": acc,
                "title": _plain(rec.get("title", "")),
                "taxon": _plain(rec.get("taxon", "")),
                "entrytype": _plain(rec.get("entryType", "")),
                "gdstype": _plain(rec.get("gdsType", "")),
                "n_samples": _plain(rec.get("n_samples", "")),
                "pubmed_ids": _plain(rec.get("PubMedIds") or []),
            }
    return out


def search_proteomexchange_one(query, endpoint, max_records):
    resp = requests.get(
        endpoint,
        params={"keyword": query, "pageSize": max_records},
        headers={"Accept": "application/json"},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    # PRIDE API responses have changed over time.
    # Accept both current list responses and older HAL-style dictionaries.
    if isinstance(data, list):
        projects = data
    elif isinstance(data, dict):
        embedded = data.get("_embedded", {})
        projects = embedded.get(
            "compactprojects",
            embedded.get("projects", data.get("projects", []))
        )
    else:
        raise RuntimeError(
            f"Unexpected PRIDE response type: {type(data).__name__}"
        )

    return [{
        "accession": p.get("accession", ""),
        "title": p.get("title", ""),
        "organisms": str(
            p.get("organisms", p.get("organismNames", ""))
        ),
        "query": query,
    } for p in projects[:max_records] if isinstance(p, dict)]


def search_metabolomics_workbench_one(query, endpoint_template, max_records):
    url = endpoint_template.format(query=query)
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    records = (
        list(data.values())
        if isinstance(data, dict) and all(k.isdigit() for k in data.keys())
        else [data]
    )
    return [{
        "study_id": r.get("study_id", ""),
        "study_title": r.get("study_title", ""),
        "query": query,
    } for r in records[:max_records] if isinstance(r, dict)]


def search_metabolights_one(query, endpoint, max_records):
    resp = requests.get(
        endpoint,
        params={
            "query": query,
            "format": "json",
            "size": max_records,
            "fields": "organism,description,study_design,study_factor",
        },
        headers={"Accept": "application/json"},
        timeout=30,
    )
    resp.raise_for_status()

    data = resp.json()
    entries = data.get("entries", [])

    rows = []

    for entry in entries:
        accession = entry.get("id", "")

        # MetaboLights EBI Search indexes both studies (MTBLS...)
        # and compounds/other objects (e.g. MTBLC...).  For discovery
        # of experimental studies, retain only MTBLS accessions.
        if not accession.startswith("MTBLS"):
            continue

        fields = entry.get("fields", {})

        organism = fields.get("organism", [])
        description = fields.get("description", [])
        study_design = fields.get("study_design", [])
        study_factor = fields.get("study_factor", [])

        rows.append({
            "accession": accession,
            "organism": " | ".join(organism) if isinstance(organism, list) else str(organism),
            "description": " | ".join(description) if isinstance(description, list) else str(description),
            "study_design": " | ".join(study_design) if isinstance(study_design, list) else str(study_design),
            "study_factor": " | ".join(study_factor) if isinstance(study_factor, list) else str(study_factor),
            "query": query,
        })

    return rows


# ---------------------------------------------------------------------
# Repository registry -- what to run, driven entirely by which
# sections are actually present in the YAML. A repository absent from
# config (e.g. known_accession/doi modes, where the wizard wrote no
# multiomics plan at all) is simply not run -- not run-with-empty-query.
# ---------------------------------------------------------------------

REPO_JOBS = {}

if "geo" in config.get("transcriptomics", {}):
    REPO_JOBS["geo"] = config["transcriptomics"]["geo"]

if "proteomexchange" in config.get("proteomics", {}):
    REPO_JOBS["proteomexchange"] = config["proteomics"]["proteomexchange"]

if "metabolomics_workbench" in config.get("metabolomics", {}):
    REPO_JOBS["metabolomics_workbench"] = config["metabolomics"]["metabolomics_workbench"]

if "metabolights" in config.get("metabolomics", {}):
    REPO_JOBS["metabolights"] = config["metabolomics"]["metabolights"]

REPO_NAMES = list(REPO_JOBS)

# NCBI asks every Entrez user for a contact email. Taken from the YAML
# (ncbi_email) or the NCBI_EMAIL environment variable set in pixi.toml, so a
# shared copy of discoveryflow never sends one person's address for everyone.
EMAIL = config.get("ncbi_email") or os.environ.get("NCBI_EMAIL", "")
if "geo" in REPO_JOBS and not EMAIL:
    raise ValueError(
        "GEO search needs a contact email for NCBI. Add 'ncbi_email: you@example.org' "
        "to the YAML, or set NCBI_EMAIL before running."
    )


def intermediate_file(repo):
    return INTERMEDIATE_DIR / f"{repo}.json"


def repo_log(repo):
    return LOG_DIR / f"{repo}.log"


COMBINED_FILE = COMBINED_DIR / f"{PROJECT_ID}_multiomics_results.tsv"
MANIFEST_FILE = MANIFEST_DIR / "multiomics_repo_manifest.tsv"


rule all:
    input:
        str(COMBINED_FILE),
        str(MANIFEST_FILE)


rule write_repo_manifest:
    output:
        str(MANIFEST_FILE)
    run:
        with open(output[0], "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, delimiter="\t")
            writer.writerow(["repository", "queries", "intermediate_file"])
            for repo, job in REPO_JOBS.items():
                writer.writerow([
                    repo,
                    " | ".join(job.get("queries", [])),
                    str(intermediate_file(repo)),
                ])


rule search_one_repository:
    output:
        str(INTERMEDIATE_DIR / "{repo}.json")
    log:
        str(LOG_DIR / "{repo}.log")
    wildcard_constraints:
        repo="(?:" + "|".join(REPO_NAMES) + ")" if REPO_NAMES else "NONE"
    run:
        repo = wildcards.repo
        job = REPO_JOBS[repo]
        queries = job.get("queries", [])
        max_records = job.get("max_records", 100)

        Path(log[0]).write_text("", encoding="utf-8")
        all_rows = []
        for query in queries:
            if repo == "geo":
                rows = run_logged(search_geo_one, log[0], query, EMAIL, max_records)
            elif repo == "proteomexchange":
                rows = run_logged(
                    search_proteomexchange_one, log[0], query, job["endpoint"], max_records
                )
            elif repo == "metabolomics_workbench":
                rows = run_logged(
                    search_metabolomics_workbench_one, log[0], query, job["endpoint"], max_records
                )
            elif repo == "metabolights":
                rows = run_logged(
                    search_metabolights_one, log[0], query, job["endpoint"], max_records
                )
            else:
                raise ValueError(f"Unknown repository: {repo}")
            all_rows.extend(rows)

        Path(output[0]).write_text(json.dumps(all_rows, indent=2))


rule combine_multiomics_results:
    input:
        [str(intermediate_file(r)) for r in REPO_NAMES],
        manifest=str(MANIFEST_FILE)
    output:
        str(COMBINED_FILE)
    run:
        combined_rows = []
        for repo in REPO_NAMES:
            path = intermediate_file(repo)
            if not path.exists():
                continue
            rows = json.loads(path.read_text())
            for row in rows:
                row_with_repo = {"repository": repo, **row}
                combined_rows.append(row_with_repo)

        if not combined_rows:
            Path(output[0]).write_text("repository\tstatus\n(no results across any repository)\n")
        else:
            all_keys = []
            for row in combined_rows:
                for key in row:
                    if key not in all_keys:
                        all_keys.append(key)

            with open(output[0], "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle, delimiter="\t")
                writer.writerow(all_keys)
                for row in combined_rows:
                    writer.writerow([row.get(k, "") for k in all_keys])

        print("\n" + "=" * 78)
        print("MULTIOMICS REPOSITORY DISCOVERY COMPLETE -- SEARCH ONLY, NOTHING FETCHED")
        print("=" * 78)
        print(f"Repositories searched : {', '.join(REPO_NAMES) if REPO_NAMES else '(none)'}")
        print(f"Total hits recorded   : {len(combined_rows)}")
        print(f"Combined output       : {output[0]}")
        print()
        print("Nothing here has been added to user_selection.approved_studies.")
        print("Review the combined output and edit the source YAML by hand to")
        print("record which studies are actually approved for this project.")
        print("=" * 78)
