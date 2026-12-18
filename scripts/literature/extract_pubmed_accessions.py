#!/usr/bin/env python3

import argparse
import csv
import re
import sys
from pathlib import Path


#INPUT = Path("pubmed_test_unique_from_yaml.tsv")
#OUTPUT = Path("pubmed_test_accessions.tsv")


ACCESSION_PATTERNS = {
    # BioProject
    "PRJNA": r"\bPRJNA\d+\b",
    "PRJEB": r"\bPRJEB\d+\b",
    "PRJDB": r"\bPRJDB\d+\b",

    # SRA / ENA / DRA studies
    "SRP": r"\bSRP\d+\b",
    "ERP": r"\bERP\d+\b",
    "DRP": r"\bDRP\d+\b",

    # Runs
    "SRR": r"\bSRR\d+\b",
    "ERR": r"\bERR\d+\b",
    "DRR": r"\bDRR\d+\b",

    # Experiments
    "SRX": r"\bSRX\d+\b",
    "ERX": r"\bERX\d+\b",
    "DRX": r"\bDRX\d+\b",

    # Samples
    "SRS": r"\bSRS\d+\b",
    "ERS": r"\bERS\d+\b",
    "DRS": r"\bDRS\d+\b",

    # BioSample
    "SAMN": r"\bSAMN\d+\b",
    "SAMEA": r"\bSAMEA\d+\b",
    "SAMD": r"\bSAMD\d+\b",

    # GEO (transcriptomics) -- Series, DataSet, Sample, Platform
    "GSE": r"\bGSE\d+\b",
    "GDS": r"\bGDS\d+\b",
    "GSM": r"\bGSM\d+\b",
    "GPL": r"\bGPL\d+\b",

    # ProteomeXchange (proteomics)
    "PXD": r"\bPXD\d+\b",

    # Metabolomics Workbench (metabolomics)
    # NOTE: study IDs are consistently ST + 6 digits (e.g. ST000017).
    # The 6-digit requirement is deliberate -- a loose \bST\d+\b would
    # false-positive on unrelated "ST" abbreviations in running text.
    # Verify against a few known real accessions before trusting this
    # at scale, per the Gateway's own CURATE principle.
    "MW_ST": r"\bST\d{6}\b",

    # MetaboLights (metabolomics)
    "MTBLS": r"\bMTBLS\d+\b",

    # NCBI genome assemblies (isolate genomes are often assemblies without SRA reads)
    "ASSEMBLY": r"\bGC[AF]_\d{9}(?:\.\d+)?\b",
}


def find_accessions(text):
    results = {}

    for accession_type, pattern in ACCESSION_PATTERNS.items():
        matches = re.findall(
            pattern,
            text,
            flags=re.IGNORECASE
        )

        matches = sorted(
            set(match.upper() for match in matches)
        )

        results[accession_type] = matches

    return results


import time

EPMC_URL = "https://www.ebi.ac.uk/europepmc/annotations_api/annotationsByArticleIds"
EPMC_BATCH = 8   # 4 and 8 articles per request worked live (22 Oct 2026); 50 gave HTTP 400

# Europe PMC subTypes worth showing a curator. Everything else it returns (DOI, PDBe, Pfam,
# UniProt, InterPro ...) is not a data repository we search and is dropped. Compared in lower
# case without spaces, so "Metabolomics Workbench" and "MetabolomicsWorkbench" both match.
EPMC_KEEP = {"ena", "sra", "bioproject", "biosample", "gca", "refseq", "geo", "arrayexpress",
             "pride", "proteomexchange", "metabolights", "metabolomicsworkbench"}


def _short_section(section):
    """'Methods (http://purl.org/orb/Methods)' -> 'Methods'."""
    return (section or "(no section)").split(" (")[0].strip() or "(no section)"


