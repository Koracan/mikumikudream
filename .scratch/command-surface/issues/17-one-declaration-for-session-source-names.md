# 票 17：会话来源的名字在三族里是同一份声明（实测：`--model` 现在有三个意思）

## 背景（实测读数，不是推测）

票 06 建了 `src/gui/param_groups.{h,cpp}` 的会话来源参数组，票 07 把视口那一组也搬了进来，
但**只有时间轴一族真的拼了会话来源组**。我在合并后的 master 上逐入口渲染帮助、抽出 `--model` 那一行：

```
distinct --model help lines: 3
  [optional] the model (.pmx) to load; bone, vertex and normal fingerprints come from the evaluator's own skinning…
      timeline_dump, timeline_window, timeline_probe
  [required] the PMX the geometry comes from: the evaluator's own skinning result, read once and placed as two instances
      viewport_dump, viewport_render
  [optional] the PMX model whose handles this session poses; bone, vertex and normal fingerprints come from the…
      gizmo_dump, gizmo_probe, gizmo_window
```

**同一个名字，三句话，连"必填/可选"都不一样。** 这正是 spec 说这个 epic 要拆掉的那件事
（"今天 --model 在三族里有三个意思"）。参数组的机制建起来了，可它没有兑现承诺。

## 要的结果

* **三族的会话来源名字读的是同一份声明**（名字 + 那句话的含义），逐字相同，判据双向钉住；
* **"必填"是每个入口自己的事实**，允许不同，但每个不同的地方要写清理由 —— 组声明的是"名字与含义"，
  不是"这个入口能不能没有它"。所以形状上：`entry_params({...}, session_source_params())`，
  需要收紧的入口在**取值期**点名拒绝（`entry 'viewport_dump' requires --model …`），而不是靠声明里那个 bool；
* 票 07 报的两个阻塞项要有结论，二选一都行，但必须落到代码与判据上：
  1. `camera-aspect` 与手柄一族冲突（那一族的宽高比**就是**视口那一对像素）；
  2. `project-load` / `no-frame-cache` 手柄一族**没有实现**。
  如果结论是"组要拆开"，那就拆成"三族都实现的那些"与"只有某些族实现的那些"两组，
  并且判据要跟着说清：**拼了组的入口之间逐字相同，没拼的要在这张表里点名并写理由**
  （票 06/07 已经建了 `NOT_JOINED_YET` 这张表，扩展它）。

## 不许做的事

* 不许为了让判据绿而把 `--model` 的必填性"统一"成声明里的一个 bool —— 那会把"这个入口没有模型就跑不了"
  这条真实事实藏进一句共同的措辞里。
* 不许声明一个入口不接受的参数（那正是本 epic 要拆的病）。
* 不许改相机矩阵/指纹的数值（`camera-aspect` 若要接线，先证明产物字节不变）。

## 判据（正控 + 反证）

* 正控：三族的会话来源名字集合与那句话**逐字相同**（从二进制渲染的帮助里读，不读源码字面量）；
* 反证：给其中一族的那句话改一个字 ⇒ 红并点名是哪一族、哪个名字、漂在第几个字符；
* 反证：从某一族抽掉一个组成员 ⇒ 红（"声明了组里任何一项的入口必须在表里"）；
* 反证：给某一族多声明一个它不接受的参数 ⇒ 产品必须在取值期点名拒绝（不是静默收下）。

## Comments

- 2026-10-04（票 17 实现轮，结论）：**那一组拆成三层**，分层的依据只有一条：哪一族真的实现了它。
  声明只有一份（src/gui/param_groups.cpp），三族都指它，于是「同一个名字在三族里是同一个意思」现在是
  结构上的事实，不是约定：
  - `session_source_params`（几何 / 动作 / 起始帧）：**三族都实现**（时间轴三形态 + 脚本入口 + 视口两条
    + 手柄三条，共九条入口）。
  - `session_range_params`（末帧 / profile / 子步 / 约束图）：时间轴三形态 + 脚本入口 + 手柄三条实现，
    **视口不接**（它只看一帧：没有末帧，也不读物理）。
  - `session_load_params`（工程装载 / 帧缓存 / 相机宽高比）：**只有时间轴三形态与脚本入口**实现。
  票面说「拆成两组」，这里拆成三层：视口那一族除第 1 层外两项都不实现，把它算进第 2 层，等于在帮助里
  声明四个它不接受的参数 —— 那正是本 epic 要拆的「帮助对用户说了谎」。三层比两组更诚实，仍然是同一份
  声明、仍然逐字相同。

