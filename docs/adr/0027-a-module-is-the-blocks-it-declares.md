# 0027 a module is the blocks it declares; the runner schedules them

**Status:** Accepted (2026-10-05)

The scheduling unit of a run is no longer the module. A module may declare that its cases
partition into **blocks**, and the runner dispatches each block as its own work item, in its
own process. A module that declares nothing is one block, and its execution is byte-for-byte
what it was before this decision.

**A module declares independence, never a schedule.** The declaration says which of its cases
may overlap and which must share a process. It does not say how many processes to use, when to
start one, or how to fill `-j`. Those stay with the runner, so that changing the machine's job
count never changes which case runs in which process.

## The contract

The declaration lives in the module's own source: one structured marker line plus one
module-level function that returns the **complete** partition. A module writes:

```python
# BLOCK-MODULE: block_partition

def block_partition():
    return (
        block("refusals", "these cases only parse names; their product paths do not intersect"
                         " and they share no mutable state",
              RefusalTests.test_a, RefusalTests.test_b),
        block("window", "this one really opens a window; product path is its own",
              WindowTests.test_c),
    )
```

Four properties of that shape are load-bearing:

- **The runner carries no roster.** The marker is only how the runner knows *whom to ask*.
  Missing marker means not split, which is the always-safe direction: it is the opposite of a
  table whose missing row means unbounded. The budget table needs a table for exactly that
  reason; this one must not have one, because a stale roster here would schedule cases that
  nobody re-checked.
- **Block members are method references, not a written roster of case names.** `block()` takes
  `ATests.test_x` and derives the id from that one object. Renaming or deleting a case then
  blows up at the declaration instead of rotting silently, and the derived id is the same
  string `unittest` gives that case — so "the union is every case of this module" is an
  equality between two views of the same fact, not between two spellings.
- **Both halves of the declaration are judged.** A marker with no function, and a function with
  no marker, are each named. A half-written declaration is a declaration nobody would act on,
  and the failure mode of each half is silence: the module silently stays unsplit.
- **The declaration function must be pure and cheap.** It runs in the planning phase, before
  anything is measured, so a process launch or a file write there pollutes the site the run is
  about to measure. That is checked by counting launches and writes on their real seams, not by
  trusting a convention.

The parent validates the partition and names whichever rule failed: every reference resolves,
the union is exactly the module's cases, blocks are pairwise disjoint, every reason is non-empty,
every block name is non-empty and unique. **Any failure records that module undetermined and
names the rule.** Its cases still run — all of them, as one block, exactly like a module that
declares nothing. Voiding the verdict is the consequence; skipping the run is not.

Each block's worker recomputes the partition and compares it with the one the parent planned.
The parent and every worker must agree verbatim on how many blocks there are and what each
holds. Drift means the declaration depends on run-time state, which makes "which cases does
this block run" a coin flip; it is red and named, never quietly accepted.

