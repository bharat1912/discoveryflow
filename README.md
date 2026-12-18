# Discoveryflow

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25369209.svg)](https://doi.org/10.5281/zenodo.25369209)

**Scientific citation:** Patel, B. K. C. (2026). *discoveryflow: biology-first discovery of published evidence and public research data* (Version 0.5.0) [Computer software]. Zenodo. [https://doi.org/10.5281/zenodo.25369210](https://doi.org/10.5281/zenodo.25369210).

For the record covering all versions, use [10.5281/zenodo.25369209](https://doi.org/10.5281/zenodo.25369209).

Biology-first discovery of published evidence and publicly deposited molecular data

Reference Wizard v3.2.6 · Validation snapshot: 16 December 2026

*About the version numbers:* **v0.5.0** is the Discoveryflow release (cite this one and quote it in bug reports). Wizard v3.2.6, exporter v0.2 and similar labels are the internal versions of individual components within that release.

Start here for the biology-first rationale and operational guide. Companion documents: [Three worked investigations](docs/WORKED_INVESTIGATIONS.md) and [From RIS to scientific writing](docs/ZOTERO_SCIENTIFIC_WRITING.md).

## Quick start

For 64-bit Linux (Ubuntu 24.04 tested), with [Pixi](https://pixi.sh) installed. Windows users may use a suitable Linux environment through WSL2, but that configuration has not been independently validated here. Discoveryflow does not require local analytical reference databases.

```bash
mkdir -p ~/software
cd ~/software
git clone https://github.com/bharat1912/discoveryflow.git
cd discoveryflow
pixi install --all
export NCBI_EMAIL='your-own-email@example.org'
pixi run discovery-wizard-v326
```

The Wizard guides you through eight steps and writes a search plan for your project. Set your own project base directory as described in Section 4. You then run the searches (Section 7), review the results and export the literature to Zotero as a RIS file (Section 8). For the recommended folder setup, see the central [Biology-First Bioinformatics installation guide](https://github.com/bharat1912/biology-first-bioinformatics); full details are in Section 5.

## Contents

| **Section**    | **Title and Purpose**                                                                                                                                       |
|----------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **1**          | **Introduction, operational overview, and the CCCV cycle** - Biological rationale, four operational stages, and active learning philosophy                  |
| **2**          | **Understanding databases and their interconnections** - Literature databases, primary molecular repositories, curated reference databases, and identifiers |
| **3**          | **Developing biological search strategies** - Boolean logic, repository-specific syntax rules, date bounds, and record limits                              |
| **4**          | **Project organisation and storage** - T1–T5 environmental filing, directory layout, and storage best practices                                             |
| **5**          | **Installation, verification, and preliminary tests** - Pixi environments, NCBI email setup, optional word tests, and inspection tools                      |
| **6**          | **Stage A: Prepare and verify your search plans** - The eight Wizard steps (1–8) and inspecting generated YAML/TSV plans (A1–A2)                            |
| **7**          | **Stage B: Execute literature and molecular searches -** Running searches across PubMed and OpenAlex (B1–B3)                                                |
| **8**          | **Stages C and D: Evaluate evidence and acquire approved datasets** - Curating results, managing references, and retrieving datasets (C1–C6 and D1–D4)      |
| **9**          | **Worked examples** - comparison of and guide to companion exercises                                                                                  |
| **10**         | **Relationship to analytical ecosystems and development status** - Hand-off to downstream Pixi workflows and current validation boundaries                  |
| **11**         | **Troubleshooting and supplementary documentation** - Diagnosing common issues and navigating repository reference files                                    |
| **12**         | **Use of AI, credits, citation, and licence** - Attribution, licensing, and author details                                                                  |
| **Appendix A** | **Glossary** - Key biological, repository, and computational terms                                                                                          |
| **Appendix B** | **Evidence register and release review points** - Validation records and release checklist                                                                  |

# 1. Introduction, operational overview, and the CCCV cycle

## 1.1 Why Discoveryflow was developed and how to use this guide

Every biological investigation begins with a question. Before designing new lab experiments or analysing molecular data, biologists need to know what has already been published, what molecular data are publicly available, and whether those datasets are actually suitable for answering their question. We developed **Discoveryflow** so biologists can carry out these checks systematically on their own computers.

### Bridging the knowledge and skills gap

Over the past three to four decades, advances in molecular biology, genome science, and computing have transformed biological research. For many biologists trained before these developments, and for students entering the field today, the challenge is not simply learning how to operate new software but also understanding how different types of biological data connect and how to use them together to answer a research question.

The **Biology-First Bioinformatics** framework is founded on a simple idea: understanding builds confidence, and confidence sparks curiosity and independent exploration. We designed the Pixi ecosystems not merely to package reproducible bioinformatics tools, but to lower the technical barriers to gaining hands-on experience. Discoveryflow gives biologists a practical starting point to bridge that skills gap through meaningful biological investigations, without needing to retrace the entire history of molecular biology and genomics first.

### How Discoveryflow connects to the 11 Pixi ecosystems

We designed 11 Pixi ecosystems in the Biology-First Bioinformatics collection so that biologists can undertake a wide range of biological investigations on their own computers without having to become software developers or IT specialists. Each Pixi ecosystem contains a curated set of tools tailored to a specific analytical area, such as microbial genome assembly and characterisation (taxonomy_bundle), genome-resolved metagenomics (mycoflow), viral genomics (viriflow), transcriptomics (transcriptflow), protein structure prediction (foldflow), and molecular-probe design (probeflow). Biologists can use these ecosystems independently or in combination, depending on their research questions and available data. Discoveryflow and taxonomy_bundle are public; the remaining ecosystems are at different stages of development, practical testing or planning (see the status table in the [collection overview](https://github.com/bharat1912/biology-first-bioinformatics)).

Some tools, such as Kingfisher, are deliberately included in more than one ecosystem, allowing biologists to undertake investigations without having to install every ecosystem in the collection. This duplication is an intentional design decision that supports independent operation. Shared tool versions and workflow compatibility should be checked before transferring data or combining workflows.

**Discoveryflow** is the starting point of this collection. It helps biologists in searching published literature and publicly available molecular data repositories, identifying records relevant to their biological questions, and logging and evaluating those results before any downstream analysis begins. Importantly, Discoveryflow is a foundational learning pathway, not a mandatory software dependency hurdle. If biologists wish to build confidence with modern molecular biology, genomics, and computational workflows, start with Discoveryflow. More experienced biologists who already possess the relevant biological understanding and computational skills can jump straight into the appropriate downstream Pixi ecosystems. Either way, both pathways are guided by the biological question and the evidence needed to address it.

The goal is to pull together relevant information from published experimental biology, genomics, metagenomics, transcriptomics, proteomics and metabolomics in the context of a single project. It is not necessary to master every discipline or to search every repository for every investigation.

### How biologists use Discoveryflow

Biologists can use Discoveryflow for several purposes:

- **Literature discovery:** To identify relevant publications when preparing a thesis, research proposal, review article or the introduction to a scientific paper.
  - Export search results in a format ready to import straight into **Zotero.**
  - Build and organise a lasting reference library in Zotero from the imported bibliographic records.
  - Use the Zotero library to insert citations and generate formatted bibliographies in documents prepared using LibreOffice Writer or Microsoft Word.

> *(Note: You can import bibliographic records without prior curation or approval, though full-text access may still depend on publisher restrictions. Within Discoveryflow, explicit approval is only required before downloading molecular data, whether raw or processed.)*

- **Molecular data discovery:** To find publicly available molecular datasets that can be analysed to address a biological question.
- **Comparative biological investigations:** To locate publicly available datasets that can be analysed alongside data generated in their own laboratories.
- **Learning and building confidence:** To find publications and their associated molecular datasets to gain practical experience with bioinformatics tools.
- **Developing new biological investigations:** To identify existing molecular datasets that can be reanalysed to address questions not explored in the original studies / publications.

## 1.2 What Discoveryflow does

A microbiologist's investigation often focuses on microbial communities inhabiting natural, engineered and host-associated environments, or on individual microorganisms isolated and cultured in the laboratory. In the Biology-First Bioinformatics collection, we organise these environments into five broad categories **(T1 to T5)**, each containing several sub-environments.

When investigating microbial communities, biologists generally ask three fundamental biological questions:

- **Who are they?** — The identity, diversity and abundance of the microorganisms present in an environment (microbial census).

- **What are they doing?** — The biological functions performed by these microorganisms (functional capabilities).

- **How are they doing it?** — The genes, enzymes and metabolic pathways through which microorganisms perform these functions (molecular mechanisms).

Biologists ask similar questions when studying pure cultures isolated in the laboratory. They may also wish to understand the ecological roles of these organisms and whether their metabolic capabilities can be harnessed for biotechnology.

Advances in molecular biology, genome science, and computing infrastructure over the past three to four decades have led to a rapid proliferation of published literature and publicly deposited molecular data. While this wealth of information creates unprecedented opportunities for new investigations, finding, accessing, filtering, and evaluating records relevant to a specific biological question has become increasingly challenging.

**Information alone does not generate knowledge.** Just as amino acids are the building blocks of proteins that must be assembled into specific sequences and folded into functional structures, biological information must be selected, organised, evaluated, and interpreted to generate biological knowledge.

Discoveryflow supports the initial stages of this process: discovering, retrieving, organising, curating, and verifying published literature and molecular dataset metadata relevant to a biological question.

Biologists can use the literature to establish what is already known and inspect molecular dataset metadata to assess what data are available for further investigation. They can then select suitable datasets for acquisition and analyse them using the appropriate Pixi ecosystems in the Biology-First Bioinformatics collection.

Ultimately, Discoveryflow guides biologists from an initial biological question to the selection of relevant scientific literature and molecular data from which new biological knowledge can be generated.

### From a simple question to interconnected research questions

A biological investigation often starts with a relatively straightforward question sparked by an observation, a lab result, a publication or simple curiosity. As you read papers and inspect molecular metadata, however, one question quickly branches into several interconnected ones. Because researchers describe experiments and deposit data in inconsistent ways, interpreting those records takes care. Before launching new analyses or lab experiments, you need to establish what is already known, how that evidence was generated, and what remains unresolved.

For example, in **Exercise 2** we asked which species of *Fervidobacterium* have been cultured and characterised, and what evidence exists for representatives not yet cultured. Our initial searches returned 97 PubMed records and nine SRA experiments across seven studies. Inspecting the metadata uncovered a derived metagenome-assembled genome (MAG) despite GENOMIC/WGS filters, two records tied to a pneumococcal study whose sample origin needed verification, and candidate isolate reads. These findings raised broader questions around microbial diversity, comparative genomics, physiology, and cultivation. Crucially, finding an uncultivated genome does not prove that cultivation was tried, or that an organism cannot be cultured; you have to check the published experimental evidence.

Deep scientific thinking involves more than retrieving information or executing a workflow. It requires reading publications critically, distinguishing observations from predictions, identifying inconsistencies and knowledge gaps, and formulating new hypotheses. Mapping out existing knowledge prevents wasted effort, while deliberate replication and independent checks remain essential parts of good science.

## 1.3 Continuing an investigation and evolution of the workflow

### Continuing an investigation after a break

Biologists often search multiple databases over several days and save publications and dataset records across different folders. When returning to a project after days, weeks, or months, it can be difficult to reconstruct the original search expressions, parameters, file locations, and reasons for selecting specific records.

Discoveryflow maintains a transparent, structured record of every investigation from the initial question to data acquisition. The interactive Wizard displays the choices made at each step, saves the search plan in human-readable **YAML** files, and generates both a **search-request TSV** and project-specific instructions (NEXT_STEPS_discovery.md). Together, these records allow biologists to reconstruct their decisions, inspect outputs, and resume work seamlessly. (*Note that generated instructions do not automatically track task completion; biologists must inspect actual output files, logs, and recorded decisions before moving to the next stage.)*

### How Discoveryflow evolved

Discoveryflow grew out of our investigations of publicly deposited sequencing data for microorganisms and microbial environments. Our initial workflow used pysradb to search SRA, Python scripts (including helpers.py) to build search arguments, Snakemake to coordinate computational tasks, and YAML files to record target organisms, environments, dates, platforms, and library settings. Separating parameters into YAML files allowed us to modify searches without altering the underlying workflow code.

As development progressed, we tested the workflow using organisms and environments (habitats) with known accession numbers to verify that our searches retrieved the expected datasets, and we subsequently integrated Kingfisher to download selected sequencing reads. We progressively expanded the pipeline to include PubMed literature searches, Europe PMC accession extraction, and queries across functional genomics, proteomics, and metabolomics repositories. Finally, we built the interactive **Wizard** to help biologists construct the YAML plans without needing to write configuration files by hand.

Our **Exercise 2** investigation also exposed an important gap in literature coverage. PubMed returned 97 records but omitted the original 1985 description of *Fervidobacterium nodosum*. Exploratory searches in **OpenAlex** recovered both that 1985 paper and the 1990 description of F. islandicum. Specifically, a broad OpenAlex search returned 1,213 matches, a title-and-abstract search returned 214, and a title-only search returned 106. (Those exploratory numbers reflect raw matches, not verified unique publications.) Live title-and-abstract retrieval subsequently yielded 214 unique OpenAlex records; reconciling them with the 97 PubMed records retained 215 scholarly records in total, 96 of which appeared in both sources.

As a result, OpenAlex is now built into Discoveryflow as a complementary literature source, with title-and-abstract searching set as the default. Combined discovery, reconciliation, RIS export, and Wizard guidance have all been validated for the tested plans. Europe PMC retains its distinct, optional role of extracting molecular database accessions from PubMed-linked full texts. *(See Exercise 2 for the full evidence and Section 3 for syntax rules.)*

The YAML configuration remains the bridge between biological requirements and computational execution. However, a successful software run does not guarantee that the retrieved records adequately answer the biological question. Verifying both the technical execution and the biological relevance of the output remains essential, which is why the **Command–Comprehend–Curate–Verify (CCCV)** approach is central to both developing and using Discoveryflow.

### Applications of Discoveryflow: From literature to new biological investigations

Researchers typically generate datasets to answer specific questions, yet deposited data often contain valuable information beyond the scope of the original study. Biologists can reanalyse public datasets, extend prior findings, compare public data against their own laboratory results, or combine complementary genomic, transcriptomic, proteomic, and metabolomic records - all before committing storage, computing power, laboratory resources, or funding.

For example, we have applied computational workflows to public metagenomic datasets from several Indian environments, including the **Jetpur and Vatva industrial wastewater treatment plants**, the **Gulf of Khambhat** and **Gulf of Kutch**, and the **Tattapani geothermal hot springs**. These studies illustrate genome-resolved analysis, metabolic capability prediction, and enzyme candidate screening for biotechnology. In future releases, we plan to incorporate these investigations—alongside proposed teaching examples from the **Vishwamitri and Mahi rivers -** as worked examples in the guide. *(Note: These river systems are planned educational additions rather than completed Discoveryflow benchmarks, and all computationally predicted functions require experimental verification.)*

This discovery approach extends beyond microbiology to plants, animals, and human systems, including disease, biomarker, and pharmaceutical research. However, comparing or integrating datasets from independent studies requires careful scrutiny of sample origins, collection conditions, experimental designs, analytical platforms, and processing pipelines. Even when datasets cannot be directly combined, they can still provide complementary evidence and help generate new hypotheses. Keep in mind that genomic potential, RNA expression, protein presence, and metabolite abundance represent distinct layers of biological evidence; no single layer alone proves active metabolic flux or biological function.

## 1.4 Operational overview: four stages and guide navigation

Discoveryflow divides a search investigation into four clear operational stages (Stages A–D), moving from theoretical concepts (Sections 1–3) and computer preparation (Sections 4–5) through practical execution (Sections 6–8) to worked examples (Section 9) and downstream analytical ecosystems (Section 10).

![Four stages, CCCV iteratively within all stages, literature and approved molecular outputs, ten downstream Pixi ecosystems](docs/images/discoveryflow-cccv.png)

Figure 1. The relationship between the four operational stages of Discoveryflow and the Command–Comprehend–Curate–Verify (CCCV) cycle. The four operational stages (A–D) provide a structured framework for planning searches, executing workflows, curating evidence, and acquiring approved molecular datasets. Biologists apply the CCCV cycle iteratively across all four stages to understand how commands, parameters, inputs, and outputs interact, critically evaluate biological evidence, and document their decisions. This CCCV approach extends beyond Discoveryflow to the other 10 Pixi ecosystems in the Biology-First Bioinformatics collection (as well as complementary non-Pixi pipelines).

| **Stage**                                             | **What the biologist does**                                                                                          | **Command or activity**                                         | **Principal output**                                                                   | **Online access?**                                                          |
|-------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------|----------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| A. PLAN – Prepare the search plan                     | Formulate the question; select and review search parameters; accept the plan; inspect generated files.               | Wizard v3.2.6; A1–A2                                            | Applicable YAML plans, search-request TSV and NEXT_STEPS Markdown                      | No for biological questions; (preliminary DOI lookup is an exception)       |
| B. EXECUTE – Run the searches                         | Validate the plan with a dry run; execute the applicable searches; inspect logs, counts, and workflow outputs        | B1 check; B2 molecular; B3 PubMed and OpenAlex                  | Raw search results, workflow logs and status tables                                    | No for dry run; yes for searches                                            |
| C. CURATE AND APPROVE - Evaluate the evidence         | Inspect publications and metadata, assess biological suitability and record approval decisions.                      | C1–C6: review, reconciliation, RIS, optional linkage, decisions | Review tables, combined RIS/NBIB files, and documented curation and approval decisions | Mostly local (reading papers and optional accession lookup require network) |
| D. ACQUIRE AND VERIFY -Download only what is approved | Review the acquisition plan; download only approved datasets if needed; verify the integrity of the downloaded files | D1–D4                                                           | Acquisition plan, raw data files, manifest and logs                                    | Yes for D1 and D3; local for inspection and verification                    |

The figure and operational table reflect the validated Wizard v3.2.6 and the integrated literature and acquisition-approval pathways. The activities are conditional on the investigation selected.

***(Note: Optional preliminary search-word tests in Section 5.3 can query online resources before Stage A. The eight Wizard steps belong strictly to Stage A; activity labels A1–D4 identify the subsequent practical steps in Sections 6–8 and NEXT_STEPS_discovery.md, not additional Wizard prompts. A literature-only plan omits molecular activities, while the DOI route starts from a known publication and generates tailored instructions.)***

## 1.5 The Command–Comprehend–Curate–Verify (CCCV) cycle

The **Command–Comprehend–Curate–Verify (CCCV)** cycle is a core principle of the Biology-First Bioinformatics approach. Rather than offering a collection of opaque, "push-button" workflows that hide how data are processed, we designed Discoveryflow to teach biologists how computational steps work-specifically, the direct relationship between a **command**, its **parameters**, its **input files**, and its **output files**. By practising the CCCV cycle, biologists learn to understand and critically evaluate retrieved information instead of running tools blindly and accepting outputs at face value.

- **Command:** Starting from a biological question, formulate search terms, choose explicit search parameters, and run the corresponding computational commands.

- **Comprehend:** Understand what each tool does with those parameters and inputs, what information it retrieves from literature and molecular repositories, what the metadata fields represent, and where search limitations lie.

- **Curate:** Examine, organise, and evaluate the relevance, reliability, and quality of the outputs, selecting publications and molecular datasets that genuinely address the biological question.

- **Verify:** Inspect workflow logs, output files, publications, accession numbers, metadata and recorded decisions to confirm that the computational operations have been performed correctly and that the information retrieved is reliable and appropriate to the biological question before proceeding.

The four operational stages **(Stages A–D)** provide a structured framework for practising this cycle. Because discovery is iterative, examining and verifying outputs in Stage C often reveals missing search terms, overly narrow parameters, or refined biological questions. When this happens, biologists can archive their existing search plan, results, and decisions, then return to the Wizard to build a revised plan.

Through this hands-on process, biologists develop a clear mental model of how bioinformatics tools operate alongside the strengths and limitations of public databases. Mastering how commands, parameters, inputs, and outputs interact builds practical confidence and enables biologists to conduct independent investigations.

Importantly, the CCCV cycle extends well beyond Discoveryflow. Once biologists grasp this command–parameter–input–output relationship, they can apply the exact same discipline across the other Pixi ecosystems in the Biology-First Bioinformatics collection—such as **taxonomy_bundle**, **mycoflow**, and **foldflow**. While software tools and algorithms will continue to evolve, the habits of asking meaningful biological questions, understanding how tools transform inputs into outputs, and critically verifying evidence remain essential.

### The importance of biological decision-making

Although biologists apply the CCCV cycle across all four stages of Discoveryflow, biological decision-making is particularly critical in **Stage C**. Computational workflows can retrieve and organise large volumes of information, but **only the biologist** can decide whether the retrieved publications and molecular datasets are relevant and suitable for answering the biological question.

Within Stage C, **curation** and **approval** are closely related but distinct activities:

- **Curation** involves examining, organising, and evaluating the biological relevance, reliability, quality, and completeness of the retrieved publications and molecular dataset records.

- **Approval** is the explicit, recorded decision by the biologist to select specific molecular datasets for acquisition in Stage D.

Biologists should always preserve the original search results and document their reasons for accepting, rejecting, or deferring particular datasets. Similarly, exporting bibliographic records to Zotero helps biologists organise, read, and evaluate the retrieved literature, but it does not imply that every exported publication is relevant, nor does it constitute approval of any associated molecular datasets.

### Biological findings and emerging questions

Alongside technical validation records, worked examples should include clear summaries of biological findings, study limitations, and emerging research questions. Taking time to reflect during Stage C helps biologists keep their original research goals in focus while learning new computational steps.

Running a successful workflow does not mean a biological investigation is finished. Reading relevant papers should happen before, during, and after computational analyses. What you uncover often sparks fresh literature searches, comparative studies, or new laboratory experiments.

## 1.6 Collaborative project-based fast-tracking of practical skills

Because biological knowledge is growing rapidly and spanning across disciplines, educators cannot rely solely on teaching separate tools in isolation. For instance, investigating opportunistic nontuberculous mycobacteria (**NTM,** occasionally referred to as mycobacteria other than tuberculosis, or **MOTT**) can quickly branch into taxonomy, ecology, physiology, host interactions, and molecular evidence. No single student can reasonably master every specialist area within one single course.

To bridge this gap, we propose that educators anchor learning around a shared biological question while student groups investigate different pieces of the puzzle. Each group reads the relevant literature, examines the evidence, builds hands-on computational skills, and evaluates its results in depth. Groups then share their biological findings, methods, limitations, and new questions with the rest of the class. Discussing and piecing these insights together helps students see the bigger biological picture through their peers' work.

Collaborative learning supports, rather than replaces, individual practical skills. Every student still needs enough hands-on experience to understand commands, parameters, inputs and outputs, evaluate evidence and contribute independently. In this project-based fast-tracking approach, the educator guides the class from information retrieval towards knowledge synthesis, critical scientific thinking and the development of new research questions.

**Exercise 2** illustrates how the *Fervidobacterium* investigation could be developed into a collaborative educational project. The companion exercise proposes group questions; classroom outcomes have not yet been formally assessed.

## Connecting Section 1 to Exercise 2

| **Concept introduced in Section 1**        | **Practical demonstration in Exercise 2**                                    |
|--------------------------------------------|------------------------------------------------------------------------------|
| Starting with a simple biological question | Cultured and yet-to-be-cultured *Fervidobacterium* species                   |
| Interconnected biological questions        | Taxonomy, ecology, physiology, cultivation and metabolism                    |
| Database coverage                          | PubMed and OpenAlex comparison                                               |
| Metadata inconsistencies                   | MAG-associated records and questionable sample provenance                    |
| Deep scientific thinking                   | Reading, evaluating and synthesising published evidence                      |
| Collaborative project-based learning       | Groups investigating complementary biological questions                      |
| Collective learning outcomes               | Groups presenting and integrating their findings                             |
| Emerging research opportunities            | Comparative genomics, cultivation strategies and experimental investigations |

The companion exercise establishes a relationship between the concepts introduced here and their practical application in Section 9.

# 2. Understanding databases and their interconnections

Before using Discoveryflow, biologists need to understand what information is held in public databases, how that information is organised, and how different databases can be searched. Developing an effective search plan rests on three core considerations:

- **Database structure and links:** Understanding how literature databases and molecular data repositories are organised, including how publications link to publicly deposited molecular data.

- **Repository selection:** Knowing which databases Discoveryflow supports and choosing those best suited to the biological question.

- **Query formulation:** Constructing searches using accurate biological terminology, Boolean operators and repository-specific search parameters and filters to retrieve relevant publications and molecular dataset records.

Mastering these three areas helps biologists design focused search plans, interpret results accurately, and diagnose why a query retrieves too many, too few, or zero records.

## 2.1 Categories of biological databases

Advances in molecular biology, genome science, and computing infrastructure have driven a rapid expansion in the volume and diversity of biological data. To make this information accessible worldwide, national and international organisations maintain public databases that collect, organise, preserve, and distribute scientific literature and molecular data.

Biologists query these resources to establish what has already been published, locate public datasets for reanalysis, benchmark newly generated data against characterised references, or explore the genetic and metabolic capabilities of organisms and communities.

An understanding of what these databases contain, how the information is organised, how the databases are interconnected and how they can be searched is therefore important for biologists undertaking modern biological investigations.

Biological databases fall into three broad categories:

- **Literature databases**, which index bibliographic details and abstracts about scientific publications.

- **Primary molecular data repositories**, which archive raw measurements, sequences, and experimental metadata submitted directly by biologists.

- **Specialised and curated reference databases**, which compile biological information that has been selected, classified, and annotated against established scientific criteria.

Although each category serves a distinct primary role, many databases are interconnected through shared identifiers and links between records. Several combine user-submitted records with curated annotations.

#### 2.1.1 Literature databases

Scientific findings are published across thousands of journals. Literature databases index articles from selected journals so researchers can search across disciplines from a single interface rather than checking individual journals one by one. However, no single database indexes every journal; coverage, inclusion criteria, article types, and available metadata vary across platforms.

- **PubMed:** Maintained by the National Center for Biotechnology Information (NCBI) at the US National Library of Medicine, PubMed is a freely accessible database covering biomedical and life sciences literature. Records typically include the article title, authors, journal, publication date, abstract, subject-indexing terms, and identifiers such as the PubMed identifier (PMID) and Digital Object Identifier (DOI). While PubMed links out to full-text articles where available, it is primarily a bibliographic and abstract database rather than a full-text archive.

- **OpenAlex:** A multidisciplinary scholarly information resource that indexes journal articles, books, chapters, theses, reference entries and other scholarly works. It provides bibliographic metadata, persistent OpenAlex identifiers, DOIs and other identifiers where available, citation relationships, and abstracts where indexed. Its complementary coverage is particularly valuable for discovering older experimental publications and literature outside PubMed. OpenAlex can be searched through its website or API (https://openalex.org/).

Discoveryflow now uses title-and-abstract searches by default for OpenAlex. Title-only searches are more focused, whereas broad searches can also match indexed full text and return incidental mentions. Neither database guarantees complete coverage; even a search without date restrictions can omit relevant publications.

- **PubMed Central (PMC):** Also maintained by NCBI, PMC is a free full-text archive of biomedical and life sciences articles. Deposited articles receive a PubMed Central identifier (PMCID). A single paper may therefore carry a PMID, a PMCID, and a DOI, each serving a distinct indexing role.

- **Europe PMC (ePMC):** Hosted by the European Bioinformatics Institute (EMBL-EBI), Europe PMC provides access to bibliographic records, abstracts, preprints, and open full-text articles. Full-text access is especially valuable for data discovery because researchers typically report dataset accession numbers in the Materials and Methods or Data Availability sections rather than in the abstract. Europe PMC applies text-mining pipelines to extract accession numbers embedded in full-text articles, linking papers directly to molecular repositories. Where full-text access is unavailable, however, accessions cited only within the body of a paper may not be detected. Within Discoveryflow, its primary role is optional discovery of additional molecular database accessions, not routine bibliographic library construction. An extracted accession is a lead to verify, not proof of sample provenance or approval for acquisition.

- **Other literature databases:** Biologists can also use multidisciplinary literature and citation databases such as Web of Science and Scopus. Web of Science, maintained by Clarivate, and Scopus, maintained by Elsevier, index publications from a broad range of scientific disciplines. In addition to retrieving bibliographic information, these databases enable biologists to examine relationships between publications through their cited references and subsequent citations. The coverage of these databases differs from that of PubMed, and access to many of their services requires an institutional or individual subscription. Google Scholar provides a freely accessible complementary web search, including older literature, but has no official general-purpose search API. Biologists may also consult nomenclatural resources such as LPSN and the reference lists of relevant papers.

Discoveryflow v3.2.6 plans independent PubMed and OpenAlex literature searches using one shared literature plan. Europe PMC provides optional accession evidence from PubMed records and supports DOI-led discovery. The current OpenAlex reader rejects PubMed field tags and reserved syntax; incompatible plans use the documented PubMed-only pathway. Discoveryflow does not currently search Google Scholar, Web of Science or Scopus programmatically.

#### Why complementary literature discovery matters

In **Exercise 2**, our unrestricted PubMed search for Fervidobacterium returned 97 records but missed the original 1985 genus and species description. Exploratory OpenAlex searches recovered both that 1985 paper and the 1990 description of F. islandicum. Those exploratory counts were 106 for title-only, 214 for title-and-abstract, and 1,213 for a broad search. Live title-and-abstract retrieval subsequently pulled 214 unique OpenAlex records; reconciling them with the 97 PubMed records retained 215 scholarly records in total (96 shared, 1 PubMed-only, and 118 OpenAlex-only). Remember that these numbers count scholarly records, not verified unique journal articles. (See Exercise 2 for the full comparison.)

#### Building a cumulative literature library

Literature discovery and molecular accession discovery serve different but complementary goals. Bibliographic records from PubMed and OpenAlex are reconciled conservatively using strict identifiers such as DOI and PMID, keeping original records and their database provenance intact; however, similar titles alone do not justify merging records. The combined references can then be exported in **RIS format** for reference managers such as **Zotero** or **EndNote** (with NBIB remaining for PubMed records).

Over time, biologists can progressively build a single cumulative library, organised into topics and subtopics, using collections, groups or tags. Reading, annotating and evaluating papers happens inside the reference manager – a biologist does not manually curate TSV files before running the combined RIS export. The v0.2 exporter protects existing output files, exports titled records and logs untitled exclusions separately (note that the legacy PubMed-only fallback has its own curation rules). Full-text access may still depend on publisher subscriptions, and explicit approval applies only to downloading molecular data—never to importing references.

#### 2.1.2 Primary molecular data repositories

When generating sequencing, gene-expression, proteomic, or metabolomic data, researchers deposit their files in public molecular repositories. These archives preserve both the experimental measurements and the metadata describing the biological samples, collection context, experimental protocols, and analytical instruments.

- **Nucleotide sequence repositories (GenBank, ENA and DDBJ):** GenBank at NCBI in the United States, the European Nucleotide Archive (ENA) at EMBL-EBI in Europe and the DNA Data Bank of Japan (DDBJ) collaborate through the International Nucleotide Sequence Database Collaboration (INSDC). Data submitted to any one partner are exchanged daily across all three, making nucleotide sequences, genome assemblies, raw reads, and metadata accessible globally.

- **Sequence Read Archive (SRA):** Maintained by NCBI, SRA archives high-throughput DNA and RNA sequencing reads generated on platforms such as Illumina, Oxford Nanopore, PacBio, and Ion Torrent. Reads derive from pure cultures, environmental metagenomes, metatranscriptomes, and host-associated samples, and can be reused for assembly, taxonomic profiling, and functional analysis. Corresponding records are also accessible via collaborating INSDC portals such as ENA.

- **Gene Expression Omnibus (GEO):** Hosted by NCBI, GEO preserves gene-expression and other high-throughput functional genomics data submitted by biologists. GEO records may contain information about experimental treatments, biological replicates, sample characteristics and processed gene-expression measurements. Where sequencing technologies were used, GEO records may also provide links to the corresponding raw sequencing reads deposited in SRA.

> Biologists can therefore use GEO to identify and investigate changes in gene expression under different biological or experimental conditions.

- **PRIDE (Proteomics):** Maintained by EMBL-EBI as part of the ProteomeXchange consortium, PRIDE archives mass spectrometry-based proteomic datasets, including raw spectra, peptide and protein identifications, experimental measurements, and associated metadata.

> Biologists can use these data to investigate which proteins were detected in biological samples, differences in protein abundance and other aspects of protein expression and function.

- **MetaboLights and Metabolomics Workbench:** MetaboLights (EMBL-EBI) and Metabolomics Workbench (NIH, USA) preserve metabolomic data and associated experimental protocols, analytical instrument settings, and metabolite identifications and abundance measurements.

> Biologists can use these data to investigate metabolic responses, differences in metabolite composition and changes associated with environmental or experimental conditions.

#### Organisation and interconnection of molecular data repositories

Molecular repositories do not store sequence or spectral files in isolation; they structure data around the biological investigation that produced them. A single study might span multiple sampling sites, several biological samples per site, and multiple sequencing runs across different technologies.

NCBI and its partner archives model this hierarchy through linked records representing the overarching project, individual biological samples, experiments, and runs, assigning a unique accession number to each level. These identifiers allow biologists to trace relationships between a publication, its experimental design, and its raw data.

However, metadata completeness and consistency depend heavily on what the original depositors submitted. Two groups studying similar habitats may describe their samples using different terms, or omit geographical and environmental details. Even though repositories enforce submission templates and controlled vocabularies, missing or inconsistent tags can prevent relevant datasets from appearing in keyword searches. Understanding the organisation and interconnection of these records is therefore important when formulating database searches and evaluating search results.

#### 2.1.3 Specialised and curated reference databases

To interpret raw or newly assembled molecular data, biologists compare their sequences against previously classified and characterised references. Specialised reference databases fulfil this role through curation-selecting, evaluating, classifying, and annotating biological data against defined scientific standards via expert review, automated pipelines, or both.

For example, reference databases may group quality-filtered microbial genomes into evolutionary phylogenies, or map conserved protein domains to known enzymatic functions. In the Biology-First Bioinformatics collection, downstream analytical ecosystems such as **taxonomy_bundle** rely on several curated reference resources:

| **Reference database or resource** | **Biological purpose**                                                                              |
|------------------------------------|-----------------------------------------------------------------------------------------------------|
| GTDB — Genome Taxonomy Database    | Genome-based classification and evolutionary relationships of Bacteria and Archaea.                 |
| MiGA TypeMat                       | Comparison with genomes of microbial type material to assist taxonomic identification.              |
| MiGA Phyla                         | Comparison with reference genomes representing broad microbial taxonomic diversity.                 |
| Bakta database                     | Identification and functional annotation of genes in bacterial genomes.                             |
| eggNOG                             | Comparison of evolutionarily related genes and prediction of biological functions.                  |
| BUSCO reference datasets           | Assessment of genome completeness using conserved orthologous genes.                                |
| DRAM2 reference resources          | Functional annotation and investigation of predicted microbial metabolic capabilities and pathways. |

Biologists should keep in mind that curated databases differ in how they are built and how much of their content is experimentally validated. **A computationally predicted gene function is not equivalent to an experimentally demonstrated activity.**

**Why are these reference databases important?**

Mapping genetic and metabolic capabilities enables biologists to understand how organisms function in nature and how those capabilities can be applied in biotechnology:

- **Environmental bioengineering:** Harnessing microbial communities for domestic and industrial wastewater treatment, industrial effluent treatment, and environmental remediation.

- **Synthetic biology:** Using characterised genes, enzymes, and pathways to design or engineer biological systems.

- **Industrial biocatalysis:** Screening for candidate enzymes and investigating opportunities to improve their catalytic activity, efficiency, specificity or stability.

- **Diagnostics and epidemiology:** Identifying pathogens, investigating pathogenicity and antimicrobial resistance, and examining the transmission of infectious agents within communities.

Specialised reference databases therefore provide an important foundation for transforming molecular data into biological knowledge and identifying opportunities for practical applications of that knowledge.

Discoveryflow concentrates primarily on identifying publications and publicly deposited molecular datasets. The other Pixi ecosystems in the Biology-First Bioinformatics collection use specialised reference databases to analyse molecular data and assist biologists in interpreting the results.

#### 2.1.4 Accessing and searching biological databases

Databases can be queried through three complementary methods.

- **Website access:** Database portals (such as the PubMed, GenBank, and SRA web interfaces) allow users to type search terms, apply filters interactively, inspect records, and download files manually.

- **Application Programming Interfaces (APIs):** Many public repositories also make their information accessible through Application Programming Interfaces (APIs). An API enables software to submit a search query directly to a database and retrieve information in a structured format without requiring a biologist to enter the search manually through the website. Database providers establish the rules for constructing queries, specifying search parameters, retrieving records and controlling the number and frequency of requests.

- **Programmatic access:** Bioinformaticians and workflows use scripts and command-line tools to query APIs systematically, combine results across multiple repositories, and log the exact queries and parameters used. Programmatic access does not remove the need to understand database rules - rather, knowing how each repository indexes fields is critical for writing valid queries and interpreting outputs.

#### How Discoveryflow uses biological databases: 

Discoveryflow automates programmatic searches across literature databases and primary molecular repositories while preserving evidence of links between them. The current reference version searches PubMed and OpenAlex independently, optionally uses Europe PMC to extract linked accessions from accessible full text of PubMed records, and searches selected molecular repositories directly. OpenAlex complements PubMed rather than replacing it.

Combining literature-led and repository-led searches is essential because neither route is complete on its own: a direct repository query may miss datasets whose metadata lack key biological terms, whereas a literature search will miss datasets deposited without an associated publication. The absence of a record from a search does not demonstrate its absence from the scientific literature or public archives.

Under the hood, Discoveryflow uses Python scripts, bioinformatics tools (pysradb), and Snakemake workflows to run queries and organise outputs, while recording all user-selected search expressions, repository choices, and SRA filters in human-readable YAML files. Biologists do not need to write API code, but they do need to understand their biological question, how target repositories organise metadata, and how search syntax behaves across platforms.

In the following sections, we describe the databases used by Discoveryflow, the repository choices available to biologists and the principles of formulating search queries appropriate to the different databases.

## 2.2 Databases used in Discoveryflow and identifiers

| **Resource**                            | **Information or data**                                                                           | **Typical identifiers**                                          | **Discoveryflow role**                                                                     |
|-----------------------------------------|---------------------------------------------------------------------------------------------------|------------------------------------------------------------------|--------------------------------------------------------------------------------------------|
| PubMed                                  | Bibliographic records and abstracts                                                               | PMID, DOI                                                        | Independent guided literature discovery; complementary to OpenAlex                         |
| OpenAlex                                | Multidisciplinary bibliographic records, abstracts where available and citation links             | OpenAlex work ID (W…), DOI, PMID where available                 | Independent guided literature discovery; title-and-abstract default                        |
| PMC / Europe PMC                        | Accessible full text, bibliographic links and accession evidence                                  | PMCID, PMID, DOI                                                 | Optional PubMed-record accession extraction; DOI-led route                                 |
| SRA / ENA / DDBJ read archives          | DNA or RNA sequencing reads and experiment metadata                                               | SRR/ERR/DRR (run), SRX/ERX/DRX (experiment), SRP/ERP/DRP (study) | SRA metadata search and acquisition of approved sequencing runs                            |
| BioProject / BioSample                  | Overarching project and biological sample descriptions                                           | PRJNA / PRJEB / PRJDB; SAMN / SAMEA / SAMD                       | Follow linked metadata; not separate guided search menus                                   |
| GEO                                     | Functional genomics, gene expression and processed records with links to raw reads when available | GSE (series), GSM (sample), GPL (platform)                       | Independently selectable repository (Boolean queries)                                      |
| PRIDE / ProteomeXchange                 | Mass-spectrometry proteomics projects and files                                                   | PXD                                                              | Independently selectable repository (plain independent terms)                              |
| MetaboLights                            | Metabolomics studies and experimental files                                                       | MTBLS                                                            | Independently selectable repository (Boolean queries)                                      |
| Metabolomics Workbench                  | Metabolomics studies and experimental files                                                       | ST identifiers                                                   | Independently selectable repository (plain study-title terms)                              |
| GenBank / ENA / DDBJ assemblies; RefSeq | Assembled nucleotide sequences and genomes                                                        | GCA\_, GCF\_ (with version suffix)                               | Distinguished from raw reads; assembly analysis belongs in downstream analytical workflows |
| Zotero / EndNote                        | Personal reference manager (citation library), not a public archive                               | Imported RIS or supported bibliographic formats                  | Cumulative reference library; organise, read and evaluate publications                     |

**Key principles when working with repository identifiers**

- **Do not count runs as biological samples:** A single project (PRJNA...) often contains multiple samples (SAMN...), experiments (SRX...), and technical sequencing runs (SRR...). Treat runs as technical data files rather than independent biological replicates.

- **Distinguish publications from datasets:** A DOI identifies a registered digital object, which may be a publication or dataset, whereas an accession number identifies a repository record. Citing an accession in a paper does not automatically prove the authors generated that dataset - always verify provenance in the Methods, Data Availability, and repository record.

- **Preserve assembly version suffixes:** Keep version numbers on genome assemblies (such as .1 or .2 in GCA_000001.1), because underlying sequences and annotations can change between releases.

- **Expect cross-archive mirroring:** Because INSDC partners exchange records continuously, the same sequencing reads may appear under multiple portals (for example, both NCBI SRA and EMBL-EBI ENA).

## 2.3 What the depositor records - and what a search can discover

A raw DNA sequence or mass spectrum does not, by itself, reveal its biological origin. Public repositories therefore rely on structured metadata fields—such as organism name, isolation source, geographical location, sequencing instrument, library source, and library strategy—to describe each record.

**Discoveryflow searches indexed metadata fields, not the raw sequences or measurements themselves.** Consequently, a search term such as keratinase may fail to match an SRA record whose sequencing reads actually encode a keratinase gene, simply because the depositor did not include that word in the project title or sample description. Search recall is directly shaped by how depositors worded their submissions, how repositories index fields, and whether metadata tags were omitted or mislabelled. Discoveryflow organises this metadata so biologists can evaluate it before running sequence-level analyses in downstream Pixi ecosystems, but Discoveryflow itself does not analyse the sequences during discovery.

Exercise 2 illustrates this limitation: the GENOMIC/WGS search retrieved nine experiments, including a derived MAG and two records associated with a pneumococcal study. These are reasons to inspect BioSample, BioProject and the relevant publications before approving reads for isolate genome assembly. Computational classifications are suggestions, not verified evidence of cultivation. The same principle applies to functional and environmental metadata.

# 3. Developing biological search strategies

## 3.1 Ask the question first, then determine what evidence is needed

Biologists may investigate an organism, strain, microbial community, habitat, geographical region, or biological process. Discoveryflow's guided biological-question route accommodates all of these within a single investigation rather than forcing a rigid split between organism and environment, while a second route starts directly from a single published paper via its **DOI**.

Your biological question is recorded in the project provenance, to document research intent, **but the Wizard does not extract search keywords from it automatically**. Instead, you write explicit search expressions in **Step 3** and choose which repositories to query in **Step 4** *(see Section 6 for the full eight-step walkthrough).*

## 3.2 Constructing search expressions

| **Expression**                                         | **Meaning and teaching purpose**                                                           |
|--------------------------------------------------------|--------------------------------------------------------------------------------------------|
| Fervidobacterium                                       | Broad organism-level discovery                                                             |
| Fervidobacterium AND biofilm                           | Both concepts must match under the repository's rules                                      |
| "hot spring" OR "hot springs"                          | Captures alternative wording and plural forms.                                             |
| Fervidobacterium AND (keratin OR keratinase)           | Combines an organism with either a substrate or an enzyme term.                            |
| ("hot spring" OR geothermal) AND (biofilm OR biofilms) | Groups synonyms in parentheses before combining concepts.                                  |
| ("hot spring" OR "hot springs") AND "New Zealand"      | Searches a geographical term (requires metadata verification, not proof of sample origin). |

- **Boolean operators and grouping:** Use AND, OR, and NOT (where supported) to link terms, quotation marks ("...") for exact phrases, and parentheses (...) to group nested logic. Include relevant synonyms, older taxonomic names, singular and plural forms, and spelling variants where biologically justified.

- **One expression per line:** Enter each complete expression on its own line, and press Enter on an empty line when finished. Each expression runs as a separate search, and the Wizard never inserts extra words automatically. Built-in syntax checks catch malformed brackets or quotes locally, though remote repositories may still interpret operators differently.

- **Interpreting matches and zero results:** PubMed maps terms using its own bibliographic indexing, whereas SRA searches indexed metadata fields. Likewise, a place name in a paper might refer to an author's university rather than a sampling site - always verify geographical origin in BioSample metadata. Conversely, getting zero results does not prove that a gene, organism, or dataset does not exist; test known accessions, try alternative biological wording, and compare against literature-led searches.

## 3.3 Repository-specific search expressions in the current readers

| **Repository**         | **Current guided input**                                                                           | **Important distinction**                                                         |
|------------------------|----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------|
| PubMed                 | Uses every Step 3 expression                                                                       | Bibliographic indexing differs from molecular archive metadata                    |
| OpenAlex               | Compatible Step 3 expressions; title and abstract                                                  | Shared plan; expressions with PubMed field tags or reserved characters are put on hold                                   |
| SRA                    | Uses every Step 3 expression plus step 5 source, strategy and platform filters                     | Searches metadata, not sequence bases; one source/strategy pair applies per plan. |
| GEO                    | Uses every Step 3 expression (gds search)                                                          | Appends a PDAT date clause if years are specified.                                |
| MetaboLights           | Uses every Step 3 expression                                                                       | Applies repository-specific date filtering.                                       |
| PRIDE                  | Reuses Step 3 expressions if all are plain words/phrases; otherwise prompts for independent terms  | Runs each term as a separate search rather than a Boolean expression.             |
| Metabolomics Workbench | Reuses Step 3 expressions if all are plain words/phrases; otherwise prompts for independent terms. | Searches study titles: independent terms may return broader results.              |

Repository-specific rules are important. While PubMed and OpenAlex share a literature plan, they do not support identical syntax. OpenAlex currently rejects PubMed field tags and reserved characters (\[ \], comma, colon, pipe); always check the **Step 8** syntax status. If any expression is incompatible, the OpenAlex inventory is placed on hold; use the explicit PubMed-only pathway or set up a separate compatible plan. Similarly, PRIDE and Metabolomics Workbench ask for plain independent terms rather than silently stripping out Boolean operators.

## 3.4 Date fields and maximum record limits

In **Step 6** the biologist selects an optional start and end year. Leaving both blank applies no date restriction. If you enter only one year, each repository reader supplies its own default for the missing bound, which is shown in the final **Step 8** summary.

| **Repository**         | **Date field / representation**             | **Missing first year**                 | **Missing last year**      |
|------------------------|---------------------------------------------|----------------------------------------|----------------------------|
| PubMed                 | Pdat (publication date)                     | 1800                                   | 3000                       |
| OpenAlex               | from_publication_date / to_publication_date | See Step 8 effective bound             | See Step 8 effective bound |
| SRA                    | publication-date (full-day interval)        | 1900                                   | Current year               |
| GEO                    | PDAT query interval                         | 1900                                   | Next year                  |
| PRIDE                  | publicationDate (per year requests)         | Earlier of 2004 and selected last year | Current year               |
| MetaboLights           | publication_date                            | Earlier of 1990 and selected last year | Current year               |
| Metabolomics Workbench | release_date (undated records retained)     | Earlier of 1990 and selected last year | Current year               |

Remember that publication, deposition, release, and sample-collection dates are not interchangeable, and entering a future-only start year can produce an empty date interval in some readers.

**Record caps:** By default, Discoveryflow caps retrieval at **5,000 records** per expression per literature source (hard cap **10,000** in both current readers), **5,000** per expression and platform identifier for SRA, and **500** per search for GEO, PRIDE and metabolomics repositories. Service limits, pagination, early termination and retries all affect retrieval. Keep in mind that *logical requests* are not the same as retrieved records or HTTP/API calls; always inspect planned, blocked, and executable counts alongside status files and deduplicated results.

## 3.5 Optional preliminary word tests

Before launching the Wizard, a biologist can test candidate search terms using database websites or run the companion word-count scripts described in **Section 5.3.** Record the test date, exact query, and observed hit counts, keeping in mind that live database counts change over time and that preliminary word tests only check hit counts – they never download molecular datasets. This step is completely optional; do not assume that a count measured on one day will be reproduced on another day.

# 4. Project organisation and storage

Biologists often investigate multiple questions around a single organism or habitat. Keeping each investigation inside its own dedicated project folder ensures your search plans, raw results, curated review tables, downloaded datasets, and logs stay neatly together for future reference. **Project filing is purely organisational and is never added to your search queries.**

| **Category** | **Filing context**       | **Examples of sub-environments**                                                          |
|--------------|--------------------------|-------------------------------------------------------------------------------------------|
| T1           | Anthropogenic            | Wastewater; Built Environment; Plastisphere; Mine Drainage                                |
| T2           | Natural Aquatic          | Marine & Coastal; Estuaries; Deep Subsea Floor; Freshwater Systems                        |
| T3           | Aero & Boundary          | Geothermal & Hot Springs; Glaciers; Hyperarid Deserts; Aerobiome                          |
| T4           | Terrestrial & Ecological | Agricultural & Rhizosphere; Forest Soils; Deep Terrestrial; Cave Systems                  |
| T5           | Host-Associated          | Wildlife Gut Microbiomes; Traditional Food Fermentation; Zoonotic Interfaces; Aquaculture |
| Other        | User-defined             | For investigations not fitting the above categories                                       |

In **Step 2**, the Wizard prompts you for an environmental category, a sub-environment, a project name and base directory, then displays the resolved full project path. These entries simply organise your folders and files and are not automatically inserted into search expressions. Use the projects base directory you chose during the central Biology-First Bioinformatics installation (BIOLOGY_FIRST_PROJECT_ROOT). In Step 2, select or enter that location and confirm the full project path displayed by the Wizard. For the keratin example in **Section 9**, the relative path below is appended to your own projects base directory:

`T3_aero_boundary/geothermal_hot_springs/fervidobacterium_keratin_degradation/`

The physical storage location differs between workstations; do not copy another user’s absolute paths or run archived YAML files unchanged.

Once accepted, the Wizard builds the project directory tree and writes only the applicable plan files. The result, review, and data folders are populated later as you work through **Stages B–D**. Below is a conceptual directory map of the project layout (taken from the current project instructions and earlier review workflows; not every folder exists until the relevant step is run):

```text
<project_root>/ # Shortcut: $R
├── 00_project/
│ ├── search_request_discovery.tsv # Provenance and accepted parameters
│ └── NEXT_STEPS_discovery.md # Tailored stage-by-stage instructions
├── 01_discovery/ # Shortcut: $D
│ ├── discovery_search.yaml # Molecular search plan (when molecular data selected)
│ ├── literature/
│ │ ├── config/pubmed_search.yaml # Shared literature search plan
│ │ ├── pubmed/ # Stage B3
│ │ ├── openalex/ # Stage B3
│ │ ├── reconciled/ # Stage C4
│ │ └── zotero/ # Stage C4 RIS and exclusions
│ ├── sra/combined/ # Populated after Stage B2 / C1 review
│ ├── multiomics/combined/ # Populated after Stage B2 / C3 inventory
│ ├── reconciliation/ # Optional C5 linkage and accession evidence
│ └── acquire/ # C3 inventory; D1 acquisition plan
├── 02_raw_data/ # Populated after Stage D3 acquisition (if run)
└── 99_logs_manifests/ # Execution and acquisition logs
```

### Storage best practices: 

- **Keep projects separate from code:** Store your project folders outside the discoveryflow software repository so personal data and results are never accidentally committed to version control.

- **Keep research data together, with provenance:** Publicly acquired data and the biologist's own experimental data can be organised within the same biological project, while retaining their respective sample identifiers, accession numbers where applicable, source information, and acquisition or generation records. Keep raw inputs distinct from derived analytical outputs.

- **Centralise shared reference databases:** Large local reference databases (denoted by BIOLOGY_FIRST_DB_ROOT on workstations, according to your own installation settings) can reside on a separate drive, and downstream ecosystems can access them through `db_link` where supported. This avoids maintaining unnecessary copies. Discoveryflow does not require these local reference databases for online discovery.

- **Share project inputs where compatible:** The aim is for independent Pixi ecosystems to access the same numbered biological project structure without duplicating raw files unnecessarily. The cross-ecosystem project layout, metadata requirements and hand-offs are being reviewed and validated; do not assume that every existing workflow can already consume every other ecosystem's outputs directly.

- **Never overwrite active runs:** Always create a new project or archive existing outputs before modifying and rerunning a search plan, otherwise Snakemake may reuse cached files.

# 5. Installation, verification, and preliminary tests

For workstation setup, Pixi installation and choosing where your projects are stored, follow the central [Biology-First Bioinformatics installation guide](https://github.com/bharat1912/biology-first-bioinformatics). This section covers what is specific to Discoveryflow. The example paths assume Discoveryflow is installed in `~/software/discoveryflow`; adapt them to your own installation.

## 5.1 Install and verify Discoveryflow

**Install** (once per computer):

```bash
mkdir -p ~/software
cd ~/software
git clone https://github.com/bharat1912/discoveryflow.git
cd discoveryflow
pixi install --all
```

**Verify** that Pixi, the workflow tasks and the required Python libraries are working:

```bash
cd ~/software/discoveryflow
pixi --version
pixi task list
pixi run -e env-both python -c 'import yaml; print("YAML support OK")'
```

**Installing Pixi environments:**

Discoveryflow organises its dependencies into dedicated Pixi environments defined in pixi.toml. `pixi install --all` (above) installs every environment and is the simplest choice. If you prefer to install only what you need, you can install the default environment or specific named environments instead:

```bash
# Install the default environment
pixi install
# Install specific workflow environments
pixi install -e env-single
pixi install -e env-multi
pixi install -e env-both
pixi install -e env-acquire
```

*(Note: Do not edit pixi.toml to match older documentation; always follow the environment definitions present in your current repository.)*

## 5.2 NCBI contact email and internet (network) access

Stage A biological-question planning and B1 dry runs do not require live database queries. However, network access is required for retrieval and preliminary DOI lookups. The released PubMed search script requires NCBI_EMAIL. NCBI_API_KEY and OPENALEX_API_KEY are supported environment credentials; configure your own keys if required by the service or its access limits. The released scripts allow these keys to be unset, but external service access requirements may change. Set credentials in the execution shell; never write secrets into shared YAML or logs.

```bash
export NCBI_EMAIL='your-own-email@example.org'
```

Replace the placeholder above with your own email. You can also store credentials in an optional local file (with 600 permissions) and source it in each new terminal - keep in mind this is permission-protected rather than encrypted, so never publish private values. Also ensure you do not pre-create occupied literature output directories before running the wrapper.

## 5.3 Optional preliminary tests and tools for inspecting results

Before launching the interactive Wizard, you can optionally test and compare query hit counts online:

```bash
# Quick comparison of a single search phrase
pixi run -e env-both check-search-words "hot spring"
# Compare multiple terms using the editable companion script
pixi run -e env-both python scripts/search_word_counts.py "hot spring" "mud volcano" "produced water"
```

**Interpret hit counts cautiously:** Both commands query online databases directly. Use them to see how different wording affects database matches rather than treating raw counts as proof of complete recall.

**Inspecting YAML plans:** Open .yaml configuration files in a plain-text editor (such as VS Code, nano, or gedit) rather than a word processor so indentation and formatting remain intact.

**Inspecting TSV tables:** Open .tsv result and review tables in LibreOffice Calc or another TSV-aware spreadsheet program. Always save an untouched backup copy of the original TSV files before curating, import using tab-separated delimiters, and format accession columns as **plain text** so identifiers are not altered automatically (e.g., converted into dates or scientific notation).

**Importing into Zotero:** Import the combined .ris file into Zotero. If you use the PubMed-only fallback, import either RIS or NBIB - not both. See the separate [From RIS to scientific writing guide](docs/ZOTERO_SCIENTIFIC_WRITING.md) for details.

# 6. Stage A — Prepare and verify your search plans

## 6.1 Start the current reference Wizard

```bash
cd ~/software/discoveryflow
pixi run discovery-wizard-v326
```

The biological-question route writes configuration plans only. DOI mode runs a preliminary PubMed lookup. Always start a new project or archive earlier evidence before modifying the plan.

## 6.2 The eight Wizard steps

| **Step**                    | **What the Wizard asks**                                                                                           | **Why the biologist must make the decision**                                                    |
|-----------------------------|--------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| **1. Question**             | Choose your biological question (1) or published paper DOI (2); and enter the question on one line.                | Defines research purpose separately from exact search syntax. DOI has its own route.            |
| **2. Project filing**       | Select category (T1–T5 or Other), sub-environment, project name, and base folder.                                  | Organise outputs into durable folders. Filing never restricts your search.                       |
| **3. Search expressions**   | Enter one Boolean or plain expression per line; a blank line finishes.               | Establishes exact biological terminology with zero hidden term expansion.                       |
| **4. Data categories**      | Select broad categories (1–4, comma-separated), or press Enter for literature only.                                | PubMed and OpenAlex are planned independently; select molecular repositories only when needed.  |
| **5. SRA settings**         | Choose library source (5A), strategy (5B), platforms (5C), record cap (5D), and optional known accessions (5E).    | Specifies exact SRA metadata criteria *(skipped if SRA was not chosen in Step 4).*              |
| **6. Dates and literature** | Optional dates, maximum records per source/expression, and optional Europe PMC accession extraction (PubMed only). | Defines publication date bounds and literature retrieval scope.                                 |
| **7. Other repositories**   | Review reused expressions for GEO/MetaboLights; enter independent terms for PRIDE/Workbench if needed.             | Adapts queries to repositories that do not support Boolean syntax *(skipped if none selected).* |
| **8. Final review**         | Review all parameters, planned/blocked/executable logical counts and confirm (Y / R / N)                           | Verifies all parameters before writing files to disk.                                           |

**Step by step wizard walk through**

- **Step 1** **- Route and biological question:** Press **Enter** (or 1) for the guided biological-question route and enter your question on a single line for project provenance (*see Section 3.1)*. Choose 2 if you are starting from a single published paper via its DOI, which runs a preliminary PubMed lookup and uses a streamlined workflow.

- **Step 2** **- Project filing:** Select an environmental category (T1–T5 or Other), a sub-environment, a descriptive project name, and the projects base folder you established during installation *(see Section 4)*. Make sure that the base folder sits outside the discoveryflow software directory; filing organises your folders and never alters your search queries.

- **Step 3** **- Biological search expressions:** Enter one plain or Boolean expression per line and press **Enter** on an empty line when finished *(see Sections 3.2–3.3)*. The Wizard validates brackets and quotation marks locally, runs each line as an independent query, and never adds extra biological terms automatically.

- **Step 4** **– Data categories**: Choose 1 for SRA, 2 for GEO, 3 for PRIDE and 4 for MetaboLights and Metabolomics Workbench. Enter with no selection plans literature only. PubMed and OpenAlex share the literature plan and are searched independently where compatible.

- **Step 5** **- SRA library and platform settings (*only if SRA is selected)*:** Choose a library source (5A), library strategy (5B), sequencing platforms (5C), record cap (5D), and optional known accessions (5E) using the Step 5 reference tables below as a starting guide. Because one source/strategy pair applies to every SRA expression in a plan, create separate projects if you need distinct pairs.

- **Step 6** **- Dates and literature:** Review effective date bounds and per-source record caps; and optionally enable Europe PMC accession extraction on PubMed records only. Configure API credentials outside YAML.

- **Step 7** **- Additional molecular repository settings:** GEO and MetaboLights reuse your exact Step 3 Boolean expressions automatically. For PRIDE and Metabolomics Workbench, the Wizard reuses your Step 3 list automatically only if every entry is a plain word or phrase; otherwise, it prompts for a separate list of independent terms for each applicable repository. The selection summary displays the exact query text and record caps rather than category names alone.

- **Step 8** **– Final review:** Review the full plan, exact filters, repository syntax, planned/blocked/executable counts and file paths. Press Y (or Enter) to write the plans, R to restart without saving and N to cancel. No main search is executed. Logical counts exclude pagination and retries; do not confuse them with API calls or retrieved records.

### Step 5 reference — SRA settings

| Typical investigation | Library source | Library strategy |
|-----------------------------------------|--------------------|---------------------------------------------------|
| Environmental shotgun metagenomics      | METAGENOMIC        | WGS |
| Individual organism genome sequencing   | GENOMIC            | WGS |
| Environmental community gene expression | METATRANSCRIPTOMIC | RNA-Seq |
| Individual organism gene expression     | TRANSCRIPTOMIC     | RNA-Seq |
| Environmental amplicon investigation    | METAGENOMIC        | AMPLICON |
| **5A: source menu**                     |                    | **5B: strategy menu**                             |
| 1 METAGENOMIC                           |                    | 1 WGS                                             |
| 2 GENOMIC                               |                    | 2 AMPLICON                                        |
| 3 METATRANSCRIPTOMIC                    |                    | 3 RNA-Seq                                         |
| 4 TRANSCRIPTOMIC                        |                    | 4 All strategies                                  |
| 5 All sources                           |                    | —                                                 |
| **5C: platform option**                 |                    | **Technical identifier(s)**                       |
| 1 Illumina                              |                    | ILLUMINA                                          |
| 2 MGI / DNBSEQ / BGISEQ                 |                    | BGISEQ, DNBSEQ                                    |
| 3 Oxford Nanopore                       |                    | OXFORD_NANOPORE                                   |
| 4 PacBio                                |                    | PACBIO_SMRT                                       |
| 5 Ion Torrent                           |                    | ION_TORRENT                                       |
| 6 Roche 454                             |                    | LS454                                             |
| 7 Sanger                                |                    | CAPILLARY                                         |
| A                                       |                    | All eight technical identifiers                   |
| B *(default)*                           |                    | All except CAPILLARY: seven technical identifiers |

Keep in mind that source and strategy are independent depositor fields; use unrestricted options deliberately for functional questions. “All sources” and “All strategies” remove the respective filter: useful when a study contains inconsistently deposited metadata or when historical gene sequencing does not fit the listed strategies. Broader results need additional biological curation. (WGS with TRANSCRIPTOMIC source was observed in Exercise 3, and Sanger/CAPILLARY may be relevant for historical function studies. The default B platform group excludes CAPILLARY, and selecting a platform does not guarantee assembly suitability. Known accessions are positive controls, not download instructions.)

## 6.3 A1 - Examine generated plans

| **File relative to $R**                          | **What it contains**                                                                                    | **Who uses it**                   |
|---------------------------------------------------|---------------------------------------------------------------------------------------------------------|-----------------------------------|
| 01_discovery/discovery_search.yaml                | Operational molecular search settings, repositories, queries, filters and project details               | Molecular workflows and biologist |
| 01_discovery/literature/config/pubmed_search.yaml | PubMed queries, limits, date settings and output paths                                                  | PubMed task and biologist         |
| 00_project/search_request_discovery.tsv           | Biological question, accepted selections, actual repository settings, logical counts and planned status | Biologist *(provenance record)*   |
| 00_project/NEXT_STEPS_discovery.md                | Tailored commands, prerequisites, real project paths, and cautions                                      | Biologist *(continuation guide)*  |

A literature-only plan writes three files, whereas a guided molecular plan writes four. Always inspect the YAML, request TSV and NEXT_STEPS before running any searches. *(Note: The shared literature plan retains its historical filename pubmed_search.yaml, and generated instructions do not automatically track task completion.)*

## 6.4 A2 — Set up project shortcuts

```bash
export R="/path/to/your/project"
export D="$R/01_discovery"
PROJECT=$(basename "$R")
# Verify before executing subsequent commands
printf "%s\n" "$D"
ls -ld "$D"
```

Replace /path/to/your/project with the actual project root printed by the Wizard. Re-establish these variables whenever you open a new terminal session. A blank `$D` can resolve to root paths like `/literature/reconciled/...`; never proceed with an undefined project path.

# 7. Stage B - Execute literature and molecular searches

Follow only the activities included in your own project-specific NEXT_STEPS. The full molecular-plus-literature route is shown here as a general reference. (PROJECT is the folder name of your project root used in generated filenames). Before running any command, double-check that the required inputs exist and that the target outputs have not already been generated.

```bash
PROJECT=$(basename "$R")
```

Network access and configured credentials are required for live searches. **Stage B retrieves metadata only, never raw sequence or spectral files.**

### B1. Check your molecular data search plan

A dry run builds the workflow jobs and verifies dependencies without querying online databases:

```bash
pixi run -e env-both check-discovery-v2 "$D/discovery_search.yaml"
```

### B2. Search molecular databases

This step retrieves metadata, not raw reads. The trailing 2 passes two CPU cores to Snakemake (defaulting to 8 if omitted). Note that Snakemake may reuse existing results rather than forcing a fresh download.

```bash
pixi run -e env-both run-discovery-v2 "$D/discovery_search.yaml" 2
```

### B3. Search scientific literature

PubMed and OpenAlex are complementary, independent Stage B sources using literature/config/pubmed_search.yaml, each applying its own search semantics and potentially returning different results. (Alongside journal articles, OpenAlex indexes dissertations, datasets, books and conference papers.) One search expression normally corresponds to one logical search per source, not one API call or retrieved record.

```bash
pixi run literature-search "$D"
```

The combined wrapper will refuse to start if either output directory already contains files. It stages each source separately and publishes only validated results, meaning one source can succeed even if the other fails. Existing inventories are protected rather than automatically overwritten.

You can also run an optional offline check to verify folder structure and query syntax (though this does not check historical parameter equivalence or whether database results are up to date):

```bash
pixi run literature-check "$D"
```

If PubMed completed cleanly but OpenAlex is missing, run OpenAlex on its own without repeating PubMed. Make sure the OpenAlex destination folder is empty first, and inspect any incomplete files before retrying (a single-source run does not certify both inventories):

```bash
pixi run openalex-search "$D"
```

Conversely, if only PubMed is missing, run the wrapper with --only pubmed, which likewise protects existing outputs:

```bash
pixi run python scripts/literature/run_literature_search.py "$D" --only pubmed
```

# 8. Stages C and D - Evaluate evidence and acquire approved datasets

## STAGE C — Comprehend, curate and verify search results

Always protect your original metadata and prior decisions – never regenerate review tables on top of existing curation. Check truncation counts and biological relevance carefully, keeping in mind that complete recall is never guaranteed.

### C1. Generate SRA review tables

Run this once $D/sra/combined/${PROJECT}\_all_results.tsv exists and *before* you begin curation:

```bash
pixi run summarise-sra "$D/sra/combined/${PROJECT}_all_results.tsv"
```

This task runs summarise_sra_results_v2.py to create $D/sra/combined/${PROJECT}\_all_results_review_experiments.tsv along with a study-level review table. Because one experiment can span multiple sequencing runs, check n_runs, run_stats_status and run_stats_notes - run statistics can occasionally be incomplete or inconsistent.

### C2. Optional geographical summary

Use this only when your YAML plan includes explicit geographical terms (remember that project filing never restricts a search geographically). This provides an alternative initial summary based on supplied place names without overwriting existing curation.

```bash
pixi run summarise-sra-places "$D/sra/combined/${PROJECT}_all_results.tsv" "$D/discovery_search.yaml"
```

### C3. Generate multiomics inventory and review

Run this once $D/multiomics/combined/${PROJECT}\_multiomics_results.tsv exists, and *before* curating the inventory:

```bash
pixi run multiomics-inventory "$D"
```

Review your selected GEO, PRIDE and metabolomics records independently in $D/acquire/multiomics_review.tsv. *(Note: Search support does not mean automated acquisition has been validated for every repository).*

### C4. Reconcile literature and export to Zotero

Ensure both literature/pubmed/pubmed_unique.tsv and literature/openalex/openalex_unique.tsv exist and check source status reports before reconciling. Discoveryflow matches records conservatively using PMID and DOI, keeping uncertain candidate matches flagged for your review rather than merging them silently.

```bash
pixi run literature-reconcile "$D"
```

Inspect $D/literature/reconciled/literature_unique.tsv, $D/literature/reconciled/literature_provenance.tsv and $D/literature/reconciled/literature_match_review.tsv before exporting:

```bash
pixi run literature-export "$D"
```

The v0.2 RIS exporter writes titled records to $D/literature/zotero/references_combined.ris while untitled records stay in the reconciled inventory and are logged separately in $D/literature/zotero/references_combined_excluded.tsv (missing titles can trigger SUCCESS_WITH_WARNINGS). Existing RIS and companion TSV files are protected from overwriting, so move or rename prior exports deliberately before re-running. **Exporting references to Zotero never constitutes approval to download molecular datasets.**

### C5. Examine biological evidence and curate datasets

Read the relevant papers alongside the repository metadata. Automated matches between papers and datasets are candidate leads that require biological verification - not proof of sample identity or relevance.

Optional Europe PMC accession extraction runs on PubMed records only. Because full-text availability is incomplete, text mining can miss or misread accessions, and OpenAlex-only records are not comprehensively covered. Make sure the PubMed inventory exists and preserve any previous accession evidence:

```bash
pixi run pubmed-extract-accessions "$D/literature/pubmed/pubmed_unique.tsv" "$D/reconciliation/accession_review.tsv"
```

Once the PubMed inventory, accession_review.tsv, experiment review table and detailed SRA TSV are all in place, generate an integrated review in a fresh output directory so you do not overwrite existing curation:

```bash
pixi run python scripts/literature/link_literature_to_molecular_data_v2.py \
  --pubmed-tsv "$D/literature/pubmed/pubmed_unique.tsv" \
  --accession-tsv "$D/reconciliation/accession_review.tsv" \
  --experiment-tsv "$D/sra/combined/${PROJECT}_all_results_review_experiments.tsv" \
  --detailed-sra-tsv "$D/sra/combined/${PROJECT}_all_results.tsv" \
  --output-dir "$D/reconciliation/linked_review_v2"
```

Examine biological_review.tsv and its literature link carefully, resolving any uncertain associations with biological evidence before deciding what to download.

**Optional study expansion:** Approving a retrieved study is not the same as discovering and approving every experiment deposited under that study. The tested pysradb study-accession query uses --db sra --accession SRP090507 --verbosity 3 --max 5000 --saveto. Substitute your own evidence-supported study accession and output filename, and review its completeness and relevance independently. Always preserve original searches and curation - never merge expanded metadata into existing review tables automatically:

```bash
mkdir -p "$D/reconciliation/accession_searches"
# Example only: run after verifying this study is relevant and the destination is new.
test ! -e "$D/reconciliation/accession_searches/SRP090507.csv" && pixi run -e env-single pysradb search --db sra --accession SRP090507 --verbosity 3 --max 5000 --saveto "$D/reconciliation/accession_searches/SRP090507.csv"
```

### C6. Validate and commit molecular acquisition decisions

- **Route 1:** If an integrated biological review is unavailable, curate the original experiment review directly: $D/sra/combined/${PROJECT}\_all_results_review_experiments.tsv.

- **Route 2:** Curate integrated biological_review.tsv, then transfer your approval decisions safely. Close all spreadsheet editors first. Run review-preview (read-only) to inspect the transfer report and fix any blocking errors before applying. review-apply transfers download decisions only—substantive edits to shared metadata fields will block the transfer. Keep backups and audit reports safe:

```bash
BR="$D/reconciliation/linked_review_v2/biological_review.tsv"
ER="$D/sra/combined/${PROJECT}_all_results_review_experiments.tsv"
pixi run review-preview "$BR" "$ER"
```

Only after inspecting the preview and resolving any blocking errors:

```bash
pixi run review-apply "$BR" "$ER"
```

- **Route 3:** Curate the SRA study review independently once study metadata and its review table exist. Curate multiomics_review.tsv independently for selected multiomics repositories.

> Enter unambiguous approved and rejected values in download_decision. Leaving a row blank or marked deferred will neither cancel an existing approval during transfer nor override an approved parent study. Explicit experiment rejection overrides study approval, and explicit experiment approval overrides study rejection. Furthermore, derived MAG records are excluded by default under inherited study approval—you must explicitly approve derived MAGs to download them, or deliberately enable the include-derived flag for approved studies. Double-check these rules before committing your decisions, and preserve all original rows, backups, and audit files.

## STAGE D — Acquire and verify approved molecular datasets

### D1. Generate acquisition plan

Once your approved molecular review records are ready, generate a download plan from those approvals (this queries repository metadata, not raw data files):

```bash
pixi run download-plan "$D"
```

**Optional plan flags:** --pride-raw includes large PRIDE instrument files; --metabolomics-raw includes MetaboLights study data files (raw or converted); --include-derived includes derived-MAG experiments via study approval. Because these flags significantly expand download volume, pass them as a single quoted extra argument only after deliberate review (defaults remain unchanged).

### D2. Examine acquisition plan

Inspect $D/acquire/download_plan.tsv to review proposed files, runs, file sizes (some may be listed as unknown), target folders, and technical statuses. Only approved records are queued - confirm biological relevance, available disk space, and download scope before proceeding.

### D3. Acquire approved molecular datasets

```bash
pixi run -e env-acquire download-get "$D"
```

The download-get command prompts for confirmation before downloading, enforces a default --max-gb 20 cap, checks mount points and free disk space, and supports --only sra/geo/pride/metabolights/metabolomics_workbench. For SRA, --method kingfisher is the default while --method ena selects direct ENA FASTQ downloads; --threads defaults to 8, and --yes skips the confirmation prompt without bypassing size limits. Pass any extra flags as one quoted argument after checking the plan.

Worked Exercises 1 and 3 demonstrated smooth downloads and interrupted-download recovery on the tested routes (though this does not validate every possible acquisition route). Re-running the command skips already completed files, and HTTP .part files resume automatically where the server supports range requests (otherwise they restart cleanly). If a download fails repeatedly, check your logs, network connection, source files, and disk space rather than running endless retries—and preserve partial files and download manifests as evidence.

### D4. Verify acquired files

Check $R/99_logs_manifests/download_manifest.tsv, the acquisition logs, and the downloaded files themselves. Because the manifest appends history across runs, listed byte sizes may reflect planned rather than actual file sizes. Where an MD5 checksum is unavailable, a non-empty existing HTTP file may be skipped without checksum verification—keep in mind that a missing MD5 is not a verified checksum, and repository-provided SHA-1 checksums may require manual checking. While gzip and Excel ZIP integrity tests are helpful, they do not replace official repository checksums, and technical file integrity never guarantees biological relevance or quality.

## 8.1 DOI and incompatible literature expressions

The DOI route retains the preliminary lookup and B2 identifier extraction, so do not expect it to generate a standard SRA detailed table automatically. Similarly, incompatible OpenAlex syntax is a documented hold, rather than a failed biological search. In either case, skip the combined literature-search and literature-reconcile commands—use the explicit PubMed-only command and fallback steps below (or start a new compatible plan if you need OpenAlex):

```bash
pixi run python scripts/literature/run_literature_search.py "$D" --only pubmed
```

**PubMed-only RIS/NBIB fallback:** after retrieving PubMed records, prepare and curate $D/reconciliation/accession_review.tsv using the C5 accession-extraction step. If extraction was not enabled during setup, generate that review table first while preserving any existing file, then fill in curator_decision for the papers you review. The exporter requires pmid and curator_decision, skips unreviewed rows, and excludes rejected and needs-full-text records. It fetches PubMed metadata online and requires NCBI_EMAIL (NCBI_API_KEY is optional):

```bash
if [ ! -e "$D/reconciliation/accession_review.tsv" ] && [ ! -L "$D/reconciliation/accession_review.tsv" ]; then
  pixi run pubmed-extract-accessions "$D/literature/pubmed/pubmed_unique.tsv" "$D/reconciliation/accession_review.tsv"
else
  echo "Preserve and curate the existing accession review table."
fi
```

Return here once curation is complete. Because this exporter lacks overwrite protection, its fresh-directory guard refuses to write into an existing folder—if the destination already exists, inspect it and choose a new folder name deliberately. (Note: This produces a PubMed-only export rather than a reconciled PubMed/OpenAlex bibliography.)

```bash
PUBMED_EXPORT="$D/literature/zotero_pubmed_only"
if mkdir -- "$PUBMED_EXPORT"; then
  pixi run python scripts/literature/export_pubmed_zotero.py \
    --input "$D/reconciliation/accession_review.tsv" \
    --ris-output "$PUBMED_EXPORT/references_pubmed.ris" \
    --nbib-output "$PUBMED_EXPORT/references_pubmed.nbib"
else
  echo "Export stopped: destination exists or cannot be created; preserve existing exports."
fi
```

For DOI molecular resolution (only after B2 generates the identifier table):

```bash
pixi run resolve-doi "$D/sra/project_data/doi_identifiers.tsv"
```

Inspect the per-study plans and retrieve and review study metadata before approving downloads. No standard integrated-review linkage command is generated for the DOI route itself. *(Note: The PubMed-only fallback commands were validated offline for syntax and guard behaviour rather than run live in the final release test.)*

# 9. Worked examples - Project-based fast-tracking of practical skills

Refer to the companion [Worked investigations document](docs/WORKED_INVESTIGATIONS.md) and the [selected actual-output evidence](examples/README.md). These exercises were originally developed using v3.2.5 plans; the v3.2.6 plans were reproduced offline, and the final literature-only planning smoke test was run live (the new Wizard was not used to re-run every live search). In Exercise 1, optional accession extraction was initially turned off and later added manually during curation.

| **Measure**             | **Exercise 1: geothermal**    | **Exercise 2: isolates**       | **Exercise 3: keratin** |
|-------------------------|-------------------------------|--------------------------------|-------------------------|
| SRA experiments         | 1,563                         | 9                              | 8                       |
| PubMed unique           | 1,224                         | 97                             | 21                      |
| OpenAlex unique         | 1,507                         | 214                            | 41                      |
| Shared records          | 252                           | 96                             | 21                      |
| Combined records        | 2,479                         | 215                            | 41                      |
| RIS records             | 2,476                         | 215                            | 41                      |
| v3.2.6 logical requests | 27                            | 9                              | 60                      |
| Acquisition evidence    | Selected Tiger Bath read pair | Not performed in this exercise | 9 GEO + 6 PRIDE files   |

These numbers reflect observed snapshots rather than predictions of current database contents. Literature counts may include articles, datasets, theses, and other works—and raw counts never establish biological relevance. The public evidence contains selected columns from archived result tables and original export validation summaries, not complete executable projects or raw molecular files.

The three worked investigations were selected primarily because of the author's extensive research experience in thermophilic microorganisms and geothermal habitats. Discoveryflow is not restricted to these organisms or environments. The same approach can be applied to investigations of mycobacteria, microbial degradation of xenobiotics and pharmaceutical wastes, agricultural microbiology, environmental pollution, microbial ecology and numerous other biological disciplines. Additional worked investigations covering other areas are intended to be incorporated progressively.

# 10. Relationship to analytical ecosystems and development status

Discoveryflow discovers, organises, and supports the selection of scientific evidence—it does not assemble genomes, recover MAGs, classify taxa, analyse gene expression, predict protein structures, or model metabolic pathways. Those analytical tasks belong to the downstream ecosystems in the Biology-First Bioinformatics collection *(see the main ecosystem overview rather than duplicating full installation instructions here).*

| **Example biological input or question** | **Potential downstream ecosystem**                        | **Boundary**                                                                                 |
|------------------------------------------|-----------------------------------------------------------|----------------------------------------------------------------------------------------------|
| Isolate reads or assembly                | taxonomy_bundle *(public)*                                         | Assembly, quality, taxonomy, phylogenomics/annotation depending on tools; use suitable input |
| Environmental shotgun reads              | mycoflow *(previously used for research; release in preparation)*                                                 | Assembly and MAG recovery; selected MAG characterisation may use taxonomy_bundle             |
| Viral sequences or viral MAGs            | viriflow *(in preparation)*                                                 | Viral discovery/analysis; confirm actual input requirements                                  |
| RNA-seq measurements                     | transcriptflow *(in preparation)*                                           | Transcriptomic analysis; verify design, raw/processed files and reference requirements       |
| Candidate enzymes from genomes/MAGs      | foldflow *(in preparation)*                                                 | Structure and enzyme investigations; prediction is not experimental validation               |
| Candidate molecular probes               | probeflow *(in preparation)*                                                | Probe investigations after candidate selection and verification                              |
| Complementary omics datasets             | omicsflow *(planned)* or appropriate individual analytical ecosystems | Integration only when scientifically justified and technically compatible                    |

These rows illustrate intended or established roles rather than guaranteeing verified end-to-end file hand-offs for every workflow. The ten downstream ecosystems are designed for independent use once their software, reference databases, and input requirements are in place. Discoveryflow is never mandatory when analysing your own lab-generated data. Some workflows are still being reviewed for cross-ecosystem dependencies and validated hand-offs.

### Prior biological investigations and ongoing validation

Software release status should not be confused with whether an ecosystem has already been used to produce biological results. Preparatory research for an ANRF Professor grant application (which was not submitted) included reanalysis of publicly available Indian metagenomic datasets using existing analytical workflows. Examples include industrial wastewater treatment plants at Vatva and Jetpur in Gujarat and geothermal environments at Tattapani in Chhattisgarh, India. These earlier investigations are being reviewed to establish reproducible biological reference cases, reconcile analytical results with archived outputs, and establish which findings extend the original studies. They are distinct from the three Discoveryflow worked investigations. Computationally predicted functions and candidate targets must be distinguished from experimentally demonstrated biological activities.

The common project structure and interoperability of Discoveryflow, taxonomy_bundle, mycoflow and viriflow are also under review. Existing ecosystem names are retained here until the planned renaming and migration of taxonomy_bundle to Taxonflow and mycoflow to MAGflow have been completed and validated.

### Development status — 16 December 2026

Final v3.2.6 validation covers 330 baseline assertions, 560 candidate assertions, 29 syntax/guard checks, and two CLI walkthroughs, with 3,712 protected entries unchanged. The final live literature-only smoke test generated three files and two executable logical requests with zero blocked requests or unintended downloads. Multi-run summary v2, combined RIS exporter v0.2, literature linkage v2, and approval transfer v0.1 are all integrated. SRA, GEO, and PRIDE downloads were demonstrated on selected datasets, though not every acquisition route or downstream analysis is certified. Subsequent software changes should be documented in CHANGELOG.md. The documentation updates do not change the software release or its validation evidence.

# 11. Troubleshooting and supplementary documentation

| **Observation**                   | **What to check**                                                                                  |
|-----------------------------------|----------------------------------------------------------------------------------------------------|
| File not found at /literature/... | Run echo "$D"; establish your project directory and verify inputs with ls -lh.                    |
| RIS grep gives zero               | Inspect head -n 15; match flexible whitespace rather than five fixed spaces.                       |
| TSV line count differs            | Quoted fields can span multiple lines; use a TSV-aware reader.                                     |
| Source output exists              | Preserve existing files; literature-check runs offline and is not a freshness check.               |
| Approval transfer conflict        | Resolve decisions deliberately; never overwrite existing curation.                                 |
| Download fails                    | Inspect the manifest and retry only after diagnosing the cause; verify completed files separately. |
| Missing title warning             | Check the excluded TSV; the original reconciled inventory still retains the record.                |

When counting rows in a TSV file that contains quoted multi-line fields, count logical records rather than physical lines:

```bash
pixi run python -c 'import csv,sys; f=open(sys.argv[1],newline=""); print(sum(1 for r in csv.DictReader(f,delimiter=chr(9))))' "$D/literature/reconciled/literature_unique.tsv"
```

See your project-specific NEXT_STEPS, companion exercises, and Zotero supplement for further guidance. Older supplementary technical documents are retained in the author's development archive.

# 12. Use of AI, credits, citation and licence

### Use of AI

Using AI assistants is completely optional—no AI account is needed to run Discoveryflow. Pixi manages the software environments, and documented computational tools execute every search. Biologists may use AI tools to help interpret commands, files, or error messages, or to organise preliminary notes, but must verify all AI suggestions and retain full responsibility for scientific decisions. The CCCV cycle also guides how Discoveryflow and its documentation are developed *(see USE_OF_AI.md for details)*.

### Credits for the tools

I am a biologist, not a software developer. Discoveryflow brings together tools written by other developers, and full credit belongs to their original authors. What this repository contributes is how those tools are combined—through the interactive Wizard, review tables, and practical documentation. TOOLS_AND_CREDITS.md lists every tool with its version and licence, alongside the public services Discoveryflow queries. Because this table is generated directly from pixi.lock via make_tools_table.py, it always reflects what is actually installed. If you use Discoveryflow in a publication, please cite the underlying tools and data services you used as well.

### How to cite

Please cite the version you used:

> Patel, B. K. C. (2026). *discoveryflow: biology-first discovery of published evidence and public research data* (Version 0.5.0) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.25369210

To cite Discoveryflow in general rather than a specific version, use the all-versions DOI [10.5281/zenodo.25369209](https://doi.org/10.5281/zenodo.25369209). The **Cite this repository** button on the GitHub page provides the same citation in APA and BibTeX formats. Please also cite the underlying tools and data services you used, as listed in TOOLS_AND_CREDITS.md.

### Licence

The files I wrote are released under the MIT Licence (see [LICENSE](LICENSE)). All third-party tools installed by Discoveryflow keep their own licences, listed in TOOLS_AND_CREDITS.md. In particular, Kingfisher is licensed under GPL-3.0 and runs as a separate external program not bundled in this repository.

### About

Bharat K. C. Patel, retired Professor, Griffith University, and retired Adjunct Professor, Queensland University of Technology (Brisbane, Australia). Former Executive Editor-in-Chief of *3 Biotech*. GitHub: [bharat1912](https://github.com/bharat1912).

## Appendix A. Glossary — terms encountered in this guide

| **Term**                           | **Meaning / where encountered**                                                                     |
|------------------------------------|-----------------------------------------------------------------------------------------------------|
| Biological question                | Scientific purpose of an investigation; Step 1, not an automatically generated query                |
| Search expression                  | Exact word, phrase or Boolean combination; Step 3                                                   |
| Boolean operators                  | AND, OR, NOT; group alternatives with parentheses, use quotes for phrases as supported              |
| Metadata                           | Information describing publications, samples, methods and datasets, not the measurements themselves |
| Molecular data                     | Actual DNA/RNA reads, expression values, proteomic or metabolomic measurements                      |
| Accession                          | Identifier of a repository record, e.g. SRR, GSE, PXD, MTBLS or ST                                  |
| DOI / PMID / PMCID                 | Publication identifier / PubMed record / PMC full-text record                                       |
| BioProject / BioSample             | Linked descriptions of an investigation and its biological samples                                  |
| Study / experiment / run           | Related archive record types; not interchangeable with biological sample                            |
| INSDC                              | International nucleotide sequence data collaboration (GenBank, ENA, DDBJ)                           |
| GCA\_ / GCF\_                      | Assembly accession namespaces; preserve version suffix                                              |
| Read / FASTQ                       | Sequencer output; FASTQ includes bases and quality scores                                           |
| Assembly / MAG                     | Reconstructed sequence / metagenome-assembled genome; not raw reads                                 |
| Library source                     | Depositor classification of molecular material (GENOMIC, METAGENOMIC, etc.)                         |
| Library strategy                   | Experimental sequencing approach (WGS, AMPLICON, RNA-Seq, etc.)                                     |
| Platform                           | Instrument/technology category; metadata does not always identify exact chemistry                   |
| Known accession / positive control | Existing record used to assess whether a search recovered expected evidence                         |
| YAML                               | Structured plain-text settings; read by workflows                                                   |
| TSV                                | Tab-separated values; result, review or provenance table                                            |
| RIS / NBIB                         | Citation interchange formats for reference managers                                                 |
| Zotero                             | Reference management application, not a molecular archive                                           |
| API                                | Software interface to a database; programmatic access follows its query/retrieval rules             |
| Pixi                               | Environment and dependency manager; runs configured tasks                                           |
| Snakemake                          | Workflow orchestrator; constructs jobs and dependencies                                             |
| pysradb / Kingfisher               | SRA search/metadata tool / sequence acquisition tool in the documented system                       |
| Dry run                            | Build/check workflow jobs without performing the searches                                           |
| Curation                           | Scientific evaluation, selection, organisation and annotation of evidence                           |
| Approval                           | Explicit recorded decision to select a dataset for acquisition                                      |
| CCCV                               | Command–Comprehend–Curate–Verify, iterative across all stages                                       |
| Logical search count               | Planned search operations, not record count or actual HTTP traffic                                  |
| Manifest                           | Record of acquisition and file status; not biological validation                                    |

## Appendix B. Evidence register and release review points

| **Evidence**                                 | **Scope**                                                                                |
|----------------------------------------------|------------------------------------------------------------------------------------------|
| wizard_v3_2_6_release_review_evidence.tar.gz | Candidate diff, six instruction examples, test and hash inventories                      |
| approval_transfer_v0_1_evidence.tar.gz       | 14 regression tests, archived experiment/biological reviews, copy-only decision transfer |
| literature_export_v2_20261216.tar.gz         | 20 regression tests, RIS and exclusions for three investigations                         |
| multirun_v2_validation.tar.gz                | Run-statistics validation                                                                |
| Exercise 2 literature archive                | PubMed and OpenAlex source inventories                                                   |
| 16 December live terminal records            | Final Wizard smoke test; preview/apply; RIS marker verification                          |

The public release includes selected actual-output evidence described in [examples/README.md](examples/README.md). Full historical validation archives are retained by the author and are not included in this release.
