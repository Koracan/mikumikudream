# MikuMikuDream control port

Rendered by the packager from this package's machine-readable export; do not edit, the next build overwrites it.

## What this is

{{variant:portable}}
A host is one program holding one session, in one of two shapes: %gui, with a window in front of the
session, or %cli, with no window at all. Either opens one control port on the loopback address when it
starts, which is how other programs on this machine drive the session; nothing authenticates.
{{variant:minimal}}
A host is one program holding one session: in this package that is %cli, with no window at all. It
opens one control port on the loopback address when it starts, which is how other programs on this
machine drive the session; nothing authenticates.
{{end}}

## Finding the port

The host picks the number at startup, so nothing may remember one: it publishes a JSON object with the address,
the port, the pid and the three limits, as `control-port.json` in the config directory of its data root - what
`--data-dir` prints - and prints the same number on its startup line. `%cli --session start` puts a windowless
host in the background and `--session stop` ends it.

A host removes that file when it goes down, and a crash leaves it behind, so a file is not a host: connect,
and let the connection be the reading.

## One conversation

One connection carries one request and one answer - JSON bytes with a NUL byte at the end of each - and the
port then closes it: no handshake, no second request on it, no keep-alive, nothing streamed. Do not half-close
to signal the end of a request; a half-closed connection that waits is dropped before a slow answer comes back.

{{numbers}}

## The two requests

A request names itself in its type member, and a member it does not declare is ignored.

{{requests}}

{{op:run_script}} is the one that runs code: its {{request_field:code}} is one string of Python source, run on the live
session. No request returns a reading of that session, so a client asks for one inside the code it sends, and the
operators {{module:mmdm}} exposes under {{module:mmdm}}.{{module_entry:ops}} are how that code reads and edits anything:
help() reads each one. A run gets a fresh
namespace with an empty {{field:result}} in it already, and what that global holds at the end is the answer's
{{field:result}} cell - JSON-able values only; anything else turns the whole answer into an error naming the key.

{{response_fields}}

## A client in Python

```python
import json
import socket

def ask(host, request):
    body = json.dumps(request, separators=(",", ":")).encode("utf-8") + b"\0"
    with socket.create_connection((host["address"], host["port"])) as sock:
        sock.sendall(body)
        chunks = []
        while (chunk := sock.recv(65536)):
            chunks.append(chunk)
    return json.loads(b"".join(chunks).rstrip(b"\0").decode("utf-8"))

with open("C:/path/to/the/config/directory/control-port.json", encoding="utf-8") as handle:
    host = json.load(handle)
code = "import mmdm\nresult = mmdm.ops.state()"
print(ask(host, {"type": "run_script", "code": code}))
```

## When a request is wrong

A request this port cannot serve at all - not one JSON object, a type it does not serve, the declared field
missing or of the wrong type - comes back with the error status, empty cells and one message line naming what
was wrong and what this port does serve; nothing ran, so sending it again unchanged is not a retry.

A script's own failure is the other kind: the error status with what the script had reached in {{field:result}}, the
traceback in {{field:stderr}}, and one message line naming the exception and where it was raised - a kind about the
code, so fixing it and sending again is worth it.
