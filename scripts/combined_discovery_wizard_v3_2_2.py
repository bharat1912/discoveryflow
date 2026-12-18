#!/usr/bin/env python3
# ============================================================
# scripts/combined_discovery_wizard_v3_2_2.py   (discoveryflow, revised wizard)
#
# Experimental v3, phase 1: unified biological discovery. V1 and V2 unchanged.
# Legacy question: site is retained solely for runner compatibility.
# Biological question and approved query expressions are separate.
# Experimental method selection; single-pair SRA presets; GEO retains Boolean queries;
# user-entered plain terms for remaining archives; optional Europe PMC extraction.
# Phase 2 (multiple paired SRA filters) is not implemented.
# Writes plans only; uses unchanged existing workflows.
# ============================================================

from __future__ import annotations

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

WIZARD = "combined_discovery_wizard_v3_2_2.py (discoveryflow)"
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
        value = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip() or default
        if value or not required:
            return value
        print("  An answer is needed here.")


def yes_no(prompt, default=False):
    value = input(f"{prompt} {'[Y/n]' if default else '[y/N]'}: ").strip().lower()
    return default if not value else value.startswith("y")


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
        value = (input(f"> [{default}] " if default else "> ").strip() or (default or "")).upper()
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
    print(prompt + " (one per line; blank line ends)")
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
        key = input("> ").strip()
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
            value = input("> ").strip()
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


def edit_expressions(subject):
    """Retain order; update subset references by expression, then regenerate output IDs."""
    result = {**subject, "habitat_terms": subject["habitat_terms"][:]}
    while True:
        words = result["habitat_terms"]
        for i, text in enumerate(words, 1): print(f"Q{i:03d}: {text}")
        action = choose("Expression editing", {"M":"Modify one", "A":"Add one", "R":"Remove one", "K":"Keep and return"}, "K")
        if action == 'K': return result
        index = None
        if action in ('M','R'):
            raw = ask("Query identifier (e.g. Q001)", required=True).upper()
            if not re.fullmatch(r"Q[0-9]+", raw) or not 1 <= int(raw[1:]) <= len(words):
                print("Choose an existing query identifier."); continue
            index = int(raw[1:])-1
        if action == 'R':
            if len(words) == 1: print("Keep at least one biological expression."); continue
            old = words.pop(index)
            for key in ('sra_queries','geo_queries','pubmed_queries','metabolights_queries'):
                if key in result: result[key] = [x for x in result[key] if x != old]
        else:
            try:
                text = ask("Expression", words[index] if index is not None else "", True)
                validate_boolean(text)
                if text in words and (index is None or words[index] != text):
                    raise ValueError("That expression already exists.")
            except ValueError as exc: print("Suspected syntax error:", exc); continue
            if index is None: words.append(text)
            else:
                old = words[index]; words[index] = text
                for key in ('sra_queries','geo_queries','pubmed_queries','metabolights_queries'):
                    if key in result: result[key] = [text if x == old else x for x in result[key]]
        print("Query identifiers are renumbered in list order; repository selections follow their expressions.")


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
    print("Enter one expression per line; blank line finishes. ")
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
    print("\nYOUR COMPLETE SEARCH EXPRESSIONS")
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
    step(3, "THE PAPER (DOI)")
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
PUBMED_DEFAULT_MAX = 5000   # PubMed allows at most 10000 per search; a search is quick, reading the papers is the cost
REPO_DEFAULT_MAX = 500      # GEO, PRIDE, MetaboLights, Metabolomics Workbench: small volumes, not asked, edit max_records in the plan


SCOPES = {
    "A": ([], "Papers only"),
    "B": (["sra"], "Papers + sequencing reads"),
    "C": (["sra", "transcriptomics", "proteomics", "metabolomics"], "Papers + reads + other omics"),
}


METHODS = {
    "1": ("Genome sequencing of individual organisms", ["sra"]),
    "2": ("Shotgun metagenomic sequencing", ["sra"]),
    "3": ("Amplicon sequencing", ["sra"]),
    "4": ("Transcriptomics, metatranscriptomics and other functional genomics", ["sra", "transcriptomics"]),
    "5": ("Proteomics and metaproteomics", ["proteomics"]),
    "6": ("Metabolomics", ["metabolomics"]),
}
TITLES = {1:"WHAT IS YOUR QUESTION ABOUT?", 2:"WHERE THE PROJECT IS FILED", 3:"CONSTRUCT YOUR BIOLOGICAL SEARCH EXPRESSIONS", 4:"SELECT MOLECULAR DATA TYPES AND ASSOCIATED DATABASES", 5:"PUBLICATION DATES AND LITERATURE SEARCH SETTINGS", 6:"SRA LIBRARY AND SEQUENCING PLATFORM SETTINGS", 7:"ADDITIONAL MOLECULAR REPOSITORY SEARCH SETTINGS"}

