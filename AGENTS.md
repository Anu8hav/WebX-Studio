# Agent Rules

Read `AGENT-SKILL-GUIDE.md` and `CONTEXT.md` at session start. Preserve existing project instructions and approved designs.

## Mandatory Engineering Policies

### Skill usage
- Caveman: concise communication and reduced output verbosity.
- Ponytail: minimal, maintainable implementations.
- Frontend Design and Unslop: frontend design tasks.
- Ponytail Review: code review tasks.
- Other skills: load only when relevant.
- Follow actual installed skill definitions.
- Never reinstall skills unnecessarily.

### Token efficiency
- Reuse existing context and tool results.
- Read targeted file sections.
- Avoid unnecessary repository scans.
- Batch independent operations.
- Never repeat successful inspections without reason.
- Avoid verbose narration.
- Stop investigating once sufficient evidence is available.
- Diagnose failed commands before retrying.

### Environment awareness
Detect the active shell before executing commands.

On Windows PowerShell 5.1:
- Use `Set-Location` instead of `cd /d`.
- Use `Select-Object -First` instead of `head`.
- Use `Select-String` if `rg` is unavailable.
- Avoid Bash heredocs and unsupported `&&` syntax.
- Prefer native commands over installing additional utilities.

Maintain compatibility with macOS and Linux for other team members.

### Engineering discipline
- Never sacrifice security, correctness or testing for token efficiency.
- Respect existing architecture and service boundaries.
- Avoid unrelated modifications and unnecessary abstractions.
- Preserve existing designs unless explicitly instructed otherwise.
- Report blockers and uncertainty.
- Respect Plan mode and human approval requirements.
- Never commit, push, merge or create branches without authorisation.

### Reporting
Keep reports concise:
- Changes
- Verification
- Blockers
- Next action
