# MikuMikuDream internal operators

Generated file: the packager renders it from the --api-json output of the window program in
this package, in the same pass and from the same export as the Python API document beside it.
Do not edit it - the next build overwrites it.

This document is the other half of that one: the operators this build registers and does not
list, each of them with the name it answers to, the parameters it takes, the ways it is
honoured on, and the one cell that says whether a call is a reading or acts. Every
name and every value under it comes out of that machine-readable export, so a name written
here is a name this build really has.

It is not a compatibility promise. The internal names may be renamed, take other parameters
or disappear between builds, and the export's schema number does not move for that, so nothing
in this document is something a script may lean on across a version; the half that is promised
is the one the document beside this one holds.

Read it when you are driving this build and the name you need is not on the --help page: this
is where the internal half is written down, and it is also the shortest way to see how far a
window can be driven without opening the source.

{{version}}
{{schema}}

## Operators

One section per internal entry, in the order the export reports them: the heading is the
operator's name, then the sentence it carries, the context line, whether it writes edit data,
the ways it is honoured on, its parameter table and the line that says whether a call is a
reading.
<!-- values/open: (any value) -->
{{operators}}
