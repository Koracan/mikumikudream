---
name: mikumikudream
description: Drive the MikuMikuDream(mmdm) session that is open on this machine right now or run directly on the executable files.
---

# MikuMikuDream

MikuMikuDream edits MikuMikuDance data: models, motions, physics, baking. Drive the session the user has open; if there is none, start one, or run the executables directly.

`mmdm-mcp` is the command-line client of a session's control port: every call lands in the session the host behind it holds. If you need to call it repeatedly in a script, you can directly use the control port for faster response. Check `./CONTROL-PORT.md`.

If you need to start multiple sessions at the same time, you can set the environment variable `MMDM_DATA_DIR` to specify where the port configuration is stored. Then interact with `mmdm-mcp` under the same `MMDM_DATA_DIR` or directly access the corresponding port.

## How to call it

- Call `mmdm-mcp`. If it is not found, tell the user to put `<mikumikudream>/mcp` on `PATH`.
- With no arguments it prints its verbs and the exit codes it uses.
- A call blocks until the host answers and never times out on its own; the way out of a run that will not end is `{{op:kill}}`.

`<mikumikudream>/%cli` is the command-line program and `<mikumikudream>/%gui` the GUI; both take `-h`. Starting the GUI with no arguments opens a window with a session in it.

`run` is the verb you will use almost always: `mmdm-mcp run <script.py|-> [-- args...]` runs one script, a file or, when the word is `-`, the script on stdin, and the words after `--` are the script's own and arrive as `sys.argv`. Import `{{module:mmdm}}` yourself. The script's stdout and stderr are the call's; a `{{field:result}}` global is printed as JSON. Print what you need, or put it in `{{field:result}}`.

`mmdm-mcp shot` writes that session's window to a PNG, `mmdm-mcp shot <path>` to the path you give; an older file there is replaced. A session with no real window has none.

`{{op:kill}}` takes no argument and stops the request running on the host's thread right now, plus everything queued behind it; it is answered even while that thread is stuck inside the request it stops. The stopped script returns to its caller as an error saying a kill interrupted it.

`--json` makes any verb write the whole answer (status, result, stdout, stderr, message) as one JSON line; on success that is what `run` prints anyway.

## Calling Python

Both programs embed `{{module:mmdm}}`. An operator is a function under `{{module:mmdm}}.{{module_entry:ops}}`, one function per operator this build registers, taking its parameters by keyword and typed as the operator's declaration types them.

A call that ran answers its data as a dict; a call the operator judged no raises `{{module:mmdm}}.OperatorError`. A parameter named or typed wrong is a `TypeError`, and a name this build does not have is an `AttributeError`; both come from Python itself, before any operator runs. A script that picks its operator while it runs reaches it by name: `getattr({{module:mmdm}}.{{module_entry:ops}}, name)(**values)`.

`help({{module:mmdm}}.{{module_entry:ops}}.<name>)` reads the signature, one sentence per parameter, the sentence saying what the call writes, and `Returns: {...}`: the shape of its data, key by key, in Python types. The answer class that line names carries the same expression as its own `__doc__`.

`{{module_entry:undo_group}}` holds one undo step open for as long as its block runs, so the writes inside it go back together on one undo. `{{module_entry:callback}}` wraps a function something else calls later, so its failure is reported once on the window; inside a step it joins that step.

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

## Scripts and plugins

One interpreter serves every script of a run and is not restarted between them, so what a script adds to `sys.path` outlives it. Two directories beside the executable are on that list: `python_scripts`, the script tree that ships with the package, in front, and `plugins`, the root of the plugins, at the end where a plugin name cannot shadow the standard library. A script run from a file also gets its own directory.

A built-in script is a module of that tree, and the window's menu rows are slots in `commands.py`, one per script. An import runs a script once and serves the cached module after that, so `runpy` is how it runs again, which is what the window itself does; what the script left in its globals comes back with it.

A plugin is a directory under `plugins/` whose name is a Python package name, with `plugin.py` in it. The window imports each one once, at startup, in directory order; there is no manifest, no enable switch, no reload and no sandbox, because a plugin is Python with the trust of the program's own scripts, and only the GUI loads them. `register(host)` is the whole entry: host adds menu rows, says a sentence as a toast and adds a catalog of its own words, and `host.api` is the version of that surface, so compare it with the one you wrote against, because nothing negotiates.

