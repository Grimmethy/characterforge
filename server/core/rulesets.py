"""Game rulesets for character sheets. A ruleset is a JSON file in data/rulesets/ and is the ONLY place a game's rules live: a new game is a
new file, not new engine code. This module loads them and derives the numbers a sheet shows from the sheet's data. Pure: no Flask, no
characters folder.

Sheet data shape (the fields a ruleset names in its `fields` list):
  name, class (a key of the ruleset's classes), subclass, level 1-20, species, background,
  abilities {str, dex, con, int, wis, cha: score}, skill_proficiencies [skill id], skill_expertise [skill id], tool_proficiencies [text],
  feats [text], metamagic [text], cantrips [spell], spells {"1": [spell], ... "9": [spell]}, equipment [text], notes (text)
A spell is {name, source} and source is one of the ruleset's spellcasting.sources ('learned', 'subclass', 'feat', 'species', 'item').
"""
import json
import os
import re

RULESET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "rulesets")
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")


class RulesetError(ValueError):
    """Unknown ruleset id, a file that is not a ruleset, or sheet data the ruleset cannot use."""


def _dir(d):
    return d or RULESET_DIR


def load(rid, directory=None):
    """The ruleset dict for `rid`; RulesetError when the id is malformed or there is no such file."""
    if not isinstance(rid, str) or not _ID.match(rid):
        raise RulesetError("unknown ruleset %r" % (rid,))
    path = os.path.join(_dir(directory), rid + ".json")
    if not os.path.isfile(path):
        raise RulesetError("unknown ruleset %r" % (rid,))
    with open(path, encoding="utf-8") as fh:
        try:
            rs = json.load(fh)
        except ValueError as e:
            raise RulesetError("ruleset %r is not valid JSON: %s" % (rid, e))
    if not isinstance(rs, dict) or rs.get("id") != rid:
        raise RulesetError("ruleset file %r does not declare id %r" % (rid + ".json", rid))
    return rs


def list_rulesets(directory=None):
    """[{id, name}] of every ruleset file, by id."""
    d = _dir(directory)
    out = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith(".json"):
            try:
                rs = load(f[:-5], directory)
            except RulesetError:
                continue
            out.append({"id": rs["id"], "name": rs.get("name") or rs["id"]})
    return out


def modifier(score):
    """The ability modifier for a score: (score - 10) // 2, rounded down."""
    return (int(score) - 10) // 2


def unknown_fields(ruleset, data):
    """The keys of sheet `data` that the ruleset's `fields` list does not name (kept, but flagged to the caller)."""
    known = set(ruleset.get("fields") or [])
    return sorted(k for k in (data or {}) if k not in known)


def _level(data):
    try:
        lv = int(data.get("level"))
    except (TypeError, ValueError):
        raise RulesetError("level must be a whole number from 1 to 20")
    if not 1 <= lv <= 20:
        raise RulesetError("level must be a whole number from 1 to 20")
    return lv


def derive(ruleset, data):
    """The values a sheet shows, computed from the ruleset and the sheet `data`. RulesetError for an unusable level or class.

    {level, proficiency_bonus, abilities {id: {score, modifier, save, save_proficient}}, skills {id: {ability, bonus, proficient, expertise}},
     passives {id: base + the named skill's bonus, from the ruleset's passive_checks}, spellcasting: None | {ability, save_dc, attack_bonus, slots [9 ints], cantrips {allowed, count, status},
     prepared {allowed, count, status}, sorcery_points}}. `status` is 'under', 'exact' or 'over'. Only spells whose source is in
    spellcasting.counts_against_prepared count against the limits (subclass, feat, species and item spells are free)."""
    level = _level(data)
    prof = ruleset["proficiency_bonus"][level - 1]
    cls_id = (data.get("class") or "").lower()
    cls = (ruleset.get("classes") or {}).get(cls_id)
    if data.get("class") and cls is None:
        raise RulesetError("this ruleset has no class %r" % data.get("class"))
    scores = data.get("abilities") or {}
    saves = set((cls or {}).get("saving_throws") or [])
    abilities = {}
    for a in ruleset["abilities"]:
        score = int(scores.get(a["id"], 10))
        mod = modifier(score)
        abilities[a["id"]] = {"score": score, "modifier": mod, "save": mod + (prof if a["id"] in saves else 0), "save_proficient": a["id"] in saves}
    profs, experts = set(data.get("skill_proficiencies") or []), set(data.get("skill_expertise") or [])
    skills = {}
    for s in ruleset["skills"]:
        skills[s["id"]] = {"ability": s["ability"], "proficient": s["id"] in profs or s["id"] in experts, "expertise": s["id"] in experts,
                           "bonus": abilities[s["ability"]]["modifier"] + prof * ((s["id"] in profs) + (s["id"] in experts))}
    out = {"level": level, "proficiency_bonus": prof, "abilities": abilities, "skills": skills,
           "passives": {p["id"]: p["base"] + skills[p["skill"]]["bonus"] for p in ruleset.get("passive_checks") or []}, "spellcasting": None}
    if cls and cls.get("spellcasting_ability"):
        ab = abilities[cls["spellcasting_ability"]]["modifier"]
        rules = ruleset.get("spellcasting") or {}
        counted = set(rules.get("counts_against_prepared") or [])
        cantrips = [s for s in (data.get("cantrips") or []) if (s.get("source") or "learned") in counted]
        prepared = [s for lv, spells in (data.get("spells") or {}).items() if str(lv) != "0" for s in spells if (s.get("source") or "learned") in counted]
        sp = (cls.get("sorcery_points") or [None] * 20)[level - 1]
        out["spellcasting"] = {
            "ability": cls["spellcasting_ability"], "save_dc": 8 + prof + ab, "attack_bonus": prof + ab,
            "slots": list(ruleset["spell_slots"][cls["caster"]][level - 1]),
            "cantrips": _limit(cls["cantrips_known"][level - 1], len(cantrips)),
            "prepared": _limit(cls["prepared_spells"][level - 1], len(prepared)),
            "sorcery_points": sp}
    return out


def _limit(allowed, count):
    return {"allowed": allowed, "count": count, "status": "under" if count < allowed else "over" if count > allowed else "exact"}
