#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""两份只能由人取回的第三方资产的唯一出处：取回页面、压缩包里核心文件的名字、落点，以及解包与改名。

两份的许可都不许再分发，所以它们只住在各机器的 .local/ 下，setup 里没有；取回也都过网页：模型要登录 bowlroll，
动作的压缩包要视频说明里的密码。

压缩包里的文件名是 Shift JIS，zip 头里没有 UTF-8 标记，所以按 cp437 读出来的名字要再用 cp932 解一遍。
"""
import os
import shutil
import zipfile

from tools.common import local_root

MODEL_URL = "https://bowlroll.net/file/4576"
MOTION_URL = "https://bowlroll.net/file/30717"
MOTION_PASSWORD_URL = "https://www.nicovideo.jp/watch/sm22498017"


class AssetError(Exception):
    """取回不成立；判词就是给人看的那一句。"""


class FormatError(AssetError):
    """落下的字节不是那份格式。"""


class Asset:
    """一份资产：包里的核心文件名、落点、认它的后缀与落下的开头几个字节。"""

    __slots__ = ("key", "label", "sub", "member", "final_name", "magic", "url", "password_url")

    def __init__(self, key, label, sub, member, final_name, magic, url, password_url=""):
        self.key = key
        self.label = label
        self.sub = sub
        self.member = member
        self.final_name = final_name
        self.magic = magic
        self.url = url
        self.password_url = password_url

    @property
    def suffix(self):
        return os.path.splitext(self.member)[1].lower()


MODEL = Asset("model", "the Tda model", local_root.SUB_TDA,
              "Tda式初音ミク・アペンド_Ver1.10.pmx", "miku.pmx", b"PMX ", MODEL_URL)
MOTION = Asset("motion", "the lamb motion", local_root.SUB_LAMB,
               "lamb足ボーン長い人用.vmd", "lamb-long.vmd", b"Vocaloid Motion Data", MOTION_URL,
               MOTION_PASSWORD_URL)
ASSETS = (MODEL, MOTION)


def local_dir(repo=None):
    return os.path.join(local_root.repo_dir(repo), local_root.LOCAL_DIRNAME)


def placed_path(asset, repo=None):
    return os.path.join(local_dir(repo), asset.sub, asset.final_name)


def _looks_right(path, asset):
    try:
        with open(path, "rb") as handle:
            return handle.read(len(asset.magic)) == asset.magic
    except OSError:
        return False


def missing(repo=None):
    """还没落下、或者落下的字节不对的资产，顺序同 ASSETS。"""
    return [asset for asset in ASSETS if not _looks_right(placed_path(asset, repo), asset)]


def _stored_name(info):
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("cp932")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def _parts(name):
    parts = [part for part in name.replace("\\", "/").split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise AssetError("the archive names a path that climbs out of its target: %r" % name)
    return parts


def _open(archive):
    try:
        return zipfile.ZipFile(archive)
    except (zipfile.BadZipFile, OSError) as exc:
        raise AssetError("cannot open %s as a zip: %s" % (archive, exc))


def kinds(archive):
    """-> 这个压缩包裹着哪几份资产（ASSETS 的 key）；打不开是 AssetError。"""
    with _open(archive) as archive_file:
        names = [_stored_name(info) for info in archive_file.infolist()]
    return {asset.key for asset in ASSETS
            for name in names if os.path.splitext(name)[1].lower() == asset.suffix}


def archives(local):
    """-> ({key: [压缩包]}, [认不出的], [(打不开的, 判词)])；都按文件名排序。"""
    found, unknown, broken = {}, [], []
    try:
        names = sorted(os.listdir(local))
    except OSError:
        return found, unknown, broken
    for name in names:
        path = os.path.join(local, name)
        if not (name.lower().endswith(".zip") and os.path.isfile(path)):
            continue
        try:
            keys = kinds(path)
        except AssetError as exc:
            broken.append((path, str(exc)))
            continue
        if not keys:
            unknown.append(path)
        for key in keys:
            found.setdefault(key, []).append(path)
    return found, unknown, broken


def _root_prefix(entries):
    tops = {parts[0] for _info, parts in entries if parts}
    if len(tops) > 1:
        raise AssetError("the archive mixes %d top-level entries, so it is not one deliverable: %s"
                         % (len(tops), ", ".join(sorted(tops))))
    if not any(len(parts) > 1 for _info, parts in entries):
        return None
    return tops.pop()


def unpack(archive, dest):
    """解到 dest，去掉那一层顶层目录；-> 写下的文件表。"""
    written = []
    with _open(archive) as archive_file:
        entries = [(info, _parts(_stored_name(info))) for info in archive_file.infolist()]
        prefix = _root_prefix(entries)
        for info, parts in entries:
            if prefix is not None and parts[:1] == [prefix]:
                parts = parts[1:]
            if not parts:
                continue
            target = os.path.join(dest, *parts)
            try:
                if info.is_dir():
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with archive_file.open(info) as source, open(target, "wb") as sink:
                    shutil.copyfileobj(source, sink)
            except Exception as exc:  # noqa: BLE001
                raise AssetError("cannot unpack %s into %s: %s" % (archive, target, exc))
            written.append(target)
    return written


def _rename(asset, dest):
    hits = [os.path.join(root, asset.member)
            for root, _dirs, files in os.walk(dest) if asset.member in files]
    if len(hits) != 1:
        raise AssetError("the archive does not carry exactly one %s (found %d) under %s, "
                         "so it is not the one this machine wants"
                         % (asset.member, len(hits), dest))
    final = os.path.join(dest, asset.final_name)
    try:
        os.replace(hits[0], final)
    except OSError as exc:
        raise AssetError("cannot rename %s to %s: %s" % (hits[0], final, exc))
    return final


def _check(final, asset):
    try:
        with open(final, "rb") as handle:
            head = handle.read(len(asset.magic))
    except OSError as exc:
        raise AssetError("cannot read %s: %s" % (final, exc))
    if head != asset.magic:
        raise FormatError("%s does not begin with %r, so it is not a %s file: "
                          "the .zip is not the one %s wants" % (final, asset.magic, asset.suffix,
                                                                asset.label))


def install(archive, asset, repo=None):
    """解包、改名、核开头；-> 落点的绝对路径。"""
    dest = os.path.join(local_dir(repo), asset.sub)
    try:
        os.makedirs(dest, exist_ok=True)
    except OSError as exc:
        raise AssetError("cannot create %s: %s" % (dest, exc))
    unpack(archive, dest)
    final = _rename(asset, dest)
    _check(final, asset)
    return final
