# `.dsh/`

## 0. 三类

| 类 | 例 | 库可否依赖 | 缺失时 |
|---|---|---|---|
| (a) 一次性 | 大多数东西 | 不可以 | 无所谓 |
| (b) 第三方、不能入库 | `.dsh/tda/**`、`.dsh/lamb/**`、`.dsh/embed/**`、`.dsh/qt/**`、`.dsh/vendor/**`、`.dsh/pyside6/**` | 可以 | 见 §1 |
| (c) 入库前的缓冲 | 第三方真值、文件修改稿 | 不可以（缓冲只能被消费） | 无所谓 |

## 1. (b) 缺了：按「这份东西干什么用」分两条

- 判产品所需或协议要求的 → 红。现在只有两份：`.dsh/tda/miku.pmx`、`.dsh/lamb/lamb-long.vmd`。
- 工具链或交叉验证的参照源 → skip：`.dsh/qt/**`、`.dsh/vendor/**`、`.dsh/embed/**`、`.dsh/pyside6/**`。reason 带「缺哪一份+ 候选路径+ 取回命令」。

## 2. 寻址

唯一实现在 `tools/dsh_root.py`。`.dsh/{tda,lamb,vendor,qt,embed,ground,pyside6}/**` 的候选只有 `candidates(sub)` / `dsh_root(sub)` 一份实现；不许自己拼祖先链。
优先级是显式覆盖 > 主检出 > 所在目录的 .dsh > 祖先链。细节见实现文件。

## 3. (c) 能入库 / 不能入库

- 自造样机派生的真值可以入库：此后换机器不再需要 `.dsh/`。
- 第三方模型 / 动作派生的真值只能留在仓库外，永远不能变成依赖；出路是摘要化后删。

## 4. 清理与例外

`.dsh` 会被 `mise run clean` 清理，除了白名单：上面那七类资源 + `.dsh/wt` + `.dsh/skills`。
