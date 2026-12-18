#!/usr/bin/env python3
# ============================================================
# scripts/combined_discovery_wizard_v3_2_6.py   (discoveryflow, revised wizard)
#
# Experimental v3, phase 1: unified biological discovery. V1 and V2 unchanged.
# Legacy question: site is retained solely for runner compatibility.
# Biological question and approved query expressions are separate.
# Broad molecular categories; explicit single-pair SRA settings; GEO retains Boolean queries;
# user-entered plain terms for remaining archives; optional Europe PMC extraction.
# Phase 2 (multiple paired SRA filters) is not implemented.
# Writes plans only; uses unchanged existing workflows.
# ============================================================

from __future__ import annotations

import csv
import json
import argparse
import os
import re
import shlex
import sys
from datetime import datetime
from pathlib import Path

import yaml

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import helpers  # noqa: E402
import project_layout as layout  # noqa: E402

WIZARD = "combined_discovery_wizard_v3_2_6.py (discoveryflow)"
VOCABULARY_PATH = SCRIPTS / "environment_search_vocabulary_v2.yaml"   # optional; place names removed

# Menu of platforms; values are names helpers.py understands (MGI = BGISEQ + DNBSEQ).
PLATFORM_MENU = {
    "1": ("ILLUMINA", "Illumina"),
    "2": ("MGI", "MGI / DNBSEQ / BGISEQ"),
    "3": ("OXFORD_NANOPORE", "Oxford Nanopore"),
    "4": ("PACBIO_SMRT", "PacBio"),
    "5": ("ION_TORRENT", "Ion Torrent"),
    "6": ("LS454", "Roche 454"),
    "7": ("CAPILLARY", "Sanger (capillary sequencing)"),
}

LAYERS = {
    "S": ("sra", "Sequencing runs in SRA/ENA"),
    "T": ("transcriptomics", "Transcriptomics (GEO)"),
    "P": ("proteomics", "Proteomics (PRIDE)"),
    "M": ("metabolomics", "Metabolomics (MetaboLights, Metabolomics Workbench)"),
}
# Word added to PubMed queries for each multi-omics layer. Site studies use the
# community ("meta-") words; organism studies the plain ones.
LAYER_TERMS = {
    "site": {"transcriptomics": "metatranscriptomics", "proteomics": "metaproteomics",
             "metabolomics": "metabolomics"},
    "organism": {"transcriptomics": "transcriptomics", "proteomics": "proteomics",
                 "metabolomics": "metabolomics"},
}
REPOSITORY_ENDPOINTS = {   # confirmed by the live discoveryflow run, 17 Oct 2026
    "proteomexchange": "https://www.ebi.ac.uk/pride/ws/archive/v2/search/projects",
    "metabolomics_workbench": "https://www.metabolomicsworkbench.org/rest/study/study_title/{query}/summary",
    "metabolights": "https://www.ebi.ac.uk/ebisearch/ws/rest/metabolights",
}


# ---------------------------------------------------------------- prompts
def ask(prompt, default="", required=False):
    while True:
        behaviour = f"Enter = {default}" if default else "required; Enter cannot be blank" if required else "Enter = none"
        value = input(f"{prompt} [{behaviour}]: ").strip() or default
        if value or not required:
            return value
        print("  An answer is needed here.")


def yes_no(prompt, default=False):
    while True:
        value = input(f"{prompt} {'[Y/n; Enter = Yes]' if default else '[y/N; Enter = No]'}: ").strip().lower()
        if not value: return default
        if value in ('y', 'yes'): return True
        if value in ('n', 'no'): return False
        print("Choose Y or N.")


def step(number, title):
    """Fixed step numbers that match docs/WIZARD_V2_STEPS.md. A step that does not apply to your choice is not
    shown, so the numbers can skip (for example from 5 to 8)."""
    print("\n" + "-" * 78)
    print(f"STEP {number}   {title}")
    print("-" * 78)


def choose(title, options, default=None):
    """A numbered or lettered menu. With no default, an answer is required."""
    print("\n" + title)
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        value = (input(f"> [Enter = {default}] " if default else "> [required; select a listed option] ").strip() or (default or "")).upper()
        if value in options:
            return value
        print("  Choose one of: " + ", ".join(options))


def ask_int(prompt, default, low, high):
    while True:
        value = ask(prompt, str(default), True)
        if value.isdigit() and low <= int(value) <= high:
            return int(value)
        print(f"  Use a whole number from {low} to {high}.")


def ask_year(prompt):
    this_year = datetime.now().year
    while True:
        value = ask(prompt)
        if not value:
            return None
        if value.isdigit() and 1900 <= int(value) <= this_year + 1:
            return int(value)
        print(f"  Use a four-digit year from 1900 to {this_year + 1}, or Enter for no limit.")


def lines(prompt):
    """Collect one entry per line until a blank line."""
    print(prompt + " (Enter after each entry; Enter on an empty line completes the list)")
    out = []
    while True:
        value = input("+ ").strip()
        if not value:
            return dedup(out)
        out.append(value)


def dedup(values):
    out, seen = [], set()
    for value in values:
        clean = " ".join(str(value).split())
        if clean and clean.casefold() not in seen:
            seen.add(clean.casefold())
            out.append(clean)
    return out


def slugify(text, fallback="project"):
    text = re.sub(r"[^A-Za-z0-9_-]+", "_", str(text).strip())
    return re.sub(r"_+", "_", text).strip("_").lower() or fallback


def quote_term(term):
    """Plain multi-word text becomes an exact phrase. Text already written with
    quotes, brackets or AND is kept; an OR expression is bracketed so it combines
    correctly with AND."""
    term = term.strip()
    upper = term.upper()
    if "(" in term:
        return term  # you wrote your own brackets: the line is kept exactly as typed
    if " OR " in upper:
        return f"({term})"
    if '"' in term or "(" in term or " AND " in upper:
        return term
    return f'"{term}"' if " " in term else term


def plural_pair(term):
    """('hot spring', 'hot springs') for a plain multi-word phrase; None for a single word, a phrase
    already written with quotes, brackets, AND or OR, or a last word ending in ss, us, is, as or os (glass, virus, analysis, gas, chaos).
    Singular first, so 'hot spring' and 'hot springs' give the same pair."""
    term = " ".join(term.split())
    upper = term.upper()
    if " " not in term or any(c in term for c in '"()') or " AND " in upper or " OR " in upper or " NOT " in upper:
        return None
    head, _, last = term.rpartition(" ")
    low = last.lower()
    if low in ("bacteria", "archaea", "fungi", "algae", "biota", "microbiota", "flora", "fauna"):
        return None
    if low.endswith(("ss", "us", "is", "as", "os")):      # gas, virus, analysis, chaos: not plurals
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


def site_phrase(term, alone=True):
    """A habitat phrase as the search text: "hot spring" OR "hot springs". The plural is written out
    because PubMed and SRA match the exact words only (live test, 20 Nov 2026: the singular phrase alone
    missed 47% of the PubMed papers and 16% of the SRA records for hot spring). Inside an AND the pair is
    bracketed. Single words, and text you wrote with quotes, brackets or AND/OR, are left as you typed them."""
    pair = plural_pair(term)
    if not pair:
        return quote_term(term)
    text = f'"{pair[0]}" OR "{pair[1]}"'
    return text if alone else f"({text})"


def pl(n, one, many):
    """'1 search' / '2 searches'."""
    return one if n == 1 else many


def has_plans(root):
    """True when this project folder already holds a discovery or PubMed plan."""
    root = Path(root)
    return (root / "01_discovery" / "discovery_search.yaml").exists() or \
        (root / "01_discovery" / "literature" / "config" / "pubmed_search.yaml").exists()


def numbered(pairs, prefix):
    """[(category, text), ...] -> [{'id': 'Q001', 'category': ..., 'text': ...}, ...]"""
    return [{"id": f"{prefix}{i:03d}", "category": c, "text": t} for i, (c, t) in enumerate(pairs, 1)]


# ---------------------------------------------------------------- filing
def other_tier_listing(slug, key):
    """The T whose list holds this sub-environment, if it is a different T from the chosen one."""
    for other_key, env in layout.ENVIRONMENTS.items():
        if other_key != key and any(layout.sub_environment_slug(x) == slug for x in env["examples"]):
            return other_key
    return None


def choose_filing(question):
    """T1-T5 and sub-environment from project_layout.py. No answer is pre-selected, and a typed
    sub-environment that the shared list files under a different T is not accepted under this one."""
    step(2, TITLES[2])
    print("Filing decides which folders the project lives in for years, so there is no pre-selected answer.")
    if question == "site":
        print("Choose the biological context for project filing, whether an organism or environment.")
        print("This is filing only; it is not added to any search.")
    elif question == "doi":
        print("For a paper, choose the environment its samples came from. This is filing only;")
        print("it is not added to any search.")
    print("\nT1-T5 ENVIRONMENT")
    for key, env in layout.ENVIRONMENTS.items():
        examples = ", ".join(env["examples"]) or "user-defined"
        print(f"  {key}. {env['label']}  [{examples}]")
    while True:
        key = input("> [required; select filing category] ").strip()
        if key in layout.ENVIRONMENTS:
            break
        print("  Choose one of: " + ", ".join(layout.ENVIRONMENTS))
    while True:
        env = layout.ENVIRONMENTS[key]
        print(f"\nSUB-ENVIRONMENT, the middle folder (under {env['label']})")
        for i, name in enumerate(env["examples"], 1):
            print(f"  {i}. {name}")
        print("  0. Other (type your own)")
        label = None
        while True:
            value = input("> [select sub-environment; Enter only for an empty list] ").strip()
            if value.isdigit() and 1 <= int(value) <= len(env["examples"]):
                label = env["examples"][int(value) - 1]
                break
            if value == "0" or (value == "" and not env["examples"]):
                label = ask("Sub-environment name", required=True)
                break
            print("  Choose a number from the list, or 0.")
        slug = layout.sub_environment_slug(label)
        elsewhere = other_tier_listing(slug, key)
        if elsewhere is None:
            break
        print(f'\n"{label}" is listed under {layout.ENVIRONMENTS[elsewhere]["label"]}, not {env["label"]}.')
        pick = choose("WHICH DO YOU WANT?",
                      {"1": f"File it under {layout.ENVIRONMENTS[elsewhere]['label']} (where the list puts it)",
                       "2": "Type a different name"}, "1")
        if pick == "1":
            key = elsewhere
            break
    env = layout.ENVIRONMENTS[key]
    category_dir = layout.category_dir_from_code(env["code"])
    if not layout.is_listed_sub_environment(slug):
        print("\n" + layout.NOT_LISTED_NOTE)
    return {"tier_key": key, "tier_code": env["code"], "tier_label": env["label"],
            "category_dir": category_dir, "sub_environment_label": label,
            "sub_environment": slug}


# ---------------------------------------------------------------- vocabulary
def suggested_terms(filing):
    """Optional: suggestions from environment_search_vocabulary.yaml if present.
    None is ever selected automatically."""
    if not VOCABULARY_PATH.exists():
        return []
    try:
        data = yaml.safe_load(VOCABULARY_PATH.read_text(encoding="utf-8")) or {}
        tier = data.get("environments", {}).get("T" + filing["tier_key"], {})
        label = filing["sub_environment_label"]
        if not label:
            # --project-root gives only the folder name (marine_coastal): match it to a vocabulary label
            # (Marine & Coastal) by letters and digits, so a re-run offers the same suggestions.
            flat = lambda text: re.sub(r"[^a-z0-9]", "", str(text).lower())
            wanted = flat(filing.get("sub_environment") or "")
            label = next((name for name in tier if wanted and flat(name) == wanted), "")
        entry = tier.get(label or "", {}) or {}
        return dedup(entry.get("suggested_terms", []))
    except Exception as exc:   # a broken optional file must not stop the wizard
        print(f"  (Could not read {VOCABULARY_PATH.name}: {exc}; continuing without suggestions.)")
        return []


