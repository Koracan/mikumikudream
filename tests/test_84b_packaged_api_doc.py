#!/usr/bin/env python3
"""包内那三份文档只用三件事实判：这一趟打包把它渲染出来了、它进了包内清单、清单里那个 sha256 就是盘上那份字节。

原来这里还判：版本字面量恰好出现一次、没有日期与机器路径、每份文档各一条行尾规则、每份文档
各一节、参数表逐格双向对账、技能里每个指针落在标题上、每份文档各写一遍"它在清单里"。
删的原因是那些判的都是"这份副本怎么写"：多一段、换个说法、章节换个次序都是合法的改动，而它们全会红。
同样的对账在打包器自己的判定里（tools/check_portable.py 的 check_tree 走 check_api_doc /
check_skill_doc / check_control_port_doc / check_text_files / check_required）：不合格的包根本打不出来，
测试不再抄第二遍。重新立的条件：打包器不再做那几条对账，或者这些字节开始从打包器之外的地方进包。
"""
import io
import os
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

import check_portable          # noqa: E402
import control_port_doc      # noqa: E402
import portable_common as common   # noqa: E402
import portable_support as support  # noqa: E402
import skill_doc     # noqa: E402

VALID_TEXT = ("set", "unset")
VALID_EOL = ("lf", "crlf")

#: 打包那一趟从窗口程序的 --api-json 渲染出来的那三份文档。整份"它们在包里"的事实只判这一处。
DOCUMENTS = (
    common.api_doc.API_DOC_PATH,
    skill_doc.SKILL_DOC_PATH,
    control_port_doc.CONTROL_PORT_DOC_PATH,
)


def package_parts(testcase):
    return support.package_once(testcase)


def copy_stage(stage):
    tmp = tempfile.mkdtemp(prefix="t84b-tmp-")
    parent = os.path.join(tmp, "stage")
    os.makedirs(parent)
    copy = os.path.join(parent, os.path.basename(stage))
    shutil.copytree(stage, copy)
    return tmp, copy


def staged(tree, rel):
    return os.path.join(tree, rel.replace("/", os.sep))


def read_text(path):
    with io.open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def manifest_of(tree):
    return common.read_json(os.path.join(tree, common.MANIFEST_NAME))


def rendered(payload):
    """那一趟打包渲染出来的三份文档：出口 -> 字节（技能那一份指着文档里的行号，所以后渲染）。"""
    doc = common.api_doc.api_doc_text(payload)
    return {
        common.api_doc.API_DOC_PATH: doc,
        skill_doc.SKILL_DOC_PATH: skill_doc.skill_doc_text(payload, doc),
        control_port_doc.CONTROL_PORT_DOC_PATH: control_port_doc.control_port_doc_text(payload),
    }


def written_problems(tree, payload):
    """一、这条命令吐出了它们：在、非空、逐字节就是那个出口渲染的那一份。"""
    if payload is None:
        return ["[FAIL] emitted: the packaged binary answered no machine-readable exit, so no document"
                " could be rendered from it"]
    wanted = rendered(payload)
    problems = []
    for rel in DOCUMENTS:
        path = staged(tree, rel)
        if not os.path.isfile(path):
            problems.append("[FAIL] emitted: this packing run left no %s in the package" % rel)
            continue
        text = read_text(path)
        if not text.strip():
            problems.append("[FAIL] emitted: %s is empty" % rel)
            continue
        if text != wanted[rel]:
            at = next((index for index, (got, want) in enumerate(zip(text, wanted[rel])) if got != want),
                      min(len(text), len(wanted[rel])))
            problems.append("[FAIL] emitted: %s is not the one that exit rendered (%d characters on disk,"
                            " %d rendered, first difference at character %d)"
                            % (rel, len(text), len(wanted[rel]), at + 1))
    return problems


