#!/usr/bin/env python3
"""包里那份 Python API 文档：它在包里、在清单里、在部署白名单的双向核对里，行尾有确定规则，
以及它与**包里那个窗口程序**的 --api-json 逐字节一致（那三份文档由打包那一趟从它渲染 ——
它是包内那两份模块块的超集，判据这一侧与打包那一侧读的是同一份出口）。

判据的分层（与 spec 的「档位」一致）：

* 快档（这个模块）：需要打包产物，所以缺便携构建时响亮 skip（理由带全部候选路径与取回命令，
  由 tests/portable_support.py 给）。
* 文档 == 出口那条**集合 + 逐字节**判据在这里跑；渲染器那一半（版本只有一处、没有绝对路径、
  没有生成时间、行尾恒 LF）不需要包，在 tests/test_84_api_json_documents.py 里判。
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_doc       # noqa: E402
import check_portable          # noqa: E402
import control_port_doc      # noqa: E402
import portable_common as common   # noqa: E402
import portable_support as support  # noqa: E402
import skill_doc     # noqa: E402

#: 单测二进制那句「可判的记法」：git check-attr 报出来的那一格必须**完全确定**。
VALID_TEXT = ("set", "unset")
VALID_EOL = ("lf", "crlf")


def package_parts(testcase):
    return support.package_once(testcase)


def copy_stage(stage):
    tmp = tempfile.mkdtemp(prefix="t84b-tmp-")
    parent = os.path.join(tmp, "stage")
    os.makedirs(parent)
    copy = os.path.join(parent, os.path.basename(stage))
    shutil.copytree(stage, copy)
    return tmp, copy


def doc_path(tree):
    return os.path.join(tree, common.api_doc.API_DOC_PATH.replace("/", os.sep))


def read_doc(tree):
    with io.open(doc_path(tree), encoding="utf-8", newline="") as handle:
        return handle.read()


def write_doc(tree, text):
    with io.open(doc_path(tree), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def skill_path(tree):
    return os.path.join(tree, skill_doc.SKILL_DOC_PATH.replace("/", os.sep))


def read_skill(tree):
    with io.open(skill_path(tree), encoding="utf-8", newline="") as handle:
        return handle.read()


def write_skill(tree, text):
    with io.open(skill_path(tree), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def control_port_path(tree):
    return os.path.join(tree, control_port_doc.CONTROL_PORT_DOC_PATH.replace("/", os.sep))


def read_control_port(tree):
    with io.open(control_port_path(tree), encoding="utf-8", newline="") as handle:
        return handle.read()


def write_control_port(tree, text):
    with io.open(control_port_path(tree), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def check_attr(root, rel):
    """git check-attr text eol -- <path> -> {"text":…, "eol":…}（git 自己说的，不是猜的）。

    git 一行报一个属性（"<path>: text: set" / "<path>: eol: lf"），所以逐行读。
    """
    full = os.path.join(root, rel.replace("/", os.sep))
    proc = subprocess.run(["git", "-C", ROOT, "check-attr", "text", "eol", "--", full],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        return None, proc.stderr.strip() or proc.stdout.strip()
    table = {}
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        _path, attribute, value = line.rsplit(":", 2)
        table[attribute.strip()] = value.strip()
    return table, ""


class hostile_environment(object):
    """临时改环境变量，退出时**逐个还原**（原本不存在的键要删回去）。

    为什么必须还原：tests/run_all.py 在每个模块边界判「环境有没有回到跑之前」（改过环境却不
    还原的模块会被判红），而这里恰恰是故意要改环境的用例。
    """

    def __init__(self, values):
        self.values = dict(values)
        self.saved = {}

    def __enter__(self):
        for name, value in self.values.items():
            self.saved[name] = os.environ.get(name)
            os.environ[name] = value
        return self

    def __exit__(self, *_exc):
        for name, before in self.saved.items():
            if before is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = before
        return False


class TheCatalogTravelsWithThePackageTest(unittest.TestCase):
    """界面文案目录要随包走：staged 副本、包内清单、部署白名单、两棵树的行尾规则。"""

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)

    def test_the_catalog_is_staged_byte_for_byte(self):
        entry = common.text_file_entry(common.I18N_CATALOG_REL)
        self.assertIsNotNone(entry, "that table has no %s: if it does not travel with the package every menu entry of the window turns into its key"
                         % common.I18N_CATALOG_REL)
        self.assertEqual(entry["origin"], "repo:" + common.I18N_CATALOG_REL,
                         "it has to be the copy **moved byte for byte** (it ships with the package as it is, it is not rendered): %r" % entry["origin"])
        staged = os.path.join(self.stage, common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertTrue(os.path.isfile(staged), "the package has no %s" % common.I18N_CATALOG_REL)
        source = os.path.join(ROOT, common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertEqual(common.sha256_file(staged), common.sha256_file(source),
                         "the copy in the package is not the same bytes as the copy in the repository")

    def test_the_packaged_binary_can_actually_find_it(self):
        """它必须落在 <exe 目录>/i18n/catalog.tsv —— 位置错了窗口就回落成 key。"""
        expected = os.path.join(os.path.dirname(os.path.join(self.stage, common.GUI_PACKAGE_NAME)),
                                common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertTrue(os.path.isfile(expected),
                        "tr() looks for it at <exe dir>/%s and it is not there: %s" % (common.I18N_CATALOG_REL, expected))

    def test_it_is_in_the_manifest_with_its_reason(self):
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        entry = next((item for item in manifest["files"]
                     if item["path"] == common.I18N_CATALOG_REL), None)
        self.assertIsNotNone(entry, "the manifest inside the package has no %s" % common.I18N_CATALOG_REL)
        self.assertEqual(entry["sha256"],
                         common.sha256_file(os.path.join(self.stage,
                                                       common.I18N_CATALOG_REL.replace("/", os.sep))),
                         "the sha in the manifest does not match the bytes on disk")
        listed = {item["path"]: item for item in manifest.get("text_files") or []}
        self.assertIn(common.I18N_CATALOG_REL, listed, "it is not in the text_files section of the manifest")
        self.assertTrue(str(listed[common.I18N_CATALOG_REL].get("why") or "").strip(),
                        "that entry in the manifest carries no reason")

    def test_both_copies_have_a_deterministic_line_ending_rule(self):
        """仓库里那一份与暂存区里那一份**各有一条**规则：它们是两棵树，字节都被记账。"""
        for root, rel in ((ROOT, common.I18N_CATALOG_REL),
                          (self.stage, common.I18N_CATALOG_REL)):
            attrs, problem = check_attr(root, rel)
            self.assertIsNotNone(attrs, "git check-attr cannot say anything about %s: %s" % (rel, problem))
            self.assertIn(attrs["text"], VALID_TEXT,
                          "the line-ending rule of %s is not certain (text=%s)" % (rel, attrs["text"]))
            if attrs["text"] == "set":
                self.assertIn(attrs["eol"], VALID_EOL,
                              "%s has text but no eol: it is still platform dependent" % rel)
        staged = os.path.join(self.stage, common.I18N_CATALOG_REL.replace("/", os.sep))
        with open(staged, "rb") as handle:
            raw = handle.read()
        self.assertNotIn(b"\r", raw, "the copy in the package has CRs: its bytes must not vary with the platform")

class TheDocumentIsInThePackageTest(unittest.TestCase):
    """它进包、进包内清单、进部署白名单的双向核对；行尾落在一条确定规则上。"""

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)

    def test_the_text_files_and_the_required_ones_agree_with_what_is_on_disk(self):
        rc, lines = check_portable.check_text_files(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        rc, lines = check_portable.check_required(self.stage, manifest)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_document_is_listed_with_its_component_and_its_reason(self):
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        entry = next((item for item in manifest["files"]
                     if item["path"] == common.api_doc.API_DOC_PATH), None)
        self.assertIsNotNone(entry, "the manifest has no %s (a file that does not get into the package is a file nobody can account for)"
                         % common.api_doc.API_DOC_PATH)
        self.assertEqual(entry["sha256"], common.sha256_file(doc_path(self.stage)),
                         "the sha in the manifest does not match the bytes on disk")
        self.assertEqual(entry["size"], os.path.getsize(doc_path(self.stage)))
        listed = {item["path"]: item for item in manifest.get("text_files") or []}
        self.assertIn(common.api_doc.API_DOC_PATH, listed,
                      "it is not in the text_files section of the manifest (the whitelist and the manifest have to move together)")
        self.assertTrue(str(listed[common.api_doc.API_DOC_PATH].get("why") or "").strip(),
                        "that entry in the manifest carries no reason")

    def test_its_line_endings_are_under_a_deterministic_rule(self):
        attrs, problem = check_attr(self.stage, common.api_doc.API_DOC_PATH)
        self.assertIsNotNone(attrs, "git check-attr cannot say anything: %s" % problem)
        self.assertIn(attrs["text"], VALID_TEXT,
                      "the line-ending rule of %s is not certain (text=%s): without a rule it varies with core.autocrlf"
                      % (common.api_doc.API_DOC_PATH, attrs["text"]))
        if attrs["text"] == "set":
            self.assertIn(attrs["eol"], VALID_EOL,
                          "%s has text but no eol (text=%s eol=%s): that is still platform dependent"
                          % (common.api_doc.API_DOC_PATH, attrs["text"], attrs["eol"]))
        with open(doc_path(self.stage), "rb") as handle:
            raw = handle.read()
        self.assertNotIn(b"\r", raw, "the text recorded in the manifest has CRs: its bytes must not vary with the platform")

    def test_the_rule_carrier_is_not_part_of_the_package(self):
        rules = os.path.join(os.path.dirname(self.stage), common.STAGING_ATTRIBUTES_NAME)
        self.assertTrue(os.path.isfile(rules),
                        "the line-ending rule at the staging root is not there: %s (a path that judges bytes has to sit on one certain rule)" % rules)
        inside = [rel for rel in common.walk_files(self.stage)
                  if os.path.basename(rel) == common.STAGING_ATTRIBUTES_NAME]
        self.assertEqual(inside, [], "the rule carrier got into the package (it belongs to the staging tree, it is not a byte for the user): %s" % inside)

    def test_the_document_carries_one_version_literal_and_no_timestamp(self):
        text = read_doc(self.stage)
        version, blob = common.exe_version_line(os.path.join(self.stage, common.CLI_PACKAGE_NAME))
        self.assertTrue(version, "the --version of the exe in the package states no version: %s" % blob)
        self.assertEqual(text.count(version), 1,
                         "the document carries %d version literals (only the one the exit point reports is allowed)" % text.count(version))
        dates = re.findall(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|\b[0-9]{2}:[0-9]{2}:[0-9]{2}\b", text)
        self.assertEqual(dates, [], "the document carries a date / a time (no generation time is allowed): %r" % dates)



class TheDocumentMatchesTheExitTest(unittest.TestCase):
    """包里那份文档 == **包里那个窗口程序**的 --api-json（逐字节 + 集合双向）。"""

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)
        cls.payload, cls.more = check_portable.packaged_api_exit(cls.stage)

    def test_the_packaged_binary_answers_the_exit(self):
        self.assertIsNotNone(self.payload, "\n".join(self.more))
        self.assertTrue(self.payload.get("operators"), "that export point reports no operator at all")

    def test_the_document_in_the_package_is_that_answer_rendered(self):
        rc, lines = check_portable.check_api_doc(self.stage, payload=self.payload)
        self.assertEqual(rc, 0, "\n".join(lines))
        text = read_doc(self.stage)
        self.assertEqual(text, api_doc.api_doc_text(self.payload),
                         "the document in the package is not the one that export point rendered")

    def test_the_values_column_of_the_packaged_document_holds_what_that_exit_declares(self):
        """包里那份文档的取值那一栏：逐格来自**包里那个**程序的出口（闭集逐个列出，其余是那一句）。

        这一条是票 08 那条判据在**包内那份字节**上的读数：读的是真正发出去的那一份，不是仓库里
        渲染的那一份。
        """
        text = read_doc(self.stage)
        lines = text.splitlines()
        self.assertIn(api_doc.API_DOC_PARAM_HEADER, lines,
                      "the packaged document holds no parameter table header of the pinned five cells: %r"
                      % api_doc.API_DOC_PARAM_HEADER)
        self.assertIn(api_doc.API_DOC_PARAM_RULE, lines,
                      "the packaged document holds no five-cell rule under that header")
        sections = api_doc.api_doc_sections(text)
        closed, open_ones = [], []
        for entry in api_doc.visible_operators(self.payload):
            for param in entry.get("params") or []:
                where = "%s --%s" % (entry["name"], param["name"])
                cell = sections[entry["name"]]["params"][param["name"]][2]
                self.assertEqual(cell, api_doc.param_values_cell(param),
                                 "the packaged document shows %s with the values %r, expected %r"
                                 % (where, cell, api_doc.param_values_cell(param)))
                (closed if api_doc.declared_values(param) else open_ones).append(where)
        self.assertGreaterEqual(len(closed), 5,
                                "only %d parameters with a closed set were read out of the packaged"
                                " document: this criterion would leave that column unchecked" % len(closed))
        self.assertTrue(open_ones, "not one parameter without a closed set was read")

    def test_the_document_has_exactly_one_section_per_visible_operator(self):
        sections = api_doc.api_doc_sections(read_doc(self.stage))
        visible = sorted(entry["name"] for entry in api_doc.visible_operators(self.payload))
        problems = []
        for name in sorted(set(visible) - set(sections)):
            problems.append("the document in the package has no section for %s (the exit point says it is visible)" % name)
        for name in sorted(set(sections) - set(visible)):
            problems.append("the document in the package has a section for %s while the exit point does not say it is visible" % name)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreaterEqual(len(sections), 5, "the document has only %d sections: this criterion is scanning an empty thing" % len(sections))


class EveryLanguageIsRenderedExplicitlyTest(unittest.TestCase):
    """包里每一种语言都要有一份 README；那次读的语言是**显式点名**的，不从环境继承。"""

    HOSTILE = {"LANG": "zh_CN.UTF-8", "LC_ALL": "zh_CN.UTF-8", "LANGUAGE": "zh_CN"}

    def test_the_shared_clean_environment_names_no_language_at_all(self):
        env = common.purified_env()
        leaked = [name for name in env
                   if name.startswith("MMDM_") or name.upper() in ("LANG", "LC_ALL", "LANGUAGE")]
        self.assertEqual(leaked, [],
                         "the shared purified environment may not carry a language / a locale: %r" % leaked)

    def test_a_render_without_a_named_language_is_a_defect(self):
        with self.assertRaises(ValueError) as caught:
            common.render_env(None)
        self.assertIn("name the language", str(caught.exception),
                          "rendering without naming it => those bytes follow the locale of the build machine: %s" % caught.exception)

    def test_a_named_render_ignores_the_build_machine_locale(self):
        hostile = dict(self.HOSTILE)
        hostile[common.I18N_LANGUAGE_ENV] = "ja"
        with hostile_environment(hostile):
            env = common.render_env("en")
        self.assertEqual(env.get(common.I18N_LANGUAGE_ENV), "en",
                          "another language is named in the environment and that read followed it => the build machine's locale gets into the package")
        self.assertEqual(env.get("LANG"), None, "after scrubbing, no machine locale may remain")

    def test_every_language_in_the_package_has_its_own_readme(self):
        zip_path, stage, _blob = package_parts(self)
        languages = common.package_languages()
        self.assertTrue(languages, "we do not know which languages the package holds")
        rc, lines = check_portable.check_readmes(stage, languages)
        self.assertEqual(rc, 0, chr(10).join(lines))
        for language in languages:
            name = common.readme_name(language, languages)
            self.assertTrue(os.path.isfile(os.path.join(stage, name)),
                                            "the copy of %s for language %s is not in the package" % (language, name))

    def test_the_language_set_is_two_way_and_names_what_is_missing(self):
        """少渲染一种语言 / 多渲染一种语言，两边都红，并点名是哪一种语言。"""
        zip_path, stage, _blob = package_parts(self)
        languages = common.package_languages()
        real = common.package_languages
        try:
            common.package_languages = lambda: languages + ("xx",)
            rc, lines = check_portable.check_readmes(stage)
        finally:
            common.package_languages = real
        self.assertEqual(rc, 2, chr(10).join(lines))
        joined = chr(10).join(lines)
        self.assertIn("xx", joined, "the red line has to name that language: %s" % joined)
        tmp, copy = copy_stage(stage)
        try:
            rc, lines = check_portable.check_readmes(copy, languages)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(rc, 0, "the untouched package tree has to turn green: %s" % chr(10).join(lines))


class TheSkillIsInThePackageTest(unittest.TestCase):
    """SKILL 进包、进包内清单、进随包文本的双向核对；行尾落在与那份文档**同一条**确定规则上。"""

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)

    def test_the_text_files_and_the_required_ones_agree_with_what_is_on_disk(self):
        rc, lines = check_portable.check_text_files(self.stage)
        self.assertEqual(rc, 0, chr(10).join(lines))
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        rc, lines = check_portable.check_required(self.stage, manifest)
        self.assertEqual(rc, 0, chr(10).join(lines))

    def test_the_skill_is_listed_with_its_component_and_its_reason(self):
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        entry = next((item for item in manifest["files"]
                      if item["path"] == skill_doc.SKILL_DOC_PATH), None)
        self.assertIsNotNone(entry, "the manifest has no %s (the document an agent reads first has to be accounted for)"
                             % skill_doc.SKILL_DOC_PATH)
        self.assertEqual(entry["sha256"], common.sha256_file(skill_path(self.stage)),
                         "the sha in the manifest does not match the bytes on disk")
        self.assertEqual(entry["size"], os.path.getsize(skill_path(self.stage)))
        listed = {item["path"]: item for item in manifest.get("text_files") or []}
        self.assertIn(skill_doc.SKILL_DOC_PATH, listed,
                      "it is not in the text_files section of the manifest (the whitelist and the manifest have to move together)")
        self.assertTrue(str(listed[skill_doc.SKILL_DOC_PATH].get("why") or "").strip(),
                        "that entry in the manifest carries no reason")

    def test_it_sits_next_to_the_document_it_points_into(self):
        """被复制出去的是**这两份一起**：同层，指针写的是相对路径（./PYTHON-API.md）。"""
        self.assertTrue(os.path.isfile(doc_path(self.stage)),
                        "the package has no %s: the skill points into it" % common.api_doc.API_DOC_PATH)
        self.assertTrue(os.path.isfile(skill_path(self.stage)),
                        "the package has no %s" % skill_doc.SKILL_DOC_PATH)
        self.assertEqual(os.path.dirname(skill_path(self.stage)), os.path.dirname(doc_path(self.stage)),
                         "the skill and the document it points into are not in the same directory: they are copied out together")
        self.assertIn(skill_doc.SKILL_REFERENCE, read_skill(self.stage),
                      "the skill does not name the document beside it as %r" % skill_doc.SKILL_REFERENCE)

    def test_its_line_endings_are_under_the_same_rule_as_the_document(self):
        attrs, problem = check_attr(self.stage, skill_doc.SKILL_DOC_PATH)
        self.assertIsNotNone(attrs, "git check-attr cannot say anything: %s" % problem)
        self.assertIn(attrs["text"], VALID_TEXT,
                      "the line-ending rule of %s is not certain (text=%s): without a rule it varies with core.autocrlf"
                      % (skill_doc.SKILL_DOC_PATH, attrs["text"]))
        if attrs["text"] == "set":
            self.assertIn(attrs["eol"], VALID_EOL,
                          "%s has text but no eol (text=%s eol=%s): that is still platform dependent"
                          % (skill_doc.SKILL_DOC_PATH, attrs["text"], attrs["eol"]))
        with open(skill_path(self.stage), "rb") as handle:
            raw = handle.read()
        self.assertNotIn(b"\r", raw,
                         "the text recorded in the manifest has CRs: its bytes must not vary with the platform")

    def test_the_skill_carries_no_timestamp_and_no_machine_path(self):
        text = read_skill(self.stage)
        dates = re.findall(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|\b[0-9]{2}:[0-9]{2}:[0-9]{2}\b", text)
        self.assertEqual(dates, [], "the skill carries a date / a time (no generation time is allowed): %r" % dates)
        needles = common.machine_path_needles()
        self.assertTrue(needles, "the needles are empty => this criterion spins on nothing")
        hits = [needle for needle in needles if needle in text]
        self.assertEqual(hits, [], "an absolute path of the build machine showed up in the skill: %r" % hits)


class TheAgentFrontEndTravelsWithThePackageTest(unittest.TestCase):
    """mcp 那一层（包装程序 + 两个 shim）随包走：staged 副本**逐字节**、包内清单、部署白名单。

    它**不是**第三方文件：Qt 的部署白名单一个字都不动，走的是同一张随包文本表。
    """

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)

    def test_every_one_of_them_is_staged_byte_for_byte(self):
        self.assertTrue(common.MCP_FILES, "that table names no mcp file")
        for name in common.MCP_FILES:
            rel = "%s/%s" % (common.MCP_DIR, name)
            entry = common.text_file_entry(rel)
            self.assertIsNotNone(entry, "that table has no %s: the agent front end has to travel with the package" % rel)
            self.assertEqual(entry["origin"], "repo:" + rel,
                             "it has to be the copy moved byte for byte (those bytes are what makes it run): %r"
                             % entry["origin"])
            staged = os.path.join(self.stage, rel.replace("/", os.sep))
            self.assertTrue(os.path.isfile(staged), "the package has no %s" % rel)
            self.assertEqual(common.sha256_file(staged),
                             common.sha256_file(os.path.join(ROOT, rel.replace("/", os.sep))),
                             "the copy of %s in the package is not the same bytes as the one in the repository" % rel)

    def test_every_one_of_them_is_in_the_manifest(self):
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        listed = {item["path"]: item for item in manifest["files"]}
        for name in common.MCP_FILES:
            rel = "%s/%s" % (common.MCP_DIR, name)
            self.assertIn(rel, listed,
                          "the manifest has no %s (a file that does not get into the package is a file nobody can account for)" % rel)
            self.assertEqual(listed[rel]["sha256"],
                             common.sha256_file(os.path.join(self.stage, rel.replace("/", os.sep))),
                             "the sha in the manifest does not match the bytes on disk")

    def test_nothing_else_sits_in_that_directory(self):
        rc, lines = check_portable.check_text_files(self.stage)
        self.assertEqual(rc, 0, chr(10).join(lines))
        inside = sorted(rel for rel in common.walk_files(self.stage)
                        if common.text_file_top(rel) == common.MCP_DIR)
        listed = sorted(entry["path"] for entry in common.PACKAGE_TEXT_FILES
                        if common.text_file_top(entry["path"]) == common.MCP_DIR)
        self.assertEqual(inside, listed,
                         "the package and the whitelist disagree about what sits in %s/" % common.MCP_DIR)


class TheSkillMatchesTheExitTest(unittest.TestCase):
    """包里那份 SKILL == **包里那个窗口程序**的出口（逐字节 + 指针双向），指针指着包里那份文档。"""

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)
        cls.payload, cls.more = check_portable.packaged_api_exit(cls.stage)

    def test_the_packaged_binary_answers_the_exit(self):
        self.assertIsNotNone(self.payload, chr(10).join(self.more))
        self.assertTrue(self.payload.get("operators"), "that export point reports no operator at all")

    def test_the_skill_in_the_package_points_into_the_document_that_is_there(self):
        rc, lines = check_portable.check_skill_doc(self.stage, payload=self.payload)
        self.assertEqual(rc, 0, chr(10).join(lines))

    def test_the_skill_in_the_package_is_that_answer_rendered(self):
        text = read_skill(self.stage)
        self.assertEqual(text, skill_doc.skill_doc_text(self.payload, api_doc.api_doc_text(self.payload)),
                         "the skill in the package is not the one that export point rendered (the pointers are counted "
                         "against the document that sits beside it)")

    def test_every_operator_pointer_carries_the_summary_the_packaged_document_shows(self):
        """一句话摘要 包里那份 SKILL 给算子那一节的摘要 == 包里那份文档自己显示的那一句（逐字）。

        解析的是**包里那份文档的字节**（api_doc.py 的解析），所以这一条判的是真正发出去的那一对
        文件，而不是仓库里渲染出来的那一份。

        这一节现在**按组**读：`### dump_bones` 这个名字会话命令那一组也用（会话命令那一族
        也各占一行），只按标题字符串分辨的话，命令那一行会被当成算子那一节。
        """
        doc = read_doc(self.stage)
        shown = api_doc.api_doc_sections(doc)
        wanted = {str(entry.get("name", "")) for entry in api_doc.visible_operators(self.payload)}
        self.assertTrue(wanted, "the packaged window program reports no visible operator: this criterion would spin on nothing")
        pointers = skill_doc.skill_pointers(read_skill(self.stage))
        self.assertEqual([heading for heading, _start, _end, _summary in pointers],
                         [heading for heading, _start, _end in skill_doc.doc_sections(doc)],
                         "the pointers and the sections of the packaged document are not the same list (or order)")
        checked = []
        for (heading, _start, _end, summary), group in zip(pointers, skill_doc.doc_section_groups(doc)):
            if group != api_doc.API_DOC_OPERATORS_HEADING:
                continue
            if not heading.startswith(api_doc.API_DOC_SECTION_PREFIX):
                continue
            name = heading[len(api_doc.API_DOC_SECTION_PREFIX):]
            if name not in wanted:
                continue
            self.assertIn(name, shown, "the packaged document has no section for the operator %s" % name)
            self.assertEqual(summary, shown[name]["summary"],
                             "the packaged skill says %s is %r and the packaged document itself shows %r"
                             % (heading, summary, shown[name]["summary"]))
            checked.append(name)
        self.assertEqual(sorted(checked), sorted(wanted),
                         "this criterion has to check one summary per visible operator (checked %r)" % sorted(checked))

    def test_every_pointer_lands_on_a_heading_of_the_packaged_document(self):
        doc = read_doc(self.stage)
        lines = doc.splitlines()
        pointers = skill_doc.skill_pointers(read_skill(self.stage))
        sections = skill_doc.doc_sections(doc)
        self.assertGreaterEqual(len(pointers), 8,
                                "only %d pointers were read: this criterion is scanning an empty thing" % len(pointers))
        self.assertEqual([heading for heading, _start, _end, _summary in pointers],
                         [heading for heading, _start, _end in sections],
                         "the skill names another set of sections (or another order) than the packaged document has")
        for heading, start, _end, _summary in pointers:
            landed = lines[start - 1] if 1 <= start <= len(lines) else "(past the end of the document)"
            self.assertEqual(landed, heading,
                             "the first line of the range the skill gives for %r is not that section's heading: %r"
                             % (heading, landed))


class TheControlPortDocumentIsInThePackageTest(unittest.TestCase):
    """控制端口那一份文档进包（与另两份同层）、进包内清单、进部署白名单的双向核对；行尾落在暂存根那条规则上。"""

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)

    def test_the_text_files_and_the_required_ones_agree_with_what_is_on_disk(self):
        rc, lines = check_portable.check_text_files(self.stage)
        self.assertEqual(rc, 0, chr(10).join(lines))
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        rc, lines = check_portable.check_required(self.stage, manifest)
        self.assertEqual(rc, 0, chr(10).join(lines))

    def test_the_document_is_listed_with_its_component_and_its_reason(self):
        rel = control_port_doc.CONTROL_PORT_DOC_PATH
        entry = common.text_file_entry(rel)
        self.assertIsNotNone(entry, "that table has no %s: without it the control port has no document a client author can read"
                             % rel)
        self.assertEqual(entry["origin"], "generated:" + control_port_doc.GENERATED_CONTROL_PORT_DOC,
                         "it has to be the rendered copy (that document is a product of the export, not prose kept in the tree): %r"
                         % entry["origin"])
        self.assertEqual(entry["component"], "docs",
                         "it belongs to the docs component (it sits next to the other two documents)")
        self.assertTrue(str(entry.get("why") or "").strip(), "that entry carries no reason")
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        listed = next((item for item in manifest["files"] if item["path"] == rel), None)
        self.assertIsNotNone(listed, "the manifest has no %s (a file that does not get into the package is a file nobody can account for)" % rel)
        self.assertEqual(listed["sha256"], common.sha256_file(control_port_path(self.stage)),
                         "the sha in the manifest does not match the bytes on disk")
        self.assertEqual(listed["size"], os.path.getsize(control_port_path(self.stage)))
        self.assertEqual(listed["component"], "docs")
        texts = {item["path"]: item for item in manifest.get("text_files") or []}
        self.assertIn(rel, texts,
                      "it is not in the text_files section of the manifest (the whitelist and the manifest have to move together)")
        self.assertTrue(str(texts[rel].get("why") or "").strip(), "that entry in the manifest carries no reason")

    def test_it_sits_next_to_the_other_two_documents(self):
        for rel in (common.api_doc.API_DOC_PATH, skill_doc.SKILL_DOC_PATH,
                    control_port_doc.CONTROL_PORT_DOC_PATH):
            path = os.path.join(self.stage, rel.replace("/", os.sep))
            self.assertTrue(os.path.isfile(path), "the package has no %s" % rel)
            self.assertEqual(os.path.dirname(path),
                             os.path.join(self.stage, control_port_doc.CONTROL_PORT_DOC_DIR),
                             "%s is not in the same directory as the other two documents" % rel)

    def test_its_line_endings_are_under_the_rule_of_the_staging_root(self):
        rel = control_port_doc.CONTROL_PORT_DOC_PATH
        attrs, problem = check_attr(self.stage, rel)
        self.assertIsNotNone(attrs, "git check-attr cannot say anything: %s" % problem)
        self.assertIn(attrs["text"], VALID_TEXT,
                      "the line-ending rule of %s is not certain (text=%s): without a rule it varies with core.autocrlf"
                      % (rel, attrs["text"]))
        if attrs["text"] == "set":
            self.assertIn(attrs["eol"], VALID_EOL,
                          "%s has text but no eol (text=%s eol=%s): that is still platform dependent"
                          % (rel, attrs["text"], attrs["eol"]))
        with open(control_port_path(self.stage), "rb") as handle:
            raw = handle.read()
        self.assertNotIn(b"\r", raw,
                         "the text recorded in the manifest has CRs: its bytes must not vary with the platform")

    def test_the_document_carries_no_timestamp_and_no_machine_path(self):
        text = read_control_port(self.stage)
        dates = re.findall(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|\b[0-9]{2}:[0-9]{2}:[0-9]{2}\b", text)
        self.assertEqual(dates, [], "the document carries a date / a time (no generation time is allowed): %r" % dates)
        needles = common.machine_path_needles()
        self.assertTrue(needles, "the needles are empty => this criterion spins on nothing")
        hits = [needle for needle in needles if needle in text]
        self.assertEqual(hits, [], "an absolute path of the build machine showed up in the document: %r" % hits)


class TheControlPortDocumentMatchesTheExitTest(unittest.TestCase):
    """包里那份控制端口文档 == **包里那个窗口程序**的 --api-json（逐字节 + 集合双向）。"""

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)
        cls.payload, cls.more = check_portable.packaged_api_exit(cls.stage)

    def test_the_packaged_binary_answers_the_exit(self):
        self.assertIsNotNone(self.payload, chr(10).join(self.more))
        self.assertTrue(control_port_doc.control_port_ops(self.payload),
                        "that export point reports no request at all")

    def test_the_document_in_the_package_is_that_answer_rendered(self):
        rc, lines = check_portable.check_control_port_doc(self.stage, payload=self.payload)
        self.assertEqual(rc, 0, chr(10).join(lines))
        self.assertEqual(read_control_port(self.stage),
                         control_port_doc.control_port_doc_text(self.payload),
                         "the document in the package is not the one that export point rendered")

    def test_the_document_has_exactly_one_section_per_request_the_export_reports(self):
        sections = control_port_doc.op_sections(read_control_port(self.stage))
        self.assertIsNotNone(sections, "the document in the package has no %r section"
                             % control_port_doc.DOC_SECTIONS[3])
        wanted = sorted(str(row.get("op", "")) for row in control_port_doc.control_port_ops(self.payload))
        found = sorted(section["op"] for section in sections)
        problems = []
        for name in sorted(set(wanted) - set(found)):
            problems.append("the document in the package has no section for the request %s (the exit point declares it)" % name)
        for name in sorted(set(found) - set(wanted)):
            problems.append("the document in the package has a section for %s while the exit point does not declare it" % name)
        self.assertEqual(problems, [], chr(10).join(problems))
        self.assertGreaterEqual(len(sections), 3,
                                "the document has only %d request sections: this criterion is scanning an empty thing" % len(sections))

    def test_every_field_table_matches_the_export_both_ways(self):
        text = read_control_port(self.stage)
        block = control_port_doc.control_port_block(self.payload)
        self.assertTrue(control_port_doc.FIELD_TABLE_KEYS, "the export shape names no field table")
        for key in control_port_doc.FIELD_TABLE_KEYS:
            wanted = sorted(str(field.get("name", "")) for field in (block.get(key) or []) if isinstance(field, dict))
            self.assertTrue(wanted, "the exit point reports no %s at all: %s" % (key, wanted))
            found = control_port_doc.field_table(text, key)
            self.assertIsNotNone(found, "the document in the package has no %r section" % (control_port_doc.SECTION_PREFIX + key))
            self.assertEqual(sorted(found), wanted,
                             "the %s table of the document in the package and the exit point do not hold the same names" % key)

    def test_a_cr_in_the_packaged_document_is_red_and_names_it(self):
        """含 CR 即红：渲染出来的那一份恒 LF，所以带 CR 的字节既不是同一串字节、也不许进包。"""
        rel = control_port_doc.CONTROL_PORT_DOC_PATH
        tmp, copy = copy_stage(self.stage)
        try:
            write_control_port(copy, read_control_port(self.stage).replace(chr(10), chr(13) + chr(10)))
            refresh_manifest(copy, rel)
            rc, lines = check_portable.check_control_port_doc(copy, payload=self.payload)
            blob = chr(10).join(lines)
            self.assertEqual(rc, 2, "a CR in the packaged document has to be red:\n%s" % blob)
            self.assertIn(rel, blob, "the red line has to name %s: %s" % (rel, blob))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines = check_portable.check_control_port_doc(self.stage, payload=self.payload)
        self.assertEqual(rc, 0, "the untouched package tree has to turn green:\n%s" % chr(10).join(lines))


def refresh_manifest(tree, rel):
    """改了包里某个文件的字节之后，把清单里那一项的大小与 sha 跟上。

    不跟上的话判据先卡在「sha 对不上」——那是**另一条**判据，于是这条反证红得不是地方
    （tests/test_06_portable_package.py 的反证②写的是同一件事）。
    """
    path = os.path.join(tree, rel.replace("/", os.sep))
    manifest_file = os.path.join(tree, common.MANIFEST_NAME)
    manifest = common.read_json(manifest_file)
    for entry in manifest["files"]:
        if entry["path"] == rel:
            entry["size"] = os.path.getsize(path)
            entry["sha256"] = common.sha256_file(path)
    common.write_json(manifest_file, manifest)


class TheCounterProofSetTest(unittest.TestCase):
    """反证：包里那份文档与那份清单，各有一个方向真的坏掉。"""

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)
        cls.payload, _more = check_portable.packaged_api_exit(cls.stage)

    def assert_red_then_green(self, mutate, needle, check):
        tmp, copy = copy_stage(self.stage)
        try:
            mutate(copy)
            rc, lines = check(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "the counter-evidence has to be red: %s\n%s" % (needle, blob))
            self.assertIn(needle, blob, "the red line has to name %r:\n%s" % (needle, blob))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        tmp, copy = copy_stage(self.stage)
        try:
            rc, lines = check(copy)
            self.assertEqual(rc, 0, "the unmodified copy has to turn green:\n%s" % "\n".join(lines))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_proof_a_deleting_one_operator_section_turns_the_judgement_red(self):
        """往注册表里加一个假算子、文档没跟着长的等价形态：文档里少一节 ⇒ 红，并点名是哪一个算子。"""

        def delete_section(copy):
            text = read_doc(copy)
            start = text.index(api_doc.API_DOC_SECTION_PREFIX + "bake")
            end = text.index(api_doc.API_DOC_SECTION_PREFIX, start + 10)
            write_doc(copy, text[:start] + text[end:])
            refresh_manifest(copy, common.api_doc.API_DOC_PATH)

        self.assert_red_then_green(delete_section, "bake",
                                   lambda tree: check_portable.check_api_doc(tree))

    def test_proof_b_a_stale_parameter_flag_turns_the_judgement_red(self):
        def flip_flag(copy):
            text = read_doc(copy)
            write_doc(copy, text.replace("| --model | yes | text |", "| --model | no | text |", 1))
            refresh_manifest(copy, common.api_doc.API_DOC_PATH)

        self.assert_red_then_green(flip_flag, "model",
                                   lambda tree: check_portable.check_api_doc(tree))

    def test_proof_n_the_values_column_deleted_from_the_document_turns_the_judgement_red(self):
        """反证：把包里那份文档的**取值那一栏**整栏删掉 ⇒ 红并点名那是哪个算子哪个参数。

        注入落在**包里那一份**上：表头与分隔行跟着少一格、每一条参数行少掉第四格 —— 读的人手里那
        一份于是又答不出"这个参数收什么"（那正是这一票补上的那一栏）。
        """

        def drop_the_values_column(copy):
            kept = []
            for line in read_doc(copy).splitlines():
                stripped = line.strip()
                if stripped == api_doc.API_DOC_PARAM_HEADER:
                    kept.append("| parameter | required | type | help |")
                    continue
                if stripped == api_doc.API_DOC_PARAM_RULE:
                    kept.append("|---|---|---|---|")
                    continue
                if stripped.startswith("| --"):
                    cells = api_doc._split_row(stripped)
                    kept.append("| " + " | ".join(cells[:3] + cells[4:]) + " |")
                    continue
                kept.append(line)
            write_doc(copy, chr(10).join(kept) + chr(10))
            refresh_manifest(copy, common.api_doc.API_DOC_PATH)

        victim = next(("%s --%s" % (entry["name"], param["name"])
                       for entry in api_doc.visible_operators(self.payload)
                       for param in entry.get("params") or []
                       if api_doc.declared_values(param)), None)
        self.assertIsNotNone(victim, "that exit declares no closed set at all: this arm judges nothing")
        self.assert_red_then_green(drop_the_values_column, victim,
                                   lambda tree: check_portable.check_api_doc(tree))

    def test_proof_f_the_deleted_section_coming_back_turns_the_judgement_red(self):
        """票 08 删掉的那一组塞回包里那份文档 ⇒ 红，并点名那一组（消极判词也有反证）。"""

        def put_the_group_back(copy):
            text = read_doc(copy)
            at = text.index(api_doc.API_DOC_OPERATORS_HEADING)
            write_doc(copy, text[:at] + api_doc.DELETED_DOC_GROUP + chr(10) + chr(10)
                      + api_doc.API_DOC_SECTION_PREFIX + "state" + chr(10) + chr(10)
                      + "the session state as data" + chr(10) + chr(10) + text[at:])
            refresh_manifest(copy, common.api_doc.API_DOC_PATH)

        self.assert_red_then_green(put_the_group_back, api_doc.DELETED_DOC_GROUP,
                                   lambda tree: check_portable.check_api_doc(tree))

    def test_proof_c_an_unlisted_file_in_docs_turns_the_whitelist_red(self):
        def drop_in(tree):
            stray = os.path.join(tree, common.api_doc.API_DOC_DIR, "STRay.md")
            with io.open(stray, "w", encoding="utf-8", newline="\n") as handle:
                handle.write("stray\n")

        self.assert_red_then_green(drop_in, "docs/STRay.md",
                                   lambda tree: check_portable.check_text_files(tree))

    def test_proof_e_the_catalog_missing_from_the_package_turns_the_whitelist_red(self):
        """反证：包里少了那份目录（窗口会回落成 key）⇒ 白名单那条判据红并点名它。"""
        self.assert_red_then_green(
            lambda tree: os.remove(os.path.join(tree, common.I18N_CATALOG_REL.replace("/", os.sep))),
            common.I18N_CATALOG_REL,
            lambda tree: check_portable.check_text_files(tree))
    def test_proof_d_the_document_missing_turns_the_required_items_red(self):
        self.assert_red_then_green(
            lambda tree: os.remove(os.path.join(tree, common.api_doc.API_DOC_PATH.replace("/", os.sep))),
            common.api_doc.API_DOC_PATH,
            lambda tree: check_portable.check_text_files(tree))

    def test_proof_f_shifting_a_line_in_the_packaged_document_turns_the_pointer_criterion_red(self):
        """验收清单上那条反证，落在**包里**那一份上 文档多一行 ⇒ 区间整体偏移 ⇒ 红并点名那条指针。"""

        def shift(copy):
            lines = read_doc(copy).splitlines()
            write_doc(copy, chr(10).join(lines[:1]
                                         + ["a line that was not there when the skill was rendered"]
                                         + lines[1:]) + chr(10))

        self.assert_red_then_green(shift, api_doc.API_DOC_PATH,
                                   lambda tree: check_portable.check_skill_doc(tree))

    def test_proof_i_a_changed_summary_in_the_packaged_skill_turns_it_red(self):
        """反证 把包里那份 SKILL 里某一节的摘要改掉 ⇒ 那份 SKILL 的判据红，并点名那一节。

        改的是**包里**那一份（一份副本）：区间与名字都没动，动的只有那一句话 —— 摘要那一格必须来自
        文档本身，手写的句子不许通过。
        """
        victim = api_doc.API_DOC_SECTION_PREFIX + "bake"

        def change_one_summary(copy):
            text = read_skill(copy)
            found = [item for item in skill_doc.skill_pointers(text) if item[0] == victim]
            self.assertEqual(len(found), 1, "the packaged skill has no single pointer for %r: %r" % (victim, found))
            _heading, start, end, summary = found[0]
            old_line = (skill_doc.SKILL_POINTER_PREFIX + victim + skill_doc.SKILL_POINTER_MIDDLE
                        + "%d-%d" % (start, end) + skill_doc.SKILL_POINTER_SUMMARY_SEP + summary)
            new_line = (skill_doc.SKILL_POINTER_PREFIX + victim + skill_doc.SKILL_POINTER_MIDDLE
                        + "%d-%d" % (start, end) + skill_doc.SKILL_POINTER_SUMMARY_SEP
                        + "a sentence the document does not show")
            self.assertIn(old_line, text, "that pointer line is not where this counter-proof thinks it is")
            write_skill(copy, text.replace(old_line, new_line))

        self.assert_red_then_green(change_one_summary,
                                   "skill-summary-drift: the skill says the section %r" % victim,
                                   lambda tree: check_portable.check_skill_doc(tree))

    def test_proof_g_the_skill_missing_turns_the_whitelist_red(self):
        self.assert_red_then_green(lambda tree: os.remove(skill_path(tree)), skill_doc.SKILL_DOC_PATH,
                                   lambda tree: check_portable.check_text_files(tree))

    def test_proof_h_a_stray_file_under_mcp_turns_the_whitelist_red(self):
        def drop_in(tree):
            stray = os.path.join(tree, common.MCP_DIR, "STRay.py")
            with io.open(stray, "w", encoding="utf-8", newline="\n") as handle:
                handle.write("stray\n")

        self.assert_red_then_green(drop_in, "%s/STRay.py" % common.MCP_DIR,
                                   lambda tree: check_portable.check_text_files(tree))

    def test_proof_j_the_whitelist_line_removed_turns_the_two_way_check_red(self):
        """拿掉随包文本表里那一行 ⇒ 包里有而白名单里没有 ⇒ 红并**点名**那份文档；复原后转绿。

        这一条改的是白名单（不是那棵树）：包里的字节没动，动的是"它还算不算随包文本"。
        """
        rel = control_port_doc.CONTROL_PORT_DOC_PATH
        saved = common.PACKAGE_TEXT_FILES
        kept = tuple(entry for entry in saved if entry["path"] != rel)
        self.assertEqual(len(kept), len(saved) - 1,
                         "that table has no %s to take out (this counter-proof would spin on nothing)" % rel)
        try:
            common.PACKAGE_TEXT_FILES = kept
            rc, lines = check_portable.check_text_files(self.stage)
            blob = chr(10).join(lines)
            self.assertEqual(rc, 2, "dropping that line has to be red (the package still holds the document):\n%s" % blob)
            self.assertIn(rel, blob, "the red line has to name %s:\n%s" % (rel, blob))
            self.assertIn("the package has %s and the deployment whitelist does not list it" % rel, blob,
                          "the red line has to say which way is broken:\n%s" % blob)
        finally:
            common.PACKAGE_TEXT_FILES = saved
        rc, lines = check_portable.check_text_files(self.stage)
        self.assertEqual(rc, 0, "after restoring that line the two-way check has to turn green:\n%s" % chr(10).join(lines))

    def test_proof_k_the_control_port_document_missing_turns_the_whitelist_red(self):
        """删掉包里那份文档 ⇒ 白名单有而包里没有 ⇒ 红并点名它；复原后（那份副本等价于复原）转绿。"""
        self.assert_red_then_green(lambda tree: os.remove(control_port_path(tree)),
                                   control_port_doc.CONTROL_PORT_DOC_PATH,
                                   lambda tree: check_portable.check_text_files(tree))

    def test_proof_l_the_control_port_document_missing_turns_the_required_items_red(self):
        tmp, copy = copy_stage(self.stage)
        try:
            os.remove(control_port_path(copy))
            manifest = common.read_json(os.path.join(copy, common.MANIFEST_NAME))
            rc, lines = check_portable.check_required(copy, manifest)
            blob = chr(10).join(lines)
            self.assertEqual(rc, 2, "the required items have to be red once that document is gone:\n%s" % blob)
            self.assertIn(control_port_doc.CONTROL_PORT_DOC_PATH, blob,
                          "the red line has to name %s:\n%s" % (control_port_doc.CONTROL_PORT_DOC_PATH, blob))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_proof_m_the_control_port_document_missing_turns_its_own_criterion_red(self):
        self.assert_red_then_green(lambda tree: os.remove(control_port_path(tree)),
                                   control_port_doc.CONTROL_PORT_DOC_PATH,
                                   lambda tree: check_portable.check_control_port_doc(tree))


