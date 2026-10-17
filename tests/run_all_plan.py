#!/usr/bin/env python3
"""块的声明与规划：marker 扫描、声明函数、划分校验，以及规划子进程。

它是 tests/run_all.py 拆出来的一层；run_all.py 是入口，把这些名字原样再导出，
所以 `import run_all` 看到的表面与拆分之前一样。
"""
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
#:
#: marker **只**用来知道「该问谁」，所以 runner 不带任何名单表：缺这一句 = 不并行 = 永远安全的
#: 方向（执行行为与今天逐字一样）；有一句却没有那个函数、或者有那个函数却没有这一句，
#: 两半都能被判（见 declaration_scan 与 partition_problems）。
BLOCK_MODULE_MARK = "BLOCK-MODULE:"


#: 声明函数的约定名字（marker 指向它）。约定名是「有函数没 marker」那一半能被判的前提。
BLOCK_PLAN_FUNCTION = "block_partition"

#: 规划子进程**没有自己的界**：整跑只剩一道防卡死的界，就是 runner 里那道停滞检测
#: （run_all.schedule 的 StallWatch）。声明函数跑在规划阶段：它崩了 / 不纯都必须被点名，
#: **不许把整跑的父进程带崩** —— 所以规划发生在一个子进程里，父进程只读它交回的东西。
#: 以前这里有一条 300 s 的块级墙钟界：那判的是「这块花了多久」（机器一忙这个数就变），
#: 已按本族口径删掉，不留下第二道界。


# ==================================== 块：模块声明自己的划分，runner 只调度它 ================


class BlockDeclarationError(Exception):
    """声明本身不成立（引用解析不到 / 形状不对 / 崩了 / 不纯）。

    它跑在规划阶段，所以它出的每一样东西都必须**被点名**，不许把整跑的父进程带崩。
    """


class DeclaredMember(object):
    """块成员：模块源码里写的**方法对象**引用（例如 ATests.test_x），不是手打的用例名。

    为什么是方法对象而不是字符串名册：改名 / 删用例会立刻在这里炸（取不到属性），
    而手打的字符串名册只会静默腐烂 —— 腐烂之后「并集 = 全部用例」那条校验才会迟到地红，
    而那时已经没人知道是哪里写错了。
    """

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
        except Exception as exc:      # noqa: BLE001 —— 解析不到也是一条结论（点名它，不崩掉）
            self.error = "%s: %s" % (type(exc).__name__, exc)

    def case_name(self):
        """方法对象 -> 用例 id。

        这一份 id 与 unittest 自己给一条用例的 id 是**同一件事的同一处拼法**：
        strclass(cls) + "." + 方法名 == 模块名 + "." + 方法对象的 qualname（qualname 本身就
        是「类名.方法名」）。所以两条路必然落在同一个字符串上，这里不另立一套拼法 ——
        而「并集 = 全部用例」那条校验正是靠这个等式成立，它把两边当不同的字符串时立刻红。
        """
        return self._case_name

    def __str__(self):
        return getattr(self.reference, "__qualname__", None) or repr(self.reference)


def method_owner(reference, owner_name):
    """方法对象的主人（那个 TestCase 类）：按方法所在模块去找，不引入任何猜测。"""
    module_name = getattr(reference, "__module__", None)
    module = sys.modules.get(module_name) if module_name else None
    return getattr(module, owner_name, None) if module is not None else None


def block(name, why, *members):
    """模块源码里的一块：短名 + 非空理由 + 成员（**方法对象**引用）。

    这是模块作者唯一要写的东西。runner 不带名单表：缺了 marker 就照旧整块跑，永远安全。

    这里**原样**收下引用、不做翻译：模块是另一个模块对象（测试模块 import 的是 run_all，
    而 runner 自己跑在 __main__ 下），所以「这个成员是不是 DeclaredMember」不能靠 isinstance
    判 —— 翻译一律由 normalise_block 在规划进程里做，那里的形状是数据而不是对象身份。
    """
    return {"name": name, "why": why, "members": list(members)}


def marker_comment_line(text):
    """那一句 marker 在不在**注释**里 —— 「有 marker 没函数」那一半靠它被看见。

    这里扫的是 token 而不是 grep：正文里出现 "BLOCK-MODULE:" 这个**字符串**（判据自己就有一份，
    夹具与文档里也有）不算 marker。marker 的形状就是一句注释（`# BLOCK-MODULE: block_partition`），
    所以只有 COMMENT token 算数 —— 用 grep 的话，一份**谈论**这套声明的模块会被当成声明了块
    却没有函数，判据把自己判红了。
    """
    import tokenize
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    for token in tokens:
        if token.type == tokenize.COMMENT and BLOCK_MODULE_MARK in token.string:
            return token.string.strip()
    return None


