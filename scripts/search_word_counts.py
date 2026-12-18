#!/usr/bin/env python3
# ============================================================
# search_word_counts.py   (discoveryflow)
#
# Counts how many PubMed papers and SRA records your search words find, so you can
# compare wordings BEFORE you commit to a plan. For each word it tries the singular,
# the plural, and both joined with OR (what the wizard sends). You can also test your
# own full Boolean searches exactly as you write them.
#
# It only COUNTS. Nothing is downloaded. It needs Python 3 and an internet connection,
# and nothing else (no pixi, no other packages).
#
#   python3 search_word_counts.py                      # uses the words in the EDIT block below
#   python3 search_word_counts.py "hot spring" "cold seep"   # or give words on the command line
#
# Counts are for the whole database, before any year, platform or library filter.
# They change as the databases grow, so note the date when you quote them.
# ============================================================

# ------------------------------------------------------------
# EDIT HERE. Change the lists, save the file, run it again.
# Keep the quotes and commas as they are in the examples.
# ------------------------------------------------------------

# 1. Words or short names to test. Each one is tried as singular, plural and both.
#    Single words (geothermal) are tested as they are; they have no plural pair.
WORDS = [
    "hot spring",
    "mud volcano",
    "produced water",
]

# 2. Pairs you want to set yourself where the plural is not a simple "s",
#    for example ("bacterium", "bacteria"). Leave as [] if you have none.
MY_PAIRS = [
    # ("bacterium", "bacteria"),
]

# 3. Optional extra words that must also be present (AND). For each word above, one more
#    line is tested:  ("x" OR "xs") AND (your extra words joined with OR).
#    Example: ["sulfur", "sulphur"]. Leave as [] to skip.
AND_WORDS = []

# 4. Your own full searches, tested exactly as you write them (not changed in any way).
#    Use capital AND, OR, NOT, quotes for words side by side, and brackets to group.
MY_SEARCHES = [
    # '("hot spring" OR "hot springs") AND (sulfur OR sulphur)',
]

# 5. Where to save the results as a table (opens in Excel). Use None to save nothing.
SAVE_TO = "search_word_counts.tsv"

# ------------------------------------------------------------
# END OF THE EDIT BLOCK. You should not need to change anything below.
# ------------------------------------------------------------

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date

ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?"
DATABASES = (("pubmed", "PubMed"), ("sra", "SRA"))
NOT_PLURALS = ("bacteria", "archaea", "fungi", "algae", "biota", "microbiota", "flora", "fauna")


def pair_for(word):
    """(singular, plural) for a multi-word name, or None when it should be left alone."""
    word = " ".join(word.split())
    for one, many in MY_PAIRS:
        if word.lower() in (one.lower(), many.lower()):
            return one, many
    upper = word.upper()
    if " " not in word or any(c in word for c in '"()') or any(f" {op} " in upper for op in ("AND", "OR", "NOT")):
        return None
    head, _, last = word.rpartition(" ")
    low = last.lower()
    if low in NOT_PLURALS or low.endswith(("ss", "us", "is", "as", "os")):
        return None
    if low.endswith("ies") and len(low) > 4:
        one, many = last[:-3] + "y", last
    elif low.endswith(("xes", "ches", "shes", "oes")):
        one, many = last[:-2], last
    elif low.endswith("s"):
        one, many = last[:-1], last
    elif low.endswith("y") and len(low) > 1 and low[-2] not in "aeiou":
        one, many = last, last[:-1] + "ies"
    elif low.endswith(("x", "ch", "sh", "o")):
        one, many = last, last + "es"
    else:
        one, many = last, last + "s"
    return f"{head} {one}", f"{head} {many}"


def count(db, term, opener=urllib.request.urlopen, pause=None):
    """(number of records, PubMed said it could not find a quoted phrase). Number is None if NCBI could not be reached."""
    params = {"db": db, "term": term, "rettype": "count", "retmode": "json"}
    key = os.environ.get("NCBI_API_KEY")
    if key:
        params["api_key"] = key
    if pause is None:
        pause = 0.12 if key else 0.4
    try:
        result = json.load(opener(ESEARCH + urllib.parse.urlencode(params), timeout=40))["esearchresult"]
    except Exception:
        return None, False
    time.sleep(pause)
    warned = any(name in str(result.get(block, {})).lower()
                 for block in ("errorlist", "warninglist")
                 for name in ("phrasesnotfound", "quotedphrasesnotfound", "phrasesignored"))
    return int(result.get("count", 0)), warned


def searches_for(word):
    """[(label, search text)] for one word."""
    pair = pair_for(word)
    if not pair:
        # A line you wrote with AND / OR / NOT, quotes, brackets or parentheses is sent exactly as typed.
        # (Quoting it would turn the whole line into one exact phrase, which finds nothing in SRA.)
        written = any(c in word for c in '"()[]') or any(f" {op} " in f" {word.upper()} " for op in ("AND", "OR", "NOT"))
        rows = [("as typed", word if (" " not in word or written) else f'"{word}"')]
        both = rows[0][1]
    else:
        one, many = pair
        both = f'"{one}" OR "{many}"'
        rows = [("singular only", f'"{one}"'), ("plural only", f'"{many}"'), ("both (OR)", both)]
    if AND_WORDS:
        extra = " OR ".join(f'"{w}"' if " " in w else w for w in AND_WORDS)
        rows.append(("both AND extra", f"({both}) AND ({extra})"))
    return rows


def note_for(pubmed, sra, warned):
    if pubmed is None or sra is None:
        return "could not reach NCBI"
    if warned:
        return "PubMed did not find these words side by side, so its number is not a count of that wording"
    if pubmed == 0 and sra == 0:
        return "nothing found: check the spelling"
    if pubmed > 0 and sra == 0:
        return "papers but no SRA records: can be real (older or non-sequencing papers); read a few titles"
    return ""


def fmt(n):
    return "n/a" if n is None else f"{n:,}"


def main():
    words = sys.argv[1:] or WORDS
    jobs = [(w, label, text) for w in words for label, text in searches_for(w)]
    jobs += [("my search", "as written", s) for s in MY_SEARCHES]
    if not jobs:
        print("Nothing to test. Add words to WORDS (or MY_SEARCHES) in the EDIT block, or give words on the command line.")
        return 1
    print(f"Counts on {date.today().isoformat()}, whole database, before any filters.\n")
    table, unreachable = [], False
    last_word = None
    for word, label, text in jobs:
        pubmed, warned = count("pubmed", text)
        sra, _ = count("sra", text)
        unreachable = unreachable or pubmed is None or sra is None
        note = note_for(pubmed, sra, warned)
        if word != last_word:
            print(word)
            last_word = word
        print(f"  {label:<15} PubMed {fmt(pubmed):>10}   SRA {fmt(sra):>10}   {text}")
        if note:
            print(f"  {'':<15} -> {note}")
        table.append((word, label, text, pubmed, sra, note))
    if unreachable:
        print("\nSome counts could not be fetched. Check your internet connection and try again.")
    if SAVE_TO:
        with open(SAVE_TO, "w", encoding="utf-8") as handle:
            handle.write("word\tkind\tsearch\tpubmed\tsra\tnote\n")
            for word, label, text, pubmed, sra, note in table:
                handle.write(f"{word}\t{label}\t{text}\t{'' if pubmed is None else pubmed}\t{'' if sra is None else sra}\t{note}\n")
        print(f"\nSaved: {os.path.abspath(SAVE_TO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
