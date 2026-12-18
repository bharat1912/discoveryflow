#!/usr/bin/env python3
# ============================================================
# scripts/combined_discovery_wizard.py   (discoveryflow)
#
# One wizard, one question per project:
#   site      a place (river, hot spring ...): who is there, what are they doing
#   organism  one taxon: how does it work
#
# The biologist chooses which data layers to look for:
#   S  SRA / ENA sequencing runs   (site: shotgun metagenomes -> MAGs;
#                                   organism: isolate genomes)
#   T  transcriptomics             (GEO)
#   P  proteomics                  (PRIDE / ProteomeXchange)
#   M  metabolomics                (MetaboLights, Metabolomics Workbench)
#
# Writes (and runs nothing):
#   <project>/01_discovery/discovery_search.yaml            one plan for all layers
#   <project>/01_discovery/literature/config/pubmed_search.yaml
#   <project>/00_project/search_request_discovery.tsv       audit record
#   <project>/00_project/NEXT_STEPS_discovery.md            commands with real paths
#
# Built from the tested parts of the discoveryflow wizards (single-omics v1.2-v6,
# multi-omics v1.2). project_layout.py is used unchanged for folders and filing.
# ============================================================

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import yaml

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import helpers  # noqa: E402
import project_layout as layout  # noqa: E402

WIZARD = "combined_discovery_wizard.py (discoveryflow)"
VOCABULARY_PATH = SCRIPTS / "environment_search_vocabulary.yaml"   # optional

