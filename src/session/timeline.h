#pragma once

#include "core/physics_stepper.h"    // 世界的推进结构（公共结构）；世界起点那一格住在导出策略这一侧
#include "physics/physics_profile.h"  // 交给步进器的那一份 profile（策略从它算世界输入水印）
#include "core/scene.h"
#include "eval/skeleton_evaluator.h"
#include "session/edit_seam.h"
#include "session/session_camera.h"
#include "eval/ik_constraint_graph.h"
#include "session/undo.h"
#include "session/preview_modes.h"    // 预览模式的两个名字（入口参数表与会话上那些动作的声明表引的是同一份）
#include "session/project_file.h"

#include <cstddef>
#include <cstdint>
#include <map>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {

namespace gui {

constexpr const char *kTimelineSchema = "mmdm_gui.timeline.dump/1";

// 世界从哪开始就是这两个预览名字的差别：「导出预览」从起始帧连续跑到你那一帧，所以结果与到达
// 这一帧的路径无关、逐位可复现；「实时预览」从当前状态继续，切帧（含向后）不重置它。

// 世界的起点：**这个名字与它的两个取值只住在导出预览这一侧**。公共结构（core/physics_stepper.h）
// 里没有它 —— 那里只有"世界怎么推进"，没有"哪种预览"；「从名字到这一格」的比较也只有一处。
enum class WorldStartPoint {
    StartFrame,     // 世界的状态 = 从起始帧连续跑到目标帧（回溯即重建，逐位可复现）
    CurrentState,   // 世界带着此刻的状态继续走（回溯不重置它，结果与"从起始帧跑过来"不是同一份）
};

// 预览的名字 -> 世界的起点。**唯一**一处比较这两个名字的地方：入口拿它把不认识的名字点名拒绝
//（返 false），会话把它的答案存下来，时间轴那几处都照**同一个答案**走 ——
// 谁都不再自己比较一遍名字，于是这条缝不会在两处各判一次。
bool world_start_point_for(const std::string &preview, WorldStartPoint *out);

// 那一个答案的人话（"start-frame" / "current-state"）：读数要用它，而不是让读的人去认枚举。
std::string world_start_point_text(WorldStartPoint point);

// 世界种子的**暂态**（预滚那两段）——「这一次建世界带不带暂态、带多长」只有这一处答案：
//   * 世界的起点是**起始帧**（导出预览）：profile 自己那两段 —— 那份世界的定义就是"从起始帧的姿态
//     起、跑完预滚、速度为零"，逐位可复现靠它；
//   * 世界的起点是**当前状态**（实时预览）：0/0 —— 那份世界**没有**播种暂态（刚体摆在建世界那一刻的
//     姿态上、速度为零），于是它与导出那份第一帧就不同。
// 交给物理层的只有两段长度（physics_stepper.h 的 set_seed_preroll）：物理层不知道有"模式"这回事。
struct SeedPreroll {
    int blend_steps = 0;
    int hold_steps = 0;
};

SeedPreroll seed_preroll_for(WorldStartPoint start, const PhysicsProfile &profile);

// 切换这一格（会话在看哪一份预览）之后，**世界那一侧**真的发生了什么。它是切换那条命令的读数：
// 「切完真的在导出预览」与「切回实时接着走」都从这几个数里读出来，而不是靠一句承诺。
//
// 切换本身**不判**"要不要重建"：切到导出时这个函数只把"旧世界不算数了"这件事说出来，然后走
// seek_world 那条既有的重放路 —— 重建由**导出策略**自己判出来并显式请求（同一条缝的同一个判定，
// 不是第二处）。
struct PreviewSwitchReadings {
    bool ok = false;
    std::string problem;                    // 非空 = 没切成（点名）；调用方不该把这一格落下去
    std::string from, to;                   // 世界的起点那两份答案（start-frame / current-state）
    FrameIndex frame = 0;                   // 切换时会话站在哪一帧（世界被带到的那一帧）
    bool has_world = false;                 // 这一会话到底有没有一个物理世界（profile none ⇒ 没有）
    bool world_existed_before = false;      // 切换之前世界已经站到某一帧上了
    bool rebuilt = false;                   // 旧世界真的被丢掉了（一条显式重建请求真的执行过）
    long long rebuild_requests = 0;         // 这一次切换经由策略发出的重建请求数（导出那一支 = 1）
    std::string rebuild_reason = "none";    // 那一条真的采取的理由（三条判定之一；实时那一支 = none）
    bool replayed = false;                  // 世界从起始帧连续跑到了你站的这一帧
    FrameIndex replay_from = -1;
    FrameIndex replay_to = -1;
    int world_frame_before = -1, world_frame_after = -1;   // 世界帧号那一格（步进器交出来的读数）
    long long steps_before = 0, steps_after = 0;           // 这个世界一共走了多少物理步（预滚也算）
    long long evaluations_before = 0, evaluations_after = 0;
    long long rewinds_before = 0, rewinds_after = 0;
    // 一句人话（读数都在里面，判据按名字取值）：切换那条命令的结论读它。
    std::string text;
};

// 重置物理那一侧的读数：**在当前帧重新播种**（丢弃历史）、接着往下走。它**不是**一次编辑：动作一个
// 字节都不动、帧号不动、不进撤销栈。
struct PhysicsResetReadings {
    bool ok = false;
    std::string problem;                    // 非空 = 没有重置（点名）
    FrameIndex frame = 0;                   // 在哪一帧重新播种（= 世界站在的那一帧）
    bool requests = false;                  // 那条**显式重建请求**真的发出去了（PhysicsStepper::request_rebuild）
    long long rebuild_requests = 0;         // 发出的请求数（恰好一条：重置不是第二次判定）
    long long requests_total = 0;           // 这一会话上"显式请求重建"一共发过几笔（含策略发的；诊断用）
    int world_frame_before = -1, world_frame_after = -1;
    long long steps_before = 0, steps_after = 0;
    long long evaluations_before = 0, evaluations_after = 0;
    std::string text;                       // 一句人话（读数都在里面）
};

// 世界重建的理由（导出路线那三条判定各有一个名字）。它由策略说出来、写进读数，于是"为什么重建了
// 一次"读得到，不必从散文里猜。
enum class WorldRebuildReason {
    None,             // 不重建
    FrameRewound,     // 帧号倒回去了：这个世界要从起始帧重新连续跑到目标帧
    InputsChanged,    // 世界输入水印换了：要的世界输入不是当初建库的那一份
    SameFrameRerun,   // 同一帧号再来一次，而世界已经走过：带着历史重跑不可能逐位相同
};

std::string world_rebuild_reason_text(WorldRebuildReason reason);

// 导出预览那条策略：「什么时候重建世界」由它判，判完**显式请求**步进器重建 —— physics_stepper.h
// 里没有这三条判定，谁都不许把它们搬回去。它不看模式的名字，只看两样东西：会话持有的"世界的
// 起点"那一格，与步进器交出来的读数（core/physics_stepper.h 的 PhysicsWorldReadings）。
//
// 三条判定一个都不许弱化（弱化任何一条都会留下一个静默的洞）：
//   * 帧号倒回去了 —— 世界从起始帧重新连续跑，逐位相同的重放靠它。**只在世界的起点是起始帧时
//     成立**：世界从当前状态继续时，往回擦是世界自己接着走（它的状态与"从起始帧重放到该帧"本来
//     就不是同一份），把它当回溯就是每次往回擦都白扔一次世界状态 —— 而那正是那条路要留住的东西；
//   * 世界输入水印换了 —— 同一帧号换 profile / N / 重力 / 实例摆位。漏掉它，世界会带着上一份
//     输入的动量继续跑，而读的人看不出自己拿到的不是他要的那个世界；
//   * 同一帧号再来一次、而世界已经走过 —— 世界带着历史，重跑不可能逐位相同。
// 反过来：同一帧号、同一水印、世界一步都没走 ⇒ **不**重建："再要一次同一帧"本身不是回溯。
class ExportWorldPolicy {
public:
    explicit ExportWorldPolicy(WorldStartPoint start);

