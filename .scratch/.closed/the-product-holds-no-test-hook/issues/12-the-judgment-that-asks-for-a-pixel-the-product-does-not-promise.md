# 12: 一条判据要求了产品不保证的东西

**Status:** claimed

收尾票 06 在六趟整跑里量到：\`tests/test_367\` 的 \`test_the_two_arms_draw_the_same_bytes\` **会以 1 个像素抖**。
逐像素比：702×529 里只有 \`(336,473)\` 一点不同（212,212,212 vs 背景 63,63,63）；两臂的 \`identity\` 与 \`batch_sha256\` 一直相同；同一会话连画 6 张 sha 全同；
两扇空闲窗口互相相同；这类窗口 \`render_device=gpu\`（D3D11）。**两次独立进程的 GPU 光栅化在三角形边缘一个像素上的覆盖判定不一定相同。**

按 \`docs/agents/test-disciplines.md\` 与 \`PHILOSOPHY\`（我们讨厌测试）：这条判据要求的东西**产品不保证**，所以不是“加个 1 像素容差”的事——那是把一条假判据调得看不出来。

## 要做的

1. 把那一臂按它真正能证明的东西重写，三个候选（你自己选并说明理由）：
   - **同一进程内再画一次**必须逐字节相同（这一条产品能保证，\`test_110\` 已经在用）；
   - **两臂的\`identity\`、\`batch_sha256\`、上传字节数**相同（\`test_366\` 已经在判）；
   - 若你确实想判像素，**就把那一跑固定在 CPU 光栅化上**（产品自己的 cpu 设备），那是确定的；并在判据里写明“这一臂靠的是 cpu 光栅化，GPU 在边缘像素上不保证”。
2. 不许用“容差”来救它（一个像素的容差会把真差异也吃掉）。
3. 若你判定这一臂应该**整条删掉**（它原来拦的事已由别人拦），就删并写清原来拦什么、现在谁拦。
4. 附带查一件（低优先）：\`test_155\`的 \`--session start\` 偶发 \`rc=1\` 且 stdout/stderr 全空（全量档一趣 errored，单跑 10/10 绿）。若能复现，说清是产品问题还是判据在读一件不保证的事；不能复现就在 Report 里写下你试过的条件与没能重现的事实。

## 验收

\`test_367*\`、\`test_366*\`、\`test_110*\`、\`test_379*\` 全绿；整档 \`mise run test --tier fast --no-build -j 4\` 绿（\`unknown\` 也不许有）；\`mise run lint\` 绿。

## 判不了什么

写清“跨进程的像素逐字节相同”从今天起由谁担保（没有人），以及为什么那不是产品能承诺的东西。

## Report

状态：完成。分支 `hook-pixel`，基点 `74b9c4b2`（基于最新 main），开工后没有 merge。产品（`src/`）一个字节没动：那一跑钉到 cpu 用的是产品已有的 `render_frame --device`（交互那一路本来就收它，见 `src/render/render_frame_session_operator.cpp` 里的 `named`）。`tests/window_ledger.py` 没动：两条臂还是两次窗口冷启。

### 一、那一臂改成了什么（选第三条候选，理由在前）

三条候选里头两条各自会把这一臂唯一还说得清的那件事丢掉：

- **候选一（同一进程内再画一次逐字节相同）**只能说出“同一份输入在同一进程里是确定的”。那件事 `test_110` 已经在判（`same_bytes_problems`：同一扇窗口同一个状态按第二次），而这里的坏法是**两次请求的次序不同**，不是同一会话里的第二次按压——换成它就把这条坏法漏掉。
- **候选二（只判 identity / batch_sha256 / 上传字节数）**把“画出来的图没变”整条删掉。`identity` 与 `batch_sha256` 说的是**交上去的那批字节**：它不含相机与那三个显示开关。两臂若在另一种次序下把相机或叠加层摆到别处，这两条全绿——下面第三节第 2 次注入就是这样：identity 与 batch_sha256 相同，图差一个 sha。
- **所以留下“图逐字节相同”这条事实，只把它钉在唯一承诺得了它的渲染器上**：产品自己的 cpu 光栅化。同一份输入逐字节相同这件事 `test_152` 已经在判（同一份命令两趟）；gpu 那一份不是这一版的事实。

改了什么（`tests/test_367_the_answer_that_says_it_painted.py`，前 / 后）：

```python
# 前
        answer = port.ask_json({"op": "run_operator", "operator": RENDER, "context": "invoke",
                                "params": {"output": path}})
