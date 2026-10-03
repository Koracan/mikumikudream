# 0025 mmdm_gui's command line is real subcommands, generated from one table in the registry

**Status:** Accepted (2026-10-03)

`mmdm_gui`'s command line is a list of real subcommands with the same shape as `mmdm`'s, and the whole of it — entry names, parameter tables, defaults, mutual exclusion, visibility, execution context — is generated from **one table held in the registry**. It is not a set of flag families that each get a chance to parse the same line.

**Measured, on the program as it stands.** Three observations, each reproducible from a command line:

1. `--model` has three meanings. In the viewport family it names the model to render; in the gizmo family it names the model whose handles are being posed; in the timeline family it names the model whose timeline is being probed. One spelling, three contracts, and which contract you get is decided by which family saw the argument first.
2. `--profile` has two defaults. Omit it in the gizmo family and you get `none`; omit it at the window and you get `stable`. Two defaults for one name means a caller cannot state what a run did without also stating which entry they typed.
3. The consequence is a name reported as not existing. `mmdm_gui --timeline-dump out.json --model M --viewport-dump vp.json` answers "unknown parameter: --timeline-dump" — the timeline's own parameter, rejected, because the viewport family claimed the parse first. A user who asks a valid question is told the question is malformed.

None of these is a missing feature. Each is what a hand-written parse per family produces.

**The ruling.**

- `--help` lists entries: name plus one sentence of user meaning. `--help <entry>` gives that entry's full parameter table. Together they are the complete help contract (ADR-0007's first note), and the same two-stage shape the command-line program already uses.
- Invoked with no arguments, the program opens the window. Double-clicking the executable must keep meaning that.
- The global flags are `--help`, `--version`, `--port <n>` and `--no-port`, and nothing else. Running a script is the `python` entry — a path plus trailing arguments — rather than a `--python` flag, because it says *what to do*, not *how to run it*.
- An entry that is called with a parameter it does not declare is **refused** (code 2, ADR-0024). Mutual exclusion needs no list of its own: "the other entry declares it" already expresses it, so the two hand-written lists of incompatible combinations go away together with the two parses.
- Entries are declared visible or internal. Internal means one thing only: it does not appear in `--help` or in a search. It is still callable, which is what the acceptance instruments need, and it still refuses what it does not declare.
- An entry's name, parameters, defaults, visibility, execution context and whether it needs an undo record are **declarations on the operator**, not text each front end writes for itself. The window's menus, the console, the control port and the command line read the same declaration.

**Why now.** Entry names and parameter names are a compatibility promise (ADR-0007), and the moment a script calls this program those names are public. There are no users yet: the surface can be changed now for the cost of changing it, and after the first script exists the same change is a break that has to be announced and absorbed. This is the only window in which paying a compatibility cost is cheap.

## Considered Options

- **Keep the flag families and document which family owns which name.** Cheapest, and the status quo in prose form. It cannot work: the meaning is decided by parse order, so no document can state it without also stating an order the user cannot see or control.
- **Fix the order and make it deterministic** — say, the timeline family parses first. That changes which bugs there are, not the class. A name still has three meanings, two of them now worse, and the next family added re-breaks the ones that were fixed.
- **Rename every family-specific parameter so that no name is shared.** It removes the ambiguity, but leaves three spellings for one concept, three places for the help to list, and the window/command-line asymmetry untouched.
- **Generate the help text from the registry but keep the hand-written parses.** The help then reads as one thing while the program does another, and the registry has no authority over the only thing that decides what actually happens. A copy with nothing behind it is the failure mode ADR-0018 is about.
- **Give each family its own subcommand namespace** (`--viewport`, `--gizmo`, `--timeline`). Names stop colliding, but the two programs stay shaped differently, an operator reachable from the window is still not reachable from the command line, and the parameter tables stay hand-written three times.

## Consequences

- **The window program and the command-line program stop being two different programs with a shared core.** They are one program with two front ends over one table (see the note ADR-0007 adds on interface text).
- **Renaming an entry is a breaking change**, governed like a file format. So is renaming or re-defaulting a parameter. A parameter shared by several entries has to be declared as a parameter group, so one name cannot acquire a second meaning in a second entry.
- **Internal entries stay callable.** The acceptance instruments keep working, and they keep the guarantee that an internal entry is registered, callable and refuses undeclared parameters exactly like a visible one — the guarantee that would otherwise rot the first time an instrument was needed.
- **A parameter no entry declares is no longer a silent no-op.** Today surplus arguments are quietly ignored; under this ruling they are refused, and refused means nothing was done.
- **The window entry's no-argument form is a compatibility promise too.** It is what double-clicking the executable means, and it is the reason the window is an entry rather than a default parameter set.
- **Product semantics: no.** Nothing here changes a byte of a physical product. What changes is which names the front ends accept and what they do with them.
