# Shipyard setup

Do these steps when `.shipyard/<n>/work.json` does not exist.

1. Make sure that the working tree is clean. An untracked `.shipyard/` does not count: `sy init` excludes it from git.
2. If the repo has `.shipyard.json`, its checks are used. Go to step 4.
3. Find the checks. Read CLAUDE.md, AGENTS.md, the build files and the CI workflows.
   - Commit checks: fast checks, for example typecheck, lint and unit tests.
   - Final checks: slow checks, for example end-to-end tests.
4. Run `sy init --issue <n> --check "<name>=<command>" --final-check "<name>=<command>"`.
   This makes the branch `<n>-<slug>` if you are on the default branch, and writes `work.json`.
