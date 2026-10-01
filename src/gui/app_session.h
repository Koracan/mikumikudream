// 票 01（.scratch/gui-wiring）：**窗口持有的那个会话**（AppSession）。
//
// 为什么需要它（spec 的 Problem Statement，一句话）：阶段二的每一块逻辑都能被无头调用
// （TimelineSession / GizmoSession / 写回缝 / 工程文件 / 视口 / 时间轴），可是**没有一个能用的窗口**
// —— src/gui/shell.cpp 自票 13/14/15 之后没再改过，整个 src/gui/** 里只有**一处** connect()（退出），
// 菜单项是 addAction(文本) 出来的**死项**：用户点「新建工程」什么都不发生。
// 本票把"窗口持有会话 + 菜单真的接到命令上"做出来 —— 这个文件就是"那个会话"。
//
// 四条纪律（都写在代码旁边；它们是本票的验收，也是 02～05 继续加菜单项时的护栏）：
//
//   ① **ADR-0007：GUI 里每个动作都是算子或无头函数**。窗口里不许有"只有点了菜单才会跑"的逻辑 ——
//      菜单项只做一件事：调这里的**命令**（本类的每一个成员）；命令自己**无头可调**，
//      --window-probe 就是那条无头路（它真的 QAction::trigger() 每一个菜单项，然后读**同一份**结论）。
//
//   ② **编辑数据的唯一写回点**仍是 gui/edit_seam.h 的 apply_edit_request()。本类**没有任何**
//      直接改 Scene / Motion 的路径：它只做装载 / 擦洗 / 撤销（撤销走的是会话的 undo()，
//      也就是缝的**第二个入口** motion_restore_record）。将来「打关键帧」（票 03）也必须经缝。
//
//   ③ **控件与探针读同一个结论对象**：每条命令返回一份 AppOutcome（ok + 点名文本 + 可判据的量 +
//      **恰好一行**命令日志）。状态栏 / 时间轴 / 视口 / 探针读的都是它 —— 不许控件一套、探针一套。
//
//   ④ **日志里的路径一律是调用者给的那样**（仓库相对）—— 绝对盘符在 cmd 重定向里会被 shell 吞掉
//      （这条以前踩过）。本类一个路径都不做绝对化。
//
// 反证（会失败的路，见 tests/test_59_window_wiring.py 与票面 Comments）：
//   A 注掉「新建工程」那一处 connect ⇒ 探针点名那个动作、rc=1；
//   B 把它接到一个空 lambda ⇒ 同样红。
//   A 与 B 共用**同一个**判据函数（trigger 的「恰好一行命令日志」那条规则，见 shell.cpp）。
//
// ★★ 票 09（.scratch/gui-wiring）：会话默认跑**物理** + 一个看得见的物理开关 ★★
//
// 病根（票面 §为什么，原始数字在那一票里）：票 01 把会话 profile 钉成常数 "none" ⇒ 窗口里**没有**
// 物理步进器（预览是纯 FK/IK），导出那一段又写着"会话 profile 是 none ⇒ --physics off" ⇒ 产物
// 忠实再现了一个**没有物理的会话**。用户因此看到"预览与导出几乎无物理，只有发梢轻微晃动"。
//
// 本票只改**接线**（引擎一个字都不动；物理步进器仍然只有 src/physics 那一份）：
//   * 会话默认 profile = "stable"（kAppSessionProfileDefault，与 CLI 的默认同一份：经**唯一**的
//     resolve_physics_profile 解析 —— 找到 profiles/stable.json 就用它（[INFO] 记来源），找不到就用
//     内置等价物 + 那条 [WARN]；两条路数值等价由 tests/test_06_bake.py 钉着）；
//   * **看得见**的开关：View 菜单一项（mmdm_action_view_physics）+ 状态栏/关于里现读的物理状态
//     （state_text() 的 profile= / physics= / substeps= 三格就是那一行）；变的是**会话的** profile，
//     不是某个"只影响预览"的影子开关 —— 切一次 = 用新 profile **重建会话**（TimelineSession::open），
//     于是「窗口里看见的」与「导出的」永远是同一个 profile（导出读 meta().profile 那一支）；
//   * 导出那条支路一个字都没改：profile != none ⇒ --profile <名> --substeps <n> --physics on。
// 判据见 tests/test_65_physics_in_the_window.py（正控 + 失败路径 + 两条反证共用同一个判据函数）。
#pragma once

#include "gui/gizmo_session.h"    // ★ 票 03：拾取 / 拖拽 / 面板改数（同一个会话；它**借用**本类那一份）
#include "gui/timeline.h"          // TimelineSession（装载 / 逐帧求值 / 撤销栈）+ UndoOutcome
#include "gui/viewport_scene.h"    // ViewportScene（"要上传的那批字节"）+ build_viewport_scene_from_session

#include <cstddef>
#include <functional>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// ★ 票 09：会话默认 profile（= "物理真的推进"那一支）。与 CLI 的默认同一份：经**唯一**的
// resolve_physics_profile 解析 —— 找到 profiles/stable.json 就用它（[INFO] 记来源），找不到就用
// 内置等价物 + 那条 [WARN]（数值等价由 tests/test_06_bake.py 钉着"不给 --profile 与给
// profiles/stable.json 烘出的 VMD 逐位相同"）。定义在 app_session.cpp（那里还写着 substeps）。
extern const char* const kAppSessionProfileDefault;

// ============================ 菜单动作的**唯一**清单 ============================
//
// 与 key_widgets() 同一个理由（shell.h 的头两条纪律）：**清单只有一份**。菜单项的中文只是**显示文本**，
// **稳定名**（= QAction 的 objectName，"mmdm_action_*"）才是键 —— 探针按它 QAction::trigger()，
// 报告与文档都取它。两张清单**分开**：
//   * key_widgets()   = 控件树里有什么（票 13 的 13 条契约；本票一个字都没动它）；
//   * app_actions()   = 能点什么、每一点接到哪条命令（本票新增）。
struct AppAction {
    const char* name;        // 稳定名（= QAction::objectName）
    const char* menu;        // 所属菜单的 objectName（mmdm_menu_file / _edit / _view / _help）
    const char* label;       // 显示文本（中文；**没有**「（票 N）」这种占位时代的化石后缀）
    const char* command;     // 接到的**命令**稳定名（日志/报告里用的就是它）
    int ticket;              // 0 = 本票实现；非 0 = 留给那一票（触发时**点名拒绝**，不是死项）
    bool separator_before;   // 这一项之前加一条分隔线（File 的「退出」）
    const char* what;        // 人话（报告里点名用）
};

const std::vector<AppAction>& app_actions();
const AppAction* find_app_action(const std::string& name);
// 未实现项的点名文本（**唯一一份**）："<显示文本>：这一票还没做（票 02）—— <为什么>"
std::string not_implemented_text(const AppAction& action);

// ============================ 命令的结论（控件与探针读的**同一份**）============================

// 视口 / 时间轴 / 面板 的显隐（View 菜单的三项；默认全开）。
struct AppViewFlags {
    bool viewport = true;
    bool timeline = true;
    bool panels = true;
};

