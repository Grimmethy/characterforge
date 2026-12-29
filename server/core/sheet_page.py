"""The printable character sheet: render() turns an entry, its ruleset, its sheet and the derived values into one letter-size HTML page
with print CSS. The sections come from the ruleset's `layout.sections`; nothing here names a game. Original layout, no official artwork.
Every value that came from an entry or a sheet is HTML-escaped."""
from html import escape

_CSS = """
@page { size: letter; margin: 0.5in; }
* { box-sizing: border-box; }
body { font: 11pt/1.35 Georgia, 'Times New Roman', serif; color: #1c1a17; margin: 0; background: #ece7dd; }
.page { width: 8.5in; min-height: 11in; margin: 0.2in auto; padding: 0.5in; background: #fff; }
h1 { font-size: 22pt; margin: 0 0 2pt; }
h2 { font-size: 10pt; letter-spacing: .12em; text-transform: uppercase; border-bottom: 1.5pt solid #1c1a17; margin: 12pt 0 5pt; padding-bottom: 2pt; }
.id { color: #4a4640; margin: 0 0 4pt; }
table { border-collapse: collapse; width: 100%; }
td, th { border: .5pt solid #8a8478; padding: 2pt 5pt; text-align: left; vertical-align: top; }
th { background: #f1ede4; font-weight: 600; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.row { display: flex; gap: 10pt; flex-wrap: wrap; }
.stat { border: .5pt solid #8a8478; padding: 3pt 8pt; min-width: 1.1in; }
.stat b { display: block; font-size: 15pt; }
.stat span { font-size: 8pt; text-transform: uppercase; letter-spacing: .08em; color: #4a4640; }
ul { margin: 2pt 0; padding-left: 16pt; }
.src { color: #6b665c; font-size: 9pt; }
.over { color: #a01818; font-weight: 700; }
.note { white-space: pre-wrap; }
section { break-inside: avoid; }
@media print { body { background: #fff; } .page { margin: 0; padding: 0; width: auto; min-height: 0; } }
"""


def _e(v):
    return escape(str(v), quote=True)


def _signed(n):
    return "%+d" % n


def _label(key):
    return key.replace("_", " ").capitalize()


def _spell_li(sp):
    name = _e(sp.get("name", ""))
    src = sp.get("source")
    return "<li>%s%s</li>" % (name, " <span class='src'>(%s)</span>" % _e(src) if src and src != "learned" else "")


def _status(box):
    cls = " class='over'" if box["status"] == "over" else ""
    return "<span%s>%d of %d (%s)</span>" % (cls, box["count"], box["allowed"], _e(box["status"]))


def _identity(data, fields):
    parts = [_label(f) + ": " + _e(data[f]) for f in fields if f not in ("name",) and data.get(f) not in (None, "", [])]
    return "<p class='id'>%s</p>" % " &middot; ".join(parts) if parts else ""


def _abilities(rs, derived):
    rows = "".join("<tr><th>%s</th><td class='num'>%d</td><td class='num'>%s</td><td class='num'>%s%s</td></tr>" % (
        _e(a["name"]), derived["abilities"][a["id"]]["score"], _signed(derived["abilities"][a["id"]]["modifier"]),
        _signed(derived["abilities"][a["id"]]["save"]), " *" if derived["abilities"][a["id"]]["save_proficient"] else "") for a in rs["abilities"])
    return "<table><tr><th>Ability</th><th>Score</th><th>Mod</th><th>Save</th></tr>%s</table><p class='src'>* proficient saving throw</p>" % rows


def _skills(rs, derived):
    rows = "".join("<tr><td>%s%s</td><td class='num'>%s</td></tr>" % (
        _e(s["name"]), " (%s)" % _e(s["ability"].upper()) if s.get("ability") else "", _signed(derived["skills"][s["id"]]["bonus"]) +
        (" **" if derived["skills"][s["id"]]["expertise"] else " *" if derived["skills"][s["id"]]["proficient"] else "")) for s in rs["skills"])
    return "<table>%s</table><p class='src'>* proficient, ** expertise</p>" % rows


def _combat(derived):
    boxes = [("Proficiency bonus", _signed(derived["proficiency_bonus"]))]
    boxes += [(_label(k), str(v)) for k, v in derived["passives"].items()]
    return "<div class='row'>%s</div>" % "".join("<div class='stat'><b>%s</b><span>%s</span></div>" % (_e(v), _e(k)) for k, v in boxes)


