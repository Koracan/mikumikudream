#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两种发行包共用的归档与清理。"""
import os
import shutil
import tarfile
import tempfile
import zipfile

from tools.packaging.pack_common import IS_WINDOWS, walk_files


def archive(package_dir, archive_path):
    parent = os.path.dirname(os.path.abspath(archive_path))
    os.makedirs(parent, exist_ok=True)
    root = os.path.basename(os.path.abspath(package_dir))
    names = walk_files(package_dir)
    handle_fd, temp_path = tempfile.mkstemp(prefix=os.path.basename(archive_path) + ".",
                                             suffix=".tmp", dir=parent)
    os.close(handle_fd)
    try:
        if IS_WINDOWS:
            with zipfile.ZipFile(temp_path, "w", zipfile.ZIP_DEFLATED) as handle:
                for rel in names:
                    handle.write(os.path.join(package_dir, rel.replace("/", os.sep)), root + "/" + rel)
        else:
            with tarfile.open(temp_path, "w:gz") as handle:
                for rel in names:
                    handle.add(os.path.join(package_dir, rel.replace("/", os.sep)),
                               arcname=root + "/" + rel, recursive=False)
        os.replace(temp_path, archive_path)
    except BaseException:
        try:
            os.remove(temp_path)
        except OSError:
            pass
        raise
    return archive_path


def clean_output(package_dir, archive_path):
    if os.path.exists(package_dir):
        shutil.rmtree(package_dir)
    if os.path.exists(archive_path):
        os.remove(archive_path)
