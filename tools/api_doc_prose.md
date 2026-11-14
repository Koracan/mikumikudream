# MikuMikuDream Python API

Generated file: the packager renders it from the --api-json output of the window
program in this package (MikuMikuDream.exe), whose export is the one that reports every
layer this version has, so every name below is a name that binary really has. Do not
edit it - the next build overwrites it.

{{version}}
{{schema}}

## The module

The module is named mmdm and is embedded in both programs this package
ships, so a script runs with mmdm.exe python script.py. It takes the operator name as the
only positional argument, the parameters as keyword arguments, and returns the result dict
with the operator name, ok and log.

Every script starts with import mmdm: the module is embedded in the program, so there is
nothing to install. The two-line script below is the shortest one that really runs:

```python
import mmdm
print(mmdm.invoke_operator("state")["data"]["frame"])
```

{{module_entries}}

### invoke_operator
<!-- skill/invoke_operator: the same call through this front end's own session, and what an operator that cannot run here says -->

invoke_operator(name, **params) runs one operator through this front end's own session: which
parameters it honours together with whether the session is enough are both settled before
anything runs. It is what a session is driven with - the window's console, the script entry and
the control port all end up here. The operator's name is the only positional argument and every
parameter is a keyword argument, spelled exactly as that operator's own section below spells it
(the parameter table there, without the two leading dashes). A name that carries a dash
therefore goes through a dictionary: a parameter declared as --output-dir is passed as
**{"output-dir": "build/fixtures"}**. Each value is taken as the type that declaration names: a
str is that type's own spelling, and a native value of a kind the type takes is written out for
it (a bool for a switch is on/off, a list of numbers for a comma separated one), while a value of
any other kind is refused by name (InvalidParamsError) instead of being str()ed into the
parameter. What one call hands back, key by key, is under Reading an answer.

A front end with no window, or one whose session cannot run that operator, is refused by name
(ContextRefusedError) with the operator's own one sentence about what is missing, and nothing is
executed.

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
end's own fact and not the session's, so a front end that has no such layer has none of that layer's
operators either - calling one of them there says this version has no such name, which is not a
refusal - and it serves none of that layer's requests.

### The answer one call hands back

```python
{"operator": "state", "ok": True, "log": ["[OK] the session stands on frame 7"], "data": {"frame": 7}}
```

operator is the name the call was made with, filled in by the module and not read out of the
answer. ok is true when the call ran and judged yes, and false when it refused; log is this run's
own account, one line per thing it did, and a refusal puts its one line there. data is the one key
that may be missing: it is the answer's reading parsed when that reading is one JSON object, and a
refusal - whose reading is a sentence - hands the same dict over without it.

### The data line of one operator

Every operator's section below ends with one line that spells the data cell of that answer:

```
data: {frame:int, pixel:{x:number, y:number}, items:[{name:string, enabled?:bool}]}
```

The type names are a closed set - int, number, bool, string, list and object - and nothing else is
written there. A name followed by a question mark may be absent from an answer; every other name
is always written. Braces are an object and the keys inside them belong to it; brackets are a list,
whose elements' keys stand inside the brackets when those elements are objects, and stay empty when
they are plain values. Every level is spelled, so that line is the shape itself and not a summary of
it. An operator whose answer carries no data cell renders (no data cell) there instead, and an
element's keys are only asked for when an answer really wrote an element, because an empty list
writes none.

That line comes from the operator's own declaration, so a key it names is a key that answer writes
and a key it does not name is not one. An answer that a script's own line handed back has no key
any declaration can name, and its line says that in place of the keys.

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
registered and callable, but this document does not list it.
<!-- values/open: (any value) -->
{{operators}}
