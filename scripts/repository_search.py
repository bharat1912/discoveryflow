#!/usr/bin/env python3
# ============================================================
# scripts/repository_search.py   (discoveryflow, revised wizard)
#
# Search functions for PRIDE, MetaboLights and Metabolomics Workbench that
# apply ONE year range the same way for all three. The wizard asks once
# ("first year / last year"); a year means when the record was made public.
#
# How each archive is asked (tested on the live services, 18 Nov 2026):
#   PRIDE                   one request per year:  filter=publicationDate==YYYY
#                           (the documented range syntax is ignored by the server)
#   MetaboLights            date range inside the query:
#                           (words) AND publication_date:[YYYY0101 TO YYYY1231]
#   Metabolomics Workbench  no date search exists, so the records are kept or
#                           dropped by their release_date after they come back
#
# Used by workflows/Snakefile_multiomics_v2.smk and by
# scripts/check_year_filters.py. Search only; nothing is downloaded.
# ============================================================

from __future__ import annotations

from datetime import datetime
from urllib.parse import quote

import requests

TIMEOUT = 40
METABOLIGHTS_TIMEOUT = 180      # EBI Search took 83 to 108 s on 22 Nov 2026 and exceeded 90 s twice in a row
PRIDE_FIRST_YEAR = 2004          # PRIDE started in 2004; used only when no first year is given


def _bounds(year_from, year_to, first_default):
    """(first, last) years, or (None, None) when no year was asked for."""
    if not year_from and not year_to:
        return None, None
    last = int(year_to) if year_to else datetime.now().year
    first = int(year_from) if year_from else min(first_default, last)
    return first, last


def _year_of(date_text):
    """2026-10-15, 20261115 or 2026 -> 2026; None if there is no usable year."""
    digits = "".join(ch for ch in str(date_text or "") if ch.isdigit())
    return int(digits[:4]) if len(digits) >= 4 else None


# ---------------------------------------------------------------- PRIDE
def _pride_projects(data):
    """PRIDE answers have changed over time: accept a list or an older HAL-style dictionary."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        embedded = data.get("_embedded", {})
        return embedded.get("compactprojects", embedded.get("projects", data.get("projects", [])))
    raise RuntimeError(f"Unexpected PRIDE response type: {type(data).__name__}")


def search_pride_one(query, endpoint, max_records, year_from=None, year_to=None, get=requests.get):
    first, last = _bounds(year_from, year_to, PRIDE_FIRST_YEAR)
    # No years: one request, as before. Years: one request for each year, newest first.
    filters = [None] if first is None else [f"publicationDate=={y}" for y in range(last, first - 1, -1)]
    rows, seen = [], set()
    for flt in filters:
        params = {"keyword": query, "pageSize": max_records}
        if flt:
            params["filter"] = flt
        resp = get(endpoint, params=params, headers={"Accept": "application/json"}, timeout=TIMEOUT)
        resp.raise_for_status()
        for p in _pride_projects(resp.json()):
            if not isinstance(p, dict):
                continue
            accession = p.get("accession", "")
            if accession in seen:
                continue
            seen.add(accession)
            rows.append({
                "accession": accession,
                "title": p.get("title", ""),
                "organisms": str(p.get("organisms", p.get("organismNames", ""))),
                "publication_date": p.get("publicationDate", ""),
                "query": query,
            })
            if len(rows) >= max_records:
                return rows
    return rows


# ---------------------------------------------------------------- MetaboLights
def metabolights_query(query, year_from=None, year_to=None):
    """The EBI Search query text, with the year range added when one was asked for."""
    first, last = _bounds(year_from, year_to, 1990)
    if first is None:
        return query
    return f"({query}) AND publication_date:[{first}0101 TO {last}1231]"


def search_metabolights_one(query, endpoint, max_records, year_from=None, year_to=None, get=requests.get):
    params = {
        "query": metabolights_query(query, year_from, year_to),
        "format": "json",
        "size": max_records,
        "fields": "organism,description,study_design,study_factor,publication_date",
    }
    try:
        resp = get(endpoint, params=params, headers={"Accept": "application/json"}, timeout=METABOLIGHTS_TIMEOUT)
    except requests.exceptions.Timeout:      # slow server: ask once more
        resp = get(endpoint, params=params, headers={"Accept": "application/json"}, timeout=METABOLIGHTS_TIMEOUT)
    resp.raise_for_status()
    rows = []
    for entry in resp.json().get("entries", []):
        accession = entry.get("id", "")
        # EBI Search also indexes compounds (MTBLC...); discovery wants studies only.
        if not accession.startswith("MTBLS"):
            continue
        fields = entry.get("fields", {})

        def joined(name):
            value = fields.get(name, [])
            return " | ".join(value) if isinstance(value, list) else str(value)

        rows.append({
            "accession": accession,
            "organism": joined("organism"),
            "description": joined("description"),
            "study_design": joined("study_design"),
            "study_factor": joined("study_factor"),
            "publication_date": joined("publication_date"),
            "query": query,
        })
    return rows


# ---------------------------------------------------------------- Metabolomics Workbench
def search_workbench_one(query, endpoint_template, max_records, year_from=None, year_to=None, get=requests.get):
    url = endpoint_template.format(query=quote(query, safe=""))
    resp = get(url, timeout=TIMEOUT)
    resp.raise_for_status()
    try:
        data = resp.json()
    except ValueError:
        return []                      # the service answers an empty body when nothing matches
    records = (list(data.values()) if isinstance(data, dict) and data and all(k.isdigit() for k in data)
               else [data] if isinstance(data, dict) and data else data if isinstance(data, list) else [])
    first, last = _bounds(year_from, year_to, 1990)
    rows = []
    for r in records:
        if not isinstance(r, dict):
            continue
        release = r.get("release_date", "")
        year = _year_of(release)
        note = ""
        if first is not None:
            if year is None:
                note = "no release date, kept"          # cannot prove it is outside the years
            elif not first <= year <= last:
                continue
        rows.append({
            "study_id": r.get("study_id", ""),
            "study_title": r.get("study_title", ""),
            "species": r.get("species", ""),
            "release_date": release,
            "submission_date": r.get("submission_date", ""),
            "year_note": note,
            "query": query,
        })
        if len(rows) >= max_records:
            break
    return rows
