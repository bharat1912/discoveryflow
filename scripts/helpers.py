# ============================================================
# scripts/helpers.py
# Utility and validation functions for Snakefile_SRAsearch.smk
# Design target: pysradb 2.5.1
#
# Changes (2026-10-13):
#   - All pysradb platforms accepted (adds BGISEQ, LS454, CAPILLARY,
#     ABI_SOLID, COMPLETE_GENOMICS, HELICOS).
#   - DNBSEQ (newer MGI runs), ELEMENT (AVITI) and ULTIMA: pysradb's own
#     --platform check does not know these, so they are added to the query
#     text as "<NAME>[Platform]" instead (SRA and GEO only).
#   - Friendly platform names: MGI (= BGISEQ + DNBSEQ), ROCHE_454/454,
#     NANOPORE/ONT, PACBIO, SANGER, AVITI, etc.
#   - Values (dates, strategy, source, selection, layout, mbases, ...) are
#     checked with pysradb's own rules BEFORE the search runs, so a typo
#     stops the workflow with a clear message instead of pysradb printing an
#     error and exiting without an output file.
#   - YAML keys may use "_" or "-" (publication_date == publication-date).
#   - run-description allowed; "true"/"yes" strings accepted for switches.
#   - ENA queries containing AND/OR/quotes/[tags] are refused, because
#     pysradb sends ENA queries as a plain title phrase.
# ============================================================

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any, Iterable


ALLOWED_DATABASES = {"sra", "ena", "geo"}
ALLOWED_SEARCH_FLAGS = {
    "db",
    "query",
    "accession",
    "organism",
    "layout",
    "mbases",
    "publication-date",
    "platform",
    "selection",
    "source",
    "strategy",
    "title",
    "detailed",
    "run-description",
    "max",
    "verbosity",
    "geo-query",
    "geo-dataset-type",
    "geo-entry-type",
}
SWITCH_FLAGS = {"detailed", "run-description"}
# Options where pysradb would join several values into one string; a list
# here is always a mistake, so it is refused with an explanation.
SINGLE_VALUE_FLAGS = {
    "layout", "mbases", "publication-date", "platform", "selection",
    "source", "strategy", "accession", "max", "verbosity", "db",
    "geo-dataset-type", "geo-entry-type",
}

# Platforms pysradb 2.5.1 accepts through --platform.
PYSRADB_PLATFORMS = {
    "ILLUMINA",
    "ION_TORRENT",
    "OXFORD_NANOPORE",
    "PACBIO_SMRT",
    "BGISEQ",             # MGI/BGI: BGISEQ-50/500 and many MGISEQ runs
    "LS454",              # Roche 454
    "CAPILLARY",          # Sanger
    "ABI_SOLID",
    "COMPLETE_GENOMICS",
    "HELICOS",
}
# Platforms NCBI/ENA use that pysradb 2.5.1 does not know. These are added
# to the query text as "<NAME>[Platform]" (works for --db sra and geo).
# DNBSEQ confirmed against NCBI on 2026-10-13 (returned DNBSEQ-T7 runs).
QUERY_TAG_PLATFORMS = {
    "DNBSEQ",             # MGI DNBSEQ-G400 / G50 / T7
    "ELEMENT",            # Element AVITI (not yet tested against NCBI)
    "ULTIMA",             # Ultima UG 100 (not yet tested against NCBI)
}
APPROVED_PLATFORMS = PYSRADB_PLATFORMS | QUERY_TAG_PLATFORMS

