#!/usr/bin/env python3
"""
profile_terms.py  (discoveryflow)

Ask NCBI which key words depositors actually use, before they go into a plan or the vocabulary file.
Two commands. Both only READ from NCBI (nothing is written there, nothing is downloaded).

1. count   How many records does each word match, in each database?
   pixi run -e env-both python scripts/profile_terms.py count --term "plastisphere" --term "microplastic" \
       --and Australia --known 'PRJNA1044461[BioProject]'
   pixi run -e env-both python scripts/profile_terms.py count --vocabulary T1 "Plastisphere" --out plastisphere_terms.tsv
   Databases: SRA, GEO (gds), BioSample, BioProject, PubMed.
   --and WORD      also count (word AND WORD) in SRA: the size of the pair
   --known EXPR    also count (word AND EXPR) in SRA: how many of your known records it reaches
                   (EXPR is Entrez text, e.g. 'PRJNA1044461[BioProject]' or 'SRX1122679[Accession]')
   --sra-filter F  also count the SRA words with a filter, e.g. 'METAGENOMIC[Source] AND WGS[Strategy]'

2. harvest   Which words do the records themselves use?
   pixi run -e env-both python scripts/profile_terms.py harvest --seed '"bore well"' --max 200
   Takes the first N BioSample records matching a seed and tallies the values depositors typed for
   isolation_source, env_broad_scale, env_local_scale, env_medium and the title, and the commonest words
   in them. This is how "bore well register number" shows up as a word to search.

Suggestions are never added to the vocabulary automatically. Read the table, then edit
scripts/environment_search_vocabulary.yaml yourself.
Needs NCBI_EMAIL (export NCBI_EMAIL=you@example.org). About 3 requests a second are allowed without a key.
"""
import argparse
import csv
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

import yaml

DBS = ["sra", "gds", "biosample", "bioproject", "pubmed"]
BROAD = 100000
ENV_FIELDS = ("isolation_source", "env_broad_scale", "env_local_scale", "env_medium", "env_biome",
              "env_feature", "env_material", "sample_type")
STOP = set("""this that with from have were been into than then them they their there these those which where when what
while also such only more most some other over under between within about after before during using used based study
sample samples source water sequence sequencing metagenome metagenomic metagenomes data from not and the for are was can
may our its has had any all one two new type isolate strain culture bacterial bacteria missing applicable collected""".split())
VOCAB = Path(__file__).resolve().parent / "environment_search_vocabulary.yaml"
SLEEP = 0.4


def quote_term(term):
    """Multi-word plain text becomes an exact phrase; text with quotes, brackets or AND/OR is kept."""
    term = term.strip()
    if " " in term and not re.search(r'["()\[\]]|\bAND\b|\bOR\b|\bNOT\b', term):
        return f'"{term}"'
    return term


# ---------------------------------------------------------------- NCBI calls (kept small so tests can replace them)
def _entrez(email):
    try:
        from Bio import Entrez
    except ImportError:
        raise SystemExit("ERROR: Biopython is not installed here (use: pixi run -e env-both ...).")
    Entrez.email, Entrez.tool = email, "discoveryflow_profile_terms"
    key = os.environ.get("NCBI_API_KEY", "").strip()
    if key:
        Entrez.api_key = key
    return Entrez


def _retry(call, what):
    for attempt in (1, 2, 3):
        try:
            return call()
        except Exception as exc:
            if attempt == 3:
                raise SystemExit(f"ERROR: NCBI request failed after 3 tries ({what}): {exc}")
            time.sleep(2 * attempt)


def esearch_count(db, term):
    Entrez = _entrez(EMAIL)

    def call():
        handle = Entrez.esearch(db=db, term=term, retmax=0)
        result = Entrez.read(handle)
        handle.close()
        TRANSLATIONS[(db, term)] = str(result.get("QueryTranslation", ""))
        return int(result["Count"])
    count = _retry(call, f"{db}: {term}")
    time.sleep(SLEEP)
    return count


def esearch_ids(db, term, retmax):
    Entrez = _entrez(EMAIL)

    def call():
        handle = Entrez.esearch(db=db, term=term, retmax=retmax)
        result = Entrez.read(handle)
        handle.close()
        return result["IdList"], int(result["Count"])
    ids = _retry(call, f"{db}: {term}")
    time.sleep(SLEEP)
    return ids


def efetch_biosample_xml(ids):
    Entrez = _entrez(EMAIL)

    def call():
        handle = Entrez.efetch(db="biosample", id=",".join(ids), retmode="xml")
        text = handle.read()
        handle.close()
        return text if isinstance(text, str) else text.decode("utf-8", "replace")
    text = _retry(call, "biosample fetch")
    time.sleep(SLEEP)
    return text


EMAIL = ""
TRANSLATIONS = {}   # (database, query) -> what NCBI actually searched


