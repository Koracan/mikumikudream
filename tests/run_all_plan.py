#!/usr/bin/env python3
import ast
import hashlib
import importlib
import io
import json
import os
import subprocess
import sys

from run_all_collect import case_name, iter_cases, module_suite

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _tail_line(text):
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


#: 模块源码里那一句「本模块把自己的用例划成块」的标记（注释形式，与 WINDOW-MODULE: 同族）。
# marker 只用来知道该问谁；缺这一句就是不并行，永远安全的那一边
BLOCK_MODULE_MARK = "BLOCK-MODULE:"


BLOCK_PLAN_FUNCTION = "block_partition"

# 规划子进程不设自己的界：整跑只有停滞检测那一道，声明崩了也不许把父进程带崩




class BlockDeclarationError(Exception):
    """声明本身不成立（引用解析不到 / 形状不对 / 崩了 / 不纯）：跑在规划阶段，不许把整跑的父进程带崩"""


class DeclaredMember(object):

    __slots__ = ("reference", "error", "_case_name")

    def __init__(self, reference):
        self.reference = reference
        self.error = None
        self._case_name = None
        try:
            qualname = getattr(reference, "__qualname__", "")
            owner_name, _, method_name = qualname.rpartition(".")
            owner = method_owner(reference, owner_name)
            if owner is None or not method_name:
                raise AttributeError("a block member has to be a method object of a test class, got %r"
                                     % (reference,))
            getattr(owner, method_name)
            self._case_name = "%s.%s" % (getattr(reference, "__module__", ""), qualname)
        except Exception as exc:      # noqa: BLE001
            self.error = "%s: %s" % (type(exc).__name__, exc)

    def case_name(self):
        return self._case_name

    def __str__(self):
        return getattr(self.reference, "__qualname__", None) or repr(self.reference)


def method_owner(reference, owner_name):
    module_name = getattr(reference, "__module__", None)
    module = sys.modules.get(module_name) if module_name else None
    return getattr(module, owner_name, None) if module is not None else None


def block(name, why, *members):
    return {"name": name, "why": why, "members": list(members)}


def marker_comment_line(text):
    import tokenize
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    for token in tokens:
        if token.type == tokenize.COMMENT and BLOCK_MODULE_MARK in token.string:
            return token.string.strip()
    return None


# 字节预筛只为省掉每块一次的全量 tokenize/ast.parse：百模块规模上是每块都要付的秒级常数
DECLARATION_TOKENS = (BLOCK_MODULE_MARK.encode("ascii"), BLOCK_PLAN_FUNCTION.encode("ascii"))


def declaration_candidates(raw):
    return any(token in raw for token in DECLARATION_TOKENS)


def declaration_scan(name):
    try:
        with open(os.path.join(HERE, name + ".py"), "rb") as handle:
            raw = handle.read()
    except OSError:
        return {"marker": False, "function": False, "where": None}
    if not declaration_candidates(raw):
        return {"marker": False, "function": False, "where": None}
    text = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8", newline=None).read()
    marker = marker_comment_line(text)
    function = declared_function_line(text)
    return {"marker": marker is not None, "function": function is not None,
            "where": marker or function}


def declared_function_line(text):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == BLOCK_PLAN_FUNCTION:
            return "def %s(...)" % BLOCK_PLAN_FUNCTION
    return None


def collected_case_names(name):
    suite = module_suite(name)
    return [case_name(case) for case in iter_cases(suite)]


def declaration_of(name):
    outcome = {"module": name, "problems": [], "blocks": [], "cases": []}
    scan = declaration_scan(name)
    if not scan["marker"] and not scan["function"]:
        return outcome
    if scan["marker"] and not scan["function"]:
        outcome["problems"].append(
            "%s: its source carries the %s marker but there is no %s() to ask (the marker names a"
            " declaration function that is not there)" % (name, BLOCK_MODULE_MARK, BLOCK_PLAN_FUNCTION))
        return outcome
    if scan["function"] and not scan["marker"]:
        outcome["problems"].append(
            "%s: its source defines %s() but it carries no %s marker, so nothing would ever ask it"
            " (the marker is what tells the runner to look)"
            % (name, BLOCK_PLAN_FUNCTION, BLOCK_MODULE_MARK))
        return outcome
    try:
        outcome["cases"] = collected_case_names(name)
    except Exception as exc:      # noqa: BLE001
        outcome["problems"].append("%s: cannot collect its cases (%s: %s)"
                                   % (name, type(exc).__name__, exc))
        return outcome
    try:
        module = importlib.import_module(name)
    except Exception as exc:      # noqa: BLE001
        outcome["problems"].append("%s: cannot import it (%s: %s)" % (name, type(exc).__name__, exc))
        return outcome
    declared = getattr(module, BLOCK_PLAN_FUNCTION, None)
    if not callable(declared):
        outcome["problems"].append("%s: it declares a block partition but %s is not a callable there"
                                   % (name, BLOCK_PLAN_FUNCTION))
        return outcome
    watch = DeclarationWatch()
    watch.install()
    try:
        raw = declared()
    except Exception as exc:      # noqa: BLE001
        outcome["problems"].append("%s: its %s() raised %s: %s (a declaration has to be pure and cheap)"
                                   % (name, BLOCK_PLAN_FUNCTION, type(exc).__name__, exc))
        raw = None
    finally:
        watch.uninstall()
    outcome["problems"].extend("%s: its %s() %s" % (name, BLOCK_PLAN_FUNCTION, note)
                               for note in watch.notes())
    if raw is None:
        return outcome
    blocks = []
    for index, item in enumerate(raw):
        try:
            blocks.append(normalise_block(item, index, name))
        except BlockDeclarationError as exc:
            outcome["blocks"] = []
            outcome["problems"].append(str(exc))
            return outcome
    outcome["blocks"] = blocks
    return outcome