# Menu of platforms; values are names helpers.py understands (MGI = BGISEQ + DNBSEQ).
PLATFORM_MENU = {
    "1": ("ILLUMINA", "Illumina"),
    "2": ("MGI", "MGI / DNBSEQ / BGISEQ (common for data from India and China)"),
    "3": ("OXFORD_NANOPORE", "Oxford Nanopore"),
    "4": ("PACBIO_SMRT", "PacBio"),
    "5": ("ION_TORRENT", "Ion Torrent"),
    "6": ("LS454", "Roche 454 (older studies)"),
    "7": ("CAPILLARY", "Capillary / Sanger (older isolate genomes and clone libraries)"),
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


def choose(title, options, default):
    print("\n" + title)
    for key, label in options.items():
        print(f"  {key}. {label}")
    while True:
        value = (input(f"> [{default}] ").strip() or default).upper()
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
    if " OR " in upper and not (term.startswith("(") and term.endswith(")")):
        return f"({term})"
    if '"' in term or "(" in term or " AND " in upper:
        return term
    return f'"{term}"' if " " in term else term


def numbered(pairs, prefix):
    """[(category, text), ...] -> [{'id': 'Q001', 'category': ..., 'text': ...}, ...]"""
    return [{"id": f"{prefix}{i:03d}", "category": c, "text": t} for i, (c, t) in enumerate(pairs, 1)]


# ---------------------------------------------------------------- filing
def choose_filing(question):
    """T1-T5 and sub-environment from project_layout.py (filing; for an
    organism project it is never searched)."""
    print("\nWHERE THE PROJECT IS FILED (T1-T5)")
    if question == "organism":
        print("For an organism, choose its main environment of interest (a pathogen goes under T5).")
        print("This is filing only; it is not added to any search.")
    elif question == "doi":
        print("For a paper, choose the environment its samples came from. This is filing only;")
        print("it is not added to any search.")
    for key, env in layout.ENVIRONMENTS.items():
        examples = ", ".join(env["examples"]) or "user-defined"
        print(f"  {key}. {env['label']}  [{examples}]")
    while True:
        key = input("> [3] ").strip() or "3"
        if key in layout.ENVIRONMENTS:
            break
    env = layout.ENVIRONMENTS[key]
    category_dir = layout.category_dir_from_code(env["code"])
    print("\nSUB-ENVIRONMENT (the middle folder)")
    for i, name in enumerate(env["examples"], 1):
        print(f"  {i}. {name}")
    print("  0. Other (type your own)")
    label = None
    while True:
        value = input("> ").strip()
        if value.isdigit() and 1 <= int(value) <= len(env["examples"]):
            label = env["examples"][int(value) - 1]
            break
        if value == "0" or not env["examples"]:
            label = ask("Sub-environment name", required=True)
            break
        print("  Choose a number from the list, or 0.")
    slug = layout.sub_environment_slug(label)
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
def collect_site(filing):
    print("\nHABITAT WORDS")
    print("Words depositors use for this kind of sample, e.g. hot spring, thermal spring, river water,")
    print("activated sludge. Each word becomes its own search, so you can see what each one finds.")
    print('Exact phrases are quoted automatically; OR and brackets are allowed (bore OR borewell).')
    print("Do not put a country or region here; that comes next.")
    approved = []
    suggestions = suggested_terms(filing)
    if suggestions:
        print("\nSuggested words for this sub-environment (none is selected unless you choose it):")
        for i, term in enumerate(suggestions, 1):
            print(f"  {i:>2}. {term}")
        while True:
            raw = input("Numbers separated by commas, A for all, Enter for none: ").strip()
            if not raw:
                break
            if raw.upper() == "A":
                approved = suggestions[:]
                break
            picks = [p.strip() for p in raw.split(",") if p.strip()]
            if picks and all(p.isdigit() and 1 <= int(p) <= len(suggestions) for p in picks):
                approved = [suggestions[int(p) - 1] for p in picks]
                break
            print("  Use numbers such as 1,3,5 or A.")
    approved = dedup(approved + lines("\nYour own habitat words"))
    moved, moved_places = [], []
    for term in list(approved):
        if looks_like_name(term):
            pick = choose(
                f'"{term}" looks like a name (capital letters). WHERE SHOULD IT GO?',
                {"1": "Specific name: searched on its own (a basin, field, project, institution)",
                 "2": "Place: a country, region or town. Never searched on its own (it would match "
                      "every study that mentions it); used to narrow, or to check locations afterwards",
                 "3": "Keep as a habitat word"}, "1")
            if pick == "3":
                continue
            approved.remove(term)
            (moved if pick == "1" else moved_places).append(term)
    if not approved and not moved:
        raise SystemExit("No habitat words given, so there is nothing to search. Nothing was written.")

    print("\nPLACES (optional)")
    print("Countries, regions, basins or towns, with other spellings on separate lines.")
    print("A place is never searched on its own (that would match every study mentioning it).")
    if moved_places:
        print("Already added: " + "; ".join(moved_places))
    places = dedup(moved_places + lines("Places"))
    geography = "worldwide"
    if places:
        options = {"1": "Worldwide habitat searches only; check sample locations afterwards (recommended)",
                   "2": "Habitat AND each place (narrower; can miss records that do not name the place)",
                   "3": "Both of the above (more searches, more duplicates)"}
        geography = {"1": "worldwide", "2": "place_restricted", "3": "both"}[
            choose("HOW SHOULD PLACES BE USED?", options, "1")]

    print("\nSPECIFIC NAMES (optional)")
    print("A named spring, field, basin, project or institution, e.g. Surat Basin, Talaroo.")
    print("Each is searched on its own, because a rare name is already specific.")
    if moved:
        print("Already added: " + "; ".join(moved))
    names = dedup(moved + lines("Specific names"))
    if not approved and not names:
        raise SystemExit("No habitat words or names given, so there is nothing to search. Nothing was written.")
    taxa, organism_mode = collect_site_organisms()
    subject = {"habitat_terms": approved, "suggested_terms": suggestions, "places": places,
               "geography_mode": geography, "specific_names": names}
    if taxa:
        subject["taxa"] = taxa
        subject["organism_mode"] = organism_mode
    return subject


def collect_site_organisms():
    """Optional: narrow a site question to an organism (the intersection of the two)."""
    print("\nORGANISM AT THIS SITE (optional)")
    print("Leave empty for a plain site question. Give a taxon (e.g. Pseudomonas) to find studies that")
    print("mention BOTH the habitat and the organism. SRA does not record which organisms are inside a")
    print("metagenome, so this finds studies that name the organism (titles, descriptions, sample names,")
    print("or an organism label), not every metagenome that happens to contain it.")
    taxa = lines("Organism names")
    if not taxa:
        return [], "none"
    options = {"1": "Intersection only: habitat AND organism",
               "2": "Habitat searches, plus the intersection (recommended)",
               "3": "Habitat searches, the organism on its own, and the intersection"}
    mode = {"1": "intersect", "2": "site_and_intersect", "3": "all"}[
        choose("WHICH SEARCHES?", options, "2")]
    return taxa, mode


def normalise_doi(raw):
    """'https://doi.org/10.1/x', 'doi:10.1/x' or '10.1/x' -> '10.1/x'; None if it is not a DOI."""
    doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", raw.strip(), flags=re.IGNORECASE)
    doi = doi.strip().rstrip(".,;")
    return doi if re.match(r"^10\.\d{4,9}/\S+$", doi) else None


def collect_doi():
    print("\nPAPER (DOI)")
    print("The DOI of one published paper. The workflow reads the paper's full text from PubMed Central")
    print("and lists the data accessions it quotes (SRA, GEO, BioProject ...). No search words are needed.")
    print("It only works for papers that are in PubMed Central. One DOI per project: for another paper,")
    print("run the wizard again.")
    while True:
        doi = normalise_doi(ask("DOI (e.g. 10.1038/s41564-017-0012-7)", required=True))
        if doi:
            return {"doi": doi}
        print("  That does not look like a DOI. It starts 10. then digits, a slash and a code.")


def collect_organism():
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
    print("A place is never searched on its own. It narrows the LITERATURE search only (organism AND place);")
    print("the SRA and other database searches use the organism alone, because depositors seldom write the")
    print("country in the title. Sample locations can be checked afterwards (summarise-sra-places).")
    places = dedup(lines("Places"))
    geography = "worldwide"
    if places:
        options = {"1": "Organism and words only; places are not searched",
                   "2": "Organism AND place, and organism AND word AND place (narrower)",
                   "3": "Both of the above (more searches, more duplicates)"}
        geography = {"1": "worldwide", "2": "place_restricted", "3": "both"}[
            choose("HOW SHOULD PLACES BE USED IN PUBMED?", options, "3")]
    return {"taxa": taxa, "process_terms": processes, "places": places, "geography_mode": geography}


def subject_queries(question, subject):
    """(category, text) pairs used for SRA (site) and the repositories."""
    pairs = []
    if question == "site":
        mode = subject["geography_mode"]
        if mode in ("worldwide", "both") or not subject["places"]:
            pairs += [("habitat", quote_term(t)) for t in subject["habitat_terms"]]
        if mode in ("place_restricted", "both") and subject["places"]:
            pairs += [("habitat_AND_place", f"{quote_term(t)} AND {quote_term(p)}")
                      for t in subject["habitat_terms"] for p in subject["places"]]
        pairs += [("specific_name", quote_term(n)) for n in subject["specific_names"]]
        taxa, organism_mode = subject.get("taxa", []), subject.get("organism_mode", "none")
        if taxa and organism_mode != "none":
            # habitat AND organism, same pattern as habitat AND place. Places are not multiplied in.
            both = [("habitat_AND_taxon", f"{quote_term(t)} AND {quote_term(o)}")
                    for t in subject["habitat_terms"] + subject["specific_names"] for o in taxa]
            if organism_mode == "intersect":
                pairs = both
            else:
                pairs += both
            if organism_mode == "all":
                pairs += [("taxon", quote_term(o)) for o in taxa]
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
PUBMED_DEFAULT_MAX = 500
REPO_DEFAULT_MAX = 100


def collect_sources(question):
    """One menu for the databases AND PubMed, so the mode is visible: PubMed only (L), PubMed plus
    databases (L with S/T/P/M), or databases only (S/T/P/M without L)."""
    print("\nWHAT TO SEARCH")
    print("Two different kinds of search. Choose either one or both; each gives different files.")
    print("\n  MOLECULAR DATA: is the data deposited, and where? (finds studies and runs you can download)")
    for key, (_, label) in LAYERS.items():
        print(f"    {key}. {label}")
    print("\n  PAPERS: who has studied this, and what did they deposit? (finds papers and the accessions they quote)")
    print("    L. PubMed: papers about your subject (they can quote accessions a database search would miss)")
    print("\n  A. Everything above")
    print("Examples: L = papers only;  S,L = SRA and papers;  S,T = SRA and GEO without papers.")
    default = "S,L" if question == "site" else "A"
    valid = list(LAYERS) + ["L"]
    while True:
        raw = (input(f"Letters separated by commas [{default}]: ").strip() or default).upper()
        keys = valid if raw == "A" else [k.strip() for k in raw.split(",") if k.strip()]
        if keys and all(k in valid for k in keys):
            keys = list(dict.fromkeys(keys))
            return [LAYERS[k][0] for k in keys if k != "L"], "L" in keys
        print("  Use letters from the list, e.g. L, S,L or A.")


def outputs_summary(layers, use_pubmed):
    """Plain statement of which of the two kinds of search was chosen and which files each gives."""
    lines = []
    if layers:
        files = []
        if "sra" in layers:
            files.append("sra/combined/*_all_results.tsv, then summarise-sra makes *_review_studies.tsv and *_review_experiments.tsv")
        if any(l != "sra" for l in layers):
            files.append("multiomics/combined/*_multiomics_results.tsv")
        lines.append("Molecular data : searched (" + ", ".join(layers) + ")")
        lines.append("                 gives " + "; ".join(files))
    else:
        lines.append("Molecular data : not searched")
    if use_pubmed:
        lines.append("Papers         : searched (PubMed)")
        lines.append("                 gives literature/pubmed/pubmed_unique.tsv, then accession_review.tsv and references.ris (Zotero)")
    else:
        lines.append("Papers         : not searched")
    return lines


def mode_label(layers, use_pubmed):
    if layers and use_pubmed:
        return "PubMed plus databases (" + ", ".join(layers) + ")"
    if layers:
        return "databases only (" + ", ".join(layers) + ")"
    return "PubMed only"


def collect_years():
    print("\nPUBLICATION YEARS (optional)")
    print("Applied to PubMed and GEO, and offered as the default for SRA. PRIDE, MetaboLights and")
    print("Metabolomics Workbench cannot filter by date; check the years when you review their results.")
    while True:
        year_from = ask_year("First year (Enter = no limit)")
        year_to = ask_year("Last year (Enter = no limit)")
        if not (year_from and year_to) or year_from <= year_to:
            return {"year_from": year_from, "year_to": year_to}
        print("  The first year is after the last year. Try again.")


def collect_pubmed_max():
    print("\nSETTINGS: PUBMED")
    print("Most papers returned per PubMed search. PubMed's own total for each search is recorded next to the")
    print("number fetched, so you can see if a search was cut short. PubMed allows at most 10000 per search.")
    return ask_int("Maximum papers per PubMed search", PUBMED_DEFAULT_MAX, 1, 10000)


def collect_repo_max():
    print("\nSETTINGS: GEO, PRIDE, METABOLOMICS")
    return ask_int("Maximum records per search", REPO_DEFAULT_MAX, 1, 10000)


def collect_paper_terms(question, layers):
    """Papers about data types that are NOT searched in a database (a PubMed-only wish)."""
    others = [(k, v) for k, v in LAYERS.items() if v[0] != "sra" and v[0] not in layers]
    if not others:
        return {}
    print("\nPAPERS ABOUT OTHER DATA TYPES (optional)")
    print("Find papers about data you are NOT searching in a database; each word is combined with your subject")
    print("in PubMed only. The papers may quote accessions you can follow up. Enter for none.")
    for key, (_, label) in others:
        print(f"  {key}. {label}")
    keys = [k for k, _ in others]
    while True:
        raw = input("Letters separated by commas [none]: ").strip().upper()
        picks = [p.strip() for p in raw.split(",") if p.strip()]
        if all(p in keys for p in picks):
            break
        print("  Use letters from the list, e.g. T or T,P.")
    terms = {}
    for key in dict.fromkeys(picks):
        layer = LAYERS[key][0]
        base = LAYER_TERMS[question][layer]
        extra = ask(f"Extra words for {layer} besides '{base}', comma-separated, e.g. RNA-seq (Enter for none)")
        terms[layer] = dedup([base] + [t.strip() for t in extra.split(",") if t.strip()])
    return terms


def collect_sra_settings(question, scope=None):
    route = "shotgun metagenomes (reads for MAGs)" if question == "site" else "isolate genomes"
    print(f"\nSRA SEARCH SETTINGS ({route})")
    print("Each platform runs as a separate search for every query.")
    for key, (_, label) in PLATFORM_MENU.items():
        print(f"  {key}. {label}")
    default_platforms = "1,2" if question == "site" else "1,3,4,7"
    if question == "organism":
        print("Isolate genomes are often long-read (PacBio, Nanopore), older ones 454 (6) or Sanger (7): a")
        print("platform you leave out is never searched, so its records cannot be found.")
    while True:
        raw = input(f"Numbers separated by commas [{default_platforms}]: ").strip() or default_platforms
        picks = [p.strip() for p in raw.split(",") if p.strip()]
        if picks and all(p in PLATFORM_MENU for p in picks):
            platforms = helpers.validate_platforms([PLATFORM_MENU[p][0] for p in picks])
            break
        print("  Use numbers from the list, e.g. 1,2.")

    source_default = "METAGENOMIC" if question == "site" else "GENOMIC"
    source = choose("LIBRARY SOURCE (how the depositor classified the sample)",
                    {"1": "METAGENOMIC: community DNA from an environment",
                     "2": "GENOMIC: DNA from an isolate or one organism",
                     "3": "METATRANSCRIPTOMIC: community RNA from an environment",
                     "4": "TRANSCRIPTOMIC: RNA from an isolate or one organism",
                     "5": "No restriction"},
                    "1" if source_default == "METAGENOMIC" else "2")
    strategy = choose("LIBRARY STRATEGY",
                      {"1": "WGS: shotgun reads (needed for MAGs and genome assembly)",
                       "2": "AMPLICON: marker genes such as 16S (community composition only, no MAGs)",
                       "3": "RNA-Seq: RNA reads (use with a METATRANSCRIPTOMIC or TRANSCRIPTOMIC source)",
                       "4": "No restriction"}, "1")
    filters = {"max": None, "verbosity": 3}
    while True:
        value = ask("Maximum records returned per query and platform", "500", True)
        if value.isdigit() and int(value) > 0:
            filters["max"] = int(value)
            break
        print("  Use a positive whole number.")
    if source != "5":
        filters["source"] = {"1": "METAGENOMIC", "2": "GENOMIC",
                             "3": "METATRANSCRIPTOMIC", "4": "TRANSCRIPTOMIC"}[source]
    if strategy != "4":
        filters["strategy"] = {"1": "WGS", "2": "AMPLICON", "3": "RNA-Seq"}[strategy]
    while True:
        default_dates = ""
        if scope and (scope["year_from"] or scope["year_to"]):
            default_dates = (f"01-01-{scope['year_from'] or 1990}:31-12-{scope['year_to'] or datetime.now().year}")
        dates = ask("Publication dates dd-mm-yyyy:dd-mm-yyyy (Enter = no limit)", default_dates)
        if not dates or helpers.DATE_RE.match(dates):
            break
        print("  Write it like 01-01-2015:31-12-2026.")
    if dates:
        filters["publication-date"] = dates

    print("\nKNOWN RECORDS TO CHECK (optional, recommended)")
    print("Accessions you know should be found (e.g. SRX1122679, PRJNA291107).")
    print("They are not searched; they are kept so you can check the search reaches real data.")
    controls = lines("Accessions")
    return {"platforms": platforms, "common_filters": filters, "positive_controls": controls}


def collect_layer_terms(question, layers):
    terms = {}
    multi = [l for l in layers if l != "sra"]
    if not multi:
        return terms
    print("\nLITERATURE WORDS FOR EACH DATA TYPE")
    print("PubMed gets your subject combined with a word for each data type chosen.")
    for layer in multi:
        base = LAYER_TERMS[question][layer]
        extra = ask(f"Extra words for {layer} besides '{base}', comma-separated (Enter for none)")
        terms[layer] = dedup([base] + [t for t in extra.split(",") if t.strip()])
    return terms


# ---------------------------------------------------------------- build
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
               scope=None, use_pubmed=True):
    if question == "doi":
        return build_doi_plan(filing, subject, project_id, root)
    pairs = subject_queries(question, subject)
    if not pairs:
        raise SystemExit("No searches could be built from your answers. Nothing was written.")
    texts = [t for _, t in pairs]          # NCBI syntax: SRA and GEO
    if question == "site":
        plain = plain_terms(subject["habitat_terms"] + subject["specific_names"])
    else:
        plain = plain_terms(subject["taxa"])   # these repositories cannot combine taxon AND process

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
            "search_mode": mode_label(layers, use_pubmed),
            "pubmed_searched": use_pubmed,
            **subject,
        },
    }
    scope = scope or {"pubmed_max": PUBMED_DEFAULT_MAX, "year_from": None, "year_to": None,
                      "repo_max": REPO_DEFAULT_MAX}
    if "transcriptomics" in layers:
        plan["ncbi_email"] = email

    if "sra" in layers:
        # Site: habitat queries. Organism: the taxon only (process words would hide genomes).
        if question == "site":
            sra_pairs = pairs
        else:
            sra_pairs = [("taxon", quote_term(t)) for t in subject["taxa"]]
        plan["question_context"]["positive_controls"] = sra["positive_controls"]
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
        geo_texts = [f"({t}) AND {years}" if years else t for t in texts]
        plan["transcriptomics"] = {"geo": {"database": "gds", "queries": geo_texts,
                                           "max_records": scope["repo_max"]}}
    if "proteomics" in layers:
        plan["proteomics"] = {"proteomexchange": {
            "endpoint": REPOSITORY_ENDPOINTS["proteomexchange"], "queries": plain, "max_records": scope["repo_max"]}}
    if "metabolomics" in layers:
        plan["metabolomics"] = {
            "metabolomics_workbench": {"endpoint": REPOSITORY_ENDPOINTS["metabolomics_workbench"],
                                       "queries": plain, "max_records": scope["repo_max"]},
            "metabolights": {"endpoint": REPOSITORY_ENDPOINTS["metabolights"],
                             "queries": plain, "max_records": scope["repo_max"]},
        }
    plan["user_selection"] = {"approved_studies": []}
    if not use_pubmed:
        return plan, None

    # PubMed: the subject searches, plus subject AND data-type word for each
    # multi-omics layer (subject = habitat words or taxa, without place pairs).
    lit = list(pairs)
    if question == "organism" and subject.get("places") and subject.get("geography_mode") in ("place_restricted", "both"):
        placed = []
        for t in subject["taxa"]:
            for p in subject["places"]:
                placed.append(("taxon_AND_place", f"{quote_term(t)} AND {quote_term(p)}"))
                for w in subject["process_terms"]:
                    placed.append(("taxon_AND_process_AND_place",
                                   f"{quote_term(t)} AND {quote_term(w)} AND {quote_term(p)}"))
        lit = placed if subject["geography_mode"] == "place_restricted" else lit + placed
    base_subjects = subject["habitat_terms"] if question == "site" else subject["taxa"]
    for layer, words in layer_terms.items():
        for s in base_subjects:
            for w in words:
                lit.append((f"subject_AND_{layer}", f"{quote_term(s)} AND {quote_term(w)}"))
    lit_root = layout.literature_dir(root, "singleomics")
    pubmed = {
        "literature_context": {"question": question, "data_layers": layers,
                               "filing_category_dir": filing["category_dir"]},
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
pixi run -e env-both python scripts/resolve_doi_accessions.py --identifiers {sra / 'project_data' / 'doi_identifiers.tsv'}
```

then run each plan it prints. The paper itself is in the PubMed table, so it can go to Zotero.
A DOI with a typo, or a paper that is not in PubMed Central, gives a row of dashes (the script says which).
"""
    if has_sra:
        review = f"""
## 4. Review the SRA results

The combined table has hundreds of columns and repeats a record for every query that found it.
Make a short review copy (the original is not changed):

```bash
pixi run -e env-single python scripts/summarise_sra_results.py --results {sra / 'combined' / (project_id + '_all_results.tsv')}
```

Start with `..._review_studies.tsv` (one row per study). Records flagged DERIVED_MAG are genomes
assembled from someone else's metagenome, not the reads you want.
"""
    if plan_path:
        discovery_line = f"- Discovery plan (all data layers): `{plan_path}`\n"
        run_block = (f"pixi run -e env-both check-discovery {plan_path}     # shows what would run; searches nothing\n"
                     f"pixi run -e env-both run-discovery   {plan_path} 2\n")
    else:
        discovery_line = "- No database was chosen, so there is no discovery plan: this project is PubMed and Zotero only.\n"
        run_block = ""
    after_edit = ("" if not plan_path else """
## After editing a plan

Snakemake reuses results that already exist. After changing a query, platform or filter, delete
`intermediate/`, `logs/`, `manifests/` and `combined/` in the `sra/` or `multiomics/` folder first.
""")
    pub_line = (f"- PubMed plan: `{pub_path}`\n" if pub_path
                else "- PubMed was not searched (you answered no). Run the wizard again to add it.\n")
    pub_cmd = f"pixi run pubmed-search {pub_path}\n" if pub_path else ""
    pub_result = (f"- PubMed: `{lit / 'pubmed' / 'pubmed_unique.tsv'}`" if pub_path else "")
    text = f"""# Next steps: {project_id} ({plan['question']} question)

Written by {WIZARD} on {datetime.now().strftime('%d %B %Y')}. **Nothing has been searched yet.**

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
{"" if (plan_path or not pub_path) else chr(10) + "Next for the papers: `pubmed-extract-accessions` lists data accessions quoted in them, and `zotero-export` sends chosen papers to Zotero. To add a database later, run the wizard again." + chr(10)}{review}
{after_edit}"""
    out = root / "00_project" / "NEXT_STEPS_discovery.md"
    out.write_text(text, encoding="utf-8")
    return out


# ---------------------------------------------------------------- main
def main():
    parser = argparse.ArgumentParser(description="discoveryflow: write one discovery plan for a site or an organism.")
    parser.add_argument("--project-root", help="existing project folder <base>/<T#_category>/<sub_environment>/<project>")
    args = parser.parse_args()

    print("=" * 78)
    print("BIOLOGY-FIRST DISCOVERY WIZARD (discoveryflow)")
    print("Writes search plans only. Nothing is searched or downloaded.")
    print("=" * 78)

    q = choose("WHAT IS YOUR QUESTION ABOUT?",
               {"1": "A SITE or habitat: who is there and what are they doing (e.g. a river, a hot spring)",
                "2": "An ORGANISM: how does this taxon work (e.g. Fervidobacterium)",
                "3": "A PAPER: find the data accessions of one published paper (by DOI)"}, "1")
    question = {"1": "site", "2": "organism", "3": "doi"}[q]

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
        subject, layers, sra, layer_terms = collect_doi(), ["sra"], None, {}
        use_pubmed, scope = True, None
    else:
        subject = collect_site(filing) if question == "site" else collect_organism()
        layers, use_pubmed = collect_sources(question)
        print(f"\nMODE: {mode_label(layers, use_pubmed)}")
        scope = {"pubmed_max": None, "repo_max": REPO_DEFAULT_MAX, **collect_years()}
        layer_terms = {}
        if use_pubmed:
            scope["pubmed_max"] = collect_pubmed_max()
            layer_terms = {**collect_layer_terms(question, layers), **collect_paper_terms(question, layers)}
        sra = collect_sra_settings(question, scope) if "sra" in layers else None
        if any(l != "sra" for l in layers):
            scope["repo_max"] = collect_repo_max()
    email = ""
    if "transcriptomics" in layers:
        email = ask("Contact email for NCBI (GEO search)", os.environ.get("NCBI_EMAIL", ""), True)

    if not args.project_root:
        print("\nPROJECT NAME AND LOCATION")
        if question == "doi":
            default = slugify("doi_" + subject["doi"].split("/", 1)[1], "doi_project")
            prompt = "Project name (named for the paper, e.g. smith_2020)"
        elif question == "site":
            default = slugify("_".join(subject["places"] or subject["specific_names"])
                              or filing["sub_environment"], "site_project")
            prompt = "Project name (named for the site or study)"
        else:
            default = slugify(subject["taxa"][0], "organism_project")
            prompt = "Project name (named for the organism)"
        project_id = slugify(ask(prompt, default, True))
        base = ask("Projects base folder", os.environ.get("BIOLOGY_FIRST_PROJECTS_ROOT", ""), True)
        root = layout.build_project_root(Path(base).expanduser().resolve(),
                                         filing["category_dir"], filing["sub_environment"], project_id)

    plan, pubmed = build_plan(question, filing, subject, layers, sra, layer_terms, project_id, root, email,
                              scope, use_pubmed)
    try:
        validate_plan(plan, pubmed)
    except ValueError as exc:
        raise SystemExit(f"\nThis plan would be refused by the search workflow:\n  {exc}\nNothing was written.")

    # ---------------- final review
    print("\n" + "=" * 78)
    print("FINAL PLAN (nothing has been searched)")
    print("=" * 78)
    print(f"Question       : {question}")
    print(f"Mode           : {mode_label(layers, use_pubmed) if question != 'doi' else 'one paper (DOI)'}")
    if question != "doi":
        for line in outputs_summary(layers, use_pubmed):
            print(line)
    print(f"Project folder : {root}")
    print(f"Filed under    : {filing['category_dir']} / {filing['sub_environment']}"
          + ("   (filing only, not searched)" if question == "organism" else ""))
    print(f"Data to find   : {'the accessions quoted in the paper' if question == 'doi' else (', '.join(layers) or 'none (PubMed and Zotero only)')}")
    if question == "doi":
        print(f"Paper DOI      : {plan['doi_conversion']['doi']}")
        print("Runs           : pysradb doi-to-identifiers (one lookup; nothing is downloaded)")
    if "search" in plan:
        s = plan["search"]
        print(f"\nSRA searches ({len(s['queries'])} queries x {len(s['platforms'])} platform(s) = "
              f"{len(s['queries']) * len(s['platforms'])} searches):")
        for item in s["queries"]:
            print(f"  {item['id']}  {item['text']}")
        print(f"  platforms: {', '.join(s['platforms'])}")
        if question == "organism" and s["common_filters"].get("strategy") == "AMPLICON":
            print("  NOTE: AMPLICON finds marker-gene (16S) studies, not genomes. Choose WGS to find genome reads.")
        print(f"  filters  : {s['common_filters']}")
    repo_layers = [l for l in layers if l != "sra"]
    if "transcriptomics" in plan:
        print("\nGEO searches (NCBI syntax, same as SRA):")
        for t in plan["transcriptomics"]["geo"]["queries"]:
            print(f"  {t}")
    others = [l for l in ("proteomics", "metabolomics") if l in plan]
    if others:
        plain_list = next(iter(plan[others[0]].values()))["queries"]
        print(f"\n{' and '.join(others).capitalize()} searches (plain words; these repositories "
              "do not understand quotes, AND or places):")
        for t in plain_list:
            print(f"  {t}")
    if scope:
        years = (f"{scope['year_from'] or 'any'} to {scope['year_to'] or 'any'}"
                 if (scope["year_from"] or scope["year_to"]) else "no limit")
        print(f"\nPublication years : {years}")
        if "search" in plan:
            print(f"  SRA dates       : {plan['search']['common_filters'].get('publication-date', 'no limit')}")
        if "transcriptomics" in plan:
            print(f"  GEO             : up to {scope['repo_max']} records per search"
                  + (", years added to each search" if year_range(scope) else ""))
        if others:
            print(f"  {' and '.join(others).capitalize()} : up to {scope['repo_max']} records per search; "
                  "these repositories cannot filter by year")
    if pubmed:
        cf = pubmed["pubmed"]["common_filters"]
        print(f"\nPubMed searches: {len(pubmed['pubmed']['queries'])}  "
              f"(up to {cf['max_results']} papers each"
              + (f", years {cf.get('year_from', 'any')} to {cf.get('year_to', 'any')}" if ('year_from' in cf or 'year_to' in cf) else "")
              + ")")
        for item in pubmed["pubmed"]["queries"]:
            print(f"  {item['id']}  {item['text']}")
    else:
        print("\nPubMed          : not searched (you answered no)")

    if not yes_no("\nWrite these plans?", True):
        print("Cancelled. Nothing was written.")
        return

    plan_path = root / "01_discovery" / "discovery_search.yaml"
    pub_path = layout.literature_dir(root, "singleomics") / "config" / "pubmed_search.yaml"
    if not pubmed:
        pub_path = None
    audit_path = root / "00_project" / "search_request_discovery.tsv"
    has_db = bool(layers)
    existing = [p for p in ((plan_path if has_db else None), pub_path, audit_path,
                            root / "00_project" / "NEXT_STEPS_discovery.md") if p and p.exists()]
    if existing:
        print("\nThese files already exist and would be replaced:")
        for p in existing:
            print("  ", p)
        if not yes_no("Replace them?", False):
            print("Cancelled. Nothing was written.")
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
              f"# Run: pixi run -e env-both run-discovery {plan_path}\n"
              + ("# One paper. 'mode: doi' runs pysradb doi-to-identifiers on doi_conversion.doi.\n" if question == "doi" else
                 "# Edit freely. Delete a section (search, transcriptomics, proteomics, metabolomics) to skip it.\n")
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
            ("pubmed_searched", "yes" if pubmed else "no")]
    if scope:
        rows += [("pubmed_max_papers_per_search", scope["pubmed_max"] if pubmed else ""),
                 ("year_from", scope["year_from"] or ""), ("year_to", scope["year_to"] or ""),
                 ("repository_max_records", scope["repo_max"] if any(l != "sra" for l in layers) else "")]
    for key in ("search_mode", "doi", "habitat_terms", "places", "geography_mode", "specific_names", "taxa", "organism_mode",
                "process_terms", "positive_controls"):
        if key in ctx:
            value = ctx[key]
            rows.append((key, " | ".join(value) if isinstance(value, list) else str(value)))
    audit_path.write_text("field\tvalue\n" + "".join(f"{k}\t{v}\n" for k, v in rows), encoding="utf-8")
    next_steps = write_next_steps(root, project_id, plan_path if has_db else None, pub_path, plan)

    print("\nWritten:")
    if has_db:
        print(f"  Discovery plan : {plan_path}")
    if pub_path:
        print(f"  PubMed plan    : {pub_path}")
    print(f"  Next steps     : {next_steps}")
    if has_db:
        print("\nNext: read the plan, then from the discoveryflow folder run")
        print(f"  pixi run -e env-both check-discovery {plan_path}")
    if pub_path and not has_db:
        print("\nNext: read the PubMed plan, then from the discoveryflow folder run")
        print(f"  pixi run pubmed-search {pub_path}")
    elif pub_path:
        print(f"  pixi run pubmed-search {pub_path}")
    print("Nothing has been searched.")


if __name__ == "__main__":
    main()
