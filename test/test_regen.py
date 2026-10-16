import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "server"))
os.environ["CHARACTERFORGE_JOBS_DIR"] = tempfile.mkdtemp(prefix="cf-regen-")

import app as cf  # noqa: E402
from core import regen  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32


class RegenTest(unittest.TestCase):
    def setUp(self):
        self.c = cf.app.test_client()

    def test_rejects_a_non_image_and_a_huge_one(self):
        self.assertEqual(self.c.post("/api/regen", data=b"not an image").status_code, 400)
        with self.assertRaises(ValueError):
            regen.submit(PNG + b"\0" * regen.MAX_IMAGE)

    def test_submit_files_a_request_with_the_picture_and_a_roster(self):
        r = self.c.post("/api/regen?hint=keep+the+pot&name=Pig", data=PNG)
        self.assertEqual(r.status_code, 200)
        rid = r.get_json()["id"]
        req = json.load(open(os.path.join(regen._dir("requests"), rid + ".json")))
        self.assertEqual((req["hint"], req["name"]), ("keep the pot", "Pig"))
        self.assertTrue(req["image"].endswith(".png") and os.path.isfile(req["image"]))
        self.assertIsInstance(req["roster"], list)
        self.assertTrue(all(c["kind"] != "archetype" for c in cf.store.list_all() if c["slug"] in {x["slug"] for x in req["roster"]}))
        self.assertEqual(self.c.get("/api/regen/" + rid).get_json()["status"], "describing")

    def test_status_follows_the_two_steps(self):
        rid = self.c.post("/api/regen", data=PNG).get_json()["id"]
        os.makedirs(regen._dir("describe"), exist_ok=True)
        json.dump({"status": "done", "description": "a pig"}, open(os.path.join(regen._dir("describe"), rid + ".json"), "w"))
        st = self.c.get("/api/regen/" + rid).get_json()
        self.assertEqual((st["status"], st["description"]), ("writing", "a pig"))
        os.makedirs(regen._dir("results"), exist_ok=True)
        json.dump({"id": rid, "status": "done", "proposal": {"prompt": "p, q"}}, open(os.path.join(regen._dir("results"), rid + ".json"), "w"))
        self.assertEqual(self.c.get("/api/regen/" + rid).get_json()["status"], "done")
        self.assertEqual(self.c.get("/api/regen/nope").status_code, 404)
        self.assertEqual(self.c.get("/api/regen/a.b").status_code, 404)


if __name__ == "__main__":
    unittest.main()
