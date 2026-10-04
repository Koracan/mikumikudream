//
//
//
#include "gui/app_session.h"

#include "core/file_ops.h"
#include "gui/file_dialogs.h"
#include "gui/i18n.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "operators/progress.h"
#include "operators/registry.h"
#include "gui/usage_text.h"
#include "report/sha256.h"

#include <QtCore/QString>
#include <QtCore/qglobal.h>       // QT_VERSION_STR（"关于"那一行：编译期版本）
#include <QtGui/QGuiApplication>  // qVersion() / platformName()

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
    text += " commands=" + std::to_string(state.commands);
    text += " model=" + quote(state.model_name);
    text += " from_project=" + yes_no(state.from_project);
    text += " project=" + quote(state.project_path);
    text += " profile=" + (state.profile.empty() ? "-" : state.profile);
    text += " profile_origin=" + (state.profile_origin.empty() ? "-" : state.profile_origin);
    text += " physics=" + std::string(state.physics ? "on" : "off");
    text += " substeps=" + std::to_string(state.substeps);
    return text;
}

std::string lower_extension(const std::string &path) {
    const std::size_t slash = path.find_last_of("/\\");
    const std::size_t dot = path.find_last_of('.');
    if (dot == std::string::npos) return std::string();
    if (slash != std::string::npos && dot < slash) return std::string();
    std::string ext = path.substr(dot);
    for (char &ch : ext) ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
    return ext;
}