# ---------------------------------------------------------------- subject
def vocabulary_notes(filing):
    """{word: plain meaning} read from the 'serves ...' comments in the vocabulary file, and the set of
    recommended words (those that reach both SRA and PubMed and are not marked very broad)."""
    notes, recommended = {}, set()
    try:
        raw = VOCABULARY_PATH.read_text(encoding="utf-8")
    except OSError:
        return notes, recommended
    for line in raw.splitlines():
        m = re.match(r"\s*-\s+(.+?)\s+#\s*serves\s+(.*?)(?:\||$)", line)
        if not m:
            continue
        word, serves = m.group(1).strip(), m.group(2).lower()
        sra = bool(re.search(r"(^|\+)sra(\+|\s|!|$)", serves))
        papers = "pubmed" in serves
        broad = "very broad" in serves
        if sra and papers:
            notes[word] = "reaches reads and papers" + (", very broad" if broad else "")
            if not broad:
                recommended.add(word)
        elif papers:
            notes[word] = "papers only"
        elif sra:
            notes[word] = "reads only"
        else:
            notes[word] = "few records here"
    return notes, recommended


def review_words(words):
    """Show what each line will search and let the biologist delete lines. Delete only: nothing is edited."""
    print("\nYour searches. Each line is searched on its own; the second column is the exact text sent.")
    for i, w in enumerate(words, 1):
        sent = unified_query(w)
        print(f"  {i:>2}. {w:<28} searched as {sent}")
    if len(words) > 1:
        print("  Each line is a separate search. Two words on two lines give two broad searches, and each adds its own records.")
        print("  To need both words in one search, put them on one line with AND (for example: river AND resistome).")
    while True:
        raw = input("Numbers to remove (e.g. 3,7), Enter to keep all: ").strip()
        if not raw:
            return words
        picks = [p.strip() for p in raw.split(",") if p.strip()]
        if picks and all(p.isdigit() and 1 <= int(p) <= len(words) for p in picks):
            kept = [w for i, w in enumerate(words, 1) if str(i) not in picks]
            if kept:
                removed = [w for i, w in enumerate(words, 1) if str(i) in picks]
                print("  Removed: " + "; ".join(removed) + ".  Your searches now: " + "; ".join(kept) + ".")
                return kept
            print("  That would remove every line. Keep at least one.")
            continue
        print("  Use numbers such as 3,7, or press Enter.")


def validate_boolean(text):
    """Catch obvious structural errors; not a repository grammar or acceptance guarantee."""
    if not text.strip():
        raise ValueError("Enter a nonempty expression.")
    tokens = []
    i = 0
    while i < len(text):
        c = text[i]
        if c.isspace():
            i += 1; continue
        if c in '"[':
            end = '"' if c == '"' else ']'
            j = i + 1
            while j < len(text):
                if text[j] == "\\": j += 2; continue
                if text[j] == end: break
                j += 1
            if j == len(text): raise ValueError("Unclosed quotation mark or field bracket.")
            if c == '"' and not text[i+1:j].strip(): raise ValueError("Empty quoted operand.")
            tokens.append('TERM'); i = j + 1; continue
        if c in '()': tokens.append(c); i += 1; continue
        j = i
        while j < len(text) and not text[j].isspace() and text[j] not in '()"[': j += 1
        word = text[i:j]
        tokens.append(word.upper() if word.upper() in ('AND','OR','NOT') else 'TERM')
        i = j
    depth = 0; need_operand = True; last = None
    for token in tokens:
        if token == '(':
            depth += 1; need_operand = True
        elif token == ')':
            if depth == 0: raise ValueError("Unbalanced parentheses.")
            if need_operand: raise ValueError("Missing operand before closing parenthesis.")
            depth -= 1; need_operand = False
        elif token in ('AND','OR'):
            if need_operand: raise ValueError("Missing operand or incompatible consecutive Boolean operators.")
            need_operand = True
        elif token == 'NOT':
            if last == 'NOT': raise ValueError("Repeated NOT: check the intended operand.")
            need_operand = True
        else: need_operand = False
        last = token
    if depth: raise ValueError("Unbalanced parentheses.")
    if need_operand: raise ValueError("Missing operand after Boolean operator.")
    helpers.validate_query_text(text)


def collect_site(filing, previous=None):
    step(3, "CONSTRUCT YOUR BIOLOGICAL SEARCH EXPRESSIONS")
    print("""Your search expressions should reflect your biological question.
  Environment (e.g. hot springs, industrial wastewater)
  Organism (e.g. Fervidobacterium, Mycobacterium)
  Biological process (e.g. biofilm formation)
  Or a combination of these.
AND: both terms; OR: either or both; NOT: exclude (where supported).
Quotation marks: phrase; parentheses: group expressions.
A AND B: Fervidobacterium AND biofilm
A OR B: "hot spring" OR "hot springs"
A AND (B OR C): Fervidobacterium AND ("hot spring" OR "hot springs")
(A OR B) AND (C OR D): ("hot spring" OR geothermal) AND (biofilm OR biofilms)
Examples illustrate logic only. Use your own terms. Repository behaviour differs.
Each expression is a separate search. No words are added automatically.
Local syntax checks do not guarantee acceptance by every repository.""")
    print("Enter one search expression per line. Press Enter after each expression. Press Enter on an empty line when you have no more search expressions to add.")
    words = []
    while True:
        q = input("> ").strip()
        if not q:
            if words: break
            if previous: return previous.copy()
            print("Enter at least one expression."); continue
        try:
            validate_boolean(q)
            words.append(q)
        except ValueError as e: print("Suspected syntax error:", e)
    words = list(dict.fromkeys(words))
    selection_heading(3)
    for i,w in enumerate(words,1): print(f"Q{i:03d}: {w}")
    return {"habitat_terms": words, "places": [], "geography_mode": "user_defined_queries", "specific_names": []}


def normalise_doi(raw):
    """'https://doi.org/10.1/x', 'doi:10.1/x' or '10.1/x' -> '10.1/x'; None if it is not a DOI."""
    doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", raw.strip(), flags=re.IGNORECASE)
    doi = doi.strip().rstrip(".,;")
    return doi if re.match(r"^10\.\d{4,9}/\S+$", doi) else None


def pubmed_count_for_doi(doi, opener=None):
    """How many PubMed records carry this DOI: a number, or None if PubMed could not be reached.
    One small lookup (a count only). NCBI_EMAIL and NCBI_API_KEY are sent if you have set them; they are never printed."""
    import json
    import urllib.parse
    import urllib.request
    params = {"db": "pubmed", "term": f"{doi}[DOI]", "rettype": "count", "retmode": "json"}
    if os.environ.get("NCBI_EMAIL"):
        params["email"] = os.environ["NCBI_EMAIL"]
    if os.environ.get("NCBI_API_KEY"):
        params["api_key"] = os.environ["NCBI_API_KEY"]
    url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode(params)
    try:
        with (opener or urllib.request.urlopen)(url, timeout=30) as resp:
            return int(json.load(resp)["esearchresult"]["count"])
    except Exception:
        return None


def collect_doi():
    print("\nTHE PAPER (DOI) — preliminary lookup")
    print("The DOI of one published paper. The workflow reads the paper's full text from PubMed Central")
    print("and lists the data accessions it quotes (SRA, GEO, BioProject ...). No search words are needed.")
    print("The full text can be read only for papers in PubMed Central; for any other paper you still get its PubMed")
    print("record, but no accessions from the text. One DOI per project: for another paper, run the wizard again.")
    print("The wizard makes one small lookup in PubMed to check that the DOI is a real paper (a count only).")
    while True:
        doi = normalise_doi(ask("DOI (e.g. 10.1038/s41564-017-0012-7)", required=True))
        if not doi:
            print("  That does not look like a DOI. It starts 10. then digits, a slash and a code.")
            continue
        found = pubmed_count_for_doi(doi)
        if found is None:
            print("  Could not reach PubMed to check this DOI (no internet?). It is accepted as typed;")
            print("  check it against the paper's own page before you run the search.")
            return {"doi": doi}
        if found == 0:
            print(f"  PubMed has no paper with the DOI {doi}.")
            print("  A DOI that is cut short or has a typo finds nothing. Copy it again from the paper's page")
            print("  (it often ends in letters and digits, for example 10.1371/journal.pone.0310595).")
            if yes_no("  Use it anyway (for example a preprint that PubMed does not hold)?", False):
                return {"doi": doi}
            continue
        print(f"  PubMed found the paper ({found} record). DOI accepted.")
        return {"doi": doi}


def collect_organism():
    step(3, "YOUR WORDS (organism or strain)")
    print("\nORGANISM")
    print("Taxon or strain names, e.g. Fervidobacterium, Bacillus subtilis 168.")
    while True:
        taxa = lines("Organism names")
        # An underscore is never part of an organism name; it is what a project name looks like.
        bad = [t for t in taxa if "_" in t]
        for t in bad:
            print(f'\n"{t}" contains an underscore, so it looks like a project name, not an organism.')
            print("It was not added. The project name is asked for later; here give the organism, e.g. Fervidobacterium.")
            taxa.remove(t)
        if taxa or not bad:
            break
    # Organism names start with a capital letter (Fervidobacterium, Bacillus subtilis 168). A lower-case
    # entry such as "heat shock" is a process word: searched alone it would match every organism.
    misplaced = [t for t in taxa if t[0].islower() and not t.lower().startswith(("candidatus", "uncultured"))]
    moved = []
    for term in misplaced:
        print(f'\n"{term}" does not look like an organism name (organisms start with a capital letter).')
        print("Searched on its own it would find that word for every organism, not just yours.")
        if yes_no(f'Use "{term}" as a process / condition word for your organism instead?', True):
            taxa.remove(term)
            moved.append(term)
        elif not yes_no(f'Keep "{term}" as an organism name, searched on its own?', False):
            taxa.remove(term)
            print(f'  "{term}" was dropped.')
    if not taxa:
        raise SystemExit("No organism given, so there is nothing to search. Nothing was written.")
    print("\nPROCESS / CONDITION / PERTURBATION (optional)")
    print("What you want to know about the organism, e.g. sulfur metabolism, heat shock, biofilm.")
    print("These go into the literature search (organism AND word); the SRA search uses the organism alone.")
    print("Nothing is added automatically.")
    if moved:
        print("Already added: " + "; ".join(moved))
    processes = dedup(moved + lines("Terms"))

    print("\nPLACES (optional)")
    print("Countries or regions, e.g. New Zealand, India; other spellings on separate lines.")
    print("A place is never searched on its own. It narrows the PAPERS only: PubMed then searches the organism")
    print("alone and the organism with each place. The sequencing and other database searches use the organism")
    print("alone, because depositors seldom write the country in the title. Sample locations can be checked")
    print("afterwards (summarise-sra-places).")
    places = dedup(lines("Places"))
    geography = "both" if places else "worldwide"
    return {"taxa": taxa, "process_terms": processes, "places": places, "geography_mode": geography}


def unified_query(text):
    return text.strip()


