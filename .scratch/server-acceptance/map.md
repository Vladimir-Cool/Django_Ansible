# Server acceptance — decisions so far

## Notes

Local tracker: triage queue uses `needs-triage` / `needs-info` / `ready-for-agent` / `ready-for-human` / `wontfix`. After an implement ticket is done, `Status: resolved` is the wayfinding close state (see `docs/agents/issue-tracker.md`).

## Decisions so far

- Tickets 01–05 implemented on `integrate/server-acceptance`.
- Review fixes: auto-rollback after failed apply; why filtered by diff; live SSH key required; Proxmox tokens prefer env.

## Fog

- Real Proxmox/Ansible against test lab still manual.
