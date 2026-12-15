#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.common import local_root

REPO_ROOT = local_root.REPO_ROOT
NOTICES_REL = "THIRD_PARTY_NOTICES"
NOTICES_PATH = os.path.join(REPO_ROOT, NOTICES_REL)

COMPONENT_HEADINGS = (
    ("bullet", "Bullet 2.76（Zlib）"),
    ("nanoem", "nanoem（MIT）"),
    ("xxhash", "xxHash 0.8.3（BSD-2-Clause）"),
    ("zlib", "zlib 1.3.1（Zlib）"),
    ("vulkan-headers", "Vulkan-Headers（vulkan-sdk-1.4.363.0，Apache-2.0 与 MIT）"),
    ("qt", "Qt 6.11.2（LGPL-3.0-only / GPL-3.0-only）"),
    ("pyside6-shiboken6", "PySide6-Essentials 6.11.2 与 shiboken6 6.11.2（LGPL-3.0-only）"),
    ("cpython", "CPython 3.14.6（PSF-2.0）"),
    ("msvc-runtime", "Microsoft Visual C++ runtime（Microsoft 可分发条款）"),
)

MINIMAL_COMPONENTS = ("bullet", "nanoem", "xxhash", "zlib")

PACKAGE_LICENSE_FILES = {
    "bullet": (("licenses/Bullet-LICENSE.txt", "third_party/bullet-2.76/LICENSE"),),
    "nanoem": (("licenses/nanoem-LICENSE.txt", "third_party/nanoem/LICENSE.MIT"),),
    "xxhash": (("licenses/xxHash-LICENSE.txt", "third_party/xxhash/LICENSE"),),
    "zlib": (("licenses/zlib-LICENSE.txt", "third_party/zlib/vendor/LICENSE"),),
}

MINIMAL_NOTICES_HEADER = (
    "MikuMikuDream 第三方声明\n\n"
    "本文件随本发行包附上。MikuMikuDream 自身以 MIT 发布，见 licenses/LICENSE。\n"
    "下面只保留本包实际包含的第三方组件的版权行与正文。"
)


def _notices_lines():
    if not os.path.isfile(NOTICES_PATH):
        raise FileNotFoundError("the repository has no %s" % NOTICES_PATH)
    with open(NOTICES_PATH, encoding="utf-8", newline="") as handle:
        text = handle.read().replace("\r\n", "\n").replace("\r", "\n")
    return text.split("\n")


def sections():
    lines = _notices_lines()
    positions = []
    for key, heading in COMPONENT_HEADINGS:
        found = [index for index, line in enumerate(lines) if line == heading]
        if len(found) != 1:
            raise ValueError("%s has %d heading(s) for %s, expected one" % (NOTICES_REL, len(found), heading))
        positions.append((found[0], key))
    positions.sort()
    intro = "\n".join(lines[:positions[0][0]]).strip("\n")
    result = {}
    for number, (start, key) in enumerate(positions):
        end = positions[number + 1][0] if number + 1 < len(positions) else len(lines)
        result[key] = "\n".join(lines[start:end]).strip("\n")
    return intro, result


def minimal_component_keys(is_windows=None):
    if is_windows is None:
        is_windows = os.name == "nt"
    return MINIMAL_COMPONENTS + (("msvc-runtime",) if is_windows else ())


def minimal_notices_text(is_windows=None):
    _, component_sections = sections()
    keys = minimal_component_keys(is_windows)
    parts = [MINIMAL_NOTICES_HEADER]
    parts.extend(component_sections[key].replace("mmdm.exe 与 mmdm_gui.exe", "mmdm.exe") for key in keys)
    return "\n\n".join(parts) + "\n"
