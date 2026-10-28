# MikuMikuDream Python API

Generated file: the packager renders it from the --api-json output of the window
program in this package (MikuMikuDream.exe), whose export is the one that reports every
layer this version has, so every name below is a name that binary really has. Do not
edit it - the next build overwrites it.

{{version}}
{{schema}}

## The module

The module is named mmdm and is embedded in both programs this package
ships, so a script runs with mmdm.exe -b --python script.py. Both entries take the
operator name as the only positional argument, the parameters as keyword arguments, and
both return the result dict with the operator name, ok and log.

Every script starts with import mmdm: the module is embedded in the program, so there is
nothing to install. The two-line script below is the shortest one that really runs:

```python
import mmdm
print(mmdm.invoke_operator("state")["data"]["frame"])
```

{{module_entries}}

### execute_operator
<!-- skill/execute_operator: how a call is written: the operator's name first, then its parameters as keyword arguments -->

execute_operator(name, **params) runs one operator with pure parameters: the path the command
line takes, and it needs no execution context, so it works in either program this package
ships. The operator's name is the only positional argument and every parameter is a keyword
argument, spelled exactly as that operator's own section below spells it (the parameter table
there, without the two leading dashes). A name that carries a dash therefore goes through a
dictionary: the parameter abc_selftest declares as --expected-file is passed as
**{"expected-file": "expected.json"}**. Each value is taken as the type that declaration
names: a str is that type's own spelling, and a native value of a kind the type takes is written
out for it (a bool for a switch is on/off, a list of numbers for a comma separated one), while a
value of any other kind is refused by name (InvalidParamsError) instead of being str()ed into
the parameter.

The answer is the result dict with the operator name, ok and log, plus data when the operator's
own declaration says its answer carries data. A refusal (nothing was done) raises one of the
exception types above; a run that happened but whose own judgement was no raises a RuntimeError
carrying that same dict in .result.

```python
import mmdm

# the name is the only positional argument; substeps is one of the parameters
# physics_selftest declares, and an integer there is passed as one
print(mmdm.execute_operator("physics_selftest", substeps=1)["ok"])
```

### invoke_operator
<!-- skill/invoke_operator: the same call through this front end's own session, and what an operator that cannot run here says -->

