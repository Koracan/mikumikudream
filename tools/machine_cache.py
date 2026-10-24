"""这台机器上属于本仓的缓存落点：可以整份删掉、删了只是下一次慢一点的那种。

树里不放它（`build/` 是每棵树各一份，换棵树就没了；`.dsh/` 是第三方资源与现场）。默认落在
`%LOCALAPPDATA%\\mikumikudream`（POSIX 上是 `$XDG_CACHE_HOME/mikumikudream`）。
"""
import json
import os
import tempfile

#: 落点目录名：全机一份，与仓库路径无关。
APP = "mikumikudream"
#: 把落点挪到别处（判据用它把缓存关进自己的临时目录，不然假树会把真键写进这台机器的缓存里）。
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
    """读过就扔的缓存：读不成、坏了、不是字典，一律当没有（缓存不报错）。"""
    try:
        with open(file_path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_json(file_path, data):
    """先写同目录的临时文件再换上去：两个人同时写同一份缓存不该看见半份。"""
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
