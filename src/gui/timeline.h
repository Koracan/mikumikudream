// 票 15：时间轴的**数据路径** —— 「擦洗到第 N 帧」到底求值了什么、显示的是哪一份数据。
//
// ★ 本票的语义核心（ADR-0009 的锁定决定，别做错）★
//
//   **「擦洗到第 N 帧」不等于「孤立地求值第 N 帧」。** 任意帧的结果 == **从起始帧连续跑到该帧**的结果：
//   物理世界的状态是有历史的；起始帧内**不**推进物理（ADR-0009），之后每帧推进它的那些 substep。
//   所以：
//     * 擦洗到 N ⇒ 求值器**连续**跑 起始帧..N（不许"跳过去只算 N"）；
//     * **帧缓存只能是加速器**：它记下的必须是「连续跑到该帧」的结果；关掉缓存 ⇒ 结果**逐位相同**；
//     * 往**回**擦（N → M，M < N）也必须与「重新从起始帧连续跑到 M」逐位相同 —— 求值器/物理步进器
//       自己有回溯重建的能力（bullet_physics_stepper.cpp 的 world-rewound；eval_probe 已经在自检
//       "physics world is rewound when the frame goes backwards"）。**本文件用它，不绕开它**。
//
// 为什么把数据与控件分开（与票 14 的视口**同一个形状**）：QRhiWidget 那半在 offscreen 下拿不到 RHI，
// 时间轴的**控件**那半同理只能手工看；而"擦到哪一帧、那一帧的数据是什么"必须是**无头可验**的。
// 所以：
//   * 数据路径 = 本文件（+ gui/timeline_cli.h 的 --timeline-dump/--timeline-scrub/--timeline-play）；
//   * 控件 = gui/timeline_panel.h（mmdm_timeline 这个已经有 objectName 的控件，票 13 的占位换成真的），
//     它的游标/播放暂停逻辑与数据路径共用同一套**帧号**算术。
//
// 「帧率与时间基无关」（票面第 1 条）：MMD 的时间基就是**整数帧 + 30fps**。本文件里帧号 -> 时刻只有
// frame_time() 一处实现：它是一个**有理数** (frame, fps)，绝不做「每帧加 1/fps」的浮点累加。
// 定时器的 33ms 只是 Qt 的节拍，不参与任何语义（playback_timer_interval_ms()）。
//
// 「擦洗不写入编辑数据，不进撤销栈」：数据路径**没有任何写路径**；scene_edit_digest()
// 是「编辑数据一个字节都没被写」的**见证**（擦洗前后各算一次），撤销栈那四个数（undo_depth /
// undo_cursor / undo_record_calls / undo_dangling_deltas）在擦洗这条路上恒为 0。
#pragma once

#include "core/scene.h"
#include "eval/skeleton_evaluator.h"
#include "gui/edit_seam.h"        // 票 36：载体自检的结论（CarrierVerdict）只有一份定义（缝那边）
#include "gui/session_camera.h"   // 票 34：会话相机（视口与拾取共用的那一台）的唯一实现
#include "eval/ik_constraint_graph.h"   // ★ 票 40：约束图（会话持有；ADR-0011 的补记）★
#include "gui/undo.h"             // ★ 票 17：撤销栈（策略住在会话里；它不引用 Scene ⇒ 不是第二个写者）
#include "gui/project_file.h"     // ★ 票 20：工程文件（格式层；会话是它的**存/读入口**）★

#include <cstddef>
#include <map>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {

class PhysicsStepper;
class BulletPhysicsStepper;

namespace gui {

// 无头出口的 schema（tests/test_15_timeline.py 钉它）。
constexpr const char *kTimelineSchema = "mmdm_gui.timeline.dump/1";

// ---- 帧号 -> 时刻（时间基的**唯一**实现）----

struct FrameTime {
    long long numerator = 0;            // 时刻 = numerator / denominator（精确有理数）
    int denominator = kTimelineFPS;     // MMD 的时间基：整数帧 + 30fps（core/scene.h 的 kTimelineFPS）
};

FrameTime frame_time(FrameIndex frame);

// 时刻的十进制文本（%.17g：17 位有效数字能**逐位往返**一个 double，测试用它做精确比较）。
// time_base == kTimeBaseInteger（默认）：由上面的有理数**一次除法**算出来（没有累加 ⇒ 不会漂移）；
// time_base == kTimeBaseFloat：**测试注入**（票面的反证），按「每帧 += 1.0/fps」累加 —— 从第 6 帧起
// 就与精确值不等（实测：帧 6 的累加值 0.19999999999999998335 vs 精确 0.20000000000000001110）。
constexpr const char *kTimeBaseInteger = "integer-frame-over-integer-fps";
constexpr const char *kTimeBaseFloat = "float-fps";
std::string frame_time_seconds_text(FrameIndex frame, const std::string &time_base);

// 播放定时器的节拍（毫秒）。**只是 Qt 的节拍**：1000/30 取整 = 33ms，它不参与任何语义 ——
// 「第 N 帧的时刻」永远是 frame_time() 那个有理数（票面第 1 条：帧率与时间基无关）。
int playback_timer_interval_ms();

// ---- 一帧的显示数据指纹 ----

// 「它实际会拿去显示的那份数据」的指纹。四个子摘要各自独立、顺序固定（都按 float32 字节算 sha256）：
//   * bone_sha256   —— 每根骨 (world 4x4 + local 4x4) 共 32 个 float32（与 dump_bones 的 world 同源）；
//   * vertex_sha256 —— 蒙皮**位置**（每顶点 3 个 float32，顺序 = 资产顶点顺序）。它可以直接与既有 CLI
//                      出口 mmdm dump_bones --vertices 的顶点流对账（票 14 §13.1 的同一条纪律：仓库里
//                      只有一套蒙皮实现，SkeletonEvaluator::skin）；
//   * normal_sha256 —— 蒙皮法线（每顶点 3 个 float32）；
//   * pose_sha256   —— 姿态通道（每骨 position 3 + rotation 4 + physics_driven 1 字节）：
//                      物理写回就落在它上面，所以它是"物理真的推进了没有"的见证；
//   * fingerprint   —— 上面四份摘要**按固定顺序**串起来再算一次（"这一帧的显示数据"的一句话指纹）。
struct TimelineFrameFingerprints {
    std::string bone_sha256;    // 每骨 (world + local) 32 个 float32 —— "骨"的一句话指纹
    std::string world_sha256;   // 每骨**只**取 world（16 个 float32，顺序 = 骨下标）：与 dump_bones 的
                                // {"frame","bone","idx","m"} 流**逐位对账**（票 14 §13.1 的同一条纪律）
    std::string local_sha256;   // 每骨**只**取 local（16 个 float32，模型空间、相对父骨）
    std::string vertex_sha256;
    std::string normal_sha256;
    std::string pose_sha256;
    std::string fingerprint;
    std::size_t bone_count = 0;
    std::size_t vertex_count = 0;
};

// ---- 请求 / 结果 ----

// 一次（或一串）擦洗请求。两条路共用**同一套**帧号算术：
//   * Kind::Scrub —— 逐个 go_to(frame)（用户拖动时间轴 / 直接跳帧）；
//   * Kind::Play  —— 播放：go_to(first) 之后每次 advance()（= go_to(上一帧 + 1)），
//                     这正是控件的定时器每一滴答做的事（所以"顺序播放"与"逐帧擦洗"跑的是同一条路）。
enum class TimelineStepKind { Scrub, Play };

struct TimelineRequestStep {
    TimelineStepKind kind = TimelineStepKind::Scrub;
    FrameIndex first = 0;
    FrameIndex last = 0;    // Scrub 时 = first（单帧）；Play 时是播放的最后一帧
};

struct TimelineRequest {
    std::string model_path;
    std::string motion_path;
    int start_frame = 0;                       // 起始帧（ADR-0009；与 bake/dump_bones 的 --start 同义）
    int end_frame = -1;                        // -1 = 用动作的最后一帧（只用于 clamp 与文档）
    std::string profile = "stable";            // 物理 profile 名/路径；"none" = 纯 FK/IK（空步进器）
    int substeps = 2;
    bool frame_cache = true;                   // 帧缓存（**只是加速器**；关掉结果逐位相同）
    // ★ 票 40：**约束图**（.ikgraph 文本）的路径 —— 会话打开时读一次、与模型对账，之后它由**会话**持有
    //（ADR-0011 的补记：与 Scene 同级、不进 Scene、不进编辑请求；唯一序列化器是
    // eval/ik_constraint_graph.cpp 的 ik_constraint_graph_to_text/from_text 那一对）。
    // 空 = 这个会话没有图 ⇒ 摘要的图那一格写**点名的** graph=absent（不是空字节冒充"纳入了"），
    // 而'抓 IK 骨 = 接管一帧'这条手势在**没有图**的会话里根本不成立（会点名说清楚）。
    std::string ik_graph_path;
    std::vector<TimelineRequestStep> steps;