# 后
        answer = port.ask_json({"op": "run_operator", "operator": RENDER, "context": "invoke",
                                "params": {"output": path, "device": PINNED_DEVICE}})   # PINNED_DEVICE = "cpu"
```

加的一条前提（原来是隐式的、而且被违反过；现在是显式的断言）：

```python
            #   前提：这两个字节只有 cpu 光栅化承诺得了。落回 gpu 时这一条先红，而不是等下面那条
            #   在三角形边缘上偶发地红（一次白的绿会让人以为跨进程的 gpu 像素是保证得了的）。
            self.assertEqual(picture["renderer"], PINNED_DEVICE, "...")
```

它读 `[OK] render_frame` 那一行里的 `renderer="..."`（产品自己的读数，加一个 `renderer_of()`），所以“这一臂真的跑在 cpu 上”本身是被判的，不是假设。模块头也写明：那两张图固定在 cpu 上、为什么 gpu 跨进程不保证、以及不许用像素容差。

两扇窗口自己的 `render_device` 仍然是 gpu（它们还是 gpu 窗口）；只有“要比字节的那两张图”是 `--device cpu` 画的。`--device` 只对那一次调用生效、不动会话那一格，这一条由 `test_153` 与 `test_155` 判着。

### 二、为什么不是容差

一个像素的容差正好把票面第 1 条量到的那件事（`(336,473)` 一点之差）判成“没事”，而同一把尺子也把“两臂真的画了不同的东西”里只差一两个边缘像素的那些吞掉：真差异与驱动抖动在像素数上不可分，容差只能选“全都放”或“全都拦”。判据该做的是**不说自己判不了的话**：跨进程逐字节相同在 gpu 上没有人担保（见第六节），所以这条事实只能在 cpu 上判，而不是在 gpu 上判得松一点。

### 三、先红（两次注入，都已还原、没有提交）

1. 让请求落到 gpu（`device: "gpu"`，模拟“产品把 `--device cpu` 吞掉了”）——前提这一条立刻红，而且是**确定的**红，不用等三角形边缘那一次运气：

   ```
   AssertionError: 'gpu' != 'cpu'
    : the arm that sat empty first' answer names the renderer 'gpu' and this arm asks for 'cpu': the byte comparison below is only a promise on cpu rasterisation (two independent processes' gpu edge coverage is the driver's polygon rule, not this version's fact)
   counts: cases=2 passed=1 failed=1 errored=0 skipped=0 unknown=0 => not green
   ```

2. 让第二条臂把同一批字节画成另一张图（点名外观之后把三个叠加层关掉再画一次）——identity 与 batch_sha256 两关照旧过，红在字节那一条：

   ```
   AssertionError: 'bfc8961fe2362df81e5492fc757eface895aa54d9fa1138527d6f52efc7a2020' != 'c24f5ccf5065a833804b63b061ba1dd719bb86b9ce0133755389efb4ac099f78'
    : the two arms drew two different pictures (...split-frame.png vs ...one-step-frame.png): the counter-proof changed what the product draws, not just when
   counts: cases=2 passed=1 failed=1 errored=0 skipped=0 unknown=0 => not green
   ```

### 四、转绿与读数

- `test_367` 单跑 6 趟全绿。两臂的 cpu 图在这 6 趟 × 2 次里 sha 全是 `bfc8961fe2362df81e5492fc757eface895aa54d9fa1138527d6f52efc7a2020`（1114756 B，702×529）——跨进程、跨臂都逐字节相同。
- 同一批里旧的那一跑（会话自己的 gpu）5 趟都是 `30f04a99…`，本机这 5 趟没撞上抖动；票 06 那次读数（702×529、`(336,473)`、212 灰 vs 背景 63 灰）仍然是真的，只是低频。
- `--pattern 'test_367*|test_366*|test_110*|test_379*'`（`-j 4`）：`counts: cases=18 passed=18 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 整档 `mise run test --tier fast --no-build -j 4`（691.9 s，`build/test-results/20261030T230849Z-fast-j4.txt`，提交 `c263a83b`、dirty=no）：

  ```
  counts: cases=2458 passed=2458 failed=0 errored=0 skipped=0 unknown=0 => green
  ```