# ---------------------------------------------------------------- count
def terms_from_args(args):
    terms = list(args.term or [])
    if args.terms_file:
        terms += [l.strip() for l in Path(args.terms_file).read_text(encoding="utf-8").splitlines()
                  if l.strip() and not l.startswith("#")]
    if args.vocabulary:
        tier, sub = args.vocabulary
        data = yaml.safe_load(VOCAB.read_text(encoding="utf-8")) or {}
        entry = ((data.get("environments") or {}).get(tier.upper()) or {}).get(sub)
        if entry is None:
            known = ", ".join(((data.get("environments") or {}).get(tier.upper()) or {}).keys()) or "none"
            raise SystemExit(f"ERROR: no '{sub}' under {tier} in {VOCAB.name}. Known: {known}")
        terms += entry.get("suggested_terms", [])
    seen, out = set(), []
    for t in terms:
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    if not out:
        raise SystemExit("ERROR: give --term, --terms-file or --vocabulary TIER 'Sub-environment'.")
    return out


# A word is useful if it reaches at least one database, not all of them: SRA for data, BioSample and
# BioProject for the sample description, PubMed for the paper track, GEO (gds) for expression sets.
SERVES_MIN = {"sra": 50, "biosample": 50, "bioproject": 10, "pubmed": 20, "gds": 5}
NOISY_ABOVE = {"gds": 5000, "pubmed": 100000}   # counts this large are usually a word NCBI has expanded


def serves_for(row):
    """Return (databases the word reaches, warnings). row values may be '' when a database was not asked."""
    def num(key):
        value = row.get(key, "")
        return int(value) if str(value).strip() not in ("", "-1") else None
    reach, warn = [], []
    for db in ("sra", "biosample", "bioproject", "pubmed", "gds"):
        n = num(db)
        if n is None or n < SERVES_MIN[db]:
            continue
        if n > NOISY_ABOVE.get(db, 10**12):
            warn.append(f"{db} count looks inflated (check *_searched_as)")
        else:
            reach.append(db)
    words = num("sra_words")
    if "sra" not in reach and words is not None and SERVES_MIN["sra"] <= words:
        reach.append("sra via separate words")
    sra = num("sra")
    if sra is not None and sra > BROAD:
        warn.append("very broad: pair it with a second word")
    return reach, warn


def note_for(row):
    if all(row[db] in (0, -1) for db in DBS) and not row.get("sra_words"):
        return "NOT FOUND ANYWHERE: respell or drop"
    reach, warn = serves_for(row)
    text = ("serves: " + ", ".join(reach)) if reach else "reaches no database in a useful number"
    return "; ".join([text, *warn])


def cmd_count(args):
    terms = terms_from_args(args)
    dbs = [d for d in (args.dbs.split(",") if args.dbs else DBS)]
    bad = [d for d in dbs if d not in DBS]
    if bad:
        raise SystemExit(f"ERROR: unknown database {', '.join(bad)}. Choose from {', '.join(DBS)}.")
    rows = []
    for term in terms:
        q = quote_term(term)
        row = {"term": term, "query": q}
        for db in DBS:
            row[db] = esearch_count(db, q) if db in dbs else ""
        # A multi-word term is searched as an exact phrase above. sra_words ANDs the separate words
        # (marine AND sediment), which finds records that use the words apart (see the GAB lesson).
        # A phrase count of 0 with sra_words > 0 means: nobody writes the exact phrase, but the idea exists.
        if "sra" in dbs and q.startswith('"') and q.endswith('"'):
            row["sra_words"] = esearch_count("sra", " AND ".join(term.split()))
        elif "sra" in dbs:
            row["sra_words"] = ""
        if args.sra_filter:
            row["sra_filtered"] = esearch_count("sra", f"({q}) AND ({args.sra_filter})")
        if args.and_word:
            row["sra_and"] = esearch_count("sra", f"({q}) AND {quote_term(args.and_word)}")
        if args.known:
            row["reach_known"] = esearch_count("sra", f"({q}) AND ({args.known})")
        # What NCBI really searched. A single common word is often expanded (MeSH, synonyms), which can
        # make a count far larger than the exact word deserves; compare these with the query.
        for db in ("gds", "pubmed"):
            if db in dbs:
                row[f"{db}_searched_as"] = TRANSLATIONS.get((db, q), "")
        row["note"] = note_for({**row, **{d: (row[d] if row[d] != "" else -1) for d in DBS}}) if "sra" in dbs else ""
        rows.append(row)
        print(f"  {term:40s} " + "  ".join(f"{d}={row[d]}" for d in dbs)
              + (f"  words={row['sra_words']}" if row.get("sra_words", "") != "" else "")
              + (f"  filtered={row['sra_filtered']}" if "sra_filtered" in row else "")
              + (f"  and={row['sra_and']}" if "sra_and" in row else "")
              + (f"  reach={row['reach_known']}" if "reach_known" in row else ""), flush=True)
    fields = ["term", "query", *DBS]
    for extra in ("sra_words", "sra_filtered", "sra_and", "reach_known"):
        if extra in rows[0]:
            fields.append(extra)
    fields += [f"{db}_searched_as" for db in ("gds", "pubmed") if db in dbs]
    fields.append("note")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nTable: {out}")
    print("Read it: 0 means nobody uses that word; a huge number means it needs a partner word.")
    print("Nothing was added to the vocabulary: edit environment_search_vocabulary.yaml yourself.")


