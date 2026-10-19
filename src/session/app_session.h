#pragma once

#include "operators/interaction_context.h"   // 借出去的那份上下文（那几格只有一处摆）+ 那两个不透明标记
#include "session/file_dialogs.h"    // 对话框那一族的两个类型 + "问人要一个路径"那一半的签名
#include "session/gizmo_session.h"
#include "session/timeline.h"          // TimelineSession（装载 / 逐帧求值 / 撤销栈）+ UndoOutcome
#include "session/viewport_scene.h"    // ViewportScene（"要上传的那批字节"）+ build_viewport_scene_from_session

#include <atomic>
#include <cstddef>
#include <functional>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class SessionBorrow;   // 那条借条（session/session_borrow.h）：这里只持有它，定义在别处
struct SessionLibraryDoor;   // 会话操作那一族唯一的门（session/session_action_door_internal.h）

//   对话框那一族的两个类型与那个 kind 闭集住 session/file_dialogs.h（与窗口无关的那一半）；
//   "问人"那一半住界面层（gui/file_dialogs.cpp）。那个头文件反过来要用这个头文件里的
//   FileDialogAnswers（注入队列的唯一入口），所以上面那个头文件里对它只前向声明。
extern const char* const kAppSessionProfileDefault;

//   一行菜单项**是谁的事** —— 界面层那张表的第一列，三类也只有三类：
//
//     * Operator —— 落点是一个**算子**（名字就是 command）：界面层只把名字与参数递过去，判定与
//       实现都住在算子那一侧。**能指向算子就指向算子**；
//     * Script   —— 落点是一条**内置脚本**入口（名字就是 command）：一条动作要串几步、要按输入
//       选路、要问一句时落到它（那些事一条算子说不清）；
//     * Window   —— 窗口自己的事（面板开关、帮助、退出、视角）：它不碰会话，也不经过算子。
enum class AppActionLanding { Operator, Script, Window };

//   这一行递给落点的那个实参**从哪来**（按算子声明里的顺序，一个参数一格）：
//
//     * Literal —— 字面值写在 value 里（单选那一族：预览那两格的值就写在声明里）；
//     * Path    —— 窗口向用户要一个路径（走那个**唯一**的入口：注入队列 / 真对话框）；
//     * Frame   —— 会话此刻站着的那一帧（现读，不缓存）。
enum class AppArgFrom { Literal, Path, Frame };

struct AppActionArg {
    const char* name;                       // 参数名（与算子声明里的名字逐字相同）
    AppArgFrom from = AppArgFrom::Literal;  // 这个值从哪来
    const char* value = "";                 // from == Literal 时的那个值
};

struct AppAction {
    const char* name;        // 稳定名（= QAction::objectName）
    const char* menu;        // 所属菜单的 objectName（mmdm_menu_file / _edit / _view / _help）
    const char* label;       // 显示文本（中文；不留占位后缀）
    AppActionLanding landing; // 这一行是谁的事（唯一一份说法）
    const char* command;     // 落点的**稳定名**（算子名 / 内置脚本名 / 窗口处理名）
    int ticket;              // 0 = 已实现；非 0 = 留给将来（触发时**点名拒绝**，不是死项）
    bool separator_before;   // 这一项之前加一条分隔线（File 的「退出」）
    const char* what;        // 人话（报告里点名用）
    //   递给落点的实参：空 = 这一行不收参数。值与脚本 / 端口给的是同一格，于是"人点一下"与
    //   "agent 发一条"落到的是同一条算子入口，不是两条。
    std::vector<AppActionArg> args;
};

const std::vector<AppAction>& app_actions();
const AppAction* find_app_action(const std::string& name);
std::string not_implemented_text(const AppAction& action);

//   「算子交回来的那几行 -> 人读的一句结论」**唯一**一处读法：判否时那一行才是结论（[FAIL] 先取，
//   否则取最后一行并去掉标记前缀）。菜单那一行的两个落点与这一族命令问的是同一句。
std::string one_line_verdict(const std::vector<std::string>& lines);

//   View 菜单上那些**面板开关**。它们动的是「窗口上亮不亮某个面板」，**不是**会话 —— 所以它们
//   不在 app_actions()（那份清单是「会话上可调用的动作」，命令日志与撤销都按它记账）。窗口探针
//   那条 trigger: 因此要认它们：一份**短的**声明，不是第二份动作表。
struct PanelToggle {
    const char* name;   // 稳定名（= QAction::objectName）
    const char* menu;   // 所属菜单的 objectName
};
const std::vector<PanelToggle>& panel_toggles();
const PanelToggle* find_panel_toggle(const std::string& name);


//   窗口上哪几格亮着：会话替窗口记着，界面层每一条命令之后照着它显隐（apply_view_flags）。
struct AppViewFlags {
    bool viewport = true;
    bool timeline = true;
    bool panels = true;
    bool console = false;
};

//   算子的闭集与分派读的是这一份表，于是"这一段文本翻哪一格"只有一处。
enum class AppPanel { Viewport, Timeline, Panels, Console };
const char* app_panel_name(AppPanel panel);
bool app_panel_from_name(const std::string& name, AppPanel* out);
std::string app_panel_names_text(const std::string& separator);