def subject_queries(question, subject):
    """(category, text) pairs used for SRA (site) and as the base of the PubMed searches."""
    pairs = []
    if question == "site":
        pairs += [("biological_query", unified_query(t)) for t in subject["habitat_terms"]]
        pairs += [("specific_name", quote_term(n)) for n in subject.get("specific_names", [])]
    else:
        pairs += [("taxon", quote_term(t)) for t in subject["taxa"]]
        pairs += [("taxon_AND_process", f"{quote_term(t)} AND {quote_term(p)}")
                  for t in subject["taxa"] for p in subject["process_terms"]]
    return dedup_pairs(pairs)


def looks_like_name(term):
    """'Great Artesian Basin', 'Surat Basin', 'Talaroo' -> True; 'hot spring', 'bore OR borewell',
    'DNA' -> False. A prompt only; the biologist decides."""
    words = [w for w in re.split(r"[\s()\"]+", term) if w and w.upper() not in ("AND", "OR", "NOT")]
    return any(w[0].isupper() and not w.isupper() for w in words)


def plain_terms(terms):
    """Words for repositories that do not understand NCBI syntax (PRIDE, MetaboLights,
    Metabolomics Workbench): no quotes, brackets, AND or places; an OR expression is
    split into its separate words. The live test (17 Oct 2026) found nothing in these
    three when they were sent '"hot bore water" AND Australia'."""
    out = []
    for term in terms:
        cleaned = re.sub(r'[()"]', " ", term)
        out += [p for p in re.split(r"\s+OR\s+", cleaned, flags=re.I)]
    return dedup(out)


def dedup_pairs(pairs):
    out, seen = [], set()
    for category, text in pairs:
        if text.casefold() not in seen:
            seen.add(text.casefold())
            out.append((category, text))
    return out


# ---------------------------------------------------------------- layers
PUBMED_DEFAULT_MAX = 5000   # Bibliographic records per search; maximum allowed is 10000
REPO_DEFAULT_MAX = 500      # Visible initial default for additional repositories


SCOPES = {
    "A": ([], "Papers only"),
    "B": (["sra"], "Papers + sequencing reads"),
    "C": (["sra", "transcriptomics", "proteomics", "metabolomics"], "Papers + reads + other omics"),
}


# Broad guided categories are not legacy six-choice experimental intentions.
GUIDED_TYPES = {
    "1": ("DNA and RNA sequencing data", ["sra"]),
    "2": ("Functional genomics and gene expression data", ["transcriptomics"]),
    "3": ("Proteomics and metaproteomics", ["proteomics"]),
    "4": ("Metabolomics", ["metabolomics"]),
}
TITLES = {1:"WHAT IS YOUR QUESTION ABOUT?", 2:"WHERE THE PROJECT IS FILED", 3:"CONSTRUCT YOUR BIOLOGICAL SEARCH EXPRESSIONS", 4:"SELECT MOLECULAR DATA TYPES AND ASSOCIATED DATABASES", 5:"SRA LIBRARY AND SEQUENCING PLATFORM SETTINGS", 6:"PUBLICATION DATES AND LITERATURE SEARCH SETTINGS", 7:"ADDITIONAL MOLECULAR REPOSITORY SEARCH SETTINGS"}

def selection_heading(number):
    print(f"\nYOUR SELECTIONS FOR STEP {number}\n")


def guided_provenance(choice):
    """Keep the existing string field, explicitly distinguish new broad choices."""
    return "broad-v1: " + ("; ".join(f"{x}={GUIDED_TYPES[x][0]}" for x in choice.split(",") if x) or "None")


def collect_scope(question, previous=None):
    step(4,TITLES[4])
    print("PubMed and OpenAlex are complementary literature discovery sources, searched independently during Stage B using one shared literature plan. OpenAlex also retrieves dissertations, datasets, books, conference contributions and other research outputs; literature records are not all journal articles.")
    print("Select the molecular data types you wish to discover.")
    for k,(name,ls) in GUIDED_TYPES.items(): print(f"  {k}. {name} ({layer_names(ls)})")
    print("Enter numbers separated by commas.\nPress Enter for literature discovery only.")
    while True:
        raw = input("Molecular data selection" + (f" [{previous or 'none'}; 0 clears]" if previous is not None else "") + ": ").strip()
        if not raw and previous is not None: raw=previous
        if raw == "0" and previous is not None: raw=""
        picks=dedup([x.strip() for x in raw.split(",")])
        if any(x not in GUIDED_TYPES for x in picks): print("Use listed numbers only."); continue
        layers=dedup([l for x in picks for l in GUIDED_TYPES[x][1]])
        repos=[r for r,l in REPOSITORY_LAYERS.items() if l in layers]
        selection_heading(4)
        print("Selected molecular data type(s):")
        for name in ([GUIDED_TYPES[x][0] for x in picks] or ["None"]): print("    " + name)
        print("\nRepositories to be searched:\n    Literature: PubMed and OpenAlex")
        print("    Molecular data:", repository_names(repos) or "None")
        return ",".join(picks), layers, repos


def outputs_summary(layers, use_pubmed, repositories=None):
    """Plain statement of which of the two kinds of search was chosen and which files each gives."""
    lines = []
    if layers:
        files = []
        if "sra" in layers:
            files.append("sra/combined/*_all_results.tsv, then summarise-sra makes *_review_studies.tsv and *_review_experiments.tsv")
        if any(l != "sra" for l in layers):
            files.append("multiomics/combined/*_multiomics_results.tsv")
        lines.append("Molecular data : planned (" + (repository_names(repositories) if repositories is not None else layer_names(layers)) + ")")
        lines.append("                 gives " + "; ".join(files))
    else:
        lines.append("Molecular data : not selected")
    if use_pubmed:
        lines.append("Literature     : planned (PubMed and OpenAlex)")
        lines.append("                 gives literature/pubmed/pubmed_unique.tsv and literature/openalex/openalex_unique.tsv; reconcile, then export to Zotero (optional accession extraction from PubMed only)")
    else:
        lines.append("Literature     : not searched")
    return lines


REPOSITORY_LAYERS = {"sra":"sra", "geo":"transcriptomics", "proteomexchange":"proteomics", "metabolights":"metabolomics", "metabolomics_workbench":"metabolomics"}
REPOSITORY_NAMES = {"sra":"SRA", "geo":"GEO", "proteomexchange":"PRIDE", "metabolights":"MetaboLights", "metabolomics_workbench":"Metabolomics Workbench"}


def repository_names(repositories):
    return ", ".join(REPOSITORY_NAMES[r] for r in repositories)


LAYER_NAMES = {"sra": "SRA", "transcriptomics": "GEO", "proteomics": "PRIDE",
               "metabolomics": "MetaboLights, Metabolomics Workbench"}


def layer_names(layers):
    return ", ".join(LAYER_NAMES.get(l, l) for l in layers)


def mode_label(layers, use_pubmed, repositories=None):
    names = repository_names(repositories) if repositories is not None else layer_names(layers)
    if layers and use_pubmed:
        return "PubMed and OpenAlex literature records plus " + names
    if layers:
        return names + " only (no literature discovery)"
    return "PubMed and OpenAlex literature records only"


def collect_years(previous=None):
    step(6, TITLES[6])
    print("Your selected endpoints are preserved. Repository date fields and missing-endpoint fallbacks differ.")
    print("PubMed and OpenAlex use publication dates; Workbench filters release dates. See the README date guidance.")
    def endpoint(key, label):
        if previous is None: return ask_year(label + " (Enter = no user restriction)")
        while True:
            value = input(f"{label} [{previous.get(key) or 'unrestricted'}; Enter retains, C clears]: ").strip()
            if not value: return previous.get(key)
            if value.upper() == 'C': return None
            if value.isdigit() and 1900 <= int(value) <= datetime.now().year + 1: return int(value)
            print("Use a valid four-digit year, Enter, or C.")
    while True:
        first = endpoint('year_from', 'First year'); last = endpoint('year_to', 'Last year')
        if not (first and last) or first <= last: return {'year_from':first, 'year_to':last}
        print("The first year is after the last year. Revise the range.")

def collect_pubmed_max():
    print("\nSETTINGS: LITERATURE (PubMed and OpenAlex records)")
    print("PubMed and OpenAlex use the existing planned literature expressions, date settings and per-expression record limit, subject to repository-specific search semantics. Results may differ. OpenAlex defaults to title-and-abstract search and rejects PubMed field tags and reserved syntax ([ ], comma, colon, pipe); review incompatible plans before execution. Compare matching and retrieved counts for truncation.")
    print("Both current readers accept at most 10,000 records per expression. PubMed requires NCBI_EMAIL in the execution environment; NCBI_API_KEY and OPENALEX_API_KEY are optional environment credentials. Never put secret values in YAML, summaries or project documentation.")
    print("Optional Europe PMC accession extraction operates on PubMed records only, not OpenAlex-only records; full-text availability and extraction are incomplete.")
    return ask_int("Maximum records per literature source and expression", PUBMED_DEFAULT_MAX, 1, 10000)


def collect_repo_max():
    print("\nSETTINGS: GEO, PRIDE, METABOLOMICS")
    return ask_int("Maximum records per search", REPO_DEFAULT_MAX, 1, 10000)


def default_layer_terms(question, layers):
    """Literature words for each data type, set automatically: the subject AND the word, in PubMed."""
    return {l: [LAYER_TERMS[question][l]] for l in layers if l != "sra"}


def choose_query_subset(subject, repository, previous=None):
    expressions=subject['habitat_terms']
    print(f"Select biological search expressions for {repository}; A = all; Enter retains all displayed expressions on initial entry.")
    for i,text in enumerate(expressions,1): print(f"Q{i:03d}: {text}")
    while True:
        raw=input("Expression identifiers: ").strip().upper()
        if not raw and previous: return previous[:]
        if raw == 'A': return expressions[:]
        picks=[v.strip() for v in raw.split(',')]
        if all(re.fullmatch(r'Q[0-9]+',v) and 1<=int(v[1:])<=len(expressions) for v in picks):
            return [expressions[i-1] for i in sorted({int(v[1:]) for v in picks})]
        print("Choose a nonempty subset using Q identifiers or A.")


def edit_repositories(compatible, previous, use_pubmed):
    if not compatible:
        print("No compatible molecular repositories; select molecular data types in Step 4 first.")
        return []
    for i,r in enumerate(compatible,1): print(f"{i}. {REPOSITORY_NAMES[r]}")
    print("Current:", repository_names(previous) or "None")
    while True:
        raw=input("Repositories: numbers, A for all, 0 for none; Enter retains: ").strip().upper()
        if not raw: return previous[:]
        if raw=='A': return compatible[:]
        if raw=='0':
            if use_pubmed: return []
            print("Select at least one search; enable PubMed first to remove all molecular repositories."); continue
        picks=[v.strip() for v in raw.split(',')]
        if all(v.isdigit() and 1<=int(v)<=len(compatible) for v in picks):
            return [compatible[i-1] for i in sorted({int(v) for v in picks})]
        print("Use the compatible repository numbers shown.")


def collect_other_omics_words(question, subject):
    step(7, "NON-BOOLEAN SEARCH TERMS — PRIDE AND METABOLOMICS")
    print("This workflow uses plain independent search terms for these repositories. Enter your own terms; no automatic conversion.")
    while True:
        words=dedup(lines("Plain search terms"))
        if words and not any(re.search(r'\b(?:AND|OR|NOT)\b|["()]', w, re.I) for w in words): return words
        print("Enter at least one plain term without Boolean operators, quotes or parentheses.")


SOURCES={"1":"METAGENOMIC","2":"GENOMIC","3":"METATRANSCRIPTOMIC","4":"TRANSCRIPTOMIC","5":None}
STRATEGIES={"1":"WGS","2":"AMPLICON","3":"RNA-Seq","4":None}

