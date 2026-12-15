{{variant:portable}}
MikuMikuDream %version portable (%platform)

Double-click %launcher to open the window, or run %gui from a terminal (it is an editor: the window holds a session of its own).
The command line is %cli, for example:
    %cli --help
    %cli --version
    %cli --python-info      (which CPython runtime it uses, and why)
    %cli --data-dir         (where the data directory is and why; it creates it)

File: import a model and its motion, then move to a frame, key the pose and save.
  - {{action:new_project}} —— clear the session
  - {{action:import_pmx}} —— pick a .pmx to install a model (it is drawn in the viewport and its bones are listed in the structure view)
  - {{action:import_vmd}} —— pick a .vmd to load its motion into the current model (there are frames to scrub on the timeline at the bottom)
  - {{action:open_project}} —— open a project file saved earlier: the model references and the embedded motion come back together, and the cursor lands on the frame that was saved
  - {{action:save_project}} —— write the current session out as a project file (the model is referenced by a relative path, the motion is embedded) - pick it up again next time
  - {{action:export_baked_vmd}} —— pick the models to bake, the frames to write and where the files land: one VMD per model, each with the manifest that says what it was baked from (the same bytes an export_baked_vmd call writes)
  - {{action:quit}} —— close the window

Edit
  - {{action:undo}} —— undo the last edit (one outermost scope = one step: a call, or a script; scrubbing does not enter the undo stack)
  - {{action:redo}} —— put back the step that was undone
  - {{action:keypose}} —— click a bone in the structure view on the left first, then write the pose you see at this frame as a key
  - {{action:copy_keys}} / {{action:cut_keys}} —— save the selected keys and the current cursor frame; cutting also removes the keys from the motion.
  - {{action:paste_keys}} —— Ctrl+V shifts the copied or cut keys by the current cursor frame minus the saved cursor frame, keeping the spacing between keys.
  - {{action:edit_start_frame}} —— ask for the frame this timeline begins at and write it (one undo step; a cursor that stood before it is brought along, and keys before it stay in the motion, hidden)

View: display and layout
  - {{action:view_viewport}} —— show / hide the viewport
  - {{action:view_timeline}} —— show / hide the time view (its columns are whole frames and its diamonds are the keys)
  - {{action:view_structure}} —— show / hide the structure dock on the left (the rows of this session: the scene camera, the model, its bones and its morph groups; clicking a row selects it)
  - {{action:view_properties}} —— show / hide the properties dock on the right (the numbers of the selected bone, or the weight of the selected morph; a field commits on Enter and is previewed while typing)
  - {{action:view_attach}} —— attach the viewport to the scene camera: the picture then follows the camera track's own framing, the three mouse gestures write that camera instead of the editor camera, and Return lands this frame's framing as one camera key
  - {{action:view_gizmo}} —— draw the three handles over the selected bone, or leave them out
  - {{action:view_grid}} —— draw the world grid on the ground, or leave it out
  - {{action:view_axes}} —— draw the three world axes (red x, green y, blue z) in the viewport, or leave them out
  - {{action:view_overlay}} —— draw the overlay layer with the gpu renderer - the selected model's bone markers (one marker per bone: a circle for a bone that cannot translate, a square for one that can), a line to each child, the IK bone's gap filled, and the scene camera's gizmo (its frustum and its gaze dot) - or leave it out: it is off by default
  - {{action:view_console}} —— show / hide the Python console at the bottom of the window (it starts hidden): one line at a time, on this window's session, its namespace kept between lines

