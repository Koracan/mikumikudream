#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import shutil
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.common import local_root
from tools.runtime import license_components

REPO_ROOT = local_root.REPO_ROOT


def copy_licenses(package_dir):
    package_dir = os.fspath(package_dir)
    licenses_dir = os.path.join(package_dir, "licenses")
    os.makedirs(licenses_dir, exist_ok=True)
    project_license = os.path.join(REPO_ROOT, "LICENSE")
    if not os.path.isfile(project_license):
        raise FileNotFoundError("the repository has no %s" % project_license)
    shutil.copyfile(project_license, os.path.join(licenses_dir, "LICENSE"))
    notices = license_components.minimal_notices_text()
    with open(os.path.join(licenses_dir, "THIRD_PARTY_NOTICES"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(notices)
    for key in license_components.minimal_component_keys():
        for package_rel, source_rel in license_components.PACKAGE_LICENSE_FILES.get(key, ()):
            source = os.path.join(REPO_ROOT, source_rel.replace("/", os.sep))
            if not os.path.isfile(source):
                raise FileNotFoundError("the repository has no %s (required for %s)" % (source, key))
            target = os.path.join(package_dir, package_rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(source, target)
