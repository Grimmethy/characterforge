# characterforge: am/

<!-- wiki-index:start -->
Back to the [[doc/index/characterforge|repo map]].

## character

- `am/character-autofill.js` -- Generates draft content for blank character sections in CharacterForge.
- `am/character-interview.js` -- Generates and applies character interview tasks for the CharacterForge agent manager.

## death

- `am/death-account.js` -- It drafts death account text from request files and posts it to a server.
- `am/death-account.register.test.js` -- Tests character death account wiring by stubbing agent-manager modules and verifying task registration, death event handling, and domain routing.
- `am/death-account.test.js` -- am/death-account.test.js tests death account task generation, validation, skipping logic, and death index calculation.

## negative

- `am/negative-guard.js` -- A module exporting stop words and three functions to filter negative tags and append style words to a positive prompt.
- `am/negative-guard.test.js` -- Node tests verifying the stop words list and the three exported filtering functions for negative tag handling.

## prompts

- `am/prompts.death.test.js` -- Tests the deathAccountPrompt module's plan and implement functions with various prompt contexts.
- `am/prompts.js` -- A JavaScript module exporting planPrompt, implementPrompt, and deathAccountPrompt functions for creative writing tasks.

## other

- `am/common.js` -- Shared utilities for the CharacterForge agent manager including file paths, JSON helpers, and task validation.
- `am/regen-prompt.js` -- The file defines two task sources for describing sprites and writing regeneration prompts.
<!-- wiki-index:end -->