struct AppState {
    bool has_session = false;          // 有没有会话（装载过模型）
    bool has_model = false;
    bool has_motion = false;
    std::string model_path;            // 原样回显（相对路径就是相对路径）
    std::string motion_path;
    std::string model_name;            // PMX 里的模型名
    int frame = -1;                    // 游标现在停在哪一帧（-1 = 还没求值过 / 没有会话）
    int world_frame = -1;              // 世界真的停在哪一帧（-1 = 世界还没建起来 / 编辑之后作废）。与游标分开报：游标可以在别的帧上，而"这一帧算过没有"不许被答成"世界就在这里"。
    int start_frame = 0;
    int end_frame = 0;                 // **活**末帧（Scene::timeline.end；编辑之后它会变）
    int load_end_frame = 0;            // 装载那一刻的末帧；编辑之后会与活末帧不同
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    int selected_bone = -1;
    std::string selected_bone_name;
    std::size_t bones = 0;             // 模型的骨数（选中骨的下标判据就是它）
    std::size_t account_lines = 0;     // 会话自己那本账现在有几行（现读；账的内容见下面 finish() 的分家）
    bool from_project = false;
    std::string project_path;
    std::string profile;
    std::string profile_origin;
    int substeps = 0;
    double step_seconds = 0.0;
    bool physics = false;
    //   此刻这一格：这个会话在看哪一份预览（kPreviewExport / kPreviewRealTime）。它是**会话状态**
    //   的一格，不是每次运行的一个参数：端口、脚本、状态栏与菜单读写的都是它，而它不跟工程走。
    //   初值是**导出预览**（会话自己的初值），只有一个真的有窗口的宿主会在自己启动时显式把它
    //   说成实时预览（the_host_starts_the_session_in）。
    std::string preview;
    //   这一跑用哪个渲染器：会话的一格，缺省由宿主说；它不进工程文件。
    std::string render_device;
    //   保存点：这份会话的**编辑数据**比上一次装载 / 上一次存盘成功时更靠后了没有。
    //   它是**现读**的一格（比较编辑数据的版本号与会话记下的那个存盘点），所以"看过"、"擦了帧"、
    //   "选了骨"都不算改动 —— 只有真的写到编辑数据的那些步算。
    bool dirty = false;
};

struct AppPose {
    bool ok = false;             // 有一个选中的骨，而且现读出来了
    int frame = 0;
    int bone = -1;
    std::string bone_name;
    double tx = 0.0, ty = 0.0, tz = 0.0;
    double rx = 0.0, ry = 0.0, rz = 0.0, rw = 1.0;
    std::string problem;         // 非空 = 现读不出来的点名（"未选中骨"也走它）
    std::vector<std::pair<std::string, double>> components() const;
};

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
    std::string digest;
};

struct AppView {
    bool attempted = false;        // 这一次真的动过"看的方式"（导航 / 对齐 / 把它交给控件）
    bool changed = false;          // 相机真的变了（到界且没动 = false，但 clamped 会说出来）
    bool handled = false;          // 这一次事件被导航**吃了**（中键 / Shift+中键 / 滚轮）
    std::string gesture;           // "orbit" / "pan" / "zoom" / "align" / "select" / "none"
    std::string phase;             // "press" / "drag" / "release" / "wheel"（命令形态是 "-"）
    std::string button;            // "left" / "middle" / "right" / "other"
    float dx = 0.0f, dy = 0.0f;    // 喂进来的像素位移（orbit / pan）
    int steps = 0;                 // 喂进来的滚轮格数（zoom）
    bool clamped = false;          // 到界了（夹取 + 点名；**不许**静默夹取）
    std::string clamp;             // "pitch" / "distance-near" / "distance-far" / ""
    std::string clamp_text;        // 到界的人话（探针原样打出来）
};

// 与 AppPhysics 同形：每一格都是**现读**（不是缓存的一份），探针的 [NAV] 行读它 ——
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

struct AppExportProgress {
    bool frame_kind = true;
    long long done = 0;
    long long total = 0;
    std::string stage;
    long long step = 0;
    long long steps = 0;
};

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

// 点名要的证据：这份动作**此刻**编码出来的产物字节数 / sha256。
// 常规答案里一格都不带 —— 没被点名时它们**缺席**（是没有，不是空串，更不是上一次的旧值）。
// 编辑数据那 64 位**不在这里**：它是另一条点名请求（digest）的事，由摘要算子算。
struct AppEvidence {
    bool has_session = false;
    bool product_ok = false;         // 产物那一半答得出来（false ⇒ problem 非空，这一半没有值）
    std::size_t product_bytes = 0;
    std::string product_sha256;
    std::string problem;
};

// 点名要的摘要：这一请求算出来的那 64 位**内容摘要**，以及它属于哪个作用域。
// 常规答案里一格都不带 —— 没被点名时它们**缺席**（是没有，不是空串，更不是上一次的旧值）。
struct AppDigest {
    bool has_session = false;
    std::string scope;      // 作用域取值：session/content_digest.h 那一份闭集里的一个
    std::string value;      // 那 64 位 hex（"" = 这一份没算出来）
    int frame = -1;         // 这一份是关于哪一帧的（-1 = 这个作用域与"某一帧"无关，或没算出来）
    std::string problem;    // 非空 ⇒ 没算出来（具名）
};

// 点名要的外观：要上传的那批字节的**身份**与形状，以及（点名要它时）它的**内容摘要**。
// 它是**每一帧一份**的读数，不是会话状态的一部分 —— 谁要画、谁要报，谁才付这笔钱。
struct AppAppearance {
    bool has_session = false;
    bool attempted = false;          // 这一份真的走到"装一批字节出来"那一步（没有会话/没有模型 ⇒ false）
    bool ok = false;
    int frame = 0;
    std::size_t vertices = 0;
    std::size_t indices = 0;
    //   这一批的**身份**（帧号 + 起始帧 + 预览态 + 会话侧序号 + 编辑版本号 + 条数）。
    //   "" = 这一份没装配出来。它不是内容摘要：不同的字节可以给出同一个身份。
    std::string identity;
    //   **点名才算**的内容摘要：那批要上传的字节的 sha256。装配自己不算它，
    //   这一份被点名要了才现算（同一份喂法，与摘要算子的 viewport_batch 逐位相同）。
    std::string batch_sha256;
    std::string problem;             // 非空 ⇒ ok=false（点名）
};

