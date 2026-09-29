'use strict';

// AGENT_MANAGER_REGISTER_PATH entry point. CharacterForge is BOTH:
//   - a standalone Flask app + dashboard tab (server/, web/, ui/characterforge-tab.js), and
//   - an agent-manager task-source plugin (am/): the `character_interview` source, so the
//     local-model interview pass runs through the pipeline (its workers, GPU arbitration,
//     pinned num_ctx) instead of CharacterForge calling Ollama directly. Same shape as
//     wikiforge/content-pipeline and agent-manager-hygiene.
//
// The `agent-manager` dependency is a file: link (package.json) and MUST resolve, via
// realpath, to the checkout core itself runs from -- `ls -la node_modules/agent-manager`
// must show a symlink; never run node with --preserve-symlinks.
//
// Design + open items: Docs/PRODUCT_SPEC.md, Docs/AM_INTEGRATION.md.

const { taskIdExistsInQueue } = require('agent-manager/src/task-sources.js');
const { register, applyCharacterInterview, DOMAIN } = require('./am/character-interview.js');

register({ taskIdExistsInQueue });

// The character_content domain is non-git (a result file, not a branch diff), so
// apply-task.js must intercept it before the git flow -- exactly like wiki_content, via a
// seam module. That seam does NOT exist in agent-manager core yet (Docs/AM_INTEGRATION.md,
// "Required core change"). Until it lands, the source still registers and files tasks, but
// nothing can apply them; say so loudly rather than fail plugin load (a load failure would
// take the whole plugin list down with it).
try {
  const { setCharacterContentApply } = require('agent-manager/src/character-content-apply-route.js');
  setCharacterContentApply(({ task }) => {
    if (task.source === 'character_interview') return applyCharacterInterview({ task });
    throw new Error(`${DOMAIN} task ${task.id}: unknown source "${task.source}" -- no apply handler registered for it`);
  });
} catch (e) {
  console.warn(`[characterforge] apply seam not registered (${e.code || e.message}); character_interview tasks cannot be applied until agent-manager gains character-content-apply-route.js`);
}
