#!/usr/bin/env python3
"""check_sources.py - are the outside data sources discoveryflow uses still where the scripts expect them?

Sends one small request to each source and says OK, MOVED (it answers, but from a new address) or FAILED.
A source that fails is asked once more after a few seconds, because outside servers are sometimes busy for a moment.
It downloads nothing of any size and changes nothing. Run it when a search or download suddenly fails,
or every few months.

    pixi run check-sources
"""
import sys
import time

import requests

# (name, what the pipeline uses it for, address, text that must appear in a good answer)
PROBES = [
    ("NCBI E-utilities", "SRA / PubMed searches (pysradb, Biopython, edirect)",
     "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=Fervidobacterium&retmax=1&retmode=json", "esearchresult"),
    ("NCBI GEO file archive", "GEO downloads (download-plan / download-get)",
     "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE87nnn/GSE87380/suppl/", "GSE87380"),
    ("ENA portal", "SRA read file lists and sizes",
     "https://www.ebi.ac.uk/ena/portal/api/filereport?accession=DRR724714&result=read_run&fields=run_accession,fastq_bytes&format=tsv", "DRR724714"),
    ("PRIDE archive", "PRIDE project records and file folders",
     "https://www.ebi.ac.uk/pride/ws/archive/v3/projects/PXD054269", "PXD054269"),
    ("Europe PMC", "paper search and accession mining",
     "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=GSE87380&format=json&pageSize=1", "hitCount"),
    ("EBI search (MetaboLights)", "MetaboLights search",
     "https://www.ebi.ac.uk/ebisearch/ws/rest/metabolights?query=Fervidobacterium&format=json&size=1", "hitCount"),
    ("Metabolomics Workbench", "Metabolomics Workbench search",
     "https://www.metabolomicsworkbench.org/rest/study/study_id/ST000001/summary", "ST000001"),
]


# The EBI search (MetaboLights) is a real search and can take 20 to 40 seconds, so it gets longer.
TIMEOUTS = {"EBI search (MetaboLights)": 180}   # observed 83 to 108 s on 22 Nov 2026
RETRY_WAIT = 5      # seconds before the one retry of a source that failed


def probe(name, use, url, must, timeout=None):
    timeout = timeout or TIMEOUTS.get(name, 40)
    t0 = time.time()
    try:
        r = requests.get(url, timeout=timeout, headers={"User-Agent": "discoveryflow-check_sources"})
    except Exception as e:
        return "FAILED", f"{type(e).__name__}: {str(e)[:120]}", time.time() - t0
    secs = time.time() - t0
    if r.status_code != 200:
        return "FAILED", f"HTTP {r.status_code} from {r.url[:100]}", secs
    if must not in r.text:
        return "FAILED", f"answered, but the expected text '{must}' is missing: the format may have changed", secs
    start_host = url.split("/")[2]
    final_host = r.url.split("/")[2]
    if r.history and final_host != start_host:
        return "MOVED", f"now answered from {r.url[:110]}", secs
    return "OK", "", secs


def main(probes=PROBES):
    bad = 0
    print(f"{'status':7s} {'source':27s} {'used for'}")
    for name, use, url, must in probes:
        limit = TIMEOUTS.get(name)
        if limit:
            print(f"        waiting for {name}; this can take up to {limit // 60 if limit % 60 == 0 else limit} {'minutes' if limit % 60 == 0 else 'seconds'}...", flush=True)
        status, note, secs = probe(name, use, url, must)
        tries = 1
        if status == "FAILED":          # servers are sometimes slow or busy for a moment: ask once more
            first_note = note
            first_secs = secs
            time.sleep(RETRY_WAIT)
            status, note, secs = probe(name, use, url, must)
            tries = 2
            secs += first_secs + RETRY_WAIT
            if status != "FAILED":
                note = "the server did not answer properly at the first try, the second try worked; nothing is wrong with your setup"
            else:
                note = f"{note} (failed twice)"
        bad += status == "FAILED"
        shown = f"({secs:.1f}s)" if tries == 1 else f"(2 tries, {secs:.1f}s in all)"
        print(f"{status:7s} {name:27s} {use}  {shown}")
        if note:
            print(f"        {note}")
    print()
    if bad:
        print(f"{bad} source(s) FAILED twice in a row. A single failure is often temporary, so try again in a few minutes.")
        print("If the same one still fails later, tell the maintainer which one:")
        print("the address or the format has probably changed. Searches and downloads from the other sources still work.")
        print("(This check ends with exit code 1 when any source failed; that does not mean the other sources are broken.)")
    else:
        print("All sources answered as expected.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
