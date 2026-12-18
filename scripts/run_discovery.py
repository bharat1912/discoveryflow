#!/usr/bin/env python3
# ============================================================
# scripts/run_discovery.py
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
            "name": "single-omics (SRA/ENA)",
            "snakefile": "workflows/Snakefile_SRAsearch.smk",
            "output": pathway_output_root(project, "sra"),
            "extra": ["--config", f"mode={mode}", "--resources", "ncbi=2"],
        })

    if any(config.get(key) for key in MULTI_SECTIONS):
        plan.append({
            "name": "multi-omics (GEO / PRIDE / metabolomics)",
            "snakefile": "workflows/Snakefile_multiomics.smk",
            "output": pathway_output_root(project, "multiomics"),
            "extra": [],
        })

    if not plan:
        raise ValueError(
            "Nothing to search. Add a 'search:' section (single-omics) and/or "
            "'transcriptomics:', 'proteomics:' or 'metabolomics:' (multi-omics)."
        )
    return plan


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
        code = subprocess.run(command, cwd=REPO_ROOT).returncode
        results.append((step, code))
        # Keep going: a failure in one pathway should not hide results from the other.

    print("\n" + "=" * 72)
    print("DISCOVERY SUMMARY (search only, nothing downloaded)")
    for step, code in results:
        status = "OK" if code == 0 else f"FAILED (exit {code}) - see logs/ in that folder"
        print(f"  {step['name']:42s} {status}")
        if code == 0 and not args.dry_run:
            print(f"      results: {step['output'] / 'combined'}")
    print("=" * 72)
    return 0 if all(code == 0 for _, code in results) else 1


if __name__ == "__main__":
    sys.exit(main())
