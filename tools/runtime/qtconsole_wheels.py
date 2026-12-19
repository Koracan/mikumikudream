import shutil
import sys
import zipfile
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.runtime import python_embed, wheel_cache


WHEELS = {
    "qtconsole": ("5.7.2", 125883, "e1d1f6a792123363626e643a7a4ee561217773571043992693fba7eccfa89f95"),
    "QtPy": ("2.4.3", 95045, "72095afe13673e017946cc258b8d5da43314197b741ed2890e563cf384b51aa1"),
    "traitlets": ("5.16.1", 86211, "f775618166caa0396c8e337099240f2bd3e5e917d203b2e6fbe21a58d3cb1f6b"),
    "pygments": ("2.21.0", 1250147, "2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9"),
    "packaging": ("26.4", 140049, "81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2"),
}
METADATA_DIR_NAME = "qtconsole_metadata"


def stage(package_dir, build_dir):
    target = Path(package_dir) / python_embed.SCRIPTS_DIR_NAME
    metadata_target = target / METADATA_DIR_NAME
    lines = []
    for project, (version, size, digest) in WHEELS.items():
        name = f"{project}-{version}"
        record = {"project": project, "filename": f"{name}-py3-none-any.whl", "size": size, "sha256": digest}
        rc, more, path = wheel_cache.download(record, Path(build_dir) / "qtconsole-wheels")
        lines.extend(more)
        if rc:
            return rc, lines
        with zipfile.ZipFile(path) as wheel:
            wheel.extractall(target)
        info = target / f"{name}.dist-info"
        if not info.is_dir():
            return wheel_cache.EXIT_HASH, lines + [f"[FAIL] Missing distribution metadata for {name} in {target}"]
        metadata_target.mkdir(parents=True, exist_ok=True)
        destination = metadata_target / info.name
        if destination.exists():
            shutil.rmtree(destination)
        shutil.move(str(info), str(destination))
        if (not any(destination.rglob("LICENSE*")) or not (destination / "METADATA").is_file()
                or not (target / project.lower() / "__init__.py").is_file()):
            return wheel_cache.EXIT_HASH, lines + [f"[FAIL] Missing license or module for {name} in {target}"]
    return wheel_cache.EXIT_OK, lines


if __name__ == "__main__":
    build = Path(sys.argv[1])
    rc, messages = stage(build, build)
    print(*messages, sep="\n")
    sys.exit(rc)