    WorldStartPoint start() const { return start_; }
    bool starts_over() const { return start_ == WorldStartPoint::StartFrame; }

    // 这一次要不要重建。wanted_inputs_digest = 调用方自己算出来的"这一次要的那一份世界输入"。
    WorldRebuildReason rebuild_reason(const PhysicsStepper &stepper, FrameIndex target,
                                     std::uint64_t wanted_inputs_digest) const;

    // 判完就请求：需要的话把这个世界丢掉重建，并返回真正采取的理由（没有重建 = WorldRebuildReason::None）。
    WorldRebuildReason apply(PhysicsStepper &stepper, Scene &scene, FrameIndex target,
                             std::uint64_t wanted_inputs_digest);

private:
    WorldStartPoint start_;
    // 反证开关点名的、要失效的那一条判定（None = 三条全有效）。它只由判据设，见 timeline_world.cpp。
    WorldRebuildReason weakened_ = WorldRebuildReason::None;
};


struct FrameTime {
    long long numerator = 0;            // 时刻 = numerator / denominator（精确有理数）
    int denominator = kTimelineFPS;     // MMD 的时间基：整数帧 + 30fps（core/scene.h 的 kTimelineFPS）
};

FrameTime frame_time(FrameIndex frame);

constexpr const char *kTimeBaseInteger = "integer-frame-over-integer-fps";
constexpr const char *kTimeBaseFloat = "float-fps";
double frame_time_seconds_value(FrameIndex frame, const std::string &time_base);
//   读数的十进制文本（逐位往返）与只给界面看的十进制文本（一位小数）是两件事：**一处算值、两处格式化**。
std::string reading_text(double value);
std::string display_text(double value);
std::string frame_time_seconds_text(FrameIndex frame, const std::string &time_base);

//   名义节拍周期：30fps 的一拍 = 1e9/30 纳秒（整数除法只在纳秒上丢 1/3 纳秒）。它是钟与读数的
//   **同一个**定义：交给 QTimer 的那个整毫秒间隔是从这张日程上算出来的剩余时间，不是这一格。
constexpr std::int64_t kBeatPeriodNs = 1000000000LL / kTimelineFPS;
constexpr std::int64_t kBeatNsPerMs = 1000000LL;

//   拍号 -> 到点时刻：due(k) = 锚 + k x 名义节拍周期（整数纳秒）。第 k 拍**该在**这一刻。
//   钟与读数走的是这**一个**函数：不逐拍累加（每一拍的取整误差会攒成系统项），也不把
//   "到现在还差多少"写回日程（那会把抖动攒成系统项）。
std::int64_t beat_due_ns(std::int64_t anchor_ns, std::int64_t ordinal);

//   到点时刻 -> 交给定时器的整毫秒：四舍五入，下限 1ms（0ms 在 Qt 里是"能跑就跑"）。
//   把日程化成毫秒只发生在这一处。
int beat_interval_ms(std::int64_t due_ns, std::int64_t now_ns);

//   日程落后（读数，整毫秒）：迟到的那一份；还没到点（due 在将来）= 0 —— 落后是欠账，不是差距。
int beat_schedule_lag_ms(std::int64_t now_ns, std::int64_t due_ns);

//   名义节拍周期那一格的读数文本（毫秒，四位小数）：它答的是"名义周期是多少"，
//   不答"这一拍实际等了多久"。
std::string nominal_beat_period_ms_text();


// 「它实际会拿去显示的那份数据」的摘要。四个子摘要各自独立、顺序固定（都按 float32 字节算 sha256）：
struct TimelineFrameDigests {
    std::string bone_sha256;    // 每骨 (world + local) 32 个 float32 —— "骨"的一句话摘要
    std::string world_sha256;   // 每骨**只**取 world（16 个 float32，顺序 = 骨下标）：与 dump_bones 的
    std::string local_sha256;   // 每骨**只**取 local（16 个 float32，模型空间、相对父骨）
    std::string vertex_sha256;
    std::string normal_sha256;
    std::string pose_sha256;
    std::string digest;
    std::size_t bone_count = 0;
    std::size_t vertex_count = 0;
    // 「这一帧真的推进过 substep 没有」也是这一帧的事实：只读的状态查询照抄它，而不是自己再请求一遍
    // （请求那条路命中缓存时会把这一格留在默认的 false 上）。
    bool physics_advanced = false;
};

// 只读的一帧状态：会话**已经算出来**的那一份。状态查询（关于框 / 帮助 / 窗口探针打印）只读它 ——
// 这条路上没有求解、没有重建、也没有帧号移动。
struct TimelineFrameState {
    bool present = false;
    FrameIndex frame = 0;
    TimelineFrameDigests frames;
};


enum class TimelineStepKind { Scrub, Play };

struct TimelineRequestStep {
    TimelineStepKind kind = TimelineStepKind::Scrub;
    FrameIndex first = 0;
    FrameIndex last = 0;    // Scrub 时 = first（单帧）；Play 时是播放的最后一帧
};

struct TimelineRequest {
    std::string model_path;
    std::string motion_path;
    int start_frame = 0;                       // 起始帧（与 bake / dump_bones 的 --start 同义）
    int end_frame = -1;                        // -1 = 用动作的最后一帧（只用于 clamp 与文档）
    std::string profile = "stable";            // 物理 profile 名/路径；"none" = 纯 FK/IK（空步进器）
    int substeps = 0;                          // <= 0 = **没点名**：N 取 profile 自己的默认（timeline.cpp）。
                                               // 不许在这里写一个常量当默认：同一个具名 profile 在所有入口
                                               // 必须给出同一个离散化，而 N 是那个离散化的一部分。
    bool frame_cache = true;                   // 帧缓存（**只是加速器**；关掉结果逐位相同）
    // 世界的起点（kPreviewExport / kPreviewRealTime）：导出预览 = 世界从起始帧连续跑到你那一帧；
    // 实时预览 = 世界从当前状态继续、切帧不重置它。
    //
    // 这是**开场声明**（入口参数 --preview 落在这格），不是会话此刻的那一格：会话此刻跑哪一份预览
    // 是会话状态的一格（AppSession 的 preview，端口 / 脚本 / 状态栏读的是它），装载时由它填进这里。
    // 没有会话那一格可问的路（数据路径、手柄）缺省导出预览；脚本入口不点名时这一格是**空的**，
    // 意思是"会话那一格自己定"（那一格与它自己的缺省预览见 session/app_session.h）。
    std::string preview = kPreviewExport;
    std::string ik_graph_path;
    std::vector<TimelineRequestStep> steps;

