# Observability Fix Candidates

### AC-1 · Silent Domain Validation Failure
Strength: Strong
Files: am/common.js
Snippet:
```
    const { getConfig } = require('agent-manager/src/config.js');
    const doms = readJson(getConfig().domainsPath);
    ok = !!(doms && typeof doms === 'object' && doms[domain]);
  } catch { ok = false; }
  domainCache = { at: now, ok };
  return ok;
}
```

Problem:  
The `domainConfigured` function silently suppresses any error that occurs while importing `agent-manager/src/config.js` or reading the JSON file, returning `false` without logging or rethrowing. This means if the domains file is misconfigured, missing, or corrupted — for example, if `character_content` is absent — the system continues running with false assumptions, potentially causing downstream logic to break invisibly. Since there is no metrics system and no third-party logging, the only available primitive is `console.error`, which is sufficient to surface the issue.

Solution:  
Replace the silent `catch { ok = false; }` block with a logged catch that outputs the domain, error message, and file context to `console.error`, preserving the return value `ok` but ensuring the error is visible to developers and operators. This does not alter the function’s contract or introduce telemetry.

Benefits:  
With this fix, any misconfiguration or corruption in the domains file will now surface via console output, enabling immediate detection and debugging. The system no longer silently fails — it becomes observable and actionable, even without metrics or external logging systems.
