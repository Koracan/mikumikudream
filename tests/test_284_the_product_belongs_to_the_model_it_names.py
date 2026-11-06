#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""产物属于它点名的那一份模型，镜头轨走它自己的出口。

一条 VMD 有两个半边：一份模型的骨与形态、场景的镜头轨。烘焙、自证与导出点名它们要的那一份模型，
产物里只有那一份的骨与形态；镜头轨是场景的事实，它有自己的一道导出门（export_camera），那道门不点名
任何模型，0 份模型的场景照样写得出来。

臂：
1. 两份骨数不同的模型各带自己的动作，场景另有一条镜头轨。自证点名哪一份就答哪一份：下标、身份、
   骨数、键数、字节数与 sha256 全说的是同一份，而那一份的产物正是它自己的源 VMD 去掉镜头半边之后的
   那几个字节（期望值取自资产与 VMD 容器的分段，不取自被测实现）。
2. 导出点名哪一份就烘哪一份：两份产物是两批字节，各自的模型名那一段说的是各自那一份，骨键不是空的。
3. 装了镜头轨之后导出模型产物：产物里镜头键 0 条（这条臂落在装了轨道的同一个场景上）。
4. 镜头轨自己的出口：产物里只有镜头键（镜头 N 条、骨 0 条），那几条 61 字节的记录与源文件逐字节相同；
   0 份模型的场景照样导得出来；场景里没有轨道时按名拒绝，盘上不留半成品。
5. 点名那一格的字面：位置不是身份，不认识的身份按名拒绝并点名那个值。

判不了什么：一次调用烘整个场景出多份产物；镜头轨的编辑（没有那道门）。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes as fb  # noqa: E402
import hashing  # noqa: E402
from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from control_port_support import run_code, wait_for_the_export  # noqa: E402

import tmp_root  # noqa: E402


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


TMP = tmp_root.tmp_dir("t284-the-product-names-its-model")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

PAIR = os.path.join(FIXTURES, "collision-pair.pmx")
PAIR_MOTION = os.path.join(FIXTURES, "collision-pair.vmd")
PENDULUM = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")

CAMERA_RECORD = fb.VMD_CAMERA_STRIDE


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def model_name_of(data):
    return fb.vmd(data)["model_name_field"].split(b"\x00", 1)[0].decode("cp932", "replace")


def ask(port, operator, **params):
    return run_operator(port, operator, params)


def identity_at(port, position):
    answer = run_operator(port, "state")
    order = (answer.get("data") or {}).get("model_order") or []
    if position >= len(order):
        raise AssertionError("the scene's order cell holds %d identities %r, and this call names position %d"
                             % (len(order), order, position))
    return order[position]


def text_of(answer):
    return str(answer.get("text") or "")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def cells_of(answer):
    return answer.get("data") or {}


def state_of(port):
    answer = ask(port, "state")
    if answer.get("exit_code") != 0:
        raise AssertionError("the state reading was refused: %s" % fold(text_of(answer)))
    return cells_of(answer)


def opened_with_two_models(label):
    """两份骨数不同的模型，各带自己的动作，然后场景装上它自己的镜头轨。"""
    port = PortOnAHostWithNoWindow(label=label)
    if port.port is None:
        raise AssertionError("the background host opened no control port at all")
    for name, params in door(PAIR, PAIR_MOTION):
        ask(port, name, **params)
    ask(port, "add_model", path=PENDULUM)
    ask(port, "open_motion", path=PENDULUM_MOTION)
    ask(port, "open_camera", path=CAMERA)
    return port


