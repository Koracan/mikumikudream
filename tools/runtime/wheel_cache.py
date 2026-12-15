#!/usr/bin/env python3
"""Download and hash-pin a PyPI wheel into a local cache directory."""
import json
import os
import shutil
import urllib.request

from tools.common import hashing

PYPI_JSON = "https://pypi.org/pypi/%s/%s/json"

EXIT_OK = 0
EXIT_DOWNLOAD = 8
EXIT_HASH = 9
EXIT_MKDIR = 10


def wheel_version(filename):
    parts = os.path.basename(filename).split("-")
    return parts[1] if len(parts) >= 5 else None


def index_url(project, version):
    return PYPI_JSON % (project, version)


def resolve_url(record, timeout=120):
    version = wheel_version(record["filename"])
    try:
        with urllib.request.urlopen(index_url(record["project"], version), timeout=timeout) as response:
            payload = json.load(response)
    except Exception as exc:  # noqa: BLE001
        return None, "the PyPI index for %s could not be read (%s): %s" % (
            record["project"], index_url(record["project"], version), exc)
    for entry in payload.get("urls") or ():
        if entry.get("filename") == record["filename"]:
            return entry.get("url"), None
    names = ", ".join(entry.get("filename", "?") for entry in (payload.get("urls") or ()))
    return None, ("PyPI does not publish %s for that version (it publishes: %s)"
                  % (record["filename"], names))


def download(record, directory, timeout=600):
    """-> (rc, lines, path or None); reuses a cache file whose bytes match."""
    target = os.path.join(directory, record["filename"])
    if os.path.isfile(target):
        size, digest = os.path.getsize(target), hashing.sha256_file(target)
        if size == record["size"] and digest == record["sha256"]:
            return EXIT_OK, ["[INFO] %s is already here and its bytes match: %s"
                             % (record["filename"], target)], target
        os.remove(target)
    url, why = resolve_url(record)
    if url is None:
        return EXIT_DOWNLOAD, ["[FAIL] " + why], None
    partial = target + ".part"
    try:
        os.makedirs(directory, exist_ok=True)
    except OSError:
        return EXIT_MKDIR, ["[FAIL] cannot create %s" % directory], None
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response, open(partial, "wb") as handle:
            shutil.copyfileobj(response, handle)
    except Exception as exc:  # noqa: BLE001
        if os.path.exists(partial):
            os.remove(partial)
        return EXIT_DOWNLOAD, ["[FAIL] the download failed: %s (%s)" % (url, exc)], None
    size, digest = os.path.getsize(partial), hashing.sha256_file(partial)
    if size != record["size"] or digest != record["sha256"]:
        os.remove(partial)
        return EXIT_HASH, ["[FAIL] what was downloaded is not the recorded wheel: %s" % record["filename"],
                           "[FAIL]   found: %d bytes sha256=%s" % (size, digest),
                           "[FAIL]   recorded: %d bytes sha256=%s (change the record only after checking why the "
                           "upstream bytes moved)" % (record["size"], record["sha256"])], None
    os.replace(partial, target)
    return EXIT_OK, ["[OK] %s: %d bytes sha256=%s (from %s)"
                     % (record["filename"], size, digest, url)], target
