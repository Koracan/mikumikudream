# 窗口复现：重构前后的六步对照

这一份把用户报告里的六步走一遍，并把每一步判成 PASS / FAIL。它判窗口自己的读数，不读 `src/`：
期望值来自包内那份 `i18n/catalog.tsv` 与本包自己答出来的读数。

## 跑

    python tools/gui_repro/run.py --package old
    python tools/gui_repro/run.py --package new
    python tools/gui_repro/run.py --judge-only build/gui-repro/new

一次跑自己起一个窗口（`--package` 是包根目录，或 `old` / `new` 两个别名），走完就关掉。
同一个包已经有一个窗口开着时它拒绝启动，不动别人的会话。
产物落在 `build/gui-repro/<label>/`：每一步的截图、那一步的无障碍树、汇总的 `observations.json`。

## 判据从哪来

- 一步做了什么：控制端口（`mcp/mmdm-mcp.py run --script`）。每一条调用落在窗口自己的线程上，
  两次调用之间走的是窗口自己的钟。
- 指针：走产品自己的 `view_mouse`，不动桌面指针（这台机器不是一个人独占的）。
- 文案、栏目、状态行、结构视图的类型列：走 UI Automation（屏读器看到的那一份），因为这几格没有算子读数；
  期望值取包内 `i18n/catalog.tsv` 的译文。
- 画面：窗口自己的 `screenshot` 算子，裁视口那一块算画了没有、换没换。

## 它判什么

| 组 | 用户第几步 | 判的事 |
|---|---|---|
| 1 | 打开 | 预览模式、成立的帧、不播放也交接画面、视口不空、fps 格子 |
| 2 | 点 camera | 结构视图类型列已翻译、属性面板标签已翻译、按需显示、距离的正负号 |
| 3 | 导入模型 | 会话站到新模型上、属性面板里有模型摘要、时间视图只显示筛选后的行、视口画出模型、标题脏标记 |
| 4 | 导入动作 | `open_motion` 成功、时间轴有了键 |
| 5 | 播放 / 暂停 | 游标真的走过、暂停停下 |
| 6 | 拖动 | 按下不动、拖动转向、视口跟着重画 |
| 7 | 菜单行 | 状态行只有会话那几格，没有算子那一整句 log |
| R | — | 复现要用到的读数本身（`time_view` / `widgets` / `panel_switches` / 视口像素对） |

读不到的一格算失败，不算跳过：没人读到的格子没有同意过。

## 两次跑的比法

    python tools/gui_repro/run.py --package old --label old
    python tools/gui_repro/run.py --package new --label new

两次的 `observations.json` 同名同形，一次 diff 就是哪几条从绿变红。