    // ★ 票 20：工程文件的**四条**通道（都不进交付面：ADR-0010 —— 删掉工程文件，PMX + VMD 依然完整）★
    //   * project_load_path —— 非空 = 会话从**工程文件**打开：模型引用按相对工程文件解析，而**动作本身**
    //     内嵌在文件里（所以这条路**不读源 VMD** —— GUI 从不写源 VMD，只存一个路径就会丢工作）。
    //     与 --model/--motion/--start/--end/--profile/--substeps/--camera-aspect/--ik-graph **互斥**
    //     （那些值都在文件里；两个来源必然漂）—— 互斥由命令行点名拒绝。
    //   * project_save_path —— 非空 = 跑完请求序列之后，把会话当前状态写成工程文件。
    //     ★ 保存**不是**可撤销动作：写盘前后 depth / cursor / 栈顶字节逐位不变（票 17 的欠账）。★
    //   * project_motion_out —— 非空 = 把会话那份**动作**编码成 VMD 字节写出去（唯一编码器：
    //     eval/vmd_draft.h 的 reproduce_motion，与装载自检 / 写回缝同一份实现）。
    //   * project_graph_out —— 非空 = 把会话那份**图**的文本写出去（唯一序列化器；没有图 ⇒ 点名拒绝）。
    std::string project_load_path;
    // ★ 票 09：**会话 profile 的覆盖口子**（空 = 不覆盖；只有窗口那一层的「物理预览」开关用它）★
    // 工程文件那条路把文件里的会话选项当**装载记录**（profile / substeps 都取自文件），而窗口的
    // "物理开/关"是用户**当场**改的选择 ⇒ 那一条路需要一个点名的覆盖口子，而不是"调用方自己改文件"
    // 或"另开一份装载实现"。非空时用它替掉文件里的 profile，并用 request 自己的 substeps（子步数
    // 是物理离散化的一部分，换 profile 时必须一起说清）。CLI 那条路的互斥（--project-load 与
    // --profile）一个字都没变：CLI 永远不设它。
    std::string profile_override;
    std::string project_save_path;
    std::string project_motion_out;
    std::string project_graph_out;

    // 下面三个都是**测试/反证注入**（命令行没有开关，只有环境变量；见 timeline.cpp 的注释）。
    // 默认全部关闭 —— 正常路径上一次都不触发。
    std::string cache_corrupt;                 // "off-by-one"：缓存**查询**键 = 帧号 - 1 ⇒ 命中时交回前一帧
    std::string time_base = kTimeBaseInteger;  // kTimeBaseFloat：帧号->时刻改成浮点 fps 累加
    int write_edit_frame = -1;                 // >= 0：擦洗到这一帧时往动作里**写一个键**（反证：必须被抓住）

    // ★ 票 34：会话相机**矩阵**用的 aspect（宽/高）★
    // 语义参数（CameraParameters）与 aspect 无关；矩阵才需要它（票 04 的硬边界）。这里给一个**显式**的
    // 默认值 1.6f = 1280/800 —— 与票 14 的视口默认尺寸（ViewportScene::aspect / --viewport-size 的默认）
    // 同一个数，所以「同一个模型/动作/帧」上的三条出口（--timeline-dump / --viewport-dump /
    // --gizmo-dump）默认说的是同一台相机的同一组矩阵。命令行开关：--camera-aspect <w/h>。
    float camera_aspect = 1.6f;
};

struct TimelineFrameSample {
    int request_index = 0;
    std::string kind;                          // "scrub" / "play"
    FrameIndex frame = 0;
    std::string cache;                         // "hit" / "miss" / "off"（缓存关闭）
    FrameIndex cache_key_frame = 0;            // 这次用的是哪个缓存键（注入时 != frame，正是要看得见的东西）
    FrameIndex world_frame_after = 0;          // 这一次之后求值器的物理世界停在哪一帧
    bool rewound = false;                      // 这一次真的让物理世界回溯重建了（world-rewound 警告）
    bool frame_mismatch = false;               // 同一帧第二次被算出来（回溯之后）与第一次不同 ⇒ 当场红
    bool cache_mismatch = false;               // 缓存交回的是**别的帧**的数据 ⇒ 当场红（缓存不是加速器了）
    bool wrote_edit = false;                   // 这一次真的往编辑数据里写了东西（只有注入会为真）
    bool physics_advanced = false;             // 这一次真的推进过 substep（起始帧上是 false）
    FrameIndex phys_world_frame = -1;          // 这一次**推进/重建**之前世界停在哪一帧
    TimelineFrameFingerprints frames;
    std::string edit_sha256;                   // 这一帧之后编辑数据的摘要（逐请求）
    FrameTime time;                            // 帧号 -> 时刻（有理数）
    std::string seconds_text;                  // 时刻的十进制（%.17g）

