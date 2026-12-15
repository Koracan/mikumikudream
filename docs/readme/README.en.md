# MikuMikuDream

[简体中文](../../README.md)|English

MikuMikuDream is an editing, preview and baking pipeline for MikuMikuDance assets.

## Getting started

Set the environment up with [setup.en.md](setup.en.md). Then:

```sh
mise run build     # build/mmdm.exe and build/mmdm_gui.exe
mise run test      # build + the fast tier
mise run pack      # the portable package (Windows: .zip / Linux: .tar.gz)
mise run minimal-pack  # the minimal package (CLI + MCP, no GUI or Python runtime)
```

## Plugins

The source of the plugins is `plugins/` at the repository root. `mise run build` copies the whole directory to `build/plugins` (next to the exe), and `mise run pack` puts it into the package's `plugins/`. To add one, add a directory with a plugin.py in it; a changed plugin is read by the next start of the window.
