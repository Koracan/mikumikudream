---
name: mikumikudream
description: Drive the MikuMikuDream(mmdm) session that is open on this machine right now or run directly on the executable files.
---

# MikuMikuDream

MikuMikuDream is an editor for MikuMikuDance data: models, motions, physics, baking. The person you are working for may have a live session. You can also start a session yourself, or run the script with the executable files.

`mmdm-mcp` is a command-line client of that session's control port. It has three verbs: `run`, `shot` and `{{op:kill}}`. Anything you do through it happens in the session the host you are talking to is holding.

## How to call it

- Call `mmdm-mcp`. If the command is not found, inform the user to put the folder `<mikumikudream>/mcp` on `PATH`.
- Run it with no arguments at all (or with `--help`) and it prints every verb it has, one line each, together with the exit codes it uses.
- One call blocks until that host answers. A call never times out on its own: the way out of a run that will not end is `{{op:kill}}`.

Where the programs are: `mmdm-mcp` is located in `<mikumikudream>/mcp`. Ask the shell where that command is (`which` or `Get-Command`); its parent directory is the package. `<mikumikudream>/mmdm.exe` is the command-line program, and `<mikumikudream>/MikuMikuDream.exe` is the GUI program. Use `-h` for help. Run `MikuMikuDream.exe` with no argument will start a window with a session in it, and you can then reach it by `mmdm-mcp`.

`run` is the one you will use almost always: `mmdm-mcp run <code>` runs inline code, `mmdm-mcp run -` takes the code from stdin (a shell that eats a bare `-` uses `--` instead), and `mmdm-mcp run --script <file>` reads a file. You should `import {{module:mmdm}}` yourself. What the script prints is the call's stdout, what it writes to stderr is the call's stderr. The predefined `result` global variable will be printed out as JSON. Print the output you need to stdout or put it into `result`.

`shot` writes the window in front of that session into a PNG: `mmdm-mcp shot` takes the default name and `mmdm-mcp shot <path>` the one you give. An older file at that path is deleted first. Only works for a session with a real window.

`{{op:kill}}` takes no argument and stops the request that is running on the host's thread right now, together with the queue waiting behind it; it is answered even while that thread is stuck inside the very request it stops. The script that was stopped comes back to its own caller as an error saying it was interrupted by a kill.

With `--json` any of the three writes the whole answer to stdout instead: status, result, stdout, stderr and message. Use it when you want to read status and the script's own result yourself instead of reading exit codes; on success that one line of JSON is already what `run` prints on its own.

## The picture and the window stand on their own beat

The world is refreshed by a beat of its own, not by the write this script just made: the frame a script draws,
photographs or reads is the one the last beat published, so a picture asked for twice in a row inside one script
can be the same picture twice. Ask `{{operator:flush}}` for the frame as it is now - it pumps one beat and lets it
be drawn - and ask for the picture after that. Its answer carries the beat's own cells: whether it is dirty, how
many frames it has handed over, which batch it still holds. So "it has not caught up yet" is a value the script
reads, not a timeout it waits out.

The window's own cells are drawn once, when the script ends: menu ticks, panels, the status line and the time
view keep showing the session as the script found it. A script a person is watching, or one that photographs
the window with `shot`, calls `{{operator:refresh_widgets}}` first; that call assembles no picture and touches no
byte of the session.

Neither of the two exists in a host with no window, and that host publishes no beat of its own: its pictures are
the batch it started with. Ask for a picture from the window the person sees.

## Where the interfaces are written down

`./PYTHON-API.md` sits next to this SKILL file. Both were written in one and the same packaging pass. That document is the one place those interfaces are written down: the modules and their entries, how a call is written, the exit codes, the refusals, what an ordinary answer carries, the two previews, and one section per visible operator. None of it is copied into this file.

What follows is only an index into it: one line per section of that document, in the order the sections appear, giving the range that section occupies in `./PYTHON-API.md` (first line and last line) and then one sentence saying what that section is. It is a large file so only read the range you need.