    std::string project_load_path;
    std::string profile_override;
    std::string project_save_path;
    std::string project_motion_out;
    std::string project_graph_out;

    std::string cache_corrupt;                 // "off-by-one"：缓存**查询**键 = 帧号 - 1 ⇒ 命中时交回前一帧
    std::string time_base = kTimeBaseInteger;  // kTimeBaseFloat：帧号->时刻改成浮点 fps 累加
    int write_edit_frame = -1;                 // >= 0：擦洗到这一帧时往动作里**写一个键**（反证：必须被抓住）

    float camera_aspect = 1.6f;
};

//   这一帧的**身份**：回答"这一帧是哪一帧"，**不**回答"这几个字节是什么"。
//   与那一批要上传的字节的身份同一个形状：几格**数出来**的东西，一个字节都不喂给 sha256。
struct TimelineFrameIdentity {
    FrameIndex frame = 0;          // 这一帧是哪一帧
    int start_frame = 0;           // 会话的起始帧
    std::string preview;           // 预览态："start-frame" / "current-state"
    long long sequence = 0;        // 会话侧序号：求值器手里那份结果变过几次（只增不减）
    long long edit_version = 0;    // 编辑版本号
    std::size_t bones = 0;         // 骨条数
    std::size_t vertices = 0;      // 顶点条数
    //   一行，**没有空白字符**（读数行按空白分列）。
    std::string text() const;
};

struct TimelineFrameSample {
    int request_index = 0;
    std::string kind;                          // "scrub" / "play"
    FrameIndex frame = 0;
    std::string cache;                         // "hit" / "miss" / "off"（缓存关闭）
    FrameIndex cache_key_frame = 0;            // 这次用的是哪个缓存键（注入时 != frame，正是要看得见的东西）
    FrameIndex world_frame_after = 0;          // 这一次之后求值器的物理世界停在哪一帧
    bool rewound = false;                      // 这一次真的让物理世界回溯重建了（world-rewound 警告）
    // 这一次**为什么**重建了世界（"none" = 没有重建）：三条重建判定各有一个名字，读数读它，
    // 不必从散文里猜。它由导出预览那条策略给出来（core 里没有这三条判定）。
    std::string world_rebuild_reason = "none";
    bool frame_mismatch = false;               // 同一帧第二次被算出来（回溯之后）与第一次不同 ⇒ 当场红
    bool cache_mismatch = false;               // 缓存交回的是**别的帧**的数据 ⇒ 当场红（缓存不是加速器了）
    bool wrote_edit = false;                   // 这一次真的往编辑数据里写了东西（只有注入会为真）
    bool physics_advanced = false;             // 这一次真的推进过 substep（每一个可见帧都是，含起始帧）
    FrameIndex phys_world_frame = -1;          // 这一次**推进/重建**之前世界停在哪一帧
    TimelineFrameDigests frames;
    //   这一格是**身份**，不是内容摘要：帧号 + 起始帧 + 预览态 + 会话序号 + 编辑版本号。
    //   它回答"这一份是不是那一份"（"变了没有"）；"这几个字节是什么"要另外点名求一份摘要。
    std::string edit_identity;
    //   上面那一格回答"哪一次装载 / 哪一个编辑版本"（帧缓存失效靠它）；这一格回答"求值器手里那份
    //   结果变过没有"（会话侧**内容**序号：算过一次值 / 常驻那一拍真的走过一步 / 世界重建过 / 编辑过），并且带上
    //   几个条数 —— 面板那一行显示的就是它（它无空格，所以能进按 \S 读的那些格子）。
    //   两格都是身份，都不是内容摘要。
    TimelineFrameIdentity identity;
    FrameTime time;                            // 帧号 -> 时刻（有理数）
    std::string seconds_text;                  // 时刻的**读数**文本（逐位往返；界面显示时另走 display_text）

