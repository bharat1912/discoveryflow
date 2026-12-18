# From RIS to scientific writing

A practical Zotero and LibreOffice Writer guide for biologists

Reference Wizard v3.2.6 · Validation snapshot: 16 December 2026

# 1. Why use a literature reference manager?

Biologists rely on published evidence to frame research questions, design experiments, interpret results, and share findings. Once your collection grows beyond a few dozen papers, saving PDFs in desktop folders makes it hard to find key evidence, track different versions, and format citations consistently. Reference managers like **Zotero**, **EndNote**, and **Mendeley** give you a searchable bibliographic database built specifically for scientific writing.

A **bibliographic record** stores structured details about a scholarly work, such as its title, authors, year, journal, DOI, and abstract. Within Zotero:

- **Collections** group records around a specific investigation (one record can sit in multiple collections without duplicating the entry).

- **Tags** classify records across your entire library by topic or method.

- **PDFs** act as attachments linked to a record, rather than being the record itself.

Discoveryflow gathers literature metadata through programmatic searches, across **PubMed** and **OpenAlex** (and you can also save papers directly from web searches using a browser connector). It exports these results in **RIS** format, a standard text-based exchange format for citations, not a full-text PDF or runnable program.

**Typical workflow:** Biological question → literature discovery → RIS export → Zotero library → critical reading and synthesis → citations and bibliography in Writer.

While the main [Discoveryflow README](../README.md) covers exporting and importing RIS files in Stage C4, this companion guide takes you the rest of the way into scientific writing—covering lab reports, theses, grant proposals, journal manuscripts, and conference presentations. Remember: Zotero handles the formatting, **but only the biologist can decide whether a paper genuinely supports a scientific claim.**

# 2. Install Zotero on Ubuntu

