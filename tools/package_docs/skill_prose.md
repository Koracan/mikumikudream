---
name: mikumikudream
description: Drive the MikuMikuDream(mmdm) session that is open on this machine right now or run directly on the executable files.
---

# MikuMikuDream

MikuMikuDream edits MikuMikuDance data: models, motions, physics, baking. Drive the session the user has open; if there is none, start one, or run the executables directly.

{{variant:portable}}
`<mikumikudream>/%cli` is the command-line program and `<mikumikudream>/%gui` the GUI: with no arguments the GUI opens a window with a session in it, and both take `-h`. `MMDM_DATA_DIR` names where the port configuration lives, which is how you drive several sessions at once.
{{variant:minimal}}
`<mikumikudream>/%cli` is the command-line program: it runs scripts and holds windowless sessions, and it takes `-h`. This package has no window or GUI: it ships no Qt, no PySide6, no plugins and no Python runtime. `MMDM_DATA_DIR` names where the port configuration lives, which is how you drive several sessions at once.
{{end}}

## How to call it

`mmdm-mcp` is the client of a session's control port, and every call lands in the session the host behind it holds: put `<mikumikudream>/mcp` on `PATH`; with no arguments it prints its verbs and exit codes. It also honors `MMDM_DATA_DIR`. A call blocks until the host answers and never times out; `{{op:kill}}` is the way out of a run that will not end, and it is answered even while the host thread is stuck inside the request it stops.

{{variant:portable}}
`run` is the verb you will use almost always: `mmdm-mcp run <script.py|-> [-- args...]` runs one script, or the script on stdin for `-`, and the words after `--` arrive as `sys.argv`. The script's stdout and stderr are the call's, and a `{{field:result}}` global is printed as JSON. `--json` makes any verb answer as one JSON line, and `mmdm-mcp shot [<path>]` writes the session's window to a PNG.
{{variant:minimal}}
`run` is the verb you will use almost always: `mmdm-mcp run <script.py|-> [-- args...]` runs one script, or the script on stdin for `-`, and the words after `--` arrive as `sys.argv`. The script's stdout and stderr are the call's, and a `{{field:result}}` global is printed as JSON. `--json` makes any verb answer as one JSON line.
{{end}}

For a loop of calls, skip the client and hold the port yourself: `./CONTROL-PORT.md`.

## Calling Python

{{variant:portable}}
Both programs embed `{{module:mmdm}}`, and every operator is a function of `{{module:mmdm}}.{{module_entry:ops}}` taking its parameters by keyword. A command that ran answers `None`; a reading answers the value itself — a scalar, a list or a dict carrying only the keys its `Returns` names. An operator picked while the script runs is `getattr({{module:mmdm}}.{{module_entry:ops}}, name)(**values)`.
{{variant:minimal}}
The command-line program embeds `{{module:mmdm}}`, and every operator is a function of `{{module:mmdm}}.{{module_entry:ops}}` taking its parameters by keyword. A command that ran answers `None`; a reading answers the value itself — a scalar, a list or a dict carrying only the keys its `Returns` names. An operator picked while the script runs is `getattr({{module:mmdm}}.{{module_entry:ops}}, name)(**values)`.
{{end}}

`help({{module:mmdm}}.{{module_entry:ops}}.<name>)` is the manual of one operator: the signature in its real types, one sentence per parameter, what the call writes, and `Returns: <type>` — the answer's shape as a flat Python type expression, with `| None` on a nullable value. An object carries a fixed set of keys: a value it does not hold is `None` (JSON null), not a missing key, and an empty list is `[]`.

{{variant:portable}}
`{{module_entry:callback}}` wraps a function something else calls later, so its failure is reported once on the window; inside a step it joins that step.
{{variant:minimal}}
`{{module_entry:callback}}` wraps a function something else calls later, so its failure is reported once on stderr; inside a step it joins that step.
{{end}}

```python
import mmdm

mmdm.ops.set_frame(frame=7)
print(mmdm.ops.step_frame(frames=1))
mmdm.ops.motion_set_key(name="center", frame=0, rotation=[0, 0, 0, 1])
```

{{variant:portable}}
## Scripts and plugins

