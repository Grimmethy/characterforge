"""Neutral reference image tests, against a fake PromptForge (python3 -m unittest discover -s test -p 'test_*.py')."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

TMP = tempfile.mkdtemp(prefix="cf-img-")
os.environ.setdefault("CHARACTERFORGE_DIR", os.path.join(TMP, "chars"))  # only if no other test module claimed the store first
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from core import images, store  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"fake"
SEEN = []


class FakePF(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        SEEN.append(json.loads(self.rfile.read(n) or b"{}"))
        self._send({"job_id": "j1"})

    def do_GET(self):
        if self.path == "/api/job/j1":
            self._send({"status": "done", "images": ["2026-10/x_0.png"], "seed": 7, "prompt_used": {"positive": "the prompt"}})
        elif self.path == "/api/image/2026-10/x_0.png":
            self._send(PNG, "image/png")
        else:
            self.send_error(404)


SRV = HTTPServer(("127.0.0.1", 0), FakePF)
threading.Thread(target=SRV.serve_forever, daemon=True).start()
images.PF_URL = "http://127.0.0.1:%d" % SRV.server_port
images.IMAGES_DIR = os.path.join(TMP, "images")

FIXTURES = ({"name": "Img Goat", "keywords": "anthro, goat"},
            {"name": "Img Arch", "kind": "archetype", "keywords": "ragged tunic"},
            {"name": "Img Empty", "keywords": ""})


def wait(jid):
    for _ in range(100):
        j = images.job(jid)
        if j["status"] != "running":
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


class Images(unittest.TestCase):
    @classmethod
    def setUpClass(cls):  # the store is shared with the other test modules: add and remove our own rows
        for c in FIXTURES:
            store.save(c)

    @classmethod
    def tearDownClass(cls):
        for c in FIXTURES:
            store.delete(store.slugify(c["name"]))

    def test_upload_info_and_delete(self):
        self.assertIsNone(images.path("Img_Goat"))
        self.assertEqual(store.search("img goat")[0]["image"], 0)
        images.save_bytes("Img_Goat", PNG, ".png")
        self.assertTrue(images.path("Img_Goat").endswith("neutral.png"))
        self.assertGreater(store.search("img goat")[0]["image"], 0)
        self.assertEqual([r["name"] for r in store.search("img", image="with")], ["Img Goat"])
        self.assertNotIn("Img Goat", [r["name"] for r in store.search("img", image="without")])
        images.save_bytes("Img_Goat", PNG, ".jpg")  # replacing swaps the extension, never leaves two files
        self.assertTrue(images.path("Img_Goat").endswith("neutral.jpg"))
        self.assertTrue(images.delete("Img_Goat"))
        self.assertIsNone(images.path("Img_Goat"))
        self.assertFalse(images.delete("Img_Goat"))

    def test_upload_normalizes_uppercase_extension_and_returns_info(self):
        self.assertIsNone(images.path("Img_Goat"))
        try:
            result = images.save_bytes("Img_Goat", PNG, ".PNG")  # must not raise
            self.assertTrue(images.path("Img_Goat").endswith("neutral.png"))
            self.assertEqual(result, images.info("Img_Goat"))
        finally:
            images.delete("Img_Goat")

    def test_upload_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            images.save_bytes("Img_Goat", PNG, ".gif")
        with self.assertRaises(ValueError):
            images.save_bytes("Img_Goat", b"", ".png")
        with self.assertRaises(ValueError):
            images.save_bytes("Nobody", PNG, ".png")

    def test_upload_rejects_unsupported_extension_and_writes_nothing(self):
        self.assertIsNone(images.path("Img_Goat"))
        try:
            for ext in (".bmp", ".txt"):
                with self.subTest(ext=ext):
                    with self.assertRaises(ValueError):
                        images.save_bytes("Img_Goat", PNG, ext)
                    self.assertIsNone(images.path("Img_Goat"))
                    d = os.path.join(images.IMAGES_DIR, "Img_Goat")
                    leftovers = [f for f in os.listdir(d) if f.startswith("neutral.")] if os.path.isdir(d) else []
                    self.assertEqual(leftovers, [])
        finally:
            images.delete("Img_Goat")

    def test_generate_files_a_promptforge_job_and_stores_the_result(self):
        SEEN.clear()
        j = wait(images.generate("Img_Goat", seed=7))
        self.assertEqual(j["status"], "done", j)
        spec = SEEN[0]
        self.assertEqual(spec["characters"][0]["name"], "Img_Goat")
        self.assertEqual(spec["style"], "watercolor")
        self.assertEqual(spec["seed"], 7)
        self.assertEqual(open(images.path("Img_Goat"), "rb").read(), PNG)
        meta = images.info("Img_Goat")
        self.assertEqual((meta["source"], meta["prompt"]), ("promptforge", "the prompt"))
        images.delete("Img_Goat")

    def test_run_does_not_error_and_saves_render_profile_and_licence_note(self):
        # regression: _run must call spec_for(slug, seed) and read the flat spec, not unpack a (spec, profile_meta) pair
        SEEN.clear()
        j = wait(images.generate("Img_Goat", seed=3))
        self.assertNotEqual(j["status"], "error", j)
        self.assertEqual(j["status"], "done", j)
        meta = images.info("Img_Goat")
        self.assertIn("render_profile", meta)
        self.assertIn("licence_note", meta)
        self.assertTrue(meta["render_profile"])
        self.assertIsInstance(meta["licence_note"], str)
        images.delete("Img_Goat")

    def test_default_outfit_is_applied_and_the_negative_blocks_nudity_and_blood(self):
        store.save({"name": "Img Dressed", "keywords": "1girl, goblin", "default_outfit": ["female", "fantasy", "scavenger", "rags"]})
        try:
            spec = images.spec_for("Img_Dressed")
            self.assertEqual(spec["characters"][0]["outfit"], {"gender": "female", "genre": "fantasy", "subgenre": "scavenger", "key": "rags"})
            self.assertEqual(images.spec_for("Img_Goat")["characters"][0]["outfit"], {})  # none set: leave it to the keywords
            for word in ("nude", "naked", "nsfw", "blood"):
                self.assertIn(word, spec["negative"])
        finally:
            store.delete("Img_Dressed")

    def test_per_character_neutral_hints_reach_the_spec(self):
        store.save({"name": "Img Hinted", "keywords": "goblin", "neutral_text": "heavy layered rags", "neutral_negative": "bare midriff"})
        try:
            spec = images.spec_for("Img_Hinted")
            self.assertEqual(spec["characters"][0]["text"], "heavy layered rags")
            self.assertTrue(spec["negative"].endswith(", bare midriff"))
            self.assertEqual(images.spec_for("Img_Goat")["characters"][0]["text"], "")
        finally:
            store.delete("Img_Hinted")

    def test_archetypes_and_keywordless_characters_do_not_render(self):
        for slug in ("Img_Arch", "Img_Empty"):
            with self.assertRaises(ValueError):
                images.generate(slug)

    def test_promptforge_down_reports_an_error_not_a_crash(self):
        old = images.PF_URL
        images.PF_URL = "http://127.0.0.1:1"
        try:
            j = wait(images.generate("Img_Goat"))
            self.assertEqual(j["status"], "error")
            self.assertTrue(j["error"])
        finally:
            images.PF_URL = old

    def test_generate_missing_skips_characters_that_already_have_one(self):
        images.save_bytes("Img_Goat", PNG, ".png")
        _, queued = images.generate_missing()
        self.assertNotIn("Img_Goat", queued)
        self.assertNotIn("Img_Arch", queued)
        images.delete("Img_Goat")


if __name__ == "__main__":
    unittest.main()