def filter_menu(kind, current=None, editing=True):
    options=SOURCES if kind=="source" else STRATEGIES
    label="5A. LIBRARY SOURCE" if kind=="source" else "5B. LIBRARY STRATEGY"
    key=choose(label,{k:v or f"All library { 'sources' if kind=='source' else 'strategies'} (no {kind} filter)" for k,v in options.items()},next(k for k,v in options.items() if v==current) if editing else None)
    return options[key]

def platform_labels(platforms):
    return [label for code,label in PLATFORM_MENU.values() if set(helpers.validate_platforms([code])) & set(platforms)]

def platform_input(previous=None):
    print("\n5C. SEQUENCING PLATFORMS")
    for k,(_,label) in PLATFORM_MENU.items(): print(f"  {k}. {label}")
    print("  A. All sequencing platforms\n  B. All platforms except Sanger (capillary sequencing)")
    print("NOTE: Read accuracy and error profiles vary by technology generation (e.g. PacBio CLR vs HiFi). See README for assembly implications.")
    while True:
        raw=input("Platform selection [Enter = " + ("keep previous" if previous else "B") + "]: ").strip().upper()
        if not raw and previous: return previous
        raw=raw or "B"
        picks=list(PLATFORM_MENU) if raw=="A" else list(PLATFORM_MENU)[:6] if raw=="B" else [p.strip() for p in raw.split(",")]
        if picks and all(p in PLATFORM_MENU for p in picks): return helpers.validate_platforms([PLATFORM_MENU[p][0] for p in picks])
        print("Use listed numbers, A or B.")

def known_controls(previous=None):
    if previous is not None:
        print("Previous accessions:", ", ".join(previous) or "None")
        action=choose("5E. KNOWN DATASET ACCESSIONS",{"1":"Retain","2":"Replace","3":"Clear"},"1")
        if action=="1": return previous
        if action=="3": return []
    elif not yes_no("5E. Do you have known SRA accessions to check?",False): return []
    while True:
        values=[v.upper() for v in lines("Accessions")]
        if all(re.fullmatch(r"(?:[SED]R[PRSX]|PRJ(?:NA|EB|DB)|SAM(?:N|EA|D))\d+",v) for v in values): return dedup(values)
        print("Use valid SRA, BioProject or BioSample accessions.")

def sync_dates(sra,scope):
    if not sra: return
    f=sra["common_filters"]; f.pop("publication-date",None)
    if scope["year_from"] or scope["year_to"]:
        f["publication-date"]=f"01-01-{scope['year_from'] or 1900}:31-12-{scope['year_to'] or datetime.now().year}"

def collect_sra_settings(question, scope=None, choice="", previous=None):
    step(5,TITLES[5])
    print("Environmental metagenomic investigations commonly require METAGENOMIC/WGS; cultured isolate genomes commonly require GENOMIC/WGS. These are starting points, not automatic classifications or exclusion rules.")
    print("Typical starting combinations (not exhaustive or mandatory biological rules):")
    print("Investigation                              Library source       Strategy")
    for row in (("Environmental shotgun metagenomics","METAGENOMIC","WGS"),
                ("Cultured isolate genome sequencing","GENOMIC","WGS"),
                ("Environmental community gene expression","METATRANSCRIPTOMIC","RNA-Seq"),
                ("Individual organism gene expression","TRANSCRIPTOMIC","RNA-Seq"),
                ("Environmental amplicon investigation","METAGENOMIC","AMPLICON")):
        print(f"  {row[0]:42} {row[1]:20} {row[2]}")
    print("SRA source and strategy are independently assigned metadata fields; metadata may be incomplete or inconsistent. A TRANSCRIPTOMIC source can occur with WGS strategy. Functional investigations may require broader source and strategy selections. Platform restrictions can exclude historical data; CAPILLARY/Sanger may be relevant to historical functional investigations.")
    print("Choose the biological filters explicitly. One shared source/strategy pair applies to all SRA biological search expressions.")
    print("Use separate search plans for distinct SRA investigations requiring different pairs.")
    f = dict(previous['common_filters']) if previous else {"max":5000,"verbosity":3}
    for k in ('source','strategy'):
        v = filter_menu(k, f.get(k), editing=previous is not None)
        f.pop(k,None)
        if v: f[k] = v
    warn_unrestricted(f)
    print("5000 is per biological search expression and platform identifier, not a total or unique record count.")
    platforms = platform_input(previous['platforms'] if previous else None)
    f['max'] = ask_int("5D. Maximum records per expression and platform",f['max'],1,10000000)
    result = {"platforms":platforms,"common_filters":f,
              "positive_controls":known_controls(previous['positive_controls'] if previous else None),
              "objective":previous['objective'] if previous else "One shared source/strategy pair"}
    if scope: sync_dates(result,scope)
    return result


def warn_unrestricted(filters):
    if not filters.get('source') and not filters.get('strategy'):
        print("Warning: unrestricted source and strategy may retrieve molecular records unrelated to the intended sequencing investigation.")

def independent_terms_valid(words):
    """The existing Step 7 entry rule, shared by manual entry and complete-list reuse."""
    return bool(words) and not any(re.search(r'\b(?:AND|OR|NOT)\b|["()]', w, re.I) for w in words)


def keywords(repo,previous=None):
    print(f"\n{repo}: enter independent words or phrases, one per line; blank finishes. No Boolean operators.")
    if previous is not None: print("Previous:","; ".join(previous),"(blank retains)")
    while True:
        words=lines("Search words or phrases")
        if not words and previous: return previous
        if independent_terms_valid(words): return words
        print("Enter at least one plain word or phrase without Boolean operators, quotation marks or parentheses.")

def question_text(previous=None):
    return ask("Biological question (one line; multiple sentences allowed)", previous or "", True)

def build_doi_plan(filing, subject, project_id, root):
    """A paper: its accessions (doi mode) and the paper itself for the PubMed/Zotero route."""
    doi = subject["doi"]
    plan = {
        "project": {
            "id": project_id,
            "project_root": str(root),
            "filing_category_dir": filing["category_dir"],
            "filing_category_label": filing["tier_label"],
            "sub_environment": filing["sub_environment"],
        },
        "question": "doi",
        "question_context": {
            "written_by": WIZARD,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "data_layers": ["sra"],
            **subject,
        },
        "mode": "doi",
        "doi_conversion": {"doi": doi, "output": "doi_identifiers.tsv"},
        "user_selection": {"approved_studies": []},
    }
    lit_root = layout.literature_dir(root, "singleomics")
    pubmed = {
        "literature_context": {"question": "doi", "data_layers": ["sra"],
                               "filing_category_dir": filing["category_dir"]},
        "pubmed": {
            "queries": numbered([("paper", f"{doi}[DOI]")], "L"),
            "common_filters": {"max_results": 10},
            "output": {"raw_tsv": str(lit_root / "pubmed" / "pubmed_all_query_results.tsv"),
                       "unique_tsv": str(lit_root / "pubmed" / "pubmed_unique.tsv")},
        },
    }
    return plan, pubmed


def year_range(scope):
    """'2010:2026[PDAT]' for NCBI text searches, or '' when no year was given."""
    if not scope or not (scope["year_from"] or scope["year_to"]):
        return ""
    return f"{scope['year_from'] or 1900}:{scope['year_to'] or datetime.now().year + 1}[PDAT]"


def build_plan(question, filing, subject, layers, sra, layer_terms, project_id, root, email,
               scope=None, use_pubmed=True, plain=None):
    if question == "doi":
        return build_doi_plan(filing, subject, project_id, root)
    pairs = subject_queries(question, subject)
    if not pairs:
        raise SystemExit("No searches could be built from your answers. Nothing was written.")
    if plain is None:                      # plain words for the other-omics archives (step 7)
        plain = []

    plan = {
        "project": {
            "id": project_id,
            "project_root": str(root),
            "filing_category_dir": filing["category_dir"],
            "filing_category_label": filing["tier_label"],
            "sub_environment": filing["sub_environment"],
        },
        "question": question,
        "question_context": {
            "written_by": WIZARD,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "data_layers": layers,
            "search_mode": mode_label(layers, use_pubmed, subject.get("selected_repositories")),
            "pubmed_searched": use_pubmed,  # legacy key: indicates planned search, not execution
            **subject,
        },
    }
    scope = scope or {"pubmed_max": PUBMED_DEFAULT_MAX, "year_from": None, "year_to": None,
                      "repo_max": REPO_DEFAULT_MAX}
    if "transcriptomics" in layers and email:
        plan["ncbi_email"] = email          # empty when NCBI_EMAIL is set: the workflow then reads it at run time

    if "sra" in layers:
        # Only explicitly selected expressions; no biological words are inserted.
        if question == "site":
            sra_pairs = [(c,t) for c,t in pairs if t in subject.get("sra_queries", subject["habitat_terms"])]
        else:
            sra_pairs = [("taxon", quote_term(t)) for t in subject["taxa"]]
        plan["question_context"]["positive_controls"] = sra["positive_controls"]
        plan["question_context"]["sequencing_objective"] = sra["objective"]
        plan["mode"] = "search"
        plan["search"] = {
            "database": "sra",
            "queries": numbered(sra_pairs, "Q"),
            "platforms": sra["platforms"],
            "common_filters": sra["common_filters"],
            "output": {"combined_tsv": f"{project_id}_all_results.tsv", "keep_intermediate": True},
        }
    if "transcriptomics" in layers:
        years = year_range(scope)
        geo_texts = [f"({text}) AND {years}" if years else text for _, text in pairs if text in subject.get("geo_queries", [t for _,t in pairs])]
        plan["transcriptomics"] = {"geo": {"database": "gds", "queries": geo_texts,
                                           "max_records": scope["repo_max"]}}
    year_keys = {**({"year_from": scope["year_from"]} if scope["year_from"] else {}),
                 **({"year_to": scope["year_to"]} if scope["year_to"] else {})}
    if "proteomics" in layers:
        plan["proteomics"] = {"proteomexchange": {
            "endpoint": REPOSITORY_ENDPOINTS["proteomexchange"], "queries": plain.get("proteomexchange", []) if isinstance(plain,dict) else plain,
            "max_records": scope["repo_max"], **year_keys}}
    if "metabolomics" in layers:
        plan["metabolomics"] = {
            "metabolomics_workbench": {"endpoint": REPOSITORY_ENDPOINTS["metabolomics_workbench"],
                                       "queries": plain.get("metabolomics_workbench", []) if isinstance(plain,dict) else plain, "max_records": scope["repo_max"], **year_keys},
            "metabolights": {"endpoint": REPOSITORY_ENDPOINTS["metabolights"],
                             "queries": subject.get("metabolights_queries", [t for _,t in pairs]), "max_records": scope["repo_max"], **year_keys},
        }
    selected_repositories = subject.get("selected_repositories")
    if selected_repositories is not None and "metabolomics" in plan:
        plan["metabolomics"] = {k:v for k,v in plan["metabolomics"].items() if k in selected_repositories}
    plan["user_selection"] = {"approved_studies": []}
    if not use_pubmed:
        return plan, None

    # PubMed: the subject searches, plus subject AND data-type word for each
    # multi-omics layer (subject = habitat words or taxa, without place pairs).
    lit = [(c,t) for c,t in pairs if t in subject.get("pubmed_queries", [v for _,v in pairs])]
    if question == "organism" and subject.get("places") and subject.get("geography_mode") in ("place_restricted", "both"):
        placed = []
        for t in subject["taxa"]:
            for p in subject["places"]:
                placed.append(("taxon_AND_place", f"{quote_term(t)} AND {quote_term(p)}"))
                for w in subject["process_terms"]:
                    placed.append(("taxon_AND_process_AND_place",
                                   f"{quote_term(t)} AND {quote_term(w)} AND {quote_term(p)}"))
        lit = placed if subject["geography_mode"] == "place_restricted" else lit + placed
    for layer, words in layer_terms.items():
        for _, text in pairs:
            for w in words:
                lit.append((f"subject_AND_{layer}", f"({text}) AND {quote_term(w)}"))
    lit_root = layout.literature_dir(root, "singleomics")
    pubmed = {
        "literature_context": {"question": question, "biological_question": subject.get("biological_question", ""),
                               "habitat_terms": subject.get("habitat_terms", []), "data_layers": layers,
                               "filing_category_dir": filing["category_dir"],
                               "epmc_optional": subject.get("epmc_optional", False),
                               "selected_repositories": subject.get("selected_repositories", []),
                               "experimental_method_selection": subject.get("experimental_method_selection", "")},
        "pubmed": {
            "queries": numbered(dedup_pairs(lit), "L"),
            "common_filters": {"max_results": scope["pubmed_max"],
                               **({"year_from": scope["year_from"]} if scope["year_from"] else {}),
                               **({"year_to": scope["year_to"]} if scope["year_to"] else {})},
            "output": {"raw_tsv": str(lit_root / "pubmed" / "pubmed_all_query_results.tsv"),
                       "unique_tsv": str(lit_root / "pubmed" / "pubmed_unique.tsv")},
        },
    }
    return plan, pubmed