    // ★ 票 34：这一帧的**会话相机** ★（视口与拾取用的就是它）。
    // 有相机轨 ⇒ sample_camera(轨道, 这一帧)；没有 ⇒ viewport_default_camera(这一帧)。
    // 它**不是**会话里存的第二份相机：每一次请求按 (场景相机轨, 帧号) 现算一份，随样本回显。
    // 它也**不进帧缓存**（缓存条目里根本没有相机字段）⇒ 票 15 的「缓存只是加速器」对它天然成立：
    // 关掉缓存逐位相同，而 $MMDM_TIMELINE_CACHE_CORRUPT=off-by-one（帧数据被换成前一帧）时，
    // 相机**仍然**是被请求那一帧的（tests/test_34_session_camera.py 钉着这条）。
    SessionCamera camera;
    std::string camera_matrix_sha256;          // 这台相机在 request.camera_aspect 下的 view+projection 指纹
};

// ★ 票 20：工程文件那一半的**账**（每一格都是实测值，不是缓存）★
//
// 为什么把它们都摆出来（而不是"测试自己拼"）：判据要的是**可比的数**，
//   * record_end / live_end —— ★ 两值并存 ★：前者是文件里的**装载记录**，后者是**从键重算**的活值；
//   * stack_*_before / *_after —— "保存**不是**可撤销动作"的直接判据（存盘那一刻夹住量一遍）；
//   * preserved_unknown_members —— 这份文档里被**原样保留**的未知成员条数（0 = 没有未知字段）；
//   * bone_keys / raw_* —— 动作那一半的**读出量**（Python 独立解析 VMD 之后拿它逐条对账）。
struct ProjectEvidence {
    bool loaded = false;
    bool saved = false;
    std::string load_path, save_path;
    std::string load_format;                    // 读进来的 format（"mmdm.project/1"）
    std::string model_reference, motion_reference;   // 相对工程文件的引用（诊断）
    int record_end = 0;                          // 文件里的**装载记录**
    int live_end = 0;                            // 从键**重算**出来的活值（两者刻意分开）
    std::size_t document_bytes = 0;
    std::string document_sha256;
    // ---- 存盘**前后**的栈四段（save 不是可撤销动作）----
    std::size_t stack_depth_before = 0, stack_depth_after = 0;
    std::size_t stack_cursor_before = 0, stack_cursor_after = 0;
    std::size_t stack_top_bytes_before = 0, stack_top_bytes_after = 0;
    std::string stack_top_sha256_before, stack_top_sha256_after;   // 空 = 没有栈顶
    std::size_t preserved_unknown_members = 0;   // 未知字段**原样保留**了几条
    // ---- 图那一半（不透明 blob）----
    std::size_t graph_bytes = 0;
    std::string graph_sha256;
    std::string graph_carrier;                   // "text" / "hex" / "absent" / "none"
    std::string graph_source;                    // 这份图从哪来（诊断）
    // ---- 动作那一半的读出量（Python 独立解析对账用）----
    std::size_t bone_keys = 0, morph_keys = 0, ik_keys = 0, camera_keys = 0;
    std::size_t raw_name_fields = 0, raw_interpolations = 0;
    // ---- 写出去的产物（--project-write-motion / --project-write-graph）----
    std::string motion_out_path, graph_out_path;
    std::size_t motion_out_bytes = 0;
    std::string motion_out_sha256, graph_out_sha256;
    std::string write_error;                     // 写产物失败时的点名（非空 ⇒ run 红）
    std::string error;                           // 存/读失败时的点名（非空 ⇒ run 红）
};

struct TimelineRun {
    bool ok = false;
    std::string error;                         // 非空 = 跑不起来（点名）
    std::string model_path, motion_path;
    std::string model_name;
    int start_frame = 0;
    int end_frame = 0;
    int fps = kTimelineFPS;
    bool frame_cache = true;
    std::string profile;
    std::string profile_origin;
    int substeps = 0;
    double step_seconds = 0.0;
    bool physics_advanced = false;             // 有没有真的物理步进器
    std::string cache_corrupt;                 // 注入状态（如实回显："none" = 没注入）
    std::string time_base;
    std::string write_edit;                    // 注入状态（如实回显："none" = 没注入）
    // ★ 票 34：会话相机的来源与规模（如实回显）★
    // camera_track_source = **轨道**从哪读来的（"motion(<路径>)"；空 = 这份动作里一个相机键都没有）；
    // 每个请求的**生效**来源在 TimelineFrameSample::camera.source（"motion(...)"/"vmd-key-defaults"）。
    std::string camera_track_source;
    std::size_t camera_keyframes = 0;
    float camera_aspect = 1.6f;
    long long evaluations = 0;                 // 真的调了多少次 evaluate()（缓存加速的**可数**证据）
    long long cache_hits = 0;
    long long cache_misses = 0;
    long long rewinds = 0;                     // 回溯重建发生了几次
    std::size_t cache_size = 0;
    std::string edit_before_sha256;
    std::string edit_after_sha256;
    bool edit_unchanged = false;
    long long edit_records_before = 0;
    long long edit_records_after = 0;
    // ★ 票 17 提交 1：编辑摘要里**图那一格**的取值 —— `graph=absent`（今天）或 `graph=<sha256>` ★
    // 为什么它是**文本**而不是"空串 = 没有图"：空串会把"这一格没被纳入"读成"纳入了、只是空的"。
    // 票 40 落地时把真 blob 的 sha256 填进同一格，**签名与调用点都不用再改**。
    std::string edit_graph;
    // ★ 票 40：图那一半的**账**（现读；会话没有图时这四格分别是 0/0/0/空串）★
    //   * constraints / taken_over = 跑完之后的图规模（会话持有的那一份，不是第二份副本）；
    //   * text_bytes / text_sha256 = **唯一序列化器**写出来的那份文本的长度与摘要 —— 它是
    //     "图真的变了没有"的通货（判据比它；宿主保存的产物就是这份文本）。
    std::size_t ik_graph_constraints = 0;
    std::size_t ik_graph_taken_over = 0;
    std::size_t ik_graph_text_bytes = 0;
    std::string ik_graph_text_sha256;
    // ★ 票 17：撤销栈的只读出口（跑完之后现读）★ —— 擦洗这条路上它们**必须**是 0/0/0：
    // "擦洗不进撤销栈"（票面第 5 条）的**直接**判据就是这四个数（票 15 只能给间接证据：摘要不变）。
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    long long undo_record_calls = 0;
    long long undo_dangling_deltas = 0;
    // ★ 票 20：栈顶的**字节**（跑完之后现读）★ —— "save 前后栈顶字节不变"与"load ⇒ 空栈"的通货。
    // 空 = **没有栈顶**（depth/cursor 为 0），不是"栈顶是空串"（那两种情形在外面读起来必须不同）。
    std::size_t undo_top_bytes = 0;
    std::string undo_top_sha256;
    // ★ 票 36（i）：装载时那次**载体自检**的结论（与会话里 carrier() 是同一份）★
    // 它回答的是"这份动作能不能逐字节复现"；装载时算一次，写回路径照念（不可复现 ⇒ 响亮地点名，
    // 但**不拒绝保存** —— 点名那句 = gui/edit_seam.h 的 carrier_not_reproducible_text()）。
    CarrierVerdict carrier;
    // ★ 票 36（ii）：跑完之后会话的**活**末帧（Scene::timeline.end）★
    // end_frame 仍然是**装载记录**（"装载时读到多少"）。编辑之后两者会不同：
    // 播放/擦洗/越界判据跟的是活范围（live_end_frame / scene().timeline.end），end_frame 只作诊断。
    int live_end_frame = 0;
    // ★ 票 20：派生量的**活**值那一半 —— Motion::max_frame（**从键重算**出来的，不是文件里的记录）★
    // 与 live_end_frame 一起把"两值并存"说全：end_frame 是装载记录，这两个是重算出来的活值。
    int live_max_frame = 0;
    // ★ 票 20：工程文件那一半的账（装载/存盘/产物 + 存盘**前后**的栈四段）★
    ProjectEvidence project;
    std::vector<TimelineFrameSample> samples;  // 每个请求一条（播放会展开成逐帧）
    // 每一帧**最后一次**看到的那份指纹（键 = 帧号）：三条路径比较的就是它。
    std::map<int, TimelineFrameFingerprints> frames;
    std::vector<std::string> log;              // "[INFO] / [WARN]" 行（调用方原样打出来）
};

// 编辑数据的**只读**字节摘要 —— **Scene 那一半**（票 15 的实现；票 17 提交 1 补上场景相机轨那一格）。
// 覆盖面是**编辑路径可能写到的东西**：模型的源字节（source_bytes，就是盘上那份文件的内容）、静置骨架
// （Bone 的全部字段，含 origin/付与/IK）、顶点与索引、刚体/关节、动作（全部关键帧的数字与原字节）、
// 实例变换，★ 以及**场景级相机轨** `Scene::camera_keyframes` ★。**不**覆盖：姿态通道与物理世界状态
// （那是**运行期**状态，物理每帧都在写它，它不是编辑数据）；材质/纹理/显示枠/追加 UV（本仓没有任何写
// 路径碰它们 —— 这是登记的范围，不是"完全证明"）。
//
// ★ 票 17 提交 1（tech lead 裁决）★：`Scene::camera_keyframes` 这一格是**票 16 §16.6 点名的缺口**
// （"动它会让票 15 记录里的摘要数值全部过期"）—— 本票正是那个"第一个加相机编辑的人"，于是把它补上，
// 并把票 15 记录的那一行字面值**重记一次**（新旧两值 + 由本票取代，见 .scratch/.../17-undo-stack.md）。
//
// ★ 这一份**只是 Scene 那一半** ★：会话编辑状态的**唯一一句话**是 TimelineSession::edit_digest()
// （它同时读 Scene 与会话持有的图）。src/gui/** 里的调用点一律用**会话那一个**。
std::string scene_edit_digest(const Scene &scene);

// 票 33：一次"编辑之后重算"的前后账（每一格都是**实测值**，不是缓存）。
struct MotionRange {
    FrameIndex max_frame_before = 0;      // Motion::max_frame（模型动作的末帧字段）
    FrameIndex max_frame_after = 0;
    FrameIndex timeline_end_before = 0;   // Scene::timeline.end（会话的时间轴末帧）
    FrameIndex timeline_end_after = 0;
    bool changed = false;                 // 真的重算出了不同的值
    std::string stale_before;             // 重算**之前**独立判据说的话（空 = 本来就一致）
    std::string stale_after;              // 重算**之后**（非空 = 本函数没做对 ⇒ 调用方判红）
    std::size_t cache_entries_dropped = 0;   // 失效掉的帧缓存条数
};

// ★ 票 17：一步撤销/重做的**账**（每一格都是实测值，不是缓存）★
//
// 「撤销 = 一次编辑」的字面意思在这里：它走**同一条** refresh_after_edit()（含 world_frame_=-1），
// 于是 ADR-0009 的「任意帧 == 从起始帧连续跑到该帧」在撤销之后仍然成立（物理档重建，不还原旧物理史）。
struct UndoOutcome {
    bool attempted = false;
    bool ok = false;
    std::string problem;                  // 非空 = 这一步没做成（点名：为什么、栈现在什么样）
    std::string label;                    // 被撤销/重做的那一条手势是什么
    std::size_t deltas = 0;               // 这条事务里有几条 delta（今天恰好 1 条；票 40 会是 2 条）
    std::size_t depth_before = 0, depth_after = 0;
    std::size_t cursor_before = 0, cursor_after = 0;
    std::string top_before, top_after;    // 栈顶的**序列化字节**（判据 6 的通货；空 = 没有可撤销的条目）
    std::string digest_before, digest_after;   // 会话级 edit_digest()（撤销的判据锚在它上面）
    // 第一条 delta 的点名（可见性证据用它 —— 撤销之后要"同一帧重跑求值"）
    std::size_t model = 0;
    std::string bone;
    int frame = 0;
    MotionRange range;                    // 那**一次** refresh_after_edit() 的账
    // ★ 票 40：**图那一半**的账（这一条事务里若有一条图 delta，这两格就是它的结论）★
    //   "两处都回退"这句话的通货：键那一半看 product_bytes/product_sha256（恢复之后编出来的字节），
    //   图那一半看这两个 sha256（**唯一序列化器**写出来的那份文本的摘要）。
    bool graph_restored = false;          // 这一条里有图 delta，而且它经算子成功恢复了
    std::string graph_sha256_before, graph_sha256_after;   // 图文本的 sha256（空 = 会话没有图）
    std::string graph_problem;            // 图那一半被算子拒绝时的点名（非空 ⇒ 这一步没做成）
    std::size_t product_bytes = 0;        // 最后一次恢复编码出来的产品字节（判据 1/3 比它）
    std::string product_sha256;
    std::string restore_problem;          // 缝（恢复入口）那一条的 problem（算子拒绝时非空）
    std::string log;                      // 缝的日志（交接点的字据）
};


// ★ 票 40：一条撤销/重做条目的"看哪一处"（可见性证据的锚）。
// 一次抓取 = 一片事务里**两条** delta（键 + 图）：键那一条给出 (骨, 帧)；只有图那一条时（例如这一抓
// 落在 IK 骨上、而键的值正好没变）用图那一条的 (链, 帧) —— 链就是那根 IK 骨的名字。
// 一处定义：会话的 redo_or_undo() 与 gizmo 会话的可见性证据都读它（不许各扫一遍然后漂）。
struct UndoSubject {
    bool present = false;
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
};
UndoSubject undo_subject(const UndoEntry &entry);

// ---- 会话：一个场景 + 一个求值器 + 一个可关掉的帧缓存 ----

class TimelineSession {
public:
    TimelineSession();
    ~TimelineSession();

