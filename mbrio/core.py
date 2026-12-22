"""Core logic for Mbrio, a privacy-first local AI assistant.

Standard library only. Everything works offline with rule-based replies;
an OpenAI call is attempted only when ``OPENAI_API_KEY`` is set in the
environment, and any failure falls back to a local reply. Local memory
is never included in an API request.

Memory format (``memory.json``, schema 2)::

    {
      "schema": 2,
      "facts":     {"my city": "Chennai"},            # plain, v1-compatible
      "fact_meta": {"my city": {"tags": ["home"], "created_at": ..., ...}},
      "todos":     [{"id": "...", "title": "...", "done": false, ...}],
      "history":   [{"role": "user"|"assistant", "text": "...", "ts": ...}]
    }

Schema-1 files (facts as plain strings, todos as plain strings) load
unchanged and are upgraded in place on the next save.
"""

from __future__ import annotations

import ast
import json
import operator
import os
import random
import re
import threading
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

SCHEMA_VERSION = 2
HISTORY_LIMIT = 200
PRIORITIES = ("low", "normal", "high")

DEFAULT_PERSONALITY: dict[str, Any] = {
    "name": "Mbrio",
    "tone": "friendly and concise",
    "greeting": "Hey! I'm Mbrio. Ask me to remember something, or type 'help'.",
    "emoji": "◉",
    "accent": "#7c5cff",
    "rules": [
        "Keep replies short and clear.",
        "Never send local memory anywhere unless the user enables an API key.",
        "Say when you don't know something instead of guessing.",
    ],
}

