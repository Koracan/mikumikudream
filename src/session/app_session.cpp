//
//
//
#include "session/app_session.h"

#include "core/file_ops.h"
#include "eval/pose_components.h"   // 那七个分量名 -> 字段按槽位取（唯一那一份声明）
#include "session/digest_sources.h"    // 摘要算子的宿主视图（三个作用域各自由谁喂字节）
#include "session/edit_seam.h"          // 点名要来的产物读数（product_evidence：那**一个**编码器）
#include "session/file_dialogs.h"      // 对话框那一族的两个类型 + "问人"那一半的签名（实现在界面层）
#include "session/phase_ledger.h"   // 分相累计：状态与日志那一相，以及会话换上来时的清零
// 预览模式那一格的缺省：会话自己那一格（初值 = 导出预览，见 AppSession）。
#include "session/preview_modes.h"
#include "session/session_borrow.h"   // 借哪一份场景由算子自己的声明决定（读的人只拿只读视图）
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "operators/content_digest.h"   // 摘要算子的名字与作用域闭集（声明与实现读同一份）
#include "operators/session_decls.h"    // 会话上那些动作的唯一声明表：会话账与前端记录那条分界读它
#include "operators/progress.h"
#include "operators/registry.h"
#include "report/digest.h"

#include <cctype>
#include <chrono>
#include <cstdlib>
#include <deque>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>



#include "session/app_session_internal.h"

using namespace mmdm::gui::app_session_detail;

