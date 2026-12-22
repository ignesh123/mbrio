import json, os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def uid(): return uuid.uuid4().hex[:16]
class DB:
    def __init__(self,path=None):
        self.path=Path(path or os.environ.get("MBRIO_DB", Path.home()/".mbrio"/"mbrio.db")).expanduser()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.conn=sqlite3.connect(self.path,check_same_thread=False); self.conn.row_factory=sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL"); self.init()
        try: os.chmod(self.path,0o600)
        except OSError: pass
    def init(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY,title TEXT,created_at TEXT,updated_at TEXT);
        CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY,conversation_id TEXT,role TEXT,content TEXT,created_at TEXT,edited_at TEXT);
        CREATE TABLE IF NOT EXISTS memories(id TEXT PRIMARY KEY,content TEXT,category TEXT,source TEXT,confidence REAL,status TEXT,embedding TEXT,created_at TEXT,updated_at TEXT,expires_at TEXT);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
        """); self.conn.commit()
    def q(self,sql,p=()): return [dict(r) for r in self.conn.execute(sql,p).fetchall()]
    def one(self,sql,p=()):
        r=self.conn.execute(sql,p).fetchone(); return dict(r) if r else None
    def run(self,sql,p=()): self.conn.execute(sql,p); self.conn.commit()
    def setting(self,k,d=None):
        r=self.one("SELECT value FROM settings WHERE key=?",(k,)); return json.loads(r["value"]) if r else d
    def set_setting(self,k,v): self.run("INSERT OR REPLACE INTO settings VALUES(?,?)",(k,json.dumps(v)))
