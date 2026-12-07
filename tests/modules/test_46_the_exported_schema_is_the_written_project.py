#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出的 Schema 与写出的工程来自同一份布局表：成员、顺序、必填、默认值逐层对得上。"""
import copy
import json
import os
import re
import struct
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

MMDM = product_exe.cli()
TMP = tmp_root.tmp_dir("t46-project-schema")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
DRAFT = "https://json-schema.org/draft/2020-12/schema"
ID = re.compile(r"^urn:mmdm:project:([0-9a-f]{8})$")
MARK = "[T46] "


def export_schema():
    got = subprocess.run([MMDM, "--project-schema"], capture_output=True)
    if got.returncode != 0:
        raise AssertionError("--project-schema exited %d: %s"
                             % (got.returncode, got.stderr.decode("utf-8", "replace")[-400:]))
    return got.stdout


def save_project(slug, body):
    path = os.path.join(TMP, slug + ".json")
    script = ("import mmdm\n"
              "mmdm.invoke_operator('new_project')\n" + body +
              "mmdm.invoke_operator('save_project', path=%r, encoding='text')\n" % path)
    got = subprocess.run([MMDM, "python", "-"], input=script.encode("utf-8"), capture_output=True)
    if got.returncode != 0:
        raise AssertionError("saving %r exited %d: %s"
                             % (slug, got.returncode, got.stderr.decode("utf-8", "replace")[-600:]))
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def path_text(path):
    out = ""
    for part in path:
        out += "[%d]" % part if isinstance(part, int) else ("." if out else "") + str(part)
    return out or "project"


def shape_problems(node, path, problems):
    """An object names its members in order and requires all of them; an array names its item and a minimum."""
    where = path_text(path)
    if not isinstance(node, dict):
        problems.append("%s: the schema is not an object" % where)
        return
    kind = node.get("type")
    if kind == "object":
        properties = node.get("properties")
        if not isinstance(properties, dict) or not properties:
            problems.append("%s: an object schema with no members" % where)
            return
        if node.get("required") != list(properties):
            problems.append("%s: required is %r where the properties are %r"
                            % (where, node.get("required"), list(properties)))
        if node.get("additionalProperties") is not False:
            problems.append("%s: additionalProperties is %r, not false" % (where, node.get("additionalProperties")))
        for name, child in properties.items():
            if "default" not in child and not child.get("description"):
                problems.append("%s.%s: no default and no description" % (where, name))
            shape_problems(child, path + (name,), problems)
    elif kind == "array":
        items = node.get("items")
        if not isinstance(items, dict):
            problems.append("%s: an array with no items" % where)
        else:
            shape_problems(items, path + ("[]",), problems)
        least = node.get("minItems")
        if not isinstance(least, int) or isinstance(least, bool) or least < 0:
            problems.append("%s: minItems is %r" % (where, least))
        most = node.get("maxItems")
        if most is not None and (not isinstance(most, int) or most < least):
            problems.append("%s: maxItems is %r against minItems %r" % (where, most, least))
    elif kind == "integer":
        low, high = node.get("minimum"), node.get("maximum")
        if not isinstance(low, int) or not isinstance(high, int) or low > high:
            problems.append("%s: an integer range %r..%r" % (where, low, high))
    elif kind == "number":
        if "minimum" in node or "maximum" in node:
            problems.append("%s: a number carries an integer style range" % where)
    elif kind == "string":
        if "enum" in node and (not isinstance(node["enum"], list) or not node["enum"]
                               or not all(isinstance(name, str) for name in node["enum"])):
            problems.append("%s: enum is %r" % (where, node.get("enum")))
    elif kind == "boolean":
        pass
    else:
        problems.append("%s: type is %r" % (where, kind))