class TheProductBelongsToTheModelItNamesTest(unittest.TestCase):
    """两份骨数不同的模型各带自己的动作：自证与导出点名哪一份，产物就是哪一份的。"""

    @classmethod
    def setUpClass(cls):
        cls.port = opened_with_two_models("t284-two-models")
        cls.identities = [identity_at(cls.port, 0), identity_at(cls.port, 1)]
        if len(set(cls.identities)) != 2:
            raise AssertionError("the scene's order cell holds %r: this setup cannot tell one model from the other"
                                 % (cls.identities,))
        cls.own = {}
        for identity in cls.identities:
            ask(cls.port, "select_bone", index=0, model=identity)
            cells = state_of(cls.port)
            cls.own[identity] = {"bones": cells.get("bones"), "name": cells.get("model_name"),
                                 "position": cells.get("model_index")}
        cls.evidence = dict((identity, ask(cls.port, "evidence", model=identity)) for identity in cls.identities)
        cls.product_path = dict((identity, work("baked-%s.vmd" % identity.lstrip("#"))) for identity in cls.identities)
        cls.exports = {}
        for identity in cls.identities:
            cls.exports[identity] = ask(cls.port, "export_baked_vmd", model=identity,
                                        path=cls.product_path[identity])
            wait_for_the_export(cls.port)
        cls.camera_path = work("scene-camera.vmd")
        cls.camera = ask(cls.port, "export_camera", path=cls.camera_path)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_two_models_really_have_different_bone_counts(self):
        counts = dict((identity, self.own[identity]["bones"]) for identity in self.identities)
        print("[T284-premise] the two models' bone counts %r (identities %r)" % (counts, self.identities))
        self.assertEqual(len(set(counts.values())), 2,
                         "the two models report the same bone count %r: with equal counts this module cannot tell"
                         " one model's product from the other's" % (counts,))

    def test_the_evidence_answer_names_the_model_it_encoded(self):
        shas = {}
        for identity in self.identities:
            answer = self.evidence[identity]
            self.assertEqual(answer.get("exit_code"), 0,
                             "the evidence for %s was refused: %s" % (identity, fold(text_of(answer))))
            cells = cells_of(answer)
            print("[T284-evidence] %s -> model %r identity %r bones %r bone_keys %r morph_keys %r camera_keys %r"
                  " bytes %r sha256 %r"
                  % (identity, cells.get("evidence_model"), cells.get("evidence_model_identity"),
                     cells.get("evidence_bones"), cells.get("evidence_bone_keys"), cells.get("evidence_morph_keys"),
                     cells.get("evidence_camera_keys"), cells.get("product_bytes"), cells.get("product_sha256")))
            self.assertEqual(cells.get("evidence_model"), self.own[identity]["position"],
                             "the answer says it encoded model %r and %s stands at position %r"
                             % (cells.get("evidence_model"), identity, self.own[identity]["position"]))
            self.assertEqual(cells.get("evidence_model_identity"), identity,
                             "the answer says the model it encoded is %r, and this call named %r"
                             % (cells.get("evidence_model_identity"), identity))
            self.assertEqual(cells.get("evidence_bones"), self.own[identity]["bones"],
                             "the answer says %r bones and %s has %r"
                             % (cells.get("evidence_bones"), identity, self.own[identity]["bones"]))
            self.assertEqual(cells.get("evidence_camera_keys"), 0,
                             "the answer says the product carries %r camera key(s), and a model's product carries"
                             " none: the scene's track is the scene's" % (cells.get("evidence_camera_keys"),))
            source = read_bytes(PAIR_MOTION if identity == self.identities[0] else PENDULUM_MOTION)
            expected = fb.without_the_camera_section(source)
            self.assertEqual(cells.get("product_bytes"), len(expected),
                             "the product of %s is %r bytes and its own source VMD without the camera section is %d"
                             % (identity, cells.get("product_bytes"), len(expected)))
            self.assertEqual(cells.get("product_sha256"), hashing.sha256_bytes(expected),
                             "the product of %s is not its own source VMD's bytes without the camera section:"
                             " %r against %r" % (identity, cells.get("product_sha256"),
                                                 hashing.sha256_bytes(expected)))
            shas[identity] = cells.get("product_sha256")
        self.assertEqual(len(set(shas.values())), 2,
                         "two different models produced the very same batch of bytes %r: the product does not"
                         " belong to the model that was named" % (shas,))

    def test_the_evidence_without_a_name_lands_on_the_current_model(self):
        ask(self.port, "select_bone", index=0, model=self.identities[1])
        try:
            answer = ask(self.port, "evidence")
            self.assertEqual(answer.get("exit_code"), 0, fold(text_of(answer)))
            cells = cells_of(answer)
            print("[T284-unnamed] the current model is %r and the unnamed evidence answered %r"
                  % (self.identities[1], cells.get("evidence_model_identity")))
            self.assertEqual(cells.get("evidence_model_identity"), self.identities[1],
                             "an evidence call that names no model answered %r, and the session stands on %r"
                             % (cells.get("evidence_model_identity"), self.identities[1]))
        finally:
            ask(self.port, "select_bone", index=0, model=self.identities[0])

    def test_the_exported_product_is_that_models_own(self):
        shas = {}
        for identity in self.identities:
            answer = self.exports[identity]
            self.assertEqual(answer.get("exit_code"), 0,
                             "exporting %s was refused: %s" % (identity, fold(text_of(answer), 1500)))
            path = self.product_path[identity]
            data = read_bytes(path)
            parsed = fb.vmd(data)
            shas[identity] = hashing.sha256_bytes(data)
            print("[T284-export] %s -> %s %d bytes sha256 %s | %d bone keys, model name %r (that model has %r bones)"
                  % (identity, os.path.basename(path), len(data), shas[identity], len(parsed["bone_keys"]),
                     model_name_of(data), self.own[identity]["bones"]))
            self.assertTrue(parsed["bone_keys"],
                            "the product of %s carries no bone key at all: a model with %r bones was baked"
                            % (identity, self.own[identity]["bones"]))
            self.assertEqual(model_name_of(data), self.own[identity]["name"],
                             "the product of %s names the model %r, and the model this call named is %r"
                             % (identity, model_name_of(data), self.own[identity]["name"]))
            self.assertIn(identity, text_of(answer),
                          "the answer does not name the model it baked (%r): %s" % (identity, fold(text_of(answer))))
        self.assertEqual(len(set(shas.values())), 2,
                         "the two exports produced the very same batch of bytes %r: the product does not belong to"
                         " the model that was named" % (shas,))

    def test_a_model_product_carries_no_camera_key(self):
        source_track = fb.vmd(read_bytes(CAMERA))["camera_keys"]
        self.assertTrue(source_track, "the camera fixture carries no key, so this arm would judge an emptiness")
        for identity in self.identities:
            parsed = fb.vmd(read_bytes(self.product_path[identity]))
            print("[T284-no-camera] %s: the scene holds %d camera key(s) (%r) and the product holds %r"
                  % (identity, len(source_track), source_track, parsed["camera_keys"]))
            self.assertEqual(parsed["camera_keys"], [],
                             "the product of %s carries the scene's camera keys %r: a camera track belongs to the"
                             " scene and not to a model" % (identity, parsed["camera_keys"]))

    def test_the_camera_track_has_a_door_of_its_own(self):
        self.assertEqual(self.camera.get("exit_code"), 0,
                         "exporting the scene's camera track was refused: %s" % fold(text_of(self.camera), 1500))
        data = read_bytes(self.camera_path)
        parsed = fb.vmd(data)
        source = read_bytes(CAMERA)
        source_keys = fb.vmd(source)["camera_keys"]
        print("[T284-camera] the product's keys: %d camera key(s) %r, %d bone key(s), %d morph key(s)"
              % (len(parsed["camera_keys"]), parsed["camera_keys"], len(parsed["bone_keys"]),
                 len(parsed["morph_keys"])))
        self.assertEqual(parsed["camera_keys"], source_keys,
                         "the camera product holds the frames %r and scene's track is %r"
                         % (parsed["camera_keys"], source_keys))
        self.assertEqual(parsed["bone_keys"], [], "the camera product also carries %d bone key(s)"
                         % len(parsed["bone_keys"]))
        self.assertEqual(parsed["morph_keys"], [], "the camera product also carries %d morph key(s)"
                         % len(parsed["morph_keys"]))
        self.assertEqual(fb.camera_section_records(data), fb.camera_section_records(source),
                         "the camera product's %d-byte records are not the source track's own records: a track"
                         " that is re-derived instead of carried cannot be exported" % CAMERA_RECORD)


