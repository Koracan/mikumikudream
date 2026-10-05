#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import unittest
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
LEG_PMX = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_VMD = os.path.join(FIXTURES, "single-leg-ik.vmd")
OTHER_PMX = os.path.join(FIXTURES, "append-chain.pmx")
SCRIPT = os.path.join(ROOT, "tools", "fk_ik_edit_pipeline.py")
TASK = os.path.join(ROOT, "mise-tasks", "fk_ik_edit_pipeline.py")
TMP = os.path.join(ROOT, "build", "test-tmp", "t11")

CHAIN = "hip,knee"
END = "ankle"
GOAL = "0.8,0.45,0"
GOAL_FRAME = "12"

LEG_PMX_SHA256 = "8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d"
CLOSURE_VMD_SHA256 = "3af5b276eccbe94b459832ea0b6b200a5260d2d56121d8aae40b1c09fffb8bbd"
CLOSURE_VMD_BYTES = 7451

FRONT_BANNER = re.compile(r"^\[step (\d+)/(\d+)\] front=(\w+)", re.M)


def ensure_tmp(*parts):
    path = os.path.join(TMP, *parts)
    os.makedirs(path, exist_ok=True)
    return path


def write_text(path, body):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_mmdm(*argv, timeout=900, env=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def run_python_front(name, expression):
    script = os.path.join(ensure_tmp(), name + ".py")
    write_text(script, "import mmdm\n\n"
               "result = " + expression + "\n"
               'assert result["ok"] is True, result\n'
               'print("[driver] operator=%s ok=%s log_lines=%d"'
               ' % (result["operator"], result["ok"], len(result["log"])))\n')
    return run_mmdm("-b", "--python", script)


def run_python_front_raw(name, body):
    script = os.path.join(ensure_tmp(), name + ".py")
    write_text(script, "import mmdm\n" + body)
    return run_mmdm("-b", "--python", script)


sha256_file = hashing.sha256_file


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def first_line_with(text, prefix):
    for line in text.splitlines():
        if line.startswith(prefix):
            return line
    return ""


def text_after(text, marker):
    line = first_line_with(text, marker)
    return line[len(marker):].strip() if line else ""


def step_banners(text):
    return [(int(match.group(1)), int(match.group(2)), match.group(3), match.group(0))
            for match in FRONT_BANNER.finditer(text)]


def assert_dual_front(case, text):
    banners = step_banners(text)
    case.assertTrue(banners,
                    "一行 [step N/4] front=... 横幅都没有：示例脚本没有点名任何一步\n" + text[-4000:])
    case.assertEqual({banner[1] for banner in banners}, {4}, "步骤总数不是 4：%r" % (banners,))
    case.assertEqual(sorted({banner[0] for banner in banners}), [1, 2, 3, 4],
                     "四步没有全部点名：%r" % (sorted({banner[0] for banner in banners}),))
    fronts = {banner[2] for banner in banners}
    for required in ("cli", "python"):
        case.assertIn(required, fronts,
                      "示例脚本没有走 %s 前端：看到的前端只有 %r（票 11 要求 CLI 与 Python API "
                      "两条路都真的用过）" % (required, sorted(fronts)))
    return sorted({banner[0] for banner in banners}), fronts


class OperatorDualPathTest(unittest.TestCase):
    def test_fk_to_ik_builds_the_same_constraint_graph_on_both_fronts(self):
        work = ensure_tmp("dual")
        cli_graph = os.path.join(work, "fk_cli.ikgraph")
        py_graph = os.path.join(work, "fk_py.ikgraph")
        cli = run_mmdm("fk_to_ik", "--model", LEG_PMX, "--motion", LEG_VMD, "--chain", CHAIN,
                       "--end", END, "--bindings", cli_graph)
        self.assertEqual(cli.returncode, 0, cli.stdout + cli.stderr)
        py = run_python_front("fk_front", (
            "mmdm.execute_operator('fk_to_ik', model=%r, motion=%r, chain=%r, end=%r, bindings=%r)"
            % (LEG_PMX, LEG_VMD, CHAIN, END, py_graph)))
        self.assertEqual(py.returncode, 0, py.stdout + py.stderr)
        self.assertIn("[driver] operator=fk_to_ik ok=True", py.stdout,
                      "Python 那一路没有真的跑 fk_to_ik（驱动脚本的横幅没出现）：" + py.stdout)
        self.assertEqual(sha256_file(cli_graph), sha256_file(py_graph),
                         "the constraint graphs of the two paths are not the same bytes: ADR-0007 requires them to be one and the same operator")

    def test_ik_takeover_writes_the_same_graph_and_the_same_goal_on_both_fronts(self):
        work = ensure_tmp("dual")
        seed_graph = os.path.join(work, "take_seed.ikgraph")
        seed = run_mmdm("fk_to_ik", "--model", LEG_PMX, "--motion", LEG_VMD, "--chain", CHAIN,
                        "--end", END, "--bindings", seed_graph)
        self.assertEqual(seed.returncode, 0, seed.stdout + seed.stderr)
        cli_graph = os.path.join(work, "take_cli.ikgraph")
        py_graph = os.path.join(work, "take_py.ikgraph")
        shutil.copyfile(seed_graph, cli_graph)
        shutil.copyfile(seed_graph, py_graph)

        cli_all = run_mmdm("ik_takeover", "--model", LEG_PMX, "--bindings", cli_graph,
                           "--frames", "all", "--motion", LEG_VMD)
        self.assertEqual(cli_all.returncode, 0, cli_all.stdout + cli_all.stderr)
        py_all = run_python_front("take_front", (
            "mmdm.execute_operator('ik_takeover', model=%r, bindings=%r, frames='all', motion=%r)"
            % (LEG_PMX, py_graph, LEG_VMD)))
        self.assertEqual(py_all.returncode, 0, py_all.stdout + py_all.stderr)
        self.assertIn("[driver] operator=ik_takeover ok=True", py_all.stdout)
        self.assertEqual(read_bytes(cli_graph), read_bytes(py_graph),
                         "after --frames all the constraint graphs of the two paths are not the same bytes")

        cli_goal = run_mmdm("ik_takeover", "--model", LEG_PMX, "--bindings", cli_graph,
                            "--frame", GOAL_FRAME, "--goal", GOAL)
        self.assertEqual(cli_goal.returncode, 0, cli_goal.stdout + cli_goal.stderr)
        py_goal = run_python_front("goal_front", (
            "mmdm.execute_operator('ik_takeover', model=%r, bindings=%r, frame=%r, goal=%r)"
            % (LEG_PMX, py_graph, GOAL_FRAME, GOAL)))
        self.assertEqual(py_goal.returncode, 0, py_goal.stdout + py_goal.stderr)
        self.assertNotEqual(read_bytes(cli_graph), read_bytes(seed_graph),
                            "第 %s 帧的目标一个字节都没写进去：下面这次比对没有承重" % GOAL_FRAME)
        self.assertEqual(read_bytes(cli_graph), read_bytes(py_graph),
                         "改第 %s 帧目标之后两条路的约束图不是同一份字节" % GOAL_FRAME)

    def test_collapse_writes_the_same_vmd_on_both_fronts(self):
        work = ensure_tmp("dual")
        graph = os.path.join(work, "bake.ikgraph")
        seed = run_mmdm("fk_to_ik", "--model", LEG_PMX, "--motion", LEG_VMD, "--chain", CHAIN,
                        "--end", END, "--bindings", graph)
        self.assertEqual(seed.returncode, 0, seed.stdout + seed.stderr)
        take = run_mmdm("ik_takeover", "--model", LEG_PMX, "--bindings", graph, "--frames", "all",
                        "--motion", LEG_VMD)
        self.assertEqual(take.returncode, 0, take.stdout + take.stderr)
        cli_vmd = os.path.join(work, "bake_cli.vmd")
        py_vmd = os.path.join(work, "bake_py.vmd")
        cli = run_mmdm("collapse", "--model", LEG_PMX, "--motion", LEG_VMD, "--bindings", graph,
                       "--output", cli_vmd)
        self.assertEqual(cli.returncode, 0, cli.stdout + cli.stderr)
        py = run_python_front("bake_front", (
            "mmdm.execute_operator('collapse', model=%r, motion=%r, bindings=%r, output=%r)"
            % (LEG_PMX, LEG_VMD, graph, py_vmd)))
        self.assertEqual(py.returncode, 0, py.stdout + py.stderr)
        self.assertIn("[driver] operator=collapse ok=True", py.stdout)
        self.assertEqual(read_bytes(cli_vmd), read_bytes(py_vmd),
                         "the baked VMDs of the two paths are not the same bytes")

    def test_the_three_operators_are_all_in_the_cli_registry(self):
        helped = run_mmdm("--help")
        self.assertEqual(helped.returncode, 0, helped.stdout + helped.stderr)
        for name in ("fk_to_ik", "ik_takeover", "collapse"):
            self.assertIn(name, helped.stdout, "--help 的算子表里没有 %s" % name)


class FailureCodeParityTest(unittest.TestCase):
    def test_flag_scope_refusal_is_code_2_with_the_same_text_on_both_fronts(self):
        out = os.path.join(ensure_tmp(), "dump_bones.jsonl")
        if os.path.exists(out):
            os.remove(out)
        cli = run_mmdm("dump_bones", "--model", LEG_PMX, "--substeps", "2", "--output", out)
        self.assertEqual(cli.returncode, 2, cli.stdout + cli.stderr)
        cli_line = first_line_with(cli.stderr + cli.stdout, "[FAIL] dump_bones:")
        self.assertTrue(cli_line, "CLI 的拒绝没有点名那个 flag：" + cli.stderr + cli.stdout)
        self.assertFalse(os.path.exists(out), "被拒绝的运行留下了产物：%s" % out)

        caught = run_python_front_raw("flagscope_caught",
            "try:\n"
            "    mmdm.execute_operator('dump_bones', model=%r, substeps='2', output=%r)\n" % (LEG_PMX, out)
            + "except mmdm.FlagScopeError as exc:\n"
            "    print('[driver] exit_code=%d' % exc.exit_code)\n"
            "    print('[driver] str=%s' % exc)\n"
            "else:\n"
            "    raise SystemExit('expected mmdm.FlagScopeError')\n")
        self.assertEqual(caught.returncode, 0, caught.stdout + caught.stderr)
        self.assertEqual(text_after(caught.stdout, "[driver] exit_code="), "2",
                         "the exit_code of the FlagScopeError and the rc of the CLI are different codes")
        self.assertEqual(text_after(caught.stdout, "[driver] str="), cli_line,
                         "the text of the FlagScopeError is not word for word identical to that [FAIL] line of the CLI")

        uncaught = run_python_front_raw("flagscope_uncaught",
            "mmdm.execute_operator('dump_bones', model=%r, substeps='2', output=%r)\n" % (LEG_PMX, out))
        self.assertEqual(uncaught.returncode, cli.returncode,
                         "the uncaught FlagScopeError did not give the process the same code as the CLI (a refusal is not the script crashing on its own)")
        self.assertFalse(os.path.exists(out), "被拒绝的运行留下了产物：%s" % out)

    def test_operator_level_failure_is_code_1_with_the_same_reason_on_both_fronts(self):
        work = ensure_tmp("parity")
        never_graph = os.path.join(work, "never.ikgraph")
        never_vmd = os.path.join(work, "never.vmd")
        missing_pmx = os.path.join(FIXTURES, "no-such-model.pmx")
        cases = (
            ("fk_to_ik",
             ["fk_to_ik", "--model", missing_pmx, "--chain", CHAIN, "--end", END, "--bindings", never_graph],
             "mmdm.execute_operator('fk_to_ik', model=%r, chain=%r, end=%r, bindings=%r)"
             % (missing_pmx, CHAIN, END, never_graph),
             "cannot read model"),
            ("ik_takeover",
             ["ik_takeover", "--model", LEG_PMX, "--bindings", never_graph, "--frame", "1", "--frames", "1-2"],
             "mmdm.execute_operator('ik_takeover', model=%r, bindings=%r, frame='1', frames='1-2')"
             % (LEG_PMX, never_graph),
             "give exactly one of --frame"),
            ("collapse",
             ["collapse", "--model", LEG_PMX, "--motion", LEG_VMD, "--output", never_vmd,
              "--initial", "bogus"],
             "mmdm.execute_operator('collapse', model=%r, motion=%r, output=%r, initial='bogus')"
             % (LEG_PMX, LEG_VMD, never_vmd),
             "--initial must be"),
        )
        for name, argv, call, reason in cases:
            with self.subTest(operator=name):
                cli = run_mmdm(*argv)
                self.assertEqual(cli.returncode, 1, "%s: " % name + cli.stdout + cli.stderr)
                self.assertIn(reason, cli.stdout + cli.stderr, "%s：CLI 没点名原因" % name)
                uncaught = run_python_front_raw("op_fail_" + name, call + "\n")
                self.assertEqual(uncaught.returncode, cli.returncode,
                                 "%s：算子判失败时两条路的进程码不同" % name)
                caught = run_python_front_raw("op_caught_" + name,
                    "try:\n"
                    "    " + call + "\n"
                    "except RuntimeError as exc:\n"
                    "    print('[driver] log=%s' % exc.result['log'][-1])\n"
                    "else:\n"
                    "    raise SystemExit('expected RuntimeError')\n")
                self.assertEqual(caught.returncode, 0, caught.stdout + caught.stderr)
                self.assertIn(reason, caught.stdout,
                              "%s：Python 那一路的 RuntimeError 里没有算子自己那行点名" % name)
        for path in (never_graph, never_vmd):
            self.assertFalse(os.path.exists(path), "被拒绝的运行留下了产物：%s" % path)


class DisclosedInvalidParamsAsymmetryTest(unittest.TestCase):
    def test_invalid_params_is_the_same_code_and_text_on_both_fronts(self):
        bindings = os.path.join(ensure_tmp("parity"), "invalid.ikgraph")
        cli = run_mmdm("fk_to_ik", "--chain", CHAIN, "--end", END, "--bindings", bindings)
        self.assertEqual(cli.returncode, 2, cli.stdout + cli.stderr)
        cli_line = "[FAIL] operator 'fk_to_ik' requires --model"
        self.assertIn(cli_line, cli.stderr + cli.stdout, "the refusal text of the CLI changed")

        caught = run_python_front_raw("invalid_params_caught",
            "try:\n"
            "    mmdm.execute_operator('fk_to_ik', chain=%r, end=%r, bindings=%r)\n" % (CHAIN, END, bindings)
            + "except mmdm.InvalidParamsError as exc:\n"
            "    print('[driver] exit_code=%d' % exc.exit_code)\n"
            "    print('[driver] str=%s' % exc)\n"
            "else:\n"
            "    raise SystemExit('expected mmdm.InvalidParamsError')\n")
        self.assertEqual(caught.returncode, 0, caught.stdout + caught.stderr)
        self.assertEqual(text_after(caught.stdout, "[driver] exit_code="), str(cli.returncode),
                         "the exit_code of Python and the rc of the CLI must be the same number (this is exactly what ticket 27 aligned)")
        self.assertEqual(text_after(caught.stdout, "[driver] str="), cli_line,
                         "the refusal texts of the two paths must be byte for byte identical")

        py = run_python_front_raw("invalid_params",
            "mmdm.execute_operator('fk_to_ik', chain=%r, end=%r, bindings=%r)\n" % (CHAIN, END, bindings))
        self.assertEqual(py.returncode, cli.returncode,
                         "未捕获的拒绝必须让进程与 CLI 同码（不是 Python 通用的 1），实际 %d：%s"
                         % (py.returncode, py.stdout + py.stderr))
        self.assertIn(cli_line, py.stderr, "traceback 里必须有与 CLI 逐字相同的那一行：" + py.stderr)
        self.assertFalse(os.path.exists(bindings), "被拒绝的运行留下了产物：%s" % bindings)


class ExampleScriptTest(unittest.TestCase):
    def test_script_runs_end_to_end_and_names_every_step(self):
        work = ensure_tmp("script-ok")
        root_before = sorted(os.listdir(ROOT))
        pmx_before = sha256_file(LEG_PMX)
        env = {key: value for key, value in os.environ.items() if key != "MMDM_EXE"}
        proc = run_mmdm("-b", "--python", SCRIPT, "--", "--out-dir", work, env=env)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, text)

        steps, fronts = assert_dual_front(self, text)
        self.assertEqual(steps, [1, 2, 3, 4])
        self.assertEqual(fronts, {"cli", "python", "local"},
                         "三个前端不是各就各位：%r" % sorted(fronts))
        self.assertIn("this process's own image (GetModuleFileNameW)", text,
                      "those CLI steps did not locate mmdm.exe by the image of this very process ($MMDM_EXE has been taken out of them)")
        self.assertIn("model=" + LEG_PMX, text, "默认模型不是样机：" + text[:1200])
        self.assertIn("motion=" + LEG_VMD, text)

        baked = os.path.join(work, "single-leg-ik-baked.vmd")
        self.assertTrue(os.path.isfile(baked), "第 3 步的产物不在 %s" % baked)
        self.assertEqual(os.path.getsize(baked), CLOSURE_VMD_BYTES)
        self.assertEqual(sha256_file(baked), CLOSURE_VMD_SHA256,
                         "the closed-loop product is not the same bytes as acceptance 3 of ticket 10")
        printed_vmd = first_line_with(text, "[INFO] export.vmd:")
        self.assertTrue(printed_vmd, "脚本没有打印产物的 sha256：" + text[-2000:])
        self.assertIn("sha256=" + CLOSURE_VMD_SHA256, printed_vmd,
                      "脚本打印的产物 sha256 与盘上的不一致：%r" % printed_vmd)
        self.assertIn("bytes=%d" % CLOSURE_VMD_BYTES, printed_vmd)

        printed_pmx = first_line_with(text, "[INFO] export.pmx:")
        self.assertTrue(printed_pmx, "脚本没有打印 PMX 的 sha256：" + text[-2000:])
        self.assertIn("sha256_before=" + LEG_PMX_SHA256, printed_pmx)
        self.assertIn("sha256_after=" + LEG_PMX_SHA256, printed_pmx)
        self.assertIn("unchanged=true", printed_pmx)
        self.assertEqual(pmx_before, LEG_PMX_SHA256, "the sha256 of the sample changed (was the asset modified?)")
        self.assertEqual(sha256_file(LEG_PMX), pmx_before, "the whole pipeline changed the source PMX")
        exported = os.path.join(work, os.path.basename(LEG_PMX))
        self.assertTrue(os.path.isfile(exported), "第 4 步没有导出 PMX 拷贝：%s" % exported)
        self.assertEqual(read_bytes(exported), read_bytes(LEG_PMX),
                         "the exported PMX is not the same bytes as the source PMX")
        self.assertIn("[OK] export: PMX sha256", text, "the script did not take the-unchanged-PMX as one step of the criterion")

        self.assertEqual(sorted(os.listdir(ROOT)), root_before,
                         "示例脚本在仓库根留下了文件：%r" % (sorted(os.listdir(ROOT)),))

    def test_the_task_entry_runs_the_same_script(self):
        work = ensure_tmp("script-task")
        proc = subprocess.run([sys.executable, TASK, "--out-dir", work], capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=900, cwd=ROOT)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, text)
        assert_dual_front(self, text)
        self.assertEqual(sha256_file(os.path.join(work, "single-leg-ik-baked.vmd")), CLOSURE_VMD_SHA256,
                         "going through the entry task and running the script directly are not the same product")

    def test_the_entry_is_a_mise_file_task(self):
        # 这条入口由 mise 发现并调用：shebang 与 #MISE 声明缺一不可 —— 少了 shebang，Windows 上
        # mise 看不见这个文件；少了声明，mise tasks 里就没有它和它的说明。
        head = open(TASK, encoding="utf-8").read()


        self.assertTrue(head.startswith("#!/usr/bin/env python"),
                        "入口没有 shebang（Windows 上 mise 不会把它当任务）：%r" % head)
        self.assertIn("#MISE description=", head, "the entry declares no description")





    def test_the_script_hardcodes_no_host_absolute_path(self):
        source = open(SCRIPT, encoding="utf-8").read()
        pattern = re.compile("[A-Za-z]:[\\/]")
        offenders = [line.strip() for line in source.splitlines() if pattern.search(line)]
        unc = [line.strip() for line in source.splitlines() if line.strip().startswith("//")]
        self.assertEqual(offenders, [], "示例脚本里写死了本机绝对路径：%r" % offenders)
        self.assertEqual(unc, [], "示例脚本里出现了 UNC 路径：%r" % unc)
        self.assertIn("find_repo_root", source, "the example script has no walk-up-to-find-the-asset step, so it can only rely on hardcoded paths")

    def test_the_script_and_its_recipe_are_where_the_ticket_says(self):
        self.assertTrue(os.path.isfile(SCRIPT), "示例脚本不在 tools/ 下：%s" % SCRIPT)
        self.assertEqual(os.path.dirname(SCRIPT), os.path.join(ROOT, "tools"))

