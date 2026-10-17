# 0026 help, README and the Python API doc share one machine-readable source (the registry)

**Status:** Accepted (2026-10-03)

The operator registry gains **one machine-readable exit**, and help, the README and the documentation of the embedded Python module are all rendered from it. None of the three is written by hand.

The exit is read-only and has no side effects: it does not run an operator and does not write a file, the same family as the version line. It reports a version plus, for every registered operator, its name, a one-sentence summary, its parameters (name, whether it is required, whether it takes a value, its help), whether it is visible, and whether it needs an execution context.

**The three candidates.**

1. **Add a machine-readable exit.** One new read-only answer, read by whatever renders the documents.
2. **Parse the human text.** Recover the sets by reading the rendered help and the README.
3. **Generate from the C++ sources.** Read the operator declarations out of the sources at build time.

**Why the first one.** The registry already *is* the single declaration; the exit only makes it readable by something that is not the C++ itself, so a renderer reads exactly what the executable answers, the same answer from the same binary that was just built.

Parsing human text can only recover what somebody remembered to type. Its failures are silent and its successes are luck: a missing entry in the prose is indistinguishable from an entry that does not exist, and it also makes the prose the master, so a wording change becomes a schema change. Generating from the C++ sources replaces that with a second parser of C++ that has to be kept in step with the compiler forever, and it still does not decide the two things a document most needs, whether an entry is visible to a user and whether it needs a session, because those are decisions the registry makes, not text the sources contain. Candidate 2 answers "what did the author write down" and candidate 3 answers "what does the code declare"; only candidate 1 answers "what does the program actually have".

**Rendering rules, so that a rendered document is a product and not a log.** It carries no generation timestamp, no absolute path, and no second copy of the version literal, so the same build renders it byte for byte and it can go into the portable package without making the package irreproducible. The packager consumes the exit of the binary it has just built and writes the documents into the staging directory, where they enter the package manifest and the two-way check against the deployment whitelist. A rendered text directory gets its own deterministic line-ending rule rather than a repository-root wildcard (ADR-0016).

**Why now.** The embedded Python module ships to users with no first-party documentation at all. Nothing in the repository generates any and the package carries none. The help, the README and that documentation are three hand-maintained copies of one declaration that nothing keeps in step with the code. Adding the exit is cheap while the registry is still being written; once the three copies are published, making them generated is a break for anyone who reads them as prose, and they will already have drifted. This is the only window in which paying a compatibility cost is cheap.

## Considered options

- **Add a machine-readable exit.** Chosen, for the reasons above.
- **Parse the human text.** Rejected: it makes the prose authoritative, it fails silently, and it cannot recover a declaration nobody wrote down, which is the exact defect this decision exists to remove.
- **Generate from the C++ sources.** Rejected: a second parser of C++ that must track the compiler, and it still has to invent the visibility and the context requirement that only the registry decides.
- **Have the packager run the help and scrape the rendered text.** Cheaper than a new exit, and it returns the same answer as candidate 2, since the rendered help *is* the human text, with one stage of parsing instead of two.
- **Hand-write the Python API documentation and rely on review to keep it true.** The status quo with one more document attached, which is how a shipped module ends up with no documentation worth reading.

## Consequences

- **Adding an operator makes the documentation grow without anyone remembering to add it.** The failure mode inverts: the cost of forgetting moves from a silent drift to a visible omission.
- **A second place that states an operator or parameter name becomes a defect**, because there is now a machine-readable answer a reader can be sent to instead.
- **A rendered document must not be edited in place.** An edit is overwritten at the next build, which is exactly why the human wording it renders has to be written where the registry is.
- **Nothing here pins prose.** What is judged is the exit's contents and the two-way equality between the sets the help renders and the sets the registry declares; ADR-0018 still holds, because no criterion reads a document's wording. A rendered document that drifts cannot be rescued by a criterion that greps it.
- **The portable package gains files.** The package is itself a product, so its contents change; what the files mean does not, and the two-way deployment whitelist has to move with them or the "nothing in the package is unexplained" check goes red.
- **The spelling of the exit is fixed by the change that implements it.** This decision fixes that there is exactly one such exit and what it must carry, not what the flag is called.
- **Product semantics: no change to any physical product.** PMX, VMD, ABC and manifest bytes are untouched; the growth is in the package's file list.

## Addendum (2026-10-14): the prose source beside the renderer, and what it may carry

Each of the three documents this package ships splits its input in two: the machine-readable exit on one side, and a **prose source that sits beside its renderer** on the other. The three are the Python API document, the skill and the control-port document. The exit carries every name and every number those documents show; the prose source carries the skeleton, the sentences the exit cannot give, and the examples that have to run.

That arrangement holds on one condition, and the condition is now a criterion instead of a convention: **a prose source writes no name and no number of its own.** A prose source carries a name or a number as a marker the renderer resolves against the exit, either `{{name}}` alone on a line where a whole passage is rendered or `{{kind:key}}` inside a sentence, and a marker whose key the exit does not report is an error that names that key. Four criteria hold each prose source to this: its `## ` headings are the section table its own renderer pins (same sections, same order), it carries no digit outside a marker, it carries no table row, and it writes no name the exit declares between backticks. The set of names is built out of the exit, so there is no hand-written list to drift. Those four live in one implementation, read by all three prose sources and by the three renderers that render and judge them.

A fenced code block is the one exception, and it is bounded. An example's value is that it really runs, and a criterion feeds those lines to the program unchanged, so the digits and the code names inside it are judged by that execution and not by the shape criteria. A fence that is never closed is red, so the exception cannot quietly grow past the block. A digit or a declared name on a prose line is still red, and that criterion names the line and the name.

This still pins no wording: what is judged is where a name or a number came from, not how the sentence around it reads. What it buys is the one sentence the exit cannot state about itself: every name and every number in those three documents was read from the binary shipped beside them, because a prose source has no other way to carry one.
