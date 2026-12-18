#!/usr/bin/env python3
"""
resolve_doi_accessions.py  (discoveryflow)

Turn what a paper quotes (from the DOI route) into SRA STUDY numbers (SRP/ERP/DRP), and write a
ready-to-run project plan for each study.

  pixi run -e env-both python scripts/resolve_doi_accessions.py \
      --identifiers <project>/01_discovery/sra/project_data/doi_identifiers.tsv

Why: `pysradb doi-to-identifiers` often returns only a BioProject (PRJNA...) or a few runs (SRR...),
but the project route (`mode: project`, `pysradb metadata`) needs a study number. This script finds it:
  runs        SRR/ERR/DRR   -> pysradb srr-to-srp
  experiments SRX/ERX/DRX   -> pysradb srx-to-srp
  BioProjects PRJNA/EB/DB   -> NCBI SRA (Entrez Direct: esearch | efetch runinfo), column SRAStudy
It searches nothing else and downloads no reads. Needs network access to NCBI.

Writes next to the identifiers file:
  doi_studies.tsv                               one row per accession found in the paper
  <project>/01_discovery/discovery_project_<SRP>.yaml   one plan per study (when the plan file is found)
"""
import argparse
import csv
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

STUDY = r"\b[SED]RP\d+\b"
RUN = r"\b[SED]RR\d+\b"
EXP = r"\b[SED]RX\d+\b"
PROJ = r"\bPRJ(?:NA|EB|DB)\d+\b"


def split_ids(value):
    """'-' or blank -> []; 'A,B' -> ['A', 'B']."""
    value = (value or "").strip()
    return [] if value in ("", "-") else [v.strip() for v in re.split(r"[,;\s]+", value) if v.strip()]


def run_cmd(command, shell_pipeline=None):
    """Run a command and return stdout; raise with the message on failure."""
    if shell_pipeline:
        result = subprocess.run(shell_pipeline, capture_output=True, text=True, shell=True)
    else:
        result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(command) if not shell_pipeline else shell_pipeline}: "
                           f"{(result.stderr or result.stdout).strip()[:300]}")
    return result.stdout


def pairs_from_text(text, source_pattern):
    """Read lines that hold a source accession and a study accession (any column order)."""
    found = {}
    for line in text.splitlines():
        source = re.search(source_pattern, line)
        study = re.search(STUDY, line)
        if source and study:
            found.setdefault(source.group(0), set()).add(study.group(0))
    return found


def studies_from_runinfo(csv_text):
    """The SRAStudy column of an SRA runinfo table."""
    reader = csv.DictReader(csv_text.splitlines())
    if not reader.fieldnames or "SRAStudy" not in reader.fieldnames:
        return set()
    return {row["SRAStudy"].strip() for row in reader if (row.get("SRAStudy") or "").strip()}


def resolve_runs_or_experiments(ids, command, source_pattern):
    if not ids:
        return {}
    text = run_cmd(["pysradb", command, *ids])
    return pairs_from_text(text, source_pattern)


def resolve_bioproject(accession):
    pipeline = f'esearch -db sra -query "{accession}[BioProject]" | efetch -format runinfo'
    return studies_from_runinfo(run_cmd([], shell_pipeline=pipeline))


def build_rows(doi, ident):
    """ident: dict of lists: srp, srr, srx, prjna. Returns the rows of the output table."""
    rows = []
    for srp in ident["srp"]:
        rows.append({"doi": doi, "source_type": "study", "source_accession": srp, "srp": srp,
                     "status": "RESOLVED", "note": "quoted as a study number"})
    for kind, ids, command, pattern in (("run", ident["srr"], "srr-to-srp", RUN),
                                        ("experiment", ident["srx"], "srx-to-srp", EXP)):
        try:
            mapping = resolve_runs_or_experiments(ids, command, pattern)
        except RuntimeError as exc:
            mapping, error = {}, str(exc)
        else:
            error = ""
        for acc in ids:
            studies = sorted(mapping.get(acc, []))
            rows.append({"doi": doi, "source_type": kind, "source_accession": acc,
                         "srp": ";".join(studies), "status": "RESOLVED" if studies else "UNRESOLVED",
                         "note": error or ("" if studies else "no study found")})
        time.sleep(0.4)
    for prj in ident["prjna"]:
        try:
            studies = sorted(resolve_bioproject(prj))
            note = "" if studies else "no SRA study under this BioProject (assemblies only, or not public)"
        except (RuntimeError, FileNotFoundError) as exc:
            studies, note = [], f"lookup failed: {exc}"
        rows.append({"doi": doi, "source_type": "bioproject", "source_accession": prj,
                     "srp": ";".join(studies), "status": "RESOLVED" if studies else "UNRESOLVED", "note": note})
        time.sleep(0.4)
    return rows