namespace mmdm {
namespace gui {


//
const char* const kAppSessionProfileDefault = "stable";

namespace app_session_detail {


std::string yes_no(bool value) { return value ? "1" : "0"; }

//   $MMDM_SESSION_DIRTY=<off|on>：把保存点那一格按开关钉死（判据的反证臂；见 state()）。
//   它读一次环境就报一次 [WARN]，免得"这一跑里那一格为什么永远是那个值"要靠猜。
std::string the_injected_save_point() {
    const char *value = std::getenv("MMDM_SESSION_DIRTY");
    if (value == nullptr || *value == '\0') return std::string();
    static bool warned = false;
    if (!warned) {
        warned = true;
        std::fprintf(stderr,
                     "[WARN] $MMDM_SESSION_DIRTY=%s is injected: the save point cell of this run is pinned to"
                     " that value (a TEST INJECTION, not a normal path).\n",
                     value);
        std::fflush(stderr);
    }
    return std::string(value);
}

std::string quote(const std::string &text) { return std::string("'") + text + "'"; }

std::string describe_state(const AppState &state) {
    std::string text;
    text += "has_session=" + yes_no(state.has_session);
    text += " has_model=" + yes_no(state.has_model);
    text += " has_motion=" + yes_no(state.has_motion);
    text += " frame=" + std::to_string(state.frame);
    text += " start=" + std::to_string(state.start_frame);
    text += " end=" + std::to_string(state.end_frame);
    text += " load_end=" + std::to_string(state.load_end_frame);
    text += " undo_depth=" + std::to_string(state.undo_depth);
    text += " undo_cursor=" + std::to_string(state.undo_cursor);
    text += " selected_bone=" + std::to_string(state.selected_bone);
    text += " selected_name=" + quote(state.selected_bone_name);
    text += " bones=" + std::to_string(state.bones);
    //   这一格是会话自己那本账的**行数**（不是行文本）：它是"会话发生过多少事"的计数，
    //   也是脚本侧唯一读得到的那一格（状态文档里叫 account_lines）。
    text += " account_lines=" + std::to_string(state.account_lines);
    text += " model=" + quote(state.model_name);
    text += " from_project=" + yes_no(state.from_project);
    text += " project=" + quote(state.project_path);
    text += " profile=" + (state.profile.empty() ? "-" : state.profile);
    text += " profile_origin=" + (state.profile_origin.empty() ? "-" : state.profile_origin);
    text += " physics=" + std::string(state.physics ? "on" : "off");
    text += " substeps=" + std::to_string(state.substeps);
    //   状态栏那一行最后多出来的这一格：此刻在看哪一份预览。端口 / 脚本 / 状态栏读的是同一格
    //   （都是 state() 里的这一格），所以三处不可能给出两个答案。
    text += " preview=" + (state.preview.empty() ? std::string("-") : state.preview);
    //   保存点：有没有未保存的改动（装载之后、存盘成功之后都是 0）。它与状态文档里那一格是**同一个值**
    //   （两处都读 state() 现算的同一格），所以探针这条状态线与调状态算子读到的不可能不一致。
    text += " dirty=" + yes_no(state.dirty);
    return text;
}

// 起始帧这一格在**实时预览**下要说清的一件事（具名、带数）：它此刻**不决定你看见的那一份**。
//
// 为什么要有：起始帧是"世界从这一帧连续跑到你站的那一帧"那条路的起点，而只有**导出预览**那条路是那条路。
// 实时预览里世界带着它自己的状态继续走（切帧含向后都不重置），所以这个帧号此刻不改变你看见的那一份 ——
// 它决定的是这一会话时间轴的下界，以及这个世界**第一次**被建起来时的种子。
//
// 这条提示**具名**：一句话里带上那个名字与那几个数（start_frame_hint=…、start_frame=<n>、
// world_start=current-state），读的人（判据、agent）按名字与数读它，不按措辞。导出预览下它**不出现**：
// 那条路上起始帧就是决定性的那一格，说"它不决定"是假话。
std::string start_frame_hint(const AppState &state) {
    if (state.preview != kPreviewRealTime) return std::string();
    return " | start_frame_hint=timeline.start_frame_does_not_decide_the_copy start_frame=" +
           std::to_string(state.start_frame) + " world_start=" +
           world_start_point_text(WorldStartPoint::CurrentState) +
           " (in the real-time preview the start frame does not decide the copy you are looking at right now:"
           " the world keeps the state it has and is not replayed from it; the start frame is the low end of"
           " the range and the seed of this session's first world)";
}

// 日志行自己带 [FAIL] 前缀；不去掉的话结论那一行里会出现两个。
std::string without_fail_prefix(const std::string &text) {
    const std::string prefix = "[FAIL] ";
    if (text.compare(0, prefix.size(), prefix) == 0) return text.substr(prefix.size());
    return text;
}

// 算子的判词**就是它自己那一行**（本仓的接口文本住在算子那一侧）：这里只把标记前缀去掉 —— 结论
// 那一行的标记由 finish() 加，一条消息里出现两个标记会读成两条结论。[FAIL] 先取（判否时那一行才是结论）。
//
//   一个前端把算子交回来的那几行读成"人读的一句结论"只有这一处（它就是头文件里那个
//   one_line_verdict）：菜单那一行（算子 / 内置脚本两个落点）与这一族命令问的是同一句，
//   各写一遍就是两份会漂的读法（一行 [FAIL] 与三行日志读出来的结论就会不一样）。
std::string one_line_verdict_text(const std::vector<std::string> &lines) {
    for (const std::string &line : lines) {
        if (line.compare(0, 7, "[FAIL] ") == 0) return line.substr(7);
    }
    if (lines.empty()) return std::string();
    const std::string &line = lines.back();
    for (const char *marker : {"[OK] ", "[INFO] ", "[WARN] "}) {
        const std::string prefix(marker);
        if (line.compare(0, prefix.size(), prefix) == 0) return line.substr(prefix.size());
    }
    return line;
}

std::vector<std::string> dialog_notes(const FileDialogResult &answer) {
    std::vector<std::string> notes;
    if (!answer.report.empty()) notes.push_back(answer.report);
    for (const std::string &note : answer.notes) notes.push_back(note);
    return notes;
}

// %.9g 是 float32 能逐位来回的最大十进制位数；live 与结论用同一个格式印出来才能逐字比。
GizmoSessionRequest gizmo_request_for(const TimelineSession &session, const std::string &model_path,
                                      int viewport_width, int viewport_height) {
    GizmoSessionRequest request;
    request.model_path = model_path;
    request.motion_path = session.meta().motion_path;
    request.start_frame = session.meta().start_frame;
    request.end_frame = -1;   // 用动作的最后一帧
    request.frame = session.display_frame() >= 0 ? session.display_frame() : session.meta().start_frame;
    request.profile = session.meta().profile;
    //   这一份请求描述的就是**手上这个会话**（下面 adopt 借的也是它），所以"世界从哪开始"这一档原样
    //   取自它自己那一格：留一个结构里的缺省在这里，就是这一档第二处答案。
    request.preview = session.meta().preview;
    request.substeps = session.meta().substeps;
    request.width = viewport_width;
    request.height = viewport_height;
    request.radius = kBonePickRadius;
    return request;
}

std::string number_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return std::string(buffer);
}

std::string vec3_text(const Vec3 &value) {
    return number_text(value.x) + ", " + number_text(value.y) + ", " + number_text(value.z);
}

bool parse_float_text(const std::string &text, float *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    *out = static_cast<float>(value);
    return true;
}

// $MMDM_WINDOW_NO_FRAME_CACHE=1：测试注入（默认关），只在 load() 这一支生效 —— 工程文件里自带 frame_cache 那一格（两个来源必然漂）。
bool window_no_frame_cache() {
    const char *text = std::getenv("MMDM_WINDOW_NO_FRAME_CACHE");
    return text != nullptr && *text != '\0' && std::string(text) != "0";
}

//   反证开关（**只有反证会设它**）：$MMDM_SESSION_MODEL_NAIL=off 把"--model 是一根钉子"那一格
//   折掉 —— 点名一个别的模型也被静默采用（= 把钉子当装饰的那种坏法，也就是"这一格没实现"的
//   行为）。只认这一个取值：别的取值（包括未设置）一律按没设处理，一个拼错的开关不许悄悄改结论。
bool the_model_pin_is_live() {
    static const bool live = [] {
        const char *text = std::getenv("MMDM_SESSION_MODEL_NAIL");
        return text == nullptr || std::string(text) != "off";
    }();
    return live;
}

//
// 路径按 UTF-8 走 u8path：非 ASCII 路径在 Windows 上也要能开。
bool write_binary_bytes(const std::string &path, const void *data, std::size_t size,
                        std::string *error) {
    std::ofstream stream(std::filesystem::u8path(path), std::ios::binary | std::ios::trunc);
    if (!stream) {
        if (error != nullptr) *error = "cannot open the output file " + quote(path) + " (cannot write into it)";
        return false;
    }
    if (size != 0) stream.write(static_cast<const char *>(data), static_cast<std::streamsize>(size));
    stream.flush();
    if (!stream) {
        if (error != nullptr) *error = "writing " + quote(path) + " failed (disk full / read-only?)";
        return false;
    }
    return true;
}

// problem 是**入口层**的点名（未知算子 / 参数 / flag 适用域）；算子自己的 execute 判失败时只留一行
// [FAIL]，problem 就是空的。空 problem 不许被折叠成一句没有名字的"内部错误"：那正是"算子没有说清
// 为什么"这件事本身，要说清是哪个状态，并把它自己那一行摆出来。
std::string unnamed_operator_failure(const OperatorResult &result) {
    std::string last_fail;
    for (const std::string &line : result.log) {
        if (line.compare(0, 6, "[FAIL]") == 0) last_fail = line;
    }
    std::string text = "the operator named no reason (problem is empty) = it broke the contract that a failure must name itself";
    if (!last_fail.empty()) {
        text += "; the last failure line in the operator's own log is:" + last_fail;
    } else {
        text += "; its log (" + std::to_string(result.log.size()) + " lines) does not contain a single [FAIL] line";
    }
    return text;
}

std::string file_stem(const std::string &path) {
    const std::size_t slash = path.find_last_of("/\\");
    std::string name = slash == std::string::npos ? path : path.substr(slash + 1);
    const std::size_t dot = name.find_last_of('.');
    if (dot != std::string::npos && dot > 0) name = name.substr(0, dot);
    return name.empty() ? std::string("model") : name;
}

bool parse_double_text(const std::string &text, double *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

bool parse_int_text(const std::string &text, int *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    if (value < 0 || value > 1000000000LL) return false;   // 下标/帧号：非负（越界由会话自己点名）
    *out = static_cast<int>(value);
    return true;
}

// zoom 的格数可以负（负 = 下滚 = 拉远），所以与帧号 / 骨下标那个非负解析分开写。
bool parse_signed_int_text(const std::string &text, int *out) {
    if (text.empty()) return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    if (value < -1000000000LL || value > 1000000000LL) return false;
    *out = static_cast<int>(value);
    return true;
}

std::vector<std::string> split_text(const std::string &text, char separator) {
    std::vector<std::string> parts;
    std::string current;
    for (char piece : text) {
        if (piece == separator) {
            parts.push_back(current);
            current.clear();
        } else {
            current.push_back(piece);
        }
    }
    parts.push_back(current);
    return parts;
}

}  // namespace app_session_detail

using namespace mmdm::gui::app_session_detail;


//   上面那一处（文件内的读法）与头文件里那一份**是同一个实现**：外面（菜单那一行的两个落点、
//   以及别的单元）问的就是它。名字留在头文件里，是因为"一个前端把算子交回来的几行读成一句结论"
//   这件事只有这一处 —— 各写一遍就是两份会漂的读法。
std::string one_line_verdict(const std::vector<std::string> &lines) {
    return one_line_verdict_text(lines);
}

const std::vector<AppAction> &app_actions() {
    //   界面层**唯一**一张菜单表：每一行说三件事 —— 它出现在哪个菜单、它是**谁的事**（landing 那一
    //   列）、以及它的落点叫**什么名字**（command：算子名 / 内置脚本名 / 窗口处理名）。界面层不再
    //   自己实现会话上的动作：会话语义的行把名字与参数递给算子那一侧，窗口自己的事留在窗口里。
    static const std::vector<AppAction> actions = {
        // ---- File：会话语义的行都指向**算子**（能指向算子就指向算子）----
        {"mmdm_action_new_project", "mmdm_menu_file", "新建工程", AppActionLanding::Operator,
         "new_project", 0, false, "File：新建工程（把会话、撤销栈、选择都清回空）", {}},
        //   "导入"是**两项**：每一项对应**一种**文件，每一项的落点就是那条算子（装上模型 / 装进动作）。
        //   按扩展名分流没有了 —— 结论由"点的是哪一项"决定，不由对话框返回的那个路径决定。
        {"mmdm_action_import_pmx", "mmdm_menu_file", "导入 PMX 模型", AppActionLanding::Operator,
         "open_model", 0, false,
         "File：导入 PMX 模型（一个对话框，过滤器只要 *.pmx；要点的是一个模型）",
         {{"path", AppArgFrom::Path, ""}}},
        {"mmdm_action_import_vmd", "mmdm_menu_file", "导入 VMD 动作", AppActionLanding::Operator,
         "open_motion", 0, false,
         "File：导入 VMD 动作（一个对话框，过滤器只要 *.vmd；要点的是一个动作）",
         {{"path", AppArgFrom::Path, ""}}},
        {"mmdm_action_open_project", "mmdm_menu_file", "Open Project", AppActionLanding::Operator,
         "open_project", 0, false,
         "File：打开工程文件（走既有的工程文件实现；模型引用按相对工程文件解析、动作内嵌在文件里）",
         {{"path", AppArgFrom::Path, ""}}},
        //   保存工程是一条**内置脚本**入口：它要串几步（先问会话自己有没有落点 —— 存过一次就存回原处、
        //   没有才向界面层要一个路径），而一条算子说不清这件事。它在界面层那一族里按名字注册，
        //   菜单这一格只写它的名字。
        {"mmdm_action_save_project", "mmdm_menu_file", "Save Project", AppActionLanding::Script,
         "save_project", 0, false,
         "File：保存工程文件（走既有的工程文件实现；存盘不是可撤销动作）", {}},
        {"mmdm_action_export_baked_vmd", "mmdm_menu_file", "Export Baked VMD",
         AppActionLanding::Operator, "export_baked_vmd", 0, false,
         "File：导出烘焙 VMD（把这个会话的动作经**算子入口**跑 bake 塌陷成纯 FK；产物与 CLI 那条命令"
         "**逐字节相同**）",
         {{"path", AppArgFrom::Path, ""}}},
        //   退出是窗口的事：有未保存的改动时**先问一次**（保存 / 不保存 / 取消），"保存"那一支落到
        //   内置脚本那一族里那条"保存工程"上（与菜单项调的是同一条），最后 QApplication::quit 由窗口那一侧做。
        {"mmdm_action_quit", "mmdm_menu_file", "退出", AppActionLanding::Window, "quit", 0, true,
         "File：退出（有未保存的改动时先问一次：保存 / 不保存 / 取消）", {}},
        {"mmdm_action_undo", "mmdm_menu_edit", "撤销", AppActionLanding::Operator, "undo", 0, false,
         "Edit：撤销（一次手势 = 一步）", {}},
        {"mmdm_action_redo", "mmdm_menu_edit", "重做", AppActionLanding::Operator, "redo", 0, false,
         "Edit：重做", {}},
        //   打关键帧：位姿就是**会话此刻**的那一个（选中的那根骨、站着的那一帧）—— 这两个值从下层
        //   现取（bone 用那一个约定的 None，frame 用会话自己报的帧号），不在菜单这一侧缓存。
        {"mmdm_action_keypose", "mmdm_menu_edit", "打关键帧", AppActionLanding::Operator, "keypose",
         0, false, "Edit：打关键帧（把这一帧看见的姿态写成键）",
         {{"bone", AppArgFrom::Literal, "None"}, {"frame", AppArgFrom::Frame, ""}}},
        // ---- View ----
        {"mmdm_action_view_viewport", "mmdm_menu_view", "视口", AppActionLanding::Window,
         "toggle_viewport", 0, false, "View：视口的显隐", {}},
        {"mmdm_action_view_timeline", "mmdm_menu_view", "时间轴", AppActionLanding::Window,
         "toggle_timeline", 0, false, "View：时间轴的显隐", {}},
        {"mmdm_action_view_panels", "mmdm_menu_view", "面板", AppActionLanding::Window,
         "toggle_panels", 0, false, "View：面板（大纲 + 属性两个 dock）的显隐", {}},
        //   物理预览：切的是**会话的** profile（切一次 = 用新 profile 重建会话），所以它落在那条算子上。
        //   当前状态从**会话自己**读（面板与状态栏读的是同一格）。
        {"mmdm_action_view_physics", "mmdm_menu_view", "物理预览", AppActionLanding::Operator,
         "toggle_physics", 0, false,
         "View：物理预览（开/关）。切的是**会话的** profile：开 = stable（kAppSessionProfileDefault，"
         "真的推进物理）；关 = none（纯 FK/IK）。当前状态见状态栏那一行的 profile= / physics= 两格，"
         "以及 Help → 关于。",
         {}},
        //   视角归窗口：会话状态那一份里没有相机这一格，鼠标导航改的是"看的方式"。
        {"mmdm_action_view_align_camera", "mmdm_menu_view", "对齐会话相机", AppActionLanding::Window,
         "align_camera", 0, false,
         "View：把视口的相机对齐到**会话相机**（动作里的相机轨 / 默认相机）—— 用鼠标转过/推过视图"
         "（中键轨道 / Shift+中键平移 / 滚轮推拉）之后，按一下它就回到会话相机",
         {}},
        //   预览模式：两项挂的是**同一条算子**（set_preview），值就写在声明里 —— 人点一下与 agent 发一条
        //   算子走的是同一处实现，菜单文案与提示走目录（i18n）。
        {"mmdm_action_view_preview_export", "mmdm_menu_view", "Export Preview",
         AppActionLanding::Operator, "set_preview", 0, false,
         "View: export preview - the world runs continuously from the start frame to the frame you stand on,"
         " bit-for-bit reproducible; delivery and criteria read this one. The live cell is in the preview="
         " field of the status bar line.",
         {{"name", AppArgFrom::Literal, kPreviewExport}}},
        {"mmdm_action_view_preview_real_time", "mmdm_menu_view", "Real-time Preview",
         AppActionLanding::Operator, "set_preview", 0, false,
         "View: real-time preview - the world keeps going with the state it has and is not reproducible;"
         " editing is what looks at this one. The live cell is in the preview= field of the status bar line.",
         {{"name", AppArgFrom::Literal, kPreviewRealTime}}},
        //   重置物理：人点的是**同一条算子**（reset_physics），菜单上那一项与 agent 发的那一条是同一处
        //   实现。它只在实时预览下做事 —— 导出预览下点名拒绝（那一格此刻是什么也一起说出来）。
        {"mmdm_action_view_reset_physics", "mmdm_menu_view", "Reset Physics",
         AppActionLanding::Operator, "reset_physics", 0, false,
         "View: reset physics - discard the world's history and reseed it on the frame the session stands on"
         " (the frame number does not move, the motion is untouched, and this is not an edit). It only does"
         " anything in the real-time preview: the export preview replays from the start frame on every read,"
         " so it has no history to discard there.", {}},
        // ---- Help：窗口自己的事 ----
        {"mmdm_action_help_usage", "mmdm_menu_help", "用法", AppActionLanding::Window, "help_usage",
         0, false, "Help：用法", {}},
        {"mmdm_action_help_about", "mmdm_menu_help", "关于", AppActionLanding::Window, "help_about",
         0, false, "Help：关于（版本与平台）", {}},
    };
    return actions;
}

const AppAction *find_app_action(const std::string &name) {
    for (const AppAction &action : app_actions()) {
        if (name == action.name) return &action;
    }
    return nullptr;
}

const std::vector<PanelToggle> &panel_toggles() {
    //   「窗口上亮不亮某个面板」这一族：View 菜单上自己建的那些 QAction。它们**不是**会话
    //   命令（不进 app_actions()，命令日志与撤销都不按它们记账），所以它们只有稳定名与
    //   所属菜单。
    static const std::vector<PanelToggle> table = {
        {"mmdm_action_view_console", "mmdm_menu_view"},
    };
    return table;
}

const PanelToggle *find_panel_toggle(const std::string &name) {
    for (const PanelToggle &toggle : panel_toggles()) {
        if (name == toggle.name) return &toggle;
    }
    return nullptr;
}

FileDialogAnswers::FileDialogAnswers() {
    const char *value = std::getenv("MMDM_FILE_DIALOG_ANSWERS");
    if (value == nullptr || *value == '\0') return;
    armed_ = true;
    raw_ = value;
    std::size_t begin = 0;
    while (begin <= raw_.size()) {
        const std::size_t separator = raw_.find(';', begin);
        const std::string piece =
            raw_.substr(begin, separator == std::string::npos ? std::string::npos : separator - begin);
        if (!piece.empty()) queue_.push_back(piece);   // 空片段 = "--;" 这种写法，跳过但不报错
        if (separator == std::string::npos) break;
        begin = separator + 1;
    }
}

bool FileDialogAnswers::next_answer(const std::string &label, const std::string &what,
                                        std::string *answer, std::string *note, std::string *error) {
    if (!armed_) {
        // 防御性：正常路径上调用方先看 armed()；绕过那一层直接来取答案时，这里照样点名说清怎么办。
        if (error != nullptr) {
            *error = "[FAIL] " + what +
                     ": nobody performed this step - without $MMDM_FILE_DIALOG_ANSWERS injected (armed=false) "
                     "no answer can be taken from the answer queue. To drive this path: set "
                     "$MMDM_FILE_DIALOG_ANSWERS=<answer>[;<answer>...] to inject the answers"
                     " (the only entry point is FileDialogAnswers; under a real window gui/file_dialogs.cpp asks the person).";
        }
        return false;
    }
    if (taken_ >= queue_.size()) {
        if (error != nullptr) {
            *error = "[FAIL] " + what + ": the answer queue of $MMDM_FILE_DIALOG_ANSWERS=" + quote(raw_) +
                     " is EMPTY (" + std::to_string(taken_) + " already taken, the queue holds " +
                     std::to_string(queue_.size()) + " in total) - an empty queue is a NAMED REFUSAL,"
                     " it must not be silently taken for the user cancelling or for the user answering"
                     " nothing (a button that does nothing, or a question that nothing answers, looks green).";
        }
        return false;
    }
    *answer = queue_[taken_++];
    if (note != nullptr) {
        *note = "[INFO] " + label + ":" + what + " -> " + quote(*answer) +
                " (answer " + std::to_string(taken_) + "/" +
                std::to_string(queue_.size()) + " of $MMDM_FILE_DIALOG_ANSWERS)";
    }
    return true;
}


std::string window_op_grammar() {
    //   drag: / grab: 那两条语法直接读手柄那一份（gizmo_drag_grab_syntax_text），不再写 "drag:..."
    //   那个省略—— 它与真解析的那套语法会漂，而它却是用户在这一张面子里唯一能看到它的地方。
    //   窗口这一族的**行为**（谁收 drag:/grab:、哪些动作属于鼠标那一路）一字未动。
    return "trigger:<action stable name> | open-model:<path> | open-motion:<path> | open-project:<path> | "
           "save-project:<path> | export-baked-vmd:<path> | frame:<n> | undo | redo | select:<bone index> | "
           "pick:<px>,<py> | outline:<line number> | pose:<component>:<value> | keypose[:<bone name>[:<frame>]] | " +
           gizmo_drag_grab_syntax_text() +
           " | assemble | ledger | play:<tick count> | dump-bones:<path> | "
           "orbit:<dx>,<dy> | pan:<dx>,<dy> | zoom:<notches> | align-camera | pixel-of:<bone index> | "
           "view-mouse:press:<left|middle|right>[:shift] | view-mouse:move:<x>,<y> | "
           "view-mouse:release[:<button>] | view-mouse:wheel:<notches>[:<x>,<y>] | "
           "console:<python code> | close-window";
}

bool parse_window_op(const std::string &text, WindowOp *op, std::string *error) {
    *op = WindowOp{};
    op->text = text;
    const std::size_t colon = text.find(':');
    const std::string head = colon == std::string::npos ? text : text.substr(0, colon);
    const std::string tail = colon == std::string::npos ? std::string() : text.substr(colon + 1);
    const auto fail = [&](const std::string &why) {
        if (error != nullptr) {
            *error = "op " + quote(text) + " is not recognised:" + why + ". Syntax:" + window_op_grammar();
        }
        return false;
    };

    if (head == "trigger") {
        if (tail.empty()) return fail("trigger must be followed by an ACTION STABLE NAME (not the display text)");
        if (find_app_action(tail) == nullptr && find_panel_toggle(tail) == nullptr) {
            std::string names;
            for (const AppAction &action : app_actions()) {
                if (!names.empty()) names += ", ";
                names += action.name;
            }
            for (const PanelToggle &toggle : panel_toggles()) {
                if (!names.empty()) names += ", ";
                names += toggle.name;
            }
            return fail("the action stable name " + quote(tail) + " is not in the action list (app_actions()) nor in the panel toggles"
                        " (panel_toggles()); the list is:" + names);
        }
        op->kind = WindowOpKind::Trigger;
        op->name = tail;
        return true;
    }
    if (head == "open-model" || head == "open-motion" || head == "open-project" ||
        head == "save-project" || head == "export-baked-vmd") {
        if (colon == std::string::npos) {
            return fail(head + " must be followed by a ':' (the path may be EMPTY = open the file dialog)");
        }
        if (head == "open-model") op->kind = WindowOpKind::OpenModel;
        else if (head == "open-motion") op->kind = WindowOpKind::OpenMotion;
        else if (head == "open-project") op->kind = WindowOpKind::OpenProject;
        else if (head == "save-project") op->kind = WindowOpKind::SaveProject;
        else op->kind = WindowOpKind::ExportBakedVmd;
        op->path = tail;   // 空 = 走对话框（$MMDM_FILE_DIALOG_ANSWERS / 真 QFileDialog）
        return true;
    }
    if (head == "frame") {
        int frame = 0;
        if (!parse_int_text(tail, &frame)) return fail("frame wants a non-negative decimal integer (got " + quote(tail) + ")");
        op->kind = WindowOpKind::SetFrame;
        op->frame = frame;
        return true;
    }
    if (head == "select") {
        int bone = 0;
        if (!parse_int_text(tail, &bone)) return fail("select wants a non-negative decimal index (got " + quote(tail) + ")");
        op->kind = WindowOpKind::SelectBone;
        op->bone = bone;
        return true;
    }
    if (head == "pick") {
        const std::size_t comma = tail.find(',');
        float px = 0.0f, py = 0.0f;
        if (comma == std::string::npos || !parse_float_text(tail.substr(0, comma), &px) ||
            !parse_float_text(tail.substr(comma + 1), &py)) {
            return fail("pick wants two pixel numbers: pick:<px>,<py> (the same coordinate system as the viewport widget: origin top left, y downwards;"
                        " got " + quote(tail) + ")");
        }
        op->kind = WindowOpKind::Pick;
        op->px = px;
        op->py = py;
        return true;
    }
    if (head == "outline") {
        int row = 0;
        if (!parse_int_text(tail, &row)) {
            return fail("outline wants a non-negative decimal line number (got " + quote(tail) + ")");
        }
        op->kind = WindowOpKind::OutlineRow;
        op->row = row;
        return true;
    }
    if (head == "pose") {
        const std::size_t second = tail.find(':');
        if (second == std::string::npos) {
            return fail("pose wants two parts: pose:<component>:<value> (the components are listed by pose_component_decls() in eval/pose_components.h,"
                        " got " + quote(tail) + ")");
        }
        const std::string component = tail.substr(0, second);
        const std::string value_text = tail.substr(second + 1);
        double value = 0.0;
        if (!parse_double_text(value_text, &value)) {
            return fail("the pose value wants a decimal number (got " + quote(value_text) + ")");
        }
        op->kind = WindowOpKind::Pose;
        op->component = component;
        op->value = value;
        return true;
    }
    if (head == "dump-bones") {
        if (tail.empty()) {
            return fail("dump-bones wants a PRODUCT PATH: dump-bones:<path> (not one byte was written)");
        }
        op->kind = WindowOpKind::DumpBones;
        op->path = tail;
        return true;
    }
    if (head == "console") {
        //   一段 Python 代码**原样**交给窗口里那个控制台（同一个执行器）。代码里可以带 ':'，
        //   所以这里取的是第一个冒号之后的全部，不做二次拆分。
        if (tail.empty()) {
            return fail("console must be followed by a piece of Python: console:<code> (the code goes to that executor unchanged)");
        }
        op->kind = WindowOpKind::Console;
        op->code = tail;
        return true;
    }
    if (head == "keypose") {
        op->kind = WindowOpKind::KeyPose;
        op->frame = -1;   // 默认 = 会话当前那一帧
        op->name.clear();
        if (colon != std::string::npos && !tail.empty()) {
            const std::size_t second = tail.find(':');
            op->name = second == std::string::npos ? tail : tail.substr(0, second);
            if (second != std::string::npos) {
                int frame = 0;
                if (!parse_int_text(tail.substr(second + 1), &frame)) {
                    return fail("the keypose frame wants a non-negative decimal number (got " +
                                quote(tail.substr(second + 1)) + ")");
                }
                op->frame = frame;
            }
        }
        return true;
    }
    if (head == "drag" || head == "grab") {
        GizmoOp gizmo;
        std::string gizmo_error;
        if (!parse_gizmo_op(text, &gizmo, &gizmo_error)) return fail(gizmo_error);
        if (gizmo.kind != GizmoOp::Kind::Drag && gizmo.kind != GizmoOp::Kind::Grab) {
            return fail("the window mouse path only accepts drag: / grab: (" + quote(head) + " parsed to neither of them)");
        }
        op->kind = WindowOpKind::Mouse;
        op->gizmo = gizmo;
        return true;
    }
    if (colon == std::string::npos && head == "undo") {
        op->kind = WindowOpKind::Undo;
        return true;
    }
    if (colon == std::string::npos && head == "redo") {
        op->kind = WindowOpKind::Redo;
        return true;
    }
    if (colon == std::string::npos && head == "assemble") {
        op->kind = WindowOpKind::Assemble;
        return true;
    }
    if (colon == std::string::npos && head == "ledger") {
        op->kind = WindowOpKind::ViewportLedger;
        return true;
    }
    if (head == "orbit" || head == "pan") {
        const std::size_t comma = tail.find(',');
        float dx = 0.0f, dy = 0.0f;
        if (comma == std::string::npos || !parse_float_text(tail.substr(0, comma), &dx) ||
            !parse_float_text(tail.substr(comma + 1), &dy)) {
            return fail(head + " wants two PIXEL deltas:" + head + ":<dx>,<dy> (they may be negative; got " +
                        quote(tail) + ")");
        }
        op->kind = head == "orbit" ? WindowOpKind::Orbit : WindowOpKind::Pan;
        op->dx = dx;
        op->dy = dy;
        return true;
    }
    if (head == "zoom") {
        int steps = 0;
        if (!parse_signed_int_text(tail, &steps)) {
            return fail("zoom wants a decimal NOTCH COUNT: zoom:<notches> (positive = scroll up = dolly in; got " +
                        quote(tail) + ")");
        }
        if (steps == 0) {
            return fail("zoom:0 is a NO-OP and is not accepted (it would make the [NAV] line look like it dollied while not a single number of the camera moved):"
                        " zoom:<-n> or zoom:<n>");
        }
        op->kind = WindowOpKind::Zoom;
        op->steps = steps;
        return true;
    }
    if (colon == std::string::npos && head == "align-camera") {
        op->kind = WindowOpKind::AlignCamera;
        return true;
    }
    //   关窗那条路：它真的发一个 Qt 关闭事件（用户按窗口那个 X 时走的就是同一条 closeEvent）——
    //   探针由此能把"关窗"与"点菜单"两条入口分别驱动，读的是同一份流程读数。
    if (colon == std::string::npos && head == "close-window") {
        op->kind = WindowOpKind::CloseWindow;
        return true;
    }
    if (head == "pixel-of") {
        int bone = 0;
        if (!parse_int_text(tail, &bone)) {
            return fail("pixel-of wants a non-negative bone index: pixel-of:<bone index> (got " + quote(tail) + ")");
        }
        op->kind = WindowOpKind::PixelOf;
        op->bone = bone;
        return true;
    }
    if (head == "view-mouse") {
        const std::size_t second = tail.find(':');
        const std::string phase = second == std::string::npos ? tail : tail.substr(0, second);
        const std::string rest = second == std::string::npos ? std::string() : tail.substr(second + 1);
        if (phase == "press") {
            const std::vector<std::string> parts = split_text(rest, ':');
            const std::string button = parts.empty() ? std::string() : parts.front();
            if (button != "left" && button != "middle" && button != "right") {
                return fail("the button of view-mouse:press must be left / middle / right (got " + quote(button) + ")");
            }
            bool shift = false;
            bool has_position = false;
            float px = 0.0f;
            float py = 0.0f;
            for (std::size_t k = 1; k < parts.size(); ++k) {
                const std::string &piece = parts[k];
                if (piece == "shift") {
                    shift = true;
                    continue;
                }
                const std::size_t comma = piece.find(',');
                if (comma != std::string::npos && parse_float_text(piece.substr(0, comma), &px) &&
                    parse_float_text(piece.substr(comma + 1), &py)) {
                    has_position = true;
                    continue;
                }
                return fail("after view-mouse:press:<button> only an optional ':shift' and an optional ':<x>,<y>' are accepted"
                " (got " + quote(piece) + ")");
            }
            op->view_mouse.phase = ViewPointerPhase::Press;
            op->view_mouse.button = button == "left"    ? ViewPointerButton::Left
                                    : button == "middle" ? ViewPointerButton::Middle
                                                         : ViewPointerButton::Right;
            op->view_mouse.shift = shift;
            op->view_mouse.x = has_position ? px : 0.0f;
            op->view_mouse.y = has_position ? py : 0.0f;
            op->kind = WindowOpKind::ViewMouse;
            return true;
        }
        if (phase == "move") {
            const std::size_t comma = rest.find(',');
            float px = 0.0f, py = 0.0f;
            if (comma == std::string::npos || !parse_float_text(rest.substr(0, comma), &px) ||
                !parse_float_text(rest.substr(comma + 1), &py)) {
                return fail("view-mouse:move wants pixels: view-mouse:move:<x>,<y> (got " + quote(rest) + ")");
            }
            op->view_mouse.phase = ViewPointerPhase::Drag;
            op->view_mouse.button = ViewPointerButton::Middle;   // 拖拽中的键由控件手里那一次按下决定
            op->view_mouse.x = px;
            op->view_mouse.y = py;
            op->kind = WindowOpKind::ViewMouse;
            return true;
        }
        if (phase == "release") {
            ViewPointerButton button = ViewPointerButton::Middle;
            if (!rest.empty()) {
                if (rest == "left") button = ViewPointerButton::Left;
                else if (rest == "middle") button = ViewPointerButton::Middle;
                else if (rest == "right") button = ViewPointerButton::Right;
                else return fail("the button of view-mouse:release must be left / middle / right (got " + quote(rest) + ")");
            }
            op->view_mouse.phase = ViewPointerPhase::Release;
            op->view_mouse.button = button;
            op->kind = WindowOpKind::ViewMouse;
            return true;
        }
        if (phase == "wheel") {
            // 滚 0 格是空操作，会让 [NAV] 行看起来像推过了而相机没动 ⇒ 在这一层拒绝。
            const std::vector<std::string> parts = split_text(rest, ':');
            int steps = 0;
            if (parts.empty() || !parse_signed_int_text(parts.front(), &steps) || steps == 0) {
                return fail("view-mouse:wheel wants a NON-ZERO notch count: view-mouse:wheel:<notches>[:<x>,<y>]"
                " (got " + quote(rest) + ")");
            }
            op->view_mouse.phase = ViewPointerPhase::Wheel;
            op->view_mouse.button = ViewPointerButton::Other;
            op->view_mouse.steps = steps;
            if (parts.size() > 1) {
                // zoom 不看位置（推拉只改距离），不给就是 (0, 0) —— 照实印进 [NAV]。
                if (parts.size() > 2) {
                    return fail("view-mouse:wheel:<notches>[:<x>,<y>] takes exactly two parts (got " + quote(rest) + ")");
                }
                const std::string &pair = parts[1];
                const std::size_t comma = pair.find(',');
                float px = 0.0f, py = 0.0f;
                if (comma == std::string::npos || !parse_float_text(pair.substr(0, comma), &px) ||
                    !parse_float_text(pair.substr(comma + 1), &py)) {
                    return fail("the position of view-mouse:wheel wants two numbers: view-mouse:wheel:<notches>:<x>,<y> (got " +
                                quote(rest) + ")");
                }
                op->view_mouse.x = px;
                op->view_mouse.y = py;
            }
            op->kind = WindowOpKind::ViewMouse;
            return true;
        }
        return fail("the first part of view-mouse must be press / move / release / wheel (got " + quote(phase) + ")");
    }
    if (head == "play") {
        int count = 0;
        if (!parse_int_text(tail, &count) || count <= 0) {
            return fail("play wants a POSITIVE tick count: play:<n> (got " + quote(tail) + ")");
        }
        op->kind = WindowOpKind::Play;
        op->count = count;
        return true;
    }
    return fail("only these prefixes are accepted");
}


AppSession::AppSession(HostFacts host)
    : host_(std::move(host)), profile_choice_(kAppSessionProfileDefault),
      physics_profile_(kAppSessionProfileDefault),
      // 这一格的缺省**只在这里定一次**：**导出预览** —— 会话里没有"窗口"这个概念，它不知道宿主
      // 画不画得出来。真有窗口的宿主在**自己启动时**显式说一次实时预览（the_host_starts_the_session_in）：
      // "眼前有一个真的、画得出来的窗口 ⇒ 实时预览"这条推理因此只住在界面层那一处，而这一格与
      // 此后每一次开新会话回到的那一份初值是同一个值（the_sessions_default_preview）。
      preview_(kPreviewExport), default_preview_(kPreviewExport) {
    //   这一份会话**没有**一对自己的像素：那一对是**宿主的事实**（谁画、按多大装配），所以它由宿主
    //   交进来 —— 窗口那一跑每条命令之前交真控件的宽高（MainWindow::sync_viewport_size），没有控件的
    //   宿主在自己起会话时交它装配用的那块画布。**没交过就是没交过**：装配 / 拾取 / 装载都具名拒绝
    //   （会话自己发明一对缺省，等于把"这个调用方忘了交"这条守卫悄悄撤掉）。
}
AppSession::~AppSession() = default;

//   宿主在**自己启动时**显式说的那一句（见 app_session.h 那一段）：这个会话跑哪一份预览，而且这
//   就是它此后每一次开新会话回到的那一份初值。会话自己的初值是导出预览 —— 会话里没有"窗口"这个
//   概念，所以"眼前有一个真的、画得出来的窗口 ⇒ 实时预览"这条推理只住在界面层那一处。
//   认识的名字之外什么都不改（这不是一条用户命令：它由界面层在启动时用那两个常量之一说一次；
//   写错名字时这一格留在会话自己的初值上，而不是落到一格认不出来的值上）。
void AppSession::the_host_starts_the_session_in(const std::string &preview) {
    if (preview != kPreviewExport && preview != kPreviewRealTime) return;
    default_preview_ = preview;
    preview_ = preview;
}

//   会话动作那一份实现（**会话那一侧**那半，见 session/session_action_host.h）：没有界面层的宿主
//   把它交进来。窗口宿主不必交于此处 —— 它的界面层那一半自己手里就有同一份实现的那个实例。
void AppSession::use_the_session_actions(mmdm::SessionActions &actions) {
    //   借条里捕获的就是这个指针 ⇒ 换一份时把借条丢掉重建（下一条借它的人拿到的就是新那一份）。
    session_actions_ = &actions;
    borrow_.reset();
}

//   一次算子调用借的那份交互上下文：摆在上下文里的每一格只有一处代码（session/session_borrow.cpp
//   的 SessionBorrow），这里只是**会话自己那条借条**（界面层那一份借的是它自己那条绑条，两条借的
//   是同一处实现、借的是同一个会话）。没交过会话动作实现时那一格是空的：算子自己的 poll 据此
//   具名拒绝 —— 空是**一个答复**（这个前端没有能动的会话），不是没填的字段。
void AppSession::borrow_interaction_context(const std::string &operator_name,
                                            mmdm::InteractionContext *context) {
    if (context == nullptr) return;
    if (borrow_ == nullptr) borrow_.reset(new SessionBorrow(this, session_actions_));
    *context = borrow_->borrow(operator_name);
}

// 探针的 --profile：名字合法性由调用方判；这里只记下来，并记住切回物理时用哪一个（none 不是物理那一支 ⇒ 用默认）。
void AppSession::set_profile(const std::string& name) {
    profile_choice_ = name.empty() ? std::string(kAppSessionProfileDefault) : name;
    physics_profile_ = profile_choice_ == "none" ? std::string(kAppSessionProfileDefault) : profile_choice_;
}

AppOutcome AppSession::begin(const char *command, const std::string &action) const {
    AppOutcome outcome;
    outcome.command = command;
    outcome.action = action.empty() ? std::string(command) : action;
    return outcome;
}

AppState AppSession::state() const {
    // 状态快照是"每条命令的公共尾巴"里的一份：它自己很便宜（读现成的头），但它是每一处收尾都要付的，
    // 所以它要有自己的读数 —— 便宜不等于看不见。
    PhaseTimer timer(Phase::StateAndLog);
    AppState state;
    state.account_lines = account_.size();
    state.selected_bone = selected_bone_index();
    state.selected_bone_name = selected_bone_name();
    //   预览模式这一格住在会话这一层，不住在 TimelineSession 里：它是"看的方式"，而世界怎么推进由
    //   装载那一刻那一格决定（TimelineRequest::preview）。所以**没有会话时它照样答得出来** —— 这一步
    //   必须在"没有会话就返回"之前，否则空会话里这一格是空的。
    state.preview = preview_;
    if (session_ == nullptr) return state;

    const TimelineRun &meta = session_->meta();
    const Scene &scene = session_->scene();
    state.has_session = true;
    state.has_model = !scene.models.empty();
    // 工程文件那条路不读源 VMD（动作内嵌在文件里）⇒ motion_path 是空的但会话**有**动作：两个问题分开看。
    state.has_motion = !meta.motion_path.empty() || session_->from_project();
    state.from_project = session_->from_project();
    state.project_path = project_path_;
    state.model_path = meta.model_path;
    state.motion_path = meta.motion_path;
    state.model_name = meta.model_name;
    state.start_frame = meta.start_frame;
    state.end_frame = static_cast<int>(session_->timeline_end());   // **活**末帧（现读）
    state.load_end_frame = meta.end_frame;                         // 装载记录（诊断）
    state.frame = session_->display_frame();
    // 世界那一格**分开报**：游标动了不代表世界动了（挪游标那条命令不建世界、不重放），所以
    // "这一帧算过没有"这个问题的答案在这里，而不是在 frame 那一格里。
    state.world_frame = session_->world_frame();
    state.undo_depth = session_->undo_depth();
    state.undo_cursor = session_->undo_cursor();
    state.bones = scene.models.empty() ? 0 : scene.models[0].skeleton.bones.size();
    state.profile = meta.profile;
    state.profile_origin = meta.profile_origin;
    state.substeps = meta.substeps;
    state.step_seconds = meta.step_seconds;
    state.physics = meta.physics_advanced;
    //   保存点那一格：现读的比较（此刻的编辑版本号 vs 会话记下的存盘点）。**唯一**一处说它 ——
    //   流程、状态文档、状态线与判据读的都是这一格。
    state.dirty = session_->edit_version() != save_point_edit_version_;
    //   判据的**反证开关**（测试注入，不是产品行为）：它只改这一格的**值** ——
    //   off = 永远"干净"（危险的那一头：有改动也不问、照样关窗），on = 永远"脏"（装载完就问一次）。
    const std::string injected_dirty = the_injected_save_point();
    if (injected_dirty == "off") state.dirty = false;
    else if (injected_dirty == "on") state.dirty = true;
    return state;
}

std::string AppSession::state_text() const { return describe_state(state()); }

namespace {

//   这一条命令**真的动了会话**吗：会话账上那一行说的是会话真的发生过什么，所以这一问就是
//   会话账与前端记录那条分界（唯一一处）。两侧都写出来，因为"谁动了会话"这件事没有第二处声明：
//
//     * 会话那一族名字（唯一那份声明表：operators/session_decls.h）里 kind=Action 的行 ——
//       除了答"眼前那个窗口"的那两条（window / screenshot 说的是窗口，不是会话）。表里没有
//       会话名字的那些命令一律**不是**会话上的动作：点名才给的读数不碰会话，面板开关与帮助
//       是窗口自己的事，控制台那一笔是执行器自己的账，探针那份上传账是窗口自己的读数…
//     * 没有会话名字、但**真的改了会话**的那几条前端入口（窗口那条输入路、参数组开一个会话、
//       时间轴控件自己跑的那一拍）。它们写在这里，因为那一份声明表只收"会话那一族"的名字；
//       为什么是这几条，写在每一条的注释里。切物理 profile 那一条**不在这一份里**：它是那张表
//       里的一行（toggle_physics），"它真的动了会话"由那一行的 kind 说 —— 那是唯一一处。
//
//   被拒的那一次（ok=false，包括"跑了但判定否"的那一类）**不进会话账**：拒绝 = 什么都没做。
//   于是账上每一行都对应一次真的发生了的事。
bool the_session_is_the_one_it_acts_on(const AppOutcome& outcome) {
    if (!outcome.ok) return false;   // 拒绝 / 跑了但判定否：什么都没做
    const mmdm::SessionDecl* row = mmdm::find_session_decl(outcome.command);
    if (row != nullptr) {
        //   会话那一族：动作才算动过会话（读数与那一格计数不碰会话），答窗口那两条不算。
        return row->kind == mmdm::SessionDeclKind::Action &&
               row->context != mmdm::SessionDeclContext::Window;
    }
    //   前端那几条**真的改了会话**的入口（没有会话名字 ⇒ 那张表里没有它们）：
    //     * pick          —— 视口里点一下选中一根骨（命中与"点空了清掉选择"都改会话的选择）；
    //     * grab_viewport / drag_viewport —— 手柄那一次拖拽真的写回了动作数据；
    //     * playback_ticks —— 时间轴控件自己跑完的那几拍真的把会话推到了另一帧上；
    //     * open_request  —— 「会话来源」那份参数组开出来的会话（命令行那个脚本入口走它）。
    static const char* const kAlsoOnTheSession[] = {"pick", "grab_viewport", "drag_viewport",
                                                    "playback_ticks", "open_request"};
    for (const char* command : kAlsoOnTheSession) {
        if (outcome.command == command) return true;
    }
    return false;
}

}  // namespace

AppOutcome AppSession::finish(AppOutcome outcome) {
    const auto compose = [&outcome]() {
        return std::string(outcome.ok ? "[OK]" : "[FAIL]") + " app-session " + outcome.command + ": " +
               outcome.message + " | " + describe_state(outcome.state);
    };
    outcome.state = state();
    {
        // 这一行是"这条命令的结论"的组装（点名前缀 + 消息 + 状态文本），它与状态快照同一笔账：
        // 两者都是每条命令都要付的尾巴。**每一条命令恰好写一行**，进两列里的一列：
        // 真的动了会话的进会话账，其余（含被拒的那一次）进前端记录 —— 两条路径都只此处一处。
        PhaseTimer timer(Phase::StateAndLog);
        outcome.state = state();
        outcome.log_line = compose();
        (the_session_is_the_one_it_acts_on(outcome) ? account_ : record_).push_back(outcome.log_line);
    }
    outcome.views = views_;
    // 编辑数据摘要**不在这里算**：这条尾巴是每一条命令都走的，而调用方大多不要它。要它的人点名
    // 走 evidence()（那一条路自己记相位的账），于是"读一次"不会变成"每一条都在读"。
    // 属性面板那个姿态读数同理，**也不在这里**：读它是**现算**的一步（要拿到选中骨此刻的
    // 姿态，就得让求值器真的停在这一帧上），而这条尾巴每一条命令都走 —— 谁要谁点名
    // （selected_pose），于是"什么都没改"的命令一个字节都不重放。
    // 视口装配同理，也**不在这里**：这条尾巴每一条命令都走，而"要上传的那批字节"只有要画的窗口
    // 与要报的调用方才要。谁要，谁点名（name_the_appearance），于是普通答案里那几格是**缺席**
    // —— 不是上一次的旧值，也不是一份空串。
    return outcome;
}
//
// 不许手抄第二份：这里的用法文本与 --help 必须逐字相同（usage_text() 是唯一来源）。
AppOutcome AppSession::help_usage(const std::string &action) {
    //   用法文本是**界面层的话**（它那张入口声明表渲染出来的那一份：gui/usage_text.cpp，与
    //   mmdm_gui --help 逐字同一份）⇒ 由宿主交进来。没有界面层的宿主没有这一份 ⇒ 具名拒绝，不当绿。
    if (!host_.usage_text) {
        AppOutcome refused = begin("help_usage", action);
        refused.status = "refused";
        refused.message = "Help -> Usage: this host has no interface layer, and the usage text is rendered from"
                          " its own declaration table (the same one mmdm_gui --help prints) - there is no usage"
                          " text to show here; nothing was done.";
        last_error_ = refused.message;
        return finish(std::move(refused));
    }
    AppOutcome outcome = begin("help_usage", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.help_kind = "usage";
    outcome.help_payload = host_.usage_text();
    outcome.message = "Help -> Usage: the usage text = usage_text() (it is the SAME one that mmdm_gui --help prints;" +
                      std::to_string(outcome.help_payload.size()) +
                      " bytes) - the full text goes into the Help panel and the status bar line (under a headless platform no panel is shown, it is only logged).";
    return finish(std::move(outcome));
}

//
std::string AppSession::physics_state_text() {
    const AppState now = state();
    const AppPhysics physical = physics();
    return "physics preview: " +
           (now.has_session
                ? ("profile='" + now.profile + "' (source " + now.profile_origin + ") physics=" +
                   std::string(now.physics ? "on" : "off") + " substeps=" + std::to_string(now.substeps) +
                   "; frame " + std::to_string(physical.frame) + " frames really advanced substep=" +
                   (physical.advanced ? "1" : "0"))
                : std::string("there is no session yet; the default one is '" + std::string(kAppSessionProfileDefault) + "'"));
}

std::string AppSession::about_text() {
    std::string text;
    text += "about MikuMikuDream (the session shell of the default window)\n";
    text += "  version:" + std::string(MMDM_VERSION) + " (the same one mmdm_gui --version reports)\n";
    //   那两行界面层的读数（Qt 编译期 / 运行期版本与平台名）由**宿主**交进来 —— 会话库不链 Qt，
    //   问它们的只有界面层那一个实例；没有界面层的宿主没有这两行（"关于"框是窗口那一跑的事）。
    if (host_.about_environment_lines) text += host_.about_environment_lines();
    text += "  " + physics_state_text() +
            " (View -> Physics Preview can switch it in place; the preview and the export use the same profile)\n";
    text += "  licence: this project is MIT (licenses/LICENSE); the third party notices and the full licence texts are in licenses/THIRD_PARTY_NOTICES\n";
    text += "        Qt 6 is an LGPLv3 library (LGPLv3 is layered on GPLv3 and both texts have to be obtainable):"
            " licenses/Qt-LGPL-3.0.txt + licenses/Qt-GPL-3.0.txt\n";
    text += "  where to get the source: licenses/Qt-SOURCE-OFFER.txt (the LGPLv3 route of a replaceable library plus obtaining the matching source;"
            " the official release page and the code.qt.io git tags are both recorded in it)\n";
    text += "  the session state is in the status bar line.\n";
    return text;
}

AppOutcome AppSession::help_about(const std::string &action) {
    AppOutcome outcome = begin("help_about", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.help_kind = "about";
    outcome.help_payload = about_text();
    outcome.message = "Help -> About: version / Qt (build+runtime) / platform / licence and where to get the source + " +
                      physics_state_text() +
                      " - the full text goes into the Help panel and the status bar line (under a headless platform no panel is shown, it is only logged;" +
                      std::to_string(outcome.help_payload.size()) + " bytes).";
    return finish(std::move(outcome));
}

//   退出那条流程的**账**：窗口自己的事（会话的数据一个字节都不动）⇒ 这一行落在**前端记录**里，
//   与从前逐字同一个位置。改的只是它如今说得清走到哪一支、窗口关没关。closes 由流程给：
//   菜单那一下据此调 qApp->quit()，关窗那一下据此 accept / ignore 那个关闭事件。
AppOutcome AppSession::quit(bool closes, const std::string &note, const std::string &action) {
    AppOutcome outcome = begin("quit", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.window_closes = closes;
    outcome.message = "quit: " + note;
    return finish(std::move(outcome));
}

}  // namespace gui
}  // namespace mmdm
