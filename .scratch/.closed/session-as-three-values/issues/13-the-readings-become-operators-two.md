# 13: 读数变成算子（第二批）

**What to build:** 导出进度、画面外观、摘要、证据、手柄与属性五类读数同样变成算子。

**Blocked by:** 12

**Status:** done

- [x] 判据：这几类读数在跨调用与跨进程下给出同一份字节
- [x] 读数：会话上这几类方法归零；导出进度的线程行为不变（原文说明）
- [x] 相关判据逐条说明，且没有放松

- [x] 顺手收一处：`digest` 这条读数今天住在会话库里，它算摘要只能经口去够实现层里的 `content_digest`（会话 9 处按名调用里的那一处）。这一批把它搬进实现层之后，那一次经口调用变成同一层里的直接调用

## Comments

来源：票 05a 的中途上报（链接器判的：`mmdm_operator_implementations` 链会话，会话链声明那一摊，所以会话够得到口、够不到实现）。票 05a 因此把 `digest` 那一处留给本票，不弯产品。

## 五类读数各自的去向

这五类读数各只有一处实现，住在 `src/operators/the_readings.{h,cpp}`（算子层的那个目标）与它旁边几条声明表行的实现（`src/operators/session_rows.cpp`）。算子、界面层、控制口与脚本读的都是这一处；会话上不再有同名的方法。

| 读数 | 旧方法 | 新的一处 | 它读什么 |
| --- | --- | --- | --- |
| 导出进度 | `AppSession::export_progress()` | `session::the_export_progress(const AppSession &)`（`operators/the_readings.cpp`），由 `export_progress` 那条读数算子读 | 会话自己的导出作业表与它那一格"按住过没有"，加上 `$MMDM_EXPORT_HOLD` 那个闸 |
| 画面外观 | `AppSession::appearance()`、`appearance_command()` | `session::the_appearance(const AppSession &, ViewportSite)`；答案那句话在 `SessionRows::run_appearance`（`operators/session_rows.cpp`） | 宿主那一格"手里这一张"（最近一次装配落进去的那一份）与它按哪一版装的 |
| 摘要 | `AppSession::digest_command()` | 整条读数在 `SessionRows::run_digest`（`operators/session_rows.cpp`），它直接调 `run_the_content_digest` | 那一段字节的 sha256、它属于哪一帧、这一趟算了几份 |
| 证据 | `AppSession::evidence()`、`evidence_command()` | `session::the_evidence(const AppSession &, std::size_t)`；答案那句话在 `SessionRows::run_evidence` | 点名那一份模型动作编译出来的那一份产物（字节数、sha256、骨与键的条数） |
| 手柄与属性 | `view_camera()`、`camera_gizmo()`、`camera_framing()`、`selected_pose()`、`pose_if_computed()`、`morph_weight()`、私有的 `read_pose()` | `session::the_handles(AppSession &, GizmoGesture &, ViewportSite)`、`session::the_properties(AppSession &, GizmoGesture &)`、`session::the_camera_gizmo(const AppSession &, const GizmoGesture &, ViewportSite)`（界面层那条 `camera_gizmo` 也读它） | 手柄那一层在这一对像素上的整份读数；属性面板这一帧那几格（骨的七格、形态的权重、相机的取景） |

两处仍然要读会话自己的格，它们逐格声明在 `app_session.h` 的 private 段（与票 12 那三条 friend 同形）：

- `the_export_progress` 要读作业表那三格与"按住过没有"那一格，以及私有的 `export_progress_snapshot()`；
- `the_properties` 要读 `selected_morph_indices()`（选中的形态那一格与机读状态、行模型是同一处）。

`export_in_progress()`（"有没有一次导出还开着"）留在会话上：它的唯一读者是 `cancel_export` 那一行，问的是作业表本身，不是进度那一份读数。`export_progress_snapshot()`（作业邮箱的那一份快照）也留在原处：它是一次导出收尾时写进答案的那一格（`app_export.cpp`），与这条读数不是同一个读者。

## 会话方法归零（grep 原文）

    $ grep -rn --include=*.cpp -E 'AppSession::(export_progress|appearance|appearance_command|digest_command|evidence|evidence_command|view_camera|camera_gizmo|camera_framing|selected_pose|pose_if_computed|morph_weight|read_pose)' src
    （零行）
    $ grep -n -E '^s+(AppExportProgressReport|AppAppearance|AppEvidence|AppOutcome|AppViewCamera|AppCameraGizmo|AppCameraFraming|AppPose|AppMorphWeight) (export_progress|appearance|appearance_command|digest_command|evidence|evidence_command|view_camera|camera_gizmo|camera_framing|selected_pose|pose_if_computed|morph_weight|read_pose)(' src/session/app_session.h
    （零行）

上面第二条按"返回类型 + 名字"的形状读，所以 `app_session.h` 里那两条 friend 声明（不是方法）不会混进读数里。

## 导出进度的线程行为（原文说明）

