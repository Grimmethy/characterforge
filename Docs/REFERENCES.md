# Reference projects for CharacterForge

Scouted on GitHub (2026-10-13) as prior art for this project (character library and interview). Read them for ideas, data models, pitfalls and
code worth adapting; check each licence before copying anything.

These are also the leads Agent Manager's **Scouted Repos** pipeline works on **when this repo is the active project**: it
only picks up leads whose "Relevant to" tag is exactly `characterforge` (this repo's directory name) in the shared index
`UsefulProjectIndex/INDEX.md`. To add one, add a table row and a matching `### org/repo` note there, tagged with that name:

    | [org/repo](https://github.com/org/repo) | github | what it is | characterforge -- why it matters here | lead |

## References

### [SillyTavern/SillyTavern](https://github.com/SillyTavern/SillyTavern)

Frontend with the de-facto character-card format and large character libraries.

**Why it matters here:** How a mature tool stores, tags, searches and versions thousands of characters; character-card format as an interchange option.

### [HiUnikitty/Nika-Character-Studio](https://github.com/HiUnikitty/Nika-Character-Studio)

Character-card studio inspired by SillyTavern.

**Why it matters here:** A focused editor for authoring characters: field layout and workflow comparable to CharacterForge's interview and editor.

### [cubiq/ComfyUI_IPAdapter_plus](https://github.com/cubiq/ComfyUI_IPAdapter_plus)

IP-Adapter for ComfyUI: condition generation on a reference image.

**Why it matters here:** Identity consistency from the neutral reference images CharacterForge produces, for stills and as a conditioning path for video. Also relevant to: videoforge.

### [cubiq/PuLID_ComfyUI](https://github.com/cubiq/PuLID_ComfyUI)

PuLID identity-preserving generation for ComfyUI.

**Why it matters here:** Another route to keep one character's face the same across many shots (our biggest quality problem).

### [bmaltais/kohya_ss](https://github.com/bmaltais/kohya_ss)

Training GUI for LoRAs.

**Why it matters here:** If prompting alone cannot hold a character, a per-character LoRA is the next step; reference for the training pipeline.
