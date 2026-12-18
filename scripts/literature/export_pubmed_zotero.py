#!/usr/bin/env python3

import argparse
import csv
import os
import re
import sys
import time
from pathlib import Path

from Bio import Entrez

BATCH = 150   # PMIDs per NCBI request; one huge request fails

def ris_clean(value):
    if value is None:
        return ""
    return " ".join(str(value).split())


def check_curation_gate(records, force):
    """
    If the input has a 'curator_decision' column (i.e. it's gone through
    extract_pubmed_accessions.py), refuse to export rows a human hasn't
    reviewed yet -- unless --force is explicitly passed, which is itself
    a deliberate acknowledgement, not a silent default.

    If the input has NO 'curator_decision' column at all (an older file,
    or one that skipped the accession-extraction step), this cannot
    confirm curation happened either way -- it warns loudly and requires
    --force to proceed, rather than assuming "no column means nothing to
    check."
    """
    fieldnames = records[0].keys() if records else []

    if "curator_decision" not in fieldnames:
        print()
        print("=" * 78)
        print("WARNING: input file has no 'curator_decision' column.")
        print("This script cannot confirm these records were reviewed by a")
        print("person before being exported into your permanent Zotero library.")
        print("=" * 78)
        if not force:
            raise SystemExit(
                "Refusing to export without confirmation. "
                "Re-run with --force if you have reviewed these records "
                "by some other means, or run them through "
                "extract_pubmed_accessions.py first so review can be tracked."
            )
        print("--force given: proceeding without a tracked curation gate.")
        return records

    reviewed = [r for r in records if r.get("curator_decision", "").strip()]
    unreviewed = [r for r in records if not r.get("curator_decision", "").strip()]

    # A decision of "rejected" means the paper is not wanted; "needs_full_text" means not decided yet.
    # Neither goes to Zotero unless --force is given. Matching ignores case.
    def _kind(row):
        text = row.get("curator_decision", "").strip().lower()
        if text.startswith("reject"):
            return "rejected"
        if text.startswith("needs"):
            return "needs_full_text"
        return "keep"

    rejected = [r for r in reviewed if _kind(r) == "rejected"]
    undecided = [r for r in reviewed if _kind(r) == "needs_full_text"]
    if not force:
        reviewed = [r for r in reviewed if _kind(r) == "keep"]

    print()
    print(f"Curation check: {len(reviewed)} to export, {len(unreviewed)} NOT yet reviewed, "
          f"{len(rejected)} rejected, {len(undecided)} need the full text.")
    if not force:
        for r in rejected + undecided:
            print(f"  NOT EXPORTED ({r.get('curator_decision', '').strip()}): "
                  f"PMID {r.get('pmid', '?')} -- {r.get('title', '')[:70]}")

    if unreviewed and not force and not reviewed:
        print()
        print("Nothing to export yet: no paper has a curator_decision. Open accession_review.tsv, mark the papers you")
        print("want (approved, rejected and so on), save it, and run this command again. To send every paper to")
        print("Zotero for a first look, add --force (see the README, 'Quick route, no review').")
        raise SystemExit(0)

    if unreviewed and not force:
        print()
        print("=" * 78)
        print(f"{len(unreviewed)} record(s) have a blank 'curator_decision' and will")
        print("be SKIPPED. Review them in the accession-extraction output and fill")
        print("in curator_decision, then re-run -- or re-run with --force to")
        print("export everything regardless of review status.")
        print("=" * 78)
        if not reviewed:
            print("Nothing to export yet: no paper has a curator_decision. Open accession_review.tsv, mark the papers you")
            print("want (approved, rejected and so on), save it, and run this command again. To send every paper to")
            print("Zotero for a first look, add --force (see the README, 'Quick route, no review').")
            raise SystemExit(0)
        for r in unreviewed:
            print(f"  SKIPPED (unreviewed): PMID {r.get('pmid', '?')} -- {r.get('title', '')[:70]}")
        return reviewed

    if unreviewed and force:
        print("--force given: exporting unreviewed records too.")
        return records

    return records if force else reviewed


