'use strict';

// AGENT_MANAGER_REGISTER_PATH entry point. CharacterForge is BOTH:
//   - a standalone Flask app + dashboard tab (server/, web/, ui/characterforge-tab.js), and
//   - an agent-manager task-source plugin (am/): the local-model interview pass runs
//     through the pipeline (its workers, GPU arbitration, pinned num_ctx) instead of
//     CharacterForge calling Ollama directly. Same shape as wikiforge/content-pipeline and
//     agent-manager-hygiene.
//
// Sources (all domain `character_content`, all LOW priority unless a request is premium):
//   character_interview          manual interview drafts requested from the UI
//   character_interview_premium  the same, for a request filed with "premium priority"
//   character_autofill           AUTO mode: fills the blanks of characters started in the
//                                Second Brain (Characters/*.md); output is a proposal in
//                                drafts/ that a human accepts or dismisses
// Review is deterministic for all three (deterministicReviewValidate); no majority vote.
//
// The `agent-manager` dependency is a file: link (package.json) and MUST resolve, via
// realpath, to the checkout core itself runs from -- `ls -la node_modules/agent-manager`
// must show a symlink; never run node with --preserve-symlinks.
//
// Design + wiring: Docs/PRODUCT_SPEC.md, Docs/AM_INTEGRATION.md.

const { taskIdExistsInQueue } = require('agent-manager/src/task-sources.js');
const interview = require('./am/character-interview.js');
const autofill = require('./am/character-autofill.js');

interview.register({ taskIdExistsInQueue });
autofill.register({ taskIdExistsInQueue });

// character_content is a non-git domain (a result/draft file, not a branch diff), so
// apply-task.js must dispatch it before the git flow: the generic domain-apply seam
// (agent-manager src/domain-apply-route.js, added by the feat/domain-apply-route PR). If the
// running core predates it the sources still register and file tasks, but nothing can apply
// them; warn loudly rather than fail plugin load (a load failure would take the whole
// plugin list down with it).
try {
  const { registerDomainApply } = require('agent-manager/src/domain-apply-route.js');
  registerDomainApply(interview.DOMAIN, ({ task }) => {
    if (task.source === interview.SOURCE_LOW || task.source === interview.SOURCE_PREMIUM) return interview.applyCharacterInterview({ task });
    if (task.source === autofill.SOURCE) return autofill.applyCharacterAutofill({ task });
    throw new Error(`${interview.DOMAIN} task ${task.id}: unknown source "${task.source}" -- no apply handler registered for it`);
  });
} catch (e) {
  console.warn(`[characterforge] domain apply not registered (${e.code || e.message}); character_content tasks cannot be applied until agent-manager includes src/domain-apply-route.js`);
}