Playback: play, step and preview
  - {{action:play_pause}} —— start or stop the resident playback beat (the same thing the play button on the timeline does)
  - {{action:step_back_one}} —— move the cursor back one frame (it stops at the first frame); the world is not run
  - {{action:step_forward_one}} —— move the cursor forward one frame (only the first frame clamps a step); the world is not run
  - {{action:step_back_ten}} —— move the cursor back ten frames (it stops at the first frame); the world is not run
  - {{action:step_forward_ten}} —— move the cursor forward ten frames (only the first frame clamps a step); the world is not run
  - {{action:view_physics}} —— turn this session's physics preview on / off: on = really advance the physics with the stable profile (the same one the export and the command-line bake use by default), off = pure FK / IK (none). The current state is on that status-bar line (profile= / physics=); flipping it switches the profile in place (the models, their motions, the undo stack and the selection stay exactly as they were)
  - {{action:view_preview_export}} —— switch this session to the export preview: the world runs continuously from the start frame to the frame you stand on, bit for bit reproducible - what delivery and the criteria read. The live cell is in the preview= field of the status bar line.
  - {{action:view_preview_real_time}} —— switch this session to the real-time preview: the world keeps going with the state it has and is not reproducible - editing is what looks at this one. The live cell is in the preview= field of the status bar line.
  - {{action:view_reset_physics}} —— discard the physics world's history and reseed it on the frame you are standing on, then carry on (the frame number does not move, the motion is untouched, and it is not an edit). It only does anything in the real-time preview - the export preview replays from the start frame on every read, so it has no history to discard there. The live cell is in the preview= field of the status bar line.

Help
  - {{action:help_usage}} —— show the same copy as the command line --help in the Help panel at the bottom of the window (scrollable, selectable), and that status-bar line takes the same text; under a headless (offscreen) run the panel does not light up - the conclusion goes to the status bar and the command log only
  - {{action:help_about}} —— version / Qt / platform / licences and where to get the sources

What is in the package
  %launcher / %gui / %cli   what a user double-clicks, the window itself, and the CLI. The launcher only starts the window and returns at once, so stdout and the exit code belong to the two programs (on Linux the first two are one file); the CLI does not link Qt.
  Qt %qt                      the runtime and the plugins, both in lib/ (its plugin directories: platforms styles imageformats generic tls networkinformation)
  CPython %cpython                the official embeddable runtime, the whole of it in python/: python3XX.dll, python.exe, the standard library and the ._pth
  python_vendor/                  the pinned pip that %cli pip runs (the wheel and its metadata)
  python_scripts/                 the mmdm library and built-in Python functions connected to Qt actions
  plugins/                        the plugins that ship with the package: one directory per plugin, and its directory name is the package the window imports when it starts (see the section below)
  C/C++ runtime                  app-local wherever it is not part of the system; on Linux it is the distribution's (glibc / libstdc++), and nothing has to be installed on either
  licenses/                       licences and third-party notices; how to get the Qt sources: licenses/Qt-SOURCE-OFFER.txt
  docs/                           the documents that ship with the package: SKILL.md and CONTROL-PORT.md
  mcp/                            the agent front end that ships with the package (the wrapper program and its two shims): put this folder on PATH, see the section below
  manifest.json                   the manifest inside the package: the relative path and the sha256 of every file

{{variant:minimal}}
MikuMikuDream %version minimal (%platform)

This package is the command line and the MCP client for MikuMikuDream: it runs
scripts and windowless sessions. It has no GUI: Qt, PySide6, plugins, the Python
runtime, its standard library and caches are not in the package.

Install a standard CPython %series.x of the same architecture first. On Windows put
the directory holding %python_dll on PATH; on Linux the dynamic loader must find
%python_so. %cli --python-info tells which interpreter it uses and why.

The package has no pip command and keeps no package directory: Python packages are
the ones your CPython installation already provides (its site-packages and user site,
including PYTHONUSERBASE). Install them with that interpreter's own pip.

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
one operator's manual, and docs/SKILL.md is the guide for an agent. With the mcp/
folder on PATH, save a script such as:
    import mmdm
    print(mmdm.ops.state()["frame"])
and run it in the session behind the control port with:
    mmdm-mcp run script.py

What is in the package
  %cli                     the command line and the windowless host (it does not link Qt)
  %mcp    the MCP client of a session's control port (put its folder on PATH; see below)
  python_scripts/mmdm/     __init__.py, _callback.py, ops.pyi, py.typed
  docs/                    SKILL.md and CONTROL-PORT.md
  licenses/                licences and third-party notices
  README.txt, README.zh.txt the package in English and Chinese
  C/C++ runtime            the C/C++ runtime where it is not part of the system

