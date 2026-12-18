#!/usr/bin/env python3
"""
acquire_data.py - the DOWNLOAD stage of discoveryflow. It fetches only what you approved.

Three steps, each its own command (run them in this order):

  review   make the multi-omics review table (GEO / PRIDE / metabolomics records, one row each) with an empty
           download_decision column.   (The SRA review tables already have that column; see summarise_sra_results.py.)
  plan     read your download_decision answers, ask the repositories which files that means and how big they are,
           write download_plan.tsv. DOWNLOADS NOTHING.
  get      download the files in download_plan.tsv. Asks first, refuses very large plans, resumes after a break,
           checks md5 where the repository gives one, and writes a manifest.

Usage (D is <project>/01_discovery):
  python3 acquire_data.py review D
  python3 acquire_data.py plan   D  [--include-derived] [--pride-raw] [--metabolomics-raw]
  python3 acquire_data.py relocate D [--dry-run]    (move runs fetched before the RNA/DNA split into the right folder)
  python3 acquire_data.py get    D  [--only sra|geo|pride|metabolights|metabolomics_workbench] [--method kingfisher|ena] [--max-gb 20] [--yes]

Where things go (project = the folder above D):
  D/acquire/multiomics_review.tsv      you edit this one
  D/acquire/download_plan.tsv          what would be fetched (read it before running get)
  project/02_raw_data/transcriptomics/<study>/raw_reads/<run>/   raw RNA-Seq reads from SRA (strategy RNA-Seq / source TRANSCRIPTOMIC)
  project/02_raw_data/sequence_reads/<study>/<run>/   other SRA reads (fastq.gz). Default method: kingfisher get -m ena-ascp aws-http prefetch
                                                      (as in the working taxonomy_bundle Snakefile_autocycler.smk); run in env-acquire
  project/02_raw_data/transcriptomics/<GSE>/          GEO series files (processed)
  project/02_raw_data/proteomics/<PXD>/               PRIDE files (raw instrument files only with --pride-raw)
  project/02_raw_data/metabolomics/<MTBLS or ST>/     MetaboLights study tables (data files only with --metabolomics-raw);
                                                      Metabolomics Workbench study summary and one mwTab file per analysis
  project/99_logs_manifests/download_manifest.tsv     one row per file fetched or skipped

Decisions: type approved (also accept, yes) to fetch, reject (or no) to exclude, leave blank to ignore.
A STUDY approved in the SRA studies table fetches all its experiments except ones you reject in the
experiments table and except derived MAG records (those are assemblies, not reads) unless --include-derived.
An EXPERIMENT approved in the experiments table is fetched even if its study is not approved.
"""
import argparse, csv, hashlib, os, re, subprocess, shutil, sys, threading, time
from datetime import datetime
from pathlib import Path

csv.field_size_limit(sys.maxsize)

ENA_FILEREPORT = "https://www.ebi.ac.uk/ena/portal/api/filereport"
ENA_FIELDS = "run_accession,experiment_accession,study_accession,library_layout,base_count,fastq_bytes,fastq_md5,fastq_ftp"
GEO_FTP = "https://ftp.ncbi.nlm.nih.gov/geo/series"
GEO_SUBDIRS = ["soft", "matrix", "suppl"]
METABOLIGHTS_FTP = "https://ftp.ebi.ac.uk/pub/databases/metabolights/studies/public"
WORKBENCH_REST = "https://www.metabolomicsworkbench.org/rest"
ML_SKIP_DIRS = ("HASHES", "METADATA_REVISIONS")     # integrity files and old copies of the study tables
ML_MAX_FILES = 3000                                  # stop listing a study that has more files than this
PRIDE_FILES = "https://www.ebi.ac.uk/pride/ws/archive/v2/files/byProject"

APPROVE = ("approved", "approve", "accept", "accepted", "yes", "y")
REJECT_PREFIX = ("reject", "no", "n")

PLAN_COLS = ["repository", "item", "study", "run", "data_type", "run_dir", "file_name", "url", "bytes", "md5", "dest", "status", "note"]
REVIEW_COLS = ["download_decision", "repository", "accession", "title", "organism", "record_type", "study_type",
               "n_samples", "pubmed_ids", "queries", "downloadable_now"]


# ------------------------------------------------------------------ small helpers
def decision(value):
    """'approved', 'rejected' or '' (blank or anything else = no decision)."""
    v = (value or "").strip().lower()
    if not v:
        return ""
    if v in APPROVE:
        return "approved"
    if v.startswith(REJECT_PREFIX):
        return "rejected"
    return ""


def read_tsv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def write_tsv(path, cols, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: str(r.get(k, "")).replace("\t", " ").replace("\n", " ") for k in cols})


def gb(n):
    return f"{n / 1e9:.2f} GB" if n >= 1e8 else f"{n / 1e6:.1f} MB"


def http_get(url, **kw):
    import requests
    last = None
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=60, **kw)
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}"
        except Exception as e:           # network hiccup: wait and try again
            last = str(e)
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{url}: {last}")


def parse_size(text):
    """'1.2M' -> bytes; '-' or '' -> 0 (unknown)."""
    m = re.fullmatch(r"([\d.]+)\s*([KMGT]?)", (text or "").strip(), re.I)
    if not m:
        return 0
    return int(float(m.group(1)) * {"": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3, "T": 1024 ** 4}[m.group(2).upper()])


def paths(D):
    D = Path(D).resolve()
    return D, D.parent, D / "acquire"


# ------------------------------------------------------------------ review (multi-omics)
def clean_org(text):
    """"['Fervidobacterium islandicum', 'x']" -> "Fervidobacterium islandicum; x" (some archives store lists)."""
    t = (text or "").strip()
    if t.startswith("[") and t.endswith("]"):
        t = "; ".join(x.strip().strip("'\"") for x in t[1:-1].split(",") if x.strip().strip("'\""))
    return t.strip().strip("'\"")