搬的是编译单元，不是线程：整段函数体逐字搬过去，锁、顺序、`reap_the_export_jobs()` 的 join、`yield()` 的循环与 stderr 那一行都没动，读它的仍然是调用它的那条线程（读数没有挪到工作线程上）。

    调用线程：
      export_progress_snapshot():
        lock(export_mutex_) -> reap_the_export_jobs()（join 那些 thread_done 的） -> 拷 export_last_ -> 解锁
        没有邮箱就答一份空报告；有就 lock(mailbox->mutex) -> 拷 mailbox->report -> 解锁
      报告说没开始过就到此为止
      lock(export_mutex_) -> 再拷一份 export_last_ -> 解锁（没有就到此为止）
      hold_here_until_the_criterion_says_go(the_export_hold_dir(), &export_hold_taken_, 取消旗子):
        $MMDM_EXPORT_HOLD 没设、或者这一格已经按过 -> 直接返回
        否则把这一格立起来、建目录、写 held、往 stderr 打那一行
        for (;;) { go 文件在了 -> 返回; 邮箱的取消旗子立了 -> 返回; 这一次调用被要求停 -> 返回; yield(); }

工作线程一侧一格都没动：它照旧逐帧把事件折进邮箱（`fold_the_export_event`），读数只是那份报告的一个读者。

## digest 那一次经口调用

旧形状：`AppSession::digest_command` 铺一张借条（`AppSessionDigests` + `borrow_session_for_operator`），再用 `OperatorDoor::instance().call(kContentDigestOperatorName, ...)` 经口去够实现层。

新形状：摘要那一份实现本身有了名字（`src/operators/content_digest_operator.h` 的 `run_the_content_digest(const Params &, const ReadingContext &)`），算子表那一行与 `run_digest` 都直接调它——同一层里的两次直接调用，经口那一次没有了。会话库里按名进口的地方因此从 8 处变成 7 处（票面写"9 处"，那是写票时的计数；搬之前实测 8 处：`edit_seam.cpp` 六处、`gizmo_session_controllers.cpp` 一处、摘要这一处）：

    $ grep -rn 'OperatorDoor::instance().call' src/session
    src/session/edit_seam.cpp:209/249/275/315/345/371（六处写回缝）
    src/session/gizmo_session_controllers.cpp:312（一处）

少了三样东西，逐条说清：那一次嵌套调用的作用域（开一层、收一层）、口报给监听者的那一次事件、以及调用的那一头 `the_call_ended()` 一次结算。参数校验没有少：`content_digest` 的四个参数（scope / frame / start_frame / preview，类型 Text / Integer / Integer / Text）与声明表 `digest` 那一行逐格同形，而外层的口在跑那一行之前已经按那一行校验过；`content_digest` 这一条没有 `refuses` 也没有 `rules_of_the_call` 钩子，所以除此之外没有别的东西被跳过。答案的字节因此逐字不变（`--api-json` 与机读状态那条路也一个字节没动，见下）。

## 记忆化的键

这一批没有新增长命的记忆化：五个读数一格缓存都没开。

- 导出进度读的是作业邮箱里那一份"这一次折到哪儿"的报告，它的键是这一次作业自己（那份报告就是它的账），这一票没有加也没有减一格。
- 画面外观读的是宿主那一格"手里这一张"，它自报 `upload_identity` = 装配自己的号：那个号盖住预览名、这一帧求值了几次（`pose_serial`）与编辑数据的身份，所以它不是这把键的函数；同一张图的内容由 `upload_batch_sha256` 说（`viewport_scene_digest` 只读顶点、骨矩阵与形态权重、索引流）。
- 顺手量到一条边界（写在这里，这一票没有改它）：`digest` 的 `frame` 那个 scope 只答得出"这一份会话还记着那一帧的摘要"的时候，派生存储被删掉之后同一把键问它会被具名拒绝（"frame 12 has no remembered digests in this session"）。也就是那一条读数的第三个输入是那一帧的驻留摘要，不是三份值。判据那一侧按这条边界没有把 `frame` scope 立进"同一把键同一份字节"（见下）。

## 判据改动逐条

- `test_148`（会话动作在库外够不到）的 `ALLOWED_FACE` 删四行：`session_.selected_pose(gesture);`、`session_.view_camera(gesture, site);`、`session_.evidence(0);`、`session_.appearance(site);`。这四个名字已经不在会话上，见证翻译单元不删这四行就编不过。删的是"允许的公开面"清单里的四条，不是一条断言；反证（每个 Action 名字在类外都够不到、编译真的跑到了见证上那两条前提）与其余条目一个字节没动。清单从 32 条变成 28 条。
- `test_426`（同一把键给出相同的字节）扩到这一批：读数的点从六份变成十份，加的是 `evidence`、`appearance`、`handles`、`properties` 四条。全文没有一条期望值被改过——它判的仍然是"同一把键的十份读数逐字节相同"，多的四条只会更严。
  - `evidence` 与 `appearance` 在机读答案里是与状态同一份扁平 JSON（那两族的格只在点名时出现），所以判据点名到格：`EVIDENCE_CELLS` 八格（产物字节数、sha256、哪一份模型、骨与三种键的条数）全判；`APPEARANCE_CELLS` 五格（这一批的字节摘要、相机矩阵、帧、顶点数、索引数）。`upload_identity` 不在里面，理由写在常量旁边（它是装配自己的号，盖住预览名与"这一帧求值了几次"，是这一份会话的历时，不是这把键）。
  - `handles` 与 `properties` 是类型化答案，整份比。
  - 反证一条也没删：原来那五条（多一个字节、键里一格不同、整条读数缺席、存储没丢干净、中间那把键答了同一份字节）照旧，其中"多一个字节"那一条现在同时覆盖 `rows` 与 `state` 两处，与搬之前一致。
