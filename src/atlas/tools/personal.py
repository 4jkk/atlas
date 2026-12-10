import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


class PersonalStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, completed INTEGER NOT NULL DEFAULT 0)")

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def create_note(self, text):
        with self.connection() as db:
            return db.execute("INSERT INTO notes (text) VALUES (?)", (text,)).lastrowid

    def list_notes(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute("SELECT * FROM notes ORDER BY id DESC LIMIT 100")]

    def delete_note(self, id):
        with self.connection() as db:
            return bool(db.execute("DELETE FROM notes WHERE id = ?", (id,)).rowcount)

    def create_task(self, text):
        with self.connection() as db:
            return db.execute("INSERT INTO tasks (text) VALUES (?)", (text,)).lastrowid

    def list_tasks(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 100")]

    def complete_task(self, id):
        with self.connection() as db:
            return bool(db.execute("UPDATE tasks SET completed = 1 WHERE id = ?", (id,)).rowcount)
