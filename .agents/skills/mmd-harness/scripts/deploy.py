#!/usr/bin/env python3
"""Arm an MMD install with the oracle collector, or restore it byte for byte."""
import argparse
import json
import os
import shutil
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def _find_repo_root():
    path = SCRIPT_DIR
    while True:
        if (os.path.isfile(os.path.join(path, "scripts", "mmd_oracle_collect.py"))
                and os.path.isfile(os.path.join(path, "tools", "common", "hashing.py"))):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            raise RuntimeError("cannot locate the mmdm repository from %s" % SCRIPT_DIR)
        path = parent


REPO_ROOT = _find_repo_root()
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from tools.common import hashing  # noqa: E402

sha256_bytes = hashing.sha256_bytes
sha256_file = hashing.sha256_file

ENV_VAR = "MMDM_MMD_INSTALL"
EXE_CANDIDATES = [
    "MikuMikuDance_CHS.exe",
    "MikuMikuDance.exe",
    "MikuMikuDance_CHT.exe",
    "MikuMikuDance_Console.exe",
]
SCRIPTS_DIRNAME = "mmdbridge_scripts"
SETTINGS_DIRNAME = "mmdbridge_settings"
OUT_DIRNAME = "out"
HASHING_FILENAME = "hashing.py"
COLLECTOR_FILENAME = "mmd_oracle_collect.py"
CONFIG_FILENAME = "mmd_oracle_collect.config.json"
INVOCATION_SETTINGS = ("ScriptName", "StartFrame", "EndFrame", "ScriptCallSetting", "ExportFPS")
GUARD_SUFFIXES = (".avi",)
GUARD_SIZE_CAP = 64 << 20
WATCH_FILE_CAP = 20000
STATE_DIRNAME = ".mmd-harness-state"

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_INSTALL = 2


class InstallError(RuntimeError):
    pass


class DeployError(RuntimeError):
    pass


def _is_file(path):
    try:
        with open(path, "rb") as handle:
            handle.read(1)
        return True
    except OSError:
        return False


def _is_dir(path):
    try:
        os.listdir(path)
        return True
    except OSError:
        return False


class MmdInstall:

    def __init__(self, root, exe_name=None):
        self.root = os.path.abspath(root)
        self.exe_name = exe_name or self._pick_exe()

    def _pick_exe(self):
        for name in EXE_CANDIDATES:
            if _is_file(os.path.join(self.root, name)):
                return name
        return EXE_CANDIDATES[0]

    @property
    def exe(self):
        return os.path.join(self.root, self.exe_name)

    @property
    def scripts(self):
        return os.path.join(self.root, SCRIPTS_DIRNAME)

    @property
    def settings(self):
        return os.path.join(self.root, SETTINGS_DIRNAME)

    @property
    def settings_ini(self):
        return os.path.join(self.settings, self.exe_name + ".ini")

    @property
    def out(self):
        return os.path.join(self.root, OUT_DIRNAME)

    def problems(self):
        bad = []
        if not _is_dir(self.root):
            bad.append("%s is not a readable directory" % self.root)
            return bad
        if not _is_file(self.exe):
            present = [name for name in EXE_CANDIDATES
                       if _is_file(os.path.join(self.root, name))]
            bad.append("no executable: none of %s is in %s"
                       % (", ".join(EXE_CANDIDATES), self.root)
                       if not present else
                       "%s exists but has no %s" % (self.root, self.exe_name))
        if not _is_file(os.path.join(self.root, "d3d9.dll")):
            bad.append("no d3d9.dll: %s is not an MMDBridge install (its hook lives in that file)"
                       % self.root)
        if not _is_dir(self.scripts):
            bad.append("no %s/: the MMDBridge capture script directory is not there" % SCRIPTS_DIRNAME)
        return bad

    def deploy_problems(self):
        bad = list(self.problems())
        if _is_dir(self.root) and not _is_file(self.settings_ini):
            bad.append("no plugin setting %s: this MMD has never run the MMDBridge plugin, so the "
                       "collector ScriptName cannot be registered (open MMD -> MMDBridge -> plugin "
                       "settings once by hand first)" % self.settings_ini)
        return bad

    def identity(self):
        ident = {"root": self.root, "exe_name": self.exe_name,
                 "exe_path": self.exe, "d3d9_path": os.path.join(self.root, "d3d9.dll")}
        for key, path in (("exe_sha256", ident["exe_path"]),
                          ("mmdbridge_d3d9_sha256", ident["d3d9_path"])):
            try:
                ident[key] = sha256_file(path)
            except OSError:
                ident[key] = None
        return ident


