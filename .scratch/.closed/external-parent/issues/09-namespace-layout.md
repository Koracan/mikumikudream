# 09: 内置脚本按关系分组，导入走命名空间包

**What to build:** `python_scripts/` 不再是三十多个平铺文件：库进 `mmdm/`（只有跨家族的三格：`i18n`、`dialogs`、`ui`），其余助手跟着它的家族走（`mmdm_file/project_files`、`mmdm_edit/keys`、`mmdm_ik/switch` 等），入口进 `mmdm_file/ mmdm_edit/ mmdm_ik/ mmdm_view/ mmdm_window/ mmdm_probes/`；每个目录以 `mmdm_` 开头，只有那一个叫 `mmdm`。`sys.path` 上程序自己只放两个根：`python_scripts/` 与 `plugins/`，插件因此是顶层命名空间包，导入写 `from <name> import <module>`，不再把每个 `plugins/<name>` 塞进 path。入口一律按模块名跑（`runpy.run_module(..., run_name='__main__')`）。

**为什么它是真事：** 平铺让泛名（`plugin.py`、`importer.py`、`helper.py`）占据 `sys.path` 的顶层，插件之间与标准库之间互相遮蔽；而包内那三十多个文件里，「谁读它」决定了它该跟谁住——只有 `i18n`/`dialogs`/`ui` 有跨家族的第二类读者。另外便携包的随包文本是逐文件从 `os.listdir` 来的，不递归就会把分组后的脚本静默丢在包外，而三条便携验收全绿。

**Blocked by:** 08

**Status:** done (f03feb88)

- [x] `python_scripts/` 下每个目录以 `mmdm_` 开头，只有一个叫 `mmdm`
- [x] `mmdm/` 只有 `i18n.py`、`dialogs.py`、`ui.py`；其余助手跟着家族走
- [x] `sys.path` 上程序只放 `python_scripts/` 与 `plugins/` 两个根；`mmdm.__path__` 由宿主设，`from mmdm import i18n` 与 `import mmdm.i18n` 都通
- [x] 插件是顶层命名空间包：`from <name> import <module>`；只扫 exe 旁一个根，不插根不还原、不做重名检测
- [x] 入口按模块名跑，脚本仍是无条件调 `main()`（不依赖 `__name__`）
- [x] 便携枚举递归（跳过 `__pycache__`），清单里 `python_scripts` 那组条目数与迁移前相同
- [x] 删掉 `test_120`/`test_121`/`test_122`（主语「数据根下的插件」已不存在），登记表条目一并删除
