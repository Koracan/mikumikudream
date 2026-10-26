#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""票 11 的可运行样例：一次完整的无头编辑 —— 转换 / 改一帧的目标 / 烘焙 / 导出。

    mise run fk_ik_edit_pipeline [--out-dir <dir>] [...]
    <build>\mmdm.exe -b --python mise run fk_ik_edit_pipeline.py -- [--model ...] [--motion ...] [--out-dir ...]

## 为什么要跑在 mmdm 自己的嵌入解释器里

 说「GUI 与 Python API 是同一个算子的两个前端」，而这里的 Python 前端就是 `mmdm` 模块本身
（`mmdm.execute_operator(name, **params)`，实现见 src/cli/embedded_python.cpp）—— 仓库里没有一个叫
mmdm 的 pip 包。所以「CLI 与 Python API 双通」唯一能在一只脚本里同时演示的方式，就是让脚本跑在
`mmdm -b --python` 里：CLI 那几步再 spawn 一个 mmdm 子进程，API 那几步就在本进程里调同一个入口。

## 四个步骤（每一行都以 `[step N/4] front=<cli|python|local>` 开头）

  1. convert   fk_to_ik 建约束图（**不写任何 VMD**： 的「转换只建立约束」）              CLI 前端
  2. retarget  motion_set_key（给控制器写那一帧的键）+ ik_takeover --frames all（整段都由它驱动）  CLI + Python 前端
  3. bake      collapse 把约束塌陷回**纯 FK**，写出烘焙后的 VMD（的交付面）             CLI 前端
  4. export    组装交付面（**未修改**的 PMX + 烘焙 VMD），并用 sha256 证明 PMX 一个字节没动      脚本自己

## 退出码 = 哪一步失败了

任何一步失败都：把那一步的算子输出打出来、往 stderr 写一行 `[FAIL] [step N/4] <原因>`、
然后以 **N** 退出（N 就是那一步的编号）。所以 rc != 0 既表达了失败，也点名了是哪一步。
参数用法错误由 argparse 负责（rc=2）。

## 反证钩子（票 11 的「把某条路打断，用例必须红」）