    // 装载 + 建物理步进器 + 求值器。error 非空 = 起不来（点名）。一个会话一次装载。
    bool open(const TimelineRequest &request, std::string *error);
    const TimelineRun &meta() const { return meta_; }

    // ★ 票 17 提交 1：会话编辑状态的**唯一一句话**（tech lead 裁决的签名）★
    //
    //   * 它是**会话成员**（不是自由函数）：读的是**这个会话**的 (Scene, 图) 两半；
    //   * `Scene` 那一半 = scene_edit_digest(scene_)（**唯一**实现，含 Scene::camera_keyframes）；
    //   * 图那一半 = edit_graph_slot()，即 `graph=<sha256>` 或 `graph=absent` —— **点名的**一栏，
    //     **不许**用空字节冒充"没有这一格"（票 40 落地前会话里还没有图 ⇒ 今天恒为 graph=absent）；
    //   * **没有参数、也没有 `= nullptr` 默认参数**：那份"传 null 就静默漏掉图"的形状被这条裁决
    //     点名禁止（一个叫"场景编辑状态"的摘要不许静默漏掉编辑状态）。
    // 撤销的判据（"编辑数据逐位回到操作前"）锚在**它**上面（票 17 票面 §科技 lead 追加）。
    std::string edit_digest() const;

