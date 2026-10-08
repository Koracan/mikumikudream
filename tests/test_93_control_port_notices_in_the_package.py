#!/usr/bin/env python3
"""包内 README 也写明控制端口那三条 notice —— 证据是**打包产物**，所以这一族按发布时看。

为什么单独一个模块（而不是留在 test_92 里）：test_92 判的是端口自己的契约，它六十多条用例里只有
三条需要包；可只要**那一个模块**在快档里，整跑的前置阶段就要先打一次包（还要先有一份便携构建），
于是每次提交前的默认动作都多付一次打包 + 一次便携构建。判据按「它需要什么」分家：不需要包的留快档，
需要包的进全量档 —— 包是发布物，不是提交前的默认动作（ADR-0020）。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_92_control_port import NOTICE_IDS, set_problems  # noqa: E402
import portable_common as common         # noqa: E402
import portable_support as support       # noqa: E402


class ThePackagedReadmeCarriesTheNoticesTest(unittest.TestCase):
    # 包内 README（面向用户的那一份）写明：无鉴权、只绑回环、**不是安全边界**。
    #
    # 那一节是**生成**的，而它的来源是**包内那份界面文案目录**（readme.control_port.note.<id> 那几条
    # key，两种语言各一句）—— 票 02 把来源从 --help 搬进目录：控制端口不是 .exe 的调用面，读它的人
    # 看的是包里这份 README。判的**还是同一件事**：README 说的那几条 == 这棵树自己声明的那几条
    # （判那几条 **id**，判集合不判措辞，双向）。
    #
    # 这一族判据需要打包产物：没有便携构建时**响亮 skip**（理由带全部候选路径与取回命令）。

    @classmethod
    def setUpClass(cls):
        _zip_path, cls.stage, _blob = support.package_once(cls)

    def readme_ids(self, language=None):
        #   那一节的**标题**按语言从包内那份目录取（票 02 起它是一句按语言的话），所以定位它要读目录。
        languages = common.package_languages()
        language = language or languages[0]
        name = common.readme_name(language, languages)
        with open(os.path.join(self.stage, name), encoding="utf-8") as handle:
            text = handle.read()
        catalog = os.path.join(self.stage, common.I18N_CATALOG_REL.replace("/", os.sep))
        heading = common.catalog_text(common.CONTROL_PORT_HEADING_KEY, language, catalog)
        return common.readme_control_port_ids(text, heading)

    def test_every_language_readme_carries_exactly_the_declared_notices(self):
        languages = common.package_languages()
        self.assertTrue(languages, "we do not know which languages the package holds (this family of criteria is scanning an empty set)")
        for language in languages:
            with self.subTest(language=language):
                ids = self.readme_ids(language)
                self.assertIsNotNone(ids, "the %s README does not carry the control-port section" % language)
                problems = set_problems(NOTICE_IDS, ids,
                                        "the notices in the %s README" % language)
                self.assertEqual(problems, [], "%s" % problems)

    def test_the_notices_in_the_package_are_the_ones_the_package_itself_declares(self):
        #   同一份来源：包内那份界面文案目录里 readme.control_port.note.* 那几个 key 就是那几个 id，
        #   而包内 README 正是从它渲染的。判据读的是**那个文件**（不是渲染器）：目录少一条 / README
        #   多一条，都红并点名。与 --help 无关了 —— 那几条事实不再印在帮助里。
        catalog = os.path.join(self.stage, common.I18N_CATALOG_REL.replace("/", os.sep))
        declared = common.control_port_note_ids(catalog)
        self.assertTrue(declared, "the catalog inside the package declares not a single control-port notice: %s" % catalog)
        for language in common.package_languages():
            with self.subTest(language=language):
                problems = set_problems(declared, self.readme_ids(language),
                                        "the notices the catalog inside the package declares vs the %s README" % language)
                self.assertEqual(problems, [], "%s" % problems)

    def test_dropping_one_notice_from_the_readme_is_red_and_names_it(self):
        victim = NOTICE_IDS[1]
        trimmed = [name for name in self.readme_ids() if name != victim]
        problems = set_problems(NOTICE_IDS, trimmed, "the notices in the README (after dropping %r)" % victim)
        self.assertTrue(problems, "after pulling one out the two-way verdict is still green => it is vacuous")
        self.assertIn(victim, " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
