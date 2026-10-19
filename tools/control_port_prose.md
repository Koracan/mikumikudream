# MikuMikuDream control port

This file is written by the packager out of the control-port block of the machine-readable export
that the window program in this package prints (and that is the export the packager reads for every
document in this directory), so every name and every number below is a name and a number that binary
really has. Do not edit it: the next build overwrites it.

## What this is

A host opens one control port while it holds a session: a listener on the loopback address that
any program on the same machine may connect to in order to drive the session that host holds. A host
with a window in front of the session and a host with no window at all are both such hosts, and
either one opens the port when it starts. One connection carries one request and one response, and
that is the whole surface.

{{protocol}}

The number the port listens on is not fixed, so the host reports it in two places at once, and both
carry one and the same number: the line it prints on standard output when it starts, and a file it
writes into the config directory of its data directory, called control-port.json. A host with a
window shows that same number on the status bar as well. Read whichever one is convenient. The host
removes that file when it goes down normally, and picks a new number the next time it starts.

The port is shaped by the numbers below as well. They are what this build is running with, and the
same values are in the port file and in every answer, so a client reads them instead of assuming
them.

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

## Writing a request

A request is one JSON object. The table below is the whole vocabulary of member names: a member
whose name is not in it is refused by name rather than ignored, so a typo is answered instead of
being quietly dropped.

One member is required - the one that says which request this is. The rest are read by the requests
that declare them, and one of those arriving with a request that has no use for it is refused by
name as well. Values are typed: a string where a string is expected, an object where an object is
expected, and a value of the wrong type is refused by name too.

{{request_fields}}

## The requests

Two kinds of host serve this port and this document is written for both of them: the one that shows a
window in front of the session, and the one that holds a session with no window at all. Who serves a
request is a line of every section below - the first table the declaration is made of is the one every
host is built with, the second is the one a front end carries only where that layer is declared - and a
host answers for itself on that point in the answer to a status request.

The script path is one of the first table's requests, {{op:run_script}}: it runs Python in this host's
session, so a script runs on a host of either kind.

Each section below carries the sentence the binary has for that request, the request fields it takes,
who serves it and the thread that answers it. A field a section does not list is not merely ignored
for that request - it is refused by name.

{{ops}}

## What a response looks like

Every answer is one JSON object whose members are the fields below. An answer to a request that ran
carries the readings of the session at the moment the request finished; an answer to a request that
was refused carries the reason instead, and a refusal means nothing was done.

{{response_fields}}

Beyond those members, an answer carries blocks of readings that are not part of the envelope.

The first block appears only in the answer to the request that asks for it: the readings those
panels hold themselves right now. Every other answer leaves that block out entirely, because
reading a panel is a request of its own and not something every answer does.

{{widget_fields}}

Another block of that first kind appears in the answer to the request that asks for it as well: how
long each phase of this session's work has taken so far, as a call count and a total in
milliseconds. It is a reading of its own for the same reason, and what a caller measures with it is
the difference between two reads of it: read it, run one command, read it again. Every other answer
leaves it out entirely.

{{phase_fields}}

A third block of that first kind is the window's own readings: its geometry, the host thread's own
counters, whether a modal is up right now and what the status bar holds. It is a reading of its own
for the same reason, and it is asked for by name as well, so every answer that does not ask for it
leaves it out entirely.

{{window_fields}}

The second block appears in every answer and says how far the work behind that answer got.

{{status_fields}}

The third block appears in every answer as well: the numbers in force for this connection, so a
client reads them off the answer instead of guessing them.

{{limit_fields}}

What an answer carries is the session's own state, and nothing else that costs something: the digest
of the session's edit data, the bytes of the product this session would write back and the sha of
those bytes, and the identity of the batch the viewport would upload are absent from every answer
here. They are produced only when a request names them, and a request names them through the script it
runs (the operators the Python API document beside this one lists: mmdm.invoke_operator('evidence')
and mmdm.invoke_operator('appearance')). A cell nobody named is absent - not an empty value and not
the copy of an older answer - so an answer never has to be compared with the one before it to know
which cells are real. The readings the panels hold, the phase accumulations and the window's own
readings are the three on-demand blocks above (the widgets request, the phases request and the window
request), and they are absent from every answer that is not the one request which asks for them. The
session's own state is not one of those blocks, and it carries no cell that says whether a window is
there at all: having a window is a host's own fact and not the session's, and the line under every
request above is where a host says which requests it serves - a front end that declares no window layer
serves no window request at all.

Every reading above is read from the preview the session is in. The real-time preview is the one you
look at: the world continues from the state it has and no scrub resets it, so it is what the person
editing sees, and a reading taken there is not reproducible. The export preview is the one delivery
and criteria read: the world runs from the start frame to the frame you ask for, so the same reading
comes back bit for bit. The shortest path to a reproducible reading is therefore to switch the session
to the export preview first and then ask for it - the mode is named when the session is opened, and
export is what a session runs unless it is asked for the other.

The switch itself is the operator set_preview, which the Python API document beside this one
lists: it sets the value it is given and never toggles, and a name that is not one of the two is
refused by name instead of falling back to the default. The window's View menu carries that same
command, and the entry parameter --preview declares the mode when the session is opened. A session
whose window is a real one this platform can actually draw in opens in the real-time preview; every
other session, and so every session driven through this port on a machine with no such window, opens
in the export preview.

