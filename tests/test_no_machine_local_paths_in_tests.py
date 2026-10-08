#!/usr/bin/env python3
"""测试模块里不许用**机器本地绝对路径**字面量拼路径：取材只问各资源的定位器。

绝对路径（`D:\\...`、`\\\\server\\share`）只在写它的那台机器上成立，进了 `os.path.join` 就变成
"换机器即找不到"或"找到了别人的东西"。第三方 / 不入库资源的候选顺序与显式覆盖只写在定位器里
（`tests/ground_truth.py` 的 miku / lamb、`tools/vendor_refs.py` 的 vendor 参考源、`tools/verify_qt.py` 的 Qt），
调用方拿到的必须是它解析出来的路径。
"""
import ast
import glob
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def _is_absolute_path_literal(node):
    return (isinstance(node, ast.Constant) and isinstance(node.value, str)
            and bool(re.match(r"^([A-Za-z]:[\\/]|//)", node.value)))


def module_offenders(path):
    """这个测试模块里每一处「用绝对路径字面量拼路径」的位置。"""
    with open(path, "r", encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    offenders = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "join"):
            continue
        for argument in node.args:
            if _is_absolute_path_literal(argument):
                offenders.append("%s:%d builds the path out of a machine-local absolute path %r"
                                 % (os.path.basename(path), node.lineno, argument.value))
                break
    return offenders


class NoMachineLocalPathInATestModuleTest(unittest.TestCase):
    def test_no_test_module_builds_a_path_out_of_a_machine_local_absolute_path(self):
        offenders = []
        for path in sorted(glob.glob(os.path.join(HERE, "test_*.py"))):
            offenders.extend(module_offenders(path))
        self.assertEqual(offenders, [],
                         "a test module may not build a path out of a machine-local absolute path "
                         "(only the locator of that asset names concrete locations: tests/ground_truth.py for the "
                         "model and the motion, tools/vendor_refs.py for the vendor references, tools/verify_qt.py "
                         "for Qt; ask one of them for the path instead):\n  "
                         + "\n  ".join(offenders))


if __name__ == "__main__":
    unittest.main(verbosity=2)
