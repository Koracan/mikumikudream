# 最小包

## 打包

    mise run minimal-pack

`mise run minimal-pack` 先用开发版（`MMDM_PORTABLE_BUILD=OFF`）只构建 `mmdm` 与 `mmdm_mcp` 两个 target 到 `MMDM_BUILD_DIR`，再由
`tools/packaging/pack_minimal.py` 把 CLI、MCP、脚本与文档装进 `build/dist/MikuMikuDream-<版本>-<平台>-minimal/`
并归档成同名单根 `.zip` 或 `.tar.gz`。不改 `MMDM_PACK_EXE_DIR`，也不碰便携构建目录。

## 环境与包

新环境没有缓存时不探测 Qt，即使机器上装着不完整的 Qt 也照常打包；已有缓存沿用其中配置的 Qt 根或空值，不切换已有 GUI 状态；已有便携配置的构建目录会被拒绝重配成 dev。包内不带 GUI、Qt、Python 运行时与 pip：运行时由用户提供同架构的标准 CPython 3.14.x，包内脚本只用该安装自己的标准库、site-packages 与用户 site（含 `PYTHONUSERBASE`），`mmdm pip` 与 `packages/` 都不存在。使用说明与算子文档随包生成；构建与最小包都不暂存 pip。