struct AppOutcome {
    bool ok = false;
    std::string action;      // 触发它的**动作**稳定名（命令直调时 = 命令名）
    std::string command;     // 命令稳定名（new_project / open_model / set_frame / undo / …）
    std::string status;      // "ok" / "refused" / "not-implemented"
    std::string message;     // 点名文本 / 人话（ok 的时候也有一条）
    std::string log_line;    // 追加进命令日志的**恰好一行**（[OK] / [FAIL] 前缀 + state_text()）
    //   这一下**把窗口关掉**吗（退出那条流程的判定）：菜单那一下据此调 qApp->quit()，关窗那一下据此
    //   accept / ignore 那个关闭事件。别的行一律 false —— 它是"窗口自己的事"那一类的结论，不是会话的一格。
    bool window_closes = false;
    std::vector<std::string> notes;
    std::string file_path;
    bool file_from_queue = false;    // 路径来自注入队列（真对话框那条路是 false）
    std::string file_source;         // 路径从哪来："queue" / "dialog" / "queue-exhausted" / "offscreen" / "cancel"
    AppState state;          // 命令跑完之后现读的会话状态
    AppViewFlags views;      // 视口/时间轴/面板 的显隐（View 菜单三项的结论）

    bool upload_attempted = false;
    bool upload_ok = false;
    std::string upload_error;          // 装配不出来的点名（非空 ⇒ upload_ok=false）
    //   要上传的那一批的**身份**（不是内容摘要）：读它的人问的是"窗口手里那份
    //   是不是刚交过去的那一批"。想确认"字节一模一样"的地方必须点名（per-buffer 那几枚）。
    std::string upload_identity;
    int upload_frame = 0;
    std::size_t upload_vertices = 0;   // 实例 0 的顶点数
    std::size_t upload_indices = 0;    // 实例 0 的索引数
    ViewportScene upload_scene;        // **要上传的那批字节**本身（控件直接收它）

    AppPose pose;

    bool edit_attempted = false;       // 这条命令真的走到了"写回"那一步
    bool edit_ok = false;
    bool edit_wrote = false;           // 编辑数据（Scene + 图）真的变了
    bool edit_bypassed = false;        // 变了但算子没跑 ⇒ 有人绕过了缝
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
    std::string edit_pose_before_sha256, edit_pose_after_sha256;   // 同一帧重算前后的姿态（"看得见"的字据）
    bool edit_upload_changed = false;  // 编辑之后要上传的那批字节变了没有

    bool pick_hit = false;
    int pick_bone = -1;
    std::string pick_bone_name;
    std::string pick_source;           // "bone" / "bounds"（未命中 = ""）
    double pick_t = -1.0;
    std::size_t pick_candidates = 0, pick_hits = 0;

    bool viewport_size_known = false;  // 调用方把尺寸交进来过（宽高都 > 0）
    int viewport_width = 0;
    int viewport_height = 0;
    std::size_t upload_records = 0;
    std::string upload_first_identity;
    std::string upload_last_identity;
    int upload_last_scene_frame = 0;
    std::size_t upload_last_vertex_bytes = 0;
    std::string upload_platform;       // 读账本时的平台名（offscreen / windows / …）
    int playback_ticks = 0;
    int playback_from_frame = 0;
    int playback_to_frame = 0;
    bool playback_widget_matches_session = false;

    AppView view_nav;
    GizmoSession::BonePixelProjection bone_pixel;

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
    AppExportProgressReport export_progress;
    bool export_cancelled = false;      // 这一次导出被取消了（盘上什么都没留下、撤销栈没动）
    long long export_cancel_frame = 0;  // 取消落在第几帧（1 起 = 已烘焙帧数；0 = 没取消）
    std::string product_summary;

    std::string help_payload;
    std::string help_kind;

    bool bones_dump_attempted = false;
    bool bones_dump_ok = false;
    int bones_dump_frame = -1;
    std::size_t bones_dump_bones = 0;
    std::string bones_dump_path;
    std::size_t bones_dump_bytes = 0;
    std::string bones_dump_sha256;
    std::string bones_dump_problem;   // 非空 ⇒ bones_dump_ok=false（点名）

    bool undo_attempted = false;
    std::size_t undo_depth_before = 0, undo_depth_after = 0;
    std::size_t undo_cursor_before = 0, undo_cursor_after = 0;
    std::string undo_label;
    std::size_t undo_deltas = 0;
    std::string undo_problem;          // 缝（恢复入口）那一条的 problem（算子拒绝时非空）
};

//   写回缝最近一次穿过它的那一笔（谁写的 / 写了没有 / 覆盖了哪几个分量）。
//
//   为什么它住在会话上、而不是留在那一份 AppOutcome 里：菜单上一行的落点搬到算子面之后，那一下的
//   结论由算子面从答案的文本与数据里拼（它看不见缝），于是"这一下穿过了写回缝、写它的是哪个算子"
//   这一格会在结论里**静默缺席**（读成"什么都没写"）。这一笔落在会话上，调用方按**世代号**取：
//   号没动 = 这一下没穿过缝，"没写"与"写了但读数掉了"于是分得开。
struct AppWriteBack {
    std::size_t generation = 0;        // 每真的走到写回那一步 +1（0 = 这个会话还没有穿过缝）
    bool attempted = false;
    bool wrote = false;
    bool bypassed = false;
    std::string operator_name;         // 缝交出去的算子名（motion_set_key / …）
    bool has_translation = false;
    bool has_rotation = false;
};

