#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import io
import os
import shutil
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from tools.package_docs import control_port_doc  # noqa: E402
from tools.package_docs import minimal_docs  # noqa: E402
from tools.package_docs import package_names  # noqa: E402
from tools.package_docs import prose_forms  # noqa: E402
from tools.package_docs import readme_doc  # noqa: E402
from tools.portable import portable_common as common  # noqa: E402

TMP = tmp_root.tmp_dir("test_189_minimal_package_documents")

PAYLOAD = {
    "schema": "mmdm.api/2",
    "version": "0.1.0",
    "python_module": {
        "name": "mmdm",
        "entries": [{"name": "ops"}, {"name": "callback"}],
    },
    "operators": [
        {"name": "push_checkpoint", "visible": True,
         "summary": "append the edit data this session now holds to its history."},
        {"name": "set_frame", "visible": True, "summary": "scrub the session to a frame"},
        {"name": "_hidden", "visible": False, "summary": "internal"},
    ],
    "control_port": {
        "requests": [
            {"type": "run_script", "summary": "run one script", "required": ["code"], "optional": [],
             "skips_the_queue": False, "why": ""},
            {"type": "kill", "summary": "stop the running request", "required": [], "optional": [],
             "skips_the_queue": True, "why": "it interrupts the running script"},
        ],
        "response_fields": [
            {"name": "status", "required": True, "meaning": "ok or error"},
            {"name": "result", "required": True, "meaning": "what the code left in result"},
        ],
        "limits": {"max_request_bytes": 1024, "client_timeout_ms": 100, "send_timeout_ms": 1000},
        "max_clients": 4,
        "poll_interval_ms": 10,
    },
}


class TheMinimalPackageDocumentsTest(unittest.TestCase):

    def setUp(self):
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP, exist_ok=True)
        self.addCleanup(shutil.rmtree, TMP, ignore_errors=True)

    def written(self):
        package = os.path.join(TMP, "package")
        minimal_docs.write_documents(package, PAYLOAD)
        texts = {}
        for rel in ("README.txt", "README.zh.txt",
                    skill_doc_path(), control_port_doc.CONTROL_PORT_DOC_PATH):
            with io.open(os.path.join(package, rel.replace("/", os.sep)), encoding="utf-8", newline="") as handle:
                texts[rel] = handle.read()
        return texts

    def test_write_documents_writes_two_readmes_and_the_two_package_docs(self):
        texts = self.written()
        self.assertEqual(sorted(texts), sorted(("README.txt", "README.zh.txt",
                                               skill_doc_path(), control_port_doc.CONTROL_PORT_DOC_PATH)))
        for rel, text in texts.items():
            self.assertNotIn(prose_forms.MARKER_PREFIX, text,
                             "%s still carries a prose marker" % rel)
            self.assertNotIn("%gui", text, "%s points at a GUI program" % rel)

    def test_every_minimal_readme_carries_the_three_control_port_notices(self):
        texts = self.written()
        languages = common.package_languages()
        for language in languages:
            name = common.readme_name(language, languages)
            wanted = readme_doc.notice_lines(language, variant=readme_doc.VARIANT_MINIMAL)
            self.assertEqual(len(wanted), 3, "language %s renders %d notice line(s)" % (language, len(wanted)))
            for line in wanted:
                self.assertIn(line, texts[name], "%s lacks its own notice line: %r" % (name, line[:120]))
            self.assertIn(package_names.CLI_PACKAGE_NAME, texts[name])
            self.assertIn("--session start", texts[name])
            self.assertIn("docs/SKILL.md", texts[name])
            self.assertIn("docs/CONTROL-PORT.md", texts[name])

    def test_the_minimal_skill_lists_only_visible_operators_and_names_the_cli(self):
        texts = self.written()
        skill = texts[skill_doc_path()]
        listed = [line for line in skill.splitlines() if line.startswith("- ")]
        self.assertEqual(listed, [
            "- push_checkpoint: append the edit data this session now holds to its history",
            "- set_frame: scrub the session to a frame",
        ])
        self.assertIn(package_names.CLI_PACKAGE_NAME, skill)
        self.assertNotIn("mmdm-mcp shot", skill)
        self.assertIn("no window", skill.lower())

    def test_the_minimal_control_port_names_the_cli_and_renders_the_requests(self):
        texts = self.written()
        port = texts[control_port_doc.CONTROL_PORT_DOC_PATH]
        self.assertIn("in this package that is %s, with no window at all" % package_names.CLI_PACKAGE_NAME, port)
        self.assertIn("### run_script", port)
        self.assertIn("### kill", port)
        self.assertIn("| max_clients | 4 |", port)

    def test_write_documents_refuses_a_payload_that_is_not_the_export_dict(self):
        with self.assertRaises(ValueError):
            minimal_docs.write_documents(os.path.join(TMP, "refused"), ["not", "a", "dict"])
        self.assertFalse(os.path.exists(os.path.join(TMP, "refused")))


def skill_doc_path():
    from tools.package_docs import skill_doc
    return skill_doc.SKILL_DOC_PATH


if __name__ == "__main__":
    unittest.main(verbosity=2)
