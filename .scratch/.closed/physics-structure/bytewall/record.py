#!/usr/bin/env python3
"""物理字节墙（只在这次重构期间用；住 .scratch，不进仓库）。

用法：
  python record.py --exe build/mmdm.exe --record .scratch/physics-structure/bytewall/baseline-<标签>.txt [--with-real]
  python record.py --exe build/mmdm.exe --check  .scratch/physics-structure/bytewall/baseline-<标签>.txt [--with-real]

设计要点：
  * 每条用例是一个"输入 -> 一串产物"的映射，摘要按用例逐条记录，check 时能指出**哪一条**变了（不是只说"变了"）。
  * 文本产物（json/jsonl/日志）先归一化：把仓库根与工作目录替换成 <ROOT>/<WORK>，否则换一台机器就会无谓变红。
  * 真资产用例（.dsh 下的 miku + lamb/bow）是可选臂：缺资产时**跳过并说明**，不静默、也不红。
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
TEXT_EXT = (".json", ".jsonl", ".txt", ".csv", ".log", ".md")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm(data: bytes, subs) -> bytes:
    # **长的先换**：工作目录在仓库根里面（work 以 ROOT 开头），先换 ROOT 就把 work 这个名字抹掉了，
    # 于是产物里剩下的绝对路径带着工作目录名 -> 换个 --work 就无谓变红（判官 2026-10-03 在
    # report/bake-real/h1-replay 上撞到的正是这个：那一份产物里带 manifest 的绝对路径）。
    # 先换 work 再换 ROOT 是严格的更一般做法：只含 ROOT 的文本一个字节都不变。
    for needle, placeholder in sorted(subs, key=lambda pair: -len(pair[0])):
        if not needle:
            continue
        # 三种写法都要换：原样（\ 分隔）、正斜杠（/），以及 **JSON 转义过的双反斜杠**（\\）——
        # 产物里把绝对路径当 JSON 字符串写出来时就是第三种（report 的 manifest_path 正是这样），
        # 漏掉它，换个 --work 就会无谓变红（判官 2026-10-03 在 report/bake-real/h1-replay 上撞到）。
        forms = (needle, needle.replace("\\", "/"), needle.replace("\\", "\\\\"))
        for form in forms:
            data = data.replace(form.encode("utf-8"), placeholder.encode("utf-8"))
    return data


def digest(path: str, subs) -> str:
    with open(path, "rb") as handle:
        data = handle.read()
    if path.lower().endswith(TEXT_EXT):
        data = norm(data, subs)
    return sha256_bytes(data)


def run(exe, argv, cwd, env):
    started = time.time()
    proc = subprocess.run([exe] + argv, cwd=cwd, env=env, capture_output=True)
    return proc, time.time() - started


def cases(work, with_real):
    fixture_dir = os.path.join(ROOT, "assets", "fixtures")
    pendulum_model = os.path.join(fixture_dir, "single-joint-pendulum.pmx")
    pendulum_motion = os.path.join(fixture_dir, "single-joint-pendulum.vmd")
    out = []

    for scene in ("three-modes", "clamp", "extremes", "chain-clean", "pendulum-static", "collision-demo"):
        target = os.path.join(work, "probe-%s.json" % scene)
        out.append(dict(name="probe/synthetic:" + scene,
                        argv=["physics_probe", "--synthetic", scene, "--frames", "240", "--bones", "0",
                              "--output", target],
                        files=[target], stdout=False))

    out.append(dict(name="selftest", argv=["physics_selftest"], files=[], stdout=True))

    for profile in ("none", "stable"):
        target = os.path.join(work, "dump-pendulum-%s.jsonl" % profile)
        argv = ["dump_bones", "--model", pendulum_model, "--motion", pendulum_motion,
                "--start", "0", "--end", "40", "--output", target]
        if profile != "none":
            argv += ["--profile", profile, "--substeps", "2"]
        out.append(dict(name="dump/fixture-pendulum/profile=" + profile, argv=argv, files=[target], stdout=False))

    # 「有 profile、不给 --substeps」这条路：默认 N 由 profile 自己决定（T04 改的正是它）。
    # 旧的墙里每条带 profile 的用例都**显式**给 --substeps ⇒ 这种"默认值分岔"在墙上天生看不见：
    # T04 落地后墙曾经仍然是 17/0，而语义已经变了。这条用例补上那个缺口（判官 2026-10-03 加）。
    default_target = os.path.join(work, "dump-pendulum-stable-defaultN.jsonl")
    out.append(dict(name="dump/fixture-pendulum/profile=stable-defaultN",
                    argv=["dump_bones", "--model", pendulum_model, "--motion", pendulum_motion,
                          "--start", "0", "--end", "40", "--output", default_target, "--profile", "stable"],
                    files=[default_target], stdout=False))

    bake_dir = os.path.join(work, "bake-fixture")
    gt = os.path.join(work, "bake-fixture-truth.jsonl")
    out.append(dict(name="bake/fixture-pendulum/stable",
                    argv=["bake", "--model", pendulum_model, "--motion", pendulum_motion,
                          "--output-dir", bake_dir, "--start", "0", "--end", "40",
                          "--physics", "on", "--profile", "stable", "--substeps", "2",
                          "--ground-truth", gt],
                    files=[gt, os.path.join(bake_dir, "single-joint-pendulum_baked.vmd"),
                           os.path.join(bake_dir, "manifest.json")], stdout=False))

    if with_real:
        miku = os.path.join(ROOT, ".dsh", "tda", "miku.pmx")
        bow = os.path.join(ROOT, ".dsh", "tmp", "bow.vmd")
        if os.path.isfile(miku) and os.path.isfile(bow):
            for profile in ("none", "stable"):
                target = os.path.join(work, "dump-miku-bow-%s.jsonl" % profile)
                argv = ["dump_bones", "--model", miku, "--motion", bow, "--start", "0", "--end", "120",
                        "--output", target]
                if profile != "none":
                    argv += ["--profile", profile, "--substeps", "2"]
                out.append(dict(name="dump/real-miku-bow/profile=" + profile, argv=argv, files=[target],
                                stdout=False))
            real_bake = os.path.join(work, "bake-real")
            real_gt = os.path.join(work, "bake-real-truth.jsonl")
            out.append(dict(name="bake/real-miku-bow/stable",
                            argv=["bake", "--model", miku, "--motion", bow, "--output-dir", real_bake,
                                  "--start", "0", "--end", "60", "--physics", "on", "--profile", "stable",
                                  "--substeps", "2", "--ground-truth", real_gt],
                            files=[real_gt, os.path.join(real_bake, "miku_baked.vmd"),
                                   os.path.join(real_bake, "manifest.json")], stdout=False))
            # h1 的反推原先不在墙上：report --h1 是 H1 的**唯一**入口（report_operator.cpp:630），
            # 而墙里没有 report 用例（判官 2026-10-03 在 T15 复核时发现这个覆盖缺口）。用 replay 模式是
            # 因为它 rc=0（stability 模式这条真资产路径 H1 FAIL ⇒ 每次 rc=1，会把"退出码"读成坏消息）。
            # 分辨力有据：把 src/physics/math.h 的乘积顺序改成 ry*rz*rx 重编，这一份输出与干净的那份
            # 在 max_penetration_depth 上不等（0.0330048986 vs 0.0332820676）。
            h1_target = os.path.join(work, "h1-real-replay.json")
            out.append(dict(name="report/bake-real/h1-replay",
                            argv=["report", "--artifacts", os.path.join(real_bake, "manifest.json"),
                                  "--h1-mode", "replay", "--output", h1_target],
                            files=[h1_target], stdout=False))
            # 探针**带动作**这条路（判据 A 的产物那一半）：T13 之前探针没有 --motion/--ground-truth，
            # 而墙上 6 条 probe 用例全是 --synthetic（没有动作）—— 在合成场景上"有没有姿态通道"逐位相同
            # （求值器发布的也是静置姿态），所以那 6 条对这次改动**天生看不见**。这一条把"探针与 bake 是
            # 同一个世界"放到字节上：分辨力有据 —— 把探针的 drive_frame 掐掉（判官活体反证）这一条就变，
            # 其余 19 条一条不变。
            probe_real_json = os.path.join(work, "probe-real-miku-bow.json")
            probe_real_gt = os.path.join(work, "probe-real-miku-bow-gt.jsonl")
            out.append(dict(name="probe/real-miku-bow/stable",
                            argv=["physics_probe", "--model", miku, "--motion", bow,
                                  "--profile", "stable", "--substeps", "2", "--start", "0", "--frames", "121",
                                  "--output", probe_real_json, "--ground-truth", probe_real_gt],
                            files=[probe_real_json, probe_real_gt], stdout=False))
    return out


def measure(exe, case, work, subs, env):
    for path in case["files"]:
        if os.path.exists(path):
            os.remove(path)
    proc, seconds = run(exe, case["argv"], ROOT, env)
    entries = []
    if case.get("stdout"):
        entries.append(("stdout", sha256_bytes(norm(proc.stdout, subs))))
    for path in case["files"]:
        if os.path.exists(path):
            entries.append((os.path.relpath(path, work), digest(path, subs)))
        else:
            entries.append((os.path.relpath(path, work), "<MISSING>"))
    return dict(name=case["name"], rc=proc.returncode, seconds=round(seconds, 2),
                entries=[list(e) for e in entries],
                stderr_tail=proc.stderr.decode("utf-8", "replace")[-200:] if proc.returncode else "")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True)
    parser.add_argument("--record")
    parser.add_argument("--check")
    parser.add_argument("--work", default=os.path.join(ROOT, ".dsh", "tmp", "bytewall"))
    parser.add_argument("--with-real", action="store_true")
    parser.add_argument("--label", default="")
    args = parser.parse_args()

    exe = os.path.abspath(args.exe)
    if not os.path.isfile(exe):
        print("[FAIL] exe 不存在: %s" % exe)
        return 2
    work = os.path.abspath(args.work)
    os.makedirs(work, exist_ok=True)
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    # 让"具名 profile"在**任何布局下**都解析到同一份文件：否则被测 exe 放在别处（例如修前那份在
    # .dsh/tmp/hang/bin/）会因为 ../profiles/ 找不到而回退内置默认，产物里的 profile 身份字段就与
    # 物理无关地变红——那会让这堵墙喊狼来了。
    profiles_dir = os.path.join(ROOT, "profiles")
    env["MMDM_PROFILES_DIR"] = profiles_dir
    subs = [(ROOT, "<ROOT>"), (work, "<WORK>")]

    exe_sha = digest(exe, [])
    live = {}
    for case in cases(work, args.with_real):
        result = measure(exe, case, work, subs, env)
        live[result["name"]] = result
        print("[MEASURE] %-42s rc=%d %5.2fs" % (result["name"], result["rc"], result["seconds"]))

    if args.record:
        with open(args.record, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("# physics byte wall\n")
            handle.write("# exe %s sha256 %s\n" % (os.path.relpath(exe, ROOT).replace(os.sep, "/"), exe_sha))
            handle.write("# label %s with-real=%d\n" % (args.label or os.path.basename(exe), int(args.with_real)))
            handle.write("# profiles-dir %s\n" % os.path.relpath(profiles_dir, ROOT).replace(os.sep, "/"))
            for name in sorted(live):
                for path, value in live[name]["entries"]:
                    handle.write("%s\t%s\t%s\n" % (name, path, value))
                if live[name]["rc"] != 0:
                    handle.write("%s\t$rc\t%d\n" % (name, live[name]["rc"]))
        print("[RECORD] %s（%d 条用例）" % (args.record, len(live)))
        return 0

    baseline = {}
    order = []
    header = {}
    with open(args.check, encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if line.startswith("# exe "):
                header["exe"] = line.split("sha256 ")[-1]
                continue
            if line.startswith("#") or not line:
                continue
            name, path, value = line.split("\t")
            baseline.setdefault(name, []).append((path, value))
            if name not in order:
                order.append(name)

    missing = [n for n in order if n not in live]
    extra = [n for n in sorted(live) if n not in baseline]
    if missing:
        print("[SKIP] 基线里有、这一次没跑的用例（多半是缺真资产）：%s" % ", ".join(missing))
    if extra:
        print("[SKIP] 这一次跑了、基线里没有的用例：%s" % ", ".join(extra))

    stale = header.get("exe") not in (None, exe_sha)
    if stale:
        print("[INFO] 基线是另一个 exe 记的（%s vs 现在 %s）—— 逐条比较仍然有效" % (header.get("exe", "?")[:12], exe_sha[:12]))

    bad = 0
    compared = 0
    for name in order:
        if name not in live:
            continue
        want = dict(baseline[name])
        got = {path: value for path, value in live[name]["entries"]}
        if live[name]["rc"] != 0 and want.get("$rc") != str(live[name]["rc"]):
            print("[FAIL] %-42s 退出码 %d（基线 %s）" % (name, live[name]["rc"], want.get("$rc", "0")))
            bad += 1
            continue
        for path in sorted(set(want) | set(got)):
            compared += 1
            if want.get(path) != got.get(path):
                print("[FAIL] %-42s %-34s %s -> %s" % (name, path, str(want.get(path))[:12], str(got.get(path))[:12]))
                bad += 1
    print("[CHECK] 比较 %d 条产物，%d 条不同；exe sha256 %s" % (compared, bad, exe_sha[:12]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