//   一条命令**带出来、而答案带不走**的那几笔：它自己那几行旁注（装载账 / 对话框那一行）、产物那一句
//   （"写到哪、多少字节、摘要是什么"）、导出这一段的**过程账**、问来的那条路径、以及写进账里的那一行。
//
//   为什么它们住在会话上：一条会话动作的答案只有**文本与数据**两半（算子层看得见的就是那两半），
//   所以这三笔在答案里必然缺席 —— 缺席会被读成"这一条命令什么都没带出来"。它们由 finish()（每条
//   命令的公共尾巴）一处写、按**世代号**取：号不动 = 这一条命令没带出这三笔（与 AppWriteBack 同形）。
//   于是窗口、命令行、控制端口与脚本读到的结论是同一份，窗口也不再有第二套拼法。
struct AppCarriedEvidence {
    long long generation = 0;                 // 每走完一条命令 +1（0 = 还没有命令走完）
    std::vector<std::string> notes;           // 这一条命令自己带出来的那几行
    std::string product_summary;              // 产物那一句（导出 / 落盘那一族才有）
    AppExportProgressReport export_progress;  // 导出这一段的现场（别的命令是空的）
    //   装载这一类**会话自己问人**问到的那条路径与它从哪来（结论里那三格）：路径由会话交出去时，
    //   这三格只有它说得出来。
    std::string file_path;
    std::string file_source;
    bool file_from_queue = false;
    //   这一条命令写进账里的那一行（[OK]/[FAIL] + 命令 + 结论 + 状态）。算子面的答案里那一行是
    //   "人读的那一句"（没有状态尾巴），所以"这一条命令的账行长什么样"也只有会话说得出来。
    std::string log_line;
    //   这一条命令的结论那一档（ok / refused / cancelled）：算子面的答案只分"跑过了"与"拒了"，
    //   "取消"那一档只有会话说得出来（它与"拒了"是两件事：一次取消是判定成立的一支）。
    std::string status;
    //   这一步是哪条手势、挪了多少、有没有夹到界：算子面只有文本与数据两半，带不走它。
    AppView view_nav;
};

// 真对话框会永远等下去（QFileDialog::exec 没人来点）。于是"路径从哪来"这件事有一个**唯一**的入口：
//   * 队列空了 ⇒ 拒绝，**不许静默当成「用户取消了」**（"点了没反应"会看起来像绿）；
class FileDialogAnswers {
public:
    FileDialogAnswers();                       // 从环境变量读一次（进程启动时就在）
    bool armed() const { return armed_; }
    std::size_t remaining() const { return queue_.size() - taken_; }
    std::size_t total() const { return queue_.size(); }
    const std::string& raw() const { return raw_; }
    //   队列里的**下一个答复**（原样一个字符串）。"驱动方喂了什么"全仓只有这一条队列：要一个路径
    //   那条路与问一句那条路都从这里取，所以一个前端要喂的答案只有一个来源。
    //   label 是那一条路在报告行里的自称（谁在取这一格答复）；队列空了、或没人喂过 = **具名拒绝**
    //   （什么都不做）—— 不许静默当成"对方什么都没说"。
    bool next_answer(const std::string& label, const std::string& what, std::string* answer,
                     std::string* note, std::string* error);

private:
    bool armed_ = false;
    std::string raw_;
    std::vector<std::string> queue_;
    std::size_t taken_ = 0;
};

//   界面层的读数与那一半实现：会话库不链 Qt ⇒ 这几样自己问不到，由**宿主**在构造会话时交进来。
//   缺省那一份 = 没有界面层的宿主：那几格空着，要问人一个路径时给一句具名拒绝。
//
//   ① usage_text：用法文本 —— 界面层的声明表渲染出来的那一份（gui/usage_text.cpp，与 --help 逐字同一份）。
//   ② about_environment_lines：关于框里那两行界面层读数（Qt 编译期 / 运行期版本与平台名）。
//   ③ ask_a_path：问人要一个路径那一半（真对话框 / 无头平台上那几句具名拒绝）—— 界面层的实现
//      （gui/file_dialogs.cpp 的 ask_file），注入队列那一半住本库（FileDialogAnswers）。
//
//   这里**没有**"眼前有没有一个真窗口"那一格，也没有平台名：会话里没有"窗口"这个概念 —— 那一格
//   属于**宿主**（谁在问、谁答得出），不属于会话。会话交出去的那几份文档因此逐字与"谁在问它"无关；
//   一个真的有窗口的宿主在**自己启动时**显式说一次"这个会话跑实时预览"（gui/shell.cpp），没有窗口
//   的宿主什么都不说（会话自己的初值就是导出预览）。平台名那一格跟着它一起收掉了：谁要报它谁自己读
//   （上传账本那条读数把它当**参数**交进来 —— 读平台名的是界面层自己）。
struct HostFacts {
    std::function<std::string()> usage_text;
    std::function<std::string()> about_environment_lines;
    AskAPerson ask_a_path;
};

//   会话本身**就是**交互上下文里那一格（mmdm::SessionMarker）：那一格是算子层的不透明标记，而这一
//   个类是实现 —— 算子实现静态向下转换拿回它。于是"这个前端有没有能动的会话"在类型上就是那一格
//   是不是空，不需要谁按名字去认。
class AppSession : public mmdm::SessionMarker {
public:
    //   宿主把界面层那几样读数与那一半实现交进来（HostFacts 的注释逐格说清是谁的、将来哪一格会动）。
    //   缺省那一份 = 没有界面层的宿主。
    explicit AppSession(HostFacts host = HostFacts());
    ~AppSession();

