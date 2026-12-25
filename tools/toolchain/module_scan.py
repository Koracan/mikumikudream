"""Batched C++ module scanning for the CMake Ninja module rules.

One clang-scan-deps process per translation unit dominates a fresh tree.  build.py
asks this tool to pre-scan a large batch of missing .ddi files; Ninja still owns
every incremental decision through the scan rule, which either consumes the staged
result or runs clang-scan-deps directly with the rule's real compiler arguments.
"""
import os
import sys

STATE_DIR = ".mmdm-scan"
STAGE_ENV = "MMDM_SCAN_STAGE"
BATCH_MIN = 16
SCAN_FORMAT = "p1689"


class ScanError(Exception):
    pass


def _split_args(argv):
    if "--" in argv:
        index = argv.index("--")
        return argv[:index], argv[index + 1:]
    return argv, []


def _parse_options(argv):
    options = {}
    index = 0
    while index < len(argv):
        token = argv[index]
        if token.startswith("--") and index + 1 < len(argv):
            options[token[2:]] = argv[index + 1]
            index += 2
        else:
            index += 1
    return options


def _resolve(build_dir, path):
    return path if os.path.isabs(path) else os.path.join(build_dir, path)


def _key(path):
    return os.path.normcase(os.path.abspath(path))


def _copy(source, destination):
    with open(source, "rb") as reader, open(destination, "wb") as writer:
        writer.write(reader.read())


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _write_json(path, value, indent=None):
    import json
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, indent=indent)
        handle.write("\n")
    os.replace(temporary, path)


def _load_json(path):
    import json
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def make_stage(build_dir):
    import tempfile
    root = os.path.join(os.path.abspath(build_dir), STATE_DIR)
    os.makedirs(root, exist_ok=True)
    return tempfile.mkdtemp(prefix="scan-", dir=root)


def discard_stage(build_dir, stage_dir):
    import shutil
    if not stage_dir:
        return
    stage_abs = os.path.abspath(stage_dir)
    expected_parent = os.path.join(os.path.abspath(build_dir), STATE_DIR)
    if os.path.normcase(os.path.dirname(stage_abs)) != os.path.normcase(expected_parent):
        return
    if not os.path.basename(stage_abs).startswith("scan-"):
        return
    if os.path.isdir(stage_abs):
        shutil.rmtree(stage_abs, ignore_errors=True)


def _stage_paths(stage_dir, build_dir, ddi_abs):
    relative = os.path.relpath(ddi_abs, build_dir)
    if relative.startswith(".."):
        return None, None
    staged = os.path.join(stage_dir, relative)
    return staged, staged + ".d"


def _strip_modmap(command):
    import re
    return re.sub(r'@(?:"[^"]*\.modmap"|\S*\.modmap)\s*', "", command)


def _object_token(command):
    import re
    matches = list(re.finditer(r'(?:^|\s)-o\s+(?:"([^"]+)"|(\S+))', command))
    if not matches:
        return None
    match = matches[-1]
    return match.group(1) if match.group(1) is not None else match.group(2)


def _scanned_items(entries, build_dir):
    items = []
    for entry in entries:
        command = entry.get("command", "")
        if ".modmap" not in command:
            continue
        token = _object_token(command)
        if not token:
            continue
        object_abs = os.path.abspath(os.path.join(build_dir, token))
        output_abs = os.path.abspath(entry.get("output") or object_abs)
        ddi_abs = object_abs + ".ddi"
        items.append({
            "entry": entry,
            "key": _key(output_abs),
            "output_abs": output_abs,
            "object_abs": object_abs,
            "object_token": token,
            "source_abs": os.path.abspath(entry.get("file", "")),
            "stripped": _strip_modmap(command),
            "ddi": ddi_abs,
            "dep": ddi_abs + ".d",
        })
    return items


def _defer(item):
    import re
    if not os.path.isfile(item["source_abs"]):
        return True
    directory = item["entry"].get("directory", "")
    for match in re.finditer(r'(?:^|\s)(?:-I|-isystem)\s*(?:"([^"]+)"|(\S+))',
                             item["stripped"]):
        path = match.group(1) if match.group(1) is not None else match.group(2)
        if not os.path.isabs(path):
            path = os.path.join(directory, path)
        if not os.path.isdir(path):
            return True
    return False