def value_problems(value, schema, path):
    """A default must be an instance this same schema accepts: its own row's bounds included."""
    problems = []
    kind = schema.get("type")
    if kind == "object":
        properties = schema.get("properties") or {}
        if not isinstance(value, dict) or list(value) != list(properties):
            return ["%s: the default is not this object" % path_text(path)]
        for name in value:
            problems += value_problems(value[name], properties[name], path + (name,))
    elif kind == "array":
        least = schema.get("minItems", 0)
        most = schema.get("maxItems")
        if not isinstance(value, list) or len(value) < least or (most is not None and len(value) > most):
            return ["%s: the default is not an array of %r..%r items" % (path_text(path), least, most)]
        for number, item in enumerate(value):
            problems += value_problems(item, schema.get("items") or {}, path + (number,))
    elif kind == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            problems.append("%s: the default is not an integer" % path_text(path))
        elif not schema.get("minimum", value) <= value <= schema.get("maximum", value):
            problems.append("%s: the default %r is outside %r..%r"
                            % (path_text(path), value, schema.get("minimum"), schema.get("maximum")))
    elif kind == "number":
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            problems.append("%s: the default is not a number" % path_text(path))
        elif "exclusiveMinimum" in schema and not value > schema["exclusiveMinimum"]:
            problems.append("%s: the default %r is not above %r"
                            % (path_text(path), value, schema["exclusiveMinimum"]))
    elif kind == "string":
        if not isinstance(value, str):
            problems.append("%s: the default is not a string" % path_text(path))
        elif "enum" in schema and value not in schema["enum"]:
            problems.append("%s: the default %r is none of %r" % (path_text(path), value, schema["enum"]))
    elif kind == "boolean":
        if not isinstance(value, bool):
            problems.append("%s: the default is not true or false" % path_text(path))
    return problems


def default_scan(node, path, problems, counts):
    """Every row either carries a default this schema accepts, or says why an absent member's value cannot be one."""
    if node.get("type") == "object":
        for name, child in (node.get("properties") or {}).items():
            counts["rows"] += 1
            at = path + (name,)
            if "default" in child:
                counts["defaults"] += 1
                problems += value_problems(child["default"], child, at)
            else:
                counts["without"] += 1
                stated = child.get("description") or ""
                if not stated:
                    problems.append("%s: no default and no description" % path_text(at))
                for token in ("absent", "outside", "must state a value"):
                    if token not in stated:
                        problems.append("%s: its description never says %r" % (path_text(at), token))
            default_scan(child, at, problems, counts)
    elif node.get("type") == "array":
        default_scan(node.get("items") or {}, path + ("[]",), problems, counts)


def keyword_problems(doc):
    problems = []
    if doc.get("$schema") != DRAFT:
        problems.append("$schema is %r, not %r" % (doc.get("$schema"), DRAFT))
    if not ID.match(doc.get("$id") or ""):
        problems.append("$id is %r, not urn:mmdm:project:<8 lower case hex digits>" % (doc.get("$id"),))
    def dig(node, *keys):
        for key in keys:
            node = (node or {}).get(key) or {}
        return node
    identity = dig(doc, "properties", "scene", "properties", "models", "items", "properties", "identity")
    if (identity.get("minimum"), identity.get("maximum")) != (1, 2147483647):
        problems.append("model identity is bounded %r..%r" % (identity.get("minimum"), identity.get("maximum")))
    index = dig(doc, "properties", "scene", "properties", "objects", "items", "properties", "index")
    if index.get("minimum") != 0:
        problems.append("scene object index has minimum %r" % (index.get("minimum"),))
    kind = dig(doc, "properties", "scene", "properties", "objects", "items", "properties", "kind")
    if kind.get("enum") != ["model-instance", "accessory"]:
        problems.append("scene object kind enumerates %r" % (kind.get("enum"),))
    channel = dig(doc, "properties", "scene", "properties", "camera_keys", "items", "properties", "ix", "items")
    if (channel.get("minimum"), channel.get("maximum")) != (0, 255):
        problems.append("an interpolation channel is bounded %r..%r"
                        % (channel.get("minimum"), channel.get("maximum")))
    aspect = dig(doc, "properties", "viewport", "properties", "camera_aspect")
    if aspect.get("exclusiveMinimum") != 0:
        problems.append("camera_aspect has exclusiveMinimum %r" % (aspect.get("exclusiveMinimum"),))
    stated = (doc.get("description") or "") + " " + (doc.get("$comment") or "")
    for token in ("identit", "fps", "reference", "ik_graph", "validation", "open"):
        if token not in stated:
            problems.append("the description and $comment never say %r" % token)
    return problems


def same_value(written, default):
    if isinstance(written, bool) or isinstance(default, bool):
        return written is default
    if isinstance(written, int) and isinstance(default, int):
        return written == default
    if isinstance(written, (int, float)) and isinstance(default, (int, float)):
        return struct.pack("<f", float(written)) == struct.pack("<f", float(default))
    if isinstance(written, list) and isinstance(default, list):
        return len(written) == len(default) and all(same_value(a, b) for a, b in zip(written, default))
    if isinstance(written, dict) and isinstance(default, dict):
        return list(written) == list(default) and all(same_value(written[name], default[name]) for name in written)
    return written == default