def resolve_install(path=None):
    explicit = path or os.environ.get(ENV_VAR) or None
    if not explicit:
        raise InstallError("no MMD install given: pass --install <MMD dir> or set %s (no path was guessed)"
                           % ENV_VAR)
    install = MmdInstall(explicit)
    bad = install.problems()
    if bad:
        raise InstallError("the MMD install %s is unusable:\n  - %s" % (explicit, "\n  - ".join(bad)))
    return install


def ini_codec(data):
    if data[:2] == b"\xff\xfe":
        return "utf-16", "utf-16"
    return "utf-16-le", "utf-16-le"


def patch_plugin_ini(data, settings, required=INVOCATION_SETTINGS):
    dec, enc = ini_codec(data)
    text = data.decode(dec)
    out, in_settings, seen = [], False, set()
    for line in text.split("\r\n"):
        if line.startswith("[") and line.endswith("]"):
            in_settings = (line == "[Settings]")
            out.append(line)
            continue
        if in_settings and "=" in line:
            key = line.split("=", 1)[0]
            if key in settings:
                out.append("%s=%s" % (key, settings[key]))
                seen.add(key)
                continue
        out.append(line)
    missing = [key for key in required if key not in seen]
    if missing:
        raise DeployError("the [Settings] of the plugin ini lacks these keys: %s -- not writing "
                          "(was MMDBridge ever configured?)" % ", ".join(missing))
    return "\r\n".join(out).encode(enc)


def collector_config(output_dir, sample, model, motion, physics):
    return {
        "output_dir": os.path.abspath(output_dir),
        "sample": sample,
        "model_path": os.path.abspath(model),
        "motion_path": os.path.abspath(motion),
        "objects": [0],
        "bones": "all",
        "matrix_layout": "dump_bones",
        "vertices": "none",
        "vertex_buffers": "all",
        "switches": {
            "physics_enabled": physics == "on",
            "morph_weights": 0,
            "ik_tracks": "untouched",
        },
        "physics_reset": True,
    }


def config_bytes(config):
    return json.dumps(config, ensure_ascii=False, indent=2).encode("utf-8")