// 会话此刻的状态（**现读**，不是缓存的一份）。控件与探针读的是同一个函数：AppSession::state()。
struct AppState {
    bool has_session = false;          // 有没有会话（装载过模型）
    bool has_model = false;
    bool has_motion = false;
    std::string model_path;            // 原样回显（相对路径就是相对路径）
    std::string motion_path;
    std::string model_name;            // PMX 里的模型名
    int frame = -1;                    // 会话现在停在哪一帧（-1 = 还没求值过 / 没有会话）
    int start_frame = 0;
    int end_frame = 0;                 // **活**末帧（Scene::timeline.end；编辑之后它会变）
    int load_end_frame = 0;            // 装载记录（诊断；编辑之后两者会不同 —— 票 36 的两值并存）
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    int selected_bone = -1;
    std::string selected_bone_name;
    std::size_t bones = 0;             // 模型的骨数（选中骨的下标判据就是它）
    std::size_t commands = 0;          // 命令日志的行数（现读）
    // ★ 票 02：这个会话是从**工程文件**开的吗（以及是哪一个）★ —— 工程文件里内嵌着动作，所以
    // has_motion 在这一情况下为 1，而 motion_path 是空的（那不是"没有动作"，是"动作不是从文件来的"）。
    // 两个字段都现读（TimelineSession::from_project()），不是缓存的一份。
    bool from_project = false;
    std::string project_path;
    // ★★ 票 09：这个会话的**物理状态**（现读 session_->meta()，不是缓存的一份）★★
    // 它就是"窗口有没有真的在跑物理"的唯一一句话；状态栏 / 关于 / 探针的 [PHYSICS] 行读的都是它。
    //   * profile / profile_origin / substeps / step_seconds —— 会话**真的**在用哪一份（origin 见
    //     physics_profile.h：builtin-default / file-path / MMDM_PROFILES_DIR / exe-relative-profiles）；
    //   * physics —— profile != "none" ⇒ 会话真的有一个物理步进器（meta().physics_advanced）。
    // 没有会话时全是默认值（profile=""、physics=false）。
    std::string profile;
    std::string profile_origin;
    int substeps = 0;
    double step_seconds = 0.0;
    bool physics = false;
};

// ★ 票 03：选中骨在**会话当前那一帧**的键空间位姿（面板的七个数 / 结论里那一份，**同一份**数据）★
//
// 来源只有一个：GizmoSession::pose_fields()（现读求值器 + 与 keypose/拖拽**同一份**键空间换算）。
// 「键空间」= VMD 键里那批数：面板上显示的就是"改一个数会写进动作里的那些数"（不然一改就跳）。
struct AppPose {
    bool ok = false;             // 有一个选中的骨，而且现读出来了
    int frame = 0;
    int bone = -1;
    std::string bone_name;
    double tx = 0.0, ty = 0.0, tz = 0.0;
    double rx = 0.0, ry = 0.0, rz = 0.0, rw = 1.0;
    std::string problem;         // 非空 = 现读不出来的点名（"未选中骨"也走它）
    // 分量名 -> 值（**唯一**那份名单的取值；面板与探针按名字读它）
    std::vector<std::pair<std::string, double>> components() const;
};

// ★★ 票 09：会话"**物理真的在跑**吗"的那一份现读字据 ★★
//
// 来源只有一处：TimelineSession（meta() 的 profile / profile_origin / substeps / physics_advanced +
// 当前那一帧的求值指纹）。探针的 [PHYSICS] 行、状态栏、关于面板读的都是它 —— 不许第二份拼写。
//   * stepper —— 这个会话**有**物理步进器（装载时就定下来了，meta().physics_advanced）；
//   * advanced —— 这一次求值**真的推进了** substep（TimelineFrameSample::physics_advanced；
//     ADR-0009：起始帧上它是 false）；
//   * *_sha256 —— 会话当前那一帧的求值指纹（bone/world/local/pose/vertex；与 --timeline-dump 同源）。
struct AppPhysics {
    bool has_session = false;
    std::string profile;
    std::string profile_origin;
    int substeps = 0;
    double step_seconds = 0.0;
    bool stepper = false;
    bool advanced = false;
    int frame = -1;
    std::size_t bones = 0;
    std::string bone_sha256;
    std::string world_sha256;
    std::string local_sha256;
    std::string pose_sha256;
    std::string vertex_sha256;
    std::string fingerprint;
};

// ★★ 票 10：**视图导航**（编辑器相机；"看的方式"）那一条的账 ★★
//
// 它回答三件事：① 这一次事件是什么手势（唯一解释处 = editor_camera.h 的 view_navigation_gesture()）；
// ② 相机真的动了吗（前后值 + 有没有到界）；③ 装配用的与拾取用的是不是**同一台**相机
//（票 10 的头号判据 —— 探针把两个矩阵指纹**并排**打在 [NAV] 行上，判据是逐字相同）。
//
// 每一格都是**实测值**（不是"应该是"）：AppOutcome::view_nav 由 orbit/pan/zoom/align-camera /
// 控件那条鼠标路填；没有动过视图的命令保持默认值（和别的账一样）。
struct AppView {
    bool attempted = false;        // 这一次真的动过"看的方式"（导航 / 对齐 / 把它交给控件）
    bool changed = false;          // 相机真的变了（到界且没动 = false，但 clamped 会说出来）
    bool handled = false;          // 这一次事件被导航**吃了**（中键 / Shift+中键 / 滚轮）
                                   // —— false 且 phase=press/button=left ⇒ "左键不是 orbit"的字据
    std::string gesture;           // "orbit" / "pan" / "zoom" / "align" / "select" / "none"
    std::string phase;             // "press" / "drag" / "release" / "wheel"（命令形态是 "-"）
    std::string button;            // "left" / "middle" / "right" / "other"
    float dx = 0.0f, dy = 0.0f;    // 喂进来的像素位移（orbit / pan）
    int steps = 0;                 // 喂进来的滚轮格数（zoom）
    bool clamped = false;          // 到界了（夹取 + 点名；**不许**静默夹取）
    std::string clamp;             // "pitch" / "distance-near" / "distance-far" / ""
    std::string clamp_text;        // 到界的人话（探针原样打出来）
};
// 注：导航**不是编辑**这件事的字据不放在这里 —— [NAV] 行印的是**现读**的 undo_depth/undo_cursor/
// edit_digest（与 [PHYSICS] 同一个形状：现读，不是"结论里存的一份"）。

// ★★ 票 10：**此刻**"谁在用哪台相机"的现读字据 ★★
//
// 与 AppPhysics 同形：每一格都是**现读**（不是缓存的一份），探针的 [NAV] 行读它 ——
// 于是"装配用的"与"拾取用的"是**并排**打出来的两个矩阵指纹（判据：逐字相同；这是本票的头号判据）。
//   * editor_camera / camera_source —— 谁在赢（"editor-camera" / "motion(...)" / "vmd-key-defaults"）；
//   * assembly_camera_sha256 —— 装配（相机矩阵的 aspect）用的那一台；
//   * picking_camera_sha256  —— 拾取（像素 -> 射线）用的那一台；
//   * session_camera_sha256  —— **会话相机自己**那一台（不受编辑器相机影响：证明没被污染）；
//   * cameras_matched        —— 上面两个指纹逐字相同（而且非空）。
struct AppViewCamera {
    bool has_session = false;
    bool editor_camera = false;
    std::string camera_source;
    std::string session_camera_source;
    int frame = -1;
    Vec3 pivot;
    float yaw = 0.0f, pitch = 0.0f, distance = 0.0f;
    int width = 0, height = 0;
    std::string assembly_camera_sha256;
    std::string picking_camera_sha256;
    std::string session_camera_sha256;
    bool cameras_matched = false;
};

// ★★ 票 12：导出烘焙 VMD 的**进度**（旁听；见下面两条纪律）★★
//
// 一条进度事件（算子 -> 前端，形状与 operators/progress.h 的 OperatorProgress 一一对应）：
//   * frame_kind=true  ⇒ done/total 是"已烘焙帧 / 总帧数"（1 <= done <= total，**每帧一条**）；
//   * frame_kind=false ⇒ 一个有名字的阶段（stage/step/steps），done/total 在这一条上没有意义。
//
// ★ 纪律①：进度**不进产物**（不进 VMD / 不进 manifest / 不进算子日志）⇒ "开了进度之后产物逐字节相同"
//   是构造上的。★ 纪律②：进度是**旁听** —— 没人装回调（CLI / 无头 / $MMDM_EXPORT_PROGRESS=off）
//   时这一整条路一条事件都不产生。
struct AppExportProgress {
    bool frame_kind = true;
    long long done = 0;
    long long total = 0;
    std::string stage;
    long long step = 0;
    long long steps = 0;
};

