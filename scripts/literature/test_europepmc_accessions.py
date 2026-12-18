#!/usr/bin/env python3
"""
test_europepmc_accessions.py

A short TEST of the Europe PMC Annotations API, to answer one question before anything is built on it:
does it return text-mined accession numbers for the repositories we care about (GEO, PRIDE/ProteomeXchange,
MetaboLights, Metabolomics Workbench), and from which part of the paper?

It only READS. It writes nothing except what it prints.

Usage
-----
  # a few known papers (MED:<PMID> or PMC:<PMCID>)
  pixi run python scripts/literature/test_europepmc_accessions.py MED:25780448 PMC:PMC4353746

  # the first N PMIDs from a PubMed result table
  pixi run python scripts/literature/test_europepmc_accessions.py --tsv path/to/pubmed_unique.tsv --max 50

How to read the result
----------------------
The table counts annotations by their 'subType' (the database Europe PMC says the accession belongs to).
If GEO / PRIDE / MetaboLights / MetabolomicsWorkbench do not appear for papers you KNOW deposited data there,
the API does not cover that repository and the current abstract pattern matching has to stay the main route.

NOTE: this was written without live access to the API. The base URL and the field names below follow the
Europe PMC documentation (method annotationsByArticleIds, type 'Accession Numbers', subType = database).
If the first run prints a raw-response sample instead of a table, send me that sample.
"""
import argparse
import csv
import sys
from collections import Counter

import requests

BASE = "https://www.ebi.ac.uk/europepmc/annotations_api/annotationsByArticleIds"  # confirm on first run
BATCH = 100   # the API accepts up to 200 ids per request


def fetch(ids):
    r = requests.get(
        BASE,
        params={"articleIds": ",".join(ids), "type": "Accession Numbers", "format": "JSON"},
        headers={"Accept": "application/json"},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()


def ids_from_tsv(path, limit):
    out = []
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            pmid = (row.get("pmid") or "").strip()
            if pmid:
                out.append(f"MED:{pmid}")
            if len(out) >= limit:
                break
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*", help="MED:<PMID> or PMC:<PMCID>")
    ap.add_argument("--tsv", help="PubMed result table with a 'pmid' column")
    ap.add_argument("--max", type=int, default=50, help="maximum PMIDs to read from --tsv (default 50)")
    a = ap.parse_args()

    ids = list(a.ids)
    if a.tsv:
        ids += ids_from_tsv(a.tsv, a.max)
    if not ids:
        ap.error("give at least one id, or --tsv")

    by_db, by_section, examples = Counter(), Counter(), {}
    papers_with_any = 0
    unexpected = None

    for i in range(0, len(ids), BATCH):
        try:
            data = fetch(ids[i:i + BATCH])
        except Exception as exc:
            sys.exit(f"Request failed: {exc}\nCheck the base URL in this script against "
                     f"https://europepmc.org/AnnotationsApi")
        if not isinstance(data, list):
            unexpected = data
            break
        for article in data:
            anns = article.get("annotations") or []
            if anns:
                papers_with_any += 1
            for ann in anns:
                db = ann.get("subType") or "(no subType)"
                by_db[db] += 1
                by_section[ann.get("section") or "(no section)"] += 1
                examples.setdefault(db, ann.get("exact"))

    if unexpected is not None:
        print("The response was not the list of articles this script expects. First 800 characters:\n")
        print(str(unexpected)[:800])
        return

    print(f"Articles requested : {len(ids)}")
    print(f"With >=1 accession : {papers_with_any}")
    print()
    print(f"{'database (subType)':32} {'annotations':>11}   example")
    for db, n in by_db.most_common():
        print(f"{db:32} {n:>11}   {examples.get(db)}")
    print()
    print("Where in the paper:", dict(by_section.most_common()))
    wanted = ["GEO", "PRIDE", "PXD", "MetaboLights", "MTBLS", "Workbench"]
    seen = [d for d in by_db if any(w.lower() in d.lower() for w in wanted)]
    print()
    print("Repositories we need that appear:", ", ".join(seen) if seen else "NONE of GEO / PRIDE / MetaboLights / Metabolomics Workbench")


if __name__ == "__main__":
    main()
