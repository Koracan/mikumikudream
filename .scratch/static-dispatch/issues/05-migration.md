# 05: migration

**What to build:** Migrate the complete operator surface and both caller languages. Split into owned work packages at the design gate.

**Blocked by:** 04

**Status:** resolved

- [x] Build both executables; no fixed-name call resolves through a string registry; Python visible surface unchanged.
- [x] Record verdict and evidence here.

All 96 operators (30 families, 63 visible) are declared once in `src/operators/catalog/*.inc` and bound once through `MMDM_BIND`; verified 96 unique `MMDM_CALL` and 96 unique `MMDM_BIND`. Group tickets 07–11 record per-family checks. `calls.h`/`catalog.inc` carry only declarations; CLI and GUI `--api-json` match baseline for all 96, CLI `--python-stub` is byte-identical, and Python binds typed adapters at module install. GUI and Python callers have no per-call name lookup or generic `Params`; the C++ dynamic `Params` surface was removed once no caller remained. Final full-tier result is recorded in ticket 06.
