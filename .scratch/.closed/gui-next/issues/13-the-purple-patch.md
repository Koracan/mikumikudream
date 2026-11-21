# 13: 视口偶发画出紫色的一块

**What to build:** 视口渲染偶发错误——领带中部整块变紫（品红）。先把它变成可判的，再修。

**Evidence:** 用户截图（2560x1600）：Tda 式ミク・アペンド 载入后，领带中段出现一块**矩形品红区域**，其余画面正常；偶发，不是每次都有。

**Blocked by:** —

**Status:** done

- [x] 先做到**可重复**：同一场景连续画 N 次（render_frame 逐次比较 sha256，或用真窗口连续 screenshot），给出「N 次里有几次不同 / 差在哪些像素」的读数。不可重复就把所有试过的条件写进票面。
- [x] 找到原因并修；修完同一读数必须为 0 次不同。
- [x] 品红本身要解释清楚是哪一份字节（未初始化的纹理？错误的句柄？还是本来就在模型里的材质）。
- [x] 不能以「换一台机器就没有」结账：给复现条件与判据。

## 读数

机器与配置：Intel(R) Arc(TM) 130T GPU，backend=D3D11，模型 .dsh/tda/miku.pmx（206 骨）。所有读数都来自同一份可执行文件。

- 离屏 GPU（render_frame，逐次 sha256）：1280x800 连画 8 次 → 1 个 sha256，0 次不同；2560x1600 连画 8 次 → 1 个 sha256，0 次不同（12290603 B）。
  器具（入库，本票新加的一个动词）：python .scratch/gui-next/harness/window.py draws build/mmdm_gui.exe --model .dsh/tda/miku.pmx --canvas 2560x1600 --draws 8
- 真窗口连续 screenshot（2560x1600 设备像素，即 1280x800 逻辑 × dpr 2，与用户截图同一尺寸）：
  - set_preview(export) + switch_physics(off)：连拍 6 次 → 1 个 sha256，逐像素 0 处不同。
  - 默认 real-time + physics on：连拍 10 次 → 10 个 sha256，与第一张最多差 93296 像素（网格与模型/头发/领带的物理走动，框 (6,16)-(2547,1587)），品红像素 0。
  - play_pause 之后：没有载入动作，游标走的是同一份姿态 → 连拍 10 次 1 个 sha256。
- 所以「同一场景连画 N 次」这条判据在这台机器上是 0 次不同：锁住世界的状态与放任它走这两种条件都试过，偶发差没有出现。

## 品红是哪一份字节

是 gpu_render/texture_table.cpp 里那张 1x1 的标记贴图 kMarkerRgba = {255, 0, 255, 255}（texture_table.h 里那一格常量），不是资产里的材质：模型那 13 张贴图逐张查过，没有一张带 (255,0,255) 像素；片元着色器只在 alpha_and_marker.y > 0.5 时把基色换成这一格，而那一格只在 TextureTable::acquire 判定「这张贴图解不开」时才写 1。

它画出来的形状是那一段材质自己的三角形：把 body00_MikuAp.tga 弄坏再画，躯干与四肢整片变成 (255,0,255)，共 32548 像素，日志里点名 material 'skin'/'body00' texture 'body00_MikuAp.tga' cannot be decoded ...; this material is drawn magenta。领带中段那一块，就是领带那一段材质被画成了这一张标记。

## 原因

一次「这一次没读到」被记成了「这个文件读不了」，而且记了三处：

- cpu_render::TextureCache::load 只在 (size, mtime) 变的时候重解，失败的结果也一起记住；
- gpu_render::TextureTable::acquire 把失败的那一格（指向 1x1 品红）连同理由一起写进 entries_；
- gpu_render::RenderCore::upload 的「材质段命中」只要资产几何没变就直接复用上一拍的逐段着色资源。

于是：载入那一刻只要有一次读不到（文件被别的进程独占、杀毒在扫刚解开的目录、云同步的占位文件），这一格就一直是品红，直到进程退出；下次再载入时文件已经可读，于是「偶发」，而且「重启就好了」。窗口这一侧过去把 log 传成 nullptr，这块品红一个字的解释都没有。

读数（同一份 exe、同一份模型；第一张画之前把 body00_MikuAp.tga 以不共享的方式打开，画一张，关掉那个句柄再画一张；文件本身的 size 与 mtime 从头到尾没变）：

- 修前，离屏：第一张 32548 品红像素；松开句柄后第二张还是 32548，而且第二张一句日志都没有（表里记着，没再去问）。
- 修前，真窗口：viewport_picture_shot 第一张 59278 品红像素，松开后 59270；viewport_ledger 里没有这一格可读。
- 修后，离屏：第一张 32548，并带两句点名（material 与文件路径、理由）；松开后第二张 0。
- 修后，真窗口：第一张 59251，viewport_ledger 的 marker_segments=2 并带那两句；松开后 marker_segments=0，viewport_picture_shot 0 品红像素。真窗口那几张的品红像素数每跑一次略不同（物理姿态不同），在 59250 上下。

## 修了什么

- TextureCache 只记像素，不记失败：解不开是这一次尝试的结论，下一次再问一遍。
- TextureTable 只记解开的贴图，失败那一格不进表（表也从「一条条目」简化成「路径 -> 贴图」，Entry 那两个只为失败存在的字段一起删掉）。
- RenderCore：上一拍画过品红的批次，这一拍的材质段不算命中（逐段着色资源重来一遍，文件能读就画回贴图）；Upload 多一格 marker_segments。
- 窗口第一次把这件事说出来：viewport_ledger 多一格 marker_segments，并把核心为这一批说的那几行放进这次答案的日志里（点名哪一段材质、哪个文件、为什么）。
- 读到一半失败的贴图现在说 could not be read to its end，不再冒充「没有签名」。

## 复现条件与判据

条件：模型的一张漫反射贴图在某一次 acquire 时读不到（这里用「别的进程以不共享的方式打开它」模拟），之后又读得到；文件本身的 size 与 mtime 不变。

判据：松开之后的下一次 render_frame 画出的品红像素必须是 0；真窗口那边下一拍的 viewport_ledger 必须报 marker_segments=0。修前这两个数分别是 32548 与「没有这一格可读、画面一直是品红」。

真窗口那一条已经是一个入库的动词，一条命令就是判据：

    python .scratch/gui-next/harness/window.py locked build/mmdm_gui.exe \
        --model <一份模型拷贝>/miku.pmx --texture <同一份拷贝>/body00_MikuAp.tga

它自己关窗，打印 held 时与松开后的 marker_segments 以及核心那两行，两个读数对上才退 0。

## 没做到的

- 没有在用户那台机器上复现「偶发」本身：这里证到的是机制（一次读不到 → 一块永久品红），至于用户那边那一次是哪一个瞬间读不到（杀毒？解压？云同步？），本机答不了。修后 viewport_ledger 会点名文件与理由，那台机器上可以直接读出来。
- 没有为「一次读不到」写测试：仓库里的 fixture 模型都不挂贴图，造一份带贴图的 fixture 要另写一个 PMX 写手；本票的判断用具是上面那个 draws 动词与这份「独占打开」的条件。
