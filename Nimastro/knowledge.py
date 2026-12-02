"""Nimastro bilgi tabanı — yerel notlar ve görev geçmişi (SQLite + FTS5)."""
from __future__ import annotations

import logging
import re
import sqlite3
import threading
from pathlib import Path

from config import BASE_DIR

log = logging.getLogger("nimastro.knowledge")

DB_PATH = BASE_DIR / "data" / "nimastro.db"
_LOCK = threading.Lock()
_INIT = False


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=30000;")
    return conn


def _init() -> None:
    global _INIT
    with _LOCK:
        if _INIT:
            return
        conn = _connect()
        try:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS notes(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                CREATE TABLE IF NOT EXISTS tasks(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    goal TEXT NOT NULL,
                    steps TEXT NOT NULL DEFAULT '',
                    answer TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
            """)
            try:
                conn.executescript("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
                        title, content, tags, content='notes', content_rowid='id'
                    );
                    CREATE TRIGGER IF NOT EXISTS notes_ai AFTER INSERT ON notes BEGIN
                        INSERT INTO notes_fts(rowid,title,content,tags)
                        VALUES(new.id,new.title,new.content,new.tags);
                    END;
                    CREATE TRIGGER IF NOT EXISTS notes_au AFTER UPDATE ON notes BEGIN
                        INSERT INTO notes_fts(notes_fts,rowid,title,content,tags)
                        VALUES('delete',old.id,old.title,old.content,old.tags);
                        INSERT INTO notes_fts(rowid,title,content,tags)
                        VALUES(new.id,new.title,new.content,new.tags);
                    END;
                    CREATE TRIGGER IF NOT EXISTS notes_ad AFTER DELETE ON notes BEGIN
                        INSERT INTO notes_fts(notes_fts,rowid,title,content,tags)
                        VALUES('delete',old.id,old.title,old.content,old.tags);
                    END;
                """)
            except sqlite3.Error:
                pass
            conn.commit()
        finally:
            conn.close()
        _INIT = True


def _fold(text: str) -> str:
    table = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g",
                           "Ğ": "g", "ü": "u", "Ü": "u", "ö": "o", "Ö": "o",
                           "ç": "c", "Ç": "c"})
    return (text or "").translate(table).lower()


class KnowledgeBase:
    def add_note(self, title: str, content: str, tags: str = "") -> dict:
        title, content = (title or "").strip(), (content or "").strip()
        if not title or not content:
            return {"success": False, "error": "Baslik ve icerik gerekli."}
        _init()
        try:
            conn = _connect()
            try:
                cursor = conn.execute(
                    "INSERT INTO notes(title,content,tags) VALUES(?,?,?)",
                    (title, content[:50000], (tags or "").strip()),
                )
                conn.commit()
                return {"success": True, "id": cursor.lastrowid,
                        "message": f"Not kaydedildi: {title}"}
            finally:
                conn.close()
        except sqlite3.Error as exc:
            return {"success": False, "error": str(exc)}

    def search(self, query: str, limit: int = 5) -> list[dict]:
        _init()
        query = (query or "").strip()
        if not query:
            return []
        tokens = re.findall(r"[0-9A-Za-zĞÜŞİÖÇğüşiöç_]+", query)
        fts = " OR ".join(f'"{token}"*' for token in tokens[:8])
        try:
            conn = _connect()
            try:
                if fts:
                    rows = conn.execute(
                        "SELECT n.id,n.title,n.content,n.tags, "
                        "snippet(notes_fts,1,'[',']',' ... ',14) AS snippet "
                        "FROM notes_fts JOIN notes n ON n.id=notes_fts.rowid "
                        "WHERE notes_fts MATCH ? ORDER BY bm25(notes_fts) LIMIT ?",
                        (fts, limit),
                    ).fetchall()
                else:
                    rows = []
                if not rows:
                    like = f"%{query}%"
                    rows = conn.execute(
                        "SELECT id,title,content,tags,substr(content,1,200) AS snippet "
                        "FROM notes WHERE title LIKE ? OR content LIKE ? OR tags LIKE ? "
                        "ORDER BY updated_at DESC LIMIT ?",
                        (like, like, like, limit),
                    ).fetchall()
                return [dict(row) for row in rows]
            finally:
                conn.close()
        except sqlite3.Error as exc:
            log.debug("Bilgi arama hatasi: %s", exc)
            return []

    def remember_task(self, goal: str, steps: list[dict], answer: str = "") -> None:
        goal = (goal or "").strip()
        if not goal:
            return
        _init()
        text = " | ".join(str(step.get("instruction", "")) for step in steps[:6])
        try:
            conn = _connect()
            try:
                conn.execute(
                    "INSERT INTO tasks(goal,steps,answer) VALUES(?,?,?)",
                    (goal, text[:3000], (answer or "")[:3000]),
                )
                conn.commit()
            finally:
                conn.close()
        except sqlite3.Error:
            pass

    def recent_tasks(self, limit: int = 4) -> list[dict]:
        _init()
        try:
            conn = _connect()
            try:
                rows = conn.execute(
                    "SELECT goal,steps,answer,created_at FROM tasks "
                    "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
                return [dict(row) for row in rows]
            finally:
                conn.close()
        except sqlite3.Error:
            return []

    def context(self, question: str = "", limit: int = 4) -> str:
        lines = []
        tasks = self.recent_tasks(limit)
        if tasks:
            lines.append("Recent tasks:")
            for task in tasks:
                lines.append(f"- {task['goal']}: {task['steps'][:300]}")
        notes = self.search(question, limit) if question else []
        if notes:
            lines.append("Relevant notes:")
            for note in notes:
                lines.append(f"- {note['title']}: {note.get('snippet', '')}")
        return "\n".join(lines)


kb = KnowledgeBase()