def listing_problems(tree):
    """二、它们进了包内清单的两处：files（逐条记账）与 text_files（随包文本那一节）。"""
    manifest = manifest_of(tree)
    listed = {str(item.get("path", "")) for item in manifest.get("files") or []}
    texts = {str(item.get("path", "")) for item in manifest.get("text_files") or []}
    problems = []
    for rel in DOCUMENTS:
        if rel not in listed:
            problems.append("[FAIL] listed: the manifest in the package has no %s, so nothing accounts"
                            " for those bytes" % rel)
        if rel not in texts:
            problems.append("[FAIL] listed: %s is not in the text_files section of the manifest" % rel)
    return problems


def digest_problems(tree):
    """三、它的 sha256 被记账：清单里那个摘要与盘上那份字节一致。"""
    manifest = manifest_of(tree)
    recorded = {str(item.get("path", "")): str(item.get("sha256", ""))
                for item in manifest.get("files") or []}
    problems = []
    for rel in DOCUMENTS:
        path = staged(tree, rel)
        if not os.path.isfile(path):
            problems.append("[FAIL] digest: %s is not on disk, so the digest the manifest records cannot"
                            " be checked" % rel)
            continue
        on_disk = common.sha256_file(path)
        if rel not in recorded:
            problems.append("[FAIL] digest: the manifest records no sha256 for %s (the bytes on disk are %s)"
                            % (rel, on_disk))
        elif recorded[rel] != on_disk:
            problems.append("[FAIL] digest: %s: the manifest records %s and the bytes on disk are %s"
                            % (rel, recorded[rel], on_disk))
    return problems