    SessionCamera camera;
    //   这台相机在 request.camera_aspect 下的 view+projection 摘要：**只在有人读它时才算**（dump 那几处
    //   现算）—— 常驻那一拍不算它（那一拍里没有一个读者）。
    std::string camera_matrix_sha256;
    // 这一次请求**自己**做了几次求值（累计值，含之前那些请求）：「只重算了目标那一帧」这种结论
    // 要靠两次读数相减才读得出来，而读数只能从一次真跑里取。
    long long evaluations = 0;
};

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
    std::size_t stack_depth_before = 0, stack_depth_after = 0;
    std::size_t stack_cursor_before = 0, stack_cursor_after = 0;
    std::size_t stack_top_bytes_before = 0, stack_top_bytes_after = 0;
    std::string stack_top_sha256_before, stack_top_sha256_after;   // 空 = 没有栈顶
    std::size_t preserved_unknown_members = 0;   // 未知字段**原样保留**了几条
    std::size_t graph_bytes = 0;
    std::string graph_sha256;
    std::string graph_carrier;                   // "text" / "hex" / "absent" / "none"
    std::string graph_source;                    // 这份图从哪来（诊断）
    std::size_t bone_keys = 0, morph_keys = 0, ik_keys = 0, camera_keys = 0;
    std::size_t raw_name_fields = 0, raw_interpolations = 0;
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
    // **身份**（T05）：交给导出时必须交的是"我解析到的**那一份**"，不是它的名字 —— 名字会重新解析，
    // 而同名的另一份文件就漂到别处去了。来自文件 = 那条路径；来自内置默认 = 本次请求的那个拼写
    // （文档化的 stable / builtin / builtin-mmd：在同一套查找下它仍然解析到内置默认）。
    std::string profile_handover;
    // 那一份的**来源摘要**（来自文件 = 文件字节的 sha256；来自内置默认 = 规范文本的 sha256）。
    std::string profile_sha256;
    // **有效重力**（T07）：这一次世界真的用的那一个。导出要把它一起交给 bake —— 否则窗口跑 -50、
    // 导出跑 -98，又是"两条路两个世界"。
    Vec3 gravity{0.0f, -98.0f, 0.0f};
    int substeps = 0;
    double step_seconds = 0.0;
    bool physics_advanced = false;             // 有没有真的物理步进器
    std::string cache_corrupt;                 // 注入状态（如实回显："none" = 没注入）
    std::string preview;                       // 世界的起点这一格**问了什么**（原样回显那次请求的名字）
    std::string world_start;                   // 这条缝**答了什么**：start-frame / current-state
    // 这一跑发出过哪几条**具名**警告（名字，不是散文）：判"某条警告在不在"要能读名字，
    // 否则判据只能去匹配那句话的措辞 —— 那会把改一句话变成改结论。
    std::vector<std::string> warn_codes;
    std::string time_base;
    std::string write_edit;                    // 注入状态（如实回显："none" = 没注入）
    std::string camera_track_source;
    std::size_t camera_keyframes = 0;
    float camera_aspect = 1.6f;
    long long evaluations = 0;                 // 真的调了多少次 evaluate()（缓存加速的**可数**证据）
    // 这一跑的世界一共走了多少物理步（预滚也算在里面），以及**这一次建世界带的那两段**（种子的暂态）：
    // 两个数放在一起，"预滚只属于导出那一份"就是一条算术（步数 = 可见帧的 N × 帧数 + 那两段）。
    long long world_steps = 0;
    int seed_preroll_blend_steps = 0;
    int seed_preroll_hold_steps = 0;
    long long cache_hits = 0;
    long long cache_misses = 0;
    long long rewinds = 0;                     // 回溯重建发生了几次
    std::size_t cache_size = 0;
    //   这两格**由点名填**（时间轴 dump 就是那一次点名：它在这些请求的前后各求一次编辑数据摘要）。
    //   装载不再顺手算一遍：没被点名时它们是缺席（空串 = 没有值，不是"摘要为空"）。
    std::string edit_before_sha256;
    std::string edit_after_sha256;
    bool edit_unchanged = false;
    long long edit_records_before = 0;
    long long edit_records_after = 0;
    // 为什么它是**文本**而不是"空串 = 没有图"：空串会把"这一格没被纳入"读成"纳入了、只是空的"。
    std::string edit_graph;
    std::size_t ik_graph_constraints = 0;
    std::size_t ik_graph_taken_over = 0;
    std::size_t ik_graph_text_bytes = 0;
    std::string ik_graph_text_sha256;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    long long undo_record_calls = 0;
    long long undo_dangling_deltas = 0;
    std::size_t undo_top_bytes = 0;
    std::string undo_top_sha256;
    CarrierVerdict carrier;
    int live_end_frame = 0;
    int live_max_frame = 0;
    ProjectEvidence project;
    std::vector<TimelineFrameSample> samples;  // 每个请求一条（播放会展开成逐帧）
    std::map<int, TimelineFrameDigests> frames;
    std::vector<std::string> log;              // "[INFO] / [WARN]" 行（调用方原样打出来）
};