class ExampleScriptFailureTest(unittest.TestCase):
    def check_step_failure(self, label, argv, step, reason, next_banner, absent=()):
        proc = run_mmdm("-b", "--python", SCRIPT, "--", *argv)
        text = proc.stdout + proc.stderr
        with self.subTest(case=label):
            self.assertNotEqual(proc.returncode, 0, "坏输入居然绿了（%s）：\n%s" % (label, text))
            self.assertEqual(proc.returncode, step,
                             "%s：退出码没有点名步号（期望 %d，实际 %d）\n%s"
                             % (label, step, proc.returncode, text))
            self.assertIn("[step %d/4]" % step, text, "%s：输出里没有第 %d 步的横幅" % (label, step))
            self.assertIn("[FAIL] [step %d/4]" % step, text, "%s：失败没有点名第 %d 步" % (label, step))
            self.assertIn(reason, text, "%s：失败没有点名原因 %r" % (label, reason))
            self.assertIn("停在第 %d/4 步" % step, text, "%s：没有说清停在哪一步" % label)
            self.assertNotIn(next_banner, text, "%s：停是停了，可后面的步骤还是跑了" % label)
            self.assertNotIn("[OK] export", text, "%s：导出那一步跑了" % label)
            for path in absent:
                self.assertFalse(os.path.exists(path), "%s：被拒绝的运行留下了产物 %s" % (label, path))

    def test_a_model_path_that_does_not_exist_names_step_1(self):
        work = ensure_tmp("fail-a")
        missing = os.path.join(FIXTURES, "no-such-model.pmx")
        self.check_step_failure("模型不存在", ["--model", missing, "--out-dir", work], 1,
                                "cannot read model '%s'" % missing, "[step 2/4]",
                                absent=(os.path.join(work, "edit.ikgraph"),
                                        os.path.join(work, "single-leg-ik-baked.vmd")))

    def test_a_chain_bone_that_the_model_does_not_have_names_step_1(self):
        work = ensure_tmp("fail-b")
        self.check_step_failure("链名不存在", ["--chain", "hip,nosuchbone", "--out-dir", work], 1,
                                "no bone named 'nosuchbone'", "[step 2/4]",
                                absent=(os.path.join(work, "edit.ikgraph"),
                                        os.path.join(work, "single-leg-ik-baked.vmd")))

    def test_a_constraint_graph_from_another_model_names_step_2(self):
        work = ensure_tmp("fail-c")
        graph = os.path.join(work, "leg.ikgraph")
        seed = run_mmdm("fk_to_ik", "--model", LEG_PMX, "--motion", LEG_VMD, "--chain", CHAIN,
                        "--end", END, "--bindings", graph)
        self.assertEqual(seed.returncode, 0, seed.stdout + seed.stderr)
        before = sha256_file(graph)
        self.check_step_failure("图与模型不匹配",
                                ["--reuse", "--bindings", graph, "--model", OTHER_PMX, "--out-dir", work],
                                2, "bone indices would point at different bones", "[step 3/4]",
                                absent=(os.path.join(work, "single-leg-ik-baked.vmd"),))
        proc = run_mmdm("-b", "--python", SCRIPT, "--", "--reuse", "--bindings", graph,
                        "--model", OTHER_PMX, "--out-dir", work)
        self.assertIn("does not match", proc.stdout + proc.stderr,
                      "the refusal for a graph that does not match the model did not name does not match")
        self.assertEqual(sha256_file(graph), before, "the refused run changed the constraint graph (a refusal = nothing was done)")


