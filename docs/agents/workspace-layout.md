# 工作区目录

四个本机目录都不入库。第三方资源与 skill 只有仓库根目录的一份，工作树没有自己的 `.local/` 或 `.agents/`；临时文件按树各存。

| 目录 | 放什么 | 在哪 |
|---|---|---|
| `.local/` | 第三方依赖与不能入库的资产 | 仓库根目录 |
| `.agents/` | agent skill | 仓库根目录 |
| `.tmp/` | 临时文件 | 每棵树各一份 |
| `.worktree/` | 工作树 | 仓库根目录 |

`.local/` 不是临时文件夹；第三方依赖与 skill 也不放进 `.tmp/`。

## 第三方资源

放在 `.local/` 下：`tda/`、`lamb/`、`vendor/`、`qt/`、`embed/`、`ground/`、`pyside6/`。

寻址只有两条：显式覆盖优先，其次是仓库根目录的 `.local/<子路径>`。工作树里由 git 指回主检出，不另拼祖先链。显式覆盖指定了就不回落到自动候选；覆盖指到不存在的路径是红。

缺了按用途分：

- 判产品所需或协议要求的 → 红：`.local/tda/miku.pmx`、`.local/lamb/lamb-long.vmd`。
- 工具链或交叉验证的参照源 → skip：`qt`、`vendor`、`embed`、`pyside6`；理由带缺哪一份、候选路径与取回命令。

取回命令：`mise run fetch_qt`、`fetch_python_embed`、`fetch_pyside6`、`fetch_vendor_refs`、`fetch_saba_harness`。

## skill

`.agents/skills/<名字>` 放 skill，内容通常是指向构建产物的符号链接。

## 工作树

工作树放在 `.worktree/<名字>`，由 `git worktree` 管。

## 临时文件

手工的临时文件放当前树的 `.tmp/`。`mise run clean` 清空 `.tmp/` 的全部内容并保留文件夹本身；`.local/`、`.agents/`、`.worktree/` 不在它的射程内。
