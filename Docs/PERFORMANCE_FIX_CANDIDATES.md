# Performance Fix Candidates

### AC-1 · Replace Synchronous File Existence Checks with Set Lookup
Strength: Strong
Files: am/character-interview.js
Snippet:
```
  const { req, res } = dirs();
  let files;
  try { files = fs.readdirSync(req).filter((f) => f.endsWith('.json')).sort(); } catch { return null; }
  for (const f of files) { // ids start with a timestamp, so this is oldest-first
    const id = f.slice(0, -5);
    if (fs.existsSync(path.join(res, f))) continue;
    if (taskIdExistsInQueue(taskIdFor(id))) continue;
```

Problem:  
The loop iterates over potentially hundreds or thousands of files, and each iteration performs a synchronous `fs.existsSync()` call — which blocks the Node.js event loop — leading to unacceptable latency and degraded responsiveness under load. This is not rate-limited or deliberate sequencing — it’s a hot-path loop where each sync I/O stall compounds the delay. The cost is per-file, and the event loop cannot process other tasks during these stalls.

Solution:  
Precompute a `Set` of all existing files in the `res` directory using `fs.readdirSync()` once, outside the loop. Then, replace each `fs.existsSync()` call with a `Set.has()` lookup — which is O(1) and non-blocking. This avoids all further synchronous I/O in the loop, while preserving the original logic.

Benefits:  
The loop no longer blocks per iteration — responsiveness is restored under load. The only cost is a one-time O(n) Set construction, which is negligible compared to the per-file sync I/O cost. No new dependencies or async APIs are required — only existing primitives (`Set`, `fs.readdirSync`, `console.warn`) are used.