def cmd_review(a):
    D, project, acq = paths(a.D)
    srcs = sorted((D / "multiomics" / "combined").glob("*_multiomics_results.tsv"))
    if not srcs:
        sys.exit(f"No multi-omics results found in {D / 'multiomics' / 'combined'}. Run run-discovery with a GEO / PRIDE / metabolomics section first.")
    out = acq / "multiomics_review.tsv"
    earlier = {}
    if out.exists():
        earlier = {(r["repository"], r["accession"]): r["download_decision"] for r in read_tsv(out) if r.get("download_decision", "").strip()}
    merged = {}
    for src in srcs:
        for r in read_tsv(src):
            acc = r.get("accession") or r.get("study_id") or ""
            if not acc:
                continue
            key = (r.get("repository", ""), acc)
            rec = merged.setdefault(key, {
                "repository": key[0], "accession": acc,
                "title": r.get("title") or r.get("study_title") or r.get("description") or "",
                "organism": clean_org(r.get("organism") or r.get("organisms") or ""),
                "record_type": r.get("record_type", ""), "study_type": r.get("study_type", ""),
                "n_samples": r.get("n_samples", ""), "pubmed_ids": r.get("pubmed_ids", ""), "queries": []})
            q = r.get("query", "")
            if q and q not in rec["queries"]:
                rec["queries"].append(q)
    rows = []
    for (repo, acc), rec in merged.items():
        ok = ((repo == "geo" and acc.startswith("GSE")) or (repo == "proteomexchange" and acc.startswith("PXD"))
              or (repo == "metabolights" and acc.startswith("MTBLS")) or (repo == "metabolomics_workbench" and acc.startswith("ST")))
        rec["queries"] = " | ".join(rec["queries"])
        rec["downloadable_now"] = "yes" if ok else "not yet (only GSE series, PXD projects, MTBLS and ST studies are supported)"
        rec["download_decision"] = earlier.get((repo, acc), "")
        rows.append(rec)
    rows.sort(key=lambda r: (r["repository"], r["accession"]))
    write_tsv(out, REVIEW_COLS, rows)
    print(f"{len(rows)} records -> {out}")
    if earlier:
        print(f"Kept your earlier decisions for {len(earlier)} records.")
    print("Open it in LibreOffice Calc, type approved or reject in download_decision, save as tab-separated text.")


# ------------------------------------------------------------------ plan: SRA
def data_type(row):
    """transcriptome if the library strategy or source says RNA; otherwise dna (also when unknown)."""
    strat, src = (row.get("strategy") or "").upper(), (row.get("source") or "").upper()
    return "transcriptome" if ("RNA" in strat or src.startswith("TRANSCRIPTOMIC")) else "dna"


def read_dir(project, study, run, kind):
    if kind == "transcriptome":
        return project / "02_raw_data" / "transcriptomics" / study / "raw_reads" / run
    return project / "02_raw_data" / "sequence_reads" / study / run


def sra_selection(D, include_derived):
    """-> (experiments to fetch: {experiment: (study, data_type)}, notes). data_type is transcriptome or dna."""
    comb = D / "sra" / "combined"
    studies_f = sorted(comb.glob("*_review_studies.tsv"))
    exps_f = sorted(comb.glob("*_review_experiments.tsv"))
    notes = []
    if not exps_f:
        return {}, ["No SRA review tables found (run summarise-sra first)."]
    st_dec = {}
    for f in studies_f:
        for r in read_tsv(f):
            st_dec[r["study_accession"]] = decision(r.get("download_decision"))
    chosen, skipped_derived = {}, 0
    for f in exps_f:
        for r in read_tsv(f):
            e, s = r["experiment_accession"], r["study_accession"]
            kind = data_type(r)
            d = decision(r.get("download_decision"))
            if d == "rejected":
                continue
            if d == "approved":
                chosen[e] = (s, kind)
            elif st_dec.get(s) == "approved":
                if r.get("flag") == "DERIVED_MAG" and not include_derived:
                    skipped_derived += 1
                    continue
                chosen[e] = (s, kind)
    if skipped_derived:
        notes.append(f"{skipped_derived} derived-MAG experiments left out (use --include-derived to keep them).")
    return chosen, notes


def ena_files(experiment):
    """Rows for every run of one experiment, from the ENA portal."""
    r = http_get(ENA_FILEREPORT, params={"accession": experiment, "result": "read_run", "fields": ENA_FIELDS, "format": "tsv"})
    lines = [l for l in r.text.splitlines() if l.strip()]
    if len(lines) < 2:
        return []
    head = lines[0].split("\t")
    return [dict(zip(head, l.split("\t"))) for l in lines[1:]]


def plan_sra(D, project, include_derived):
    chosen, notes = sra_selection(D, include_derived)
    rows = []
    for i, (exp, (study, kind)) in enumerate(chosen.items(), 1):
        print(f"  ENA lookup {i}/{len(chosen)}: {exp}", end="\r", flush=True)
        try:
            runs = ena_files(exp)
        except Exception as e:
            rows.append({"repository": "sra", "item": exp, "study": study, "status": "LOOKUP_FAILED", "note": str(e)})
            continue
        if not runs:
            rows.append({"repository": "sra", "item": exp, "study": study, "status": "NOT_ON_ENA",
                         "note": "ENA has no run for this experiment; try --method kingfisher"})
            continue
        for run in runs:
            urls = [u for u in run.get("fastq_ftp", "").split(";") if u]
            sizes = [s for s in run.get("fastq_bytes", "").split(";") if s]
            md5s = [m for m in run.get("fastq_md5", "").split(";") if m]
            if not urls:
                rows.append({"repository": "sra", "item": exp, "study": study, "run": run["run_accession"], "data_type": kind,
                             "run_dir": str(read_dir(project, study, run["run_accession"], kind)),
                             "status": "NO_FASTQ_ON_ENA", "note": "no fastq at ENA; use --method kingfisher"})
                continue
            for j, u in enumerate(urls):
                name = u.rsplit("/", 1)[-1]
                rows.append({"repository": "sra", "item": exp, "study": study, "run": run["run_accession"], "data_type": kind,
                             "run_dir": str(read_dir(project, study, run["run_accession"], kind)),
                             "file_name": name, "url": "https://" + u, "bytes": sizes[j] if j < len(sizes) else "",
                             "md5": md5s[j] if j < len(md5s) else "",
                             "dest": str(read_dir(project, study, run["run_accession"], kind) / name),
                             "status": "OK", "note": run.get("library_layout", "")})
        time.sleep(0.15)
    print(" " * 60, end="\r")
    return rows, notes


