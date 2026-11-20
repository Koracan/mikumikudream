#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04：动作不再记来路。五条判据各自读一次算子调用口的答案与它写出的字节；导入时那条警告读的是答案里的 warnings 那一格。"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                               # noqa: E402
from control_port_support import run_code                     # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402

TMP = tmp_root.tmp_dir("t482-the-motion-forgets-its-source")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
#: 名字在 CP932 里超过 20 字节：导出的头按 20 字节截断。
LONG_MODEL = os.path.join(ROOT, "assets", "fixtures", "two-material-shared-vertex.pmx")
MODEL_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
CAMERA_MOTION = os.path.join(ROOT, "assets", "fixtures", "camera-only.vmd")
#: 头里那个名字不是这份动作要驱动的模型；一条骨轨的名字模型上也没有。
OTHER_NAME = "another-model"
THIRD_NAME = "third-model"
UNMATCHED_BONE = "not-a-bone"
#: 动作段与模型段里那些来路成员：存下来的文件里一个都不该有。
SOURCE_MEMBERS = ("target_model_name", "target_model_name_hex", "preferred_fps", "model_name_field_hex",
                  "motion_source", "motion_source_hex")
MARK = "[T482] "

CALLS = """
import json

import mmdm


def call(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def a_session(model):
    call("new_project")
    call("open_session", start=0)
    added = call("add_model", path=model)
    call("select_row", row="model:0")
    return added


def state():
    return call("state")["data"] or {}


def save(path):
    answer = call("save_project", path=path)
    with open(path, encoding="utf-8") as handle:
        return answer, json.load(handle)


def source_members_anywhere(node):
    found = []
    if isinstance(node, dict):
        for name, value in node.items():
            if name in __SOURCE_MEMBERS__:
                found.append(name)
            found.extend(source_members_anywhere(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(source_members_anywhere(item))
    return found


def wait_for_the_export():
    last = {}
    for _ in range(200000):
        last = call("export_progress")["data"] or {}
        if last.get("finished"):
            return last
    return last


def the_header(path):
    with open(path, "rb") as handle:
        head = handle.read(50)
    return {"signature": list(head[:30]), "name_field": list(head[30:50])}
"""