- **票 07 报的两个阻塞项，结论如下（两条都落到代码与判据上）**：
  1. `camera-aspect` 与手柄一族冲突（那一族的宽高比**就是**视口那一对像素）：它留在第 3 层，只由
     时间轴 / 脚本那一族接。手柄与视口两族不接它，理由逐条写在 tests/test_89 的 `NOT_A_TIER` 里
     （票 07 那条注释指向的 `NOT_JOINED_YET` 已按三层扩成两张表）。**没有把 camera-aspect 接线到任何
     一族**，所以相机矩阵与指纹一个字节都没动。
  2. `project-load` / `no-frame-cache` 手柄一族没有实现：同样留在第 3 层，手柄两族不接；视口两族也
     不接（工程装载与帧缓存都住在会话装载那条路上）。「声明一个入口不接受的参数」这件事因此没有发生 ——
     反证在 tests/test_89：真跑一次二进制，那一族给了它必须点名拒绝（rc=2、什么都没做）。

- **「只实现了某一层里一项」的族怎么读那份声明**（窗口探针就是这一类）：声明里写
  `member_param("session_range_params", "profile")` —— 它返回的是那份共享声明里的**那一行**
  （名字、吃不吃值、必填、那句话一个字都不在调用点重写）。所以豁免的只有「整层」，**那句话没有豁免**：
  窗口探针渲染出来的 `--profile` 与其它七条入口逐字相同。它接不了整层（第 2 层还有 substeps / end /
  ik-graph 它没有实现），理由写在 tests/test_89 的 `NOT_JOINED_YET`；判据
  `test_a_member_is_word_for_word_wherever_any_entry_declares_it` 读的是**任何一个**声明了组内成员的入口，
  反证就是把窗口探针那一句改一个字 ⇒ 红并点名它、`--profile`、第几个字符起漂。

- **「必填」是每个入口自己的事实**：共享声明里那一列一律是 optional（`test_the_shared_declaration_
  carries_no_requiredness` 钉住它）。不给 `--model` 时逐条点名或判定否，记在 `NO_MODEL_VERDICT`：
  视口两条**取值期点名拒绝**（rc=2、什么都没做，消息就是票面给的那一句 `entry 'viewport_dump' requires
  --model …`）；时间轴数据路径**取值期点名拒绝**（`--project-load` 是同一份会话的另一个来源）；手柄
  三条**判定否**（rc=1，它们把「为什么红」写进那份 JSON，它就是字据）；时间轴探针 / 脚本入口收为可选。
  视口那两条的实现换了地方（声明里那个 required bool 删掉，拒绝挪到 src/gui/viewport_cli.cpp），但
  **退出码、点名、stdout 空、无产物都不变** ⇒ 产品字节与既有判据一律不变。

### 登记项（下一票取）

1. **`--profile` 的默认值分两族**（时间轴 / python 默认 `stable` = 真的推进物理；手柄三形态
   默认 `none` = 纯 FK）。这一票**有意留着**：统一它要改手柄那一族的产物字节（那份 gizmo JSON 的
   transform / vertex 指纹全变），而本票的射程是「一份声明」，不是「换默认值」。共享那句话因此
   **只声明含义、不写默认值** —— 写了就会对所有族都讲一句，而它对其中一族不成立。现在每一族的
   默认是什么是**行为事实**，由 tests/test_89 的 `NO_MODEL_VERDICT` 同一套读法记着（真跑一次二进制）。
   下一票取法：要么把两族的默认统一（改产物字节，走 B 类），要么把共享那句话改写成不涉默认值、
   并把两族的默认值写成两条各自带理由的判据。

2. **不给 `--model` 时手柄三形态判否（rc=1），时间轴 / 视口点名拒绝（rc=2）**。这一条**有意
   不同**：手柄那一族把「为什么红」写进它那份 JSON 报告（那份报告就是字据，已经落盘），所以它
   **做了事** ⇒ 按 ADR-0024 那是「跑了、判定否」那一档，不是「什么都没做」；视口与时间轴那两
   条在装配之前就停了，一个字节都没写 ⇒ 拒绝。把它改成 rc=2 会删掉那份证据（改的是产物路径，
   不是措辞）。差异与理由写在 tests/test_89 的 `NO_MODEL_VERDICT`，并由
   `test_a_missing_model_is_judged_by_the_entry_that_declares_it` 按行为钉住（真跑一次二进制读退出码、
   点名与磁盘上有没有东西），所以它是一条**有判据的决定**，不是一次意外。

- 顺带收掉：`--viewport-size` 之前在视口族（entries.cpp 那份措辞）与手柄族（参数组那份措辞）各有一句，
  两族都指 param_groups 的 `viewport_params()` 之后只剩一份。`--frame` **不在**会话来源这一组里
  （它不是「会话从哪儿来」，是「这一次看哪一帧」，而且三个族给它的默认值不同），本票没有动它。