class Deployment:

    def __init__(self, install, work_dir, log=print):
        self.install = install
        self.work_dir = os.path.abspath(work_dir)
        self.log = log
        self.state_dir = os.path.join(self.work_dir, STATE_DIRNAME)
        self.backup_dir = os.path.join(self.state_dir, "backup")
        self.manifest_path = os.path.join(self.state_dir, "manifest.json")

    def _watch_dirs(self):
        root = self.install.root
        return [(root, False), (self.install.out, False),
                (os.path.join(root, "bak"), True),
                (os.path.join(root, "UserFile"), True),
                (os.path.join(root, "proj"), True)]

    def snapshot(self):
        if os.path.exists(self.state_dir):
            raise DeployError("the work directory is already armed (%s exists); restore it first"
                              % self.state_dir)
        os.makedirs(self.backup_dir)
        manifest = {
            "install_root": self.install.root,
            "exe_name": self.install.exe_name,
            "trees": [],
            "files": {},
            "dirs_before": [],
            "guarded": {},
            "watch": {},
            "watch_capped": False,
            "watch_dirs": [[path, bool(recursive)] for path, recursive in self._watch_dirs()],
        }
        counter = [0]

        def stash(blob):
            name = "%04d.bin" % counter[0]
            counter[0] += 1
            with open(os.path.join(self.backup_dir, name), "wb") as handle:
                handle.write(blob)
            return name

        for tree in (self.install.scripts, self.install.settings):
            if not _is_dir(tree):
                manifest["trees"].append({"path": tree, "existed": False})
                continue
            manifest["trees"].append({"path": tree, "existed": True})
            for base, dirs, files in os.walk(tree):
                for name in dirs:
                    manifest["dirs_before"].append(os.path.join(base, name))
                for name in files:
                    full = os.path.join(base, name)
                    with open(full, "rb") as handle:
                        manifest["files"][full] = stash(handle.read())

        capped = False
        for path, recursive in self._watch_dirs():
            if not _is_dir(path):
                continue
            for base, dirs, files in os.walk(path):
                if not recursive:
                    dirs[:] = []
                for name in files:
                    if len(manifest["watch"]) >= WATCH_FILE_CAP:
                        capped = True
                        break
                    full = os.path.join(base, name)
                    try:
                        st = os.stat(full)
                    except OSError:
                        continue
                    manifest["watch"][full] = [st.st_size, st.st_mtime_ns]
                if capped:
                    break
            if capped:
                break
        manifest["watch_capped"] = capped

        for base, dirs, files in os.walk(self.install.root):
            for name in files:
                if not name.lower().endswith(GUARD_SUFFIXES):
                    continue
                full = os.path.join(base, name)
                try:
                    size = os.path.getsize(full)
                except OSError:
                    continue
                if size > GUARD_SIZE_CAP:
                    manifest["guarded"][full] = {"backup": None, "size": size,
                                                  "sha256": sha256_file(full)}
                    self.log("guarded AVI over %d bytes, hash only: %s (%d bytes)"
                             % (GUARD_SIZE_CAP, full, size))
                    continue
                with open(full, "rb") as handle:
                    blob = handle.read()
                manifest["guarded"][full] = {"backup": stash(blob), "size": len(blob),
                                              "sha256": sha256_bytes(blob)}

        with open(self.manifest_path, "w", encoding="utf-8") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        return manifest

    def replace(self, path, data):
        with open(path, "wb") as handle:
            handle.write(data)
        self.log("installed %s (%d bytes, sha256 %s)"
                 % (path, len(data), sha256_bytes(data)[:16]))
        return path

    def _backup(self, name):
        with open(os.path.join(self.backup_dir, name), "rb") as handle:
            return handle.read()

    def restore(self):
        if not os.path.isfile(self.manifest_path):
            raise DeployError("no armed state in %s (expected %s)"
                              % (self.work_dir, self.manifest_path))
        with open(self.manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
        root = os.path.abspath(manifest["install_root"])
        if root != self.install.root:
            raise DeployError("the armed state belongs to %s, not %s" % (root, self.install.root))

        original_files = manifest["files"]
        dirs_before = set(manifest["dirs_before"])
        restored, removed, guarded_restored = [], [], []

        for tree in manifest["trees"]:
            tree_path = tree["path"]
            if not tree["existed"] or not _is_dir(tree_path):
                continue
            for base, dirs, files in os.walk(tree_path, topdown=False):
                for name in files:
                    full = os.path.join(base, name)
                    if full in original_files:
                        blob = self._backup(original_files[full])
                        try:
                            with open(full, "rb") as handle:
                                current = handle.read()
                        except OSError:
                            current = None
                        if current != blob:
                            with open(full, "wb") as handle:
                                handle.write(blob)
                            restored.append(full)
                    else:
                        try:
                            os.remove(full)
                            removed.append(full)
                        except OSError:
                            pass
                for name in dirs:
                    full = os.path.join(base, name)
                    if full not in dirs_before:
                        try:
                            if not os.listdir(full):
                                os.rmdir(full)
                                removed.append(full)
                        except OSError:
                            pass

        watch = manifest["watch"]
        for path, recursive in manifest["watch_dirs"]:
            if not _is_dir(path):
                continue
            for base, dirs, files in os.walk(path):
                if not recursive:
                    dirs[:] = []
                for name in files:
                    full = os.path.join(base, name)
                    if full not in watch and os.path.isfile(full):
                        try:
                            os.remove(full)
                            removed.append(full)
                        except OSError:
                            pass

        for path, meta in manifest["guarded"].items():
            if meta["backup"] is None:
                continue
            blob = self._backup(meta["backup"])
            try:
                with open(path, "rb") as handle:
                    current = handle.read()
            except OSError:
                current = None
            if current != blob:
                with open(path, "wb") as handle:
                    handle.write(blob)
                guarded_restored.append(path)

        issues = self._verify(manifest)
        self.log("restored %d files, removed %d new files, returned %d guarded files"
                 % (len(restored), len(removed), len(guarded_restored)))
        if issues:
            for issue in issues:
                self.log("[RED] %s" % issue)
            self.log("the install is NOT verified clean (%d problems); state kept at %s"
                     % (len(issues), self.state_dir))
        else:
            self.log("the install was restored byte for byte")
            shutil.rmtree(self.state_dir, ignore_errors=True)
        return {"restored": restored, "removed": removed,
                "guarded_restored": guarded_restored, "issues": issues}

    def _verify(self, manifest):
        issues = []
        original_files = manifest["files"]
        for full, backup_name in original_files.items():
            blob = self._backup(backup_name)
            try:
                with open(full, "rb") as handle:
                    current = handle.read()
            except OSError:
                current = None
            if current != blob:
                issues.append("not restored: %s" % full)
        for tree in manifest["trees"]:
            if not tree["existed"]:
                continue
            tree_path = tree["path"]
            if not _is_dir(tree_path):
                issues.append("snapshot tree missing: %s" % tree_path)
                continue
            for base, dirs, files in os.walk(tree_path):
                for name in files:
                    full = os.path.join(base, name)
                    if full not in original_files:
                        issues.append("extra file left in snapshot tree: %s" % full)
        for path, meta in manifest["guarded"].items():
            if meta["backup"] is None:
                try:
                    digest = sha256_file(path) if _is_file(path) else None
                except OSError:
                    digest = None
                if digest != meta["sha256"]:
                    issues.append("guarded file over size cap cannot be restored: %s" % path)
                continue
            blob = self._backup(meta["backup"])
            try:
                with open(path, "rb") as handle:
                    current = handle.read()
            except OSError:
                current = None
            if current != blob:
                issues.append("guarded file not restored: %s" % path)
        for path, recursive in manifest["watch_dirs"]:
            if not _is_dir(path):
                continue
            for base, dirs, files in os.walk(path):
                if not recursive:
                    dirs[:] = []
                for name in files:
                    full = os.path.join(base, name)
                    if full not in manifest["watch"]:
                        issues.append("new file left after restore: %s" % full)
        for full, meta in manifest["watch"].items():
            if full in manifest["guarded"]:
                continue
            if not os.path.exists(full):
                issues.append("watched file disappeared and cannot be restored: %s" % full)
                continue
            try:
                st = os.stat(full)
            except OSError:
                issues.append("watched file unreadable: %s" % full)
                continue
            if [st.st_size, st.st_mtime_ns] != list(meta):
                issues.append("watched file changed (not guarded by suffix): %s" % full)
        return issues


def _deploy(install, deployment, args, model_path, motion_path, log):
    collector_src = os.path.join(REPO_ROOT, "scripts", COLLECTOR_FILENAME)
    hashing_src = os.path.join(REPO_ROOT, "tools", "common", HASHING_FILENAME)
    for path in (collector_src, hashing_src):
        if not os.path.isfile(path):
            raise DeployError("repository file missing: %s" % path)
    deployment.snapshot()
    try:
        with open(collector_src, "rb") as handle:
            collector_blob = handle.read()
        deployed_collector = os.path.join(install.scripts, COLLECTOR_FILENAME)
        deployment.replace(deployed_collector, collector_blob)
        with open(hashing_src, "rb") as handle:
            hashing_blob = handle.read()
        deployment.replace(os.path.join(install.scripts, HASHING_FILENAME), hashing_blob)
        source_sha = sha256_bytes(collector_blob)
        deployed_sha = sha256_file(deployed_collector)
        if source_sha != deployed_sha:
            raise DeployError("deployed collector and repository copy disagree on sha256 (%s != %s)"
                              % (deployed_sha, source_sha))
        log("collector deployed and verified (sha256 %s)" % source_sha)
        sample = os.path.basename(deployment.work_dir.rstrip("/\\")) or "capture"
        config = collector_config(deployment.work_dir, sample, model_path, motion_path, args.physics)
        deployment.replace(os.path.join(install.scripts, CONFIG_FILENAME), config_bytes(config))
        with open(install.settings_ini, "rb") as handle:
            ini_before = handle.read()
        patched = patch_plugin_ini(ini_before, {
            "ScriptName": COLLECTOR_FILENAME,
            "StartFrame": str(args.start),
            "EndFrame": str(args.end),
            "ScriptCallSetting": "1",
            "ExportFPS": str(args.fps),
        })
        deployment.replace(install.settings_ini, patched)
        plan = {
            "install_root": install.root,
            "exe": install.exe,
            "work_dir": deployment.work_dir,
            "model": model_path,
            "motion": motion_path,
            "project": bool(getattr(args, "project", None)),
            "physics": args.physics,
            "start": int(args.start),
            "end": int(args.end),
            "fps": int(args.fps),
        }
        plan_path = os.path.join(deployment.state_dir, "plan.json")
        with open(plan_path, "w", encoding="utf-8") as handle:
            json.dump(plan, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except Exception:
        deployment.restore()
        raise


def cmd_arm(args):
    if args.project and (args.model or args.motion):
        print("[RED] --project cannot be combined with --model / --motion")
        return EXIT_FAIL
    if not args.project and (not args.model or not args.motion):
        print("[RED] give --model and --motion, or give --project")
        return EXIT_FAIL
    given = ([(args.project, "project")] if args.project
             else [(args.model, "model"), (args.motion, "motion")])
    for path, flag in given:
        if not os.path.isfile(path):
            print("[RED] there is no %s file: %s" % (flag, path))
            return EXIT_FAIL
    try:
        install = resolve_install(args.install)
    except InstallError as exc:
        print("[RED] %s" % exc)
        return EXIT_INSTALL
    bad = install.deploy_problems()
    if bad:
        print("[RED] this MMD install cannot take the deployment:\n  - %s" % "\n  - ".join(bad))
        return EXIT_INSTALL
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    log = lambda message: print("[deploy] %s" % message, flush=True)
    deployment = Deployment(install, out, log)
    project = os.path.abspath(args.project) if args.project else None
    model = project or os.path.abspath(args.model)
    motion = project or os.path.abspath(args.motion)
    try:
        _deploy(install, deployment, args, model, motion, log)
    except (DeployError, OSError, ValueError) as exc:
        print("[RED] %s" % exc)
        return EXIT_FAIL
    ident = install.identity()
    log("install: %s" % install.root)
    log("exe: %s" % install.exe)
    log("identity: exe_sha256=%s d3d9_sha256=%s"
        % (ident.get("exe_sha256"), ident.get("mmdbridge_d3d9_sha256")))
    log("armed: work_dir=%s frames=%d..%d fps=%d physics=%s"
        % (out, args.start, args.end, args.fps, args.physics))
    log("restore with: deploy.py restore --install %s --out %s" % (install.root, out))
    return EXIT_OK


def cmd_restore(args):
    try:
        install = resolve_install(args.install)
    except InstallError as exc:
        print("[RED] %s" % exc)
        return EXIT_INSTALL
    out = os.path.abspath(args.out)
    log = lambda message: print("[deploy] %s" % message, flush=True)
    deployment = Deployment(install, out, log)
    try:
        result = deployment.restore()
    except (DeployError, OSError, ValueError) as exc:
        print("[RED] %s" % exc)
        return EXIT_FAIL
    return EXIT_OK if not result["issues"] else EXIT_FAIL


def build_parser():
    parser = argparse.ArgumentParser(
        prog="deploy.py",
        description="arm an MMD install with the oracle collector, or restore it byte for byte")
    sub = parser.add_subparsers(dest="cmd", required=True)

    arm = sub.add_parser("arm", help="snapshot the install, install the collector, patch the plugin ini")
    arm.add_argument("--install", default=None,
                     help="MMD install directory (or set %s); never guessed" % ENV_VAR)
    arm.add_argument("--out", required=True, help="work directory for arm state and collector output")
    arm.add_argument("--model", default=None)
    arm.add_argument("--motion", default=None)
    arm.add_argument("--project", default=None,
                     help="open this .pmm via the project command instead of a model + motion pair")
    arm.add_argument("--physics", choices=["on", "off"], default="on")
    arm.add_argument("--start", type=int, default=0)
    arm.add_argument("--end", type=int, default=30)
    arm.add_argument("--fps", type=int, default=30)
    arm.set_defaults(fn=cmd_arm)

    restore = sub.add_parser("restore", help="restore the install to the armed snapshot and verify")
    restore.add_argument("--install", default=None,
                         help="MMD install directory (or set %s)" % ENV_VAR)
    restore.add_argument("--out", required=True, help="work directory passed to arm")
    restore.set_defaults(fn=cmd_restore)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