    //   一行菜单项要一个路径时问的就是这里（"要哪种文件 / 默认文件名 / 提示语"只有这一处拼）；
    //   行的声明只说"这个参数来自用户"，答案由这一个入口给（注入队列 / 真对话框）。
    FileDialogResult ask_the_user_for_a_path(FileDialogKind kind);
    //   「会话来源」那份参数组解析出来的请求 -> 开一个会话（工程装载那条走它自己的入口）。
    //   命令行的脚本入口用它：所以那十项参数在这个入口里**真的有效果**（收下却不用就是静默忽略）。
    AppOutcome open_request(const TimelineRequest& request, const std::string& action = std::string());
    using ExportProgressCallback = std::function<void(const AppExportProgress &)>;
    void set_export_progress_callback(ExportProgressCallback callback);
    void set_event_loop_pump(std::function<void()> pump);
    bool export_in_progress() const { return export_in_progress_; }
    //   取消长活（导出）的**唯一**入口：任意线程都可以置这个旗标（窗口里那个取消控件，以及控制端口那条
    //   kill 走的就是这里）。正在跑的那一次导出在**进度边界**上查它；没有导出在跑时置它不会影响下一次
    //   导出 —— 每一次导出在起步时清一次旗标。
    void request_export_cancel();
    void carry_session_log(AppOutcome &outcome);
    //   ---- 手势解释器（宿主面；切割线的**唯一**具名例外 —— 视口里按下 / 拖动 / 抬起是**输入**，
    //   不是能力：它的产物（打键、IK 接管）本来就是算子）----
    AppOutcome mouse_op(const GizmoOp& op, const std::string& action = std::string());
    //   ---- 视图状态（宿主面）----
    //   鼠标那条输入路：按下 / 拖动 / 滚轮是输入，不是能力，所以它留在公共面上；改相机与改面板
    //   那两条是会话操作（声明表里 move_camera / toggle_panel 两行的实现），已经搬到私有那一侧。
    AppOutcome navigate_view(const ViewNavigationEvent& event, const std::string& action = std::string());
    //   ---- 记账（宿主面）----
    //   这一族写的是**账**，不是会话：每一条恰好写一行（进前端记录），会话的编辑数据一个字节都不动。
    //   名字以 note_ 开头，于是"这一条改会话还是只记一笔"读名字就分得开；它们也不是会话操作 ——
    //   会话那一族只有一份声明表（session/session_decls.h），表里没有它们。
    AppOutcome note_refusal(const std::string& command, const std::string& action, const std::string& message);
    AppOutcome note_bone_pixel(int bone, const std::string& action = std::string());
    AppOutcome note_help_usage(const std::string& action = std::string());
    AppOutcome note_help_about(const std::string& action = std::string());
    //   退出那条流程的**账**：它是窗口自己的事（会话的数据一个字节都不动），所以这一行落在前端记录里。
    //   closes = 这一下真的把窗口关掉（false = 流程走到最后窗口留下）；note = 这一支的具名读数
    //   （有没有未保存的改动 / 问了一次没有 / 走到哪一支）。**谁问、谁选路**住界面层那一侧（session_executor）。
    AppOutcome note_quit(bool closes, const std::string& note, const std::string& action = std::string());

