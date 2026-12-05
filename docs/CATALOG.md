# Skills and agents catalog

FULATO can browse and install components from the open library
[davila7/claude-code-templates](https://github.com/davila7/claude-code-templates) (MIT), adapted to FULATO's own
skill and agent formats. Admin > Catalog manages it.

## How it works
- **Pinned source.** `config/catalog.lock.json` fixes the upstream commit, the SHA-256 of the index file and the core pack.
- **Light index.** Only `docs/components.json` (~5 MB) is downloaded, into `data/catalog/` (git-ignored). Component
  files are fetched on demand from the pinned commit; each file is checked against its git blob hash.
- **Review before install.** Upstream SkillSpector results plus FULATO's own static rules (`assistant/catalog.py`, `RULES`):
  - CRITICAL or "do not install": quarantined, cannot be installed.
  - HIGH: only with admin approval, and installed disabled.
  - Restrictive licenses ("Proprietary", "Complete terms in LICENSE.txt", non-commercial): blocked.
- **Native adapter.**
  - skill → `data/skills/cct-<name>/` (SKILL.md, ATTRIBUTION.json, .origin)
  - agent → `data/agents/cct-<name>.json`
  - command / loop → converted into a FULATO skill
  - MCP servers, hooks, settings, mods, sandboxes, plugins, templates → listed as **not supported**. FULATO has no
    MCP client and does not run Claude Code hook scripts or configuration.
- **Untrusted content.** Imported instructions reach the model wrapped in a third-party notice. They cannot change
  FULATO's rules or permissions. Scripts in an imported skill run only after the admin trusts it on the Skills page,
  with "Run programs" on.
- **Progressive loading.** With many skills, the prompt lists only the ones closest to the request. The `find_skill`
  tool searches the rest, and agents are chosen the same way.
- **Updates.** "Check for updates" compares installed files with the newest upstream commit. Update backs the
  current version up (`data/catalog/backup/`), installs the new version through the same review, and restores it
  on failure. "Restore previous" rolls back.
- **First run.** A new install adds the core pack once in the background (setting `catalog_core`, default on).
  Core items: skills or agents, SkillSpector SAFE and LOW, no scripts, permissive license, no API key, no duplicate.
- **Log.** `data/catalog/log.jsonl`. License inventory: `GET /api/admin/catalog/logs` (`licenses`).