    // 图那一格的**文本**（"这一格被纳入了、取值是什么"的唯一一处拼写）。
    //   * 会话**没有**图  -> "graph=absent"（**点名的**取值，不是空字节）；
    //   * 会话**有**图    -> "graph=<sha256>"，摘要取的是**唯一序列化器**写出来的那份文本的 sha256。
    // ★ 票 40：那个占位（票 17 留下的 set_edit_graph_sha256()）到这一轮**被真的填上了**，
    //   而填它的方式不是"别人塞一个数进来"：图是**会话持有的对象**（ADR-0011 的补记），
    //   于是这一格**现读**它 —— 一个状态只有一个家（塞进来的那个 hex 已经删掉：它会是第二份真值）。
    std::string edit_graph_slot() const;

    // ---- ★ 票 40：会话持有的**约束图**（与 Scene 同级；ADR-0011 的补记）★ ----
    //
    // 谁持有：**会话**（不是 Scene：mmdm_core 不能依赖 mmdm_eval）；内存一份；持久化用既有的
    // .ikgraph 文本（唯一序列化器，本类不另写一份）；**不进编辑请求**（缝不带路径）。
    // 谁写：**只能通过算子**（ik_takeover 的交互入口 —— 标记与按记录恢复两条路都在那一个算子里）；
    // 本类只把它的地址借给算子（ik_graph_for_write_back()），自己一个字节都不改。
    bool has_ik_graph() const { return has_ik_graph_; }
    const IkConstraintGraph &ik_graph() const { return ik_graph_; }
    // 借给算子（可变指针；唯一的写入路径是 ik_takeover 的 invoke —— 见上）。没有图 ⇒ nullptr。
    IkConstraintGraph *ik_graph_for_write_back() { return has_ik_graph_ ? &ik_graph_ : nullptr; }
    // 会话那份图的**文本**（唯一序列化器现写；"产物"的字节形式 —— 宿主保存的就是它）。
    std::string ik_graph_text() const;
    // 那份文本的 sha256（空串 = 会话没有图 ⇒ **不是**"摘要为空"，而是"没有这一格"）。
    std::string ik_graph_sha256() const;
    // ★ 装载（唯一解析器 + 与模型对账）★：解析不动 / 挂的不是这个模型 ⇒ false + error（**点名**）。
    // 为什么对账：把 A 的图套到 B 上会静默改坏 B 的动作（ik_constraint_graph_matches_model 的理由）。
    bool set_ik_graph_text(const std::string &text, std::string *error);

    // ★★ 票 04：**视口装配**要的那一份数据必须来自求值器**真的算过**的那一帧 ★★
    //
    // 病根（本票在真窗口探针里实测到的那个假绿）：帧缓存（票 15/36）存的是**哈希**（每帧的
    // bone/vertex sha256），命中时"不碰求值器"是一条正当的加速 —— 但视口要上传的是求值器里的
    // skinned_positions / normals。于是 5 -> 8 -> 5 之后 display_frame() 是 5（装配的守卫因此放行），
    // 而求值器还停在**第 8 帧**：交出去的顶点字节属于第 8 帧（缓存关掉时才是对的）。
    // 一句话：**display_frame() 只说明"请求到了这一帧"，不说明"求值器在这一帧"。**
    //
    // 这条口子把求值器**真的**带到 frame：先走**同一条** go_to()（越界 / 命中 / 未命中都在它里面），
    // 若求值器不在这一帧（world_frame_ != frame）就**重算**（同一条 seek_world：往回擦走"从起始帧
    // 重建 + 连续跑到该帧"）。它**只**给视口装配用 —— --timeline-dump 那条路一个字都没动
    //（票 15/36 的 cache=hit / evaluations 计数照旧）。
    // 返回 false ⇒ *problem 点名（来自 go_to 的越界 / 求值失败）。
    bool ensure_evaluation_at(FrameIndex frame, std::string *problem);

