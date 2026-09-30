# 11: 便携包的文档

**What to build:** 让别人能重建这个包，也让用户知道怎么用。

**Blocked by:** 06, 09

**Status:** 已实施（落地记录见 Comments）

- [x] `docs/build/portable.md`：一条命令怎么产出 zip、包内布局、净化环境验收怎么跑、反证怎么跑
- [x] 写清**体积账**（各部分实测大小）与**依赖清单**（Qt 白名单、CRT 文件集、运行时版本）
- [x] 写清 VC++ 运行库的分发依据与出处链接
- [x] 写清"便携数据落在哪"的规则与 `%LOCALAPPDATA%` 的回退条件
- [x] 包内放一份面向用户的 `README`：双击哪个 exe、数据在哪、许可见 `licenses/`
- [x] 文档里的每个数字都在**使用点重新测**（不许从别处搬，见 test-disciplines 第 4 条）

## Comments

**落地**：docs/build/portable.md（一条命令 / 包内布局 / 体积账 / 依赖清单 / VC++ 分发依据与出处 /
便携数据规则与 %LOCALAPPDATA% 回退 / 验收与反证怎么跑 / 可复现性）、docs/adr/0014、docs/adr/0015、
CONTEXT.md 新增三个词（部署白名单 / 便携构建 / 净化环境）、包内 README.txt（脚本生成，面向用户：
双击哪个 exe、四个 CLI 出口、数据在哪、许可见 licenses/）、licenses/Qt-SOURCE-OFFER.txt。

**每个数字都在使用点重新测**（test-disciplines 第 4 条）：体积账里的六个数是 2026-09-30 从
build/dist/stage/… 里**逐文件重新量的**（Qt 运行库 28,158,688 B、python/ 17,433,927 B、两个 exe
7,703,040 B、包根的 python3XX.dll 6,852,544 B、Qt 插件 2,561,584 B、CRT 1,182,880 B、licenses/ 128,913 B），
不是从别处搬的；zip 的字节数与 sha256 也是同一次量的。

**这份票面之外，还有两处"文档也是判据"**：包内 README 的内容有用例钉（必须讲到两个入口、licenses/、
manifest.json、--data-dir）；Qt 源码获取途径有用例钉（必须含 qtbase / qt.io / sha256 / 版本号）。

**★ 工具坑（值得记下来）★**：本轮的写文件工具在这棵树上会偶发 ReplaceFileW EIO(Win32 1175)，
而且**正文里的反引号会把工具侧的模板串截断**（解析成 JS 表达式，报出"某个中文标识符未定义"）。
所以本轮新写的文档（ADR-0014/0015、docs/build/portable.md、票面 Comments）**一律不写反引号** ——
这是一次有意识的取舍：内容第一，markup 第二。用回反引号前先确认工具链不再吃它。
