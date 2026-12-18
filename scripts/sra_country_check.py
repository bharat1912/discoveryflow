#!/usr/bin/env python3
"""sra_country_check.py  (discoveryflow helper; counts only, downloads nothing)

For each search you give, counts the records in NCBI's SRA, then splits the count by
platform (Illumina, Ion Torrent) and by library type (WGS, RNA-Seq, metatranscriptomic).
Use it to see what a country word does, for example:

  python3 sra_country_check.py "river AND resistome" "river AND resistome AND India"

Needs only Python 3 and an internet connection. If NCBI_EMAIL (and, optionally,
NCBI_API_KEY) are set in your terminal they are sent to NCBI as it asks; they are never
printed. Counts are for the whole archive, with no year limit, and change as it grows.

Add --out counts.tsv to save the table (nothing is written unless you ask).
Add --show to print the exact search sent for every cell, so you can check the wording.
"""
import argparse, json, os, sys, time, urllib.parse, urllib.request

ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?"

# column label -> extra text joined to the search with AND (None = no extra filter)
COLUMNS = [
    ("all",              None),
    ("Illumina",         '"ILLUMINA"[Platform]'),
    ("Ion Torrent",      '"ION_TORRENT"[Platform]'),
    ("WGS",              '"WGS"[Strategy]'),
    ("RNA-Seq",          '"RNA-Seq"[Strategy]'),
    ("metatranscriptomic", '"METATRANSCRIPTOMIC"[Source]'),
]

def count(term, email, key, retries=3):
    params = {"db": "sra", "term": term, "retmode": "json", "rettype": "count"}
    if email: params["email"] = email
    if key:   params["api_key"] = key
    url = ESEARCH + urllib.parse.urlencode(params)
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=40) as resp:
                data = json.load(resp)["esearchresult"]
            if "ERROR" in data:
                return None
            return int(data["count"])
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return None

def main():
    ap = argparse.ArgumentParser(description="Count SRA records by platform and library type.")
    ap.add_argument("searches", nargs="+", help='each search in quotes, e.g. "river AND resistome AND India"')
    ap.add_argument("--out", help="also save the table to this tab-separated file")
    ap.add_argument("--show", action="store_true", help="print the exact search sent for each cell")
    args = ap.parse_args()
    email = os.environ.get("NCBI_EMAIL", "")
    key = os.environ.get("NCBI_API_KEY", "")
    delay = 0.12 if key else 0.4          # NCBI allows 3 requests/s without a key, 10 with one
    today = time.strftime("%Y-%m-%d")
    print(f"SRA counts on {today}, whole archive, no year limit.\n")

    names = [c[0] for c in COLUMNS]
    width = max(len(s) for s in args.searches)
    header = f"{'search':<{width}}  " + "  ".join(f"{n:>18}" for n in names)
    print(header); print("-" * len(header))
    rows, failed = [], False
    for text in args.searches:
        cells = []
        for label, extra in COLUMNS:
            term = f"({text})" if extra is None else f"({text}) AND {extra}"
            if args.show:
                print(f"   [{label}] {term}")
            n = count(term, email, key)
            failed = failed or n is None
            cells.append(n); time.sleep(delay)
        rows.append((text, cells))
        print(f"{text:<{width}}  " + "  ".join(f"{'?' if n is None else format(n, ','):>18}" for n in cells))
    print()
    if failed:
        print("'?' means NCBI did not answer or rejected that search; try again, or run with --show to see the wording.")
    if all(c[0] == 0 for _, c in rows):
        print("Every 'all' count is 0. Check the wording with a search you know has records, for example 'metagenome AND river'.")
    if args.out:
        with open(args.out, "w") as fh:
            fh.write("search\t" + "\t".join(names) + "\n")
            for text, cells in rows:
                fh.write(text + "\t" + "\t".join("" if n is None else str(n) for n in cells) + "\n")
        print(f"Saved: {args.out}")

if __name__ == "__main__":
    sys.exit(main())