// 一次导出之后的那笔**进度账**（结论里带一份；探针 / 状态栏 / 票面读它）。
// 它回答的是"进度真的走了、真的跟着帧、回调坏了也没卡住"：
//   * frame_events / frame_first / frame_done / frame_total —— 交付给前端的帧事件（条数 + 首末值）；
//   * frame_per_frame / frame_monotone —— 帧序列每帧 +1 / 单调不减（AppSession 在**交付的**那一串上判）；
//   * stage_events / stage / stage_step / stage_steps —— 阶段事件（最后一条）；
//   * callback_errors / callback_error —— 进度回调抛异常的**次数**与第一次的点名
//     （票面验收项：回调抛异常不许把窗口卡住 ⇒ 兜住 + 点名 + 导出照样跑完）；
//   * pumps —— 会话**请窗口转事件循环**了几次（自报的账；"事件循环真的转过"那条判据的证据是
//     **探针自己的 timer tick 计数**，不是这一个数 —— 探针的 [PROGRESS] 行把两个都印出来）。
struct AppExportProgressReport {
    long long frame_events = 0;
    long long frame_first = 0;
    long long frame_done = 0;
    long long frame_total = 0;
    bool frame_per_frame = true;
    bool frame_monotone = true;
    long long stage_events = 0;
    std::string stage;
    long long stage_step = 0;
    long long stage_steps = 0;
    long long callback_errors = 0;
    std::string callback_error;
    long long pumps = 0;
};

// 一条命令的结论。**唯一**的一份：菜单项那一路（apply_outcome）与探针读的是它。
struct AppOutcome {
    bool ok = false;
    std::string action;      // 触发它的**动作**稳定名（命令直调时 = 命令名）
    std::string command;     // 命令稳定名（new_project / open_model / set_frame / undo / …）
    std::string status;      // "ok" / "refused" / "not-implemented"
    std::string message;     // 点名文本 / 人话（ok 的时候也有一条）
    std::string log_line;    // 追加进命令日志的**恰好一行**（[OK] / [FAIL] 前缀 + state_text()）
    // 额外要打印的行（文件对话框注入那一条 [INFO]；调用方原样打出来 —— 它**不进**命令日志，
    // 否则「每条 trigger 恰好一行」这条判据会被它污染）。
    std::vector<std::string> notes;
    // ★ 票 02：文件动作那一条的账 ★（非文件动作保持默认值）
    //   file_path = 这条命令拿到 / 用到的路径（**原样**：注入进来的是仓库相对，就还是仓库相对）；
    //   file_path = 空 ⇒ 这条命令没有涉及路径（或路径为空 = 走了对话框而它没给出路径）。
    std::string file_path;
    bool file_from_queue = false;    // 路径来自注入队列（真对话框那条路是 false）
    std::string file_source;         // 路径从哪来："queue" / "dialog" / "queue-exhausted" / "offscreen" / "cancel"
    AppState state;          // 命令跑完之后现读的会话状态
    AppViewFlags views;      // 视口/时间轴/面板 的显隐（View 菜单三项的结论）

    // ---- 要上传的那批字节（"画面跟着动"的通货）----
    // 有会话且有模型时，每条命令之后都**重新装配**一次（唯一的装配实现：
    // gui/viewport_scene.h 的 build_viewport_scene_from_session），并把指纹放在这里 ——
    // 控件拿到的就是这份 upload_scene（apply_outcome 里那一行 set_scene），探针读到的也是它。
    bool upload_attempted = false;
    bool upload_ok = false;
    std::string upload_error;          // 装配不出来的点名（非空 ⇒ upload_ok=false）
    std::string upload_fingerprint;    // = viewport_scene_fingerprint（实例顶点字节 + 索引字节的 sha256）
    int upload_frame = 0;
    std::size_t upload_vertices = 0;   // 实例 0 的顶点数
    std::size_t upload_indices = 0;    // 实例 0 的索引数
    ViewportScene upload_scene;        // **要上传的那批字节**本身（控件直接收它）

    // ★ 票 03：选中骨在**会话当前那一帧**的键空间位姿（现读求值器；面板与探针读**同一份**）★
    // 面板上那七个数值框显示的就是它 —— 不是"面板里缓存的一份"，也不是"结论里另算的一份"。
    AppPose pose;

    // ---- ★ 票 03：编辑类命令的账（改一个数 / 打关键帧 / 视口拖拽收尾）----
    bool edit_attempted = false;       // 这条命令真的走到了"写回"那一步
    bool edit_ok = false;
    bool edit_wrote = false;           // 编辑数据（Scene + 图）真的变了
    bool edit_bypassed = false;        // 变了但算子没跑 ⇒ 有人绕过了缝（票面禁止）
    std::string edit_bone;             // 改的是哪根骨（名字）+ 下标
    int edit_bone_index = -1;
    int edit_frame = 0;
    std::string edit_component;        // 改的是哪个分量（"" = 不是"改一个数"那一条）
    double edit_value = 0.0;
    bool edit_has_translation = false; // 这一次覆盖了平移分量
    bool edit_has_rotation = false;    // 这一次覆盖了旋转分量
    std::string edit_operator;         // 写回缝交出去的算子名（motion_set_key / …）
    std::string edit_status;           // 缝的 status（ok / bypassed / operator-failed / …）
    std::string edit_problem;          // 缝的点名（非空 ⇒ edit_ok=false）
    std::string edit_product_sha256;   // 缝编码出来的产品字节（宿主保存的就是它）
    std::size_t edit_product_bytes = 0;
    std::string edit_pose_before_sha256, edit_pose_after_sha256;   // 同一帧重算前后的姿态（"看得见"的字据）
    bool edit_upload_changed = false;  // 编辑之后要上传的那批字节变了没有

    // ---- ★ 票 03：视口拾取那一步的账 ----
    bool pick_attempted = false;
    bool pick_hit = false;
    int pick_bone = -1;
    std::string pick_bone_name;
    std::string pick_source;           // "bone" / "bounds"（未命中 = ""）
    double pick_t = -1.0;
    float pick_px = 0.0f, pick_py = 0.0f;
    std::size_t pick_candidates = 0, pick_hits = 0;

    // ---- ★★ 票 04：视口的真控件像素 + 真上传账本 ★★ ----
    //
    // ① 像素：装配用的是**调用方交给会话的真控件像素**（唯一来源 = 视口控件自己的 width()/height()）。
    //    票 01 那两个常数（1280x800）在这一条路上**撤掉了** —— 真窗口里视口只有 750x651 这种大小，
    //    拿 1280x800 顶上去画出来的是**另一台相机**（aspect 1.6 vs 1.152），而这件事在指纹上**看不见**
    //    （指纹只覆盖顶点/索引字节，不含相机矩阵）⇒ 必须把像素本身交出来当判据。
    bool viewport_size_known = false;  // 调用方把尺寸交进来过（宽高都 > 0）
    int viewport_width = 0;
    int viewport_height = 0;
    // ② 上传账本（只有 `ledger` 那条命令填）：**真的**上传过几次、指纹序列的首末、末次的几何。
    std::size_t upload_records = 0;
    std::string upload_first_fingerprint;
    std::string upload_last_fingerprint;
    int upload_last_scene_frame = 0;
    std::size_t upload_last_vertex_bytes = 0;
    std::string upload_platform;       // 读账本时的平台名（offscreen / windows / …）
    // ③ 时间轴**播放**那条线（只有 `play:<n>` 那一条命令填）：控件跑了几个滴答、游标从哪到哪。
    int playback_ticks = 0;
    int playback_from_frame = 0;
    int playback_to_frame = 0;
    bool playback_widget_matches_session = false;   // 控件游标 == 会话此刻那一帧（票 04 的第 3 条）

    // ★★ 票 10：视图导航那一条的账（见 AppView 的注释）★★
    AppView view_nav;
    // ★ 票 10：pixel-of:<骨下标> 那一条的账（那根骨的世界位置投影到哪个像素）。
    //   ★ 它不是"生成一段可以拿去拾取的像素"那种自证：像素由**投影**（gui/gizmo.h）算，
    //     拾取由**反解**（gui/selection.h）算 —— 两支独立实现（票 07 的同一形状）。
    GizmoSession::BonePixelProjection bone_pixel;

    // ★ 票 03：这条命令跑完之后会话的 edit_digest()（**现读**）★
    // 它就是"一份 Scene"那一条判据的锚：gizmo.timeline().edit_digest() 必须与它逐字相同
    //（在 AppSession 里另开一份会话 ⇒ 拖一次之后两者当场不同 ⇒ 红）。
    std::string edit_digest;

