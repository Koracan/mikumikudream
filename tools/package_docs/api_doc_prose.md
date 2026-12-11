# MikuMikuDream Python API

Generated from this mmdm_gui's --api-json; every name comes from that binary. Do not edit; the next build replaces it.

{{version}}
{{schema}}

## Calling from Python
### How a call is written
Both programs embed `{{module:mmdm}}`. An operator is a function under `{{module:mmdm}}.{{module_entry:ops}}`, named as its own section below names it, taking that section's parameters by keyword, typed as its table types them. A call that ran answers its data as a dict, and one the operator judged no raises mmdm.OperatorError. The signature and the return type are Python's own: `help(mmdm.ops.<name>)` reads both off the function.

{{module_entries}}

`{{module_entry:undo_group}}` makes the writes inside its block one undo step, and refuses a step opened inside one. `{{module_entry:callback}}` wraps a function something else calls later, so its failure is reported once on the window; inside a step it joins that step.

```python
import mmdm

answer = mmdm.ops.set_frame(frame=7)
print(answer["frame"])

with mmdm.undo_group():
    mmdm.ops.motion_set_key(name="center", frame=0, rotation=[0, 0, 0, 1])

@mmdm.callback
def advance():
    mmdm.ops.step_frame(frames=1)

mmdm.window.toast("done")
```

### When a call is refused
A parameter named or typed wrong is a TypeError, and a name this build has not is an AttributeError; both come from Python itself. An operator that ran and judged no raises mmdm.OperatorError, whatever it refused:

{{module_refusals}}

## Scripts and plugins
### sys.path
One interpreter serves every script of a run and is not restarted between them, so what a script adds to `sys.path` outlives it. Two directories beside the executable are on that list: `python_scripts`, the script tree that ships with the package, in front, and `plugins`, the root of the plugins, at the end where a plugin name cannot shadow the standard library. A script run from a file also gets its own directory.

### Built-in scripts
A built-in script is a module of that tree, and the window's menu rows are slots in `commands.py`, one per script. An import runs a script once and serves the cached module after that, so `runpy` is how it runs again - which is what the window itself does - and what the script left in its globals comes back with it.

### Plugins
A plugin is a directory under `plugins/` whose name is a Python package name, with `plugin.py` in it. The window imports each one once, at startup, in directory order; there is no manifest, no enable switch, no reload and no sandbox, because a plugin is Python with the trust of the program's own scripts, and only the GUI loads them. `register(host)` is the whole entry: host adds menu rows, says a sentence as a toast and adds a catalog of its own words, and `host.api` is the version of that surface - compare it with the one you wrote against, because nothing negotiates.

## The window
### Qt scripts
Only the GUI program links Qt, and a script reaches that same Qt through PySide6; scripts run on the drawing thread, so a modal dialog blocks the script until it is answered. The scene is a QQuickWindow and not a QWidget: give a dialog the scene as its transient parent. mmdm.window holds the program's question shapes, already translated and already standing over the scene, and the rest of what a script says to the window; where there is no window it prints to stderr instead. Parts of the window are QObjects with stable object names: find one with `findChild`. Do not synthesize input: mmdm.window.press_key and mmdm.window.pointer press and click through the window's own path and answer where it landed.

### The two previews
Export preview replays from the start frame to the requested frame, bit for bit, so a reading you compare comes from it; real-time continues from current state and is not reproducible. `{{operator:set_preview}}` sets a session's preview, editing writes the same bytes either way, and only export preview reaches the product: delivery and bake read it whatever the window shows.

## Operators
Each visible operator has a generated section: the sentence it carries, its parameter table, the one sentence saying what it writes, and its answer in Python types. Names beginning with an underscore are internal, listed in ./PYTHON-API-INTERNAL.md.
<!-- values/open: (any value) -->
{{operators}}