# Friendly names -> official platform name(s).
PLATFORM_ALIASES = {
    "MGI": ["BGISEQ", "DNBSEQ"],
    "MGI_DNBSEQ": ["BGISEQ", "DNBSEQ"],
    "BGI": ["BGISEQ"],
    "MGISEQ": ["BGISEQ"],
    "454": ["LS454"],
    "ROCHE": ["LS454"],
    "ROCHE_454": ["LS454"],
    "NANOPORE": ["OXFORD_NANOPORE"],
    "ONT": ["OXFORD_NANOPORE"],
    "PACBIO": ["PACBIO_SMRT"],
    "ION": ["ION_TORRENT"],
    "IONTORRENT": ["ION_TORRENT"],
    "SOLID": ["ABI_SOLID"],
    "SANGER": ["CAPILLARY"],
    "AVITI": ["ELEMENT"],
}

PROJECT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
QUERY_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
_DATE = r"(0[1-9]|[12][0-9]|3[01])-(0[1-9]|1[012])-(19|20)[0-9]{2}"
DATE_RE = re.compile(rf"^{_DATE}(:{_DATE})?$")
ENA_UNSUPPORTED_RE = re.compile(r'\bAND\b|\bOR\b|\bNOT\b|"|\[|\(')


def slugify(values: Any) -> str:
    """Create a safe, filesystem-friendly name from a string or iterable."""
    if isinstance(values, (list, tuple, set)):
        text = "_".join(map(str, values))
    else:
        text = str(values)
    text = re.sub(r"[^\w\-]+", "_", text)
    return re.sub(r"_+", "_", text.strip("_"))


def validate_identifier(value: str, *, kind: str = "identifier") -> str:
    """Validate project/query identifiers used in paths and filenames."""
    pattern = PROJECT_ID_RE if kind == "project" else QUERY_ID_RE
    if not pattern.fullmatch(str(value)):
        raise ValueError(
            f"Invalid {kind} identifier {value!r}. Use letters, numbers, '_' or '-'."
        )
    return str(value)


def _platform_key(platform: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(platform).strip().upper())


def expand_platform(platform: Any) -> list[str]:
    """Return the official platform name(s) for one YAML entry."""
    key = _platform_key(platform)
    if key in APPROVED_PLATFORMS:
        return [key]
    if key in PLATFORM_ALIASES:
        return list(PLATFORM_ALIASES[key])
    raise ValueError(
        f"Unsupported platform {platform!r}. Approved values: "
        + ", ".join(sorted(APPROVED_PLATFORMS))
        + ". Friendly names: "
        + ", ".join(sorted(PLATFORM_ALIASES))
    )


def validate_platforms(platforms: Iterable[str]) -> list[str]:
    """Validate, expand friendly names and de-duplicate, preserving order."""
    if isinstance(platforms, str):
        platforms = [platforms]
    clean: list[str] = []
    seen: set[str] = set()
    for platform in platforms:
        for value in expand_platform(platform):
            if value not in seen:
                clean.append(value)
                seen.add(value)
    if not clean:
        raise ValueError("At least one platform must be supplied in search mode.")
    return clean


def validate_query_text(query: str) -> str:
    """Apply conservative checks to free-text database queries."""
    value = str(query).strip()
    if not value:
        raise ValueError("Query text cannot be empty.")
    if len(value) > 1000:
        raise ValueError("Query text exceeds the 1000-character project limit.")

    forbidden = [";", "`", "$(", "${", "\n", "\r", "&&", "||", ">", "<"]
    present = [token for token in forbidden if token in value]
    if present:
        raise ValueError(
            "Query contains shell-like or unsupported token(s): " + ", ".join(present)
        )

    if value.count("(") != value.count(")"):
        raise ValueError("Query has unbalanced parentheses.")
    if value.count('"') % 2 != 0:
        raise ValueError('Query has unbalanced double quotation marks.')
    return value


def _as_switch(key: str, value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "yes", "1", "on"}:
        return True
    if text in {"false", "no", "0", "off", ""}:
        return False
    raise ValueError(f"{key} must be true or false (got {value!r}).")