def collect_scope(question, previous=None):
    step(4,TITLES[4])
    print("PubMed literature discovery is ON by default; it uses Step 3 expressions independently.")
    print("Select the molecular data types you wish to discover.")
    for k,(name,ls) in METHODS.items(): print(f"  {k}. {name} ({layer_names(ls)})")
    print("Enter numbers separated by commas. Blank = no molecular data (initial entry).")
    while True:
        raw = input("Molecular data selection" + (f" [{previous or 'none'}; 0 clears]" if previous is not None else "") + ": ").strip()
        if not raw and previous is not None: raw=previous
        if raw == "0" and previous is not None: raw=""
        picks=dedup([x.strip() for x in raw.split(",")])
        if any(x not in METHODS for x in picks): print("Use listed numbers only."); continue
        layers=dedup([l for x in picks for l in METHODS[x][1]])
        repos=[r for r,l in REPOSITORY_LAYERS.items() if l in layers]
        print("Molecular data types:", "; ".join(METHODS[x][0] for x in picks) or "None")
        print("Associated molecular databases:", repository_names(repos) or "None")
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
        lines.append("Papers         : planned (PubMed)")
        lines.append("                 gives literature/pubmed/pubmed_unique.tsv; export to Zotero (optional accession extraction)")
    else:
        lines.append("Papers         : not searched")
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
        return "PubMed papers plus " + names
    if layers:
        return names + " only (no PubMed)"
    return "PubMed papers only"


def collect_years(previous=None):
    step(5, TITLES[5])
    print("Your selected endpoints are preserved. Repository date fields and missing-endpoint fallbacks differ.")
    print("PubMed uses publication dates; Workbench filters release dates. See the README date guidance.")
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
    print("\nSETTINGS: PUBMED (papers)")
    print("Maximum papers returned per PubMed search. Searching is quick (200 papers per request), so a high")
    print("number costs little; the cost is reading them. PubMed's own total for each search is recorded next to")
    print("the number fetched, so you can see if a search was cut short. PubMed allows at most 10,000 per search.")
    print("When a search is cut short, PubMed gives the newest papers first, so a small maximum holds the latest papers.")
    return ask_int("Maximum papers per PubMed search", PUBMED_DEFAULT_MAX, 1, 10000)


def collect_repo_max():
    print("\nSETTINGS: GEO, PRIDE, METABOLOMICS")
    return ask_int("Maximum records per search", REPO_DEFAULT_MAX, 1, 10000)


def default_layer_terms(question, layers):
    """Literature words for each data type, set automatically: the subject AND the word, in PubMed."""
    return {l: [LAYER_TERMS[question][l]] for l in layers if l != "sra"}


def choose_query_subset(subject, repository, previous=None):
    expressions=subject['habitat_terms']
    print(f"Select approved expressions for {repository}; A = all; Enter retains previous selection.")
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


def edit_filing(previous, edit):
    key=previous['tier_key']
    if edit in ('2','2A'):
        selected=choose("2A. Filing category",{k:e['label'] for k,e in layout.ENVIRONMENTS.items()},key)
        if selected==key and edit=='2A': return previous.copy()
        key=selected
    env=layout.ENVIRONMENTS[key]
    # A category change always asks for the dependent sub-environment explicitly.
    print("2B. Sub-environment for",env['label'])
    for i,label in enumerate(env['examples'],1): print(f"{i}. {label}")
    print("0. Other (type your own)")
    while True:
        raw=input("Selection"+(" [Enter retains]" if key==previous['tier_key'] else "")+": ").strip()
        if not raw and key==previous['tier_key']: return previous.copy()
        if raw=='0': label=ask("Sub-environment name",required=True)
        elif raw.isdigit() and 1<=int(raw)<=len(env['examples']): label=env['examples'][int(raw)-1]
        else: print("Choose a listed number or 0."); continue
        slug=layout.sub_environment_slug(label)
        if other_tier_listing(slug,key) is not None:
            print("That sub-environment belongs to another category; select a compatible name here."); continue
        return {'tier_key':key,'tier_code':env['code'],'tier_label':env['label'],
                'category_dir':layout.category_dir_from_code(env['code']),
                'sub_environment_label':label,'sub_environment':slug}


def collect_other_omics_words(question, subject):
    step(7, "NON-BOOLEAN SEARCH TERMS — PRIDE AND METABOLOMICS")
    print("This workflow uses plain independent search terms for these repositories. Enter your own terms; no automatic conversion.")
    while True:
        words=dedup(lines("Plain search terms"))
        if words and not any(re.search(r'\b(?:AND|OR|NOT)\b|["()]', w, re.I) for w in words): return words
        print("Enter at least one plain term without Boolean operators, quotes or parentheses.")