# ---------------------------------------------------------------- harvest
def parse_biosamples(text):
    """BioSampleSet XML -> [{'acc', 'title', 'attrs': {name: value}}]"""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise SystemExit(f"ERROR: could not read the BioSample XML ({exc}). First 600 characters:\n{text[:600]}")
    records = []
    for sample in root.iter("BioSample"):
        title = sample.findtext("Description/Title") or ""
        attrs = {}
        for a in sample.iter("Attribute"):
            name = (a.get("harmonized_name") or a.get("attribute_name") or "").strip().lower()
            value = (a.text or "").strip()
            if name and value:
                attrs.setdefault(name, value)
        records.append({"acc": sample.get("accession", ""), "title": title.strip(), "attrs": attrs})
    return records


def words_of(texts, drop):
    """Words and two-word phrases; a phrase never spans two fields."""
    words, phrases = set(), set()
    for text in texts:
        tokens = [t for t in re.findall(r"[a-z][a-z\-]{3,}", text.lower()) if t not in STOP and t not in drop]
        words.update(tokens)
        phrases.update(f"{a} {b}" for a, b in zip(tokens, tokens[1:]))
    return words, phrases


def cmd_harvest(args):
    ids, total = esearch_ids("biosample", args.seed, args.max)
    if not ids:
        raise SystemExit(f"No BioSample records match {args.seed}. Try the count command on it first.")
    print(f"{total} BioSample records match; reading the first {len(ids)}.")
    records = []
    for start in range(0, len(ids), 100):
        records += parse_biosamples(efetch_biosample_xml(ids[start:start + 100]))
    if not records:
        raise SystemExit("ERROR: the fetched XML held no BioSample records (the format may have changed).")
    drop = set(re.findall(r"[a-z][a-z\-]{3,}", args.seed.lower()))
    values, uni, bi, example = Counter(), Counter(), Counter(), {}
    for rec in records:
        texts = [rec["title"]] + [rec["attrs"][f] for f in ENV_FIELDS if f in rec["attrs"]]
        for f in ENV_FIELDS:
            v = rec["attrs"].get(f, "").lower()
            if v and len(v) <= 80 and v not in ("missing", "not applicable", "not collected", "na", "n/a"):
                values[f"{f}: {v}"] += 1
                example.setdefault(("value", f"{f}: {v}"), rec["acc"])
        u, b = words_of(texts, drop)
        for w in u:
            uni[w] += 1
            example.setdefault(("word", w), rec["acc"])
        for w in b:
            bi[w] += 1
            example.setdefault(("phrase", w), rec["acc"])
    rows = []
    for kind, counter in (("value", values), ("phrase", bi), ("word", uni)):
        for text, n in counter.most_common(args.top):
            rows.append({"kind": kind, "text": text, "records": n, "example": example[(kind, text)]})
    slug = re.sub(r"[^A-Za-z0-9]+", "_", args.seed).strip("_")[:40] or "seed"
    out = Path(args.out or f"harvest_{slug}.tsv")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["kind", "text", "records", "example"], delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Records read: {len(records)}")
    for kind in ("value", "phrase", "word"):
        print(f"\nCommonest {kind}s:")
        for r in [r for r in rows if r["kind"] == kind][:10]:
            print(f"  {r['records']:>4}  {r['text']}   (e.g. {r['example']})")
    print(f"\nTable: {out}")
    print("These are what records say, from the first records only. Test a candidate with the count "
          "command before it goes into the vocabulary.")


# ---------------------------------------------------------------- main
def main(argv=None):
    global EMAIL
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("count", help="records per word per NCBI database")
    c.add_argument("--term", action="append", help="a word or phrase (repeatable)")
    c.add_argument("--terms-file", help="one word or phrase per line")
    c.add_argument("--vocabulary", nargs=2, metavar=("TIER", "SUB"), help="the suggested terms of a sub-environment, e.g. T1 Plastisphere")
    c.add_argument("--dbs", help=f"comma list from {','.join(DBS)} (default all)")
    c.add_argument("--and", dest="and_word", help="also count (word AND this) in SRA")
    c.add_argument("--known", help="Entrez text for records you know, e.g. 'PRJNA1044461[BioProject]'")
    c.add_argument("--sra-filter", help="also count the SRA words with this filter")
    c.add_argument("--out", default="term_profile.tsv")
    c.set_defaults(func=cmd_count)
    h = sub.add_parser("harvest", help="the words the records themselves use")
    h.add_argument("--seed", required=True, help="Entrez query for BioSample, e.g. '\"bore well\"'")
    h.add_argument("--max", type=int, default=200, help="records to read (default 200)")
    h.add_argument("--top", type=int, default=40, help="rows to keep per kind (default 40)")
    h.add_argument("--out")
    h.set_defaults(func=cmd_harvest)
    args = parser.parse_args(argv)
    EMAIL = os.environ.get("NCBI_EMAIL", "").strip()
    if not EMAIL:
        raise SystemExit("ERROR: NCBI_EMAIL is not set. Fix once: echo 'export NCBI_EMAIL=you@example.org' >> ~/.bashrc")
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
