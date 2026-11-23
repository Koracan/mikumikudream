# 01: 窗口的算子表与命令行同源

**What to build:** 窗口版的算子表由与命令行同一个“注册全部家族”的入口生成，再挂窗口自己的算子；四个键读在窗口里可调用，窗口版的表是命令行版的超集；这是修一个缺陷，不是新增可见名字。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 窗口版的 `--api-json` 含 `motion_key` / `motion_keys` / `camera_key` / `camera_keys`，且命令行的每个名字都在窗口版的表里
- [ ] 在窗口版上跑脚本，对夹具里的骨键与相机键读回曲线，答复与命令行版是同一份形状
- [ ] 窗口仍能启动；没有重复注册或启动失败；可见的 `schema` 版本不变
- [ ] 既有 GUI 自检通过
