# Discoveryflow — three worked investigations

Project-based fast-tracking of practical skills: actual observations and reproducible activities

*Compatible with Reference Wizard v3.2.6*

These worked investigations document our live development runs alongside their observed outputs, updated with current v3.2.6 commands for new projects. **Do not run commands directly over the bundled example folders.** The accompanying [selected evidence excerpts](../examples/README.md) contain actual archived result columns and validation summaries, not complete executable projects or full raw-data archives. Always record your own search date and results, as live public databases change continuously.

**How to use these worked investigations**

Each worked investigation in this guide follows the same structured, four-stage workflow **(Stages A–D)** and **Command–Comprehend–Curate–Verify (CCCV)** cycle described in the main [Discoveryflow README](../README.md) *(Section 1.4 and Section 1.5)*. Rather than running opaque pipelines, these exercises show how a real biological question moves step by step from search planning to verified evidence.

**Overview of the four operational stages (Stages A–D)**

**Stage A** **-** **Plan the investigation *(README Section 6)*:** Define your biological question, set up your project folders *(README Section 4)*, choose target repositories *(README Section 2)*, write explicit search expressions *(README Section 3)*, and verify your generated YAML plans (A1–A2).

**Stage B -** **Execute literature and molecular searches *(README Section 7)*:** Run dry-run checks (B1), retrieve molecular dataset metadata (B2), and run independent PubMed and OpenAlex literature searches (B3).

**Stage C -** **Curate and approve evidence *(README Section 8)*:** Generate summary tables (C1–C3), reconcile references and export them to Zotero (C4 and the companion [From RIS to scientific writing guide](ZOTERO_SCIENTIFIC_WRITING.md)), examine biological relevance (C5), and commit explicit dataset download approvals (C6).

**Stage D - Acquire and verify approved datasets *(README Section 8)*:** Generate an acquisition plan (D1), check file sizes and disk space (D2), download only approved datasets (D3), and verify file integrity and manifests (D4).

**Quick reference: The eight Wizard steps in Stage A *(README Section 6.2)***

In **Part A** of each exercise below, the summary table corresponds directly to the eight interactive prompts in discovery-wizard-v326:

**Step 1 - Question:** Choose the biological-question route (1) or published paper DOI route (2) to record research intent.

**Step 2 - Project filing:** Select an environmental category (T1–T5 or Other), sub-environment, project name, and base folder outside the software directory.

**Step 3 - Search expressions:** Enter one plain or Boolean expression per line (zero automatic keyword expansion).

**Step 4 - Data categories:** Choose SRA (1), GEO (2), PRIDE (3), and/or MetaboLights and Metabolomics Workbench (4), or press Enter for literature only.

**Step 5 - SRA settings:** Set library source (5A), library strategy (5B), sequencing platforms (5C), record cap (5D), and optional known accessions (5E) *(skipped if SRA is not selected)*.

**Step 6 - Dates and literature:** Set optional publication year bounds, per-source record caps, and optional Europe PMC accession extraction *(PubMed only)*.

**Step 7 - Other repositories:** Review reused Boolean expressions for GEO/MetaboLights or enter plain independent terms for PRIDE/Metabolomics Workbench *(skipped if none selected)*.

**Step 8 - Final review:** Inspect all parameters, repository syntax, planned/blocked/executable logical counts, and output file paths before writing the plan (Y/R/N).

> **Before you begin:** Use the projects base directory chosen during central installation. In each fresh investigation, set `R` to the full project root printed by the Wizard, `D="$R/01_discovery"` and `PROJECT=$(basename "$R")` as in README Section 6.4. Re-establish these variables in every new terminal. The project names in the recorded tables are historical names; your own project may differ.  Make sure your workstation environment and NCBI_EMAIL credentials are configured *(README Section 5)*, and remember that the tables below record our live development runs alongside offline v3.2.6 replay plans. Always run the Wizard in a fresh project folder rather than executing commands over existing archive directories.

# Exercise 1 - Geothermal microbial environments

**Biological question:** What publicly available shotgun metagenomic sequencing data from New Zealand, USA and Iceland geothermal hot springs could be used for MAG reconstruction, taxonomic characterisation and investigation of novel metabolic capabilities?

## A. Plan the investigation