- `mise run lint`：rc=0，无输出。

### 五、`test_155` 的 `--session start` 偶发 rc=1

**没能重现**：`test_155` 与另外五个带窗口 / 起宿主的模块（110、367、366、133、136）一起 `-j 4` 连跑 3 趟，每趟 61 例全绿；整档快档那一趟 `test_155` 10/10 绿。没有一次 rc=1。

但这条读数的**形状**已经说明它是什么，所以不必等它复现：

- **产品里 `--session start` 没有 rc=1 这条路。** 退出码表（`--api-json` 那三格）里 1 = `judged_no`；`run_session_gesture` 的 `start` 走 `start_the_host()`，它每一条失败路都是先 `refuse(...)`（stderr 一行）再返回 2，`run_the_host()` 的失败路也是 2。全树唯一返回 1 的会话手势是 `stop_the_host()`（“端口到时还在答”）。
- 所以 `rc=1 + stdout='' + stderr=''` 不是产品做的决定，是**进程被外部收掉**的样子，且那一枪给的退出码是 1。这台机器上确实有一个这么收进程的东西：`tools/process_identity.py` 动手时用的就是 `TerminateProcess(handle, 1)`。它记 pid + 那个进程自己的创建时间、收之前重开 pid 核对创建时间；唯一的窗口是“记凭据那一刻号已经被回收”——那一枪就落在刚拿到这个号的**别人**身上。
- 整档 14 并发时每个 worker 都在起 / 收宿主，这个窗口最容易撞上；单模块单跑时几乎没人在抢号，所以 10/10 绿。票面那次正是“全量档第一趟 + 同模块其余 9 条全绿”，形状对得上（只收掉一个不相干的进程，不动整块）。
- **判据这一侧因此一个字没改**：加一次重试就是要它去等一件这台机器不担保的事（判据不读负载），而这条读数红的时候说的正是“我起的那台没答上来”——那确实没法判。

判不了：我没有拿到那一次的进程表，“是谁收的”是推断（退出码形状 + 本机唯一的 `TerminateProcess(…, 1)` 调用点），不是观测——pid 回收之后“那个号当时属于谁”就不存在了，事后读不出来。也没法靠多跑几趟把它逼出来：概率随并发数走，`-j 4` 比票面那趟低一个量级。

### 六、判不了什么

- **“两次独立进程的像素逐字节相同”从今天起没有人担保（gpu 那一侧）。** 这不是“暂时没人判”，而是产品承诺不了：像素逐字节相同意味着“覆盖判定的浮点结果与光栅化次序在两次进程里完全一致”，而产品交给驱动的只有几何、相机与三个显示开关，其余是驱动的多边形规则——同一张卡同一个驱动的两个进程都可能在一个三角形边缘像素上给出不同覆盖判定（票 06 量到 1 点）。cpu 那一份担保得了（`test_152` 判同一份命令两趟），所以这一臂钉在那里；钉不到的地方就删掉那条断言，而不是把它放松。
- 一扇 **gpu 窗口上的 `render_frame` 图**仍由 `test_155` 判（renderer / backend / adapter、四角是背景、画面里不止背景、cpu 与 gpu 落在同一处），但**没有任何一条判它跨进程逐字节相同**——今天没有，也不该有。
- `render_frame` 答案里 `sha256` / `bytes` 与盘上那份对得上：判在 `test_153` 的 `product_problems`（会话那一路，cpu 宿主）与本文件（两条臂各一次 cpu 那一跑）。算出那三格的那一处代码与渲染器无关，所以钉在 cpu 上没丢掉这件事；**“gpu 那一份的答案也这样”没有单独的判据**。
- 本机之外的读数：没有。抖动是这张卡这个驱动的事，换机器读数会变（但判据不再依赖它）。

