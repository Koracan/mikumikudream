# 05: 导入/打开三条命令

**What to build:** 导入模型、导入动作、打开工程三条菜单命令各自弹出带正确过滤器的原生打开对话框；选中就调用对应算子，取消或离屏什么都不改。

**Blocked by:** 04

**Status:** done

- [x] 三条命令各打开带 catalog 过滤器的原生打开对话框。
- [x] 选中的路径交给 add_model、open_motion、open_project；取消或离屏不改会话、退出码 0。
- [x] 判据替换打开函数后能驱动三条命令并读到会话与文件结果。
- [x] 这三条脚本不再调用 ask_path。

## 落地

- `3aee0801`：三条脚本只剩「读会话 → 问一个路径 → 调一个算子」，caption/filter/glob 逐字沿用旧 kind 表（`dialog.open-model.caption` / `dialog.filter.model` / `*.pmx`，`open-motion` / `*.vmd`，`open-project` / `*.project.json *.json`）；取消或离屏打印一句具名的话、什么都不调。
- `tests/test_107`（4 例，7 次冷启动）：问到的正是上面三组参数；答了就调 `add_model` / `open_motion` / `open_project`，`import_model` 那臂读回 `model_path`、`open_project` 那臂读回 `project_path`；取消的臂 `called` 里只剩 `trigger_action`、会话前后相同；真离屏两条句子、零调用。
- 局限（记录）：`import_motion` 的「答了」那臂证明不了路径落地——空会话上 `open_motion` 会拒绝；它只证「问对的话、调对的算子」。
