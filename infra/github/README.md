# GitHub settings as code

`branch-protection.json` is the protection rule for `main`. It is the request
body for GitHub's
[update branch protection](https://docs.github.com/en/rest/branches/branch-protection#update-branch-protection)
endpoint.

| Setting | Value | What it does |
|---|---|---|
| `required_status_checks.checks` | the six CI jobs in `.github/workflows/ci.yml` (Phase 3 added `Web end-to-end (Playwright)`) | A PR can't merge until every listed check passes. Names must match the job `name:` exactly. |
| `app_id: 15368` | GitHub Actions | Only a check reported by GitHub Actions counts, not a status posted by anything else. |
| `required_status_checks.strict` | `true` | The branch must be up to date with `main` before merging, so checks ran against what will actually land. |
| `enforce_admins` | `true` | The rules apply to the repo owner too. No direct pushes to `main` that skip CI. |
| `required_pull_request_reviews` | `null` | No approving review required (single-maintainer repo). |
| `allow_force_pushes` / `allow_deletions` | `false` | `main` can't be rewritten or deleted. |

## Apply

Run by Rohit (it changes repository settings):

```bash
gh api -X PUT repos/RohitAradhya247/coreops/branches/main/protection --input infra/github/branch-protection.json
```

## Verify

```bash
gh api repos/RohitAradhya247/coreops/branches/main/protection --jq '.required_status_checks, .enforce_admins.enabled'
```

## Known limitation

Branch protection (and rulesets) on a **private** repository needs GitHub Pro
or a paid plan. On the free plan both endpoints return
`403 Upgrade to GitHub Pro or make this repository public`. The file is kept
here so the rule is versioned and reviewable; it is applied once Pro is
active.

## Keeping it in sync

When a CI job is added, renamed or removed, update `checks` in the same
commit. To list the check names GitHub actually sees on `main`:

```bash
gh api repos/RohitAradhya247/coreops/commits/main/check-runs --jq '.check_runs[] | [.name, .app.id] | @tsv'
```
