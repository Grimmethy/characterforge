"""Derive current body state from a per-character history log (FF-10/10a).

Pure function: `derive_body_state(events)` walks an event list in chronological order and produces
a snapshot of parts, injuries and replacements. Nothing is written, no I/O, deterministic from the
input list.

The event types are defined in `core.history` (BODY_PART_ADDED, INJURED, HEALED, PART_REPLACED).
This module does not invent part lists -- those come from `data/body-parts.json` (MechanicsForge)
and are loaded by the route/sheet layer that calls in.
"""
from . import history


def derive_body_state(events):
    """Return {parts, injuries, replacements} derived from `events`.

    `events` is a list of envelope dicts (the same shape read_events returns). The input list is
    never mutated: callers may rely on this for log-line-integrity checks.

    Derivation rules:
      - body_part_added: adds `payload.part` to the parts list (deduped, preserving first-seen order).
      - injured: records {part: {injury, severity, sim_date}} in injuries; overwrites if the part
        already has an injury (latest wins).
      - healed: removes the entry for `payload.part` from injuries if present.
      - part_replaced: appends {old_part, new_part, form, sim_date} to replacements.
    """
    parts = []
    injuries = {}
    replacements = []
    seen_parts = set()

    for ev in events:
        if not isinstance(ev, dict):
            continue
        etype = ev.get("type")
        payload = ev.get("payload") or {}
        sim_date = ev.get("sim_date") or ""

        if etype == history.BODY_PART_ADDED:
            part = payload.get("part")
            if part and part not in seen_parts:
                parts.append(part)
                seen_parts.add(part)

        elif etype == history.INJURED:
            part = payload.get("part")
            if not part:
                continue
            injuries[part] = {
                "injury": payload.get("injury", ""),
                "severity": payload.get("severity", 0),
                "sim_date": sim_date,
            }

        elif etype == history.HEALED:
            part = payload.get("part")
            if part:
                injuries.pop(part, None)

        elif etype == history.PART_REPLACED:
            replacements.append({
                "old_part": payload.get("old_part", ""),
                "new_part": payload.get("new_part", ""),
                "form": payload.get("form", ""),
                "sim_date": sim_date,
            })

    return {"parts": parts, "injuries": injuries, "replacements": replacements}


def _part_list_for_form(form):
    """Return the part list for `form` from data/body-parts.json, or [] when unknown."""
    import json
    import os
    data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data")
    path = os.path.join(data_dir, "body-parts.json")
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(data, list):
        return []
    for entry in data:
        if isinstance(entry, dict) and entry.get("form") == form:
            return [p for p in (entry.get("parts") or []) if isinstance(p, str)]
    return []


def render_body_section(slug, form=""):
    """Return the HTML for the '## Body state' section for `slug`, derived from the history log.

    `form` is used to look up the canonical part list from data/body-parts.json; when blank the
    section still renders but without the known-parts reference. Returns "" when the slug is empty
    or no events exist.
    """
    if not slug:
        return ""
    from html import escape as _e
    events, _ = history.read_events(slug)
    state = derive_body_state(events)
    if not state["parts"] and not state["injuries"] and not state["replacements"]:
        return ""

    parts_html = ""
    if state["parts"]:
        parts_html = "<ul>%s</ul>" % "".join("<li>%s</li>" % _e(p) for p in state["parts"])

    injuries_html = ""
    if state["injuries"]:
        injury_rows = []
        for part, info in state["injuries"].items():
            injury_rows.append(
                "<li>%s: %s (severity %s, %s)</li>" % (
                    _e(part), _e(info.get("injury", "")),
                    info.get("severity", 0), _e(info.get("sim_date", ""))
                )
            )
        injuries_html = "<ul>%s</ul>" % "".join(injury_rows)

    replacements_html = ""
    if state["replacements"]:
        repl_rows = []
        for r in state["replacements"]:
            repl_rows.append(
                "<li>%s &rarr; %s (%s, %s)</li>" % (
                    _e(r.get("old_part", "")), _e(r.get("new_part", "")),
                    _e(r.get("form", "")), _e(r.get("sim_date", ""))
                )
            )
        replacements_html = "<ul>%s</ul>" % "".join(repl_rows)

    body_parts = _e(_part_list_for_form(form)) if form else ""
    src_note = ""
    if form:
        src_note = "<p class='src'>Part list source: MechanicsForge (data/body-parts.json)</p>"

    return "<section><h2>Body state</h2>%s%s%s%s%s</section>" % (
        "<h3>Parts</h3>%s" % parts_html if parts_html else "",
        "<h3>Injuries</h3>%s" % injuries_html if injuries_html else "",
        "<h3>Replacements</h3>%s" % replacements_html if replacements_html else "",
        src_note,
        ""
    )


def register(app):
    """Add the GET /api/characters/<slug>/body-state route to `app`."""
    from flask import jsonify  # noqa: F811

    @app.route("/api/characters/<slug>/body-state")
    def body_state(slug):
        events, unreadable = history.read_events(slug)
        if unreadable:
            return jsonify({"error": "unreadable history lines: %s" % ", ".join(str(n) for n in unreadable)}), 400
        state = derive_body_state(events)
        return jsonify(state)