def write_plans(rows, plan_path, folder):
    """One discovery_project_<SRP>.yaml per study, with the project block of the DOI plan."""
    plan = yaml.safe_load(plan_path.read_text(encoding="utf-8")) or {}
    written = []
    srp_doi = {}
    for r in rows:
        for srp in r["srp"].split(";"):
            if srp:
                srp_doi.setdefault(srp, r["doi"])
    for srp in sorted(srp_doi):
        out = folder / f"discovery_project_{srp}.yaml"
        data = {
            "project": plan.get("project", {}),
            "question": "doi",
            "question_context": {**(plan.get("question_context") or {}), "doi": srp_doi[srp], "study": srp},
            "mode": "project",
            "project_fetch": {"accession": srp, "detailed": True, "output": f"{srp}_metadata.csv"},
            "user_selection": {"approved_studies": []},
        }
        header = (f"# Study {srp}, found in the paper {srp_doi[srp]} "
                  "by resolve_doi_accessions.py.\n"
                  f"# Run: pixi run -e env-both run-discovery-v2 {out}\n"
                  "# Lists every run of the study (pysradb metadata). Nothing is downloaded.\n\n")
        out.write_text(header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120),
                       encoding="utf-8")
        written.append(out)
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description="Resolve a paper's accessions to SRA study numbers.")
    parser.add_argument("--identifiers", required=True, help="doi_identifiers.tsv from the DOI route")
    parser.add_argument("--plan", help="the DOI plan (default: <project>/01_discovery/discovery_search.yaml)")
    args = parser.parse_args(argv)

    path = Path(args.identifiers).expanduser()
    if not path.exists():
        raise SystemExit(f"ERROR: {path} not found. Run the DOI plan first (run-discovery-v2).")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        table = list(csv.DictReader(handle, delimiter="\t"))
    if not table:
        raise SystemExit(f"ERROR: {path} has no rows.")

    rows = []
    for record in table:
        doi = (record.get("doi") or "").strip()
        ident = {"srp": split_ids(record.get("srp_ids")), "srr": split_ids(record.get("srr_ids")),
                 "srx": split_ids(record.get("srx_ids")), "prjna": split_ids(record.get("prjna_ids"))}
        if record.get("pmid", "-").strip() in ("", "-"):
            print(f"WARNING: {doi}: PubMed has no record of this DOI. Check the DOI for a typo.")
        elif record.get("pmc_id", "-").strip() in ("", "-"):
            print(f"WARNING: {doi}: the paper is not in PubMed Central, so its text was not read.")
        if not any(ident.values()):
            print(f"NOTE: {doi}: no SRA accessions were found in the paper's text.")
        rows.append(build_rows(doi, ident))
    rows = [r for group in rows for r in group]

    out_table = path.parent / "doi_studies.tsv"
    fields = ["doi", "source_type", "source_accession", "srp", "status", "note"]
    with out_table.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

    plan_path = Path(args.plan).expanduser() if args.plan else path.parents[2] / "discovery_search.yaml"
    written = []
    if plan_path.exists():
        written = write_plans(rows, plan_path, plan_path.parent)
    else:
        print(f"NOTE: plan file {plan_path} not found; no project plans written (use --plan).")

    studies = sorted({s for r in rows for s in r["srp"].split(";") if s})
    print(f"\nAccessions in the paper : {len(rows)}")
    print(f"Study numbers found     : {', '.join(studies) if studies else 'none'}")
    print(f"Table                   : {out_table}")
    for out in written:
        print(f"Plan                    : {out}")
    if written:
        print("\nNext, for each study you want to list:")
        for out in written:
            print(f"  pixi run -e env-both run-discovery-v2 {out} 2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
