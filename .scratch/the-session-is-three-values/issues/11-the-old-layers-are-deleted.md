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
