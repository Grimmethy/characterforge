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
    POST /api/characters/<slug>/image/generate   {seed?} -> {job_id}: render one through PromptForge
    POST /api/images/generate-missing   -> {job_id, queued}: render every character without an image, one by one
    GET  /api/image-jobs/<id>           -> {status: running|done|error, image?, error?} (batches add done/failed lists)
    GET  /api/resolve?archetype=&form=&condition=   keywords for one archetype x form x ladder rung
    GET  /api/characters/<slug>
    POST /api/characters                save (samples fork into characters/)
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

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, jsonify, request, send_file, send_from_directory  # noqa: E402

from core import archetypes, drafts, images, importer, jobs, questions, regen, store  # noqa: E402

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
app = Flask(__name__, static_folder=None)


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
        result = store.save_detail(b)
        slug = result["slug"]
        if b.get("kind") == "archetype":
            archetypes.sync(slug)
        return jsonify(result)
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
    return (jsonify(c), 200) if c else (jsonify({"error": "not found"}), 404)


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
    if not p:
        return jsonify({"error": "no image"}), 404
    resp = send_file(p, mimetype=images.mimetype(p))
    resp.headers["Cache-Control"] = "no-cache"  # the UI busts with ?v=<updated>; never serve a stale reference
    return resp


@app.route("/api/characters/<slug>/image/generate", methods=["POST"])
def character_image_generate(slug):
    b = request.get_json(silent=True) or {}
    try:
        return jsonify({"job_id": images.generate(slug, b.get("seed"))})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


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
    app.run(host="127.0.0.1", port=int(os.environ.get("CHARACTERFORGE_PORT", 7433)), threaded=True)
