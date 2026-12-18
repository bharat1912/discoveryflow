#!/usr/bin/env python3
# ============================================================
# scripts/check_search_words.py   (discoveryflow, revised wizard)
#
# Shows why exact words matter. For each phrase it counts PubMed papers and SRA records for
#   - the phrase as written (singular),
#   - the plural form,
#   - both together:  "x" OR "xs"   (what the wizard sends).
# It also adds a note when PubMed finds papers but SRA finds none: that can be real (older papers
# and papers without sequencing have no SRA records), so it is a prompt to read a few titles,
# not proof either way.
#
#   python3 scripts/check_search_words.py
#   python3 scripts/check_search_words.py "hot spring" "mud volcano" "produced water"
#
# Searches only (counts). Nothing is downloaded or written. Needs internet access to NCBI.
# ============================================================

from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import combined_discovery_wizard_v2 as wiz  # noqa: E402

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?"
DEFAULTS = ["hot spring", "thermal spring", "mud volcano", "hydrothermal vent", "cold seep",
            "soda lake", "activated sludge", "wastewater treatment plant", "geothermal",
            "produced water", "oil field produced water", "oil field production water"]


def count(db, term, pause=0.4, opener=urllib.request.urlopen):
    """(count, phrase_warning). count is -1 on a network error."""
    url = EUTILS + urllib.parse.urlencode({"db": db, "term": term, "rettype": "count", "retmode": "json"})
    try:
        result = json.load(opener(url, timeout=40))["esearchresult"]
        time.sleep(pause)
    except Exception:
        return -1, False
    warned = any(key in str(result.get(block, {})).lower()
                 for block in ("errorlist", "warninglist") for key in ("phrasesnotfound", "quotedphrasesnotfound", "phrasesignored"))
    return int(result.get("count", 0)), warned


def judge(pubmed_both, sra_both, pubmed_warned):
    if min(pubmed_both, sra_both) < 0:
        return "network error"
    if pubmed_warned:
        return "PubMed reported a problem with this phrase; check the spelling"
    if sra_both == 0 and pubmed_both > 0:
        return "papers but no SRA records: read a few titles. This can be real (older papers, or papers without sequencing)"
    if pubmed_both == 0 and sra_both == 0:
        return "no records: check the spelling"
    if pubmed_both < 100 and sra_both < 100:
        return "very few records: the wording may be too specific"
    return "ok"


def main():
    terms = sys.argv[1:] or DEFAULTS
    print("Phrases searched: " + "; ".join(repr(t) for t in terms))
    print(f"{'phrase':30} {'other form':30} | PubMed: single   plural     both | SRA: single   plural     both | verdict")
    sentences = []
    for t in terms:
        pair = wiz.plural_pair(t)
        if not pair:
            one, other = t, None
        else:
            one, other = pair
        a, _ = count("pubmed", f'"{one}"'); b, _ = count("sra", f'"{one}"')
        if other:
            c, _ = count("pubmed", f'"{other}"'); d, _ = count("sra", f'"{other}"')
            e, warned = count("pubmed", f'"{one}" OR "{other}"'); f, _ = count("sra", f'"{one}" OR "{other}"')
        else:
            c = d = 0
            e, f, warned = a, b, False
        print(f"{one:30} {(other or '(single word)'):30} | {a:>8,} {c:>8,} {e:>8,} | {b:>8,} {d:>8,} {f:>8,} | {judge(e, f, warned)}")
        if other and min(a, b, e, f) > 0:
            sentences.append(f'{one}: "{one}" alone misses {e - a:,} of the {e:,} papers ({round(100 * (e - a) / e)}%) that both forms find; '
                             f'"{other}" alone misses {e - c:,} ({round(100 * (e - c) / e)}%). In SRA, "{one}" alone misses {f - b:,} of {f:,} records '
                             f'({round(100 * (f - b) / f)}%) and "{other}" alone misses {f - d:,} ({round(100 * (f - d) / f)}%).')
        elif not other:
            sentences.append(f"{one}: a single word is searched as it is; there is no plural pair to compare.")
    if sentences:
        print("\nIn plain words:")
        for line in sentences:
            print("  " + line)
    print("\nHow to read: 'both' is what the wizard sends. verdict: ok = both databases find a fair number of records; any other "
          "verdict says in words what looked wrong. A phrase with papers but no SRA records can be real (older papers, or papers "
          "without sequencing), so read a few titles before deciding.")


if __name__ == "__main__":
    main()
