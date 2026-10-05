#!/usr/bin/env python3
"""物理的引擎数学只有一处实现（形状判据）。

判什么
------
资产里的欧拉朝向 <-> 旋转矩阵这套数学在这个仓库里是**四件不同的量**，每一件都只许有
**一处**实现，而且那一处必须写明两份实现共享的那个约定（先 Z、再 X、再 Y 作用到向量上，
也就是 ry * rx * rz）：

  1. 欧拉朝向 -> 旋转矩阵（float/btMatrix3x3 那一份：物理世界建库与 h1 的反推共用）
  2. 欧拉朝向 -> 旋转矩阵（double 那一份：可行性的量测要 double）
  3. 旋转矩阵 -> 欧拉角（转置取元素的读法，与 Bullet 的 btMatrixToEulerXYZ 同一个量）
  4. 四元数 -> 旋转矩阵（double）

为什么判据不是「两份文本必须一样」：1 与 2 是同一件数学的两种精度，对同一组输入的最后
几位本来就不一样，谁也不许被对方替换（替换会改变产物字节，见票面的字节墙）。所以判据判两件事：
每一件数学各一处；以及**同一个乘积顺序**——约定漂移与"又抄了一份"一样是坏法，两条都点名 文件:行。

谁在别处再写一份（在第三个文件里重写一遍轴四元数构造、在别处再抄一遍 elem(k) 分解）就红。

红臂（都不动工作树：在真实文件的**内存副本**上做）
-----------------------------------------------
* 往 src/physics/physics_probe_operator.cpp 里插一份 float 轴四元数构造 + ry*rx*rz -> 点名它那一行；
* 往 src/physics/physics_driver.h 里插一份 elem(k) 分解 -> 点名它那一行；
* 把已登记那一处的乘积顺序从 ry*rx*rz 改成 ry*rz*rx -> 点名 src/physics/math.h 的约定行。

扫描器的边界（如实说明）：它判的是这几条**书面形状**。换一套写法（例如用 eval 的
quat_from_axis_angle + Vec3 轴）能绕过它——那种改动会立刻在字节墙上现形，因为墙比的是产物字节。
third_party/** 是 vendor（Bullet 自带的 btMatrixToEulerXYZ 只能调用、不能改），不在扫描面上。
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")

SOURCE_SUFFIXES = (".cpp", ".h")

# 轴四元数构造：哪一个轴是本体，不是外面的包装。三行合起来才是「欧拉 -> 矩阵」的入口，
# 但一行就足以说明这里又长了一份实现，所以逐行判、逐行点名。
AXIS_QUAT = (
    re.compile(r"btQuaternion\(btVector3\(1\.0f, 0\.0f, 0\.0f\)"),
    re.compile(r"btQuaternion\(btVector3\(0\.0f, 1\.0f, 0\.0f\)"),
    re.compile(r"btQuaternion\(btVector3\(0\.0f, 0\.0f, 1\.0f\)"),
)

DOUBLE_AXIS = re.compile(r"const double r[xyz]\[9\] = \{")
DOUBLE_PRODUCT = re.compile(r"mat_mul\(ry, rx, tmp\)|mat_mul\(tmp, rz, out\)")
TRANSPOSED_ELEM = re.compile(r"\(k % 3\) \* 3 \+ \(k / 3\)")
ELEM_ATAN2 = re.compile(r"std::atan2\(-?elem\(")
QUAT_TO_MATRIX = re.compile(r"out\[0\] = 1\.0 - \(yy \+ zz\);")

FLOAT_BASIS = "src/physics/math.h"
DOUBLE_SITES = "src/physics/physics_feasibility.cpp"

FAMILIES = (
    {
        "id": "euler orientation -> rotation matrix (float)",
        "hits": AXIS_QUAT,
        "allowed": FLOAT_BASIS,
        "convention": ("ry * rx * rz",),
        "anchor": re.compile(r"return ry \*"),
    },
    {
        "id": "euler orientation -> rotation matrix (double)",
        "hits": (DOUBLE_AXIS, DOUBLE_PRODUCT),
        "allowed": DOUBLE_SITES,
        "convention": ("mat_mul(ry, rx, tmp)", "mat_mul(tmp, rz, out)"),
        "anchor": re.compile(r"mat_mul\(ry, rx, tmp\)"),
    },
    {
        "id": "rotation matrix -> euler angles (reading the transposed elements)",
        "hits": (TRANSPOSED_ELEM, ELEM_ATAN2),
        "allowed": DOUBLE_SITES,
        "convention": ("std::asin(fi)",),
        "anchor": re.compile(r"const double fi = elem\("),
    },
    {
        "id": "quaternion -> rotation matrix (double)",
        "hits": (QUAT_TO_MATRIX,),
        "allowed": DOUBLE_SITES,
        "convention": ("const double s = d > 0.0 ? 2.0 / d : 0.0;",),
        "anchor": re.compile(r"out\[0\] = 1\.0 - \(yy \+ zz\);"),
    },
)


def strip_comments(text):
    """注释与字符串字面量的内容都换成空白，但保持行号与引号：

    注释里的例子、以及把这条形状写成字符串的文本都不算实现（判据判的是代码）。
    """
    out = []
    i, n = 0, len(text)
    while i < n:
        two = text[i:i + 2]
        if two == "//":
            end = text.find("\n", i)
            i = n if end < 0 else end
            continue
        if two == "/*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append("\n" * text.count("\n", i, end))
            i = end
            continue
        char = text[i]
        if char in "\"'":
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == char:
                    j += 1
                    break
                j += 1
            body = text[i + 1:j - 1] if j > i + 1 else ""
            out.append(char + "".join("\n" if c == "\n" else " " for c in body) + char)
            i = j
            continue
        out.append(char)
        i += 1
    return "".join(out)


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def source_files(root=ROOT):
    found = []
    for base, _dirs, names in os.walk(os.path.join(root, "src")):
        for name in names:
            if name.endswith(SOURCE_SUFFIXES):
                found.append(os.path.relpath(os.path.join(base, name), root).replace("\\", "/"))
    return sorted(found)


def code_lines(text):
    for number, line in enumerate(strip_comments(text).split("\n"), 1):
        if line.strip():
            yield number, line


def findings(files):
    """files: [(相对路径, 文本)] -> [(类别, 相对路径, 行号, 说明)]。"""
    found = []
    texts = {}
    for rel, text in files:
        texts[rel] = strip_comments(text)
        for number, line in code_lines(text):
            for family in FAMILIES:
                if rel == family["allowed"]:
                    continue
                if any(pattern.search(line) for pattern in family["hits"]):
                    found.append(("copy", rel, number, "%s: %s" % (family["id"], line.strip())))
    for family in FAMILIES:
        allowed = family["allowed"]
        if allowed not in texts:
            found.append(("registered", allowed, 1,
                          "%s: the registered implementation is not on the scanned surface (the file was deleted or renamed)" % family["id"]))
            continue
        missing = [token for token in family["convention"] if token not in texts[allowed]]
        if not missing:
            continue
        line = 1
        for number, code in code_lines(dict(files)[allowed]):
            if family["anchor"].search(code):
                line = number
                break
        found.append(("convention-drift", allowed, line,
                      "%s: the shape the convention pins is gone (missing %s)" % (family["id"], ", ".join(missing))))
    return found


def offenders(files):
    return ["%s:%d %s (%s)" % (rel, number, note, kind) for kind, rel, number, note in findings(files)]


def real_tree():
    return [(rel, read(os.path.join(ROOT, rel.replace("/", os.sep)))) for rel in source_files()]


def patched(rel, replace_from, replace_to):
    """真实文件的**内存副本**：不动工作树。返回 (行号, files)。"""
    text = read(os.path.join(ROOT, rel.replace("/", os.sep)))
    assert replace_from in text, "the anchor of the counter-evidence is not in %s: %r" % (rel, replace_from)
    line = text.count("\n", 0, text.find(replace_from)) + 1
    files = [(name, body) for name, body in real_tree() if name != rel]
    files.append((rel, text.replace(replace_from, replace_to, 1)))
    return line, files


SECOND_FLOAT_COPY = (
    "\n"
    "btMatrix3x3 another_rotation_matrix_mmd(const Vec3& euler_rad) {\n"
    "    const btMatrix3x3 rx(btQuaternion(btVector3(1.0f, 0.0f, 0.0f), euler_rad.x));\n"
    "    const btMatrix3x3 ry(btQuaternion(btVector3(0.0f, 1.0f, 0.0f), euler_rad.y));\n"
    "    const btMatrix3x3 rz(btQuaternion(btVector3(0.0f, 0.0f, 1.0f), euler_rad.z));\n"
    "    return ry * rx * rz;\n"
    "}\n"
)

SECOND_DECOMPOSITION = (
    "\n"
    "void another_matrix_to_euler_xyz(const double m[9], double out[3]) {\n"
    "    const auto elem = [&m](int k) { return m[(k % 3) * 3 + (k / 3)]; };\n"
    "    out[1] = std::asin(elem(2));\n"
    "    out[0] = std::atan2(-elem(5), elem(8));\n"
    "}\n"
)


class TheScannerReadsRealFilesTest(unittest.TestCase):

    def test_the_scan_covers_the_physics_math_surface(self):
        files = source_files()
        self.assertGreaterEqual(len(files), 150, "only %d src/**/*.{cpp,h} files were scanned: the scanner is missing a directory" % len(files))
        for rel in (FLOAT_BASIS, DOUBLE_SITES):
            self.assertIn(rel, files, "%s is not in the scanned list" % rel)
        spans = sum(len(list(code_lines(read(os.path.join(ROOT, rel))))) for rel in files)
        self.assertGreater(spans, 40000, "the whole tree only yielded %d lines of code: the scanner has stopped working" % spans)

    def test_a_comment_is_not_an_implementation(self):
        sample = ("// btMatrix3x3 rx(btQuaternion(btVector3(1.0f, 0.0f, 0.0f), 0.0f));\n"
                  "const char *text = \"m[(k % 3) * 3 + (k / 3)]\";\n")
        copied = [item for item in findings([("sample.cpp", sample)]) if item[0] == "copy"]
        self.assertEqual([], copied, "a comment or a string literal was taken for an implementation: %s" % copied)


class OneImplementationPerEngineMathTest(unittest.TestCase):

    def test_each_engine_math_has_exactly_the_registered_site(self):
        offenders_now = offenders(real_tree())
        self.assertEqual([], offenders_now,
                         "engine math grew an implementation somewhere else (or the convention at the registered site drifted):\n"
                         + "\n".join(offenders_now))

    def test_a_second_float_euler_to_basis_copy_names_its_line(self):
        rel = "src/physics/physics_probe_operator.cpp"
        line, files = patched(rel, "constexpr float kTilt30Deg", SECOND_FLOAT_COPY.lstrip("\n")
                              + "constexpr float kTilt30Deg")
        hits = offenders(files)
        self.assertIn("%s:%d" % (rel, line + 1), "\n".join(hits),
                      "the second implementation was not named (expected %s:%d):\n%s" % (rel, line + 1, "\n".join(hits)))

    def test_a_second_euler_decomposition_copy_names_its_line(self):
        rel = "src/physics/physics_driver.h"
        anchor = "namespace mmdm {"
        line, files = patched(rel, anchor, SECOND_DECOMPOSITION.lstrip("\n") + anchor)
        hits = offenders(files)
        self.assertIn("%s:%d" % (rel, line + 1), "\n".join(hits),
                      "the second decomposition was not named (expected %s:%d):\n%s" % (rel, line + 1, "\n".join(hits)))

    def test_a_convention_drift_in_the_registered_site_names_it(self):
        rel = FLOAT_BASIS
        line, files = patched(rel, "return ry * rx * rz;", "return ry * rz * rx;")
        hits = offenders(files)
        self.assertTrue(any(hit.startswith("%s:%d" % (rel, line)) for hit in hits),
                        "the drift of the product order was not named (expected %s:%d):\n%s" % (rel, line, "\n".join(hits)))
        self.assertIn("convention-drift", "\n".join(hits), "the drift was reported under another category:\n%s" % "\n".join(hits))


if __name__ == "__main__":
    unittest.main(verbosity=2)
