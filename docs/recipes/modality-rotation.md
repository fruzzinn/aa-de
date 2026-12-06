# Optional Recipe: Multi-Modality Rotation

Use only for long talks where you want automated rotation checks across photography, vectors, diagrams, charts, and motion clips.

- **Lint a slide plan:** `python3 scripts/modality-plan-lint.py <slide_plan.json>` checks adjacent modality/archetype rotation and `owner_role` (`visuals` | `slides` | `structure`).
- **Asset preflight:** `python3 scripts/asset-preflight.py --check --deck-root <deck> --manifest <deck>/assets/manifest.json` verifies SHA-256, aspect parity, `#FFFFFF` borders, and `CREDITS.md` entries.
