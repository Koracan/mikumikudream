# 15: 入口表消失，只剩 `python`

**What to build:** `mmdm_gui` 只剩一个子命令 `python`，与 `mmdm` 只剩几条手势同形。入口表与它那一层一起删除；探针不再是一个入口，而是一段无人值守驱动者脚本；两条要离屏像素的探针与那条临时窗口截图删掉，依赖它们的判据一并删掉。

**Blocked by:** 05, 07, 11

**Status:** landed（main `bc0a0b28`）。

- [x] `mmdm_gui` 的子命令只剩 `python`；叫任何旧入口名都说不认识，并报出唯一那一个
- [x] 入口表、它的声明、分组与用法文本一起删除；没有"入口"这个概念留在代码里
- [x] 时间视图那条与镜像那两条探针变成 `src/python_scripts/` 下的脚本，随包记账，跑得出与今天同一份证据
- [x] `python` 的最外层作用域由宿主开，不再先拿一份会话引用；进程全局的会话绑定不存在
- [x] `--version`、`--self-test`、`--smoke-test` 三个旗标照旧可用
- [x] `--screenshot`、`viewport_render`、`skin_arms` 不存在；依赖它们的判据删除
- [x] 抓一张窗口图仍然只有一条算子那一条路

**技术 lead 的独立复核**：
- 19 个文件删掉（入口表、`param_groups`、三条探针的 C++ 入口、`skin_arms`、两条判据）；`--gizmo-window` / `--screenshot` 按名拒绝并报出唯一那个名字 `python`。
- 三条探针变成 `src/python_scripts/` 下的脚本并进包内清单。
- 集成快档 `20261105T171147Z-fast-j4` = 1360/0 绿。
