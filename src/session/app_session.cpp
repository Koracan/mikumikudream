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

namespace mmdm {
namespace gui {

//
const char* const kAppSessionProfileDefault = "stable";

namespace {

// 窗口**不点名**子步数 N：那一个数由 profile 决定（timeline.cpp 取 profile 自己的默认）——
// 「GUI 的 2」会让同一份 profile 在窗口与命令行上变成两个物理离散化。
//
//
constexpr float kAppSessionAspect = 1.6f;   // 会话相机默认 aspect（1.6 = 1280/800）；不是装配的 aspect——那个来自真实控件像素，只有命令行那两条路用它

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

}  // namespace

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

//   常驻那一拍：会话这一侧只做"续走"那一半（一次续走），"点名"那一半由窗口做（这一拍的世界要交给
//   窗口）。导出预览下没有它 —— 这也是"切到导出预览时循环必停"那一半。
bool AppSession::resident_world_beat() {
    if (preview_ != kPreviewRealTime) return false;
    if (session_ == nullptr) return false;
    return session_->continue_the_world_one_beat();
}

bool AppSession::resident_loop_wanted() const {
    if (preview_ != kPreviewRealTime) return false;
    return session_ != nullptr && session_->world_stands_on_the_cursor();
}

void AppSession::set_viewport_size(int width, int height) {
    viewport_width_ = width > 0 ? width : 0;
    viewport_height_ = height > 0 ? height : 0;
    // 同一对像素同时给装配与拾取（一处读、两处用）⇒ 画出来的画面与点下去的射线不可能有两台相机。
    gizmo_.set_viewport_size(viewport_width_, viewport_height_);
}

//
AppSession::AppViewport AppSession::assemble_viewport() {
    AppViewport result;
    result.width = viewport_width_;
    result.height = viewport_height_;
    if (session_ == nullptr) {
        result.nothing_to_draw = true;
        result.problem = "there is no session yet - nothing to draw (first File -> New Project / Import PMX . VMD / Open Project)";
        return result;
    }
    if (session_->scene().models.empty()) {
        result.nothing_to_draw = true;
        result.problem = "the session has no model instance - no geometry to assemble (import a .pmx first, or open a project file)";
        return result;
    }
    result.attempted = true;
    result.frame = session_->display_frame();
    if (!viewport_size_known()) {
        result.problem = "the real widget pixels of the viewport have not been handed to the session (now " + std::to_string(viewport_width_) + "x" +
                         std::to_string(viewport_height_) +
                         "): assembly wants a pair of pixels for the frame it builds - whoever draws hands"
                         " the width()/height() of what it draws into in before every command (the window"
                         " hands the real widget's own pair every command; a host with no widget of its own"
                         " hands in the canvas it assembles for), and handing 0x0 in is how a caller says it"
                         " has none.";
        return result;
    }
    SessionSceneRequest request;
    request.frame = result.frame;
    request.width = viewport_width_;
    request.height = viewport_height_;
    result.scene = build_viewport_scene_from_session(request, *session_);
    if (!result.scene.ok) {
        result.problem = result.scene.error;   // 装配自己的点名（例如会话还没求值到那一帧）
        return result;
    }
    result.ok = true;
    return result;
}

void AppSession::fill_appearance_from(AppOutcome *outcome, const AppViewport &assembly) {
    outcome->viewport_size_known = viewport_size_known();
    outcome->viewport_width = viewport_width_;
    outcome->viewport_height = viewport_height_;
    if (!assembly.attempted) return;   // 没有会话 / 没有模型：没东西可画（**不是**失败）
    outcome->upload_attempted = true;
    outcome->upload_frame = assembly.frame;
    if (!assembly.ok) {
        outcome->upload_error = assembly.problem;   // 点名（尺寸没交进来 / 会话不在这一帧 / …）
        return;
    }
    outcome->upload_ok = true;
    //   身份：这一批是哪一批。它与内容摘要是两件事 —— 后者只在有人点名时算（见 appearance()）。
    outcome->upload_identity = assembly.scene.identity;
    outcome->upload_frame = assembly.scene.frame;
    if (!assembly.scene.instances.empty()) {
        outcome->upload_vertices = assembly.scene.instances[0].vertex_count;
        outcome->upload_indices = assembly.scene.instances[0].indices.size();
    }
    outcome->upload_scene = assembly.scene;   // assembly 是 const（拷贝；widget 收的就是它）
}

//   要画的那一份（窗口）与要报的那一份（探针）走这里：它们**点名**要那一批字节，装配与它报出来
//   的那几格（身份 / 帧号 / 顶点 / 索引）才产生。装配本身只有一处（assemble_viewport），这里只是
//   把它写进这份结论 —— 于是"窗口里画的那一份"与"结论里报的那一份"是同一批字节。
void AppSession::name_the_appearance(AppOutcome *outcome) {
    if (outcome == nullptr) return;
    const AppViewport assembly = assemble_viewport();
    fill_appearance_from(outcome, assembly);
}

//   点名要的那个读数（那条算子的答案读的是它）：与 name_the_appearance() 是同一次装配的两种
//   用法 —— 一个写进结论的几格，一个交给调用方。
AppAppearance AppSession::appearance() {
    AppAppearance reading;
    if (session_ == nullptr) return reading;
    reading.has_session = true;
    const AppViewport assembly = assemble_viewport();
    reading.attempted = assembly.attempted;
    reading.frame = assembly.frame;
    reading.ok = assembly.ok;
    reading.problem = assembly.problem;
    if (!assembly.ok) return reading;
    reading.identity = assembly.scene.identity;
    //   这一条命令就是点名要它的人 ⇒ 那 64 位在这里现算：喂进去的就是装配出来的那几个 vector。
    reading.batch_sha256 = viewport_scene_digest(assembly.scene);
    if (!assembly.scene.instances.empty()) {
        reading.vertices = assembly.scene.instances[0].vertex_count;
        reading.indices = assembly.scene.instances[0].indices.size();
    }
    return reading;
}

//   那条算子：装配**现算**一次，读数交给调用方（好让它进这一条命令自己的答案），命令日志
//   照常留**恰好一行**。
AppOutcome AppSession::appearance_command(AppAppearance *reading, const std::string &action) {
    AppOutcome outcome = begin("appearance", action);
    const AppAppearance found = appearance();
    if (reading != nullptr) *reading = found;
    if (!found.has_session) {
        outcome.status = "refused";
        outcome.message = "appearance: there is no session yet (first File -> New Project / Import PMX . VMD)"
        " - there is no geometry to assemble into the batch of bytes the viewport uploads";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!found.attempted) {
        outcome.status = "refused";
        outcome.message = "appearance: this session has no model instance, so there is no geometry to"
        " assemble: " + found.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!found.ok) {
        outcome.status = "refused";
        outcome.message = "appearance: the batch of bytes the viewport would upload right now cannot be"
        " assembled: " + found.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "appearance: frame " + std::to_string(found.frame) + ", " +
                      std::to_string(found.vertices) + " vertices + " + std::to_string(found.indices) +
                      " indices, identity " + found.identity + ", batch_sha256 " + found.batch_sha256 +
                      " (it was assembled and its content digest was computed because this request named it:"
                      " the full-vertex skinning is the price of the assembly, and one more pass over those"
                      " bytes is the price of the digest)";
    return finish(std::move(outcome));
}

AppOutcome AppSession::assemble_viewport_command(const std::string &action) {
    AppOutcome outcome = begin("assemble_viewport", action);
    const AppViewport assembly = assemble_viewport();
    outcome.viewport_size_known = viewport_size_known();
    outcome.viewport_width = viewport_width_;
    outcome.viewport_height = viewport_height_;
    if (!assembly.ok) {
        outcome.status = "refused";
        outcome.message = "assembly (the batch of bytes the viewport uploads) was refused:" + assembly.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "assembly: session frame " + std::to_string(assembly.frame) + ", viewport " +
                      std::to_string(assembly.width) + "x" + std::to_string(assembly.height) +
                      " (aspect " + number_text(static_cast<double>(assembly.scene.aspect)) + "), " +
                      std::to_string(assembly.scene.vertex_bytes / sizeof(float) / kViewportVertexFloats) +
                      " vertices + " +
                      std::to_string(assembly.scene.index_bytes / sizeof(std::uint32_t)) + " indices (" +
                      std::to_string(assembly.scene.vertex_bytes) + " + " +
                      std::to_string(assembly.scene.index_bytes) + " bytes), identity " +
                      assembly.scene.identity + "; camera " + assembly.scene.camera_source +
                      " (from_track=" + (assembly.scene.camera_from_track ? "true" : "false") +
                      ", camera_matrix_sha256=" + assembly.scene.camera_matrix_sha256 + ")";
    // 这一条命令就是"点名要外观"的那一条：它把**刚装出来的**那一批写进自己的结论（不重装一遍）。
    fill_appearance_from(&outcome, assembly);
    return finish(std::move(outcome));
}

//
AppOutcome AppSession::note_playback(int ticks, int from_frame, int to_frame, int session_frame,
                                    const std::string &action) {
    AppOutcome outcome = begin("playback_ticks", action);
    outcome.playback_ticks = ticks;
    outcome.playback_from_frame = from_frame;
    outcome.playback_to_frame = to_frame;
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "play: there is no session yet (first File -> New Project / Import PMX . VMD) - " +
                          std::to_string(ticks) + " ticks advanced nothing (the widget's own cursor still moves,"
                          " but that is not this session playing)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int live = session_->display_frame();
    outcome.playback_widget_matches_session = live == to_frame && live == session_frame;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "play: the timeline widget ran " + std::to_string(ticks) + " ticks (each tick goes through "
                      "TimelineSession::advance()), cursor " + std::to_string(from_frame) + " -> " +
                      std::to_string(to_frame) + "; the session now stands at frame " + std::to_string(live) +
                      " (the widget cursor == the session frame = " +
                      (outcome.playback_widget_matches_session ? "1" : "0") +
                      "; playing to the end pauses, it neither wraps nor goes out of range)";
    return finish(std::move(outcome));
}

AppOutcome AppSession::note_console(const std::string &code, const std::string &verdict, bool ok,
                                    const std::string &action) {
    AppOutcome outcome = begin("console", action);
    outcome.ok = ok;
    outcome.status = ok ? "ok" : "refused";
    outcome.message = "python console (" + std::to_string(code.size()) + " bytes of code): " + verdict;
    return finish(std::move(outcome));
}

//
// 无头下 QRhiWidget 拿不到 RHI ⇒ 一次上传都不会发生：空账本与画面没动在输出里一模一样 ⇒ 在这里点名说清要真窗口，不许当绿。
AppOutcome AppSession::viewport_ledger(std::size_t uploads, const std::string &first_identity,
                                        const std::string &last_identity, int last_scene_frame,
                                        std::size_t last_vertex_bytes, const std::string &platform,
                                        const std::string &action) {
    AppOutcome outcome = begin("upload_ledger", action);
    //   平台名是**调用方的参数**（读到它的那一侧自己读）：这一份读数（谁真的上传过几次）本来就是
    //   窗口那一边的东西，所以没有界面层那一层的调用方给它空串 —— 那一格是**具名拒绝**，不当绿。
    outcome.upload_platform = platform;
    if (platform.empty()) {
        outcome.status = "refused";
        outcome.message = "the upload ledger (Viewport::uploads()) needs a window: this host has no interface layer"
                          " (there is no window at all), so the ledger cannot be read here; nothing was read.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (platform == "offscreen") {
        outcome.status = "refused";
        outcome.message =
            "the upload ledger (Viewport::uploads()) needs a REAL WINDOW: this is HEADLESS (platform=offscreen) - "
            "the offscreen platform plugin has no RhiBasedRendering capability => the viewport gets no RHI => NOT ONE upload happens,"
            " so the ledger is necessarily empty. An empty ledger is NOT green (headless, that-the-picture-follows cannot be judged at all: the ledger is written when the GPU really receives a batch)."
            " To read the real ledger: set QT_QPA_PLATFORM=windows and run the same window_probe entry again"
            " (src/gui/main.cpp waits for a REAL upload after every op, then hands the uploads() ledger over here).";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (uploads == 0) {
        outcome.status = "refused";
        outcome.message = "upload ledger (Viewport::uploads()): real window (platform=" + platform +
                          ") came up, but the widget uploaded NOT ONCE (0 uploads) - that means initialize() did not succeed,"
                          " or no set_scene ever reached render(). This is not an empty ledger, it is"
                          " the picture never moved at all (rc=1).";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.upload_records = uploads;
    outcome.upload_first_identity = first_identity;
    outcome.upload_last_identity = last_identity;
    outcome.upload_last_scene_frame = last_scene_frame;
    outcome.upload_last_vertex_bytes = last_vertex_bytes;
    const bool changed = first_identity != last_identity;
    outcome.message = "upload ledger (Viewport::uploads(), platform=" + platform + "): really uploaded " +
                      std::to_string(uploads) + " times; first identity " + first_identity + "; last identity " +
                      last_identity + " (scene frame " + std::to_string(last_scene_frame) + ", vertices " +
                      std::to_string(last_vertex_bytes) + " bytes); identities changed=" +
                      (changed ? std::string("yes") : std::string("no"));
    return finish(std::move(outcome));
}

bool AppSession::load(const std::string &model_path, const std::string &motion_path, std::string *error) {
    TimelineRequest request;
    request.model_path = model_path;
    request.motion_path = motion_path;
    request.start_frame = 0;
    request.end_frame = -1;
    request.frame_cache = !window_no_frame_cache();
    request.profile = profile_choice_;
    // 世界的起点由**会话那一格**定（不是这里的一个常量）：这一格是 set_preview / 开场声明 / 缺省规则
    // 共同的那一格，装载只是把它交给世界。
    request.preview = preview_;
    request.camera_aspect = kAppSessionAspect;
    return load_request(request, model_path, error);
}

//   「会话来源」那份参数组 -> 一个窗口持有的会话。这是**窗口会话**自己的装载入口：命令行的
//   脚本入口把那份参数组解析成**一份** TimelineRequest（只有一份口径，见 gui/timeline_cli.cpp），
//   然后交给它 —— 于是那十项在这个入口里也真的有效果（收下却不用就是静默忽略）。
bool AppSession::load_request(const TimelineRequest &request, const std::string &model_path,
                              std::string *error) {
    // 这一格在**这一处**落下去：请求点名了哪一份就按那一份，否则按缺省规则（那条规则只有一份实现，
    // 见 the_sessions_default_preview）。装载只是把它交给世界；此后它只由 set_preview / 开新会话改变。
    TimelineRequest opening = request;
    if (opening.preview.empty()) {
        opening.preview = the_sessions_default_preview();
    }
    // 装进一个新对象，成功了才换上来：装载失败（文件不在 / 读不动）时旧会话原样留着 —— 半个产物不许留在窗口里。
    auto fresh = std::make_unique<TimelineSession>();
    if (!fresh->open(opening, error)) return false;
    // 装载成功了这一格才落下去：失败时旧会话与这一格都原样留着（不许留下"选了却没生效"的状态）。
    preview_ = opening.preview;
    // 装载完先求值到起始帧：交出去的那批字节必须属于会话当前那一帧。
    fresh->go_to(static_cast<FrameIndex>(fresh->meta().start_frame));
    if (!fresh->last_error().empty()) {
        if (error != nullptr) *error = fresh->last_error();
        return false;
    }
    // 「没交过像素」是窗口调用方的错（MainWindow 在每条命令之前 set_viewport_size），不是给命令行那两条路的 validate_request 要管的事 ⇒ 在这里点名拒绝。
    if (!viewport_size_known()) {
        if (error != nullptr) {
            *error = "the real widget pixels of the viewport have not been handed to the session (now " + std::to_string(viewport_width_) + "x" +
                     std::to_string(viewport_height_) +
                     "): picking (pixel -> ray) and assembly (the aspect of the camera matrix) use the SAME pair,"
                     " without it neither can be computed - whoever draws hands the width()/height() of what it"
                     " draws into in before every command (the window hands the real widget's own pair every"
                     " command; a host with no widget of its own hands in the canvas it assembles for), and"
                     " handing 0x0 in is how a caller says it has none.";
        }
        return false;
    }
    // 先静态校验（用即将上来的那一份现读的元数据，不碰旧会话）再换上来：校验失败时旧会话与借出去的那一份都原样留着。
    const GizmoSessionRequest gizmo_request =
        gizmo_request_for(*fresh, model_path, viewport_width_, viewport_height_);
    if (!GizmoSession::validate_request(gizmo_request, /*require_ops=*/false, error)) return false;
    session_ = std::move(fresh);
    // 会话就是在这一行上换掉的（上面任何一条失败都会带着旧会话退回去）⇒ 分相累计在这里清零：
    // 这份账属于**这个**会话，上一个会话的累计必须跟着它的会话一起消失。
    phase_totals_reset();
    // unique_ptr 搬的只是所有权 ⇒ 对象地址不变：借给操作器会话的就是这一份（唯一的一份 Scene）。
    gizmo_.adopt(*session_, gizmo_request);
    model_path_ = model_path;
    motion_path_ = request.motion_path;
    //   装载把编辑数据整个换成了新的一份（新会话对象）：存盘点记在**装载完成之后**那一版上 ——
    //   "装载之后不算脏"就是这一行。
    save_point_edit_version_ = session_->edit_version();
    return true;
}

//
AppOutcome AppSession::open_request(const TimelineRequest &request, const std::string &action) {
    AppOutcome outcome = begin("open_request", action);
    //   会话用哪个 profile 是**装载那一刻**定的（与菜单里「物理预览」切 profile 那条路同一个
    //   约定）：先落到 profile_choice_，再装。
    if (!request.profile.empty()) profile_choice_ = request.profile;
    //   脚本入口开的也是一个**新**会话 ⇒ 没点名时这一格回到缺省；点名的那一份由下面落到会话里。
    TimelineRequest opening = request;
    if (!opening.preview.empty()) {
        WorldStartPoint point = WorldStartPoint::StartFrame;
        if (!world_start_point_for(opening.preview, &point)) {
            outcome.status = "refused";
            outcome.message = "open session: --preview '" + opening.preview + "' is not one of the two previews ('" +
                              kPreviewExport + "' / '" + kPreviewRealTime + "') - nothing was done.";
            last_error_ = outcome.message;
            return finish(std::move(outcome));
        }
        preview_ = opening.preview;
    } else {
        // 工程文件里没有这一格 ⇒ 开工程也回到缺省（与 GUI 那条路同一个约定）。
        preview_ = the_sessions_default_preview();
    }
    std::string error;
    const bool loaded = !opening.project_load_path.empty()
                              ? load_project(opening.project_load_path, &error, opening.profile)
                              : load_request(opening, opening.model_path, &error);
    if (!loaded) {
        outcome.status = "refused";
        outcome.message = error;
        last_error_ = error;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "opened the session from the given parameters: model '" + model_path_ +
                      "' motion '" + (motion_path_.empty() ? std::string("<none>") : motion_path_) +
                      "' frames " + std::to_string(session_->meta().start_frame) + ".." +
                      std::to_string(static_cast<int>(session_->timeline_end())) + " profile '" +
                      profile_choice_ + "'" + start_frame_hint(state());
    return finish(std::move(outcome));
}

bool AppSession::load_project(const std::string &path, std::string *error,
                              const std::string &profile_override) {
    TimelineRequest request;
    request.project_load_path = path;   // 唯一的装载入口：模型引用按相对工程文件解析、动作内嵌 
    request.start_frame = 0;
    request.end_frame = -1;
    request.frame_cache = true;
    request.profile = profile_choice_;
    request.profile_override = profile_override;
    // 工程文件里**没有**预览模式这一格（它是"看的方式"，与编辑器相机同一个形状）⇒ 装载时这一格由会话
    // 自己那一格定，于是"关掉工程再开"回到的是缺省，不是文件里存着的什么东西。
    request.preview = preview_;
    request.camera_aspect = kAppSessionAspect;

    auto fresh = std::make_unique<TimelineSession>();
    if (!fresh->open(request, error)) return false;

    const int start = fresh->meta().start_frame;
    const int live_end = static_cast<int>(fresh->timeline_end());
    int target = fresh->project_frame();
    project_frame_note_.clear();
    if (target < start || target > live_end) {
        project_frame_note_ = "(the cursor recorded in the file is frame " + std::to_string(target) + ", which is not in the live range [" +
                              std::to_string(start) + ", " + std::to_string(live_end) +
                              "] => standing at the start frame " + std::to_string(start) + ")";
        target = start;
    }
    fresh->go_to(static_cast<FrameIndex>(target));
    if (!fresh->last_error().empty()) {
        if (error != nullptr) *error = fresh->last_error();
        return false;
    }
    const std::string resolved_model =
        fresh->project_evidence().model_reference.empty()
            ? std::string()
            : project_resolve_reference(path, fresh->project_evidence().model_reference);
    if (!viewport_size_known()) {
        if (error != nullptr) {
            *error = "the real widget pixels of the viewport have not been handed to the session (now " + std::to_string(viewport_width_) + "x" +
                     std::to_string(viewport_height_) +
                     "): picking (pixel -> ray) and assembly (the aspect of the camera matrix) use the SAME pair - "
                     "whoever draws hands the width()/height() of what it draws into in before every command"
                     " (the window hands the real widget's own pair every command; a host with no widget of its"
                     " own hands in the canvas it assembles for), and handing 0x0 in is how a caller says it has"
                     " none.";
        }
        return false;
    }
    const GizmoSessionRequest gizmo_request =
        gizmo_request_for(*fresh, resolved_model, viewport_width_, viewport_height_);
    if (!GizmoSession::validate_request(gizmo_request, /*require_ops=*/false, error)) return false;
    session_ = std::move(fresh);
    phase_totals_reset();   // 与另一条装载路同一处语义：换上来的是新会话，账从零开始
    gizmo_.adopt(*session_, gizmo_request);
    project_path_ = path;
    project_format_note_ = session_->project_format();
    project_reference_note_ = session_->project_evidence().model_reference;
    model_path_ = resolved_model;
    motion_path_.clear();   // 动作内嵌在工程文件里 ⇒ 没有"动作文件路径"（from_project() 为真）
    //   与另一条装载路同一处语义：装载完就记存盘点（"装载之后不算脏"）。
    save_point_edit_version_ = session_->edit_version();
    return true;
}

std::string AppSession::suggested_project_name() const {
    if (project_path_.empty()) return "未命名.project.json";
    const std::size_t slash = project_path_.find_last_of("/\\");
    return slash == std::string::npos ? project_path_ : project_path_.substr(slash + 1);
}

AppOutcome AppSession::new_project(const std::string &action) {
    AppOutcome outcome = begin("new_project", action);
    const bool had = session_ != nullptr;
    session_.reset();
    phase_totals_reset();   // 没有会话了 ⇒ 没有东西可归账（留着就会把上一个会话的账读成这个窗口的）
    gizmo_.release_session();
    model_path_.clear();
    motion_path_.clear();
    project_path_.clear();
    project_format_note_.clear();
    project_reference_note_.clear();
    project_frame_note_.clear();
    last_error_.clear();
    // 这一格跟着会话走，不跟着工程走 ⇒ 新工程回到这一会话的缺省预览（那一条规则只有一处：
    // the_sessions_default_preview）。
    preview_ = the_sessions_default_preview();
    outcome.ok = true;
    outcome.status = "ok";
    // 两本账都不清空：会话账与前端记录都只追加（"这一项接上了没有"的探针读的是**计数差**，
    // 清一次会把那一笔读成负数），而它们不是会话状态的一部分。
    outcome.message = had ? "new project: the session went back to empty (model / motion / undo stack / selection all cleared)"
                          : "new project: it was already an empty session (this step is still a command and still records one line)";
    return finish(std::move(outcome));
}

// 不弹模态消息框（无头下没人可点它）：失败面就是结论里的点名文本，窗口把它写进状态栏 + stderr 一行，探针原样打印。
AppOutcome AppSession::dialog_outcome(const char *command, const std::string &action,
                                      const FileDialogResult &answer) {
    AppOutcome outcome = begin(command, action);
    outcome.file_from_queue = answer.from_queue;
    outcome.file_source = answer.source;
    outcome.notes = dialog_notes(answer);
    if (answer.answered) {
        outcome.file_path = answer.path;
        return outcome;   // 拿到路径：调用方接着做事（这里只搬结论）
    }
    outcome.status = "refused";
    outcome.message = without_fail_prefix(answer.error);
    last_error_ = outcome.message;
    return finish(std::move(outcome));
}

AppOutcome AppSession::do_open_model(const std::string &resolved, const std::string &action,
                                     std::vector<std::string> notes) {
    AppOutcome outcome = begin("open_model", action);
    outcome.file_path = resolved;
    outcome.notes = std::move(notes);
    // 这是一个**新**会话 ⇒ 这一格回到缺省（与编辑器相机同一个形状：它是"看的方式"，不跨会话）。
    // 切 profile 是同一个会话重建，它不走这里。装载失败 ⇒ 原样退回。
    const std::string previous_preview = preview_;
    preview_ = the_sessions_default_preview();
    std::string error;
    if (!load(resolved, motion_path_, &error)) {
        preview_ = previous_preview;
        outcome.status = "refused";
        outcome.message = "opening model " + quote(resolved) + " failed:" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    carry_session_log(outcome);
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "opening model " + quote(resolved) + ": model name " + quote(now.model_name) + ", " +
                      std::to_string(now.bones) + " bones" +
                      (now.has_motion ? ("; the motion that is already open " + quote(now.motion_path) + " is kept as it was")
                                      : "; there is no motion yet") +
                      start_frame_hint(now);
    return finish(std::move(outcome));
}

AppOutcome AppSession::open_model(const std::string &path, const std::string &action) {
    if (!path.empty()) return do_open_model(path, action, std::vector<std::string>());
    const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenModel);
    const FileDialogResult answer = ask_for_a_path(request);
    if (!answer.answered) return dialog_outcome("open_model", action, answer);
    AppOutcome outcome = do_open_model(answer.path, action, dialog_notes(answer));
    outcome.file_source = answer.source;
    outcome.file_from_queue = answer.from_queue;
    return outcome;
}

AppOutcome AppSession::do_open_motion(const std::string &resolved, const std::string &action,
                                      std::vector<std::string> notes) {
    AppOutcome outcome = begin("open_motion", action);
    outcome.file_path = resolved;
    outcome.notes = std::move(notes);
    if (session_ == nullptr || model_path_.empty()) {
        outcome.status = "refused";
        outcome.message = "opening motion " + quote(resolved) + ": there is no model yet - a motion hangs off a model"
        " (first File -> Import PMX . VMD to import a .pmx, or open a session from a project file);"
                          " this one is a NAMED REFUSAL: no silent success and no half session left behind.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    // 装一个动作也是**新**会话（世界从起始帧重新跑起来）⇒ 这一格回到缺省；失败 ⇒ 原样退回。
    const std::string previous_preview = preview_;
    preview_ = the_sessions_default_preview();
    std::string error;
    if (!load(model_path_, resolved, &error)) {
        preview_ = previous_preview;
        outcome.status = "refused";
        outcome.message = "opening motion " + quote(resolved) + " failed:" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "opening motion " + quote(resolved) + ": frame " + std::to_string(now.start_frame) + ".." +
                      std::to_string(now.end_frame) + " (" + std::to_string(now.end_frame + 1) +
                      " frames; the end frame is the LIVE range)" + start_frame_hint(now);
    return finish(std::move(outcome));
}

AppOutcome AppSession::open_motion(const std::string &path, const std::string &action) {
    if (!path.empty()) return do_open_motion(path, action, std::vector<std::string>());
    const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenMotion);
    const FileDialogResult answer = ask_for_a_path(request);
    if (!answer.answered) return dialog_outcome("open_motion", action, answer);
    AppOutcome outcome = do_open_motion(answer.path, action, dialog_notes(answer));
    outcome.file_source = answer.source;
    outcome.file_from_queue = answer.from_queue;
    return outcome;
}

//
//   菜单那一行要一个路径：**这里**是唯一一处把"要哪种文件 / 默认文件名 / 提示语"拼成一份请求的地方。
//   行的声明只说"这个参数来自用户"，它拿到的就是这一份答案 —— 于是"一个对话框问什么"只有一处出处，
//   而"结论是哪一条"由那一行自己决定（对话框返回什么不改变它落到哪条算子上）。
FileDialogResult AppSession::ask_the_user_for_a_path(FileDialogKind kind) {
    FileDialogRequest request = file_dialog_request(kind);
    if (kind == FileDialogKind::SaveProject) request.suggested = suggested_project_name();
    if (kind == FileDialogKind::ExportBakedVmd) request.suggested = suggested_export_name();
    return ask_for_a_path(request);
}

//   「要一个路径」这条路分两半：注入队列那一半住本库（FileDialogAnswers 是全仓唯一那条队列），
//   问人那一半住界面层（真对话框 / 无头平台上那几句具名拒绝）—— 由宿主经 HostFacts::ask_a_path
//   交进来。装了它 ⇒ 交过去（窗口那一跑走的就是今天那条路，逐字相同）；没装 ⇒ 具名拒绝：
//   这个宿主没有界面层，问不到人（今天还没有这种宿主；将来无窗口的宿主上，要路径的那几条动作
//   自己收一个路径参数 —— 「要问路径那条动作自己收路径，所以它在没有窗口的宿主上照样可用」）。
FileDialogResult AppSession::ask_for_a_path(const FileDialogRequest &request) {
    if (host_.ask_a_path) return host_.ask_a_path(request, &dialogs_);
    FileDialogResult result;
    result.source = "no-interface-layer";
    result.error = "[FAIL] file dialog (" + request.what +
                   "): nobody can be asked for a path - this host has no interface layer (a real dialog belongs"
                   " to it, and asking a person belongs to it too), so nothing was done. A path-taking action"
                   " takes the path itself: drive it with an explicit path instead of asking.";
    return result;
}

// 会话自己的 [WARN]/[FAIL] 也要有一个窗口出口：它们原来只落在 meta().log 里，状态栏与「关于」都看不见。
void AppSession::carry_session_log(AppOutcome &outcome) {
    if (!session_) return;
    for (const std::string &line : session_->meta().log) outcome.notes.push_back(line);
}

AppOutcome AppSession::open_project(const std::string &path, const std::string &action) {
    std::string resolved = path;
    std::vector<std::string> notes;
    FileDialogResult origin;
    if (resolved.empty()) {
        const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenProject);
        const FileDialogResult answer = ask_for_a_path(request);
        if (!answer.answered) return dialog_outcome("open_project", action, answer);
        resolved = answer.path;
        notes = dialog_notes(answer);
        origin = answer;   // "路径从哪来"那一格（结论里要用）
    }
    AppOutcome outcome = begin("open_project", action);
    outcome.file_path = resolved;
    outcome.notes = notes;
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    // 开一个工程是**新**会话，而工程文件里没有这一格（它是"看的方式"）⇒ 回到缺省。判据钉的就是这一条：
    // 关掉工程再开，读到的是缺省，不是上一次切过的值。失败 ⇒ 原样退回。
    const std::string previous_preview = preview_;
    preview_ = the_sessions_default_preview();
    std::string error;
    if (!load_project(resolved, &error)) {
        preview_ = previous_preview;
        outcome.status = "refused";
        outcome.message = "opening project " + quote(resolved) + " failed:" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    carry_session_log(outcome);
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "opening project " + quote(resolved) + ": format=" + quote(project_format_note_) +
                      ", model reference " + quote(project_reference_note_) + " (resolved to " +
                      quote(model_path_) + "), " + std::to_string(now.bones) + " bones, frame " +
                      std::to_string(now.start_frame) + ".." + std::to_string(now.end_frame) +
                      " (LIVE range; the load record load_end=" + std::to_string(now.load_end_frame) +
                      "), standing at frame " + std::to_string(now.frame) + " frame" + project_frame_note_ +
                      start_frame_hint(now);
    return finish(std::move(outcome));
}

AppOutcome AppSession::save_project(const std::string &path, const std::string &action) {
    if (session_ == nullptr) {
        AppOutcome outcome = begin("save_project", action);
        outcome.status = "refused";
        outcome.message = "save project: there is no session yet (first new project / import PMX . VMD / open project) - "
                          "there is nothing to save and no half file to leave behind.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::string resolved = path;
    std::vector<std::string> notes;
    FileDialogResult origin;
    if (resolved.empty()) {
        FileDialogRequest request = file_dialog_request(FileDialogKind::SaveProject);
        request.suggested = suggested_project_name();
        const FileDialogResult answer = ask_for_a_path(request);
        if (!answer.answered) return dialog_outcome("save_project", action, answer);
        resolved = answer.path;
        notes = dialog_notes(answer);
        origin = answer;
    }
    AppOutcome outcome = begin("save_project", action);
    outcome.file_path = resolved;
    outcome.notes = notes;
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    ProjectEvidence evidence;
    if (!session_->save_project(resolved, &evidence)) {
        outcome.status = "refused";
        outcome.message = "saving project " + quote(resolved) + " failed:" + evidence.error +
                          " (this one is NAMED; nothing at all was touched before the write - the project file is written in one go by the existing implementation)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    project_path_ = resolved;
    //   存盘成功 ⇒ 存盘点跟到此刻那一版上（"保存成功之后不算脏"）。**失败时一个字节都不记**：
    //   上面那条失败路原样退回，于是那份改动照旧算未保存。
    save_point_edit_version_ = session_->edit_version();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "saving project " + quote(resolved) + ":" + std::to_string(evidence.document_bytes) +
                      " bytes sha256=" + evidence.document_sha256 + "; model reference " +
                      quote(evidence.model_reference) + "; the motion is EMBEDDED (bone keys " +
                      std::to_string(evidence.bone_keys) + " / morph keys " +
                      std::to_string(evidence.morph_keys) + " / camera keys " +
                      std::to_string(evidence.camera_keys) + "); end frame: the load record end=" +
                      std::to_string(evidence.record_end) + " the live value end_live=" +
                      std::to_string(evidence.live_end) + "; * saving is not an undoable action (stack depth " +
                      std::to_string(evidence.stack_depth_before) + " -> " +
                      std::to_string(evidence.stack_depth_after) + " is bit-for-bit unchanged) *";
    return finish(std::move(outcome));
}

//
// 为什么是工作线程：导出是一次分钟级的长算子调用。另一条路（UI 线程上跑算子 + 在进度回调里泵事件循环）
// 会让任意用户代码在算子的调用栈上重入 —— 用户点一下菜单就有第二份烘焙在同一段栈上跑起来。
// 代价：跨线程的数据要逐条点名（这条路上只有按值拷进 lambda 的 Params 与下面那个 mutex 保护的队列）；
// 并且算子必须能在非 UI 线程上跑 —— bake 那条路不碰 Qt、不碰 CPython、没有可变全局状态（别的算子要各自审）。
// 起线程之前把要用的会话值拷成局部量：那不是防御性复制，是「导出读的是开始那一刻的快照」这条语义。
//
//
//
//
struct ExportJob {
    std::mutex mutex;
    std::deque<OperatorProgress> pending;   // 还没交给前端的进度事件（**按序**：工作线程只 push_back）
    bool finished = false;
    bool abandoned = false;                 // 被取消 ⇒ UI 线程不再等它：结果丢掉，工作线程收尾时自己清临时目录
    OperatorResult result;
    std::string problem;
    RunStatus status = RunStatus::Ok;
    std::string worker_exception;           // 工作线程里抛出来的异常（点名；非空 ⇒ 这一跑没成）
};

std::string export_progress_text(const AppExportProgressReport &report) {
    std::string text = "; * during the export (run on a WORKER THREAD while the UI thread only pumps the event loop): frame progress " +
                       std::to_string(report.frame_events) + " (" + std::to_string(report.frame_first) +
                       ".." + std::to_string(report.frame_done) + " / " + std::to_string(report.frame_total) +
                       " frames; +1 per frame=" + yes_no(report.frame_per_frame) + ", monotonically non-decreasing=" +
                       yes_no(report.frame_monotone) + "); stage events " + std::to_string(report.stage_events) +
                       " (last: " + (report.stage.empty() ? std::string("-") : report.stage) + " " +
                       std::to_string(report.stage_step) + "/" + std::to_string(report.stage_steps) +
                       "); the event loop was asked to turn " + std::to_string(report.pumps) +
                       " times (a self-reported ledger - the evidence that the event loop really turned is the probe's own tick count);"
                       "* this export CAN BE CANCELLED (the progress cell in the window carries a cancel control: a cancel is"
                       " noticed at the next frame boundary, nothing half-written is left on disk, and the file that was already there"
                       " is untouched byte for byte) *";
    if (report.callback_errors != 0) {
        text += "; * the progress callback threw " + std::to_string(report.callback_errors) +
                " exceptions (caught and NAMED: " + report.callback_error +
                ") - the export still ran to completion and not one byte of the product changed *";
    }
    return text;
}

// 两个钩子都由调用方装；没人装 ⇒ 仍然在别的线程上跑，只是没人听。
void AppSession::set_export_progress_callback(ExportProgressCallback callback) {
    export_progress_callback_ = std::move(callback);
}

void AppSession::set_event_loop_pump(std::function<void()> pump) { pump_ = std::move(pump); }

// 置旗标这件事本身没有前提（谁都可以置，包括别的线程）；它**只对置它的那一刻正在跑的那一次**有效，
// 因为每一次导出在第一步就把旗标清掉。
void AppSession::request_export_cancel() { export_cancel_requested_.store(true); }

//
//
//
// 交出去的动作是**这个会话**的动作：算子只吃文件路径，而从工程文件打开的会话没有源 VMD（动作内嵌）⇒ 必须先物化成一个临时 VMD。
// 物化走仓库唯一的 VMD 编码器 TimelineSession::write_motion_bytes，所以两条装载路在同一次输入下交给算子的是同一批字节。
//
// 产物的字节用算子自己写出来的那份文件（原样搬到人选路径，一个字节都不重编码）：自己编码写不出烘焙的结果（逐帧稠密的物理 / IK 键）。
//
// 落盘是 <path>.part + 改名：写盘中途失败就删掉 .part，盘上原有的文件一个字节都没动；
// 算子顺手写的 manifest 写在临时目录里、随它一起删（manifest 不是 GUI 的交付物）。
AppOutcome AppSession::export_baked_vmd(const std::string &path, const std::string &action) {
    //
    // 导出期间 UI 线程在泵事件循环（窗口还能被用）⇒ 用户再点一次导出是真的够得着的：两次烘焙落在同一个临时目录上会把第一次的产物踩烂 ⇒ 点名拒绝，一个字都不写。
    // 它不是禁用整个窗口：别的命令照常可用（工作线程跑的是开始那一刻的快照）。
    if (export_in_progress_) {
        AppOutcome outcome = begin("export_baked_vmd", action);
        outcome.status = "refused";
        outcome.message = "export baked VMD: an export is ALREADY RUNNING (the previous one has not finished) - only one at a time,"
                          " two bakes would land in the same temporary directory and trample the first product. Come back once it has finished"
                          " (this export can be cancelled from the window's progress cell: the cancel is noticed at the next frame"
                          " boundary).";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_ == nullptr) {
        AppOutcome outcome = begin("export_baked_vmd", action);
        outcome.status = "refused";
        outcome.message = "export baked VMD: there is no session yet (first new project / import PMX . VMD / open project) - "
                          "there is no motion to collapse into pure FK and no half product to leave behind.";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    if (!state().has_motion) {
        AppOutcome outcome = begin("export_baked_vmd", action);
        outcome.status = "refused";
        outcome.message = "export baked VMD: this session has no motion yet (only a model) - what is baked is THIS SESSION'S MOTION,"
                          " with no motion there is nothing to collapse into pure FK. Import a .vmd first, or open a project with an embedded motion."
                          ".";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    std::string resolved = path;
    std::vector<std::string> notes;
    FileDialogResult origin;
    if (resolved.empty()) {
        FileDialogRequest request = file_dialog_request(FileDialogKind::ExportBakedVmd);
        request.suggested = suggested_export_name();
        const FileDialogResult answer = ask_for_a_path(request);
        if (!answer.answered) return dialog_outcome("export_baked_vmd", action, answer);
        resolved = answer.path;
        notes = dialog_notes(answer);
        origin = answer;
    }
    AppOutcome outcome = do_export_baked_vmd(resolved, action, std::move(notes));
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    return outcome;
}

std::string AppSession::suggested_export_name() const {
    const std::string stem = file_stem(model_path_.empty() ? std::string("model") : model_path_);
    return stem + "_baked.vmd";
}

// 顺序：先把能拒的都拒掉再动盘（拒绝时连临时目录都不建）。
AppOutcome AppSession::do_export_baked_vmd(const std::string &resolved, const std::string &action,
                                           std::vector<std::string> notes) {
    //   每一次导出在**起步时**清一次取消旗标：旗标只对「置它的那一刻正在跑的那一次」有效 ——
    //   否则一次取消会把**下一次**导出也杀掉（那是一条没人按过的取消变成静默状态的老路）。
    export_cancel_requested_.store(false);
    AppOutcome outcome = begin("export_baked_vmd", action);
    outcome.file_path = resolved;
    outcome.notes = std::move(notes);
    const auto refuse = [&outcome, this](const std::string &why) {
        outcome.status = "refused";
        outcome.message = why;
        outcome.export_problem = why;
        last_error_ = why;
        return finish(outcome);
    };

    // 与文件对话框那一层同一套判据（目录要在、目标不能是目录）：探针的 op 显式给路径、绕过了那一层，所以命令这一层必须自己兜住。
    const std::filesystem::path fs_target = std::filesystem::u8path(resolved);
    const std::filesystem::path parent = fs_target.parent_path();
    std::error_code fs_error;
    if (!parent.empty() && !std::filesystem::is_directory(parent, fs_error)) {
        return refuse("export baked VMD " + quote(resolved) + ": the DIRECTORY to write into does not exist:" +
                      quote(parent.string()) + " - create the directory first, then export; this layer does NOT create the directory for you,"
                      " and leaves NO half product behind.");
    }
    if (std::filesystem::is_directory(fs_target, fs_error)) {
        return refuse("export baked VMD " + quote(resolved) + ": the target is already a DIRECTORY, cannot write into it - "
                      "the product path must point at a file (this layer does not guess which one you meant).");
    }
    //   目标位置上原本有没有文件（取消时的结论要说清「原有的那份一个字节都没动」还是「这一次没写出任何文件」）：
    //   取在**这一跑动盘之前**，所以它说的是这一跑之前的事实。
    std::error_code target_probe_error;
    const bool target_existed = std::filesystem::is_regular_file(fs_target, target_probe_error);

    outcome.export_attempted = true;
    std::vector<std::uint8_t> motion_bytes;
    std::string encode_error;
    if (!session_->write_motion_bytes(&motion_bytes, &encode_error)) {
        return refuse("export baked VMD: encoding THIS SESSION'S MOTION into VMD failed:" + encode_error +
                      " (the only encoder = reproduce_motion in eval/vmd_draft.h) - not one byte was written out.");
    }
    outcome.export_motion_bytes = motion_bytes.size();
    outcome.export_motion_sha256 = sha256_of_bytes(motion_bytes);
    outcome.export_motion_matches_source = session_->carrier().matches_source;

    const std::filesystem::path temp_root = std::filesystem::temp_directory_path(fs_error);
    if (fs_error) {
        return refuse("export baked VMD: cannot get the system temporary directory (" + fs_error.message() +
                      ") - the operator needs an output directory and without it there is nothing to run (not one byte was written out).");
    }
    // 摘要取的是**绝对**目标路径：同一个相对路径在两个 checkout 下是两个目标，用相对路径当键会把
    // 它们指进同一个目录、互相删对方的产物。名字里再带进程身份 —— 同一台机器上两个进程导出同一个
    // 目标时也各用各的目录（同一个目标重复导出不再靠复用目录来"不越积越多"）。
    std::error_code absolute_error;
    const std::filesystem::path absolute_target = std::filesystem::absolute(fs_target, absolute_error);
    const std::string scratch_key = (absolute_error ? fs_target : absolute_target).u8string();
    const std::filesystem::path scratch =
        temp_root /
        ("mmdm-export-baked-vmd-" + sha256_of_text(scratch_key).substr(0, 16) + "-" + unique_suffix("run"));
    std::filesystem::remove_all(scratch, fs_error);
    std::filesystem::create_directories(scratch, fs_error);
    if (fs_error) {
        return refuse("export baked VMD: cannot create the temporary directory " + quote(scratch.string()) + ":" +
                      fs_error.message() + " (not one byte was written out)");
    }
    outcome.export_scratch = scratch.string();
    const std::filesystem::path session_motion = scratch / "session-motion.vmd";
    {
        std::string write_error;
        if (!write_binary_bytes(session_motion.string(), motion_bytes.data(), motion_bytes.size(),
                                &write_error)) {
            std::filesystem::remove_all(scratch, fs_error);
            return refuse("export baked VMD: cannot write the temporary motion file " + quote(session_motion.string()) + ":" +
                          write_error + " (the temporary directory has been deleted; not one byte was written out)");
        }
    }
    outcome.export_motion_path = session_motion.string();

    //
    // 参数语义与 CLI 的 mmdm bake 同一套：profile none ⇒ --physics off（没有步进器 ⇒ 烘出来的就是窗口里那份 FK/IK）；
    // 别的 profile ⇒ --profile <名> --substeps <n> --physics on（--substeps 不配 --physics off：算子自己拒绝那个组合）。
    const TimelineRun &meta = session_->meta();
    const int start_frame = meta.start_frame;
    const int end_frame = static_cast<int>(session_->timeline_end());
    mmdm::Params params;
    params["model"] = model_path_;
    params["motion"] = session_motion.string();
    params["output-dir"] = scratch.string();
    params["start"] = std::to_string(start_frame);
    params["end"] = std::to_string(end_frame);
    if (meta.profile == "none" || meta.profile.empty()) {
        params["physics"] = "off";
    } else {
        params["physics"] = "on";
        // **身份**（T05）：交给算子的是会话**解析到的那一份**（来自文件 = 那条路径；来自内置默认 = 本次
        // 请求的那个拼写），外加它的来源摘要。只交名字（meta.profile 是 profile 的 name 字段）就等于让
        // 算子按名字重新解析一次 —— 同名的另一份文件会让导出的世界不是窗口里那个。
        params["profile"] = meta.profile_handover.empty() ? meta.profile : meta.profile_handover;
        if (!meta.profile_sha256.empty()) params["profile-sha256"] = meta.profile_sha256;
        // **有效值**（T07）：世界的重力是工程输入（工程文件里那一格优先；没有工程时才是 profile 的默认值），
        // 所以把它一起交给 bake —— 只交 profile 会让导出的世界用 profile 自己那份重力，于是"窗口跑 -50、
        // 导出跑 -98"又是两条路两个世界。
        params["gravity"] = number_text(meta.gravity.x) + "," + number_text(meta.gravity.y) + "," +
                            number_text(meta.gravity.z);
        params["substeps"] = std::to_string(meta.substeps);
    }
    std::string params_text;
    for (const auto &entry : params) {
        if (!params_text.empty()) params_text += " ";
        params_text += entry.first + "=" + quote(entry.second);
    }
    outcome.export_operator = "bake";
    outcome.export_params = params_text;

    //
    // UI 线程只做三件事：泵事件循环（窗口在烘焙期间真的在转）、抽干进度（工作线程排的队 -> 进度回调，只有主线程能做；
    // 回调抛异常 ⇒ 兜住 + 点名，继续跑），以及在**进度边界**上查一次取消旗标。
    //
    const std::string export_model_path = model_path_;
    const long long export_frame_total = end_frame - static_cast<long long>(start_frame) + 1;

    std::shared_ptr<ExportJob> job = std::make_shared<ExportJob>();
    const auto deliver = [&outcome, this](const OperatorProgress &event) {
        AppExportProgressReport &report = outcome.export_progress;
        if (event.kind == OperatorProgress::Kind::Frames) {
            if (report.frame_events == 0) {
                report.frame_first = event.done;
            } else {
                if (event.done < report.frame_done) report.frame_monotone = false;
                if (event.done != report.frame_done + 1) report.frame_per_frame = false;
            }
            ++report.frame_events;
            report.frame_done = event.done;
            report.frame_total = event.total;
        } else {
            ++report.stage_events;
            report.stage = event.stage;
            report.stage_step = event.step;
            report.stage_steps = event.steps;
        }
        if (!export_progress_callback_) return;   // 没人装 = 一条事件都不交给前端（纪律②：旁听）
        try {
            AppExportProgress front;
            front.frame_kind = event.kind == OperatorProgress::Kind::Frames;
            front.done = event.done;
            front.total = event.total;
            front.stage = event.stage;
            front.step = event.step;
            front.steps = event.steps;
            export_progress_callback_(front);
        } catch (const std::exception &error) {
            ++report.callback_errors;
            if (report.callback_error.empty()) {
                report.callback_error = std::string("the progress callback threw an exception:") + error.what();
            }
        } catch (...) {
            ++report.callback_errors;
            if (report.callback_error.empty()) {
                report.callback_error = "the progress callback threw (not a std::exception)";
            }
        }
    };
    //   取消的判定只有这一处 ：抽干队列时**每一条事件之后**查一次旗标（进度边界），外加每一次泵完
    //   事件循环之后查一次（收尾那一段 finalize 可能长时间不报帧）。一批事件挤在一起时，取消必须落在**按下
    //   那一刻**的那条边界上 —— 抽完一整批再查的话，「停在第几帧」就成了队列深度的函数。
    const auto cancel_requested = [this]() { return export_cancel_requested_.load(); };
    const auto drain = [&job, &deliver, &cancel_requested](bool *cancelled) {
        std::deque<OperatorProgress> batch;
        bool finished = false;
        {
            std::lock_guard<std::mutex> lock(job->mutex);
            batch.swap(job->pending);
            finished = job->finished;
        }
        for (const OperatorProgress &event : batch) {
            deliver(event);
            if (cancel_requested()) {
                *cancelled = true;
                break;
            }
        }
        return finished;
    };

    std::thread worker;
    try {
        worker = std::thread([job, params, scratch]() {
            // 进度出口装在这条线程上（thread_local）：它只往 job 的队列里塞事件，别的一概不碰。
            try {
                mmdm::set_operator_progress_sink([job](const OperatorProgress &event) {
                    std::lock_guard<std::mutex> lock(job->mutex);
                    job->pending.push_back(event);
                });
                job->status = run_operator("bake", params, job->result, &job->problem);
                mmdm::clear_operator_progress_sink();   // 装的那一处与清的那一处成对
            } catch (const std::exception &error) {
                job->worker_exception = error.what();
            } catch (...) {
                job->worker_exception = " (an exception that is not a std::exception)";
            }
            bool abandoned = false;
            {
                std::lock_guard<std::mutex> lock(job->mutex);
                abandoned = job->abandoned;
                job->finished = true;
            }
            // 被取消的那一趟：UI 线程早就不等它了（见下面取消那一支）。算子写出来的东西在这个**临时**
            // 目录里（含它顺手写的 manifest），随它一起收干净 —— 盘上那一个字节都不是这次导出的产物。
            if (abandoned) {
                std::error_code cleanup_error;
                std::filesystem::remove_all(scratch, cleanup_error);
            }
        });
    } catch (const std::exception &error) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": cannot start the WORKER THREAD:" + error.what() +
                      " (the bake did not run - not one byte was written out by this run; the temporary directory has been deleted)");
    }
    export_in_progress_ = true;   // 只由 UI 线程写/读（重入的那一次也在 UI 线程上）
    bool cancelled = false;
    for (;;) {
        if (pump_) {
            ++outcome.export_progress.pumps;
            try {
                pump_();
            } catch (const std::exception &error) {
                // 泵坏了不许把这一跑拖死：记一次并继续等（工作线程照样在跑）。
                if (outcome.export_progress.callback_error.empty()) {
                    outcome.export_progress.callback_error =
                        std::string("the event loop pump threw an exception:") + error.what();
                }
            } catch (...) {
                if (outcome.export_progress.callback_error.empty()) {
                    outcome.export_progress.callback_error = "the event loop pump threw (not a std::exception)";
                }
            }
        } else {
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
        }
        if (cancel_requested()) {
            cancelled = true;
            break;
        }
        if (drain(&cancelled)) break;
        if (cancelled) break;
    }
    if (cancelled) {
        //   **取消是真的**：这一层不再等它跑完（等它跑完 = 「只是不写文件、活照跑完」，那不算取消）。
        //   代价写在明处：算子那一次调用**拦不住** —— 进度出口按设计是**旁听者**（operators/progress.h
        //   纪律③：出口坏了不许打断算子），所以它剩下的时间还在跑，但它只能写进**它自己的临时目录**；
        //   那些字节一律丢掉，目标路径一个字节都不碰（装盘只有成功那一支里那一次 rename 会做）。
        //   它跑完（或写不下去）时自己把那个临时目录收干净。
        bool finished = false;
        {
            std::lock_guard<std::mutex> lock(job->mutex);
            finished = job->finished;
        }
        if (finished) {
            worker.join();   // 已经跑完的那一瞬（队列挤在一起时会撞上）：join 立刻返回，不留下悬挂线程
        } else {
            {
                std::lock_guard<std::mutex> lock(job->mutex);
                job->abandoned = true;
            }
            worker.detach();
        }
        export_in_progress_ = false;
        std::filesystem::remove_all(scratch, fs_error);   // 尽力而为：现在删得掉就现在删（工作线程收尾时再删一次）
        outcome.export_ran_operator = true;   // 算子真的跑了（只是它这一趟的结果被丢掉）
        outcome.export_cancelled = true;
        outcome.export_cancel_frame = outcome.export_progress.frame_done;
        const AppState now = state();
        //   取消落在哪条边界上要说清：0 条事件时「第 0 帧」是一句谎话（那是取消来得比第一条进度还早）；
        //   而收尾那一段（阶段名 finalize：派生逐帧稠密骨的曲线 → 编码 → 写暂存 → 改名）**一帧都不报**
        //   —— 那时帧读数已经等于总数，只说「第 N/N 帧」看起来像跑到了最后一帧。所以那一段换成点名
        //   **阶段**与**它在那一趟走到了哪里**（步号/步数，外加帧已经烘到哪儿），不拿帧号冒充那一段的进度。
        const AppExportProgressReport &export_report = outcome.export_progress;
        std::string cancelled_at;
        if (export_report.frame_done <= 0) {
            cancelled_at = "before frame 1 of " + std::to_string(export_frame_total);
        } else if (export_report.stage_events > 0 && !export_report.stage.empty() &&
                   export_report.frame_done >= export_frame_total) {
            cancelled_at = "after frame " + std::to_string(export_report.frame_done) + " of " +
                           std::to_string(export_frame_total) + " (the frame bake was complete), inside the '" +
                           export_report.stage + "' stage at step " + std::to_string(export_report.stage_step) +
                           "/" + std::to_string(export_report.stage_steps);
        } else {
            cancelled_at = "at frame " + std::to_string(export_report.frame_done) + " of " +
                           std::to_string(export_frame_total);
        }
        const std::string why =
            "export baked VMD " + quote(resolved) + ": CANCELLED " + cancelled_at +
            " (the cancel control in the window's progress cell was pressed) - NOTHING WAS INSTALLED: the target " +
            quote(resolved) +
            (target_existed ? " was not written by a single byte (the file that was already there still holds the same bytes)"
                            : " was not created at all (this run wrote no file there)") +
            ", no .part file was left behind, the temporary directory " + quote(scratch.string()) +
            " and the motion it held were deleted, and the session's undo stack is unchanged (depth " +
            std::to_string(now.undo_depth) + " cursor " + std::to_string(now.undo_cursor) +
            " -- an export was never an undoable action). The operator call that was already in flight is discarded:"
            " a listener cannot break the bake (see src/operators/progress.h), so its product is thrown away and never"
            " reaches the target. The session is free for another export.";
        outcome.status = "cancelled";
        outcome.message = why;
        outcome.export_problem = why;
        last_error_ = why;
        return finish(std::move(outcome));
    }
    worker.join();
    export_in_progress_ = false;

    outcome.export_ran_operator = true;
    OperatorResult result = std::move(job->result);
    const std::string problem = job->problem;
    const RunStatus status = job->status;
    if (!job->worker_exception.empty()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": an exception was thrown INSIDE THE WORKER THREAD:" +
                      job->worker_exception + " (the bake did not finish - the temporary directory has been deleted;"
                      " NOT ONE BYTE WAS WRITTEN OUT)");
    }
    outcome.export_operator_lines = result.log.size();
    // 算子的日志行附在结论里、不进命令日志：「每条 trigger 恰好一行」不受影响，而且这是真的跑了同一个算子的字据。
    for (const std::string &line : result.log) outcome.notes.push_back(line);
    if (status != RunStatus::Ok || !result.ok) {
        std::filesystem::remove_all(scratch, fs_error);
        const std::string why = problem.empty() ? unnamed_operator_failure(result) : problem;
        return refuse("export baked VMD " + quote(resolved) + ": the bake operator did not run (" +
                      (status == RunStatus::Ok ? std::string("the execute verdict is negative")
                                               : std::string("the operator entry refused")) +
                      ": " + why + " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }

    // 产物名用开始那一刻的模型路径算（model_path_ 在导出期间可能已经指向另一个模型）。
    const std::filesystem::path product_file = scratch / (file_stem(export_model_path) + "_baked.vmd");
    std::vector<std::uint8_t> product;
    std::string read_error;
    if (!nanoem_support::read_binary_file(product_file.string(), product, read_error)) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": the operator reports success, yet its product " +
                      quote(product_file.string()) + " cannot be read back:" + read_error +
                      " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    if (product.empty()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": the product the operator wrote is an EMPTY file (0 bytes) - "
                      "an empty product is not green (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    // 算子**自己报出**了它写的那一份（摘要与字节数取自它手里的内存）。盘上这份必须与它说的一致：
    // 「输出目录里现成的那个文件就是结果」在并发或残留时会把别的进程的中间态安装出去。
    const OperatorOutput *declared = nullptr;
    for (const OperatorOutput &output : result.outputs) {
        if (output.role == "baked_vmd") {
            declared = &output;
            break;
        }
    }
    if (declared == nullptr) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": the operator reports success, yet it did NOT NAME which"
        " product it wrote (role=baked_vmd) - without that ledger entry there is nothing to reconcile the one on disk against; it is not installed,"
                      " and success is not reported (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    const std::filesystem::path declared_path = std::filesystem::u8path(declared->path);
    if (declared_path.lexically_normal() != product_file.lexically_normal()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": the product path reported by the operator " + quote(declared->path) +
                      " is not the one it should have written " + quote(product_file.string()) +
                      " (the ledger does not match so nothing is installed; the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    const std::string disk_sha = sha256_of_bytes(product);
    if (declared->bytes != static_cast<long long>(product.size()) || declared->sha256 != disk_sha) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": the product reported by the operator is " +
                      std::to_string(declared->bytes) + " bytes sha256=" + declared->sha256 + ", the one on disk is " +
                      std::to_string(product.size()) + " bytes sha256=" + disk_sha +
                      " - the two are not the same batch of bytes (what was read is not the one the operator just wrote); it is not installed and success is not reported"
                      " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    const std::string part_path = resolved + "." + unique_suffix("part");
    std::string write_error;
    if (!write_binary_bytes(part_path, product.data(), product.size(), &write_error)) {
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": writing to disk failed:" + write_error +
                      " (the temporary file " + quote(part_path) + " has been deleted - NO half product is left; the file that was there on disk"
                      " is untouched by a single byte)");
    }
    std::filesystem::rename(std::filesystem::u8path(part_path), fs_target, fs_error);
    if (fs_error) {
        const std::string why = system_error_text(fs_error);
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": renaming the temporary file into the product failed:" + why +
                      " (the temporary file has been deleted - NO half product is left; the file that was there on disk is untouched by a single byte)");
    }
    std::filesystem::remove_all(scratch, fs_error);   // 临时目录（含算子的 manifest.json）随它删掉

    outcome.export_ok = true;
    outcome.export_product_path = resolved;
    outcome.export_product_bytes = product.size();
    outcome.export_product_sha256 = disk_sha;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.product_summary = "export baked VMD: the product " + quote(resolved) + " " +
                              std::to_string(outcome.export_product_bytes) + " bytes sha256=" +
                              outcome.export_product_sha256;
    outcome.message = "export baked VMD " + quote(resolved) + ": the product " +
                      std::to_string(outcome.export_product_bytes) + " bytes sha256=" +
                      outcome.export_product_sha256 + "; what run_operator(\"bake\") through the OPERATOR ENTRY runs is"
                      " is the SAME operator (arguments:" + params_text + "); the motion handed to the operator is THIS SESSION'S MOTION"
                      " (materialised " + std::to_string(outcome.export_motion_bytes) + " bytes sha256=" +
                      outcome.export_motion_sha256 + ", the single encoder reproduce_motion; byte-for-byte identical to the source motion=" +
                      (outcome.export_motion_matches_source ? "1" : "0") + "); * the source PMX / source VMD "
                      "are not written by a single byte, and the product directory holds exactly one more file (the operator manifest is written into the temporary directory and"
                      " was deleted along with it) *" +
                      export_progress_text(outcome.export_progress);
    return finish(std::move(outcome));
}

AppOutcome AppSession::set_frame(int frame, const std::string &action) {
    AppOutcome outcome = begin("set_frame", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "set_frame(" + std::to_string(frame) +
                          "): there is no session yet (first new project / import a model) - there is nowhere to put the frame number";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    //   挪游标**不动世界**：谁要这一帧的读数谁点名（要画的窗口点名装配、属身面板点名姿态、导出
    //   那条路自己点名）。所以这一条命令的账里"求值重放"那一相一次都不增长 —— 规格里"端口那条路
    //   默认什么都不算"说的就是它。越界判据照旧具名拒绝（跳过求值不跳过检查）。
    if (!session_->move_cursor(static_cast<FrameIndex>(frame))) {
        outcome.status = "refused";
        outcome.message = "set_frame(" + std::to_string(frame) + ") was refused:" + session_->last_error();
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    const int world = session_->world_frame();
    outcome.message = "set_frame(" + std::to_string(frame) + "): the cursor stands at frame " +
                      std::to_string(session_->display_frame()) + " and the world stands at frame " +
                      std::to_string(world) +
                      (world == session_->display_frame()
                           ? " (this frame's readings are the ones the world produced)"
                           : " (this frame has NOT been run yet: the world runs when a read that needs it is named)");
    return finish(std::move(outcome));
}

std::string AppSession::reevaluate_at_the_live_frame() {
    if (session_ == nullptr) return std::string();
    const int start = session_->meta().start_frame;
    const int live_end = static_cast<int>(session_->timeline_end());
    int target = session_->display_frame();
    std::string note;
    if (target < start || target > live_end) {
        const int old = target;
        target = start;
        note = "(this step made the live range [" + std::to_string(start) + ", " +
               std::to_string(live_end) + "], and the frame it stood at before, " + std::to_string(old) +
               ", is not inside it => the session stands at the start frame " + std::to_string(start) + ")";
    }
    session_->go_to(static_cast<FrameIndex>(target));
    if (!session_->last_error().empty()) {
        note += "(the re-evaluation failed:" + session_->last_error() + ")";
    }
    return note;
}

//   撤销那条路的收尾：帧缓存与世界已经在 TimelineSession::undo() 里作废过，这里只把那一帧重跑一遍。
void AppSession::reevaluate_after_edit(AppOutcome *outcome) {
    if (outcome == nullptr) return;
    outcome->message += reevaluate_at_the_live_frame();
}

//   一次编辑之后的**收尾**（控制端口那条 invoke 路要的就是它）：活范围重算 + 帧缓存与世界作废，
//   然后站在活范围里的那一帧上重新求值。窗口那几条编辑路各自做这两步（GizmoSession 在 seam 之后
//   调 timeline 的 refresh_after_edit，再求值那一帧）—— 这一格是同一件事，只是不带命令日志。
std::string AppSession::refresh_after_edit() {
    if (session_ == nullptr) return std::string();
    session_->refresh_after_edit();
    return reevaluate_at_the_live_frame();
}

AppOutcome AppSession::undo_or_redo(bool undo_direction, const std::string &action) {
    const char *command = undo_direction ? "undo" : "redo";
    AppOutcome outcome = begin(command, action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = std::string(undo_direction ? "undo" : "redo") +
                          ": there is no session yet (first new project / import a model) - there is no edit to undo";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const UndoOutcome step = undo_direction ? session_->undo() : session_->redo();
    outcome.undo_attempted = true;
    outcome.undo_depth_before = step.depth_before;
    outcome.undo_depth_after = step.depth_after;
    outcome.undo_cursor_before = step.cursor_before;
    outcome.undo_cursor_after = step.cursor_after;
    outcome.undo_label = step.label;
    outcome.undo_deltas = step.deltas;
    outcome.undo_problem = step.problem;
    if (!step.ok) {
        outcome.status = "refused";
        outcome.message = std::string(undo_direction ? "undo" : "redo") + " did not happen:" + step.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = std::string(undo_direction ? "undo" : "redo") + " " + quote(step.label) + ":" +
                      std::to_string(step.deltas) + " deltas; depth " +
                      std::to_string(step.depth_before) + " -> " + std::to_string(step.depth_after) +
                      ", cursor " + std::to_string(step.cursor_before) + " -> " +
                      std::to_string(step.cursor_after) + " (one step = one gesture)";
    // 编辑之后帧缓存与世界都作废 ⇒ 同一帧重跑求值，否则上传的是编辑前的字节。
    reevaluate_after_edit(&outcome);
    return finish(std::move(outcome));
}

AppOutcome AppSession::undo(const std::string &action) { return undo_or_redo(true, action); }
AppOutcome AppSession::redo(const std::string &action) { return undo_or_redo(false, action); }

//
AppOutcome AppSession::select_index(int index, const char *command, const std::string &action,
                                    const std::string &extra) {
    AppOutcome outcome = begin(command, action);
    if (session_ == nullptr || session_->scene().models.empty()) {
        outcome.status = "refused";
        outcome.message = "selected bone #" + std::to_string(index) + ": there is no model yet (a selection is a bone index of the model)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const DeformSkeleton &skeleton = session_->scene().models[0].skeleton;
    const int bones = static_cast<int>(skeleton.bones.size());
    if (index < 0 || index >= bones) {
        outcome.status = "refused";
        outcome.message = "selected bone #" + std::to_string(index) + ": this model has only " + std::to_string(bones) +
                          " bones (legal indices 0.." + std::to_string(bones - 1) + ") - an out of range index must not be silently clamped";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = "selected bone #" + std::to_string(index) +
                          ": the operator session is not attached to this session (that is a defect: the loading path must adopt it)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    GizmoOp op;
    op.kind = GizmoOp::Kind::SelectBone;
    op.bone = index;
    const GizmoOpResult result = gizmo_.run_op(op, 0);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = "selected bone #" + std::to_string(index) + ": the operator session refused:" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "selected bone #" + std::to_string(index) + " " + quote(selected_bone_name()) +
                      "(a viewport pick and an outline row click land on the SAME selected_bone and the same verdict)" + extra;
    return finish(std::move(outcome));
}

AppOutcome AppSession::select_bone(int index, const std::string &action) {
    return select_index(index, "select_bone", action, std::string());
}

AppOutcome AppSession::select_model(const std::string &action) {
    AppOutcome outcome = begin("select_model", action);
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = "select model: there is no session yet (first File -> New Project / Import PMX . VMD)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    gizmo_.clear_selection();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "the MODEL (not a bone) was selected: the bone selection is cleared (selected_bone=-1) - row 0 of the outline is the model row;"
                      " the viewport and the outline look at that one state";
    return finish(std::move(outcome));
}

//
AppOutcome AppSession::pick(float px, float py, const std::string &action) {
    AppOutcome outcome = begin("pick", action);
    outcome.pick_attempted = true;
    outcome.pick_px = px;
    outcome.pick_py = py;
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = "viewport pick (" + number_text(px) + ", " + number_text(py) +
                          "): there is no session yet (first new project / import a model) - picking wants the bone world positions computed by the evaluator";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    GizmoOp op;
    op.kind = GizmoOp::Kind::Pick;
    op.px = px;
    op.py = py;
    const GizmoOpResult result = gizmo_.run_op(op, 0);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = "viewport pick (" + number_text(px) + ", " + number_text(py) +
                          ") was refused:" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::string evidence = "; pixel (" + number_text(px) + ", " + number_text(py) + "): candidates " +
                                 std::to_string(result.candidates) + " bones / hit " +
                                 std::to_string(result.hits) + " bones, verdict " +
                                 (result.picked ? (result.source.empty() ? std::string("-") : result.source)
                                                : std::string("(no criterion hit at all)")) +
                                 ", t=" + number_text(result.t);
    if (!result.picked) {
        gizmo_.clear_selection();
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = "viewport pick (" + number_text(px) + ", " + number_text(py) + "): no bone was hit" +
                          evidence + " => the selection is cleared (that is not a failure: clicking empty space selects nothing)";
        return finish(std::move(outcome));
    }
    AppOutcome selected = select_index(result.bone, "pick", action, evidence);
    selected.pick_attempted = true;
    selected.pick_hit = true;
    selected.pick_bone = result.bone;
    selected.pick_bone_name = result.bone_name;
    selected.pick_source = result.source;
    selected.pick_t = result.t;
    selected.pick_px = px;
    selected.pick_py = py;
    selected.pick_candidates = result.candidates;
    selected.pick_hits = result.hits;
    return selected;
}

AppOutcome AppSession::edit_pose(const std::string &component, double value, const std::string &action) {
    AppOutcome outcome = begin("edit_pose", action);
    outcome.edit_component = component;
    outcome.edit_value = value;
    const std::string what = "change number (" + component + " = " + number_text(value) + ")";
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = what + ": there is no session yet (first File -> New Project / Import PMX . VMD) - there is no motion to write";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::string bone_name = selected_bone_name();
    if (bone_name.empty()) {
        outcome.status = "refused";
        outcome.message = what + ": NO BONE IS SELECTED YET - on which bone should this number be written?"
        " (click a bone in the viewport, or click a row in the outline; row 0 of the outline is the MODEL, not a bone)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    GizmoPoseEditRequest request;
    request.frame = session_->display_frame();
    request.bone_name = bone_name;
    request.component = component;
    request.value = value;
    const GizmoOpResult result = gizmo_.edit_pose_component(request, 0);
    fill_edit(&outcome, result);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = what + " was refused:" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_component = component;
    outcome.edit_value = value;
    outcome.message = what + ": bone #" + std::to_string(result.bone) + " " + quote(bone_name) + " frame " +
                      std::to_string(result.frame) + " written into the motion (through the operator '" +
                      result.edit.operator_name + "' of the write-back seam: status=" + result.edit.status + ", wrote_edit=" +
                      (result.edit.wrote_edit ? "1" : "0") + ", overwrote " +
                      (result.edit_has_rotation ? "rotation" : "translation") + " component; undo stack depth " +
                      std::to_string(session_->undo_depth()) + " / cursor " +
                      std::to_string(session_->undo_cursor()) + ")";
    return finish(std::move(outcome));
}

AppOutcome AppSession::keypose(const std::string &bone_name, int frame, const std::string &action) {
    AppOutcome outcome = begin("keypose", action);
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = "key pose: there is no session yet (first File -> New Project / Import PMX . VMD) - there is no motion to write";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::string name = bone_name;
    if (name.empty()) name = selected_bone_name();
    if (name.empty()) {
        outcome.status = "refused";
        outcome.message = "key pose: NO BONE IS SELECTED YET - the pose seen on this frame is to be written as a key on WHICH bone?"
        " (click a bone in the viewport, or click a row in the outline; row 0 of the outline is the MODEL, not a bone)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int target = frame < 0 ? session_->display_frame() : frame;
    GizmoOp op;
    op.kind = GizmoOp::Kind::KeyPose;
    op.edit_bone = name;
    op.edit_frame = target;
    const GizmoOpResult result = gizmo_.run_op(op, 0);
    fill_edit(&outcome, result);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = "key pose (bone '" + name + "' frame " + std::to_string(target) + ") was refused:" +
                          result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_bone = name;
    outcome.edit_frame = target;
    outcome.message = "key pose: bone #" + std::to_string(result.bone) + " " + quote(name) + " frame " +
                      std::to_string(target) + " wrote one key (through the operator '" +
                      result.edit.operator_name + "' of the write-back seam: wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") +
                      "; the pose sha256 of this frame " +
                      result.pose_before_sha256 + " -> " + result.pose_after_sha256 +
                      " (identical => the frame you saw was not changed by this key write); undo stack depth " +
                      std::to_string(session_->undo_depth()) + " / cursor " +
                      std::to_string(session_->undo_cursor()) + ")";
    return finish(std::move(outcome));
}

AppOutcome AppSession::mouse_op(const GizmoOp &op, const std::string &action) {
    const char *command = op.kind == GizmoOp::Kind::Grab ? "grab_viewport" : "drag_viewport";
    AppOutcome outcome = begin(command, action);
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = std::string("viewport mouse (") + command +
                          "): there is no session yet (first new project / import a model) - dragging wants the bones computed by the evaluator";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const GizmoOpResult result = gizmo_.run_op(op, 0);
    fill_edit(&outcome, result);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = std::string("viewport mouse (") + command + "): " + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = std::string("viewport mouse (") + command + "): pixel (" + number_text(op.x0) + ", " +
                      number_text(op.y0) + ") -> (" + number_text(op.x1) + ", " + number_text(op.y1) +
                      "), bone #" + std::to_string(result.bone) + " " + quote(result.bone_name) +
                      ", handle " + result.axis_name + ", the transform of this drag " + result.transform_sha256 +
                      "; write-back seam:" + (result.edit.attempted
                                          ? ("the operator '" + result.edit.operator_name + "' status=" +
                                             result.edit.status + " wrote_edit=" +
                                             (result.edit.wrote_edit ? "1" : "0") + " the uploaded bytes changed=" +
                                             (result.upload_changed ? "1" : "0"))
                                          : std::string("did NOT REACH THE WRITE-BACK (this grab produced no edit)"));
    return finish(std::move(outcome));
}

AppOutcome AppSession::refuse(const std::string &command, const std::string &action,
                              const std::string &message) {
    AppOutcome outcome = begin(command.c_str(), action);
    outcome.status = "refused";
    outcome.message = message;
    last_error_ = message;
    return finish(std::move(outcome));
}

//
// 全部现读会话（换过 profile 之后这里当场换一份）：没有缓存，也没有第二份拼写。
//
// **只读**：这里一次求值都不做、世界与帧号一个都不动（走 frame_state，不走 go_to）—— 它被
// 「关于」框 / 帮助输出 / 窗口探针的 [PHYSICS] 行调用，那些都是**读**；走请求那条路会让「打开关于」
// 顺带把世界重建一遍，也会把「这一帧推进过没有」这个已经算出来的结论冲掉。
AppPhysics AppSession::physics() {
    AppPhysics evidence;
    if (session_ == nullptr) return evidence;
    const TimelineRun &meta = session_->meta();
    evidence.has_session = true;
    evidence.profile = meta.profile;
    evidence.profile_origin = meta.profile_origin;
    evidence.substeps = meta.substeps;
    evidence.step_seconds = meta.step_seconds;
    evidence.stepper = meta.physics_advanced;
    const int frame = session_->display_frame();
    if (frame < 0) return evidence;
    const TimelineFrameState state = session_->frame_state(static_cast<FrameIndex>(frame));
    evidence.frame = frame;
    if (!state.present) return evidence;   // 这一帧还没有算过 ⇒ 如实说没有，不代替调用方去算
    evidence.advanced = state.frames.physics_advanced;
    evidence.bones = state.frames.bone_count;
    evidence.bone_sha256 = state.frames.bone_sha256;
    evidence.world_sha256 = state.frames.world_sha256;
    evidence.local_sha256 = state.frames.local_sha256;
    evidence.pose_sha256 = state.frames.pose_sha256;
    evidence.vertex_sha256 = state.frames.vertex_sha256;
    evidence.digest = state.frames.digest;
    return evidence;
}

// 点名要的证据：这份动作**此刻**编码出来的产物字节与它的 sha256（每次点名都真的编一遍）。
// 编辑数据那 64 位不在这条路上 —— 它是另一条点名请求（digest）的事，算它的是摘要算子：一条
// 请求答什么，谁点了名就是谁付了这笔钱。
AppEvidence AppSession::evidence() {
    AppEvidence evidence;
    if (session_ == nullptr) return evidence;
    evidence.has_session = true;
    const EditProductEvidence product = product_evidence(*session_);
    evidence.product_ok = product.ok;
    evidence.product_bytes = product.bytes;
    evidence.product_sha256 = product.sha256;
    evidence.problem = product.problem;
    return evidence;
}

// 那条算子：读数交给调用方（好让它进这一条命令自己的答案），命令日志照常留**恰好一行**。
AppOutcome AppSession::evidence_command(AppEvidence *reading, const std::string &action) {
    AppOutcome outcome = begin("evidence", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "evidence: there is no session yet (first File -> New Project / Import PMX . VMD)"
        " - there is no motion to encode into a product";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppEvidence found = evidence();
    if (reading != nullptr) *reading = found;
    if (!found.product_ok) {
        outcome.status = "refused";
        outcome.message = "evidence: the product this session's motion encodes to right now cannot be"
        " produced (" + found.problem + "); nothing was done";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "evidence: this session's motion encodes to " + std::to_string(found.product_bytes) +
                      " bytes, sha256=" + found.product_sha256 +
                      " (produced because this request named it)";
    return finish(std::move(outcome));
}

//
// 点名要的摘要（算子 digest）：**由摘要算子算** —— 本仓唯一按请求算内容摘要的地方
//。这条命令自己一个字节都不喂：三个作用域各自的喂法住在 digest_sources.cpp
// 那一份宿主视图里（与今天产这三个值的是同一处代码、同一个顺序）。
//
// 它只做三件事：把声明里那四格原样交给算子、把这一次借的宿主视图挂上、把算子交回来的那 64 位
// 放进这一条命令自己的答案。**绕过算子直接调 edit_digest_now() 就是第二条缝**，所以这里的
// call_operator() 不是可有可无的一层。
AppOutcome AppSession::digest_command(const std::string &scope, const std::string &frame,
                                      const std::string &start_frame, const std::string &preview,
                                      AppDigest *reading, const std::string &action) {
    AppOutcome outcome = begin("digest", action);
    AppDigest found;
    found.has_session = session_ != nullptr;
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "digest: there is no session yet (first File -> New Project / Import PMX . VMD)"
                          " - there are no bytes to digest";
        last_error_ = outcome.message;
        if (reading != nullptr) *reading = found;
        return finish(std::move(outcome));
    }
    AppSessionDigests sources(this);
    Params params;
    params["scope"] = scope;
    //   "None"（与空串）都是"这一格没点名"：这一族既有的写法（算子 keypose 用的是同一个约定）。
    //   算子那边对它的处理与这里一致（没点名 = 用会话此刻那一份；点名了 = 钉子，对不上就拒绝）。
    if (!frame.empty() && frame != "None") params["frame"] = frame;
    if (!start_frame.empty() && start_frame != "None") params["start_frame"] = start_frame;
    if (!preview.empty() && preview != "None") params["preview"] = preview;

    //   这一次借给算子的交互上下文：会话的场景与摘要的宿主视图。借用只活到这次调用结束（sources
    //   是这条命令本地的）。**借哪一份场景问的是算子自己的声明**：摘要算子一个字节都不写，于是它
    //   拿到的只有只读视图 —— 点名要一份摘要是一条只读请求，它不涨编辑版本号，身份那一格也就不
    //   因为"中途有人求过摘要"而不同。
    InteractionContext ctx;
    borrow_session_for_operator(kContentDigestOperatorName, session_.get(), &ctx);
    ctx.active_model = 0;
    ctx.frame = static_cast<FrameIndex>(session_->display_frame());
    ctx.digest_sources = &sources;

    OperatorResult result;
    std::string problem;
    const CallStatus status = call_operator(kContentDigestOperatorName, params, result,
                                            ExecutionPath::Invoke, &ctx, &problem);
    const bool refused = status != CallStatus::Ran || !result.ok;
    if (refused) {
        const std::string why = one_line_verdict_text(result.log);
        outcome.status = "refused";
        outcome.message = !why.empty()
                              ? why
                              : (problem.empty()
                                     ? ("digest: the content digest operator '" + std::string(kContentDigestOperatorName) +
                                        "' did not run, so no digest was computed")
                                     : ("digest: " + problem + " (nothing was computed)"));
        last_error_ = outcome.message;
        if (reading != nullptr) *reading = found;
        return finish(std::move(outcome));
    }
    found.scope = scope;
    found.value = sources.last_value();
    //   这一份是关于哪一帧的："某一帧"就是点名的那一帧，"视口那一批字节"是会话此刻那一帧，
    //   编辑数据与帧无关（那一格缺席）。
    if (found.scope != std::string(kDigestScopeEditData)) {
        found.frame = session_->display_frame();
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = one_line_verdict_text(result.log);
    if (reading != nullptr) *reading = found;
    return finish(std::move(outcome));
}

//
bool AppSession::reload_with_profile(const std::string &profile, std::string *error) {
    if (session_ == nullptr) {
        if (error != nullptr) *error = "there is no session yet - there is no profile to switch";
        return false;
    }
    if (session_->from_project()) {
        return load_project(project_path_, error, profile);
    }
    return load(model_path_, motion_path_, error);
}

//
// 切的是会话的 profile（切一次 = 用新 profile 重建会话）⇒ 窗口里看见的与导出的永远是同一份；失败 ⇒ 会话与这次的选择原样退回。
AppOutcome AppSession::toggle_physics(const std::string &action) {
    AppOutcome outcome = begin("toggle_physics", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "physics preview: there is no session yet (first File -> New Project / Import PMX . VMD / Open Project) - "
                          "without a session there is no profile to switch; this step changes not a single field and leaves no half product.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const TimelineRun &meta = session_->meta();
    const std::string from = meta.profile;
    const bool was_physics = meta.physics_advanced;
    const std::string target = was_physics ? std::string("none") : physics_profile_;
    const std::string previous_choice = profile_choice_;
    profile_choice_ = target;   // 会话的那**一个**选择开关（之后的装载也照它）
    std::string error;
    if (!reload_with_profile(target, &error)) {
        profile_choice_ = previous_choice;   // 失败 ⇒ 选择也退回去（不许留下"选了却没生效"的状态）
        outcome.status = "refused";
        outcome.message = "physics preview: switching the profile of the session from '" + from + "' to '" + target +
                          "' did not happen:" + error + " (the old session and this selection are kept as they were - switching the profile is a"
                          " LOAD, and a failure must leave no half session behind)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "physics preview: " + std::string(was_physics ? "off" : "on") + " - the profile of the session is '" +
                      from + "' -> '" + now.profile + "' (source " + now.profile_origin + ", substeps " +
                      std::to_string(now.substeps) + ", physics=" + std::string(now.physics ? "on" : "off") +
                      "); * the session was REALLY REBUILT (TimelineSession::open: the stepper and the evaluator are both the new profile "
                      "one) => the preview and the EXPORT use the same profile *. The cost stated plainly: a rebuild = the undo stack and the selection"
                      " are cleared and the cursor goes back to the start frame " + std::to_string(now.start_frame) + ".";
    return finish(std::move(outcome));
}

// 切这一格 = **设值**（不是取反）：名字合法就落下去，不合法就点名拒绝、什么都不做、**不退回缺省**。
// 为什么不是取反：调用方不该先知道此刻是哪一份才能说出切完是哪一份。
//
// 这一步**不算一次编辑**：不进撤销栈、不改脏、不动编辑数据一个字节，也不重建会话。但它**会**把世界
// 带到这一格该在的地方（那是这一格的意义）：切到导出 = **同步**重建 + 从起始帧连续跑到你站的这一帧
// （含预滚）—— 这条命令返回时"我在导出预览"就是真的；切回实时 = 接着那份世界继续走（不重新播种）。
// 两件事都住在会话里（世界怎么推进是它的账），这里只把读数接进这一条命令的结论。
AppOutcome AppSession::set_preview(const std::string &name, const std::string &action) {
    AppOutcome outcome = begin("set_preview", action);
    // 名字到策略的映射只有一处（world_start_point_for）：这里只问一次，答案同时就是"这个名字合法吗"。
    WorldStartPoint point = WorldStartPoint::StartFrame;
    if (!world_start_point_for(name, &point)) {
        outcome.status = "refused";
        outcome.message = "set_preview: '" + name + "' is not one of the two previews ('" + kPreviewExport +
                          "' / '" + kPreviewRealTime + "') - nothing was done and the cell is STILL '" +
                          preview_ + "' (an unknown name is refused by name; it never falls back to the default).";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::string from = preview_;
    // 世界那一侧先跟上，这一格才落下去：落下了而世界没跟上，就是"说是在导出预览、交出来的却是另一份"
    // —— 那正是这一族要消灭的那种读数。没有会话时没有世界可带（这一格照样落下去：装载时由它定）。
    PreviewSwitchReadings moved;
    if (session_ != nullptr) {
        moved = session_->switch_preview(point);
        if (!moved.ok) {
            outcome.status = "refused";
            outcome.message = "set_preview: the session cannot move the world to the '" + name +
                              "' preview:" + moved.problem +
                              " - the cell is STILL '" + preview_ + "' (the two must agree: a cell that says"
                              " one thing while the world is the other is exactly what must not happen).";
            last_error_ = outcome.message;
            return finish(std::move(outcome));
        }
    }
    preview_ = name;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "set_preview: this session is now in the '" + name + "' preview (was '" + from +
                      "'; the world starts from " + world_start_point_text(point) + ") - " +
                      (moved.ok ? moved.text
                                : std::string("there is no session yet, so there is no world to bring along"
                                              " (the cell decides what the next load runs)")) +
                      " | it is NOT an edit: no undo-stack entry, no dirty flag, and the cell does not travel"
                      " with the project (the next load runs this preview; reopening a project returns to the default).";
    return finish(std::move(outcome));
}

// 重置物理 = 一条**会话上的动作**（人点菜单与 agent 发命令走的是同一处实现）：在当前帧重新播种（丢弃历史）、
// 接着往下走。动作的字节与它的摘要一个字节都不变、帧号不变、不进撤销栈、不改脏。
//
// **只在实时预览下做事**：导出预览里每一次"要世界的读"都是从起始帧重放出来的那一份，它没有"自己的历史"
// 可言 —— 那里点名拒绝（说清这一格此刻是什么、以及那个名字），什么都不做。
AppOutcome AppSession::reset_physics(const std::string &action) {
    AppOutcome outcome = begin("reset_physics", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "reset physics: there is no session yet (first new project / import PMX . VMD /"
                          " open project) - there is no world to reseed. Nothing was done.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (preview_ != kPreviewRealTime) {
        outcome.status = "refused";
        outcome.message = "reset physics: this session is in the '" + preview_ + "' preview and only the '" +
                          kPreviewRealTime + "' preview has a world that carries its own history - in the '" +
                          preview_ + "' preview every read that needs the world replays it from the start frame,"
                          " so there is nothing to reseed. Nothing was done (switch with set_preview('" +
                          kPreviewRealTime + "') first).";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const PhysicsResetReadings reset = session_->reset_physics();
    if (!reset.ok) {
        outcome.status = "refused";
        outcome.message = "reset physics: " + reset.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    // 三个"不变"写在结论里（它们与帧号、动作字节、撤销栈三件事各对应一格读数）。
    const AppState now = state();
    outcome.message = "reset physics: " + reset.text +
                      " | it is NOT an edit and it moves nothing else: the motion is untouched (the action"
                      " bytes and their digest are one and the same), the cursor stays at frame " +
                      std::to_string(now.frame) + ", the undo stack is untouched (depth " +
                      std::to_string(now.undo_depth) + ", cursor " + std::to_string(now.undo_cursor) + ")";
    return finish(std::move(outcome));
}

//
// 写的是这个会话的求值器在此刻那一帧算出来的每骨世界矩阵，与 CLI 的 dump_bones --format json 同一批字段、同一份数值格式 ⇒ 两条独立出口可以逐位对账。
//
// 物理判据要的是骨级的量（哪根骨、哪一帧、差多少 MMD 单位），而上传摘要只覆盖蒙皮顶点字节 —— 那件事在摘要里看不见。
//
// 一个名字两条路：无头那条路（把一个模型文件过一遍动作、逐帧写）实现在算子层那一处，两条路共用
// 这里这一个结论。交互那条路上 --model 是一根**钉子**（见下面那一格）。
AppOutcome AppSession::dump_bones(const std::string &path, const std::string &action,
                                  const std::string &model_pin) {
    AppOutcome outcome = begin("dump_bones", action);
    outcome.bones_dump_attempted = true;
    outcome.bones_dump_path = path;
    if (path.empty()) {
        outcome.status = "refused";
        outcome.message = "the bone exit wants a PRODUCT PATH (--op dump-bones:<path>) - without a path there is"
        " nothing to write; not one byte was written.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "the bone exit: there is no session yet (first File -> New Project / Import PMX . VMD / Open Project)"
                                     "- without a session there is no skeleton to hand over; not one byte was written.";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_->scene().models.empty()) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "the bone exit: this session has no model instance yet - there is no skeleton to hand over (import a .pmx first)"
                                     "; not one byte was written.";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    //   --model 在这一条路上是一根**钉子**，不是装饰：点名了就必须是**这个会话此刻那个模型**
    //   （省略或 None = 用它）。这一份事实只有这里看得见（这个会话是从哪个文件装起来的），而那根
    //   钉子管的是"别拿另一个模型的骨架当这个会话的答案"——所以判在一处：点名了、又不是这一个，
    //   具名拒绝并且一个字节都不写（下面的求值与写盘一步都不走）。
    if (!model_pin.empty() && the_model_pin_is_live()) {
        const std::string current_model = state().model_path;
        if (model_pin != current_model) {
            outcome.status = "refused";
            outcome.bones_dump_problem = "the bone exit " + quote(path) + ": --model names " + quote(model_pin) +
                                         ", which is not the model this session stands on (" + quote(current_model) +
                                         "); this entry writes the bones of the frame this session stands on, so a"
                                         " different model would describe a different skeleton."
                                         " Not one byte was written.";
            outcome.message = outcome.bones_dump_problem;
            last_error_ = outcome.message;
            return finish(std::move(outcome));
        }
    }
    int frame = session_->display_frame();
    if (frame < 0) frame = session_->meta().start_frame;
    // 先确保求值器真的在这一帧（缓存命中而求值器在别处 ⇒ 重算），否则交出去的骨矩阵可能属于别的一帧。
    std::string problem;
    if (!session_->ensure_evaluation_at(static_cast<FrameIndex>(frame), &problem)) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "the bone exit " + quote(path) + ": the session cannot reach frame " + std::to_string(frame) +
                                     ":" + problem + " (not one byte was written)";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const Scene &scene = session_->scene();
    const std::vector<ModelEvaluation> &results = session_->evaluator().results();
    const std::size_t skeleton_bones = scene.models[0].skeleton.bones.size();
    if (results.empty() || results.front().bones.size() != skeleton_bones) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "the bone exit " + quote(path) + ": the evaluated result does not match the skeleton (the skeleton has " +
                                     std::to_string(skeleton_bones) + " bones, the evaluated result " +
                                     std::to_string(results.empty() ? 0 : results.front().bones.size()) +
                                     ") - that is a defect, not no-model (not one byte was written)";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::vector<BonePose> &bones = results.front().bones;
    std::string text;
    text.reserve(bones.size() * 200);
    for (std::size_t i = 0; i < bones.size(); i++) {
        text += "{\"frame\":";
        text += json::integer(frame);
        text += ",\"bone\":";
        text += json::quote(scene.models[0].skeleton.bones[i].name);
        text += ",\"idx\":";
        text += json::integer(static_cast<long long>(i));
        text += ",\"m\":[";
        for (int k = 0; k < 16; k++) {
            if (k != 0) text += ",";
            text += json::number(bones[i].world.m[k]);
        }
        text += "]}\n";
    }
    const std::string digest = sha256_of_text(text);
    const std::string part_path = path + ".part";
    std::string write_error;
    if (!write_binary_bytes(part_path, text.data(), text.size(), &write_error)) {
        std::error_code cleanup_error;
        std::filesystem::remove(std::filesystem::u8path(part_path), cleanup_error);
        outcome.status = "refused";
        outcome.message = "the bone exit " + quote(path) + ": writing to disk failed:" + write_error +
                          " (the temporary file " + quote(part_path) + " has been deleted - NO half product is left)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::error_code fs_error;
    std::filesystem::rename(std::filesystem::u8path(part_path), std::filesystem::u8path(path), fs_error);
    if (fs_error) {
        const std::string why = fs_error.message();
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        outcome.status = "refused";
        outcome.message = "the bone exit " + quote(path) + ": renaming the temporary file into the product failed:" + why +
                          " (the temporary file has been deleted - NO half product is left)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppState now = state();
    outcome.bones_dump_ok = true;
    outcome.bones_dump_frame = frame;
    outcome.bones_dump_bones = bones.size();
    outcome.bones_dump_bytes = text.size();
    outcome.bones_dump_sha256 = digest;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.product_summary = "the bone exit: the product " + quote(path) + " " + std::to_string(text.size()) +
                              " bytes sha256=" + digest;
    outcome.message = "the bone exit " + quote(path) + ": frame " + std::to_string(frame) + " frames," +
                      std::to_string(bones.size()) + " world matrices of the bones (the same fields as dump_bones --format json "
                      ")," + std::to_string(text.size()) + " bytes sha256=" + digest +
                      "; that frame was computed by THIS SESSION's EVALUATOR (profile='" + now.profile + "' physics=" +
                      std::string(now.physics ? "on" : "off") + " substeps=" + std::to_string(now.substeps) +
                      ") - it is exactly the skeleton this window draws right now (the same evaluated result).";
    return finish(std::move(outcome));
}

//

bool AppSession::view_gesture_ready(AppOutcome *outcome, const std::string &what) {
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome->status = "refused";
        outcome->message = what + ": there is no session yet (first File -> New Project / Import PMX . VMD / Open Project) - "
                          "without a session there is no camera to move (and no session camera either)";
        last_error_ = outcome->message;
        return false;
    }
    if (!viewport_size_known()) {
        outcome->status = "refused";
        outcome->message = what + ": the real widget pixels of the viewport are " + std::to_string(viewport_width_) + "x" +
                          std::to_string(viewport_height_) + " (size zero) - navigation changes the aspect "
                          "of the camera matrix and reassembles; without pixels there is no such step (0x0 is always a named refusal,"
                          " and a constant is never substituted)";
        last_error_ = outcome->message;
        return false;
    }
    return true;
}

EditorCamera AppSession::editor_camera_seeded() {
    const EditorCamera &current = session_->editor_camera();
    if (current.active) return current;
    // 没导航过（或刚对齐过）：从会话相机此刻那一帧播种 ⇒ 第一下不跳变。
    const int frame = session_->display_frame() >= 0 ? session_->display_frame() : session_->meta().start_frame;
    return editor_camera_from(session_->session_camera_only(static_cast<FrameIndex>(frame)).camera);
}

AppOutcome AppSession::apply_view_gesture(AppOutcome *outcome, const EditorCameraStep &step,
                                          const std::string &phase, const std::string &button) {
    outcome->view_nav.attempted = true;
    outcome->view_nav.gesture = step.gesture;
    outcome->view_nav.phase = phase;
    outcome->view_nav.button = button;
    outcome->view_nav.dx = step.dx;
    outcome->view_nav.dy = step.dy;
    outcome->view_nav.steps = step.steps;
    outcome->view_nav.clamped = step.clamped;
    outcome->view_nav.clamp = step.clamped ? std::string(editor_camera_clamp_name(step.clamp)) : std::string();
    outcome->view_nav.clamp_text = step.clamp_text;
    outcome->view_nav.handled = true;
    if (!step.ok) {
        outcome->status = "refused";
        outcome->message = step.problem;
        last_error_ = outcome->message;
        return finish(std::move(*outcome));
    }
    const EditorCamera &now = session_->editor_camera();
    outcome->view_nav.changed = (step.gesture == "zoom")
                                    ? step.distance_before != step.distance_after
                                    : (step.dx != 0.0f || step.dy != 0.0f);
    const std::string man = step.gesture == "pan" ? std::string("Shift+middle button")
                           : step.gesture == "zoom" ? std::string("wheel") : std::string("middle button");
    outcome->ok = true;
    outcome->status = "ok";
    outcome->message = std::string("view navigation (") + step.gesture + ", " + man + "): " +
                       (step.gesture == "orbit"
                            ? ("yaw " + number_text(step.yaw_before) + " -> " + number_text(step.yaw_after) +
                               ", pitch " + number_text(step.pitch_before) + " -> " +
                               number_text(step.pitch_after) + " (" + number_text(step.dx) + ", " +
                               number_text(step.dy) + " pixels)")
                        : step.gesture == "pan"
                            ? ("pivot (" + vec3_text(step.pivot_before) + ") -> (" +
                               vec3_text(step.pivot_after) + ") (" + number_text(step.dx) + ", " +
                               number_text(step.dy) + " pixels; one pixel = " +
                               number_text(step.world_per_pixel) + " MMD units)")
                            : ("distance " + number_text(step.distance_before) + " -> " +
                               number_text(step.distance_after) + " (scrolled " + std::to_string(step.steps) +
                               " notches)")) +
                       "; who wins = the editor camera (" + (now.active ? std::string("active") : std::string("?!")) +
                       ") - the session camera (" + std::string("track / default camera") + ") did not move by a single byte,"
                       " and the export still uses it; to get back to the session camera: View -> Align Camera to Session";
    if (step.clamped) {
        outcome->message += "; * at the limit * " + step.clamp_text;
    }
    return finish(std::move(*outcome));
}

AppOutcome AppSession::orbit_view(float dx, float dy, const std::string &action) {
    AppOutcome outcome = begin("orbit", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "middle";   // 无头 op 与"中键拖"**同一条数学**：这里如实说它是什么
    if (!view_gesture_ready(&outcome, "orbit")) return finish(std::move(outcome));
    EditorCamera editor = editor_camera_seeded();
    const EditorCameraStep step = editor_camera_orbit(&editor, dx, dy);
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, "-", "middle");
}

AppOutcome AppSession::pan_view(float dx, float dy, const std::string &action) {
    AppOutcome outcome = begin("pan", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "middle";
    if (!view_gesture_ready(&outcome, "pan")) return finish(std::move(outcome));
    EditorCamera editor = editor_camera_seeded();
    const EditorCameraStep step = editor_camera_pan(&editor, dx, dy, viewport_height_);
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, "-", "middle");
}

AppOutcome AppSession::zoom_view(int steps, const std::string &action) {
    AppOutcome outcome = begin("zoom", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "wheel";
    if (!view_gesture_ready(&outcome, "dolly (zoom)")) return finish(std::move(outcome));
    EditorCamera editor = editor_camera_seeded();
    const EditorCameraStep step = editor_camera_zoom(&editor, steps);
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, "-", "wheel");
}

//
// 回去 = active=false（相机回到会话相机）+ 把编辑器状态重新播种成此刻的会话相机 ⇒ 下一次导航从你正在看的地方接着走。
AppOutcome AppSession::align_camera(const std::string &action) {
    AppOutcome outcome = begin("align_camera", action);
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = "align";
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "-";
    if (!view_gesture_ready(&outcome, "align camera")) return finish(std::move(outcome));
    const int frame = session_->display_frame() >= 0 ? session_->display_frame() : session_->meta().start_frame;
    const SessionCamera session_view =
        session_->session_camera_only(static_cast<FrameIndex>(frame));
    EditorCamera editor = editor_camera_from(session_view.camera);
    editor.active = false;       // ← 交出控制权：会话相机在赢（见 session/session_camera.h 的 view_camera_at）
    const float aspect = viewport_aspect();
    const bool was_active = session_->editor_camera().active;
    session_->set_editor_camera(editor);
    outcome.view_nav.changed = was_active;   // 原来就是会话相机 ⇒ 这一次没换人（但仍然是成功的一条命令）
    outcome.view_nav.handled = true;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = std::string("align camera to session: the viewport camera goes back to the SESSION CAMERA (") + session_view.source +
                      "; frame " + std::to_string(frame) + ", camera_matrix_sha256=" +
                      session_camera_matrix_sha256(session_view.camera, aspect) +
                      ") - before that it was" + (was_active ? " the editor camera (switched away by the mouse navigation)" : " already the session camera") +
                      "; the numbers of the editor camera (pivot / yaw / pitch / distance) are RE-SEEDED with the values the session camera has right now"
                      " (the next navigation continues from where you are looking, it does not jump)";
    return finish(std::move(outcome));
}

//
// 导航真的改了会话的视图状态 ⇒ 每个鼠标事件都要有一条字据（左键不是 orbit 这句话就长在这条日志上）；代价是拖一次留下 n 行日志。
AppOutcome AppSession::navigate_view(const ViewNavigationEvent &event, const std::string &action) {
    const ViewGesture gesture = view_navigation_gesture(event.button, event.shift, event.phase);
    const std::string phase = view_pointer_phase_name(event.phase);
    const std::string button = view_pointer_button_name(event.button);
    AppOutcome outcome = begin("view_navigation", action);
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = view_gesture_name(gesture);
    outcome.view_nav.phase = phase;
    outcome.view_nav.button = button;
    if (gesture == ViewGesture::Select) {
        outcome.view_nav.handled = false;
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = std::string("view navigation:") + phase + ":" + button +
                          " is NOT navigation (as in Blender: the left button = select / operator) - this event goes to"
                          " the old pick / operator path (the press/move/release bytes are untouched);"
                          " not a single number of the camera changed (navigation is: middle button orbit / Shift+middle button pan / wheel zoom)";
        return finish(std::move(outcome));
    }
    if (gesture == ViewGesture::None) {
        outcome.view_nav.handled = false;
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = std::string("view navigation:") + phase + ":" + button +
                          " is consumed by nobody (there is no context menu today) - the camera did not move and this does not go down the pick path either";
        return finish(std::move(outcome));
    }
    if (!view_gesture_ready(&outcome, "view navigation (" + phase + ":" + button + ")")) {
        return finish(std::move(outcome));
    }
    if (event.phase == ViewPointerPhase::Release) {
        const bool was = nav_drag_.active;
        nav_drag_.active = false;
        outcome.view_nav.handled = true;
        outcome.view_nav.changed = false;
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = std::string("view navigation (") + outcome.view_nav.gesture + "): this drag ended"
                          " (release " + button + ") - " +
                          (was ? "the numbers of the camera stay at the moment of the release" : "this button was NEVER pressed: this release is not the end of a drag"
                          " (the verdict only covers press/drag, this one is stated truthfully)");
        return finish(std::move(outcome));
    }
    EditorCamera editor = editor_camera_seeded();
    EditorCameraStep step;
    if (event.phase == ViewPointerPhase::Wheel) {
        step = editor_camera_zoom(&editor, event.steps);
    } else {
        float dx = 0.0f, dy = 0.0f;
        if (event.phase == ViewPointerPhase::Drag) {
            if (!nav_drag_.active) {
                outcome.view_nav.handled = true;
                outcome.status = "refused";
                outcome.message = "view navigation (" + phase + ":" + button + ") was refused: it was NEVER PRESSED -"
                                  " a drag starts with a press (without an anchor there is no delta; the last position is not guessed)";
                last_error_ = outcome.message;
                return finish(std::move(outcome));
            }
            dx = event.x - nav_drag_.x;
            dy = event.y - nav_drag_.y;
        }
        if (!nav_drag_.active) {
            nav_drag_.active = true;
            nav_drag_.button = event.button;
        }
        nav_drag_.x = event.x;
        nav_drag_.y = event.y;
        step = gesture == ViewGesture::Pan ? editor_camera_pan(&editor, dx, dy, viewport_height_)
                                           : editor_camera_orbit(&editor, dx, dy);
    }
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, phase, button);
}

AppOutcome AppSession::pixel_of(int bone, const std::string &action) {
    AppOutcome outcome = begin("pixel_of", action);
    outcome.view_nav.attempted = true;
    outcome.view_nav.gesture = "-";
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "-";
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = "bone pixel (pixel-of:" + std::to_string(bone) + "): there is no session yet"
        " (first File -> New Project / Import PMX . VMD / Open Project) - without an evaluated result there is no"
        " bone world position";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const GizmoSession::BonePixelProjection projection = gizmo_.project_bone_pixel(bone);
    outcome.bone_pixel = projection;
    if (!projection.ok) {
        outcome.status = "refused";
        outcome.message = "bone pixel (pixel-of:" + std::to_string(bone) + ") was refused:" + projection.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "bone pixel: bone #" + std::to_string(projection.bone) + " " + quote(projection.bone_name) +
                      " frame " + std::to_string(projection.frame) + " world position at frame (" +
                      vec3_text(projection.world) + ") projected to pixel (" + number_text(projection.pixel.x) +
                      ", " + number_text(projection.pixel.y) + "), viewport " +
                      std::to_string(projection.width) + "x" + std::to_string(projection.height) +
                      " (camera " + projection.camera_source + ", matrix_sha256=" +
                      projection.camera_matrix_sha256 + "; the only projection implementation is "
                      "project_world_to_pixel in session/gizmo.h - the inverse used by picking in session/selection.h is a SECOND INDEPENDENT implementation)";
    return finish(std::move(outcome));
}

AppViewCamera AppSession::view_camera() const {
    AppViewCamera view;
    if (session_ == nullptr) return view;
    view.has_session = true;
    view.width = viewport_width_;
    view.height = viewport_height_;
    view.frame = session_->display_frame();
    const EditorCamera &editor = session_->editor_camera();
    view.editor_camera = editor.active;
    view.pivot = editor.pivot;
    view.yaw = editor.yaw;
    view.pitch = editor.pitch;
    view.distance = editor.distance;
    const FrameIndex frame = static_cast<FrameIndex>(view.frame >= 0 ? view.frame : session_->meta().start_frame);
    const SessionCamera current = session_->camera_at(frame);              // ← 谁在赢（唯一一处）
    const SessionCamera only = session_->session_camera_only(frame);      // ← 会话相机自己（没被污染的那一台）
    view.camera_source = current.source;
    view.session_camera_source = only.source;
    if (viewport_size_known()) {
        const float aspect = static_cast<float>(viewport_width_) / static_cast<float>(viewport_height_);
        view.assembly_camera_sha256 = session_camera_matrix_sha256(current.camera, aspect);
        view.picking_camera_sha256 = session_camera_matrix_sha256(gizmo_.camera(), aspect);
        view.session_camera_sha256 = session_camera_matrix_sha256(only.camera, aspect);
        view.cameras_matched = !view.assembly_camera_sha256.empty() &&
                              view.assembly_camera_sha256 == view.picking_camera_sha256;
    }
    return view;
}

AppOutcome AppSession::toggle_view(const std::string &which, const std::string &action) {
    AppOutcome outcome = begin(("toggle_" + which).c_str(), action);
    bool *flag = nullptr;
    if (which == "viewport") flag = &views_.viewport;
    else if (which == "timeline") flag = &views_.timeline;
    else if (which == "panels") flag = &views_.panels;
    if (flag == nullptr) {
        outcome.status = "refused";
        outcome.message = "view " + quote(which) + " is not recognised (only viewport / timeline / panels are)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    *flag = !*flag;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "view " + quote(which) + " -> " + (*flag ? "shown" : "hidden");
    return finish(std::move(outcome));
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

//
void AppSession::fill_edit(AppOutcome *outcome, const GizmoOpResult &result) {
    outcome->edit_attempted = result.edit.attempted;
    outcome->edit_ok = result.edit.ok;
    outcome->edit_wrote = result.edit.wrote_edit;
    outcome->edit_bypassed = result.edit.bypassed || result.takeover.bypassed;
    outcome->edit_bone = result.bone_name;
    outcome->edit_bone_index = result.bone;
    outcome->edit_frame = result.frame;
    outcome->edit_operator = result.edit.operator_name;
    outcome->edit_status = result.edit.status;
    outcome->edit_problem = result.edit.problem.empty() ? result.error : result.edit.problem;
    outcome->edit_has_translation = result.edit_has_translation;
    outcome->edit_has_rotation = result.edit_has_rotation;
    outcome->edit_pose_before_sha256 = result.pose_before_sha256;
    outcome->edit_pose_after_sha256 = result.pose_after_sha256;
    outcome->edit_upload_changed = result.upload_changed;
    //   缝那一笔另外留在会话上（见 AppWriteBack）：真的要走到写回那一步才记，所以世代号一动就是
    //   "这一次调用刚穿过缝"。菜单上一行的落点搬到算子面之后，那一下的结论由算子面拼（它看不见缝），
    //   这一笔就是那条路把"谁写了编辑数据"取回去的地方。
    if (outcome->edit_attempted) {
        write_back_.generation += 1;
        write_back_.attempted = outcome->edit_attempted;
        write_back_.wrote = outcome->edit_wrote;
        write_back_.bypassed = outcome->edit_bypassed;
        write_back_.operator_name = outcome->edit_operator;
        write_back_.has_translation = outcome->edit_has_translation;
        write_back_.has_rotation = outcome->edit_has_rotation;
    }
}

AppPose AppSession::read_pose() {
    AppPose pose;
    if (session_ == nullptr || !gizmo_.has_session()) {
        pose.problem = "no session yet: File -> New Project / Import PMX . VMD";
        return pose;
    }
    const int bone = gizmo_.selected_bone();
    if (bone < 0) {
        pose.problem = "no bone selected (click a bone in the viewport, or a row in the outline; row 0 of the outline is the MODEL)";
        return pose;
    }
    const int frame = session_->display_frame();
    std::string error;
    const GizmoPoseFields fields = gizmo_.pose_fields(bone, frame, &error);
    pose.frame = frame;
    pose.bone = bone;
    if (!fields.ok) {
        pose.problem = fields.problem.empty() ? error : fields.problem;
        return pose;
    }
    pose.ok = true;
    pose.bone_name = fields.bone_name;
    pose.tx = fields.tx;
    pose.ty = fields.ty;
    pose.tz = fields.tz;
    pose.rx = fields.rx;
    pose.ry = fields.ry;
    pose.rz = fields.rz;
    pose.rw = fields.rw;
    return pose;
}

AppPose AppSession::selected_pose() { return read_pose(); }

std::vector<std::pair<std::string, double>> AppPose::components() const {
    std::vector<std::pair<std::string, double>> out;
    //   名字 -> 字段**按槽位取**：名字只用来问出槽位（唯一那一份表在 eval/pose_components.h），
    //   前 pose_translation_component_count() 个槽位是平移、其余是四元数分量 —— 于是这里不再抄
    //   第二份名字清单（"px" 到 "rw" 那串 if/else 就是漂的种子：表里改一个名字它不会跟着动）。
    const int translation_slots = pose_translation_component_count();
    for (std::size_t slot = 0; slot < pose_component_decls().size(); ++slot) {
        const PoseComponentDecl &component = pose_component_decls()[slot];
        const int index = static_cast<int>(slot) - (component.rotation ? translation_slots : 0);
        const double value = component.rotation ? (&rx)[index] : (&tx)[index];
        out.push_back({component.name, value});
    }
    return out;
}

int AppSession::selected_bone_index() const {
    return gizmo_.has_session() ? gizmo_.selected_bone() : -1;
}

std::string AppSession::selected_bone_name() const {
    return gizmo_.has_session() ? gizmo_.selected_bone_name() : std::string();
}

}  // namespace gui
}  // namespace mmdm
