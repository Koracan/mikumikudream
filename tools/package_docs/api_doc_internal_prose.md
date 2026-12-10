# MikuMikuDream internal operators

Generated file: the packager renders it from the --api-json output of the window program in
this package, in the same pass and from the same export as the Python API document beside it.
Do not edit it - the next build overwrites it.

Every name here begins with an underscore, which is Python's own sign for a name that is not
part of the interface: these operators are callable and catalogued, they are not promised, and
the export's schema number does not move when one is renamed, takes other parameters or goes
away. Every name and every value under it comes out of that machine-readable export, so a name
written here is a name this build really has, and reading it is the shortest way to see how far
a window can be driven without opening the source.

{{version}}
{{schema}}

## Operators

One section per internal entry, in the order the export reports them: the heading is the
operator's name, then the sentence it carries, its parameter table, the line that says
which inputs a call may write, and the shape of the data its answer carries.
<!-- values/open: (any value) -->
{{operators}}