# Generic, clearly-labelled demo content so a fresh install (or the
# dashboard) never opens on an empty screen. No personal data.
DEMO_FACTS: dict[str, tuple[str, list[str]]] = {
    "my city": ("Chennai", ["home", "demo"]),
    "favourite language": ("Python", ["coding", "demo"]),
    "current project": ("Mbrio, a local AI assistant", ["coding", "demo"]),
    "coffee order": ("filter coffee, less sugar", ["food", "demo"]),
    "gym days": ("Monday, Wednesday and Friday", ["health", "demo"]),
    "dream setup": ("a Raspberry Pi running Mbrio at home", ["hardware", "demo"]),
}
DEMO_TODOS: list[tuple[str, str]] = [
    ("Try the Mbrio dashboard", "high"),
    ("Teach Mbrio one real fact about you", "normal"),
    ("Water the plants", "low"),
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_data_dir() -> Path:
    """Where local memory lives. Override with ``MBRIO_DATA_DIR``."""
    env = os.environ.get("MBRIO_DATA_DIR")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".mbrio"


def load_personality(path: Optional[str | Path] = None) -> dict[str, Any]:
    """Load personality JSON, falling back to defaults.

    Missing file, invalid JSON, or wrong-typed values never crash:
    valid keys merge over the defaults, everything else is ignored.
    """
    personality: dict[str, Any] = dict(DEFAULT_PERSONALITY)
    personality["rules"] = list(DEFAULT_PERSONALITY["rules"])
    if path is None:
        env = os.environ.get("MBRIO_PERSONALITY")
        path = Path(env).expanduser() if env else None
    if path is None:
        return personality
    try:
        data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return personality
    if isinstance(data, dict):
        for key in ("name", "tone", "greeting", "emoji", "accent"):
            if isinstance(data.get(key), str) and data[key].strip():
                personality[key] = data[key].strip()
        rules = data.get("rules")
        if isinstance(rules, list) and rules:
            cleaned = [str(r).strip() for r in rules if str(r).strip()]
            if cleaned:
                personality["rules"] = cleaned
    return personality


def _clean_tags(tags: Optional[Iterable[str]]) -> list[str]:
    out: list[str] = []
    for tag in tags or []:
        tag = re.sub(r"\s+", "-", str(tag).strip().lower().lstrip("#"))
        if tag and tag not in out:
            out.append(tag)
    return out[:8]


class Memory:
    """Thread-safe local JSON memory: facts, todos and chat history.

    ``facts`` stays a plain ``{key: value}`` dict for compatibility;
    tags/timestamps live alongside it in ``fact_meta``. Todos are rich
    dicts internally; :meth:`list_todos` still returns plain titles.
    """

    def __init__(self, path: Optional[str | Path] = None) -> None:
        if path is None:
            path = default_data_dir() / "memory.json"
        self.path = Path(path).expanduser()
        self.facts: dict[str, str] = {}
        self.fact_meta: dict[str, dict[str, Any]] = {}
        self.todos: list[dict[str, Any]] = []
        self.history: list[dict[str, Any]] = []
        self._lock = threading.RLock()
        self.load()

    # -- persistence ---------------------------------------------------
    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        facts = data.get("facts")
        if isinstance(facts, dict):
            for key, value in facts.items():
                if isinstance(value, dict):
                    value = value.get("value", "")
                self.facts[self._key(str(key))] = str(value)
        meta = data.get("fact_meta")
        if isinstance(meta, dict):
            for key, value in meta.items():
                if isinstance(value, dict):
                    self.fact_meta[self._key(str(key))] = {
                        "tags": _clean_tags(value.get("tags") or []),
                        "created_at": value.get("created_at"),
                        "updated_at": value.get("updated_at"),
                    }
        todos = data.get("todos")
        if isinstance(todos, list):
            self.todos = [self._normalise_todo(t) for t in todos if str(t).strip()]
        history = data.get("history")
        if isinstance(history, list):
            self.history = [h for h in history if isinstance(h, dict)][-HISTORY_LIMIT:]

    @staticmethod
    def _normalise_todo(item: Any) -> dict[str, Any]:
        if isinstance(item, dict):
            priority = str(item.get("priority", "normal")).lower()
            return {
                "id": str(item.get("id") or uuid.uuid4().hex[:8]),
                "title": str(item.get("title", "")).strip(),
                "done": bool(item.get("done", False)),
                "priority": priority if priority in PRIORITIES else "normal",
                "created_at": item.get("created_at") or _now_iso(),
                "completed_at": item.get("completed_at"),
            }
        return {
            "id": uuid.uuid4().hex[:8],
            "title": str(item).strip(),
            "done": False,
            "priority": "normal",
            "created_at": _now_iso(),
            "completed_at": None,
        }

    def save(self) -> None:
        """Atomic save: write a temp file, then replace."""
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "schema": SCHEMA_VERSION,
                "facts": self.facts,
                "fact_meta": self.fact_meta,
                "todos": self.todos,
                "history": self.history[-HISTORY_LIMIT:],
            }
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            tmp.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            tmp.replace(self.path)

    # -- facts ---------------------------------------------------------
    @staticmethod
    def _key(key: str) -> str:
        return re.sub(r"\s+", " ", key.strip().lower().strip(" .?!"))

    def remember(self, key: str, value: str, tags: Optional[Iterable[str]] = None) -> str:
        key = self._key(key)
        with self._lock:
            existing = self.fact_meta.get(key, {})
            self.facts[key] = value.strip()
            self.fact_meta[key] = {
                "tags": _clean_tags(tags) if tags is not None else existing.get("tags", []),
                "created_at": existing.get("created_at") or _now_iso(),
                "updated_at": _now_iso(),
            }
            self.save()
        return key

    def recall(self, key: str) -> Optional[str]:
        return self.facts.get(self._key(key))

    def forget(self, key: str) -> bool:
        key = self._key(key)
        with self._lock:
            if key not in self.facts:
                return False
            del self.facts[key]
            self.fact_meta.pop(key, None)
            self.save()
            return True

    def list_facts(self) -> list[dict[str, Any]]:
        return [
            {
                "key": key,
                "value": self.facts[key],
                "tags": self.fact_meta.get(key, {}).get("tags", []),
                "created_at": self.fact_meta.get(key, {}).get("created_at"),
                "updated_at": self.fact_meta.get(key, {}).get("updated_at"),
            }
            for key in sorted(self.facts)
        ]

    # -- todos ---------------------------------------------------------
    def add_todo(self, item: str, priority: str = "normal") -> Optional[dict[str, Any]]:
        item = item.strip()
        if not item:
            return None
        priority = priority.lower() if priority.lower() in PRIORITIES else "normal"
        todo = self._normalise_todo({"title": item, "priority": priority})
        with self._lock:
            self.todos.append(todo)
            self.save()
        return todo

    def list_todo_items(self, include_done: bool = True) -> list[dict[str, Any]]:
        items = [dict(t) for t in self.todos if include_done or not t["done"]]
        rank = {"high": 0, "normal": 1, "low": 2}
        return sorted(items, key=lambda t: (t["done"], rank.get(t["priority"], 1)))

    def list_todos(self) -> list[str]:
        """Open todo titles, highest priority first (v1-compatible)."""
        return [t["title"] for t in self.list_todo_items(include_done=False)]

    def _find_todo(self, ref: str | int) -> Optional[dict[str, Any]]:
        ref_str = str(ref).strip()
        for todo in self.todos:
            if todo["id"] == ref_str:
                return todo
        if ref_str.isdigit():
            open_items = self.list_todo_items(include_done=False)
            index = int(ref_str) - 1
            if 0 <= index < len(open_items):
                target_id = open_items[index]["id"]
                return next(t for t in self.todos if t["id"] == target_id)
            return None
        lowered = ref_str.lower()
        for todo in self.todos:
            if not todo["done"] and lowered in todo["title"].lower():
                return todo
        return None

    def complete_todo(self, ref: str | int) -> Optional[dict[str, Any]]:
        with self._lock:
            todo = self._find_todo(ref)
            if todo is None:
                return None
            todo["done"] = True
            todo["completed_at"] = _now_iso()
            self.save()
            return dict(todo)

    def toggle_todo(self, ref: str | int) -> Optional[dict[str, Any]]:
        with self._lock:
            todo = next((t for t in self.todos if t["id"] == str(ref)), None) or self._find_todo(ref)
            if todo is None:
                return None
            todo["done"] = not todo["done"]
            todo["completed_at"] = _now_iso() if todo["done"] else None
            self.save()
            return dict(todo)

    def remove_todo(self, ref: str | int) -> Optional[dict[str, Any]]:
        with self._lock:
            todo = next((t for t in self.todos if t["id"] == str(ref)), None) or self._find_todo(ref)
            if todo is None:
                return None
            self.todos.remove(todo)
            self.save()
            return dict(todo)

    def clear_todos(self, done_only: bool = False) -> int:
        with self._lock:
            before = len(self.todos)
            self.todos = [t for t in self.todos if not t["done"]] if done_only else []
            self.save()
            return before - len(self.todos)

    # -- history -------------------------------------------------------
    def add_history(self, role: str, text: str) -> None:
        with self._lock:
            self.history.append({"role": role, "text": text, "ts": _now_iso()})
            self.history = self.history[-HISTORY_LIMIT:]
            self.save()

    # -- search / graph / stats ----------------------------------------
    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Ranked search across facts and todos.

        Exact key > key contains > title > tag > value > token overlap.
        Empty query returns everything (facts first).
        """
        query = (query or "").strip().lower()
        tokens = [t for t in re.split(r"\W+", query) if len(t) > 1]
        results: list[dict[str, Any]] = []

        def score(haystacks: dict[str, str]) -> int:
            if not query:
                return 1
            total = 0
            weights = {"key": 50, "tags": 30, "title": 40, "value": 20}
            for field_name, text in haystacks.items():
                weight = weights.get(field_name, 10)
                if text == query:
                    total += weight * 3
                elif query in text:
                    total += weight
                total += sum(4 for tok in tokens if tok in text)
            return total

        for fact in self.list_facts():
            s = score({"key": fact["key"], "value": fact["value"].lower(),
                       "tags": " ".join(fact["tags"])})
            if s:
                results.append({"type": "fact", "score": s, **fact})
        for todo in self.list_todo_items():
            s = score({"title": todo["title"].lower()})
            if s:
                results.append({"type": "todo", "score": s, **todo})
        results.sort(key=lambda r: (-r["score"], r.get("key") or r.get("title") or ""))
        return results[:limit]

    def graph(self) -> dict[str, Any]:
        """Memory graph: fact nodes linked to tag nodes, and to each
        other when they share a meaningful value word."""
        nodes: dict[str, dict[str, Any]] = {}
        edges: list[dict[str, str]] = []
        seen: set[tuple[str, str]] = set()

        def add_node(node_id: str, label: str, kind: str) -> None:
            nodes.setdefault(node_id, {"id": node_id, "label": label, "kind": kind})

        def add_edge(a: str, b: str) -> None:
            pair = tuple(sorted((a, b)))
            if a != b and pair not in seen:
                seen.add(pair)  # type: ignore[arg-type]
                edges.append({"source": a, "target": b})

        add_node("mbrio", "Mbrio", "core")
        facts = self.list_facts()
        for fact in facts:
            fid = f"fact:{fact['key']}"
            add_node(fid, fact["key"], "fact")
            add_edge("mbrio", fid)
            for tag in fact["tags"]:
                tid = f"tag:{tag}"
                add_node(tid, f"#{tag}", "tag")
                add_edge(fid, tid)
        stop = {"the", "and", "with", "for", "my", "is", "less"}
        word_owner: dict[str, str] = {}
        for fact in facts:
            fid = f"fact:{fact['key']}"
            words = {w for w in re.split(r"\W+", fact["value"].lower())
                     if len(w) > 3 and w not in stop}
            for word in words:
                if word in word_owner:
                    add_edge(fid, word_owner[word])
                else:
                    word_owner[word] = fid
        return {"nodes": list(nodes.values()), "edges": edges}

    def stats(self) -> dict[str, Any]:
        tags = {t for meta in self.fact_meta.values() for t in meta.get("tags", [])}
        return {
            "facts": len(self.facts),
            "tags": len(tags),
            "todos_open": sum(1 for t in self.todos if not t["done"]),
            "todos_done": sum(1 for t in self.todos if t["done"]),
            "history": len(self.history),
            "schema": SCHEMA_VERSION,
            "path": str(self.path),
        }

    # -- demo seed / portability ---------------------------------------
    def seed_demo(self, force: bool = False) -> bool:
        """Load demo data. Refuses a non-empty memory unless ``force``."""
        with self._lock:
            if (self.facts or self.todos) and not force:
                return False
            for key, (value, tags) in DEMO_FACTS.items():
                self.remember(key, value, tags=tags)
            for title, priority in DEMO_TODOS:
                if title not in [t["title"] for t in self.todos]:
                    self.add_todo(title, priority)
            return True

    def export_dict(self) -> dict[str, Any]:
        return {"schema": SCHEMA_VERSION, "facts": self.facts,
                "fact_meta": self.fact_meta, "todos": self.todos}

    def import_dict(self, data: dict[str, Any], merge: bool = True) -> dict[str, int]:
        if not isinstance(data, dict):
            raise ValueError("import data must be a JSON object")
        imported = {"facts": 0, "todos": 0}
        with self._lock:
            if not merge:
                self.facts, self.fact_meta, self.todos = {}, {}, []
            facts = data.get("facts") or {}
            meta = data.get("fact_meta") or {}
            if isinstance(facts, dict):
                for key, value in facts.items():
                    if isinstance(value, dict):
                        value = value.get("value", "")
                    tags = (meta.get(key) or {}).get("tags") if isinstance(meta, dict) else None
                    self.remember(str(key), str(value), tags=tags)
                    imported["facts"] += 1
            todos = data.get("todos") or []
            if isinstance(todos, list):
                existing = {t["title"].lower() for t in self.todos}
                for item in todos:
                    todo = self._normalise_todo(item)
                    if todo["title"] and todo["title"].lower() not in existing:
                        self.todos.append(todo)
                        imported["todos"] += 1
                self.save()
        return imported


def try_openai_reply(prompt: str, personality: dict[str, Any],
                     timeout: float = 20.0) -> Optional[str]:
    """Optional OpenAI reply; None (caller falls back) on any issue.

    Only runs when ``OPENAI_API_KEY`` is set. Local memory is never
    included in the request.
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    system = (
        f"You are {personality.get('name', 'Mbrio')}, a local assistant. "
        f"Tone: {personality.get('tone', 'friendly and concise')}. "
        + " ".join(str(r) for r in personality.get("rules", []))
    )
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    }).encode("utf-8")
    request = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        text = data["choices"][0]["message"]["content"].strip()
        return text or None
    except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, TypeError):
        return None


