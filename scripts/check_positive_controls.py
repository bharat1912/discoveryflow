#!/usr/bin/env python3
"""
check_positive_controls.py

After a search has run, check that records you KNOW exist were actually found. It only reads; it changes nothing.

A control is an accession (SRX..., SRP..., SRR..., SAMN..., PRJNA...) or any text you expect in the results (for example an
organism name). The controls come from the YAML (question_context.positive_controls written by the discoveryflow wizard, or
search_context.positive_controls written by the older discoveryflow wizards) and/or --accessions.

  pixi run python scripts/check_positive_controls.py --yaml /full/path/to/discovery_search.yaml
  pixi run python scripts/check_positive_controls.py --results /full/path/to/combined/x_all_results.tsv --accessions SRX1122679 PRJNA291107

A MISSING control means the search did not find a record that exists. Two possible reasons:
  1. the search words do not match how the depositor described it (add the depositor's words as a new query), or
  2. a filter removed it (library strategy, platform or date range): look at that record on NCBI to see its values.
A FOUND control only shows the search can find that record; it does not prove nothing else is missing.
"""
import argparse, csv, re, sys
from pathlib import Path

csv.field_size_limit(10**9)

def load_yaml(path):
    import yaml
    return yaml.safe_load(Path(path).read_text())

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yaml", help="the project's discovery_search.yaml or sra_search.yaml (gives the controls and the results file)")
    ap.add_argument("--results", help="combined results TSV (default: taken from --yaml)")
    ap.add_argument("--accessions", nargs="*", default=[], help="extra controls to check")
    a = ap.parse_args()

    controls, results = list(a.accessions), a.results
    if a.yaml:
        cfg = load_yaml(a.yaml)
        for section in ("question_context", "search_context"):
            controls += [str(x) for x in (cfg.get(section, {}) or {}).get("positive_controls", []) or []]
        if not results:
            project = cfg.get("project", {}) or {}
            if project.get("output_root"):                       # older discoveryflow YAML
                out_root = Path(project["output_root"])
            else:                                                # discoveryflow: derived from project_root
                out_root = Path(project["project_root"]) / "01_discovery" / "sra"
            name = (cfg.get("search", {}).get("output", {}) or {}).get("combined_tsv") or f"{project.get('id', '')}_all_results.tsv"
            results = str(out_root / "combined" / name)
    controls = list(dict.fromkeys(c.strip() for c in controls if c and c.strip()))
    if not controls:
        sys.exit("No controls given. Add them with --accessions, or run the wizard so the YAML holds positive_controls.")
    if not results or not Path(results).is_file():
        sys.exit(f"Results file not found: {results}\nRun the search first, or pass --results.")

    pats = {c: re.compile(r"(?<![A-Za-z0-9])" + re.escape(c) + r"(?![A-Za-z0-9])", re.IGNORECASE) for c in controls}
    hits = {c: {"rows": 0, "queries": set()} for c in controls}
    with open(results, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            text = " ".join(str(v) for v in row.values())
            for c, p in pats.items():
                if p.search(text):
                    hits[c]["rows"] += 1
                    if row.get("query_id"): hits[c]["queries"].add(row["query_id"])

    print(f"Results file: {results}\n")
    missing = 0
    for c in controls:
        h = hits[c]
        if h["rows"]:
            print(f"FOUND    {c:<22} {h['rows']} row(s), query: {', '.join(sorted(h['queries'])) or '-'}")
        else:
            missing += 1
            print(f"MISSING  {c}")
    print(f"\n{len(controls) - missing} of {len(controls)} control(s) found.")
    if missing:
        print("\nA MISSING control means a record that exists was not found. Either the search words do not match how it was")
        print("described (add the depositor's own words as a new query), or a filter removed it (library strategy, platform,")
        print("date range). Check the record on NCBI to see which.")

if __name__ == "__main__":
    main()
