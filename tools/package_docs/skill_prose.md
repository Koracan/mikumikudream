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

## Performance

MikuMikuDream uses persistent data structures, so an operator call is cheap: a typical operator like writing a key, undo or redo costs microseconds regardless of size. What a batch costs instead sits in the file io, and in the trip that carries a script to the host and its answer back. So bulk work goes into one script.

## The undo stack is predictable

{{operator:push_checkpoint}} is the only operator that pushes a checkpoint, and it does nothing when the document is still the value the stack holds: it appends no cell and answers no_op. Closing an outermost scope calls it once, and a script is one outermost scope, so a script that wrote and returns has already had its checkpoint pushed for it.

That is what lets a script experiment without moving the history: change something, push a checkpoint, measure, undo, round after round. The push of one round takes the place of the cell the undo before it stepped off, so the stack stops where it started, and the checkpoint the close pushes is a no_op for the same reason. The person is left with the history they had.

## The picture and the window stand on their own beat

The viewport has a beat of its own and does not refresh on the write a script just made: `{{operator:beat_viewport}}` walks that beat and answers with the picture after it - one call, one beat, the same beat the window's own clock makes.

The window's own cells (menu ticks, panels, the status line, the time view) are drawn once, when the script ends, so they show the session as the script found it; `{{operator:refresh_widgets}}` redraws them inside a script.

Neither exists in a host with no window, and such a host publishes no beat: its pictures are the batch it started with. For a picture of what the person sees, ask the window they see.

## Python packages

numpy, Pillow and the like are not in the package. You have to install them if needed.

The gestures are on the command line: `<mikumikudream>/%cli packages install|remove|list`. Everything after `--` is handed to pip unchanged. Install before the session you are driving starts: one already running keeps the modules it imported.

MikuMikuDream does NOT distribute a pip. Installing a package requires a python on `PATH` and its pip is reached as `<python> -m pip`. You can also name the interpreter by setting `$MMDM_PIP_PYTHON`.

## Coordinates

MikuMikuDream uses the same left-handed axes as MikuMikuDance, and y is the vertical one. From the view a session opens on, +X is to the right, +Y is up and +Z is forward.

## Where the interfaces are written down

`./PYTHON-API.md`, next to this SKILL file, is the one place the Python side is written down. The index below is one line per section of it, in document order: the heading, the line range, and one sentence saying what it is. Read only the range you need.