def validate_plan(plan, pubmed):
    """Same rules the workflows apply, so nothing is written that would be refused."""
    helpers.validate_identifier(plan["project"]["id"], kind="project")
    if pubmed:
        for q in pubmed["pubmed"]["queries"]:
            helpers.validate_query_text(q["text"])
    for t in plan.get("transcriptomics", {}).get("geo", {}).get("queries", []):
        helpers.validate_query_text(t)
    search = plan.get("search")
    if search:
        for q in search["queries"]:
            helpers.validate_identifier(q["id"], kind="query")
            for platform in search["platforms"]:
                helpers.build_search_args({"db": "sra", "query": q["text"], "platform": platform,
                                           **search["common_filters"]})


def openalex_compatible(pubmed):
    """Mirror the validated reader syntax gate; no query rewriting or execution."""
    return bool(pubmed) and all(not re.search(r"[\[\],:|]", q["text"]) for q in pubmed["pubmed"]["queries"])


def plan_size(plan, pubmed, scope):
    """Counts of the searches this plan would run, in plain words."""
    sizes = []
    if "search" in plan:
        s = plan["search"]
        n = len(s["queries"]) * len(s["platforms"])
        sizes.append((pl(n, "SRA search", "SRA searches"), n))
    if "transcriptomics" in plan:
        n = len(plan["transcriptomics"]["geo"]["queries"])
        sizes.append((pl(n, "GEO search", "GEO searches"), n))
    if "proteomics" in plan:
        words = len(plan["proteomics"]["proteomexchange"]["queries"])
        last = (scope or {}).get("year_to") or datetime.now().year
        first = (scope or {}).get("year_from") or min(2004, last)
        years = max(0, last - first + 1) if (scope and (scope["year_from"] or scope["year_to"])) else 1
        sizes.append((pl(words * years, "PRIDE potential request", "PRIDE potential requests")
                      + (f" ({words} {pl(words, 'word', 'words')} x {years} years)" if years > 1 else ""), words * years))
    for key, section in plan.get("metabolomics", {}).items():
        words = len(section["queries"])
        name = REPOSITORY_NAMES[key]
        sizes.append((pl(words, name+" search", name+" searches"), words))
    if pubmed:
        n = len(pubmed["pubmed"]["queries"])
        sizes.append((pl(n, "PubMed search", "PubMed searches"), n))
        sizes.append((pl(n, "OpenAlex search", "OpenAlex searches") + (" (blocked by incompatible syntax; review required)" if not openalex_compatible(pubmed) else ""), n))
    return sizes


def effective_dates(repository, scope):
    scope = scope or {}
    lo, hi = scope.get('year_from'), scope.get('year_to')
    fields = {'openalex': 'publication date (from_publication_date/to_publication_date)', 'pubmed': 'publication date (pdat)', 'sra': 'publication-date', 'geo': 'publication date (PDAT)',
              'proteomexchange': 'publicationDate', 'metabolights': 'publication_date',
              'metabolomics_workbench': 'release_date; undated records kept'}
    if not lo and not hi: return fields[repository] + ': No restriction'
    now = datetime.now().year
    defaults = {'openalex': (1800, 3000), 'pubmed': (1800, 3000), 'sra': (1900, now), 'geo': (1900, now + 1),
                'proteomexchange': (min(2004, hi or now), now),
                'metabolights': (min(1990, hi or now), now), 'metabolomics_workbench': (min(1990, hi or now), now)}
    first, last = lo or defaults[repository][0], hi or defaults[repository][1]
    return f"{fields[repository]}: {first}–{last}" + (' (empty effective interval)' if first > last else '')


def plan_audit(root, filing, question, subject, choice, sra, scope, plan, pubmed):
    scope = scope or {}
    repositories = {}
    if pubmed:
        repositories['pubmed'] = {'queries': [q['text'] for q in pubmed['pubmed']['queries']],
                                 'limit': pubmed['pubmed']['common_filters']['max_results']}
        repositories['openalex'] = {**repositories['pubmed'], 'syntax_status': 'compatible' if openalex_compatible(pubmed) else 'blocked; review repository-specific syntax'}
    if 'search' in plan:
        repositories['sra'] = {'queries': [q['text'] for q in plan['search']['queries']],
                              'limit': plan['search']['common_filters']['max']}
    for layer in ('transcriptomics', 'proteomics', 'metabolomics'):
        for r, settings in plan.get(layer, {}).items():
            repositories[r] = {'queries': settings['queries'], 'limit': settings['max_records']}
    for r, data in repositories.items():
        data['selected_year_from'] = scope.get('year_from')
        data['selected_year_to'] = scope.get('year_to')
        data['effective_dates'] = effective_dates(r, scope)
        if r in ('pubmed', 'openalex', 'sra', 'geo', 'metabolights') and question != 'doi':
            data['assigned_biological_expressions'] = subject.get(r + '_queries', subject['habitat_terms'])
        data['query_kind'] = 'independent words/phrases' if r in ('proteomexchange', 'metabolomics_workbench') else 'biological search expressions' if question != 'doi' else 'DOI'
    platforms = sra['platforms'] if sra else []
    all_ids = helpers.validate_platforms([v[0] for v in PLATFORM_MENU.values()])
    group = 'A' if platforms == all_ids else 'B' if platforms == [x for x in all_ids if x != 'CAPILLARY'] else 'Custom' if platforms else 'None'
    return {'plan_version': 'v3_2_6', 'plan_date': datetime.now().strftime('%Y-%m-%d'), 'plan_state': 'planned; not executed',
            'route': question, 'question_or_doi': subject.get('doi', subject.get('biological_question', '')),
            'filing': filing, 'project_base': str(root.parents[2]), 'project_path': str(root),
            'molecular_data_types': [GUIDED_TYPES[x][0] for x in choice.split(',') if x],
            'active_repositories': list(repositories) + (['doi_accession_lookup'] if question == 'doi' else []),
            'literature_on': bool(pubmed), 'original_biological_expressions': numbered([('biological', t) for t in subject.get('habitat_terms', [])], 'Q'),
            'repository_settings': repositories, 'selected_year_from': scope.get('year_from'), 'selected_year_to': scope.get('year_to'),
            'sra_source': sra['common_filters'].get('source') if sra else None,
            'sra_strategy': sra['common_filters'].get('strategy') if sra else None,
            'sra_platform_group': group, 'sra_platform_identifiers': platforms,
            'sra_maximum': sra['common_filters']['max'] if sra else None,
            'sra_metadata_detail': sra['common_filters']['verbosity'] if sra else None,
            'known_accessions': sra['positive_controls'] if sra else [], 'epmc': bool(scope.get('epmc')),
            'additional_repository_maximum': scope.get('repo_max') if any(k in plan for k in ('transcriptomics', 'proteomics', 'metabolomics')) else None,
            'logical_total': sum(count for _, count in plan_size(plan, pubmed, scope)) + (question == 'doi'),
            'doi_lookup_count': int(question == 'doi'),
            'logical_counts': [{'label': label, 'count': count} for label, count in plan_size(plan, pubmed, scope)]}


def review_plan(root, filing, project_id, question, subject, choice, sra, scope, plan, pubmed):
    audit = plan_audit(root, filing, question, subject, choice, sra, scope, plan, pubmed)
    print('\n' + '=' * 78 + '\nSTEP 8   THIS IS YOUR FINAL LITERATURE AND MOLECULAR DATA DISCOVERY PLAN\n' + '=' * 78)
    print('\nQUESTION AND PROJECT')
    print(('DOI: ' if question == 'doi' else 'Biological question: ') + audit['question_or_doi'])
    for label, value in [('Category', filing['tier_label']), ('Sub-environment', filing['sub_environment']),
                         ('Project name', project_id), ('Base directory', root.parents[2]), ('Full project path', root)]: print(f'{label}: {value}')
    print('Filing is not a search filter.')
    print('\nFULL ORIGINAL BIOLOGICAL SEARCH EXPRESSIONS')
    for q in audit['original_biological_expressions']: print(f"{q['id']}: {q['text']}")
    if not audit['original_biological_expressions']: print('None (DOI route).')
    print('\nDATA-TYPE INTENTIONS AND ACTUAL REPOSITORIES')
    print('Selected data types:', '; '.join(audit['molecular_data_types']) or 'None (DOI accession lookup)' if question == 'doi' else '; '.join(audit['molecular_data_types']) or 'None')
    print('Active repositories:', ', '.join(REPOSITORY_NAMES.get(r, 'PubMed' if r == 'pubmed' else 'OpenAlex' if r == 'openalex' else 'DOI accession lookup') for r in audit['active_repositories']))
    print('Literature (PubMed and OpenAlex):', 'ON' if pubmed else 'OFF', '| Europe PMC optional extraction:', 'ON' if audit['epmc'] else 'OFF')
    print('\nUSER-SELECTED DATE ENDPOINTS')
    print('First year:', audit['selected_year_from'] or 'No restriction')
    print('Last year:', audit['selected_year_to'] or 'No restriction')
    print('\nACTUAL REPOSITORY SETTINGS')
    for r, data in audit['repository_settings'].items():
        print('\n' + REPOSITORY_NAMES.get(r, 'OpenAlex' if r == 'openalex' else 'PubMed'))
        print('Search text (' + data['query_kind'] + '):')
        for text in data['queries']: print('  ' + text)
        print('Maximum records per search:', data['limit'])
        print('User-selected endpoints:', data['selected_year_from'] or 'No restriction', 'to', data['selected_year_to'] or 'No restriction')
        print('Effective date field/bounds:', data['effective_dates'])
        if r == 'openalex': print('Syntax status:', data['syntax_status'])
        if r == 'pubmed': print('Europe PMC optional extraction (PubMed only):', 'ON' if audit['epmc'] else 'OFF')
        if r == 'sra':
            print('Library source:', audit['sra_source'] or 'All library sources')
            print('Library strategy:', audit['sra_strategy'] or 'All library strategies')
            print('Platform group:', audit['sra_platform_group'], '; ', ', '.join(platform_labels(sra['platforms'])))
            print('Technical platform identifiers:', ', '.join(sra['platforms']))
            print('Metadata detail level:', audit['sra_metadata_detail'])
            print('Known accessions:', ', '.join(audit['known_accessions']) or 'None')
            print('Maximum is per biological search expression and platform identifier, not total or unique records.')
    print('\nPLANNED LOGICAL SEARCH COUNTS')
    for item in audit['logical_counts']: print(f"  {item['count']}: {item['label']}")
    print('Total planned searches/requests (logical counts):', sum(x['count'] for x in audit['logical_counts']) + (question == 'doi'))
    blocked = len(pubmed['pubmed']['queries']) if pubmed and not openalex_compatible(pubmed) else 0
    print('Blocked logical requests (OpenAlex syntax hold):', blocked)
    print('Executable logical requests under the current configuration:', audit['logical_total'] - blocked)
    print('One literature expression plans one logical request per source; blocked syntax must be resolved before retrieval. Logical counts are not retrieved records or API calls and exclude HTTP pagination and retries. PRIDE counts are potential requests; limits can terminate early. Retrieval completeness is not guaranteed.')
    print('No discovery workflow has run.')
    if question == 'doi': print('DOI mode performed a preliminary PubMed network lookup; workflow accession extraction has not run.')
    print('\nFILES GENERATED FROM YOUR CURRENT PLAN UPON ACCEPTANCE')
    if plan.get('mode') or any(k in plan for k in ('transcriptomics', 'proteomics', 'metabolomics')): print(root / '01_discovery/discovery_search.yaml')
    if pubmed: print(root / '01_discovery/literature/config/pubmed_search.yaml')
    print(root / '00_project/NEXT_STEPS_discovery.md'); print(root / '00_project/search_request_discovery.tsv')