    // ---- ★★ 票 05：导出烘焙 VMD 那一条的账 ★★ ----
    //
    // 它回答的是"这一步真的跑了算子、真的落了一个文件吗"，每一格都是**实测值**：
    //   * export_operator / export_params —— 走的是**算子入口**（run_operator("bake", …)）与交给它的那一批
    //     参数（唯一一份映射；票面与文档都读它）—— 于是"GUI 与 CLI 同一条算子、同一批参数语义"可判；
    //   * export_motion_* —— 交给算子的那份"这个会话的动作"（物化出来的临时 VMD，用的是仓库唯一的
    //     VMD 编码器 TimelineSession::write_motion_bytes = eval/vmd_draft.h 的 reproduce_motion）；
    //   * export_product_* —— 落在人选路径上的产物（字节数 + sha256；**与 CLI 那一条逐字节比的就是它**）；
    //   * export_scratch / operator_lines —— 算子写产物用的临时目录（跑完删掉）与它自己的日志行数；
    //   * export_progress（★ 票 12 ★）—— 进度那一笔账：帧事件条数与首末值、阶段事件、回调抛异常的次数、
    //     以及"会话请窗口转了几次事件循环"（自报；证据在探针的 tick 计数）。
    bool export_attempted = false;      // 真的走到了"跑算子"这一步
    bool export_ok = false;
    bool export_ran_operator = false;   // 算子入口真的跑过（false 且 attempted ⇒ 拒绝在更早的一层）
    std::string export_operator;        // "bake"
    std::string export_params;          // 交给算子的参数（人读的一行；唯一一份映射）
    std::string export_motion_path;     // 物化出来的会话动作（临时文件；跑完就删）
    std::size_t export_motion_bytes = 0;
    std::string export_motion_sha256;
    bool export_motion_matches_source = false;   // 会话的载体自检：这份动作 == 源动作文件逐字节相同吗
    std::string export_scratch;         // 算子的输出目录（临时；跑完删掉）
    std::size_t export_operator_lines = 0;
    std::string export_product_path;    // 产物落在哪（原样回显）
    std::size_t export_product_bytes = 0;
    std::string export_product_sha256;
    std::string export_problem;         // 非空 ⇒ export_ok=false（点名）
    // ★★ 票 12 ★★ 这一次导出的**进度账**（见上面 AppExportProgressReport 的注释）。
    AppExportProgressReport export_progress;
    // ★ 票 05：成功的**文件产物**命令在状态栏那一行**后面**追加的产物账（路径 + 字节数）。
    // 空 = 这条命令没有产物（于是那些命令的状态栏**一个字都没变** —— 票 01/02 的契约不动）。
    std::string product_summary;

    // ---- ★★ 票 11：Help 那两项「要显示的那一段话」★★ ----
    //
    // 病根：help_usage() / help_about() 确实返回 ok=1 与一段 message、也确实记了一行日志，
    // **可是窗口里没有任何东西显示它**（那段话的唯一消费者是探针）。于是"要显示的那段话"从
    // message 里分出来，成为一个**载荷**：
    //   * help_payload —— 整段文本（用法 = usage_text() **逐字**；关于 = 现读拼出来）⇒ 帮助面板 /
    //     状态栏那一行显示的都是**这一份**（一处来源：控件与探针读同一个结论）；
    //   * help_kind    —— "usage" / "about" / ""（空 = 这条命令没有要显示的东西）。
    // 「显示还是不显示」的决策**不**在这里：平台与"窗口是否可见"是窗口那一层的事实，口径是**纯函数**
    // gui/usage_text.h 的 help_display_decision()（探针的 [HELP] 行把它与真值表一起印出来）。
    std::string help_payload;
    std::string help_kind;

    // ---- ★ 票 09：窗口探针的**骨骼出口**（dump-bones:<path>；"物理真的在跑"的骨级字据）----
    //
    // 它写的是**这个会话此刻那一帧**、**这个会话的求值器**算出来的每骨世界矩阵（4x4、行主序、
    // MMD 左手系；与 dump_bones --format json 同一批字段：frame/bone/idx/m）—— 于是"窗口里看见的
    // 那一帧"与"导出的那一帧"可以在**同一帧、同一批骨**上逐位对账（票 09 的忠实性判据）。
    // 序列化的数值格式复用 io/json_writer 的 json::number（与 dump_bones 同一份实现）。
    bool bones_dump_attempted = false;
    bool bones_dump_ok = false;
    int bones_dump_frame = -1;
    std::size_t bones_dump_bones = 0;
    std::string bones_dump_path;
    std::size_t bones_dump_bytes = 0;
    std::string bones_dump_sha256;
    std::string bones_dump_problem;   // 非空 ⇒ bones_dump_ok=false（点名）

    // ---- undo / redo 那一步自己的账（其它命令保持默认值）----
    bool undo_attempted = false;
    std::size_t undo_depth_before = 0, undo_depth_after = 0;
    std::size_t undo_cursor_before = 0, undo_cursor_after = 0;
    std::string undo_label;
    std::size_t undo_deltas = 0;
    std::string undo_problem;          // 缝（恢复入口）那一条的 problem（算子拒绝时非空）
};

// ============================ 文件对话框的答案队列 ============================
//
// $MMDM_FILE_DIALOG_ANSWERS=<path>[;<path>...] —— **测试注入**（唯一实现就在本类）。
//
// 为什么要有它：菜单里的文件动作（导入 / 打开工程 / 保存工程 / 导出）要一个路径，而**无头**下
// 真对话框会永远等下去（QFileDialog::exec 没人来点）。于是"路径从哪来"这件事有一个**唯一**的入口：
// 注入时按顺序返回队列里的下一个路径，并留一行 [INFO] 文件对话框注入：… 给探针打印。
//
// 三条规矩（**队列空了 = 点名拒绝**）：
//   * 队列空了 ⇒ 拒绝，**不许静默当成「用户取消了」**（"点了没反应"会看起来像绿）；
//   * 没注入（armed()=false）⇒ 本类**不**回答"那就拒绝"：这条路由调用方（票 02 的对话框包装器
//     gui/file_dialogs.cpp 的 ask_file）决定 —— 真窗口下弹真 QFileDialog、无头下点名拒绝；
//   * 认得出路径就原样交出去（**不做**绝对化：日志里要仓库相对路径）。
//
// ★ 票 02：本类仍是那个环境变量的**唯一**读点 ★（file_dialogs.cpp 里一行 getenv 都没有；
//   GUI 的命令面拿到的是 AppSession 持有的这一份实例）。
class FileDialogAnswers {
public:
    FileDialogAnswers();                       // 从环境变量读一次（进程启动时就在）
    bool armed() const { return armed_; }
    std::size_t remaining() const { return queue_.size() - taken_; }
    std::size_t total() const { return queue_.size(); }
    const std::string& raw() const { return raw_; }
    // 取下一个答案。false ⇒ error 点名（what 是"谁在问"）。
    bool next(const std::string& what, std::string* path, std::string* note, std::string* error);

private:
    bool armed_ = false;
    std::string raw_;
    std::vector<std::string> queue_;
    std::size_t taken_ = 0;
};

