# SillyTavern reference check

Date checked: 2026-11-24

The originating finding is dated 2026-11-22. That differs from the check date and is not relied on here.

## Commands run

```
curl -sS -m 20 -L https://api.github.com/repos/SillyTavern/SillyTavern -o /tmp/st/repo.json
python3 -I -c "import json; d=json.load(open('/tmp/st/repo.json')); ..."
grep -rniE 'sillytavern' . --exclude-dir=.git
```

## Live values (GitHub API)

- full_name: SillyTavern/SillyTavern
- html_url: https://github.com/SillyTavern/SillyTavern
- archived: false
- disabled: false
- pushed_at: 2026-11-22T10:00:24Z
- default_branch: release

The latest-release endpoint was not queried; the verdict rests on `archived` and `pushed_at`.

## Verdict

Verdict: current

The last push (2026-11-22) is two days before the check date, and the repo is not archived or disabled. No redirect or rename was observed.

## Notes

`sillytavern-sillytavern` is an `owner-repo` slug. The canonical form is `SillyTavern/SillyTavern`.

Files in this repo that mention SillyTavern (from the grep above):

- `Docs/REFERENCES.md` (lines 14 and 22), which already uses the canonical name `SillyTavern/SillyTavern`. No edit was needed.
