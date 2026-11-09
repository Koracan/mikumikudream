# Domain docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

## Before exploring, read these

- **`GLOSSARY-MAP.md`** at the repo root, always: it lists this repo's contexts and links one glossary per context. Read the glossaries for the areas the topic touches.
- **`docs/adr/`**: read ADRs that touch the area you're about to work in. Every decision lives in that one directory, whether it is system-wide or local to a single area; there are no per-context `docs/adr/` trees.

If any of these files don't exist, proceed silently. Don't flag their absence; don't suggest creating them upfront. The `/domain-modeling` skill (reached via `/grill-with-docs` and `/improve-codebase-architecture`) creates them lazily when terms or decisions actually get resolved.

## File structure

There is no root `GLOSSARY.md`: the map is the entry point, and each context owns one file under `docs/glossary/`.

```
/
├── GLOSSARY-MAP.md                    ← the router: which context lives where
├── docs/
│   ├── glossary/
│   │   ├── operator-layer.md
│   │   ├── control-port.md
│   │   ├── scene-editing.md
│   │   ├── physics-time.md
│   │   ├── rendering.md
│   │   ├── interface.md
│   │   ├── verification.md
│   │   ├── format-distribution.md
│   │   └── build-toolchain.md
│   └── adr/                           ← every decision
└── src/
```

Adding a context means adding a file under `docs/glossary/` **and** a line for it in `GLOSSARY-MAP.md`; the map is what makes it discoverable, so a file nobody links from there does not exist as far as these skills are concerned.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in the glossary that owns it. Don't drift to synonyms that glossary explicitly avoids.

Each term is defined in exactly one file. Reference it by name from elsewhere; never restate its definition in a second glossary. If the concept you need isn't in any glossary yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/domain-modeling`), and a new term goes into the one context that owns it.

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts  (operators are the API), but worth reopening because…_
