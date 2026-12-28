"""CharacterForge — Flask backend.

Authoring layer upstream of PromptForge: a structured design questionnaire plus a
local-model interview pass, producing a Characters/*.md canon note (with the
`## Keywords` block PromptForge reads), a narrative backstory and an optional D&D 5e
sheet. Model work runs through Agent Manager (see below). Binds 127.0.0.1; embedded as a dashboard iframe.

    GET  /api/questions                 the question set
    GET  /api/characters                samples + user characters. Optional: q, sort=name|updated|species|faction|role,
                                        order=asc|desc, tags=a,b, variants=1, image=with|without and a comma list for each of
                                        kind, species, faction, role, project, status, form
    GET  /api/facets                    {field: {value: count}} for the filters
    GET  /api/forms, PUT /api/forms/<id>   the bodies archetypes morph into (human, goat, pig...)
    GET  /api/characters/<slug>/image   the neutral reference image (404 if none); PUT raw bytes uploads one
                                        (Content-Type image/png|jpeg|webp), DELETE removes it
    GET|POST /api/characters/<slug>/images   linked images per entry: list {slug, images}; POST multipart (image, role, tag, note,
                                        verdict, provenance JSON, source JSON) -> 201 record; PATCH|DELETE /<id>, GET /<id>/file
    GET  /api/link-target               descriptor other forges use to link pictures here (forge, label, entries_path, images_path, roles, verdicts, rankable)
    PUT  /api/characters/<slug>/images/order   {role, ids} -> the role's pictures ranked best first (ids = exactly that role's current ids)
    POST /api/characters/<slug>/image/generate   {seed?} -> {job_id}: render one through PromptForge
    POST /api/images/generate-missing   -> {job_id, queued}: render every character without an image, one by one
    GET  /api/image-jobs/<id>           -> {status: running|done|error, image?, error?} (batches add done/failed lists)
    GET  /api/resolve?archetype=&form=&condition=   keywords for one archetype x form x ladder rung
    GET  /api/characters/<slug>
    POST /api/characters                save (samples fork into characters/)
    GET  /api/rulesets, /api/rulesets/<id>      the game rulesets (data/rulesets/*.json)
    GET|PUT /api/characters/<slug>/sheet        the entry's sheet {ruleset, data} plus derived values; PUT {ruleset, data} (user entries only)
    GET  /sheet/<slug>                  the printable letter-size sheet page
    POST /api/import                    {sources?: [promptforge, secondbrain]} fold existing characters in
                                        (idempotent, never modifies the sources)
    DELETE /api/characters/<slug>       user characters only
    POST /api/interview/section         {seed, section, answers} -> {job_id} | {job_id:null}
    POST /api/interview/text            {kind: keywords|backstory, name, answers} -> {job_id}
    GET  /api/interview/job/<id>        -> {status: pending|done|error, drafts|text, error}
    (both POSTs take an optional priority: "premium"; the default is low)
    POST /api/regen?hint=&name=         raw PNG/JPEG/WebP body (a sprite) -> {id}: Agent Manager describes it (vision model) and
                                        writes a redraw prompt + which character it is (writer model)
    GET  /api/regen/<id>                -> {status: describing|writing|done|error, description?, proposal?, error?}
    GET  /api/drafts                    auto-mode proposals (drafting|ready)
    GET  /api/drafts/<slug>
    POST /api/drafts/<slug>/accept|dismiss

Interview drafting is NOT done here: requests are filed for Agent Manager's
`character_interview` task source (see core/jobs.py, am/), so the pipeline runs the model.
"""

import json
import os
import sys
import logging
from html import escape

logger = logging.getLogger(__name__)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, Response, jsonify, request, send_file, send_from_directory  # noqa: E402

from core import accounts, archetypes, death, drafts, handoff_client, history, images, importer, jobs, linked_images, questions, regen, rulesets, sheet_page, store  # noqa: E402

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
app = Flask(__name__, static_folder=None)


