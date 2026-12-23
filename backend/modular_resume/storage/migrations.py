"""Numbered schema steps. Step N moves a database from version N-1 to N.

Released steps are never edited: add a new one, because existing databases already ran the old one.
"""

from __future__ import annotations

MIGRATIONS: list[tuple[str, ...]] = [
    (
        """CREATE TABLE items (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            parent_id TEXT REFERENCES items(id) ON DELETE SET NULL,
            tags TEXT NOT NULL,
            evidence_note TEXT NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0,
            revision INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        "CREATE INDEX items_parent ON items(parent_id)",
        """CREATE TABLE revisions (
            item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            revision INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (item_id, revision)
        )""",
        """CREATE TABLE documents (
            id TEXT PRIMARY KEY,
            version INTEGER NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE document_items (
            document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            library_id TEXT NOT NULL REFERENCES items(id) ON DELETE RESTRICT,
            PRIMARY KEY (document_id, library_id)
        )""",
        "CREATE INDEX document_items_library ON document_items(library_id)",
        "CREATE TABLE imports (id TEXT PRIMARY KEY, body TEXT NOT NULL, created_at TEXT NOT NULL)",
        "CREATE TABLE presets (id TEXT PRIMARY KEY, name TEXT NOT NULL, body TEXT NOT NULL)",
        """CREATE TABLE dismissals (
            document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            rule_id TEXT NOT NULL,
            item_id TEXT NOT NULL,
            reason TEXT NOT NULL,
            PRIMARY KEY (document_id, rule_id, item_id)
        )""",
        "CREATE TABLE template_archives (sha256 TEXT PRIMARY KEY, data BLOB NOT NULL)",
        """CREATE TABLE snapshots (
            seq INTEGER PRIMARY KEY,
            id TEXT NOT NULL UNIQUE,
            document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            info TEXT NOT NULL,
            file BLOB NOT NULL,
            render_input TEXT NOT NULL,
            template_sha256 TEXT NOT NULL REFERENCES template_archives(sha256)
        )""",
        "CREATE INDEX snapshots_document ON snapshots(document_id)",
    ),
    (
        """CREATE TABLE directions (
            id TEXT PRIMARY KEY,
            version INTEGER NOT NULL,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE applications (
            id TEXT PRIMARY KEY,
            version INTEGER NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE versions (
            seq INTEGER PRIMARY KEY,
            id TEXT NOT NULL UNIQUE,
            document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            body TEXT NOT NULL,
            resolved TEXT NOT NULL,
            contents TEXT NOT NULL
        )""",
        "CREATE INDEX versions_document ON versions(document_id)",
        """CREATE TABLE scores (
            snapshot_id TEXT PRIMARY KEY REFERENCES snapshots(id) ON DELETE CASCADE,
            body TEXT NOT NULL
        )""",
        """CREATE TABLE markdown_exports (
            seq INTEGER PRIMARY KEY,
            id TEXT NOT NULL UNIQUE,
            document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            body TEXT NOT NULL
        )""",
        "CREATE INDEX markdown_exports_document ON markdown_exports(document_id)",
        "CREATE TABLE settings (key TEXT PRIMARY KEY, body TEXT NOT NULL)",
    ),
    # Entries gained study parts and a completion status. No table changes, but an older app would
    # reject the new fields as damage. The higher number makes it ask for an update instead.
    (),
]