def normalise_block(item, index, module_name):
    if not isinstance(item, dict):
        raise BlockDeclarationError(
            "%s: block %d is a %s, not a block() value (a short name + a reason + method references)"
            % (module_name, index + 1, type(item).__name__))
    name, why, members = item.get("name"), item.get("why"), item.get("members")
    if not isinstance(name, str):
        raise BlockDeclarationError("%s: block %d has a %s as its name, not a short string"
                                    % (module_name, index + 1, type(name).__name__))
    label = "%s: block %r" % (module_name, name)
    if not isinstance(why, str):
        raise BlockDeclarationError("%s: its reason is a %s, not a sentence"
                                    % (label, type(why).__name__))
    if not isinstance(members, (list, tuple)):
        raise BlockDeclarationError("%s: its members are a %s, not a list of method references"
                                    % (label, type(members).__name__))
    cases = []
    for member in members:
        declared = as_declared_member(member)
        if declared is None:
            raise BlockDeclarationError(
                "%s: %r is not a method object reference (write ATests.test_x, not the string \"test_x\":"
                " a hand-written roster rots silently)" % (label, member))
        if declared.error is not None:
            raise BlockDeclarationError("%s: its member %s does not resolve (%s)"
                                        % (label, declared, declared.error))
        cases.append(declared.case_name())
    return {"name": name, "why": why, "cases": cases}


def as_declared_member(reference):
    if isinstance(reference, DeclaredMember):
        return reference
    if hasattr(reference, "__qualname__") and hasattr(reference, "__module__"):
        return DeclaredMember(reference)
    return None


def partition_problems(module_name, blocks, cases):
    problems = []
    if not blocks:
        return ["%s: its %s() returned no block at all (a declaration is the **complete** partition, so at"
                " least one block has to come back)" % (module_name, BLOCK_PLAN_FUNCTION)]
    for item in blocks:
        label = "%s: block %r" % (module_name, item["name"])
        if not item["name"].strip():
            problems.append("%s: its name is empty (a block name is the public subject of the result file,"
                            " of the reason line and of \"who is the new tail\")" % label)
        if not item["why"].strip():
            problems.append("%s: its reason is empty (every block has to say why its cases may overlap:"
                            " their product paths do not intersect and they share no mutable state)" % label)
    seen_names = {}
    for item in blocks:
        if not item["name"].strip():
            continue
        if item["name"] in seen_names:
            problems.append("%s: that block name is used twice: %r (block names have to be unique:"
                            " they are the public subject of the result file)"
                            % (module_name, item["name"]))
        seen_names[item["name"]] = True
    holder = {}
    for item in blocks:
        for case in item["cases"]:
            if case in holder:
                problems.append("%s: %s is in block %r and in block %r (blocks have to be pairwise disjoint)"
                                % (module_name, case, holder[case], item["name"]))
            holder[case] = item["name"]
    for case in cases:
        if case not in holder:
            problems.append("%s: no block holds %s (the declared partition is not the complete one:"
                            " every case has to be in exactly one block)" % (module_name, case))
    for case, name in sorted(holder.items()):
        if case not in cases:
            problems.append("%s: block %r holds %s, which is not a case of this module"
                            % (module_name, name, case))
    return problems



def _digest(payload):
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode("utf-8")).hexdigest()


def partition_digest(module_name, blocks):
    shape = [[item["name"], item["why"], sorted(item["cases"])] for item in blocks]
    return _digest([module_name, shape])