## Performance

MikuMikuDream uses persistent data structures, so an operator call is cheap: a typical operator like writing a key, undo or redo costs microseconds regardless of size. What a batch costs instead sits in the file io, and in the trip that carries a script to the host and its answer back. So bulk work goes into one script.

## The undo stack is predictable

{{operator:push_checkpoint}} is the only operator that pushes a checkpoint, and it does nothing when the document is still the value the stack holds: it appends no cell and answers no_op. Closing an outermost undo step calls it once, and a script is one outermost undo step, so a script that wrote and returns has already had its checkpoint pushed for it.

That is what lets a script experiment without moving the history: change something, push a checkpoint, measure, undo, round after round. The push of one round takes the place of the cell the undo before it stepped off, so the stack stops where it started, and the checkpoint the close pushes is a no_op for the same reason. The person is left with the history they had.

## The picture and the window stand on their own beat

The viewport has a beat of its own and does not refresh on the write a script just made: `{{operator:beat}}` walks that beat and answers with the picture after it - one call, one beat, the same beat the window's own clock makes.

The window's own cells (menu ticks, panels, the status line, the time view) are drawn once, when the script ends, so they show the session as the script found it; mmdm.window.refresh_widgets() redraws them inside a script.

Neither exists in a host with no window, and such a host publishes no beat: its pictures are the batch it started with. For a picture of what the person sees, ask the window they see.

## The window

Only the GUI program links Qt, and a script reaches that same Qt through PySide6; scripts run on the drawing thread, so a modal dialog blocks the script until it is answered. The scene is a QQuickWindow and not a QWidget: give a dialog the scene as its transient parent. `mmdm.window` holds the program's question shapes, already translated and already standing over the scene, and the rest of what a script says to the window; where there is no window it prints to stderr instead. Parts of the window are QObjects with stable object names: find one with `findChild`. Do not synthesize input: `mmdm.window.press_key` and `mmdm.window.pointer` press and click through the window's own path and answer where it landed.

Export preview replays from the start frame to the requested frame, bit for bit, so a reading you compare comes from it; real-time continues from current state and is not reproducible. `{{operator:set_preview}}` sets a session's preview, editing writes the same bytes either way, and only export preview reaches the product: delivery and bake read it whatever the window shows.

## Python packages

numpy, Pillow and the like are not in the package. You have to install them if needed.

The gestures are on the command line: `<mikumikudream>/%cli packages install|remove|list`. Everything after `--` is handed to pip unchanged. Install before the session you are driving starts: one already running keeps the modules it imported.

MikuMikuDream does NOT distribute a pip. Installing a package requires a python on `PATH` and its pip is reached as `<python> -m pip`. You can also name the interpreter by setting `$MMDM_PIP_PYTHON`.

## Coordinates

MikuMikuDream uses the same left-handed axes as MikuMikuDance, and y is the vertical one. From the view a session opens on, +X is to the right, +Y is up and +Z is forward.

## Where the interfaces are written down

The operator table is `{{module:mmdm}}.{{module_entry:ops}}`: `dir({{module:mmdm}}.{{module_entry:ops}})` lists the names, and every one that does not begin with `_` is a visible operator, which is what `__all__` promises. `help({{module:mmdm}}.{{module_entry:ops}}.<name>)` gives the signature, one sentence per parameter, what the call writes and `Returns: {...}`. Each visible operator is one line below: its name, then the sentence it carries, cut to its first clause.
The operator table is `{{module:mmdm}}.{{module_entry:ops}}`: `dir({{module:mmdm}}.{{module_entry:ops}})` lists every operator this build registers, the ones beginning with `_` included, and the ones without it are what `__all__` promises. `help({{module:mmdm}}.{{module_entry:ops}}.<name>)` gives the signature, one sentence per parameter, what the call writes and `Returns: {...}`. Each visible operator is one line below: its name, then the sentence it carries, cut to its first clause.
