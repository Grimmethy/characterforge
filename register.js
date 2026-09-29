'use strict';

// AGENT_MANAGER_REGISTER_PATH entry point — intentionally a no-op.
//
// CharacterForge is NOT a code plugin in the agent-manager sense (those register
// task sources). It is a standalone local web app (Flask on CHARACTERFORGE_URL,
// default :7433) embedded as a dashboard tab via the manifest-driven tab mechanism
// (see ui/characterforge-tab.js). This file exists only so it can appear in
// plugins.json with a valid `registerPath`; it registers nothing.
//
// Design + decisions: Docs/PRODUCT_SPEC.md, SecondBrain/Characters/CharacterForge.md

module.exports = {};