// ============================ 脚本 op（--window-op 的语法，唯一一份解析）============================
//
// trigger:<动作稳定名>     —— **真的** QAction::trigger() 那个菜单项（不是直接调命令）
// open-model:<path>        —— 打开模型；**路径留空** = 走文件对话框（注入见上）
// open-motion:<path>       —— 打开动作；路径留空同上
// open-project:<path>      —— ★ 票 02 ★ 打开工程文件（走既有的 project_load_path）；路径留空 = 走文件对话框
// save-project:<path>      —— ★ 票 02 ★ 保存工程文件（走既有的 save_project()）；路径留空 = 走文件对话框
// export-baked-vmd:<path>  —— ★ 票 05 ★ 导出烘焙 VMD：把**这个会话**的动作经**算子入口**跑 bake
//                             塌陷成纯 FK；路径留空 = 走文件对话框（与票 02 **同一个**包装器 ask_file）
// frame:<n>                —— 擦洗到第 n 帧
// undo / redo              —— 一步撤销 / 一步重做（一次手势 = 一步）
// select:<骨下标>          —— 选中一根骨（★ 票 03：这就是大纲那一行与视口拾取共用的**同一条命令** ★）
//
// ★ 票 03 加的五种（大纲 / 属性面板 / 视口拾取那三条路都走**控件**，不是绕开控件的旁路）★
// pick:<px>,<py>           —— 视口拾取：真的喂像素给 GizmoSession（press），命中了就选中那根骨
// outline:<行号>           —— **真的**点大纲里的第 row 行（0 = 模型那一行；r>=1 = 骨 r-1）
// pose:<分量>:<值>         —— **真的**把属性面板上那个数值框改成 <值>（分量见 pose_components()）
// keypose                  —— 打关键帧：选中的骨 + 会话当前那一帧（= 「打关键帧」那一项做的事）
// keypose:<骨名>[:<帧>]    —— 点名一根骨 / 一帧（失败路径要它：不存在的骨名 / 越界帧）
// drag:... / grab:...      —— 视口的鼠标那一路（与 --gizmo-op 逐字同一套语法：手柄 / 轴系 / 约束 /
//                            吸附 / 两个像素），见 parse_gizmo_op() 与 gui/gizmo.h
//
// ★ 票 04 加的两个 op（视口那半的判据；不是菜单动作，也不改动作清单）★
// assemble                 —— 把**此刻**要交给视口的那份字节装配出来（**唯一**一处装配）。
//                             它**不**碰控件：没有会话 / 没有模型 / 视口尺寸还没交进来 ⇒ **点名拒绝**。
//                             用途：把"装配"这件事的失败路径也变成有判据的（不是只藏在命令里）。
// ledger                   —— 读 `Viewport::uploads()` 的**真上传账本**（次数 + 首末指纹 + 末次几何）。
//                             ★ 无头（offscreen）拿不到 RHI ⇒ 账本必然是空的 ⇒ 这一条**点名说清"要真窗口"**，
//                             绝不静默把空账本当绿 ★（票面第 05 条失败路径）。
// play:<滴答数>            —— **真的**驱动时间轴控件（play -> tick × n -> pause）；每一滴答走
//                             TimelineSession::advance()，游标与视口的字节都跟着走（票面第 3 条）。
// ★ 票 09 加的一个 op（不是菜单项）★
// dump-bones:<path>        —— 把**这个会话此刻那一帧**的每骨世界矩阵写成 JSONL（与 dump_bones
//                             --format json 同一批字段），让"窗口里看见的那一帧"与"导出的那一帧"
//                             在同一帧、同一批骨上逐位对账。没有会话 / 没有模型 / 写不出去 ⇒ 点名拒绝。
// ★ 票 10 加的六个 op（**不是**菜单动作；视图导航那一半）★
// orbit:<dx>,<dy>   —— 轨道旋转：把鼠标拖了 (dx, dy) 个像素（与中键拖**同一条数学**）
// pan:<dx>,<dy>     —— 平移：Shift+中键拖 (dx, dy) 个像素
// zoom:<steps>      —— 推拉：滚轮滚了 <steps> 格（正 = 上滚 = 推近）
// align-camera      —— 「对齐会话相机」那一项做的事（命令直调的形状；菜单项走 trigger:）
// pixel-of:<骨下标> —— 那根骨的世界位置**投影到的像素**（投影的唯一实现在 gui/gizmo.h；
//                      与拾取的反解 gui/selection.h 是两支独立实现）—— 判"导航之后在骨投影到的
//                      像素上拾取必须命中那根骨"这条用的生产者
// view-mouse:<...>  —— **真的**把一次鼠标/滚轮事件交给视口控件（控件 -> 回调 -> 命令）：
//                      view-mouse:press:<left|middle|right>[:shift] / view-mouse:move:<x>,<y> /
//                      view-mouse:release[:<键>] / view-mouse:wheel:<格数>[:<x>,<y>]
enum class WindowOpKind {
    Trigger, OpenModel, OpenMotion, OpenProject, SaveProject, SetFrame, Undo, Redo, SelectBone,
    Pick, OutlineRow, Pose, KeyPose, Mouse,
    Assemble, ViewportLedger, Play,   // ★ 票 04 ★
    ExportBakedVmd,                   // ★ 票 05 ★
    DumpBones,                        // ★ 票 09 ★
    Orbit, Pan, Zoom, AlignCamera, PixelOf, ViewMouse   // ★ 票 10 ★
};

struct WindowOp {
    WindowOpKind kind = WindowOpKind::Trigger;
    std::string text;        // 原样（报告里点名用）
    std::string name;        // Trigger：动作稳定名 / KeyPose：骨名（空 = 选中的那根）
    std::string path;        // OpenModel / OpenMotion / OpenProject / SaveProject / ExportBakedVmd：
                             // 路径（空 = 走对话框）/ DumpBones：产物路径（必须给）
    int frame = 0;           // SetFrame / KeyPose（-1 = 用会话当前那一帧）
    int bone = -1;           // SelectBone
    float px = 0.0f, py = 0.0f;   // Pick：像素（与视口控件的坐标同一套：左上角原点、y 向下）
    int row = -1;            // OutlineRow：大纲的行号
    int count = 0;           // Play：滴答数（控件那一侧 tick 几次）
    std::string component;   // Pose：分量名（px/py/pz/rx/ry/rz/rw）
    double value = 0.0;      // Pose：那个分量要改成的新值
    GizmoOp gizmo;           // Mouse：drag / grab（与 --gizmo-op 同一套解析）
    // ★ 票 10：视图导航那几条
    float dx = 0.0f;         // Orbit / Pan：鼠标拖了几个像素（可以是负数）
    float dy = 0.0f;
    int steps = 0;           // Zoom：滚轮格数（正 = 上滚 = 推近；0 在解析期被拒绝）
    // ViewMouse：真的交给视口控件的那一次事件（形状就是 editor_camera.h 的 ViewNavigationEvent）
    ViewNavigationEvent view_mouse;
};

bool parse_window_op(const std::string& text, WindowOp* op, std::string* error);
// 语法说明里能接受的全部 op 前缀（--help 与错误文本都取它）。
std::string window_op_grammar();

// ============================ 会话 ============================

class AppSession {
public:
    AppSession();
    ~AppSession();

