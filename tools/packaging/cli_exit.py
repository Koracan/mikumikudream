#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从构建或包内的程序读出 API 表与 stub：两种打包共用这一个出口。"""
import json
import os
import shutil
import subprocess

from tools.packaging.pack_common import (REPO_ROOT, purified_env, stub_definitions,
                                          with_library_env, work_dir_outside)

PYTHON_MODULE_KEY = "python_module"


def api_exit(exe, library_dirs=None, timeout=300, excluded=()):
    """从程序读 --api-json；随包那些文档都出自这同一次出口。-> (payload 或 None, [行])。"""
    work, tried = work_dir_outside(REPO_ROOT, *excluded)
    if work is None:
        return None, ["[FAIL] cannot create a working directory outside the repository (reading the exit means running that exe there): %s"
                     % "; ".join(tried)]
    env = with_library_env(purified_env(), library_dirs or ())
    try:
        try:
            proc = subprocess.run([exe, "--api-json"], cwd=work, env=env,
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, ["[FAIL] cannot run %s --api-json: %s" % (exe, exc)]
        blob = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            return None, ["[FAIL] %s --api-json will not run (rc=%d): %s"
                         % (os.path.basename(exe), proc.returncode, blob.strip().replace("\n", " | ")[:400])]
        try:
            payload = json.loads(proc.stdout)
        except ValueError as exc:
            return None, ["[FAIL] the output of %s --api-json is not JSON: %s" % (os.path.basename(exe), exc)]
        if not isinstance(payload, dict):
            return None, ["[FAIL] the output of %s --api-json is not a JSON object" % os.path.basename(exe)]
        return payload, ["[OK] the machine-readable exit: %s --api-json (schema %s, %d operators,"
                         " %d module block(s), which can only be the %r block)"
                         % (os.path.basename(exe), payload.get("schema"), len(payload.get("operators") or []),
                            len([key for key in (PYTHON_MODULE_KEY,) if key in payload]), PYTHON_MODULE_KEY)]
    finally:
        shutil.rmtree(work, ignore_errors=True)

def python_stub_exit(exe, library_dirs=None, timeout=300, excluded=()):
    """从程序读 stub 形态的 mmdm.ops：包里那份就是它打印的这些字节。-> (text 或 None, [行])"""
    work, tried = work_dir_outside(REPO_ROOT, *excluded)
    if work is None:
        return None, ["[FAIL] cannot create a working directory outside the repository (reading the stub means running that exe there): %s" % "; ".join(tried)]
    env = with_library_env(purified_env(), library_dirs or ())
    try:
        try:
            proc = subprocess.run([exe, "--python-stub"], cwd=work, env=env, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, ["[FAIL] cannot run %s --python-stub: %s" % (exe, exc)]
        if proc.returncode != 0:
            blob = (proc.stdout or "") + (proc.stderr or "")
            return None, ["[FAIL] %s --python-stub will not run (rc=%d): %s"
                          % (os.path.basename(exe), proc.returncode, blob.strip().replace("\n", " | ")[:400])]
        text = proc.stdout or ""
        return text, ["[OK] the stub of mmdm.ops out of: %s --python-stub (%d definition(s))"
                      % (os.path.basename(exe), stub_definitions(text))]
    finally:
        shutil.rmtree(work, ignore_errors=True)