def _spellcasting(data, derived):
    sc = derived.get("spellcasting")
    if not sc:
        return "<p class='src'>No spellcasting.</p>"
    out = ["<div class='row'>%s</div>" % "".join("<div class='stat'><b>%s</b><span>%s</span></div>" % (_e(v), _e(k)) for k, v in (
        ("Ability", sc["ability"].upper()), ("Spell save DC", sc["save_dc"]), ("Spell attack", _signed(sc["attack_bonus"])),
        *((("Sorcery points", sc["sorcery_points"]),) if sc.get("sorcery_points") is not None else ())))]
    slots = " ".join("L%d: %d" % (i + 1, n) for i, n in enumerate(sc["slots"]) if n)
    out.append("<p>Spell slots: %s</p>" % (_e(slots) or "none"))
    out.append("<p>Cantrips: %s. Prepared spells: %s.</p>" % (_status(sc["cantrips"]), _status(sc["prepared"])))
    if data.get("cantrips"):
        out.append("<h2>Cantrips</h2><ul>%s</ul>" % "".join(_spell_li(s) for s in data["cantrips"]))
    spells = data.get("spells") or {}
    for lv in sorted((k for k in spells if spells[k]), key=lambda k: int(k) if str(k).isdigit() else 99):
        out.append("<h2>Level %s spells</h2><ul>%s</ul>" % (_e(lv), "".join(_spell_li(s) for s in spells[lv])))
    if data.get("metamagic"):
        out.append("<h2>Metamagic</h2><ul>%s</ul>" % "".join("<li>%s</li>" % _e(m) for m in data["metamagic"]))
    return "".join(out)


def _generic(data, fields):
    out = []
    for f in fields:
        v = data.get(f)
        if v in (None, "", [], {}):
            continue
        if isinstance(v, list):
            out.append("<ul>%s</ul>" % "".join("<li>%s</li>" % _e(x if not isinstance(x, dict) else x.get("name", "")) for x in v))
        else:
            out.append("<p class='note'>%s</p>" % _e(v))
    return "".join(out)


_BODY = {"abilities": lambda rs, d, data, f: _abilities(rs, d), "skills": lambda rs, d, data, f: _skills(rs, d),
         "combat": lambda rs, d, data, f: _combat(d), "spellcasting": lambda rs, d, data, f: _spellcasting(data, d)}


def _death_html(slug):
    """The '## Death notes' section for the web UI, derived from the same history log as the .md (one derivation)."""
    if not slug:
        return ""
    from core import death, history  # lazy: avoids an import cycle through store
    events, _ = history.read_events(slug)
    recs = death.derive_death_notes(events)
    if not recs:
        return ""
    items = []
    for r in recs:
        p = r["payload"]
        present = (", present: " + ", ".join(p["present"])) if p["present"] else ""
        line = "%s, age %s: %s at %s%s" % (_e(str(p["sim_date"])), _e(str(p["age"])), _e(str(p["cause"])),
                                           _e(str(p["place"])), _e(present))
        if r["reversed_by"] is not None:
            line += "<div class='rev'>reversed by %s on %s</div>" % (_e(death.REVERSER), _e(str(r["reversed_by"])))
        items.append("<li>%s</li>" % line)
    return "<section><h2>Death notes</h2><ul>%s</ul></section>" % "".join(items)


def _body_html(slug, form=""):
    """The '## Body state' section for the web UI, derived from the history log (one derivation)."""
    if not slug:
        return ""
    from core import bodystate
    return bodystate.render_body_section(slug, form=form)


def render(character, ruleset, sheet, derived):
    """The sheet page for `character` (the entry dict), `ruleset`, its `sheet` {ruleset, data} and the `derived` values."""
    data = sheet["data"]
    name = data.get("name") or character.get("name") or character.get("slug", "")
    parts = ["<h1>%s</h1>" % _e(name)]
    for sec in ruleset["layout"]["sections"]:
        body = _BODY[sec["id"]](ruleset, derived, data, sec["fields"]) if sec["id"] in _BODY else None
        if sec["id"] == "identity":
            parts.append(_identity(data, sec["fields"]))
            continue
        if body is None:
            body = _generic(data, sec["fields"])
        if body:
            parts.append("<section><h2>%s</h2>%s</section>" % (_e(sec["title"]), body))
    parts.append(_death_html(character.get("slug", "")))
    parts.append(_body_html(character.get("slug", ""), form=character.get("form", "")))
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>%s - %s</title><style>%s</style></head><body><div class='page'>%s</div></body></html>" % (
                _e(name), _e(ruleset.get("name", ruleset["id"])), _CSS, "".join(parts)))
