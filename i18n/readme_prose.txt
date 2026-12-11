MikuMikuDream %version portable (%platform)

Double-click %launcher to open the window, or run %gui from a terminal (it is an editor: the window holds a session of its own).
The command line is %cli, for example:
    %cli --help
    %cli --version
    %cli --python-info      (which CPython runtime it uses, and why)
    %cli --data-dir         (where the data directory is and why; it creates it)

Installing a model and a motion (follow along)
  the name on each line below is the menu item itself; every one of them is read out of the text catalog the window takes its own words from.
  the order is the menu order: install the model first, then the motion, then scrub / key / save.

  - {{action:new_project}} —— clear the session
  - {{action:import_pmx}} —— pick a .pmx to install a model (it is drawn in the viewport and its bones are listed in the structure view)
  - {{action:import_vmd}} —— pick a .vmd to load its motion into the current model (there are frames to scrub on the timeline at the bottom)
  - {{action:open_project}} —— open a project file saved earlier: the model references and the embedded motion come back together, and the cursor lands on the frame that was saved
  - {{action:save_project}} —— write the current session out as a project file (the model is referenced by a relative path, the motion is embedded) - pick it up again next time
  - {{action:export_baked_vmd}} —— pick the models to bake, the frames to write and where the files land: one VMD per model, each with the manifest that says what it was baked from (the same bytes an export_baked_vmd call writes)
  - {{action:quit}} —— close the window
  - {{action:undo}} —— undo the last edit (one outermost scope = one step: a call, or a script; scrubbing does not enter the undo stack)
  - {{action:redo}} —— put back the step that was undone
  - {{action:keypose}} —— click a bone in the structure view on the left first, then write the pose you see at this frame as a key
  - {{action:edit_start_frame}} —— ask for the frame this timeline begins at and write it (one undo step; a cursor that stood before it is brought along, and keys before it stay in the motion, hidden)
  - {{action:view_viewport}} —— show / hide the viewport
  - {{action:view_timeline}} —— show / hide the time view (its columns are whole frames and its diamonds are the keys)
  - {{action:view_structure}} —— show / hide the structure dock on the left (the rows of this session: the scene camera, the model, its bones and its morph groups; clicking a row selects it)
  - {{action:view_properties}} —— show / hide the properties dock on the right (the numbers of the selected bone, or the weight of the selected morph; a field commits on Enter and is previewed while typing)
  - {{action:view_attach}} —— attach the viewport to the scene camera: the picture then follows the camera track's own framing, the three mouse gestures write that camera instead of the editor camera, and Return lands this frame's framing as one camera key
  - {{action:view_physics}} —— turn this session's physics preview on / off: on = really advance the physics with the stable profile (the same one the export and the command-line bake use by default), off = pure FK / IK (none). The current state is on that status-bar line (profile= / physics=); flipping it switches the profile in place (the models, their motions, the undo stack and the selection stay exactly as they were)
  - {{action:view_preview_export}} —— switch this session to the export preview: the world runs continuously from the start frame to the frame you stand on, bit for bit reproducible - what delivery and the criteria read. The live cell is in the preview= field of the status bar line.
  - {{action:view_preview_real_time}} —— switch this session to the real-time preview: the world keeps going with the state it has and is not reproducible - editing is what looks at this one. The live cell is in the preview= field of the status bar line.
  - {{action:view_gizmo}} —— draw the three handles over the selected bone, or leave them out
  - {{action:view_grid}} —— draw the world grid on the ground, or leave it out
  - {{action:view_axes}} —— draw the three world axes (red x, green y, blue z) in the viewport, or leave them out
  - {{action:view_reset_physics}} —— discard the physics world's history and reseed it on the frame you are standing on, then carry on (the frame number does not move, the motion is untouched, and it is not an edit). It only does anything in the real-time preview - the export preview replays from the start frame on every read, so it has no history to discard there. The live cell is in the preview= field of the status bar line.
  - {{action:play_pause}} —— start or stop the resident playback beat (the same thing the play button on the timeline does)
  - {{action:view_bones}} —— draw the overlay layer with the gpu renderer - the selected model's bone markers (one marker per bone: a circle for a bone that cannot translate, a square for one that can), a line to each child, the IK bone's gap filled, and the scene camera's gizmo (its frustum and its gaze dot) - or leave it out: it is off by default
  - {{action:step_back_one}} —— move the cursor back one frame (it stops at the first frame); the world is not run
  - {{action:step_forward_one}} —— move the cursor forward one frame (only the first frame clamps a step); the world is not run
  - {{action:step_back_ten}} —— move the cursor back ten frames (it stops at the first frame); the world is not run
  - {{action:step_forward_ten}} —— move the cursor forward ten frames (only the first frame clamps a step); the world is not run
  - {{action:view_console}} —— show / hide the Python console at the bottom of the window (it starts hidden): one line at a time, on this window's session, its namespace kept between lines
  - {{action:help_usage}} —— show the same copy as the command line --help in the Help panel at the bottom of the window (scrollable, selectable), and that status-bar line takes the same text; under a headless (offscreen) run the panel does not light up - the conclusion goes to the status bar and the command log only
  - {{action:help_about}} —— version / Qt / platform / licences and where to get the sources