def _normalise(filters: dict[str, Any]) -> dict[str, Any]:
    """Hyphenate keys, check names, drop empty values, tidy lists/switches."""
    out: dict[str, Any] = {}
    for raw_key, value in filters.items():
        key = str(raw_key).strip().replace("_", "-")
        if key not in ALLOWED_SEARCH_FLAGS:
            raise ValueError(
                f"Unsupported pysradb search option: {raw_key}. Allowed: "
                + ", ".join(sorted(ALLOWED_SEARCH_FLAGS))
            )
        if key in out:
            raise ValueError(f"Option {key} is given twice (check _ and - spellings).")
        if value is None or value == "":
            continue
        if key in SWITCH_FLAGS:
            out[key] = _as_switch(key, value)
            continue
        if isinstance(value, (list, tuple)):
            if key == "platform":
                raise ValueError(
                    "Multiple platforms cannot be passed in one pysradb 2.5.1 "
                    "search. The Snakefile must run one search per platform."
                )
            if key in SINGLE_VALUE_FLAGS:
                raise ValueError(
                    f"{key} accepts one value per search, got {list(value)}. "
                    "pysradb would merge them into one invalid value. "
                    "Run separate searches (e.g. one YAML or query per value)."
                )
            value = " ".join(str(v) for v in value)
        out[key] = value
    return out


def _check_values(f: dict[str, Any]) -> None:
    """
    Check values with pysradb's own rules before running (no network).
    pysradb's CLI prints field errors and exits 0 without writing --saveto,
    so catching them here is what makes a typo fail loudly.
    Values are replaced with pysradb's canonical spelling (e.g. wgs -> WGS).
    """
    try:
        if int(f.get("max", 20)) <= 0:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError(f"max must be a positive whole number (got {f.get('max')!r}).")
    if "verbosity" in f and str(f["verbosity"]) not in {"0", "1", "2", "3"}:
        raise ValueError(f"verbosity must be 0, 1, 2 or 3 (got {f['verbosity']!r}).")
    if "geo-entry-type" in f and str(f["geo-entry-type"]).lower() not in {"gds", "gpl", "gse", "gsm"}:
        raise ValueError("geo-entry-type must be gds, gpl, gse or gsm.")

    try:
        from pysradb.search import SraSearch
        from pysradb.exceptions import MissingQueryException
    except ImportError:
        # pysradb not importable here: fall back to the basic format checks.
        if "publication-date" in f and not DATE_RE.match(str(f["publication-date"])):
            raise ValueError(
                f"publication-date {f['publication-date']!r} must be dd-mm-yyyy "
                "or dd-mm-yyyy:dd-mm-yyyy (e.g. 01-01-2015:31-12-2026)."
            )
        if "layout" in f and str(f["layout"]).upper() not in {"SINGLE", "PAIRED"}:
            raise ValueError("layout must be SINGLE or PAIRED.")
        return

    names = {
        "query": "query", "accession": "accession", "organism": "organism",
        "layout": "layout", "mbases": "mbases", "publication-date": "publication_date",
        "platform": "platform", "selection": "selection", "source": "source",
        "strategy": "strategy", "title": "title",
    }
    kwargs = {py: f.get(cli) for cli, py in names.items()}
    try:
        inst = SraSearch(2, 20, **kwargs)
    except MissingQueryException:
        if f.get("db") == "geo" and f.get("geo-query"):
            return  # GEO-only search; SRA fields are optional
        raise ValueError(
            "No search terms: give a query or at least one of accession, "
            "organism, layout, mbases, publication-date, platform, selection, "
            "source, strategy or title."
        )
    except Exception as exc:  # pysradb IncorrectFieldException and friends
        message = " ".join(str(exc).split())
        raise ValueError(f"pysradb would reject this search: {message}") from None

    for cli in ("platform", "selection", "source", "strategy", "layout"):
        if cli in f and inst.fields.get(cli):
            f[cli] = inst.fields[cli]