def fetch_europepmc(pmids):
    """Text-mined accessions from the FULL TEXT of each paper, via Europe PMC.

    Returns (found, ok): found = {pmid: {(subtype, accession): set(sections)}} for papers Europe PMC
    holds full-text annotations for, and ok = False if any request failed (the caller then says so
    instead of pretending those papers have no accessions). Never raises."""
    try:
        import requests
    except ImportError:
        return {}, False
    found, ok = {}, True
    pmids = list(pmids)
    for start in range(0, len(pmids), EPMC_BATCH):
        chunk = pmids[start:start + EPMC_BATCH]
        params = {"articleIds": ",".join(f"MED:{p}" for p in chunk),
                  "type": "Accession Numbers", "format": "JSON"}
        data = None
        for attempt in range(3):
            try:
                resp = requests.get(EPMC_URL, params=params, timeout=30)
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception:
                time.sleep(1 + attempt)
        if data is None:
            ok = False
            continue
        for article in data if isinstance(data, list) else []:
            pmid = str(article.get("extId", ""))
            hits = found.setdefault(pmid, {})
            for ann in article.get("annotations", []) or []:
                sub = str(ann.get("subType") or "")
                if sub.lower().replace(" ", "") not in EPMC_KEEP:
                    continue
                tags = ann.get("tags") or [{}]
                accession = str(ann.get("exact") or tags[0].get("name") or "").strip()
                if accession:
                    hits.setdefault((sub, accession), set()).add(_short_section(ann.get("section")))
    return found, ok


# Europe PMC labels every nucleotide record "ENA": a read set, a whole genome, a single gene.
# Split them by what the accession looks like, because they mean very different things to a curator.
READS_RE = re.compile(r"^(?:[SED]R[RXSP]|SRA)\d+$", re.I)               # runs, experiments, studies, SRA submissions
GENOME_RE = re.compile(r"^(?:C[PM]|AP|AE|AL|CU|LR|LT|NC_|NZ_)\d*|^[A-Z]{4,6}\d{8,}$", re.I)  # complete genomes, RefSeq, WGS sets
DATASET_TYPES = {"sra", "bioproject", "biosample", "geo", "arrayexpress", "pride",
                 "proteomexchange", "metabolights", "metabolomicsworkbench"}


def accession_class(sub, acc):
    """'datasets' (reads and project/series records), 'genomes' (assemblies, whole genomes) or
    'sequences' (single genes, proteins and other records). A guide for sorting, not a verdict."""
    key = sub.lower().replace(" ", "")
    if key in DATASET_TYPES or READS_RE.match(acc):
        return "datasets"
    if key in ("gca", "refseq") or GENOME_RE.match(acc):
        return "genomes"
    return "sequences"


def describe_epmc(hits, wanted=None):
    """{(sub, acc): {sections}} -> 'GEO:GSE69872 [Methods]; ...'. wanted = one class, or None for all."""
    return "; ".join(f"{sub}:{acc} [{', '.join(sorted(secs))}]"
                     for (sub, acc), secs in sorted(hits.items())
                     if wanted is None or accession_class(sub, acc) == wanted)


