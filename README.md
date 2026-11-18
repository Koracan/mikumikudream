# MikuMikuDream

简体中文|[English](docs/readme/README.en.md)

MikuMikuDream 是 MikuMikuDance 资产的编辑、预览与烘焙管线。

## 开发

按 [docs/readme/setup.md](docs/readme/setup.md) 配好环境。之后

```sh
mise run build     # build/mmdm.exe 与 build/mmdm_gui.exe
mise run test      # 构建 + 快档
mise run pack      # 便携包（Windows: .zip / Linux: .tar.gz）
```
