#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""部署 app-local VC++ 运行库，让没装 Redistributable 的机器也能跑。

可再分发的运行库不得旧于构建用的工具集：版本取自各 DLL 自己的 VERSIONINFO，
工具集版本取自构建用的工具路径。全包每个 vcruntime*.dll 文件名只留一份，
优先保留版本更新的那份，因为同名副本不可能都被加载。
找不到可分发的目录是响亮跳过，不是静默略过。

用法：
    <python> tools/runtime/deploy_crt.py --print-info
    <python> tools/runtime/deploy_crt.py --collect-into DIR
    <python> tools/runtime/deploy_crt.py --dedupe DIR
    <python> tools/runtime/deploy_crt.py --self-test
"""
import argparse
import fnmatch
import os
import shutil
import struct
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.portable import portable_common as common
from tools.runtime import python_embed

REDIST_ENV = "VCToolsRedistDir"
CACHE = "build/CMakeCache.txt"
PE_SUFFIXES = (".exe", ".dll", ".pyd", ".drv", ".ocx")
PE_MAGIC = b"MZ"
PE_SIGNATURE = b"PE\0\0"
PE32_MAGIC = 0x10B
PE32_PLUS_MAGIC = 0x20B
IMPORT_DIRECTORY_INDEX = 1
IMPORT_DESCRIPTOR_SIZE = 20
SECTION_HEADER_SIZE = 40


class CrtUnavailable(Exception):
    """找不到可分发的 CRT 目录是响亮跳过，不是静默略过。"""


def build_cache_path(build_dir=None, root=common.REPO_ROOT):
    """包里那些 exe 出自哪一次 configure 就读哪一份缓存；不点名才是仓库根的 build/。"""
    if build_dir:
        return os.path.join(os.path.abspath(build_dir), "CMakeCache.txt")
    return os.path.join(root, CACHE.replace("/", os.sep))


def cache_label(build_dir=None, root=common.REPO_ROOT):
    path = build_cache_path(build_dir, root)
    try:
        return os.path.relpath(path, root)
    except ValueError:
        return path


def tool_path(build_dir=None, root=common.REPO_ROOT):
    """构建真正用过的那条 MSVC 工具路径；link.exe 优先，因为 clang-cl 换掉了编译器。"""
    return (cache_entry("CMAKE_LINKER", build_dir, root)
            or cache_entry("CMAKE_CXX_COMPILER", build_dir, root))


def cache_entry(name, build_dir=None, root=common.REPO_ROOT):
    """读 CMakeCache 里某项的值，不关心它记成哪种 TYPE。"""
    path = build_cache_path(build_dir, root)
    if not os.path.isfile(path):
        return None
    prefix = name + ":"
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith(prefix):
                return line.split("=", 1)[1].strip()
    return None


def _unpack(fmt, data, offset):
    return struct.unpack_from(fmt, data, offset)[0]


def pe_imports(path):
    with open(path, "rb") as handle:
        dos = handle.read(64)
        if len(dos) < 64 or dos[:2] != PE_MAGIC:
            raise ValueError("%s is not a PE image (no MZ header)" % path)
        pe_offset = _unpack("<I", dos, 0x3C)
        handle.seek(pe_offset)
        header = handle.read(24)
        if len(header) < 24 or header[:4] != PE_SIGNATURE:
            raise ValueError("%s has no PE signature at offset %d" % (path, pe_offset))
        section_count = _unpack("<H", header, 6)
        optional_size = _unpack("<H", header, 20)
        optional_offset = pe_offset + 24
        handle.seek(optional_offset)
        optional = handle.read(optional_size)
        if len(optional) < 2:
            raise ValueError("%s has a truncated optional header" % path)
        magic = _unpack("<H", optional, 0)
        if magic == PE32_MAGIC:
            data_dir_offset, count_offset = 96, 92
        elif magic == PE32_PLUS_MAGIC:
            data_dir_offset, count_offset = 112, 108
        else:
            raise ValueError("%s has an unknown optional header magic 0x%x" % (path, magic))
        if len(optional) < data_dir_offset + 8:
            return []
        count = _unpack("<I", optional, count_offset) if len(optional) >= count_offset + 4 else 0
        if count <= IMPORT_DIRECTORY_INDEX:
            return []
        import_rva = _unpack("<I", optional, data_dir_offset + IMPORT_DIRECTORY_INDEX * 8)
        if import_rva == 0:
            return []
        handle.seek(optional_offset + optional_size)
        raw_sections = handle.read(section_count * SECTION_HEADER_SIZE)
        if len(raw_sections) < section_count * SECTION_HEADER_SIZE:
            raise ValueError("%s has a truncated section table" % path)
        sections = []
        for index in range(section_count):
            section = raw_sections[index * SECTION_HEADER_SIZE:(index + 1) * SECTION_HEADER_SIZE]
            virtual_size = _unpack("<I", section, 8)
            virtual_address = _unpack("<I", section, 12)
            raw_size = _unpack("<I", section, 16)
            raw_pointer = _unpack("<I", section, 20)
            sections.append((virtual_address, max(virtual_size, raw_size), raw_pointer))

        def rva_to_offset(rva):
            for virtual_address, span, raw_pointer in sections:
                if virtual_address <= rva < virtual_address + span:
                    return raw_pointer + (rva - virtual_address)
            return None

        import_offset = rva_to_offset(import_rva)
        if import_offset is None:
            raise ValueError("%s: import directory RVA 0x%x is outside every section" % (path, import_rva))
        names = []
        while True:
            handle.seek(import_offset)
            descriptor = handle.read(IMPORT_DESCRIPTOR_SIZE)
            if len(descriptor) < IMPORT_DESCRIPTOR_SIZE or descriptor == b"\0" * IMPORT_DESCRIPTOR_SIZE:
                break
            name_rva = _unpack("<I", descriptor, 12)
            if name_rva == 0:
                break
            name_offset = rva_to_offset(name_rva)
            if name_offset is None:
                raise ValueError("%s: import name RVA 0x%x is outside every section" % (path, name_rva))
            handle.seek(name_offset)
            raw = bytearray()
            while True:
                chunk = handle.read(64)
                if not chunk:
                    raise ValueError("%s: import name at RVA 0x%x is not NUL-terminated" % (path, name_rva))
                end = chunk.find(b"\0")
                if end >= 0:
                    raw += chunk[:end]
                    break
                raw += chunk
            names.append(raw.decode("ascii", "replace"))
            import_offset += IMPORT_DESCRIPTOR_SIZE
        return names


def crt_candidates(crt_dir):
    found = {}
    for name in os.listdir(crt_dir):
        path = os.path.join(crt_dir, name)
        if name.lower().endswith(".dll") and os.path.isfile(path):
            found[name.lower()] = name
    return found


def package_crt_closure(package_root, crt_dir):
    candidates = crt_candidates(crt_dir)
    needed = {}
    seen = set()
    queue = []
    for rel in common.walk_files(package_root):
        if rel.lower().endswith(PE_SUFFIXES):
            queue.append(os.path.join(package_root, rel.replace("/", os.sep)))
    scanned = 0
    while queue:
        path = queue.pop()
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        scanned += 1
        for module in pe_imports(path):
            low = module.lower()
            candidate = candidates.get(low)
            if candidate is None or low in needed:
                continue
            needed[low] = candidate
            queue.append(os.path.join(crt_dir, candidate))
    return [needed[low] for low in sorted(needed)], scanned


def toolset_version(build_dir=None, root=common.REPO_ROOT):
    """工具集版本取自构建用的工具路径，不用 _MSC_VER（编号不同）。"""
    if not common.IS_WINDOWS:
        return None
    compiler = tool_path(build_dir, root)
    if not compiler:
        return None
    parts = compiler.replace("\\", "/").split("/")
    for index, part in enumerate(parts):
        if part.lower() == "msvc" and index + 1 < len(parts):
            return parts[index + 1]
    return None


def vs_root_from_compiler(build_dir=None, root=common.REPO_ROOT):
    compiler = tool_path(build_dir, root)
    if not compiler:
        return None
    parts = compiler.replace("\\", "/").split("/")
    for index, part in enumerate(parts):
        if part.lower() == "vc" and index + 2 < len(parts) and parts[index + 1].lower() == "tools":
            return "/".join(parts[:index])
    return None


def redist_version_dirs(build_dir=None, root=common.REPO_ROOT):
    """Redist 版本目录按查找顺序；显式环境变量是权威。"""
    found = []
    declared = os.environ.get(REDIST_ENV)
    if declared:
        found.append(("$%s (given explicitly)" % REDIST_ENV, declared))
    vs_root = vs_root_from_compiler(build_dir, root)
    if vs_root:
        base = os.path.join(vs_root.replace("/", os.sep), "VC", "Redist", "MSVC")
        if os.path.isdir(base):
            versions = sorted(os.listdir(base), reverse=True)
            toolset = toolset_version(build_dir, root)
            if toolset and toolset in versions:
                versions.remove(toolset)
                versions.insert(0, toolset)
            for version in versions:
                found.append(("%s (derived from the build's MSVC tool path)" % version,
                              os.path.join(base, version)))
    return found


def crt_dirs(build_dir=None, root=common.REPO_ROOT):
    found = []
    for label, version_dir in redist_version_dirs(build_dir, root):
        base = os.path.join(version_dir, "x64")
        if not os.path.isdir(base):
            found.append((label, base))
            continue
        names = sorted(name for name in os.listdir(base)
                       if name.lower().startswith("microsoft.vc") and name.lower().endswith("crt"))
        for name in names:
            found.append(("%s -> %s" % (label, name), os.path.join(base, name)))
    return found


def render_candidates(cands):
    return "; ".join("%s -> %s%s" % (label, path, "(exists)" if os.path.isdir(path) else "(missing)")
                     for label, path in cands)


def require_crt_dir(build_dir=None, root=common.REPO_ROOT):
    """挑一个可用的 CRT 目录；一个都没有就抛 CrtUnavailable。"""
    cands = crt_dirs(build_dir, root)
    toolset = toolset_version(build_dir, root)
    for label, path in cands:
        if not os.path.isdir(path):
            continue
        if all(os.path.isfile(os.path.join(path, name)) for name in common.CRT_FILES):
            return path, label, cands, toolset
    raise CrtUnavailable(
        "[SKIP] no VC++ runtime directory that can be distributed app-local was found (ticket 04) -- it is a (b)-class **toolchain** item, "
        "it is only there once VS is installed and something has been built.\n"
        "  candidates searched (in lookup order): %s\n"
        "  all 5 of these files have to be there: %s\n"
        "  the toolset version (from %s): %s\n"
        "  fetch back with: install Visual Studio (with the C++ desktop workload), or set %s=<...\\VC\\Redist\\MSVC\\version directory>\n"
        "  source and conditions: %s"
        % (render_candidates(cands), ", ".join(common.CRT_FILES), cache_label(build_dir, root),
           toolset or "(unreadable)",
           REDIST_ENV, common.REDIST_DOC_URL))


def file_versions(crt_dir, names=None):
    """-> {文件名: FileVersion 或 None}，读数来自 DLL 自己的 VERSIONINFO。"""
    names = common.CRT_FILES if names is None else names
    return {name: python_embed.dll_file_version(os.path.join(crt_dir, name))
            for name in names}


def parse_version(text):
    if not text:
        return None
    fields = []
    for part in text.split("."):
        part = part.strip()
        if not part.isdigit():
            return None
        fields.append(int(part))
    while len(fields) < 4:
        fields.append(0)
    return tuple(fields[:4])


def check_version_rule(versions, toolset, source=CACHE, names=None):
    """运行库不得旧于工具集（主版本相同、次版本不低于）。-> (rc, 行)。"""
    names = tuple(common.CRT_FILES if names is None else names)
    parsed_toolset = parse_version(toolset)
    if not toolset or parsed_toolset is None:
        return 2, ["[FAIL] cannot read the toolset version (from the CMAKE_CXX_COMPILER of %s): %r -- "
                   "without it there is no way to judge that the runtime is not older than the toolset" % (source, toolset)]
    lines = ["[INFO] toolset = %s (from %s)" % (toolset, source)]
    bad = []
    for name in names:
        found = parse_version(versions.get(name))
        if found is None:
            bad.append("%s: cannot read the VERSIONINFO FileVersion (what was got is %r)" % (name, versions.get(name)))
            continue
        if found[0] != parsed_toolset[0] or found[1] < parsed_toolset[1]:
            bad.append("%s: %s is **older** than the toolset %s (the major version has to match and the minor must not be lower)"
                       % (name, versions.get(name), toolset))
        else:
            lines.append("[INFO]   %s = %s (not older than the toolset %s)" % (name, versions.get(name), toolset))
    if bad:
        return 2, lines + ["[FAIL] " + item for item in bad]
    lines.append("[OK] the runtime version rule holds: %d files are all not older than the toolset %s"
                 % (len(names), toolset))
    return 0, lines


def collect(package_root, root=common.REPO_ROOT, build_dir=None):
    """把 CRT 收进包根；-> (rc, 行)。"""
    if not common.IS_WINDOWS:
        return 0, ["[INFO] there is no app-local C/C++ runtime to collect on this platform: glibc and libstdc++ are the "
                   "distribution's, and a package that carries a second copy of them is a different (worse) promise "
                   "-- docs/build/portable.md names the floor this package needs instead"]
    try:
        crt_dir, label, cands, toolset = require_crt_dir(build_dir, root)
    except CrtUnavailable as exc:
        return 4, [str(exc)]
    lines = []
    try:
        needed_names, scanned = package_crt_closure(package_root, crt_dir)
    except (OSError, ValueError) as exc:
        return 2, lines + ["[FAIL] cannot read the package's import tables: %s" % exc]
    if scanned == 0:
        return 2, lines + ["[FAIL] the package holds no Windows image (%s): there is nothing to read the runtime"
                           " dependency closure from" % "/".join(PE_SUFFIXES)]
    lines.append("[INFO] the CRT source: %s (crt_dir=%s)" % (label, crt_dir))
    lines.append("[INFO]   candidates: %s" % render_candidates(cands))
    lines.append("[INFO] the import closure of %d Windows image(s) needs %d runtime file(s): %s"
                 % (scanned, len(needed_names), ", ".join(needed_names) or "(none)"))
    if not needed_names:
        return 0, lines
    versions = file_versions(crt_dir, needed_names)
    rc, more = check_version_rule(versions, toolset, cache_label(build_dir, root), names=needed_names)
    lines += more
    if rc != 0:
        return rc, lines
    for name in needed_names:
        source = os.path.join(crt_dir, name)
        target = os.path.join(package_root, name)
        shutil.copyfile(source, target)
        lines.append("[INFO]   %s <- %s (%s)" % (name, source, versions.get(name)))
    return 0, lines


def vcruntime_copies(package_root):
    """全包所有 vcruntime*.dll：相对路径 -> 绝对路径。"""
    found = {}
    patterns = [pattern.lower() for pattern in common.CRT_SINGLETON_PATTERNS]
    for rel in common.walk_files(package_root):
        base = os.path.basename(rel).lower()
        if any(fnmatch.fnmatch(base, pattern) for pattern in patterns):
            found[rel] = os.path.join(package_root, rel.replace("/", os.sep))
    return found


def check_single_vcruntime(package_root):
    """每个 vcruntime*.dll 文件名只许出现一次：同名副本不可能都加载。"""
    if not common.IS_WINDOWS:
        return 0, ["[OK] nothing to deduplicate on this platform: the package carries no C/C++ runtime of its own "
                   "(there is exactly one of every library that is here)"]
    lines = []
    counts = {}
    for rel in common.walk_files(package_root):
        base = os.path.basename(rel).lower()
        if base.startswith("vcruntime") and base.endswith(".dll"):
            counts.setdefault(base, []).append(rel)
    duplicates = {name: rels for name, rels in counts.items() if len(rels) > 1}
    if duplicates:
        for name in sorted(duplicates):
            lines.append("[FAIL] the package has several copies of %s: %s -- different copies with the same name **cannot all be loaded**, "
                         "which copy stays has to be a deliberate choice (ticket 04)"
                         % (name, ", ".join(sorted(duplicates[name]))))
        return 2, lines
    if not counts:
        lines.append("[FAIL] the package holds not a single vcruntime*.dll -- the app-local CRT did not get in")
        return 2, lines
    lines.append("[OK] every vcruntime*.dll name appears exactly once in the package: %s"
                 % ", ".join("%s x%d" % (name, len(rels)) for name, rels in sorted(counts.items())))
    return 0, lines


def dedupe_vcruntime(package_root, prefer_dirs=()):
    if not common.IS_WINDOWS:
        return 0, ["[OK] nothing to deduplicate on this platform (no vcruntime*.dll is shipped)"]
    """全包同名只留**一份** vcruntime*.dll：同名之间比版本，留最新的那一份。-> (rc, [行])。

    会失败的路径：拿掉这一步 ⇒ 包里同时有 python/vcruntime140.dll（14.42）与包根的
    vcruntime140.dll（14.51）⇒ check_single_vcruntime 那条断言红（--self-test 钉的就是这条）。
    """
    lines = []
    copies = vcruntime_copies(package_root)
    by_name = {}
    for rel, full in copies.items():
        by_name.setdefault(os.path.basename(rel).lower(), []).append((rel, full))
    for name in sorted(by_name):
        entries = by_name[name]
        if len(entries) == 1:
            lines.append("[INFO] %s has exactly one copy: %s" % (name, entries[0][0]))
            continue
        scored = []
        for rel, full in entries:
            version = parse_version(python_embed.dll_file_version(full)) or (0, 0, 0, 0)
            preferred = any(rel.replace("\\", "/").startswith(prefix) for prefix in prefer_dirs)
            scored.append(((version, 1 if preferred else 0), rel, full, version))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        keep = scored[0]
        for _score, rel, full, version in scored[1:]:
            os.remove(full)
            lines.append("[INFO] de-duplication: deleting %s (%s) -- keeping %s (%s)"
                         % (rel, ".".join(str(part) for part in version),
                            keep[1], ".".join(str(part) for part in keep[3])))
        lines.append("[INFO] after de-duplication %s keeps: %s" % (name, keep[1]))
    return check_single_vcruntime(package_root)


def _pe_image(imports):
    raw_pointer = 0x200
    import_rva = 0x1000
    descriptors_size = (len(imports) + 1) * IMPORT_DESCRIPTOR_SIZE
    names = bytearray()
    descriptors = bytearray()
    for name in imports:
        encoded = name.encode("ascii") + b"\0"
        name_rva = import_rva + descriptors_size + len(names)
        descriptors += struct.pack("<IIIII", 0, 0, 0, name_rva, 0)
        names += encoded
    descriptors += b"\0" * IMPORT_DESCRIPTOR_SIZE
    raw = bytes(descriptors + names)
    raw_size = (len(raw) + 0x1FF) // 0x200 * 0x200
    dos = bytearray(64)
    dos[:2] = b"MZ"
    struct.pack_into("<I", dos, 0x3C, 64)
    coff = struct.pack("<HHIIIHH", 0x8664, 1, 0, 0, 0, 240, 0x2022)
    optional = bytearray(240)
    struct.pack_into("<H", optional, 0, 0x20B)
    struct.pack_into("<I", optional, 108, 16)
    struct.pack_into("<II", optional, 112 + IMPORT_DIRECTORY_INDEX * 8, import_rva, descriptors_size)
    section = bytearray(40)
    section[:8] = b".rdata\0\0"
    struct.pack_into("<I", section, 8, len(raw))
    struct.pack_into("<I", section, 12, import_rva)
    struct.pack_into("<I", section, 16, raw_size)
    struct.pack_into("<I", section, 20, raw_pointer)
    struct.pack_into("<I", section, 36, 0x40000040)
    header = bytes(dos) + PE_SIGNATURE + coff + bytes(optional) + bytes(section)
    return header + b"\0" * (raw_pointer - len(header)) + raw + b"\0" * (raw_size - len(raw))


def self_test(root=common.REPO_ROOT, build_dir=None):
    import tempfile
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, (": " + extra) if extra else ""))
        if not ok:
            failures.append(tag)

    crt_dir, label, cands, toolset = require_crt_dir(build_dir, root)
    print("[INFO] the CRT directory = %s (%s)" % (crt_dir, label))
    print("[INFO] candidates: %s" % render_candidates(cands))
    versions = file_versions(crt_dir)
    rc, lines = check_version_rule(versions, toolset, cache_label(build_dir, root))
    note(rc == 0, "positive control: the version rule holds (toolset %s)" % toolset)
    for line in lines:
        print("        " + line)
    print("=== counter-evidence 1: make the toolset version look newer than the runtime => it has to go red ===")
    rc, lines = check_version_rule(versions, "14.99.0")
    note(rc == 2 and any("older" in line for line in lines),
         "counter-evidence 1: toolset 14.99 is newer than the runtime 14.51 => red (rc=%d)" % rc,
         " | ".join(line for line in lines if "older" in line))
    print("=== counter-evidence 2: a different major version (15.x) => it has to go red ===")
    rc, lines = check_version_rule(versions, "15.51.0")
    note(rc == 2, "counter-evidence 2: a different major version => red (rc=%d)" % rc)
    print("=== counter-evidence 3: the toolset version cannot be read => it has to go red (no silent pass) ===")
    rc, lines = check_version_rule(versions, None)
    note(rc == 2, "counter-evidence 3: the toolset version is unreadable => red (rc=%d)" % rc)
    with tempfile.TemporaryDirectory(prefix="mmdm-crt-selftest-") as tmp:
        with open(os.path.join(tmp, "needs-msvcp.exe"), "wb") as handle:
            handle.write(_pe_image(("MSVCP140.dll",)))
        rc, lines = collect(tmp, root, build_dir)
        expected = ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")
        written = sorted(os.path.basename(rel).lower() for rel in common.walk_files(tmp)
                         if rel.lower().endswith(".dll"))
        note(rc == 0 and written == sorted(expected),
             "positive control: collect wrote only the import closure %s" % ", ".join(expected),
             " | ".join(lines[-3:]))
        os.makedirs(os.path.join(tmp, "python"), exist_ok=True)
        shutil.copyfile(os.path.join(crt_dir, "vcruntime140.dll"),
                        os.path.join(tmp, "python", "vcruntime140.dll"))
        rc, lines = check_single_vcruntime(tmp)
        note(rc == 2 and any("vcruntime140.dll" in line for line in lines),
             "counter-evidence 4: two copies with the same name => exactly-one goes red (rc=%d)" % rc)
        rc, lines = dedupe_vcruntime(tmp, prefer_dirs=("",))
        note(rc == 0, "it has to turn green after de-duplication (rc=%d)" % rc)
        for line in lines:
            print("        " + line)
        rc, lines = check_single_vcruntime(tmp)
        note(rc == 0, "recheck: still exactly one copy per name (rc=%d)" % rc)
    if failures:
        print("[FAIL] %d self-proofs do not hold: %s" % (len(failures), "; ".join(failures)))
        return 1
    print("[OK] self-proof: the positive control and all 4 counter-evidence cases hold")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="the app-local VC++ runtime (ticket 04)")
    parser.add_argument("--print-info", action="store_true", help="the candidate table and the verdict (never goes red)")
    parser.add_argument("--collect-into", default=None, metavar="DIR", help="collect into this staging directory (the package root)")
    parser.add_argument("--dedupe", default=None, metavar="DIR",
                        help="de-duplicate the vcruntime files of an already assembled tree")
    parser.add_argument("--self-test", action="store_true", help="positive control plus every counter-evidence case")
    parser.add_argument("--build-dir", default=None,
                        help="the build directory of the exes being packaged (default build/): its CMakeCache.txt names the MSVC tool path")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test(build_dir=args.build_dir)
    if args.print_info:
        print("[INFO] the redistribution conditions and the app-local walkthrough: %s" % common.REDIST_DOC_URL)
        print("[INFO] the redistributable candidate set: %s" % ", ".join(common.CRT_FILES))
        print("[INFO] the toolset version (from %s): %s"
              % (cache_label(args.build_dir), toolset_version(args.build_dir) or "(unreadable)"))
        for label, path in crt_dirs(args.build_dir):
            print("[%s] %s -> %s" % ("OK" if os.path.isdir(path) else "  ", label, path))
        return 0
    if args.dedupe:
        rc, lines = dedupe_vcruntime(args.dedupe, prefer_dirs=("",))
        for line in lines:
            print(line)
        return rc
    if args.collect_into:
        rc, lines = collect(args.collect_into, build_dir=args.build_dir)
        for line in lines:
            print(line)
        return rc
    try:
        crt_dir, label, _cands, toolset = require_crt_dir(args.build_dir)
    except CrtUnavailable as exc:
        print(str(exc))
        return 4
    versions = file_versions(crt_dir)
    rc, lines = check_version_rule(versions, toolset, cache_label(args.build_dir))
    for line in lines:
        print(line)
    print("[INFO] the CRT directory: %s (%s)" % (crt_dir, label))
    return rc


if __name__ == "__main__":
    sys.exit(main())