class ScriptUsesBothFrontsTest(unittest.TestCase):
    def test_the_real_script_uses_both_fronts(self):
        work = ensure_tmp("fronts-real")
        proc = run_mmdm("-b", "--python", SCRIPT, "--", "--out-dir", work)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, text)
        assert_dual_front(self, text)
        self.assertEqual(sorted({banner[2] for banner in step_banners(text)}), ["cli", "local", "python"],
                         "the three front ends are not each in their place")

    def test_a_cli_only_copy_makes_the_same_check_go_red(self):
        work = ensure_tmp("fronts-cli-only")
        source = open(SCRIPT, encoding="utf-8").read()
        mutated = source.replace("front=API", "front=CLI")
        self.assertNotEqual(mutated, source,
                            "the example script has no front=API token, so the counter-evidence has nothing to work with (was the script changed?)")
        shutil.copyfile(os.path.join(ROOT, "tools", "hashing.py"),
                        os.path.join(work, "hashing.py"))
        copy = write_text(os.path.join(work, "cli_only.py"), mutated)
        proc = run_mmdm("-b", "--python", copy, "--", "--out-dir", work)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0,
                         "反证副本自己先崩了（那就成了'跑不起来'，不是'只调 CLI'）：\n" + text[-2000:])
        with self.assertRaises(AssertionError) as caught:
            assert_dual_front(self, text)
        self.assertIn("没有走 python 前端", str(caught.exception))
        self.assertEqual(sorted({banner[2] for banner in step_banners(text)}), ["cli", "local"],
                         "does the copy have other front ends after all?")
        self.assertEqual(sha256_file(os.path.join(work, "single-leg-ik-baked.vmd")), CLOSURE_VMD_SHA256,
                         "the copy is another front end of the same operator, so its product must be byte for byte identical to that of the real script")


if __name__ == "__main__":
    unittest.main(verbosity=2)
