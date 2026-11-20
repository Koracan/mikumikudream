#!/usr/bin/env python3
"""The item protocol. An item module under benchmarks/items/ declares NAME, SURFACE, WHY and PARAMS
at module level and defines measure(env). The parent reads those declarations from the AST and never
imports the module; the child imports it, calls measure(env), and prints one BENCH-RESULT line.

measure(env) returns {"arms": {name: {"unit": str, "note": str, "target_upper": number,
"rounds": [{"round": int, "calls": int, "values": [number, ...]}]}}, "readings": {key: value}}.
"""
import ast
import importlib.util
import json
import os
import sys
from dataclasses import dataclass

BENCHMARKS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BENCHMARKS)
ITEMS_DIRNAME = "items"
RESULT_MARK = "BENCH-RESULT"
SURFACES = ("cli", "gui")
PARAM_TYPES = (bool, int, float, str)


class ItemError(Exception):
    pass


@dataclass(frozen=True)
class Item:
    name: str
    surface: str
    why: str
    params: dict
    module: str
    path: str


def _assignment(tree, name):
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id == name):
            return node.value
    return None


def _string(value, label, problems):
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return value.value
    problems.append("%s is not a string literal" % label)
    return None


def _params(value, label, problems):
    if value is None:
        return {}
    try:
        params = ast.literal_eval(value)
    except (ValueError, TypeError, SyntaxError) as exc:
        problems.append("%s is not a literal dictionary (%s)" % (label, exc))
        return {}
    if not isinstance(params, dict):
        problems.append("%s is not a dictionary" % label)
        return {}
    clean = {}
    for key, default in params.items():
        if not isinstance(key, str) or not key:
            problems.append("%s has a parameter name that is not a non-empty string" % label)
            continue
        if not isinstance(default, PARAM_TYPES):
            problems.append("%s.%s has a default that is not bool, int, float or str"
                            % (label, key))
            continue
        clean[key] = default
    return clean


def collect(root=ROOT):
    """Read every item declaration under benchmarks/items without importing it."""
    directory = os.path.join(root, "benchmarks", ITEMS_DIRNAME)
    if not os.path.isdir(directory):
        return [], []
    items, problems, seen = [], [], {}
    for filename in sorted(os.listdir(directory)):
        if not filename.endswith(".py") or filename.startswith("_"):
            continue
        path = os.path.join(directory, filename)
        label = os.path.join("benchmarks", ITEMS_DIRNAME, filename)
        try:
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError as exc:
            problems.append("%s: cannot be read (%s)" % (label, exc))
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            problems.append("%s: cannot be parsed (%s)" % (label, exc))
            continue
        name = _string(_assignment(tree, "NAME"), label + ": NAME", problems)
        surface = _string(_assignment(tree, "SURFACE"), label + ": SURFACE", problems)
        why = _string(_assignment(tree, "WHY"), label + ": WHY", problems)
        params = _params(_assignment(tree, "PARAMS"), label + ": PARAMS", problems)
        if name is None or not name.strip():
            if name is not None:
                problems.append("%s: NAME is empty" % label)
            continue
        if surface not in SURFACES:
            if surface is not None:
                problems.append("%s: SURFACE is %r, not one of %s"
                                % (label, surface, ", ".join(SURFACES)))
            continue
        if why is None:
            continue
        if not why.strip():
            problems.append("%s: WHY is empty" % label)
            continue
        if name in seen:
            problems.append("%s: NAME %r is already used by %s" % (label, name, seen[name]))
            continue
        seen[name] = label
        module = os.path.relpath(path, os.path.join(root, "benchmarks")).replace(os.sep, "/")
        items.append(Item(name=name, surface=surface, why=why, params=params,
                          module=module, path=path))
    items.sort(key=lambda entry: entry.name)
    return items, problems


def by_name(items, name):
    for entry in items:
        if entry.name == name:
            return entry
    return None


def _declared(module):
    name = getattr(module, "NAME", None)
    surface = getattr(module, "SURFACE", None)
    why = getattr(module, "WHY", None)
    params = getattr(module, "PARAMS", {})
    if not isinstance(name, str) or not name.strip():
        raise ItemError("the item module declares no NAME")
    if surface not in SURFACES:
        raise ItemError("the item module declares SURFACE %r, not one of %s"
                        % (surface, ", ".join(SURFACES)))
    if not isinstance(why, str) or not why.strip():
        raise ItemError("the item module declares no WHY")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise ItemError("the item module declares PARAMS as %s, not a dictionary"
                        % type(params).__name__)
    return name, surface, params


def load(module_path, root=ROOT):
    path = module_path
    if not os.path.isabs(path):
        path = os.path.join(root, "benchmarks", path.replace("/", os.sep))
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise ItemError("the item module is not on disk: %s" % path)
    directory = os.path.dirname(path)
    if directory not in sys.path:
        sys.path.insert(0, directory)
    module_name = "bench_item_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ItemError("the item module cannot be imported: %s" % path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def default_binary(surface):
    filename = ("mmdm.exe" if os.name == "nt" else "mmdm") if surface == "cli" \
        else ("mmdm_gui.exe" if os.name == "nt" else "mmdm_gui")
    return os.path.join(ROOT, "build", filename)


def run_one(module_path):
    from env import Env

    module = load(module_path)
    name, surface, declared = _declared(module)
    try:
        params = json.loads(os.environ.get("MMDM_BENCH_PARAMS", "{}"))
    except ValueError as exc:
        raise ItemError("MMDM_BENCH_PARAMS is not JSON (%s)" % exc)
    if not isinstance(params, dict):
        raise ItemError("MMDM_BENCH_PARAMS is not a JSON object")
    params = {key: params.get(key, default) for key, default in declared.items()}
    cli = os.environ.get("MMDM_BENCH_CLI") or default_binary("cli")
    gui = os.environ.get("MMDM_BENCH_GUI") or default_binary("gui")
    env = Env(item=name, surface=surface, params=params, cli=cli, gui=gui)
    measure = getattr(module, "measure", None)
    if not callable(measure):
        raise ItemError("the item module defines no measure(env)")
    result = measure(env)
    if result is None:
        result = {}
    if not isinstance(result, dict):
        raise ItemError("measure(env) returned %s, not a dictionary"
                        % type(result).__name__)
    arms = result.get("arms") or {}
    readings = result.get("readings") or {}
    if not isinstance(arms, dict):
        raise ItemError("measure(env) arms is not a dictionary")
    if not isinstance(readings, dict):
        raise ItemError("measure(env) readings is not a dictionary")
    payload = {"arms": arms, "readings": {}}
    payload["readings"].update(env.readings)
    payload["readings"].update(readings)
    print(RESULT_MARK + " " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0