<table>
<colgroup>
<col style="width: 28%" />
<col style="width: 71%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>Wizard setting</strong></th>
<th><strong>Recorded plan <em>(offline v3.2.6 replay)</em></strong></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><strong>Project</strong></td>
<td>nz_usa_iceland_v325_test</td>
</tr>
<tr class="even">
<td><strong>Filing</strong></td>
<td>T3 Aero &amp; Boundary / geothermal_hot_springs</td>
</tr>
<tr class="odd">
<td><strong>SRA expressions</strong></td>
<td>("hot spring" OR "hot springs") AND "New Zealand"<br />
("hot spring" OR "hot springs") AND (USA OR "United States")<br />
("hot spring" OR "hot springs") AND Iceland</td>
</tr>
<tr class="even">
<td><strong>Source / strategy</strong></td>
<td>METAGENOMIC / WGS</td>
</tr>
<tr class="odd">
<td><strong>SRA filters</strong></td>
<td>{"max": 5000, "verbosity": 3, "source": "METAGENOMIC", "strategy": "WGS"}</td>
</tr>
<tr class="even">
<td><strong>Literature</strong></td>
<td>PubMed + OpenAlex; one shared plan</td>
</tr>
<tr class="odd">
<td><strong>Logical requests</strong></td>
<td>27 planned / 0 blocked</td>
</tr>
<tr class="even">
<td><strong>Platforms</strong></td>
<td>All seven non-CAPILLARY identifiers</td>
</tr>
<tr class="odd">
<td><strong>Literature settings</strong></td>
<td>No year restriction; 5,000/source/expression; Europe PMC OFF in original plan; optional extraction added during curation</td>
</tr>
<tr class="even">
<td><strong>Additional repositories</strong></td>
<td>None</td>
</tr>
</tbody>
</table>

Use the recorded settings above to generate your own YAML and search-request TSV. Historical replay plans are retained in the author's validation archive. Start the Wizard in a fresh project:

```bash
pixi run discovery-wizard-v326
```

## B. Retrieve and examine metadata

Before running the following commands, set `R`, `D` and `PROJECT` for your new investigation (README Section 6.4).

```bash
pixi run -e env-both check-discovery-v2 "$D/discovery_search.yaml"
pixi run -e env-both run-discovery-v2 "$D/discovery_search.yaml" 2
pixi run literature-search "$D"
```

Set up $D using step **A2** from your own NEXT_STEPS_discovery.md first. If a literature inventory already exists, inspect it and run the appropriate single-source recovery command rather than repeating both searches.

| **Live measurement**  | **Observed**                                                                |
|-----------------------|-----------------------------------------------------------------------------|
| **SRA**               | 21 logical searches; 1,572 detailed records; 1,563 experiments; 227 studies |
| **PubMed / OpenAlex** | 1,224 / 1,507 unique                                                        |
| **Reconciled**        | 2,479 = 252 shared + 972 PubMed-only + 1,255 OpenAlex-only                  |
| **RIS**               | 2,476 titled records; 3 excluded untitled                                   |

## C. Curate and approve

Remember that geographic project filing is purely organisational and never filters a search. Optional Europe PMC accession extraction and linked review identified candidate publication links for 548 experiments, leaving 1,015 without an exact candidate match. Always verify actual sample locations from BioSample metadata and the papers themselves—a publication accession alone never proves geographic origin.

In this exercise, **Tiger Bath SRX8035538** (SRR11457943, SAMN14506364, PRJNA622280/SRP254733) was approved for download, whereas **Cub Bath SRX8035539** and **Raoul SRX7174586** were deferred. *(Note: The older integrated review snapshot still shows a blank decision for Tiger Bath, while the transfer utility properly preserves the approval recorded in the original review table.)*

The 2,479 combined literature records contained 80 embedded newlines, making physical line counting misleading—always use a TSV-aware tool to count logical records. Three untitled records (B001964, B002409, and B002426) remained safely in the main inventory and were excluded only from the RIS export; never mistake an untitled export exclusion for a biological relevance judgement.

## D. Acquire and verify

The selected Tiger Bath paired-end read files were downloaded using the existing workflow (ENA Aspera was attempted first, falling back cleanly to AWS HTTP), and both download completion and FASTQ integrity were verified during development. Note that the full download manifest is omitted here, and the public evidence excerpts do not include raw read files—this step demonstrates targeted read retrieval rather than full MAG recovery or an exhaustive geographic survey.

## Current commands and evidence checkpoints

Only generate review tables and export files if the required inputs exist and there is no prior curation to protect:

```bash
pixi run summarise-sra "$D/sra/combined/${PROJECT}_all_results.tsv"
pixi run literature-reconcile "$D"
pixi run literature-export "$D"
```

For optional accession linkage, follow the exact **C5** commands in your NEXT_STEPS_discovery.md *(Exercise 1 historically used linked_review_v2_test, whereas Exercise 3 used linked_review_v2, always verify a directory's identity before substituting paths):*

```bash
ER="$D/sra/combined/${PROJECT}_all_results_review_experiments.tsv"
BR="$D/reconciliation/linked_review_v2/biological_review.tsv"
pixi run review-preview "$BR" "$ER"
# Only after resolving errors and reviewing changes:
pixi run review-apply "$BR" "$ER"
```

Where approved molecular datasets exist, generate and inspect the acquisition plan before starting any download (and read the manifest and verify files afterward—do not download raw reads simply to reproduce this guide):

```bash
pixi run download-plan "$D"
pixi run -e env-acquire download-get "$D"
```

### Learning checkpoint

> How does your query wording and the metadata affect geographic coverage? Why is the absence of a record not evidence of absence?

# Exercise 2 — *Fervidobacterium* isolate genomics

**Biological question:** Which species of the genus Fervidobacterium have been cultured and characterised, and what evidence exists for species that have yet to be cultured?

## A. Plan the investigation

| **Wizard setting**          | **Recorded plan (offline v3.2.6 replay)**                                     |
|-----------------------------|-------------------------------------------------------------------------------|
| **Project**                 | fervidobacterium_genus_isolate_genomics                                       |
| **Filing**                  | T3 Aero & Boundary / geothermal_hot_springs                                   |
| **SRA expressions**         | Fervidobacterium                                                              |
| **Source / strategy**       | GENOMIC / WGS                                                                 |
| **SRA filters**             | {"max": 5000, "verbosity": 3, "source": "GENOMIC", "strategy": "WGS"}         |
| **Literature**              | PubMed + OpenAlex; one shared plan                                            |
| **Logical requests**        | 9 planned / 0 blocked                                                         |
| **Platforms**               | All seven non-CAPILLARY identifiers                                           |
| **Literature settings**     | No year restriction; 5,000/source/expression; Europe PMC OFF in original plan |
| **Additional repositories** | None                                                                          |

Use the recorded settings above to generate your own YAML and search-request TSV. Historical replay plans are retained in the author's validation archive. Start the Wizard in a fresh project:

```bash
pixi run discovery-wizard-v326
```

## B. Retrieve and examine metadata

Before running the following commands, set `R`, `D` and `PROJECT` for your new investigation (README Section 6.4).

```bash
pixi run -e env-both check-discovery-v2 "$D/discovery_search.yaml"
pixi run -e env-both run-discovery-v2 "$D/discovery_search.yaml" 2
pixi run literature-search "$D"
```

Set up $D using step **A2** from your NEXT_STEPS_discovery.md first, and use single-source recovery tasks if one literature inventory is already present.

| **Live measurement**  | **Observed**                                        |
|-----------------------|-----------------------------------------------------|
| **SRA**               | 7 platform searches; 9 experiments; 7 studies       |
| **PubMed / OpenAlex** | 97 / 214 unique                                     |
| **Reconciled**        | 215 = 96 shared + 1 PubMed-only + 118 OpenAlex-only |
| **RIS**               | 215; 117 records without PMID                       |

## C. Curate and approve

Querying GENOMIC/WGS across all platforms except Sanger targets raw isolate genomic reads rather than assembled genomes. Inspect DRR724714 (gondwanense Kr7), SRR253105 (nodosum Rt17-B1), SRR4096409 (gondwanense DSM13020), SRR4156092 (changbaicum DSM17883), and SRR35900080/81 (islandicum AW1)—treat these as candidate leads rather than verified cultivated species assignments until checked against the literature.

Meanwhile, two ERR records from ERP023956 (ERR3272639/40) require sample-provenance verification, and the UBA5816 derived MAG (SRR5323584) is not a cultured isolate candidate. (Note: No integrated review table is needed when Europe PMC accession extraction is turned OFF.) Never infer that an organism cannot be cultured simply from a MAG label or a lack of raw isolate reads—and because OpenAlex recovered early species descriptions that PubMed missed, be sure to inspect the original experimental papers.

The combined RIS file was imported into Zotero, and the live terminal check on 16 December confirmed 215 TY and 215 ER markers. Because the legacy export is intact, no rerun is needed; for a brand-new project, run literature-reconcile followed by literature-export.

## D. Acquisition boundary

No new isolate read downloads were performed in this exercise—only approve datasets for download after verifying sample provenance. For collaborative classroom projects, student groups can divide up complementary angles such as taxonomy/nomenclature, cultivation and physiology, geographical ecology, and genomics/metabolism, practising commands and verifying evidence individually before pooling their findings *(note that these group exercises are proposed teaching activities rather than assessed classroom outcomes)*.

## Current commands and evidence checkpoints

Only generate review tables and export files if the required inputs exist and there is no prior curation to protect:

```bash
pixi run summarise-sra "$D/sra/combined/${PROJECT}_all_results.tsv"
pixi run literature-reconcile "$D"
pixi run literature-export "$D"
```

Where approved molecular datasets exist, inspect the acquisition plan before any download, then check the manifest and verify files independently (do not download files simply to reproduce this guide):

```bash
pixi run download-plan "$D"
pixi run -e env-acquire download-get "$D"
```

> **Learning checkpoint:** What evidence distinguishes cultured isolates from derived MAGs? What additional literature would establish whether cultivation was ever attempted?

# Exercise 3 — Keratin degradation by Fervidobacterium

**Biological question:** What is known about keratin degradation by members of the genus Fervidobacterium, and what published literature and publicly available molecular data could be used to investigate the enzymes, metabolic pathways and mechanisms involved in the degradation of keratin-rich materials such as poultry feathers?

## A. Plan the investigation

<table>
<colgroup>
<col style="width: 25%" />
<col style="width: 74%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>Wizard setting</strong></th>
<th><strong>Recorded plan (offline v3.2.6 replay)</strong></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td><strong>Project</strong></td>
<td>fervidobacterium_keratin_degradation</td>
</tr>
<tr class="even">
<td><strong>Filing</strong></td>
<td>T3 Aero &amp; Boundary / geothermal_hot_springs</td>
</tr>
<tr class="odd">
<td><strong>SRA expressions</strong></td>
<td>Fervidobacterium AND (feather OR feathers)<br />
Fervidobacterium AND keratin<br />
Fervidobacterium AND keratinase<br />
Fervidobacterium AND (feather OR feathers OR keratin OR keratinase)</td>
</tr>
<tr class="even">
<td><strong>Source / strategy</strong></td>
<td>Unrestricted / Unrestricted</td>
</tr>
<tr class="odd">
<td><strong>SRA filters</strong></td>
<td>{"max": 5000, "verbosity": 3}</td>
</tr>
<tr class="even">
<td><strong>Literature</strong></td>
<td>PubMed + OpenAlex; one shared plan</td>
</tr>
<tr class="odd">
<td><strong>Logical requests</strong></td>
<td>60 planned / 0 blocked</td>
</tr>
<tr class="even">
<td><strong>Platforms</strong></td>
<td>All eight identifiers, including CAPILLARY</td>
</tr>
<tr class="odd">
<td><strong>Literature settings</strong></td>
<td>No year restriction; 5,000/source/expression; Europe PMC ON</td>
</tr>
<tr class="even">
<td><strong>Additional repositories</strong></td>
<td>GEO + PRIDE + MetaboLights + Metabolomics Workbench; cap 500 per query. GEO/MetaboLights use four Boolean expressions; PRIDE/Workbench use independent terms Fervidobacterium, keratin, keratinase, feather, feathers, keratin degradation.</td>
</tr>
</tbody>
</table>

Use the recorded settings above to generate your own YAML and search-request TSV. Historical replay plans are retained in the author's validation archive. Start the Wizard in a fresh project:

```bash
pixi run discovery-wizard-v326
```

## B. Retrieve and examine metadata

Before running the following commands, set `R`, `D` and `PROJECT` for your new investigation (README Section 6.4).

```bash
pixi run -e env-both check-discovery-v2 "$D/discovery_search.yaml"
pixi run -e env-both run-discovery-v2 "$D/discovery_search.yaml" 2
pixi run literature-search "$D"
```

Set up $D using step **A2** from your NEXT_STEPS_discovery.md first, and use single-source recovery tasks if one literature inventory is already present.

| **Live measurement**     | **Observed**                                                                                                      |
|--------------------------|-------------------------------------------------------------------------------------------------------------------|
| **Molecular searches**   | 52 logical molecular searches; 30 zero-result queries; SRA 16 rows, GEO 4, PRIDE 149, Workbench 3, MetaboLights 0 |
| **SRA**                  | 8 experiments; 3 studies; all TRANSCRIPTOMIC; 5 WGS strategy                                                      |
| **PubMed / OpenAlex**    | 21 / 41 unique                                                                                                    |
| **Reconciled and RIS**   | 41 = 21 shared + 20 OpenAlex-only                                                                                 |
| **Multiomics inventory** | 130 rows; 129 study-level records excluding GSM                                                                   |

## C. Curate and approve

Using broad keywords across multiomics repositories pulled in unrelated records—including human and mouse proteomics datasets and three metabolomics studies unrelated to Fervidobacterium—so always inspect each dataset rather than judging relevance by hit counts. In this live project, **GSE87380** and **PXD027063** were approved (with four PRIDE raw instrument ZIP files skipped under the existing raw-file safeguard), three unrelated Metabolomics Workbench studies were rejected, and no SRA experiments were approved.

The linked review matched two run accessions from PMID 42111188 to **SRX28625721** and **SRX28625729**. Notice also two key technical caveats in the SRA results:

- **Candidate duplicate depositions:** DRR672557/SRR33382697 and DRR672558/SRR33382696 report identical spot and base counts, though matching counts alone do not prove file identity.

- Multiple runs per experiment: SRX2193255 contains two runs (SRR4298644 and SRR4298645) totalling 69,573,865 spots and 3,548,267,115 bases (COMPLETE)—remember that technical sequencing runs are never independent biological replicates.

Independent study expansion retrieved **11 experiments** for SRP582309 and **4 experiments** for SRP090507 (compared with six experiments across the two studies in the initial search), including nine additional experiments testing alternative substrates. Never merge expanded study records into your existing inventory automatically—check experimental conditions and replicate identities first. (*Note: Both live review-preview and review-apply returned NO_CHANGES, and simulated approval/rejection transfers were verified strictly on test copies.)*

## D. Acquire and verify

The acquisition plan queued nine **GEO** and six **PRIDE** files (~0.31 GB total, plus four skipped raw files). Although intermittent HTTP network errors occurred (with no root cause established), resuming the download completed all 15 files cleanly. The PRIDE cytoplasm group file measured 112,548,004 bytes compared with 112,197,632 bytes planned. All five PRIDE data-file SHA-1 checks matched the repository's checksum.txt, and the three GEO gzip files plus six .xlsx ZIP structures passed local integrity checks (note that GEO checks were structural rather than verified against independent repository checksums).

Run local file integrity checks in the actual download directories. The provided PRIDE checksum list contains original Windows paths, so do not assume `sha1sum -c checksum.txt` will work unchanged. In the PXD027063 folder, compute the SHA-1 values and compare the five filenames and values with the corresponding entries in checksum.txt:

```bash
sha1sum *.group *.xlsx *.fasta
```

In the GSE87380 folder, test the gzip and spreadsheet structures:

```bash
gzip -tv */*.gz
for f in suppl/*.xlsx; do unzip -tq "$f"; done
```

## Current commands and evidence checkpoints

Only generate review tables and export files if the required inputs exist and there is no prior curation to protect:

```bash
pixi run summarise-sra "$D/sra/combined/${PROJECT}_all_results.tsv"
pixi run literature-reconcile "$D"
pixi run literature-export "$D"
pixi run multiomics-inventory "$D"
```

For optional accession linkage, use the exact **C5** commands in your NEXT_STEPS_discovery.md *(Exercise 1 historically used linked_review_v2_test, whereas Exercise 3 used linked_review_v2):*

```bash
ER="$D/sra/combined/${PROJECT}_all_results_review_experiments.tsv"
BR="$D/reconciliation/linked_review_v2/biological_review.tsv"
pixi run review-preview "$BR" "$ER"
# Only after resolving errors and reviewing changes:
pixi run review-apply "$BR" "$ER"
```

Where approved molecular datasets exist, inspect the acquisition plan before any download, then check the manifest and verify files independently (do not run acquisition simply to reproduce this guide):

```bash
pixi run download-plan "$D"
pixi run -e env-acquire download-get "$D"
```

### Learning checkpoint: What additional experiments or studies would be needed to confirm the biological mechanism of keratin degradation? Distinguish clearly between **genomic potential, RNA expression, protein detection, and demonstrated enzymatic activity**.