DOOR = CALLS + """
out = {}

# 动作进来之前、之后各读一次：有没有动作跟着动作非空走，读数里没有动作路径那一格。
a_session(__MODEL__)
out["before"] = {"has_motion": state().get("has_motion"), "has_path_cell": "motion_path" in state()}
opened = call("open_motion", path=__VMD_A__)
out["import"] = {"ok": opened["ok"], "data": opened["data"],
                 "text": opened.get("text") or opened.get("error") or ""}
# 一份头里的名字与骨名都对得上的动作：这条导入没有警告，那一格是空数组。
a_session(__MODEL__)
out["clean"] = call("open_motion", path=__VMD_OK__)
a_session(__MODEL__)
call("open_motion", path=__VMD_A__)
after = state()
out["after"] = {"has_motion": after.get("has_motion"), "has_path_cell": "motion_path" in after,
                "max_key_frame": after.get("max_key_frame"), "model_name": after.get("model_name")}

# 存盘的动作段与模型段：那几格来路都不在。
out["save"], saved = save(__SAVED__)
model_doc = saved["scene"]["models"][0]
out["saved_model_keys"] = sorted(model_doc)
out["saved_motion_keys"] = sorted(model_doc["motion"])

# 带动作来源的旧工程：把四格来路加回去，读得进来，存回去时不见。
model_doc["motion_source"] = __OLD_SOURCE__
model_doc["motion"]["target_model_name"] = __OTHER_NAME__
model_doc["motion"]["preferred_fps"] = 30.0
model_doc["motion"]["model_name_field_hex"] = __OLD_FIELD__
with open(__OLD__, "w", encoding="utf-8", newline="\\n") as handle:
    json.dump(saved, handle, ensure_ascii=False)
out["old_open"] = call("open_project", path=__OLD__)
out["old_after"] = {"has_motion": state().get("has_motion"), "max_key_frame": state().get("max_key_frame")}
out["resave"], back = save(__BACK__)
back_model = back["scene"]["models"][0]
out["resaved"] = {"model_keys": sorted(back_model), "motion_keys": sorted(back_model["motion"]),
                  "source_members": source_members_anywhere(back)}

# 两份只有头里的名字不同的动作：同一份动作编码出来的产物该是同一份，头部只由资产的名字决定。
out["share"] = []
for path in (__VMD_A__, __VMD_B__):
    a_session(__MODEL__)
    call("open_motion", path=path)
    evidence = call("evidence")["data"] or {}
    out["share"].append({"sha256": evidence.get("product_sha256"), "bytes": evidence.get("product_bytes"),
                         "bone_keys": evidence.get("bone_keys")})

# 导出的 VMD 头写资产自己的名字，不是文件里带进来的那个；超长的名字按 CP932 截断。
a_session(__MODEL__)
call("open_motion", path=__VMD_A__)
out["export"] = call("export_baked_vmd", path=__PRODUCT__)
out["product_progress"] = wait_for_the_export()
out["product"] = the_header(__PRODUCT__)
out["product_model_name"] = state().get("model_name")

a_session(__LONG_MODEL__)
call("open_motion", path=__VMD_A__)
out["long_export"] = call("export_baked_vmd", path=__LONG_PRODUCT__)
out["long_product_progress"] = wait_for_the_export()
out["long_product"] = the_header(__LONG_PRODUCT__)
out["long_model_name"] = state().get("model_name")

# 镜头那份产物的头留空。
call("new_project")
call("open_session", start=0)
out["camera_open"] = call("open_camera", path=__CAMERA_VMD__)
out["camera"] = call("export_camera", path=__CAMERA_PRODUCT__)
out["camera_product"] = the_header(__CAMERA_PRODUCT__)

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def a_motion_named_like_another_model(path, name, rename_one_bone):
    """同一份动作，只换掉头里的名字（可选再让一条骨轨的名字对不上模型）。"""
    with open(MODEL_MOTION, "rb") as handle:
        body = bytearray(handle.read())
    body[30:50] = name.encode("cp932").ljust(20, b"\x00")[:20]
    if rename_one_bone:
        body[54:69] = UNMATCHED_BONE.encode("cp932").ljust(15, b"\x00")[:15]
    with open(path, "wb") as handle:
        handle.write(bytes(body))
    return path


def script_of(prefix):
    body = DOOR.replace("__MODEL__", repr(MODEL)).replace("__LONG_MODEL__", repr(LONG_MODEL))
    body = body.replace("__VMD_A__", repr(os.path.join(TMP, prefix + "motion-a.vmd")))
    body = body.replace("__VMD_B__", repr(os.path.join(TMP, prefix + "motion-b.vmd")))
    body = body.replace("__CAMERA_VMD__", repr(CAMERA_MOTION))
    body = body.replace("__VMD_OK__", repr(MODEL_MOTION))
    body = body.replace("__OTHER_NAME__", repr(OTHER_NAME))
    body = body.replace("__OLD_SOURCE__", repr(os.path.join(MODEL_MOTION)))
    body = body.replace("__OLD_FIELD__", repr("616e6f746865722d6d6f64656c000000"))
    body = body.replace("__SOURCE_MEMBERS__", repr(SOURCE_MEMBERS))
    for name, value in (("__SAVED__", "saved.mmdm.json"), ("__OLD__", "old.mmdm.json"),
                        ("__BACK__", "back.mmdm.json"), ("__PRODUCT__", "product.vmd"),
                        ("__LONG_PRODUCT__", "long-product.vmd"), ("__CAMERA_PRODUCT__", "camera.vmd")):
        body = body.replace(name, repr(os.path.join(TMP, prefix + value)))
    return body.replace("__MARK__", repr(MARK))


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def ran(host, script, what):
    answer = run_code(host.port, script)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading line: %s" % (what, fold(json.dumps(answer))))


def cp932_field(name, limit=None):
    """一个 VMD 名字域：CP932 编出来，超长按字节截断（不切开一个双字节字），再补零到 20。"""
    code = name.encode("cp932")
    if limit is not None and len(code) > limit:
        code = code[:limit].decode("cp932", "ignore").encode("cp932")
    return list(code.ljust(20, b"\x00"))


_ARMS = {}


def the_door_arm():
    if "run" in _ARMS:
        return _ARMS["run"]
    os.makedirs(TMP, exist_ok=True)
    prefix = "door-"
    a_motion_named_like_another_model(os.path.join(TMP, prefix + "motion-a.vmd"), OTHER_NAME, True)
    a_motion_named_like_another_model(os.path.join(TMP, prefix + "motion-b.vmd"), THIRD_NAME, True)
    host = PortOnAHostWithNoWindow(label="t482-door")
    try:
        block = ran(host, script_of(prefix), "the door arm")
    finally:
        host.close()
    _ARMS["run"] = block
    return block


def fast_text(value):
    return fold(json.dumps(value, ensure_ascii=False)) if value is not None else ""


def saved_source_problems(door):
    problems = []
    if (door.get("save") or {}).get("ok") is not True:
        problems.append("存盘被拒绝了：%r" % (fast_text(door.get("save")),))
        return problems
    motion_keys = door.get("saved_motion_keys") or []
    for name in ("target_model_name", "target_model_name_hex", "preferred_fps", "model_name_field_hex"):
        if name in motion_keys:
            problems.append("存下来的动作段带着来路那一格 %r（整段是 %r）" % (name, motion_keys))
    model_keys = door.get("saved_model_keys") or []
    for name in ("motion_source", "motion_source_hex"):
        if name in model_keys:
            problems.append("存下来的模型段带着动作来源那一格 %r（整段是 %r）" % (name, model_keys))
    return problems


def readout_problems(door):
    problems = []
    before = door.get("before") or {}
    after = door.get("after") or {}
    if before.get("has_motion") is not False:
        problems.append("一份还没有动作的模型，读数里的有没有动作是 %r" % (before.get("has_motion"),))
    if before.get("has_path_cell") or after.get("has_path_cell"):
        problems.append("读数里还有动作路径那一格（之前 %r、之后 %r）"
                        % (before.get("has_path_cell"), after.get("has_path_cell")))
    opened = door.get("import") or {}
    if opened.get("ok") is not True:
        problems.append("导入动作被拒绝了：%r" % (opened.get("text"),))
        return problems
    if after.get("has_motion") is not True:
        problems.append("动作非空之后，读数里的有没有动作是 %r" % (after.get("has_motion"),))
    if after.get("max_key_frame") != 40:
        problems.append("导入的动作到第 40 帧，读数里的最大有键帧是 %r" % (after.get("max_key_frame"),))
    return problems


def warnings_of(data):
    warnings = data.get("warnings")
    if not isinstance(warnings, list):
        return None
    return warnings


def warning_codes(data):
    return [warning.get("code") for warning in (warnings_of(data) or []) if isinstance(warning, dict)]


def mismatched_motion_problems(door):
    problems = []
    opened = door.get("import") or {}
    data = opened.get("data") or {}
    if opened.get("ok") is not True:
        problems.append("为别的模型录的动作读不进来：%r" % (opened.get("text"),))
        return problems
    warnings = warnings_of(data)
    if warnings is None:
        problems.append("导入的答案里没有 warnings 那一格：%r" % (sorted(data),))
    else:
        codes = warning_codes(data)
        if "vmd.target_model_name_mismatch" not in codes:
            problems.append("头里写着别的模型的名字，答案的 warnings 里却没有 vmd.target_model_name_mismatch（只有 %r）"
                            % (codes,))
        if "vmd.bone_tracks_not_in_model" not in codes:
            problems.append("有一条骨轨的名字这份模型上没有，答案的 warnings 里却没有 "
                            "vmd.bone_tracks_not_in_model（只有 %r）" % (codes,))
        for warning in warnings:
            if not isinstance(warning, dict) or not warning.get("code") or not warning.get("message"):
                problems.append("warnings 里有一项不是一个带 code 与 message 的对象：%r" % (warning,))
    clean = warnings_of((door.get("clean") or {}).get("data") or {})
    if clean is None:
        problems.append("名字与骨名都对得上的那份动作，答案里也没有 warnings 那一格")
    elif clean != []:
        problems.append("名字与骨名都对得上的那份动作，答案的 warnings 是 %r，而它该是空数组" % (clean,))
    if data.get("bone_keys") != 2:
        problems.append("文件里两条骨轨（其中一条的名字这份模型上没有），导入的答案说数进来 %r 条"
                        % (data.get("bone_keys"),))
    if data.get("max_key_frame") != 40:
        problems.append("导入的答案说最大有键帧是 %r，而文件里的键到第 40 帧" % (data.get("max_key_frame"),))
    share = (door.get("share") or [{}])[-1]
    if share.get("bone_keys") != 2:
        problems.append("那份对不上名字的动作编码出来的产物里只有 %r 条骨轨，而两条都该留着"
                        % (share.get("bone_keys"),))
    after = door.get("after") or {}
    if after.get("model_name") != "単関節振り子":
        problems.append("导入之后模型自己的名字读作 %r，而不是资产的名字" % (after.get("model_name"),))
    return problems


def header_problems(door):
    problems = []
    signature = [86, 111, 99, 97, 108, 111, 105, 100, 32, 77, 111, 116, 105, 111, 110, 32, 68, 97, 116, 97,
                 32, 48, 48, 48, 50, 0, 0, 0, 0, 0]
    exported = door.get("export") or {}
    progress = door.get("product_progress") or {}
    if exported.get("ok") is not True:
        problems.append("导出动作被拒绝了：%r" % (fast_text(exported),))
        return problems
    if progress.get("finished") is not True or progress.get("ok") is not True:
        problems.append("导出没有报完成或报失败：%r" % (fast_text(progress),))
        return problems
    product = door.get("product") or {}
    name = door.get("product_model_name") or ""
    if product.get("signature") != signature:
        problems.append("产物的头 30 字节是 %r，不是 VMD 的签名" % (product.get("signature"),))
    if product.get("name_field") != cp932_field(name):
        problems.append("产物的名字域是 %r，而这份模型资产的名字 %r 编成 CP932 是 %r"
                        % (product.get("name_field"), name, cp932_field(name)))
    if product.get("name_field") == cp932_field(OTHER_NAME):
        problems.append("产物的名字域写成了动作文件里带进来的那个名字 %r" % (OTHER_NAME,))

    long_exported = door.get("long_export") or {}
    long_progress = door.get("long_product_progress") or {}
    long_name = door.get("long_model_name") or ""
    if long_exported.get("ok") is not True or long_progress.get("ok") is not True:
        problems.append("名字超过 20 字节的模型导出失败：%r / %r" % (fast_text(long_exported), fast_text(long_progress)))
    else:
        long_field = (door.get("long_product") or {}).get("name_field")
        if long_field != cp932_field(long_name, limit=20):
            problems.append("超长的名字 %r 在产物里写成 %r，而它该截断成 %r"
                            % (long_name, long_field, cp932_field(long_name, limit=20)))

    camera = door.get("camera") or {}
    camera_product = door.get("camera_product") or {}
    if camera.get("ok") is not True:
        problems.append("导出镜头轨被拒绝了：%r / %r" % (fast_text(door.get("camera_open")), fast_text(camera)))
    elif camera_product.get("name_field") != [0] * 20:
        problems.append("镜头产物的名字域是 %r，它该留空" % (camera_product.get("name_field"),))
    return problems


def old_file_problems(door):
    problems = []
    opened = door.get("old_open") or {}
    if opened.get("ok") is not True:
        problems.append("带着动作来源那一格的旧工程读不进来：%r" % (fast_text(opened),))
        return problems
    after = door.get("old_after") or {}
    if after.get("has_motion") is not True:
        problems.append("旧工程读进来之后读数里没有动作：%r" % (fast_text(after),))
    if after.get("max_key_frame") != 40:
        problems.append("旧工程读进来之后最大有键帧是 %r，而它的键到第 40 帧" % (after.get("max_key_frame"),))
    if (door.get("resave") or {}).get("ok") is not True:
        problems.append("读回来的工程存不回去：%r" % (fast_text(door.get("resave")),))
        return problems
    resaved = door.get("resaved") or {}
    if resaved.get("source_members"):
        problems.append("读回来再存回去，文件里又长出了来路成员 %r" % (resaved.get("source_members"),))
    for name in ("target_model_name", "target_model_name_hex", "preferred_fps", "model_name_field_hex"):
        if name in (resaved.get("motion_keys") or []):
            problems.append("存回去的动作段还带着 %r（整段是 %r）" % (name, resaved.get("motion_keys")))
    for name in ("motion_source", "motion_source_hex"):
        if name in (resaved.get("model_keys") or []):
            problems.append("存回去的模型段还带着 %r（整段是 %r）" % (name, resaved.get("model_keys")))
    return problems


def same_product_problems(door):
    problems = []
    arms = door.get("share") or []
    if len(arms) != 2:
        problems.append("这一轮只跑了 %d 份动作" % (len(arms),))
        return problems
    if arms[0].get("sha256") != arms[1].get("sha256") or arms[0].get("bytes") != arms[1].get("bytes"):
        problems.append("两份只有头里名字不同的动作编码出来的产物不一样：%r 与 %r：动作值里还留着文件带来的名字"
                        % (arms[0].get("sha256"), arms[1].get("sha256")))
    return problems


class TheMotionForgetsItsSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.door = the_door_arm()

    def test_the_saved_motion_holds_no_provenance(self):
        problems = saved_source_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] saved: motion=%r model=%r" % (self.door["saved_motion_keys"], self.door["saved_model_keys"]))

    def test_the_readings_hold_no_motion_path_and_the_truth_follows_the_motion(self):
        problems = readout_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] has_motion: before=%r after=%r" % (self.door["before"].get("has_motion"),
                                                        self.door["after"].get("has_motion")))

    def test_a_motion_recorded_for_another_model_still_lands_its_tracks(self):
        problems = mismatched_motion_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        import_data = self.door["import"].get("data") or {}
        print("[T482] mismatch: keys=%r max=%r warnings=%r"
              % (import_data.get("bone_keys"), import_data.get("max_key_frame"), warning_codes(import_data)))

    def test_the_exported_header_is_the_models_own_name(self):
        problems = header_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] headers: product=%r long=%r camera_blank=%r"
              % (self.door["product"].get("name_field"), self.door["long_product"].get("name_field"),
                 self.door["camera_product"].get("name_field") == [0] * 20))

    def test_two_motions_differing_only_in_their_header_encode_the_same(self):
        problems = same_product_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] share: %r" % ([(arm.get("sha256"), arm.get("bytes")) for arm in self.door["share"]],))

    def test_an_old_file_opens_and_loses_its_source_member(self):
        problems = old_file_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T482] old: has_motion=%r resaved_members=%r"
              % (self.door["old_after"].get("has_motion"), self.door["resaved"].get("source_members")))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def test_a_saved_motion_that_keeps_its_source_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["saved_motion_keys"] = sorted(set(door["saved_motion_keys"]) | {"target_model_name", "preferred_fps"})
        problems = saved_source_problems(door)
        self.assertTrue(problems, "带着目标模型名与偏好帧率的动作段被接受了")
        self.assertIn("来路", " ".join(problems))
        print("[T482] counter-proof (a motion that keeps its source): %s" % problems[-1][:220])

    def test_a_reading_that_still_names_the_motion_path_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["after"]["has_path_cell"] = True
        problems = readout_problems(door)
        self.assertTrue(problems, "带着动作路径那一格的读数被接受了")
        self.assertIn("动作路径", " ".join(problems))
        print("[T482] counter-proof (a readout that names the path): %s" % problems[-1][:220])

    def test_a_motion_that_drops_the_tracks_of_another_model_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["import"]["data"]["bone_keys"] = 1
        door["share"][-1]["bone_keys"] = 1
        problems = mismatched_motion_problems(door)
        self.assertTrue(problems, "把名字对不上的轨道丢掉的导入被接受了")
        self.assertIn("数进来", " ".join(problems))
        print("[T482] counter-proof (tracks dropped): %s" % problems[-1][:220])

    def test_a_reading_that_swallows_the_warning_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["import"]["data"]["warnings"] = []
        problems = mismatched_motion_problems(door)
        self.assertTrue(problems, "把导入的警告吞掉的答案被接受了")
        self.assertIn("target_model_name_mismatch", " ".join(problems))
        print("[T482] counter-proof (the warning swallowed): %s" % problems[-1][:220])

    def test_a_header_taken_from_the_file_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["product"]["name_field"] = [ord(char) for char in OTHER_NAME.ljust(20, "\x00")]
        problems = header_problems(door)
        self.assertTrue(problems, "产物头里写着动作文件带进来的名字被接受了")
        self.assertIn("带进来的那个名字", " ".join(problems))
        print("[T482] counter-proof (the file's own name in the header): %s" % problems[-1][:220])

    def test_a_motion_value_that_still_carries_the_name_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["share"][-1]["sha256"] = "0" * 64
        problems = same_product_problems(door)
        self.assertTrue(problems, "两份只有头不同却编码出不同产物的读数被接受了")
        self.assertIn("还留着", " ".join(problems))
        print("[T482] counter-proof (the file's name still in the value): %s" % problems[-1][:220])

    def test_a_resave_that_grows_the_source_member_back_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["resaved"]["source_members"] = ["motion_source"]
        problems = old_file_problems(door)
        self.assertTrue(problems, "把动作来源写回去的文件被接受了")
        self.assertIn("长出了来路成员", " ".join(problems))
        print("[T482] counter-proof (the source member grown back): %s" % problems[-1][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