# ------------------------------------------------------------------ plan: GEO
def geo_stub(gse):
    digits = gse[3:]
    return "GSE" + digits[:-3] + "nnn"


def geo_list(url):
    """[(name, bytes)] from an NCBI FTP directory index page; [] if the directory does not exist."""
    import requests
    r = requests.get(url, timeout=60)
    if r.status_code == 404:
        return []
    if r.status_code != 200:
        raise RuntimeError(f"{url}: HTTP {r.status_code}")
    out = []
    for m in re.finditer(r'<a href="([^"?/][^"]*)">[^<]*</a>\s+\S+\s+\S+\s+(\S+)', r.text):
        if m.group(1).startswith("..") or m.group(1).endswith("/"):
            continue
        out.append((m.group(1), parse_size(m.group(2))))
    return out


def plan_geo(D, project, review_rows):
    rows = []
    for r in review_rows:
        if r["repository"] != "geo" or decision(r["download_decision"]) != "approved":
            continue
        gse = r["accession"]
        if not gse.startswith("GSE"):
            rows.append({"repository": "geo", "item": gse, "status": "NOT_SUPPORTED", "note": "only GSE series are downloaded (this is a platform, sample or dataset record): approve a GSE row instead"})
            continue
        found = False
        for sub in GEO_SUBDIRS:
            base = f"{GEO_FTP}/{geo_stub(gse)}/{gse}/{sub}/"
            try:
                files = geo_list(base)
            except Exception as e:
                rows.append({"repository": "geo", "item": gse, "status": "LOOKUP_FAILED", "note": str(e)})
                continue
            for name, size in files:
                found = True
                rows.append({"repository": "geo", "item": gse, "data_type": "transcriptome_processed", "file_name": name, "url": base + name, "bytes": size or "",
                             "dest": str(project / "02_raw_data" / "transcriptomics" / gse / sub / name),
                             "status": "OK", "note": "GEO processed files; raw reads are in SRA" if sub == "suppl" else ""})
        if not found:
            rows.append({"repository": "geo", "item": gse, "status": "NO_FILES", "note": "no files found at the GEO FTP"})
    return rows


# ------------------------------------------------------------------ plan: PRIDE
PRIDE_PROJECT = "https://www.ebi.ac.uk/pride/ws/archive/v3/projects"
PRIDE_RAW_EXT = (".raw", ".wiff", ".wiff2", ".scan", ".d", ".baf", ".tdf", ".tdf_bin", ".lcd", ".mzml.gz.raw")


def is_raw_file(name):
    """Instrument raw data: by extension, or an archive named for raw data (for example SWATH_Mem_wiff.zip)."""
    import re
    n = name.lower()
    if n.endswith(PRIDE_RAW_EXT):
        return True
    m = re.match(r"(.+)\.(zip|tar|tar\.gz|tgz|7z|rar)$", n)
    return bool(m and re.search(r"(wiff|\braw\b|_raw|raw_|\.d$|_d$|tdf|baf)", m.group(1)))


def dir_index(url):
    """[(name, bytes)] for the files in a web directory listing (sizes are 0 when the page does not show them)."""
    import requests
    r = requests.get(url, timeout=60)
    if r.status_code == 404:
        return []
    if r.status_code != 200:
        raise RuntimeError(f"{url}: HTTP {r.status_code}")
    out = []
    for line in r.text.splitlines():
        m = re.search(r'<a href="([^"?#/][^"]*)"', line)
        if not m or m.group(1).startswith(("http", "mailto", "..")) or m.group(1).endswith("/"):
            continue
        tail = re.sub(r"<[^>]+>", " ", line[m.end():]).split()
        size = 0
        for tok in reversed(tail):
            if re.fullmatch(r"[\d.]+[KMGT]?", tok, re.I):
                size = parse_size(tok)
                break
        out.append((m.group(1), size))
    return out


def pride_folder(pxd):
    """https address of a project's public folder, taken from PRIDE's own project record (API v3)."""
    r = http_get(f"{PRIDE_PROJECT}/{pxd}", headers={"Accept": "application/json"})
    try:
        meta = r.json()
    except ValueError:
        raise RuntimeError(f"PRIDE returned something that is not data for {pxd}: {r.text[:80]!r}")
    href = (((meta.get("_links") or {}).get("datasetFtpUrl") or {}).get("href")) or ""
    if not href and meta.get("publicationDate"):
        y, m = meta["publicationDate"].split("-")[:2]
        href = f"ftp://ftp.pride.ebi.ac.uk/pride/data/archive/{y}/{m}/{pxd}"
    if not href:
        raise RuntimeError(f"PRIDE gives no folder address for {pxd}")
    return re.sub(r"^ftp://", "https://", href).rstrip("/") + "/"


