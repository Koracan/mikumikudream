# Static operator dispatch

## Problem
Repeated binary search by operator name costs about 150 ns per lookup per user report. The prior isolated prototype (prototype/static-operators) only proved two unary integer operations. Explore before changing production; stop with concrete evidence if whole-surface static dispatch is infeasible.

## User stories
- C++ callers know operator and argument names, not IDs. The compiler checks known calls and types. Typed results should be accessible without dynamic plumbing.
- Python callers retain the visible names, signatures, defaults, docs, errors and answers. Binding to the corresponding C++ entry does not search the operator table per call.
- Maintainers declare each fact once. Dynamic clients can resolve actual runtime names once then reuse the binding.

## Solution and decisions
Explore direct typed functions or generated equivalents covering every family, including heterogeneous optional params. Keep a single authority for session mutation through OperatorDoor, history and write capabilities, validation, scopes, event order and renderer differences. Avoid runtime generic Params and erased implementation dispatch on static paths. Do not mistake lookup caching alone for completion. Research tickets edit only their own issue. The lead selects or rejects a concrete design before implementation. No changes to tests before src implementation. Follow AGENTS.md.

## Out of scope
- Changing Python contracts or API version.
- Changing domain behaviour, history, session semantics or visibility.
- Removing support for genuinely dynamic names or exposing numeric IDs.
- Shipping the throwaway prototype or unrelated optimizations.