#: 扫声明之前的**字节预筛**：两个半份各自的那个字面（marker 的 "BLOCK-MODULE:" 与约定的函数名）。
#: 两个都不在这份字节里 ⇒ 两个半份**都不可能出现**，于是这一份源码不必 decode / tokenize / ast.parse。
#:
#: 它是**准入**，不是答案：字面只出现在字符串或正文里（判据、夹具、文档都会这么写）时它照样放行，
#: 那两半到底在不在仍由 marker_comment_line() 与 declared_function_line() 说 —— 反过来才是错的，
#: 那会把「一个谈论这套声明的模块」当成声明了块。
#:
#: 为什么要有它：worker 每起一个块都要把**整个档**的模块扫一遍（plan_blocks → declared_block_modules），
#: 而声明了块的只有几个模块；在 182 个模块、每块一份的规模上，那两次全量 tokenize + ast.parse 是
#: 每一块都要付的秒级常数（判据在 tests/test_run_all_blocks.py）。
DECLARATION_TOKENS = (BLOCK_MODULE_MARK.encode("ascii"), BLOCK_PLAN_FUNCTION.encode("ascii"))


def declaration_candidates(raw):
    """这一份源码**可能**声明了块吗（只读字节，不解码）。两个半份的字面都不在 => 不必再问。"""
    return any(token in raw for token in DECLARATION_TOKENS)


