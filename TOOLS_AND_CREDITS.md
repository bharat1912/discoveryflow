# Tools, data services and credits

Discoveryflow is a curated environment. Most of the work is done by programs written by other people, and those people deserve the credit for them. What this repository adds is the way the programs are put together: the question wizard, the search scripts, the review tables, the documentation and the installable environment. The licence on this repository (MIT) covers only those files. Each program below keeps its own licence and its own authors.

**If you use discoveryflow in your work, please cite this repository (see `CITATION.cff`) and also the primary publication of each tool you relied on.** Each tool's page, linked below, leads to its authors and citation.

## Tools installed by Pixi

Pixi installs these programs from the conda-forge and bioconda channels. Versions and licences below come from `pixi.lock`, the file that records exactly what was installed. They are filled in automatically (`scripts/make_tools_table.py`), so they stay correct when the environment changes. A tool listed as "not recorded" has no licence in the lock file; look on its own page.

| Tool | Version | Licence | Where to find it and its own citation | Used in |
|---|---|---|---|---|
| biopython | 1.88 | LicenseRef-Biopython | https://anaconda.org/conda-forge/biopython | core |
| entrez-direct | 26.0 | Public Domain | https://anaconda.org/bioconda/entrez-direct | core |
| geoparse | 2.0.4 | BSD-3-Clause | https://anaconda.org/conda-forge/geoparse | multi-omics |
| jq | 1.8.2 | MIT | https://anaconda.org/conda-forge/jq | core |
| kingfisher | 0.5.0 | GPL-3.0-or-later | https://anaconda.org/bioconda/kingfisher | acquisition |
| metabolights-utils | 1.4.36 | Apache-2.0 | https://anaconda.org/bioconda/metabolights-utils | multi-omics |
| ncbi-datasets-cli | 18.39.0 | Public Domain | https://anaconda.org/conda-forge/ncbi-datasets-cli | core |
| pandas | 3.0.6 | BSD-3-Clause | https://anaconda.org/conda-forge/pandas | core |
| ppx | 1.5.0 | MIT | https://anaconda.org/bioconda/ppx | multi-omics |
| pysradb | 2.5.1 | BSD-3-Clause | https://anaconda.org/bioconda/pysradb | single-omics |
| pyyaml | 6.0.3 | MIT | https://anaconda.org/conda-forge/pyyaml | core |
| requests | 2.34.2 | Apache-2.0 | https://anaconda.org/conda-forge/requests | core |
| snakemake | 9.24.0 | MIT | https://anaconda.org/bioconda/snakemake | core |
| mwtab | 2.1.1 | not recorded | https://pypi.org/project/mwtab/ | multi-omics |

Discoveryflow runs `kingfisher` as a separate program and does not include or modify its code.

## Data services it searches

Discoveryflow asks the following public services for records. It stores only the information they return, with the search that produced it. Please also acknowledge the services in your work.

- NCBI: PubMed, the Sequence Read Archive (SRA) and the Gene Expression Omnibus (GEO)
- EMBL-EBI: Europe PMC and the European Nucleotide Archive (ENA)
- PRIDE (proteomics)
- MetaboLights and Metabolomics Workbench (metabolomics)

*[Add the citation each service asks for.]*
