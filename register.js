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
//   character_sprite_describe    a vision model describes a sprite picture (SceneForge's Regenerate -> Suggest)
//   character_regen_prompt       the writer model turns that into a redraw prompt + which character it is (premium priority:
//                                interactive, am/regen-prompt.js)
//   character_autofill           AUTO mode: fills the blanks of characters started in the
//                                Second Brain (Characters/*.md); output is a proposal in
//                                drafts/ that a human accepts or dismisses
// Review is deterministic for all three (deterministicReviewValidate); no majority vote.
// Each source also stays silent unless the ACTIVE project's task-domains.json defines
// `character_content` (am/common.js domainConfigured), so it can never file tasks that only block.
//
// The `agent-manager` dependency is a file: link (package.json) and MUST resolve, via
// realpath, to the checkout core itself runs from -- `ls -la node_modules/agent-manager`
// must show a symlink; never run node with --preserve-symlinks.
//
// Design + wiring: Docs/PRODUCT_SPEC.md, Docs/AM_INTEGRATION.md.

const { taskIdExistsInQueue } = require('agent-manager/src/task-sources.js');
const interview = require('./am/character-interview.js');
const autofill = require('./am/character-autofill.js');
const regen = require('./am/regen-prompt.js');
const deathAccount = require('./am/death-account.js');
const { planPrompt, implementPrompt } = require('./am/prompts.js');
const { PRIORITY_LOW, domainConfigured } = require('./am/common.js');
const { registerTaskSource } = require('agent-manager/src/task-source-registry.js');

// character_content is a non-git domain (a result/draft file, not a branch diff), so
// apply-task.js must dispatch it before the git flow: the generic domain-apply seam
// (agent-manager src/domain-apply-route.js, PR #503). FAIL CLOSED: if the running core predates
// it, register NOTHING (warn and stop) rather than register sources whose tasks would draft,
// review and then fail at apply. That makes this plugin safe to enable before the core has been
// updated; it starts working on the next process load after the core picks up the seam.
let registerDomainApply;
try {
  ({ registerDomainApply } = require('agent-manager/src/domain-apply-route.js'));
} catch (e) {
  console.warn(`[characterforge] not registering: agent-manager lacks src/domain-apply-route.js (${e.code || e.message}); update the core checkout`);
}

if (registerDomainApply) {
  registerDomainApply(interview.DOMAIN, ({ task }) => {
    if (task.source === interview.SOURCE_LOW || task.source === interview.SOURCE_PREMIUM) return interview.applyCharacterInterview({ task });
    if (task.source === autofill.SOURCE) return autofill.applyCharacterAutofill({ task });
    if (task.source === regen.SOURCE_DESCRIBE || task.source === regen.SOURCE_WRITE) return regen.applyRegen({ task });
    if (task.source === 'character_death_account') return deathAccount.applyDeathAccount({ task });
    throw new Error(`${interview.DOMAIN} task ${task.id}: unknown source "${task.source}" -- no apply handler registered for it`);
  });
  interview.register({ taskIdExistsInQueue });
  autofill.register({ taskIdExistsInQueue });
  regen.register({ taskIdExistsInQueue });
  registerTaskSource('character_death_account', {
    priority: PRIORITY_LOW,
    next: () => (domainConfigured() ? deathAccount.nextDeathAccountTask({ taskIdExistsInQueue }) : null),
    buildPlanPrompt: planPrompt,
    buildImplementPrompt: implementPrompt,
    deterministicReviewValidate: (task) => {
      const v = deathAccount.validateAccount(task.implementResponse);
      return v.ok ? { ok: true } : { ok: false, reason: v.reason };
    },
    noAutoRetry: true,
  });
}
