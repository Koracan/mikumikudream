# MikuMikuDream

简体中文|[English](docs/readme/README.en.md)

MikuMikuDream 是 MikuMikuDance 资产的编辑、预览与烘焙管线。

## 开发

按 [setup.md](docs/readme/setup.md) 配好环境。之后

```sh
mise run build     # build/mmdm.exe 与 build/mmdm_gui.exe
mise run test      # 构建 + 快档
mise run pack      # 便携包（Windows: .zip / Linux: .tar.gz）
mise run minimal-pack  # 最小包（CLI + MCP，不含 GUI 与 Python 运行时）
```

## 插件

插件源是仓库根的 `plugins/`。`mise run build` 把它整份拷到 `build/plugins`（exe 旁），`mise run pack` 收进包里的 `plugins/`。加一个插件就是在源里加一个带 plugin.py 的目录；改完要重启窗口。