def plan_pride(D, project, review_rows, include_raw):
    rows = []
    for r in review_rows:
        if r["repository"] != "proteomexchange" or decision(r["download_decision"]) != "approved":
            continue
        pxd = r["accession"]
        if not pxd.startswith("PXD"):
            rows.append({"repository": "pride", "item": pxd, "status": "NOT_SUPPORTED", "note": "only PXD projects are downloaded"})
            continue
        try:
            base = pride_folder(pxd)
            files = dir_index(base)
        except Exception as e:
            rows.append({"repository": "pride", "item": pxd, "status": "LOOKUP_FAILED", "note": str(e)[:300]})
            continue
        if not files:
            rows.append({"repository": "pride", "item": pxd, "status": "NO_FILES", "note": f"no files listed at {base}"})
            continue
        for name, size in files:
            raw = is_raw_file(name)
            status, note = "OK", "instrument raw file" if raw else ""
            if raw and not include_raw:
                status, note = "SKIPPED_RAW", "instrument raw file; use --pride-raw to include (often very large)"
            rows.append({"repository": "pride", "item": pxd, "file_name": name, "url": base + name, "bytes": size or "",
                         "dest": str(project / "02_raw_data" / "proteomics" / pxd / name), "status": status, "note": note})
    return rows


def dir_index_full(url):
    """([(name, bytes)], [folder names]) for a web directory listing (Apache style); ([], []) if it does not exist."""
    import requests
    r = requests.get(url, timeout=60)
    if r.status_code == 404:
        return [], []
    if r.status_code != 200:
        raise RuntimeError(f"{url}: HTTP {r.status_code}")
    files, dirs = [], []
    for line in r.text.splitlines():
        m = re.search(r'<a href="([^"?#/][^"]*)"', line)
        if not m or m.group(1).startswith(("http", "mailto", "..")):
            continue
        name = m.group(1)
        if name.endswith("/"):
            dirs.append(name.rstrip("/"))
            continue
        size = 0
        for tok in reversed(re.sub(r"<[^>]+>", " ", line[m.end():]).split()):
            if re.fullmatch(r"[\d.]+[KMGT]?", tok, re.I):
                size = parse_size(tok)
                break
        files.append((name, size))
    return files, dirs


def ml_walk(base, rel, out, depth=0):
    """Add (relative path, bytes) for every file below base (a MetaboLights study folder), going into sub-folders."""
    files, dirs = dir_index_full(base + rel)
    for name, size in files:
        out.append((rel + name, size))
    if depth >= 6:
        return
    for d in dirs:
        if not rel and d in ML_SKIP_DIRS:
            continue
        if len(out) > ML_MAX_FILES:
            return
        ml_walk(base, rel + d + "/", out, depth + 1)


def plan_metabolights(D, project, review_rows, include_raw):
    from urllib.parse import unquote
    rows = []
    for r in review_rows:
        if r["repository"] != "metabolights" or decision(r["download_decision"]) != "approved":
            continue
        acc = r["accession"]
        if not acc.startswith("MTBLS"):
            rows.append({"repository": "metabolights", "item": acc, "status": "NOT_SUPPORTED", "note": "only MTBLS studies are downloaded"})
            continue
        base = f"{METABOLIGHTS_FTP}/{acc}/"
        try:
            found = []
            ml_walk(base, "", found)
        except Exception as e:
            rows.append({"repository": "metabolights", "item": acc, "status": "LOOKUP_FAILED", "note": str(e)[:300]})
            continue
        if not found:
            rows.append({"repository": "metabolights", "item": acc, "status": "NO_FILES", "note": f"no files listed at {base}"})
            continue
        capped = len(found) > ML_MAX_FILES
        for relpath, size in found[:ML_MAX_FILES]:
            top = "/" not in relpath             # the study tables (i_, s_, a_, m_ files) sit at the top
            status, note = "OK", "study description or results table" if top else ""
            if not top and not include_raw:
                status, note = "SKIPPED_RAW", "study data file (raw or converted); use --metabolomics-raw to include (can be very large)"
            rows.append({"repository": "metabolights", "item": acc, "file_name": unquote(relpath.rsplit("/", 1)[-1]), "url": base + relpath,
                         "bytes": size or "", "dest": str(project / "02_raw_data" / "metabolomics" / acc / unquote(relpath)),
                         "status": status, "note": note})
        if capped:
            rows.append({"repository": "metabolights", "item": acc, "status": "NOT_SUPPORTED",
                         "note": f"more than {ML_MAX_FILES} files; the listing was cut off. Fetch the rest from the MetaboLights website"})
    return rows


def workbench_analyses(st):
    """Analysis ids (AN000001 ...) of a Metabolomics Workbench study, from its REST service."""
    r = http_get(f"{WORKBENCH_REST}/study/study_id/{st}/analysis")
    try:
        data = r.json()
    except ValueError:
        raise RuntimeError(f"Workbench returned something that is not data for {st}: {r.text[:80]!r}")
    items = data if isinstance(data, list) else ([data] if "analysis_id" in data else list(data.values()))
    return [x["analysis_id"] for x in items if isinstance(x, dict) and x.get("analysis_id")]


def plan_workbench(D, project, review_rows):
    rows = []
    for r in review_rows:
        if r["repository"] != "metabolomics_workbench" or decision(r["download_decision"]) != "approved":
            continue
        st = r["accession"]
        if not st.startswith("ST"):
            rows.append({"repository": "metabolomics_workbench", "item": st, "status": "NOT_SUPPORTED", "note": "only ST studies are downloaded"})
            continue
        try:
            ans = workbench_analyses(st)
        except Exception as e:
            rows.append({"repository": "metabolomics_workbench", "item": st, "status": "LOOKUP_FAILED", "note": str(e)[:300]})
            continue
        if not ans:
            rows.append({"repository": "metabolomics_workbench", "item": st, "status": "NO_FILES", "note": "Workbench lists no analysis for this study"})
            continue
        dest = project / "02_raw_data" / "metabolomics" / st
        rows.append({"repository": "metabolomics_workbench", "item": st, "file_name": f"{st}_summary.json",
                     "url": f"{WORKBENCH_REST}/study/study_id/{st}/summary", "dest": str(dest / f"{st}_summary.json"),
                     "status": "OK", "note": "study description"})
        for an in ans:
            rows.append({"repository": "metabolomics_workbench", "item": st, "file_name": f"{an}.mwtab.txt",
                         "url": f"{WORKBENCH_REST}/study/analysis_id/{an}/mwtab/txt", "dest": str(dest / f"{an}.mwtab.txt"),
                         "status": "OK", "note": "results and sample details in mwTab format (Workbench does not give raw instrument files through its REST service)"})
    return rows


