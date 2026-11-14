# 11: 旧层删掉

**What to build:** 旧层删除，临时目标的 next 后缀去掉。内核里那个挂着“待删”名字的头与它的三样残余（借条、落地点接口、那句“这一版没有界面层”）一起消失。会话这个名字只指那三格；两台机器各有自己的名字；原来的会话对象不存在了。词汇表与决定记录跟着改。

**Blocked by:** 10

**Status:** ready-for-agent

- [ ] 旧层只剩三份值、宿主、算子层与更低的层（贴目录清单）
- [ ] 内核里那个“待删”的头与它的实现不存在（读数）
- [ ] 借条的两个类型与落地点接口零引用（读数）
- [ ] 会话是三格聚合、零行为（贴成员表与方法表）
- [ ] mmdm.exe 有的算子全部注册自算子层：会话层零算子实现，命令行侧的界面层算子表仍为空（读数）
- [ ] 新会话层只剩三份值、会话聚合、派生存储类型与少量值算术（贴行数；预期两三千行）
- [ ] 整档跑一次；红在已消失形状上的判据删掉，不改造
- [ ] 词条与决定记录改完（贴改动的词条）

## Comments

这一张是纯删除，不夹带任何形状改动：前端在上一张票已经在新层上跑起来了，这里只把旧世界拿掉。

之后构建图里应当只剩一条边：算子层 → 会话层 → 内核。若有第二条，就是没做完。

## 技负责补充的清单项（2026-11-13）

- [ ] 目录名去 next：`src/session_next` → `src/session`、`src/operators_next` → `src/operators`、`src/host_next` → `src/host`；`src/control` 的宿主面并进 `src/host`，`src/cli` 与 `src/gui` 留作两个前端。
- [ ] `AppState` 搬进新层时一起删掉那四格（会话代号、存盘点、工程路径、渲染设备）——影子阶段它们填中性值、文本里不提。
- [ ] 派生存储类型在算子层而不在会话层（与 spec 的分量那一句有出入，收尾报告里标出）。
- [ ] 宿主层那两条临时边随这一票消失：`mmdm_host_next → mmdm_session`（外加同一族的 `→ mmdm_operators`：宿主的会话仍是 `AppSession`、口仍是旧口）先随 10b4 死，`mmdm_host_next → mmdm_control`（端口库，连它在 `host.h` 那一条 include）随 10c 死。它们进来的时候产品链接行把 `mmdm_operators_next`/`mmdm_session_next` 一并带上了（`src/host_next/CMakeLists.txt` 的两行 PUBLIC 边），这一票要看着它们一起消失。
- [ ] 产品链接行里 `mmdm_session` / `mmdm_operators` / `mmdm_control` 三条不再出现（读 `build/build.ninja` 的 `LINK_LIBRARIES`）。
- [ ] 旧层那张临时边 `mmdm_session → mmdm_session_next` 随旧层一起消失：10a 把三份值搬进新会话层之后，旧层的 `app_session*`/`timeline*`/`gizmo_session*` 反过来链新层借它们；这一条边与旧层同生同死，删完旧层之后构建图里只剩算子层 → 会话层 → 内核。
- [ ] **两层库之间那条临时环随旧层一起消失**（10b1 借出来的）：`mmdm_session → mmdm_operators_next`（旧层借装配，造窗口那一批）与 `mmdm_operators_next → mmdm_session`（新层借旧层那几处算法与型）互相点名，CMake 按强连通分量在链接行上重复两边，才链得起来。删完旧层之后：构建图里没有这一对，链接行上 `mmdm_operators_next` 与旧会话库不再互相出现。读数：`cmake --graphviz` 的那张图里没有长度 2 的环，或者 `ninja -t commands` 的链接行里新算子库只出现一次。
- [ ] 旧层借装配的那五处随旧层一起消失：`src/session/app_session_view.cpp`（唯一装配点，调新层那一个函数）、`src/session/app_session.cpp`（新开工程复位）、`src/session/app_session_edit.cpp`（删模型复位）、`src/session/app_session_readings.cpp`（换档位复位）、`src/operators/session_rows.cpp`（appearance 读数读那一片池）；这五处碰的是新层存储里的同一格。

- [ ] **前置**：`10f`（答案的拼法搬到低一层）必须先落地——新算子层有 13 个文件在 include `session/the_answer.h` 只为取 `number_text`/`vec3_text`/`quote`，删旧层之前那条边必须消失。
- [ ] `mmdm_control` 目标**已不存在**（10c1 把端口搬进 `host_next`，`src/control` 整个消失）——这一条从“删”改成“确认删掉了”。
- [ ] `src/session/gizmo.cpp` 里那一对 `float_text` / `vec3_text` 随本层消失；`git grep 'vec3_text' -- src/session` 为空。
## 拆成两票（2026-11-13）

- **11a**：新层最后一次从旧层拿东西（20 个头、33 个 include 点），做完之后新层对旧层零 include。
- **11b**（本票）：**纯删除**——`src/session`、`src/operators`、`src/render` 与它们的 CMake 目标；以及这些已经无人用的名字：`host_next::AppSessionHost`、`HostSessionLender`、`session::AppSession`、`app_picture`、`FileDialogAnswers`、`session/gizmo.cpp` 里那对 `float_text`/`vec3_text`。

判据加一条：`git grep -n 'AppSession\|FileDialogAnswers' -- src` 为空（除了历史报告里的字）。