# Account scoping (FF-1/1a, server/core/accounts.py): the X-Account-Id header picks the library for this request; no header = the owner, unchanged.
# Routes that start background jobs, send outward (PromptForge) or work on the owner's own drafts, imports and forms stay the owner's for now:
# another account gets 403 with the reason (who may generate is decided by the tier-caps item of this feature).
OWNER_ONLY_PREFIXES = ("/api/import", "/api/images/generate-missing", "/api/image-jobs/", "/api/interview/", "/api/regen", "/api/drafts")
OWNER_ONLY_SUFFIXES = ("/image/generate", "/send-to-promptforge")


def _owner_only(path, method):
    if path.startswith(OWNER_ONLY_PREFIXES) or path.endswith(OWNER_ONLY_SUFFIXES):
        return True
    return path.startswith("/api/forms/") and method != "GET"


@app.before_request
def _account_scope():
    try:
        account = accounts.resolve(request.headers.get(accounts.HEADER))
    except accounts.InvalidAccount as e:
        return jsonify({"error": str(e)}), 400
    if account is not None and _owner_only(request.path, request.method):
        return jsonify({"error": "this action is only available in the owner's library for now (player libraries get it with the tier caps)"}), 403
    request.environ["characterforge.account_token"] = accounts.set_current(account)


@app.teardown_request
def _account_scope_end(exc=None):
    token = request.environ.pop("characterforge.account_token", None)
    if token is not None:
        accounts.reset(token)


@app.after_request
def _no_frame_block(resp):
    resp.headers.pop("X-Frame-Options", None)  # embedded as an <iframe> in the dashboard
    return resp


