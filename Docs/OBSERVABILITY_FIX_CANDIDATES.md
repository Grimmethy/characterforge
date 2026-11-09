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

### AC-2 · Silent Exception Swallows Without Logging
Strength: Strong
Files: server/core/importer.py
Snippet:
```
            path = os.path.join(d, fn)
            try:
                c = parse(path)
            except (OSError, yaml.YAMLError) as e:
                report.append({"source": source, "file": fn, "action": "error", "reason": str(e)})
                continue
            if not c:
```

Problem:
The `except` blocks in the code silently append structured error messages to a `report` list and continue without logging or re-raising. Since the project has no metrics or telemetry system, and no caller is shown to handle or surface the `report`, these errors are effectively invisible to operators. Without logging, there’s no audit trail or alert mechanism for failures like directory access errors or YAML parsing failures — which are critical for debugging data import failures in production.

Solution:
Log each exception using `logging.error()` with context (source, file, reason) to ensure visibility in logs. The fix preserves the silent behavior for business logic (via `continue`) but adds observability via stdlib logging — which is available and sufficient given no metrics system exists.

Benefits:
Operators can now detect and debug failures via log inspection — e.g., missing files or malformed YAML — without relying on unimplemented telemetry or telemetry-aware callers. The fix is minimal, safe, and uses only available primitives.