def own_data_text(hits):
    """Accessions in References are usually papers the authors cite, not their own data, so they
    are not copied into the typed columns (PRJNA, GSE, ...). They stay visible in epmc_accessions."""
    return " ".join(acc for (sub, acc), secs in hits.items() if secs - {"References"})


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        required=True,
        help="Unique PubMed TSV"
    )

    parser.add_argument(
        "--output",
        required=True,
        help="Output TSV for accession extraction"
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace the output even if it already holds your curator_decision entries"
    )
    parser.add_argument(
        "--no-fulltext",
        action="store_true",
        help="Skip the Europe PMC full-text lookup (title/abstract matching only)"
    )

    args = parser.parse_args()

    input_path = Path(args.input).expanduser()
    output_path = Path(args.output).expanduser()

    if not input_path.exists():
        raise SystemExit(
            f"ERROR: Input file not found: {input_path}"
        )

    # Do not silently destroy a review: if the output already holds decisions, stop.
    if output_path.exists() and not args.force:
        try:
            csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
            with output_path.open("r", encoding="utf-8-sig", newline="") as old_handle:
                old_rows = list(csv.DictReader(old_handle, delimiter="\t"))
            decided = sum(1 for r in old_rows if (r.get("curator_decision") or "").strip())
        except Exception:
            decided = 0
        if decided:
            raise SystemExit(
                f"STOPPED: {output_path} already holds {decided} of your curator_decision entries, "
                "and running this step again would erase them.\n"
                "Nothing was changed. This step only needs to run once. To start again, rename or move "
                "that file first (or run the script directly with --force)."
            )

    # utf-8-sig: a table saved from Excel/LibreOffice starts with a hidden BOM that would
    # otherwise turn the first column name into '\ufeffpmid'. Long abstracts need a bigger field limit.
    csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
    with input_path.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as handle:

        reader = csv.DictReader(
            handle,
            delimiter="\t"
        )
        if "pmid" not in (reader.fieldnames or []):
            raise SystemExit(
                f"ERROR: {input_path} has no 'pmid' column (found: "
                f"{', '.join(reader.fieldnames or []) or 'none'}).\n"
                "This should be the unique PubMed table written by pubmed-search."
            )

        records = list(reader)

    if not records:
        raise SystemExit(
            f"ERROR: {input_path} has a header but no papers. Did the PubMed search find "
            "nothing? Check pubmed_query_status.tsv next to it."
        )

    epmc, epmc_ok = {}, True
    if not args.no_fulltext:
        unique_pmids = []
        for record in records:
            pmid = (record.get("pmid") or "").strip()
            if pmid and pmid not in unique_pmids:
                unique_pmids.append(pmid)
        print(f"Asking Europe PMC for full-text accessions ({len(unique_pmids)} papers, "
              f"batches of {EPMC_BATCH}) ...")
        epmc, epmc_ok = fetch_europepmc(unique_pmids)

    output_rows = []
    seen_pmids = set()

    for record in records:

        pmid = (record.get("pmid") or "").strip()
        if not pmid or pmid in seen_pmids:
            continue
        seen_pmids.add(pmid)
        doi = record.get("doi", "")
        year = record.get("year", "")
        epub_year = record.get("epub_year", "")
        title = record.get("title") or ""
        abstract = record.get("abstract") or ""
        query_ids = record.get("query_ids", "")

        # First-pass PubMed metadata search.
        # This looks ONLY at title + abstract. A paper can genuinely have
        # deposited data in one of these repositories and still show no
        # match here, if the accession is only cited in the methods
        # section or supplementary material -- which is common. This is
        # a fast first-pass filter, not a completeness guarantee.
        searchable_text = " ".join(
            [
                title,
                abstract,
            ]
        )

        found = find_accessions(
            searchable_text
        )

        # Full text (Europe PMC). Methods / Data Availability accessions are merged into the typed
        # columns; References-only ones are shown in epmc_accessions but not merged.
        hits = epmc.get(pmid, {})
        if hits:
            for kind, values in find_accessions(own_data_text(hits)).items():
                found[kind] = sorted(set(found[kind]) | set(values))
        if args.no_fulltext:
            epmc_status = "EPMC_NOT_USED"
        elif hits:
            epmc_status = "EPMC_ACCESSIONS_FOUND"
        elif pmid in epmc:
            epmc_status = "EPMC_FULLTEXT_NO_REPOSITORY_ACCESSIONS"
        elif not epmc_ok:
            epmc_status = "EPMC_UNAVAILABLE_TRY_AGAIN"
        else:
            epmc_status = "EPMC_NO_FULLTEXT_ANNOTATIONS"

        all_accessions = []

        for values in found.values():
            all_accessions.extend(values)

        all_accessions = sorted(
            set(all_accessions)
        )

        # Status language is deliberately NOT phrased as a verdict.
        # "ACCESSION_FOUND" can still mean the accession belongs to a
        # different, merely-cited study -- not necessarily this paper's
        # own data. "NO_ACCESSION_IN_ABSTRACT" is written to say exactly
        # what was checked (title/abstract text only), not "no data
        # exists" -- so a reader can't mistake it for a completed search.
        abstract_found = find_accessions(searchable_text)
        in_abstract = any(abstract_found.values())
        if in_abstract:
            status = "ACCESSION_FOUND_IN_ABSTRACT_TEXT"
        elif all_accessions:
            status = "ACCESSION_FOUND_IN_FULL_TEXT_ONLY"
        else:
            status = "NO_ACCESSION_IN_ABSTRACT_TEXT"

        output_row = {
            "pmid": pmid,
            "doi": doi,
            "year": year,
            "epub_year": epub_year,
            "query_ids": query_ids,
            "title": title,
            "PRJNA": ";".join(found["PRJNA"]),
            "PRJEB": ";".join(found["PRJEB"]),
            "PRJDB": ";".join(found["PRJDB"]),
            "SRP": ";".join(found["SRP"]),
            "ERP": ";".join(found["ERP"]),
            "DRP": ";".join(found["DRP"]),
            "SRR": ";".join(found["SRR"]),
            "ERR": ";".join(found["ERR"]),
            "DRR": ";".join(found["DRR"]),
            "SRX": ";".join(found["SRX"]),
            "ERX": ";".join(found["ERX"]),
            "DRX": ";".join(found["DRX"]),
            "SRS": ";".join(found["SRS"]),
            "ERS": ";".join(found["ERS"]),
            "DRS": ";".join(found["DRS"]),
            "SAMN": ";".join(found["SAMN"]),
            "SAMEA": ";".join(found["SAMEA"]),
            "SAMD": ";".join(found["SAMD"]),
            "GSE": ";".join(found["GSE"]),
            "GDS": ";".join(found["GDS"]),
            "GSM": ";".join(found["GSM"]),
            "GPL": ";".join(found["GPL"]),
            "PXD": ";".join(found["PXD"]),
            "MW_ST": ";".join(found["MW_ST"]),
            "MTBLS": ";".join(found["MTBLS"]),
            "ASSEMBLY": ";".join(found["ASSEMBLY"]),
            "all_accessions": ";".join(
                all_accessions
            ),
            "status": status,
            "epmc_datasets": describe_epmc(hits, "datasets"),
            "epmc_genomes": describe_epmc(hits, "genomes"),
            "epmc_sequences": describe_epmc(hits, "sequences"),
            "epmc_status": epmc_status,
            # Reads the paper's FULL TEXT (PubMed Central), unlike this script.
            "doi_hint": f"pysradb doi-to-identifiers {doi}" if doi else "",
            # Deliberately blank. This mirrors the Gateway's own
            # user_selection.approved_studies pattern: nothing here is
            # treated as reviewed until a human writes something in this
            # column. export_pubmed_zotero.py checks for this column and
            # will not silently export a row that's still blank here.
            #
            # Suggested values (free text -- use whatever fits, this
            # column is not validated against a fixed list on purpose):
            #   "approved"            - accession(s) confirmed relevant
            #   "rejected"            - accession(s) belong to a
            #                           different/unrelated study
            #   "approved_no_data"    - checked, genuinely no relevant
            #                           deposited data for this paper
            #   "needs_full_text"     - abstract inconclusive, methods
            #                           section needs checking
            "curator_decision": "",
        }

        output_rows.append(
            output_row
        )

    fields = [
        "pmid",
        "doi",
        "year",
        "query_ids",
        "title",
        "PRJNA",
        "PRJEB",
        "PRJDB",
        "SRP",
        "ERP",
        "DRP",
        "SRR",
        "ERR",
        "DRR",
        "SRX",
        "ERX",
        "DRX",
        "SRS",
        "ERS",
        "DRS",
        "SAMN",
        "SAMEA",
        "SAMD",
        "GSE",
        "GDS",
        "GSM",
        "GPL",
        "PXD",
        "MW_ST",
        "MTBLS",
        "ASSEMBLY",
        "all_accessions",
        "status",
        "epmc_datasets",
        "epmc_genomes",
        "epmc_sequences",
        "epmc_status",
        "doi_hint",
        "curator_decision",
        "epub_year",
    ]

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with output_path.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as handle:

        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
            delimiter="\t"
        )

        writer.writeheader()
        writer.writerows(
            output_rows
        )

    found_count = sum(
        1
        for row in output_rows
        if row["status"] == "ACCESSION_FOUND_IN_ABSTRACT_TEXT"
    )
    fulltext_only = sum(1 for row in output_rows if row["status"] == "ACCESSION_FOUND_IN_FULL_TEXT_ONLY")
    epmc_any = sum(1 for row in output_rows if row["epmc_datasets"] or row["epmc_genomes"] or row["epmc_sequences"])
    epmc_data = sum(1 for row in output_rows if row["epmc_datasets"])
    epmc_genomes = sum(1 for row in output_rows if row["epmc_genomes"])

    missing_count = (
        len(output_rows) - found_count - fulltext_only
    )

    print()
    print("PUBMED ACCESSION EXTRACTION COMPLETE (first pass only)")
    print(
        f"Publications examined         : {len(output_rows)}"
    )
    print(
        f"Accession pattern found       : {found_count}"
    )
    print(
        f"Found only in full text       : {fulltext_only}   (Europe PMC)"
    )
    print(
        f"No accession pattern found    : {missing_count}"
    )
    print(
        f"Papers with Europe PMC hits   : {epmc_any}   (section shown in [ ])"
    )
    print(
        f"   with datasets (reads, projects, GEO, PRIDE) : {epmc_data}   column epmc_datasets"
    )
    print(
        f"   with genomes (assemblies, whole genomes)    : {epmc_genomes}   column epmc_genomes"
    )
    print("   single genes / proteins are in epmc_sequences (least useful for finding data)")
    print(
        f"Output                        : {output_path}"
    )
    if not args.no_fulltext and not epmc_ok:
        print()
        print("WARNING: Europe PMC could not be reached for some papers (epmc_status")
        print("EPMC_UNAVAILABLE_TRY_AGAIN). Re-run later; those rows were checked on title/abstract only.")
    print()
    print("=" * 78)
    print("THIS IS A TEXT-MATCHING FILTER, NOT A COMPLETED SEARCH.")
    print("=" * 78)
    print(f"- {found_count} row(s) matched an accession pattern in the title/abstract.")
    print("  That does not confirm the accession belongs to THIS paper's own")
    print("  data -- it may be a study the authors merely cite. Check it.")
    print(f"- {missing_count} row(s) have no accession anywhere (neither in the abstract nor in the Europe PMC full text).")
    print("  (Papers in 'Found only in full text' had nothing in the title/abstract either. The 'Europe PMC hits'")
    print("  count includes hits for single genes or proteins, so it is not a sum of the lines above.)")
    print("  That does NOT mean no data exists: Europe PMC only covers papers with open full text")
    print("  and cannot see supplementary files, so check these too.")
    print("- An accession in [Methods] or [Data Availability] is likely the paper's own data; one in")
    print("  [Introduction], [Discussion] or [References] is likely a cited record. Repositories")
    print("  confirmed live: ENA, BioProject, assemblies, GEO, PRIDE. MetaboLights and Metabolomics")
    print("  Workbench: no paper we tried has quoted one, so check the text yourself if you expect one.")
    print()
    print("Every row in the output has a blank 'curator_decision' column.")
    print("A row is not considered reviewed until that column is filled in.")
    print("export_pubmed_zotero.py will not silently export blank rows.")
    print("=" * 78)


if __name__ == "__main__":
    main()