    AppState state() const;
    AppPhysics physics();
    //   证据只有被点名时才产生：这两条是**同一次**计算的两种用法 —— 探针直接读 evidence()，
    //   算子那条路走 evidence_command()（它把读数交给调用方，好让它进那条命令自己的答案）。
    AppEvidence evidence();
    AppOutcome evidence_command(AppEvidence* reading, const std::string& action = std::string());
    //   外观同理：只有被点名时才装配。算子那条路走 appearance_command()（读数进那一条命令自己的
    //   答案），窗口那条路（要画的那一份）与探针那条路（要报的那一份）走 name_the_appearance()。
    AppAppearance appearance();
    AppOutcome appearance_command(AppAppearance* reading, const std::string& action = std::string());
    //   摘要同理：只有被点名时才由**摘要算子**算（本仓唯一按请求算内容摘要的地方）。
    //   这条算子**自己不算摘要** —— 绕过算子直接调 edit_digest_now() 就是第二条缝。它只把声明里那
    //   四格原样交给算子，再把算子交回来的那 64 位放进这一条命令自己的答案里。
    AppOutcome digest_command(const std::string& scope, const std::string& frame,
                              const std::string& start_frame, const std::string& preview,
                              AppDigest* reading, const std::string& action = std::string());
    void name_the_appearance(AppOutcome* outcome);
    AppViewCamera view_camera() const;
    void set_profile(const std::string& name);
    const std::string& profile_choice() const { return profile_choice_; }
    //   会话此刻跑哪一份预览（**这一格**本身）。端口 / 脚本 / 状态栏 / 菜单读写的都是它。
    const std::string& preview_cell() const { return preview_; }
    //   这一跑用哪个渲染器那一格（**这一格**本身）：render_frame 没点名 --device 时读它。
    const std::string& render_device_cell() const { return render_device_; }
    //   宿主在**自己启动时**显式说的那一句：这个会话跑哪一份预览，而且这就是它此后每一次开新会话
    //   （装载 / 新工程 / 开工程）回到的那一份初值。会话自己的初值是**导出预览**（会话里没有"窗口"
    //   这个概念），所以"眼前有一个真的、画得出来的窗口 ⇒ 实时预览"这条结论只住在界面层：那里在
    //   窗口造好之后说这一次。认识的名字之外一律不接受（与 set_preview 同一个闭集）。
    void the_host_starts_the_session_in(const std::string& preview);
    //   同一族的另一句（也是宿主在**自己启动时**说的）：这一台宿主用哪个渲染器。会话自己的初值是 cpu，
    //   窗口那一跑说 gpu（只有当这一版真的带得动它、此刻也起得来时那一格才落下去），命令行那一跑说 cpu。
    //   兑现不了的名字什么都不改 —— 这一格留在原处，而不是落到一格认不出来的值上。
    void the_host_draws_with(const std::string& render_device);
    //   宿主交给会话的那两格「这个前端是谁」：交互上下文里那一位**不透明的宿主标记**（要真窗口的
    //   算子问它；没有窗口的宿主交 nullptr），与这一台宿主答这一族时自称的名字（surface —— "谁在问"
    //   那一格，拒绝与那份文档都读它）。两台宿主各交一次，会话自己不当第二个来源。
    void use_the_host(mmdm::HostMarker* host, std::string surface);
    //   一次算子调用借的那份交互上下文：**两条路（脚本那条与 invoke 那条）都借这里** —— 宿主给出的
    //   那一份会话访问就架在这条借条上（界面层那些前端各自那一份绑条借的是同一个地方）。
    //   摆在上下文里的每一格仍然只有一处代码（session/session_borrow.cpp）—— 这里只是会话自己那条
    //   借条（它带着 use_the_host 交进来的那两格）。这一台没有会话时那一格空着：算子自己的上下文
    //   规则据此具名拒绝。
    void borrow_interaction_context(const std::string& operator_name, mmdm::InteractionContext* context);
    //   实时预览那一侧的**常驻那一拍**：世界按节拍再走一帧的物理量（不推播放头、不换世界帧号、不重置）。
    //   返回 true = 这一拍真的走了世界。**播放中不轮到它**：推帧那一半（时间轴面板的同一滴答）本身
    //   已经把那一帧的物理量带上了，两件在同一拍里绝不并行。导出预览下没有它。
    bool resident_world_beat();
    //   这一会话此刻该不该有那个常驻循环：这一格是实时预览、有会话、而且世界正站在游标那一帧上
    //   （没有会话 / 没有模型 / 没有物理世界 ⇒ 没有循环）。窗口可见不可见那一半由窗口自己说 ——
    //   它是窗口的事，会话看不见自己被最小化。
    bool resident_loop_wanted() const;
    std::string state_text() const;
    //   会话账那一列：会话记下**自己发生过什么** —— 真的动了会话的动作各一行。**只追加**，
    //   永不倒回（探针与控制端口的"这一次长了多少行"都是拿它的**计数差**算的）。
    //   谁在读：控制端口 run 答案里那一段切片（这一次执行新增的那几行），以及控制台那一笔收尾。
    //   新面没有整份账的读者 —— 脚本侧只有状态文档里那一格计数（account_lines）。
    const std::vector<std::string>& session_account() const { return account_; }
    //   前端记录那一列：这一跑里**这个前端**做了什么。前端自己的事（面板开关、帮助、视角、
    //   控制台那一笔执行账、探针那份上传账、点名才给的读数…）与**被拒的那一次**都在这里，
    //   不在会话账上 —— 账上那一行说的是会话真的发生过什么。
    const std::vector<std::string>& front_end_record() const { return record_; }
    AppViewFlags views() const { return views_; }
    bool has_session() const { return session_ != nullptr; }
    TimelineSession* timeline_session() { return session_.get(); }
    //   写回缝最近那一笔（见 AppWriteBack 那一处的理由）：调用方比 generation 才知道是不是**这一次**
    //   穿过的缝，不许把它读成"这一刻是谁写的"。
    const AppWriteBack& last_write_back() const { return write_back_; }
    //   上一条命令带出来的那三笔（见 AppCarriedEvidence 那一处的理由）：按 generation 取，
    //   号没动就是"这一条命令没带出来"。
    const AppCarriedEvidence& carried_evidence() const { return carried_; }
    GizmoSession& gizmo() { return gizmo_; }
    const GizmoSession& gizmo() const { return gizmo_; }
    AppPose selected_pose();
    void set_viewport_size(int width, int height);
    int viewport_width() const { return viewport_width_; }
    int viewport_height() const { return viewport_height_; }
    bool viewport_size_known() const { return viewport_width_ > 0 && viewport_height_ > 0; }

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

    AppOutcome note_viewport_assembly(const std::string& action = std::string());

    //   时间轴控件自己跑完的那几拍。控件推帧那条路（实时预览的骨架）不在这条切割线里；这一条只把
    //   控件跑了几拍记下来，自己不改会话的任何一格 ⇒ 这一笔落在**前端记录**里，不在会话账上。
    AppOutcome note_playback(int ticks, int from_frame, int to_frame, int session_frame,
                             const std::string& action = std::string());

    //   控制台那一次执行的**账**。它不是会话上的动作（那些是脚本自己在会话上跑的那些），
    //   但每一次执行都要在命令日志里留下**恰好一行** —— 否则「每条 op 恰好一行」那条契约有洞。
    //   结论与点名文本由调用方给（那是执行器的文本，接口文本，英文）。
    AppOutcome note_console(const std::string& code, const std::string& verdict, bool ok,
                            const std::string& action = std::string());

    //   platform = 读这份账本那一侧的平台名（"offscreen" / "windows" / …）：它是**界面层的事实**
    //   （读平台名的是那里），所以它当参数交进来 —— 会话库不链 Qt，也不自己问平台。空串 = 调用方
    //   那边没有界面层那一层（没有窗口 ⇒ 这份账本读不出来，具名拒绝）。
    AppOutcome note_viewport_ledger(std::size_t uploads, const std::string& first_identity,
                                    const std::string& last_identity, int last_scene_frame,
                                    std::size_t last_vertex_bytes, const std::string& platform,
                                    const std::string& action = std::string());

    const std::string& last_error() const { return last_error_; }
    FileDialogAnswers& dialogs() { return dialogs_; }
    const std::string& project_path() const { return project_path_; }