@app.route("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.route("/<path:path>")
def static_files(path):
    if os.path.isfile(os.path.join(WEB_DIR, path)):
        return send_from_directory(WEB_DIR, path)
    return send_from_directory(WEB_DIR, "index.html")


@app.route("/api/health")
def health():
    return jsonify({"ok": True, "app": "characterforge"})


@app.route("/api/config")
def config():
    return jsonify({"pending_jobs": jobs.pending_count(), "oldest_pending_seconds": jobs.oldest_pending_seconds(),
                    "jobs_dir": jobs.JOBS_DIR,
                    "drafts_ready": sum(1 for d in drafts.list_open() if d["status"] == "ready")})


@app.route("/api/questions")
def get_questions():
    return jsonify(questions.as_json())


@app.route("/api/characters", methods=["GET", "POST"])
def characters():
    if request.method == "GET":
        a = request.args
        split = lambda k: [x for x in (a.get(k) or "").split(",") if x.strip()]  # noqa: E731
        return jsonify(store.search(a.get("q") or "", {k: split(k) for k in store.FILTER_FIELDS}, split("tags"),
                                    a.get("sort") or "name", a.get("order") or "asc", a.get("variants") in ("1", "true"),
                                    a.get("image") or ""))
    b = request.get_json(silent=True) or {}
    try:
        prior = store.get(b.get("slug") or "") if b.get("slug") else None
        if prior and prior.get("generated"):
            return jsonify({"error": "generated variant: edit its archetype instead"}), 409
        if prior and prior.get("draft"):
            return jsonify({"error": "drafts cannot be edited directly"}), 409
        if prior:
            detail = store.save_detail(b)
            return jsonify(detail), 200
        # New character: check tier cap (creation only, not edits)
        # An "account not configured" error (403) means the X-Account-Id is not in data/tiers.json.
        # A "cap reached" error (409) means the account is at its limit; the library is unchanged.
        try:
            accounts.check_creation_allowed()
        except accounts.AccountNotConfigured as e:
            return jsonify({"error": str(e)}), 403
        except accounts.CapReached as e:
            return jsonify({"error": str(e)}), 409
        detail = store.save_detail(b)
        return jsonify(detail), 201
    except KeyError as e:
        return jsonify({"error": f"missing field: {e}"}), 400
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/facets")
def facets():
    return jsonify(store.facets(request.args.get("variants") in ("1", "true")))


@app.route("/api/squads/<slug>")
def squad(slug):
    """GET /api/squads/<slug> - Return squad with each member's neutral image info."""
    s = store.get(slug)
    if not s:
        return jsonify({"error": "not found"}), 404
    if s.get("kind") != "squad":
        return jsonify({"error": "not a squad"}), 404
    # Add member image info
    members = s.get("members") or []
    result = dict(s)
    result["members"] = []
    for member in members:
        member_slug = member.get("slug")
        member_info = {
            "slug": member_slug,
            "count": member.get("count", 1),
            "image": images.info(member_slug)
        }
        result["members"].append(member_info)
    return jsonify(result)


@app.route("/api/forms")
def forms_list():
    return jsonify(archetypes.list_forms())


@app.route("/api/forms/<fid>", methods=["PUT"])
def forms_put(fid):
    try:
        return jsonify({"id": archetypes.save_form(fid, request.get_json(silent=True) or {})})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/resolve")
def resolve():
    try:
        r = archetypes.resolve(request.args.get("archetype") or "", request.args.get("form") or "", request.args.get("condition"))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return (jsonify(r), 200) if r else (jsonify({"error": "unknown archetype or form"}), 404)


@app.route("/api/import", methods=["POST"])
def import_characters():
    b = request.get_json(silent=True) or {}
    sources = [x for x in (b.get("sources") or ["promptforge", "secondbrain"]) if x in ("promptforge", "secondbrain")]
    report = importer.import_all(sources)
    return jsonify({"created": sum(r["action"] == "created" for r in report), "report": report})


@app.route("/api/characters/<slug>", methods=["GET", "DELETE"])
def character(slug):
    if request.method == "DELETE":
        victim = store.get(slug)
        ok = store.delete(slug)
        if ok and victim and victim.get("kind") == "archetype":
            archetypes.sync(slug)  # archetype gone: drops its variants
        return jsonify({"deleted": ok})
    c = store.get(slug)
    if c:
        c["image"] = images.updated(slug)  # mtime of its neutral reference image, 0 = none
        c["primaryImage"] = linked_images.primary_image(slug)
        if request.args.get("fallback") == "group" and not c["primaryImage"]:  # only on request: the plain payload keeps the gap visible
            fb = linked_images.group_fallback(c, _seed())
            if fb:
                c["primaryImage"], c["fromGroup"] = fb["url"], fb["group"]
        try:
            c["render_profile_effective"] = images.profile_name(c)   # the profile its neutral image will be rendered with
        except ValueError as e:
            c["render_profile_effective"] = None
            c["render_profile_error"] = str(e)
            return (jsonify(c), 400)
    return (jsonify(c), 200) if c else (jsonify({"error": "not found"}), 404)


@app.route("/api/characters/<slug>/history/compact", methods=["POST"])
def character_history_compact(slug):
    """FF-3/3d: the sim posts this when a life ends. Writes a compacted record; the raw log is never deleted."""
    if store.get(slug) is None:
        return jsonify({"error": "not found"}), 404
    b = request.get_json(silent=True)
    if not isinstance(b, dict):
        return jsonify({"error": "body must be a JSON object"}), 400
    from core import compaction
    try:
        env = compaction.compact_character(slug, store.get(slug), b.get("archive_link"), b.get("sim_date", ""))
    except compaction.CompactionRefused as e:
        return jsonify({"error": "character is %s and is never compacted" % e.reason}), 403
    except history.InvalidEnvelope as e:
        return jsonify({"error": "malformed envelope", "details": e.errors}), 400
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except history.UnreadableHistory as e:
        return jsonify({"error": "history log unreadable; nothing written", "lines": e.lines}), 500
    return jsonify({"ok": True, "event_id": env["event_id"]}), 201


@app.route("/api/characters/<slug>/compact", methods=["POST"])
def character_compact(slug):
    """FF-9/9a: the owner or the sim requests compaction; POST is the only trigger, nothing polls. Protected or favourite is refused with 403."""
    from core import compaction
    c = store.get(slug)
    if c is None:
        return jsonify({"error": "not found"}), 404
    b = request.get_json(silent=True)
    if not isinstance(b, dict):
        return jsonify({"error": "body must be a JSON object"}), 400
    try:
        env = compaction.compact_character(slug, c, b.get("archive_link"), b.get("sim_date", ""))
    except compaction.CompactionRefused as e:
        return jsonify({"error": "character is %s and is never compacted" % e.reason}), 403
    except history.InvalidEnvelope as e:
        return jsonify({"error": "malformed envelope", "details": e.errors}), 400
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except history.UnreadableHistory as e:
        return jsonify({"error": "history log unreadable; nothing written", "lines": e.lines}), 500
    return jsonify({"ok": True, "event_id": env["event_id"]}), 201


@app.route("/api/characters/<slug>/history", methods=["GET", "POST"])
def character_history(slug):
    """The character's append-only event log (FF-3/3a, server/core/history.py). POST is sent by the sim when an event happens; nothing polls."""
    if store.get(slug) is None:
        return jsonify({"error": "not found"}), 404
    if request.method == "GET":
        events, unreadable = history.read_events(slug)
        return jsonify({"slug": slug, "events": events, "unreadable_lines": unreadable})
    b = request.get_json(silent=True)
    if isinstance(b, dict) and b.get("type") == history.COMPACTED:
        return jsonify({"error": "compacted events go through POST /api/characters/<slug>/history/compact"}), 400
    if isinstance(b, dict) and b.get("type") in (death.DEATH_TYPE, death.REVERSAL_TYPE):
        return jsonify({"error": "death events go through POST /api/characters/<slug>/death and POST /api/characters/<slug>/death/<n>/reverse"}), 400
    try:
        history.append_event(slug, b)
    except history.InvalidEnvelope as e:
        return jsonify({"error": "malformed envelope", "details": e.errors}), 400
    except history.DuplicateEvent as e:
        return jsonify({"error": "duplicate event_id", "event_id": e.event_id}), 409
    return jsonify({"ok": True, "event_id": b["event_id"]}), 201


@app.route("/api/characters/<slug>/death", methods=["POST"])
def character_death(slug):
    """Record a death (FF-3/3b, server/core/death.py). The sim POSTs when a death happens; nothing polls."""
    if store.get(slug) is None:
        return jsonify({"error": "not found"}), 404
    try:
        env = death.record_death(slug, request.get_json(silent=True))
    except death.InvalidDeath as e:
        return jsonify({"error": "malformed death", "details": e.errors}), 400
    return jsonify({"ok": True, "event_id": env["event_id"]}), 201


@app.route("/api/characters/<slug>/death/<int:n>/reverse", methods=["POST"])
def character_death_reverse(slug, n):
    """Reverse the n-th death by appending a death_reversed event; the death line is never edited."""
    if store.get(slug) is None:
        return jsonify({"error": "not found"}), 404
    b = request.get_json(silent=True)
    if not isinstance(b, dict):
        b = {}
    try:
        env = death.reverse_death(slug, n, b.get("sim_date"), b.get("note", ""))
    except death.DeathNotFound:
        return jsonify({"error": "no such death"}), 404
    except death.AlreadyReversed as e:
        return jsonify({"error": "already reversed", "event_id": e.event_id}), 409
    except death.UnreadableLog as e:
        return jsonify({"error": "history log unreadable; nothing written", "lines": e.lines}), 500
    except death.InvalidDeath as e:
        return jsonify({"error": "malformed reversal", "details": e.errors}), 400
    return jsonify({"ok": True, "event_id": env["event_id"]}), 201


@app.route("/api/characters/<slug>/death/<int:n>/account", methods=["POST"])
def character_death_account(slug, n):
    """Write the account for the n-th death as a death_account event (FF-3, server/core/death.py). Nothing polls."""
    if store.get(slug) is None:
        return jsonify({"error": "not found"}), 404
    b = request.get_json(silent=True)
    if not isinstance(b, dict):
        return jsonify({"error": "malformed account", "details": ["body must be a JSON object"]}), 400
    try:
        env = death.record_account(slug, n, b.get("text"))
    except death.DeathNotFound:
        return jsonify({"error": "no such death"}), 404
    except death.AccountAlreadySet as e:
        return jsonify({"error": "account already set", "event_id": e.death_event_id}), 409
    except death.UnreadableLog as e:
        return jsonify({"error": "history log unreadable; nothing written", "lines": e.lines}), 500
    except death.InvalidDeath as e:
        return jsonify({"error": "malformed account", "details": e.errors}), 400
    return jsonify({"ok": True, "event_id": env["event_id"]}), 201


def _sheet_payload(slug, c):
    """{slug, sheet, derived, derived_error, unknown_fields} for entry dict `c`."""
    sh = c.get("sheet")
    out = {"slug": c["slug"], "sheet": sh, "derived": None, "derived_error": None, "unknown_fields": []}
    if sh:
        rs = rulesets.load(sh["ruleset"])
        out["unknown_fields"] = rulesets.unknown_fields(rs, sh["data"])
        try:
            out["derived"] = rulesets.derive(rs, sh["data"])
        except rulesets.RulesetError as e:
            out["derived_error"] = str(e)
    return out


@app.route("/api/rulesets")
def rulesets_list():
    return jsonify(rulesets.list_rulesets())


@app.route("/api/rulesets/<rid>")
def ruleset_get(rid):
    try:
        return jsonify(rulesets.load(rid))
    except rulesets.RulesetError as e:
        return jsonify({"error": str(e)}), 404


@app.route("/api/characters/<slug>/sheet", methods=["GET", "PUT"])
def character_sheet(slug):
    c = store.get(slug)
    if not c:
        return jsonify({"error": "not found"}), 404
    if request.method == "PUT":
        if c.get("sample"):
            return jsonify({"error": "sample entries are read-only: save a copy first"}), 403
        if c.get("generated"):
            return jsonify({"error": "generated variant: edit its archetype instead"}), 409
        b = request.get_json(silent=True)
        if not isinstance(b, dict):
            return jsonify({"error": "body must be {ruleset, data}"}), 400
        try:
            store.save_detail(dict(c, sheet={"ruleset": b.get("ruleset"), "data": b.get("data")}))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        c = store.get(slug)
    return jsonify(_sheet_payload(slug, c))


@app.route("/sheet/<slug>")
def sheet_view(slug):
    c = store.get(slug)
    sh = c.get("sheet") if c else None
    if not sh:
        return Response("<!doctype html><title>No sheet</title><p>This entry has no character sheet.</p>", 404, mimetype="text/html")
    payload = _sheet_payload(slug, c)
    if payload["derived"] is None:
        return Response("<!doctype html><title>Sheet error</title><p>The sheet cannot be computed: %s</p>" % escape(str(payload["derived_error"])), 400, mimetype="text/html")
    return Response(sheet_page.render(c, rulesets.load(sh["ruleset"]), sh, payload["derived"]), mimetype="text/html")


_IMAGE_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


@app.route("/api/characters/<slug>/image", methods=["GET", "PUT", "DELETE"])
def character_image(slug):
    if request.method == "PUT":
        ext = _IMAGE_TYPES.get((request.mimetype or "").lower())
        if not ext:
            return jsonify({"error": "Content-Type must be image/png, image/jpeg or image/webp"}), 415
        try:
            return jsonify(images.save_bytes(slug, request.get_data(), ext))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
    if request.method == "DELETE":
        return jsonify({"deleted": images.delete(slug)})
    p = images.path(slug)
    from_group = None
    if not p and request.args.get("fallback") == "group":
        fb = linked_images.group_fallback(store.get(slug) or {}, _seed())
        if fb:
            p, from_group = linked_images.file_path(fb["group"], fb["id"]), fb["group"]
    if not p:
        return jsonify({"error": "no image"}), 404
    resp = send_file(p, mimetype=images.mimetype(p))
    if from_group:
        resp.headers["X-From-Group"] = from_group
    resp.headers["Cache-Control"] = "no-cache"  # the UI busts with ?v=<updated>; never serve a stale reference
    return resp


def _seed(strict=False):
    """?seed=<int> (repeatable random picks); None when absent; a non-integer is ValueError when strict, else ignored."""
    raw = request.args.get("seed")
    try:
        return int(raw) if raw not in (None, "") else None
    except ValueError:
        if strict:
            raise
        return None


@app.route("/api/groups/<slug>/image/random")
def group_random_image(slug):
    try:
        return jsonify(linked_images.random_image(slug, request.args.get("role"), _seed(strict=True)))
    except ValueError:  # includes linked_images.ValidationError and a non-integer seed
        return jsonify({"error": "role must be a known role and seed an integer"}), 400
    except linked_images.NotFound as e:
        return jsonify({"error": str(e)}), 404


@app.route("/api/groups/<slug>/members")
def group_members(slug):
    g = store.get(slug)
    if not g or g.get("kind") != "group":
        return jsonify({"error": "not a group"}), 404
    return jsonify({"slug": store.slugify(slug), "members": store.members_of(slug)})


def _linked_error(e):
    """Map a linked_images exception to a JSON error: 404 unknown entry/image, 403 sample entry, 400 bad input."""
    code = 404 if isinstance(e, linked_images.NotFound) else 403 if isinstance(e, linked_images.ReadOnlyEntry) else 400
    return jsonify({"error": str(e)}), code


@app.route("/api/link-target")
def link_target():
    return jsonify({"forge": "characterforge", "label": "CharacterForge", "entries_path": "/api/characters",
                    "images_path": "/api/characters/{slug}/images", "roles": list(linked_images.roles()),
                    "categories": linked_images.categories(), "max_per_role": linked_images.MAX_PER_ROLE,
                    "verdicts": list(linked_images.VERDICTS), "rankable": True})


def _json_field(name, kind=dict):
    """A form field holding a JSON object (provenance, source) or list (parts); None when absent, ValidationError when not that kind."""
    raw = request.form.get(name)
    if not raw:
        return None
    try:
        val = json.loads(raw)
    except ValueError:
        raise linked_images.ValidationError("%s must be JSON" % name)
    if not isinstance(val, kind):
        raise linked_images.ValidationError("%s must be a JSON %s" % (name, "object" if kind is dict else "list"))
    return val


@app.route("/api/characters/<slug>/images", methods=["GET", "POST"])
def linked_image_collection(slug):
    try:
        if request.method == "GET":
            return jsonify({"slug": store.slugify(slug), "images": linked_images.list_images(slug)})
        up = request.files.get("image")
        if up is None:
            raise linked_images.ValidationError("image file is required")
        ext = _IMAGE_TYPES.get((up.mimetype or "").lower()) or os.path.splitext(up.filename or "")[1]
        rec = linked_images.add(slug, up.stream.read(images.MAX_BYTES + 1), ext, request.form.get("role"),
                                request.form.get("tag", ""), request.form.get("note", ""),
                                request.form.get("verdict") or "needs-work", _json_field("provenance"), _json_field("source"),
                                request.form.get("replace") or None, _json_field("parts", list))
        _purge_trash_quietly()
        return jsonify(rec), 201
    except linked_images.RoleFull as e:
        return jsonify({"error": "role full", "role": e.role, "count": len(e.entries), "entries": e.entries}), 409
    except (linked_images.ValidationError, linked_images.NotFound, linked_images.ReadOnlyEntry) as e:
        return _linked_error(e)


def _purge_trash_quietly():
    """Housekeeping after a remove or replace: trashed pictures older than a day go; a failure here never fails the request."""
    try:
        linked_images.purge_trash()
    except OSError as e:
        logger.error("housekeeping purge_trash failed: %s", str(e), exc_info=True)


@app.route("/api/images/purge-trash", methods=["POST"])
def purge_trash_route():
    gone = linked_images.purge_trash()
    return jsonify({"removed": gone, "bytes_freed": sum(g["bytes"] for g in gone)})


@app.route("/api/trash")
def trash_list():
    return jsonify({"items": linked_images.list_trash()})


@app.route("/api/trash/<slug>/<name>/restore", methods=["POST"])
def trash_restore(slug, name):
    try:
        return jsonify(linked_images.restore_trash(slug, name))
    except linked_images.RoleFull as e:
        return jsonify({"error": "role full", "role": e.role, "count": len(e.entries), "entries": e.entries}), 409
    except (linked_images.ValidationError, linked_images.NotFound, linked_images.ReadOnlyEntry) as e:
        return _linked_error(e)


@app.route("/api/characters/<slug>/images/order", methods=["PUT"])
def linked_image_order(slug):
    try:
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise linked_images.ValidationError("JSON object body required")
        return jsonify({"role": body.get("role"), "images": linked_images.reorder(slug, body.get("role"), body.get("ids"))})
    except (linked_images.ValidationError, linked_images.NotFound, linked_images.ReadOnlyEntry) as e:
        return _linked_error(e)


@app.route("/api/characters/<slug>/images/<image_id>/send-to-promptforge", methods=["POST"])
def linked_image_send(slug, image_id):
    """Send one linked picture (and its prompt) to PromptForge to tweak; samples may be sent (nothing is written here)."""
    try:
        rec = next((r for r in linked_images.list_images(slug) if r["id"] == linked_images._check_id(image_id)), None)
        if rec is None:
            raise linked_images.NotFound("no such linked image")
        path = linked_images.file_path(slug, image_id)
        with open(path, "rb") as fh:
            data = fh.read()
        payload = handoff_client.image_payload(rec, store.get(slug) or {}, store.slugify(slug))
        return jsonify(handoff_client.send(payload, data, os.path.splitext(path)[1].lower())), 201
    except (linked_images.ValidationError, linked_images.NotFound) as e:
        return _linked_error(e)
    except (handoff_client.SendError, OSError) as e:
        return jsonify({"error": str(e)}), 502


@app.route("/api/characters/<slug>/slots/<role>/send-to-promptforge", methods=["POST"])
def linked_slot_send(slug, role):
    """Send an empty library slot to PromptForge: it builds the prompt from the entry and the role's keywords."""
    try:
        if role not in linked_images.roles():
            raise linked_images.ValidationError("unknown role")
        recs = linked_images.list_images(slug)                 # also checks that the entry exists
        return jsonify(handoff_client.send(handoff_client.slot_payload(store.slugify(slug), role, recs))), 201
    except (linked_images.ValidationError, linked_images.NotFound) as e:
        return _linked_error(e)
    except handoff_client.SendError as e:
        return jsonify({"error": str(e)}), 502


@app.route("/api/characters/<slug>/images/<image_id>", methods=["PATCH", "DELETE"])
def linked_image_item(slug, image_id):
    try:
        if request.method == "DELETE":
            deleted = linked_images.remove(slug, image_id)
            _purge_trash_quietly()
            return jsonify({"deleted": deleted})
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise linked_images.ValidationError("JSON object body required")
        return jsonify(linked_images.update(slug, image_id, **body))
    except linked_images.RoleFull as e:
        return jsonify({"error": "role full", "role": e.role, "count": len(e.entries), "entries": e.entries}), 409
    except (linked_images.ValidationError, linked_images.NotFound, linked_images.ReadOnlyEntry) as e:
        return _linked_error(e)


@app.route("/api/characters/<slug>/images/<image_id>/file")
def linked_image_file(slug, image_id):
    try:
        p = linked_images.file_path(slug, image_id)
    except (linked_images.ValidationError, linked_images.NotFound) as e:
        return _linked_error(e)
    resp = send_file(p, mimetype=images.mimetype(p))
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.route("/api/characters/<slug>/image/generate", methods=["POST"])
def character_image_generate(slug):
    b = request.get_json(silent=True) or {}
    try:
        return jsonify({"job_id": images.generate(slug, b.get("seed"))})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/render-profiles")
def render_profiles():
    """GET /api/render-profiles - the render profiles a character can use for its neutral image (data/render-profiles/<name>.json, plus neutral)."""
    return jsonify({"default": images.DEFAULT_PROFILE, "profiles": images.profiles()})


@app.route("/api/images/generate-missing", methods=["POST"])
def images_generate_missing():
    jid, queued = images.generate_missing()
    return jsonify({"job_id": jid, "queued": queued})


@app.route("/api/image-jobs/<jid>")
def image_job(jid):
    j = images.job(jid)
    return (jsonify(j), 200) if j else (jsonify({"error": "unknown job"}), 404)


@app.route("/api/interview/section", methods=["POST"])
def interview_section():
    b = request.get_json(silent=True) or {}
    if b.get("section") not in questions.SECTION_BY_ID:
        return jsonify({"error": "unknown section"}), 400
    if not (b.get("seed") or "").strip():
        return jsonify({"error": "seed is required"}), 400
    return jsonify({"job_id": jobs.submit_section(b["seed"], b["section"], b.get("answers") or {}, b.get("priority") or "low")})


@app.route("/api/interview/text", methods=["POST"])
def interview_text():
    b = request.get_json(silent=True) or {}
    if b.get("kind") not in ("keywords", "backstory"):
        return jsonify({"error": "kind must be keywords or backstory"}), 400
    return jsonify({"job_id": jobs.submit_text(b["kind"], b.get("name") or "", b.get("answers") or {}, b.get("priority") or "low")})


@app.route("/api/interview/job/<jid>")
def interview_job(jid):
    st = jobs.status(jid)
    return (jsonify(st), 200) if st else (jsonify({"error": "unknown job"}), 404)


@app.route("/api/regen", methods=["POST"])
def regen_submit():
    try:
        return jsonify({"id": regen.submit(request.get_data(), request.args.get("hint", ""), request.args.get("name", ""))})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/regen/<rid>")
def regen_status(rid):
    st = regen.status(rid)
    return (jsonify(st), 200) if st else (jsonify({"error": "unknown request"}), 404)


@app.route("/api/drafts")
def drafts_list():
    return jsonify(drafts.list_open())


@app.route("/api/drafts/<slug>")
def drafts_get(slug):
    d = drafts.get(slug)
    return (jsonify(d), 200) if d else (jsonify({"error": "not found"}), 404)


@app.route("/api/drafts/<slug>/<action>", methods=["POST"])
def drafts_resolve(slug, action):
    if action not in ("accept", "dismiss"):
        return jsonify({"error": "action must be accept or dismiss"}), 400
    d = drafts.resolve(slug, "accepted" if action == "accept" else "dismissed")
    return (jsonify({"slug": slug, "status": d["status"]}), 200) if d else (jsonify({"error": "not found"}), 404)


if __name__ == "__main__":
    _purge_trash_quietly()
    app.run(host="127.0.0.1", port=int(os.environ.get("CHARACTERFORGE_PORT", 7433)), threaded=True)