def order_problems(document, schema, path=()):
    """The written document walks the schema: the same members in the same order, all of them required."""
    problems = []
    if isinstance(document, dict):
        properties = schema.get("properties") or {}
        if list(document) != list(properties):
            problems.append("%s: the file writes %r where the schema names %r"
                            % (path_text(path), list(document), list(properties)))
            return problems
        required = schema.get("required") or []
        for name in document:
            if name not in required:
                problems.append("%s.%s: written but not required" % (path_text(path), name))
            problems += order_problems(document[name], properties[name], path + (name,))
    elif isinstance(document, list):
        for number, item in enumerate(document):
            problems += order_problems(item, schema.get("items") or {}, path + (number,))
    return problems


def default_problems(document, schema, default_path, path=()):
    """Every value the file wrote is the default the schema states, at the levels this predicate names."""
    problems = []
    if isinstance(document, (dict, list)) and default_path(path) and "default" in schema:
        if not same_value(document, schema["default"]):
            problems.append("%s: the file writes %r where the schema's default is %r"
                            % (path_text(path), document, schema["default"]))
        return problems
    if isinstance(document, dict):
        properties = schema.get("properties") or {}
        for name in document:
            problems += default_problems(document[name], properties.get(name) or {}, default_path, path + (name,))
    elif isinstance(document, list):
        for number, item in enumerate(document):
            problems += default_problems(item, schema.get("items") or {}, default_path, path + (number,))
    return problems


def everything(_path):
    return True


def the_model(path):
    return path[:4] in (("scene", "models", 0, "transform"), ("scene", "models", 0, "motion"))


def marks(schema):
    objects = properties = 0
    def walk(node):
        nonlocal objects, properties
        if node.get("type") == "object":
            objects += 1
            properties += len(node.get("properties") or {})
            for child in (node.get("properties") or {}).values():
                walk(child)
        elif node.get("type") == "array":
            walk(node.get("items") or {})
    walk(schema)
    return objects, properties


def object_levels(value):
    if isinstance(value, dict):
        return 1 + sum(object_levels(child) for child in value.values())
    if isinstance(value, list):
        return sum(object_levels(child) for child in value)
    return 0


class TheExportedSchemaIsTheWrittenProjectTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("no executable at %r: run mise run build first" % MMDM)
        os.makedirs(TMP, exist_ok=True)
        cls.first = export_schema()
        cls.second = export_schema()
        cls.schema = json.loads(cls.first.decode("utf-8"))
        cls.empty = save_project("empty", "")
        cls.modeled = save_project("modeled", "mmdm.invoke_operator('add_model', path=%r)\n" % MODEL) \
            if os.path.isfile(MODEL) else None
        deep = ("mmdm.invoke_operator('add_model', path=%r)\n" % MODEL +
                "rows = mmdm.invoke_operator('row_model')['data']['rows']\n"
                "bone = next(row['name'] for row in rows if row['kind'] == 'bone')\n"
                "mmdm.invoke_operator('motion_set_key', name=bone, frame=12, translation=[1, 2, 3])\n"
                "mmdm.invoke_operator('camera_set_key', frame=12)\n")
        cls.deep = save_project("deep", deep) if os.path.isfile(MODEL) else None

    def test_the_export_is_a_schema(self):
        problems = keyword_problems(self.schema)
        shape_problems(self.schema, (), problems)
        counts = {"rows": 0, "defaults": 0, "without": 0}
        default_scan(self.schema, (), problems, counts)
        self.assertEqual(problems, [], "\n".join(problems))
        objects, properties = marks(self.schema)
        print(MARK + "schema %d bytes, %d object schemas, %d members, id=%s"
              % (len(self.first), objects, properties, self.schema["$id"]))
        print(MARK + "defaults: %d rows, %d carry a default, %d carry the absent-value description"
              % (counts["rows"], counts["defaults"], counts["without"]))

    def test_two_exports_are_the_same_bytes(self):
        self.assertEqual(self.first, self.second,
                         "two exports of one build differ: %d and %d bytes" % (len(self.first), len(self.second)))
        print(MARK + "two exports: %d bytes, sha256 equal=%s" % (len(self.first), self.first == self.second))

    def test_the_id_is_the_format_the_file_writes(self):
        wanted = ID.match(self.schema["$id"]).group(1)
        for label, doc in (("empty", self.empty), ("modeled", self.modeled), ("deep", self.deep)):
            if doc is None:
                continue
            self.assertEqual(doc.get("format"), wanted,
                             "%r: the file says format %r where $id says %r"
                             % (label, doc.get("format"), wanted))
        print(MARK + "format %s in $id and in every saved file" % wanted)

    def test_the_empty_project_writes_the_defaults(self):
        document = self.empty["project"]
        problems = order_problems(document, self.schema) + default_problems(document, self.schema, everything)
        self.assertEqual(problems, [], "\n".join(problems))
        print(MARK + "empty project: %d branches, all their values are the schema's defaults" % len(document))

    def test_the_deep_project_writes_every_level_in_order(self):
        if self.deep is None:
            raise unittest.SkipTest("no model fixture at %r: the nested levels cannot be judged" % MODEL)
        scene = self.deep["project"]["scene"]
        tracks = scene["models"][0]["motion"]["bone_tracks"]
        self.assertTrue(tracks and tracks[0]["keys"],
                        "the deep project carries no bone key: the track and key levels were not written")
        self.assertTrue(scene["camera_keys"], "the deep project carries no camera key")
        problems = order_problems(self.deep["project"], self.schema)
        self.assertEqual(problems, [], "\n".join(problems))
        print(MARK + "deep project: %d object levels, %d bone track(s), %d bone key(s), %d camera key(s) walk their schema"
              % (object_levels(self.deep["project"]), len(tracks), len(tracks[0]["keys"]), len(scene["camera_keys"])))

    def test_the_model_writes_its_transform_and_motion_defaults(self):
        if self.modeled is None:
            raise unittest.SkipTest("no model fixture at %r: the model levels cannot be judged" % MODEL)
        document = self.modeled["project"]
        problems = order_problems(document, self.schema) + default_problems(document, self.schema, the_model)
        self.assertEqual(problems, [], "\n".join(problems))
        print(MARK + "modeled project: %d model(s) walk their schema, transform and motion at defaults"
              % len(document["scene"]["models"]))


class TheDoctoredSchemaGoesRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("no executable at %r: run mise run build first" % MMDM)
        os.makedirs(TMP, exist_ok=True)
        cls.schema = json.loads(export_schema().decode("utf-8"))
        cls.empty = save_project("doctored", "")

    def test_a_moved_member_is_red(self):
        schema = copy.deepcopy(self.schema)
        scene = schema["properties"]["scene"]["properties"]
        scene = dict(reversed(list(scene.items())))
        schema["properties"]["scene"]["properties"] = scene
        problems = order_problems(self.empty["project"], schema)
        self.assertTrue(problems, "a schema whose members are in another order was accepted")
        self.assertIn("scene", " ".join(problems))

    def test_a_dropped_required_member_is_red(self):
        schema = copy.deepcopy(self.schema)
        schema["required"] = schema["required"][:-1]
        problems = []
        shape_problems(schema, (), problems)
        self.assertTrue(problems, "a schema that requires only some of its members was accepted")
        self.assertIn("required", " ".join(problems))

    def test_a_default_that_breaks_its_own_bounds_is_red(self):
        schema = copy.deepcopy(self.schema)
        identity = schema["properties"]["scene"]["properties"]["models"]["items"]["properties"]["identity"]
        identity["default"] = 0
        problems = []
        default_scan(schema, (), problems, {"rows": 0, "defaults": 0, "without": 0})
        self.assertTrue(problems, "an identity default of 0, below its minimum of 1, was accepted")
        self.assertIn("identity", " ".join(problems))

    def test_a_missing_default_without_a_reason_is_red(self):
        schema = copy.deepcopy(self.schema)
        identity = schema["properties"]["scene"]["properties"]["models"]["items"]["properties"]["identity"]
        identity.pop("default", None)
        identity.pop("description", None)
        problems = []
        default_scan(schema, (), problems, {"rows": 0, "defaults": 0, "without": 0})
        self.assertTrue(problems, "a row with no default and no description was accepted")
        self.assertIn("identity", " ".join(problems))

    def test_another_default_is_red(self):
        schema = copy.deepcopy(self.schema)
        schema["properties"]["viewport"]["default"]["camera_aspect"] = 2.0
        problems = default_problems(self.empty["project"], schema, everything)
        self.assertTrue(problems, "a schema whose default is another number was accepted")
        self.assertIn("camera_aspect", " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
