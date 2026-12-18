#!/usr/bin/env python3
# ============================================================
# scripts/run_discovery_v2.py   (revised wizard: uses Snakefile_multiomics_v2.smk)
# discoveryflow: one YAML, one command.
#
#   pixi run -e env-both run-discovery <discovery.yaml> [cores]
#
# Reads the combined discovery YAML and runs each pathway the YAML asks for:
#   single-omics (SRA/ENA)   if it has a  search / project_fetch / doi_conversion  section
#   multi-omics              if it has a  transcriptomics / proteomics / metabolomics  section
# Each pathway keeps its own Snakefile and its own output folder:
#   <project_root>/01_discovery/sra/
#   <project_root>/01_discovery/multiomics/
# Search / discovery only. Nothing is downloaded.
# ============================================================

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
from scripts.helpers import pathway_output_root, validate_identifier  # noqa: E402

QUESTION_TYPES = {
    "site": "a place: who is there and what are they doing (e.g. a river, a hot spring)",
    "organism": "an organism: how does this taxon work (e.g. one bacterium)",
    "doi": "a paper: list the data accessions of one published paper (needs doi_conversion)",
}
SRA_SECTIONS = {"search": "search", "project_fetch": "project", "doi_conversion": "doi"}
MULTI_SECTIONS = ("transcriptomics", "proteomics", "metabolomics")


def plan_pathways(config: dict) -> list[dict]:
    """Decide which pathways to run from the sections present in the YAML."""
    project = config.get("project") or {}
    validate_identifier(project.get("id", ""), kind="project")

    question = str(config.get("question", "")).strip().lower()
    if question not in QUESTION_TYPES:
        raise ValueError(
            "Add 'question: site' or 'question: organism' to the YAML.\n"
            + "\n".join(f"  {k:9s} = {v}" for k, v in QUESTION_TYPES.items())
        )

    if question == "doi" and not (config.get("doi_conversion") or config.get("project_fetch")):
        raise ValueError("'question: doi' needs a doi_conversion: section (the paper's doi), or a "
                         "project_fetch: section for a study found in that paper.")

    plan = []
    sra_present = [key for key in SRA_SECTIONS if config.get(key)]
    if sra_present:
        mode = config.get("mode")
        if mode is None:
            if len(sra_present) > 1:
                raise ValueError(
                    f"The YAML has {', '.join(sra_present)}; add 'mode:' (search, project "
                    "or doi) to say which single-omics task to run."
                )
            mode = SRA_SECTIONS[sra_present[0]]
        plan.append({
            "name": "paper (DOI) lookup" if mode == "doi" else "single-omics (SRA/ENA)",
            "snakefile": "workflows/Snakefile_SRAsearch.smk",
            "output": pathway_output_root(project, "sra"),
            "extra": ["--config", f"mode={mode}", "--resources", "ncbi=2"],
        })

    if any(config.get(key) for key in MULTI_SECTIONS):
        plan.append({
            "name": "multi-omics (GEO / PRIDE / metabolomics)",
            "snakefile": "workflows/Snakefile_multiomics_v2.smk",
            "output": pathway_output_root(project, "multiomics"),
            "extra": [],
        })

    if not plan:
        raise ValueError(
            "Nothing to search. Add a 'search:' section (single-omics) and/or "
            "'transcriptomics:', 'proteomics:' or 'metabolomics:' (multi-omics)."
        )
    return plan