def next_step_blocks(root, project_id, plan_path, pub_path, plan):
    """Shared screen/Markdown instructions; never execute discovery or acquisition."""
    has_sra = 'search' in plan
    multi = any(k in plan for k in ('transcriptomics', 'proteomics', 'metabolomics'))
    doi = plan['question'] == 'doi'
    molecular = has_sra or multi or doi
    epmc = bool(pub_path and plan.get('question_context', {}).get('epmc_optional'))
    linked = has_sra and epmc
    # Called after writing the plan. Keep a conservative DOI fallback for callers
    # rendering an unsaved plan; no configuration or search expression is changed.
    literature = yaml.safe_load(pub_path.read_text()) if pub_path and pub_path.is_file() else None
    compatible = openalex_compatible(literature) if literature else not doi
    helpers.validate_identifier(project_id, kind='project')
    detailed = f'$D/sra/combined/{project_id}_all_results.tsv'
    experiment = f'$D/sra/combined/{project_id}_all_results_review_experiments.tsv'
    blocks = []
    def heading(text, level=3): blocks.append(('heading', level, text))
    def prose(text): blocks.append(('text', 0, text))
    def command(*lines): blocks.append(('code', 0, '\n'.join(lines)))
    heading('YOUR NEXT STEPS IN DISCOVERYFLOW — ' + project_id, 1)
    prose(f'Written by {WIZARD} on {datetime.now():%Y-%m-%d}. The Wizard writes plans and instructions; it does not execute the main literature or molecular searches. Follow these activities alongside the Discoveryflow README.')
    if doi: prose('The preliminary DOI lookup is the sole planning-time network exception. DOI resolution has separate prerequisites in C5.')
    prose('CCCV: Command–Comprehend–Curate–Verify. Preserve evidence before taking the next action.')
    heading('STAGE A — Prepare and verify your search plans', 2)
    heading('A1. Examine the generated search plans')
    prose('R at final confirmation discards only the uncommitted plan and restarts from Step 1; N writes nothing. Examine each applicable file:')
    for path in (plan_path, pub_path, root / '00_project/search_request_discovery.tsv', root / '00_project/NEXT_STEPS_discovery.md'):
        if path: prose(str(path))
    prose('Legacy question: site and habitat_terms are compatibility names; pubmed_searched records a planned search, not execution. Preserve existing plans, outputs and decisions before rerunning or changing a search; use a new project or archive existing evidence.')
    if literature:
        total = sum(count for _, count in plan_size(plan, literature, {'year_from': literature['pubmed']['common_filters'].get('year_from'), 'year_to': literature['pubmed']['common_filters'].get('year_to')})) + doi
        blocked = 0 if compatible else len(literature['pubmed']['queries'])
        prose(f'Total planned logical requests: {total}. Blocked logical requests (OpenAlex syntax hold): {blocked}. Executable logical requests under the current configuration: {total - blocked}. These are planning counts, not completed requests, retrieved records or HTTP/API calls; pagination and retries are excluded. PRIDE counts are potential requests and limits can terminate early. Executable counts remain subject to normal prerequisites and do not guarantee retrieval.')
    heading('A2. Set up your project directory shortcuts')
    prose('Run commands from the discoveryflow repository. R is the project root; D is the discovery directory. Re-establish these shell variables in every new terminal.')
    command(f'export R={shlex.quote(str(root))}', 'export D="$R/01_discovery"')
    heading('STAGE B — Search the literature and molecular databases', 2)
    prose('Execution requires network access. PubMed requires configured NCBI_EMAIL in the environment; NCBI_API_KEY and OPENALEX_API_KEY are optional environment credentials. Never request or store secret values in YAML, screen summaries or project documentation. No raw molecular downloads occur in Stages A/B.')
    if plan_path:
        heading('B1. Check your molecular data search plan')
        prose('A dry run constructs jobs and checks dependencies; it does not test retrieval.')
        command('pixi run -e env-both check-discovery-v2 "$D/discovery_search.yaml"')
        heading('B2. Search molecular databases')
        prose('Retrieve metadata, not raw reads. The trailing 2 passes two cores to Snakemake; the default is 8 if omitted. Existing results may be reused; this does not guarantee refresh.')
        command('pixi run -e env-both run-discovery-v2 "$D/discovery_search.yaml" 2')
        if doi: prose('This stage creates DOI accession identifiers, not experiment review tables. Continue with DOI resolution in C5.')
    if pub_path:
        heading('B3. Search scientific literature')
        prose('PubMed and OpenAlex are complementary, independent Stage B sources using literature/config/pubmed_search.yaml, with repository-specific semantics and potentially different results. OpenAlex includes dissertations, datasets, books and conference contributions as well as journal articles. One expression normally plans one logical search per source, not one API call or retrieved record.')
        if compatible:
            command('pixi run literature-search "$D"')
            prose('The combined wrapper refuses to start if either source output directory is occupied. It stages each source separately and publishes only validated successful results; one source can succeed while the other fails. Existing inventories are protected, not automatically refreshed.')
            prose('Optional offline inventory check: checks structure and query text, not historical parameter equivalence or whether database results are current.')
            command('pixi run literature-check "$D"')
            prose('If PubMed completed and OpenAlex is missing, retrieve OpenAlex independently without repeating PubMed. The OpenAlex destination must be unoccupied; preserve and investigate incomplete evidence before recovery. The single-source result does not certify both inventories.')
            command('pixi run openalex-search "$D"')
            prose('If only PubMed is missing, the wrapper supports an explicit source selection, again protecting existing output:')
            command('pixi run python scripts/literature/run_literature_search.py "$D" --only pubmed')
        else:
            prose('COMPATIBILITY HOLD: the current OpenAlex reader rejects PubMed field tags (including [DOI]) and reserved syntax ([ ], comma, colon, pipe). The shared plan is preserved. Its OpenAlex logical requests are planned but blocked, not executed. Do not run the combined wrapper on this plan. Review a separate compatible literature investigation before attempting OpenAlex; do not silently rewrite this plan or invent a second OpenAlex YAML.')
            command('pixi run python scripts/literature/run_literature_search.py "$D" --only pubmed')
            prose('This explicit PubMed-only exception protects existing results and does not refresh an occupied inventory. Combined reconciliation/export is withheld because an OpenAlex inventory cannot be produced from the current expression.')
    heading('STAGE C — Comprehend, curate and verify search results', 2)
    prose('Preserve original metadata and prior decisions. Do not regenerate review tables over existing curation. Inspect truncation counts and biological relevance; recall completeness is not guaranteed.')
    if has_sra:
        heading('C1. Generate SRA review tables')
        prose(f'Only after {detailed} exists and before starting curation:')
        command(f'pixi run summarise-sra "{detailed}"')
        prose(f'The registered task uses summarise_sra_results_v2.py and creates {experiment} plus the study review table. One experiment may contain multiple runs. Inspect n_runs, run_stats_status and run_stats_notes: run statistics may be incomplete or inconsistent.')
        heading('C2. Optional geographical summary')
        prose('Use only where explicit YAML geography is relevant. Project filing does not imply a geographical search restriction. This is an alternative initial summarisation using supplied places, not a command to overwrite existing curation.')
        command(f'pixi run summarise-sra-places "{detailed}" "$D/discovery_search.yaml"')
    if multi:
        heading('C3. Generate multiomics inventory and review')
        prose(f'Only after $D/multiomics/combined/{project_id}_multiomics_results.tsv exists, and before curating the inventory:')
        command('pixi run multiomics-inventory "$D"')
        prose('Review selected GEO, PRIDE and metabolomics records independently in $D/acquire/multiomics_review.tsv. Search support does not mean acquisition from every repository has been validated.')
    if pub_path:
        heading('C4. Reconcile literature and export to Zotero')
        if compatible:
            prose('Require both literature/pubmed/pubmed_unique.tsv and literature/openalex/openalex_unique.tsv from the relevant searches before reconciliation; inspect their source status reports first. Conservative matching uses PMID and DOI; uncertain candidate matches remain available for review rather than being silently merged.')
            command('pixi run literature-reconcile "$D"')
            prose('Inspect $D/literature/reconciled/literature_unique.tsv, $D/literature/reconciled/literature_provenance.tsv and $D/literature/reconciled/literature_match_review.tsv before export.')
            command('pixi run literature-export "$D"')
            prose('The v0.2 RIS exporter exports titled records to $D/literature/zotero/references_combined.ris. Untitled records remain in the reconciled inventory and exclusions are reported separately in $D/literature/zotero/references_combined_excluded.tsv. Missing titles can produce SUCCESS_WITH_WARNINGS. Existing RIS and companion TSV files are protected from overwriting; preserve them and resolve the destination deliberately before repeating export.')
        else:
            prose('Combined reconciliation and export require both relevant source inventories. The current OpenAlex syntax hold prevents this activity; inspect the PubMed inventory directly and resolve the literature plan separately before using the combined tasks.')
            prose('PubMed-only RIS/NBIB fallback: after PubMed retrieval, prepare and curate $D/reconciliation/accession_review.tsv using the existing accession-extraction step in C5. If extraction was not enabled, prepare that review table with the existing command below before exporting. Preserve any existing review table; fill curator_decision for the papers reviewed. The exporter requires pmid and curator_decision, skips unreviewed records and excludes rejected and needs-full-text records. It fetches PubMed metadata over the network and requires NCBI_EMAIL (NCBI_API_KEY is optional).')
            if not epmc:
                command('if [ ! -e "$D/reconciliation/accession_review.tsv" ] && [ ! -L "$D/reconciliation/accession_review.tsv" ]; then',
                        '  pixi run pubmed-extract-accessions "$D/literature/pubmed/pubmed_unique.tsv" "$D/reconciliation/accession_review.tsv"',
                        'else', '  echo "Preserve and curate the existing accession review table."', 'fi')
            prose('Return here after curation. The fresh-directory guard refuses any existing export destination, protecting prior exports because this exporter does not provide overwrite protection. If the directory already exists, preserve and inspect it; choose a new destination deliberately. This is a PubMed-only export, not a reconciled PubMed/OpenAlex bibliography.')
            command('PUBMED_EXPORT="$D/literature/zotero_pubmed_only"',
                    'if mkdir -- "$PUBMED_EXPORT"; then',
                    '  pixi run python scripts/literature/export_pubmed_zotero.py '+chr(92),
                    '    --input "$D/reconciliation/accession_review.tsv" '+chr(92),
                    '    --ris-output "$PUBMED_EXPORT/references_pubmed.ris" '+chr(92),
                    '    --nbib-output "$PUBMED_EXPORT/references_pubmed.nbib"',
                    'else', '  echo "Export stopped: destination exists or cannot be created; preserve existing exports."', 'fi')
        prose('Zotero export does not constitute molecular acquisition approval.')
    heading('C5. Examine biological evidence and curate datasets')
    prose('Read relevant literature records and repository metadata. Literature matches are candidate associations requiring biological verification, not proof of relevance or sample identity.')
    if doi:
        prose('DOI resolution: only after B2 has produced $D/sra/project_data/doi_identifiers.tsv:')
        command('pixi run resolve-doi "$D/sra/project_data/doi_identifiers.tsv"')
        prose('Inspect the emitted per-study plans before running them. Obtain and review study metadata before generating review tables or acquisition decisions. Full-text extraction requires PubMed Central availability; missing identifiers do not prove datasets are absent. This DOI plan does not itself produce the detailed SRA and experiment tables required for integrated review, so no linkage or transfer command is generated here.')
    if epmc:
        prose('Optional Europe PMC accession extraction uses PubMed records only. Full-text availability is incomplete, extraction can miss or misinterpret accessions, and OpenAlex-only records are not comprehensively covered. Require the PubMed inventory and preserve previous accession evidence:')
        command('pixi run pubmed-extract-accessions "$D/literature/pubmed/pubmed_unique.tsv" "$D/reconciliation/accession_review.tsv"')
    if linked:
        prose('Only after the PubMed inventory, accession_review.tsv, experiment review and detailed SRA TSV all exist, generate integrated review in a new destination; do not overwrite existing curation:')
        command('pixi run python scripts/literature/link_literature_to_molecular_data_v2.py \\',
                '  --pubmed-tsv "$D/literature/pubmed/pubmed_unique.tsv" \\',
                '  --accession-tsv "$D/reconciliation/accession_review.tsv" \\',
                f'  --experiment-tsv "{experiment}" \\',
                f'  --detailed-sra-tsv "{detailed}" \\',
                '  --output-dir "$D/reconciliation/linked_review_v2"')
        prose('Examine biological_review.tsv and its literature links; resolve uncertain associations using biological evidence before deciding what to acquire.')
    if has_sra or doi:
        prose('Optional study expansion: approving a retrieved study is not equivalent to discovering and approving every experiment deposited under that study. The tested pysradb study-accession search uses --db sra --accession SRP090507 --verbosity 3 --max 5000 --saveto. Substitute an evidence-supported study and a new filename; review its completeness and relevance independently. Preserve original searches and curation; do not automatically merge expanded metadata into existing review tables.')
        command('mkdir -p "$D/reconciliation/accession_searches"',
                '# Example only: run after verifying this study is relevant and the destination is new.',
                'test ! -e "$D/reconciliation/accession_searches/SRP090507.csv" && pixi run -e env-single pysradb search --db sra --accession SRP090507 --verbosity 3 --max 5000 --saveto "$D/reconciliation/accession_searches/SRP090507.csv"')
    if molecular:
        heading('C6. Validate and commit molecular acquisition decisions')
        if has_sra:
            prose(f'Route 1: when integrated biological review is unavailable, curate the original experiment review directly: {experiment}.')
        if linked:
            prose('Route 2: curate integrated biological_review.tsv, then use controlled approval transfer. Close spreadsheet editors first. Preview is read-only; examine its report and resolve every blocking error before apply. Apply transfers only download decisions; substantive changes to shared metadata can block transfer. Preserve backups and audit reports.')
            command('BR="$D/reconciliation/linked_review_v2/biological_review.tsv"', f'ER="{experiment}"', 'pixi run review-preview "$BR" "$ER"')
            prose('Only after examining the preview and resolving blocking errors:')
            command('pixi run review-apply "$BR" "$ER"')
        if has_sra or doi:
            prose('Route 3: curate the SRA study review independently once study metadata and its review table exist.' + (' Curate multiomics_review.tsv independently for selected multiomics repositories.' if multi else ''))
        elif multi:
            prose('Route 3: curate multiomics_review.tsv independently; no SRA experiment review or approval transfer is required.')
        prose('Use unambiguous approved and rejected values in download_decision. Blank or deferred decisions do not cancel an existing approval during transfer and do not override approved parent studies. Explicit experiment rejection overrides study approval; explicit experiment approval overrides study rejection. Explicit approval of derived MAG records permits acquisition; inherited study approval excludes derived MAG records by default. Review these consequences before committing decisions. Preserve original rows, backups and audit evidence.')
    heading('STAGE D — Acquire and verify approved molecular datasets', 2)
    if molecular:
        heading('D1. Generate acquisition plan')
        prose('Only after approved molecular review records exist, generate a plan from those approvals. This performs repository lookups, not raw data downloads:')
        command('pixi run download-plan "$D"')
        prose('Optional plan flags: --pride-raw includes large PRIDE instrument files; --metabolomics-raw includes MetaboLights study data files (raw or converted); --include-derived includes derived-MAG experiments through study approval. These broaden acquisition and require deliberate review. Pass flags as the quoted extra argument to download-plan; the defaults remain unchanged.')
        heading('D2. Examine acquisition plan')
        prose('Inspect $D/acquire/download_plan.tsv: proposed files, runs, sizes (some unknown), destinations and technical statuses. Approved records determine acquisition; confirm biological relevance, storage and scope before proceeding.')
        heading('D3. Acquire approved molecular datasets')
        command('pixi run -e env-acquire download-get "$D"')
        prose('The get command asks before downloading and defaults to --max-gb 20, checks the mount and available disk space, and supports --only sra/geo/pride/metabolights/metabolomics_workbench. --method kingfisher is the SRA default; --method ena selects direct ENA FASTQ retrieval. --threads defaults to 8; --yes bypasses the prompt only and does not remove size checks. Pass extra flags as one quoted argument to download-get after examining the plan.')
        prose('Worked Exercises 1 and 3 demonstrated successful acquisition and interrupted-download recovery on the exercised routes; this does not validate every acquisition route. Repeated execution can recognise and skip completed files. HTTP .part files may be preserved and resumed when the server supports ranges; otherwise retrieval restarts. Repeated failures require investigation of logs, connectivity, source files and storage rather than unlimited retries. Preserve partial files and download manifests as evidence.')
        heading('D4. Verify acquired files')
        prose('Inspect $R/99_logs_manifests/download_manifest.tsv, acquisition logs and actual files. The manifest appends acquisition history; its bytes may reflect planned rather than actual sizes. Without MD5, a nonempty existing HTTP file may be skipped without checksum verification. Absence of MD5 is not successful checksum verification. Repository-provided SHA-1 checksums may require manual verification. GZIP integrity tests and Excel ZIP integrity tests are useful but do not replace independent repository checksums. Technical file integrity does not establish biological relevance or quality.')
    else:
        prose('Literature-only plan: Stage D is not applicable. No molecular acquisition commands are included. Use a new project if molecular discovery is later required.')
    return blocks

