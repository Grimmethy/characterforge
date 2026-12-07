"""Neutral reference images: one picture per character showing what to expect.

A neutral reference is the character alone, standing, facing the viewer, flat expression, plain
background, rendered through PromptForge in the project's house look (`data/neutral.json`), so
the list and the editor can show every character at a glance. CharacterForge never runs a model
itself: `generate` files a normal PromptForge /api/generate request and copies the finished
still into `images/<slug>/neutral.png` (+ `neutral.json` with the prompt, seed and model).
Images can also be uploaded by hand. Archetypes are not renderable on their own (species-neutral),
so they show their variants' images instead.

  images/   git-ignored; override with CHARACTERFORGE_IMAGES_DIR
  PROMPTFORGE_URL   where PromptForge listens (default http://localhost:7430)
"""

import json
import os
import threading
import time
import urllib.request
import re
import uuid

from . import accounts, store

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IMAGES_DIR = os.environ.get("CHARACTERFORGE_IMAGES_DIR") or os.path.join(ROOT, "images")
PF_URL = (os.environ.get("PROMPTFORGE_URL") or "http://localhost:7430").rstrip("/")
CONFIG_PATH = os.path.join(ROOT, "data", "neutral.json")
PROFILES_DIR = os.environ.get("CHARACTERFORGE_PROFILES_DIR") or os.path.join(ROOT, "data", "render-profiles")
DEFAULT_PROFILE = "neutral"
PROFILE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
EXTS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
MAX_BYTES = 12 * 1024 * 1024

_jobs = {}
_lock = threading.Lock()


def config():
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def _profile_path(name):
    return CONFIG_PATH if name == DEFAULT_PROFILE else os.path.join(PROFILES_DIR, name + ".json")


def profile_names():
    """Every render profile name: the default neutral one plus each data/render-profiles/<name>.json."""
    try:
        files = sorted(f[:-5] for f in os.listdir(PROFILES_DIR) if f.endswith(".json") and PROFILE_NAME_RE.match(f[:-5]))
    except OSError:
        files = []
    return [DEFAULT_PROFILE] + [f for f in files if f != DEFAULT_PROFILE]


def _resolve_profile(c):
    """The render profile a character uses: its explicit `render_profile` (an unknown name raises ValueError), else the profile named like its
    `project` when such a file exists, else neutral (existing characters are unchanged)."""
    c = c or {}
    explicit = str(c.get("render_profile") or "").strip().lower()
    if explicit:
        if not PROFILE_NAME_RE.match(explicit) or explicit not in profile_names():
            raise ValueError("unknown render profile %r (known: %s)" % (explicit, ", ".join(profile_names())))
        return explicit
    project = str(c.get("project") or "").strip().lower()
    return project if project and project != DEFAULT_PROFILE and project in profile_names() else DEFAULT_PROFILE


# Backward-compatibility alias for code outside this module that still references profile_name.
profile_name = _resolve_profile


def load_profile(name):
    """A profile's settings: neutral.json's fields overlaid with the profile's own (so a profile may set only what differs). `negative_prompt` is
    accepted as an alias of `negative`. An unreadable profile file raises ValueError."""
    base = config()
    if name == DEFAULT_PROFILE:
        return base
    try:
        with open(_profile_path(name), encoding="utf-8") as fh:
            own = json.load(fh)
    except (OSError, ValueError):
        raise ValueError("render profile %r cannot be read" % name) from None
    if not isinstance(own, dict):
        raise ValueError("render profile %r must be a JSON object" % name)
    if "negative_prompt" in own and "negative" not in own:
        own["negative"] = own.pop("negative_prompt")
    return {**base, **own}


def profiles():
    """Summaries for GET /api/render-profiles: [{name, default, model, style, cfg, steps, licence_note}]."""
    out = []
    for n in profile_names():
        try:
            p = load_profile(n)
        except ValueError:
            continue
        out.append({"name": n, "default": n == DEFAULT_PROFILE, "model": p.get("model") or "", "style": p.get("style"), "cfg": p.get("cfg"),
                    "steps": p.get("steps"), "licence_note": p.get("licence_note") or ""})
    return out