    // ---- 命令面（每条都往命令日志追加**恰好一行**）----
    //
    // action 是"谁触发的"（菜单项的稳定名；空 = 命令直调）。它只进结论与报告，不改变行为。
    AppOutcome trigger_action(const AppAction& action);
    AppOutcome new_project(const std::string& action = std::string());
    AppOutcome open_model(const std::string& path, const std::string& action = std::string());
    AppOutcome open_motion(const std::string& path, const std::string& action = std::string());
    // ★ 票 02 ★ 「导入 PMX · VMD」那一项的实现：**一个**对话框（过滤器同时收 *.pmx 与 *.vmd），
    // 拿到路径之后**按扩展名**分支：.pmx ⇒ 与 open_model 同一条路（新会话 + 模型）；
    // .vmd ⇒ 与 open_motion 同一条路（装进**当前**会话的动作；没有模型 ⇒ 点名拒绝）；别的扩展名 ⇒ 点名拒绝。
    AppOutcome import_file(const std::string& action = std::string());
    // ★ 票 02 ★ 打开 / 保存工程：走**既有**的工程文件实现（TimelineSession::open() 的
    // project_load_path 那一支 / TimelineSession::save_project()）—— 本类不另写一份读写。
    // 路径留空 = 走文件对话框（交互路 / 注入路都是同一个包装器）。
    AppOutcome open_project(const std::string& path, const std::string& action = std::string());
    AppOutcome save_project(const std::string& path, const std::string& action = std::string());
    // ★ 票 05 ★ 导出烘焙 VMD：把这个会话的动作经**算子入口**（run_operator("bake", …)，与 CLI 同一条路、
    // 同一批参数语义）塌陷成纯 FK，写好产物；产物的字节与 CLI 那条命令的产物**逐字节相同**。
    //   * 没有会话 / 没有动作 / 目标目录不存在 / 路径是目录 / 写盘失败 ⇒ **点名拒绝**，且**不留半个产物**；
    //   * 路径留空 = 走文件对话框（与票 02 **同一个**包装器 ask_file）；
    //   * 它**只**写产物那一个文件：源 PMX / 源 VMD **一个字节都不动**，也**不**写 .pmm（ADR-0010）。
    AppOutcome export_baked_vmd(const std::string& path, const std::string& action = std::string());
    // ---- ★★ 票 12：导出**不冻结界面** + 进度**旁听** —— 两个由调用方装的钩子 ★★
    //
    // 为什么是两个钩子、为什么由调用方装（而不是本类自己去调 Qt）：
    //   * **事件循环是窗口那一层的事**：本类不认识 Qt 的事件循环，也不该认识 —— 它只会在等
    //     **工作线程**的时候问一句"能不能替我转一圈？"。装的是 MainWindow（QCoreApplication::
    //     processEvents）—— 于是"窗口不冻结"这件事**可以被无头的探针看见**（探针的 timer 计数）。
    //   * **进度往哪去也是窗口那一层的事**：本类只把事件**交给**回调（在**主线程**上，见 .cpp 的
    //     drain）；写控件的那一处只有 MainWindow::on_export_progress（"进度进控件的**唯一**一处"）。
    //     没人装回调 ⇒ 一条事件都不产生（CLI / 无头探针不装就是不装）。
    using ExportProgressCallback = std::function<void(const AppExportProgress &)>;
    void set_export_progress_callback(ExportProgressCallback callback);
    void set_event_loop_pump(std::function<void()> pump);
    // 导出**正在跑**吗（工作线程活着；UI 线程读 —— 只由 UI 线程写，见 .cpp 的注释）。
    // 它的用途只有一个：**拦住重入的导出**（同一个目标路径的临时目录会被两个烘焙踩烂）。
    bool export_in_progress() const { return export_in_progress_; }
    // ★★ 票 09 ★★ 「物理预览」那个**看得见的开关**（View 菜单一项）：切的是**会话的** profile ——
    //   * 现在跑物理（meta().profile != "none"）⇒ 切成 "none"（纯 FK/IK）；
    //   * 现在不跑（profile == "none"）⇒ 切回 physics_profile_（默认 "stable"）。
    // 切的**唯一**做法是"用新 profile **重建会话**"（TimelineSession::open 现建步进器/求值器），
    // 所以「窗口里看见的」与「导出的」永远是同一个 profile（导出读 meta().profile 那一支）。
    // 代价如实写在消息里：重建 = 撤销栈与选择清空、游标回到起始帧（这是一次**装载**）。
    // 没有会话 ⇒ 点名拒绝；工程文件那条路把新 profile 交给 open() 的 profile_override 走**同一条**
    // 装载路径（不是第二份实现）。
    AppOutcome toggle_physics(const std::string& action = std::string());
    // ★ 票 09：装载之后把这个会话自己的日志（[WARN]/[FAIL]）交给结论的 notes（详见 .cpp 里那一段）。
    void carry_session_log(AppOutcome &outcome);
    // ★★ 票 09 ★★ 骨骼出口（--window-op dump-bones:<path>）：把**此刻那一帧**的每骨世界矩阵写成
    // JSONL（frame/bone/idx/m；与 dump_bones --format json 同一批字段、同一份数值格式 json::number）。
    // 没有会话 / 没有模型 / 写不出去 ⇒ 点名拒绝；成功 ⇒ 结论与状态栏里带产物账（路径/字节数/sha256）。
    AppOutcome dump_bones(const std::string& path, const std::string& action = std::string());
    AppOutcome set_frame(int frame, const std::string& action = std::string());
    AppOutcome undo(const std::string& action = std::string());
    AppOutcome redo(const std::string& action = std::string());
    // ★ 票 03 ★ 选中一根骨：**大纲点一行**与**视口拾取**共用的**同一条命令**（同一个结论）。
    // 选择状态住在会话里（GizmoSession 的 selection_）—— 本类不再存第二份。
    AppOutcome select_bone(int index, const std::string& action = std::string());
    // ★ 票 03 ★ 大纲点到**模型**那一行（不是骨）：骨的选择清空（仍然是一条命令、一行日志）。
    AppOutcome select_model(const std::string& action = std::string());
    // ★ 票 03 ★ 视口拾取：真的把像素喂给 GizmoSession::press()（与视口控件喂的是**同一个**入口）。
    // 命中 ⇒ 与 select_bone **同一条**命令落地（同一个 selected_bone、同一个结论）；未命中 ⇒
    // 选择清空（ok=true，"没命中"不是失败，但也**点名**说清）。
    AppOutcome pick(float px, float py, const std::string& action = std::string());
    // ★ 票 03 ★ 属性面板的「改一个数」：一条命令 -> 写回缝 -> 一步撤销。
    AppOutcome edit_pose(const std::string& component, double value, const std::string& action = std::string());
    // ★ 票 03 ★ 「打关键帧」：把**这一帧看见的姿态**写成键。
    //   * bone_name 空 ⇒ 用**选中的**那根骨（菜单项走的就是这条）；
    //   * frame < 0 ⇒ 用会话**当前**那一帧。
    AppOutcome keypose(const std::string& bone_name, int frame, const std::string& action = std::string());
    // ★ 票 03 ★ 视口的鼠标那一路（drag / grab；与 --gizmo-op 同一套 op）。
    AppOutcome mouse_op(const GizmoOp& op, const std::string& action = std::string());
    // ★ 票 03 ★ 窗口这一层的**点名拒绝**（点的行不存在 / 控件那条线没接上）：走**同一条**记账
    //（恰好一行命令日志），于是"每一条 op 恰好一行"这条判据在失败路径上也成立。
    AppOutcome refuse(const std::string& command, const std::string& action, const std::string& message);
    // ★★ 票 10：视图导航（编辑器相机）—— 四条命令 + 控件那条鼠标路 ★★
    //
    // 四个手势只有**一份数学**（gui/editor_camera.h）：orbit/pan/zoom 三条命令与"中键拖 / Shift+中键拖 /
    // 滚轮"那条鼠标路调的是**同一批** editor_camera_orbit()/pan()/zoom() —— 所以"无头 op 走出来的相机"
    // 与"真鼠标走出来的相机"是同一个函数算出来的（票 16 的"无头 == GUI"那条纪律）。
    //
    // 共同的三条：
    //   ① 没有会话 / 视口像素是 0x0 ⇒ **点名拒绝**（导航必定要重新装配，而装配要那一对像素：票 04/07）；
    //   ② 它**不是**编辑：不进撤销栈、不进工程文件、不进 edit_digest（结论里的 edit_digest 前后逐字相同）；
    //   ③ 每一步都让"要上传的那批字节"跟着相机重装配（结论里的 upload_scene 就是**新相机**那一份）。
    AppOutcome orbit_view(float dx, float dy, const std::string& action = std::string());
    AppOutcome pan_view(float dx, float dy, const std::string& action = std::string());
    AppOutcome zoom_view(int steps, const std::string& action = std::string());
    // 「对齐会话相机」：编辑器相机**回到会话相机**（active=false），并且把它的状态重新播种成会话相机
    // 此刻那一帧的值（下一次导航从你正在看的地方接着走，不跳）。判据：相机矩阵与导航之前**逐字相同**。
    AppOutcome align_camera(const std::string& action = std::string());
    // 控件那条鼠标路（视口 -> 回调 -> 这里）。**每一个事件一条命令、恰好一行日志**：
    //   中键 / Shift+中键 / 滚轮 ⇒ handled=true（相机动了）；左键 ⇒ handled=false（**不是导航**，
    //   控件会把这一次事件交给拾取/操作器那条老路；这一行日志就是"左键没有变成 orbit"的字据）。
    AppOutcome navigate_view(const ViewNavigationEvent& event, const std::string& action = std::string());
    // ★ 票 10：那根骨的世界位置投影像素（投影 = gui/gizmo.h 的唯一实现；拾取的反解在 gui/selection.h）。
    AppOutcome pixel_of(int bone, const std::string& action = std::string());
    AppOutcome toggle_view(const std::string& which, const std::string& action = std::string());
    AppOutcome help_usage(const std::string& action = std::string());
    AppOutcome help_about(const std::string& action = std::string());
    AppOutcome quit(const std::string& action = std::string());

