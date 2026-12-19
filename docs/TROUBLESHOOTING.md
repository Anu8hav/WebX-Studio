# Site Studio — Troubleshooting Register

## INC-001 — GitHub HTTPS push failure

Date: 19 December 2026
Contributor: Sheen
Status: Resolved
Branch: feat/frontend-refinement

### Problem
Git push failed with HTTP 401 during pack transfer.

### Diagnostics
- GitHub authentication verified.
- Repository WRITE permission confirmed.
- Remote URL verified.
- Local commits preserved.

### Failed attempts
- Token refresh.
- Browser re-authentication.
- Credential helper reconfiguration.
- Explicit credential helper override.

### Successful solution

    git -c http.version=HTTP/1.1 -c http.postBuffer=52428800 push -u origin feat/frontend-refinement

### Root cause
Suspected HTTPS transport issue. Exact cause unconfirmed.

### Verification
Local and remote commit 3f4de28 matched.
Working tree clean. Upstream tracking established.

## INC-002 — GitHub CLI default repository missing

Date: 19 December 2026
Contributor: Sheen
Status: Default repository configuration resolved

### Problem
GitHub CLI could not create a pull request because
the repository contained multiple remotes and no
default repository was configured.

### Solution

    gh repo set-default Anu8hav/Site-Studio

### Verification

    gh repo set-default --view

Confirmed output: Anu8hav/Site-Studio.
Pull request creation still pending.

## INC-003 — Missing troubleshooting document

Date: 19 December 2026
Contributor: Sheen

### Problem
Git add failed because docs/TROUBLESHOOTING.md
had not been created on the local filesystem.

### Solution
Create the Markdown file before staging and committing.
