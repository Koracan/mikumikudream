---
name: mmd-harness
description: Ground-truth capture from a real MikuMikuDance (MMDBridge build) on specific PMX/VMD bytes. Use when an answer must come from the real MMD executable.
---

# MMD Harness

Capture ground truth from a real MikuMikuDance (MMDBridge build) on specific PMX/VMD bytes. A single deterministic driver runs the whole MMD session with Win32 window messages; the computer-use tool is only for visual inspection and recovery. The collector runs only while MMD exports an AVI.

## Scope

- Use for: "what does real MMD do on these bytes" (keys vs physics, interpolation-block byte 63, phase, reset effects); confirming which exact input bytes an oracle came from.
- Do not use for: judging mmdm's own physics or evaluation (there is no ground truth here); judging whether a fixture is correct (a wrong fixture proves nothing); general MMD automation beyond load -> physics -> export AVI.

## Hard rules

1. The MMD install path is explicit: `--install <dir>` or `$MMDM_MMD_INSTALL`. Never guess or fall back to another install. Report the install and executable used.
2. Arm and restore are a pair. After a successful `arm`, run `restore` on every exit path, including failures. Only exit 0 from `restore` proves the install is byte-for-byte back.
3. The motion fed to MMD must contain no camera keys; a non-empty camera section makes MMD stop reading later sections.
4. Use one fresh MMD process per case. MMD is single-instance: if another MMD is already running, stop and ask the user; never reuse or kill an instance you did not start. `drive.py` launches and closes only its own process.
5. Frame 0 is historical: it varies between runs even with the same input and reset. Report only this run's readings; to compare two arms, capture both in the same run.

## Prerequisites

- Windows with an MMDBridge build installed: executable, `d3d9.dll`, `mmdbridge_scripts/`, and `mmdbridge_settings/<exe>.ini`. If the ini is missing, load `computer-use`, launch MMD once, run MMDBridge plugin settings once, close MMD, then arm.
- Pinned interpreter and script directory from repo root:

  ```sh
  P="$MMDM_PYTHON_ROOT/python.exe"
  S=".agents/skills/mmd-harness/scripts"
  ```

- Use ASCII paths for the work directory and the capture file.

## Workflow

1. Prepare inputs and a work directory. Use `fixtures.py` when no existing PMX/VMD is suitable:

   ```sh
   "$P" "$S/fixtures.py" --out <dir>
   ```

   Completion: every input file exists; the motion complies with rule 3.
2. Arm the install:

   ```sh
   "$P" "$S/deploy.py" arm --install <MMD> --out <workdir> \
       (--model <pmx> --motion <vmd> | --project <pmm>) \
       --physics on|off --start <N> --end <N> --fps 30
   ```

   Completion: exit 0; output gives the executable path and confirms the collector was deployed and verified. A failed arm leaves nothing armed.
3. Run the whole MMD session with the deterministic driver:

   ```sh
   "$P" "$S/drive.py" --out <workdir> [--hard-reset] [--reset-bodies]
   ```

   It reads the armed plan, launches the printed executable, loads the model then the motion (or opens the `.pmm` project), sets physics and verifies the menu checkmark, sets the frame box to `--start` and clicks Go, fills the AVI save dialog and `AVI导出设定`, waits for the collector closing dialog and both artifacts, then closes the MMD process it launched. `--hard-reset` switches physics off then always-on; `--reset-bodies` issues the reset-rigid-bodies command.

   Completion: exit 0; output includes the collector result line, `MMD exited`, and `captured: <workdir>/oracle.jsonl and <workdir>/provenance.json`; both files exist and are non-empty. On failure the driver already closed its own MMD process; keep the arm state and rerun the same `drive.py` after fixing the cause (restore then re-arm if inputs or parameters must change).
4. Restore the install:

   ```sh
   "$P" "$S/deploy.py" restore --install <MMD> --out <workdir>
   ```

   Completion: exit 0 and output confirms the install was restored byte for byte. If it fails, report the listed files; never call the run clean.
5. Read results:

   ```sh
   "$P" "$S/oracle.py" <workdir>/oracle.jsonl --bone <name> --axis y
   "$P" "$S/oracle.py" <workdir>/oracle.jsonl --summary
   ```

   Report this run's readings and which install, executable, and inputs they came from.

## When to use computer-use

The happy path needs no desktop input. If the driver fails on an unexpected window or a dialog differs, load `computer-use` to screenshot/inspect, or operate the installer's plugin settings once. Do not reimplement the driver's menu commands with cua clicks: background cua input cannot reach MMD's native menu bar, main-window edits, or the AVI settings edits. Facts and fallback commands: `references/mmd-facts.md`. Artifact formats: `references/artifacts.md`.
Never call `getAccessibilityTree` on the MMD main window: its Delphi/VCL tree (~168 child controls plus 9 menus) exceeds the 60 s UIA traversal cap; use `drive.py` instead.
