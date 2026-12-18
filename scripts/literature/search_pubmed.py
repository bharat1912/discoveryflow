#!/usr/bin/env python3
import argparse

import csv
import os
import time
from pathlib import Path

import yaml
from Bio import Entrez


#CONFIG = Path("config/pubmed/test_tattapani_pubmed.yaml")


def clean_text(value):
    if value is None:
        return ""
    return " ".join(str(value).split())


def extract_doi(record):
    try:
        for article_id in record["PubmedData"]["ArticleIdList"]:
            if article_id.attributes.get("IdType") == "doi":
                return str(article_id)
    except Exception:
        pass
    return ""


def extract_epub_year(article):
    """Year of the online (electronic) date, when PubMed has one. PubMed's date filter matches either the
    online date or the print-issue date, so a paper put online in late 2020 and printed in 2021 can appear
    in a 2015-2020 search while the 'year' column (the print year) says 2021."""
    try:
        dates = article.get("ArticleDate", [])
        if dates:
            return str(dates[0].get("Year", ""))
    except Exception:
        pass
    return ""


def extract_year(article):
    try:
        pubdate = article["Journal"]["JournalIssue"]["PubDate"]

        if "Year" in pubdate:
            return str(pubdate["Year"])

        if "MedlineDate" in pubdate:
            text = str(pubdate["MedlineDate"])
            return text[:4]

    except Exception:
        pass

    return ""


def extract_authors(article):
    authors = []

    try:
        for author in article.get("AuthorList", []):

            if "CollectiveName" in author:
                authors.append(
                    clean_text(author["CollectiveName"])
                )
                continue

            last = clean_text(
                author.get("LastName", "")
            )

            initials = clean_text(
                author.get("Initials", "")
            )

            name = " ".join(
                part for part in [last, initials]
                if part
            )

            if name:
                authors.append(name)

    except Exception:
        pass

    return "; ".join(authors)


def extract_abstract(article):
    try:
        abstract_parts = article.get(
            "Abstract", {}
        ).get(
            "AbstractText", []
        )

        parts = []

        for part in abstract_parts:

            text = clean_text(part)

            label = ""

            try:
                label = part.attributes.get(
                    "Label", ""
                )
            except Exception:
                pass

            if label:
                parts.append(
                    f"{label}: {text}"
                )
            else:
                parts.append(text)

        return " ".join(parts)

    except Exception:
        return ""


FETCH_BATCH = 200   # records per efetch request