// 日志行自己带 [FAIL] 前缀；不去掉的话结论那一行里会出现两个。
std::string without_fail_prefix(const std::string &text) {
    const std::string prefix = "[FAIL] ";
    if (text.compare(0, prefix.size(), prefix) == 0) return text.substr(prefix.size());
    return text;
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

//
// 路径按 UTF-8 走 u8path：非 ASCII 路径在 Windows 上也要能开。
bool write_binary_bytes(const std::string &path, const void *data, std::size_t size,
                        std::string *error) {
    std::ofstream stream(std::filesystem::u8path(path), std::ios::binary | std::ios::trunc);
    if (!stream) {
        if (error != nullptr) *error = "打不开输出文件 " + quote(path) + "（写不进去）";
        return false;
    }
    if (size != 0) stream.write(static_cast<const char *>(data), static_cast<std::streamsize>(size));
    stream.flush();
    if (!stream) {
        if (error != nullptr) *error = "写 " + quote(path) + " 失败（盘满 / 只读？）";
        return false;
    }
    return true;
}

std::string sha256_of_bytes(const std::vector<std::uint8_t> &bytes) {
    Sha256 hash;
    if (!bytes.empty()) hash.update(bytes.data(), bytes.size());
    return hash.hex_digest();
}

// problem 是**入口层**的点名（未知算子 / 参数 / flag 适用域）；算子自己的 execute 判失败时只留一行
// [FAIL]，problem 就是空的。空 problem 不许被折叠成一句没有名字的"内部错误"：那正是"算子没有说清
// 为什么"这件事本身，要说清是哪个状态，并把它自己那一行摆出来。
std::string unnamed_operator_failure(const OperatorResult &result) {
    std::string last_fail;
    for (const std::string &line : result.log) {
        if (line.compare(0, 6, "[FAIL]") == 0) last_fail = line;
    }
    std::string text = "算子没有给出点名信息（problem 是空的）= 它违反了「失败要点名」这条契约";
    if (!last_fail.empty()) {
        text += "；算子自己的日志里最后一行失败是：" + last_fail;
    } else {
        text += "；它的日志（" + std::to_string(result.log.size()) + " 行）里连一行 [FAIL] 都没有";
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


const std::vector<AppAction> &app_actions() {
    static const std::vector<AppAction> actions = {
        {"mmdm_action_new_project", "mmdm_menu_file", "新建工程", "new_project", 0, false,
         "File：新建工程（把会话、撤销栈、选择都清回空）"},
        {"mmdm_action_import_pmx_vmd", "mmdm_menu_file", "导入 PMX · VMD", "open_model", 0, false,
         "File：导入 PMX / VMD（**一个**对话框，过滤器收 *.pmx 与 *.vmd；按扩展名分支：PMX ⇒ "
         "新会话 + 装上模型，VMD ⇒ 装进当前会话的动作）"},
        {"mmdm_action_open_project", "mmdm_menu_file", "打开工程", "open_project", 0, false,
         "File：打开工程文件（走既有的工程文件实现；模型引用按相对工程文件解析、动作内嵌在文件里）"},
        {"mmdm_action_save_project", "mmdm_menu_file", "保存工程", "save_project", 0, false,
         "File：保存工程文件（走既有的工程文件实现；存盘不是可撤销动作）"},
        {"mmdm_action_export_baked_vmd", "mmdm_menu_file", "导出烘焙 VMD", "export_baked_vmd", 0, false,
         "File：导出烘焙 VMD（把这个会话的动作经**算子入口**跑 bake 塌陷成纯 FK；产物与 CLI 那条命令"
         "**逐字节相同**）"},
        {"mmdm_action_quit", "mmdm_menu_file", "退出", "quit", 0, true, "File：退出（QApplication::quit）"},
        {"mmdm_action_undo", "mmdm_menu_edit", "撤销", "undo", 0, false, "Edit：撤销（一次手势 = 一步）"},
        {"mmdm_action_redo", "mmdm_menu_edit", "重做", "redo", 0, false, "Edit：重做"},
        {"mmdm_action_keypose", "mmdm_menu_edit", "打关键帧", "keypose", 0, false,
         "Edit：打关键帧（把这一帧看见的姿态写成键；位姿就地编辑 + 写回缝 = 票 03）"},
        {"mmdm_action_view_viewport", "mmdm_menu_view", "视口", "toggle_viewport", 0, false,
         "View：视口的显隐"},
        {"mmdm_action_view_timeline", "mmdm_menu_view", "时间轴", "toggle_timeline", 0, false,
         "View：时间轴的显隐"},
        {"mmdm_action_view_panels", "mmdm_menu_view", "面板", "toggle_panels", 0, false,
         "View：面板（大纲 + 属性两个 dock）的显隐"},
        {"mmdm_action_view_physics", "mmdm_menu_view", "物理预览", "toggle_physics", 0, false,
         "View：物理预览（开/关）。切的是**会话的** profile：开 = stable（kAppSessionProfileDefault，"
         "真的推进物理）；关 = none（纯 FK/IK）。当前状态见状态栏那一行的 profile= / physics= 两格，"
         "以及 Help → 关于。"},
        {"mmdm_action_view_align_camera", "mmdm_menu_view", "对齐会话相机", "align_camera", 0, false,
         "View：把视口的相机对齐到**会话相机**（动作里的相机轨 / 默认相机）—— 用鼠标转过/推过视图"
         "（中键轨道 / Shift+中键平移 / 滚轮推拉）之后，按一下它就回到会话相机"},
        {"mmdm_action_help_usage", "mmdm_menu_help", "用法", "help_usage", 0, false, "Help：用法"},
        {"mmdm_action_help_about", "mmdm_menu_help", "关于", "help_about", 0, false,
         "Help：关于（版本与平台）"},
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

std::string not_implemented_text(const AppAction &action) {
    std::string number = std::to_string(action.ticket);
    if (number.size() < 2) number = "0" + number;
    // 显示文本与那句人话都走目录（i18n::action_label / action_tip，按稳定名取）：探针那边比的就是
    // 这一份，两边永远是同一份查表的结果 —— 判据不用钉措辞，界面也不用把文案写两遍。
    const QString label = i18n::action_label(action.name);
    const QString what = i18n::action_tip(action.name);
    return label.toStdString() + "：这一票还没做（票 " + number + "）—— " + what.toStdString();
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

bool FileDialogAnswers::next(const std::string &what, std::string *path, std::string *note,
                             std::string *error) {
    if (!armed_) {
        // 防御性：正常路径上调用方先看 armed()；绕过那一层直接来取答案时，这里照样点名说清怎么办。
        if (error != nullptr) {
            *error = "[FAIL] " + what +
                     "：没有人做这一步 —— $MMDM_FILE_DIALOG_ANSWERS **没有**注入（armed=false）时"
                     "不能从答案队列里取路径。要驱动这条路：设 "
                     "$MMDM_FILE_DIALOG_ANSWERS=<path>[;<path>...] 注入答案"
                     "（唯一入口是 FileDialogAnswers；真窗口下由 gui/file_dialogs.cpp 弹真 QFileDialog）。";
        }
        return false;
    }
    if (taken_ >= queue_.size()) {
        if (error != nullptr) {
            *error = "[FAIL] " + what + "：$MMDM_FILE_DIALOG_ANSWERS=" + quote(raw_) +
                     " 的答案队列**空了**（已经取走 " + std::to_string(taken_) + " 个，队列一共 " +
                     std::to_string(queue_.size()) + " 个）—— 队列空 = **点名拒绝**，"
                     "不许静默当成「用户取消了」（「点了没反应」会看起来像绿）。";
        }
        return false;
    }
    *path = queue_[taken_++];
    if (note != nullptr) {
        *note = "[INFO] 文件对话框注入：" + what + " -> " + quote(*path) +
                "（$MMDM_FILE_DIALOG_ANSWERS 的第 " + std::to_string(taken_) + "/" +
                std::to_string(queue_.size()) + " 个答案）";
    }
    return true;
}


std::string window_op_grammar() {
    //   drag: / grab: 那两条语法直接读手柄那一份（gizmo_drag_grab_syntax_text），不再写 "drag:..."
    //   那个省略—— 它与真解析的那套语法会漂，而它却是用户在这一张面子里唯一能看到它的地方。
    //   窗口这一族的**行为**（谁收 drag:/grab:、哪些动作属于鼠标那一路）一字未动。
    return "trigger:<动作稳定名> | open-model:<path> | open-motion:<path> | open-project:<path> | "
           "save-project:<path> | export-baked-vmd:<path> | frame:<n> | undo | redo | select:<骨下标> | "
           "pick:<px>,<py> | outline:<行号> | pose:<分量>:<值> | keypose[:<骨名>[:<帧>]] | " +
           gizmo_drag_grab_syntax_text() +
           " | assemble | ledger | play:<滴答数> | dump-bones:<path> | "
           "orbit:<dx>,<dy> | pan:<dx>,<dy> | zoom:<格数> | align-camera | pixel-of:<骨下标> | "
           "view-mouse:press:<left|middle|right>[:shift] | view-mouse:move:<x>,<y> | "
           "view-mouse:release[:<键>] | view-mouse:wheel:<格数>[:<x>,<y>] | "
           "console:<python 代码>";
}

bool parse_window_op(const std::string &text, WindowOp *op, std::string *error) {
    *op = WindowOp{};
    op->text = text;
    const std::size_t colon = text.find(':');
    const std::string head = colon == std::string::npos ? text : text.substr(0, colon);
    const std::string tail = colon == std::string::npos ? std::string() : text.substr(colon + 1);
    const auto fail = [&](const std::string &why) {
        if (error != nullptr) {
            *error = "op " + quote(text) + " 认不出来：" + why + "。语法：" + window_op_grammar();
        }
        return false;
    };

    if (head == "trigger") {
        if (tail.empty()) return fail("trigger 后面要给一个**动作稳定名**（不是中文显示文本）");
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
            return fail("动作稳定名 " + quote(tail) + " 不在动作清单（app_actions()）或面板开关"
                        "（panel_toggles()）里；清单：" + names);
        }
        op->kind = WindowOpKind::Trigger;
        op->name = tail;
        return true;
    }
    if (head == "open-model" || head == "open-motion" || head == "open-project" ||
        head == "save-project" || head == "export-baked-vmd") {
        if (colon == std::string::npos) {
            return fail(head + " 后面要有一个 ':'（**路径可以留空** = 走文件对话框）");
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
        if (!parse_int_text(tail, &frame)) return fail("frame 要一个非负十进制整数（拿到 " + quote(tail) + "）");
        op->kind = WindowOpKind::SetFrame;
        op->frame = frame;
        return true;
    }
    if (head == "select") {
        int bone = 0;
        if (!parse_int_text(tail, &bone)) return fail("select 要一个非负十进制下标（拿到 " + quote(tail) + "）");
        op->kind = WindowOpKind::SelectBone;
        op->bone = bone;
        return true;
    }
    if (head == "pick") {
        const std::size_t comma = tail.find(',');
        float px = 0.0f, py = 0.0f;
        if (comma == std::string::npos || !parse_float_text(tail.substr(0, comma), &px) ||
            !parse_float_text(tail.substr(comma + 1), &py)) {
            return fail("pick 要两个像素数：pick:<px>,<py>（与视口控件的坐标同一套：左上角原点、y 向下；"
                        "拿到 " + quote(tail) + "）");
        }
        op->kind = WindowOpKind::Pick;
        op->px = px;
        op->py = py;
        return true;
    }
    if (head == "outline") {
        int row = 0;
        if (!parse_int_text(tail, &row)) {
            return fail("outline 要一个非负十进制行号（拿到 " + quote(tail) + "）");
        }
        op->kind = WindowOpKind::OutlineRow;
        op->row = row;
        return true;
    }
    if (head == "pose") {
        const std::size_t second = tail.find(':');
        if (second == std::string::npos) {
            return fail("pose 要两段：pose:<分量>:<值>（分量见 gui/gizmo_session.h 的 pose_components()，"
                        "拿到 " + quote(tail) + "）");
        }
        const std::string component = tail.substr(0, second);
        const std::string value_text = tail.substr(second + 1);
        double value = 0.0;
        if (!parse_double_text(value_text, &value)) {
            return fail("pose 的值要一个十进制数（拿到 " + quote(value_text) + "）");
        }
        op->kind = WindowOpKind::Pose;
        op->component = component;
        op->value = value;
        return true;
    }
    if (head == "dump-bones") {
        if (tail.empty()) {
            return fail("dump-bones 要一个**产物路径**：dump-bones:<path>（一个字节都没写）");
        }
        op->kind = WindowOpKind::DumpBones;
        op->path = tail;
        return true;
    }
    if (head == "console") {
        //   一段 Python 代码**原样**交给窗口里那个控制台（同一个执行器）。代码里可以带 ':'，
        //   所以这里取的是第一个冒号之后的全部，不做二次拆分。
        if (tail.empty()) {
            return fail("console 后面要有一段 Python 代码：console:<代码>（代码原样交给那个执行器）");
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
                    return fail("keypose 的帧号要一个非负十进制数（拿到 " +
                                quote(tail.substr(second + 1)) + "）");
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
            return fail("窗口的鼠标那一路只收 drag: / grab:（" + quote(head) + " 解析出来的不是这两个）");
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
            return fail(head + " 要给两个**像素**位移：" + head + ":<dx>,<dy>（可以是负数；拿到 " +
                        quote(tail) + "）");
        }
        op->kind = head == "orbit" ? WindowOpKind::Orbit : WindowOpKind::Pan;
        op->dx = dx;
        op->dy = dy;
        return true;
    }
    if (head == "zoom") {
        int steps = 0;
        if (!parse_signed_int_text(tail, &steps)) {
            return fail("zoom 要给一个十进制**格数**：zoom:<格数>（正 = 上滚 = 推近；拿到 " +
                        quote(tail) + "）");
        }
        if (steps == 0) {
            return fail("zoom:0 是**空操作**，不接受（它会让[NAV]行看起来像'推过了'而相机一个数都没动）："
                        "zoom:<-n> 或 zoom:<n>");
        }
        op->kind = WindowOpKind::Zoom;
        op->steps = steps;
        return true;
    }
    if (colon == std::string::npos && head == "align-camera") {
        op->kind = WindowOpKind::AlignCamera;
        return true;
    }
    if (head == "pixel-of") {
        int bone = 0;
        if (!parse_int_text(tail, &bone)) {
            return fail("pixel-of 要给一个非负骨下标：pixel-of:<骨下标>（拿到 " + quote(tail) + "）");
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
                return fail("view-mouse:press 的键要 left / middle / right（拿到 " + quote(button) + "）");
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
                return fail("view-mouse:press:<键> 后面只认可选的 ':shift' 与可选的 ':<x>,<y>'"
                            "（拿到 " + quote(piece) + "）");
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
                return fail("view-mouse:move 要给像素：view-mouse:move:<x>,<y>（拿到 " + quote(rest) + "）");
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
                else return fail("view-mouse:release 的键要 left / middle / right（拿到 " + quote(rest) + "）");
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
                return fail("view-mouse:wheel 要给一个**非零**格数：view-mouse:wheel:<格数>[:<x>,<y>]"
                            "（拿到 " + quote(rest) + "）");
            }
            op->view_mouse.phase = ViewPointerPhase::Wheel;
            op->view_mouse.button = ViewPointerButton::Other;
            op->view_mouse.steps = steps;
            if (parts.size() > 1) {
                // zoom 不看位置（推拉只改距离），不给就是 (0, 0) —— 照实印进 [NAV]。
                if (parts.size() > 2) {
                    return fail("view-mouse:wheel:<格数>[:<x>,<y>] 只收两段（拿到 " + quote(rest) + "）");
                }
                const std::string &pair = parts[1];
                const std::size_t comma = pair.find(',');
                float px = 0.0f, py = 0.0f;
                if (comma == std::string::npos || !parse_float_text(pair.substr(0, comma), &px) ||
                    !parse_float_text(pair.substr(comma + 1), &py)) {
                    return fail("view-mouse:wheel 的位置要给两个数：view-mouse:wheel:<格数>:<x>,<y>（拿到 " +
                                quote(rest) + "）");
                }
                op->view_mouse.x = px;
                op->view_mouse.y = py;
            }
            op->kind = WindowOpKind::ViewMouse;
            return true;
        }
        return fail("view-mouse 的第一段要 press / move / release / wheel（拿到 " + quote(phase) + "）");
    }
    if (head == "play") {
        int count = 0;
        if (!parse_int_text(tail, &count) || count <= 0) {
            return fail("play 要给一个**正**的滴答数：play:<n>（拿到 " + quote(tail) + "）");
        }
        op->kind = WindowOpKind::Play;
        op->count = count;
        return true;
    }
    return fail("只认这些前缀");
}


AppSession::AppSession()
    : profile_choice_(kAppSessionProfileDefault), physics_profile_(kAppSessionProfileDefault) {}
AppSession::~AppSession() = default;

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
    AppState state;
    state.commands = log_.size();
    state.selected_bone = selected_bone_index();
    state.selected_bone_name = selected_bone_name();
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
    state.undo_depth = session_->undo_depth();
    state.undo_cursor = session_->undo_cursor();
    state.bones = scene.models.empty() ? 0 : scene.models[0].skeleton.bones.size();
    state.profile = meta.profile;
    state.profile_origin = meta.profile_origin;
    state.substeps = meta.substeps;
    state.step_seconds = meta.step_seconds;
    state.physics = meta.physics_advanced;
    return state;
}

std::string AppSession::state_text() const { return describe_state(state()); }

AppOutcome AppSession::finish(AppOutcome outcome) {
    const auto compose = [&outcome]() {
        return std::string(outcome.ok ? "[OK]" : "[FAIL]") + " app-session " + outcome.command + ": " +
               outcome.message + " | " + describe_state(outcome.state);
    };
    outcome.state = state();
    log_.push_back(compose());
    outcome.state = state();
    outcome.log_line = compose();
    log_.back() = outcome.log_line;
    outcome.views = views_;
    outcome.edit_digest = session_ != nullptr ? session_->edit_digest() : std::string();
    outcome.pose = read_pose();
    fill_upload(&outcome);
    return outcome;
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
        result.problem = "还没有会话 —— 没有东西可画（先 File → 新建工程 / 导入 PMX · VMD / 打开工程）";
        return result;
    }
    if (session_->scene().models.empty()) {
        result.nothing_to_draw = true;
        result.problem = "会话里没有模型实例 —— 没有几何可装配（先导入一个 .pmx，或者打开一个工程文件）";
        return result;
    }
    result.attempted = true;
    result.frame = session_->display_frame();
    if (!viewport_size_known()) {
        result.problem = "视口的**真控件像素**还没交给会话（现在 " + std::to_string(viewport_width_) + "x" +
                         std::to_string(viewport_height_) +
                         "）：装配要的是视口控件自己的 width()/height()，"
                         "拿一个常数顶上就是票 01 那个临时值 1280x800（票 04 撤掉了它）—— "
                         "调用方（MainWindow）在每条命令之前 set_viewport_size()。";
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

void AppSession::fill_upload(AppOutcome *outcome) {
    outcome->viewport_size_known = viewport_size_known();
    outcome->viewport_width = viewport_width_;
    outcome->viewport_height = viewport_height_;
    const AppViewport assembly = assemble_viewport();
    if (!assembly.attempted) return;   // 没有会话 / 没有模型：没东西可画（**不是**失败）
    outcome->upload_attempted = true;
    outcome->upload_frame = assembly.frame;
    if (!assembly.ok) {
        outcome->upload_error = assembly.problem;   // 点名（尺寸没交进来 / 会话不在这一帧 / …）
        return;
    }
    outcome->upload_ok = true;
    outcome->upload_fingerprint = assembly.scene.fingerprint;
    outcome->upload_frame = assembly.scene.frame;
    if (!assembly.scene.instances.empty()) {
        outcome->upload_vertices = assembly.scene.instances[0].vertex_count;
        outcome->upload_indices = assembly.scene.instances[0].indices.size();
    }
    outcome->upload_scene = assembly.scene;   // assembly 是 const（拷贝；widget 收的就是它）
}

AppOutcome AppSession::assemble_viewport_command(const std::string &action) {
    AppOutcome outcome = begin("assemble_viewport", action);
    const AppViewport assembly = assemble_viewport();
    outcome.viewport_size_known = viewport_size_known();
    outcome.viewport_width = viewport_width_;
    outcome.viewport_height = viewport_height_;
    if (!assembly.ok) {
        outcome.status = "refused";
        outcome.message = "装配（视口要上传的那批字节）被拒绝：" + assembly.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "装配：会话第 " + std::to_string(assembly.frame) + " 帧、视口 " +
                      std::to_string(assembly.width) + "x" + std::to_string(assembly.height) +
                      "（aspect " + number_text(static_cast<double>(assembly.scene.aspect)) + "）、" +
                      std::to_string(assembly.scene.vertex_bytes / sizeof(float) / kViewportVertexFloats) +
                      " 顶点 + " +
                      std::to_string(assembly.scene.index_bytes / sizeof(std::uint32_t)) + " 索引（" +
                      std::to_string(assembly.scene.vertex_bytes) + " + " +
                      std::to_string(assembly.scene.index_bytes) + " 字节）、指纹 " +
                      assembly.scene.fingerprint + "；相机 " + assembly.scene.camera_source +
                      "（from_track=" + (assembly.scene.camera_from_track ? "true" : "false") +
                      "，camera_matrix_sha256=" + assembly.scene.camera_matrix_sha256 + "）";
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
        outcome.message = "播放：还没有会话（先 File → 新建工程 / 导入 PMX · VMD）—— " +
                          std::to_string(ticks) + " 个滴答没有东西可推（控件自己的游标照样会动，"
                          "但那不是「这个会话在播放」）";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int live = session_->display_frame();
    outcome.playback_widget_matches_session = live == to_frame && live == session_frame;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "播放：时间轴控件跑了 " + std::to_string(ticks) + " 个滴答（每一滴答走 "
                      "TimelineSession::advance()），游标 " + std::to_string(from_frame) + " -> " +
                      std::to_string(to_frame) + "；会话现在停在第 " + std::to_string(live) +
                      " 帧（控件的游标 == 会话那一帧 = " +
                      (outcome.playback_widget_matches_session ? "1" : "0") +
                      "；播放到末尾会暂停，不回绕也不越界）";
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
AppOutcome AppSession::viewport_ledger(std::size_t uploads, const std::string &first_fingerprint,
                                       const std::string &last_fingerprint, int last_scene_frame,
                                       std::size_t last_vertex_bytes, const std::string &action) {
    AppOutcome outcome = begin("upload_ledger", action);
    const std::string platform = QGuiApplication::platformName().toStdString();
    outcome.upload_platform = platform;
    if (platform == "offscreen") {
        outcome.status = "refused";
        outcome.message =
            "上传账本（Viewport::uploads()）要**真窗口**：现在是**无头**（platform=offscreen）—— "
            "offscreen 平台插件没有 RhiBasedRendering 能力 ⇒ 视口拿不到 RHI ⇒ **一次上传都不会发生**，"
            "账本必然是空的。空账本**不是**绿（无头下「画面跟着动」只能判**要上传的那批字节**的 sha256）。"
            "要读真账本：set QT_QPA_PLATFORM=windows 再跑同一条 window_probe 入口"
            "（src/gui/main.cpp 会在每条 op 之后等一次**真的**上传，然后把 uploads() 的账交到这里）。";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (uploads == 0) {
        outcome.status = "refused";
        outcome.message = "上传账本（Viewport::uploads()）：真窗口（platform=" + platform +
                          "）起来了，可是控件**一次都没上传**（0 次）—— 那说明 initialize() 没成、"
                          "或者没有任何一次 set_scene 走到 render()。这不是「账本是空的」，是"
                          "「画面根本没动」（rc=1）。";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.upload_records = uploads;
    outcome.upload_first_fingerprint = first_fingerprint;
    outcome.upload_last_fingerprint = last_fingerprint;
    outcome.upload_last_scene_frame = last_scene_frame;
    outcome.upload_last_vertex_bytes = last_vertex_bytes;
    const bool changed = first_fingerprint != last_fingerprint;
    outcome.message = "上传账本（Viewport::uploads()，platform=" + platform + "）：**真的**上传了 " +
                      std::to_string(uploads) + " 次；第一次指纹 " + first_fingerprint + "；最后一次指纹 " +
                      last_fingerprint + "（scene 帧 " + std::to_string(last_scene_frame) + "、顶点 " +
                      std::to_string(last_vertex_bytes) + " 字节）；指纹变过=" +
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
    request.camera_aspect = kAppSessionAspect;
    return load_request(request, model_path, error);
}

//   「会话来源」那份参数组 -> 一个窗口持有的会话。这是**窗口会话**自己的装载入口：命令行的
//   脚本入口把那份参数组解析成**一份** TimelineRequest（只有一份口径，见 gui/timeline_cli.cpp），
//   然后交给它 —— 于是那十项在这个入口里也真的有效果（收下却不用就是静默忽略）。
bool AppSession::load_request(const TimelineRequest &request, const std::string &model_path,
                              std::string *error) {
    // 装进一个新对象，成功了才换上来：装载失败（文件不在 / 读不动）时旧会话原样留着 —— 半个产物不许留在窗口里。
    auto fresh = std::make_unique<TimelineSession>();
    if (!fresh->open(request, error)) return false;
    // 装载完先求值到起始帧：交出去的那批字节必须属于会话当前那一帧。
    fresh->go_to(static_cast<FrameIndex>(fresh->meta().start_frame));
    if (!fresh->last_error().empty()) {
        if (error != nullptr) *error = fresh->last_error();
        return false;
    }
    // 「没交过像素」是窗口调用方的错（MainWindow 在每条命令之前 set_viewport_size），不是给命令行那两条路的 validate_request 要管的事 ⇒ 在这里点名拒绝。
    if (!viewport_size_known()) {
        if (error != nullptr) {
            *error = "视口的**真控件像素**还没交给会话（现在 " + std::to_string(viewport_width_) + "x" +
                     std::to_string(viewport_height_) +
                     "）：拾取（像素 -> 射线）与装配（相机矩阵的 aspect）用的是**同一对**（票 07），"
                     "没有它两处都算不出来 —— 调用方（MainWindow）在每条命令之前 set_viewport_size()。";
        }
        return false;
    }
    // 先静态校验（用即将上来的那一份现读的元数据，不碰旧会话）再换上来：校验失败时旧会话与借出去的那一份都原样留着。
    const GizmoSessionRequest gizmo_request =
        gizmo_request_for(*fresh, model_path, viewport_width_, viewport_height_);
    if (!GizmoSession::validate_request(gizmo_request, /*require_ops=*/false, error)) return false;
    session_ = std::move(fresh);
    // unique_ptr 搬的只是所有权 ⇒ 对象地址不变：借给操作器会话的就是这一份（唯一的一份 Scene）。
    gizmo_.adopt(*session_, gizmo_request);
    model_path_ = model_path;
    motion_path_ = request.motion_path;
    return true;
}

//
AppOutcome AppSession::open_request(const TimelineRequest &request, const std::string &action) {
    AppOutcome outcome = begin("open_request", action);
    //   会话用哪个 profile 是**装载那一刻**定的（与菜单里「物理预览」切 profile 那条路同一个
    //   约定）：先落到 profile_choice_，再装。
    if (!request.profile.empty()) profile_choice_ = request.profile;
    std::string error;
    const bool loaded = !request.project_load_path.empty()
                              ? load_project(request.project_load_path, &error, request.profile)
                              : load_request(request, request.model_path, &error);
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
                      profile_choice_ + "'";
    return finish(std::move(outcome));
}

bool AppSession::load_project(const std::string &path, std::string *error,
                              const std::string &profile_override) {
    TimelineRequest request;
    request.project_load_path = path;   // ★ 唯一的装载入口：模型引用按相对工程文件解析、动作内嵌 ★
    request.start_frame = 0;
    request.end_frame = -1;
    request.frame_cache = true;
    request.profile = profile_choice_;
    request.profile_override = profile_override;
    request.camera_aspect = kAppSessionAspect;

    auto fresh = std::make_unique<TimelineSession>();
    if (!fresh->open(request, error)) return false;

    const int start = fresh->meta().start_frame;
    const int live_end = static_cast<int>(fresh->timeline_end());
    int target = fresh->project_frame();
    project_frame_note_.clear();
    if (target < start || target > live_end) {
        project_frame_note_ = "（文件里记的游标是第 " + std::to_string(target) + " 帧，不在活范围 [" +
                              std::to_string(start) + ", " + std::to_string(live_end) +
                              "] 里 ⇒ 停在起始帧 " + std::to_string(start) + "）";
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
            *error = "视口的**真控件像素**还没交给会话（现在 " + std::to_string(viewport_width_) + "x" +
                     std::to_string(viewport_height_) +
                     "）：拾取（像素 -> 射线）与装配（相机矩阵的 aspect）用的是**同一对**（票 07）—— "
                     "调用方（MainWindow）在每条命令之前 set_viewport_size()。";
        }
        return false;
    }
    const GizmoSessionRequest gizmo_request =
        gizmo_request_for(*fresh, resolved_model, viewport_width_, viewport_height_);
    if (!GizmoSession::validate_request(gizmo_request, /*require_ops=*/false, error)) return false;
    session_ = std::move(fresh);
    gizmo_.adopt(*session_, gizmo_request);
    project_path_ = path;
    project_format_note_ = session_->project_format();
    project_reference_note_ = session_->project_evidence().model_reference;
    model_path_ = resolved_model;
    motion_path_.clear();   // 动作内嵌在工程文件里 ⇒ 没有"动作文件路径"（from_project() 为真）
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
    gizmo_.release_session();
    model_path_.clear();
    motion_path_.clear();
    project_path_.clear();
    project_format_note_.clear();
    project_reference_note_.clear();
    project_frame_note_.clear();
    last_error_.clear();
    outcome.ok = true;
    outcome.status = "ok";
    // 命令日志不清空：它是探针数这一项接上了没有的仪器，不是会话状态的一部分。
    outcome.message = had ? "新建工程：会话回到空（模型 / 动作 / 撤销栈 / 选择都清掉）"
                          : "新建工程：本来就是空会话（这一步仍然是一条命令，照样记一行）";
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
    std::string error;
    if (!load(resolved, motion_path_, &error)) {
        outcome.status = "refused";
        outcome.message = "打开模型 " + quote(resolved) + " 失败：" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    carry_session_log(outcome);
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "打开模型 " + quote(resolved) + "：模型名 " + quote(now.model_name) + "，" +
                      std::to_string(now.bones) + " 根骨" +
                      (now.has_motion ? ("；已打开的动作 " + quote(now.motion_path) + " 照旧带着")
                                      : "；还没有动作");
    return finish(std::move(outcome));
}

AppOutcome AppSession::open_model(const std::string &path, const std::string &action) {
    if (!path.empty()) return do_open_model(path, action, std::vector<std::string>());
    const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenModel);
    const FileDialogResult answer = ask_file(request, &dialogs_);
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
        outcome.message = "打开动作 " + quote(resolved) + "：还没有模型 —— 动作是挂在模型上的"
                          "（先 File → 导入 PMX · VMD 导入一个 .pmx，或者用一个工程文件打开会话）；"
                          "这一条**点名拒绝**，不许静默成功、也不留半个会话。";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::string error;
    if (!load(model_path_, resolved, &error)) {
        outcome.status = "refused";
        outcome.message = "打开动作 " + quote(resolved) + " 失败：" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "打开动作 " + quote(resolved) + "：第 " + std::to_string(now.start_frame) + ".." +
                      std::to_string(now.end_frame) + " 帧（" + std::to_string(now.end_frame + 1) +
                      " 帧；末帧是**活**范围）";
    return finish(std::move(outcome));
}

AppOutcome AppSession::open_motion(const std::string &path, const std::string &action) {
    if (!path.empty()) return do_open_motion(path, action, std::vector<std::string>());
    const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenMotion);
    const FileDialogResult answer = ask_file(request, &dialogs_);
    if (!answer.answered) return dialog_outcome("open_motion", action, answer);
    AppOutcome outcome = do_open_motion(answer.path, action, dialog_notes(answer));
    outcome.file_source = answer.source;
    outcome.file_from_queue = answer.from_queue;
    return outcome;
}

//
// 一个对话框（过滤器同时收 *.pmx 与 *.vmd），拿到路径后按扩展名分支：别的扩展名点名拒绝 ——
// 拿 .jpg 去猜「大概想导入模型」是最坏的一种帮忙。
AppOutcome AppSession::import_file(const std::string &action) {
    const FileDialogRequest request = file_dialog_request(FileDialogKind::ImportPmxVmd);
    const FileDialogResult answer = ask_file(request, &dialogs_);
    if (!answer.answered) return dialog_outcome("open_model", action, answer);
    const std::string extension = lower_extension(answer.path);
    if (extension == ".pmx" || extension == ".vmd") {
        AppOutcome outcome = extension == ".pmx"
                                 ? do_open_model(answer.path, action, dialog_notes(answer))
                                 : do_open_motion(answer.path, action, dialog_notes(answer));
        outcome.file_source = answer.source;
        outcome.file_from_queue = answer.from_queue;
        return outcome;
    }
    AppOutcome outcome = begin("open_model", action);
    outcome.file_path = answer.path;
    outcome.file_source = answer.source + "-unknown-extension";
    outcome.notes = dialog_notes(answer);
    outcome.status = "refused";
    outcome.message = "导入 PMX · VMD：" + quote(answer.path) + " 的扩展名 " + quote(extension) +
                      " 认不出来 —— 只认 .pmx（新会话 + 装上模型）与 .vmd（装进当前会话的动作）；"
                      "别的格式这一轮不做，也不拿它去猜。";
    last_error_ = outcome.message;
    return finish(std::move(outcome));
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
        const FileDialogResult answer = ask_file(request, &dialogs_);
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
    std::string error;
    if (!load_project(resolved, &error)) {
        outcome.status = "refused";
        outcome.message = "打开工程 " + quote(resolved) + " 失败：" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    carry_session_log(outcome);
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "打开工程 " + quote(resolved) + "：format=" + quote(project_format_note_) +
                      "，模型引用 " + quote(project_reference_note_) + "（解析成 " +
                      quote(model_path_) + "），" + std::to_string(now.bones) + " 根骨，第 " +
                      std::to_string(now.start_frame) + ".." + std::to_string(now.end_frame) +
                      " 帧（**活**范围；装载记录 load_end=" + std::to_string(now.load_end_frame) +
                      "），停在第 " + std::to_string(now.frame) + " 帧" + project_frame_note_;
    return finish(std::move(outcome));
}

AppOutcome AppSession::save_project(const std::string &path, const std::string &action) {
    if (session_ == nullptr) {
        AppOutcome outcome = begin("save_project", action);
        outcome.status = "refused";
        outcome.message = "保存工程：还没有会话（先新建工程 / 导入 PMX · VMD / 打开工程）—— "
                          "没有东西可存，也没有半个文件可留下。";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::string resolved = path;
    std::vector<std::string> notes;
    FileDialogResult origin;
    if (resolved.empty()) {
        FileDialogRequest request = file_dialog_request(FileDialogKind::SaveProject);
        request.suggested = suggested_project_name();
        const FileDialogResult answer = ask_file(request, &dialogs_);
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
        outcome.message = "保存工程 " + quote(resolved) + " 失败：" + evidence.error +
                          "（这一条**点名**；写盘前的东西一件都没动 —— 工程文件是既有实现一次写出去的）";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    project_path_ = resolved;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "保存工程 " + quote(resolved) + "：" + std::to_string(evidence.document_bytes) +
                      " 字节 sha256=" + evidence.document_sha256 + "；模型引用 " +
                      quote(evidence.model_reference) + "；动作**内嵌**（骨键 " +
                      std::to_string(evidence.bone_keys) + " / 形态键 " +
                      std::to_string(evidence.morph_keys) + " / 相机键 " +
                      std::to_string(evidence.camera_keys) + "）；末帧：装载记录 end=" +
                      std::to_string(evidence.record_end) + " 活值 end_live=" +
                      std::to_string(evidence.live_end) + "；★ 存盘不是可撤销动作（栈 depth " +
                      std::to_string(evidence.stack_depth_before) + " -> " +
                      std::to_string(evidence.stack_depth_after) + " 逐位不变）★";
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
    OperatorResult result;
    std::string problem;
    RunStatus status = RunStatus::Ok;
    std::string worker_exception;           // 工作线程里抛出来的异常（点名；非空 ⇒ 这一跑没成）
};

std::string export_progress_text(const AppExportProgressReport &report) {
    std::string text = "；★ 导出期间（**在工作线程上**跑，UI 线程只泵事件循环）：帧进度 " +
                       std::to_string(report.frame_events) + " 条（" + std::to_string(report.frame_first) +
                       ".." + std::to_string(report.frame_done) + " / " + std::to_string(report.frame_total) +
                       " 帧；每帧 +1=" + yes_no(report.frame_per_frame) + "，单调不减=" +
                       yes_no(report.frame_monotone) + "）；阶段事件 " + std::to_string(report.stage_events) +
                       " 条（最后：" + (report.stage.empty() ? std::string("-") : report.stage) + " " +
                       std::to_string(report.stage_step) + "/" + std::to_string(report.stage_steps) +
                       "）；事件循环被请求转了 " + std::to_string(report.pumps) +
                       " 次（自报的账 —— \"事件循环真的转过\"那条判据的证据是探针自己的 tick 计数）；"
                       "★ 本票**不提供取消**（导出一旦开始就跑完：界面上没有取消按钮，"
                       "中途关窗口也不会留下半个产物）★";
    if (report.callback_errors != 0) {
        text += "；★ 进度回调抛了 " + std::to_string(report.callback_errors) +
                " 次异常（已经兜住并**点名**：" + report.callback_error +
                "）—— 导出照样跑完、产物一个字节都没变 ★";
    }
    return text;
}

// 两个钩子都由调用方装；没人装 ⇒ 仍然在别的线程上跑，只是没人听。
void AppSession::set_export_progress_callback(ExportProgressCallback callback) {
    export_progress_callback_ = std::move(callback);
}

void AppSession::set_event_loop_pump(std::function<void()> pump) { pump_ = std::move(pump); }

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
        outcome.message = "导出烘焙 VMD：**已经在导出**了（上一次还没跑完）—— 一次只做一份，"
                          "两次烘焙会落在同一个临时目录上、把第一份的产物踩烂。等它跑完再来"
                          "（本票**不提供取消**：已经开始的那一次会跑完）。";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_ == nullptr) {
        AppOutcome outcome = begin("export_baked_vmd", action);
        outcome.status = "refused";
        outcome.message = "导出烘焙 VMD：还没有会话（先新建工程 / 导入 PMX · VMD / 打开工程）—— "
                          "没有动作可塌陷成纯 FK，也没有半个产物可留下。";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    if (!state().has_motion) {
        AppOutcome outcome = begin("export_baked_vmd", action);
        outcome.status = "refused";
        outcome.message = "导出烘焙 VMD：这个会话里还没有动作（只有模型）—— 烘焙的是**这个会话的动作**，"
                          "没有动作就没有东西可塌陷成纯 FK。先导入一个 .vmd，或者打开一个动作内嵌的"
                          "工程文件。";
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
        const FileDialogResult answer = ask_file(request, &dialogs_);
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
        return refuse("导出烘焙 VMD " + quote(resolved) + "：要写进去的**目录**不存在：" +
                      quote(parent.string()) + " —— 先建目录再导出；这一层**不**替你建目录，"
                      "也**不留**下半个产物。");
    }
    if (std::filesystem::is_directory(fs_target, fs_error)) {
        return refuse("导出烘焙 VMD " + quote(resolved) + "：目标已经是一个**目录**，写不进去 —— "
                      "产物的路径要指向一个文件（这一层不猜你要写哪一个）。");
    }

    outcome.export_attempted = true;
    std::vector<std::uint8_t> motion_bytes;
    std::string encode_error;
    if (!session_->write_motion_bytes(&motion_bytes, &encode_error)) {
        return refuse("导出烘焙 VMD：把**这个会话的动作**编码成 VMD 失败：" + encode_error +
                      "（唯一编码器 = eval/vmd_draft.h 的 reproduce_motion）—— 一个字节都没写出去。");
    }
    outcome.export_motion_bytes = motion_bytes.size();
    outcome.export_motion_sha256 = sha256_of_bytes(motion_bytes);
    outcome.export_motion_matches_source = session_->carrier().matches_source;

    const std::filesystem::path temp_root = std::filesystem::temp_directory_path(fs_error);
    if (fs_error) {
        return refuse("导出烘焙 VMD：拿不到系统临时目录（" + fs_error.message() +
                      "）—— 算子要一个输出目录，没有它就没有东西可跑（一个字节都没写出去）。");
    }
    // 摘要取的是**绝对**目标路径：同一个相对路径在两个 checkout 下是两个目标，用相对路径当键会把
    // 它们指进同一个目录、互相删对方的产物。名字里再带进程身份 —— 同一台机器上两个进程导出同一个
    // 目标时也各用各的目录（同一个目标重复导出不再靠复用目录来"不越积越多"）。
    std::error_code absolute_error;
    const std::filesystem::path absolute_target = std::filesystem::absolute(fs_target, absolute_error);
    const std::string scratch_key = (absolute_error ? fs_target : absolute_target).u8string();
    Sha256 scratch_hash;
    scratch_hash.update(scratch_key.data(), scratch_key.size());
    const std::filesystem::path scratch =
        temp_root /
        ("mmdm-export-baked-vmd-" + scratch_hash.hex_digest().substr(0, 16) + "-" + unique_suffix("run"));
    std::filesystem::remove_all(scratch, fs_error);
    std::filesystem::create_directories(scratch, fs_error);
    if (fs_error) {
        return refuse("导出烘焙 VMD：建不出临时目录 " + quote(scratch.string()) + "：" +
                      fs_error.message() + "（一个字节都没写出去）");
    }
    outcome.export_scratch = scratch.string();
    const std::filesystem::path session_motion = scratch / "session-motion.vmd";
    {
        std::string write_error;
        if (!write_binary_bytes(session_motion.string(), motion_bytes.data(), motion_bytes.size(),
                                &write_error)) {
            std::filesystem::remove_all(scratch, fs_error);
            return refuse("导出烘焙 VMD：写不出临时动作文件 " + quote(session_motion.string()) + "：" +
                          write_error + "（临时目录已经删掉；一个字节都没写出去）");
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
        // 请求的那个拼写），外加它的来源指纹。只交名字（meta.profile 是 profile 的 name 字段）就等于让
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
    // UI 线程只做两件事：泵事件循环（窗口在烘焙期间真的在转）与抽干进度（工作线程排的队 -> 进度回调，只有主线程能做；
    // 回调抛异常 ⇒ 兜住 + 点名，继续跑）。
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
                report.callback_error = std::string("进度回调抛了异常：") + error.what();
            }
        } catch (...) {
            ++report.callback_errors;
            if (report.callback_error.empty()) {
                report.callback_error = "进度回调抛了异常（非 std::exception）";
            }
        }
    };
    const auto drain = [&job, &deliver]() {
        std::deque<OperatorProgress> batch;
        bool finished = false;
        {
            std::lock_guard<std::mutex> lock(job->mutex);
            batch.swap(job->pending);
            finished = job->finished;
        }
        for (const OperatorProgress &event : batch) deliver(event);
        return finished;
    };

    std::thread worker;
    try {
        worker = std::thread([job, params]() {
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
                job->worker_exception = "（不是 std::exception 的异常）";
            }
            std::lock_guard<std::mutex> lock(job->mutex);
            job->finished = true;
        });
    } catch (const std::exception &error) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("导出烘焙 VMD " + quote(resolved) + "：起不了**工作线程**：" + error.what() +
                      "（烘焙没有跑 —— 这一跑一个字节都没写出去；临时目录已经删掉）");
    }
    export_in_progress_ = true;   // 只由 UI 线程写/读（重入的那一次也在 UI 线程上）
    for (;;) {
        if (pump_) {
            ++outcome.export_progress.pumps;
            try {
                pump_();
            } catch (const std::exception &error) {
                // 泵坏了不许把这一跑拖死：记一次并继续等（工作线程照样在跑）。
                if (outcome.export_progress.callback_error.empty()) {
                    outcome.export_progress.callback_error =
                        std::string("事件循环泵抛了异常：") + error.what();
                }
            } catch (...) {
                if (outcome.export_progress.callback_error.empty()) {
                    outcome.export_progress.callback_error = "事件循环泵抛了异常（非 std::exception）";
                }
            }
        } else {
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
        }
        if (drain()) break;
    }
    worker.join();
    export_in_progress_ = false;

    outcome.export_ran_operator = true;
    OperatorResult result = std::move(job->result);
    const std::string problem = job->problem;
    const RunStatus status = job->status;
    if (!job->worker_exception.empty()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("导出烘焙 VMD " + quote(resolved) + "：**工作线程里抛了异常**：" +
                      job->worker_exception + "（烘焙没跑完 —— 临时目录已经删掉；"
                      "**一个字节都没写出去**）");
    }
    outcome.export_operator_lines = result.log.size();
    // 算子的日志行附在结论里、不进命令日志：「每条 trigger 恰好一行」不受影响，而且这是真的跑了同一个算子的字据。
    for (const std::string &line : result.log) outcome.notes.push_back(line);
    if (status != RunStatus::Ok || !result.ok) {
        std::filesystem::remove_all(scratch, fs_error);
        const std::string why = problem.empty() ? unnamed_operator_failure(result) : problem;
        return refuse("导出烘焙 VMD " + quote(resolved) + "：烘焙算子 bake 没跑成（" +
                      (status == RunStatus::Ok ? std::string("execute 判定失败")
                                               : std::string("算子入口拒绝")) +
                      "）：" + why + "（临时目录已经删掉；**一个字节都没写出去**）");
    }

    // 产物名用开始那一刻的模型路径算（model_path_ 在导出期间可能已经指向另一个模型）。
    const std::filesystem::path product_file = scratch / (file_stem(export_model_path) + "_baked.vmd");
    std::vector<std::uint8_t> product;
    std::string read_error;
    if (!nanoem_support::read_binary_file(product_file.string(), product, read_error)) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("导出烘焙 VMD " + quote(resolved) + "：算子报成功，可是它的产物 " +
                      quote(product_file.string()) + " 读不回来：" + read_error +
                      "（临时目录已经删掉；**一个字节都没写出去**）");
    }
    if (product.empty()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("导出烘焙 VMD " + quote(resolved) + "：算子写出来的产物是**空文件**（0 字节）—— "
                      "空产物不是绿（临时目录已经删掉；**一个字节都没写出去**）");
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
        return refuse("导出烘焙 VMD " + quote(resolved) + "：算子报成功，可是它**没有报出**自己写了哪个"
                      "产物（role=baked_vmd）—— 没有这一笔账，盘上那份就没有东西可以对；不安装、"
                      "不报成功（临时目录已经删掉；**一个字节都没写出去**）");
    }
    const std::filesystem::path declared_path = std::filesystem::u8path(declared->path);
    if (declared_path.lexically_normal() != product_file.lexically_normal()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("导出烘焙 VMD " + quote(resolved) + "：算子报出的产物路径 " + quote(declared->path) +
                      " 不是它该写的那个 " + quote(product_file.string()) +
                      "（对不上账就不安装；临时目录已经删掉；**一个字节都没写出去**）");
    }
    const std::string disk_sha = sha256_of_bytes(product);
    if (declared->bytes != static_cast<long long>(product.size()) || declared->sha256 != disk_sha) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("导出烘焙 VMD " + quote(resolved) + "：算子报出的产物是 " +
                      std::to_string(declared->bytes) + " 字节 sha256=" + declared->sha256 + "，盘上那份是 " +
                      std::to_string(product.size()) + " 字节 sha256=" + disk_sha +
                      " —— 两者不是同一批字节（读到的不是算子刚写的那一份）；不安装、不报成功"
                      "（临时目录已经删掉；**一个字节都没写出去**）");
    }
    const std::string part_path = resolved + "." + unique_suffix("part");
    std::string write_error;
    if (!write_binary_bytes(part_path, product.data(), product.size(), &write_error)) {
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("导出烘焙 VMD " + quote(resolved) + "：写盘失败：" + write_error +
                      "（临时文件 " + quote(part_path) + " 已经删掉 —— **不留半个产物**；盘上原来那个文件"
                      "一个字节都没动）");
    }
    std::filesystem::rename(std::filesystem::u8path(part_path), fs_target, fs_error);
    if (fs_error) {
        const std::string why = system_error_text(fs_error);
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("导出烘焙 VMD " + quote(resolved) + "：把临时文件改名成产物失败：" + why +
                      "（临时文件已经删掉 —— **不留半个产物**；盘上原来那个文件一个字节都没动）");
    }
    std::filesystem::remove_all(scratch, fs_error);   // 临时目录（含算子的 manifest.json）随它删掉

    outcome.export_ok = true;
    outcome.export_product_path = resolved;
    outcome.export_product_bytes = product.size();
    outcome.export_product_sha256 = disk_sha;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.product_summary = "导出烘焙 VMD：产物 " + quote(resolved) + " " +
                              std::to_string(outcome.export_product_bytes) + " 字节 sha256=" +
                              outcome.export_product_sha256;
    outcome.message = "导出烘焙 VMD " + quote(resolved) + "：产物 " +
                      std::to_string(outcome.export_product_bytes) + " 字节 sha256=" +
                      outcome.export_product_sha256 + "；经**算子入口** run_operator(\"bake\") 跑的是"
                      "**同一条**算子（参数：" + params_text + "）；交给算子的动作是**这个会话的动作**"
                      "（物化 " + std::to_string(outcome.export_motion_bytes) + " 字节 sha256=" +
                      outcome.export_motion_sha256 + "，唯一编码器 reproduce_motion；与源动作逐字节相同=" +
                      (outcome.export_motion_matches_source ? "1" : "0") + "）；★ 源 PMX / 源 VMD "
                      "一个字节都没写，产物目录里只多了产物那一个文件（算子的 manifest 写在临时目录里、"
                      "随它删掉了）★" +
                      export_progress_text(outcome.export_progress);
    return finish(std::move(outcome));
}

AppOutcome AppSession::set_frame(int frame, const std::string &action) {
    AppOutcome outcome = begin("set_frame", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "set_frame(" + std::to_string(frame) +
                          ")：还没有会话（先新建工程 / 导入模型）—— 帧号无处可放";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const TimelineFrameSample &sample = session_->go_to(static_cast<FrameIndex>(frame));
    if (!session_->last_error().empty()) {
        outcome.status = "refused";
        outcome.message = "set_frame(" + std::to_string(frame) + ") 被拒绝：" + session_->last_error();
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "set_frame(" + std::to_string(frame) + ")：会话停在第 " +
                      std::to_string(session_->display_frame()) + " 帧（cache=" + sample.cache + "）";
    return finish(std::move(outcome));
}

void AppSession::reevaluate_after_edit(AppOutcome *outcome) {
    if (session_ == nullptr) return;
    const int start = session_->meta().start_frame;
    const int live_end = static_cast<int>(session_->timeline_end());
    int target = session_->display_frame();
    if (target < start || target > live_end) {
        const int old = target;
        target = start;
        outcome->message += "（这一步让活范围变成 [" + std::to_string(start) + ", " +
                            std::to_string(live_end) + "]，原来停的第 " + std::to_string(old) +
                            " 帧不在里面了 ⇒ 会话停在起始帧 " + std::to_string(start) + "）";
    }
    session_->go_to(static_cast<FrameIndex>(target));
    if (!session_->last_error().empty()) {
        outcome->message += "（重跑求值失败：" + session_->last_error() + "）";
    }
}

AppOutcome AppSession::undo_or_redo(bool undo_direction, const std::string &action) {
    const char *command = undo_direction ? "undo" : "redo";
    AppOutcome outcome = begin(command, action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = std::string(undo_direction ? "撤销" : "重做") +
                          "：还没有会话（先新建工程 / 导入模型）—— 没有编辑可回退";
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
        outcome.message = std::string(undo_direction ? "撤销" : "重做") + "没有做成：" + step.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = std::string(undo_direction ? "撤销" : "重做") + " " + quote(step.label) + "：" +
                      std::to_string(step.deltas) + " 条 delta；depth " +
                      std::to_string(step.depth_before) + " -> " + std::to_string(step.depth_after) +
                      "，cursor " + std::to_string(step.cursor_before) + " -> " +
                      std::to_string(step.cursor_after) + "（一步 = 一次手势）";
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
        outcome.message = "选中骨 #" + std::to_string(index) + "：还没有模型（选择是模型的骨下标）";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const DeformSkeleton &skeleton = session_->scene().models[0].skeleton;
    const int bones = static_cast<int>(skeleton.bones.size());
    if (index < 0 || index >= bones) {
        outcome.status = "refused";
        outcome.message = "选中骨 #" + std::to_string(index) + "：这个模型只有 " + std::to_string(bones) +
                          " 根骨（合法下标 0.." + std::to_string(bones - 1) + "）—— 越界不许静默夹取";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = "选中骨 #" + std::to_string(index) +
                          "：操作器会话没有接上这一份会话（这是缺陷：装载那条路必须 adopt 它）";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    GizmoOp op;
    op.kind = GizmoOp::Kind::SelectBone;
    op.bone = index;
    const GizmoOpResult result = gizmo_.run_op(op, 0);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = "选中骨 #" + std::to_string(index) + "：操作器会话拒绝了：" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "选中骨 #" + std::to_string(index) + " " + quote(selected_bone_name()) +
                      "（视口拾取与大纲点行落地的是**同一个** selected_bone、同一个结论）" + extra;
    return finish(std::move(outcome));
}

AppOutcome AppSession::select_bone(int index, const std::string &action) {
    return select_index(index, "select_bone", action, std::string());
}

AppOutcome AppSession::select_model(const std::string &action) {
    AppOutcome outcome = begin("select_model", action);
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = "选中模型：还没有会话（先 File → 新建工程 / 导入 PMX · VMD）";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    gizmo_.clear_selection();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "选中**模型**（不是骨骼）：骨的选择清空（selected_bone=-1）—— 大纲第 0 行是模型那一行；"
                      "视口与大纲看的都是这一个状态";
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
        outcome.message = "视口拾取 (" + number_text(px) + ", " + number_text(py) +
                          ")：还没有会话（先新建工程 / 导入模型）—— 拾取要的是求值器算出来的骨骼世界位置";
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
        outcome.message = "视口拾取 (" + number_text(px) + ", " + number_text(py) +
                          ") 被拒绝：" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::string evidence = "；像素 (" + number_text(px) + ", " + number_text(py) + ")：候选 " +
                                 std::to_string(result.candidates) + " 根 / 命中 " +
                                 std::to_string(result.hits) + " 根、判据 " +
                                 (result.picked ? (result.source.empty() ? std::string("-") : result.source)
                                                : std::string("（一个判据都没命中）")) +
                                 "、t=" + number_text(result.t);
    if (!result.picked) {
        gizmo_.clear_selection();
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = "视口拾取 (" + number_text(px) + ", " + number_text(py) + ")：没命中任何骨" +
                          evidence + " ⇒ 选择清空（这不是失败：点空处就是没选中）";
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
    const std::string what = "改数（" + component + " = " + number_text(value) + "）";
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = what + "：还没有会话（先 File → 新建工程 / 导入 PMX · VMD）—— 没有动作可写";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::string bone_name = selected_bone_name();
    if (bone_name.empty()) {
        outcome.status = "refused";
        outcome.message = what + "：**还没有选中骨** —— 这个数要写在哪一根骨上？"
                          "（先在视口里点一根骨，或者在大纲里点一行；大纲第 0 行是**模型**，不是骨）";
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
        outcome.message = what + " 被拒绝：" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_component = component;
    outcome.edit_value = value;
    outcome.message = what + "：骨 #" + std::to_string(result.bone) + " " + quote(bone_name) + " 第 " +
                      std::to_string(result.frame) + " 帧写进动作（经**写回缝**的算子 '" +
                      result.edit.operator_name + "'：status=" + result.edit.status + "、wrote_edit=" +
                      (result.edit.wrote_edit ? "1" : "0") + "、覆盖 " +
                      (result.edit_has_rotation ? "旋转" : "平移") + "分量、产物 " +
                      std::to_string(result.edit.product_bytes) + " 字节 sha256=" +
                      result.edit.product_sha256 + "；撤销栈 depth " +
                      std::to_string(session_->undo_depth()) + " / cursor " +
                      std::to_string(session_->undo_cursor()) + "）";
    return finish(std::move(outcome));
}

AppOutcome AppSession::keypose(const std::string &bone_name, int frame, const std::string &action) {
    AppOutcome outcome = begin("keypose", action);
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = "打关键帧：还没有会话（先 File → 新建工程 / 导入 PMX · VMD）—— 没有动作可写";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::string name = bone_name;
    if (name.empty()) name = selected_bone_name();
    if (name.empty()) {
        outcome.status = "refused";
        outcome.message = "打关键帧：**还没有选中骨** —— 把**哪一根**骨这一帧看见的姿态写成键？"
                          "（先在视口里点一根骨，或者在大纲里点一行；大纲第 0 行是**模型**，不是骨）";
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
        outcome.message = "打关键帧（骨 '" + name + "' 第 " + std::to_string(target) + " 帧）被拒绝：" +
                          result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_bone = name;
    outcome.edit_frame = target;
    outcome.message = "打关键帧：骨 #" + std::to_string(result.bone) + " " + quote(name) + " 第 " +
                      std::to_string(target) + " 帧写下一个键（经**写回缝**的算子 '" +
                      result.edit.operator_name + "'：wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") +
                      "、产物 " + std::to_string(result.edit.product_bytes) + " 字节 sha256=" +
                      result.edit.product_sha256 + "；这一帧的姿态 sha256 " +
                      result.pose_before_sha256 + " -> " + result.pose_after_sha256 +
                      "（相同 ⇒ 你看见的那一帧没有被这次打键改掉）；撤销栈 depth " +
                      std::to_string(session_->undo_depth()) + " / cursor " +
                      std::to_string(session_->undo_cursor()) + "）";
    return finish(std::move(outcome));
}

AppOutcome AppSession::mouse_op(const GizmoOp &op, const std::string &action) {
    const char *command = op.kind == GizmoOp::Kind::Grab ? "grab_viewport" : "drag_viewport";
    AppOutcome outcome = begin(command, action);
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome.status = "refused";
        outcome.message = std::string("视口鼠标（") + command +
                          "）：还没有会话（先新建工程 / 导入模型）—— 拖拽要的是求值器算出来的骨骼";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const GizmoOpResult result = gizmo_.run_op(op, 0);
    fill_edit(&outcome, result);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = std::string("视口鼠标（") + command + "）：" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = std::string("视口鼠标（") + command + "）：像素 (" + number_text(op.x0) + ", " +
                      number_text(op.y0) + ") -> (" + number_text(op.x1) + ", " + number_text(op.y1) +
                      ")、骨 #" + std::to_string(result.bone) + " " + quote(result.bone_name) +
                      "、手柄 " + result.axis_name + "、这一次拖拽的变换 " + result.transform_sha256 +
                      "；写回缝：" + (result.edit.attempted
                                          ? ("算子 '" + result.edit.operator_name + "' status=" +
                                             result.edit.status + " wrote_edit=" +
                                             (result.edit.wrote_edit ? "1" : "0") + " 上传字节变了=" +
                                             (result.upload_changed ? "1" : "0"))
                                          : std::string("**没有走到写回**（这一抓没有产生编辑）"));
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
    evidence.fingerprint = state.frames.fingerprint;
    return evidence;
}

//
bool AppSession::reload_with_profile(const std::string &profile, std::string *error) {
    if (session_ == nullptr) {
        if (error != nullptr) *error = "还没有会话 —— 没有 profile 可换";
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
        outcome.message = "物理预览：还没有会话（先 File → 新建工程 / 导入 PMX · VMD / 打开工程）—— "
                          "没有会话就没有 profile 可换；这一步一个字段都不改，也没有半个产物。";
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
        outcome.message = "物理预览：把会话的 profile 从 '" + from + "' 换成 '" + target +
                          "' 没做成：" + error + "（旧会话与这一次的选择都原样留着 —— 换 profile 是一次"
                          "**装载**，失败了就不许留下半个会话）";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "物理预览：" + std::string(was_physics ? "关" : "开") + " —— 会话的 profile '" +
                      from + "' -> '" + now.profile + "'（来源 " + now.profile_origin + "，substeps " +
                      std::to_string(now.substeps) + "，physics=" + std::string(now.physics ? "on" : "off") +
                      "）；★ 会话是**真的重建**过的（TimelineSession::open：步进器与求值器都是新 profile "
                      "那一份）⇒ 预览与**导出**用的是同一个 profile ★。代价如实说：重建 = 撤销栈与选择"
                      "清空、游标回到起始帧 " + std::to_string(now.start_frame) + "。";
    return finish(std::move(outcome));
}

//
// 写的是这个会话的求值器在此刻那一帧算出来的每骨世界矩阵，与 CLI 的 dump_bones --format json 同一批字段、同一份数值格式 ⇒ 两条独立出口可以逐位对账。
//
// 物理判据要的是骨级的量（哪根骨、哪一帧、差多少 MMD 单位），而上传指纹只覆盖蒙皮顶点字节 —— 那件事在指纹里看不见。
AppOutcome AppSession::dump_bones(const std::string &path, const std::string &action) {
    AppOutcome outcome = begin("dump_bones", action);
    outcome.bones_dump_attempted = true;
    outcome.bones_dump_path = path;
    if (path.empty()) {
        outcome.status = "refused";
        outcome.message = "骨骼出口：要一个**产物路径**（--op dump-bones:<path>）—— 没有路径就"
                          "没有东西可写；一个字节都没写。";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "骨骼出口：还没有会话（先 File → 新建工程 / 导入 PMX · VMD / 打开工程）"
                                     "—— 没有会话就没有骨架可交；一个字节都没写。";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_->scene().models.empty()) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "骨骼出口：这个会话里还没有模型实例 —— 没有骨架可交（先导入一个 .pmx）"
                                     "；一个字节都没写。";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    int frame = session_->display_frame();
    if (frame < 0) frame = session_->meta().start_frame;
    // 先确保求值器真的在这一帧（缓存命中而求值器在别处 ⇒ 重算），否则交出去的骨矩阵可能属于别的一帧。
    std::string problem;
    if (!session_->ensure_evaluation_at(static_cast<FrameIndex>(frame), &problem)) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "骨骼出口 " + quote(path) + "：会话到不了第 " + std::to_string(frame) +
                                     " 帧：" + problem + "（一个字节都没写）";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const Scene &scene = session_->scene();
    const std::vector<ModelEvaluation> &results = session_->evaluator().results();
    const std::size_t skeleton_bones = scene.models[0].skeleton.bones.size();
    if (results.empty() || results.front().bones.size() != skeleton_bones) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "骨骼出口 " + quote(path) + "：求值结果与骨架对不上（骨架 " +
                                     std::to_string(skeleton_bones) + " 根骨，求值结果 " +
                                     std::to_string(results.empty() ? 0 : results.front().bones.size()) +
                                     " 根）—— 这是缺陷，不是「没有模型」（一个字节都没写）";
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
    Sha256 hash;
    if (!text.empty()) hash.update(text.data(), text.size());
    const std::string digest = hash.hex_digest();
    const std::string part_path = path + ".part";
    std::string write_error;
    if (!write_binary_bytes(part_path, text.data(), text.size(), &write_error)) {
        std::error_code cleanup_error;
        std::filesystem::remove(std::filesystem::u8path(part_path), cleanup_error);
        outcome.status = "refused";
        outcome.message = "骨骼出口 " + quote(path) + "：写盘失败：" + write_error +
                          "（临时文件 " + quote(part_path) + " 已经删掉 —— **不留半个产物**）";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::error_code fs_error;
    std::filesystem::rename(std::filesystem::u8path(part_path), std::filesystem::u8path(path), fs_error);
    if (fs_error) {
        const std::string why = fs_error.message();
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        outcome.status = "refused";
        outcome.message = "骨骼出口 " + quote(path) + "：把临时文件改名成产物失败：" + why +
                          "（临时文件已经删掉 —— **不留半个产物**）";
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
    outcome.product_summary = "骨骼出口：产物 " + quote(path) + " " + std::to_string(text.size()) +
                              " 字节 sha256=" + digest;
    outcome.message = "骨骼出口 " + quote(path) + "：第 " + std::to_string(frame) + " 帧、" +
                      std::to_string(bones.size()) + " 根骨的**世界矩阵**（与 dump_bones --format json "
                      "同一批字段），" + std::to_string(text.size()) + " 字节 sha256=" + digest +
                      "；这一帧是**这个会话的求值器**算出来的（profile='" + now.profile + "' physics=" +
                      std::string(now.physics ? "on" : "off") + " substeps=" + std::to_string(now.substeps) +
                      "）—— 它就是这个窗口此刻画的那一副骨架（同一份求值结果）。";
    return finish(std::move(outcome));
}

//

bool AppSession::view_gesture_ready(AppOutcome *outcome, const std::string &what) {
    if (session_ == nullptr || !gizmo_.has_session()) {
        outcome->status = "refused";
        outcome->message = what + "：还没有会话（先 File → 新建工程 / 导入 PMX · VMD / 打开工程）—— "
                          "没有会话就没有相机可以动（会话相机也不存在）";
        last_error_ = outcome->message;
        return false;
    }
    if (!viewport_size_known()) {
        outcome->status = "refused";
        outcome->message = what + "：视口的**真控件像素**是 " + std::to_string(viewport_width_) + "x" +
                          std::to_string(viewport_height_) + "（尺寸为零）—— 导航会改相机矩阵的 aspect "
                          "并重新装配，没有像素就没有那一步（票 04/07：0x0 一律点名拒绝，"
                          "不拿一个常数顶上）";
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
    const std::string man = step.gesture == "pan" ? std::string("Shift+中键")
                           : step.gesture == "zoom" ? std::string("滚轮") : std::string("中键");
    outcome->ok = true;
    outcome->status = "ok";
    outcome->message = std::string("视图导航（") + step.gesture + "，" + man + "）：" +
                       (step.gesture == "orbit"
                            ? ("yaw " + number_text(step.yaw_before) + " -> " + number_text(step.yaw_after) +
                               "、pitch " + number_text(step.pitch_before) + " -> " +
                               number_text(step.pitch_after) + "（" + number_text(step.dx) + ", " +
                               number_text(step.dy) + " 像素）")
                        : step.gesture == "pan"
                            ? ("pivot (" + vec3_text(step.pivot_before) + ") -> (" +
                               vec3_text(step.pivot_after) + ")（" + number_text(step.dx) + ", " +
                               number_text(step.dy) + " 像素；一个像素 = " +
                               number_text(step.world_per_pixel) + " MMD 单位）")
                            : ("distance " + number_text(step.distance_before) + " -> " +
                               number_text(step.distance_after) + "（滚了 " + std::to_string(step.steps) +
                               " 格）")) +
                       "；谁在赢=编辑器相机（" + (now.active ? std::string("active") : std::string("?!")) +
                       "）—— 会话相机（" + std::string("轨道 / 默认相机") + "）**一个字节都没动**，"
                       "导出用的仍然是它；要回到会话相机：View → 对齐会话相机";
    if (step.clamped) {
        outcome->message += "；★到界★ " + step.clamp_text;
    }
    return finish(std::move(*outcome));
}

AppOutcome AppSession::orbit_view(float dx, float dy, const std::string &action) {
    AppOutcome outcome = begin("orbit", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "middle";   // 无头 op 与"中键拖"**同一条数学**：这里如实说它是什么
    if (!view_gesture_ready(&outcome, "轨道旋转（orbit）")) return finish(std::move(outcome));
    EditorCamera editor = editor_camera_seeded();
    const EditorCameraStep step = editor_camera_orbit(&editor, dx, dy);
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, "-", "middle");
}

AppOutcome AppSession::pan_view(float dx, float dy, const std::string &action) {
    AppOutcome outcome = begin("pan", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "middle";
    if (!view_gesture_ready(&outcome, "平移（pan）")) return finish(std::move(outcome));
    EditorCamera editor = editor_camera_seeded();
    const EditorCameraStep step = editor_camera_pan(&editor, dx, dy, viewport_height_);
    session_->set_editor_camera(editor);
    return apply_view_gesture(&outcome, step, "-", "middle");
}

AppOutcome AppSession::zoom_view(int steps, const std::string &action) {
    AppOutcome outcome = begin("zoom", action);
    outcome.view_nav.phase = "-";
    outcome.view_nav.button = "wheel";
    if (!view_gesture_ready(&outcome, "推拉（zoom）")) return finish(std::move(outcome));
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
    if (!view_gesture_ready(&outcome, "对齐会话相机")) return finish(std::move(outcome));
    const int frame = session_->display_frame() >= 0 ? session_->display_frame() : session_->meta().start_frame;
    const SessionCamera session_view =
        session_->session_camera_only(static_cast<FrameIndex>(frame));
    EditorCamera editor = editor_camera_from(session_view.camera);
    editor.active = false;       // ← 交出控制权：会话相机在赢（见 gui/session_camera.h 的 view_camera_at）
    const float aspect = viewport_aspect();
    const bool was_active = session_->editor_camera().active;
    session_->set_editor_camera(editor);
    outcome.view_nav.changed = was_active;   // 原来就是会话相机 ⇒ 这一次没换人（但仍然是成功的一条命令）
    outcome.view_nav.handled = true;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = std::string("对齐会话相机：视口的相机回到**会话相机**（") + session_view.source +
                      "；第 " + std::to_string(frame) + " 帧，camera_matrix_sha256=" +
                      session_camera_matrix_sha256(session_view.camera, aspect) +
                      "）—— 之前" + (was_active ? "是编辑器相机（被鼠标导航切走的）" : "本来就是会话相机") +
                      "；编辑器相机的那几个数（pivot / yaw / pitch / distance）**重新播种**成会话相机此刻的值"
                      "（下一次导航从你正在看的地方接着走，不跳）";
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
        outcome.message = std::string("视图导航：") + phase + ":" + button +
                          " **不是**导航（与 Blender 一致：左键 = 选中 / 操作器）—— 这一次事件交给"
                          "拾取 / 操作器那条老路（票 16 的 press/move/release 一个字节没动）；"
                          "相机的任何一个数都没有变（导航是：中键 orbit / Shift+中键 pan / 滚轮 zoom）";
        return finish(std::move(outcome));
    }
    if (gesture == ViewGesture::None) {
        outcome.view_nav.handled = false;
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = std::string("视图导航：") + phase + ":" + button +
                          " 谁也不吃（今天没有上下文菜单）—— 相机没动，也不进拾取那条路";
        return finish(std::move(outcome));
    }
    if (!view_gesture_ready(&outcome, "视图导航（" + phase + ":" + button + "）")) {
        return finish(std::move(outcome));
    }
    if (event.phase == ViewPointerPhase::Release) {
        const bool was = nav_drag_.active;
        nav_drag_.active = false;
        outcome.view_nav.handled = true;
        outcome.view_nav.changed = false;
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = std::string("视图导航（") + outcome.view_nav.gesture + "）：这一次拖拽结束"
                          "（松开 " + button + "）—— " +
                          (was ? "相机的数停在松开那一刻" : "**没有**按下过这一个键：这一次松开不是一次拖拽的收尾"
                                                  "（判据只在 press/drag 上，这一条只是如实说）");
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
                outcome.message = "视图导航（" + phase + ":" + button + "）被拒绝：**没有按下过**——"
                                  "一次拖拽要从 press 开始（没有锚点就没有位移；不猜上一次在哪）";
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
        outcome.message = "骨像素（pixel-of:" + std::to_string(bone) + "）：还没有会话"
                          "（先 File → 新建工程 / 导入 PMX · VMD / 打开工程）—— 没有求值结果就没有"
                          "骨骼世界位置";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const GizmoSession::BonePixelProjection projection = gizmo_.project_bone_pixel(bone);
    outcome.bone_pixel = projection;
    if (!projection.ok) {
        outcome.status = "refused";
        outcome.message = "骨像素（pixel-of:" + std::to_string(bone) + "）被拒绝：" + projection.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "骨像素：骨 #" + std::to_string(projection.bone) + " " + quote(projection.bone_name) +
                      " 第 " + std::to_string(projection.frame) + " 帧的世界位置 (" +
                      vec3_text(projection.world) + ") 投影到像素 (" + number_text(projection.pixel.x) +
                      ", " + number_text(projection.pixel.y) + ")，视口 " +
                      std::to_string(projection.width) + "x" + std::to_string(projection.height) +
                      "（相机 " + projection.camera_source + "，matrix_sha256=" +
                      projection.camera_matrix_sha256 + "；投影的唯一实现在 gui/gizmo.h 的 "
                      "project_world_to_pixel —— 与拾取的反解 gui/selection.h 是**两支独立实现**）";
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
        outcome.message = "视图 " + quote(which) + " 不认识（只认 viewport / timeline / panels）";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    *flag = !*flag;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "视图 " + quote(which) + " -> " + (*flag ? "显示" : "隐藏");
    return finish(std::move(outcome));
}

//
// 不许手抄第二份：这里的用法文本与 --help 必须逐字相同（usage_text() 是唯一来源）。
AppOutcome AppSession::help_usage(const std::string &action) {
    AppOutcome outcome = begin("help_usage", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.help_kind = "usage";
    outcome.help_payload = usage_text();
    outcome.message = "Help → 用法：用法文本 = usage_text()（与 mmdm_gui --help 打印的是**同一份**；" +
                      std::to_string(outcome.help_payload.size()) +
                      " 字节）—— 完整文本进「帮助」面板与状态栏那一行（无头下不亮面板，只记日志）。";
    return finish(std::move(outcome));
}

//
std::string AppSession::physics_state_text() {
    const AppState now = state();
    const AppPhysics physical = physics();
    return "物理预览：" +
           (now.has_session
                ? ("profile='" + now.profile + "'（来源 " + now.profile_origin + "）physics=" +
                   std::string(now.physics ? "on" : "off") + " substeps=" + std::to_string(now.substeps) +
                   "；第 " + std::to_string(physical.frame) + " 帧真的推进了 substep=" +
                   (physical.advanced ? "1" : "0"))
                : std::string("还没有会话；默认的那一份是 '" + std::string(kAppSessionProfileDefault) + "'"));
}

std::string AppSession::about_text() {
    std::string text;
    text += "关于 MikuMikuDream（默认窗口里的会话外壳）\n";
    text += "  版本：" + std::string(MMDM_VERSION) + "（与 mmdm_gui --version 说的同一份）\n";
    text += std::string("  Qt：build ") + QT_VERSION_STR + " / runtime " + qVersion() +
            "（动态链接：终端用户能替换 Qt 库）\n";
    text += "  平台：" + QGuiApplication::platformName().toStdString() + "\n";
    text += "  " + physics_state_text() +
            "（View → 物理预览 可以就地切换；预览与导出用的是同一个 profile）\n";
    text += "  许可：本项目 MIT（licenses/LICENSE）；第三方声明与全部许可正文 licenses/THIRD_PARTY_NOTICES\n";
    text += "        Qt 6 是 LGPLv3 的库（LGPLv3 叠在 GPLv3 上，两份正文都要能拿到）："
            "licenses/Qt-LGPL-3.0.txt + licenses/Qt-GPL-3.0.txt\n";
    text += "  源码获取路径：licenses/Qt-SOURCE-OFFER.txt（LGPLv3 要求的「可替换库 + 取回对应源码」的途径；"
            "官方发布页与 code.qt.io 的 git tag 都记在它里面）\n";
    text += "  会话状态见状态栏那一行。\n";
    return text;
}

AppOutcome AppSession::help_about(const std::string &action) {
    AppOutcome outcome = begin("help_about", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.help_kind = "about";
    outcome.help_payload = about_text();
    outcome.message = "Help → 关于：版本 / Qt（build+runtime）/ 平台 / 许可与源码获取路径 + " +
                      physics_state_text() +
                      " —— 完整文本进「帮助」面板与状态栏那一行（无头下不亮面板，只记日志；" +
                      std::to_string(outcome.help_payload.size()) + " 字节）。";
    return finish(std::move(outcome));
}

AppOutcome AppSession::quit(const std::string &action) {
    AppOutcome outcome = begin("quit", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "退出：窗口关闭（命令日志里这一行就是「退出也接上了」的字据；"
                      "真正的 QApplication::quit 由窗口那一侧做）";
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
    outcome->edit_product_sha256 = result.edit.product_sha256;
    outcome->edit_product_bytes = result.edit.product_bytes;
    outcome->edit_has_translation = result.edit_has_translation;
    outcome->edit_has_rotation = result.edit_has_rotation;
    outcome->edit_pose_before_sha256 = result.pose_before_sha256;
    outcome->edit_pose_after_sha256 = result.pose_after_sha256;
    outcome->edit_upload_changed = result.upload_changed;
}

AppPose AppSession::read_pose() {
    AppPose pose;
    if (session_ == nullptr || !gizmo_.has_session()) {
        pose.problem = "还没有会话：File → 新建工程 / 导入 PMX · VMD";
        return pose;
    }
    const int bone = gizmo_.selected_bone();
    if (bone < 0) {
        pose.problem = "未选中骨（在视口里点一根骨，或在大纲里点一行；大纲第 0 行是**模型**）";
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
    for (const PoseComponent &component : pose_components()) {
        const std::string name = component.name;
        double value = 0.0;
        if (name == "px") value = tx;
        else if (name == "py") value = ty;
        else if (name == "pz") value = tz;
        else if (name == "rx") value = rx;
        else if (name == "ry") value = ry;
        else if (name == "rz") value = rz;
        else if (name == "rw") value = rw;
        out.push_back({name, value});
    }
    return out;
}

int AppSession::selected_bone_index() const {
    return gizmo_.has_session() ? gizmo_.selected_bone() : -1;
}

std::string AppSession::selected_bone_name() const {
    return gizmo_.has_session() ? gizmo_.selected_bone_name() : std::string();
}

AppOutcome AppSession::trigger_action(const AppAction &action) {
    const std::string name = action.name;
    if (action.ticket != 0) {
        // 还没实现的动作不许是死项：返回 ok=false 并点名说清是哪一项。
        AppOutcome outcome = begin(action.command, name);
        outcome.status = "not-implemented";
        outcome.message = not_implemented_text(action);
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::string command = action.command;
    if (command == "new_project") return new_project(name);
    if (command == "open_model") return import_file(name);                 // 导入 PMX · VMD（一个对话框）
    if (command == "open_project") return open_project(std::string(), name);   // 打开工程（对话框）
    if (command == "save_project") return save_project(std::string(), name);   // 保存工程（对话框）
    if (command == "export_baked_vmd") return export_baked_vmd(std::string(), name);
    if (command == "undo") return undo(name);
    if (command == "redo") return redo(name);
    if (command == "keypose") return keypose(std::string(), -1, name);
    if (command == "quit") return quit(name);
    if (command == "help_usage") return help_usage(name);
    if (command == "help_about") return help_about(name);
    if (command == "toggle_viewport") return toggle_view("viewport", name);
    if (command == "toggle_timeline") return toggle_view("timeline", name);
    if (command == "toggle_panels") return toggle_view("panels", name);
    if (command == "toggle_physics") return toggle_physics(name);
    if (command == "align_camera") return align_camera(name);
    AppOutcome outcome = begin(command.c_str(), name);
    outcome.status = "refused";
    outcome.message = "动作 " + quote(name) + " 接到的命令 " + quote(command) +
                      " 在命令面里没有实现 —— 动作清单与命令面漂了（这是缺陷，不是「没做」）";
    last_error_ = outcome.message;
    return finish(std::move(outcome));
}

}  // namespace gui
}  // namespace mmdm
