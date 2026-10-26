#!/usr/bin/env python3
"""CLI 与 Python 两条前端的同一算子产物。

原来这里用 CLOSURE_VMD_SHA256/BYTES 钉住上一版一次验收的产物字节；那是旧录制 pin，
产品换一种同样正确的写法就红。现在判的是同一跑里脚本自报的 sha/字节数与盘上一致。
重新立旧 pin 的条件：只有重放某次历史验收时才该做一次，写在票面，不进测试。

票 05 削过：原来这里钉的是1 条英文句子断言（例如「does not match」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
票 18 削过：三条算子各判一次「两条前端产出的字节相同」收成一条（collapse 那份 VMD）；operator 失败的码相同、InvalidParams 的码与句子相同是同一件坏事的第二、第三次判决；示例脚本那一族（端到端命名四个 step、mise file task 的 shebang/#MISE、源码里不许出现盘符与 UNC、脚本放在 tools/ 下、三条按 step 号当退出码的失败、CLI-only 副本）判的是 tools/ 下那份脚本怎么写的措辞与实现形状，一并删。重新立的条件：示例脚本的入口变成产品面（进包、或它自己的 step 编号进答案的格子）。
票 15a 改过：脚本自报的那一行不再整行判，改成取 operator 与 ok 两格；两条前端的产物字节仍逐字节相同。
"""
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
from api_json_support import operator_listing_text  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
LEG_PMX = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_VMD = os.path.join(FIXTURES, "single-leg-ik.vmd")
OTHER_PMX = os.path.join(FIXTURES, "append-chain.pmx")
SCRIPT = os.path.join(ROOT, "tools", "fk_ik_edit_pipeline.py")
TASK = os.path.join(ROOT, "mise-tasks", "fk_ik_edit_pipeline.py")
TMP = tmp_root.tmp_dir("t11")

CHAIN = "hip,knee"
END = "ankle"
GOAL = "0.8,0.45,0"
GOAL_FRAME = "12"

LEG_PMX_SHA256 = "e384e48091bb8245c27d1188924ffd08c1de12b1c828d99b7cfcf5b133152bf5"


def ensure_tmp(*parts):
    path = os.path.join(TMP, *parts)
    os.makedirs(path, exist_ok=True)
    return path


def write_text(path, body):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_mmdm(*argv, env=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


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


class OperatorDualPathTest(unittest.TestCase):
    def test_collapse_writes_the_same_vmd_on_both_fronts(self):
        work = ensure_tmp("dual")
        graph = os.path.join(work, "bake.ikgraph")
        seed = run_mmdm("fk_to_ik", "--model", LEG_PMX, "--motion", LEG_VMD, "--chain", CHAIN,
                        "--end", END, "--bindings", graph)
        self.assertEqual(seed.returncode, 0, seed.stdout + seed.stderr)
        keyed = os.path.join(work, "bake_keyed.vmd")
        take = run_mmdm("ik_takeover", "--model", LEG_PMX, "--bindings", graph, "--frames", "all",
                        "--motion", LEG_VMD, "--output", keyed)
        self.assertEqual(take.returncode, 0, take.stdout + take.stderr)
        cli_vmd = os.path.join(work, "bake_cli.vmd")
        py_vmd = os.path.join(work, "bake_py.vmd")
        cli = run_mmdm("collapse", "--model", LEG_PMX, "--motion", keyed, "--bindings", graph,
                       "--output", cli_vmd)
        self.assertEqual(cli.returncode, 0, cli.stdout + cli.stderr)
        py = run_python_front("bake_front", (
            "mmdm.execute_operator('collapse', model=%r, motion=%r, bindings=%r, output=%r)"
            % (LEG_PMX, keyed, graph, py_vmd)))
        self.assertEqual(py.returncode, 0, py.stdout + py.stderr)
        driver = dict(part.split("=", 1) for part in text_after(py.stdout, "[driver] ").split())
        self.assertEqual(driver.get("operator"), "collapse",
                         "the python front ran %r, not the operator the CLI ran: %s"
                         % (driver.get("operator"), py.stdout))
        self.assertEqual(driver.get("ok"), "True",
                         "the python front reported ok=%r: %s" % (driver.get("ok"), py.stdout))
        self.assertEqual(read_bytes(cli_vmd), read_bytes(py_vmd),
                         "the baked VMDs of the two paths are not the same bytes")

    def test_the_three_operators_are_all_in_the_cli_registry(self):
        helped = run_mmdm("--help")
        self.assertEqual(helped.returncode, 0, helped.stdout + helped.stderr)
        listing = operator_listing_text(helped)
        for name in ("fk_to_ik", "ik_takeover", "collapse"):
            self.assertIn(name, listing, "the operator table of --help does not list %s" % name)


class FailureCodeParityTest(unittest.TestCase):
    def test_flag_scope_refusal_is_code_2_with_the_same_text_on_both_fronts(self):
        out = os.path.join(ensure_tmp(), "dump_bones.jsonl")
        if os.path.exists(out):
            os.remove(out)
        cli = run_mmdm("dump_bones", "--model", LEG_PMX, "--substeps", "2", "--output", out)
        self.assertEqual(cli.returncode, 2, cli.stdout + cli.stderr)
        cli_line = first_line_with(cli.stderr + cli.stdout, "[FAIL] dump_bones:")
        self.assertTrue(cli_line, "the refusal of the CLI did not name that flag: " + cli.stderr + cli.stdout)
        self.assertFalse(os.path.exists(out), "the refused run left a product behind: %s" % out)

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
        self.assertFalse(os.path.exists(out), "the refused run left a product behind: %s" % out)


class ExampleScriptTest(unittest.TestCase):
    def test_the_task_entry_runs_the_same_script(self):
        work = ensure_tmp("script-task")
        proc = subprocess.run([sys.executable, TASK, "--out-dir", work], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", cwd=ROOT)
        text = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, text)
        product = os.path.join(work, "single-leg-ik-baked.vmd")
        self.assertTrue(os.path.isfile(product), "the entry task wrote no baked VMD: %s" % product)
        self.assertGreater(os.path.getsize(product), 0, "the entry task wrote an empty baked VMD")





if __name__ == "__main__":
    unittest.main(verbosity=2)
