"""SQLite storage for conversations, files, videos and projects."""
import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE, role TEXT NOT NULL, content TEXT NOT NULL, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL, name TEXT, kind TEXT, size INTEGER, project TEXT, prompt TEXT, created REAL);
CREATE TABLE IF NOT EXISTS videos(id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL, prompt TEXT, mode TEXT, duration REAL, width INTEGER, height INTEGER, fps REAL, size INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, name TEXT NOT NULL, data TEXT NOT NULL, created REAL, updated REAL);
"""


class Storage:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self.lock:
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.executescript(SCHEMA)
            self.db.commit()

    def _exec(self, sql, args=()):
        with self.lock:
            cur = self.db.execute(sql, args)
            self.db.commit()
            return cur.lastrowid

    def _all(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    # conversations -------------------------------------------------
    def create_conversation(self, title="New chat"):
        now = time.time()
        return self._exec("INSERT INTO conversations(title,created,updated) VALUES(?,?,?)", (title, now, now))

    def list_conversations(self, limit=500):
        return self._all("SELECT * FROM conversations ORDER BY updated DESC LIMIT ?", (limit,))

    def rename_conversation(self, cid, title):
        self._exec("UPDATE conversations SET title=? WHERE id=?", (title, cid))

    def delete_conversation(self, cid):
        self._exec("DELETE FROM conversations WHERE id=?", (cid,))

    def add_message(self, cid, role, content):
        now = time.time()
        mid = self._exec("INSERT INTO messages(conv_id,role,content,ts) VALUES(?,?,?,?)", (cid, role, content, now))
        self._exec("UPDATE conversations SET updated=? WHERE id=?", (now, cid))
        return mid

    def messages(self, cid):
        return self._all("SELECT * FROM messages WHERE conv_id=? ORDER BY id", (cid,))

    def delete_message(self, mid):
        self._exec("DELETE FROM messages WHERE id=?", (mid,))

    def clear_conversation(self, cid):
        self._exec("DELETE FROM messages WHERE conv_id=?", (cid,))

    # files ---------------------------------------------------------
    def add_file(self, path, name, kind, size, project="", prompt=""):
        return self._exec("INSERT INTO files(path,name,kind,size,project,prompt,created) VALUES(?,?,?,?,?,?,?)",
                          (str(path), name, kind, size, project, prompt, time.time()))

    def list_files(self, limit=200):
        return self._all("SELECT * FROM files ORDER BY created DESC LIMIT ?", (limit,))

    def delete_file_record(self, path):
        self._exec("DELETE FROM files WHERE path=?", (str(path),))

    # videos --------------------------------------------------------
    def add_video(self, path, prompt, mode, duration, width, height, fps, size):
        return self._exec("INSERT INTO videos(path,prompt,mode,duration,width,height,fps,size,created) VALUES(?,?,?,?,?,?,?,?,?)",
                          (str(path), prompt, mode, duration, width, height, fps, size, time.time()))

    def list_videos(self, limit=200):
        return self._all("SELECT * FROM videos ORDER BY created DESC LIMIT ?", (limit,))

    def delete_video(self, vid):
        self._exec("DELETE FROM videos WHERE id=?", (vid,))

    # projects ------------------------------------------------------
    def save_project(self, kind, name, data: dict, pid=None):
        now = time.time()
        blob = json.dumps(data)
        if pid:
            self._exec("UPDATE projects SET name=?, data=?, updated=? WHERE id=?", (name, blob, now, pid))
            return pid
        return self._exec("INSERT INTO projects(kind,name,data,created,updated) VALUES(?,?,?,?,?)", (kind, name, blob, now, now))

    def list_projects(self, kind):
        return self._all("SELECT id,kind,name,created,updated FROM projects WHERE kind=? ORDER BY updated DESC", (kind,))

    def get_project(self, pid):
        rows = self._all("SELECT * FROM projects WHERE id=?", (pid,))
        if not rows:
            return None
        rows[0]["data"] = json.loads(rows[0]["data"])
        return rows[0]

    def delete_project(self, pid):
        self._exec("DELETE FROM projects WHERE id=?", (pid,))