    // ---- 只读面（控件与探针读**同一份**）----
    AppState state() const;
    // ★ 票 09：这个会话"物理真的在跑吗"的现读字据（见 AppPhysics 的注释；没有会话 ⇒ 默认值）。
    AppPhysics physics();
    // ★ 票 10："此刻谁在用哪台相机"的现读字据（见 AppViewCamera 的注释；没有会话 ⇒ 默认值）。
    AppViewCamera view_camera() const;
    // ★ 票 09：窗口探针的 --profile <name|path> —— 把**这一次运行的会话 profile** 钉成它。
    // 它同时是"物理开"那一支的 profile（切回物理时用的就是它）。在**任何装载之前**调用；
    // 名字的合法性（找不到的 .json / 打错字）由 main.cpp 用**唯一**的 resolve_physics_profile 判，
    // 装不进来的 profile 仍然在装载那里点名拒绝（两个来源不许漂）。
    void set_profile(const std::string& name);
    // 这一次运行要用的 profile（= 装载用的那一个；默认 kAppSessionProfileDefault）。
    const std::string& profile_choice() const { return profile_choice_; }
    // 会话状态的那**一行**（机器可读；状态栏与探针都用它 —— 一处拼写，不许两处）。
    // 形式：has_session=1 has_model=1 has_motion=1 frame=0 start=0 end=515 load_end=518
    //       undo_depth=2 undo_cursor=2 selected_bone=-1 bones=206 commands=7 model='初音ミク'
    std::string state_text() const;
    const std::vector<std::string>& command_log() const { return log_; }
    AppViewFlags views() const { return views_; }
    bool has_session() const { return session_ != nullptr; }
    // 会话本体（时间轴控件挂的、要上传的那批字节的主人是它）。没有会话 ⇒ nullptr。
    TimelineSession* timeline_session() { return session_.get(); }
    // ★★ 票 03：**一份 Scene** ★★
    //   * timeline_session()   —— 窗口持有/唯一的**那一份**（AppSession 是它的所有者）；
    //   * gizmo()              —— 拾取/拖拽/改数那个会话；它**借用**上面那一份（不是第二份会话）。
    // 判据：拖一次之后 gizmo().timeline().edit_digest() == 结论里的 edit_digest（逐字相同）。
    GizmoSession& gizmo() { return gizmo_; }
    const GizmoSession& gizmo() const { return gizmo_; }
    // 选中骨在**会话当前那一帧**的键空间位姿（面板与探针读**同一份**；没有选中骨时 ok=false + problem 点名）。
    AppPose selected_pose();
    // ★★ 票 04：视口的**真控件像素**（唯一来源 = 控件自己的 width()/height()）★★
    //
    // 为什么是"调用方交进来"而不是"会话自己去问控件"：会话不认识 Qt 控件（那是窗口那一层的知识），
    // 而"画多大"是**装配的输入**（相机矩阵的 aspect）。调用方（MainWindow）在每条命令之前把它交进来，
    // 装配用的就是这两个数 —— 于是"探针打印的 viewport=WxH"与"装配真的用了 WxH"是同一件事。
    // 没交过（0x0）⇒ 装配**点名拒绝**（拿一个常数顶上正是本票撤掉的那个错）。
    void set_viewport_size(int width, int height);
    int viewport_width() const { return viewport_width_; }
    int viewport_height() const { return viewport_height_; }
    bool viewport_size_known() const { return viewport_width_ > 0 && viewport_height_ > 0; }

    // 把**此刻**要交给视口的那份字节装配出来（**唯一**一处装配：
    // gui/viewport_scene.h 的 build_viewport_scene_from_session）。纯读：不改编辑数据、不碰控件。
    // 失败**点名**（没有会话 / 没有模型 / 尺寸还没交进来 / 会话不在这一帧 —— 最后那条来自装配自己的守卫）。
    struct AppViewport {
        bool attempted = false;        // 真的有东西要装配（有会话 + 有模型）
        bool ok = false;
        bool nothing_to_draw = false;  // 没有会话 / 没有模型：**不是**失败，是"没有东西可画"
        std::string problem;           // 非空 = 点名（ok=false 时）
        int frame = 0;                 // 装配的是哪一帧（= 会话此刻那一帧）
        int width = 0, height = 0;     // 装配用的像素（= 调用方交进来的那一对）
        ViewportScene scene;
    };
    AppViewport assemble_viewport();

    // 上面那一份的**命令**形状（--window-op assemble）：恰好一行日志；没有会话也**点名拒绝**。
    AppOutcome assemble_viewport_command(const std::string& action = std::string());

    // ★ 票 04：真上传账本 ★（Viewport::uploads() 的那一串由**调用方**交进来 —— 会话不碰控件）
    //   无头（offscreen）⇒ **点名拒绝**：RHI 拿不到 ⇒ 一次上传都不会发生，空账本**不是**绿；
    //   真窗口下一次都没上传 ⇒ 也点名拒绝（那说明"画面跟着动"根本没发生）。
    // ★ 票 04：时间轴**播放**那条线的记账命令（--window-op play:<n>）★
    //   推进本身由**控件**做（TimelinePanel::tick -> TimelineSession::advance()）；这条命令只把
    //   "控件跑了几个滴答、游标从哪到哪、控件与会话是不是同一帧"记成**恰好一行**结论
    //   （与 outline/pose 同一条形状：控件真的动了，命令只是它的字据）。没有会话 ⇒ **点名拒绝**。
    AppOutcome note_playback(int ticks, int from_frame, int to_frame, int session_frame,
                             const std::string& action = std::string());

    AppOutcome viewport_ledger(std::size_t uploads, const std::string& first_fingerprint,
                               const std::string& last_fingerprint, int last_scene_frame,
                               std::size_t last_vertex_bytes, const std::string& action = std::string());