def cmd_plan(a):
    D, project, acq = paths(a.D)
    rows, notes = [], []
    print("SRA ...")
    r, n = plan_sra(D, project, a.include_derived)
    rows += r
    notes += n
    rev = acq / "multiomics_review.tsv"
    review_rows = read_tsv(rev) if rev.exists() else []
    if not review_rows:
        notes.append("No multiomics_review.tsv (run 'review' if you also want GEO or PRIDE data).")
    else:
        print("GEO ...")
        rows += plan_geo(D, project, review_rows)
        print("PRIDE ...")
        rows += plan_pride(D, project, review_rows, a.pride_raw)
        print("MetaboLights ...")
        rows += plan_metabolights(D, project, review_rows, a.metabolomics_raw)
        print("Metabolomics Workbench ...")
        rows += plan_workbench(D, project, review_rows)
    out = acq / "download_plan.tsv"
    write_tsv(out, PLAN_COLS, rows)
    ok = [r for r in rows if r["status"] == "OK"]
    print(f"\nPlan written: {out}\n")
    for repo in ("sra", "geo", "pride", "metabolights", "metabolomics_workbench"):
        sel = [r for r in ok if r["repository"] == repo]
        if repo == "sra":
            for kind, label in (("dna", "sra (DNA reads -> sequence_reads)"), ("transcriptome", "sra (RNA reads -> transcriptomics/raw_reads)")):
                part = [r for r in sel if r.get("data_type") == kind]
                if part:
                    tot = sum(int(float(r["bytes"])) for r in part if str(r.get("bytes", "")).strip())
                    print(f"  {label:48s} {len(part):5d} files  {gb(tot)}")
            continue
        unknown = sum(1 for r in sel if not str(r.get("bytes", "")).strip())
        tot = sum(int(float(r["bytes"])) for r in sel if str(r.get("bytes", "")).strip())
        if sel:
            print(f"  {repo:22s} {len(sel):5d} files  {gb(tot)}" + (f"  (+{unknown} of unknown size)" if unknown else ""))
    bad = [r for r in rows if r["status"] not in ("OK", "SKIPPED_RAW")]
    skipped = [r for r in rows if r["status"] == "SKIPPED_RAW"]
    if skipped:
        print(f"  {len(skipped)} raw instrument files left out (see status SKIPPED_RAW)")
    if bad:
        print(f"\n  {len(bad)} items need attention (open the plan, filter the status column):")
        for r in bad[:10]:
            print(f"    {r['repository']} {r['item']} {r.get('run','')} {r['status']}: {r['note']}")
    for n in notes:
        print("  note:", n)
    if not ok:
        print("\nNothing to download. Check that download_decision says approved in your review tables.")
    else:
        print("\nNothing has been downloaded. Read the plan, then run:  get")


# ------------------------------------------------------------------ get
def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(url, dest, expected_bytes, md5):
    """Download with resume. Returns (status, note)."""
    import requests
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Sizes from GEO/PRIDE directory pages are rounded ("49M"), so they are only a rough guide.
    # A file is only renamed to its final name once complete, so an existing dest is a finished file.
    exact = bool(md5)
    if dest.exists() and dest.stat().st_size > 0:
        if not exact:
            return "EXISTS", "already present"
        if (not expected_bytes or dest.stat().st_size == expected_bytes) and md5_of(dest) == md5:
            return "EXISTS", "already complete"
    part = dest.with_name(dest.name + ".part")
    last = ""
    want_total = 0
    for attempt in range(3):
        try:
            have = part.stat().st_size if part.exists() else 0
            hdr = {"Range": f"bytes={have}-"} if have else {}
            with requests.get(url, stream=True, timeout=60, headers=hdr) as r:
                if r.status_code == 416:      # already have it all
                    pass
                elif r.status_code not in (200, 206):
                    raise RuntimeError(f"HTTP {r.status_code}")
                else:
                    if r.status_code == 200:
                        have = 0               # server ignored Range: start again
                    clen = int(r.headers.get("Content-Length", 0) or 0)
                    if r.headers.get("Content-Encoding"):
                        clen = 0               # the length is of the compressed copy; what we write is not
                    want_total = have + clen if clen else 0
                    with open(part, "ab" if have else "wb") as fh:
                        for chunk in r.iter_content(1 << 20):
                            fh.write(chunk)
            break
        except Exception as e:
            last = str(e)
            time.sleep(3 * (attempt + 1))
    else:
        return "FAILED", last
    got = part.stat().st_size
    if want_total and got != want_total:
        return "FAILED", f"incomplete: got {got} of {want_total} bytes (rerun get to resume)"
    if exact and expected_bytes and got != expected_bytes:
        return "FAILED", f"size {got} != expected {expected_bytes} (rerun get to resume)"
    if got == 0:
        part.unlink()
        return "FAILED", "empty file received"
    if md5 and md5_of(part) != md5:
        part.unlink()
        return "FAILED", "md5 mismatch; file removed, rerun get"
    part.rename(dest)
    return "DOWNLOADED", "md5 ok" if md5 else "no md5 given"


def aspera_sdk():
    """(sdk_dir, key) if IBM's Aspera Transfer SDK (installed once with ascli) is present, else (None, None).
    ENA no longer accepts the old DSA key or the old ascp 3.9.x: it needs the SDK's ascp 4.x and aspera_bypass_rsa.pem."""
    sdk = Path(os.environ.get("ASPERA_SDK_DIR", Path.home() / ".aspera" / "sdk"))
    key = sdk / "aspera_bypass_rsa.pem"
    return (sdk, key) if (sdk / "ascp").exists() and key.exists() else (None, None)