class TheCameraDoorNeedsNoModelTest(unittest.TestCase):
    """镜头轨是场景的事实：0 份模型的场景照样导得出它，没有轨道时按名拒绝。"""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t284-camera-no-model")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        ask(cls.port, "new_project")
        cls.no_track_path = work("no-track.vmd")
        cls.empty_refusal = ask(cls.port, "export_camera", path=cls.no_track_path)
        ask(cls.port, "open_camera", path=CAMERA)
        cls.product = work("no-model-camera.vmd")
        cls.export = ask(cls.port, "export_camera", path=cls.product)
        cls.state = state_of(cls.port)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_a_scene_with_no_track_is_refused_by_name_and_leaves_nothing(self):
        print("[T284-no-track] exit=%r %s" % (self.empty_refusal.get("exit_code"),
                                              fold(text_of(self.empty_refusal), 400)))
        self.assertEqual(self.empty_refusal.get("exit_code"), 2,
                         "a scene with no camera track exported one anyway: %r" % (self.empty_refusal,))
        self.assertFalse(os.path.exists(self.no_track_path), "the refused camera export left a file behind")

    def test_a_scene_with_no_model_exports_the_track_it_holds(self):
        self.assertEqual(self.export.get("exit_code"), 0,
                         "a 0-model scene cannot export its camera track: %s" % fold(text_of(self.export), 1200))
        self.assertEqual(self.state.get("instances"), 0,
                         "this scene holds %r model instance(s), and this arm judges a scene that holds none"
                         % (self.state.get("instances"),))
        parsed = fb.vmd(read_bytes(self.product))
        print("[T284-no-model] instances=%r camera keys %r bone keys %d"
              % (self.state.get("instances"), parsed["camera_keys"], len(parsed["bone_keys"])))
        self.assertEqual(parsed["camera_keys"], fb.vmd(read_bytes(CAMERA))["camera_keys"],
                         "the product of a 0-model scene holds the frames %r" % (parsed["camera_keys"],))
        self.assertEqual(parsed["bone_keys"], [], "the camera product carries %d bone key(s)"
                         % len(parsed["bone_keys"]))


