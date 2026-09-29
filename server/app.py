"""CharacterForge — Flask backend.

Authoring layer upstream of PromptForge: a structured design questionnaire plus a
local-model interview pass, producing a Characters/*.md canon note (with the
`## Keywords` block PromptForge reads), a narrative backstory and an optional D&D 5e
sheet. Model work runs through Agent Manager (see below). Binds 127.0.0.1; embedded as a dashboard iframe.

    GET  /api/questions                 the question set
    GET  /api/characters                samples + user characters
    GET  /api/characters/<slug>
    POST /api/characters                save (samples fork into characters/)
    POST /api/import                    {sources?: [promptforge, secondbrain]} fold existing characters in
                                        (idempotent, never modifies the sources)
    DELETE /api/characters/<slug>       user characters only
    POST /api/interview/section         {seed, section, answers} -> {job_id} | {job_id:null}
    POST /api/interview/text            {kind: keywords|backstory, name, answers} -> {job_id}
    GET  /api/interview/job/<id>        -> {status: pending|done|error, drafts|text, error}
    (both POSTs take an optional priority: "premium"; the default is low)
    GET  /api/drafts                    auto-mode proposals (drafting|ready)
    GET  /api/drafts/<slug>
    POST /api/drafts/<slug>/accept|dismiss

Interview drafting is NOT done here: requests are filed for Agent Manager's
`character_interview` task source (see core/jobs.py, am/), so the pipeline runs the model.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, jsonify, request, send_from_directory  # noqa: E402

from core import drafts, importer, jobs, questions, store  # noqa: E402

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
        return jsonify(store.list_all())
    try:
        return jsonify({"slug": store.save(request.get_json(silent=True) or {})})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/import", methods=["POST"])
def import_characters():
    b = request.get_json(silent=True) or {}
    sources = [x for x in (b.get("sources") or ["promptforge", "secondbrain"]) if x in ("promptforge", "secondbrain")]
    report = importer.import_all(sources)
    return jsonify({"created": sum(r["action"] == "created" for r in report), "report": report})


@app.route("/api/characters/<slug>", methods=["GET", "DELETE"])
def character(slug):
    if request.method == "DELETE":
        return jsonify({"deleted": store.delete(slug)})
    c = store.get(slug)
    return (jsonify(c), 200) if c else (jsonify({"error": "not found"}), 404)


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
