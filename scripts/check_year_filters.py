#!/usr/bin/env python3
# ============================================================
# scripts/check_year_filters.py   (discoveryflow, revised wizard)
#
# Live check that the one year range really is applied by PRIDE, MetaboLights and
# Metabolomics Workbench. It asks each archive for a few records in 2022-2024
# and checks that every date it gets back is inside those years.
# An answer that arrives without an error proves nothing: PRIDE, for one, ignores
# a filter it does not recognise. So this prints the dates and a verdict.
#
#   pixi run -e env-multi python scripts/check_year_filters.py
#   pixi run -e env-multi python scripts/check_year_filters.py "hot spring" 2015 2020
#
# Searches only. Nothing is downloaded or written.
# ============================================================

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repository_search as rs  # noqa: E402

PRIDE = "https://www.ebi.ac.uk/pride/ws/archive/v2/search/projects"
METABOLIGHTS = "https://www.ebi.ac.uk/ebisearch/ws/rest/metabolights"
WORKBENCH = "https://www.metabolomicsworkbench.org/rest/study/study_title/{query}/summary"


def verdict(name, rows, date_key, first, last):
    years = [rs._year_of(r.get(date_key)) for r in rows]
    inside = [y for y in years if y is not None and first <= y <= last]
    print(f"\n{name}")
    print(f"  records returned : {len(rows)}")
    def pretty(value):
        text = str(value or "")
        return f"{text[:4]}-{text[4:6]}-{text[6:8]}" if text.isdigit() and len(text) == 8 else text
    shown = [f"{r.get('accession') or r.get('id') or r.get('study_id') or ''} {pretty(r.get(date_key))}".strip() for r in rows[:6]]
    print(f"  first {len(shown)} of {len(rows)} (record, date) : {shown}")
    if not rows:
        print("  RESULT: NO RECORDS. Try another word or wider years; this does not show the filter failed.")
        return None
    ok = len(inside) == len(rows)
    print("  RESULT: " + ("PASS, every date is inside the years" if ok else "FAIL, some dates are outside the years"))
    return ok


def main():
    query = sys.argv[1] if len(sys.argv) > 1 else "thermal spring"
    first = int(sys.argv[2]) if len(sys.argv) > 2 else 2022
    last = int(sys.argv[3]) if len(sys.argv) > 3 else 2024
    print(f"Query: {query!r}   years: {first} to {last}   (a year means when the record was made public)")
    print("Each archive is asked in turn. Waiting for MetaboLights (EBI search); this can take up to 3 minutes, and up to 5 if it needs a second try, so a quiet screen is normal.", flush=True)
    results = {}
    for name, fn, endpoint, key in (("PRIDE", rs.search_pride_one, PRIDE, "publication_date"),
                                    ("MetaboLights", rs.search_metabolights_one, METABOLIGHTS, "publication_date"),
                                    ("Metabolomics Workbench", rs.search_workbench_one, WORKBENCH, "release_date")):
        rows, failure = None, None
        for attempt in (1, 2):
            try:
                rows = fn(query, endpoint, 10, first, last)
                failure = None
                break
            except Exception as exc:
                failure = exc
                if attempt == 1:
                    print(f"\n{name}: no answer, asking once more in 10 s...", flush=True)
                    time.sleep(10)
        if failure is not None:
            print(f"\n{name}\n  NO ANSWER: the archive's server had a fault or was too slow ({type(failure).__name__}).")
            print("  Nothing is wrong with your setup. Run the same command again in a few minutes.")
            results[name] = "none"
            continue
        results[name] = verdict(name, rows, key, first, last)
    print("\nSummary: " + ", ".join(f"{k}={'NO ANSWER' if v == 'none' else 'PASS' if v else 'NO RECORDS' if v is None else 'FAIL'}" for k, v in results.items()))
    return 0 if all(v is not False and v != "none" for v in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