def truncation_report(config: dict, plan: list[dict]) -> list[str]:
    """Searches that returned exactly their maximum were probably cut short. Reads files the
    workflows already wrote (SRA: manifests/search_status.tsv; others: intermediate/<repository>.json)."""
    import csv
    import json
    flagged, total = [], 0
    empty, per_archive = [], {}
    for step in plan:
        out = Path(step["output"])
        if step["name"].startswith("single-omics"):
            status = out / "manifests" / "search_status.tsv"
            cap = ((config.get("search") or {}).get("common_filters") or {}).get("max")
            if status.exists() and cap:
                with status.open(encoding="utf-8") as handle:
                    for row in csv.DictReader(handle, delimiter="\t"):
                        total += 1
                        per_archive["SRA"] = per_archive.get("SRA", 0) + int(row.get("rows_found") or 0)
                        if int(row.get("rows_found") or 0) == 0:
                            empty.append(f"SRA {row['query_id']} on {row['requested_platform']}")
                        if int(row.get("rows_found") or 0) >= int(cap):
                            flagged.append(f"SRA {row['query_id']} on {row['requested_platform']}: {row['rows_found']} records (maximum {cap})")
        else:
            for section in ("transcriptomics", "proteomics", "metabolomics"):
                for repo, job in (config.get(section) or {}).items():
                    path = out / "intermediate" / f"{repo}.json"
                    cap = job.get("max_records", 100)
                    if not path.exists():
                        continue
                    label = {"geo": "GEO", "pride": "PRIDE", "proteomexchange": "PRIDE", "metabolights": "MetaboLights",
                             "metabolomics_workbench": "Metabolomics Workbench"}.get(repo.lower(), repo)
                    counts: dict[str, int] = {}
                    for row in json.loads(path.read_text(encoding="utf-8")):
                        counts[row.get("query", "")] = counts.get(row.get("query", ""), 0) + 1
                    per_archive[label] = sum(counts.values())
                    for query in job.get("queries", []):
                        total += 1
                        if counts.get(query, 0) >= int(cap):
                            flagged.append(f"{repo} '{query}': {counts[query]} records (maximum {cap})")
    lines = []
    if total:
        lines.append(f"TRUNCATION CHECK: {len(flagged)} of {total} searches reached their maximum and were probably cut short.")
        lines += [f"  {item}" for item in flagged[:15]]
        if len(flagged) > 15:
            lines.append(f"  ... and {len(flagged) - 15} more")
        if flagged:
            lines.append("  To collect more: raise the maximum in the plan file, add years, or use a narrower word; then delete")
            lines.append("  intermediate/, logs/, manifests/ and combined/ in that folder and run again.")
    if empty:
        lines.append(f"FOUND NOTHING: {len(empty)} search(es): " + "; ".join(empty[:12]) + (" ..." if len(empty) > 12 else ""))
        lines.append("  This can be normal (few records for these words, platforms or years). If you expected some, check the words and settings.")
    if per_archive:
        lines.append("RECORDS PER ARCHIVE: " + ", ".join(f"{k} {v}" for k, v in per_archive.items()))
        if any(v == 0 for k, v in per_archive.items() if k != "SRA"):
            lines.append("  An archive with 0 may simply hold nothing for these words and years. These archives match whole words, so single words")
            lines.append("  often find more than phrases (see step 7 of the wizard).")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run discoveryflow from one YAML.")
    parser.add_argument("configfile", help="combined discovery YAML")
    parser.add_argument("cores", nargs="?", default="8", help="cores (default 8)")
    parser.add_argument("--dry-run", action="store_true",
                        help="show what would run without searching anything")
    args = parser.parse_args(argv)

    configfile = Path(args.configfile).resolve()
    config = yaml.safe_load(configfile.read_text(encoding="utf-8")) or {}
    try:
        plan = plan_pathways(config)
    except ValueError as exc:
        print(f"\nCannot start discovery: {exc}\n", file=sys.stderr)
        return 2

    project = config["project"]
    print("=" * 72)
    print(f"discoveryflow  project: {project['id']}   question: {config['question']}")
    print("Pathways to run:")
    for step in plan:
        print(f"  - {step['name']:42s} -> {step['output']}")
    print("=" * 72)

    results = []
    for step in plan:
        command = [
            "snakemake", "-s", step["snakefile"], "--cores", str(args.cores),
            "--configfile", str(configfile), *step["extra"],
        ]
        if args.dry_run:
            command.append("--dry-run")
        print(f"\n>>> {step['name']}\n    {' '.join(command)}\n", flush=True)
        if args.dry_run:
            print("    (A rehearsal. The long listing below is the workflow's own list of jobs; the summary at the end is what matters.)\n", flush=True)
        code = subprocess.run(command, cwd=REPO_ROOT).returncode
        results.append((step, code))
        # Keep going: a failure in one pathway should not hide results from the other.

    print("\n" + "=" * 72)
    print("DISCOVERY SUMMARY (search only, nothing downloaded)")
    for step, code in results:
        status = "OK" if code == 0 else f"FAILED (exit {code}) - see logs/ in that folder"
        print(f"  {step['name']:42s} {status}")
        if code != 0 and not args.dry_run:
            slow = [p.name for p in sorted((Path(step["output"]) / "logs").glob("*.log"))
                    if p.exists() and re.search(r"timed out|Timeout", p.read_text(errors="replace"))]
            if slow:
                print("      An archive was too slow to answer (" + ", ".join(n[:-4] for n in slow) + "). Nothing is wrong with your plan.")
                print("      Run the same command again: searches that already finished are kept, and only the slow one is asked again.")
        if code == 0 and not args.dry_run:
            print(f"      results: {step['output'] / 'combined'}")
    print("=" * 72)
    if not args.dry_run:
        for line in truncation_report(config, plan):
            print(line)
        print("=" * 72)
    return 0 if all(code == 0 for _, code in results) else 1


if __name__ == "__main__":
    sys.exit(main())
