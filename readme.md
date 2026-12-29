# The Lovecraft Archive

A local literary and historical archive of H. P. Lovecraft's works and letters, stored in a single SQLite database with cross-references between letters, works, people and themes.

## Folders

| Path | Contents |
| --- | --- |
| `database/lovecraft.db` | The archive itself |
| `database/schema.sql` | Table definitions |
| `database/media/` | Images referenced by the database |
| `docs/letters_inventory.md` | Letters by number, with recipient, date and location in the source book |
| `docs/inventory_by_recipient.md` | The same letters grouped by recipient |

The source books and the import scripts are not included in this repository.

## Contents

| Source | Letters | Numbers |
| --- | --- | --- |
| *Selected Letters I* (1911–1924) | 178 | 1–178 |
| *Selected Letters II* (1925–1929) | 181 | 179–359 |
| *Selected Letters III* (1929–1931) | 157 | 360–516 |
| *Selected Letters IV* (1932–1934) | 194 | 517–710 |
| *Selected Letters V* (1934–1937) | 220 | 711–930 |
| **Total** | **930** | |

The database also holds 172 works from *Delphi Complete Works of H. P. Lovecraft (Illustrated)*: 100 stories, 55 poems, 10 essays and 7 memoirs.

## Tables

| Table | What it holds |
| --- | --- |
| `letters` | Full text, date, subject, summary, page and notes of each letter |
| `works` | Full text, dates and type of each work |
| `persons` | Correspondents, authors and co-authors |
| `letter_recipients` | Who each letter was sent to |
| `letter_works` | Works mentioned in each letter; `notes` quotes the phrase that supports the link |
| `tags`, `item_tags` | 61 themes assigned to letters, works and images |
| `work_authors`, `work_publications` | Authorship and publication dates |
| `media`, `media_occurrences` | Images and where they appear in the books |
| `sources` | The books the texts come from |

## Example queries

Letters on a theme:

```sql
SELECT l.letter_number, l.date_raw, l.subject
FROM tags t
JOIN item_tags i ON i.tag_id = t.id
JOIN letters l ON l.id = i.letter_id
WHERE t.name = 'politics';
```

Letters that mention a story:

```sql
SELECT l.letter_number, l.date_raw, lw.notes
FROM works w
JOIN letter_works lw ON lw.work_id = w.id
JOIN letters l ON l.id = lw.letter_id
WHERE w.title = 'The Call of Cthulhu';
```

Letters to one person:

```sql
SELECT l.letter_number, l.date_raw, l.subject
FROM persons p
JOIN letter_recipients r ON r.person_id = p.id
JOIN letters l ON l.id = r.letter_id
WHERE p.name = 'Clark Ashton Smith';
```

## About the data

- **Spelling:** Lovecraft's archaic spellings, dialect and jokes are kept. Only clear typing or printing errors were corrected.
- **Dates:** `date_raw` normally keeps the date as printed. Where the evidence points to another date, `notes` explains it.
- **Summaries:** `summary` holds the book's own summary of the letter. *Selected Letters III* has none, so it is empty for those 157 letters.
- **Subjects:** `subject` is a short description, not part of the original letter.
- **Tags:** assigned by keyword rules, mostly from the subject and summary. They are a guide to the letters, not a complete index.
- **Work links:** a letter is linked only when it, or the book's summary, names the work.