std::string scene_edit_digest(const Scene &scene);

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

struct UndoOutcome {
    bool attempted = false;
    bool ok = false;
    std::string problem;                  // 非空 = 这一步没做成（点名：为什么、栈现在什么样）
    std::string label;                    // 被撤销/重做的那一条手势是什么
    std::size_t deltas = 0;
    std::size_t depth_before = 0, depth_after = 0;
    std::size_t cursor_before = 0, cursor_after = 0;
    std::string top_before, top_after;    // 栈顶的**序列化字节**（判据 6 的通货；空 = 没有可撤销的条目）
    std::size_t model = 0;
    std::string bone;
    int frame = 0;
    MotionRange range;                    // 那**一次** refresh_after_edit() 的账
    bool graph_restored = false;          // 这一条里有图 delta，而且它经算子成功恢复了
    std::string graph_sha256_before, graph_sha256_after;   // 图文本的 sha256（空 = 会话没有图）
    std::string graph_problem;            // 图那一半被算子拒绝时的点名（非空 ⇒ 这一步没做成）
    std::string restore_problem;          // 缝（恢复入口）那一条的 problem（算子拒绝时非空）
    std::string log;                      // 缝的日志（交接点的字据）
};


struct UndoSubject {
    bool present = false;
    std::size_t model = 0;
    std::string bone;
    FrameIndex frame = 0;
};
UndoSubject undo_subject(const UndoEntry &entry);


class TimelineSession {
public:
    TimelineSession();
    ~TimelineSession();

    bool open(const TimelineRequest &request, std::string *error);
    const TimelineRun &meta() const { return meta_; }

    //   整份编辑数据的内容摘要**只有这一个入口**：摘要算子点名要这份数据时走的就是它，而且它
    //   **当场算一遍**（本仓没有"记住的那一份"那种捷径 —— 没被点名时那个值不存在，所以也就没有
    //   "拿上一次的旧值顶替"这种事）。"这一次请求里算了几遍"在相位账 edit_digest 那一格上读得出来。
    std::string edit_digest_now() const;
    //   帧缓存条目与每条请求那一格的**身份**：帧号 + 起始帧 + 预览态 + 会话序号 + 编辑版本号。
    //   身份回答"是不是同一份"，不回答"是不是同一批字节"（后者要点名求内容摘要）。
    std::string frame_identity(FrameIndex frame) const;
    //   这个会话对象的**第几次装载**（每 open 一次加一）：换过装载的会话是另一份编辑数据，
    //   身份那一格里要有它，否则两此装载会给出同一个身份。
    long long session_sequence() const { return session_sequence_; }

    // 「这份编辑数据可能变了」：每一次真的可能改到被摘要的字节的写都点这一下。
    // 只增不减 —— 多点一次只多算一遍摘要，漏点一次就是拿**旧数据**的答案冒充这一份的答案。
    // 门（scene_for_write_back / ik_graph_for_write_back）自己点**拿**的那一下；**交还**那一下由写的人点。
    // 它同时是**身份**的一格（这一批字节是哪一份编辑数据算出来的）。
    void note_edit_data_may_have_changed() {
        edit_version_++;
        content_sequence_++;
    }

    //   视口那一批字节的**身份**里属于会话的那几格（帧号与条数由装配那一侧拼进去）。
    //   身份回答"这一批是不是刚交过来的那一批"，它一个字节都不喂给 sha256：序号只增不减，
    //   求过一次值、常驻那一拍真的走过一步、重建过一次世界、编辑过一次，它就跟着变。
    //   反过来"这几个字节是什么"是**内容摘要**，只在有人点名时算（没点名时那个值不存在）。
    long long content_sequence() const { return content_sequence_; }
    long long edit_version() const { return edit_version_; }
    //   预览态那一格的人话（"start-frame" / "current-state"）：身份的一格，与读数用的是同一份拼写。
    std::string preview_text() const { return world_start_point_text(world_policy_.start()); }

    std::string edit_graph_slot() const;

    bool has_ik_graph() const { return has_ik_graph_; }
    const IkConstraintGraph &ik_graph() const { return ik_graph_; }
    // 图是编辑数据的**另一半**（摘要把它算在里面）⇒ 拿到它和拿到 Scene 一样要作废那份记住的摘要。
    IkConstraintGraph *ik_graph_for_write_back() {
        note_edit_data_may_have_changed();
        return has_ik_graph_ ? &ik_graph_ : nullptr;
    }
    std::string ik_graph_text() const;
    std::string ik_graph_sha256() const;
    // 为什么对账：把 A 的图套到 B 上会静默改坏 B 的动作（ik_constraint_graph_matches_model 的理由）。
    bool set_ik_graph_text(const std::string &text, std::string *error);

