#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import shutil
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.common import local_root
from tools.runtime import pip_wheels

REPO_ROOT = local_root.REPO_ROOT
NOTICES_REL = "THIRD_PARTY_NOTICES"
COMMON_SECTION = "Common components"
FULL_SECTION = "Full distribution"
WINDOWS_SECTION = "Windows runtime"
SECTION_TITLES = (COMMON_SECTION, FULL_SECTION, WINDOWS_SECTION)


def _notices_sections(path):
    if not os.path.isfile(path):
        raise FileNotFoundError("the repository has no %s" % path)
    with open(path, encoding="utf-8", newline="") as handle:
        lines = handle.read().replace("\r\n", "\n").replace("\r", "\n").split("\n")
    starts = []
    for title in SECTION_TITLES:
        found = [index for index, line in enumerate(lines) if line == title]
        if len(found) != 1:
            raise ValueError("%s has %d %r section(s), expected one" % (path, len(found), title))
        starts.append((found[0], title))
    starts.sort()
    sections = {}
    for number, (start, title) in enumerate(starts):
        end = starts[number + 1][0] if number + 1 < len(starts) else len(lines)
        sections[title] = "\n".join(lines[start + 1:end]).strip("\n")
    intro = "\n".join(lines[:starts[0][0]]).strip("\n")
    return intro, sections


def _minimal_notices_text(is_windows=None):
    if is_windows is None:
        is_windows = os.name == "nt"
    intro, sections = _notices_sections(os.path.join(REPO_ROOT, NOTICES_REL))
    parts = [intro, COMMON_SECTION, sections[COMMON_SECTION]]
    if is_windows:
        parts.extend((WINDOWS_SECTION, sections[WINDOWS_SECTION]))
    return "\n\n".join(parts) + "\n"


def copy_licenses(package_dir):
    package_dir = os.fspath(package_dir)
    licenses_dir = os.path.join(package_dir, "licenses")
    os.makedirs(licenses_dir, exist_ok=True)
    project_license = os.path.join(REPO_ROOT, "LICENSE")
    if not os.path.isfile(project_license):
        raise FileNotFoundError("the repository has no %s" % project_license)
    shutil.copyfile(project_license, os.path.join(licenses_dir, "LICENSE"))
    with open(os.path.join(licenses_dir, NOTICES_REL), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(_minimal_notices_text())
    vendor = os.path.join(package_dir, pip_wheels.VENDOR_DIR_NAME)
    for name, rel in (("Pip-LICENSE.txt", pip_wheels.DIST_INFO_NAME + "/licenses/LICENSE.txt"),
                      ("Pip-AUTHORS.txt", pip_wheels.DIST_INFO_NAME + "/licenses/AUTHORS.txt")):
        source = os.path.join(vendor, rel.replace("/", os.sep))
        if not os.path.isfile(source):
            raise FileNotFoundError("the staged pip tree has no %s" % rel)
        shutil.copyfile(source, os.path.join(licenses_dir, name))
