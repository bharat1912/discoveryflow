#!/usr/bin/env python3
"""
summarise_sra_results_v2.py - candidate with unique-run sequencing totals.

The combined TSV from the search workflow has ~460 columns and one row per
(query x record), so the same experiment appears once for every query that
found it. This script NEVER changes that file. It writes two review files next to it:

  <name>_review_experiments.tsv  one row per EXPERIMENT (duplicates merged),
                                 most useful columns first.
  <name>_review_studies.tsv      one row per STUDY, with counts, title, which
                                 queries found it, and a derived-MAG flag.

Both files start with an empty download_decision column. Type approved (or reject) there to choose what the
download stage fetches. If you run this script again, your earlier decisions are kept (matched by accession).

The experiments file also has proposed_class (pure_culture, metagenome or unclear, worked out from the library source and
organism name) and an empty sample_class column. Type pure_culture or metagenome in sample_class to confirm or change the
proposal. It decides which vault the reads are handed to later (vault_scripts/vault_link_reads.py). Your answers are kept on re-runs.

Usage:
  python3 summarise_sra_results.py --results path/to/<project>_all_results.tsv
  (optional) --outdir DIR   write somewhere else (default: same folder)
  (optional) --yaml FILE    read the places (e.g. India) from the project's discovery_search.yaml
  (optional) --places India Gujarat   give places directly

With places, each experiment gets place_match: IN_PLACE (a place name occurs in the sample's geo_loc_name),
OTHER_PLACE (a location is given, but it is elsewhere) or UNKNOWN_LOCATION (the depositor left it out; check the
record by hand). Places are never searched: they only sort and mark the results.
"""
import argparse, csv, re, sys
from collections import OrderedDict, Counter
from pathlib import Path
from decimal import Decimal, InvalidOperation

csv.field_size_limit(sys.maxsize)

# Sample attributes worth pulling out of the sample_attributes_N_tag/value pairs.
WANTED_ATTRS = ["geo_loc_name", "isolation_source", "env_broad_scale", "env_local_scale",
                "env_medium", "lat_lon", "collection_date", "depth", "temp", "ph"]

# "recovered from an assembly of the SRX... metagenome" / "genome recovered from SRX..."
DERIVED_RE = re.compile(r"(recovered from|assembl\w+ of|derived from|binned from)[^.]{0,80}?"
                        r"\b((?:SRX|ERX|DRX|SRR|ERR|DRR)\d+)", re.I)
MAG_NAME_RE = re.compile(r"\bUBA\d+\b|\bMAG\b|metagenome[- ]assembled|bin[._]\d+", re.I)


def attrs(row):
    out = {}
    for k in row:
        m = re.match(r"sample_attributes_(\d+)_tag$", k)
        if m and row[k]:
            out[row[k]] = row.get(f"sample_attributes_{m.group(1)}_value", "")
    return out


def derived_info(row):
    text = " ".join([row.get("sample_description", ""), row.get("sample_title", ""),
                     row.get("experiment_design_description", "")])
    m = DERIVED_RE.search(text)
    if m:
        return "DERIVED_MAG", m.group(2).upper()
    if MAG_NAME_RE.search(row.get("sample_alias", "") + " " + row.get("sample_title", "")):
        return "POSSIBLE_MAG", ""
    return "", ""


def propose_class(flag, organism, source, isolation_source):
    """Proposed sample class for the biologist to confirm: pure_culture, metagenome or unclear."""
    org, src = (organism or "").lower(), (source or "").upper()
    if flag in ("DERIVED_MAG", "POSSIBLE_MAG"):
        return "unclear"
    if "metagenom" in org or src.startswith("METAGENOMIC") or src.startswith("METATRANSCRIPTOMIC"):
        return "metagenome"
    if "uncultured" in org or "unclassified" in org or not org:
        return "unclear"
    if src == "GENOMIC" or src.startswith("TRANSCRIPTOMIC"):
        return "pure_culture"
    return "unclear"


def join_unique(vals, sep="; "):
    seen = []
    for v in vals:
        if v and v not in seen:
            seen.append(v)
    return sep.join(seen)


RUN_COLUMN = re.compile(r"run_([0-9]+)_accession$")
RUN_ACCESSION = re.compile(r"(?:SRR|ERR|DRR)[0-9]+$")
MISSING_VALUES = {"", "na", "n/a", "nan", "none", "null", "<na>"}


