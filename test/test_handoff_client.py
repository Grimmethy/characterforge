"""Send a linked picture / an empty slot to PromptForge (server/core/handoff_client.py and the two send-to-promptforge routes).

Run: .venv/bin/python -B -m unittest test.test_handoff_client
A tiny fake PromptForge (real HTTP on a free port) receives the multipart hand-off, so the bytes that go over the wire are checked, not a mock.
"""
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.parse

TMP = tempfile.mkdtemp(prefix="cf-send-")
os.environ.setdefault("CHARACTERFORGE_DIR", os.path.join(TMP, "chars"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import handoff_client as H, images, linked_images as L, store  # noqa: E402

try:
    import app as appmod  # noqa: E402
except ImportError:
    appmod = None

PNG = b"\x89PNG\r\n\x1a\nsend-me"
SLUG = "Send_Goat"


class FakePF(http.server.BaseHTTPRequestHandler):
    got = []
    meta = {}
    status = 201

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n)
        FakePF.got.append((self.path, self.headers.get("Content-Type"), body))
        out = json.dumps({"id": "abc123def456", "url": "/?handoff=abc123def456"} if FakePF.status == 201 else {"error": "too big"}).encode()
        self.send_response(FakePF.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def do_GET(self):
        key = urllib.parse.unquote(self.path.split("/api/gallery-meta/", 1)[-1])
        if key in FakePF.meta:
            out = json.dumps(FakePF.meta[key]).encode()
            self.send_response(200)
        else:
            out = b"{}"
            self.send_response(404)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.HTTPServer(("127.0.0.1", 0), FakePF)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = "http://127.0.0.1:%d" % cls.srv.server_port
        cls._saved = (images.IMAGES_DIR, H.PF_URL)
        cls.dir = tempfile.mkdtemp(prefix="cf-send-img-")
        images.IMAGES_DIR = cls.dir
        H.PF_URL = cls.url
        store.save({"name": "Send Goat", "keywords": "anthro, goat, red scarf"})

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        images.IMAGES_DIR, H.PF_URL = cls._saved
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        FakePF.got, FakePF.meta, FakePF.status = [], {}, 201
        shutil.rmtree(os.path.join(self.dir, SLUG), ignore_errors=True)
        os.makedirs(os.path.join(self.dir, SLUG))


class Payloads(Base):
    def rec(self, **kw):
        base = {"id": "x", "role": "pose", "tag": "waving", "file": "pose-01.png", "provenance": {}, "source": {}}
        base.update(kw)
        return base

    def test_prompt_comes_from_provenance_first(self):
        p = H.image_payload(self.rec(provenance={"prompt": "goat waving", "model": "m.safetensors", "seed": 7, "style": "flat"}), {"keywords": "k"}, SLUG)
        self.assertEqual((p["kind"], p["prompt"], p["model"], p["seed"], p["style"]), ("image", "goat waving", "m.safetensors", 7, "flat"))
        self.assertEqual(p["source"], {"forge": "characterforge", "slug": SLUG, "role": "pose", "tag": "waving", "file": "pose-01.png"})

    def test_prompt_falls_back_to_the_gallery_meta_then_the_keywords(self):
        FakePF.meta["a b.png"] = {"prompt_used": {"positive": "from gallery", "negative": "ugly"}, "seed": 5, "spec": {"steps": 20}}
        r = self.rec(source={"forge": "promptforge", "file": "a b.png"})
        p = H.image_payload(r, {"keywords": "k"}, SLUG)
        self.assertEqual((p["prompt"], p["negative"], p["seed"], p["spec"]), ("from gallery", "ugly", 5, {"steps": 20}))
        p2 = H.image_payload(self.rec(), {"keywords": "anthro, goat"}, SLUG)
        self.assertEqual(p2["prompt"], "anthro, goat")
        self.assertNotIn("seed", p2)

    def test_dead_gallery_meta_does_not_break_the_payload(self):
        r = self.rec(source={"forge": "promptforge", "file": "gone.png"})
        self.assertEqual(H.image_payload(r, {"keywords": "k"}, SLUG)["prompt"], "k")

    def test_slot_payload_lists_the_tags_already_in_the_role(self):
        recs = [self.rec(tag="waving"), self.rec(tag="sitting"), self.rec(role="outfit", tag="cape")]
        self.assertEqual(H.slot_payload(SLUG, "pose", recs)["slot"], {"forge": "characterforge", "slug": SLUG, "role": "pose", "have": ["waving", "sitting"]})

    def test_send_posts_multipart_with_payload_and_image(self):
        out = H.send({"kind": "image", "prompt": "p"}, PNG, ".png")
        self.assertEqual(out["id"], "abc123def456")
        self.assertEqual(out["pf_port"], self.srv.server_port)
        path, ctype, body = FakePF.got[0]
        self.assertEqual(path, "/api/handoff")
        self.assertTrue(ctype.startswith("multipart/form-data; boundary="))
        self.assertIn(b'name="payload"', body)
        self.assertIn(PNG, body)
        self.assertIn(b'filename="handoff.png"', body)

    def test_send_without_image_has_no_image_part(self):
        H.send({"kind": "slot", "slot": {}})
        self.assertNotIn(b'name="image"', FakePF.got[0][2])

    def test_refusal_and_unreachable_raise_send_error(self):
        FakePF.status = 413
        with self.assertRaisesRegex(H.SendError, "refused.*too big"):
            H.send({"kind": "image"}, PNG)
        H.PF_URL = "http://127.0.0.1:1"
        try:
            with self.assertRaisesRegex(H.SendError, "not reachable"):
                H.send({"kind": "slot"})
        finally:
            H.PF_URL = self.url

    def test_answer_without_an_id_is_an_error(self):
        with self.assertRaisesRegex(H.SendError, "without a hand-off id"):
            H.send({"kind": "slot"}, post=lambda *a, **k: {"ok": True})


@unittest.skipIf(appmod is None, "Flask not installed")
class Routes(Base):
    def setUp(self):
        super().setUp()
        self.c = appmod.app.test_client()

    def test_image_route_sends_the_picture_bytes_and_prompt(self):
        r = L.add(SLUG, PNG, ".png", "pose", provenance={"prompt": "goat waving"}) if "provenance" in L.add.__code__.co_varnames else L.add(SLUG, PNG, ".png", "pose")
        res = self.c.post("/api/characters/%s/images/%s/send-to-promptforge" % (SLUG, r["id"]))
        self.assertEqual(res.status_code, 201, res.data)
        j = res.get_json()
        self.assertEqual((j["id"], j["pf_port"]), ("abc123def456", self.srv.server_port))
        body = FakePF.got[0][2]
        self.assertIn(PNG, body)
        self.assertRegex(body.decode("latin-1"), r'"kind": "image"')

    def test_slot_route_sends_a_slot_spec(self):
        L.add(SLUG, PNG, ".png", "pose", tag="waving")
        res = self.c.post("/api/characters/%s/slots/pose/send-to-promptforge" % SLUG)
        self.assertEqual(res.status_code, 201, res.data)
        sent = json.loads(re.search(rb'name="payload"\r\n\r\n(.*?)\r\n--', FakePF.got[0][2], re.S).group(1))
        self.assertEqual(sent["slot"]["role"], "pose")
        self.assertEqual(sent["slot"]["have"], ["waving"])

    def test_bad_inputs_are_4xx_and_send_nothing(self):
        self.assertEqual(self.c.post("/api/characters/%s/slots/nonsense/send-to-promptforge" % SLUG).status_code, 400)
        self.assertEqual(self.c.post("/api/characters/%s/images/nope/send-to-promptforge" % SLUG).status_code, 404)
        self.assertEqual(FakePF.got, [])

    def test_promptforge_down_is_a_502_with_a_message(self):
        H.PF_URL = "http://127.0.0.1:1"
        try:
            res = self.c.post("/api/characters/%s/slots/pose/send-to-promptforge" % SLUG)
        finally:
            H.PF_URL = self.url
        self.assertEqual(res.status_code, 502)
        self.assertIn("not reachable", res.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
