# Artifacts

## oracle.jsonl

One JSON object per sample per frame:

```json
{"frame": 12, "bone": "faller", "idx": 0, "m": [16 numbers]}
```

- `matrix_layout` in `provenance.json` selects the translation indices: `dump_bones` uses 3, 7, 11; `d3dmatrix` uses 12, 13, 14. `oracle.py` reads provenance instead of assuming.
- Row count is samples, not frames: a frame with several bones has several rows.
- `oracle.py` reads the file without MMD:

  ```sh
  P="$MMDM_PYTHON_ROOT/python.exe"
  S=".agents/skills/mmd-harness/scripts"
  "$P" "$S/oracle.py" <workdir>/oracle.jsonl --summary
  "$P" "$S/oracle.py" <workdir>/oracle.jsonl --bone <name> --axis y --start 0 --end 30
  "$P" "$S/oracle.py" <workdir>/oracle.jsonl --bone <name> --mode window --start 0 --end 5
  ```

- The library form is `oracle.Oracle.load(path)`, with `trajectory()`, `series()`, `window()`, `bone_window()`, `frame_range()`, and `bone_window(bone, start, end)`.

## provenance.json

Written by `scripts/mmd_oracle_collect.py` in the work directory. Useful fields: `collector_sha256`, `collector_path`, `config_path`, `output_dir`, `frames` (`start`, `end`), `export_fps`, `objects`, `bones`, `matrix_layout`, `model` and `motion` (`path`, `sha256`), `switches` (`physics_enabled`, `morph_weights`, `ik_tracks`), `physics_reset`, `mmd_base_path`, `mmd_executables`.

## Work directory

- `.mmd-harness-state/` exists only while the install is armed: `manifest.json`, backing snapshot files, and `plan.json` read by `drive.py`. A clean restore removes it; a failed restore keeps it for inspection.
- `oracle.jsonl`, `provenance.json`: collector output.
- `capture.avi`: the export that triggers the collector; not needed for readings.
- `drive.py` writes no run record; its stdout is the driver log. Report the install/executable/input identities in the answer.