def run_number(value):
    """Parse nonnegative integral counts exactly, without float conversion.

    Blank/NA/NaN/None/null/<NA> (case insensitive) are missing. Negative,
    fractional, nonfinite and malformed numbers are invalid. Decimal and
    scientific notation are accepted if their mathematical value is integral.
    """
    value = str(value).strip() if value is not None else ""
    if value.lower() in MISSING_VALUES:
        return "missing", None
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", value):
        return "invalid", None
    try:
        number = Decimal(value)
        if not number.is_finite() or number < 0 or number != number.to_integral_value():
            return "invalid", None
        return "valid", int(number)
    except (InvalidOperation, ValueError, OverflowError):
        return "invalid", None


def summarise_runs(rows):
    """Aggregate only identical accessions; never infer biological duplicates.

    Order: first appearance in input rows, numeric run-column order within rows
    (column name breaks ties). Accessions are stripped and uppercased.
    Status is COMPLETE, NO_RUNS, or a '; '-joined combination in the order
    MISSING; CONFLICTING; INVALID. NO_RUNS may also include INVALID for malformed
    accession cells. MISSING means a run/metric has no usable observation;
    CONFLICTING means distinct valid counts; INVALID means malformed counts or
    accessions. Missing duplicate observations do not invalidate a recovered
    count. Invalid observations do, even alongside valid ones. Each metric is
    blank unless all unique runs have an exact, consistent count. An invalid
    accession blanks both totals because the complete run set is uncertain.
    For a single run, retain the first valid count's original representation;
    multiple-run totals use canonical integer strings.
    Notes identify affected runs/metrics and recovered missing observations.
    """
    runs = OrderedDict()
    issues, notes = set(), []
    bad_accessions = False
    for row_index, row in enumerate(rows, 1):
        columns = sorted((k for k in row if RUN_COLUMN.fullmatch(k)),
                         key=lambda k: (int(RUN_COLUMN.fullmatch(k).group(1)), k))
        for column in columns:
            raw = row.get(column)
            accession = str(raw).strip().upper() if raw is not None else ""
            if accession.lower() in MISSING_VALUES:
                continue
            if not RUN_ACCESSION.fullmatch(accession):
                bad_accessions = True
                issues.add("INVALID")
                notes.append(f"row {row_index} {column}: invalid accession {raw!r}")
                continue
            metrics = runs.setdefault(accession, {m: [] for m in ("spots", "bases")})
            prefix = column[:-len("accession")]
            for metric in metrics:
                value = row.get(prefix + "total_" + metric)
                metrics[metric].append((run_number(value), value))

    totals = {}
    for metric in ("spots", "bases"):
        total, exact = 0, bool(runs) and not bad_accessions
        for accession, metrics in runs.items():
            observations = metrics[metric]
            values = {number for (state, number), _ in observations if state == "valid"}
            invalid = sorted({repr(raw) for (state, _), raw in observations if state == "invalid"})
            missing = any(state == "missing" for (state, _), raw in observations)
            if invalid:
                issues.add("INVALID")
                notes.append(f"{accession} {metric}: invalid {', '.join(invalid)}")
                exact = False
            if len(values) > 1:
                issues.add("CONFLICTING")
                notes.append(f"{accession} {metric}: conflicting {', '.join(map(str, sorted(values)))}")
                exact = False
            elif not values:
                if not invalid:
                    issues.add("MISSING")
                    notes.append(f"{accession} {metric}: missing")
                exact = False
            else:
                total += next(iter(values))
                if missing and not invalid:
                    notes.append(f"{accession} {metric}: recovered from duplicate occurrence")
        totals[metric] = str(total) if exact else ""
        if exact and len(runs) == 1:
            observations = next(iter(runs.values()))[metric]
            totals[metric] = next(str(raw) for (state, _), raw in observations if state == "valid")
    statuses = (["NO_RUNS"] if not runs else []) + [
        s for s in ("MISSING", "CONFLICTING", "INVALID") if s in issues]
    if not runs:
        notes.insert(0, "No usable SRR/ERR/DRR run accessions")
    return {"run_accession": "; ".join(runs), **totals, "n_runs": len(runs),
            "run_stats_status": "; ".join(statuses) or "COMPLETE",
            "run_stats_notes": "; ".join(notes)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--outdir")
    ap.add_argument("--yaml", default="", help="discovery_search.yaml holding question_context.places")
    ap.add_argument("--places", nargs="*", default=[], help="place names to mark (override --yaml)")
    a = ap.parse_args()
    places = [p.strip() for p in a.places if p.strip()]
    if not places and a.yaml.strip():
        import yaml
        places = [str(p).strip() for p in
                  ((yaml.safe_load(Path(a.yaml).read_text()) or {}).get("question_context", {}).get("places") or [])
                  if str(p).strip()]
    src = Path(a.results)
    outdir = Path(a.outdir) if a.outdir else src.parent
    stem = src.name[:-4] if src.name.endswith(".tsv") else src.stem

    with open(src, newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    if not rows:
        sys.exit("No rows in results file.")

    # ---- merge duplicates: one record per experiment ----
    exps = OrderedDict()
    for r in rows:
        exps.setdefault(r["experiment_accession"], []).append(r)

    exp_out = []
    for acc, grp in exps.items():
        r = grp[0]
        run_summary = summarise_runs(grp)
        at = attrs(r)
        flag, parent = derived_info(r)
        rec = OrderedDict()
        rec["download_decision"] = ""
        rec["sample_class"] = ""
        rec["study_accession"] = r.get("study_accession", "")
        rec["study_title"] = r.get("study_study_title", "")
        rec["experiment_accession"] = acc
        rec["run_accession"] = run_summary["run_accession"]
        rec["flag"] = flag
        rec["parent_accession"] = parent
        rec["found_by_queries"] = join_unique(g["query_id"] for g in grp)
        rec["n_queries"] = len({g["query_id"] for g in grp})
        rec["query_text"] = join_unique(g["query_text"] for g in grp)
        rec["geo_loc_name"] = at.get("geo_loc_name", "")
        if places:
            loc = rec["geo_loc_name"].lower()
            rec["place_match"] = ("UNKNOWN_LOCATION" if not loc else
                                  "IN_PLACE" if any(p.lower() in loc for p in places) else "OTHER_PLACE")
        rec["isolation_source"] = at.get("isolation_source", "")
        rec["sample_title"] = r.get("sample_title", "")
        rec["sample_alias"] = r.get("sample_alias", "")
        rec["sample_accession"] = r.get("sample_accession", "")
        rec["organism"] = r.get("sample_scientific_name", "")
        rec["strategy"] = r.get("experiment_library_strategy", "")
        rec["source"] = r.get("experiment_library_source", "")
        rec["proposed_class"] = propose_class(flag, rec["organism"], rec["source"], rec["isolation_source"])
        rec["platform"] = r.get("experiment_platform", "")
        rec["instrument"] = r.get("experiment_instrument_model", "")
        rec["layout"] = r.get("library_layout", "")
        rec["spots"] = run_summary["spots"]
        rec["bases"] = run_summary["bases"]
        for k in ["env_broad_scale", "env_local_scale", "env_medium", "lat_lon",
                  "collection_date", "depth", "temp", "ph"]:
            rec[k] = at.get(k, "")
        rec["bioproject"] = r.get("study_external_id_1", "") if r.get("study_external_id_1_namespace") == "BioProject" else ""
        rec["center"] = r.get("submission_center_name", "")
        rec["lab"] = r.get("submission_lab_name", "")
        rec["experiment_title"] = r.get("experiment_title", "")
        rec["sample_description"] = r.get("sample_description", "")
        for key in ("n_runs", "run_stats_status", "run_stats_notes"):
            rec[key] = run_summary[key]
        exp_out.append(rec)

    # sort: real (unflagged) first, then by study so studies sit together
    order = {"": 0, "POSSIBLE_MAG": 1, "DERIVED_MAG": 2}
    porder = {"IN_PLACE": 0, "UNKNOWN_LOCATION": 1, "OTHER_PLACE": 2}
    exp_out.sort(key=lambda x: (porder.get(x.get("place_match", ""), 0), order[x["flag"]],
                                x["study_accession"], x["experiment_accession"]))

    # ---- study summary ----
    studies = OrderedDict()
    for rec in exp_out:
        studies.setdefault(rec["study_accession"], []).append(rec)
    abstracts = {}
    for r in rows:
        abstracts.setdefault(r["study_accession"], r.get("study_study_abstract", ""))
    st_out = []
    for sacc, recs in studies.items():
        flags = Counter(x["flag"] for x in recs)
        n = len(recs)
        if flags["DERIVED_MAG"] == n:
            kind = "ALL_DERIVED_MAG"
        elif flags["DERIVED_MAG"] or flags["POSSIBLE_MAG"]:
            kind = "MIXED"
        else:
            kind = "READS"
        st = OrderedDict()
        st["download_decision"] = ""
        st["study_accession"] = sacc
        st["study_title"] = recs[0]["study_title"]
        st["kind"] = kind
        st["n_experiments"] = n
        st["n_derived_mag"] = flags["DERIVED_MAG"]
        st["parent_accessions"] = join_unique((x["parent_accession"] for x in recs))
        st["found_by_queries"] = join_unique((q for x in recs for q in x["found_by_queries"].split("; ")))
        if places:
            matches = Counter(x["place_match"] for x in recs)
            st["place_match"] = ("IN_PLACE" if matches["IN_PLACE"] else
                                 "UNKNOWN_LOCATION" if matches["UNKNOWN_LOCATION"] else "OTHER_PLACE")
            st["n_in_place"] = matches["IN_PLACE"]
        st["geo_loc_name"] = join_unique((x["geo_loc_name"] for x in recs))[:300]
        st["platforms"] = join_unique(x["instrument"] for x in recs)
        st["strategies"] = join_unique(x["strategy"] for x in recs)
        st["bioproject"] = recs[0]["bioproject"]
        st["center"] = recs[0]["center"]
        st["lab"] = recs[0]["lab"]
        st["abstract"] = abstracts.get(sacc, "")[:600]
        st_out.append(st)
    korder = {"READS": 0, "MIXED": 1, "ALL_DERIVED_MAG": 2}
    st_out.sort(key=lambda x: (porder.get(x.get("place_match", ""), 0), korder[x["kind"]], -x["n_experiments"]))

    def earlier_decisions(path, key, col="download_decision"):
        """{accession: answer} from a review file written by a previous run (so a re-run never wipes your answers)."""
        if not path.exists():
            return {}
        with open(path, newline="") as fh:
            return {r[key]: r.get(col, "") for r in csv.DictReader(fh, delimiter="\t")
                    if r.get(key) and r.get(col, "").strip()}

    def write(path, recs):
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(recs[0].keys()), delimiter="\t",
                               quoting=csv.QUOTE_MINIMAL)
            w.writeheader()
            for rec in recs:
                w.writerow({k: str(v).replace("\t", " ").replace("\n", " ") for k, v in rec.items()})

    p1 = outdir / f"{stem}_review_experiments.tsv"
    p2 = outdir / f"{stem}_review_studies.tsv"
    kept_e, kept_s = earlier_decisions(p1, "experiment_accession"), earlier_decisions(p2, "study_accession")
    kept_c = earlier_decisions(p1, "experiment_accession", "sample_class")
    for rec in exp_out:
        rec["download_decision"] = kept_e.get(rec["experiment_accession"], "")
        rec["sample_class"] = kept_c.get(rec["experiment_accession"], "")
    for st in st_out:
        st["download_decision"] = kept_s.get(st["study_accession"], "")
    write(p1, exp_out)
    write(p2, st_out)
    print(f"Input rows            : {len(rows)}")
    print(f"Unique experiments    : {len(exp_out)}  (duplicates merged: {len(rows) - len(exp_out)})")
    print(f"Unique studies        : {len(st_out)}")
    print(f"  READS / MIXED / ALL_DERIVED_MAG: "
          f"{sum(s['kind']=='READS' for s in st_out)} / "
          f"{sum(s['kind']=='MIXED' for s in st_out)} / "
          f"{sum(s['kind']=='ALL_DERIVED_MAG' for s in st_out)}")
    per_query = Counter(q for rec in exp_out for q in rec["found_by_queries"].split("; "))
    print("Experiments found per query: " + ", ".join(f"{q}={n}" for q, n in sorted(per_query.items())))
    if places:
        pm = Counter(rec["place_match"] for rec in exp_out)
        sm = Counter(st["place_match"] for st in st_out)
        print(f"Places marked          : {', '.join(places)}")
        print(f"  experiments IN_PLACE / UNKNOWN_LOCATION / OTHER_PLACE: "
              f"{pm['IN_PLACE']} / {pm['UNKNOWN_LOCATION']} / {pm['OTHER_PLACE']}")
        print(f"  studies     IN_PLACE / UNKNOWN_LOCATION / OTHER_PLACE: "
              f"{sm['IN_PLACE']} / {sm['UNKNOWN_LOCATION']} / {sm['OTHER_PLACE']}")
    if kept_e or kept_s:
        print(f"Kept your earlier download decisions: {len(kept_s)} studies, {len(kept_e)} experiments")
    print(f"Wrote {p1}\nWrote {p2}")


if __name__ == "__main__":
    main()
