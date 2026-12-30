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
| `Lovecraft_live/` | A terminal chat with an AI Lovecraft that answers from the archive |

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

## Lovecraft Live

`Lovecraft_live/` is a chat in the terminal. An AI model answers as Lovecraft, using texts it finds in the database.

For each question, the program:

1. turns the question into search words;
2. searches titles, subjects, summaries, tags, people and full text;
3. picks at most three texts that answer it, plus up to two short memories from the letters when they fit the conversation;
4. writes the answer and lists the letters and works it cites.

It can also recite one of his poems (with the original text from the database) or retell one of his stories, and it remembers the people it talks to. The menus are in Portuguese; answers come in the language of the question.

### Setup

You need Python 3, the `openai` package and an API key for a service compatible with the OpenAI API.

```
python -m pip install openai
```

Copy `Lovecraft_live/.env.example` to `Lovecraft_live/.env` and put your key in it. Git ignores the `.env` file.

```
OPENAI_BASE_URL=address of the service
OPENAI_MODEL=name of the model
OPENAI_API_KEY=your key
```

An optional `LOVECRAFT_MODEL` line sets a different model for this program only.

### Use

```
python Lovecraft_live/lovecraft.py
python Lovecraft_live/lovecraft.py "What did you think of Poe?"
```

| Command | What it does |
| --- | --- |
| `/textos` | Shows the original passages behind the last answer |
| `/novo` | Starts a new conversation |
| `/memoria` | Shows what he remembers about you |
| `/esquecer` | Deletes what he remembers about you |
| `/modelo` | Switches between two models |
| `/sair` | Quits |

### Files

| File | Contents |
| --- | --- |
| `lovecraft.py` | The program |
| `memoria.py` | The memory of the people he talks to |
| `persona.md` | Who he is and how he speaks |
| `.env.example` | Model for your own `.env` file |
| `termos.json` | His favourite words, oaths, nicknames and jokes, taken from the archive |

### Good to know

- **The answers are not quotations.** They are written by an AI, which can still make mistakes or invent details. Use `/textos` to check the source.
- **Privacy:** your questions, and what he remembers about you, are sent to the AI service. The memory and his past answers are saved only on your computer, in `privado/`.
- **Historical views:** Lovecraft held racist and antisemitic opinions. If asked, the program reports them as a historical record, with a notice, and does not endorse them.
- The database is opened read-only.

## About the data

- **Spelling:** Lovecraft's archaic spellings, dialect and jokes are kept. Only clear typing or printing errors were corrected.
- **Dates:** `date_raw` normally keeps the date as printed. Where the evidence points to another date, `notes` explains it.
- **Summaries:** `summary` holds the book's own summary of the letter. *Selected Letters III* has none, so it is empty for those 157 letters.
- **Subjects:** `subject` is a short description, not part of the original letter.
- **Tags:** assigned by keyword rules, mostly from the subject and summary. They are a guide to the letters, not a complete index.
- **Work links:** a letter is linked only when it, or the book's summary, names the work.