class NamingRefusesWhatItCannotResolveTest(unittest.TestCase):
    """点名那一格：位置不是身份，不认识的身份按名拒绝并点名那个值。"""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t284-refusals")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        for name, params in door(PAIR, PAIR_MOTION):
            ask(cls.port, name, **params)
        cls.unknown = ask(cls.port, "evidence", model="#99")
        cls.position_path = work("position.vmd")
        cls.position = ask(cls.port, "export_baked_vmd", model="0", path=cls.position_path)
        if cls.position.get("ok"):
            wait_for_the_export(cls.port)
        cls.no_model = ask(cls.port, "export_camera", path="")

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_an_identity_no_model_carries_is_refused_and_named(self):
        print("[T284-unknown] exit=%r %s" % (self.unknown.get("exit_code"), fold(text_of(self.unknown), 400)))
        self.assertEqual(self.unknown.get("exit_code"), 2,
                         "a model identity no model of this scene carries was not refused: %r" % (self.unknown,))
        self.assertIn("#99", text_of(self.unknown),
                      "the refusal does not name the identity it could not resolve: %s" % fold(text_of(self.unknown)))

    def test_a_position_is_not_an_identity(self):
        print("[T284-position] exit=%r %s" % (self.position.get("exit_code"), fold(text_of(self.position), 400)))
        self.assertEqual(self.position.get("exit_code"), 2,
                         "a position was accepted where a model identity is asked for: %r" % (self.position,))
        self.assertFalse(os.path.exists(self.position_path), "the refused export left a file behind")

    def test_a_camera_export_that_names_no_path_is_refused(self):
        print("[T284-no-path] exit=%r %s" % (self.no_model.get("exit_code"), fold(text_of(self.no_model), 400)))
        self.assertEqual(self.no_model.get("exit_code"), 2,
                         "a camera export that names no path was not refused: %r" % (self.no_model,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