    // ★ 擦洗（唯一的显示数据出口）★ 见文件头的语义核心：
    //   * 缓存命中 ⇒ 直接返回那一帧**当初连续跑到**时的结果（不碰求值器 —— 一条真的加速路径）；
    //   * 缓存未命中 ⇒ 先把物理世界弄到这一帧（往前：逐帧推进；往回：从起始帧**重建**再连续跑到它），
    //     再采样、再进缓存。两条路给出的字节**必须**相同（tests/test_15_timeline.py 的三条路径）。
    const TimelineFrameSample &go_to(FrameIndex frame);
    // 播放的一滴答：下一帧（= go_to(display_frame + 1)）。控件的定时器调的就是它。
    const TimelineFrameSample &advance();
    int display_frame() const { return display_frame_; }
    int world_frame() const { return world_frame_; }
    bool cache_enabled() const { return request_.frame_cache; }
    std::size_t cache_size() const { return cache_.size(); }
    long long evaluations() const { return evaluations_; }
    long long cache_hits() const { return cache_hits_; }
    long long cache_misses() const { return cache_misses_; }
    long long rewinds() const { return rewinds_; }
    long long edit_records_written() const { return edit_records_written_; }
    const std::string &last_error() const { return last_error_; }
    // 不变量被违反时的点名文本（帧缓存交回别的帧 / 回溯之后同一帧的字节变了）。与 last_error_ **分开**：
    // last_error_ 是"跑不下去"（越界、播放越过末帧），violation_ 是"跑下去了但结果不自洽" ——
    // 后者**不**中断请求序列（要把整串请求的证据都留下来），最后统一判红。
    const std::string &violation() const { return violation_; }
    const std::vector<std::string> &log() const { return log_; }
    const Scene &scene() const { return scene_; }
    const SkeletonEvaluator &evaluator() const { return *evaluator_; }

    // ★ 票 18：蒙皮**当前那一帧**的实例 i ★（透传到 SkeletonEvaluator::skin —— 仓库里唯一一套蒙皮；
    // 票 14 的视口装配段走的是同一个函数）。为什么本类要开这一格：视口要上传的那批字节必须来自
    // **这个会话**当前这一帧的求值结果（gui/viewport_scene.h 的 build_viewport_scene_from_session），
    // 而"编辑之后画面跟着动"要的正是这件事。
    // 它**不是**第二个"可变 Scene 出口"：skin() 写的是求值器自己的 skinned_positions/normals 缓存，
    // 不碰编辑数据、不改帧号、不改时间轴（唯一的写回点仍是 scene_for_write_back()）。
    void skin_for_render(std::size_t instance) {
        if (evaluator_ != nullptr) evaluator_->skin(scene_, instance);
    }

    // ★ 票 34：**会话相机**（视口与拾取用的那一台）★
    //
    // 有相机轨 ⇒ sample_camera(轨道, frame)；没有 ⇒ viewport_default_camera(frame) —— 两样都在
    // gui/session_camera.h 的**唯一**实现里（本函数只把「轨道 + 帧」喂给它，一行采样/默认值都不写）。
    //
    // 「轨道」= scene_.camera_keyframes（core/scene.h:585，**场景级**；装载时来自 --motion 的相机段，
    // 见 TimelineSession::open）。它**不是** ModelInstance::motion.camera_keyframes（那是模型动作那一份，
    // scene.h:419 —— 两条都看清楚：本会话的相机轨只能是场景级那一份）。
    //
    // ★ 它是**按需算**的：不缓存、不持有、返回一份值 ★ 存一份就会漂（帧号一变它就过期）。
    SessionCamera camera_at(FrameIndex frame) const;
    // 轨道的来源名（"" = 这份动作里一个相机键都没有）。要的是**生效**来源时看 SessionCamera::source。
    const std::string &camera_source() const { return camera_source_; }

    // ★★ 票 10：**编辑器相机**（"看的方式"）★★
    //
    // 它是一份**状态**（轨道中心 / 偏航 / 俯仰 / 距离 / 视野），不是第二台相机 —— 相机仍然只有
    // camera_at() 那一处按需算（gui/session_camera.h 的 view_camera_at()："谁在赢"）。
    //
    // 为什么这一格住**会话**：装配（viewport_scene.cpp）与拾取（gizmo_session.cpp）各自手里只有
    // 一个 TimelineSession —— 把状态放在这里，两处**不可能**看到两台不同的相机（各路再存一份就是
    // 票面第 1 条点名的缺陷）。它**不是**编辑数据：不进 Scene、不进 edit_digest、不进工程文件、
    // 不进撤销栈（它不是编辑数据：唯一落点 = 本类的 editor_camera()，没有第二条写路径）。
    const EditorCamera &editor_camera() const { return editor_camera_; }
    // 改它只有两条路（都在 AppSession 的命令面上，各自**恰好一行**日志）：
    //   ① 导航（orbit / pan / zoom ⇒ active=true，先从会话相机播种）；
    //   ② 「对齐会话相机」（active=false + 重新播种成会话相机此刻的值）。
    // 会话这一层只**持有**这份状态、自己一行都不改（与"编辑数据的唯一写回点"同一条纪律：
    // 状态只有一个家，改它的入口有名字、有结论、有日志）。
    void set_editor_camera(const EditorCamera &editor) { editor_camera_ = editor; }
    // 会话相机**自己**那一台（不受编辑器相机影响的那一份字据）：诊断与判据用它证明
    // "编辑器相机没有污染会话相机"（它就是 session_camera_at()，一行不多）。
    SessionCamera session_camera_only(FrameIndex frame) const {
        return session_camera_at(scene_.camera_keyframes, camera_source_, frame);
    }
    std::size_t camera_keyframes() const { return scene_.camera_keyframes.size(); }
    float camera_aspect() const { return request_.camera_aspect; }

    // ★ 票 16：**唯一的写回点** ★
    //
    // 编辑数据的写回只允许经由 gui/edit_seam.h 的 apply_edit_request()（它做的事就是"一次对算子核心的
    // 调用"）；这个可变出口是给它用的，也是 src/gui/** 里**唯一**能拿到可变 Scene 的地方。
    // 谁都不许再开第二个：任何"GUI 里直接改 Scene / Motion / BoneTrack"的代码都是缺陷 ——
    // 票 16 的反证钉着这件事（$MMDM_EDIT_BYPASS=direct-write ⇒ 对账用例必须红；源码级反证见票面）。
    // 票 15 的擦洗路径**不**碰它（擦洗不写编辑数据）。
    Scene &scene_for_write_back() { return scene_; }

    // ★ 票 17：撤销栈（**会话持有**；不进工程文件、不跨会话 —— 进程结束即丢弃）★
    //
    // 为什么它住在这里而不是 Scene 里：依赖方向（mmdm_core 不能依赖 mmdm_eval/operators），
    // 而且"策略"不是编辑数据（ADR-0012 的 Consequences：算子只报告事实、策略住在会话里）。
    // 读出口（depth/cursor/top_serialized/record_calls）是**判据 6** 要的四段 —— 直接读栈，
    // **不许**拿编辑数据摘要当代理（摘要不变的一条空记录照样能让 depth 长）。
    EditStack &undo_stack() { return undo_stack_; }
    const EditStack &undo_stack() const { return undo_stack_; }
    std::size_t undo_depth() const { return undo_stack_.depth(); }
    std::size_t undo_cursor() const { return undo_stack_.cursor(); }
    std::string undo_top_serialized() const { return undo_stack_.top_serialized(); }
    long long undo_record_calls() const { return undo_stack_.record_calls(); }
    long long undo_dangling_deltas() const { return undo_stack_.dangling_deltas(); }

