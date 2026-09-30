#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""搭一个「假 MMD 现场」：<base>/mmdbridge_scripts/ 下放采集器副本，<base> 下放模型/动作文件。

**为什么要有这个文件（票 01）**：采集器现在有两条**硬要求**，读不到就报错、一个字节都不写：

  ① `model_path` / `motion_path` 的 sha256 必须进 provenance（输入记账是硬门槛）；
  ② 采集器的 sha256 由它**自己算自己** ⇒ 它必须在现场找到**自己那份副本**；
  ③ 它 import 的 sha256 **唯一实现**（`tools/hashing.py`）也必须在现场 —— 真安装就是**两份一起**复制到
     `<MMD>/mmdbridge_scripts/`（docs/mmd-oracle-refresh.md §1）；下面 install_collector() 照做。

真实流程就是这么装的：docs/mmd-oracle-refresh.md 第 1 节让操作者把 `scripts/mmd_oracle_collect.py`
复制成 `<MMD>/mmdbridge_scripts/mmd_oracle_collect.py`，MMDBridge 执行的是那一份（脚本被整份
exec 到 `__main__.__dict`，所以它自己没有 `__file__`，只能按路径找）。测试替身的现场必须
照着装，否则测的是"没有 MMD 现场"的失败路径，而不是采集路径。

用法：`model_path, motion_path, collector_copy = prepare(base_dir)`（也可只调其中一个）。
"""
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))
COLLECTOR = os.path.join(REPO_ROOT, "scripts", "mmd_oracle_collect.py")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
DEFAULT_MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
DEFAULT_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
COLLECTOR_FILENAME = "mmd_oracle_collect.py"
HASHING = os.path.join(REPO_ROOT, "tools", "hashing.py")   # 采集器的**唯一** sha256 实现（ADR-0016），要跟着装


def install_collector(base_dir, script=None):
    """把采集器复制成 <base>/mmdbridge_scripts/mmd_oracle_collect.py（= 真实安装路径）。

    `script` 给"被测的是被改过的那份副本"（反证用例）用：装的那份必须与被执行的那份同一份，
    否则 collector_sha256 记的是另一份 —— 记账就假了。
    """
    scripts = os.path.join(base_dir, "mmdbridge_scripts")
    os.makedirs(scripts, exist_ok=True)
    target = os.path.join(scripts, COLLECTOR_FILENAME)
    shutil.copyfile(script or COLLECTOR, target)
    # ★ 采集器不是单文件 ★：它 import 的唯一实现（hashing.py）也要在现场，否则死因是
    # 「找不到 hashing.py」而不是被测的那条路径（真安装就是两份一起复制）。
    shutil.copyfile(HASHING, os.path.join(scripts, "hashing.py"))
    return target


def install_inputs(base_dir, model=DEFAULT_MODEL, motion=DEFAULT_MOTION):
    """把模型与动作放进现场（采集器要给它们算 sha256）：返回 (model_path, motion_path)。"""
    os.makedirs(base_dir, exist_ok=True)
    model_path = os.path.join(base_dir, "model.pmx")
    motion_path = os.path.join(base_dir, "motion.vmd")
    shutil.copyfile(model, model_path)
    shutil.copyfile(motion, motion_path)
    return model_path, motion_path


def prepare(base_dir, script=None, model=DEFAULT_MODEL, motion=DEFAULT_MOTION):
    """一次搭好：采集器副本 + 模型/动作。返回 (model_path, motion_path, collector_copy)。"""
    collector = install_collector(base_dir, script=script)
    model_path, motion_path = install_inputs(base_dir, model=model, motion=motion)
    return model_path, motion_path, collector