    const std::string& last_error() const { return last_error_; }
    FileDialogAnswers& dialogs() { return dialogs_; }
    // 这个会话是从哪个工程文件开的（"" = 不是）。与 state().project_path 同一份数据。
    const std::string& project_path() const { return project_path_; }

private:
    AppOutcome begin(const char* command, const std::string& action) const;
    AppOutcome finish(AppOutcome outcome);
    AppOutcome undo_or_redo(bool undo_direction, const std::string& action);
    bool load(const std::string& model_path, const std::string& motion_path, std::string* error);
    // ★ 票 09：换一个 profile 的**唯一**做法 —— 用同一个装载路径重建会话（装进**新对象**，成功了
    // 才换上来：失败时旧会话与旧 profile 原样留着，不留半个产物）。
    bool reload_with_profile(const std::string& profile, std::string* error);
    // ★ 票 02 ★ 装载 / 存的动作本身（与上面两条命令分开：命令负责"路径从哪来"，这两个负责"做事"）。
    //   * load_project：走 TimelineSession::open() 的 project_load_path 那一支（**同一份**实现）；
    //     装进一个**新对象**，成功了才换上来（失败 ⇒ 旧会话原样留着、盘上什么都没建）；
    //   * do_open_model / do_open_motion：把已经拿到的路径交给既有的装载路径（open_model / open_motion
    //     命令的**唯一**实现 —— 导入那一项的扩展名分支也调它们，两条路共用）。
    bool load_project(const std::string& path, std::string* error,
                      const std::string& profile_override = std::string());
    AppOutcome do_open_model(const std::string& resolved, const std::string& action,
                             std::vector<std::string> notes);
    AppOutcome do_open_motion(const std::string& resolved, const std::string& action,
                              std::vector<std::string> notes);
    // 文件对话框的结论 -> 命令结论（点名文本去掉 [FAIL] 前缀：日志行自己带，不然一条日志里两个 [FAIL]）。
    AppOutcome dialog_outcome(const char* command, const std::string& action,
                              const struct FileDialogResult& answer);
    // 保存工程对话框的默认文件名（从会话来的一个**人读**建议，不是真值）。
    std::string suggested_project_name() const;
    // ★ 票 05 ★ 导出那条路的三个私有件（都只有一处实现）：
    //   * do_export_baked_vmd —— 命令的**唯一**实现（路径已经拿到了；对话框那一层在 export_baked_vmd 里）；
    //   * suggested_export_name —— 导出对话框的默认文件名（<模型文件主干>_baked.vmd，人读建议）；
    //   * export_parameters —— 会话状态 -> 交给算子的那一批参数（**唯一**一份映射：profile/substeps/
    //     起始帧/末帧/physics 都在这里决定；票面与文档读的就是它拼出来的那一行）。
    AppOutcome do_export_baked_vmd(const std::string& resolved, const std::string& action,
                                   std::vector<std::string> notes);
    std::string suggested_export_name() const;
    // 编辑（撤销/重做）让帧缓存与世界都作废了 ⇒ **同一帧重跑求值**（否则上传的是编辑前的字节）。
    // 目标帧不在活范围里时停在起始帧，并把这件事写进结论的消息（**点名**，不静默）。
    void reevaluate_after_edit(AppOutcome* outcome);
    void fill_upload(AppOutcome* outcome);
    // 把 GizmoSession 那一次 op 的账搬进结论（改数 / 打键 / 拖拽收尾共用**这一份**）。
    void fill_edit(AppOutcome* outcome, const GizmoOpResult& result);
    // ★ 票 03：选择落地的**唯一**一份结论拼写 ★ —— 大纲点行（select_bone）/ 视口拾取（pick）/
    // select: op 三条路都从这里出去（同一个 selected_bone、同一句话的形状、同一条命令日志）。
    // extra 是"这条路多出来的那点证据"（例如拾取的像素与命中判据），拼在点名文本后面。
    AppOutcome select_index(int index, const char* command, const std::string& action,
                            const std::string& extra);
    AppPose read_pose();
    // ★ 票 11：「关于」要显示的那段话（**唯一**一份拼写）。四样必须够得着：版本（= MMDM_VERSION，
    //   与 --version 同源）/ Qt build+runtime / 平台 / **许可与源码获取路径**（ADR-0005 的义务：
    //   便携包 licenses/ 那一套）。逐项判据（缺一项 ⇒ 红）在 tests/test_67_help_is_visible.py。
    std::string about_text();
    // 物理状态那**一句**（现读 profile / 来源 / physics / substeps + 这一帧推进了没有）：
    // 关于文本与 help_about 的 message 共用**同一份拼写**（票 09 的判据读的就是 message 里那几格）。
    std::string physics_state_text();
    // 视口像素的宽高比（**唯一**一份：装配与拾取都用它；0x0 ⇒ 0）。
    float viewport_aspect() const {
        return viewport_size_known() ? static_cast<float>(viewport_width_) / static_cast<float>(viewport_height_)
                                     : 0.0f;
    }
    // ★ 票 10：三条手势命令与控件那条鼠标路的**共用件**（唯一一处）：
    //   * 前置检查（没有会话 / 像素 0x0）⇒ 点名拒绝；
    //   * 调 gui/editor_camera.h 的那一个手势（数学只有一份）；
    //   * 把账收进结论（AppView + 会话级编辑数据没被碰过的字据）；
    //   * 重新装配（**新相机**那一份要上传的字节）—— 于是"画面跟着相机动"不是一句话。
    // ① 导航的前置（有会话 + 像素非零）⇒ true；否则把**点名**的拒绝填进 outcome 并返回 false；
    bool view_gesture_ready(AppOutcome* outcome, const std::string& what);
    // ② 播种：没导航过（或刚"对齐会话相机"）⇒ 从**会话相机此刻那一帧**播种（第一下不跳变）；
    //    已经在导航 ⇒ 接着用当前编辑器状态。**唯一**一处播种（三条命令与鼠标路都走它）。
    EditorCamera editor_camera_seeded();
    // ③ 把一个**已经算好的**手势收进结论 + 重新装配（三条手势命令与鼠标路共用；唯一一处拼写）。
    AppOutcome apply_view_gesture(AppOutcome* outcome, const EditorCameraStep& step,
                                  const std::string& phase, const std::string& button);
    // 选中的那根骨（会话里那一份；没有 ⇒ -1 / ""）。
    int selected_bone_index() const;
    std::string selected_bone_name() const;

    std::unique_ptr<TimelineSession> session_;
    // ★ 票 03：拾取 / 拖拽 / 面板改数那个会话。它**不持有**会话 —— 它借用上面那一份 session_
    //（gizmo_.adopt(*session_, ...)）★。于是窗口里只有**一份** TimelineSession / 一份 Scene。
    GizmoSession gizmo_;
    // ★★ 票 09：这一次运行要用的 profile ★★（--profile 钉的就是它）
    //   * profile_choice_  —— 装载用的那一个（"none" = 纯 FK/IK；默认 kAppSessionProfileDefault）；
    //   * physics_profile_ —— "切回物理"时用哪一个（= profile_choice_，除非它是 "none" ⇒ 用默认）。
    // 会话**此刻**在用哪一个：现读 session_->meta().profile（本类**不存**第二份）。
    std::string profile_choice_;
    std::string physics_profile_;
    std::string model_path_;          // 已打开的模型（相对/绝对都原样留着）
    std::string motion_path_;         // 已打开的动作（"" = 没有）
    // ★ 票 02 ★ 会话是从哪个工程文件开的（"" = 不是 / 这一轮还没存过）。
    // 它是"存回同一个文件"的建议与诊断，不是会话状态的第二份真值（状态一律现读 session_）。
    std::string project_path_;
    // ★ 票 02 ★ load_project() 的**诊断**回显（装载那一次现填；不是会话状态的第二份真值）：
    // 工程文件的 format / 模型引用原文 / "游标落在哪一帧"那一句人话。
    std::string project_format_note_;
    std::string project_reference_note_;
    std::string project_frame_note_;
    // ★ 票 03：**没有** selected_bone_ / selected_bone_name_ 这两格 ★
    // 选择状态只有一份，住在 GizmoSession::selection_（拾取与大纲点行改的都是它）——
    // 这里再存一份就是"两处必然漂"的第二种形状。
    // ★★ 票 10：控件那条鼠标路的**拖拽锚点** ★★
    //
    // 导航的位移 = 相邻两次事件的**差**（像真鼠标一样）。锚点必须住在**会话**这一层：
    // 控件只报"这一次事件的像素是多少"，"上一次是多少"是命令那一侧的事实（于是无头 op 与真鼠标
    // 走的是**同一条**位移换算；而 orbit:<dx>,<dy> 这种 op 直接把位移给出来，与它同一条数学）。
    // 它**不是**"相机的一份拷贝"：只有像素与"哪一次拖拽"这两件事。
    struct ViewNavigationDrag {
        bool active = false;
        ViewPointerButton button = ViewPointerButton::Other;
        float x = 0.0f, y = 0.0f;
    } nav_drag_;
    // ★ 票 04：视口的真控件像素（调用方交进来的那一对；0x0 = 还没交过）★
    int viewport_width_ = 0;
    int viewport_height_ = 0;
    // ★★ 票 12：两个**由调用方（MainWindow）装**的钩子 + 一格"导出在跑" ★★
    //   * export_progress_callback_ —— 进度往哪去（在**主线程**上被调；没人装 = 不产生事件）；
    //   * pump_ —— 等工作线程的时候"替我把事件循环转一圈"（没人装 = 退化成 2ms 一次的等待，
    //     仍然**不**在 UI 线程上跑算子）；
    //   * export_in_progress_ —— 只由 **UI 线程**写与读（导出命令自己就在 UI 线程上跑 ⇒
    //     重入的那一次也在 UI 线程上，不需要锁；工作线程一个字节都不碰它）。
    ExportProgressCallback export_progress_callback_;
    std::function<void()> pump_;
    bool export_in_progress_ = false;
    AppViewFlags views_;
    std::string last_error_;
    FileDialogAnswers dialogs_;
    std::vector<std::string> log_;    // **只追加**的命令日志（探针数行数用的就是它）
};

}  // namespace gui
}  // namespace mmdm