    //   一次编辑之后的**收尾**：活范围重算 + 帧缓存与世界作废（TimelineSession::refresh_after_edit，
    //   窗口那几条编辑路在 seam 之后各自调它），然后站在活范围里的那一帧上重新求值。
    //
    //   窗口那几条编辑路走 GizmoSession，所以它们各做各的；**控制端口那条 invoke 路**直接调算子，
    //   于是它要的是这**同一个**收尾 —— 不重算的话，同一帧读出来还是编辑前的字节（视图、dump 与
    //   烘焙读的都是它），撤销栈上那一格也留着编辑前的世界。
    //   它**不记命令日志**：这不是会话上的动作，是执行那一侧的收尾。返回非空 = 那一句点名。
    std::string refresh_after_edit();

private:
    //   会话操作那一族（改编辑数据 / 选择 / 游标 / 撤销栈 / 预览 / 工程）**不在这扇公共面上**：它们是声明表
    //   （session/session_decls.h）里 kind=Action 的那十八行，而每一行只被自己那一条实现调用
    //   （session/session_rows.cpp）—— 窗口、端口与脚本都够不到它们，因为"够不到"由编译器说，不由注释说。
    //
    //   这扇门只有一处：这个类把 SessionLibraryDoor 认作朋友，它的定义住
    //   session/session_action_door_internal.h（带会话库的守卫，库外 include 编不过）。于是外面写一句
    //   session.set_frame(3) 就是一次编译错误；要再多一个够得到它们的地方，就得在这份头里再写一行
    //   friend —— 那是审计时一眼看得见的一行，而不是藏在某个 .cpp 里的一句私情。
    friend struct SessionLibraryDoor;
    //   行序就是声明表里的行序（新增一条会话操作 = 表里加一行 + 这一行 + 门里那一条转发）。
    AppOutcome new_project(const std::string& action = std::string());
    AppOutcome open_model(const std::string& path, const std::string& action = std::string());
    AppOutcome open_motion(const std::string& path, const std::string& action = std::string());
    AppOutcome open_project(const std::string& path, const std::string& action = std::string());
    AppOutcome save_project(const std::string& path, const std::string& action = std::string());
    AppOutcome export_baked_vmd(const std::string& path, const std::string& action = std::string());
    //   写这个会话此刻站在那一帧的每骨世界矩阵（与无头那条路同一批字段、同一份数值格式）。
    //   model_pin = 交互那条路上那根**钉子**：点名了就必须是**这个会话此刻那个模型**（省略 = 用它），
    //   对不上具名拒绝、一个字节都不写。这一份事实只有这里看得见（这个会话是从哪个模型文件装起来的）。
    AppOutcome dump_bones(const std::string& path, const std::string& action = std::string(),
                          const std::string& model_pin = std::string());
    AppOutcome set_frame(int frame, const std::string& action = std::string());
    AppOutcome select_bone(int index, const std::string& action = std::string());
    AppOutcome pick(float px, float py, const std::string& action = std::string());
    AppOutcome select_model(const std::string& action = std::string());
    AppOutcome edit_pose(const std::string& component, double value, const std::string& action = std::string());
    AppOutcome keypose(const std::string& bone_name, int frame, const std::string& action = std::string());
    AppOutcome undo(const std::string& action = std::string());
    AppOutcome redo(const std::string& action = std::string());
    //   切这一格：一条**设值**的命令（不是取反）。不认识的名字点名拒绝、什么都不做、不退回缺省。
    //   切换不算一次编辑：不进撤销栈、不改脏、也不跟工程走（重新装载回缺省）。
    AppOutcome set_preview(const std::string& name, const std::string& action = std::string());
    //   设这一格（不是取反，与 set_preview 同形）：名字在闭集里**且**这一版兑现得了才落下去，
    //   否则点名拒绝、什么都不做、不退回缺省。兑现不了 = 这一版没有那个渲染器，或它此刻起不来。
    AppOutcome set_render_device(const std::string& name, const std::string& action = std::string());
    //   重置物理：在当前帧重新播种（丢弃历史）、接着往下走。它**不是**一次编辑（不进撤销栈、不改脏、
    //   动作的字节与摘要一个字节不变）、**不动帧号**，而且**只在实时预览下做事** —— 导出预览下点名拒绝
    //   （那条路上每一次"要世界的读"都是从起始帧重放，没有一份留有历史的世界可重置）。
    AppOutcome reset_physics(const std::string& action = std::string());
    AppOutcome toggle_physics(const std::string& action = std::string());
    //   move_camera 是四条手势的一处分派，四个 *_view 是它自己的分支（只看的方式，不看编辑数据）。
    AppOutcome move_camera(EditorCameraGesture gesture, float dx, float dy, int steps,
                           const std::string& action = std::string());
    AppOutcome orbit_view(float dx, float dy, const std::string& action = std::string());
    AppOutcome pan_view(float dx, float dy, const std::string& action = std::string());
    AppOutcome zoom_view(int steps, const std::string& action = std::string());
    AppOutcome align_view(const std::string& action = std::string());
    AppOutcome toggle_panel(AppPanel panel, const std::string& action = std::string());

