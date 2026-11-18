"""这台机器上属于本仓的缓存落点：整份可删，删了只是下次慢一点。

树里不放它；默认落在 %LOCALAPPDATA%/mikumikudream（POSIX 上是 $XDG_CACHE_HOME/mikumikudream）。
"""
import json
import os
import tempfile

#: 落点目录名：全机一份，与仓库路径无关。
APP = "mikumikudream"
#: 挪动落点：判据用它把缓存关进临时目录，免得假树写进真缓存。
ENV_ROOT = "MMDM_MACHINE_CACHE"


def root(environ=None):
    env = os.environ if environ is None else environ
    moved = env.get(ENV_ROOT, "")
    if moved:
        return os.path.abspath(moved)
    if os.name == "nt":
        base = env.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    else:
        base = env.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, APP)


def path(*parts, **kwargs):
    return os.path.join(root(kwargs.get("environ")), *parts)


def read_json(file_path):
    """读不成、坏了、不是字典都当没有；缓存不报错。"""
    try:
        with open(file_path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_json(file_path, data):
    """先写同目录临时文件再换上去，避免并发读到半份。"""
    directory = os.path.dirname(file_path)
    os.makedirs(directory, exist_ok=True)
    handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=directory, delete=False,
                                         suffix=".tmp")
    try:
        with handle:
            json.dump(data, handle)
        os.replace(handle.name, file_path)
    except OSError:
        try:
            os.unlink(handle.name)
        except OSError:
            pass
        raise