1.  Go to the Zotero download page (<https://www.zotero.org/download/>) and download the **Linux 64-bit** desktop archive (amd64). Extract the archive using the file manager.

2.  Move the extracted application folder to a permanent user-writable location, for example, ~/software/zotero (rename the folder if needed). **Do not move an existing Zotero data directory.**

3.  Open a terminal and launch Zotero from that folder:

```bash
cd ~/software/zotero
./zotero
```

To add a desktop application, follow Zotero’s official Linux instructions at (<https://www.zotero.org/support/installation>). You can also install the Zotero Connector browser extension from the download page if you want to save papers directly from websites. **NOTE that the connector is not required for RIS import.**

# 3. Integrate Zotero with LibreOffice Writer

1.  Install **LibreOffice Writer** through Ubuntu’s package manager if it is not already installed.

2.  Open Zotero and navigate to **Edit → Settings → Cite → Word Processors.** The LibreOfficeWriter add-in comes bundled with Zotero; if needed, close Writer and click **(Re)install LibreOffice Add-in**.

3.  Restart LibreOffice Writer and look for the Zotero toolbar which includes **Add/Edit Citation, Add/Edit Bibliography, Document Preferences, Refresh** and **Unlink Citations**.

4.  Keep Zotero running in the background while you test a citation in a new blank Writer document, and save your working file as .odt. *(Note: Seeing the toolbar alone does not guarantee that the integration works properly.)*

## Troubleshooting on the tested workstation

During testing on **Ubuntu 24.04** with **LibreOffice 24.2.7.2** and **OpenJDK 21**, an initial {Citation} placeholder failed to resolve and triggered a version-mismatch error between Zotero and the LibreOffice add-in. Installing **OpenJDK 17** alongside Java 21, reinstalling the add-in from Zotero, and following the updated citation selection steps resolved the issue (though we have not isolated whether Java 17 itself was strictly required).

If you run into trouble, check your LibreOffice and Java environment first:

```bash
libreoffice --version
which libreoffice
java -version
ls -l /usr/lib/jvm/
dpkg -l | grep libreoffice-java
```

1.  In LibreOffice Writer, go to Tools → Options → LibreOffice → Advanced and confirm that Use a Java runtime environment is ticked and a runtime is selected.

2.  If you use Ubuntu's native LibreOffice packages, verify that libreoffice-java-common and liblibreoffice-java are installed (install them via apt if missing).

3.  If you suspect a Java compatibility issue, test installing Java 17 alongside your existing runtime:

```bash
sudo apt install openjdk-17-jre
```

Select Java 17 inside Writer’s **Advanced** settings and restart LibreOffice. **Do not uninstall Java 21 or change your system-wide default Java version unnecessarily.** If you still see an integration version mismatch, close Writer, reinstall the add-in from your current Zotero installation, and test again in a blank document. *(Tip: If the citation window opens behind Writer, press Alt+Tab to bring it forward. For unresolved issues, check Zotero’s official plugin troubleshooting guide at* <https://www.zotero.org/support/word_processor_plugin_troubleshooting>)

# 4. Import Discoveryflow references (.ris)

In **Exercise 2** (*Fervidobacterium*), PubMed returned 97 records and OpenAlex returned 214. Reconciling the two lists merged 96 overlapping entries and retained 215 scholarly records in total (including 117 without PMIDs, spanning articles, datasets, and other works), with no records removed during candidate review.

From your Discoveryflow directory, point $D to your project's 01_discovery folder *(see step A2 in your project NEXT_STEPS_discovery.md)* and inspect the input and output folders before running the v0.2 exporter:

```bash
echo "$D"
ls -lh "$D/literature/reconciled/literature_unique.tsv"
ls -lh "$D/literature/zotero/"
pixi run literature-export "$D"
```

Do not re-run the exporter if the outputs already exist and are intact. The v0.2 exporter generates references_combined.ris alongside references_combined_excluded.tsv, keeping your original inventory untouched and refusing to overwrite existing files. *(Exercise 2 was exported prior to v0.2 and does not need to be re-run just to generate an exclusion table. In Exercise 1, 2,476 of 2,479 records were exported while three untitled records were logged separately—a warning message simply flags untitled exclusions and never deletes records from your inventory.)*

You can run a quick structural check on the RIS record markers:

```bash
grep -c '^TY[[:space:]]*-' "$D/literature/zotero/references_combined.ris"
grep -c '^ER[[:space:]]*-' "$D/literature/zotero/references_combined.ris"
```

Both counts returned 215 during the live Exercise 2 check on 16 December. Because the RIS output uses two spaces before the hyphen, a rigid five-space pattern will return zero. Keep in mind that counting TY/ER tags is only a basic structural check, not full bibliographic validation. Also remember not to paste the .ris file path directly into your terminal prompt (Bash will try to execute it). Instead, import it through Zotero:

1.  Open Zotero and select **File → Import → A file**.

2.  Browse to references_combined.ris inside your project’s literature/zotero folder. (On Ubuntu, press Ctrl+L inside the file picker to paste or type a full directory path.)

3.  When prompted, choose the option to **create a new collection** and name it clearly after your investigation and search source.

4.  Once imported, click the new collection and verify its item count. Do not re-import an intact collection just because you closed your terminal or rebooted your computer.

## The cumulative library

During testing on the workstation, importing the combined RIS file brought the user’s cumulative Zotero library to 1,447 items, with 12 items flagged under Duplicate Items before merging (the 215-record RIS count was verified in the terminal, though the individual collection count was not logged separately). Keep in mind that your total Zotero library count reflects imported records rather than verified unique scientific papers.

# 5. Curate and verify bibliographic records

In the worked example, two records for the Krüger et al. S8 protease paper differed in how the authors were listed and how complete the metadata fields were. The user selected the more complete entry as the master record, merged the pair, and checked the resulting entry. **Merging true duplicates is always better than deleting one**, because merging preserves collection memberships, tags, notes, and PDF attachments across both entries. Clean up any remaining metadata typos after merging.

## Access and attach the full-text publication

In the worked example, the user followed the merged record’s URL to ScienceDirect to download the PDF. To attach a downloaded PDF in Zotero:

- Drag and drop the PDF directly onto the parent bibliographic record, or right-click the record and select **Add Attachment → Attach Stored Copy of File.**

- Open the attached PDF inside Zotero to verify it matches the right paper, then use Zotero's built-in highlighting and note tools to capture why the paper matters to your investigation.

## Search and organise

Use Zotero’s main search bar to search across your entire library, or select a specific collection first to narrow your scope. Add descriptive **tags** (such as cultivation, keratin degradation, or protein structure) to group papers across projects, and use **Advanced Search** (saving frequent searches where helpful) to combine multiple criteria. **Keep everything in one cumulative Zotero library** rather than creating separate libraries for each project.

# 6. Insert citations in LibreOffice Writer

Simply highlighting a reference inside Zotero is not enough—always initiate citations from inside LibreOffice Writer. Place your cursor where you want the citation to appear, click **Add/Edit Citation** on the Zotero toolbar, and select your citation style if prompted.

On the tested workstation, Zotero’s newer citation dialogue displayed **"Search for items to add to the citation."** Follow these steps to insert a reference:

1.  Type an author name (such as Krüger) or keywords from the paper's title.

2.  Double-click the matching record—in the tested interface, the selected title switches from **red to blue.**

3.  For a **single citation**, click the **tick icon** in the top-right corner. For **multiple citations**, double-click each paper first, then click the tick icon once.

4.  Click the **X** icon if you want to cancel without inserting. Confirm that a formatted citation appears in Writer rather than a stuck {Citation} placeholder.

(Note: Older versions of Zotero display a compact search bar with selected papers shown as blue bubbles—press Enter to confirm them. Button icons and colours may vary slightly by Zotero version.)

# 7. From citations to scientific documents

A scientific citation should back up a specific claim—not merely show that a paper turned up in a search. For practice, write a sentence describing the link between protein structure and keratin-degrading activity in *Fervidobacterium* and cite the corresponding S8 protease study. Always read the full text before citing a claim in a real manuscript.

## Generate the bibliography and change styles

1.  After inserting your first citation, start a new paragraph at the end of your document with the heading **References**.

2.  On the next line, click **Add/Edit Bibliography** on the Zotero toolbar to generate the formatted reference list automatically.

3.  Insert a second citation elsewhere in your text and confirm that the bibliography updates itself. To switch between journal styles (such as author–year vs. numbered formats), click **Document Preferences**, pick the required style, and inspect the entire document afterward.

4.  To modify an existing citation, place your cursor inside it and click **Add/Edit Citation**. If you spot a typo in an author name or title, fix it directly inside Zotero and click **Refresh** in Writer. Always keep a master working copy with live Zotero links, only use **Unlink Citations** on a separate final copy when you specifically need plain static text.

*(Note: The bibliography generation and style-switching steps above are proposed next tests and were not yet run live on the workstation during our review session.)*

## Theses, publications and presentations

- **Reports and theses:** Use citations to establish background context and justify your methods.

- **Research articles:** Use citations to support specific claims and compare your findings with prior work.

- **Review articles:** Use citations to synthesise evidence across studies.

- **Datasets, structures, and software:** Cite these alongside papers whenever relevant, using persistent identifiers (such as DOIs or accessions) and the resource's recommended citation format.

- **Posters and LibreOffice Impress slides:** Copy formatted references from Zotero or Writer and verify them manually—do not assume the Writer add-in provides live citation fields inside Impress.

## Maintain and protect the library

Open Zotero’s settings to check where your **Zotero data directory** is stored on disk. Back up the entire folder regularly **while Zotero is closed** so both the SQLite database and your stored PDF attachments are captured cleanly. While Zotero Sync is convenient for working across multiple computers, **syncing is not a substitute for a proper backup**. Always keep the original .ris and reconciliation files inside your Discoveryflow project folder as a permanent audit trail.

# 8. Official documentation and validation status

- **Installation:** <https://www.zotero.org/support/installation>

- **Getting started:** <https://www.zotero.org/support/quick_start_guide>

- **Writer integration:** <https://www.zotero.org/support/libreoffice_writer_plugin_usage>

- *Troubleshooting:* https://www.zotero.org/support/word_processor_plugin_troubleshooting

**Validation note:** This guide reflects the practical testing sessions conducted on 14–15 December 2026. The fresh Ubuntu installation steps follow official Zotero documentation rather than a clean reinstall on the test workstation. RIS export, Zotero import, duplicate merging, PDF attachment, and the single/multiple citation selection steps were all verified live, whereas bibliography generation, style switching, and a clean installation remain to be validated. This supplement aligns with the revised main Discoveryflow README and combined exporter v0.2, with untested bibliography and style-change exercises clearly marked as proposed.
