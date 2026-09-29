"""CharacterForge — Flask backend.

Authoring layer upstream of PromptForge: a structured design questionnaire plus a
local-model interview pass, producing a Characters/*.md canon note (with the
`## Keywords` block PromptForge reads), a narrative backstory and an optional D&D 5e
sheet. Local model via Ollama only. Binds 127.0.0.1; embedded as a dashboard iframe.

    GET  /api/questions                 the question set
    GET  /api/characters                samples + user characters
    GET  /api/characters/<slug>
    POST /api/characters                save (samples fork into characters/)
    DELETE /api/characters/<slug>       user characters only
    POST /api/interview/section         {seed, section, answers} -> {drafts}
    POST /api/interview/text            {kind: keywords|backstory, name, answers} -> {text}
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, jsonify, request, send_from_directory  # noqa: E402

from core import interview, llm, questions, store  # noqa: E402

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
    return jsonify({"model": llm.MODEL or None, "ollama": llm.probe(), "num_ctx": llm.NUM_CTX})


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


@app.route("/api/characters/<slug>", methods=["GET", "DELETE"])
def character(slug):
    if request.method == "DELETE":
        return jsonify({"deleted": store.delete(slug)})
    c = store.get(slug)
    return (jsonify(c), 200) if c else (jsonify({"error": "not found"}), 404)


def _llm_error(e):
    return jsonify({"error": f"{type(e).__name__}: {e}"}), 502


@app.route("/api/interview/section", methods=["POST"])
def interview_section():
    b = request.get_json(silent=True) or {}
    if b.get("section") not in questions.SECTION_BY_ID:
        return jsonify({"error": "unknown section"}), 400
    if not (b.get("seed") or "").strip():
        return jsonify({"error": "seed is required"}), 400
    try:
        return jsonify({"drafts": interview.draft_section(b["seed"], b["section"], b.get("answers") or {})})
    except Exception as e:  # noqa: BLE001 - surfaced to the UI, not swallowed
        app.logger.exception("interview section failed")
        return _llm_error(e)


@app.route("/api/interview/text", methods=["POST"])
def interview_text():
    b = request.get_json(silent=True) or {}
    if b.get("kind") not in ("keywords", "backstory"):
        return jsonify({"error": "kind must be keywords or backstory"}), 400
    try:
        return jsonify({"text": interview.draft_text(b["kind"], b.get("name") or "", b.get("answers") or {})})
    except Exception as e:  # noqa: BLE001
        app.logger.exception("interview text failed")
        return _llm_error(e)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("CHARACTERFORGE_PORT", 7433)), threaded=True)
