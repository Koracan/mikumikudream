"""Wall clock of the vcvars capture: cold (no cached environment) vs hot (cache hit).

usage: vcvars_cost.py <machine-cache dir> <cold|hot>
The cache directory is moved with MMDM_MACHINE_CACHE, so the real machine cache is untouched.
One measurement per process: the Toolchain object remembers the environment in memory.
"""
import os
import sys
import time

WT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(WT, "tools"))


def main(argv):
    cache_dir, mode = os.path.abspath(argv[0]), argv[1]
    os.environ["MMDM_MACHINE_CACHE"] = cache_dir
    import cmake_driver
    tool = cmake_driver.toolchain(os.environ)
    if mode == "cold":
        try:
            os.unlink(tool._cache_file())
        except OSError:
            pass
    started = time.perf_counter()
    env = tool.environment()
    elapsed = time.perf_counter() - started
    print("%s: %.3f s  (PATH entries %d, INCLUDE %d chars)  cache=%s"
          % (mode, elapsed, len(env.get("PATH", "").split(";")), len(env.get("INCLUDE", "")),
             tool._cache_file()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