class DeclarationWatch(object):

    def __init__(self):
        self._notes = []
        self._saved = {}

    def install(self):
        import builtins
        import pathlib
        watch = self
        self._saved = {"popen": subprocess.Popen, "open": builtins.open, "remove": os.remove,
                       "rename": os.rename, "mkdir": os.mkdir, "write_text": pathlib.Path.write_text}
        real = self._saved

        def watched_popen(*args, **kwargs):
            argv = args[0] if args else kwargs.get("args")
            shown = " ".join(str(a) for a in argv) if isinstance(argv, (list, tuple)) else str(argv)
            watch._notes.append("started a process (%s); a declaration has to be pure: it runs in the"
                                " planning phase, before anything is measured" % shown)
            return real["popen"](*args, **kwargs)

        def watched_open(file, mode="r", *args, **kwargs):
            if any(flag in str(mode) for flag in "wxa+"):
                watch._notes.append("opened %r for writing; a declaration has to be pure: it runs in the"
                                    " planning phase, before anything is measured" % (file,))
            return real["open"](file, mode, *args, **kwargs)

        def watched_remove(path, *args, **kwargs):
            watch._notes.append("removed %r; a declaration has to be pure: it runs in the planning phase"
                                % (path,))
            return real["remove"](path, *args, **kwargs)

        def watched_rename(src, dst, *args, **kwargs):
            watch._notes.append("renamed %r -> %r; a declaration has to be pure: it runs in the planning"
                                " phase" % (src, dst))
            return real["rename"](src, dst, *args, **kwargs)

        def watched_mkdir(path, *args, **kwargs):
            watch._notes.append("created the directory %r; a declaration has to be pure: it runs in the"
                                " planning phase" % (path,))
            return real["mkdir"](path, *args, **kwargs)

        def watched_write_text(self, *args, **kwargs):
            watch._notes.append("wrote %r; a declaration has to be pure: it runs in the planning phase"
                                % (self,))
            return real["write_text"](self, *args, **kwargs)

        subprocess.Popen = watched_popen
        builtins.open = watched_open
        os.remove, os.rename, os.mkdir = watched_remove, watched_rename, watched_mkdir
        pathlib.Path.write_text = watched_write_text

    def uninstall(self):
        import builtins
        import pathlib
        if not self._saved:
            return
        real = self._saved
        subprocess.Popen = real["popen"]
        builtins.open = real["open"]
        os.remove, os.rename, os.mkdir = real["remove"], real["rename"], real["mkdir"]
        pathlib.Path.write_text = real["write_text"]
        self._saved = {}

    def notes(self):
        return list(self._notes)


def plan_main(names):
    payload = []
    for name in names:
        outcome = declaration_of(name)
        outcome["digest"] = partition_digest(name, outcome["blocks"])
        payload.append(outcome)
    print("[PLAN] " + json.dumps(payload, ensure_ascii=False))
    return 0


def plan_worker(names):
    argv = [sys.executable, os.path.join(HERE, "run_all.py"), "--_plan"] + list(names)
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT)
    except (OSError, subprocess.SubprocessError) as exc:
        return {}, "the block declaration of %s cannot be asked (%s)" % (", ".join(names), exc)
    for line in (proc.stdout or "").splitlines():
        if line.startswith("[PLAN] "):
            try:
                payload = json.loads(line[len("[PLAN] "):])
            except ValueError as exc:
                return {}, "the planning child did not hand back a readable plan (%s)" % exc
            return {item["module"]: item for item in payload}, None
    return {}, ("the planning child said nothing useful (rc=%s, last line: %s)"
                % (proc.returncode, _tail_line(proc.stderr)))


def declared_block_modules(names):
    asked = []
    for name in names:
        scan = declaration_scan(name)
        if scan["marker"] or scan["function"]:
            asked.append(name)
    return asked


def sources_digest(names):
    parts = []
    for name in sorted(names):
        try:
            info = os.stat(os.path.join(HERE, name + ".py"))
        except OSError:
            parts.append([name, None, None])
        else:
            parts.append([name, info.st_size, info.st_mtime_ns])
    return _digest(parts)


def plan_blocks(names):
    asked = declared_block_modules(names)
    answers, error = ({}, None) if not asked else plan_worker(asked)
    plans = {}
    for name in names:
        outcome = answers.get(name)
        problems = list(outcome.get("problems") or []) if outcome else []
        if outcome is None and name in asked:
            problems = [error] if error else ["%s: the planning child did not answer for it" % name]
        blocks = list(outcome.get("blocks") or []) if outcome else []
        cases = list(outcome.get("cases") or []) if outcome else []
        if outcome is not None and not problems:
            try:
                problems = partition_problems(name, blocks, cases)
            except Exception as exc:      # noqa: BLE001
                problems = ["%s: the block partition could not be checked (%s: %s)"
                            % (name, type(exc).__name__, exc)]
        usable = not problems and bool(blocks)
        plans[name] = {"items": blocks if usable else [], "problems": problems, "cases": cases,
                       "digest": (outcome or {}).get("digest") or "",
                       "declared": usable}
    return plans
