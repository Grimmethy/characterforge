"""The character design question set.

Sections are ordered; `core` sections are the fast-sketch minimum, the rest add depth
and never gate a first draft. Each question is (id, prompt). Answers are stored by id.
Source: SecondBrain/Characters/CharacterForge.md ("Comprehensive character design
question list").
"""

SECTIONS = [
    {"id": "identity", "title": "Core identity", "core": True, "questions": [
        ("name", "Name, nicknames, titles?"),
        ("species", "Species / race?"),
        ("age", "Age, and how is age portrayed (visually vs. actual)?"),
        ("pronouns", "Gender / pronouns?"),
        ("role", "Role / occupation / class / archetype?"),
        ("hook", "One-line concept or hook (the elevator pitch)?"),
        ("silhouette", "What single detail makes them instantly recognizable in silhouette?"),
    ]},
    {"id": "appearance", "title": "Appearance", "core": True, "questions": [
        ("build", "Build, height, distinguishing physical features?"),
        ("clothing", "Signature clothing, props, or accessories?"),
        ("palette", "Color palette, and does it carry symbolic meaning?"),
        ("iconography", "Visual tells that should recur across every image of them?"),
        ("species_traits", "Species-specific traits (fur/scales/wings/horns) and how they're worn or carried?"),
    ]},
    {"id": "personality", "title": "Personality", "core": False, "questions": [
        ("temperament", "Core temperament, in 2-3 adjectives?"),
        ("mask", "Public mask vs. private self?"),
        ("self_awareness", "What are they self-aware of vs. genuinely unaware of about themselves?"),
        ("humor", "Sense of humor: what do they find funny, and are they funny on purpose or by accident?"),
        ("triggers", "What reliably makes them laugh, cry, or lose their temper?"),
    ]},
    {"id": "background", "title": "Background & history", "core": False, "questions": [
        ("origin", "Origin story: where do they come from, literally?"),
        ("formative_event", "The one formative event that made them who they are?"),
        ("family", "Family, mentors, or formative relationships?"),
        ("secrets", "Secrets they're keeping, from the audience, other characters, or themselves?"),
        ("regret", "Biggest regret or unresolved wound?"),
    ]},
    {"id": "motivations", "title": "Motivations & goals", "core": False, "questions": [
        ("immediate_goal", "Immediate goal (this scene/story)?"),
        ("long_goal", "Long-term goal?"),
        ("fear_of_loss", "What are they most afraid of losing?"),
        ("conflict", "Internal conflict (want vs. need) and external conflict (what's stopping them)?"),
    ]},
    {"id": "relationships", "title": "Relationships", "core": False, "questions": [
        ("allies", "Allies: who do they trust, and why?"),
        ("rivals", "Rivals / enemies: personal or circumstantial?"),
        ("romance", "Romantic interests, if any?"),
        ("treatment", "How do they treat strangers vs. close friends vs. people they consider beneath them?"),
    ]},
    {"id": "abilities", "title": "Abilities & skills", "core": False, "questions": [
        ("competencies", "Core competencies: what are they actually good at?"),
        ("powers", "Magical / technological / supernatural abilities, with real limits or costs?"),
        ("blind_spots", "Blind spots: what are they surprisingly bad at?"),
    ]},
    {"id": "flaws", "title": "Flaws & fears", "core": False, "questions": [
        ("fatal_flaw", "Fatal flaw: what will eventually cause them real trouble?"),
        ("phobias", "Phobias or irrational fears?"),
        ("vices", "Vices or bad habits?"),
    ]},
    {"id": "voice", "title": "Voice & mannerisms", "core": False, "questions": [
        ("speech", "Speech pattern, verbal tics, catchphrases?"),
        ("body_language", "How do they stand, gesture, fidget?"),
        ("entrance", "How do they make an entrance or an exit?"),
    ]},
    {"id": "world", "title": "World context", "core": False, "questions": [
        ("faction", "Faction, allegiance, or affiliation?"),
        ("story_role", "Role in the larger story: protagonist, antagonist, comic relief, mascot, background color?"),
        ("reputation", "Reputation: how do others talk about them when they're not around?"),
    ]},
    {"id": "production", "title": "Story / production role", "core": False, "questions": [
        ("function", "Narrative function (hero, foil, mascot, obstacle)?"),
        ("money_shot", "Signature money-shot moment: the single image/beat that sells the character?"),
        ("emotional_beat", "What key emotional beat must they land for a piece to work?"),
    ]},
    {"id": "dnd", "title": "D&D 5e sheet (optional)", "core": False, "optional": True, "questions": [
        ("dnd_class", "Race / class / subclass, level?"),
        ("alignment", "Alignment?"),
        ("abilities_scores", "Ability scores (STR/DEX/CON/INT/WIS/CHA)?"),
        ("proficiencies", "Proficient skills, saving throws, languages?"),
        ("dnd_background", "5e Background?"),
        ("traits_ideals", "Personality traits / ideals / bonds / flaws (5e four-box shorthand)?"),
        ("equipment", "Equipment / inventory?"),
        ("spells", "Spells or special abilities, with slots/uses?"),
        ("combat_stats", "HP, AC, initiative, speed?"),
        ("dm_hooks", "Backstory hooks a DM could use to pull this character into a plot?"),
    ]},
    {"id": "continuity", "title": "Living-character hooks", "core": False, "optional": True, "questions": [
        ("birthday", "Birthday, and what should visibly change as they age?"),
        ("allowed_changes", "What story consequences may permanently alter this record (injury, reputation, relationships, level-up)?"),
    ]},
]

SECTION_BY_ID = {s["id"]: s for s in SECTIONS}
QUESTION_IDS = {q[0] for s in SECTIONS for q in s["questions"]}


def as_json():
    return [{"id": s["id"], "title": s["title"], "core": s.get("core", False),
             "optional": s.get("optional", False),
             "questions": [{"id": q[0], "prompt": q[1]} for q in s["questions"]]}
            for s in SECTIONS]