- 没有删判据。

## `--api-json` 与机读状态的键

一个键都没变：

    $ build/mmdm.exe --api-json | sha256sum      # 搬之前与搬之后各一次
    ce0f24b1eb5b60f4d352b6c6dbe6c6a25702cbdc73b9a9c15aa74f0685ffae39  （69558 字节，cmp 逐字节相同）

算子名、参数、可见性、写面、答案形状与文档那一格一条未动，所以这一轮没有 `mmdm.api` 的版本要换。机读状态那张 `SessionCell` 表也一行未动。

## 件数

快档 **1490**（主干 1490，净 0）、自检 **398**（主干 398，净 0）。没有新增用例、没有删用例：`test_426` 的用例数前后都是 7，多的是读数的点。源代码行数：这一条提交 +620 / −554（净 +66；新增的三个文件占 421 行，其余是会话那几份删掉的行与声明表行里搬过来的正文）。

## 三样绿（原文）

    $ mise run build
    rc=0（接到 `[OK] ...\build\mmdm.exe`；提交前那一次，与钩子格式化之后补的那一次都 rc=0）

    $ mise run test --tier fast --no-build -j 5
    counts: cases=1490 passed=1490 failed=0 errored=0 skipped=0 unknown=0 => green

    $ mise run test --tier self-test --no-build
    counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green

第一遍（提交前，源码未格式化）读数文件 `build/fast-run.log` / `build/self-test-run.log`；收尾 rebase（`main` 就是 `4b8d6897`，这一次 rebase 是空操作）之后、在格式化过的源码上又各跑了一遍，读数相同：`build/fast-final.log`（1490 绿）/ `build/self-test-final.log`（398 绿），构建 `rc=0`，`--api-json` 仍是那枚 sha256。

## 最可能被推翻的一个决定

这两处仍要会话的格，是用两条 `friend` 声明解决的（`the_export_progress` 与 `the_properties`），而不是把"作业表 + 按住过没有"与"选中形态"当形参传进读数。代价是"读数是关于三份值的纯函数"在这两个入口上还只是算式里的事实，不是签名里的事实；而 `friend` 把"会话够得到实现层"这条边留在了头文件上（虽然它不产生链接依赖）。另一条路是把那七格宿主事实与那一格选中形态各拼成一个显式输入结构，但那是票 07 的正身（上下文与 `Session` 面死掉、读数的形参换成三份值），这一票做会让 07 的活翻倍。按"一次搬一类"的规矩没有做。

第二可能被推翻的：`run_evidence` / `run_appearance` / `run_digest` 的答案正文搬进了声明表那一侧（`session_rows.cpp`），而不是与读数的算式住同一个文件。好处是"这一条算子的答案"与别的行在一处；代价是同一个读数的算式与它自己那句话分在两个文件里。

## 做不到的明写

- **导出进度不进"同一把键同一份字节"这条判据**：它不是这三份值的函数（那是宿主机上跑的一次作业），而且它自报的临时目录名是这一趟现取的，两个进程天然不同。它今天由 test_68 那条飞行自己的判据判（逐帧计数、产物字节、取消落在哪儿），那一份判据一个字节没动。这一条在 `test_426` 的"判不了什么"里写清了。
- **`digest` 的 `frame` 那个 scope 也没进**：见上面"记忆化的键"里那条边界。它今天由 test_104 / test_341 判。
- **画面外观里数"这一拍做了多少活"的那几格没进**：逐实例写了几条顶点流、蒙了几次、版本读了哪些行、几何缓存命中没有、以及 `upload_identity`。派生存储被删掉之后同一张图要再蒙再写一次，它答"我又做了一遍"——那不是另一张图。同一张图由 `upload_batch_sha256` 判。
- 这五类读数在会话上归零，但它们仍以会话为入口（`the_export_progress(session)`、`the_properties(session, gesture)` 等）；"读数签名里不出现会话类型"是票 07 的判据，不是这一票的。
- 导出的作业表与线程表仍在会话上（读数不再读它，但它还住在那里）：那是"宿主事实搬宿主"那一票的活，这一票没动它。
- 本票没有跑 `--tier full`：它不是收尾票，整档由 closing 那一票跑。
