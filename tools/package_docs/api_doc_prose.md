# MikuMikuDream Python API

Generated from this mmdm_gui's --api-json; every name comes from that binary. Do not edit; the next build replaces it.

{{version}}
{{schema}}

## Calling from Python

Both programs embed `{{module:mmdm}}`. ./SKILL.md hands a script to either of them; this document is what that script may call.

{{module_entries}}

### invoke_operator
<!-- skill/invoke_operator: the one entry that calls an operator, and the Python type each parameter takes -->

`{{module_entry:invoke_operator}}(name, **params)` is the only entry that calls an operator: the name positionally, each parameter by keyword, without the leading dashes its section shows. The type column is the value to pass: text is str, integer int, number int or float, switch bool, integers or numbers a list or tuple of numbers, texts a list or tuple of str, a curve a dict of declared channel name to four numbers, a pose a list of candidates where a candidate is a dict of bone name to the four numbers x, y, z, w of the rotation a key on that bone carries; None leaves a parameter out entirely.

```python
import mmdm

answer = mmdm.invoke_operator("set_frame", frame=7)
print(answer["ok"], answer["data"]["frame"])
```

### scope and callback
<!-- skill/scope and callback: keep the operator door open for code that runs after the script returned, and report a callback failure once -->

`{{module_entry:scope}}()` holds an operator door open for its `with` block. A script has one for its whole run; code that runs after it returned - a timer callback, a slot Qt calls later - needs a door of its own or its call is refused. A scope inside a scope opens nothing, and closing the inner one leaves the outer one open.
`{{module_entry:undo_group}}()` names that layer as one undo step, and a step opened while one is already open is refused by name rather than joined: the block cannot become a second undo step inside the first.

`{{module_entry:callback}}` runs a function in a scope of its own and hands back its value; a failure is reported once by the front end and the wrapper returns None, so no exception reaches the caller. That is the wrapper a callback keeps around.

```python
import mmdm

with mmdm.scope():
    mmdm.invoke_operator("set_frame", frame=7)

@mmdm.callback
def advance():
    mmdm.invoke_operator("step_frame", frames=1)
```

### Answers and failures

A call that ran and judged yes returns exactly these three keys, and in that answer ok is true and error the empty string. data is what the call wrote: empty when it wrote nothing, and its keys are the `data:` line of that operator's section.

```python
{"ok": True, "data": {"frame": 7}, "error": ""}
```

A call that ran and judged no raises RuntimeError with the operator's own sentence; a call that never ran raises one of the classes below. Both hang the same three keys on the exception's result, and uncaught, either decides the code the run ends on:

{{module_refusals}}

{{exit_codes}}

## Scripts and plugins

### sys.path

One interpreter serves every script of a run and is not restarted between them: `sys.path` is one list, and what a script adds to it outlives the script. This program puts two directories of its own there, both beside its executable: `python_scripts`, the script tree that ships with the package, in front, and `plugins`, the root of the plugins, at the end where a plugin name cannot shadow the standard library. A script run from a file also gets its own directory. Print `sys.path` in the run and read those trees where they stand; nothing here lists what is in them.

```python
from mmdm import i18n, window     # the library the program itself reads
from mmdm_edit import keys         # one group's helpers, beside its entry scripts
import mmd_pmm.importer            # a plugin called mmd_pmm
```

### Built-in scripts

A built-in script is a program: it reads and writes the session it runs in, and it is one module of the script tree. The window's menu rows are slots in `commands.py`, one per script; that file is the map from a row to the module, and the module name is the whole request. An import runs a script once and then serves the cached module, so `runpy` is how it runs again - which is what the window itself does - and the globals it hands back carry what the script left in them. It calls operators through the scope it finds, so what it writes lands in the step your call already is.

```python
import mmdm, runpy

@mmdm.command
def import_a_model():
    return runpy.run_module("mmdm_file.import_model", run_name="__main__")
```

### Plugins

A plugin is a directory under `plugins/` whose name is a Python package name - lowercase letters, digits and underscores - with `plugin.py` in it. The window imports each one once, at startup, in directory order; there is no manifest, no enable switch, no reload and no sandbox, because a plugin is Python with the trust of the program's own scripts. Only the GUI loads them.

register(host) is the whole entry, and host is `mmdm_plugins.PluginApi`: read it in the script tree for the signature of each call and for what it checks. Through it a plugin adds menu rows, says a sentence as a toast on the window, and adds a catalog of its own words. host.api is the version of that surface - compare it with the one you wrote against, because nothing negotiates. A row's label is a catalog key, translated as the row is added and again whenever the window changes language, and a key no catalog carries shows as itself. The row's name is carried into its object name, and the after or before argument names an anchor row the window already has. A row's run is a command, so its failure is reported once by the front end. A plugin that fails to load leaves one traceback on stderr and one toast on the window, the window and the other plugins go on, and the modules it had imported are dropped. The plugin's modules import as `<directory name>.<module>`, which is how anything else calls the code it offers.

```python
# plugins/<the directory's name>/plugin.py
import os
from mmdm import window

def ask():
    window.toast('mine.ask.hello')

def register(host):
    host.add_catalog(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'catalog.tsv'))
    host.add_menu_row(menu='edit', before='undo', name='mine_ask', label='mine.ask', run=ask)
```

## The window

### Qt scripts

Only the GUI program links Qt, and a script reaches that same Qt through PySide6, so there is one application object and one copy of Qt. Scripts run on the drawing thread, so a modal dialog blocks the script until it is answered. The scene is a QQuickWindow and not a QWidget: give a dialog the scene as its transient parent. mmdm.window holds the program's question shapes, already translated through mmdm.i18n.tr and already standing over the scene, and it gives up where nobody can answer; the same module is the rest of what a script says to the window and reads back from it, and where there is no window it prints to stderr instead, because the sentence is not what the script was for.

Parts of the window are QObjects with stable object names: find one with `findChild`, or walk the scene and read what it carries. A menu's rows carry their own names too, so no list of them is needed here. Do not synthesize input: mmdm.window.press_key and mmdm.window.pointer press and click through the window's own path and answer where it landed; a request they cannot make answers one error entry holding the sentence that says why.

### The two previews

Export preview is for readings you compare: it replays from the start frame to the requested frame, bit for bit. Real-time continues from current state and is not reproducible. A drawable window opens in real-time, every other session including a headless one opens in export, and for scripts `{{operator:set_preview}}` sets the session's preview. Editing writes the same bytes in either preview. Only export preview reaches the product: delivery and bake read it regardless of what the window shows.

## Operators

Each visible operator has a generated section with its summary, parameters, writes and data. The operators whose names begin with an underscore are internal: callable, not promised, and listed in ./PYTHON-API-INTERNAL.md.
<!-- values/open: (any value) -->
{{operators}}