invoke_operator(name, **params) runs the same operator through this front end's own session
instead of the way that reads files: the way is a parameter of the call, and which parameters it
honours together with whether the context is enough are both settled before anything runs. It is
what a session is driven with - the
window's console, the script entry and the control port all end up here - so the operators that
only exist on a session (the session's own actions, and the readings that name it) answer
through it, and the headless entry has no such entry for those names. The name and the
parameters are passed exactly as above.

It needs an execution context. A front end with no window, or one whose session cannot run that
operator, is refused by name (ContextRefusedError) with the operator's own one sentence about
what is missing, and nothing is executed. An operator that has no interactive entry at all
raises a RuntimeError saying so instead: this front end offers execute only for it, which is
exit code {{exit_code:NoInvoke}} rather than a refusal.

```python
import mmdm

# drive this front end's own session through its operators: set the frame, then
# read it back from the answer the session gives
mmdm.invoke_operator("set_frame", frame=7)
print(mmdm.invoke_operator("state")["data"]["frame"])
```

### Exit codes

One table, every front end: the code a caller reads does not depend on which front
end produced it. The name in each row is how this table calls that code: match on it when
you would rather not remember a number.

{{exit_codes}}

### Refusals

A refusal means nothing was done: no file, no output directory, no edit, no undo
record. Each refusal is an exception type whose exit_code is the code below, whose
text is the same line the command line prints, and whose result is the same ok=false
result. An uncaught refusal ends the process with that code; a caught one leaves the
exit code to the script.

{{module_refusals}}
{{window_module}}

## The window's module

This package ships two programs: mmdm.exe, which has no window, and MikuMikuDream.exe, which is
the one with a window. Both hold the module above; the window program holds a second module
beside it, mmdm_gui, and that is the layer that asks the person something and waits for the
answer. This document is rendered from the window program's export, so it is the copy that
reports both layers: a program with no window reports the first and leaves this one out entirely
(absent means "this version has no such layer", not "it is here with nothing in it").

{{gui_entries}}

### ask_choice
<!-- skill/ask_choice: asking the person one question out of the answers you pass, from a script inside the window -->

ask_choice(question, options) -> str asks the person one question whose answers are the ones in
options, and returns the one that was chosen. The answer is fed by whatever drives this front
end: an armed answer queue is read first, and otherwise a session whose window is a real one
this platform can draw in asks the person in that window - the same queue and the same checking
the window's own question goes through. Nothing is guessed and nothing is defaulted: an answer
that is not one of the ones you passed is refused by name (ContextRefusedError), and so is a
call made where this execution has no window layer to ask in. A question with an empty list of
options is a ValueError instead: that question cannot be answered at all.

```python
import mmdm_gui

print(mmdm_gui.ask_choice("Save before quitting?", ["save", "discard", "cancel"]))
```

### ask_path
<!-- skill/ask_path: asking the person for a path, the way the window's own file dialog does -->

ask_path(kind) -> str asks for one path the way the window's own file dialog does: kind names
one of the kinds of dialog this window has, and a name that is not one of them is refused by
name, with the kinds this version declares spelled out in that refusal. The answer comes from
the same source the window's own dialogs read, and the path is checked by the same code they go
through, so a file that is not there, or a directory that cannot be written into, is refused by
name instead of being half-used. Nothing is guessed when there is no answer.

```python
import mmdm_gui

print(mmdm_gui.ask_path("save-project"))
```

A refusal from that module is one of the exception types below, and it means the same thing:
nothing was done, and the same exit code comes back.

{{gui_refusals}}
{{end_window_module}}

## Reading an answer

An ordinary answer carries the session's state and nothing else that costs something: the digest
of the session's edit data, the bytes of the product the model a request names would write back and
their sha, the identity of the batch the viewport would upload, the readings the window's panels
hold, and how long each phase of the work has taken so far are absent from it. They appear only
in the answer to a request that names them: mmdm.invoke_operator('evidence')['data'] produces the
product of the model that request named - which model it is by position and by identity, how many
bones it has, the byte count and the sha of those bytes, and how many bone, morph and camera keys
are in them (a model's product carries no camera key: the scene's camera track is the scene's, and
a request that names no model means the current one) - and mmdm.invoke_operator('appearance')['data']
produces the identity of the batch it would upload (a few counted cells, not a digest), that
batch's content digest, the frame it is for, and its vertex and index counts, and the readings the
panels hold, the phase accumulations and the window's own readings are the control port's own
on-demand blocks (the widgets request, the phases request and the window request - the last of the
three is served only by a front end that declares that layer). A cell a request did not name is
absent too - not an empty value and not the copy of an earlier answer, because an answer says what
the session answers now - so do not guess when a cell will be there: name it.

The session's own state has no cell that says whether a window is there: having a window is the front
end's own fact and not the session's, so a front end that has no such layer leaves the module section
above out entirely and serves none of that layer's requests.

## The two previews

Which of a session's two previews a reading comes from is the mode the session is in, and the two
are not interchangeable. The real-time preview is the one you look at: the world continues from
the state it has and no scrub resets it, so it is what the person editing sees, and a reading
taken there is not reproducible. The export preview is the one delivery and criteria read: the
world runs from the start frame to the frame you ask for, so the same reading comes back bit for
bit. The shortest path to a reproducible reading is therefore to switch the session to the export
preview first and then ask for it.

That mode is a cell of the session's own state, and three entries say it the same way: the entry
parameter --preview declares it when the session is opened, the operator set_preview sets it (it
sets the value it is given and never toggles, and a name that is not one of the two is refused by
name instead of falling back to the default), and the window's View menu carries that same
operator. A session whose window is a real one this platform can actually draw in opens in the
real-time preview; every other session, and so every headless session, opens in the export
preview.

Switching to the export preview is synchronous and the operator answers when the work is done:
the session rebuilds the world and runs it from the start frame to the frame the session stands
on, pre-roll included. That is what a caller is waiting for, so nobody has to read a picture that
has gone quiet. Switching back to the real-time preview pays none of that: the world carries on
from the state it has, and going there and back leaves the export preview's readings exactly where
they were.

Editing means the same thing in both previews: the same edit writes the same bytes, bit for bit,
so the real-time preview cannot reach the product - delivery and the bake read the export preview,
and that holds whatever the session's own screen is showing. The other operator here is
reset_physics: it discards the world's history and reseeds the world on the frame the session
stands on, then carries on. It does not touch the motion, it does not move the frame number, and
it is not an edit, so it leaves no undo entry. It does something only in the real-time preview,
and is refused by name elsewhere.

## Operators

One section per visible entry. An internal entry (an acceptance instrument) is
registered and callable, but it is not listed here and not in --help.
<!-- values/open: (any value) -->
{{operators}}