    bool ensure_evaluation_at(FrameIndex frame, std::string *problem);

    const TimelineFrameSample &go_to(FrameIndex frame);
    //   只挪游标：把会话立在某一帧上，**不建世界、不重放、不算这一帧**。这一帧的读数谁要谁点名
    //   （装配那条路 / 要画的窗口 / 属性面板那一步各走自己的路）。越界判据与 go_to 用**同一处**。
    bool move_cursor(FrameIndex frame);
    const TimelineFrameSample &advance();
    TimelineFrameState frame_state(FrameIndex frame) const;
    //   点名那条读数（要这些帧的字节的人）才打开它：打开之后，帧缓存那两条**具名检查**
    //   跑起来（缓存交回另一帧 / 同一帧第二次算出来的字节不同）；不打开就一次都不跑。
    void set_named_frame_checks(bool on) { named_frame_checks_ = on; }
    int display_frame() const { return display_frame_; }
    //   世界真的停在哪一帧（-1 = 世界还没建起来）。它与游标是**两件事**：游标可以站在一帧上，而
    //   世界还在别的帧（或还没建）—— 合成一个格子就把"还没算"答成了"就在这里"。
    int world_frame() const { return world_frame_; }
    // 「世界要不要从头再来」—— 整个会话里**只有这一处**回答它，答案在 open() 里由 world_start_point_for
    // 判过一次（那一次也是唯一一处比较预览名字的地方）。回溯那一支、编辑之后那一支与帧缓存的取舍
    // 问的都是它；物理层不再问这件事（它只交读数，重建由策略显式请求）。
    bool world_starts_over() const { return world_policy_.starts_over(); }
    // 导出预览那条策略（三条重建判定住在它里面）。会话持用"世界的起点"那一格的就是它 ——
    // 谁要重建世界都得经过它，物理层不自己判。
    const ExportWorldPolicy &world_policy() const { return world_policy_; }
    // 这一次要的那一份世界输入的水印（策略拿它和步进器建库时那一份比）。
    // 只有一处实现：步进器自己也从 physics_world_digest 算，两边必须是同一把尺子。
    std::uint64_t wanted_world_inputs_digest() const;
    // 判 + 请求：把策略套在步进器上，需要重建就重建。seed_frame 由调用方给（= 这一趟要从哪一帧
    // 连续跑），返回值是真正采取的理由（None = 没有重建）。
    WorldRebuildReason advance_world_policy(FrameIndex seed_frame);
    // **切这一格**（会话此刻在看哪一份预览）落到世界那一侧要做的两件事。它是那条动作的实现面：
    //   * 切到 StartFrame（导出）：**同步**重建 + 从起始帧连续跑到你站的这一帧（含预滚）—— 返回时
    //     "我在导出预览"就是真的（世界真的站在那一帧上，字节是从起始帧跑过来的那一份）。
    //   * 切到 CurrentState（实时）：**接着**那份世界继续走 —— 不重建、不重新播种、不动世界帧号。
    // 这里**不判**"要不要重建"：导出那一支只把"旧世界不算数了"说出来，然后走 seek_world 那条既有
    // 的重放路，重建由**导出策略**自己判出来并显式请求（同一条缝、同一个判定，不是第二处）。
    PreviewSwitchReadings switch_preview(WorldStartPoint point);
    // **重置物理**：在当前帧重新播种（丢弃历史），接着往下走。不改动作、不改帧号、不进撤销栈。
    // 它是**一条显式重建请求**流过那条缝（PhysicsStepper::request_rebuild）—— 这里不判"要不要重建"
    // （那是导出策略的事），只是有人点名要求了这一次。
    PhysicsResetReadings reset_physics();
    // 实时预览那一侧的**常驻推进**：在世界已经站在的那一帧上再走一帧的物理量（N 个子步），并把这一帧
    // 的结果重新算出来（要画的那批字节读的是它）。它**不**推播放头、**不**换世界帧号、**不**重置世界，
    // 也**不**经过上面那条策略 —— 那条路上的第三条判定（同一帧重跑而世界已经走过 ⇒ 重建）会把常驻
    // 走出来的世界当场扔掉。步长与子步数就是这一次会话的那两个数（绝不放大步长；越界的步长仍然由
    // 步进器那条既有的守卫挡下）。
    // 返回 true = 这一拍真的走了世界；世界不站在游标那一帧上 / 没有物理世界 / 世界一步都没走 ⇒ false
    //（那一拍什么都没发生，调用方不该把窗口又交一遍）。
    bool continue_the_world_one_beat();
    // 常驻循环那一问：这个世界此刻能不能接着走（有物理世界、有模型、而且它正站在**游标那一帧**上）。
    // 世界站在别的帧上时接着走的是"你没在看的那一帧"，那不是常驻，是把世界拖走。
    bool world_stands_on_the_cursor() const;
    bool cache_enabled() const { return request_.frame_cache; }
    std::size_t cache_size() const { return cache_.size(); }
    long long evaluations() const { return evaluations_; }
    // 这个世界一共走了多少物理步（预滚也算），以及**这一次建世界带的那两段**（种子的暂态）。
    // 两个数成对读出来，"预滚只属于导出那一份"就是一条算术（步数 = 可见帧的 N × 帧数 + 那两段）。
    long long world_steps() const;
    SeedPreroll seed_preroll() const { return seed_preroll_for(world_policy_.start(), world_profile_); }
    long long cache_hits() const { return cache_hits_; }
    long long cache_misses() const { return cache_misses_; }
    long long rewinds() const { return rewinds_; }
    long long edit_records_written() const { return edit_records_written_; }
    const std::string &last_error() const { return last_error_; }
    const std::string &violation() const { return violation_; }
    // 这一次会话发出过的具名警告（按名字排序：这是一份**集合**，不是一句话的记录）。
    std::vector<std::string> warn_codes() const;
    const std::vector<std::string> &log() const { return log_; }
    const Scene &scene() const { return scene_; }
    const SkeletonEvaluator &evaluator() const { return *evaluator_; }