def _progress(dest_dir, run, expected, stop, every=10):
    """While kingfisher works, print how much has arrived (kingfisher hides ascp's own progress line)."""
    t0 = time.time()
    while not stop.wait(every):
        have = sum(f.stat().st_size for f in dest_dir.glob(f"{run}*") if f.is_file())
        elapsed = int(time.time() - t0)
        rate = have / max(elapsed, 1) / 1e6
        part = f" of about {gb(expected)}" if expected else ""
        print(f"    ... {run}: {gb(have)} received{part}, {elapsed // 60}m{elapsed % 60:02d}s, {rate:.1f} MB/s", flush=True)


def gz_reads(path):
    """Number of reads (FASTQ records) in a fastq.gz, or None if the file does not read cleanly to the end.
    One pass does both jobs: it proves the download is complete and counts the reads."""
    import gzip
    lines = 0
    try:
        with gzip.open(path, "rb") as fh:
            while True:
                chunk = fh.read(1 << 24)
                if not chunk:
                    break
                lines += chunk.count(b"\n")
    except (OSError, EOFError):
        return None
    return lines // 4


def ena_read_count(run):
    """The number of reads ENA records for a run, or None if ENA cannot be asked."""
    import requests
    url = f"https://www.ebi.ac.uk/ena/portal/api/filereport?accession={run}&result=read_run&fields=run_accession,read_count&format=tsv"
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=30)
            if r.status_code == 200:
                rows = [ln.split("\t") for ln in r.text.strip().splitlines()[1:]]
                for row in rows:
                    if row and row[0] == run and len(row) > 1 and row[1].strip().isdigit():
                        return int(row[1])
                return None
        except Exception:
            pass
        time.sleep(2 * (attempt + 1))
    return None


def good_fastqs(dest_dir, run):
    """Complete fastq.gz files of a run, as {file: reads}. Broken or half-finished ones are deleted so they are fetched again."""
    good = {}
    for f in sorted(dest_dir.glob(f"{run}*.fastq.gz")):
        n = gz_reads(f) if f.stat().st_size > 0 else None
        if n is not None:
            good[f] = n
        else:
            print(f"    {f.name} is incomplete: removing it so it is downloaded again", flush=True)
            f.unlink()
    return good


def check_reads(counts, expected):
    """-> (True / False / None, note). True: reads match ENA. False: they do not. None: could not be checked.
    Paired runs have the same number of reads in each file; a run may also have an extra file of unpaired reads."""
    n = list(counts.values())
    shown = " + ".join(f"{x:,}" for x in n)
    if expected is None:
        return None, f"{shown} reads (ENA could not be asked, so not compared)"
    if all(x == expected for x in n) or sum(n) == expected or n[0] == expected:
        return True, f"{shown} reads = ENA's {expected:,}"
    return False, f"{shown} reads but ENA records {expected:,}"


def _drop(files):
    for f in files:
        f.unlink()


def kingfisher_get(run, dest_dir, threads=8, attempts=3, expected=0):
    """Fetch one run with kingfisher, using the same call and retries as the working Snakefile_autocycler.smk:
    kingfisher get -r RUN -m ena-ascp aws-http prefetch -f fastq.gz ...  (ENA by Aspera first, then Amazon, then NCBI).
    Every file is then tested to read to the end, and its reads are counted and compared with ENA's count."""
    exe = shutil.which("kingfisher")
    if not exe:
        return "FAILED", "kingfisher not found; run this in the acquire environment: pixi run -e env-acquire download-get ..."
    dest_dir.mkdir(parents=True, exist_ok=True)
    ena_reads = None
    have = list(dest_dir.glob(f"{run}*.fastq.gz"))
    if have:
        print(f"    checking the {len(have)} file(s) already here (reads to the end, and the read count) ...", flush=True)
        good = good_fastqs(dest_dir, run)
        if good and len(good) != len(have):          # one file of a pair was broken: start the whole run again
            print("    part of this run was incomplete: removing all of it so the run is downloaded again", flush=True)
            _drop(good)
            good = {}
        if good:
            ena_reads = ena_read_count(run)
            ok, note = check_reads(good, ena_reads)
            if ok is not False:
                return "EXISTS", f"already here; {note}"
            print(f"    {note}: removing the files so the run is downloaded again", flush=True)
            _drop(good)
    cmd = [exe, "get", "-r", run, "-m", "ena-ascp", "aws-http", "prefetch", "-f", "fastq.gz",
           "--output-directory", str(dest_dir), "--download-threads", str(threads),
           "--extraction-threads", str(threads), "--force"]
    env = dict(os.environ)
    sdk, key = aspera_sdk()
    if sdk:       # use the new ascp and the new key; otherwise ENA's Aspera refuses the login and kingfisher falls back
        env["PATH"] = f"{sdk}{os.pathsep}{env.get('PATH', '')}"
        cmd += ["--ascp-ssh-key", str(key)]
    last = ""
    for attempt in range(1, attempts + 1):
        # Not captured: kingfisher's own progress bar shows on screen, so you can see it is working.
        stop = threading.Event()
        threading.Thread(target=_progress, args=(dest_dir, run, expected, stop), daemon=True).start()
        try:
            rc = subprocess.run(cmd, env=env).returncode
        finally:
            stop.set()
        files = {}
        if rc == 0:
            print(f"    checking {run}: reads to the end, and the read count ...", flush=True)
            n_before = len(list(dest_dir.glob(f"{run}*.fastq.gz")))
            files = good_fastqs(dest_dir, run)
            if files and len(files) != n_before:      # a file was broken: do not accept half a run
                _drop(files)
                files = {}
        if rc == 0 and files:
            if ena_reads is None:
                ena_reads = ena_read_count(run)
            ok, note = check_reads(files, ena_reads)
            if ok is False:
                last = note
                print(f"    {note}: removing the files and trying again", flush=True)
                _drop(files)
            else:
                size = sum(f.stat().st_size for f in files)
                return "DOWNLOADED", f"kingfisher: {', '.join(sorted(f.name for f in files))} ({gb(size)}); {note}"
        else:
            last = f"kingfisher exit status {rc}, no fastq.gz produced (see the messages above)"
        print(f"    attempt {attempt} of {attempts} failed", flush=True)
    return "FAILED", last