One interpreter serves every script of a run, so what a script adds to `sys.path` outlives it. `python_scripts` (in front) and `plugins` (at the end) sit beside the executable, and a script run from a file gets its own directory too.

A built-in script is a module of that tree, and a menu row names one of its functions: the window imports the module once at startup and connects the row to that function, so a click is a plain Python call; the call joins the step it runs in and opens one when there is none.

A plugin is a directory under `plugins/` named as a Python package, with `plugin.py` in it. The window imports each one once at startup, in directory order: no manifest, no switch, no reload, no sandbox. Its `register(add_menu_actions)` is the entry: `add_menu_actions(menu, rows)` hands one menu the rows it adds, each row a label and a callable; the window translates the label through the plugin's own `catalog.tsv` when it has one, appends the rows in the order given, and connects each one through `{{module_entry:callback}}`, the same path the window's own rows take. A plugin row carries no combination: the key table names the window's own rows.
{{variant:minimal}}
## Scripts

One interpreter serves every script of a run, so what a script adds to `sys.path` outlives it. `python_scripts` (in front) sits beside the executable, and a script run from a file gets its own directory too. This package ships only the {{module:mmdm}} package there; it has no plugins and no menu rows.
{{end}}

## Performance

MikuMikuDream uses persistent data structures, so a call is cheap: a key write, an undo, a redo costs microseconds whatever the size. A batch costs its file io and the trip that carries the script to the host and the answer back, so bulk work goes into one script.

## The undo stack is predictable

{{operator:push_checkpoint}} is the only checkpoint, and a document still on the value the stack holds appends no step. A script is one outermost undo step, so a script that wrote has had its checkpoint pushed on the way out. That is what lets a script change, push, measure and undo round after round, and leave the person the history they had.

{{variant:portable}}
## The picture and the window stand on their own beat

The viewport has a beat of its own and does not refresh on the write a script just made: `{{operator:beat}}` walks that beat, assembles the frame's batch of bytes for the viewport and answers that batch's key. Passing a key it answered back as `held` skips assembling the batch the viewport already holds. The window's own cells (menu ticks, panels, the status line, the time view) are drawn once, when the script ends; `mmdm.window.refresh_widgets()` redraws them inside a script. A host with no window has neither, and publishes no beat.

## The window

Only the GUI links Qt, and a script reaches it through PySide6 on the drawing thread, so a modal dialog blocks the script until it is answered. The scene is a QQuickWindow and not a QWidget: give a dialog the scene as its transient parent, and `findChild` an object name. `mmdm.window` holds the program's question shapes, already translated and standing over the scene, and prints to stderr where there is no window. Do not synthesize input: `mmdm.window.press_key` and `mmdm.window.pointer` press and click through the window's own path.

Export preview replays from the start frame, bit for bit, so a reading you compare comes from it; real-time continues from the current state and is not reproducible. `{{operator:set_preview}}` sets a session's preview, and only export preview reaches delivery and bake.
{{variant:minimal}}
## No window

This package has no window, no viewport and no `mmdm.window`: a script edits the session and reads its answers, and there is no beat to walk. A windowless host publishes no picture.
{{end}}

{{variant:portable}}
## Python packages

numpy and the like are not in the package. Install them with `<mikumikudream>/%cli pip install numpy` (also `uninstall`, `list`, `show`, `check`, `freeze`, `--upgrade`, `-r`): the package ships its own pinned pip in `python_vendor/` and runs it with its own interpreter, passing pip's arguments, streams and exit status straight through, installs wheels by default, and never modifies the bundled Python, Qt or pip. Install before the session you drive starts, since a running one keeps what it imported.
{{variant:minimal}}
## Python packages

numpy and the like are not in the package. Install them with the interpreter `<mikumikudream>/%cli --python-info` names:
    python -m pip install numpy
Install before the session you drive starts, since a running one keeps what it imported.
{{end}}

## Coordinates

The same left-handed axes as MikuMikuDance, y vertical: from the view a session opens on, +X is right, +Y up, +Z forward.

## The operator table

`dir({{module:mmdm}}.{{module_entry:ops}})` lists every operator this build registers, the ones beginning with `_` included, and the ones without it are what `__all__` promises. Each visible operator is one line below: its name, then the sentence it carries, cut to its first clause.