What is in the package
  %launcher / %gui / %cli   what a user double-clicks, the window itself, and the CLI. The launcher only starts the window and returns at once, so stdout and the exit code belong to the two programs (on Linux the first two are one file); the CLI does not link Qt.
  Qt %qt                      the runtime in lib/, the plugins under plugins/ (platforms styles imageformats generic tls networkinformation)
  CPython %cpython                the official embeddable runtime, the whole of it in python/: python3XX.dll, python.exe, the standard library and the ._pth
  python_scripts/                 the built-in scripts that ship with the package: the mmdm library and one directory per group, and the menu rows run them by module name
  plugins/                        the plugins that ship with the package: one directory per plugin, and its directory name is the package the window imports when it starts (see the section below); Qt's own plugin directories sit beside them
  C/C++ runtime                  app-local wherever it is not part of the system; on Linux it is the distribution's (glibc / libstdc++), and nothing has to be installed on either
  licenses/                       licences and third-party notices; how to get the Qt sources: licenses/Qt-SOURCE-OFFER.txt
  docs/                           the documents that ship with the package: SKILL.md and CONTROL-PORT.md
  mcp/                            the agent front end that ships with the package (the wrapper program and its two shims): put this folder on PATH, see the section below
  manifest.json                   the manifest inside the package: the relative path and the sha256 of every file

Using the package from an agent (the client folder and the skill)
  put the mcp/ folder on PATH: it holds the wrapper program (mmdm-mcp.py) and the two shims (mmdm-mcp, mmdm-mcp.ps1) that let an agent drive this session.
  copy the documents that ship in the package into the place your harness reads skills from: docs/*.
  the usual place for a skill is .agents/skills/mikumikudream/ under your home directory, or .agents/skills/mikumikudream/ under the working directory - follow whatever your harness actually does.

Where the data lives (config / projects / cache / packages)
  unpacked somewhere writable  => the data sits next to the exe: config/ projects/ cache/ packages/
  unpacked somewhere not writable (Program Files, say) => it falls back to the per-user data place (%LOCALAPPDATA%\MikuMikuDream on Windows, $XDG_DATA_HOME or ~/.local/share/MikuMikuDream on Linux)
  in both cases %cli --data-dir tells you which one is in effect.

Packages you install yourself (the packages/ root under the data root)
  what the interpreter imports is the standard library, the Qt binding that ships with the package, and whatever sits in the packages/ root - numpy, Pillow or anything else of that kind is not in the package.
  %cli packages install numpy      fetch it with a pip of your own and put it there (%cli packages list says what the root holds now)
  %cli packages remove numpy       take it out again
  a pip of your own does the fetching ('<python> -m pip'; $MMDM_PIP_PYTHON names the interpreter to ask, and pip 23 or newer is required), and the wheels are chosen for this interpreter's own version and platform, not for that pip's. Everything after -- goes to pip unchanged: --index-url for another index, --no-index --find-links <folder> for a machine with no network.
  the root is rebuilt whole on every install and remove, out of the requirements.txt inside it, and it is swapped in only after every module it names has really been imported: a tree that does not import is refused and the previous one stays as it was.

Plugins (the plugins/ directory next to the exe)
  a plugin is a directory under plugins/ that holds plugin.py, and the one that ships is plugins/mmd_pmm: it adds Import MMD Project… to the File menu. In user mode, where the data lives in your own directory, the plugin is still read from plugins/ next to the exe; a plugin of the same name under the data root wins, and the window says on stderr that it skipped the other one.
  to add one: make plugins/<name>/ with plugin.py in it (the name holds lowercase letters, digits and underscores only) and define register(host) there; host.add_menu_row(menu='file', name='…', label='…', run=…) adds a row. A plugin is ordinary Python with the trust of the program's own scripts (it reads the whole disk and calls every operator): there is no sandbox here, only failure isolation.
  editing a plugin takes a restart: the window imports each plugin once at start-up and does not watch the directory, so a change is read by the next start and not by this one.

Nothing has to be installed: Qt and CPython are both in the package.

Control port (a host opens one at startup)
  the wire protocol itself is written up in the document that ships inside the package: docs/CONTROL-PORT.md (how to find the port number, the shape of one exchange, every request and response field).
  - {{notice:loopback-only}} —— it binds 127.0.0.1 only: nothing off this machine can reach it (a host with no window reports the port number on the startup line of stdout and in the data directory's config\control-port.json; a host with a window prints just the port number in one cell at the bottom of the window as well)
  - {{notice:no-authentication}} —— this port has no authentication: no credential, no token and no login of any kind - any process on this machine can connect and drive this session
  - {{notice:not-a-security-boundary}} —— it is not a security boundary: it protects nothing, it only makes the same session scriptable from this machine - do not treat it as a layer of isolation