**A block's contract is its member set, not the order the members are written in.** The worker
runs the cases in unittest's collection order, and order is not the declaration's to decide, so
the two orders routinely differ for a completely correct declaration. Only a real difference in
membership counts: a case the block ran that is not its own (it ran another block's), or one of
its own it did not run. Both are named case by case. The same holds for the drift fingerprint,
which sorts each block's members before hashing them — otherwise a declaration that happens to
return them in a different order each call (iterating a set does this) would be reported as
drift, when order has no effect on which cases the block runs at all.

## Scheduling

A plan item is `(module, block)`. Blocks are tasks in the **same** work pool, so peak
concurrency is still bounded by `-j` alone, while the block count is fixed by the declaration
and does not follow `-j`. That separation is what keeps `-j 1` and `-j N` line-for-line
equivalent after normalisation: the knob changes how many blocks are in flight, never which
process a case belongs to.

A crash or a timeout destroys **one block**: its cases are named unknown one by one and the
other blocks finish normally. Before this decision a crash destroyed a whole module, which was
the correct granularity when a module was the smallest schedulable thing and an overreaction
once it was not.

The cold-start budget is summed **across a module's blocks**. Block count does not change what
a budget means — the module is still the thing that is budgeted — so going over voids the
whole module's verdict, the same shape as before.

## This revises an earlier decision

It revises solution item 3 of `.scratch/test-suite-runtime/spec.md` ("one module one process,
dynamically claimed, **the module is not split**") and the same item in
`.scratch/test-suite-runtime/issues/03-parallel-one-process-per-module.md` ("dynamic claiming
(whoever is free takes the next module), **the module is not split**").

The reasoning behind that decision was *cross-module* environment leakage and *crash containment
at module granularity*. Neither has anything to do with parallelism **inside** a module: the
leakage argument is satisfied by each block running in its own fresh process, which is strictly
more isolation than one process per module gave. What the decision could not express was "these
cases in this module are independent of each other", and measurement shows that is exactly where
the whole run's wall clock goes: the single longest module was the whole run's tail, and it was
the only one, so from a point in the run most of the machine sat idle waiting for it. That
remains a real cost, and it was the reason the module could not be split before.

## Considered Options

- **Keep one process per module forever.** The status quo. It is the right answer when you cannot
  say which cases are independent, and it was the right answer when nobody had said it. It
  cannot be right for a module whose cases provably do not share a product path.
- **Let the module say how many processes to use.** It would move scheduling policy into the test
  code, where it is re-decided by every module and never reviewed globally. It also breaks
  `-j`: the block count would become a function of the job count, and `-j 1` and `-j N` would
  no longer be comparable.
- **Split the big cases into several smaller cases instead.** Cheaper in mechanism and it does
  not help here: the expensive arm is hundreds of independent readings inside one case, and
  splitting them into cases would multiply process overhead without making the whole run shorter.
  The two are not exclusive; this decision makes that option available per case instead of
  per module.
- **Guess the split in the runner** (by measured duration, by class, by naming convention). A
  guess is invisible in review and wrong exactly when it matters. The independence property is
  the author's to state, and stating it is cheap.
- **Schedule inside the case** — threads or a sub-runner inside one test process. It reaches the
  same wall clock with a much larger mechanism cost, loses per-case verdicts, and makes a hang in
  one probe take the case with it instead of naming one block.
- **A table in the runner, like the tier and budget registries.** Those tables are lists of
  *exclusions* or *limits*, where a missing row means something dangerous. A block roster is the
  opposite: a missing row means "do not split", which is safe, and a stale row would schedule
  cases the author never grouped. So the roster stays with the module, and only the marker
  crosses the boundary.

## Consequences

- **The parent still imports no test module.** Planning runs in a child process and the parent
  reads its output, so a declaration that crashes, hangs or is impure is named without taking
  the run's parent process down. The property `count_worker()` exists for still holds.
- **One property of the old contract is deliberately weaker.** "One module, one process" becomes
  "an undeclared module is exactly one process; a declared one is its declared blocks, each with
  its own pid". The direction of the relaxation is only *more* processes, never fewer. The
  criterion now pins the surviving half explicitly.
- **The result file changed shape, and that is a contract change.** Each block gets one
  `[BLOCK]` row (module / block name / pid / rc / elapsed / case count) replacing the
  `[WORKER]` row, since a process is now a block and the old row's information is a subset.
  The `[MODULE]` row loses its elapsed field — with blocks running in parallel a module's elapsed
  is not a duration any more, not a max, a span or a sum — and gains a block count instead.
  Both files are still produced by one recorder, with symmetric fields.
- **Module-level elapsed is no longer answerable, per-block elapsed is.** Readers that asked "how
  long did this module take" now read the block rows; that question has no honest module-level
  answer any more.
- **A declaration costs every module author nothing if they write nothing.** No marker, no
  import, no new file, no new command-line surface.
