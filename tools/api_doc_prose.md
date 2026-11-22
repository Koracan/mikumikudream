# MikuMikuDream Python API

Generated: the packager renders it from the --api-json export of the window program in this package
(%gui), so every name below is one that binary really has. Do not edit it. The next
build overwrites it.

{{version}}
{{schema}}

## The module

The module is named {{module:mmdm}} and is embedded in both programs this package ships, so a script
runs with %cli python script.py and nothing needs installing:

```python
import mmdm
print(mmdm.invoke_operator("state")["data"]["frame"])
```

{{module_entries}}

### invoke_operator
<!-- skill/invoke_operator: the same call through this front end's own session, and what an operator that cannot run here says -->

`{{module_entry:invoke_operator}}(name, **params)` is the entry every operator is called through, and every front end ends up in it.
The operator name is the only positional argument; parameters are keyword arguments spelled as that
operator's own section below spells them, without the leading dashes. A name that carries a dash
therefore goes through a dictionary: `**{"output-dir": "build/fixtures"}`. A parameter takes the real
type its declaration names: a str for text, an int for integer, an int or a float for number, a bool
for switch, a list or a tuple of numbers for integers / numbers, and a dict from channel name to four
numbers for curves. Text is not a spelling of another
type: a switch is True or False and never the word for one, and a list parameter takes a list of
numbers and never one comma separated string. A channel map takes only the channels its parameter
declares, and each of them exactly four numbers. None means the parameter is not given at all, which is
allowed for an optional one, and a value of any other kind is refused by name (InvalidParamsError)
instead of being converted or str()ed into the parameter. The answer is the result dict: ok, data,
and error (empty when ok).

Which parameters are honoured and whether this session can run the operator are both settled before
anything runs: a front end with no window, or one whose session cannot run that operator, is refused
by name (ContextRefusedError) and nothing is executed.

```python
import mmdm

# drive this front end's own session through its operators: set the frame, then
# read it back from the answer the session gives
mmdm.invoke_operator("set_frame", frame=7)
print(mmdm.invoke_operator("state")["data"]["frame"])
```

### scope
<!-- skill/scope: the door a function opens when the script that made it has already returned -->

`{{module_entry:scope}}()` holds one operator door open for as long as its block runs, so the calls inside it land
on the session this front end holds exactly as a script's do; a function called after the script returned - a
timer's callback - reaches that session through it. A scope inside a scope reuses the door already open and puts
back the session it found.

```python
import mmdm

with mmdm.scope():
    mmdm.invoke_operator("set_frame", frame=7)
```

### command
<!-- skill/command: one function that opens a door of its own and says its failure once -->

`{{module_entry:command}}(function)` answers a function that runs in a scope of its own, wherever it is called from.
A failure of it is said once by the front end this run has: a refusal in its own bare words, and any other exception
as one `failed:` line with the traceback on stderr. A function that returned says nothing, and no exception reaches
its caller.

```python
import mmdm

@mmdm.command
def advance():
    mmdm.invoke_operator("step_frame", frames=1)
```

### Exit codes

One table for every front end: match on the name column instead of remembering a number.

{{exit_codes}}

### Refusals

Nothing was done whenever the answer is not ok: no file, no output directory, no edit, no undo record.
Where it was decided is what the number says, and the table below is the only place that spells
one of them:

```
the call never ran           -> the named refusal rows of the table
the call ran, answered false -> the judged-no row, a plain RuntimeError
```

Both carry the same result dict, the message is the error, and exit_code is the number the
command line returns. Uncaught, it ends the process with that code; caught, it leaves the exit
code to the script.

{{module_refusals}}

## Reading an answer

An ordinary answer carries the session's state and none of the readings that cost something.
Whether a window exists is the front end's fact, so a front end with no such layer
has none of that layer's operators either. Calling one there says this version has no such name,
which is not a refusal and serves none of its requests.

### The answer one call hands back

An operator call returns a python dict.

```python
{"ok": True, "data": {"frame": 7}, "error": ""}
```

ok is true when the call ran and judged yes, and false when it refused or failed. data is the object
this call wrote: one dict, empty when the call carries no facts, and its keys are the data line of that
operator's section below. error is why the answer is not ok, and it is empty when ok. Those three are
the whole answer: no log, no echo of the operator name, nothing to parse.

### The data line of one operator

Every operator's section below ends with one line that spells the data cell of that answer:

```
data: {frame:int, pixel:{x:number, y:number}, items:[{name:string, enabled?:bool}]}
```

The type names are a closed set: int, number, bool, string, list and object. A name followed by a question mark may be absent from an answer; every other name
is always written.

## The two previews

Which preview the session is in decides what a reading means, and the two are not interchangeable. The
real-time preview is the one a person looks at: the world continues from the state it has, so a
reading taken there is not reproducible. The export preview runs the world from the start frame to the
frame you ask for, so the same reading comes back bit for bit. Switch the session there before
reading anything you want to compare.

That mode is a cell of the session's own state, and three entries say it: the entry parameter
{{parameter:preview}} when the session opens, {{operator:set_preview}} (it sets the value it is given
and never toggles; a name that is not one of the two is refused), and the window's View menu. A
session whose window is a real one this platform can draw in opens in the real-time preview; every
other session, and so every headless one, opens in the export preview.

Switching to the export preview is synchronous: the operator answers once the session has rebuilt the
world and run it from the start frame to the frame it stands on, pre-roll included, so a caller never
has to read a picture that has gone quiet. Switching back pays none of that, and going there and back
leaves the export preview's readings exactly where they were.

Editing means the same thing in both: the same edit writes the same bytes, bit for bit. Only the
export preview reaches the product. Delivery and the bake read it, whatever the window is showing.

## PySide6

The Qt bindings this program is built against travel with it, so a script imports `PySide6` and gets the program's
own Qt rather than a second copy of it. The program has one application object, and a script runs on the thread that
draws, so a modal box it opens is answered before the script goes on.

The window is the scene this program draws, a `QQuickWindow` and not a `QWidget`: the widget-side lookups find
nothing, and a dialog stands over it by naming that window its transient parent. `mmdm_dialogs` holds the question
shapes this program itself asks, worded through `mmdm_i18n.tr`; it stands them over the scene already and gives up
where nobody could answer.

```python
import mmdm
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QMessageBox

scene = next((window for window in QGuiApplication.topLevelWindows() if window.isVisible()), None)
box = QMessageBox()
box.setText("Move the playhead to the start frame?")
box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
if scene is not None:
    box.winId()
    box.windowHandle().setTransientParent(scene)
if box.exec() == QMessageBox.Yes:
    mmdm.invoke_operator("set_frame", frame=mmdm.invoke_operator("state")["data"]["start_frame"])
```

A run on the headless platform draws the same scene and shows it to nobody, so a modal there waits for an answer that
never comes; the window program's python gesture starts on that platform unless one was named, and the command-line
program has no application object at all. Work a timer hands back after the script returned reaches the session
through `{{module_entry:command}}`.

## Operators

One section per visible entry. An internal entry is registered and callable, but this document does not
list it: what a build keeps to itself is not a part of this promise.
<!-- values/open: (any value) -->
{{operators}}