def check_attr(root, rel):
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

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)

    def test_the_catalog_is_staged_byte_for_byte(self):
        entry = common.text_file_entry(common.I18N_CATALOG_REL)
        self.assertIsNotNone(entry, "that table has no %s: if it does not travel with the package every menu entry of the window turns into its key"
                         % common.I18N_CATALOG_REL)
        self.assertEqual(entry["origin"], "repo:" + common.I18N_CATALOG_REL,
                         "it has to be the copy **moved byte for byte** (it ships with the package as it is, it is not rendered): %r" % entry["origin"])
        staged_catalog = staged(self.stage, common.I18N_CATALOG_REL)
        self.assertTrue(os.path.isfile(staged_catalog), "the package has no %s" % common.I18N_CATALOG_REL)
        source = os.path.join(ROOT, common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertEqual(common.sha256_file(staged_catalog), common.sha256_file(source),
                         "the copy in the package is not the same bytes as the copy in the repository")

    def test_the_packaged_binary_can_actually_find_it(self):
        expected = os.path.join(os.path.dirname(os.path.join(self.stage, common.GUI_PACKAGE_NAME)),
                                common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertTrue(os.path.isfile(expected),
                        "tr() looks for it at <exe dir>/%s and it is not there: %s" % (common.I18N_CATALOG_REL, expected))

    def test_it_is_in_the_manifest_with_its_reason(self):
        manifest = manifest_of(self.stage)
        entry = next((item for item in manifest["files"]
                     if item["path"] == common.I18N_CATALOG_REL), None)
        self.assertIsNotNone(entry, "the manifest inside the package has no %s" % common.I18N_CATALOG_REL)
        self.assertEqual(entry["sha256"], common.sha256_file(staged(self.stage, common.I18N_CATALOG_REL)),
                         "the sha in the manifest does not match the bytes on disk")
        listed = {item["path"]: item for item in manifest.get("text_files") or []}
        self.assertIn(common.I18N_CATALOG_REL, listed, "it is not in the text_files section of the manifest")
        self.assertTrue(str(listed[common.I18N_CATALOG_REL].get("why") or "").strip(),
                        "that entry in the manifest carries no reason")

    def test_both_copies_have_a_deterministic_line_ending_rule(self):
        for root, rel in ((ROOT, common.I18N_CATALOG_REL),
                          (self.stage, common.I18N_CATALOG_REL)):
            attrs, problem = check_attr(root, rel)
            self.assertIsNotNone(attrs, "git check-attr cannot say anything about %s: %s" % (rel, problem))
            self.assertIn(attrs["text"], VALID_TEXT,
                          "the line-ending rule of %s is not certain (text=%s)" % (rel, attrs["text"]))
            if attrs["text"] == "set":
                self.assertIn(attrs["eol"], VALID_EOL,
                              "%s has text but no eol: it is still platform dependent" % rel)
        with open(staged(self.stage, common.I18N_CATALOG_REL), "rb") as handle:
            raw = handle.read()
        self.assertNotIn(b"\r", raw, "the copy in the package has CRs: its bytes must not vary with the platform")


class TheShippedDocumentsTest(unittest.TestCase):
    """那三份文档的三件事实，各一条判据：被这一趟写出来、进了清单、摘要与盘上字节一致。"""

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)
        cls.payload, cls.more = check_portable.packaged_api_exit(cls.stage)

    def test_the_packaged_binary_answers_the_exit(self):
        self.assertIsNotNone(self.payload, "\n".join(self.more))
        self.assertTrue(self.payload.get("operators"), "that export point reports no operator at all")

    def test_each_document_is_the_one_this_packing_run_rendered(self):
        problems = written_problems(self.stage, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))
        for rel in DOCUMENTS:
            self.assertTrue(os.path.isfile(staged(self.stage, rel)),
                            "the packing run left no %s in the package" % rel)

    def test_each_document_is_listed_in_the_package_manifest(self):
        problems = listing_problems(self.stage)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_each_document_s_digest_is_the_bytes_on_disk(self):
        problems = digest_problems(self.stage)
        self.assertEqual(problems, [], "\n".join(problems))
        manifest = manifest_of(self.stage)
        recorded = {item["path"] for item in manifest["files"]}
        for rel in DOCUMENTS:
            self.assertIn(rel, recorded, "the manifest records no digest for %s" % rel)

    def test_the_shipped_text_and_the_deployment_whitelist_agree(self):
        rc, lines = check_portable.check_text_files(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        rc, lines = check_portable.check_required(self.stage, manifest_of(self.stage))
        self.assertEqual(rc, 0, "\n".join(lines))


class TheShippedDocumentsCounterProofTest(unittest.TestCase):
    """三件事实各一条坏法，每条只落在自己那份副本上；故障之后原包装那一趟仍须是绿的。"""

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)
        cls.payload, cls.more = check_portable.packaged_api_exit(cls.stage)

    def on_a_copy(self, mutate, judge, needle, label):
        tmp, copy = copy_stage(self.stage)
        try:
            mutate(copy)
            problems = judge(copy)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        blob = "\n".join(problems)
        self.assertTrue(problems, "the counter-evidence has to be red: %s\n%s" % (label, blob or "(no problem at all)"))
        self.assertIn(label, blob, "the red line has to say what it judged: %s" % blob)
        self.assertIn(needle, blob, "the red line has to name %r:\n%s" % (needle, blob))
        self.assertEqual(judge(self.stage), [],
                         "the untouched package tree has to turn green:\n%s" % "\n".join(judge(self.stage)))

    def test_a_document_the_packing_run_did_not_write_turns_the_first_criterion_red(self):
        victim = skill_doc.SKILL_DOC_PATH

        def not_written(tree):
            os.remove(staged(tree, victim))

        self.on_a_copy(not_written, lambda tree: written_problems(tree, self.payload), victim, "emitted")

    def test_a_manifest_line_removed_turns_the_listing_criterion_red(self):
        victim = common.api_doc.API_DOC_PATH

        def drop_the_line(tree):
            path = os.path.join(tree, common.MANIFEST_NAME)
            manifest = common.read_json(path)
            manifest["files"] = [item for item in manifest["files"] if item["path"] != victim]
            manifest["text_files"] = [item for item in manifest.get("text_files") or []
                                      if item.get("path") != victim]
            common.write_json(path, manifest)

        self.on_a_copy(drop_the_line, listing_problems, victim, "listed")

    def test_one_flipped_byte_on_disk_turns_the_digest_criterion_red(self):
        victim = control_port_doc.CONTROL_PORT_DOC_PATH

        def flip_one_byte(tree):
            path = staged(tree, victim)
            text = read_text(path)
            self.assertTrue(text.strip(), "the packaged %s is empty: this counter-proof would spin" % victim)
            write_text(path, text[:-1] + ("x" if text[-1] != "x" else "y"))

        self.on_a_copy(flip_one_byte, digest_problems, victim, "digest")

    def test_a_stray_file_under_docs_turns_the_whitelist_red(self):
        def drop_in(tree):
            stray = os.path.join(tree, common.api_doc.API_DOC_DIR, "STRay.md")
            with io.open(stray, "w", encoding="utf-8", newline="\n") as handle:
                handle.write("stray\n")

        tmp, copy = copy_stage(self.stage)
        try:
            drop_in(copy)
            rc, lines = check_portable.check_text_files(copy)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        blob = "\n".join(lines)
        self.assertEqual(rc, 2, "a file nobody listed in the deployment whitelist is in the package:\n%s" % blob)
        self.assertIn("%s/STRay.md" % common.api_doc.API_DOC_DIR, blob,
                      "the red line has to name the stray file:\n%s" % blob)
        rc, lines = check_portable.check_text_files(self.stage)
        self.assertEqual(rc, 0, "the untouched package tree has to turn green:\n%s" % "\n".join(lines))

    def test_a_text_the_whitelist_lists_and_the_package_lost_turns_it_red(self):
        tmp, copy = copy_stage(self.stage)
        try:
            os.remove(staged(copy, common.api_doc.API_DOC_PATH))
            rc, lines = check_portable.check_text_files(copy)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        blob = "\n".join(lines)
        self.assertEqual(rc, 2, "a text file the deployment whitelist lists is gone:\n%s" % blob)
        self.assertIn(common.api_doc.API_DOC_PATH, blob, "the red line has to name it:\n%s" % blob)


