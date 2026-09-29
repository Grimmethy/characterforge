'use strict';

// CharacterForge's dashboard tab (agent-manager manifest-driven tab mechanism; same
// shape as scriptforge's ui/scriptforge-tab.js). plugins.json entry declares:
//
//   "tab": { "key": "characterforge", "label": "🧙 CharacterForge",
//            "kind": "script", "script": "ui/characterforge-tab.js" }
//
// No `replaces`: there is no hardcoded core tab of this name. Embeds the app as an
// iframe, reusing the element across the 5s dashboard re-render.
registerPluginTabRenderer('characterforge', async function renderCharacterForgeTab() {
  const main = document.getElementById('main');
  const url = 'http://' + location.hostname + ':7433/';
  const existing = main.querySelector('iframe.characterforge-frame');
  if (existing) {
    if (existing.getAttribute('src') !== url) existing.setAttribute('src', url);
    return;
  }
  main.innerHTML = `<iframe class="viz characterforge-frame" src="${escapeAttr(url)}" style="width:100%;height:calc(100vh - 120px);border:2px solid var(--border);border-radius:8px"></iframe>`;
});
