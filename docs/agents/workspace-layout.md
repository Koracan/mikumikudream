# 工作区目录

三个本机目录（`.local/`、`.tmp/`、`.agents/worktrees/`）都不入库。第三方资源只有仓库根目录的一份，工作树没有自己的 `.local/`；临时文件按树各存。

| 目录 | 放什么 | 在哪 |
|---|---|---|
| `.local/` | 第三方依赖与不能入库的资产 | 仓库根目录 |
| `.tmp/` | 临时文件 | 每棵树各一份 |
| `.agents/worktrees/` | 工作树 | 仓库根目录 |

手工的临时文件放当前树的 `.tmp/`。`mise run clean` 清空 `.tmp/` 的全部内容并保留文件夹本身。
`.local/` 不能放临时文件。

## 第三方资源

放在主检出的 `.local/` 下：`tda/`、`lamb/`、`qt/`、`embed/`（只放 embeddable CPython 的 .zip）、`pip/`（wheel）、`pyside6/`（wheel）。位置由 `tools/common/local_root.py` 的 `local_dir()` 经 git 的主检出解析，工作树共享同一份。

覆盖：`tda/` 与 `lamb/` 只覆盖文件（`$MMDM_TDA_MIKU`、`$MMDM_LAMB_FILE`），`embed/` 只覆盖 ZIP（`$MMDM_PYTHON_EMBED_ZIP`），`pyside6/` 与 `qt/` 覆盖目录（`$MMDM_PYSIDE6_WHEEL_DIR`、`$MMDM_QT_ROOT`）。显式覆盖指定了就不回落；覆盖指到不存在的路径是红。

取回命令：`mise run fetch_qt`、`fetch_python_embed`、`fetch_pip`、`fetch_pyside6`。`tda/` 与 `lamb/` 要人先去网站取回两个 .zip：`mise run fetch_tda_lamb`。
