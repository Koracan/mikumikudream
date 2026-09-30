#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09 的 oracle 采集脚本：在**真实 MikuMikuDance** 里由 MMDBridge 加载，逐帧采骨骼世界矩阵。

这不是一个能在命令行跑的工具，也**不进 CI**。它必须：
  1. 手工复制到 <MMD>/mmdbridge_scripts/ 下；
  2. 在 MMD 里通过 MMDBridge 菜单把它选成当前脚本（Settings 里 ScriptName，或插件面板的下拉框）；
  3. 用 MMD 的「渲染到 AVI 文件」驱动逐帧 —— MMDBridge 只在 RecWindow 存在期间调用脚本，
     见 D:/Koracan/source/cpp/mmdbridge/src/d3d9/d3d9.cpp:2425-2428（IsValidFrame = g_isAviExporting）
     与 :118（RecWindow 创建时置真）。

MMDBridge 的调用约定（照抄自它的源码，不是猜的）：
  * 脚本以**整份文本**被 py::eval<py::eval_statements> 执行到 __main__.__dict__
    （d3d9.cpp:1627-1632 run_python_script()）——所以本文件是**顶层脚本**，
    **每个导出帧整份重跑一次**，没有 main() 入口、没有 argv。
  * 因此不要依赖 __file__（未定义）；配置从 MMDM_ORACLE_CONFIG 或
    <base_path>/mmdbridge_scripts/mmd_oracle_collect.config.json 读。
  * 模块级全局变量在帧与帧之间是保留的（同一个 __main__ 字典），但脚本会在 start_frame 被
    reload（d3d9.cpp:2493），所以状态最终以**磁盘上的文件**为准。
  * 同一个目标帧只会被调用一次（d3d9.cpp:2496-2500 的 exportedFrames 去重）。

用到的 MMDBridge Python API（d3d9.cpp:1509-1585 注册）：
  get_object_size()             -> d3d9.cpp:1255
  get_object_filename(at)       -> d3d9.cpp:1283
  get_bone_size(at)             -> d3d9.cpp:1260
  get_bone_name(at, bone_index) -> d3d9.cpp:1310（CP932 -> UTF-8）
  get_bone_matrix(at, bone_index) -> d3d9.cpp:1327（D3DMATRIX 摊平成 16 个 float）
  get_frame_number()/get_start_frame()/get_end_frame()/get_export_fps()/get_base_path()/get_hwnd()

  ---- 顶点级 API（**可选**，只在 vertices != "none" 时用到；签名照抄源码，不是猜的）----
  get_vertex_buffer_size()  -> d3d9.cpp:840-843   size_t：本帧 finish 的**顶点缓冲**个数
  get_vertex_size(buf)      -> d3d9.cpp:845-848   size_t：第 buf 个缓冲里的顶点数
  get_vertex(buf, vpos)     -> d3d9.cpp:850-861   std::vector<float>（pybind 里绑成 VectorFloat，
                                                  可 len()/[i]：d3d9.cpp:1583）：3 个 float = 世界坐标 (x,y,z)
  pybind 注册点：d3d9.cpp:1513-1515。

  ★ buf 的索引空间（别搞混）★
  get_vertex 的 buf 是 **VertexBufferList finish_buffer_list 的下标**（= 本帧 finish 的顶点缓冲的
  绘制顺序），**不是** get_object_* 的模型实例序号：见 d3d9.cpp:840-843（返回 finish_buffer_list.size()）
  与 bridge_parameter.cpp:5-20（render_buffer(buf) 先去 finish_buffer_list、再查 render_buffer_map）。
  所以顶点模式里**每一行都记 buffer 下标**，配置也用 vertex_buffers 单独指定；模型序号（objects）
  对顶点模式不适用。官方样例的用法就是这个双层循环（mmdbridge_obj_general.py:53-56）：
      for buf in range(get_vertex_buffer_size()):
          for vindex in range(get_vertex_size(buf)):
              v = get_vertex(buf, vindex)
  顶点坐标已经是**变形之后**的世界坐标，所以与 matrix_layout（矩阵转置）无关。

★ 矩阵布局（本票最重要的接口结论，硬要求写进 Comments）★
  get_bone_matrix 摊平的是 D3DMATRIX 的 m[row][col]，而 D3D / D3DX 是**行向量**约定
  （p' = p * M），平移在第 4 行 —— 也就是摊平后的下标 12/13/14。
  MMDBridge 自己的 vmd.cpp:660-667 把 D3DMATRIX 原样塞进 Imath::Matrix44，随后在
  vmd.cpp:725-727 用 local[3][0..2] 取平移，正是这个约定。
  而我们的 dump_bones（src/eval/dump_bones_operator.cpp:6-7）是**行主序 + 列向量**约定，
  平移在下标 3/7/11（= 同一矩阵的转置）。
  所以采集时必须 **转置**，否则两侧不同构、比较器会读出完全不同的平移。
  默认 matrix_layout = "dump_bones"（转置）；想原样记录 D3DMATRIX 就设 "d3dmatrix"。