{{end}}
Using the package from an agent (the client folder and the skill)
  put the mcp/ folder on PATH: it holds the program that let an agent drive this session.
  copy the documents that ship in the package into the place your harness reads skills from: docs/*.
  the usual place for a skill is .agents/skills/mikumikudream/ under your home directory, or .agents/skills/mikumikudream/ under the working directory - follow whatever your harness actually does.

{{variant:portable}}
Where the data lives (config / projects / cache / packages)
  unpacked somewhere writable  => the data sits next to the exe: config/ projects/ cache/ packages/
  unpacked somewhere not writable (Program Files, say) => it falls back to the per-user data place (%LOCALAPPDATA%\MikuMikuDream on Windows, $XDG_DATA_HOME or ~/.local/share/MikuMikuDream on Linux)
  in both cases %cli --data-dir tells you which one is in effect.

Packages you install yourself (the packages/ directory under the data root)
  what the interpreter imports is the standard library, the pip in python_vendor/, the Qt binding that ships with the package, and whatever is installed under packages/ - numpy, Pillow or anything else of that kind is not in the package.
  %cli pip install numpy      install it under packages/ with the pip that ships with the package (%cli pip list says what is installed now)
  %cli pip uninstall numpy    take it out again
  %cli pip runs the pinned pip bundled in python_vendor/ with the package's own interpreter; pip's arguments, streams and exit status pass straight through, no PATH Python is used, and wheels are the default (source builds are not part of this package). Its commands include install, uninstall, list, show, check, freeze, --upgrade and -r/--requirement; --index-url names another index and --no-index --find-links <folder> installs from a machine with no network.
  the pip in python_vendor/ and the package's own Python and Qt are never modified: installations land under the packages/ directory, and changing MMDM_DATA_DIR gives an environment of its own.
{{variant:minimal}}
Where the data lives (config / projects / cache)
  unpacked somewhere writable  => the data sits next to the exe: config/ projects/ cache/
  unpacked somewhere not writable (Program Files, say) => it falls back to the per-user data place (%LOCALAPPDATA%\MikuMikuDream on Windows, $XDG_DATA_HOME or ~/.local/share/MikuMikuDream on Linux)
  in both cases %cli --data-dir tells you which one is in effect.

Python packages (from your CPython installation)
  what the interpreter imports is the standard library, site-packages and the user site of your CPython installation (PYTHONUSERBASE is honoured), and anything else that installation already has - numpy, Pillow or anything else of that kind is not in the package.
  Install packages with that interpreter's own pip (for example python -m pip install --user numpy); this package ships no pip command, no private Python and no package directory, and changing MMDM_DATA_DIR only moves the data root.
{{end}}
{{variant:portable}}

Plugins (the plugins/ directory next to the exe)
  Each plugin is a directory under plugins/ beside the executable, even in user mode. The shipped plugins add advanced key editing to Edit, and MMD project import and PMX bone renaming to File. Removing a plugin directory and restarting removes only that plugin’s actions.
  To add a plugin, put plugin.py in an importable directory with lowercase letters, digits and underscores. Define register(add_menu_actions) and call, for example, add_menu_actions('file', [('plugin.example.label', run)]), where run is an ordinary Python function. An optional catalog.tsv in that directory is read automatically. Actions append to the chosen menu as a group in the order given. Plugins have the same permissions as built-in scripts; loading failures are isolated, not sandboxed.
  editing a plugin takes a restart: the window imports each plugin once at start-up and does not watch the directory, so a change is read by the next start and not by this one.

Nothing has to be installed: Qt and CPython are both in the package.
{{end}}

Control port (a host opens one at startup)
  the wire protocol itself is written up in the document that ships inside the package: docs/CONTROL-PORT.md (how to find the port number, the shape of one exchange, every request and response field).
{{variant:portable}}
  - {{notice:loopback-only}} —— it binds 127.0.0.1 only: nothing off this machine can reach it (a host with no window reports the port number on the startup line of stdout and in the data directory's config\control-port.json; a host with a window prints just the port number in one cell at the bottom of the window as well)
{{variant:minimal}}
  - {{notice:loopback-only}} —— it binds 127.0.0.1 only: nothing off this machine can reach it (the windowless host reports the port number on the startup line of stdout and in the data directory's config\control-port.json)
{{end}}
  - {{notice:no-authentication}} —— this port has no authentication: no credential, no token and no login of any kind - any process on this machine can connect and drive this session
  - {{notice:not-a-security-boundary}} —— it is not a security boundary: it protects nothing, it only makes the same session scriptable from this machine - do not treat it as a layer of isolation
