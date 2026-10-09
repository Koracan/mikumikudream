---
name: mikumikudream
description: Drive the MikuMikuDream(mmdm) editor window the user has open right now - see what it shows, run operators, drive its session, and write its window into a PNG.
---

# MikuMikuDream

MikuMikuDream is a editor for MikuMikuDance data: models, motions, physics, baking. The person you are working for has that window open somewhere on this machine, and your work is done in **that** window - the one they can see, not a new one.

The program in this folder is a command-line client of that window's control port, and that is all it is: not an MCP client and not an MCP server, no protocol handshake, and no second execution path of its own. Anything you do through it happens in the session the user is looking at.

## How to call it

- Call `mmdm-mcp`. If the command is not found, inform the user to put the folder `<mikumikudream>/mcp` on `PATH`.
- It uses the Python runtime that ships in the same package and finds that runtime by itself.
- Run it with no arguments at all (or with `--help`) and it prints every verb it has, one line
  each, together with the exit codes it uses. The verb list lives there, with that program, and is
  not repeated here.
- One call blocks until that window answers. The answer is machine-readable JSON on stdout - the
  window's own bytes, unmodified - and the exit code is the verdict inside that answer.
- Ask `mmdm-mcp status` first: the port itself answers that one, so it comes back even while the
  window is busy, and what it reports is the port's own account - the protocol, the port, the pid,
  the address, its limits, its counters and what is running right now - never a session reading;
  for the session itself ask `mmdm-mcp session state`, an ordinary session command that queues
  like any other.

## Where the interfaces are written down

`./PYTHON-API.md` sits next to this file. Both were written in one and the same packaging pass,
from one and the same machine-readable export of the packaged `mmdm.exe` (`--api-json`), so every
name in it is a name that binary really has. That document is the one place those interfaces are
written down: the module entries, the exit codes, the refusals, the session commands, and one
section per visible operator. None of it is copied into this file.

An ordinary answer carries the session's state, and the readings that cost something are not in it:
the digest of the session's edit data, the bytes of the motion it would write back and their sha, the
fingerprint of the batch the viewport would upload, the readings the panels hold, and how long each
phase of the work has taken so far are absent. They appear only in the answer that names them - a cell
nobody named is absent, never the copy of an earlier answer, so do not guess when a cell will be there.
Naming them means: `mmdm.session.evidence()` for the digest and the product bytes with their sha,
`mmdm.session.appearance()` for the upload fingerprint with its frame and its vertex and index counts,
and the control port's own `widgets` and `phases` requests for the panel readings and the phase
accumulations (that wire has a document of its own beside this file, `./CONTROL-PORT.md`).

A session shows one of two previews, and which one it is decides what a reading means. The real-time
preview is the one you look at: the world goes on from the state it has, so it is what the person
editing sees, and it is not reproducible. The export preview is the one delivery and criteria read:
the same reading comes back bit for bit. The shortest path to a reproducible reading is therefore to
switch the session to the export preview first and then ask for it - `--preview` names the mode when
the session is opened, and `export` is what a session runs unless it is asked for the other.

What follows is only an index into it: one line per section of that document, in the order the
sections appear, giving the range that section occupies in `./PYTHON-API.md` (first line and
last line) and then one sentence saying what that section is. It is a large file so only read the range you need.