    AppOutcome begin(const char* command, const std::string& action) const;
    AppOutcome finish(AppOutcome outcome);
    //   「要一个路径」这一条路：装了界面层那一半 ⇒ 交给它（与今天逐字相同的那条路：队列优先、
    //   真对话框次之、无头平台上一句具名拒绝）；没有界面层的宿主 ⇒ 本库给一句具名拒绝。
    FileDialogResult ask_for_a_path(const FileDialogRequest& request);
    AppOutcome undo_or_redo(bool undo_direction, const std::string& action);
    bool load(const std::string& model_path, const std::string& motion_path, std::string* error);
    bool load_request(const TimelineRequest& request, const std::string& model_path, std::string* error);
    bool reload_with_profile(const std::string& profile, std::string* error);
    bool load_project(const std::string& path, std::string* error,
                      const std::string& profile_override = std::string());
    //   那几份 do_* 收的是**问人那一份完整的答案**（缺省那一份 = 没问过：路径自己给的）：
    //   路径 / 它从哪来 / 那一行 [DIALOG] 三格因此在这一条命令的结论里一次填齐，而不是先 finish()
    //   再由外层补两格（finish 之后补的那两格，会话留着的"这一条命令带出来的那一笔"就看不见它们）。
    AppOutcome do_open_model(const std::string& resolved, const std::string& action,
                             const FileDialogResult& origin);
    AppOutcome do_open_motion(const std::string& resolved, const std::string& action,
                              const FileDialogResult& origin);
    AppOutcome dialog_outcome(const char* command, const std::string& action,
                              const struct FileDialogResult& answer);
    std::string suggested_project_name() const;
    AppOutcome do_export_baked_vmd(const std::string& resolved, const std::string& action,
                                   const FileDialogResult& origin);
    std::string suggested_export_name() const;
    // 站在活范围里的那一帧上重跑求值；目标帧不在活范围里时停在起始帧，并把这件事写成一句人话
    // 返回（空 = 没话说）。它**不动**帧缓存：撤销那条路的 refresh 已经在 TimelineSession::undo()
    // 里做过了，再来一次会把「同一帧上一次看到的摘要」也清掉。
    std::string reevaluate_at_the_live_frame();
    // 目标帧不在活范围里时停在起始帧，并把这件事写进结论的消息（**点名**，不静默）。
    void reevaluate_after_edit(AppOutcome* outcome);
    // 把**已经装出来的**那一批字节写进这份结论（装配本身只有一处：assemble_viewport）。
    void fill_appearance_from(AppOutcome* outcome, const AppViewport& assembly);
    void fill_edit(AppOutcome* outcome, const GizmoOpResult& result);
    AppOutcome select_index(int index, const char* command, const std::string& action,
                            const std::string& extra);
    AppPose read_pose();
    std::string about_text();
    std::string physics_state_text();
    float viewport_aspect() const {
        return viewport_size_known() ? static_cast<float>(viewport_width_) / static_cast<float>(viewport_height_)
                                     : 0.0f;
    }
    bool view_gesture_ready(AppOutcome* outcome, const std::string& what);
    EditorCamera editor_camera_seeded();
    AppOutcome apply_view_gesture(AppOutcome* outcome, const EditorCameraStep& step,
                                  const std::string& phase, const std::string& button);
    int selected_bone_index() const;
    std::string selected_bone_name() const;

    //   这一会话的**缺省预览**：会话自己的初值是导出预览，真有窗口的宿主在启动时说一次实时预览
    //   （the_host_starts_the_session_in）。开一个**新**会话（装载 / 新工程 / 开工程）时那一格回到的
    //   就是它 —— **一处**规则（从前那七处各自读"有没有真窗口"再推一次）。
    const std::string& the_sessions_default_preview() const { return default_preview_; }

    HostFacts host_;                    // 界面层交进来的那几样（上面 HostFacts 那个注释）
    //   这一格的**初值**（见 the_sessions_default_preview）：会话自己的初值是导出预览，真有窗口的
    //   宿主启动时说一次实时预览（那句话就是它）。
    std::string default_preview_;
    //   宿主交给会话的那两样（见 use_the_host）与那条借条：借条懒建（没人借过就不占地方），而
    //   "借哪几格"仍然只有一处代码（session/session_borrow.cpp 的 SessionBorrow）。
    mmdm::HostMarker* host_marker_ = nullptr;
    std::string surface_;
    std::unique_ptr<SessionBorrow> borrow_;
    std::unique_ptr<TimelineSession> session_;
    GizmoSession gizmo_;
    //   穿过写回缝的那一笔（世代号 + 那几格，见 AppWriteBack）：fill_edit 是唯一写者 —— 窗口这几条
    //   编辑路（改一个数 / 打键 / 拖手柄）拿到的都是同一种 GizmoOpResult，缝那几格只有那一次读出。
    AppWriteBack write_back_;
    //   上一条命令带出来、而答案带不走的那三笔（见 AppCarriedEvidence）：finish() 是唯一写者。
    AppCarriedEvidence carried_;
    std::string profile_choice_;
    std::string physics_profile_;
    //   会话此刻在看哪一份预览（kPreviewExport / kPreviewRealTime）。装载那一刻由缺省规则或开场
    //   声明定下来；此后只有 set_preview 改它。它**不是**编辑数据：不进撤销栈、不写进工程文件。
    std::string preview_;
    //   这一跑用哪个渲染器（cpu_render/renderer.h 那两个名字之一）。会话库的缺省是 cpu；窗口那一跑在
    //   自己启动时把缺省说成 gpu（这一版兑现得了它的时候），命令行那一跑说 cpu。
    std::string render_device_;
    std::string model_path_;          // 已打开的模型（相对/绝对都原样留着）
    std::string motion_path_;         // 已打开的动作（"" = 没有）
    std::string project_path_;
    //   存盘点：上一次**装载**与上一次**存盘成功**那一刻编辑数据的版本号（子步装载的每一处都记一次）。
    //   与此刻的编辑版本号一比就是"有没有未保存的改动"那一格（state().dirty，唯一的哪一处判定）。
    long long save_point_edit_version_ = 0;
    std::string project_format_note_;
    std::string project_reference_note_;
    std::string project_frame_note_;
    // 导航的位移 = 相邻两次事件的**差**（像真鼠标一样）。锚点必须住在**会话**这一层：
    struct ViewNavigationDrag {
        bool active = false;
        ViewPointerButton button = ViewPointerButton::Other;
        float x = 0.0f, y = 0.0f;
    } nav_drag_;
    int viewport_width_ = 0;
    int viewport_height_ = 0;
    ExportProgressCallback export_progress_callback_;
    std::function<void()> pump_;
    bool export_in_progress_ = false;
    // 只由导出那条路（UI 线程）清，任何线程都可以置（取消控件 / 控制端口那条 kill）
    std::atomic<bool> export_cancel_requested_{false};
    AppViewFlags views_;
    std::string last_error_;
    FileDialogAnswers dialogs_;
    //   两列**只追加**的账，各有一个写者（都是 finish()，判哪一列的那一处也在那里）：
    std::vector<std::string> account_;   // 会话账（真动了会话的动作）
    std::vector<std::string> record_;    // 前端记录（这个前端自己做的事）
};

}  // namespace gui
}  // namespace mmdm
