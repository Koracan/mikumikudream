# 13: Remove the transition machinery

**What to build:** Keep the one complete typed catalog, remove pre-migration registrations, fallback Python _call, generic body/landing, old table assembly, redundant params and any dead declarations. Keep genuinely dynamic resolution and metadata. Own src/operators, src/session and src/host, not GUI.

**Blocked by:** 07–11

**Status:** ready-for-agent

- [ ] All 96 operators have exactly one typed implementation and canonical descriptor. No legacy body, alternate landing, runtime branch on typed(), or broad caller-injected writes. No per-call Python lookup. Keep GUI-buildable transitional dynamic host interface until 12 lands.
- [ ] Review dynamic adapter correctness including malformed inputs and native aggregate bounds for all families; eliminate dead fallback infrastructure and limit remaining generic Args to actual dynamic use.
- [ ] Both builds and API/stub parity, focused tests, verify dynamic and static calls, permissions and failures. No full tier. Record evidence.