    void skin_for_render(std::size_t instance) {
        if (evaluator_ != nullptr) evaluator_->skin(scene_, instance);
    }

    SessionCamera camera_at(FrameIndex frame) const;
    //   相机矩阵那一枚（**身份**的一格，也是与拾取对账的那一枚）：装配每一拍都要它，
    //   而它只由「相机语义参数 + aspect」决定。会话记一份上一枚：那两个都没动时交回同一份
    //   （同一批字节算第二遍只会得到同一个数）。于是常驻那一拍连这 128 个字节都不喂给 sha256。
    std::string camera_matrix_sha256(FrameIndex frame, float aspect) const;
    const std::string &camera_source() const { return camera_source_; }

    const EditorCamera &editor_camera() const { return editor_camera_; }
    void set_editor_camera(const EditorCamera &editor) { editor_camera_ = editor; }
    SessionCamera session_camera_only(FrameIndex frame) const {
        return session_camera_at(scene_.camera_keyframes, camera_source_, frame);
    }
    std::size_t camera_keyframes() const { return scene_.camera_keyframes.size(); }
    float camera_aspect() const { return request_.camera_aspect; }

    // 谁都不许再开第二个：任何"GUI 里直接改 Scene / Motion / BoneTrack"的代码都是缺陷 ——
    // 而拿到这个可变引用本身就是"这份数据可能变"⇒ 在这里记一笔，于是"能改到它的人都记过"是结构事实，
    // 不是一条要靠人记住的纪律。记账的代价最多是多算一遍摘要，漏记的代价是交回旧值还说是这一份。
    Scene &scene_for_write_back() {
        note_edit_data_may_have_changed();
        return scene_;
    }

    // **不许**拿编辑数据摘要当代理（摘要不变的一条空记录照样能让 depth 长）。
    EditStack &undo_stack() { return undo_stack_; }
    const EditStack &undo_stack() const { return undo_stack_; }
    std::size_t undo_depth() const { return undo_stack_.depth(); }
    std::size_t undo_cursor() const { return undo_stack_.cursor(); }
    std::string undo_top_serialized() const { return undo_stack_.top_serialized(); }
    long long undo_record_calls() const { return undo_stack_.record_calls(); }
    long long undo_dangling_deltas() const { return undo_stack_.dangling_deltas(); }

    UndoOutcome undo();
    UndoOutcome redo();

    MotionRange refresh_after_edit();

    MotionRange shrink_last_frame_keys(std::vector<std::string> *deleted_bones, std::string *problem);

    FrameIndex motion_end() const {
        return scene_.models.empty() ? 0 : scene_.models[0].motion.max_frame;
    }
    FrameIndex timeline_end() const { return scene_.timeline.end; }

    const CarrierVerdict &carrier() const { return carrier_; }

    bool save_project(const std::string &path, ProjectEvidence *evidence);
    bool from_project() const { return !project_.models.empty(); }
    const std::string &project_format() const { return project_.format; }
    int project_record_end() const { return project_record_end_; }
    int project_frame() const { return project_.viewport.frame; }
    const std::string &ik_graph_source() const { return ik_graph_source_; }
    bool write_motion_bytes(std::vector<std::uint8_t> *out, std::string *error);
    ProjectEvidence project_evidence() const;

private:
    std::string shrink_line(FrameIndex last, int removed, int refused, const MotionRange &range);
    bool frame_in_live_range(FrameIndex frame) const;
    std::string out_of_range_text(FrameIndex frame) const;
    bool seek_world(FrameIndex target, TimelineFrameSample *sample);
    // 帧摘要 = 蒙皮 + 那几个哈希。它**自己不带计时器**：这笔账算在哪一相上由调用方说（从前它自己记在
    // 重放那一相里，那是因为两条重放路径都紧跟重放；实时预览那一拍的摘要是**那一拍**的账 —— 那一拍没有
    // 重放，认在重放那一相里读的人会以为"又重放了一遍"）。所以调用方都在自己的 PhaseTimer 里调它，
    // 而且只套一层（同一相里嵌套两层会把"几次"数成两倍）。
    TimelineFrameDigests digest_frame();
    //   这一帧的**身份**：几格数（一个字节都不喂给 sha256）。每一次请求都算得出来，
    //   与"这一帧的字节算没算过"**无关**。
    TimelineFrameIdentity frame_identity_cells(FrameIndex frame) const;
    int cache_key(FrameIndex frame) const;            // 缓存**写入**的键（永远是帧号本身）
    int cache_lookup_key(FrameIndex frame) const;     // 缓存**查询**的键（注入 off-by-one 时 = 帧号 - 1）
    void note_warning(const std::string &code, const std::string &message);
    // 测试注入（判据的开关）：在点名的帧上换一处世界输入，看策略是否重建世界。
    void apply_world_input_injection(FrameIndex frame);
    // 把"这一次建世界带的种子暂态"交给步进器（那两段长度由 seed_preroll_for 从世界的起点算出来）。
    // 每一个**可能建世界**的入口在动手之前都先说一次：装载、策略的每一次应用、重置物理。
    void apply_seed_preroll();
    void write_edit_record(FrameIndex frame);   // 只有注入会调它（反证用；正常路径一次都不进）
    UndoOutcome redo_or_undo(bool undo_direction);

