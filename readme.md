# The Lovecraft Archive

A local literary and historical archive for H. P. Lovecraft source material.

## Database

- SQLite database: `database/lovecraft.db`
- Schema: `database/schema.sql`
- Importer: `scripts/import_complete_works.py`
- Researched work dates and provenance: `database/work_metadata_overrides.json` (applied by the importer)
- Recovered Selected Letters I dates and provenance: `database/letter_metadata_overrides.json` (applied by the importer)
- Inferred English subjects for Selected Letters I, generated from full letter texts: `database/letter_subject_overrides.json` (applied by the importer)
- Explicit title references between letters and literary works: `database/letter_work_links.json` (applied by the importer)
- Shared thematic tag vocabulary and one-target assignments for works, letters, and media: `database/item_tag_assignments.json` (applied by the importer)

The database contains 172 works from the supplied *Delphi Complete Works of H. P. Lovecraft (Illustrated)* EPUB: 100 stories, 55 poems, 10 essays, and 7 memoirs. The repeated appearance of *The History of the Necronomicon* is one work record. The dated “News Notes” selection remains together in its original work record, including the paragraph about *Home Brew* and all date headings. Those 12 publication dates are indexed in `work_publications` without splitting the text. Editorial introductions, contents lists, and image captions are not stored as literary works. Writing dates, first-publication details, and EPUB positions are stored separately in `works.written_date`, `works.first_publication`, and `works.source_location`; `works.notes` is reserved for actual notes. Missing dates remain `NULL`. Authors and co-authors are identified in `persons` and connected to works through `work_authors`; explicit Lovecraft co-author bylines are removed from `content`.

The database contains 178 letters from *Selected Letters I* plus 2 letter excerpts appended to *The History of the Necronomicon*. Sender, recipient, date, source, page, and letter text are in `letters`; recipients are linked to `persons` through `recipient_id` and `letter_recipients` so multi-recipient letters can be represented. The Lovecraft portrait from *Selected Letters I* is linked to its first letter. The media catalog contains 21 retained assets and their EPUB placements in `media` and `media_occurrences`. Edition covers, publisher ads for unrelated authors, and decorative separators are excluded. Retained files are extracted under `database/media/`; their paths are recorded in `media`.

The importer uses only the Python standard library. To create the database from a clean checkout:

```powershell
python scripts/import_complete_works.py
```

To intentionally rebuild an existing database, pass `--replace`. This deletes and recreates `database/lovecraft.db` from the SQL schema and supplied EPUB.

## Selected Letters II Import (additive mode)

On 2026-12-26, Selected Letters II (179-359, 181 letters) was imported aditively into `database/lovecraft.db` without `--replace`, preserving all SL I/works/media/schema data.

**Command used:**
```
python scripts/import_complete_works.py --import-selected-letters-ii
```

**Decisions:**
- **Additive only**: `--replace` was never used; the import adds SL II as a third source without modifying existing data.
- **Backup verified**: `database/lovecraft.db.pre-sl2-20261226T014837Z.db` created with SHA-256 `0359484de7dd4385cb3e1fdf032962bd159db7a33bbc3b9d508f44fa30a49b4b`; integrity, counts, SL I snapshot, works, media, and schema all verified unchanged against the backup before import.
- **Rollback**: If needed, restore from the backup and rerun preflight; `--replace` remains unused.

**Final database state:**
| Metric | Value |
|--------|-------|
| sources | 3 |
| works | 172 (unchanged) |
| letters | 359 |
| media | 21 (unchanged) |
| persons | 46 (34 + 12 new) |
| letter_recipients | 354 (178 SL I + 176 SL II) |
| letter_works | 47 (unchanged) |

**SL II details:**
- 181 letters, numbers 179–359 contiguous and unique
- 181/181 pages populated, 181/181 date_raw populated
- 5 NULL recipients (189, 191, 198, 201, 208) with documented justification
- 176 recipient links; 12 August Derleth letters (229, 240, 250, 253, 254, 255, 256, 261, 266, 309, 334, 359)
- Date classification: 23 month-only, 4 ranges ([194 Sep 12–13, 198 Oct 24–27, 201 Dec 22–23, 345 Feb 25–mar 1 1929]); 250 = "Early December 1926", 309 = "Early December 1927"
- 12 short letters (<500 chars): 194/393, 195/392, 206/487, 247/356, 251/273, 263/358, 264/419, 272/428, 280/313, 294/431, 318/317, 323/405
- All 181 contents match EPUB normalization; no truncations
- Source: Arkham House 1968, editor H. P. Lovecraft, EPUB `Selected Letters II_ 1925-1929 - H. P. Lovecraft.epub` (hash `856c703f6437e23256605b14306d39fe...`)
- Necronomicon work preserved: 6445 chars, hash `1ebd1185be754bdffd8adb8a4892db388fe5bd72cf89f0f366252bc4de45b511`, two excerpt markers

**SL I/works/media/schema unchanged:**
- SL I: 178 letters, 178 recipient links, 0 pages populated, 178/178 date_raw non-null
- Works: 172, digests match backup
- Media: 21, digests match backup
- Schema: no new indexes, tables, or columns; `schema.sql` unchanged
- No letters in unexpected sources (source_id restricted to 1–3)
- JSON overrides (metadata, subjects, work links, letter tags) unchanged; `source_title` keys removed where present

**Preflight**: read-only; 0 blockers, 11 infos (23 month-only/4 ranges, 22 recipient presentation differences, etc.); exits 0.

**Verification**: 39/39 post-import validation checks passed (counts, integrity, FK, SL I snapshot, SL II metadata/constraints, EPUB hashes, Necronomicon, spot checks, JSON overrides, backup hash).

## Source files

The root directory contains the supplied EPUB editions and Markdown inventories. `letters_inventory.md` consolidates correspondence references. `inventory_by_recipient.md` provides the recipient, date, EPUB location, and duplicate-status index.
