"""Tests for Mbrio. Run: python3 -m unittest discover -s tests -v"""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mbrio.core import Assistant, Memory, load_personality  # noqa: E402


class MbrioTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.memory_path = Path(self.tmp.name) / "memory.json"
        # Ensure no real API key leaks into tests.
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("OPENAI_API_KEY", None)

    def make_assistant(self, personality=None):
        return Assistant(memory=Memory(self.memory_path), personality=personality or load_personality())


class TestMemory(MbrioTestCase):
    def test_remember_and_recall_persist(self):
        memory = Memory(self.memory_path)
        memory.remember("my city", "Chennai")
        self.assertEqual(memory.recall("my city"), "Chennai")
        # Reload from disk: fact survives.
        self.assertEqual(Memory(self.memory_path).recall("My City"), "Chennai")
        data = json.loads(self.memory_path.read_text(encoding="utf-8"))
        self.assertEqual(data["facts"]["my city"], "Chennai")

    def test_recall_missing_and_forget(self):
        memory = Memory(self.memory_path)
        self.assertIsNone(memory.recall("nothing"))
        memory.remember("favourite food", "biryani")
        self.assertTrue(memory.forget("favourite food"))
        self.assertFalse(memory.forget("favourite food"))
        self.assertIsNone(Memory(self.memory_path).recall("favourite food"))

    def test_todos_persist(self):
        memory = Memory(self.memory_path)
        memory.add_todo("buy milk")
        memory.add_todo("call a friend")
        self.assertEqual(Memory(self.memory_path).list_todos(), ["buy milk", "call a friend"])
        memory.clear_todos()
        self.assertEqual(Memory(self.memory_path).list_todos(), [])

    def test_corrupt_memory_file_is_tolerated(self):
        self.memory_path.write_text("not json {", encoding="utf-8")
        memory = Memory(self.memory_path)
        self.assertEqual(memory.facts, {})
        memory.remember("a", "b")  # saving still works
        self.assertEqual(Memory(self.memory_path).recall("a"), "b")


class TestRules(MbrioTestCase):
    def test_greeting_and_help(self):
        assistant = self.make_assistant()
        self.assertIn("Mbrio", assistant.reply("hello"))
        self.assertIn("remember", assistant.reply("help"))

    def test_time_and_date(self):
        assistant = self.make_assistant()
        now = datetime(2026, 12, 22, 14, 5)
        self.assertIn("2:05 PM", assistant.reply("what time is it?", now=now))
        self.assertIn("22 December 2026", assistant.reply("what's the date?", now=now))

    def test_remember_recall_via_chat(self):
        assistant = self.make_assistant()
        self.assertIn("Chennai", assistant.reply("remember my city is Chennai"))
        self.assertEqual(assistant.reply("what is my city?"), "my city is Chennai.")
        self.assertIn("don't have", assistant.reply("recall my planet"))
        # Persisted for a fresh assistant on the same file.
        self.assertEqual(self.make_assistant().reply("what is my city?"), "my city is Chennai.")

    def test_todo_via_chat(self):
        assistant = self.make_assistant()
        self.assertIn("empty", assistant.reply("todo list"))
        assistant.reply("add todo finish the README")
        assistant.reply("remind me to water the plants")
        listing = assistant.reply("todo list")
        self.assertIn("1. finish the README", listing)
        self.assertIn("2. water the plants", listing)
        assistant.reply("clear todos")
        self.assertIn("empty", assistant.reply("todos"))

    def test_unknown_falls_back_without_api_key(self):
        assistant = self.make_assistant()
        reply = assistant.reply("explain quantum tunnelling in detail")
        self.assertIn("help", reply)


class TestPersonality(MbrioTestCase):
    def test_default_personality(self):
        personality = load_personality()
        self.assertEqual(personality["name"], "Mbrio")
        self.assertTrue(personality["rules"])

    def test_custom_personality_file(self):
        path = Path(self.tmp.name) / "personality.json"
        path.write_text(json.dumps({"name": "Buddy", "tone": "casual", "greeting": "Yo!"}), encoding="utf-8")
        personality = load_personality(path)
        self.assertEqual(personality["name"], "Buddy")
        self.assertEqual(personality["greeting"], "Yo!")
        self.assertTrue(personality["rules"])  # defaults kept for missing keys
        assistant = self.make_assistant(personality)
        self.assertEqual(assistant.reply("hi"), "Yo!")
        self.assertIn("Buddy", assistant.reply("who are you"))

    def test_missing_or_invalid_personality_falls_back(self):
        self.assertEqual(load_personality(Path(self.tmp.name) / "nope.json")["name"], "Mbrio")
        bad = Path(self.tmp.name) / "bad.json"
        bad.write_text("{oops", encoding="utf-8")
        self.assertEqual(load_personality(bad)["name"], "Mbrio")


if __name__ == "__main__":
    unittest.main()