没有 MMD 环境时（普通 python 解释器、CI、本仓库的测试），本脚本会明确失败：
打印「此脚本必须在 MMDBridge 环境内的 MMD 中运行」并以 rc=3 退出，**不会**创建任何文件、
也绝不会看起来像跑过了。
"""
import sys

_MMD_REQUIRED_MESSAGE = "此脚本必须在 MMDBridge 环境内的 MMD 中运行（MMDBridge 是 MMD 的 GUI 插件）"
_USAGE = """
用法（人工步骤，不是命令行工具）：

  1. 把本文件**与 tools/hashing.py 两份一起**复制到 <MikuMikuDance 目录>/mmdbridge_scripts/ 下
     （hashing.py 是 sha256 的**唯一**实现（ADR-0016）；本脚本要「自己算自己」、要给输入算摘要）；
  2. 在 MMD 里点 MMDBridge 菜单 -> 插件设置，把 ScriptName 选成 mmd_oracle_collect.py，
     StartFrame / EndFrame / ExportFPS 设成你要采的帧区间（ExportFPS 必须是 30）；
  3. 配好同一目录下的 mmd_oracle_collect.config.json（或用环境变量 MMDM_ORACLE_CONFIG
     指向别处的配置文件），至少要有 output_dir；
  4. 在 MMD 里载入自造样机 + 动作，点「渲染到 AVI 文件」（脚本只在 AVI 导出期间被调用）；
  5. 导出结束后 <output_dir>/ 下会有 oracle.jsonl 与 provenance.json，
     把它们连同 sha256 记录到 assets/oracle/ 下（见 assets/oracle/README.md 与
     docs/mmd-oracle-refresh.md）。
  6. （可选）顶点级真值：把配置里的 vertices 设成 "all" 或 [顶点索引, ...]，
     导出后**额外**得到 oracle.vertices.jsonl（每行 {"frame","buffer","vertex","p":[x,y,z]}）。
     **注意体积**：hutao.pmx 18609 个顶点 × 121 帧 ≈ 225 万行、几百 MB；
     建议只采关心的索引列表，而且先用很少的帧试采（步骤见 docs/mmd-oracle-refresh.md）。
     顶点真值的两条硬语义（本脚本会记进 provenance["vertex_stream"]）：
       * 顶点流比骨骼流**晚 1 帧**（V(f) = skin(A(f-1))）⇒ 分析侧必须错位对齐；
       * 本次窗口的**第一个采样**疑似导出前缓冲区残留 ⇒ 丢弃（属正常）。
  7. **开关值别只写进 notes**：在配置里写结构化字段 switches（物理演算开/关、形态权重、IK 轨状态），
     本脚本会原样抄进 provenance；没写就记 null（清单要求必填）。
  8. ★ **模型动作文件里不许有相机帧** ★（MMD 的模型动作与相机动作是两回事）：带非空相机段的动作
     会让 MMD 读不到它**之后**的段（IK 段就在其后）⇒ 本轮那 7 份历史样机的动作都有这个污染，
     受影响的行见 .dsh/ground/collect/README.md 的「采集语义须知」。

配置文件的键（都有默认值）：
  output_dir         必填/默认 <MMD>/out/oracle/      产物目录（oracle.jsonl + provenance.json）
  objects            [0] 或 "all"，默认 "all"          采哪几个模型实例
  bones              "all" 或 ["骨名", ...] / [序号]   采哪些骨，默认全部
  matrix_layout      "dump_bones"（默认，转置）| "d3dmatrix"（原样）
  vertices           "none"（**默认**）/ "all" / [顶点索引, ...]
                     是否**额外**采顶点级真值。默认 none = 完全保持旧行为（不产生顶点文件、
                     provenance.json 里也不出现任何顶点字段）。
  vertex_buffers     "all"（默认）或 [缓冲序号, ...]     只在 vertices != "none" 时生效
  sample             样机名，默认取 output_dir 的最后一段，写进 provenance
  operator           执行人（人工步骤必须留名）
  model_path / motion_path / mmdbridge_version / mmd_version / notes   写进 provenance；能自动填的会覆盖
                     ★ model_path 与 motion_path 是**必填**（票 01）：两者的 sha256 必须进 provenance；
                       路径取不到/文件读不了 ⇒ **采集流程报错并停**（不许静默写 null —— 那样
                       "这份真值是关于哪份字节的"就没有证据了）。
  physics_reset      ★ **是否做过物理重置**（票 01，机器可读）★ 布尔。语义照 ADR-0009 的渲染路径：
                       菜单「物理演算」先取消勾选再重新勾上（丢掉旧状态）→ 时间轴设到 StartFrame →
                       点再生让它真的走一遍 → 再开 AVI 导出。**做过才写 true**；没写/不是布尔
                       一律记 `false` 并 WARN（"没做过就是 false"，**不许用 null 冒充**：
                       null 的意思是"没记"，而这条数据必须能回答"帧 0 能不能当初始条件"）。
   collector_path     可选：显式指定"我这次在跑的是哪一份副本"。采集器的 sha256 由它**自己算自己**
                      （见下），默认按「配置同目录 -> <base_path>/mmdbridge_scripts/ -> __file__」
                      的顺序找；一处都找不到就报错（**不许**再从配置里抄一个 collector_sha256）。
   hashing.py         ★ **必需的伴生文件** ★：sha256 的**唯一**实现（仓库的 tools/hashing.py，ADR-0016）。
                      按同一套候选顺序找；一处都找不到就报错、一个字节都不写。装法见
                      docs/mmd-oracle-refresh.md §1（两份一起复制）。
  switches           **机器可读**的开关值（清单要求必填；见下面「采集语义」第 4 条）：
                       {"physics_enabled": true|false|null,   「物理演算」菜单开/关
                        "morph_weights":    0|1|...,         形态权重（尤其是 w_morph 0/1）
                        "ik_tracks":        "on"|"off"|"untouched",  IK 轨的状态
                        ...其余键原样抄}                     本脚本**只原样复制**，不猜任何值

在普通解释器里跑（包括 --help / 无参数）都会打印上面这段话并以 rc=3 退出。

★ 采集语义（本轮在真实 MMD v9.32 上实测，全部写进 provenance；分析侧照此办）★
  1. **顶点流比骨骼流晚 1 帧**：三份带顶点的真值都满足 V(f) = skin(A(f-1))
     （残差 8.14e-08 / 7.19e-08 / 1.35e-07），按**同帧**读则差 2.6e-02…4.95e-01。
     ⇒ 本脚本把 `vertex_stream.lags_bone_stream_by_frames = 1` 记进 provenance，
     分析侧必须**错位一帧**再对账（什么原因——采集读时机还是渲染相位——本数据分不出来，别猜）。
  2. **顶点窗口的第一个采样可能是坏样本**：`ik-vertex-window` 的首帧 f=15 不匹配任何姿态
     （最好 0.468，疑似导出前缓冲区残留）⇒ 第一个采样应当**丢弃**（属正常，不是采集失败）。
     本脚本把 `vertex_stream.first_sample_is_garbage = true` 与 `first_sample_frame` 记进 provenance。
  3. **帧 0 的物理状态是历史量**：`pendulum-free` 帧 0 已带 -1721 单位/s 的速度，`single-body-drop`
     帧 0 已经落地静置 ⇒ 采集流程必须写死「**先 reset 物理 → 播到第 0 帧 → 再导**」
     （按键路径见 .dsh/ground/collect/README.md 的「采集语义须知」）。
  4. **开关值必须机器可读**：配置里的 `switches` 会被**原样**抄进 provenance[`switches`]；
     配置里没写（或写得不是对象）就三个已知键都记 `null` 并 WARN —— **本脚本绝不自己猜**。
  5. **模型动作文件里不许有相机帧**（用户裁决的 MMD 约定）：模型动作与相机动作是两回事；
     带非空相机段的动作会让 MMD 读不到它**之后**的段（IK 段就在其后，plan §21.4/§21.5）。
  6. **输入记账是硬要求**（票 01）：provenance 必须回答两件事 ——
     ① "这份真值是关于哪份字节的"：model_path / motion_path 的 sha256（读不到就报错，不写 null）；
     ② "采集器是哪一份"：`collector_sha256` **由采集器自己算自己**（算的是它真正在跑的那份副本，
     路径记进 `collector_path`）。旧版是从配置里抄一个 `collector_sha256`（配置没写就是
     null）⇒「钉住采集器版本」是空转的：钉的是配置里那句手写字符串，不是代码。
