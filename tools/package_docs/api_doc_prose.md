# MikuMikuDream Python API

Generated from this mmdm_gui's --api-json; every name comes from that binary. Do not edit; the next build replaces it.

{{version}}
{{schema}}

## Calling from Python

Both programs embed {{module:mmdm}}. Run a script with either executable's python subcommand (see --help); README.txt covers the package.

{{module_entries}}

### invoke_operator
<!-- skill/invoke_operator: the one entry that calls an operator, and the Python type each parameter takes -->

`{{module_entry:invoke_operator}}(name, **params)` is the only entry that calls an operator. Pass the name positionally and each parameter by keyword, without the leading dashes shown in its section.

Match the table's type: text to str, integer to int, number to int or float, switch to bool, integers or numbers to a list or tuple of numbers, texts to a list or tuple of str, and curves to a dict whose keys are declared channel names and whose values are four-number lists.

```python
import mmdm

mmdm.invoke_operator("set_frame", frame=7)
print(mmdm.invoke_operator("state")["data"]["frame"])
```

### scope and command
<!-- skill/scope and command: keep the operator door open for code that runs after the script returned, and report a command failure once -->

`{{module_entry:scope}}()` keeps the operator door open while its `with` block runs. A script has one for its whole run; code that runs after it returned - a timer callback - needs a scope of its own before it can call an operator. A scope inside a scope does not open a second one; closing the inner one leaves the outer one open.

`{{module_entry:command}}` runs a function in a scope of its own and hands back its value. A failure is reported once by the front end; the wrapper returns None, so no exception reaches the caller.

```python
import mmdm

with mmdm.scope():
    mmdm.invoke_operator("set_frame", frame=7)

@mmdm.command
def advance():
    mmdm.invoke_operator("step_frame", frames=1)
```

### Answers and failures

A successful call returns exactly:

```python
{"ok": True, "data": {"frame": 7}, "error": ""}
```

ok is true when the call ran and judged yes, false otherwise. data is what the call wrote, empty when it wrote nothing; its keys are the operator's `data:` line.

Exit codes:

{{exit_codes}}

Refusals:

{{module_refusals}}

## The front end

### Availability and previews

Window-layer operators exist only where a window exists. Calling one elsewhere reports no such name rather than refusing the context.

Export preview is for readings you compare: it replays from the start frame to the requested frame, bit for bit. Real-time continues from current state and is not reproducible.

A drawable window opens in real-time; every other session, including a headless one, opens in export. For scripts, {{operator:set_preview}} sets the session's preview.

Editing writes the same bytes in either preview. Only export preview reaches the product: delivery and bake read it regardless of what the window shows.

### Qt scripts

Only the GUI program links Qt.

The package ships PySide6, so a script's `import PySide6` gets the program's Qt and not a second copy. There is one application object, and scripts run on the drawing thread; a modal dialog therefore blocks the script until answered.

The scene is a QQuickWindow, not a QWidget. Give a dialog the visible scene as its transient parent. mmdm.dialogs provides the program's question shapes, translated through mmdm.i18n.tr and already parented to the scene; it gives up where nobody can answer.

### sys.path
<!-- skill/sys.path: the search path of the one interpreter, the directories this run puts on it, and a change that outlives its script -->

One interpreter serves every script of a run and is not restarted between them, so `sys.path` is one list with no fresh copy per script.

The program puts two directories of its own on that list: `python_scripts` beside the executable (when the data root is another directory, its copy of that tree comes first) and `plugins` beside the executable. A plugin directory is not put there: it is a package named after itself, one level below the root.

So every module this program carries is imported through the package it lives in:

```python
from mmdm import dialogs, i18n     # the library the program itself reads
from mmdm_edit import keys         # one group's helpers, beside its entry scripts
import mmd_pmm.importer            # a plugin called mmd_pmm
```

{{module:mmdm}} is the module that carries the operator entry, and the library is a part of it: `mmdm.i18n.tr` and `mmdm.dialogs.open_path` are the two a script most often wants.

## Operators

Each visible operator has a generated section with its summary, parameters, writes and data. Internal operators are callable but deliberately absent and are not a compatibility promise; see ./PYTHON-API-INTERNAL.md.
<!-- values/open: (any value) -->
{{operators}}
