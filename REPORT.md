# Report: the phase table as a reading operator

## What moved

The table itself stays where it was (`src/session/phase_ledger.cpp`: the accumulator,
`phase_totals_json()`). What is new is a reading operator that answers it:

- `src/session/phases_operator.cpp` — `make_phases_operator()`: the name `phases`,
  visibility `Internal`, the headless way only, a reading, the answer carries data, no
  parameters, no context requirement. Its answer's data half is the very document the port's
  request has always carried (`phase_totals_json()` is called in exactly one place: there).
- `src/session/phase_ledger.h` — `kPhasesOperatorName` is the one place the name is written;
  the operator and the port's reader both read it.
- `src/session/session_operator_list.cpp` — the factory is in the session module's list.
- `src/control/control_port_declaration.cpp` — `read_the_phases()` no longer builds the
  document itself: it asks the operator (`call_operator(kPhasesOperatorName, Params{}, ...,
  Way::Execute)`) and hands its `data_json` back. An answer that did not run is the empty
  string, which is the port's existing "this block cannot be read right now" refusal. The
  shape of the port's answer is unchanged (the same JSON, byte for byte).

`mmdm phases` (the command line) and `mmdm.execute_operator('phases')` (the module entry)
reach that operator directly; the port's `phases` request is its second entry.

## One registration place or two?

One, and it is the session layer's. `src/registration/registration.cpp` holds the one table of
operator modules (`operator_modules()`, where `{"session", session_operators}` already sits),
and both hosts call the same `install_the_operators_or_stop()` from their own
`main()` (`src/cli/main.cpp` and `src/gui/main.cpp`). So the operator is installed once for
the background host and once for the window host, from one place, and nothing about it is
declared per host. That is also why it belongs in the session layer: the ledger is a fact of
the process, not of a window, and `mmdm_session` is linked by both programs. The window
program adds nothing to it.

## Criteria

`tests/test_382_the_phase_table_is_a_reading_operator.py` (fast tier, one window launch):

- both hosts (a window program with its control port, and a background host the module starts
  itself) read the table three times in one process: the port's own `phases` request, then
  `mmdm.execute_operator('phases')` inside a script, then the port's request again;
- the module entry answers on both hosts, every phase is there, and each reading is the same
  two cells (a call count and a total in milliseconds);
- the two entries name the same phases and carry the same cells per phase;
- one ledger behind both entries: where the port's own two readings agree (the ledger stood
  still around the script), the module entry has to carry exactly that number; where they
  moved, the module entry has to fall between them. A second accumulator, or a second source
  of the table, breaks this;
- counter-proof, arithmetic over those readings: a reading pushed above both port readings,
  and a table with one phase dropped, both go red and name the phase;
- the third acceptance line, without a window: the machine-readable exit reports `phases` as
  internal, a reading, and data-carrying; `mmdm --help` does not list it; the internal
  operator list renders a section for it and the public Python API document does not
  (both rendered from that exit with `tools/api_doc_internal.py` / `tools/api_doc.py`);
  counter-proofs: a help listing that carries the name, and an exit that calls it visible,
  both go red and name it.

Four criteria outside the new module met this change and were adapted, each by naming the
new entry (or by generalising the shape that assumed there was nothing new):

- `tests/test_122_operator_answer_carries_data.py` — its `EXTRA_DECLARERS` table is the
  deliberate list of operators that declare the data half without being session actions; a new
  declarer has to be named there with a reason, so `phases` got one row.
- `tests/test_32_invoke_identity.cpp` — the same shape for the internal half: the
  `want_internal` list is the one place that says which entries are internal, so `phases`
  was added to it (and the comment now names the third family: the session layer's own
  readings).
- `tests/test_27_invalid_params_exit_code.py` — `HelpSurfaceTest` claimed every internal
  entry's parameter table is non-empty, which is a premise about `phases`: a reading with no
  parameters has an empty table and that is the honest table. The premise became the fact it
  was standing in for — the help page's parameter rows equal the parameter names the
  machine-readable exit declares for that entry (empty on both sides here) — and
  `internal_invocation` got the entry's (empty) invocation so the "still callable by name"
  arm still runs it.
- `tests/window_ledger.py` — the new module starts the window program, so it got the one
  window cold-start budget and the host-distribution reason the test machine requires.

None of those four changed what it judges; each one had to be told about one more name, or
had its shape read off the product's own declaration instead of assuming a non-empty table.

## What the criteria cannot judge

"One implementation, not two aligned copies" is a fact of the call graph: the port has one
call site, and no reading tells a correct call apart from a byte-identical copy driven off the
same ledger within the same request. The criteria therefore judge the observable consequence
(one accumulating ledger, the same names, the same two cells) and not the source text; the
structural half is the single `read_the_phases()` call site.

## Left as it was

The port still declares its `phases` request and its `phase_fields` block: this ticket adds
the operator and makes the port its second entry, and removing the port's own declaration is
the clean-up ticket's work. Both entries answer the same document today.