class EveryLanguageIsRenderedExplicitlyTest(unittest.TestCase):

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


class TheAgentFrontEndTravelsWithThePackageTest(unittest.TestCase):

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
            self.assertTrue(os.path.isfile(staged(self.stage, rel)), "the package has no %s" % rel)
            self.assertEqual(common.sha256_file(staged(self.stage, rel)),
                             common.sha256_file(os.path.join(ROOT, rel.replace("/", os.sep))),
                             "the copy of %s in the package is not the same bytes as the one in the repository" % rel)

    def test_every_one_of_them_is_in_the_manifest(self):
        manifest = manifest_of(self.stage)
        listed = {item["path"]: item for item in manifest["files"]}
        for name in common.MCP_FILES:
            rel = "%s/%s" % (common.MCP_DIR, name)
            self.assertIn(rel, listed,
                          "the manifest has no %s (a file that does not get into the package is a file nobody can account for)" % rel)
            self.assertEqual(listed[rel]["sha256"], common.sha256_file(staged(self.stage, rel)),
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


class TheRuleCarrierStaysOutOfThePackageTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, cls.blob = package_parts(cls)

    def test_the_rule_carrier_is_not_part_of_the_package(self):
        rules = os.path.join(os.path.dirname(self.stage), common.STAGING_ATTRIBUTES_NAME)
        self.assertTrue(os.path.isfile(rules),
                        "the line-ending rule at the staging root is not there: %s (a path that judges bytes has to sit on one certain rule)" % rules)
        inside = [rel for rel in common.walk_files(self.stage)
                  if os.path.basename(rel) == common.STAGING_ATTRIBUTES_NAME]
        self.assertEqual(inside, [], "the rule carrier got into the package (it belongs to the staging tree, it is not a byte for the user): %s" % inside)


if __name__ == "__main__":
    unittest.main(verbosity=2)
