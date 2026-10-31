# 00: 写过一条键的窗口不再在退出时崩

**What to build:** 退出时不再崩。今天一个运行过脚本、并且会话语义下真的写入过一条键的窗口进程，在退出时会以 `0xC0000005`（有时 `0xC00000FD`，栈溢出）结束，复现率约四分之一到三分之一。要的是崩在退出那一刻的原因被点名、并被拿掉；不是复现率降到看不见。

**Blocked by:** 无。它是本批每一张的门票：本批的出口条件是"构建 + 全量判据 + 便携包验收"一起绿，而这三样都从退出码上读答案，一个四分之一的退出崩溃会让每一条判据的退出码变成不可信读数。

**Status:** resolved

- [x] 跑过脚本、会话语义下写入过一条键的窗口，退出码是 0
- [x] 退出那一刻谁在拆什么被点名（"只有写过键才崩"这一句按下面量到的证据改写）
- [x] 三组对照仍然都是 0：同一条脚本不落笔、末尾 `new_project`、末尾 `os._exit(0)`
- [x] 不新增判据（见"判不了什么"）

## 今天的样子

判别式：同一段脚本 + 一次属性面板落笔 = 24 次里 6 次崩；同一条脚本去掉那次落笔 = 24 次里 0 次；脚本末尾 `new_project`（退出时是空工程）= 16 次里 0 次；脚本末尾 `os._exit(0)` = 16 次里 0 次。盘上一切照旧：崩之前所有读数都打印出来了。

与渲染器无关：`QT_QPA_PLATFORM=windows` 那一份同样复现（8 次里 2 次）。它是被整理模型池那一批时撞见的：那六条判据本来在 cpu 渲染器上跑，红的原因是 `setUpClass` 读了窗口进程的退出码 `rc=3221225477`，而读数全在。最小复现脚本记在 `editing-pool` 的票 19 里。

这一张是从 `editing-pool` 搬过来的，那一张在本张落地时标为解决并指回这里。

## 判不了什么

没有任何一格拥有"退出时不再崩"这条事实：四分之一概率的形状不是判据，因为判据不读负载，也不留一条在任何一次合法改动上都会误咬的判据。它由每一张读退出码的判据共同暴露——这是这一批明确接受的欠账，缺的覆盖是事实，不是无声。


## Comments

落地：main `aa957398`（分支上的提交 `7e92a9cf`，六个文件、22+/14-，产品源码，tests/ 与 benchmarks/ 一字节未动）。

### 退出那一刻谁在拆什么

`MainWindow` 是 `runWindowScript` 里的栈上对象。析构顺序是：先 `~MainWindow` 的函数体，再它的成员
（`properties_` / `console_` / `structure_` 三个 `unique_ptr`），最后才是基类 `~QObject` 删掉那棵控件树
（`dock_properties_` → scroll → body → 七格 `QDoubleSpinBox`）。这三个 panel 都不是 QObject，却往
"自己不拥有、且比自己活得久"的控件上接了捕获 `this` 的 lambda，`connect` 的 context 传的是控件而不是接收者。
于是控件树被删的那一刻，信号照样打到已经析构掉的 panel 上。

为什么崩在这一格：属性面板落笔那一下（`properties_panel.cpp` 的 `box->setFocus()`）把焦点留在被落笔的那格。
控件树拆除时 Qt 给这一格发 FocusOut，`QAbstractSpinBox` 借机 interpret 文本并 emit `editingFinished`，
lambda 走进已死的 panel，第一句就是 `dirty_[component]`。

原始证据：崩溃 RIP 的 RVA 经链接器 /MAP 反查落在 `properties_panel.cpp.obj` 的
`std::map<std::string,bool>::_Try_emplace`；探针 build 同一次退出连打两行再倒：

    [probe] the properties panel is torn down; the focused widget is 'mmdm_prop_rz'
    [probe] a callback arrived AFTER the panel was torn down: finished('rz')

修法：三个 panel 改成 `QObject` 接收者（`connect` 的 context 由控件改成 `this`，连接随接收者一起消失），
`SteppedSpinBox::stepped` 那个 `std::function` 在析构里显式清掉。

### "只有写过键才崩"这一句不成立

量下来它不是门槛：写键只是"落笔把焦点留在某一格"的代理。主控的独立四臂（同机、同 exe、每臂 24 次，
脚本是 test_278 那一段）：落笔臂 `{0: 24}`，删掉落笔那一臂 `{0: 22, 3221225477: 2}`；实施方的读数同理
（落笔臂 24 次 4 崩、48 次 3/5/10 崩；t278 臂 24 次 2 崩、48 次 9；typing-only、直接 `motion_set_key`、
`--smoke-test` 修前也是 0）。所以这条判据该说的是：退出时某一格是否还握着焦点（一次落笔就会），
以及那棵控件树是否比它的回调接收者活得久。判的是同一处所有权错位，不再把它绑在"写过键"上。

### 修后读数

主控独立复核（分支 `sms-00-exit-crash` 的树上，四臂各 24 次）：

    dirty          n=24  {0: 24}
    clean          n=24  {0: 24}
    empty-project  n=24  {0: 24}
    os-exit        n=24  {0: 24}

实施方另记：落笔臂 48 次两趟 + 探针 build 一趟共 0/144；t278 臂 48 次 0、24 次 0。

合到 main 之后（`aa957398`，重建一次）：

    #20261028T182542Z-pattern-j4 pattern ...@aa957398 ... (dirty=no, branch=main, stale=no)
    counts: cases=102 passed=102 failed=0 errored=0 skipped=0 unknown=0 => green
    （pattern: test_61_* | test_275_* | test_13_* | test_278_* | test_98_* | test_59_* | test_247_* | test_184_* |
    test_186_* | test_185_*）

分支上另跑过 `test_61_the_structure_view_and_properties|test_275|test_13|test_278` 26/26 绿与
`test_278|test_98_mcp_can_act` 27/27 绿；`mise run lint` 绿。

### 判不了什么

不立判据（理由在原票里，四分之一概率的形状不是判据）。这一条事实仍然没有一格拥有它。

### 顺带看到、没有动的

`src/gui/viewport_cli.cpp:358` 的 `QObject::connect(viewport, &QRhiWidget::frameSubmitted, viewport, [&submitted]{…})`
捕获的是一个局部变量的引用，函数返回后再来一帧就是悬垂引用。同一类"载荷活得不够久"，但不在 python 入口那条
退出路径上，本票没动它，记在这里。

