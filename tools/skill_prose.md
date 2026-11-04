---
name: mikumikudream
description: Drive the MikuMikuDream(mmdm) session that is open on this machine right now - run Python in it, write its window into a PNG, and stop a run that will not end.
---

# MikuMikuDream

MikuMikuDream is an editor for MikuMikuDance data: models, motions, physics, baking. The person you are working for has a session open somewhere on this machine - usually the window they can see, sometimes a host with no window at all - and your work is done in **that** session, not in a new one.

`mmdm-mcp` is a command-line client of that session's control port, and that is all it is: not an MCP client and not an MCP server, no protocol handshake, and no second execution path of its own. It has three verbs: `run`, `shot` and `{{op:kill}}`. Anything you do through it happens in the session the host you are talking to is holding.

## How to call it

- Call `mmdm-mcp`. If the command is not found, inform the user to put the folder `<mikumikudream>/mcp` on `PATH`.
- It uses the Python runtime that ships in the same package and finds that runtime by itself.
- Run it with no arguments at all (or with `--help`) and it prints every verb it has, one line each, together with the exit codes it uses. The verb list lives there, with that program, and is not repeated here.
- One call blocks until that host answers. A call never times out on its own: the way out of a run that will not end is the kill verb.

Where the programs are: `mmdm-mcp` ships inside the MikuMikuDream package. Ask the shell where that command is (`which` in a POSIX shell, `Get-Command` in Windows PowerShell); its parent directory is the package, and the package's other two programs sit next to it - `mmdm.exe`, the command-line program, and `MikuMikuDream.exe`, the window program. Run either one directly when a job wants it: the command-line program runs a script in a session of its own, and the window program opens a window with a session in it.

`run` is the one you will use almost always: `mmdm-mcp run <code>` runs inline code, `mmdm-mcp run -` takes the code from stdin (a shell that eats a bare `-` uses `--` instead), and `mmdm-mcp run --script <file>` reads a file. Every script starts with `import {{module:mmdm}}`: the module is embedded in the packaged program, so there is nothing to install, and the session's own work is all on the operator face that module exposes. What the script prints is the call's stdout, what it writes to stderr is the call's stderr, and what it puts in the global named result is printed last as one line of JSON; a script that raises leaves that one message line on stderr and the call exits non-zero, with the traceback still on stderr and the result it had already filled still reachable with `--json`.

`shot` writes the window in front of that session into a PNG: `mmdm-mcp shot` takes the default name and `mmdm-mcp shot <path>` the one you give. An older file at that path is deleted first, and the path is printed only after this program has checked the first bytes of the picture itself - a host that says it wrote one and did not is a failure, not a success. A session with no real window has nothing to write, so ask for a picture only where the person sees a window.

`{{op:kill}}` takes no argument and stops the request that is running on the host's thread right now, together with the queue waiting behind it; it is answered even while that thread is stuck inside the very request it stops. The script that was stopped comes back to its own caller as an error saying it was interrupted by a kill, so you can tell that apart from a bug in the script.

With `--json` any of the three writes the whole answer to stdout instead: status, result, stdout, stderr and message. Use it when you want to read status and the script's own result yourself instead of reading exit codes; on success that one line of JSON is already what `run` prints on its own.

The exit codes are the whole story on the terminal: the answer was ok, the answer was an error (or the picture did not land), or this program refused to send anything at all - no port file to talk to, an argument it cannot take, an answer it cannot read, a verb it does not have. A refusal names what it was missing, lists the places it looked, and leaves stdout empty.

What holds that session is not always a window: the person may have the window open, or a host with no window may be holding the session and listening on the same port, and either way it is the same port and the same two requests a client talks to. So a script written for one kind of host runs on the other one; only the picture needs a window.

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

`./PYTHON-API.md` sits next to this file. Both were written in one and the same packaging pass, from one and the same machine-readable export - the one the packaged window program prints for its machine-readable export, which is the copy that reports every layer this version has (the program with no window prints the same export with the window program's own module left out) - so every name in it is a name that binary really has. That document is the one place those interfaces are written down: the modules and their entries (and how a call is written), the exit codes, the refusals, what an ordinary answer carries, the two previews, and one section per visible operator. None of it is copied into this file.

What follows is only an index into it: one line per section of that document, in the order the sections appear, giving the range that section occupies in `./PYTHON-API.md` (first line and last line) and then one sentence saying what that section is. It is a large file so only read the range you need.
