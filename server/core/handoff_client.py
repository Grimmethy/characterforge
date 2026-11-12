"""Send a linked picture (or an empty library slot) to PromptForge as a hand-off (PromptForge: server/core/handoff.py, POST /api/handoff).

The browser never calls PromptForge itself (no cross-origin call): this server posts the hand-off and the browser then navigates to PromptForge.
  image hand-off: the picture's bytes plus its prompt (provenance.prompt, else the PromptForge gallery meta of the picture it came from, else the entry's
                  keywords), model, seed, style and negative from the provenance, and the saved spec when the gallery meta still has it;
  slot hand-off:  {kind: 'slot', slot: {forge, slug, role, have: [the tags already in that role]}}; PromptForge builds the prompt from the entry and the
                  role's variations, so the keywords always match the role.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import images

PF_URL = images.PF_URL
FORGE = "characterforge"


class SendError(RuntimeError):
    """PromptForge could not take the hand-off (not running, refused it)."""


def pf_port():
    return urllib.parse.urlparse(PF_URL).port or 80


def _post_multipart(url, payload, image=None, ext=".png", timeout=30):
    b = uuid.uuid4().hex
    body = ('--%s\r\nContent-Disposition: form-data; name="payload"\r\n\r\n%s\r\n' % (b, json.dumps(payload))).encode()
    if image is not None:
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(ext, "image/png")
        body += ('--%s\r\nContent-Disposition: form-data; name="image"; filename="handoff%s"\r\nContent-Type: %s\r\n\r\n' % (b, ext, mime)).encode() + image + b"\r\n"
    body += ("--%s--\r\n" % b).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "multipart/form-data; boundary=" + b})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _get_json(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def image_payload(rec, entry, slug, fetch=None):
    """The hand-off payload for one linked record. fetch(url) -> dict reads PromptForge's gallery meta (injected for tests)."""
    prov = rec.get("provenance") or {}
    src = rec.get("source") or {}
    meta = {}
    if isinstance(src.get("file"), str) and src["file"] and src.get("forge") in ("promptforge", "PromptForge", ""):
        try:
            meta = (fetch or _get_json)("%s/api/gallery-meta/%s" % (PF_URL, urllib.parse.quote(src["file"])))
        except (urllib.error.URLError, OSError, ValueError):
            meta = {}
    used = (meta.get("prompt_used") or {}) if isinstance(meta, dict) else {}
    prompt = prov.get("prompt") if isinstance(prov.get("prompt"), str) and prov["prompt"].strip() else (used.get("positive") or (entry or {}).get("keywords") or "")
    payload = {"kind": "image", "prompt": prompt, "source": {"forge": FORGE, "slug": slug, "role": rec.get("role"), "tag": rec.get("tag", ""), "file": rec.get("file")}}
    for k, v in (("model", prov.get("model") or meta.get("model")), ("style", prov.get("style")), ("negative", used.get("negative"))):
        if isinstance(v, str) and v:
            payload[k] = v
    seed = prov.get("seed", meta.get("seed") if isinstance(meta, dict) else None)
    if isinstance(seed, (int, float)) and not isinstance(seed, bool):
        payload["seed"] = seed
    if isinstance(meta, dict) and isinstance(meta.get("spec"), dict) and meta["spec"]:
        payload["spec"] = meta["spec"]
    return payload


def slot_payload(slug, role, records):
    return {"kind": "slot", "slot": {"forge": FORGE, "slug": slug, "role": role, "have": [r.get("tag") for r in records if r.get("role") == role and r.get("tag")]}}


def send(payload, image=None, ext=".png", post=None):
    """Post to PromptForge; returns {id, url, pf_port}. SendError when PromptForge is down or refuses."""
    try:
        out = (post or _post_multipart)(PF_URL + "/api/handoff", payload, image, ext)
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error") or e.reason
        except (ValueError, OSError):
            msg = e.reason
        raise SendError("PromptForge refused the hand-off: %s" % msg)
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise SendError("PromptForge is not reachable at %s (%s)" % (PF_URL, getattr(e, "reason", e)))
    if not isinstance(out, dict) or not out.get("id"):
        raise SendError("PromptForge answered without a hand-off id")
    return {"id": out["id"], "url": out.get("url") or "/?handoff=" + out["id"], "pf_port": pf_port()}