def review_biology(biological_question, subject, choice, scope, sra, plain, layers):
    step(8, "REVIEW YOUR BIOLOGICAL QUESTION AND SEARCH STRATEGY")
    print("Biological question:", biological_question)
    print("Approved Boolean expressions:")
    for term in subject["habitat_terms"]:
        print("  ", unified_query(term))
    print("Discovery scope:", choice, repository_names(subject["selected_repositories"]) if layers else "Literature only")
    print("Years:", scope["year_from"] or "any", "to", scope["year_to"] or "any")
    print("Optional Europe PMC:", "Yes" if scope.get("epmc") else "No")
    print("Maximum papers per query:", scope["pubmed_max"])
    for repository, key in (("SRA","sra_queries"),("GEO","geo_queries")):
        if key in subject: print(f"{repository} expressions:", "; ".join(subject[key]))
    if sra:
        print("SRA platforms:", ", ".join(sra["platforms"]))
        print("SRA filters:")
        for k,v in sra["common_filters"].items(): print(f"  {k}: {v}")
        print("Known accessions:", ", ".join(sra["positive_controls"]) or "none")
    if plain is not None:
        print("Non-Boolean terms:", "; ".join(plain))
    print("Do these searches answer your biological question?")
    options = {"1": "Continue to final plan", "2": "Reconsider biological question and reconstruct searches",
               "3": "Revise Boolean expressions", "4": "Revise discovery scope and technical settings"}
    if any(l in layers for l in ("proteomics", "metabolomics")):
        options["5"] = "Revise non-Boolean terms"
    options["0"] = "Cancel without writing plans"
    return choose("Review decision", options, "1")


SOURCES={"1":"METAGENOMIC","2":"GENOMIC","3":"METATRANSCRIPTOMIC","4":"TRANSCRIPTOMIC","5":None}
STRATEGIES={"1":"WGS","2":"AMPLICON","3":"RNA-Seq","4":None}

def recommended(choice):
    picks=[x for x in choice.split(",") if x in ("1","2","3","4")]
    pairs={"1":("GENOMIC","WGS"),"2":("METAGENOMIC","WGS"),"3":(None,"AMPLICON"),"4":(None,None)}
    return tuple(next(iter(v)) if len(v)==1 else None for v in [{pairs[x][i] for x in picks} for i in (0,1)])

def filter_menu(kind, current=None, editing=True):
    options=SOURCES if kind=="source" else STRATEGIES
    label="6A. LIBRARY SOURCE" if kind=="source" else "6B. LIBRARY STRATEGY"
    key=choose(label,{k:v or f"All library { 'sources' if kind=='source' else 'strategies'} (no {kind} filter)" for k,v in options.items()},next(k for k,v in options.items() if v==current) if editing else None)
    return options[key]

def platform_labels(platforms):
    return [label for code,label in PLATFORM_MENU.values() if set(helpers.validate_platforms([code])) & set(platforms)]

def platform_input(previous=None):
    print("\n6C. SEQUENCING PLATFORMS")
    for k,(_,label) in PLATFORM_MENU.items(): print(f"  {k}. {label}")
    print("  A. All sequencing platforms\n  B. All platforms except Sanger (capillary sequencing)")
    print("NOTE: Read accuracy and error profiles vary by technology generation (e.g. PacBio CLR vs HiFi). See README for assembly implications.")
    while True:
        raw=input("Platform selection [" + ("keep previous" if previous else "B") + "]: ").strip().upper()
        if not raw and previous: return previous
        raw=raw or "B"
        picks=list(PLATFORM_MENU) if raw=="A" else list(PLATFORM_MENU)[:6] if raw=="B" else [p.strip() for p in raw.split(",")]
        if picks and all(p in PLATFORM_MENU for p in picks): return helpers.validate_platforms([PLATFORM_MENU[p][0] for p in picks])
        print("Use listed numbers, A or B.")

def known_controls(previous=None):
    if previous is not None:
        print("Previous accessions:", ", ".join(previous) or "None")
        action=choose("6E. KNOWN DATASET ACCESSIONS",{"1":"Retain","2":"Replace","3":"Clear"},"1")
        if action=="1": return previous
        if action=="3": return []
    elif not yes_no("6E. Do you have known SRA accessions to check?",False): return []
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
    step(6,TITLES[6])
    print("Typical starting combinations (not exhaustive or mandatory biological rules):")
    print("Investigation                              Library source       Strategy")
    for row in (("Environmental shotgun metagenomics","METAGENOMIC","WGS"),
                ("Individual organism genome sequencing","GENOMIC","WGS"),
                ("Environmental community gene expression","METATRANSCRIPTOMIC","RNA-Seq"),
                ("Individual organism gene expression","TRANSCRIPTOMIC","RNA-Seq"),
                ("Environmental amplicon investigation","METAGENOMIC","AMPLICON")):
        print(f"  {row[0]:42} {row[1]:20} {row[2]}")
    print("SRA source and strategy are independently assigned metadata fields; submitted metadata can be inconsistent.")
    print("Choose the biological filters explicitly. One shared source/strategy pair applies to all SRA expressions.")
    print("Use separate search plans for distinct SRA investigations requiring different pairs.")
    f = dict(previous['common_filters']) if previous else {"max":5000,"verbosity":3}
    for k in ('source','strategy'):
        v = filter_menu(k, f.get(k), editing=previous is not None)
        f.pop(k,None)
        if v: f[k] = v
    warn_unrestricted(f)
    platforms = platform_input(previous['platforms'] if previous else None)
    f['max'] = ask_int("6D. Maximum records per expression and platform",f['max'],1,10000000)
    result = {"platforms":platforms,"common_filters":f,
              "positive_controls":known_controls(previous['positive_controls'] if previous else None),
              "objective":previous['objective'] if previous else "Inherited from Step 4; technical filters individually editable"}
    if scope: sync_dates(result,scope)
    return result


def warn_unrestricted(filters):
    if not filters.get('source') and not filters.get('strategy'):
        print("Warning: unrestricted source and strategy may retrieve molecular records unrelated to the intended sequencing investigation.")