def build_search_args(filters: dict[str, Any]) -> list[str]:
    """
    Convert one search (one query, one platform) to a pysradb argv list.

    A platform list is deliberately rejected. pysradb 2.5.1 must be run once
    per platform; the Snakefile performs that expansion.
    """
    if not filters:
        return []

    f = _normalise(filters)
    db = str(f.get("db", "sra")).lower()
    if db not in ALLOWED_DATABASES:
        raise ValueError(f"Unsupported database {f.get('db')!r}. Choose sra, ena or geo.")
    if "db" in f:
        f["db"] = db

    if "query" in f:
        f["query"] = validate_query_text(str(f["query"]))
        if db == "ena" and ENA_UNSUPPORTED_RE.search(f["query"]):
            raise ValueError(
                "ENA searches through pysradb match the query as one plain phrase "
                "in experiment titles; AND/OR/NOT, quotes, brackets and [tags] "
                f"do not work. Use a plain phrase or db: sra. Query: {f['query']!r}"
            )

    if "platform" in f:
        names = expand_platform(f["platform"])
        if len(names) > 1:
            raise ValueError(
                f"Platform {f['platform']!r} means {', '.join(names)}. List it under "
                "'platforms' so the Snakefile runs one search for each."
            )
        platform = names[0]
        if platform in QUERY_TAG_PLATFORMS:
            if db == "ena":
                raise ValueError(
                    f"{platform} cannot be searched in ENA through pysradb 2.5.1. "
                    "Use db: sra (NCBI also holds ENA runs)."
                )
            tag = f"{platform}[Platform]"
            f["query"] = f"({f['query']}) AND {tag}" if f.get("query") else tag
            del f["platform"]
        else:
            f["platform"] = platform

    _check_values(f)

    args: list[str] = []
    for key, value in f.items():
        flag = f"--{key}"
        if key in SWITCH_FLAGS:
            if value:
                args.append(flag)
            continue
        args.extend([flag, str(value)])
    return args


def format_command(args: Iterable[str]) -> str:
    """Return a shell-display form for logs; execution should use argv lists."""
    return " ".join(shlex.quote(str(arg)) for arg in args)


PATHWAY_FOLDERS = {"sra": "sra", "multiomics": "multiomics"}


def pathway_output_root(project: dict[str, Any], pathway: str) -> Path:
    """
    Output folder for one pathway: <project_root>/01_discovery/<pathway>.

    discoveryflow uses ONE YAML for every pathway, so a single shared
    'output_root' would make the SRA and multi-omics results land in the same
    folder. Each pathway therefore derives its own folder from project_root.
    A legacy 'output_root' (from older single-pathway YAMLs) is accepted only
    if it is that same folder; anything else stops with an explanation.
    """
    if pathway not in PATHWAY_FOLDERS:
        raise ValueError(f"Unknown pathway {pathway!r}")
    root = project.get("project_root")
    if not root:
        raise ValueError(
            "config 'project' must contain 'project_root' (an absolute path to the "
            "project folder). The Wizard writes it; or add it by hand."
        )
    root_path = Path(str(root))
    if not root_path.is_absolute():
        raise ValueError(f"'project_root' must be an absolute path (got {root!r}).")
    derived = root_path / "01_discovery" / PATHWAY_FOLDERS[pathway]

    legacy = project.get("output_root")
    if legacy:
        legacy_path = Path(str(legacy))
        if legacy_path.resolve() != derived.resolve():
            raise ValueError(
                "'output_root' is not used in discoveryflow: each search writes to "
                "its own folder under project_root (01_discovery/sra and "
                "01_discovery/multiomics). Delete the 'output_root' line from the YAML."
            )
    return ensure_within(root_path, derived)


def ensure_within(root: Path, candidate: Path) -> Path:
    """Ensure a generated path remains below the configured project root."""
    root_resolved = root.resolve()
    candidate_resolved = candidate.resolve()
    if root_resolved != candidate_resolved and root_resolved not in candidate_resolved.parents:
        raise ValueError(f"Path escapes project root: {candidate}")
    return candidate