def mount_point(path):
    """The mount point that holds `path` (the nearest ancestor that is a mounted drive)."""
    p = Path(os.path.abspath(path))
    while not os.path.ismount(p) and p != p.parent:
        p = p.parent
    return p


def check_mount(project):
    """Stop if the project sits under /media, /mnt or /run/media but that drive is not mounted:
    the folder would then be created on the system drive, which is usually too small."""
    mp = mount_point(project)
    if str(mp) == "/" and str(Path(project).resolve()).startswith(("/media/", "/mnt/", "/run/media/")):
        sys.exit(f"STOPPED: {project} is under an external-drive location, but no drive is mounted there, so files would be written to the system drive.\n"
                 "Mount the drive (open it in your file manager, or check with: findmnt | grep media) and run the command again.")
    return mp


def cmd_get(a):
    D, project, acq = paths(a.D)
    plan = acq / "download_plan.tsv"
    if not plan.exists():
        sys.exit("No download_plan.tsv. Run the 'plan' step first.")
    mp = check_mount(project)
    rows = [r for r in read_tsv(plan) if (not a.only or r["repository"] == a.only)]
    use_king = a.method == "kingfisher"   # the default: the route proven in Snakefile_autocycler.smk
    todo = [r for r in rows if r["status"] == "OK" and not (use_king and r["repository"] == "sra")]
    king_runs = {}
    expected_bytes = {}
    for r in rows:
        if r["repository"] == "sra" and r.get("run") and str(r.get("bytes", "")).strip():
            expected_bytes[r["run"]] = expected_bytes.get(r["run"], 0) + int(float(r["bytes"]))
    if use_king:
        for r in rows:
            if r["repository"] == "sra" and r.get("run") and r["status"] in ("OK", "NO_FASTQ_ON_ENA"):
                king_runs[r["run"]] = Path(r["run_dir"]) if r.get("run_dir") else project / "02_raw_data" / "sequence_reads" / r["study"] / r["run"]
    sized = [r for r in rows if r["status"] == "OK"]      # kingfisher runs count towards the size too
    total = sum(int(float(r["bytes"])) for r in sized if str(r.get("bytes", "")).strip())
    print(f"{len(todo)} files" + (f" and {len(king_runs)} SRA runs via kingfisher" if king_runs else "") + f", {gb(total)} (sizes of some files may be unknown)")
    if total > a.max_gb * 1e9:
        sys.exit(f"That is {gb(total)}, more than --max-gb {a.max_gb}. Narrow your approvals, or rerun with a larger --max-gb if you have the disk space.")
    if not todo and not king_runs:
        sys.exit("Nothing to download.")
    free = shutil.disk_usage(project if project.exists() else project.parent).free
    print(f"Free disk space here: {gb(free)}   Drive: {mp}   Destination: {project / '02_raw_data'}")
    if total > free * 0.9:
        sys.exit("Not enough free disk space for this plan.")
    if king_runs:
        sdk, key = aspera_sdk()
        print("\nHow each SRA run is fetched (kingfisher tries these in order and moves on only if one fails):")
        print("  1. ENA by Aspera   - ENA's ready-made fastq.gz files")
        if sdk:
            print(f"                       Aspera SDK found in {sdk}: ready to use")
        else:
            print("                       Aspera SDK NOT found (see the README, 'Faster ENA downloads'): this step will fail and the next one is used")
        print("  2. Amazon copy     - public copy of the SRA archive; fastq rebuilt from it")
        print("  3. NCBI prefetch   - last resort; fastq rebuilt from the SRA archive")
        print("  Each run is tried up to 3 times. Files from 2 or 3 can be ~10% larger than ENA's sizes (same reads).")
        print("  Kingfisher's own progress is shown below; it says which source it is using.\n")
    if not a.yes and input("Download now? [y/N] ").strip().lower() not in ("y", "yes"):
        sys.exit("Stopped. Nothing downloaded.")
    manifest = project / "99_logs_manifests" / "download_manifest.tsv"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    new = not manifest.exists()
    failed = 0
    with open(manifest, "a", newline="", encoding="utf-8") as mf:
        w = csv.writer(mf, delimiter="\t")
        if new:
            w.writerow(["time", "repository", "item", "run", "file", "bytes", "status", "note"])
        def log(r, status, note, size=""):
            w.writerow([datetime.now().isoformat(timespec="seconds"), r["repository"], r["item"], r.get("run", ""),
                        r.get("file_name", ""), size, status, note])
            mf.flush()
        for i, r in enumerate(todo, 1):
            exp = int(float(r["bytes"])) if str(r.get("bytes", "")).strip() else 0
            print(f"[{i}/{len(todo)}] {r['file_name']}", flush=True)
            status, note = fetch(r["url"], Path(r["dest"]), exp, r.get("md5", ""))
            failed += status == "FAILED"
            log(r, status, note, exp)
            if status == "FAILED":
                print(f"    FAILED: {note}")
        for i, (run, dd) in enumerate(king_runs.items(), 1):
            print(f"[kingfisher {i}/{len(king_runs)}] {run}", flush=True)
            status, note = kingfisher_get(run, dd, a.threads, expected=expected_bytes.get(run, 0))
            failed += status == "FAILED"
            log({"repository": "sra", "item": run, "run": run}, status, note)
            if status == "FAILED":
                print(f"    FAILED: {note}")
    print(f"\nDone. {failed} failed. Manifest: {manifest}")
    if failed:
        print("Run the same get command again: finished files are skipped and partial ones resume.")