    FrameIndex true_max_key_frame() const;
    void fill_project_document(const std::string &path, ProjectDocument *doc) const;

    TimelineRequest request_;
    TimelineRun meta_;
    Scene scene_;
    std::string camera_source_;      // 相机轨的来源名（"" = 没有相机轨）
    EditorCamera editor_camera_;
    IkConstraintGraph ik_graph_;
    bool has_ik_graph_ = false;   // false ⇒ 摘要写点名的 graph=absent，手势也不许假装接管
    EditStack undo_stack_;
    CarrierVerdict carrier_;
    ProjectDocument project_;
    int project_record_end_ = 0;
    std::string ik_graph_source_;
    std::unique_ptr<PhysicsStepper> owned_stepper_;
    // 交给步进器的那一份 profile 的副本（重力与身份都定在里面）：策略算"这一次要的世界输入"
    // 的水印要从它算，而两边必须是同一把尺子。
    PhysicsProfile world_profile_;
    std::unique_ptr<SkeletonEvaluator> evaluator_;
    struct CacheEntry {
        int frame = 0;                          // 这份数据属于哪一帧（注入 off-by-one 时能看出来）
        TimelineFrameDigests frames;
        std::string edit_identity;              // 它被算出来时那一份数据是哪一份（身份，不是摘要）
    };
    std::map<int, CacheEntry> cache_;           // 键 = cache_key(frame)（注入时会错开一位）
    std::map<FrameIndex, TimelineFrameDigests> frames_;   // 每一帧**最后一次**看到的摘要
    std::vector<std::string> log_;
    std::map<std::string, bool> warned_;
    int display_frame_ = -1;
    // 世界停在哪一帧（-1 = 世界还没建起来）。世界的起点是 CurrentState 时它是「世界被驱动到过的
    // 那一帧」，往回擦之后世界并不回到那一帧的状态 —— 哪一条在走，读 world_start 那一格。
    int world_frame_ = -1;
    // 求值器手里那份结果还作不作数：编辑换了动画之后，世界留在原地，但手里那份是编辑前算出来的
    // ⇒ 同一帧也必须重算（世界不动）。
    bool world_results_stale_ = false;
    //   帧缓存那条自证从**每帧**改成**具名检查**：点名时跑，不再每帧自证。
    //   两条检查（：缓存交回的是**别的帧**的数据；"回擦到任意帧 == 从起始帧连续跑到该帧"）
    //   只认一个开关：开它的人就是"点名要这些帧字节"的那条读数（run_timeline 那条 dump）。
    //   常驻那一拍与普通命令都不开它 —— 它们不是为了自证那两条性质而存在的。
    bool named_frame_checks_ = false;
    //   相机矩阵那一枚的记忆（一条，不是一张表）：密钥 = 那两个矩阵本身 + aspect。
    //   矩阵一样 ⇒ 值一定一样（值就是那 32 个 float 的 sha256），所以比矩阵就是比那份字节。
    mutable bool camera_digest_valid_ = false;
    mutable float camera_digest_aspect_ = 0.0f;
    mutable CameraViewProjection camera_digest_matrices_;
    mutable std::string camera_digest_value_;
    // 世界输入注入缝的三个格子（默认关：没有任何注入时导出预览一个字节都不许被它动到）。
    std::string inject_world_input_mode_ = "none";   // "none" / "gravity" / "profile-identity"
    FrameIndex inject_world_input_frame_ = -1;       // -1 = 关
    bool injected_world_input_ = false;              // 只注入一次
    // 唯一那一次比较预览名字的答案（open() 里判一次，之后只读它）+ 套在步进器上的那条策略。
    ExportWorldPolicy world_policy_{WorldStartPoint::StartFrame};
    long long evaluations_ = 0;
    long long cache_hits_ = 0;
    long long cache_misses_ = 0;
    long long rewinds_ = 0;
    // 这一会话上"显式请求重建"一共发出过几笔（策略判出来的 + 有人点名要求的那条重置各算一笔）。
    // 它与 rewinds_ 分开：rewinds_ 只数策略判出来的那些（读数沿用旧语义），这一格数的是那条缝上
    // 一共流过了几笔请求 —— 重置那一条读数要的就是"它真的从这条缝过了一次"。
    long long rebuild_requests_ = 0;
    long long edit_records_written_ = 0;
    std::string last_error_;
    std::string violation_;
    bool write_edit_done_ = false;
    //   编辑数据的版本号：每一次真的可能改到那些字节的写都 +1（见 note_edit_data_may_have_changed）。
    //   它**不是**摘要的缓存版本，而是身份那一格的成分之一（帧缓存条目与每条请求那一格读它）。
    long long edit_version_ = 0;
    // 这个会话对象被装载过几次（身份那一格的成分；见 session_sequence()）。
    long long session_sequence_ = 0;
    // **身份**的会话侧序号：求值器手里那份结果变过几次（求过一次值 / 常驻那一拍真的走过一步 /
    // 世界重建过一次 / 编辑过一次，各算一次）。只增不减 —— 它重复一个旧值就意味着"这一批还是刚交过来
    // 的那一批"，而手里的字节可能已经换过了。它一个字节都不喂给 sha256。
    long long content_sequence_ = 0;
    TimelineFrameSample scratch_;               // go_to 的返回值（引用要活着）
};

TimelineRun run_timeline(const TimelineRequest &request);

std::string timeline_run_json(const TimelineRun &run);

std::string timeline_run_summary(const TimelineRun &run);

} // namespace gui
} // namespace mmdm
