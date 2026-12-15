MikuMikuDream %version minimal (%platform)

This package is the command line and the MCP client for MikuMikuDream: it runs
scripts and windowless sessions. It has no GUI: Qt, PySide6, plugins, the Python
runtime, its standard library and caches are not in the package.

Install a standard CPython %series.x of the same architecture first. On Windows put
the directory holding %python_library on PATH; on Linux the dynamic loader must
find libpython. %cli --python-info tells which interpreter it uses and why.

The command line is %cli, for example:
    %cli --help
    %cli --version
    %cli --python-info      (which CPython runtime it uses, and why)
    %cli --data-dir         (where the data directory is and why; it creates it)
    %cli python script.py   (run a script on a session of its own; - reads stdin)
    %cli --session start    (start a background host with no window; it prints port and pid)
    %cli --session stop     (end the background host and remove its port file)
    %cli --api-json         (this package's API in machine-readable JSON)
    %cli --python-stub      (the stub of mmdm.ops)
    %cli --project-schema   (the project document's JSON Schema)

A script calls operators as mmdm.ops.<name>(**params); help(mmdm.ops.<name>) is
one operator's manual, and docs/SKILL.md is the guide for an agent.

Scripts and sessions without a window
  %cli python script.py [-- args...] runs one script on a session of its own.
  %cli --session start keeps a session host in the background and prints its port and pid; %cli --session stop ends it.
  Put the mcp/ folder on PATH and run mmdm-mcp to drive a running session through its control port.
  docs/SKILL.md describes the Python API and the agent front end; docs/CONTROL-PORT.md is the wire protocol.

What is in the package
  %cli                     the command line and the windowless host (it does not link Qt)
  %mcp    the MCP client of a session's control port (put its folder on PATH; see below)
  python_scripts/mmdm/     __init__.py, _callback.py, ops.pyi, py.typed
  docs/                    SKILL.md and CONTROL-PORT.md
  licenses/                licences and third-party notices
  README.txt, README.zh.txt the package in English and Chinese
  C/C++ runtime            the required Windows CRT where it is not part of the system

{{include:agent}}

{{include:data}}

{{include:packages}}

{{include:control_port}}
