#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""motion 三个算子按名字读写：名字是骨就读写骨键，名字是链计划里的控制器就读写控制器轨。

参数里没有 kind，数据里也没有 kind；两种主体的键是同一个记录，所以读出来的字段集合相同（控制器也带 interpolation）。
生成链的控制器名与模型里的骨同名时，那条链在 ik_chains 里被点名拒绝，而这个名字写的是骨键；既不是骨、也不是计划
控制器的名字被拒绝，拒绝里同时点名两种读法。
"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t4145-motion-keys-name-the-value")
SPECS = os.path.join(ROOT, "fixtures", "specs")
MMDM = product_exe.cli()
MARK = "[T145] "

GOAL = "left_arm_ik"
BONE = "\u30bb\u30f3\u30bf\u30fc"
KEY = 10
BONE_KEY = 33
COLLIDE_KEY = 7

SCRIPT = """
import json
import os

import mmdm


def call(op, **params):
    try:
        answer = mmdm.invoke_operator(op, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "error": answer_error(held, exc)}


def answer_error(held, exc):
    if isinstance(held, dict) and held.get("error"):
        return held["error"]
    return str(exc)


def rows():
    return (call("row_model")["data"] or {}).get("rows") or []


def row_of(kind, name):
    for row in rows():
        if row.get("kind") == kind and row.get("name") == name:
            return {key: row.get(key) for key in ("identity", "kind", "name", "key_frames")}
    return {}


def chain_named(name):
    for chain in (call("ik_chains")["data"] or {}).get("chains") or []:
        if chain.get("name") == name:
            return chain
    return {}


def bone_keys_written():
    return (call("evidence")["data"] or {}).get("bone_keys")


out = {}
call("generate_fixtures", **{"spec-dir": __SPECS__, "output-dir": __OUT__})
ARMS = os.path.join(__OUT__, "arms-without-ik.pmx")
COLLIDING = os.path.join(__OUT__, "arms-named-like-a-controller.pmx")

# 一、控制器轨：写、读、删三个门对同一个名字往返一致。
call("new_project")
call("add_model", path=ARMS)
out["goal_row_before"] = row_of("controller", __GOAL__)
out["controller_write"] = call("motion_set_key", name=__GOAL__, frame=__KEY__, translation=[0.25, -0.5, 0.75],
                               rotation=[0.0, 0.0, 0.0, 1.0], interpolation={"rotation": [20, 30, 40, 50]})
out["controller_read"] = call("motion_key", name=__GOAL__, frame=__KEY__)
out["goal_row_after"] = row_of("controller", __GOAL__)
out["chain_after"] = chain_named(__GOAL__)
out["bone_keys_with_a_controller_key"] = bone_keys_written()

# 二、同一组调用对骨键仍和今天一样。
out["bone_write"] = call("motion_set_key", name=__BONE__, frame=__BONE_KEY__, translation=[0.1, 0.2, 0.3],
                         rotation=[0.0, 0.0, 0.0, 1.0])
out["bone_read"] = call("motion_key", name=__BONE__, frame=__BONE_KEY__)
out["bone_keys_with_a_bone_key"] = bone_keys_written()
out["bone_delete"] = call("motion_delete_key", name=__BONE__, frame=__BONE_KEY__)
out["bone_read_after_delete"] = call("motion_key", name=__BONE__, frame=__BONE_KEY__)
out["controller_still_there"] = call("motion_key", name=__GOAL__, frame=__KEY__)

# 三、删掉最后一个键，那条轨跟着走：行的帧集合空了，读也不再找到键。
out["controller_delete"] = call("motion_delete_key", name=__GOAL__, frame=__KEY__)
out["controller_read_after_delete"] = call("motion_key", name=__GOAL__, frame=__KEY__)
out["goal_row_after_delete"] = row_of("controller", __GOAL__)
out["chain_after_delete"] = chain_named(__GOAL__)

# 四、既不是骨、也不是计划里的控制器：三个门都拒绝，而且都点名两种读法。
out["unknown_read"] = call("motion_key", name="no_such_name", frame=0)
out["unknown_write"] = call("motion_set_key", name="no_such_name", frame=0, translation=[0.0, 0.0, 0.0])
out["unknown_delete"] = call("motion_delete_key", name="no_such_name", frame=0)

# 五、生成链的控制器名与一根骨同名：那条链被点名拒绝，而这个名写下的是骨键。
call("new_project")
call("add_model", path=COLLIDING)
reading = call("ik_chains")["data"] or {}
out["colliding_refused"] = reading.get("refused") or []
out["colliding_chains"] = [chain.get("name") for chain in reading.get("chains") or []]
out["colliding_generated"] = reading.get("generated")
out["colliding_write"] = call("motion_set_key", name=__GOAL__, frame=__COLLIDE_KEY__, translation=[0.0, 0.0, 0.0])
out["colliding_read"] = call("motion_key", name=__GOAL__, frame=__COLLIDE_KEY__)
out["colliding_bone_keys"] = bone_keys_written()

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def fold(value, limit=1200):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


def script_of():
    out = os.path.join(TMP, "fixtures")
    body = (SCRIPT.replace("__SPECS__", repr(SPECS)).replace("__OUT__", repr(out))
            .replace("__GOAL__", repr(GOAL)).replace("__BONE__", repr(BONE)).replace("__MARK__", repr(MARK))
            .replace("__KEY__", str(KEY)).replace("__BONE_KEY__", str(BONE_KEY))
            .replace("__COLLIDE_KEY__", str(COLLIDE_KEY)))
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "motion-keys-name-the-value.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def table():
    done = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return json.loads(done.stdout)


class MotionKeysNameTheValueTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.done = subprocess.run([MMDM, "python", script_of()], capture_output=True, text=True, encoding="utf-8",
                                  errors="replace")
        cls.reading = None
        for line in (cls.done.stdout or "").splitlines():
            if line.startswith(MARK):
                cls.reading = json.loads(line[len(MARK):])

    def read(self):
        self.assertEqual(self.done.returncode, 0, fold((self.done.stderr or "") + (self.done.stdout or "")))
        self.assertIsNotNone(self.reading, "脚本没有打出读数那一行: %s" % fold(self.done.stdout))
        return self.reading

    def test_a_controller_key_round_trips_through_the_three_doors(self):
        reading = self.read()
        written = reading["controller_write"]
        self.assertTrue(written.get("ok"), fold(written))
        self.assertEqual((written.get("data") or {}).get("action"), "inserted", fold(written))
        read = reading["controller_read"].get("data") or {}
        self.assertIs(read.get("found"), True, "写下的控制器键读不回来: %s" % fold(read))
        for field in ("translation", "rotation", "interpolation"):
            self.assertEqual(read.get(field), (written.get("data") or {}).get(field),
                             "控制器键的 %s 不是写进去的那一份: %s" % (field, fold(read)))
        self.assertEqual(reading["goal_row_before"].get("key_frames"), [], fold(reading["goal_row_before"]))
        self.assertEqual(reading["goal_row_after"].get("key_frames"), [KEY],
                         "写下的键落在控制器自己那一行上: %s" % fold(reading["goal_row_after"]))
        self.assertEqual(reading["chain_after"].get("goal_keys"), [KEY],
                         "ik_chains 读的是同一条轨: %s" % fold(reading["chain_after"]))

    def test_the_same_doors_on_a_bone_key_still_land(self):
        reading = self.read()
        written = reading["bone_write"]
        self.assertTrue(written.get("ok"), fold(written))
        read = reading["bone_read"].get("data") or {}
        self.assertEqual(read.get("translation"), (written.get("data") or {}).get("translation"), fold(read))
        self.assertIs(read.get("found"), True, fold(read))
        self.assertTrue(reading["bone_delete"].get("ok"), fold(reading["bone_delete"]))
        self.assertIs((reading["bone_read_after_delete"].get("data") or {}).get("found"), False,
                      "删掉的骨键还在: %s" % fold(reading["bone_read_after_delete"]))
        self.assertIs((reading["controller_still_there"].get("data") or {}).get("found"), True,
                      "写骨键的那一次动了控制器轨: %s" % fold(reading["controller_still_there"]))

    def test_a_controller_key_is_not_a_bone_key(self):
        reading = self.read()
        self.assertEqual(reading["bone_keys_with_a_controller_key"], 0,
                         "控制器键被算进了骨键: %r" % (reading["bone_keys_with_a_controller_key"],))
        self.assertEqual(reading["bone_keys_with_a_bone_key"], 1,
                         "写下的骨键没有被算进去: %r" % (reading["bone_keys_with_a_bone_key"],))

    def test_the_last_key_takes_the_controller_track_with_it(self):
        reading = self.read()
        deleted = reading["controller_delete"]
        self.assertTrue(deleted.get("ok"), fold(deleted))
        self.assertEqual((deleted.get("data") or {}).get("keys_left"), 0, fold(deleted))
        self.assertIs((reading["controller_read_after_delete"].get("data") or {}).get("found"), False,
                      fold(reading["controller_read_after_delete"]))
        self.assertEqual(reading["goal_row_after_delete"].get("key_frames"), [], fold(reading["goal_row_after_delete"]))
        self.assertEqual(reading["chain_after_delete"].get("goal_keys"), [],
                         "空的那条轨还在 ik_chains 里: %s" % fold(reading["chain_after_delete"]))

    def test_both_subjects_answer_the_same_fields_and_no_kind(self):
        reading = self.read()
        controller = sorted((reading["controller_read"].get("data") or {}).keys())
        bone = sorted((reading["bone_read"].get("data") or {}).keys())
        self.assertEqual(controller, bone, "两种主体读出来的键字段集合不同: %r / %r" % (controller, bone))
        self.assertNotIn("kind", controller, "键的数据里还有 kind: %r" % (controller,))
        declared = {one["name"]: one for one in table()["operators"]}
        for name in ("motion_key", "motion_set_key", "motion_delete_key"):
            params = [param["name"] for param in declared[name]["params"]]
            self.assertIn("name", params, "%s 不按名字寻址: %r" % (name, params))
            for gone in ("bone", "kind"):
                self.assertNotIn(gone, params, "%s 还带着 %r: %r" % (name, gone, params))
            fields = [field["name"] for field in declared[name]["data"]["fields"]]
            self.assertNotIn("bone", fields, "%s 的数据还叫 bone: %r" % (name, fields))
            self.assertNotIn("kind", fields, "%s 的数据里有 kind: %r" % (name, fields))

    def test_a_generated_chain_named_like_a_bone_is_refused_by_name(self):
        reading = self.read()
        refused = reading["colliding_refused"]
        self.assertTrue([line for line in refused if GOAL in line],
                        "同名的那个控制器没有被点名拒绝: %r" % (refused,))
        self.assertNotIn(GOAL, reading["colliding_chains"],
                         "被拒绝的那条链还在读数里: %r" % (reading["colliding_chains"],))
        self.assertEqual(reading["colliding_generated"], 1,
                         "只有同名的这一侧被拒绝，另一侧还在: %r" % (reading["colliding_generated"],))
        written = reading["colliding_write"]
        self.assertTrue(written.get("ok"), fold(written))
        self.assertEqual(reading["colliding_bone_keys"], 1,
                         "这个名字写下的不是骨键: %r" % (reading["colliding_bone_keys"],))
        read = reading["colliding_read"].get("data") or {}
        self.assertIs(read.get("found"), True, "同名骨上的键读不回来: %s" % fold(read))
        self.assertEqual(read.get("name"), GOAL, fold(read))

    def test_a_name_that_is_neither_is_refused_with_both_readings(self):
        reading = self.read()
        for door in ("unknown_read", "unknown_write", "unknown_delete"):
            answer = reading[door]
            self.assertIs(answer.get("ok"), False, "%s 接受了一个既不是骨也不是控制器的名字: %s" % (door, fold(answer)))
            error = answer.get("error") or ""
            self.assertIn("is not a bone of", error, "%s 的拒绝没有点名骨头: %s" % (door, fold(error)))
            self.assertIn("not a controller its chain plan names", error,
                          "%s 的拒绝没有点名控制器: %s" % (door, fold(error)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
