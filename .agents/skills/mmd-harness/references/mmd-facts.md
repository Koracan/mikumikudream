# MMD facts and traps

## Install and collector deployment

- An installed MMD here is an MMDBridge build: executable, `d3d9.dll`, `mmdbridge_scripts/`, `mmdbridge_settings/<exe>.ini`.
- `deploy.py arm` copies `scripts/mmd_oracle_collect.py` and `tools/common/hashing.py` into `<MMD>/mmdbridge_scripts/`, writes `mmd_oracle_collect.config.json`, patches `<exe>.ini` in `[Settings]` (`ScriptName`, `StartFrame`, `EndFrame`, `ScriptCallSetting`, `ExportFPS`), and stores the plan at `<workdir>/.mmd-harness-state/plan.json`.
- The plugin ini is UTF-16LE with BOM and CRLF. All five keys must already exist; if any is missing, MMDBridge plugin settings was never configured — open MMD, run MMDBridge plugin settings once, close MMD, then arm.
- The collector's `output_dir` is the work directory; `oracle.jsonl` and `provenance.json` land there. For a `.pmm` project case the project path fills both model and motion cells of the collector config.
- MMD may write outside its `out/` directory: save-dialog quirks can send an AVI into `bak/` or another subdirectory, and embedded Python creates `__pycache__/` under `mmdbridge_scripts/`. `deploy.py` snapshots all `*.avi` (64 MB byte cap, hash-only above) and watches the install root, `out/`, `bak/`, `UserFile/`, `proj/`; `restore` brings the snapshot back and verifies hashes.

## How drive.py drives MMD (window messages, not desktop input)

- `drive.py` sends `WM_COMMAND` directly to the MMD main window: 205 opens a `.pmm` project, 209 imports a motion `.vmd`, 223 starts Export AVI. Physics is 265 (Always on), 272 (Off), 268 (Reset rigid bodies); the 269 toggle item has no effect. It reads the Physics menu checkmarks to verify the mode.
- The model load button is child control 435 (`BM_CLICK`); model/motion/project file dialogs are standard `#32770` dialogs with the filename Edit (control 1148, save dialog 1001). The frame box is Edit control 554 and its Go button is 553; the play button is 408.
- Fill dialog edits with `EM_SETSEL` + `WM_CLEAR` + one `WM_CHAR` per character, then verify `WM_GETTEXTLENGTH`. Never send `WM_SETTEXT` to MMD's own dialog edits: they accept it, then MMD crashes with `0xC0000094` when OK is pressed. Native IME typing can turn a path fullwidth or drop characters (observed 59 chars typed -> 38 arrived), sending the export somewhere like `<MMD>/bak/...` or overwriting an old AVI; ASCII paths plus WM_CHAR avoid it.
- After the save dialog, MMD's own `AVI导出设定` dialog has edits 609 (start), 610 (end), 611 (fps). Set them to the values armed in the plan, verify the field lengths, then press OK. Do not dismiss this dialog while waiting for it to appear.
- `drive.py` clicks Go at `--start` after setting physics; this also re-seeds the timeline to the start frame before export.
- The collector is called by MMDBridge only during AVI export, while a `RecWindow` window exists. Its closing dialog is titled `MMDBridge` and its body contains `oracle` or `采集` plus the output directory and sample count. If the export ends without that dialog, check `<workdir>/oracle.jsonl` and `<workdir>/provenance.json` and the export log.
- MMD is single-instance. Starting another copy hands the request to the running instance and exits. The main window class is `Polygon Movie Maker`; it can be rebuilt briefly during startup, so re-list windows if one goes stale.
- Closing sends `WM_CLOSE`; MMD shows an unsaved-project confirmation (`退出`, buttons 确定/取消) even after a read-only capture — click 确定. If the process does not exit, `drive.py` terminates only the process it spawned.

## Computer-use (cua) behavior seen on this desktop

- Background cua clicks work on MMD client-area custom controls and standard dialog buttons, and UIA works on standard `#32770` dialogs (`getAccessibilityTree` + `setValue`/`invoke`).
 - Background cua mouse cannot click the native menu bar (non-client area). Background cua keyboard (`pressKey`, `typeText`, `paste`) does not reach MMD's main window or its focused child edits, so typing a path with cua can leave fields empty. Use `drive.py` for menu commands, frame/AVI edit filling, and dialog confirmation.
 - `getAccessibilityTree` on the MMD main window will hit `NATIVE_TIMEOUT`: the Delphi/VCL `Polygon Movie Maker` window has ~168 Win32 child controls plus 9 top-level menus with their items, and its UIA/MSAA property reads cost 0.5–3 s each (root `FindAll(Children)` does not finish within 20 s). CUA's default traversal (2000 nodes, 25 levels) far exceeds its 60 s cap; the helper log's `TaskCanceledException` is downstream cancellation, not the cause. Never traverse the main window tree.
 - Use cua for screenshots, observing an unexpected window, and configuring MMDBridge plugin settings once; standard `#32770` dialogs work.

## Inputs and truth

- A VMD fed to MMD must have no camera keys: a non-empty camera section makes MMD stop reading the sections after it.
- `vmd.py` reads and writes VMD bone keys; the 111-byte bone record's interpolation block starts at offset 47, and its byte 63 is at record offset 110. `make_bone_keys(...)` writes dense keys and a chosen byte-63 value; MMD's writer puts `0x40` on physics-bone keys and `0` on non-physics bones. `fixtures.py --flag <0..255>` builds a fixture with that byte.
- Frame 0 is historical: the same input and reset still varies between runs. Report one run's numbers; to compare two settings, capture both arms in the same run.
- The result is about the exact input bytes and the exact install/executable. `provenance.json` records the collector hash, input hashes, switches, and matrix layout.
