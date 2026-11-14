# 01: 值类型住在箭头下面

**What to build:** 把算子与烘焙都要用的纯值类型下沉到内核层：进度与导出报告、显示选项、相机与数学、手势覆盖、编辑器相机。它们只依赖内核或彼此，所以下沉之后内核仍是叶子。行为零变化。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 全树构建通过，快档与自检与改动前同数
- [x] 读数：这几个头文件的 include 改写数、内核新增文件数、内核仍然不依赖任何模块
- [x] 没有任何一处的行为或判据被改动（差异里只有搬家与 include）

## Comments

十三份文件搬进 `src/core`：`display_options.h`、`math.{h,cpp}`、`camera.{h,cpp}`、`gesture_override.{h,cpp}`、`view_orbit.{h,cpp}`、`editor_camera.{h,cpp}`、`progress.h`、`export_report.h`。内核的文件数 38 → 51，编进 `mmdm_core` 的编译单元 13 → 18。

账单与读数差两处。票面点了六个头，`progress.h` 摘下 `export_report.h` 一并下去（它是进度那条缝的出口），所以头是八个。`editor_camera.cpp` 唯一不读内核的地方是 `view_orbit`（纯四元数与角度换算，只读 `core/math.h`，不带会话状态）；它不跟着下去，实现就只能留在会话层、让内核声明一份自己定义不了的符号，所以它跟实现一起搬。五份实现必须跟着头走，否则内核带一份只有声明没有定义的头。

include 改写 73 行、57 个文件（票面估 82）：`math.h` 28、`camera.h` 11、`editor_camera.h` 8、`display_options.h` 8、`progress.h` 8、`gesture_override.h` 6、`view_orbit.h` 3、`export_report.h` 1。另有 5 处注释里的旧路径跟着改（3 个文件）：它们是路径的副本，搬家之后留着就是假的。

内核新增的依赖边：零。`mmdm_core` 的链接行是空的、传递闭包也是空的（`build_link_set` 的读数），`src/core` 下 69 条 `#include "…"` 全部指回 `core/…`。

快档与自检同数。改动前（主检出 head c79268d5，exe sha 31450c61…）：快档 1493 通过、自检 402 通过、skip=0；改动后（本树 exe sha 0991b54b…）：快档 1493 通过、自检 402 通过、skip=0、unknown=0。判据一条没动，也没有新加：这一步没有可判的新行为，而「内核不依赖模块」是编译期的形状——不写链接就不存在，不是一条判据。

`core/editor_camera.h` 与 `core/view_orbit.h` 仍开 `namespace mmdm::session`：改名字要动每一个调用点，不属于搬家。
