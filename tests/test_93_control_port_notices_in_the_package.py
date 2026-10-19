#!/usr/bin/env python3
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
    # 包内 README 那一节是生成的，来源是包内界面文案目录的 readme.control_port.note.<id>。
    # 这一族需要打包产物：没有便携构建时响亮 skip，理由带全部候选路径与取回命令。

    @classmethod
    def setUpClass(cls):
        _zip_path, cls.stage, _blob = support.package_once(cls)

    def readme_ids(self, language=None):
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