HELP_TEXT = """Here's what I can do locally:
- remember <thing> is <value> [#tag ...]   e.g. remember my city is Chennai #home
- what is <thing>? / recall <thing>
- forget <thing>
- list memories / search <words>
- add todo [!high|!low] <task>  /  todo list  /  done <n>  /  clear todos
- calculate 12 * (3 + 4)  /  flip a coin  /  roll a dice
- what time is it?  /  what's the date?
- stats / who are you? / help / exit"""

_CALC_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def safe_calculate(expression: str) -> Optional[float]:
    """Evaluate basic arithmetic via AST — never eval()."""
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        return None

    def walk(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _CALC_OPS:
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 64:
                raise ValueError("exponent too large")
            return _CALC_OPS[type(node.op)](left, right)  # type: ignore[operator]
        if isinstance(node, ast.UnaryOp) and type(node.op) in _CALC_OPS:
            return _CALC_OPS[type(node.op)](walk(node.operand))  # type: ignore[operator]
        raise ValueError("unsupported expression")

    try:
        return walk(tree)
    except (ValueError, ZeroDivisionError, OverflowError):
        return None


@dataclass
class Assistant:
    memory: Memory = field(default_factory=Memory)
    personality: dict[str, Any] = field(default_factory=load_personality)
    use_openai: bool = True  # still a no-op without OPENAI_API_KEY
    record_history: bool = True

    @property
    def name(self) -> str:
        return str(self.personality.get("name") or "Mbrio")

    @property
    def api_enabled(self) -> bool:
        return bool(self.use_openai and os.environ.get("OPENAI_API_KEY"))

    def reply(self, text: str, now: Optional[datetime] = None) -> str:
        raw = (text or "").strip()
        answer = self._reply(raw, now or datetime.now())
        if self.record_history and raw:
            self.memory.add_history("user", raw)
            self.memory.add_history("assistant", answer)
        return answer

    def _reply(self, raw: str, now: datetime) -> str:
        if not raw:
            return "Say something, or type 'help'."
        lower = raw.lower().strip(" .!")

        if lower in {"help", "commands", "what can you do", "what can you do?"}:
            return HELP_TEXT
        if re.fullmatch(r"(hi|hello|hey|hola|namaste|good (morning|afternoon|evening))", lower):
            return str(self.personality.get("greeting") or f"Hey! I'm {self.name}.")
        if lower in {"who are you", "your name", "what is your name", "what's your name"}:
            return (f"I'm {self.name}, a privacy-first local assistant. "
                    f"Tone: {self.personality.get('tone', 'friendly')}.")
        if lower in {"thanks", "thank you", "thx"}:
            return "Anytime."
        if lower in {"bye", "goodbye", "exit", "quit"}:
            return "Bye! Your memory stays saved locally."
        if lower in {"stats", "status", "memory stats"}:
            s = self.memory.stats()
            mode = "OpenAI fallback on" if self.api_enabled else "fully local"
            return (f"{s['facts']} memories · {s['tags']} tags · "
                    f"{s['todos_open']} open todos ({s['todos_done']} done) · {mode}.")
        if lower in {"flip a coin", "coin flip", "toss a coin"}:
            return f"It's {random.choice(['heads', 'tails'])}."
        if lower in {"roll a dice", "roll dice", "roll a die"}:
            return f"You rolled a {random.randint(1, 6)}."
        if "time" in lower and re.search(r"\b(time|clock)\b", lower):
            return f"It's {now.strftime('%I:%M %p').lstrip('0')}."
        if re.search(r"\b(date|day is it|today)\b", lower):
            return f"Today is {now.strftime('%A, %d %B %Y')}."

        m = re.match(r"(?:calculate|calc|compute)\s+(.+)$", raw, re.IGNORECASE)
        if m:
            expr = m.group(1).strip().rstrip("?")
            result = safe_calculate(expr)
            if result is None:
                return "I can only do basic arithmetic, like: calculate 12 * (3 + 4)"
            pretty = int(result) if float(result).is_integer() else round(result, 6)
            return f"{expr} = {pretty}"

        m = re.match(r"remember(?: that)? (.+?) is (.+)$", raw, re.IGNORECASE)
        if m:
            key = m.group(1).strip()
            value = m.group(2).strip().rstrip(".")
            tags = re.findall(r"#([\w-]+)", value)
            if tags:
                value = re.sub(r"\s*#[\w-]+", "", value).strip()
            self.memory.remember(key, value, tags=tags or None)
            suffix = f" (tagged {', '.join('#' + t for t in tags)})" if tags else ""
            return f"Got it — I'll remember {key} is {value}.{suffix}"

        m = re.match(r"forget (.+)$", raw, re.IGNORECASE)
        if m:
            key = m.group(1).strip()
            return (f"Forgot {key}." if self.memory.forget(key)
                    else f"I don't have anything saved for {key}.")

        if lower in {"list memories", "show memories", "memories",
                     "list facts", "what do you remember"}:
            facts = self.memory.list_facts()
            if not facts:
                return "Nothing saved yet. Try: remember my city is Chennai"
            lines = []
            for fact in facts:
                tags = " " + " ".join("#" + t for t in fact["tags"]) if fact["tags"] else ""
                lines.append(f"- {fact['key']} is {fact['value']}{tags}")
            return "Here's what I remember:\n" + "\n".join(lines)

        m = re.match(r"(?:search|find)(?: memory| memories)?(?: for)? (.+)$",
                     raw, re.IGNORECASE)
        if m:
            query = m.group(1).strip().rstrip("?")
            hits = self.memory.search(query)
            if not hits:
                return f"No memories match '{query}'."
            lines = [
                f"- {h['key']} is {h['value']}" if h["type"] == "fact"
                else f"- todo: {h['title']}"
                for h in hits[:8]
            ]
            return f"Matches for '{query}':\n" + "\n".join(lines)

        # todos
        m = re.match(r"(?:add todo|todo add|remind me to)[: ]+(.+)$", raw, re.IGNORECASE)
        if m:
            item = m.group(1).strip().rstrip(".")
            priority = "normal"
            pm = re.match(r"!(high|low|normal)\s+(.+)$", item, re.IGNORECASE)
            if pm:
                priority, item = pm.group(1).lower(), pm.group(2).strip()
            self.memory.add_todo(item, priority)
            suffix = f" [{priority}]" if priority != "normal" else ""
            return f"Added to your todos: {item}{suffix}"
        if lower in {"todo list", "list todos", "todos", "show todos", "my todos"}:
            items = self.memory.list_todo_items(include_done=False)
            if not items:
                return "Your todo list is empty."
            return "Your todos:\n" + "\n".join(
                f"{i}. {t['title']}"
                + (f" [{t['priority']}]" if t["priority"] != "normal" else "")
                for i, t in enumerate(items, 1)
            )
        m = re.match(r"(?:done|complete|finish)(?: todo)?\s+(.+)$", raw, re.IGNORECASE)
        if m:
            todo = self.memory.complete_todo(m.group(1).strip())
            return f"Done: {todo['title']} ✓" if todo else "I couldn't find that todo."
        m = re.match(r"(?:remove|delete) todo\s+(.+)$", raw, re.IGNORECASE)
        if m:
            todo = self.memory.remove_todo(m.group(1).strip())
            return f"Removed: {todo['title']}" if todo else "I couldn't find that todo."
        if lower in {"clear todos", "clear todo list"}:
            self.memory.clear_todos()
            return "Cleared your todos."
        if lower in {"clear done todos", "clear completed todos"}:
            count = self.memory.clear_todos(done_only=True)
            return f"Cleared {count} completed todo{'s' if count != 1 else ''}."

        m = re.match(r"(?:what(?:'s| is)|recall|do you remember) (.+?)\??$",
                     raw, re.IGNORECASE)
        if m:
            key = m.group(1).strip()
            value = self.memory.recall(key)
            if value is not None:
                return f"{key} is {value}."
            if lower.startswith(("recall", "do you remember")):
                return (f"I don't have anything saved for {key} yet. "
                        f"Try: remember {key} is ...")

        if self.use_openai:
            api_reply = try_openai_reply(raw, self.personality)
            if api_reply:
                return api_reply

        return (
            "I don't have a local rule for that yet. Type 'help' to see what I can do, "
            "or set OPENAI_API_KEY to enable optional API replies."
        )