调用点上 `front=API` 的那个令牌就是「这一步走 Python 前端」这个决定的唯一表达。把它整段换成
`front=CLI`（只替换调用点，不动 `if front == API` 那个判断）就得到一只**只调 CLI** 的脚本；
tests/test_11_cli_closure.py 的 ScriptUsesBothFrontsTest 正是拿这份改动过的副本证明
「脚本真的同时用到两个前端」这条守卫会红。
"""
import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节）

STEP_COUNT = 4
CLI = "cli"
API = "python"   # 嵌入解释器里的 mmdm.execute_operator（的 Python 前端）
#   样机 single-leg-ik 只有一条腿链，控制器就是那根 IK 骨（值住在它的骨键里）。
IK_BONE = "左足ＩＫ"
LOCAL = "local"  # 脚本自己做的事（复制导出面 / 算哈希），不经过算子

try:
    import mmdm    # 只有嵌入解释器里才有这个模块
except ImportError:    # pragma: no cover - 只有拿普通解释器跑才会到这里
    mmdm = None


class StepFailure(Exception):
    """一次步骤失败：点名是第几步 + 原因（原因来自算子自己那行 [FAIL]，不是我们编的）。"""

    def __init__(self, step, cause):
        Exception.__init__(self, "step %d/%d: %s" % (step, STEP_COUNT, cause))
        self.step = step
        self.cause = cause


# --------------------------------------------------------------------- 小工具

def banner(step, front, what):
    """每一步唯一的横幅：`[step N/4] front=<front> <做什么>`（测试按这一行认步骤与前端）。"""
    print("[step %d/%d] front=%-6s %s" % (step, STEP_COUNT, front, what), flush=True)


sha256_file = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节）


def find_repo_root(start):
    """从 start 逐级向上找带 assets/fixtures/single-leg-ik.pmx 的那一层。

    返回 (root 或 None, 找过的所有候选目录)。**不写死任何一台机器的绝对路径**，也不靠「工作树深度」。
    """
    candidates = []
    here = os.path.abspath(start)
    while True:
        candidates.append(here)
        if os.path.isfile(os.path.join(here, "assets", "fixtures", "single-leg-ik.pmx")):
            return here, candidates
        parent = os.path.dirname(here)
        if parent == here:
            return None, candidates
        here = parent


def cli_binary(explicit, root):
    """CLI 那几步要 spawn 的可执行文件，按 4 个来源依次找（返回 (路径 或 None, 来源说明)）。

    第 3 条是关键：ctypes 的 GetModuleFileNameW(NULL) 拿到的是**正在跑这一行代码的这个进程**的映像，
    而我们自己就跑在 mmdm.exe 里 —— 于是「CLI 二进制在哪」不需要任何人告诉，也没有绝对路径。
    """
    if explicit:
        return explicit, "--mmdm"
    env = os.environ.get("MMDM_EXE")
    if env:
        return env, "MMDM_EXE"
    if os.name == "nt":
        try:
            import ctypes
            buffer = ctypes.create_unicode_buffer(4096)
            if ctypes.windll.kernel32.GetModuleFileNameW(None, buffer, 4096):
                image = buffer.value
                if os.path.basename(image).lower().startswith("mmdm") and os.path.isfile(image):
                    return image, "this process's own image (GetModuleFileNameW)"
        except Exception:    # ctypes 不可用就往下退，绝不因此崩
            pass
    if root:
        candidate = os.path.join(root, "build", "mmdm.exe" if os.name == "nt" else "mmdm")
        if os.path.isfile(candidate):
            return candidate, "<repo>/build/mmdm.exe"
    return None, ("not found: tried --mmdm, $MMDM_EXE, the image of this process, <repo>/build/mmdm.exe"
                  " (run mise run build first)")


def last_fail_line(lines):
    """日志里最后那行 [FAIL] 的正文（算子的点名），没有就退回最后一行。"""
    lines = list(lines)
    for line in reversed(lines):
        if line.startswith("[FAIL]"):
            return line[len("[FAIL]"):].strip()
    return lines[-1].strip() if lines else "(no output)"


def operator_cause(exc):
    """RuntimeError 上挂着 result['log']（见 embedded_python.cpp 的 raise_operator_failure）。"""
    result = getattr(exc, "result", None) or {}
    lines = list(result.get("log") or [])
    return last_fail_line(lines) if lines else str(exc)


# --------------------------------------------------------------------- 调用算子

def invoke(step, front, operator, what, binary=None, **params):
    """跑一个算子，返回 (实际用掉的前端, 合并后的日志行)。失败抛 StepFailure(step, 原因)。

    front 决定走哪条路，而两条路走的是**同一个入口** mmdm::run_operator（与
    src/core/flag_scope.h 的纪律）：CLI 是 mmdm.exe <operator>，Python 是 mmdm.execute_operator。
    """
    if front == API:
        banner(step, API, what)
        if mmdm is None:
            raise StepFailure(step, "'import mmdm' failed: the Python front end exists only"
                                    " in the embedded interpreter; run this example with"
                                    " mmdm -b --python tools/fk_ik_edit_pipeline.py"
                                    " (or mise run fk_ik_edit_pipeline)")
        try:
            result = mmdm.execute_operator(operator, **params)
        except mmdm.FlagScopeError as exc:
            # 票 06：被拒的参数组合。exit_code 与 CLI 在同一个状态下的 rc 同码同文本。
            raise StepFailure(step, "%s refused this set of parameters (FlagScopeError exit_code=%d): %s"
                                    % (operator, exc.exit_code, exc))
        except RuntimeError as exc:
            raise StepFailure(step, "%s failed: %s" % (operator, operator_cause(exc)))
        except KeyError as exc:
            raise StepFailure(step, "%s was refused (the parameter table did not validate): %s" % (operator, exc))
        return API, list(result["log"])

    banner(step, CLI, what)
    if not binary:
        raise StepFailure(step, "no mmdm CLI to spawn")
    argv = [binary, operator]
    for key in sorted(params):
        argv += ["--" + key, str(params[key])]
    print("    $ " + " ".join(argv), flush=True)
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [line for line in (proc.stdout + "\n" + proc.stderr).splitlines() if line.strip()]
    for line in lines:
        print("    | " + line, flush=True)
    if proc.returncode != 0:
        raise StepFailure(step, "%s exited %d: %s" % (operator, proc.returncode, last_fail_line(lines)))
    return CLI, lines


# --------------------------------------------------------------------- 四个步骤

def step1_convert(args, binary):
    """转换：建约束图。--reuse 时沿用现成的那一份（于是「图与模型不匹配」这条失败路径在第 2 步被点名）。"""
    if args.reuse:
        banner(1, LOCAL, "convert: --reuse, taking the constraint graph that is already there: %s" % args.bindings)
        if not os.path.isfile(args.bindings):
            raise StepFailure(1, "--reuse was given, but the constraint graph %s does not exist:"
                                 " drop --reuse to let fk_to_ik build one, or point --bindings"
                                 " at an existing graph" % args.bindings)
    else:
        invoke(1, front=CLI, operator="fk_to_ik",
               what="convert: fk_to_ik builds the constraint graph (a file in the project; not one VMD byte is written)",
               binary=binary, model=args.model, motion=args.motion, chain=args.chain, end=args.end,
               bindings=args.bindings)
    print("[INFO] [step 1/4] graph=%s bytes=%d sha256=%s"
          % (args.bindings, os.path.getsize(args.bindings), sha256_file(args.bindings)), flush=True)


def step2_retarget(args, binary):
    """改一帧的目标：目标就是控制器（这条链的 IK 骨）自己的键。先给那一帧写键，再让整段都带上这个控制器的键。"""
    invoke(2, front=CLI, operator="motion_set_key",
           what="retarget: write the controller key on frame %s (its translation %s; that key IS the goal of that "
                "frame)" % (args.key_frame, args.controller_key),
           binary=binary, model=args.model, motion=args.motion, bone=IK_BONE,
           frame=args.key_frame, translation=args.controller_key, output=args.keyed)
    invoke(2, front=API, operator="ik_takeover",
           what="retarget: make every frame of the motion driven by that controller "
                "(ik_takeover --frames all --output)",
           binary=binary, model=args.model, bindings=args.bindings, motion=args.keyed, frames="all",
           output=args.keyed_all)
    print("[INFO] [step 2/4] graph=%s bytes=%d sha256=%s"
          % (args.bindings, os.path.getsize(args.bindings), sha256_file(args.bindings)), flush=True)


def step3_bake(args, binary):
    """烘焙：把约束塌陷回纯 FK，写出交付用的 VMD。"""
    invoke(3, front=CLI, operator="collapse",
           what="bake: collapse collapses the constraints back to pure FK and writes them out (consumers need only the unmodified PMX + this VMD)",
           binary=binary, model=args.model, motion=args.keyed_all, bindings=args.bindings, output=args.baked)
    print("[INFO] [step 3/4] baked=%s bytes=%d sha256=%s"
          % (args.baked, os.path.getsize(args.baked), sha256_file(args.baked)), flush=True)


def step4_export(args, source_pmx_sha256):
    """导出 + 自证：交付面 = 未修改的 PMX + 烘焙 VMD，PMX 的 sha256 前后必须不变。"""
    banner(4, LOCAL, "export: assemble the delivery surface (unmodified PMX + baked VMD) and check the PMX byte for byte")
    if source_pmx_sha256 is None:
        raise StepFailure(4, "step 0 could not read the sha256 of the source PMX (%s): the export step"
                             " has no baseline to compare against, and an unverified product is"
                             " worse than no export at all" % args.model)
    exported_pmx = os.path.join(args.out_dir, os.path.basename(args.model))
    shutil.copyfile(args.model, exported_pmx)    # 导出面是**拷贝**：PMX 依然只读）
    after = sha256_file(args.model)
    exported = sha256_file(exported_pmx)
    product = sha256_file(args.baked)
    print("[INFO] export.pmx: source=%s sha256_before=%s sha256_after=%s exported=%s exported_sha256=%s unchanged=%s"
          % (args.model, source_pmx_sha256, after, exported_pmx, exported,
             "true" if (after == source_pmx_sha256 and exported == source_pmx_sha256) else "false"), flush=True)
    print("[INFO] export.vmd: path=%s bytes=%d sha256=%s"
          % (args.baked, os.path.getsize(args.baked), product), flush=True)
    if after != source_pmx_sha256:
        raise StepFailure(4, "the source PMX %s was modified somewhere along the pipeline: sha256 %s became %s"
                          " (the PMX is a read-only asset,)"
                          % (args.model, source_pmx_sha256, after))
    if exported != source_pmx_sha256:
        raise StepFailure(4, "the exported PMX %s is not the same bytes as the source: %s != %s"
                          % (exported_pmx, exported, source_pmx_sha256))
    print("[OK] export: PMX sha256 is unchanged before and after (%s); the product VMD has sha256=%s" % (source_pmx_sha256, product), flush=True)


# --------------------------------------------------------------------- 入口

def build_parser(defaults):
    parser = argparse.ArgumentParser(
        prog="fk_ik_edit_pipeline",
        description="the ticket 11 example: convert -> retarget one frame -> bake -> export (CLI + Python API only)")
    parser.add_argument("--model", default=defaults["model"],
                        help="the PMX to edit (default <repo>/assets/fixtures/single-leg-ik.pmx)")
    parser.add_argument("--motion", default=defaults["motion"],
                        help="the source motion VMD (default <repo>/assets/fixtures/single-leg-ik.vmd)")
    parser.add_argument("--out-dir", default=defaults["out_dir"],
                        help="where the products go (default <repo>/build/fk-ik-edit-pipeline)")
    parser.add_argument("--bindings", default=None,
                        help="path of the constraint graph (a file in the project); default <out-dir>/edit.ikgraph")
    parser.add_argument("--reuse", action="store_true",
                        help="do not run step 1: the constraint graph --bindings points at is already there, take it straight into step 2")
    parser.add_argument("--chain", default="hip,knee",
                        help="the chain (root first, comma separated; bone name or index) -- the default for the sample one-leg chain")
    parser.add_argument("--end", default="ankle", help="the end bone (IK target / effector)")
    parser.add_argument("--controller-key", default="0.3,-0.3,0",
                        help="the controller key's translation 'x,y,z' (MMD units, the animated offset from its rest"
                             " position) written on the frame --key-frame names; the default puts the sample model's"
                             " leg IK at (0.8, 0.45, 0)")
    parser.add_argument("--key-frame", default="22",
                        help="the frame that gets the controller key (the sample motion has the model's own IK live"
                             " from frame 15 on, so the solver can reach the goal there)")
    parser.add_argument("--mmdm", default=None,
                        help="the mmdm executable that the CLI steps spawn; default $MMDM_EXE, then the image of this process")
    return parser


def main(argv=None):
    root, candidates = find_repo_root(os.path.dirname(os.path.abspath(__file__)))
    fallback = "assets/fixtures"
    defaults = {
        "model": os.path.join(root, "assets", "fixtures", "single-leg-ik.pmx") if root
                 else os.path.join(fallback, "single-leg-ik.pmx"),
        "motion": os.path.join(root, "assets", "fixtures", "single-leg-ik.vmd") if root
                  else os.path.join(fallback, "single-leg-ik.vmd"),
        "out_dir": os.path.join(root or ".", "build", "fk-ik-edit-pipeline"),
    }
    args = build_parser(defaults).parse_args(sys.argv[1:] if argv is None else argv)
    args.bindings = args.bindings or os.path.join(args.out_dir, "edit.ikgraph")
    args.baked = os.path.join(args.out_dir, os.path.splitext(os.path.basename(args.model))[0] + "-baked.vmd")
    args.keyed = os.path.join(args.out_dir, "edit-keyed.vmd")
    args.keyed_all = os.path.join(args.out_dir, "edit-keyed-all.vmd")

    binary, how = cli_binary(args.mmdm, root)
    try:
        os.makedirs(args.out_dir, exist_ok=True)
    except OSError as exc:
        print("[FAIL] [step 1/4] cannot create the product directory %s: %s" % (args.out_dir, exc), file=sys.stderr, flush=True)
        raise SystemExit(1)

    print("[INFO] fk_ik_edit_pipeline: model=%s" % args.model, flush=True)
    print("[INFO] fk_ik_edit_pipeline: motion=%s" % args.motion, flush=True)
    print("[INFO] fk_ik_edit_pipeline: out_dir=%s" % args.out_dir, flush=True)
    print("[INFO] fk_ik_edit_pipeline: repo_root=%s (the candidates walked up through: %s)"
          % (root or "(not found)", " | ".join(candidates)), flush=True)
    print("[INFO] fk_ik_edit_pipeline: cli=%s (%s)" % (binary or "(none)", how), flush=True)
    source_pmx_sha256 = sha256_file(args.model) if os.path.isfile(args.model) else None
    print("[INFO] fk_ik_edit_pipeline: source pmx sha256=%s" % (source_pmx_sha256 or "(unreadable, step 1 will name it)"),
          flush=True)

    try:
        step1_convert(args, binary)
        step2_retarget(args, binary)
        step3_bake(args, binary)
        step4_export(args, source_pmx_sha256)
    except StepFailure as exc:
        print("[FAIL] [step %d/%d] %s" % (exc.step, STEP_COUNT, exc.cause), file=sys.stderr, flush=True)
        print("[FAIL] fk_ik_edit_pipeline: stopped at step %d/%d (exit code = %d); not one of the later steps ran"
              % (exc.step, STEP_COUNT, exc.step), file=sys.stderr, flush=True)
        raise SystemExit(exc.step)

    print("[OK] fk_ik_edit_pipeline: all 4/4 steps ran -- convert -> retarget one frame -> bake ->"
          " export; the product is %s (sha256 above)" % args.baked, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
