#!/usr/bin/env python3
"""票 08（t08b）的端到端验收驱动：一条命令跑完「模型 + 动作 -> bake -> export_abc -> 一份 manifest.json」。

它**不是**测试（tests/test_08_e2e.py 才是），而是把票面的验收命令固定下来：

  1. mmdm bake        model + motion -> <out>/bake/<stem>_baked.vmd + <out>/bake/manifest.json
  2. mmdm export_abc  model + motion -> <out>/mesh.abc               + <out>/abc.manifest.json
  3. mmdm report --compose <out>/manifest.json --from <step1>,<step2>
        上游各自写在自己目录里的 manifest 合成**一份**覆盖全部输入/输出的 manifest（plan §6.1 全字段）；
        每条路径重定位成「相对新 manifest 自己的目录」的相对路径，且逐条重新哈希校验。
  4. mmdm report --verify <out>/manifest.json    **在一个空的、别的 cwd 里**跑：
        只有相对路径 + 「manifest 目录优先、cwd 兜底」的解析顺序才能通过。
  5. mmdm report --artifacts <out>/manifest.json --output <out>/report.json
        H1 稳定性统计与判定（从产物重算）+ H2 的执行状态（h2.json 不存在时必须 NOT_EXECUTED）。

退出码：0 = 每一步都通过且判定成立；1 = 有步骤失败；2 = 环境问题（找不到 mmdm 等）。
stdout 最后一行是机器可读的一份 JSON 摘要（--json <path> 可同时落盘）。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_TESTS = os.path.join(ROOT, "tests")
for _path in (HERE, _TESTS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）
import tmp_root  # noqa: E402 —— 测试临时目录的唯一实现（tests/tmp_root.py），默认落点读它
DEFAULT_MMDM = os.path.join(ROOT, "build", "mmdm.exe")
MANIFEST_SECTIONS = ["tool", "bullet", "conventions", "timeline", "physics", "inputs", "outputs", "operators"]


sha256_of = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def run(argv, cwd):
    proc = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mmdm", default=DEFAULT_MMDM, help="mmdm.exe (default <repo>/build/mmdm.exe)")
    parser.add_argument("--out", default=tmp_root.tmp_dir("t08-e2e"),
                        help="working directory for the whole run (wiped first)")
    parser.add_argument("--json", default=None, help="also write the machine-readable summary here")
    parser.add_argument("--fixture", default="single-body-drop", help="assets/fixtures/<name>.{pmx,vmd}")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--end", type=int, default=30)
    parser.add_argument("--profile", default="stable")
    parser.add_argument("--substeps", default="2")
    args = parser.parse_args(argv)

    mmdm = os.path.abspath(args.mmdm)
    if not os.path.isfile(mmdm):
        print("[FAIL] mmdm not found: %s (run mise run build first)" % mmdm, file=sys.stderr)
        return 2

    out = os.path.abspath(args.out)
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    elsewhere = os.path.join(out, "elsewhere")   # 空的、与产物无关的 cwd，专门用来证明 --verify 不靠 cwd
    os.makedirs(elsewhere)

    model = os.path.join(ROOT, "assets", "fixtures", args.fixture + ".pmx")
    motion = os.path.join(ROOT, "assets", "fixtures", args.fixture + ".vmd")
    for path in (model, motion):
        if not os.path.isfile(path):
            print("[FAIL] fixture not found: %s" % path, file=sys.stderr)
            return 2

    bake_dir = os.path.join(out, "bake")
    os.makedirs(bake_dir)
    abc_manifest = os.path.join(out, "abc.manifest.json")
    composed = os.path.join(out, "manifest.json")
    report = os.path.join(out, "report.json")
    replay_report = os.path.join(out, "report-replay.json")
    span = ["--start", str(args.start), "--end", str(args.end), "--profile", args.profile,
            "--substeps", args.substeps]

    steps = []

    def step(name, argv, cwd=ROOT):
        proc = run(argv, cwd)
        record = {"name": name, "rc": proc.returncode, "cwd": cwd, "command": argv,
                  "stdout_tail": proc.stdout.strip().splitlines()[-6:],
                  "stderr_tail": proc.stderr.strip().splitlines()[-6:]}
        steps.append(record)
        return proc

    bake = step("bake", [mmdm, "bake", "--model", model, "--motion", motion, "--output-dir", bake_dir] + span)
    abc = step("export_abc", [mmdm, "export_abc", "--model", model, "--motion", motion,
                              "--output", os.path.join(out, "mesh.abc"), "--manifest", abc_manifest] + span)
    compose = step("compose", [mmdm, "report", "--compose", composed, "--from",
                               os.path.join(bake_dir, "manifest.json") + "," + abc_manifest,
                               "--format", "json"])
    # --verify 在**另一个 cwd**里跑，而且传的是合成的 manifest 路径（相对那个 cwd 的写法不重要，
    # 因为 manifest 里的条目全部相对 manifest 自己的目录）。这里故意用相对路径叫它自己去解析。
    verify = step("verify_from_other_cwd", [mmdm, "report", "--verify",
                                            os.path.relpath(composed, elsewhere), "--format", "json"],
                  cwd=elsewhere)
    # 在**空目录**里也要能通过：把 elsewhere 清空再跑一次绝对路径（跟上面互为对照）。
    verify_abs = step("verify_absolute_from_empty_cwd",
                      [mmdm, "report", "--verify", composed, "--format", "json"], cwd=elsewhere)
    h1 = step("report_artifacts", [mmdm, "report", "--artifacts", composed, "--output", report,
                                   "--format", "json"])
    # --require-h2：默认（没有 h2.json = NOT_EXECUTED）必须把 rc 打非零 —— 这是"没执行不能被误当成没问题"
    # 的可执行证据；上面那一步不带开关，必须仍然是 rc 0。
    h2_gate = step("report_require_h2", [mmdm, "report", "--artifacts", composed, "--require-h2", "1",
                                         "--format", "json"])
    # --h1-mode replay（A1）：适用域开关也要能从这条端到端路径走到 —— 默认（stability）那一步必须 rc 0，
    # 这里跑 replay 也必须 rc 0，而且那两条稳定性判据要显示成 NOT_APPLICABLE（绝不是 PASS）。
    h1_replay = step("report_h1_mode_replay", [mmdm, "report", "--artifacts", composed, "--h1-mode", "replay",
                                               "--output", replay_report, "--format", "json"])

    summary = {
        "schema": "mmdm.e2e/1",
        "fixture": args.fixture,
        "out": out,
        "steps": steps,
        "manifest_path": composed,
        "manifest_sha256": sha256_of(composed) if os.path.isfile(composed) else None,
        "manifest_bytes": os.path.getsize(composed) if os.path.isfile(composed) else None,
        "report_path": report,
    }

    ok = bake.returncode == 0 and abc.returncode == 0 and compose.returncode == 0
    if os.path.isfile(composed):
        manifest = json.load(open(composed, "r", encoding="utf-8"))
        summary["sections_present"] = [key for key in MANIFEST_SECTIONS if key in manifest]
        summary["sections_missing"] = [key for key in MANIFEST_SECTIONS if key not in manifest]
        summary["roles"] = sorted({entry["role"] for entry in manifest["inputs"] + manifest["outputs"]})
        summary["operators"] = [entry["name"] for entry in manifest["operators"]]
        summary["physics"] = manifest["physics"]
        # 每条路径都必须是相对路径，且从 manifest 自己的目录解析得到真实文件。
        absolute_paths = [entry["path"] for entry in manifest["inputs"] + manifest["outputs"]
                          if os.path.isabs(entry["path"])]
        unresolved = [entry["path"] for entry in manifest["inputs"] + manifest["outputs"]
                      if not os.path.isfile(os.path.join(os.path.dirname(composed), entry["path"]))]
        summary["absolute_paths"] = absolute_paths
        summary["unresolved_from_manifest_dir"] = unresolved
        ok = ok and not summary["sections_missing"] and not absolute_paths and not unresolved
    else:
        summary["sections_missing"] = MANIFEST_SECTIONS
        ok = False

    # 期望值：--require-h2 那一步**必须失败**（H2 是 NOT_EXECUTED），所以不并进 ok 的一般判定里。
    if os.path.isfile(replay_report):
        replay = json.load(open(replay_report, "r", encoding="utf-8"))
        by_id = {c["id"]: c for c in replay.get("h1", {}).get("criteria", [])}
        excluded = ("final_velocity_converged", "penetration_not_persistent")
        summary["replay_h1_verdict"] = replay.get("h1", {}).get("verdict")
        summary["replay_h1_mode"] = replay.get("h1", {}).get("mode")
        summary["replay_not_applicable_ok"] = all(
            by_id.get(key, {}).get("verdict") == "NOT_APPLICABLE" and by_id.get(key, {}).get("excluded_reason")
            for key in excluded)
        # 那两条在 replay 下**不许**是 PASS（也就不会有 FAIL）。
        summary["replay_no_stability_verdicts_ok"] = all(
            by_id.get(key, {}).get("verdict") in ("NOT_APPLICABLE", None) for key in excluded)
        ok = ok and h1_replay.returncode == 0 and summary["replay_not_applicable_ok"] and \
            summary["replay_no_stability_verdicts_ok"]
    else:
        summary["replay_not_applicable_ok"] = False
        ok = False
    summary["require_h2_gate_expected_rc"] = 1
    summary["require_h2_gate_rc"] = h2_gate.returncode
    summary["require_h2_gate_ok"] = h2_gate.returncode == 1
    ok = ok and summary["require_h2_gate_ok"]
    for name, proc in (("compose", compose), ("verify_from_other_cwd", verify),
                       ("verify_absolute_from_empty_cwd", verify_abs)):
        summary[name + "_ok"] = proc.returncode == 0
        ok = ok and proc.returncode == 0

    if os.path.isfile(report):
        try:
            doc = json.load(open(report, "r", encoding="utf-8"))
            summary["h1_verdict"] = doc.get("h1", {}).get("verdict")
            summary["h1_verdict_ok"] = summary["h1_verdict"] == "PASS"
            summary["h2_status"] = doc.get("h2", {}).get("status")
            summary["h2_verdict"] = doc.get("h2", {}).get("verdict")
            # 硬要求：没有 h2.json 时必须 NOT_EXECUTED / not executed，绝不能是 PASS。
            summary["h2_not_executed_ok"] = summary["h2_verdict"] == "NOT_EXECUTED" and summary["h2_status"] == "NOT_EXECUTED"
            # 读的人要能分辨 rc=0 是「没问题」还是「没开开关」。
            summary["require_h2_in_report"] = doc.get("require_h2")
            summary["exit_code_policy"] = doc.get("exit_code_policy")
            ok = ok and doc.get("require_h2") is False and "h1 only" in (doc.get("exit_code_policy") or "")
            ok = ok and summary["h1_verdict_ok"] and summary["h2_not_executed_ok"]
        except (ValueError, OSError) as exc:
            summary["report_error"] = str(exc)
            ok = False
    else:
        summary["report_error"] = "report.json was not written"
        ok = False
    ok = ok and h1.returncode == 0
    summary["ok"] = ok

    if args.json:
        with open(os.path.abspath(args.json), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(summary, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")

    for record in steps:
        status = "OK" if record["rc"] == 0 else "FAIL"
        print("[%s] %s (rc=%d)" % (status, record["name"], record["rc"]))
    print("[%s] manifest %s" % ("OK" if summary.get("sections_missing") == [] else "FAIL", composed))
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