def parse_medline(text):
    """MEDLINE text -> {pmid: {TAG: [values]}}"""
    out, current, tag = {}, {}, None

    def close():
        if current:
            out[(current.get("PMID") or [""])[0]] = dict(current)

    for line in text.splitlines():
        if not line.strip():
            close()
            current.clear()
            tag = None
            continue
        match = re.match(r"^([A-Z]{2,4})\s*- (.*)$", line)
        if match:
            tag = match.group(1)
            current.setdefault(tag, []).append(match.group(2).strip())
        elif tag and line.startswith("      "):      # continuation line
            current[tag][-1] += " " + line.strip()
    close()
    return out


def fill_from_medline(record, med):
    """The accession table has no authors, journal or abstract; take them from the PubMed record."""
    if not med:
        return record
    record = dict(record)
    if not record.get("authors") and med.get("AU"):
        record["authors"] = "; ".join(med["AU"])
    if not record.get("journal") and med.get("JT"):
        record["journal"] = med["JT"][0]
    if not record.get("abstract") and med.get("AB"):
        record["abstract"] = med["AB"][0]
    if not record.get("title") and med.get("TI"):
        record["title"] = med["TI"][0]
    if not record.get("year") and med.get("DP"):
        record["year"] = med["DP"][0][:4]
    if not record.get("doi"):
        for value in med.get("AID", []) + med.get("LID", []):
            if value.endswith("[doi]"):
                record["doi"] = value.split(" [")[0]
                break
    return record


def write_ris(records, outpath):
    with outpath.open(
        "w",
        encoding="utf-8"
    ) as handle:

        for record in records:

            handle.write("TY  - JOUR\n")

            title = ris_clean(
                record.get("title", "")
            )
            if title:
                handle.write(
                    f"TI  - {title}\n"
                )

            authors = record.get(
                "authors", ""
            )

            if authors:
                for author in authors.split(";"):
                    author = author.strip()
                    if author:
                        handle.write(
                            f"AU  - {author}\n"
                        )

            year = ris_clean(
                record.get("year", "")
            )
            if year:
                handle.write(
                    f"PY  - {year}\n"
                )

            journal = ris_clean(
                record.get("journal", "")
            )
            if journal:
                handle.write(
                    f"JO  - {journal}\n"
                )

            doi = ris_clean(
                record.get("doi", "")
            )
            if doi:
                handle.write(
                    f"DO  - {doi}\n"
                )

            pmid = ris_clean(
                record.get("pmid", "")
            )
            if pmid:
                handle.write(
                    f"AN  - PMID:{pmid}\n"
                )

            abstract = ris_clean(
                record.get("abstract", "")
            )
            if abstract:
                handle.write(
                    f"AB  - {abstract}\n"
                )

            query_ids = ris_clean(
                record.get("query_ids", "")
            )
            if query_ids:
                handle.write(
                    f"N1  - PubMed query IDs: {query_ids}\n"
                )

            curator_decision = ris_clean(
                record.get("curator_decision", "")
            )
            if curator_decision:
                handle.write(
                    f"N1  - Curator decision: {curator_decision}\n"
                )

            handle.write("ER  - \n\n")


def fetch_medline(pmids):
    """MEDLINE text for all PMIDs, in batches, retrying temporary NCBI failures."""
    pause = 0.12 if os.environ.get("NCBI_API_KEY", "").strip() else 0.4
    chunks = []
    for start in range(0, len(pmids), BATCH):
        batch = pmids[start:start + BATCH]
        for attempt in (1, 2, 3):
            try:
                handle = Entrez.efetch(db="pubmed", id=",".join(batch),
                                       rettype="medline", retmode="text")
                chunks.append(handle.read())
                handle.close()
                break
            except Exception as exc:
                if attempt == 3:
                    raise SystemExit(f"ERROR: NCBI fetch failed after 3 tries ({exc}). Try again later.")
                time.sleep(2 * attempt)
        time.sleep(pause)
    return "\n\n".join(c.strip("\n") for c in chunks if c.strip()) + "\n"


