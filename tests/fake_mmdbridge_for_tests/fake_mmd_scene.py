#!/usr/bin/env python3
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))
COLLECTOR = os.path.join(REPO_ROOT, "scripts", "mmd_oracle_collect.py")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
DEFAULT_MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
DEFAULT_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
COLLECTOR_FILENAME = "mmd_oracle_collect.py"
HASHING = os.path.join(REPO_ROOT, "tools", "common", "hashing.py")


def install_collector(base_dir, script=None):
    scripts = os.path.join(base_dir, "mmdbridge_scripts")
    os.makedirs(scripts, exist_ok=True)
    target = os.path.join(scripts, COLLECTOR_FILENAME)
    shutil.copyfile(script or COLLECTOR, target)
    shutil.copyfile(HASHING, os.path.join(scripts, "hashing.py"))
    return target


def install_inputs(base_dir, model=DEFAULT_MODEL, motion=DEFAULT_MOTION):
    os.makedirs(base_dir, exist_ok=True)
    model_path = os.path.join(base_dir, "model.pmx")
    motion_path = os.path.join(base_dir, "motion.vmd")
    shutil.copyfile(model, model_path)
    shutil.copyfile(motion, motion_path)
    return model_path, motion_path


def prepare(base_dir, script=None, model=DEFAULT_MODEL, motion=DEFAULT_MOTION):
    collector = install_collector(base_dir, script=script)
    model_path, motion_path = install_inputs(base_dir, model=model, motion=motion)
    return model_path, motion_path, collector
