# 工作区目录

三个本机目录都不入库。第三方资源与 skill 只有仓库根目录的一份，工作树没有自己的 `.local/` 或 `.agents/`；临时文件按树各存。

| 目录 | 放什么 | 在哪 |
|---|---|---|
| `.local/` | 第三方依赖与不能入库的资产 | 仓库根目录 |
| `.tmp/` | 临时文件 | 每棵树各一份 |
| `.agents/worktrees/` | 工作树 | 仓库根目录 |

手工的临时文件放当前树的 `.tmp/`。`mise run clean` 清空 `.tmp/` 的全部内容并保留文件夹本身。
`.local/` 不能放临时文件。

## 第三方资源

放在 `.local/` 下：`tda/`、`lamb/`、`vendor/`、`qt/`、`embed/`、`ground/`、`pyside6/`。

寻址只有两条：显式覆盖优先，其次是仓库根目录的 `.local/<子路径>`。工作树里由 git 指回主检出，不另拼祖先链。显式覆盖指定了就不回落到自动候选；覆盖指到不存在的路径是红。

取回命令：`mise run fetch_qt`、`fetch_python_embed`、`fetch_pyside6`、`fetch_vendor_refs`、`fetch_saba_harness`。`tda/` 与 `lamb/` 要人先去网站取回两个 .zip：`mise run fetch_tda_lamb`。
