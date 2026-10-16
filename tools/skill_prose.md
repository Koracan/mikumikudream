---
name: mikumikudream
description: Drive the MikuMikuDream(mmdm) session that is open on this machine right now - see what it shows, run operators, drive it, and write its window into a PNG when it has one.
---

# MikuMikuDream

MikuMikuDream is a editor for MikuMikuDance data: models, motions, physics, baking. The person you are working for has a session open somewhere on this machine - usually the window they can see, sometimes a host with no window at all - and your work is done in **that** session, not in a new one.

`mmdm-mcp` is a command-line client of that session's control port, and that is all it is: not an MCP client and not an MCP server, no protocol handshake, and no second execution path of its own. Anything you do through it happens in the session the host you are talking to is holding.

## How to call it

- Call `mmdm-mcp`. If the command is not found, inform the user to put the folder `<mikumikudream>/mcp` on `PATH`.
- It uses the Python runtime that ships in the same package and finds that runtime by itself.
- Run it with no arguments at all (or with `--help`) and it prints every verb it has, one line
  each, together with the exit codes it uses. The verb list lives there, with that program, and is
  not repeated here.
- One call blocks until that host answers. The answer is machine-readable JSON on stdout - the
  port's own bytes, unmodified - and the exit code is the verdict inside that answer.
- Ask `mmdm-mcp status` first: the port itself answers that one, so it comes back even while the
  host is busy, and what it reports is the port's own account - the protocol, the port, the pid,
  the address, its limits, its counters, the requests this host serves and what is running right now
  - never a session reading;
  for the session itself ask one of its operators through that same client (`mmdm-mcp op state`),
  an ordinary request that queues like any other.

What holds that session is not always a window: the person may have the window open, or a host with no
window may be holding the session and listening on the same port, and either way the same port and the
same requests are what a client talks to. What a host serves is a request of its own - `{{op:status}}`
answers it - and the request that runs Python in that host's session is served by every host, with or
without a window (`{{op:run_script}}`). So a script written for one kind of host runs on the other one,
and it reaches the session of whichever host you are talking to. A host's thread answers one request at
a time, in the order the requests arrived, and the only request that stops work already running is
`{{op:kill}}` - which the wire thread answers, so it still gets through while the host's thread is stuck
inside the very request it is meant to stop.

An ordinary answer carries the session's state, and the readings that cost something are not in it:
the digest of the session's edit data, the bytes of the motion it would write back and their sha, the
identity of the batch the viewport would upload, the readings the panels hold, the window's own
readings (its width and height, whether a modal dialog is up right now and what the status bar holds),
and how long each phase of the work has taken so far are absent. They appear only in the answer that
names them - a cell nobody named is absent, never the copy of an earlier answer, so do not guess when a
cell will be there.
Naming them means: `{{module:mmdm}}.{{module_entry:invoke_operator}}('{{operator:evidence}}')` for the digest and the product bytes with
their sha, `{{module:mmdm}}.{{module_entry:invoke_operator}}('{{operator:appearance}}')` for the upload identity with its frame and its
vertex and index counts, and the control port's own `{{op:widgets}}`, `{{op:phases}}` and `{{op:window}}` requests for the panel
readings, the phase accumulations and the window's own readings. Those three are the requests that
answer with a block of their own, and a front end that has no window layer does not serve the third one:
`{{op:status}}` lists the requests the host you are talking to serves.

The session's own state has no cell that says whether a window is there: having that layer is the
host's own fact and not the session's, and the requests a host serves are how it says so (the list
above) - so read it there instead of looking for a cell about it.

A session shows one of two previews, and which one it is decides what a reading means. The real-time
preview is the one you look at: the world goes on from the state it has, so it is what the person
editing sees, and it is not reproducible. The export preview is the one delivery and criteria read:
the same reading comes back bit for bit. The shortest path to a reproducible reading is therefore to
switch the session to the export preview first and then ask for it - `{{parameter:preview}}` names the mode when
the session is opened, and `{{value:export}}` is what a session runs unless it is asked for the other.

That mode is a cell of the session's own state, and three entries say it the same way: `{{parameter:preview}}`
declares it when the session is opened, the operator `{{operator:set_preview}}` sets it (it sets the value
it is given and never toggles, and a name that is not one of the two is refused by name instead of
falling back to the default), and the window's View menu carries that same command. A session whose
window is a real one this platform can actually draw in opens in the real-time preview; every other
session opens in the export preview.

Switching to the export preview is synchronous and the command answers when the work is done: the
session rebuilds the world and runs it from the start frame to the frame the session stands on,
pre-roll included. That is what a caller is waiting for, so nobody has to read a picture that has
gone quiet. Switching back to the real-time preview pays none of that: the world carries on from the
state it has, and going there and back leaves the export preview's readings exactly where they were.

Editing means the same thing in both previews: the same edit writes the same bytes, bit for bit, so
the real-time preview cannot reach the product - delivery and the bake read the export preview. The
other command here is `{{operator:reset_physics}}`: it discards the world's history and reseeds the world on the
frame the session stands on, then carries on. It does not touch the motion, it does not move the
frame number, and it is not an edit, so it leaves no undo entry. It does something only in the
real-time preview, and is refused by name elsewhere.

## Where the interfaces are written down

`./PYTHON-API.md` sits next to this file. Both were written in one and the same packaging pass,
from one and the same machine-readable export - the one the packaged window program
(`MikuMikuDream.exe`) prints for `--api-json`, which is the copy that reports every layer this
version has (`mmdm.exe`, the program with no window, prints the same export with the window
program's own module left out) - so every name in it is a name that binary really has. That
document is the one place those interfaces are written down: the modules and their entries (and how
a call is written), the exit codes, the refusals, what an ordinary answer carries, the two previews,
and one section per visible operator. None of it is copied into this file.

What follows is only an index into it: one line per section of that document, in the order the
sections appear, giving the range that section occupies in `./PYTHON-API.md` (first line and
last line) and then one sentence saying what that section is. It is a large file so only read the range you need.
