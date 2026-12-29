-- The Lovecraft Archive
-- SQLite schema for works, correspondence, sources, and related materials.

PRAGMA foreign_keys = ON;

-- 1. Bibliographic sources (books, periodicals, archives, digital editions)
CREATE TABLE sources (
    id               INTEGER PRIMARY KEY,
    title            TEXT NOT NULL,
    type             TEXT NOT NULL CHECK (type IN ('book', 'periodical', 'archive', 'digital')),
    publisher        TEXT,
    publication_date TEXT,
    author_editor    TEXT,
    file_path        TEXT,
    notes            TEXT
);

-- 2. Persons (authors, correspondents, editors, family, collaborators)
CREATE TABLE persons (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    birth_date TEXT,
    death_date TEXT,
    biography  TEXT,
    notes      TEXT
);

-- 3. Literary works (stories, poems, essays, memoirs, drafts/revisions via parent_id)
CREATE TABLE works (
    id                INTEGER PRIMARY KEY,
    title             TEXT NOT NULL,
    type              TEXT NOT NULL CHECK (type IN ('story', 'poem', 'essay', 'memoir', 'other')),
    written_date      TEXT,
    first_publication TEXT,
    source_location   TEXT,
    parent_id         INTEGER REFERENCES works(id) ON DELETE SET NULL,
    source_id         INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    content           TEXT,
    notes             TEXT
);

-- Identifies each author and co-author as a person and preserves byline order.
CREATE TABLE work_authors (
    work_id      INTEGER NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    person_id    INTEGER NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    role         TEXT NOT NULL CHECK (role IN ('author', 'co-author')),
    author_order INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (work_id, person_id),
    UNIQUE (work_id, author_order)
);

-- Multiple publication dates can belong to a collected selection in one work row.
CREATE TABLE work_publications (
    id              INTEGER PRIMARY KEY,
    work_id         INTEGER NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    publication_date TEXT NOT NULL,
    source_location TEXT,
    notes           TEXT,
    UNIQUE (work_id, publication_date)
);

-- 4. Correspondence (full letters and excerpts)
CREATE TABLE letters (
    id            INTEGER PRIMARY KEY,
    letter_number TEXT,
    sender_id     INTEGER REFERENCES persons(id) ON DELETE SET NULL,
    recipient_id  INTEGER REFERENCES persons(id) ON DELETE SET NULL,
    date_raw      TEXT,
    subject       TEXT, -- Short topic of the letter
    summary       TEXT, -- Editors' summary from the volume's contents page (Selected Letters III has none)
    source_id     INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    page          TEXT, -- Printed/page number, only when the source provides one
    source_location TEXT, -- EPUB path or other location within the source
    content       TEXT,
    is_excerpt    INTEGER NOT NULL DEFAULT 0 CHECK (is_excerpt IN (0, 1)),
    notes         TEXT
);

-- Supports letters sent to more than one person while keeping recipient order.
CREATE TABLE letter_recipients (
    letter_id       INTEGER NOT NULL REFERENCES letters(id) ON DELETE CASCADE,
    person_id       INTEGER NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    recipient_order INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (letter_id, person_id),
    UNIQUE (letter_id, recipient_order)
);

-- 5. Visual materials (photos, drawings, glyphs, maps, clippings, covers, manuscripts)
CREATE TABLE media (
    id        INTEGER PRIMARY KEY,
    source_id INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    file_path TEXT,
    type      TEXT NOT NULL CHECK (type IN ('photo', 'drawing', 'glyph', 'map', 'clipping', 'cover', 'manuscript', 'logo', 'other')),
    date      TEXT,
    caption   TEXT,
    work_id   INTEGER REFERENCES works(id) ON DELETE SET NULL,
    letter_id INTEGER REFERENCES letters(id) ON DELETE SET NULL,
    notes     TEXT
);

-- An asset may appear more than once in a source, and each occurrence may
-- belong to a different work or have its own caption/location.
CREATE TABLE media_occurrences (
    id              INTEGER PRIMARY KEY,
    media_id        INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    source_location TEXT NOT NULL,
    caption         TEXT,
    work_id         INTEGER REFERENCES works(id) ON DELETE SET NULL,
    letter_id       INTEGER REFERENCES letters(id) ON DELETE SET NULL,
    notes           TEXT,
    UNIQUE (media_id, source_location),
    CHECK (work_id IS NULL OR letter_id IS NULL)
);

-- 6. Thematic tags
CREATE TABLE tags (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

-- 7. Tag assignments (exactly one target entity per row)
CREATE TABLE item_tags (
    tag_id    INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    work_id   INTEGER REFERENCES works(id) ON DELETE CASCADE,
    letter_id INTEGER REFERENCES letters(id) ON DELETE CASCADE,
    media_id  INTEGER REFERENCES media(id) ON DELETE CASCADE,
    CHECK (
        (CASE WHEN work_id IS NOT NULL THEN 1 ELSE 0 END) +
        (CASE WHEN letter_id IS NOT NULL THEN 1 ELSE 0 END) +
        (CASE WHEN media_id IS NOT NULL THEN 1 ELSE 0 END) = 1
    )
);

-- 8. Links between letters and referenced literary works (N:N)
CREATE TABLE letter_works (
    letter_id INTEGER NOT NULL REFERENCES letters(id) ON DELETE CASCADE,
    work_id   INTEGER NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    relation  TEXT, -- e.g. 'mentions', 'composition', 'revision', 'submission', 'publication'
    notes     TEXT,
    PRIMARY KEY (letter_id, work_id)
);

-- Indexes
CREATE INDEX idx_persons_name      ON persons(name);

CREATE INDEX idx_works_type        ON works(type);
CREATE INDEX idx_works_parent      ON works(parent_id);
CREATE INDEX idx_works_source      ON works(source_id);
CREATE INDEX idx_work_authors_person ON work_authors(person_id);
CREATE INDEX idx_work_publications_work ON work_publications(work_id);

CREATE INDEX idx_letters_number    ON letters(letter_number);
CREATE INDEX idx_letters_sender    ON letters(sender_id);
CREATE INDEX idx_letters_recipient ON letters(recipient_id);
CREATE INDEX idx_letters_source    ON letters(source_id);
CREATE INDEX idx_letter_recipients_person ON letter_recipients(person_id);

CREATE INDEX idx_media_type        ON media(type);
CREATE INDEX idx_media_source      ON media(source_id);
CREATE INDEX idx_media_work        ON media(work_id);
CREATE INDEX idx_media_letter      ON media(letter_id);
CREATE INDEX idx_media_occurrences_media ON media_occurrences(media_id);
CREATE INDEX idx_media_occurrences_work ON media_occurrences(work_id);
CREATE INDEX idx_media_occurrences_letter ON media_occurrences(letter_id);

-- Partial unique indexes (SQLite treats NULL != NULL in composite UNIQUE constraints)
CREATE UNIQUE INDEX idx_item_tags_work   ON item_tags(tag_id, work_id)   WHERE work_id IS NOT NULL;
CREATE UNIQUE INDEX idx_item_tags_letter ON item_tags(tag_id, letter_id) WHERE letter_id IS NOT NULL;
CREATE UNIQUE INDEX idx_item_tags_media  ON item_tags(tag_id, media_id)  WHERE media_id IS NOT NULL;

CREATE INDEX idx_letter_works_work       ON letter_works(work_id);
