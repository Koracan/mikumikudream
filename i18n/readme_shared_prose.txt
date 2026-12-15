{{block:agent}}
Using the package from an agent (the client folder and the skill)
  put the mcp/ folder on PATH: it holds the program that let an agent drive this session.
  copy the documents that ship in the package into the place your harness reads skills from: docs/*.
  the usual place for a skill is .agents/skills/mikumikudream/ under your home directory, or .agents/skills/mikumikudream/ under the working directory - follow whatever your harness actually does.
{{block:data}}
Where the data lives (config / projects / cache / packages)
  unpacked somewhere writable  => the data sits next to the exe: config/ projects/ cache/ packages/
  unpacked somewhere not writable (Program Files, say) => it falls back to the per-user data place (%LOCALAPPDATA%\MikuMikuDream on Windows, $XDG_DATA_HOME or ~/.local/share/MikuMikuDream on Linux)
  in both cases %cli --data-dir tells you which one is in effect.
{{block:packages}}
Packages you install yourself (the packages/ root under the data root)
{{variant:portable}}
  what the interpreter imports is the standard library, the Qt binding that ships with the package, and whatever sits in the packages/ root - numpy, Pillow or anything else of that kind is not in the package.
{{variant:minimal}}
  what the interpreter imports is the standard library that CPython installs, and whatever sits in the packages/ root - numpy, Pillow or anything else of that kind is not in the package.
{{end}}
  %cli packages install numpy      fetch it with a pip of your own and put it there (%cli packages list says what the root holds now)
  %cli packages remove numpy       take it out again
  a pip of your own does the fetching ('<python> -m pip'; $MMDM_PIP_PYTHON names the interpreter to ask, and pip 23 or newer is required), and the wheels are chosen for this interpreter's own version and platform, not for that pip's. Everything after -- goes to pip unchanged: --index-url for another index, --no-index --find-links <folder> for a machine with no network.
  the root is rebuilt whole on every install and remove, out of the requirements.txt inside it, and it is swapped in only after every module it names has really been imported: a tree that does not import is refused and the previous one stays as it was.
{{block:control_port}}
Control port (a host opens one at startup)
  the wire protocol itself is written up in the document that ships inside the package: docs/CONTROL-PORT.md (how to find the port number, the shape of one exchange, every request and response field).
{{variant:portable}}
  - {{notice:loopback-only}} —— it binds 127.0.0.1 only: nothing off this machine can reach it (a host with no window reports the port number on the startup line of stdout and in the data directory's config\control-port.json; a host with a window prints just the port number in one cell at the bottom of the window as well)
{{variant:minimal}}
  - {{notice:loopback-only}} —— it binds 127.0.0.1 only: nothing off this machine can reach it (the windowless host reports the port number on the startup line of stdout and in the data directory's config\control-port.json)
{{end}}
  - {{notice:no-authentication}} —— this port has no authentication: no credential, no token and no login of any kind - any process on this machine can connect and drive this session
  - {{notice:not-a-security-boundary}} —— it is not a security boundary: it protects nothing, it only makes the same session scriptable from this machine - do not treat it as a layer of isolation