def write_nbib(text, outpath):
    with outpath.open(
        "w",
        encoding="utf-8"
    ) as output:
        output.write(text)


def main():

    parser = argparse.ArgumentParser(
        description="Export biologist-reviewed PubMed records to RIS + NBIB for Zotero."
    )
    parser.add_argument("--input", required=True,
                        help="Accession-review TSV (output of extract_pubmed_accessions.py, "
                             "with curator_decision filled in)")
    parser.add_argument("--ris-output", required=True, help="RIS file to write")
    parser.add_argument("--nbib-output", required=True, help="NBIB file to write")
    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Export all records regardless of curator_decision review "
            "status, or the absence of a curator_decision column. Use "
            "deliberately -- this bypasses the human-review checkpoint."
        ),
    )
    args = parser.parse_args()

    INPUT = Path(args.input).expanduser()
    RIS_OUTPUT = Path(args.ris_output).expanduser()
    NBIB_OUTPUT = Path(args.nbib_output).expanduser()
    RIS_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    NBIB_OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    email = os.environ.get(
        "NCBI_EMAIL", ""
    ).strip()

    if not email:
        raise SystemExit(
            "ERROR: NCBI_EMAIL is not set."
        )

    Entrez.email = email
    Entrez.tool = "taxonomy_bundle_pubmed"

    api_key = os.environ.get(
        "NCBI_API_KEY", ""
    ).strip()

    if api_key:
        Entrez.api_key = api_key

    if not INPUT.exists():
        raise SystemExit(
            f"ERROR: Input file not found: {INPUT}"
        )

    csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
    with INPUT.open(
        "r",
        encoding="utf-8-sig",     # a table saved from Excel starts with a hidden BOM
        newline=""
    ) as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if "pmid" not in (reader.fieldnames or []):
            raise SystemExit(
                f"ERROR: {INPUT} has no 'pmid' column (found: "
                f"{', '.join(reader.fieldnames or []) or 'none'})."
            )
        records = list(reader)

    records = check_curation_gate(records, args.force)

    bad = [r["pmid"] for r in records if r.get("pmid", "").strip() and not r["pmid"].strip().isdigit()]
    if bad:
        raise SystemExit(f"ERROR: not a PubMed number in the pmid column: {', '.join(bad[:5])}")
    seen, unique_records = set(), []
    for record in records:
        pmid = record.get("pmid", "").strip()
        if pmid and pmid not in seen:
            seen.add(pmid)
            unique_records.append(record)
    records = unique_records

    pmids = [record["pmid"].strip() for record in records]

    if not pmids:
        raise SystemExit(
            "ERROR: No PMIDs left to export after the curation check "
            "(all records were unreviewed, or the input was empty)."
        )

    text = fetch_medline(pmids)
    medline = parse_medline(text)
    missing = [p for p in pmids if p not in medline]
    if missing:
        print(f"WARNING: PubMed returned no record for {len(missing)} PMID(s): "
              + ", ".join(missing[:10]) + (" ..." if len(missing) > 10 else ""))
    records = [fill_from_medline(r, medline.get(r["pmid"].strip())) for r in records]

    write_ris(records, RIS_OUTPUT)

    print(
        f"RIS records written  : {len(records)}"
    )
    print(
        f"RIS output           : {RIS_OUTPUT}"
    )

    write_nbib(text, NBIB_OUTPUT)

    print(
        f"NBIB records fetched : {len(medline)}"
    )
    print(
        f"NBIB output          : {NBIB_OUTPUT}"
    )

    print()
    print("ZOTERO EXPORT COMPLETE")


if __name__ == "__main__":
    main()
