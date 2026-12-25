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

## Source files

The root directory contains the supplied EPUB editions and Markdown inventories. `letters_inventory.md` consolidates correspondence references. `inventory_by_recipient.md` provides the recipient, date, EPUB location, and duplicate-status index.