def _gui_deferred(item):
    if "mmdm_gui.dir" not in item["object_abs"]:
        return False
    return _defer(item)


def _scan_deps(build_dir):
    cache = os.path.join(build_dir, "CMakeCache.txt")
    try:
        with open(cache, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.startswith("CMAKE_CXX_COMPILER_CLANG_SCAN_DEPS:"):
                    value = line.partition("=")[2].strip()
                    if value:
                        return value
    except OSError:
        pass
    raise ScanError("CMAKE_CXX_COMPILER_CLANG_SCAN_DEPS is not in %s" % cache)


def _clean_rule(rule, object_token):
    import json
    result = dict(rule)
    result["primary-output"] = object_token
    requires = result.get("requires")
    if isinstance(requires, list):
        unique = []
        seen = set()
        for requirement in requires:
            if isinstance(requirement, dict):
                requirement = dict(requirement)
                requirement.pop("source-path", None)
            key = json.dumps(requirement, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False)
            if key in seen:
                continue
            seen.add(key)
            unique.append(requirement)
        result["requires"] = unique
    return result


def _worker_count(workers, count):
    if workers is None:
        raw = os.environ.get("CMAKE_BUILD_PARALLEL_LEVEL", "")
        try:
            workers = int(raw) if raw.strip() else (os.cpu_count() or 1)
        except ValueError:
            workers = os.cpu_count() or 1
    return max(1, min(int(workers), max(1, count)))


def _run_batch(scan_deps, db_path, out_path, workers, env):
    import subprocess
    return subprocess.run(
        [scan_deps, "-format=" + SCAN_FORMAT, "-compilation-database", db_path,
         "-o", out_path, "-j", str(workers)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def _batch_scan(items, build_dir, stage_dir, scan_deps, env, workers):
    import tempfile
    failed = []
    attempted = []
    database = []
    for item in items:
        staged_ddi, staged_dep = _stage_paths(stage_dir, build_dir, item["ddi"])
        if staged_ddi is None:
            failed.append(item)
            continue
        marker = item["stripped"].rfind(" -c ")
        if marker < 0:
            failed.append(item)
            continue
        item["staged_ddi"] = staged_ddi
        item["staged_dep"] = staged_dep
        flags = ' -x c++ -MD -MF "%s" -MT "%s"' % (
            staged_dep, item["object_token"] + ".ddi")
        command = item["stripped"][:marker] + flags + item["stripped"][marker:]
        database.append({
            "directory": item["entry"]["directory"],
            "command": command,
            "file": item["entry"]["file"],
            "output": item["output_abs"],
        })
        attempted.append(item)
    if not attempted:
        return failed
    count = _worker_count(workers, len(attempted))
    with tempfile.TemporaryDirectory(prefix="batch-", dir=stage_dir) as temp_dir:
        db_path = os.path.join(temp_dir, "compile_commands.json")
        out_path = os.path.join(temp_dir, "rules.json")
        _write_json(db_path, database)
        proc = _run_batch(scan_deps, db_path, out_path, count, env)
        rules = None
        if proc.returncode == 0:
            try:
                rules = _load_json(out_path).get("rules", [])
            except (OSError, ValueError):
                rules = None
        if rules is None:
            if proc.stderr:
                sys.stderr.write(proc.stderr)
            return failed + attempted
        by_key = {}
        for rule in rules:
            primary = rule.get("primary-output")
            if primary:
                by_key[_key(primary)] = rule
        for item in attempted:
            rule = by_key.get(item["key"])
            if rule is None:
                failed.append(item)
                continue
            _write_json(item["staged_ddi"],
                        {"revision": 0,
                         "rules": [_clean_rule(rule, item["object_token"])],
                         "version": 1}, indent=2)
            if not os.path.isfile(item["staged_dep"]):
                failed.append(item)
    return failed


def prepare(build_dir, stage_dir, env=None, workers=None, gui_autogen=None):
    build_dir = os.path.abspath(build_dir)
    compile_db = os.path.join(build_dir, "compile_commands.json")
    if not os.path.isfile(compile_db):
        return 0
    try:
        entries = _load_json(compile_db)
    except (OSError, ValueError) as exc:
        raise ScanError("cannot read %s: %s" % (compile_db, exc))
    items = _scanned_items(entries, build_dir)
    if not items:
        return 0
    missing = [item for item in items if not os.path.isfile(item["ddi"])
               or not os.path.isfile(item["dep"])]
    if len(missing) < BATCH_MIN:
        return 0
    if gui_autogen is not None and any(_gui_deferred(item) for item in missing):
        gui_autogen()
    candidates = [item for item in missing if not _defer(item)]
    if not candidates:
        return 0
    scan_deps = _scan_deps(build_dir)
    failed = _batch_scan(candidates, build_dir, stage_dir, scan_deps, env, workers)
    if failed:
        print("[WARN] module scan deferred %d translation units to ninja" % len(failed),
              file=sys.stderr)
    return len(candidates) - len(failed)


def _single_scan(options, passthrough, ddi_arg, ddi_abs, dep_abs):
    import subprocess
    scan_deps = options["scan-deps"]
    resource_dir = options.get("resource-dir", "")
    dep_tmp = dep_abs + ".tmp"
    ddi_tmp = ddi_abs + ".tmp"
    argv = [scan_deps, "-format=" + SCAN_FORMAT, "--", options["compiler"]]
    argv.extend(passthrough)
    argv.extend(["-x", "c++", options["source"], "-c", "-o", options["object"]])
    if resource_dir:
        argv.extend(["-resource-dir", resource_dir])
    argv.extend(["-MT", ddi_arg, "-MD", "-MF", dep_tmp])
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        if proc.returncode != 0:
            if proc.stderr:
                sys.stderr.write(proc.stderr)
            return proc.returncode or 1
        try:
            payload = _load_json_text(proc.stdout)
        except ValueError as exc:
            raise ScanError("cannot read scan output for %s: %s"
                            % (options["source"], exc))
        rules = payload.get("rules", [])
        if len(rules) != 1:
            raise ScanError("scan returned %d rules for %s"
                            % (len(rules), options["source"]))
        payload = dict(payload)
        payload["rules"] = [_clean_rule(rules[0], options["object"])]
        _write_json(ddi_tmp, payload, indent=2)
        os.replace(dep_tmp, dep_abs)
        os.replace(ddi_tmp, ddi_abs)
        return 0
    except (OSError, ScanError) as exc:
        print("module scan: %s" % exc, file=sys.stderr)
        return 1
    finally:
        _remove(dep_tmp)
        _remove(ddi_tmp)


def _load_json_text(text):
    import json
    return json.loads(text)


def materialize(argv):
    options_argv, passthrough = _split_args(argv)
    options = _parse_options(options_argv)
    build_dir = os.path.abspath(options["build-dir"])
    ddi_arg = options["ddi"]
    dep_arg = options["dep"]
    ddi_abs = os.path.abspath(_resolve(build_dir, ddi_arg))
    dep_abs = os.path.abspath(_resolve(build_dir, dep_arg))
    stage_dir = os.environ.get(STAGE_ENV, "")
    if stage_dir:
        staged_ddi, staged_dep = _stage_paths(stage_dir, build_dir, ddi_abs)
        if (staged_ddi is not None and os.path.isfile(staged_ddi)
                and os.path.isfile(staged_dep)):
            try:
                staged_time = os.stat(staged_ddi).st_mtime_ns
                compile_time = os.stat(options["compile-db"]).st_mtime_ns
                source_path = os.path.abspath(_resolve(build_dir, options["source"]))
                source_time = os.stat(source_path).st_mtime_ns
            except OSError:
                staged_time = -1
                compile_time = 0
                source_time = 0
            if staged_time >= compile_time and staged_time >= source_time:
                _copy(staged_dep, dep_abs)
                _copy(staged_ddi, ddi_abs)
                return 0
    return _single_scan(options, passthrough, ddi_arg, ddi_abs, dep_abs)


def main(argv):
    if not argv:
        print("usage: module_scan.py materialize ... | prepare <build-dir> <stage-dir>",
              file=sys.stderr)
        return 2
    try:
        if argv[0] == "materialize":
            return materialize(argv[1:])
        if argv[0] == "prepare" and len(argv) >= 3:
            count = prepare(argv[1], argv[2])
            print("module scan: pre-scanned %d translation units" % count)
            return 0
    except (ScanError, OSError, KeyError, ValueError) as exc:
        print("module scan: %s" % exc, file=sys.stderr)
        return 1
    print("module scan: unknown command %r" % argv[0], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