def render_instructions(blocks, markdown=False):
    rendered = []
    for kind, level, text in blocks:
        if markdown and kind == 'heading': rendered.append('#' * level + ' ' + text)
        elif markdown and kind == 'code': rendered.append('```bash\n' + text + '\n```')
        else: rendered.append(text)
    return '\n\n'.join(rendered) + '\n'


def write_next_steps(root, project_id, plan_path, pub_path, plan):
    out = root / '00_project/NEXT_STEPS_discovery.md'
    out.write_text(render_instructions(next_step_blocks(root, project_id, plan_path, pub_path, plan), markdown=True), encoding='utf-8')
    return out


# ---------------------------------------------------------------- main
def planning_pass(args):
    print("=" * 78)
    print("BIOLOGY-FIRST DISCOVERY WIZARD v3_2_6 (experimental)")
    print("Writes search plans only; DOI mode makes a preliminary PubMed lookup. No molecular data downloaded.")
    print("=" * 78)

    step(1, "WHAT IS YOUR QUESTION ABOUT?")
    print("Enter selects the biological-question route. A biological question is required; one Enter submits the line.")
    q = choose("Choose one", {"1": "Biological question (organism, environment, process or geography)",
                               "2": "One published paper (DOI)"}, "1")
    # Legacy 'site' is a compatibility marker only, not a biological classification.
    question = "site" if q == "1" else "doi"
    biological_question = question_text() if q == "1" else ""

    if question != "doi":
        selection_heading(1)
        print("Route: Biological question")
        print("Biological question:", biological_question)

    if args.project_root:
        if question != "doi": step(2, TITLES[2])
        root = Path(args.project_root).expanduser().resolve()
        category_dir, sub_env = layout.infer_filing_from_root(root)
        if category_dir is None:
            raise SystemExit("--project-root must look like <base>/<T#_category>/<sub_environment>/<project>. "
                             "Nothing was written.")
        filing = {"tier_key": category_dir[1] if category_dir.startswith("T") else "0",
                  "tier_code": category_dir.upper(), "tier_label": category_dir,
                  "category_dir": category_dir, "sub_environment_label": None, "sub_environment": sub_env}
        project_id = root.name
    else:
        filing = choose_filing(question)

    if question == "doi":
        subject = collect_doi()

    if not args.project_root:
        print("\nPROJECT NAME AND LOCATION (filing only)")
        if question == "site":
            print("Your project will be stored within the selected sub-environment. Choose a descriptive project name that distinguishes this investigation from other projects in the same environment.")
        if question == "doi":
            default = slugify("doi_" + subject["doi"].split("/", 1)[1], "doi_project")
            prompt = "Project name (named for the paper, e.g. smith_2020)"
        elif question == "site":
            default = ""
            prompt = "Project name (e.g. fervidobacterium_v3_test)"
        else:
            default = slugify(subject["taxa"][0], "organism_project")
            prompt = "Project name (named for the organism)"
        project_id = slugify(ask(prompt, default, True))
        program_dir = Path(__file__).resolve().parent.parent
        while True:
            base = ask("Projects base folder", os.environ.get("BIOLOGY_FIRST_PROJECTS_ROOT", ""), True)
            base_path = Path(base).expanduser().resolve()
            if base_path == program_dir or program_dir in base_path.parents:
                print(f"  {base_path} is inside the discoveryflow program folder. Projects should live elsewhere,")
                print("  or they could be uploaded to GitHub with the program by accident. Give a full path outside it, for example /home/you/projects.")
                continue
            if not Path(base).expanduser().is_absolute():
                print(f"  '{base}' is a short name, not a full path, so it would be created inside the folder you are in")
                print(f"  ({Path.cwd()}). Use it anyway?")
                if not yes_no("Use this folder", False):
                    continue
            break
        root = layout.build_project_root(base_path, filing["category_dir"], filing["sub_environment"], project_id)
        if has_plans(root):
            free = project_id
            n = 2
            while has_plans(layout.build_project_root(base_path, filing["category_dir"], filing["sub_environment"], free)):
                free = f"{project_id}_{n}"
                n += 1
            print(f"\nA project called {project_id} already holds search plans here:\n  {root}")
            print(f"You can start a new project called {free} instead, so the earlier plans stay as they are.")
            print("Say no to stop; v3_2_6 does not overwrite existing plans.")
            if yes_no(f"Use {free}?", True):
                project_id = free
                root = layout.build_project_root(base_path, filing["category_dir"], filing["sub_environment"], project_id)
            else:
                print("Cancelled. Nothing was written.")
                return

    if question != "doi":
        selection_heading(2)
        for label, value in (("Category", filing["tier_label"]), ("Sub-environment", filing["sub_environment"]),
                             ("Project name", project_id), ("Base directory", root.parents[2]), ("Full project path", root)):
            print(f"{label}: {value}")
        print("Filing is not a search filter.")

    plain = None
    choice = ""
    repositories = []
    if question == "doi":
        layers, sra, layer_terms = ["sra"], None, {}
        use_pubmed, scope = True, None
    else:
        subject = collect_site(filing)
        use_pubmed = True
        layer_terms = {}
        choice, layers, repositories = collect_scope(question)
        sra = collect_sra_settings(question) if "sra" in repositories else None
        if sra is None:
            step(5, TITLES[5])
            print("SRA was not selected in Step 4. No SRA-specific settings are required.")
        selection_heading(5)
        if sra:
            f = sra["common_filters"]
            print("Library source:", f.get("source") or "All library sources (no source filter)")
            print("Library strategy:", f.get("strategy") or "All library strategies (no strategy filter)")
            all_ids = helpers.validate_platforms([v[0] for v in PLATFORM_MENU.values()])
            group = "A — All platforms" if sra["platforms"] == all_ids else "B — All except Sanger" if sra["platforms"] == [x for x in all_ids if x != "CAPILLARY"] else "Custom"
            print("Platform group:", group)
            print("Selected platforms:", ", ".join(platform_labels(sra["platforms"])))
            print("Technical platform identifiers:", ", ".join(sra["platforms"]))
            print("Maximum records per expression and platform:", f["max"])
            print("Metadata detail level:", f["verbosity"])
            print("Known accessions:", ", ".join(sra["positive_controls"]) or "None")
        else:
            print("No SRA settings required.")
        scope = {"repo_max": REPO_DEFAULT_MAX, **collect_years(), "pubmed_max": collect_pubmed_max(),
                 "epmc": yes_no("Extract additional accessions using Europe PMC?", False)}
        sync_dates(sra, scope)
        selection_heading(6)
        print("First year:", scope["year_from"] or "No restriction")
        print("Last year:", scope["year_to"] or "No restriction")
        print("Literature maximum per source/expression:", scope["pubmed_max"])
        print("Europe PMC accession extraction (PubMed records only):", "ON" if scope["epmc"] else "OFF")
        for r in ["pubmed", "openalex", *repositories]:
            print(REPOSITORY_NAMES.get(r, "OpenAlex" if r == "openalex" else "PubMed") + " effective date bounds: " + effective_dates(r, scope))
        plain = {}
        step(7, TITLES[7])
        if any(r != "sra" for r in repositories):
            print("PubMed, SRA, GEO and MetaboLights can use the Step 3 Boolean search expressions. "
                  "Current PRIDE and Metabolomics Workbench readers require independent words/phrases; Workbench searches study titles. "
                  "Compatible complete lists are reused automatically; otherwise enter a complete independent list for each applicable reader. "
                  "Independent terms are separate searches, not a Boolean equivalent, and may be biologically broader. Organisms, substrates, enzymes, metabolic processes and biotechnology applications may use different vocabulary across repositories; independent terms can expose records missed by a combined expression. Broad terms may retrieve biologically unrelated results requiring curation.")
            for r in ("proteomexchange", "metabolomics_workbench"):
                if r in repositories:
                    expressions = subject["habitat_terms"]
                    if independent_terms_valid(expressions):
                        plain[r] = expressions[:]
                        print(REPOSITORY_NAMES[r] + ": complete Step 3 list reused.")
                    else:
                        print("The complete Step 3 list is not suitable for independent searches.")
                        plain[r] = keywords(REPOSITORY_NAMES[r])
            print("Shared maximum applies per search to active additional repositories, subject to reader caps/behaviour; complete retrieval is not guaranteed.")
            scope["repo_max"] = collect_repo_max()
        else:
            print("No additional molecular repositories were selected in Step 4.")
            print("This step is not required for your current investigation.")
        subject.update(biological_question=biological_question, discovery_route="unified", epmc_optional=scope["epmc"], experimental_method_selection=guided_provenance(choice), selected_repositories=repositories)
    email = ""
    if "transcriptomics" in layers:
        print("\nNCBI asks every GEO search to give a contact address.")
        if os.environ.get("NCBI_EMAIL", "").strip():
            print("Your NCBI_EMAIL setting will be used when the search runs. It is not saved in the plan file, so")
            print("the project folder can be shared without your address.")
        else:
            print("Type it below. It is saved in the plan file, so remove that line (ncbi_email:) before sharing the")
            print("folder. To avoid saving it, type  export NCBI_EMAIL=\"your address\"  in the terminal and run the wizard again.")
            email = ask("Contact email for NCBI (GEO search)", "", True)

    plan, pubmed = build_plan(question, filing, subject, layers, sra, layer_terms, project_id, root, email,
                              scope, use_pubmed, plain)
    if question != "doi":
        selection_heading(7)
        additional = [(r, settings) for layer in ("transcriptomics", "proteomics", "metabolomics")
                      for r, settings in plan.get(layer, {}).items()]
        if not additional: print("Not required: no additional molecular repositories selected.")
        for r, settings in additional:
            print(REPOSITORY_NAMES[r] + " — actual search text:")
            for text in settings["queries"]: print("  " + text)
            print("Maximum records per search:", settings["max_records"])
    try:
        validate_plan(plan, pubmed)
    except ValueError as exc:
        raise SystemExit(f"\nThis plan would be refused by the search workflow:\n  {exc}\nNothing was written.")

    # One review and one decision; restart returns to an iterative fresh pass.
    review_plan(root, filing, project_id, question, subject, choice, sra, scope, plan, pubmed)
    while True:
        print("\nSTEP 8   FINAL DECISION AFTER YOU HAVE REVIEWED YOUR ABOVE PLAN\nAre these the searches you wish to undertake?\nY — Accept the search plan and generate the files.\nR — Restart the Wizard from Step 1 — no files will be written.\nN — Cancel — no files will be generated.")
        decision = input("Step 8 selection [Enter = Y]: ").strip().upper()
        if decision in ("", "Y"): break
        if decision == "R":
            print("Restarting from Step 1. The uncommitted plan is discarded; no files were written.")
            if question == "doi": print("Restart cannot undo the preliminary DOI network lookup; its cached information is discarded.")
            return "restart"
        if decision == "N":
            print("Cancelled. Nothing was written.")
            return
        print("Choose Y, R or N; Enter accepts Y.")
    repo_layers = [l for l in layers if l != "sra"]
    plan_path = root / "01_discovery" / "discovery_search.yaml"
    pub_path = layout.literature_dir(root, "singleomics") / "config" / "pubmed_search.yaml"
    if not pubmed:
        pub_path = None
    audit_path = root / "00_project" / "search_request_discovery.tsv"
    has_db = bool(layers)
    existing = [p for p in ((plan_path if has_db else None), pub_path, audit_path,
                            root / "00_project" / "NEXT_STEPS_discovery.md") if p and p.exists()]
    old_discovery = root / "01_discovery"
    if old_discovery.exists() and any(f.is_file() for f in old_discovery.rglob("*")) and not existing:
        print("Existing discovery outputs detected. Use a new project to preserve them. Nothing was written.")
        return
    if existing:
        print("\nThese files already exist; v3_2_6 will not overwrite them:")
        for p in existing:
            print("  ", p)
        print("Use a new project name to preserve earlier plans and curation. Nothing was written.")
        return

    # Folders come from project_layout.py, unchanged: the SRA tree if SRA is
    # searched, the multi-omics tree if any multi-omics layer is.
    # A PubMed-only project gets the same skeleton as an SRA project, so every project looks the same.
    if "sra" in layers or not repo_layers:
        layout.ensure_project_tree(root, "singleomics")
    if repo_layers:
        layout.ensure_project_tree(root, "multiomics")

    folders = [root / "00_project", root / "01_discovery"]
    if pub_path:
        folders += [pub_path.parent, Path(pubmed["pubmed"]["output"]["raw_tsv"]).parent]
    for d in folders:
        d.mkdir(parents=True, exist_ok=True)

    header = (f"# Discovery plan written by {WIZARD}\n"
              f"# Run: pixi run -e env-both run-discovery-v2 {shlex.quote(str(plan_path))}\n"
              + ("# One paper. 'mode: doi' looks up the accession numbers linked to doi_conversion.doi (results appear under sra/).\n" if question == "doi" else
                 "# Edit freely. Delete a section (search, transcriptomics, proteomics, metabolomics) to skip it.\n"
                 "# verbosity (under common_filters): how much detail pysradb returns; leave it at 3.\n"
                 "# Only the biologist-approved biological expressions are used.\n")
              +
              "# Only id and text of each query are searched; 'category' is a label for you.\n\n")
    if has_db:
        plan_path.write_text(header + yaml.safe_dump(plan, sort_keys=False, allow_unicode=True, width=120),
                             encoding="utf-8")
    if pub_path:
        pub_path.write_text(yaml.safe_dump(pubmed, sort_keys=False, allow_unicode=True, width=120),
                            encoding="utf-8")
    ctx = plan["question_context"]
    rows = [("written_by", WIZARD), ("question", question), ("project_id", project_id),
            ("filing_category", filing["category_dir"]), ("sub_environment", filing["sub_environment"]),
            ("data_layers", " | ".join(layers)),
            ("pubmed_planned", "yes" if pubmed else "no")]
    if scope:
        rows += [("pubmed_max_papers_per_search", scope["pubmed_max"] if pubmed else ""),
                 ("year_from", scope["year_from"] or ""), ("year_to", scope["year_to"] or ""),
                 ("repository_max_records", scope["repo_max"] if any(l != "sra" for l in layers) else "")]
    for key in ("search_mode", "biological_question", "discovery_route", "sequencing_objective", "doi", "habitat_terms", "places", "geography_mode", "specific_names", "taxa", "organism_mode",
                "process_terms", "positive_controls", "experimental_method_selection", "epmc_optional", "selected_repositories", "sra_queries", "geo_queries"):
        if key in ctx:
            value = ctx[key]
            rows.append((key, " | ".join(value) if isinstance(value, list) else str(value)))
    audit = plan_audit(root, filing, question, subject, choice, sra, scope, plan, pubmed)
    rows.extend((key, json.dumps(value, ensure_ascii=False)) for key, value in audit.items())
    with audit_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["field", "value"])
        writer.writerows(rows)
    next_steps = write_next_steps(root, project_id, plan_path if has_db else None, pub_path, plan)

    print("\nWritten:")
    if has_db:
        print(f"  Discovery plan : {plan_path}")
    if pub_path:
        print(f"  Shared literature plan : {pub_path}")
    print(f"  Next steps     : {next_steps}")
    print(f"  Search request : {audit_path}")
    print(render_instructions(next_step_blocks(root, project_id, plan_path if has_db else None, pub_path, plan), markdown=False))


def main():
    parser = argparse.ArgumentParser(description="discoveryflow v3_2_6 candidate: biological discovery or DOI lookup")
    parser.add_argument("--project-root", help="existing project folder <base>/<T#_category>/<sub_environment>/<project>")
    args = parser.parse_args()
    while planning_pass(args) == "restart":
        pass


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("\nStopped before the end. Nothing was written.")
        raise SystemExit(1)
