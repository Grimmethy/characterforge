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

### AC-3 · Silent Exception Swallowing in `info()` Function
Strength: Strong
Files: server/core/images.py
Snippet:
```
    try:
        with open(os.path.join(_dir(slug), "neutral.json"), encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        pass
    return {"slug": store.slugify(slug), "updated": int(os.path.getmtime(p)), **meta}

```

Problem:
The `info()` function catches `OSError` and `ValueError` exceptions when reading `neutral.json` but silently swallows them with `pass`, returning a dict that includes `updated` but lacks any indication of failure. This masks real file-system or data corruption issues — for example, if `neutral.json` is missing or corrupted, downstream code may use the returned metadata without knowing the source is invalid, leading to silent data integrity failures. The function’s contract is to return a dict with `slug` and `updated`, but the exception handling violates that by not surfacing failure.

Solution:
Replace the empty `except` block with a logging statement that includes the file path and slug, then re-raise the exception. This preserves the function’s return value on success and ensures failures are logged and propagated — preventing silent data corruption. The fix uses only stdlib `logging`, which is available in the project.

Benefits:
Once fixed, any failure to load `neutral.json` will be logged with context (slug and file path) and re-raised, ensuring downstream code either handles the error or crashes visibly — eliminating silent data integrity failures and making the system’s failure modes observable and actionable.

### AC-4 · Silent Exception Without Logging
Strength: Strong
Files: server/core/importer.py
Snippet:
```
    for source, d, exts, parse in plan:
        try:
            files = sorted(f for f in os.listdir(d) if f.endswith(exts) and not f.startswith("_"))
        except OSError as e:
            report.append({"source": source, "file": d, "action": "error", "reason": f"cannot read directory: {e}"})
            continue
        for fn in files:
```

Problem:  
The inner `except (OSError, yaml.YAMLError) as e:` block silently appends a report entry and continues without logging the exception. While the outer `except OSError as e:` logs and appends, the inner block’s silence breaks observability hygiene — the exception is not recorded in logs, making it invisible to monitoring or debugging. The function’s contract returns a report list, but that does not mean exceptions are silently ignored — a real-world caller might rely on the exception being raised to trigger a failure state. Since there is no metrics system, re-raising is not viable, but logging the exception with context is necessary to surface the error.

Solution:  
Add a `logging.error` call inside the inner `except` block, using the same context as the report entry: `source`, `file`, and `reason`. Do not re-raise, because the function’s contract is to collect errors, not to abort — re-raising would break that contract. The fix is narrow-scope: only log the exception, preserving the existing behavior.

Benefits:  
Once fixed, the exception is logged with sufficient context to identify the source, file, and reason — enabling observability without breaking the function’s contract. A human can now see the error in logs, and the report remains available for caller consumption. No metrics or telemetry are added, as the project has none — the fix uses only stdlib logging, which is already present.

### AC-5 · Fix Heartbeat and Error Logging in Long-Running Job Loop
Strength: Strong
Files: server/core/images.py
Snippet:
```
        pid = j.get("job_id") or j.get("id")
        if not pid:
            raise RuntimeError(j.get("error") or "PromptForge did not accept the job")
        while True:
            s = json.loads(_fetch("/api/job/" + pid))
            if s.get("status") == "done":
                break
```

Problem:
The loop in `_run` lacks any heartbeat or health-check signal and silently swallows errors during `time.sleep(3)` or `json.loads(_fetch(...))`. Since the project has no metrics system, the only way to surface failures is through logging — but no error logging or heartbeat is present. This means the job will appear “hung” or “lost” without any alert or log, especially since it’s long-running.

Solution:
Add a heartbeat log every 30 seconds to indicate the job is still running, and log any unhandled exception during the loop to stderr with context, then re-raise it. This ensures observability without requiring metrics, and allows operators to detect and act on failures.

Benefits:
With this fix, the job’s status becomes observable — operators can see when it’s stuck or failed, and errors will surface in logs, preventing silent failures. The heartbeat also helps diagnose network or API issues during long waits.

### AC-6 · Silent OSError Swallow in Housekeeping Task
Strength: Strong
Files: server/app.py
Snippet:
```
    """Housekeeping after a remove or replace: trashed pictures older than a day go; a failure here never fails the request."""
    try:
        linked_images.purge_trash()
    except OSError:
        pass


```

Problem:
The function `_purge_trash_quietly()` is designed to never fail the request, but it silently swallows any `OSError` raised by `linked_images.purge_trash()` without logging, metrics, or re-raising. Since the project has no metrics system, there is no telemetry to alert operators or developers that disk cleanup failed — potentially leaving stale trash data behind, causing unnoticed disk bloat or data inconsistency over time.

Solution:
Log the `OSError` with context using the stdlib `logging` module, preserving the function’s “never fail the request” contract by still returning `None` and not re-raising. This ensures the error is visible during debugging or monitoring without breaking the caller’s expectations.

Benefits:
Operators and developers can now detect when trash purging fails — without altering the function’s behavior or adding metrics — enabling proactive maintenance and reducing the risk of silent data degradation.

### AC-7 · Silent Error Swallowing in saveOrder()
Strength: Strong
Files: web/app.js
Snippet:
```
const DRAG_START_PX = 6, DRAG_CANCEL_MARGIN = 24;
async function saveOrder(role, ids, focusId) {
  try { await api(`${linkBase()}/order`, {method: 'PUT', body: {role, ids}}); $('linkmsg').textContent = 'Order saved (left = best).'; }
  catch (err) { $('linkmsg').textContent = 'Could not save the order: ' + err.message; }
  await showLinked(cur);                                    // always show what the server holds (also restores the old order on an error)
  const f = focusId && document.querySelector(`#linkstrip figure[data-id="${focusId}"]`);
  if (f) f.focus();
```

Problem:  
The `saveOrder()` function catches any error from the API call but only updates a UI message (`$('linkmsg').textContent`); the error is never logged, so its stack and context (role, ids) are lost to developers. The gap is observability only, not recovery: `await showLinked(cur)` runs after the `catch` and is the deliberate recovery mechanism, because it redraws the strip from what the server holds (restoring the old order after a failed save). Since the project has no metrics system, `console.error` is the only viable observability primitive.

Solution:  
Modify the `catch` block to log the error with `console.error`, including context (the `role`, the `ids` and the error, with its stack, e.g. `console.error('saveOrder failed', {role, ids}, err)`). Keep the existing `$('linkmsg').textContent` user message. Do not throw from the `catch`: `await showLinked(cur)` after it must keep running as the recovery path (it redraws the strip from the server and restores the old order on failure). `wireRanking` does not handle a rethrown error: its `saveOrder(...)` calls sit in the async pointer `finish` handler and the Alt+Arrow `keydown` handler, neither of which has a `try/catch`. A throw would skip `showLinked(cur)` and the focus restore, and would surface as an unhandled promise rejection.

Alternative considered and rejected: rethrow from `saveOrder` and wrap each `saveOrder(...)` call in `wireRanking` in a `try/catch` with explicit handling. This would need the same recovery (`showLinked(cur)`) duplicated in two callers, and `saveOrder` already performs it, so it adds code without adding information.

Benefits:  
Once fixed, API failures (e.g., network errors, server validation) become visible in the console with role, ids and stack, while the UI still self-heals through `showLinked(cur)` and the user still sees the `linkmsg` message. The fix uses only `console.error`, with no reliance on metrics or telemetry systems.
