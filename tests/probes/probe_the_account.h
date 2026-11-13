#pragma once

class Probe;

//   The account of the writes: one road from a write gate to the history, read on a host of its own and after every
//   other family, so the cells this probe fills in the store and the counters it moves change no reading above it.
void probe_the_account(Probe &probe);
