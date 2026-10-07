---
name: mikumikudream
description: Drive the MikuMikuDream editor window the user has open right now - see what it shows, run operators, drive its session, and write its window into a PNG.
---

# MikuMikuDream

MikuMikuDream is a Windows editor for MikuMikuDance data: models, motions, physics, baking. The
person you are working for has that window open somewhere on this machine, and your work is done in
**that** window - the one they can see, not a new one.

The program in this folder is a command-line client of that window's control port, and that is all
it is: not an MCP client and not an MCP server, no protocol handshake, and no second execution path
of its own. Anything you do through it happens in the session the user is looking at.

## How to call it

- Put the folder this file sits in on `PATH`, then call `mmdm-mcp` (POSIX shell) or `mmdm-mcp.ps1`
  (PowerShell). Neither wants any configuration: no path, no port number, no data directory.
- It uses the Python runtime that ships in the same package and finds that runtime by itself, so
  there is nothing to install and nothing on `PATH` is needed for it.
- Run it with no arguments at all (or with `--help`) and it prints every verb it has, one line
  each, together with the exit codes it uses. The verb list lives there, with that program, and is
  not repeated here.
- One call blocks until that window answers. The answer is machine-readable JSON on stdout - the
  window's own bytes, unmodified - and the exit code is the verdict inside that answer.

## Where the interfaces are written down

`./PYTHON-API.md` sits next to this file. Both were written in one and the same packaging pass,
from one and the same machine-readable export of the packaged `mmdm.exe` (`--api-json`), so every
name in it is a name that binary really has. That document is the one place those interfaces are
written down: the module entries, the exit codes, the refusals, the session commands, and one
section per visible operator. None of it is copied into this file.

What follows is only an index into it: one line per section of that document, in the order the
sections appear, giving the range that section occupies in `./PYTHON-API.md` (first line and
last line) and then one sentence saying what that section is. Read the range you need.