def with_retry(call, what):
    """NCBI refuses bursts (HTTP 429) and drops connections now and then: pause and try again."""
    for attempt in (1, 2, 3):
        try:
            return call()
        except Exception as exc:
            if attempt == 3:
                raise SystemExit(f"ERROR: NCBI request failed after 3 tries ({what}): {exc}\n"
                                 "Try again later; nothing partial was written.")
            time.sleep(2 * attempt)


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        required=True,
        help="Path to PubMed search YAML configuration"
    )
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()

    email = os.environ.get(
        "NCBI_EMAIL", ""
    ).strip()

    if not email:
        raise SystemExit(
            "ERROR: NCBI_EMAIL is not set."
        )

    Entrez.email = email
    Entrez.tool = "discoveryflow_pubmed"

    api_key = os.environ.get(
        "NCBI_API_KEY", ""
    ).strip()

    if api_key:
        Entrez.api_key = api_key

    if not config_path.exists():
        raise SystemExit(
            f"ERROR: Config file not found: {config_path}"
        )

    with config_path.open(
        "r",
        encoding="utf-8"
    ) as handle:
        config = yaml.safe_load(handle)

    if not isinstance(config, dict) or "pubmed" not in config:
        raise SystemExit(f"ERROR: {config_path} has no 'pubmed:' section. This should be the "
                         "pubmed_search.yaml written by the wizard.")
    pubmed = config["pubmed"]

    queries = pubmed.get("queries") or []
    if not queries:
        raise SystemExit("ERROR: pubmed.queries is empty, so there is nothing to search.")
    for item in queries:
        if "id" not in item or not str(item.get("text", "")).strip():
            raise SystemExit(f"ERROR: every PubMed query needs an id and a text: {item}")
    if "output" not in pubmed or not all(k in pubmed["output"] for k in ("raw_tsv", "unique_tsv")):
        raise SystemExit("ERROR: pubmed.output needs raw_tsv and unique_tsv (the wizard writes both).")

    max_results = int(
        pubmed.get(
            "common_filters", {}
        ).get(
            "max_results", 50
        )
    )

    filters = pubmed.get("common_filters") or {}
    if max_results < 1 or max_results > 10000:
        raise SystemExit("ERROR: common_filters.max_results must be from 1 to 10000 (PubMed's limit per search).")
    # Optional publication years (common_filters.year_from / year_to). Leaving both out searches all years.
    year_from, year_to = filters.get("year_from"), filters.get("year_to")
    date_args = {}
    if year_from or year_to:
        try:
            lo = int(year_from) if year_from else 1800
            hi = int(year_to) if year_to else 3000
        except (TypeError, ValueError):
            raise SystemExit("ERROR: year_from and year_to must be four-digit years such as 2010.")
        if lo > hi:
            raise SystemExit(f"ERROR: year_from ({lo}) is after year_to ({hi}).")
        date_args = {"datetype": "pdat", "mindate": str(lo), "maxdate": str(hi)}
        print(f"Publication years: {year_from or 'any'} to {year_to or 'any'}")
        print("  (PubMed's date filter matches a paper's online date or its print date. The 'year' column is the print year,")
        print("   so a paper put online in late 2020 can show 2021. The 'epub_year' column gives the online year, and it is empty when PubMed has no online date.\n   A paper is in range if either its print year or its online year is.)")

    output_cfg = pubmed["output"]

    raw_output = Path(
        output_cfg["raw_tsv"]
    )

    unique_output = Path(
        output_cfg["unique_tsv"]
    )

    raw_output.parent.mkdir(parents=True, exist_ok=True)
    unique_output.parent.mkdir(parents=True, exist_ok=True)

    rows = []
    status_rows = []
    pause = 0.12 if api_key else 0.4

    for item in queries:

        query_id = item["id"]
        query = item["text"]
        # A search may carry its own maximum (max_results under that query); the others keep the common one.
        try:
            q_max = int(item.get("max_results", max_results))
        except (TypeError, ValueError):
            raise SystemExit(f"ERROR: max_results for {query_id} must be a whole number.")
        if q_max < 1 or q_max > 10000:
            raise SystemExit(f"ERROR: max_results for {query_id} must be from 1 to 10000 (PubMed's limit per search).")

        print(
            f"Searching {query_id}: {query}"
        )

        def _search():
            handle = Entrez.esearch(
                db="pubmed",
                term=query,
                retmax=q_max,
                **date_args
            )
            result = Entrez.read(handle)
            handle.close()
            return result

        search_record = with_retry(_search, f"search {query_id}")
        time.sleep(pause)

        pmids = search_record["IdList"]

        total = search_record.get("Count", "")
        print(
            (f"  Fetched {len(pmids)} of the {int(total):,} papers PubMed found" if str(total).isdigit() and int(total) > len(pmids)
             else f"  PubMed records found: {len(pmids)}")
        )
        if str(total).isdigit() and int(total) > len(pmids):
            print(f"  NOTE: {int(total) - len(pmids):,} more match this search. To collect more, raise max_results (add it under this search to change only this one; PubMed allows up to 10,000).")
            print("  PubMed lists the newest papers first, so a capped search holds the most recent papers, not a sample of all years.")
        status_rows.append({
            "query_id": query_id,
            "query_text": query,
            "pubmed_total": search_record.get("Count", ""),
            "records_fetched": len(pmids),
            "status": "FOUND" if pmids else "ZERO_RESULTS",
        })

        if not pmids:
            continue

        articles = []
        for start in range(0, len(pmids), FETCH_BATCH):
            batch = pmids[start:start + FETCH_BATCH]

            def _fetch():
                handle = Entrez.efetch(
                    db="pubmed",
                    id=",".join(batch),
                    retmode="xml"
                )
                result = Entrez.read(handle)
                handle.close()
                return result

            articles.extend(with_retry(_fetch, f"fetch {query_id}")["PubmedArticle"])
            time.sleep(pause)

        for record in articles:

            citation = record["MedlineCitation"]
            article = citation["Article"]

            pmid = str(
                citation["PMID"]
            )

            title = clean_text(
                article.get(
                    "ArticleTitle", ""
                )
            )

            journal = clean_text(
                article.get(
                    "Journal", {}
                ).get(
                    "Title", ""
                )
            )

            doi = extract_doi(record)

            year = extract_year(article)
            epub_year = extract_epub_year(article)

            authors = extract_authors(
                article
            )

            abstract = extract_abstract(
                article
            )

            rows.append(
                {
                    "query_id": query_id,
                    "query_text": query,
                    "pmid": pmid,
                    "doi": doi,
                    "year": year,
                    "epub_year": epub_year,
                    "journal": journal,
                    "authors": authors,
                    "title": title,
                    "abstract": abstract,
                }
            )

    raw_fields = [
        "query_id",
        "query_text",
        "pmid",
        "doi",
        "year",
        "epub_year",
        "journal",
        "authors",
        "title",
        "abstract",
    ]

    with raw_output.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as handle:

        writer = csv.DictWriter(
            handle,
            fieldnames=raw_fields,
            delimiter="\t"
        )

        writer.writeheader()
        writer.writerows(rows)

    unique = {}

    for row in rows:

        pmid = row["pmid"]

        if pmid not in unique:

            unique[pmid] = {
                "pmid": pmid,
                "doi": row["doi"],
                "year": row["year"],
                "epub_year": row["epub_year"],
                "query_ids": [],
                "journal": row["journal"],
                "authors": row["authors"],
                "title": row["title"],
                "abstract": row["abstract"],
            }

        unique[pmid]["query_ids"].append(
            row["query_id"]
        )

    unique_fields = [
        "pmid",
        "doi",
        "year",
        "epub_year",
        "query_ids",
        "journal",
        "authors",
        "title",
        "abstract",
    ]

    with unique_output.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as handle:

        writer = csv.DictWriter(
            handle,
            fieldnames=unique_fields,
            delimiter="\t"
        )

        writer.writeheader()

        for record in unique.values():

            record["query_ids"] = ";".join(
                sorted(
                    set(
                        record["query_ids"]
                    )
                )
            )

            writer.writerow(record)

    status_path = unique_output.parent / "pubmed_query_status.tsv"
    with status_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["query_id", "query_text", "pubmed_total", "records_fetched", "status"],
            delimiter="\t"
        )
        writer.writeheader()
        writer.writerows(status_rows)

    print()
    print("PUBMED SEARCH COMPLETE")
    print(
        f"Query-result rows : {len(rows)}"
    )
    print(
        f"Unique PMIDs      : {len(unique)}"
    )
    print(
        f"Raw output        : {raw_output}"
    )
    print(
        f"Unique output     : {unique_output}"
    )
    print(
        f"Query status      : {status_path}"
    )
    zero = [r["query_id"] for r in status_rows if r["status"] == "ZERO_RESULTS"]
    if zero:
        print(f"WARNING: no PubMed records for: {', '.join(zero)}")
    if not rows:
        print("WARNING: nothing was found, so the tables hold only a header. Check the query "
              "texts (PubMed syntax) before the next step.")


if __name__ == "__main__":
    main()