Switching to the export preview is synchronous: the session rebuilds the world and runs it from the
start frame to the frame the session stands on, pre-roll included, and the answer comes back when
that run has finished. That is what a client is waiting for, and it is the one wait a switch is worth.
Switching back to the real-time preview pays none of it: the world carries on from the state it has,
and going there and back leaves the export preview's readings exactly where they were.

Editing means the same thing in both previews: the same edit writes the same bytes, bit for bit, so
the real-time preview cannot reach the product that delivery reads. The named command reset_physics
discards the world's history and reseeds the world on the frame the session stands on, then carries
on: it does not touch the motion, it does not move the frame number, and it is not an edit, so no
undo entry appears. It does something only in the real-time preview, because the export preview runs
from the start frame again on every read and has no history to discard there; outside the real-time
preview the command is refused by name.

## Queueing and busy

Every host hands this port one beat of its own thread - the window host off the timer that runs that
thread, a host with no window off the loop that keeps it alive - and one and the same place in the
port takes the next request on that beat. The envelope line under each request is therefore the whole
of the queueing rule for it: which thread answers it, and what that means for a request that arrives
while one is running.

What holds that beat up is not a request going wrong: a modal dialog being up, or a long export being
pumped, holds the queue where it stands until the host's thread is its own again.

A client that cannot wait for its turn does not have to sit there, because the one request that stops
work already running is {{op:kill}} - the one from the class in the next section that stops it. That
class is answered by the wire thread, so the stop still gets through while the host's thread is stuck
inside the very request it is meant to stop. A timeout is not that stop; a timeout only gives up on
the answer.

## Control-class requests

A second class of requests is answered by the wire thread itself, without the host's thread and
without reading the session. While the host's thread is stuck inside a long request these are the only
answers that still come out, and a request belongs to this class because it needs nothing the
window holds - no session reading and no widget reading. The table below says, per request, why it
cannot simply wait its turn.

{{control_ops}}

Because those answers never read the session, they also never carry the session readings. The
fields below are absent from them, and absent means absent: not an empty value and not a copy of an
older answer.

{{control_absent_fields}}

What they carry instead is the port's own account: which request it is running right now, whose it
is and how long it has been running; which request a stop stopped; how many waiting requests that stop
emptied out of the queue; and how many requests nobody is waiting for any more, because the caller
closed its half of the connection while the request was still running or still queued. That last
number is what tells a client which work is worth stopping by name; it is a reading of its own and
does not stand for a response that could not be written or one nobody collected. That block is the
port's own receipt and not a session reading, so it is still there to be read while the host's
thread is stuck inside the very request it names.

{{control_block_fields}}

## Exit codes

Driving this window through the port and driving the same work from a command line end in one and
the same verdict, and every front end reports that verdict in the same way. The table below is that
one mapping: an answer carries the code, so a client that only wants to know whether the request
was judged yes reads the code instead of parsing text. The name in each row is how this
document calls that code: a reader that would rather not remember a number matches on it.

{{exit_codes}}

## When a request is wrong

A wrong request is answered rather than dropped, and the answer says which member or which value
was wrong: a name that is not in the vocabulary, a request that names no operation, a value of the
wrong type, a request that is not a JSON object at all. Each of those is refused by name, and a
refusal means that nothing ran and nothing was written.

Two things about the timing and the shape of those answers are worth knowing before writing a
client.

- The wire layer settles what it can settle before anything is queued: one connection too many, a
  request larger than the limit in force, a client that did not deliver a whole request in time.
  Those answers come without the request having run and without it having taken a place in the
  queue ahead of the requests that will run.
- Every refusal carries its one sentence twice: once where a run puts what it printed, and once in
  the member that holds the refusal itself, so a client can show either without reading the other.
  The member that names the operation is empty when the request never got that far - a request that
  is not a JSON object, or one whose members do not fit the vocabulary.

## Three facts about this port

These are properties of the port as a whole rather than anything the machine-readable export
carries, and a client author needs them before relying on this channel.

- There is no authentication here of any kind. A connection is accepted because it arrived on the
  loopback address, and nothing else is asked of it: no password, no token, no handshake and no
  notion of who is calling. Any process on this machine that can open a socket - under any account -
  can connect and drive the session the user is looking at.
- The listener is bound to the loopback address and to nothing else. Traffic from another machine
  cannot reach it, and that is the whole of the isolation it has.
- It is not a security boundary. It establishes no trust and guards nothing, and it separates no
  two things. All it does is make the session the user has open drivable from a script on the same
  machine. Do not use it as a sandbox and do not count on it as a line between trust levels: a
  process that can reach the port can already do whatever that session can do.
- The consequence of those three is the one a session's own life has. Starting a session - the
  window's own, or a background host's - is opening such a port on this machine: while it is up, any
  process here that can open a socket can run anything in that session, so a session you started and
  no longer need is a port to take down rather than leave listening. Ask the host to go down
  ({{op:quit}}), and close the window when the window is what holds the session. Nothing here keeps a
  log file either: what a session did is in the session's own account, a reading of the run that did
  it, so there is no second place to go looking for it and nothing left behind to collect.