def keywords(repo,previous=None):
    print(f"\n{repo}: enter independent words or phrases, one per line; blank finishes. No Boolean operators.")
    if previous is not None: print("Previous:","; ".join(previous),"(blank retains)")
    while True:
        words=lines("Search words or phrases")
        if not words and previous: return previous
        if words and not any(re.search(r'\b(?:AND|OR|NOT)\b|["()]',w,re.I) for w in words): return words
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
    return sizes


def write_next_steps(root, project_id, plan_path, pub_path, plan):
    """plan_path is None for a PubMed-only project (no database chosen); pub_path is None when PubMed is off."""
    sra = root / "01_discovery" / "sra"
    multi = root / "01_discovery" / "multiomics"
    lit = layout.literature_dir(root, "singleomics")
    has_sra = "search" in plan
    is_doi = plan["question"] == "doi"
    review = ""
    if is_doi:
        review = f"""
## 4. Use the accessions

`doi_identifiers.tsv` lists what the paper quotes: PubMed and PMC numbers, and SRA, GEO or BioProject
accessions. A paper often quotes only a BioProject or a few runs, but listing the runs of a study needs a
study number (SRP). This finds it and writes one ready-to-run plan per study:

```bash
pixi run -e env-both python scripts/resolve_doi_accessions.py --identifiers {shlex.quote(str(sra / 'project_data' / 'doi_identifiers.tsv'))}
```

then run each plan it prints. The paper itself is in the PubMed table, so it can go to Zotero.
A DOI with a typo, or a paper that is not in PubMed Central, gives a row of dashes (the script says which).
"""
    if has_sra:
        places_note = (f"\n\nTo also see whether each sample's recorded location matches places you name, list the places under `places:` "
                       f"in `{plan_path.name}` and run `pixi run summarise-sra-places <the same table> {shlex.quote(str(plan_path))}` instead.") \
            if (plan.get("question") == "site" and plan_path) else ""
        review = f"""
## 4. Review the SRA results

The combined table has hundreds of columns and repeats a record for every query that found it.
Make a short review copy (the original is not changed):

```bash
pixi run summarise-sra {shlex.quote(str(sra / 'combined' / (project_id + '_all_results.tsv')))}
```

Start with `..._review_studies.tsv` (one row per study). Records flagged DERIVED_MAG may represent derived records; verify their origin and suitability. Retain all original metadata.{places_note}
"""
    if any(k in plan for k in ("transcriptomics", "proteomics", "metabolomics")):
        review += f"""
## Review other molecular repositories

```bash
pixi run multiomics-inventory {shlex.quote(str(root / '01_discovery'))}
```

Examine the inventory and dataset review, preserve unselected records and mark only
suitable datasets for acquisition. Do not regenerate review tables over existing decisions.
"""
    papers = ""
    if pub_path:
        zot = lit / "zotero"
        unique = lit / "pubmed" / "pubmed_unique.tsv"
        rec = root / "01_discovery" / "reconciliation" / "accession_review.tsv"
        papers = f"""
## Literature review and Zotero

Read the complete bibliographic TSV `{unique}`. Export all publications for reading
(not molecular download approval), then import either RIS or NBIB into Zotero:

```bash
pixi run python scripts/literature/export_pubmed_zotero.py --input {shlex.quote(str(unique))} --ris-output {shlex.quote(str(zot / 'references_all.ris'))} --nbib-output {shlex.quote(str(zot / 'references_all.nbib'))} --force
```

Read relevant papers and inspect repository metadata before approving downloads.
Preserve unselected records and existing curation decisions.
"""
        if plan.get("question_context", {}).get("epmc_optional", False):
            papers += f"""
Optional accession extraction (incomplete evidence; verify against publications):

```bash
pixi run pubmed-extract-accessions {shlex.quote(str(unique))} {shlex.quote(str(rec))}
```
"""
    if plan_path:
        discovery_line = f"- Discovery plan (all data layers): `{plan_path}`\n"
        run_block = (f"pixi run -e env-both check-discovery-v2 {shlex.quote(str(plan_path))}   # shows what would run; searches nothing\n"
                     f"pixi run -e env-both run-discovery-v2 {shlex.quote(str(plan_path))} 2\n")
    else:
        discovery_line = "- No database was chosen, so there is no discovery plan: this project is PubMed and Zotero only.\n"
        run_block = ""
    after_edit = ("" if not plan_path else """
## After editing a plan

Snakemake reuses results that already exist. After changing a query, platform or filter, use a new project or archive existing results and curation before rerunning. Do not delete review records.
""")
    pub_line = (f"- PubMed plan: `{pub_path}`\n" if pub_path
                else "- PubMed was not searched (you answered no). Run the wizard again to add it.\n")
    pub_cmd = f"pixi run pubmed-search {shlex.quote(str(pub_path))}\n" if pub_path else ""
    pub_result = (f"- PubMed: `{lit / 'pubmed' / 'pubmed_unique.tsv'}`" if pub_path else "")
    acquisition = ""
    if has_sra or any(k in plan for k in ("transcriptomics", "proteomics", "metabolomics")):
        acquisition = f"""
## Curate and verify before downloading

Read the relevant papers and inspect study, experiment and dataset records. In the existing
review TSVs enter `approved` in `download_decision` for wanted records; use `reject` for
records you have ruled out and leave other records blank. Do not delete unapproved rows.
An approved SRA study selects its experiments unless an experiment is explicitly rejected
(derived records are normally excluded unless specifically approved). For narrower selection,
leave the study unapproved and approve individual experiments.
The current script accepts `approved`, not the literal word `agreed`.
After curation, prepare the acquisition plan (repository lookups, no molecular data downloaded):

```bash
pixi run download-plan {shlex.quote(str(root / '01_discovery'))}
```

Inspect `acquire/download_plan.tsv`, including run accessions, sizes and status. Only then,
if you choose to proceed, run the acquisition command:

```bash
pixi run -e env-acquire download-get {shlex.quote(str(root / '01_discovery'))}
```

You may revisit the review TSVs and change decisions later. Preserve copies before regenerating
review files or plans. Incremental acquisition and run-level review need further validation.
"""
    text = f"""# Next steps: {project_id}

Written by {WIZARD} on {datetime.now().strftime('%d %B %Y')}. **No discovery workflow has been executed.** {"DOI mode performed a preliminary lookup." if is_doi else ""}

Mode: **{plan['question_context'].get('search_mode', 'one paper (DOI)')}**

Project folder: `{root}`

## 1. Read and edit before running

{discovery_line}{pub_line}
- Record of what you asked: `{root / '00_project' / 'search_request_discovery.tsv'}`

## 2. Run (from the discoveryflow folder)

```bash
{run_block}{pub_cmd}```

## 3. Where the results appear

{"- SRA: `" + str(sra / 'combined') + "`" if has_sra else ""}
{"- Paper accessions: `" + str(sra / 'project_data' / 'doi_identifiers.tsv') + "`" if is_doi else ""}
{"- Multi-omics: `" + str(multi / 'combined') + "`" if any(k in plan for k in ('transcriptomics', 'proteomics', 'metabolomics')) else ""}
{pub_result}

The searches only list records. Nothing is downloaded. You decide what to keep.
{"" if (plan_path or not pub_path) else chr(10) + "See the literature review and Zotero section below. To add a repository later, use a new project to preserve prior results." + chr(10)}{review}{papers}
{acquisition}{after_edit}"""
    out = root / "00_project" / "NEXT_STEPS_discovery.md"
    import re as _re
    text = _re.sub(r"\n[ \t]+(\S)", lambda m: "\n" + m.group(1) if not m.group(1) in "-*0123456789`" else m.group(0), text)
    text = _re.sub(r"\n{3,}", "\n\n", text)
    out.write_text(text, encoding="utf-8")
    return out