def declaration_scan(name):
    """模块声明的**两半**从这里读（读源码文本，不 import 任何测试模块）。

    * BLOCK-MODULE: 这句 marker 说「该问谁」；
    * 约定的函数名 block_partition() 是那份声明。

    返回两半各自在不在：两半都能被判，才谈得上「有 marker 没函数」与「有函数没 marker」。

    先过一道字节预筛（declaration_candidates）：这份名单里绝大多数模块两个半份的字面一个都没有，
    它们到此为止。过了预筛的读成文本再问 —— 文本用 TextIOWrapper 的通用换行读，与
    `open(..., "r")` 的读法逐字同一个口径（这一层读的仍是那份文本，不是字节）。
    """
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
    """模块**真的**在模块层定义了那个声明函数 —— 「有函数没 marker」那一半靠它被看见。

    这里**解析**而不是 grep：正文里出现 "def block_partition(" 这个**字符串**（夹具、文档、注释
    里都会出现）不算数，只有模块层真的有一个同名函数才算。用 grep 的话，判据自己那份写着坏样子
    的模块就会被误判成「声明了块却没写 marker」—— 判据把自己判红了。
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == BLOCK_PLAN_FUNCTION:
            return "def %s(...)" % BLOCK_PLAN_FUNCTION
    return None


def collected_case_names(name):
    """这个模块**真的**有哪些用例（收集到的那一份，不是谁写下来的）。"""
    suite = module_suite(name)
    return [case_name(case) for case in iter_cases(suite)]


def declaration_of(name):
    """在这个进程里读一个模块的块声明，并把形状与引用翻好。

    这个函数只在**子进程**里被调用（规划子进程 / 每条块的 worker）：父进程因此仍然
    「不 import 任何测试模块」，而声明崩了 / 挂住 / 不纯也只毁掉那一个子进程。
    """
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
    except Exception as exc:      # noqa: BLE001 —— 收集不到也是结论（点名它）
        outcome["problems"].append("%s: cannot collect its cases (%s: %s)"
                                   % (name, type(exc).__name__, exc))
        return outcome
    try:
        module = importlib.import_module(name)
    except Exception as exc:      # noqa: BLE001 —— import 不到也是结论（点名它）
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
    except Exception as exc:      # noqa: BLE001 —— 声明崩了也是结论（点名它，不带崩父进程）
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
    """把声明函数返回的一块翻成 {name, why, cases}：短名 + 理由 + 用例 id 列表。

    引用解析不到、形状不对、理由不是字符串 —— 都是这一层的结论，逐条点名，不抛给上层。
    """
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
    """把一个块成员引用认成 DeclaredMember —— **按形状**，不按对象身份。

    模块源码 import 的是 run_all 这个模块，而 runner 自己跑在 __main__ 下：同一个文件的两份
    副本，类对象不相同。所以 isinstance 会永远说「不是」，这里只问「它有没有 qualname /
    __module__」这个真正要紧的形状。
    """
    if isinstance(reference, DeclaredMember):
        return reference
    if hasattr(reference, "__qualname__") and hasattr(reference, "__module__"):
        return DeclaredMember(reference)
    return None


def partition_problems(module_name, blocks, cases):
    """**父进程**校验并点名：这份划分成立吗？

    逐条：每个引用都解析得到（normalise_block 已经把不解析的点名了）/ 并集 = 该模块的全部用例 /
    两两不相交 / 每块理由非空 / 块名非空且唯一。任何一条不满足 ⇒ 这个模块记未判定，
    并点名**是哪一条**。
    """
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
    """这一份**内存里的词典 / 列表**的摘要（十六进制小写）。

    整个模块只有这一个 SHA-256 调用点（那条“一处实现”的判据按字面量数，所以这里不把那个调用写出来）：
    都从这里算，而不是各自拼一句。为什么不用 tools/hashing.py 那一份：规划器得在假仓库里也 import 得动，
    而那些树里根本没有 tools/。
    """
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode("utf-8")).hexdigest()


def partition_digest(module_name, blocks):
    """一份划分的摘要：块序、块名、理由、**块内用例的集合**。

    父进程调一次、每条块的 worker 各调一次，三处必须给出同一个摘要 —— 漂移就是摘要不同。

    块内用例**排序后**进去：契约是成员集合而不是成员顺序，所以一份「同一批用例、顺序写得
    不同」的声明不算漂移。它若不排序，一个只是每次返回顺序不同的声明（迭代一个 set 就会这样）
    会被误判成漂移 —— 而那份顺序对「这一块跑哪些用例」没有任何影响。
    """
    shape = [[item["name"], item["why"], sorted(item["cases"])] for item in blocks]
    return _digest([module_name, shape])


class DeclarationWatch(object):
    """「声明函数必须纯且廉价」是**数**出来的，不是被相信的。

    两条缝：起进程（subprocess.Popen）与写文件（open 的写模式 / os.remove / os.rename /
    os.mkdir / Path.write_text）。它跑在规划阶段 —— 它一不纯，规划阶段就污染现场。
    """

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
    """规划子进程：把这些模块的块声明算出来，逐字交给父进程。

    父进程**不 import 任何测试模块**（与 --_count 同一条纪律）：它只读这里交回的 [PLAN] 行。
    """
    payload = []
    for name in names:
        outcome = declaration_of(name)
        outcome["digest"] = partition_digest(name, outcome["blocks"])
        payload.append(outcome)
    print("[PLAN] " + json.dumps(payload, ensure_ascii=False))
    return 0


def plan_worker(names):
    """在**子进程**里问声明：崩了 / 不纯都只毁掉那一个子进程，父进程点名它。

    这里**没有超时**：那道 300 s 的块级墙钟界已经删掉（整跑只剩停滞检测一道界）。
    """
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
    """哪些模块**说了**要划块（marker 与约定函数任一半在源码里）。

    读的是源码文本 —— 不 import 任何测试模块，所以这一步永远便宜。
    """
    asked = []
    for name in names:
        scan = declaration_scan(name)
        if scan["marker"] or scan["function"]:
            asked.append(name)
    return asked


def sources_digest(names):
    """这一批模块**源码的现状** -> sha256（名字 + 字节数 + mtime_ns）。

    父进程规划时算一次，每条块的 worker 起来时再算一次：两个数一样 ⇒ 规划所依据的那批源码在两次之间
    没有变过，于是父进程交给这一块的那份计划仍然成立；不一样 ⇒ 这一块当场红并点名（有人在一趟跑着
    的时候改了 tests/）。**这就是「每块重算一遍整档划分」那道核对的替代品**：同一个问题（这块跑的用例
    是不是父进程计划的那一批），代价从「一个解释器 + import 那几个声明模块」降到一次目录扫 + 每份源码
    一次 stat。

    读的是 stat 而不是字节：一条块为这道核对把整档几 MB 源码重算一遍 hash，省下来的时间又被吃掉一半。
    源码内容真的变了，字节数或 mtime 至少一样会动（与陈旧二进制那道守卫同一个口径）；而「声明本身对
    不对」还有更硬的一个数 —— 每条块自己的划分摘要（partition_digest，按内容算）。
    """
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
    """**父进程**这一步：算出每个模块的块计划。声明坏了 = 整模块一块 = 今天的行为。

    返回 {模块: {"items": [...], "problems": [...], "cases": [...], "digest": str,
    "declared": bool}}。任何一条校验不满足 ⇒ problems 非空 ⇒ 这个模块照旧整块跑
    （它的用例一条不少），但它的结论记未判定并点名是哪一条。
    """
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
            except Exception as exc:      # noqa: BLE001 —— 校验自己崩了也是结论，**不许带崩父进程**
                problems = ["%s: the block partition could not be checked (%s: %s)"
                            % (name, type(exc).__name__, exc)]
        usable = not problems and bool(blocks)
        plans[name] = {"items": blocks if usable else [], "problems": problems, "cases": cases,
                       "digest": (outcome or {}).get("digest") or "",
                       "declared": usable}
    return plans