def cmd_inventory(a):
    """One table of what multi-omics data exists, by organism and kind of data (nothing is downloaded)."""
    D, project, acq = paths(a.D)
    src = acq / "multiomics_review.tsv"
    if not src.exists():
        cmd_review(a)
    kinds = {"geo": "transcriptome", "proteomexchange": "proteome", "pride": "proteome",
             "metabolights": "metabolome", "metabolomics_workbench": "metabolome", "workbench": "metabolome"}
    import re
    rows = []
    skipped = {"GPL": 0, "GSM": 0}
    for r in read_tsv(src):
        acc = r["accession"]
        if acc[:3] in skipped:        # platforms and single samples belong to a series; they are not studies
            skipped[acc[:3]] += 1
            continue
        org = clean_org(r.get("organism", ""))
        if org.count(";") >= 3:
            org = f"multi-species study ({org.count(';') + 1} organisms)"
        n = re.search(r"\d+", r.get("n_samples", "") or "")
        title = r.get("title", "")
        m = re.search(r"cultivated on (.+?) or (.+)$", title)      # titles often state the comparison
        rows.append({"data_type": kinds.get(r["repository"].lower(), r["repository"]), "repository": r["repository"],
                     "accession": acc, "organism": org, "title": title,
                     "n_samples": n.group(0) if n and not r["n_samples"].startswith("IntegerElement(2") else (n.group(0) if n else ""),
                     "pubmed_ids": ";".join(re.findall(r"\d+", r.get("pubmed_ids", "") or "")),
                     "condition_compared": f"{m.group(1)} vs {m.group(2)}" if m else "", "reuse_mode": "", "notes": ""})
    out = acq / "multiomics_inventory.tsv"
    old = {}
    if out.exists():
        old = {(r["repository"], r["accession"]): r for r in read_tsv(out)}
    for r in rows:      # keep what you typed in the three blank columns on an earlier run
        o = old.get((r["repository"], r["accession"]))
        if o:
            for c in ("condition_compared", "reuse_mode", "notes"):
                if o.get(c, "").strip():          # only keep what you actually typed
                    r[c] = o[c]
    rows.sort(key=lambda r: (r["data_type"], r["organism"], r["accession"]))
    write_tsv(out, ["data_type", "repository", "accession", "organism", "title", "n_samples", "pubmed_ids",
                    "condition_compared", "reuse_mode", "notes"], rows)
    print(f"{len(rows)} studies -> {out}  (left out: {skipped['GPL']} platform and {skipped['GSM']} single-sample GEO records, which belong to a series)\n")
    counts = {}
    for r in rows:
        org = (r["organism"] or "(not stated)").split(";")[0].strip()
        org = " ".join(org.split()[:2]) if org[:1].isupper() else org        # species level: drop strain names
        counts.setdefault(org, {}).setdefault(r["data_type"], 0)
        counts[org][r["data_type"]] += 1
    kinds_seen = sorted({r["data_type"] for r in rows})
    print(f"{'organism':45s} " + " ".join(f"{k:>13s}" for k in kinds_seen))
    for org in sorted(counts):
        print(f"{org[:45]:45s} " + " ".join(f"{counts[org].get(k, 0):13d}" for k in kinds_seen))
    print("\nFill in condition_compared (for example glucose vs feather), reuse_mode (processed or reanalyse raw) and notes by hand.")


def cmd_relocate(a):
    """Move runs downloaded earlier into the folder the current plan names for them (no downloading)."""
    D, project, acq = paths(a.D)
    plan = acq / "download_plan.tsv"
    if not plan.exists():
        sys.exit("No download_plan.tsv. Run the 'plan' step first.")
    moved = 0
    seen = set()
    for r in read_tsv(plan):
        if r["repository"] != "sra" or not r.get("run") or not r.get("run_dir") or r["run"] in seen:
            continue
        seen.add(r["run"])
        old = project / "02_raw_data" / "sequence_reads" / r["study"] / r["run"]
        new = Path(r["run_dir"])
        if old != new and old.exists() and not new.exists():
            print(f"{'would move' if a.dry_run else 'moving'}: {old}  ->  {new}")
            if not a.dry_run:
                new.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old), str(new))
            moved += 1
    print(f"{moved} run folders {'would be ' if a.dry_run else ''}moved.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("review"); p.add_argument("D"); p.set_defaults(f=cmd_review)
    p = sub.add_parser("plan"); p.add_argument("D")
    p.add_argument("--include-derived", action="store_true", help="also fetch derived-MAG experiments of approved studies")
    p.add_argument("--pride-raw", action="store_true", help="also fetch PRIDE raw instrument files (large)")
    p.add_argument("--metabolomics-raw", action="store_true", help="also fetch the MetaboLights study data files (raw or converted; large)")
    p.set_defaults(f=cmd_plan)
    p = sub.add_parser("inventory"); p.add_argument("D"); p.set_defaults(f=cmd_inventory)
    p = sub.add_parser("relocate"); p.add_argument("D")
    p.add_argument("--dry-run", action="store_true", help="show what would move, move nothing")
    p.set_defaults(f=cmd_relocate)
    p = sub.add_parser("get"); p.add_argument("D")
    p.add_argument("--only", choices=["sra", "geo", "pride", "metabolights", "metabolomics_workbench"])
    p.add_argument("--method", choices=["ena", "kingfisher"], default="kingfisher",
                   help="how SRA reads are fetched. kingfisher (default): the proven route, needs -e env-acquire. ena: direct ENA fastq files, md5-checked, no Aspera needed")
    p.add_argument("--threads", type=int, default=8, help="kingfisher download and extraction threads (default 8)")
    p.add_argument("--max-gb", type=float, default=20.0, help="refuse plans larger than this (default 20)")
    p.add_argument("--yes", action="store_true", help="do not ask before downloading")
    p.set_defaults(f=cmd_get)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
