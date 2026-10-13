'use strict';

// CharacterForge's dashboard tab (agent-manager manifest-driven tab mechanism; same
// shape as scriptforge's ui/scriptforge-tab.js). plugins.json entry declares:
//
//   "tab": { "key": "characterforge", "label": "🧙 CharacterForge",
//            "kind": "script", "script": "ui/characterforge-tab.js" }
//
// No `replaces`: there is no hardcoded core tab of this name. Embeds the app as an
// iframe, reusing the element across the 5s dashboard re-render.
//
// Lazy-start: POST /api/plugins/characterforge/ensure-started (agent-manager core route)
// launches this plugin's process if it is not running and waits for /api/health; it is a
// cheap already-running check otherwise. Same as the PromptForge/AdForge/ScriptForge tabs.
// Without it a cold CharacterForge (after a reboot or crash) showed a blank "refused to
// connect" iframe forever, because nothing else starts :7433. Fired on every render so a
// crash after the tab was opened is relaunched on the next 5s poll.
registerPluginTabRenderer('characterforge', async function renderCharacterForgeTab() {
  const main = document.getElementById('main');
  try {
    await fetch('/api/plugins/characterforge/ensure-started', { method: 'POST' });
  } catch (e) { /* dashboard core route unreachable -- fall through, the iframe below will show the connection failure */ }
  const url = 'http://' + location.hostname + ':7433/';
  const existing = main.querySelector('iframe.characterforge-frame');
  if (existing) {
    if (existing.getAttribute('src') !== url) existing.setAttribute('src', url);
    return;
  }
  main.innerHTML = `<iframe class="viz characterforge-frame" src="${escapeAttr(url)}" style="width:100%;height:calc(100vh - 120px);border:2px solid var(--border);border-radius:8px"></iframe>`;
});