    // ★ 票 17：一步撤销 / 一步重做（一次事务 = 一步）★
    //
    // 取游标那一侧的事务 ⇒ **逆序**（undo）/ 正序（redo）逐条把 delta 翻成目标状态的
    // BoneKeyRestore（约定写在 gui/undo.h 旁边与这里）⇒ 走**缝的第二个入口**
    // （apply_restore_request，也就是算子动词 motion_restore_record）⇒ **一次** refresh_after_edit()
    // ⇒ 游标 ±1。撤销**不压栈**（栈动的是游标）；失败 ⇒ 点名 + 游标**不动**。
    UndoOutcome undo();
    UndoOutcome redo();

    // ★ 票 33：编辑之后**重算派生量**（max_frame / 时间轴末帧），并让帧缓存失效 ★
    //
    // max_frame 是**派生量**（VMD 里没有这个字段：它是关键帧帧号的最大值），时间轴的末帧也是从它来的。
    // 编辑（尤其是**删掉末帧的键**）之后它会偏大 —— 票 32 的核心**故意不重算**（重算 = 改场景时间轴，
    // 是第二件事），只打一条 motion_edit.stale_max_frame 的点名 WARN。**重算是本会话的事**（票 33 的
    // 追加条目）：这个函数就是它，而且**不存第二份真值** —— 真实末帧写回 model.motion.max_frame（那本来
    // 就是它的字段）与 scene_.timeline.end，别处一律现读这两个。
    //
    // 自检用的是**独立**实现：eval/motion_edit.h 的 stale_max_frame_warning（它是"真实末帧"这条规则的
    // 另一份实现，判据是"真实末帧 >= max_frame 才算一致"）。重算之后它必须闭嘴；还在说话 ⇒ 本函数
    // 没做对，调用方判红（stale_after 非空）。
    //
    // **让帧缓存失效**是同一条命令的一半：缓存里那份是**编辑前**求值出来的数据，不清就会把旧姿态
    // 当成"编辑后的样子"（缓存只是加速器 ⇒ 清掉只影响速度，不影响任何字节）。
    MotionRange refresh_after_edit();

    // ★ 票 36（ii）：删掉"末帧上的全部骨键"★ —— 这是**一个真实动作**（用户也能这么做），
    // 走的是唯一的写回缝（gui/edit_seam.h 的 apply_edit_request），然后重算派生量（refresh_after_edit）。
    // 它存在的理由：它是"**活**范围真的比装载记录小"那个场景的构造器 —— 票 36 的 (ii) 要证明
    // "播放按活范围停"，就必须先造出这种场景（装载记录 meta().end_frame **不动**，这正是诊断价值）。
    // 测试注入 $MMDM_TIMELINE_SHRINK_LAST_FRAME=1 只是把它自动化（注入的 WARN 由本函数打）。
    MotionRange shrink_last_frame_keys(std::vector<std::string> *deleted_bones, std::string *problem);

    // 活的动作末帧 / 时间轴末帧（**现读**，不是会话里存的第二份）。
    // meta().end_frame 是**装载时**那个记录（"读到的是多少"），两者在编辑之后会不同 —— 都要能看见。
    FrameIndex motion_end() const {
        return scene_.models.empty() ? 0 : scene_.models[0].motion.max_frame;
    }
    FrameIndex timeline_end() const { return scene_.timeline.end; }

    // ★ 票 36（i）：装载时那次**载体自检**的结论（会话自己存着；写在 timeline.cpp 的 open 里）★
    //
    // 判据与 CLI 的 execute 同一份实现（eval/vmd_draft.h 的 reproduce_motion）："把刚读进来的内部动作
    // 重新编码，与源文件的原始字节逐字节比"。**结论留在会话里**是票面的要求之一：
    //   * --timeline-dump 的 JSON 里有它（carrier 那个对象）；
    //   * 写回路径（gui/edit_seam.h）拿到同一份结论 ⇒ 不可复现时**响亮地点名**（不许静默），
    //     但**不拒绝保存**（与 CLI 那条拒绝**有意**不同；点名那句 = gui/edit_seam.h 的 carrier_not_reproducible_text()）。
    const CarrierVerdict &carrier() const { return carrier_; }

    // ★ 票 20：工程文件的**存 / 读入口** ★（ADR-0006：自研 JSON、外部资产用相对路径引用）
    //
    // 读：TimelineSession::open() 的 project_load_path 那一支（同一个函数、同一个会话形状 ——
    // 不许为工程文件另写一条装载路径）。存：save_project()，它调的是**同一份**格式层
    // （gui/project_file.h 的 project_write），所以"存 -> 读 -> 再存"逐字节相同。
    //
    // ★ 三条纪律（票 17 转达的硬要求）★
    //   ① 文件里是**编辑后的动作本身**（不是只存 VMD 路径）：GUI 从不写源 VMD；
    //   ② 末帧是**派生量**：end/end_live 只是装载记录，装载之后由 true_max_key_frame() 从键重算，
    //      **不许**用文件里的数盖住活值（票 36 的两值并存口径）；
    //   ③ raw_name_field / raw_interpolation / file_record 那份字节级信息**装得下** ⇒
    //      "编辑数据逐位回到过去"跨存盘成立；装不下的（非有限浮点）**点名拒绝**，绝不静默降级。
    //
    // 为什么它在会话里而不是一个自由函数：要写出去的东西（Scene + 图 + 会话选项 + 引用）全都住在这里；
    // 而且"存盘不动栈"这条判据必须能在**同一个对象**上量（见 ProjectEvidence 的四个数）。
    bool save_project(const std::string &path, ProjectEvidence *evidence);
    // 会话是从工程文件打开的吗？
    bool from_project() const { return !project_.models.empty(); }
    // 那份工程文件的 format（空 = 不是从工程文件开的）。
    const std::string &project_format() const { return project_.format; }
    // 装载时读进来的**装载记录**（活值另算：timeline_end()）。
    int project_record_end() const { return project_record_end_; }
    // ★ 票 02：工程文件里记的**游标帧**（ProjectViewport::frame）★
    // 装载时从文件里读进来的那一格（写出去的那一份由 save_project 每次现填 display_frame_ ——
    // 见 fill_project_document）；宿主（GUI 的 open_project）据它把会话停回"上次停在哪一帧"。
    // 它只是游标，**不是**时间轴的范围（范围是 start/end，在文件里另有位置）—— 所以它不参与任何
    // 越界判据：越界由宿主点名处理。不是从工程文件装载的会话 ⇒ 这一格是空的默认值，宿主不读它。
    int project_frame() const { return project_.viewport.frame; }
    // 会话那份图的来源名（"" = 这次没有图；进工程文件供诊断）。
    const std::string &ik_graph_source() const { return ik_graph_source_; }
    // 把会话那份**动作**编码成 VMD 字节（唯一编码器：eval/vmd_draft.h 的 reproduce_motion；
    // 与装载自检、写回缝**同一份实现** —— 不是第二份）。
    bool write_motion_bytes(std::vector<std::uint8_t> *out, std::string *error);
    // 工程文件那一半的**账**（现读；存盘之后 save_project 会把 saved/document/栈那几格填上）。
    ProjectEvidence project_evidence() const;

private:
    // 票 36（ii）注入那一行的点名文本（唯一一份；log_ 与 meta_.log 都打它）。
    std::string shrink_line(FrameIndex last, int removed, int refused, const MotionRange &range);
    // 把物理世界弄到 target：往前往后两条路（往回就是 ADR-0009 的「重建 + 连续跑」）。
    // 返回 false + last_error_ = 出不来（例如 target < 起始帧）。
    bool seek_world(FrameIndex target, TimelineFrameSample *sample);
    // 取**求值器当前那一帧**的显示数据指纹（会调 SkeletonEvaluator::skin，所以不是 const）。
    TimelineFrameFingerprints fingerprint_frame();
    int cache_key(FrameIndex frame) const;            // 缓存**写入**的键（永远是帧号本身）
    int cache_lookup_key(FrameIndex frame) const;     // 缓存**查询**的键（注入 off-by-one 时 = 帧号 - 1）
    void note_warning(const std::string &code, const std::string &message);
    void write_edit_record(FrameIndex frame);   // 只有注入会调它（反证用；正常路径一次都不进）
    // ★ 票 17：undo()/redo() 的**唯一实现**（只差一个方向）—— 声明在私有面：外面只认 undo/redo，
    // 免得有人用 "redo_or_undo(false)" 拼出第三种语义（那样"一步"这件事就会有两种说法）。
    UndoOutcome redo_or_undo(bool undo_direction);

