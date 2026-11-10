"""Per-project render profiles for neutral images (python3 -m unittest discover -s test -p 'test_*.py')."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

TMP = tempfile.mkdtemp(prefix="cf-prof-")
os.environ.setdefault("CHARACTERFORGE_DIR", os.path.join(TMP, "chars"))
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
            self._send({"status": "done", "images": ["2026-10/x_0.png"], "seed": 7, "prompt_used": {"positive": "p"}})
        elif self.path == "/api/image/2026-10/x_0.png":
            self._send(PNG, "image/png")
        else:
            self.send_error(404)


SRV = HTTPServer(("127.0.0.1", 0), FakePF)
threading.Thread(target=SRV.serve_forever, daemon=True).start()
PROFILE_DIR = os.path.join(TMP, "profiles")
os.makedirs(PROFILE_DIR)
FLAT = {"style": "flat vector", "setting": "plain white", "negative_prompt": "photo", "width": 512, "height": 512, "cfg": 5.5, "steps": 28,
        "sampler": "euler", "model": "novaFurry.safetensors", "licence_note": "sell ok per registry"}
with open(os.path.join(PROFILE_DIR, "demo-proj.json"), "w") as fh:
    json.dump(FLAT, fh)
with open(os.path.join(PROFILE_DIR, "other.json"), "w") as fh:
    json.dump({"style": "oil paint", "negative": "blurry"}, fh)
with open(os.path.join(PROFILE_DIR, "broken.json"), "w") as fh:
    fh.write("{nope")
PF = "http://127.0.0.1:%d" % SRV.server_port

CHARS = ({"name": "Prof Plain", "keywords": "goblin"},
         {"name": "Prof Proj", "keywords": "goblin", "project": "demo-proj"},
         {"name": "Prof Explicit", "keywords": "goblin", "project": "demo-proj", "render_profile": "other"},
         {"name": "Prof Bad", "keywords": "goblin", "render_profile": "nonesuch"},
         {"name": "Prof Trav", "keywords": "goblin", "render_profile": "../neutral"})


def wait(jid):
    for _ in range(100):
        j = images.job(jid)
        if j["status"] != "running":
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


class RenderProfiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):  # module globals are shared with other test modules: patch for this class only
        cls.saved = (images.PF_URL, images.IMAGES_DIR, images.PROFILES_DIR)
        images.PF_URL, images.IMAGES_DIR, images.PROFILES_DIR = PF, os.path.join(TMP, "images"), PROFILE_DIR
        for c in CHARS:
            store.save(c)

    @classmethod
    def tearDownClass(cls):
        images.PF_URL, images.IMAGES_DIR, images.PROFILES_DIR = cls.saved
        for c in CHARS:
            store.delete(store.slugify(c["name"]))

    def test_no_profile_falls_back_to_neutral_unchanged(self):
        self.assertEqual(images.profile_name(store.get("Prof_Plain")), "neutral")
        spec = images.spec_for("Prof_Plain")
        self.assertEqual(spec["style"], images.config()["style"])
        self.assertEqual(spec.get("model"), images.config().get("model") or spec.get("model"))

    def test_project_named_like_a_profile_selects_it_and_passes_steps_cfg_sampler(self):
        self.assertEqual(images.profile_name(store.get("Prof_Proj")), "demo-proj")
        spec = images.spec_for("Prof_Proj")
        self.assertEqual((spec["style"], spec["cfg"], spec["steps"], spec["sampler"], spec["model"]), ("flat vector", 5.5, 28, "euler", "novaFurry.safetensors"))
        self.assertEqual((spec["width"], spec["height"]), (512, 512))
        self.assertIn("photo", spec["negative"])      # negative_prompt is accepted as the negative

    def test_explicit_render_profile_beats_the_project(self):
        self.assertEqual(images.profile_name(store.get("Prof_Explicit")), "other")
        self.assertEqual(images.spec_for("Prof_Explicit")["style"], "oil paint")

    def test_unknown_or_traversing_explicit_profile_is_a_clear_error_before_any_job(self):
        for slug in ("Prof_Bad", "Prof_Trav"):
            with self.assertRaises(ValueError) as cm:
                images.generate(slug)
            self.assertIn("unknown render profile", str(cm.exception))

    def test_sidecar_records_profile_model_and_licence_note(self):
        SEEN.clear()
        j = wait(images.generate("Prof_Proj", seed=3))
        self.assertEqual(j["status"], "done", j)
        self.assertEqual(SEEN[0]["steps"], 28)
        meta = images.info("Prof_Proj")
        self.assertEqual((meta["render_profile"], meta["licence_note"], meta["steps"], meta["cfg"]), ("demo-proj", "sell ok per registry", 28, 5.5))
        images.delete("Prof_Proj")

    def test_list_names_and_summaries(self):
        self.assertEqual(images.profile_names(), ["neutral", "broken", "demo-proj", "other"])
        by = {p["name"]: p for p in images.profiles()}
        self.assertTrue(by["neutral"]["default"])
        self.assertFalse(by["demo-proj"]["default"])
        self.assertEqual(by["demo-proj"]["licence_note"], "sell ok per registry")
        self.assertNotIn("broken", by)                # an unreadable file is skipped from the summary, not a crash

    def test_unreadable_profile_is_a_value_error(self):
        with self.assertRaises(ValueError):
            images.load_profile("broken")

    def test_api_routes(self):
        import app as appmod
        c = appmod.app.test_client()
        r = c.get("/api/render-profiles").get_json()
        self.assertEqual(r["default"], "neutral")
        self.assertIn("demo-proj", [p["name"] for p in r["profiles"]])
        self.assertEqual(c.get("/api/characters/Prof_Proj").get_json()["render_profile_effective"], "demo-proj")
        self.assertIn("unknown", c.get("/api/characters/Prof_Bad").get_json()["render_profile_error"])
        self.assertEqual(c.post("/api/characters/Prof_Bad/image/generate", json={}).status_code, 400)


if __name__ == "__main__":
    unittest.main()


class ShippedProfiles(unittest.TestCase):
    """Every profile shipped under data/render-profiles loads on top of neutral and says which model licence applies."""

    def test_shipped_profiles_load_and_sgc_mascots_names_its_licence(self):
        shipped = os.path.join(os.path.dirname(__file__), "..", "data", "render-profiles")
        saved = images.PROFILES_DIR
        images.PROFILES_DIR = shipped
        try:
            for n in images.profile_names():
                self.assertTrue(images.load_profile(n)["style"], n)
            p = images.load_profile("sgc-mascots")
            self.assertEqual(p["model"], "novaFurryXL_ilV140.safetensors")
            self.assertIn("selling", p["licence_note"])
            self.assertEqual(images.profile_name({"project": "sgc-mascots"}), "sgc-mascots")
        finally:
            images.PROFILES_DIR = saved
