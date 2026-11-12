#pragma once

class Probe;

//   The two families this probe is about - the derivations of a model's constraint graph and the one camera key - and
//   the probe itself. Registration lives beside the probe because these three names have no other caller until the
//   layers are cut over.
void register_the_graphs_families();

void probe_the_graphs(Probe &probe);