    // ★ 票 20 ★
    // 从**键**重算真实末帧（max_frame / 时间轴末帧的**唯一**来源）—— refresh_after_edit() 与
    // "装载工程文件"共用它：**一处实现**，所以"重算"这件事不可能有两套口径。
    FrameIndex true_max_key_frame() const;
    // 把会话当前状态填进工程文件文档（保留：引用、未知成员、blob 的 source）。
    // path 是工程文件自己的路径（引用相对它算）。
    void fill_project_document(const std::string &path, ProjectDocument *doc) const;

    TimelineRequest request_;
    TimelineRun meta_;
    Scene scene_;
    std::string camera_source_;      // 票 34：相机轨的来源名（"" = 没有相机轨）；见 camera_source()
    // ★ 票 10：编辑器相机（"看的方式"；active=false = 会话相机在赢）★ —— 见 editor_camera() 那一段。
    // 它是**视图**状态：一个会话一份，加载即复位，不序列化。
    EditorCamera editor_camera_;
    // ★ 票 40：会话持有的**约束图**（ADR-0011 补记：IK 接管标记的唯一家）★
    // 为什么是**会话**成员：与 Scene 同级、不放 Scene（mmdm_core 不能依赖 mmdm_eval）；
    // 成员是**对象本身**（不是它的 sha256）：摘要那一格现读它，别的写法都会变成第二份真值。
    IkConstraintGraph ik_graph_;
    bool has_ik_graph_ = false;   // false ⇒ 摘要写点名的 graph=absent，手势也不许假装接管
    // ★ 票 17：撤销栈（本会话的一份历史；**不进工程文件、不跨会话**）★
    EditStack undo_stack_;
    // ★ 票 36（i）：装载时那次载体自检的结论（源动作的原始字节 vs 内部表示重编码出来的字节）★
    // 它是**源文件**的性质，与用户后来编辑了什么无关 ⇒ 装载时算一次、留在会话里（carrier()）。
    CarrierVerdict carrier_;
    // ★ 票 20：从工程文件装载时读进来的那一份文档 —— 它保住三样东西：**引用**（相对路径，原样
    // 交还）、**未知成员**（原样保留）、图 blob 的 source（诊断）。别的字段每次存盘都从上面的
    // 会话状态**现填**（编辑之后的动作就在那里）。
    ProjectDocument project_;
    // 文件里的**装载记录**末帧（活值 = scene_.timeline.end；两者刻意分开 —— 票 36 的两口径）。
    int project_record_end_ = 0;
    // 会话那份图的**来源**（--ik-graph 的路径 / 工程文件里记的 source；诊断用，进工程文件）。
    std::string ik_graph_source_;
    std::unique_ptr<PhysicsStepper> owned_stepper_;
    BulletPhysicsStepper *bullet_ = nullptr;    // 只有 profile != none 时非空（world-rewound 的见证）
    std::unique_ptr<SkeletonEvaluator> evaluator_;
    // 帧缓存的一条：**记的是"连续跑到第 frame 帧"的那份样本**（不是"孤立求值这一帧"）。
    struct CacheEntry {
        int frame = 0;                          // 这份数据属于哪一帧（注入 off-by-one 时能看出来）
        TimelineFrameFingerprints frames;
        std::string edit_sha256;                // 它被算出来时的编辑数据摘要
    };
    std::map<int, CacheEntry> cache_;           // 键 = cache_key(frame)（注入时会错开一位）
    std::map<FrameIndex, TimelineFrameFingerprints> frames_;   // 每一帧**最后一次**看到的指纹
    std::vector<std::string> log_;
    std::map<std::string, bool> warned_;
    int display_frame_ = -1;
    int world_frame_ = -1;                      // -1 = 世界还没建起来
    long long evaluations_ = 0;
    long long cache_hits_ = 0;
    long long cache_misses_ = 0;
    long long rewinds_ = 0;
    long long edit_records_written_ = 0;
    std::string last_error_;
    std::string violation_;
    bool write_edit_done_ = false;
    TimelineFrameSample scratch_;               // go_to 的返回值（引用要活着）
};

// 跑完 request.steps 里的全部请求（数据路径的唯一驱动），把结果收集成 TimelineRun。
TimelineRun run_timeline(const TimelineRequest &request);

// 无头出口：把 TimelineRun **原样**写成 JSON（schema 固定；tests/test_15_timeline.py 钉字段）。
std::string timeline_run_json(const TimelineRun &run);

// 每个请求一行（[INFO]/[OK]），调用方原样打出来（人读的日志，与 JSON 同一份数据）。
std::string timeline_run_summary(const TimelineRun &run);

} // namespace gui
} // namespace mmdm