"""

# MMDBridge 用 PyImport_AppendInittab 注册内建模块 mmdbridge（d3d9.cpp:1599），
# 所以 import 成功 == 真的在 MMDBridge 环境里。反之在普通解释器里必然 ImportError。
_IN_MMDBRIDGE = False
try:
    import mmdbridge as _mmdbridge
    from mmdbridge import (get_object_size, get_object_filename, get_bone_size, get_bone_name,
                           get_bone_matrix, get_frame_number, get_start_frame, get_end_frame,
                           get_export_fps, get_base_path, messagebox)
    _IN_MMDBRIDGE = True
except ImportError:
    _IN_MMDBRIDGE = False

# 顶点级 API 是**可选**的（d3d9.cpp:840-861 / :1513-1515 才有；老 MMDBridge 与本仓库票 09 的
# 测试替身都没有这三个函数）。缺了它只让顶点模式降级为 none 并 WARN，**绝不影响**默认
# （vertices 缺省 = none）的骨骼采集路径。
_HAS_VERTEX_API = False
if _IN_MMDBRIDGE:
    try:
        from mmdbridge import get_vertex_buffer_size, get_vertex_size, get_vertex
        _HAS_VERTEX_API = True
    except ImportError:
        _HAS_VERTEX_API = False

if not _IN_MMDBRIDGE:
    sys.stderr.write(_MMD_REQUIRED_MESSAGE + "\n")
    sys.stderr.write(_USAGE)
    sys.stderr.write("\n[FAIL] 没有检测到 MMDBridge 的 mmdbridge 模块，未采集任何数据（rc=3）。\n")
    sys.exit(3)


# =====================================================================================
# 以下只在 MMDBridge 环境（真实 MMD）里执行。上面已经拦住"没有 MMD"的情况。
# =====================================================================================
import datetime
import json
import os
import shutil
import time

MMD_FPS = 30.0
DEFAULT_CONFIG_FILENAME = "mmd_oracle_collect.config.json"
# 采集器在 MMD 目录下的**固定文件名**（docs/mmd-oracle-refresh.md 第 1 节让操作者复制成这个名字）：
# 它是 _collector_identity() 在 MMDBridge 环境里唯一能可靠找到「正在跑的这份副本」的地方
# （脚本被 exec 到 __main__.__dict__，没有 __file__）。
COLLECTOR_FILENAME = "mmd_oracle_collect.py"
# ★ provenance 的形状版本（**只有这一条版本轴**）★
#   * "/2" = 本脚本现在写的形状：多了 switches（原样抄配置）与 vertex_stream（顶点流相位/首帧事实）；
#   * "/1" = **14 份**已入库的历史记账（assets/oracle/**/provenance.json：票 27 之前那 12 份，含
#          `synthetic/` 合成对照，加上票 28 入库的 `ikon-nocam` / `ikoff-nocam` 2 份）——
#          **不许悄悄升版**，它们没记过开关值 ⇒ 读侧一律按「**未知**」处理（**不是** null）。
# 读侧必须同时接受 /1 与 /2：见 tests/oracle_common.py 的 provenance_switches / provenance_vertex_stream。
# ★ 份数不是判据（票 28 的裁决：读侧规则刻意保持不动）★：读侧按 **schema 字符串**分支、不按份数 ——
#   这个数只随入库增长（改它只说明记账现状）；要动读侧门槛或本脚本写出的形状都得另立一条票。
PROVENANCE_SCHEMA = "mmdm.oracle.provenance/2"
# 顶点流的相位事实（三份带顶点的真值实测：V(f) = skin(A(f-1))，残差 8.14e-08 / 7.19e-08 / 1.35e-07；
# 按同帧读差 2.6e-02…4.95e-01）。**这是采集侧对观测的记账，不是配置项**。
VERTEX_STREAM_LAG_FRAMES = 1
VERTEX_STREAM_FIRST_SAMPLE_IS_GARBAGE = True
# 分析方明确要求的三个开关值（配置里写、原样抄进 provenance；没写记 null）
SWITCH_KEYS = ("physics_enabled", "morph_weights", "ik_tracks")
# 帧与帧之间保留的状态：脚本被整份重跑，但 __main__ 字典是同一个，
# 所以用 globals().setdefault 拿回上一帧写进去的那个 dict。
_STATE = globals().setdefault("MMDM_ORACLE_COLLECT_STATE", {})


def _log(message):
    try:
        if sys.stdout is not None:
            sys.stdout.write("[mmd_oracle_collect] %s\n" % message)
            sys.stdout.flush()
    except Exception:
        pass


def _warn(message):
    try:
        if sys.stderr is not None:
            sys.stderr.write("[mmd_oracle_collect] %s\n" % message)
            sys.stderr.flush()
    except Exception:
        pass


def _messagebox(message):
    try:
        messagebox(str(message))
    except Exception:
        pass


def _config_path():
    override = os.environ.get("MMDM_ORACLE_CONFIG")
    if override:
        return override
    return os.path.join(str(get_base_path()), "mmdbridge_scripts", DEFAULT_CONFIG_FILENAME)


# ---- 唯一的 sha256 实现（仓库的 tools/hashing.py）在哪儿：与「在跑的那份采集器副本」同一套候选纪律 ------
# ★ 为什么不能写死一条路径、也不能靠 __file__ ★：MMDBridge 把脚本**整份文本** exec 到 __main__.__dict
# （d3d9.cpp:1627-1632）⇒ 现场**没有 __file__、没有 argv**。装的时候是**两份一起**复制到
# <MMD>/mmdbridge_scripts/（docs/mmd-oracle-refresh.md §1）：这份采集器 + 它 import 的唯一实现。
HASHING_FILENAME = "hashing.py"


def _hashing_candidates():
    """按优先级给出 hashing.py 的候选（每条都带「为什么是这个位置」的标签，找不到时一并打印）。"""
    found = [("与配置同目录",
              os.path.join(os.path.dirname(os.path.abspath(_config_path())), HASHING_FILENAME))]
    base_path = globals().get("get_base_path")
    if callable(base_path):
        try:
            found.append(("$base_path/mmdbridge_scripts",
                          os.path.join(str(base_path()), "mmdbridge_scripts", HASHING_FILENAME)))
        except Exception:            # 替身/环境异常：这一条候选不可用，继续找（不影响别的候选）
            pass
    here = globals().get("__file__")
    if here:
        directory = os.path.dirname(os.path.abspath(str(here)))
        found.append(("正在执行的 __file__ 的同目录", os.path.join(directory, HASHING_FILENAME)))
        found.append(("仓库里的 tools/（在仓库里直接跑时）",
                      os.path.join(os.path.dirname(directory), "tools", HASHING_FILENAME)))
    return found


def _import_hashing():
    """导入唯一实现；一处都找不到 ⇒ 抛（**不静默降级**：宁可采不到，也不产出没有实现可复算的真值）。"""
    tried = []
    for label, path in _hashing_candidates():
        tried.append("%s -> %s" % (label, path))
        if os.path.isfile(path):
            directory = os.path.dirname(path)
            if directory not in sys.path:
                sys.path.insert(0, directory)
            import hashing
            return hashing
    raise RuntimeError(
        "找不到 hashing.py（sha256 的**唯一**实现，ADR-0016）：本次不写任何数据。找过的候选：\n  "
        + "\n  ".join(tried) +
        "\n把仓库里的 tools/hashing.py 与本脚本一起复制到 <MMD>/mmdbridge_scripts/"
        "（docs/mmd-oracle-refresh.md §1）。")


_HASHING = None


def _hashing():
    """唯一实现（**延迟**导入；只找一次，之后走 sys.modules）。

    ★ 为什么延迟 ★：本脚本有一批**早退**路径（ExportFPS 不对、缺配置、输入读不到…）必须按**它们自己的话**
    报错并给出各自的退出码；依赖只在**真要算摘要**时才需要 —— 而在那之前不会写任何数据。
    """
    global _HASHING
    if _HASHING is None:
        _HASHING = _import_hashing()
    return _HASHING


def _load_config():
    path = _config_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                config = json.load(handle)
            if isinstance(config, dict):
                return config, path
            _warn("配置文件 %s 不是 JSON 对象，按全默认处理" % path)
        except (ValueError, OSError) as exc:
            _warn("配置文件 %s 读不了（%s），按全默认处理" % (path, exc))
    else:
        _warn("没有配置文件 %s：按全默认跑（output_dir = <MMD>/out/oracle）" % path)
    return {}, path


def _switches_from_config(config):
    """把配置里的开关值**原样**抄一份（绝不推断）；配置里没写就记 null。

    形状（==== 分析方明确要求的三个键 ====）：
        {"physics_enabled": ..., "morph_weights": ..., "ik_tracks": ...}
    三个键**永远在**（没写 = null）；配置里多写的键也原样抄过去（向前兼容，分析方自己解读）。
    `switches` 不是对象（或不是 dict）时三个键都记 null，并 WARN 一次 —— 不静默、也不崩。
    """
    switches = dict.fromkeys(SWITCH_KEYS)          # 三个键固定在前，值为 None
    raw = config.get("switches")
    if raw is None:
        if not _STATE.get("no_switches_reported"):
            _STATE["no_switches_reported"] = True
            _warn("配置里没有 switches（物理演算/形态权重/IK 轨的开关值）：provenance 里一律记 null。"
                  "清单要求必填 —— 请把本次实际改过的开关写成结构化字段，别只写在 notes 散文里。")
    elif isinstance(raw, dict):
        for key, value in raw.items():
            switches[str(key)] = value
    elif not _STATE.get("bad_switches_reported"):
        _STATE["bad_switches_reported"] = True
        _warn("配置里的 switches=%r 不是对象（要形如 {'physics_enabled':..., 'morph_weights':..., "
              "'ik_tracks':...}）：按全 null 记账，**不猜**。" % (raw,))
    return switches


def _sha256_file(path):
    """文件字节的 sha256；读不了 / 没给路径 ⇒ None（调用处自己决定它是不是硬门槛）。

    ★ 实现只有一份：仓库的 tools/hashing.py（ADR-0016；模块级已经把它导进来）★
    这里只留「读不了 ⇒ None」这一层包装 —— 唯一实现在读不了时**抛**，而采集器要区分
    「没有路径 / 读不了」与「摘要对不上」，所以包一层；硬门槛在 _sha256_required()。
    """
    if not path:
        return None
    try:
        return _hashing().sha256_file(path)
    except OSError:
        return None


def _sha256_required(path, what):
    """**必须读得到**的文件的 sha256：路径取不到或读不了 ⇒ 抛（采集流程停）。

    为什么不用 _sha256_file()：那个读不了就返回 None，调用处会把 None 写进 provenance ——
    门槛（tests/oracle_common.py::check_provenance_inputs）从此空转。票 01 的纪律是
    **缺了就红**，所以这里直接抛：宁可采不到，也不产出一份"不知道是关于哪份字节的"真值。
    """
    if not path:
        raise RuntimeError("%s 没有路径：输入文件哈希写不进 provenance，本次不写任何数据（不许静默省略）"
                           % what)
    digest = _sha256_file(path)
    if not digest:
        raise RuntimeError("%s 读不了：%s（输入文件哈希是硬要求：文件不存在/读不了 ⇒ 采集流程报错）"
                           % (what, path))
    return digest


def _input_hashes(config, objects):
    """provenance 里的 model / motion 输入记账：{索引/名字: {"path": ..., "sha256": ...}}。

    * model：配置里的 `model_path`（只在单实例时用）优先，否则用 `get_object_filename`
      （MMD 自己知道载入的是哪份 PMX）；**取不到路径就报错**。
    * motion：`motion_path` **必填**（本次采集用了哪份动作是"这份真值关于哪份字节"的一半）。
    """
    declared_model = config.get("model_path")
    motion_path = config.get("motion_path")
    if not motion_path:
        raise RuntimeError("配置里没有 motion_path：输入文件哈希写不进 provenance（不许静默省略）。"
                           "请把本次采集真正用到的动作文件写进配置；确实没有动作的场景必须由 tech lead"
                           "先定一个显式约定，别用 null 冒充。")
    payload = {
        "model": {},
        "motion": {"path": str(motion_path), "sha256": _sha256_required(motion_path, "motion_path")},
    }
    for index in objects:
        path = declared_model if (declared_model and len(objects) == 1) else None
        if not path:
            try:
                path = str(get_object_filename(index)) or None
            except Exception:
                path = None
        payload["model"][index] = {"path": path,
                                   "sha256": _sha256_required(path, "对象 %s 的模型" % index)}
    return payload


def _collector_candidates(base_path, config):
    """「我这次在跑的是哪一份采集器副本」的候选（按优先级）。

    ★ 为什么不能只靠 __file__：MMDBridge 是把脚本**整份文本** exec 到 `__main__.__dict`
    （d3d9.cpp:1627-1632），脚本里**没有 __file__、没有 argv**。所以"真正在跑的那份"是
    <MMD>/mmdbridge_scripts/ 下的副本（docs/mmd-oracle-refresh.md §1 让操作者复制到那里）。
    __file__ 只在有人用普通解释器直接跑它时才存在，排最后。
    """
    found = []
    explicit = config.get("collector_path")
    if explicit:
        found.append(("配置里的 collector_path", os.path.abspath(str(explicit))))
    found.append(("与配置同目录", os.path.join(os.path.dirname(os.path.abspath(_config_path())),
                                              COLLECTOR_FILENAME)))
    found.append(("$base_path/mmdbridge_scripts",
                  os.path.join(str(base_path), "mmdbridge_scripts", COLLECTOR_FILENAME)))
    here = globals().get("__file__")
    if here:
        found.append(("正在执行的 __file__", os.path.abspath(str(here))))
    return found


def _collector_identity(base_path, config):
    """**自己算自己**的 sha256 -> (sha256, 算的是哪一份副本, 找过的所有候选)。

    找不到任何一份副本 ⇒ 抛：钉不住采集器版本时**不许**写 provenance（旧版从配置里抄一个
    可能是 null 的字符串，"看起来 pin 了"）。找过的候选一并给出（换机器时一眼看出该往哪放）。
    """
    tried = []
    for label, path in _collector_candidates(base_path, config):
        tried.append("%s -> %s" % (label, path))
        if os.path.isfile(path):
            digest = _sha256_file(path)
            if digest:
                return digest, path, tried
    raise RuntimeError(
        "找不到采集器自己的副本，钉不住采集器版本（本次不写任何数据）：\n  " + "\n  ".join(tried) +
        "\n把 scripts/mmd_oracle_collect.py 复制成 <MMD>/mmdbridge_scripts/%s（docs/mmd-oracle-refresh.md §1），"
        "或在配置里用 collector_path 显式指定你在跑的那份。" % COLLECTOR_FILENAME)


def _physics_reset_from_config(config):
    """**是否做过物理重置**：返回布尔，**永远不是 null**（票 01 / ADR-0009）。

    语义（docs/mmd-oracle-refresh.md §3.3）：帧 0 的物理状态是**历史量** —— 不先 reset 再播到
    StartFrame 就导，帧 0 带着上一段的状态（实测：pendulum-free 帧 0 已带 -1721 单位/s）。
    所以这条必须能回答"帧 0 能不能当初始条件"：没做过就是 `false`，**不许用 null 冒充**。
    """
    if "physics_reset" not in config:
        if not _STATE.get("no_physics_reset_reported"):
            _STATE["no_physics_reset_reported"] = True
            _warn("配置里没有 physics_reset：按 false 记（= 本次没做过「reset 物理 -> 播到 StartFrame -> 导」）。"
                  "那批数据的帧 0 **不能**当初始条件（ADR-0009）；做过就写 \"physics_reset\": true。")
        return False
    raw = config.get("physics_reset")
    if raw is True:
        return True
    if raw is not False and not _STATE.get("bad_physics_reset_reported"):
        _STATE["bad_physics_reset_reported"] = True
        _warn("配置里的 physics_reset=%r 不是布尔：按 false 记（**不写 null**）。" % (raw,))
    return False


def _detect_mmd_executables(base_path):
    found = []
    try:
        for name in sorted(os.listdir(base_path)):
            if name.lower().endswith(".exe") and "mikudance" in name.lower():
                found.append({"file": name,
                              "sha256": _sha256_file(os.path.join(base_path, name))})
    except OSError:
        pass
    return found


def _to_dump_bones_layout(flat, layout):
    """MMDBridge 的 D3DMATRIX（行向量，平移在 12/13/14）-> 我们的布局（平移在 3/7/11）。

    转置：out[i*4+j] = flat[j*4+i]。
    """
    if layout == "d3dmatrix":
        return [float(value) for value in flat]
    return [float(flat[column * 4 + row]) for row in range(4) for column in range(4)]


def _selected_objects(config):
    total = int(get_object_size())
    selection = config.get("objects", [0])
    if isinstance(selection, str) and selection == "all":
        return list(range(total))
    indices = []
    for item in selection:
        try:
            index = int(item)
        except (TypeError, ValueError):
            continue
        if 0 <= index < total and index not in indices:
            indices.append(index)
    return indices


def _selected_bones(at, config):
    count = int(get_bone_size(at))
    selection = config.get("bones", "all")
    if isinstance(selection, str) and selection == "all":
        return list(range(count))
    indices = []
    for item in selection:
        if isinstance(item, bool):
            continue
        if isinstance(item, int):
            if 0 <= item < count and item not in indices:
                indices.append(item)
        else:
            wanted = str(item)
            for bone in range(count):
                if bone not in indices and str(get_bone_name(at, bone)) == wanted:
                    indices.append(bone)
    return indices


def _vertices_path(output_dir):
    return os.path.join(output_dir, "oracle.vertices.jsonl")


def _vertex_selection(config):
    """解析 config["vertices"] -> (mode, indices)；mode ∈ {"none","all","indices","invalid"}。

    "none"（缺省）/ "off" / ""   -> 不采（**默认行为，逐字节不变**）
    "all"                        -> 每个选中缓冲的全部顶点
    [i, j, ...]                  -> 只采这些顶点下标
    其它                          -> "invalid"（调用方 WARN 后按 none 处理，不静默）
    """
    raw = config.get("vertices", "none")
    if raw is None:
        return "none", []
    if isinstance(raw, str):
        value = raw.strip().lower()
        if value in ("", "none", "off", "false"):
            return "none", []
        if value == "all":
            return "all", []
        return "invalid", []
    if isinstance(raw, list):
        indices = []
        for item in raw:
            if isinstance(item, bool):
                continue
            try:
                index = int(item)
            except (TypeError, ValueError):
                continue
            if index >= 0 and index not in indices:
                indices.append(index)
        return "indices", indices
    return "invalid", []


def _selected_vertex_buffers(config):
    """config["vertex_buffers"] -> 顶点缓冲序号列表（"all" = range(get_vertex_buffer_size())）。

    buf 是 d3d9.cpp:840-843 的 finish_buffer_list 下标（本帧 finish 的顶点缓冲），
    **不是** get_object_* 的模型实例序号（bridge_parameter.cpp:5-20）。
    """
    total = int(get_vertex_buffer_size())
    selection = config.get("vertex_buffers", "all")
    if isinstance(selection, str):
        return list(range(total)) if selection.strip().lower() == "all" else []
    indices = []
    for item in selection:
        if isinstance(item, bool):
            continue
        try:
            index = int(item)
        except (TypeError, ValueError):
            continue
        if 0 <= index < total and index not in indices:
            indices.append(index)
    return indices


def _vertex_info():
    """写进 provenance 的顶点块；**顶点模式关闭时返回 None**（保证默认 provenance 一个字段都不多）。"""
    mode = _STATE.get("vertex_mode", "none")
    if mode not in ("all", "indices"):
        return None
    return {
        "mode": mode,
        "buffers": _STATE.get("vertex_buffers", []),
        "buffers_note": ("buf 是 MMDBridge get_vertex_buffer_size() 的下标"
                         "（本帧 finish 的顶点缓冲，d3d9.cpp:840-843），不是模型实例序号"),
        "indices": (None if mode == "all" else _STATE.get("vertex_indices", [])),
        "file": "oracle.vertices.jsonl",
        "point": "p 是**变形之后**的世界坐标（get_vertex -> VectorFloat 3 个 float，d3d9.cpp:850-861）",
        "samples": _STATE.get("vertex_samples", 0),
    }


def _vertex_stream_info():
    """写进 provenance 的**顶点流相位/首帧**事实（机器可读）；顶点模式关闭时返回 None。

    这两条都是**采集侧对观测的记账**，不是配置项（实测见 .scratch/cli-bake-pipeline/issues/27-collect-semantics.md）：
      * lags_bone_stream_by_frames = 1：V(f) = skin(A(f-1))；
      * first_sample_is_garbage = true：本次窗口的第一个采样疑似导出前缓冲区残留，分析侧丢弃。
    """
    mode = _STATE.get("vertex_mode", "none")
    if mode not in ("all", "indices"):
        return None
    first_frame = _STATE.get("start_frame")
    return {
        "lags_bone_stream_by_frames": VERTEX_STREAM_LAG_FRAMES,
        "first_sample_is_garbage": VERTEX_STREAM_FIRST_SAMPLE_IS_GARBAGE,
        "first_sample_frame": first_frame,
        "note": ("顶点流比骨骼流**晚 %d 帧**：三份带顶点的真值满足 V(f) = skin(A(f-1))"
                 "（残差 8.14e-08 / 7.19e-08 / 1.35e-07），按同帧读差 2.6e-02…4.95e-01"
                 "⇒ 分析侧必须**错位 %d 帧**再对账；本次窗口的第一个采样（帧 %s）疑似导出前"
                 "缓冲区残留（best-match 0.468）⇒ 分析侧丢弃，属正常。"
                 % (VERTEX_STREAM_LAG_FRAMES, VERTEX_STREAM_LAG_FRAMES, first_frame)),
    }


def _append_vertices(frame, output_dir, mode, indices, buffers):
    """顶点级采样：每行 {"frame","buffer","vertex","p":[x,y,z]}（与骨骼级同构的 JSONL 风格）。"""
    rows = []
    for buf in buffers:
        count = int(get_vertex_size(buf))
        wanted = range(count) if mode == "all" else [v for v in indices if v < count]
        for vertex in wanted:
            point = get_vertex(buf, vertex)
            rows.append(json.dumps({"frame": int(frame), "buffer": int(buf), "vertex": int(vertex),
                                    "p": [float(point[0]), float(point[1]), float(point[2])]},
                                   ensure_ascii=False, separators=(",", ":")))
    if rows:
        with open(_vertices_path(output_dir), "a", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(rows))
            handle.write("\n")
    _STATE["vertex_samples"] = _STATE.get("vertex_samples", 0) + len(rows)
    return len(rows)


def _cached_inputs(config, base_path, objects):
    """每次导出只算一次输入记账（脚本每帧整份重跑；重复哈希 1.27 MB 的模型是白扔的时间）。

    抛错时**一个字节都没写**（调用点在 _begin 之前）—— 缺输入哈希时宁可采不到。
    """
    if "input_hashes" not in _STATE:
        _STATE["input_hashes"] = _input_hashes(config, objects)
        digest, path, tried = _collector_identity(base_path, config)
        _STATE["collector_sha256"] = digest
        _STATE["collector_path"] = path
        _STATE["collector_candidates"] = tried
        _log("输入记账：model=%s；motion=%s；采集器 sha256=%s（%s）"
             % ([entry["sha256"] for _, entry in sorted(_STATE["input_hashes"]["model"].items())],
                _STATE["input_hashes"]["motion"]["sha256"], digest, path))
    return _STATE["input_hashes"]


def _provenance(config, config_path, base_path, output_dir, objects, bones_by_object,
                start_frame, end_frame, export_fps, layout, finished_at, samples, vertex_info=None):
    # ★ 票 01：输入记账是**硬要求**（model/motion 的 sha256；读不到就抛，不写 null）★
    inputs = _cached_inputs(config, base_path, objects)
    collector_sha256 = _STATE.get("collector_sha256")
    collector_path = _STATE.get("collector_path")
    payload = {
        "schema": PROVENANCE_SCHEMA,
        "manual_step": True,
        "collected": True,
        "note": ("本文件由人工在真实 MikuMikuDance 里跑 MMDBridge 采集得到；"
                 "采集步骤见 docs/mmd-oracle-refresh.md"),
        "collector": "scripts/mmd_oracle_collect.py",
        # ★ 票 01：采集器**自己算自己**（算的是它真正在跑的那份副本：collector_path），
        # 不再从配置里抄 ★。旧版 `config.get("collector_sha256")` 让「钉住采集器版本」变成空转：
        # 钉的是配置里那句手写字符串（没写就是 null），不是代码。算不出来就抛，根本不写 provenance。
        "collector_sha256": collector_sha256,
        "collector_path": collector_path,
        "collector_note": ("collector_sha256 由采集器自己算自己（在跑的那份副本，见 collector_path）；"
                           "找不到副本就报错，不从配置里抄。找过的候选：" +
                           "; ".join(_STATE.get("collector_candidates", []))),
        "config_path": config_path,
        "output_dir": output_dir,
        "sample": config.get("sample") or os.path.basename(output_dir.rstrip("/\\")),
        "operator": config.get("operator"),
        "mmdbridge_version": config.get("mmdbridge_version"),
        "mmd_version": config.get("mmd_version"),
        "mmd_executables": _detect_mmd_executables(base_path),
        "mmd_base_path": base_path,
        "export_fps": export_fps,
        "mmd_fps": MMD_FPS,
        "frames": {"start": start_frame, "end": end_frame},
        "objects": objects,
        "bones": {str(index): sorted(bones_by_object[index]) for index in sorted(bones_by_object)},
        "matrix_layout": ("dump_bones（已从 D3DMATRIX 转置：平移 3/7/11）"
                          if layout != "d3dmatrix" else "d3dmatrix（原样，平移 12/13/14）"),
        "model": inputs["model"],
        "motion": inputs["motion"],
        # ★ 是否做过物理重置（票 01）：**布尔，永远不是 null**（ADR-0009 的渲染路径）★
        "physics_reset": _physics_reset_from_config(config),
        "physics_reset_note": ("true = 采集前做过「reset 物理 -> 播到 StartFrame -> 导」"
                               "（docs/mmd-oracle-refresh.md 第 4 节第 2 步）；false = 没做过 ⇒ 帧 0 是"
                               "**历史量**，不能当初始条件（ADR-0009）。这条永远是布尔：null 的意思是"
                               "「没记」，不许拿来冒充「没做」。"),
        # ★ 开关值：**原样**抄配置，没写就 null（采集器不猜）★
        "switches": _switches_from_config(config),
        "notes": config.get("notes"),
        "written_at": finished_at,
        "samples": samples,
    }
    # ★ 顶点块只在顶点模式打开时出现 ★（默认配置下 provenance 里**一个顶点字段都没有**）
    if vertex_info is not None:
        payload["vertices"] = vertex_info
        # 顶点流的相位/首帧事实：与 `vertices` 同一道门槛（默认路径仍旧一个顶点字段都不多）
        stream = _vertex_stream_info()
        if stream is not None:
            payload["vertex_stream"] = stream
    return payload


def _write_json(path, payload):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _begin(config, output_dir, objects, start_frame, end_frame, export_fps, layout,
           vertex_mode="none", vertex_indices=None, vertex_buffers=None):
    os.makedirs(output_dir, exist_ok=True)
    _STATE["output_dir"] = output_dir
    _STATE["objects"] = objects
    _STATE["started_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="seconds").replace("+00:00", "Z")
    _STATE["start_frame"] = start_frame
    _STATE["end_frame"] = end_frame
    _STATE["export_fps"] = export_fps
    _STATE["layout"] = layout
    _STATE["config"] = config
    _STATE["config_path"] = _config_path()
    _STATE["base_path"] = str(get_base_path())
    _STATE["samples"] = 0
    _STATE["vertex_mode"] = vertex_mode
    _STATE["vertex_indices"] = list(vertex_indices or [])
    _STATE["vertex_buffers"] = list(vertex_buffers or [])
    _STATE["vertex_samples"] = 0
    if vertex_mode in ("all", "indices"):
        # 每次导出重新来过：顶点文件也先截断（顶点模式关闭时**不碰**任何文件）
        with open(_vertices_path(output_dir), "w", encoding="utf-8", newline="\n"):
            pass
    bones_by_object = {}
    for index in objects:
        bones_by_object[index] = _selected_bones(index, config)
        # 截断（每次导出重新来过）
        with open(_object_path(output_dir, index, len(objects)), "w", encoding="utf-8", newline="\n"):
            pass
    _STATE["bones_by_object"] = bones_by_object
    _write_json(os.path.join(output_dir, "provenance.json"),
                _provenance(config, _STATE["config_path"], _STATE["base_path"], output_dir, objects,
                            bones_by_object, start_frame, end_frame, export_fps, layout,
                            None, 0, _vertex_info()))
    _log("开始采集：output_dir=%s objects=%s frames=%d..%d fps=%s layout=%s"
         % (output_dir, objects, start_frame, end_frame, export_fps, layout))


def _object_path(output_dir, index, object_count):
    if object_count == 1:
        return os.path.join(output_dir, "oracle.jsonl")
    return os.path.join(output_dir, "oracle.obj%d.jsonl" % index)


def _append_frame(frame, output_dir, objects, layout):
    object_count = len(objects)
    written = 0
    for index in objects:
        bones = _STATE["bones_by_object"].get(index) or []
        if not bones:
            continue
        buffer = []
        for bone in bones:
            name = str(get_bone_name(index, bone))
            matrix = _to_dump_bones_layout(get_bone_matrix(index, bone), layout)
            buffer.append(json.dumps({"frame": int(frame), "bone": name, "idx": int(bone),
                                      "m": matrix}, ensure_ascii=False, separators=(",", ":")))
        with open(_object_path(output_dir, index, object_count), "a", encoding="utf-8",
                  newline="\n") as handle:
            handle.write("\n".join(buffer))
            handle.write("\n")
        written += len(buffer)
    _STATE["samples"] = _STATE.get("samples", 0) + written
    return written


def _finish(output_dir, object_count):
    if object_count == 1:
        # 单模型时再多写一份 oracle.jsonl（比较器的默认名字）；多模型时每份各一个文件，
        # 名字里带 obj 序号，避免骨名/序号在两个实例之间撞车。
        source = _object_path(output_dir, _STATE["objects"][0], object_count)
        target = os.path.join(output_dir, "oracle.jsonl")
        if os.path.abspath(source) != os.path.abspath(target):
            shutil.copyfile(source, target)
    config = _STATE.get("config", {})
    _write_json(os.path.join(output_dir, "provenance.json"),
                _provenance(config, _STATE.get("config_path"), _STATE.get("base_path"), output_dir,
                            _STATE["objects"], _STATE["bones_by_object"], _STATE["start_frame"],
                            _STATE["end_frame"], _STATE["export_fps"], _STATE["layout"],
                            datetime.datetime.now(datetime.timezone.utc).isoformat(
                                timespec="seconds").replace("+00:00", "Z"),
                            _STATE.get("samples", 0), _vertex_info()))
    return _STATE.get("samples", 0)


# ------------------------------------------------------------------ 每帧入口（顶层）
_CONFIG, _CONFIG_PATH = _load_config()
_BASE_PATH = str(get_base_path())
_EXPORT_FPS = float(get_export_fps())
_MMD_START = int(get_start_frame())
_MMD_END = int(get_end_frame())
_FRAME = int(get_frame_number())

# 帧率折算：MMD 内部 30fps；get_frame_number() 在导出期返回 int(time * export_fps)。
# 我们要的是 MMD 的 30fps 帧号（和 dump_bones 的 --start/--end 同一把尺子），
# 所以 ExportFPS 不是 30 时直接拒采，而不是偷偷换算（换算会让帧号与 MMD 显示对不上）。
if abs(_EXPORT_FPS - MMD_FPS) > 1e-9:
    if not _STATE.get("bad_fps_reported"):
        _STATE["bad_fps_reported"] = True
        _warn("ExportFPS=%s != 30：本采集器要求逐 MMD 帧采样，拒绝写出任何数据。"
              "请在 MMDBridge 插件设置里把 ExportFPS 改成 30。" % _EXPORT_FPS)
        _messagebox("MMDBridge ExportFPS = %s，本采集器要求 30（逐 MMD 帧）。\n"
                    "请在插件设置里改成 30 再重新渲染。" % _EXPORT_FPS)
else:
    _RATIO = _EXPORT_FPS / MMD_FPS
    _START = int(_MMD_START * _RATIO)
    _END = int((_MMD_END + 1) * _RATIO) - 1
    _OUTPUT_DIR = _CONFIG.get("output_dir") or os.path.join(_BASE_PATH, "out", "oracle")
    _LAYOUT = _CONFIG.get("matrix_layout", "dump_bones")
    _OBJECTS = _selected_objects(_CONFIG)
    # 顶点模式（可选；默认 none = 与旧行为完全一致）
    _VERTEX_MODE, _VERTEX_INDICES = _vertex_selection(_CONFIG)
    if _VERTEX_MODE == "invalid":
        if not _STATE.get("bad_vertices_reported"):
            _STATE["bad_vertices_reported"] = True
            _warn("配置里的 vertices=%r 不认识（只认 \"none\" / \"all\" / [顶点索引, ...]）："
                  "按 none 处理，不采顶点。" % (_CONFIG.get("vertices"),))
        _VERTEX_MODE = "none"
    if _VERTEX_MODE != "none" and not _HAS_VERTEX_API:
        if not _STATE.get("no_vertex_api_reported"):
            _STATE["no_vertex_api_reported"] = True
            _warn("配置要求采顶点，但这个 MMDBridge 没有 get_vertex/get_vertex_size/"
                  "get_vertex_buffer_size（d3d9.cpp:840-861 才有）：顶点模式降级为 none，骨骼采集不受影响。")
            _messagebox("这个 MMDBridge 没有顶点 API（get_vertex），顶点模式已跳过。")
        _VERTEX_MODE = "none"
    _VERTEX_BUFFERS = _selected_vertex_buffers(_CONFIG) if _VERTEX_MODE != "none" else []

    if _START <= _FRAME <= _END:
        if not _OBJECTS:
            if not _STATE.get("no_object_reported"):
                _STATE["no_object_reported"] = True
                _warn("配置里的 objects=%r 在 MMD 里没有对应的模型实例（get_object_size()=%d）"
                      % (_CONFIG.get("objects"), int(get_object_size())))
                _messagebox("采集配置里的 objects 没有对应模型；请在 MMD 里先载入自造样机。")
        else:
            if _FRAME == _START:
                # ★ 输入记账先于写盘（票 01）：model/motion 读不了、或找不到采集器自己的副本 ⇒
                # 在**这里**就抛，于是 _begin 的 makedirs/截断一个都不会发生（不产出半截数据）。
                _cached_inputs(_CONFIG, _BASE_PATH, _OBJECTS)
                _begin(_CONFIG, _OUTPUT_DIR, _OBJECTS, _START, _END, _EXPORT_FPS, _LAYOUT,
                       _VERTEX_MODE, _VERTEX_INDICES, _VERTEX_BUFFERS)
            count = _append_frame(_FRAME, _OUTPUT_DIR, _OBJECTS, _LAYOUT)
            _log("frame %d: 写 %d 个采样" % (_FRAME, count))
            if _VERTEX_MODE != "none":
                # 顶点模式：**额外**写一份顶点真值（骨骼那份逐字节不变）
                vertex_count = _append_vertices(_FRAME, _OUTPUT_DIR, _VERTEX_MODE,
                                                _VERTEX_INDICES, _VERTEX_BUFFERS)
                _log("frame %d: 写 %d 个顶点采样（buffer=%s）"
                     % (_FRAME, vertex_count, _VERTEX_BUFFERS))
            if _FRAME == _END:
                total = _finish(_OUTPUT_DIR, len(_OBJECTS))
                extra = ""
                if _VERTEX_MODE != "none":
                    extra = ("\n另外写了顶点文件 oracle.vertices.jsonl（顶点采样 %d 个）。"
                             % _STATE.get("vertex_samples", 0))
                _messagebox("oracle 采集结束。\n\n写到：%s\n共 %d 个采样（%d 帧 x %d 模型）。\n\n"
                            "请把 oracle.jsonl 与 provenance.json 记录到 assets/oracle/ 下（见 README）。%s"
                            % (_OUTPUT_DIR, total, _END - _START + 1, len(_OBJECTS), extra))
                _log("采集结束：共 %d 个采样 -> %s" % (total, _OUTPUT_DIR))
