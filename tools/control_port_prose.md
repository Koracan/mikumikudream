# MikuMikuDream control port

This file is written by the packager out of the control-port block of the machine-readable export
that the window program in this package prints (and that is the export the packager reads for every
document in this directory), so every name and every number below is a name and a number that binary
really has. Do not edit it: the next build overwrites it.

## What this is

A host opens one control port while it holds a session: a listener on the loopback address that any
program on the same machine may connect to in order to drive the session that host holds. A host with
a window in front of the session and a host with no window at all are both such hosts, and either one
opens the port when it starts. Both of them serve the same two requests; there is no second half of
this document for one kind of host.

{{protocol}}

The number the port listens on is not fixed, so the host reports it in two places at once, and both
carry one and the same number: the line it prints on standard output when it starts, and a file it
writes into the config directory of its data directory, called control-port.json. Read whichever one
is convenient. The host removes that file when it goes down, and picks a new number the next time it
starts. The one way to number a client wrongly is to remember a number instead of reading one.

The port is shaped by the numbers below as well. They are what this build is running with, and the
same values are in the port file and on that startup line, so a client reads them instead of
assuming them.

{{numbers}}

## One conversation

One connection carries exactly one request and exactly one response.

- The client connects to the number the host reports.
- The client sends one compact JSON request, and a single NUL byte ends it. That NUL byte is the
  whole of the shape: the client does not shut down the writing half to say it has finished
  sending, and it has no reason to - it leaves the connection open and reads the answer to its end.
- Closing the writing half still counts as having sent the whole request, because the port accepts
  that as well. It is not the shape to write a client in: a connection that has been half-closed
  and then left idle is dropped by the environment long before a slow answer can come back, and
  that answer is lost on the way. The request ends at its NUL byte.
- The port reads that request, runs it, and sends one JSON response, also ended by a single NUL
  byte.
- The port closes the connection. There is no second request on the same connection, no handshake
  before the first one, and no session that outlives the connection.

Nothing is streamed and no partial answer is ever sent: an answer arrives as one piece, or the
connection fails and no answer arrives at all.

## The two requests

A request is one JSON object. One member says which request it is; the rest is read by the request
that declares it. A member a request does not declare is ignored rather than answered, so a request
that is not one of these two is a request this port does not serve. Values are typed: a string where
a string is expected, and an object where an object is expected.

Two hosts, one table: every host that opens this port serves every request below. Each section
carries the sentence the binary has for that request, the request fields it takes, and which thread
answers it. The last line of the section that does not queue says why it cannot wait its turn.

{{requests}}

An answer is one JSON object, and every answer carries all of these cells, whether the request ran
or not. The script puts things into the cell named result; what it prints goes into the two stream
cells, and a run that raised carries its traceback in stderr.

{{response_fields}}

A script's own reading is a request as well: there is no request that reads the session, the window
or this port, so a client that wants a reading asks for it inside the code it runs, and it comes back
in result or on the stream it printed it to. The operators the Python API document beside this one
lists are all reachable that way, including the one that reads the phase table.

## When a request is wrong

There is one error channel and one predicate. A request is a protocol error when it is not one JSON
object, when its type names no request this port serves, when the field that request needs is
missing or is not the type it is declared as, when it is larger than the request limit, or when the
client did not deliver it whole within the limit for that.

Every one of those answers the same five cells with the status error, the empty object in result,
an empty standard output and an empty standard error, and one line in message naming what was wrong
and what this port does serve. Nothing was done for such a request, so there is nothing else to read
about it.

A script that raises is not one of those. It is the script's own failure: the answer says error,
result carries whatever the script had put there when it raised, stderr carries the whole
traceback, and message carries one line naming the exception and the place it was raised. A script
that is interrupted by a kill reads as that too, and says so in its message instead of blaming the
script's code.

What a client should not do is treat a missing answer as a slow one. While the host's thread is busy
inside the request in front of it, the port keeps answering, and the one request that stops work
already running is answered by the port's own thread - it does not wait for its turn. A forgotten
script that never returns takes the whole host's thread with it, so a client that ran one knows
where to go.