# ---------------------------------------------------------------- main
def main():
    parser = argparse.ArgumentParser(description="discoveryflow v3.2.2: unified biological discovery plan or DOI lookup.")
    parser.add_argument("--project-root", help="existing project folder <base>/<T#_category>/<sub_environment>/<project>")
    args = parser.parse_args()

    print("=" * 78)
    print("BIOLOGY-FIRST DISCOVERY WIZARD v3.2.2 (experimental)")
    print("Writes search plans only; DOI mode makes a preliminary PubMed lookup. No molecular data downloaded.")
    print("=" * 78)

    step(1, "WHAT IS YOUR QUESTION ABOUT?")
    q = choose("Choose one", {"1": "Biological question (organism, environment, process or geography)",
                               "2": "One published paper (DOI)"}, "1")
    # Legacy 'site' is a compatibility marker only, not a biological classification.
    question = "site" if q == "1" else "doi"
    biological_question = question_text() if q == "1" else ""

    if args.project_root:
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
            print("The project folder sits inside the sub-environment folder, so the two names can look alike")
            print("(.../geothermal_hot_springs/geothermal_hot_springs). Name the project for your own site or study.")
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
            print("Say no to stop; v3.2.2 does not overwrite existing plans.")
            if yes_no(f"Use {free}?", True):
                project_id = free
                root = layout.build_project_root(base_path, filing["category_dir"], filing["sub_environment"], project_id)

    plain = None
    if question == "doi":
        layers, sra, layer_terms = ["sra"], None, {}
        use_pubmed, scope = True, None
        print("\nSTEP 8 — REVIEW DOI-DIRECTED DISCOVERY")
        print("DOI:", subject['doi'])
        print("Project:", root)
        print("Plans: DOI accession lookup and PubMed literature; no molecular acquisition.")
        if choose("Review decision", {"1":"Continue to final plan", "0":"Cancel without writing"}, "1") == "0":
            print("Cancelled. Nothing was written."); return
    else:
        subject = collect_site(filing)
        use_pubmed = True
        layer_terms = {}
        choice,layers,repositories=collect_scope(question)
        scope={"repo_max":REPO_DEFAULT_MAX,**collect_years(),"pubmed_max":collect_pubmed_max()}
        scope["epmc"]=yes_no("Extract additional accessions using Europe PMC?",False)
        sra=collect_sra_settings(question,scope,choice) if "sra" in layers else None
        plain={}
        sra_cache=sra
        def repo_settings():
            if any(l!="sra" for l in layers):
                step(7,TITLES[7])
                for r in ("geo","metabolights"):
                    if r in repositories: print(REPOSITORY_NAMES[r]+": "+"; ".join(subject.get(r+"_queries",subject["habitat_terms"])))
                for r in ("proteomexchange","metabolomics_workbench"):
                    if r in repositories and r not in plain: plain[r]=keywords(REPOSITORY_NAMES[r])
                print(f"Maximum records per other repository search: {scope['repo_max']}")
        repo_settings()
        while True:
            subject.update(biological_question=biological_question,discovery_route="unified",epmc_optional=scope["epmc"] and use_pubmed,experimental_method_selection=choice,selected_repositories=repositories)
            for r in (["pubmed"] if use_pubmed else []) + repositories:
                if r not in ("pubmed","sra","geo","metabolights"): continue
                key=r+"_queries"
                if key in subject and not subject[key]:
                    print(REPOSITORY_NAMES.get(r, "PubMed") + ": the selected expressions were removed; choose a nonempty subset.")
                    subject[key]=choose_query_subset(subject,r)
            sync_dates(sra,scope)
            print("\n"+"="*78+"\nSTEP 8 — REVIEW AND EDIT YOUR DISCOVERY SEARCH PLAN\n"+"="*78)
            step(1,TITLES[1]); print(biological_question)
            step(2,TITLES[2]); print(f"2A. Category: {filing['tier_label']}\n2B. Sub-environment: {filing['sub_environment']}\n2C. Project name: {project_id}\n2D. Base directory: {root.parents[2]}")
            print("3A. Repository expression subsets; 4B. Customise compatible repositories")
            for r in (["pubmed"] if use_pubmed else [])+repositories:
                if r in ("pubmed","sra","geo","metabolights"):
                    print(REPOSITORY_NAMES.get(r,"PubMed")+": "+"; ".join(subject.get(r+"_queries",subject["habitat_terms"])))
            step(3,TITLES[3]); print("\n".join(f"Q{i:03d}: {v}" for i,v in enumerate(subject["habitat_terms"],1)))
            step(4,TITLES[4]); print("4A. Literature discovery: PubMed", "ON" if use_pubmed else "OFF"); print("Molecular data types:", "; ".join(METHODS[x][0] for x in choice.split(",") if x) or "None"); print("Associated molecular databases:",repository_names(repositories) or "None")
            step(5,TITLES[5]); print(f"5A. Publication years: {scope['year_from'] or 'any'} to {scope['year_to'] or 'any'}")
            if use_pubmed: print(f"5B. Maximum PubMed papers: {scope['pubmed_max']}\n5C. Europe PMC extraction: {'ON' if scope['epmc'] else 'OFF'}")
            step(6,TITLES[6])
            if sra:
                f=sra["common_filters"]; print(f"6A. Library source: {f.get('source','All library sources')}\n6B. Library strategy: {f.get('strategy','All library strategies')}\n6C. Sequencing platforms:")
                for label in platform_labels(sra["platforms"]): print("    "+label)
                print(f"6D. Maximum records: {f['max']}\n6E. Known accessions: {', '.join(sra['positive_controls']) or 'None'}\nPublication years: inherited from Step 5\nExpressions: inherited from Step 3")
            else: print("Not applicable.")
            step(7,TITLES[7])
            if any(l!="sra" for l in layers):
                for r in repositories:
                    if r=="sra": continue
                    print(REPOSITORY_NAMES[r]+": "+("; ".join(subject.get(r+"_queries",subject["habitat_terms"])) if r in ("geo","metabolights") else "; ".join(plain[r])))
                print(f"7C. Maximum records per search: {scope['repo_max']}")
                if "proteomexchange" in repositories: print("7A. Edit PRIDE keywords")
                if "metabolomics_workbench" in repositories: print("7B. Edit Metabolomics Workbench keywords")
            else: print("Not applicable.")
            print("\nAre these the searches you wish to undertake?\nEnter a step or setting number to edit. Enter continues; 0 cancels.")
            edit=input("Selection: ").strip().upper()
            if not edit:
                if not use_pubmed and not layers: print("Select at least one search."); continue
                break
            if edit=="0": print("Cancelled. Nothing was written."); return
            if edit=="1": biological_question=question_text(biological_question)
            elif edit in ("2","2A","2B","2C","2D") and not args.project_root:
                base_path=root.parents[2]
                if edit in ("2","2A","2B"): filing=edit_filing(filing,edit)
                if edit in ("2","2C"): project_id=slugify(ask("2C. Project name",project_id,True))
                if edit in ("2","2D"):
                    candidate=Path(ask("2D. Projects base folder",str(base_path),True)).expanduser()
                    program_dir=Path(__file__).resolve().parent.parent
                    if not candidate.is_absolute() or candidate.resolve()==program_dir or program_dir in candidate.resolve().parents: print("Invalid base; previous retained.")
                    else: base_path=candidate.resolve()
                root=layout.build_project_root(base_path,filing["category_dir"],filing["sub_environment"],project_id)
            elif edit=="3": subject=edit_expressions(subject)
            elif edit=="4A": use_pubmed=yes_no("Include PubMed literature discovery?",use_pubmed)
            elif edit=="4":
                if sra: sra_cache=sra
                old_choice,old_layers,old_repositories=choice,layers,repositories
                choice,layers,repositories=collect_scope(question,choice)
                if choice==old_choice: layers,repositories=old_layers,old_repositories
                sra = sra_cache if "sra" in repositories else None
                if "sra" in repositories and sra is None: sra=collect_sra_settings(question,scope,choice)
                repo_settings()
            elif edit=="4B":
                if sra: sra_cache=sra
                compatible=dedup([r for x in choice.split(",") if x for r,l in REPOSITORY_LAYERS.items() if l in METHODS[x][1]])
                repositories=edit_repositories(compatible,repositories,use_pubmed)
                layers=dedup([REPOSITORY_LAYERS[r] for r in repositories])
                sra=sra_cache if "sra" in repositories else None
                if "sra" in repositories and sra is None: sra=collect_sra_settings(question,scope,choice)
                repo_settings()
            elif edit=="3A":
                available=(["pubmed"] if use_pubmed else [])+[r for r in repositories if r in ("sra","geo","metabolights")]
                if available:
                    r=choose("Repository expression subset",{str(i):REPOSITORY_NAMES.get(r,"PubMed") for i,r in enumerate(available,1)})
                    r=available[int(r)-1]; subject[r+"_queries"]=choose_query_subset(subject,r,subject.get(r+"_queries",subject["habitat_terms"]))
                else: print("No selected repository accepts these Boolean expressions.")
            elif edit in ("5","5A"): scope.update(collect_years(scope))
            elif edit=="5B" and use_pubmed: scope["pubmed_max"]=ask_int("5B. Maximum PubMed papers",scope["pubmed_max"],1,10000)
            elif edit=="5C" and use_pubmed: scope["epmc"]=yes_no("5C. Europe PMC extraction?",scope["epmc"])
            elif edit=="6" and sra: sra=collect_sra_settings(question,scope,choice,sra)
            elif edit in ("6A","6B") and sra:
                k="source" if edit=="6A" else "strategy"; f=sra["common_filters"]; v=filter_menu(k,f.get(k)); f.pop(k,None)
                if v: f[k]=v
                warn_unrestricted(f)
            elif edit=="6C" and sra: sra["platforms"]=platform_input(sra["platforms"])
            elif edit=="6D" and sra: sra["common_filters"]["max"]=ask_int("6D. Maximum records",sra["common_filters"]["max"],1,10000000)
            elif edit=="6E" and sra: sra["positive_controls"]=known_controls(sra["positive_controls"])
            elif edit=="7" and any(l!="sra" for l in layers):
                for r in ("proteomexchange","metabolomics_workbench"):
                    if r in repositories: plain[r]=keywords(REPOSITORY_NAMES[r],plain[r])
                scope["repo_max"]=ask_int("7C. Maximum records",scope["repo_max"],1,10000)
            elif edit in ("7A","7B"):
                r="proteomexchange" if edit=="7A" else "metabolomics_workbench"
                if r in repositories: plain[r]=keywords(REPOSITORY_NAMES[r],plain[r])
                else: print("Repository not selected.")
            elif edit=="7C" and any(l!="sra" for l in layers): scope["repo_max"]=ask_int("7C. Maximum records",scope["repo_max"],1,10000)
            else: print("Setting not applicable or invalid.")
        scope["epmc"]=scope["epmc"] and use_pubmed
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
    try:
        validate_plan(plan, pubmed)
    except ValueError as exc:
        raise SystemExit(f"\nThis plan would be refused by the search workflow:\n  {exc}\nNothing was written.")

    # ---------------- final review
    print("\n"+"="*78+"\nSTEP 9 — YOUR FINAL LITERATURE AND MOLECULAR DATA DISCOVERY PLAN\n"+"="*78)
    def section(title): print("\n"+title+"\n"+"-"*78)
    section("I. PROJECT LOCATION"); print(root)
    section("II. LITERATURE DISCOVERY")
    if pubmed:
        print("PubMed")
        for item in pubmed["pubmed"]["queries"]: print(f"  {item['id']}: {item['text']}")
        
        for k,v in pubmed["pubmed"]["common_filters"].items(): print(f"  {k.replace('_',' ')}: {v}")
        if scope: print("Europe PMC:", "ON" if scope["epmc"] else "OFF")
    else: print("Not selected.")
    section("III. MOLECULAR DATA DISCOVERY")
    repo_layers=[l for l in layers if l!="sra"]
    if question=="doi": print("DOI accession lookup:",subject["doi"])
    if "search" in plan:
        search=plan["search"]; print("SRA")
        for item in search["queries"]: print(f"  {item['id']}: {item['text']}")
        for k,v in search["common_filters"].items(): print(f"  {k}: {v}")
        print("  Sequencing platforms:")
        for label in platform_labels(search["platforms"]): print("    "+label)
        print(f"  {len(search['queries'])} expressions x {len(search['platforms'])} SRA platform identifiers")
        print("  Known controls:",", ".join(sra["positive_controls"]) or "None")
    for layer in ("transcriptomics","proteomics","metabolomics"):
        for r,settings in plan.get(layer,{}).items():
            print("\n"+REPOSITORY_NAMES[r]); print("\n".join("  "+t for t in settings["queries"])); print("  Maximum records:",settings["max_records"])
    if scope: print(f"\nPublication years: {scope['year_from'] or 'any'} to {scope['year_to'] or 'any'}")
    if not layers: print("No molecular data selected.")
    section("IV. SEARCH PLAN SUMMARY")
    sizes=plan_size(plan,pubmed,scope)
    for label,count in sizes: print(f"  {count:>5}  {label}")
    print("Total planned searches/requests (logical counts):",sum(c for _,c in sizes)+(1 if question=="doi" else 0))
    print("Logical counts exclude HTTP pagination and retries; limits may terminate searches early.")
    print("No discovery workflow has run.")
    if question=="doi": print("DOI mode performed a preliminary lookup.")
    section("V. FILES TO BE GENERATED BY THE WIZARD")
    if layers: print("01_discovery/discovery_search.yaml")
    if pubmed: print("01_discovery/literature/config/pubmed_search.yaml")
    print("00_project/NEXT_STEPS_discovery.md\n00_project/search_request_discovery.tsv")
    section("VI. EXPECTED OUTPUTS AFTER SEARCH AND POST-PROCESSING")
    if pubmed: print("Literature: PubMed bibliographic TSV, Zotero RIS and NBIB exports.")
    if "search" in plan: print("Molecular data: SRA combined results and study/experiment review tables.")
    if repo_layers: print("Molecular data: other repository combined results, inventory and review tables.")
    if question=="doi": print("DOI accession identifiers and optional study retrieval plans.")
    if not yes_no("\nWrite these plans?",True): print("Cancelled. Nothing was written."); return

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
        print("\nThese files already exist; v3.2.2 will not overwrite them:")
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
    audit_path.write_text("field\tvalue\n" + "".join(f"{k}\t{str(v).replace(chr(9), chr(32)).replace(chr(10), chr(32))}\n" for k, v in rows), encoding="utf-8")
    next_steps = write_next_steps(root, project_id, plan_path if has_db else None, pub_path, plan)

    print("\nWritten:")
    if has_db:
        print(f"  Discovery plan : {plan_path}")
    if pub_path:
        print(f"  PubMed plan    : {pub_path}")
    print(f"  Next steps     : {next_steps}")
    D_dir = root / "01_discovery"

    def sh(path):
        return shlex.quote(str(path))

    is_doi_q = plan["question"] == "doi"
    lit_dir = layout.literature_dir(root, "singleomics")
    cmds = []
    if has_db:
        cmds.append(("Check the plan (a rehearsal: it searches nothing)", f"pixi run -e env-both check-discovery-v2 {sh(plan_path)}"))
        cmds.append(("Search the databases (this is when the internet is used; NCBI_EMAIL must be set)", f"pixi run -e env-both run-discovery-v2 {sh(plan_path)} 2"))
    if has_db and is_doi_q:
        cmds.append(("Turn the accessions the paper quotes into study numbers (after the search has finished)",
                     f"pixi run resolve-doi {sh(D_dir / 'sra' / 'project_data' / 'doi_identifiers.tsv')}"))
    if pub_path:
        cmds.append(("Search PubMed for the papers", f"pixi run pubmed-search {sh(pub_path)}"))
    if has_db and "search" in plan:
        cmds.append(("Make the SRA results readable (after the database search has finished)",
                     f"pixi run summarise-sra {sh(D_dir / 'sra' / 'combined' / (project_id + '_all_results.tsv'))}"))
    if repo_layers:
        cmds.append(("Prepare other-omics inventory and review", 'pixi run multiomics-inventory "$D"'))
    if pub_path and not is_doi_q and scope.get("epmc", False):
        rec = D_dir / "reconciliation" / "accession_review.tsv"
        cmds.append(("List the data accessions that the papers quote (takes a few minutes)",
                     f"pixi run pubmed-extract-accessions {sh(lit_dir / 'pubmed' / 'pubmed_unique.tsv')} {sh(rec)}"))
    if pub_path:
        cmds.append(("Export all publications to Zotero for reading (not data approval)",
                     f"pixi run python scripts/literature/export_pubmed_zotero.py --input {sh(lit_dir / 'pubmed' / 'pubmed_unique.tsv')} --ris-output {sh(lit_dir / 'zotero' / 'references_all.ris')} --nbib-output {sh(lit_dir / 'zotero' / 'references_all.nbib')} --force"))
    print("\nNEXT. First set two shortcuts for this project. Copy both lines, paste them into the terminal and press Enter:")
    print(f'  export R={shlex.quote(str(root))}')
    print('  export D="$R/01_discovery"')
    print("\nThen, from the discoveryflow folder, run these one at a time, in this order:")
    for i, (what, cmd) in enumerate(cmds, 1):
        print(f"  {i}. {what}")
        print(f"       {cmd}")
    print(f"\nEvery step, with its explanation and the later steps (review, Zotero), is in:\n  {next_steps}")
    print("Search plans only; no molecular data have been downloaded.")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("\nStopped before the end. Nothing was written.")
        raise SystemExit(1)
