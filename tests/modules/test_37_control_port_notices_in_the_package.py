#!/usr/bin/env python3
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import NOTICE_IDS, set_problems  # noqa: E402
from tools.portable import portable_common as common         # noqa: E402
import portable_support as support       # noqa: E402
from tools.package_docs import readme_doc                        # noqa: E402


class ThePackagedReadmeCarriesTheNoticesTest(unittest.TestCase):
    # 这一族需要打包产物：没有便携构建时响亮 skip，理由带全部候选路径与取回命令。

    @classmethod
    def setUpClass(cls):
        _zip_path, cls.package, _blob = support.package_once(cls)

    def readme_text(self, language):
        languages = common.package_languages()
        name = common.readme_name(language, languages)
        with open(os.path.join(self.package, name), encoding="utf-8") as handle:
            return handle.read()

    def test_the_prose_source_of_every_language_declares_the_three_contract_notices(self):
        languages = common.package_languages()
        self.assertTrue(languages, "we do not know which languages the package holds (this family of criteria is scanning an empty set)")
        for language in languages:
            with self.subTest(language=language):
                ids = readme_doc.control_port_note_ids(language)
                name = readme_doc.prose_name(language, languages)
                problems = set_problems(NOTICE_IDS, ids, "the control-port notices %s declares" % name)
                self.assertEqual(problems, [], "%s" % problems)
                self.assertEqual(len(ids), len(NOTICE_IDS),
                                 "%s declares one of the notices twice: %r" % (name, tuple(ids)))

    def test_every_language_readme_carries_the_notice_lines_of_its_own_prose_source(self):
        languages = common.package_languages()
        self.assertTrue(languages, "we do not know which languages the package holds")
        for language in languages:
            with self.subTest(language=language):
                text = self.readme_text(language)
                wanted = readme_doc.notice_lines(language)
                self.assertEqual(len(wanted), len(NOTICE_IDS),
                                 "the prose source of %s carries %d line(s) built on a notice marker"
                                 % (language, len(wanted)))
                for line in wanted:
                    self.assertIn(line, text, "the %s README does not carry this notice of its own prose source:"
                                  " %r" % (language, line[:120]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