def _resolve(slug):
    name = _resolve_profile(store.get(slug) or {})
    return name, load_profile(name)


def images_root():
    """The images folder of the current account (server/core/accounts.py); IMAGES_DIR for the owner."""
    return accounts.images_dir(IMAGES_DIR)


def _dir(slug):
    return os.path.join(images_root(), store.slugify(slug))


def path(slug):
    """Absolute path of the character's neutral image, or None."""
    d = _dir(slug)
    for ext in EXTS:
        p = os.path.join(d, "neutral" + ext)
        if os.path.isfile(p):
            return p
    return None


def mimetype(p):
    return EXTS.get(os.path.splitext(p)[1].lower(), "application/octet-stream")


def updated(slug):
    p = path(slug)
    return int(os.path.getmtime(p)) if p else 0


def info(slug):
    p = path(slug)
    if not p:
        return None
    meta = {}
    try:
        with open(os.path.join(_dir(slug), "neutral.json"), encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        pass
    return {"slug": store.slugify(slug), "updated": int(os.path.getmtime(p)), **meta}


def save_bytes(slug, data, ext=".png", meta=None):
    ext = ext.lower()
    if ext not in EXTS:
        raise ValueError("unsupported image type (png, jpg, webp)")
    if not data or len(data) > MAX_BYTES:
        raise ValueError("image is empty or larger than %d MB" % (MAX_BYTES // 1048576))
    if not store.get(slug):
        raise ValueError("unknown character")
    d = _dir(slug)
    os.makedirs(d, exist_ok=True)
    delete(slug)
    with open(os.path.join(d, "neutral" + ext), "wb") as fh:
        fh.write(data)
    with open(os.path.join(d, "neutral.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(meta or {"source": "upload"}, saved=int(time.time())), fh, indent=2)
    return info(slug)


def delete(slug):
    gone = False
    d = _dir(slug)
    for name in [("neutral" + e) for e in EXTS] + ["neutral.json"]:
        p = os.path.join(d, name)
        if os.path.isfile(p):
            os.remove(p)
            gone = True
    return gone


def renderable(slug):
    """Variants and plain characters render; archetypes (species-neutral), squads and groups do not.
    Squads are intentionally excluded: a squad is a composition of member characters, not a single
    renderable figure. Callers (generate, generate_missing) skip squads on purpose; the members render."""
    c = store.get(slug)
    return bool(c and c.get("kind") not in ("archetype", "squad", "group") and (c.get("keywords") or "").strip())


def _outfit(slug):
    """The character's default outfit as PromptForge's {gender, genre, subgenre, key} selection.
    Without it a character whose keywords describe only the body renders undressed."""
    d = (store.get(slug) or {}).get("default_outfit")
    if isinstance(d, list) and len(d) == 4:
        return dict(zip(("gender", "genre", "subgenre", "key"), d))
    return {}


def spec_for(slug, seed=None):
    name, cfg = _resolve(slug)
    c = store.get(slug) or {}
    spec = {"characters": [{"source": "preset", "name": slug, "expression": cfg.get("expression", "flat"),
                            "weight": 1, "outfit": _outfit(slug), "colors": {},
                            "text": (c.get("neutral_text") or "").strip()}],
            "theme": "none", "style": cfg["style"], "setting": cfg["setting"], "model": cfg.get("model"),
            "seed": int(seed if seed is not None else cfg.get("seed", 1)), "cfg": cfg.get("cfg", 4.5),
            "negative": ", ".join(x for x in (cfg.get("negative", ""), (c.get("neutral_negative") or "").strip()) if x), "width": cfg.get("width", 896), "height": cfg.get("height", 1152),
            "batch": 1,
            "render_profile": name,
            "licence_note": cfg.get("licence_note") or "",
            "steps": cfg.get("steps"),
            "cfg": cfg.get("cfg", 4.5)}
    for k in ("steps", "sampler"):                                    # PromptForge's own defaults apply when a profile does not set them
        if cfg.get(k):
            spec[k] = cfg[k]
    return spec


def _job_rejection_message(j: dict) -> str:
    default = "PromptForge did not accept the job"
    err = j.get("error")
    if err is None:
        return default
    if not isinstance(err, str):
        err = str(err)
    if not err.strip():
        return f"{default}: {repr(j)[:200]}"
    return err


def _post(p, body=None, timeout=60):
    req = urllib.request.Request(PF_URL + p, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _fetch(p, timeout=60):
    with urllib.request.urlopen(PF_URL + p, timeout=timeout) as r:
        return r.read()


def _run(jid, slug, seed):
    job = _jobs[jid]
    try:
        spec = spec_for(slug, seed)
        if not spec["model"]:
            spec.pop("model")
        j = _post("/api/generate", spec)
        pid = j.get("job_id") or j.get("id")
        if not pid:
            raise RuntimeError(_job_rejection_message(j))
        while True:
            s = json.loads(_fetch("/api/job/" + pid))
            if s.get("status") == "done":
                break
            if s.get("status") in ("error", "failed") or s.get("error"):
                raise RuntimeError(s.get("error") or "generation failed")
            time.sleep(3)
        name = (s.get("images") or [None])[0]
        if not name:
            raise RuntimeError("PromptForge returned no image")
        meta = {"source": "promptforge", "seed": s.get("seed", spec["seed"]), "style": spec["style"],
                "model": spec.get("model") or s.get("model"), "prompt": (s.get("prompt_used") or {}).get("positive"),
                "gallery_file": name, "render_profile": spec.get("render_profile"), "licence_note": spec.get("licence_note") or "",
                "steps": spec.get("steps"), "cfg": spec.get("cfg")}
        save_bytes(slug, _fetch("/api/image/" + name), os.path.splitext(name)[1] or ".png", meta)
        job.update(status="done", image=info(slug))
    except Exception as e:  # network, PromptForge down, ComfyUI down...
        job.update(status="error", error=str(e) if str(e) else e.__class__.__name__)


def generate(slug, seed=None):
    """Start a background neutral render; returns a job id for `job()`."""
    if not renderable(slug):
        raise ValueError("this character has no renderable keywords (archetypes render through their variants; squads and groups render through their members)")
    _resolve(slug)                                                  # an unknown explicit render profile is refused now, not inside the background job
    jid = uuid.uuid4().hex[:10]
    with _lock:
        _jobs[jid] = {"id": jid, "slug": store.slugify(slug), "status": "running", "started": int(time.time())}
    threading.Thread(target=_run, args=(jid, slug, seed), daemon=True).start()
    return jid


def generate_missing():
    """Queue every renderable character that has no image yet, one at a time (PromptForge claims
    the GPU per generation, so they must not overlap). Returns the slugs queued."""
    todo = [c["slug"] for c in store.list_all() if not c["sample"] and renderable(c["slug"]) and not path(c["slug"])]
    jid = uuid.uuid4().hex[:10]
    batch = {"id": jid, "status": "running", "queued": todo, "done": [], "failed": {}, "started": int(time.time())}
    with _lock:
        _jobs[jid] = batch

    def go():
        for slug in todo:
            sub = uuid.uuid4().hex[:10]
            _jobs[sub] = {"id": sub, "slug": slug, "status": "running"}
            _run(sub, slug, None)
            if _jobs[sub]["status"] == "done":
                batch["done"].append(slug)
            else:
                batch["failed"][slug] = _jobs[sub].get("error")
                if "refused" in (_jobs[sub].get("error") or "").lower():
                    break  # PromptForge itself is down: do not hammer it once per character
        batch["status"] = "done"

    threading.Thread(target=go, daemon=True).start()
    return jid, todo


def job(jid):
    return _jobs.get(jid)
