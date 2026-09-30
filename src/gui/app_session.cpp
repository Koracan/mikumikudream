// 票 01：窗口持有的那个会话的实现（设计、四条纪律与两条反证写在 gui/app_session.h 的文件头）。
//
// 一条实现纪律：本文件**没有**任何写编辑数据的路径（没有 scene_for_write_back()、没有 apply_edit_request()）。
// 它只做装载 / 擦洗 / 撤销 —— 撤销走的是会话自己的 undo()（= 缝的第二个入口 motion_restore_record）。
#include "gui/app_session.h"

#include <QtCore/qglobal.h>       // QT_VERSION_STR（"关于"那一行：编译期版本）
#include <QtGui/QGuiApplication>  // qVersion() / platformName()

#include <cstdlib>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

// 本票的会话选项（**显式**写在这里，不藏在别处的默认值里）：
//   * profile = "none"：交互会话求的是"姿态 + IK"（空步进器）。物理步进会让画面与用户摆的姿势互相
//     打架，而"窗口里要不要真的推进物理"是**另一件事**，本票不做那个决定（与 --gizmo-window 的会话
//     默认同一个选择：那条真窗口路也用 none）。这一条登记在票面 Comments 的披露里。
//   * substeps / camera_aspect：与票 14/15 的默认同一个数（substeps 2；aspect 1.6 = 1280/800）。
constexpr const char *kAppSessionProfile = "none";
constexpr int kAppSessionSubsteps = 2;
constexpr int kAppSessionViewportWidth = 1280;
constexpr int kAppSessionViewportHeight = 800;
constexpr float kAppSessionAspect =
    static_cast<float>(kAppSessionViewportWidth) / static_cast<float>(kAppSessionViewportHeight);

std::string yes_no(bool value) { return value ? "1" : "0"; }

std::string quote(const std::string &text) { return std::string("'") + text + "'"; }

// 会话状态的那**一行**（机器可读）。**一处拼写**：状态栏、命令日志、探针的 [STEP]/[STATE] 都用它。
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
    return text;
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

}  // namespace

// ============================ 动作清单（唯一一份）============================

const std::vector<AppAction> &app_actions() {
    // 顺序 = 菜单里的顺序。**显示文本里没有「（票 N）」**（那是占位时代的化石；票号只在
    // "这一票还没做"的**拒绝文本**里出现，因为那时它是有用的信息）。
    static const std::vector<AppAction> actions = {
        {"mmdm_action_new_project", "mmdm_menu_file", "新建工程", "new_project", 0, false,
         "File：新建工程（把会话、撤销栈、选择都清回空）"},
        {"mmdm_action_import_pmx_vmd", "mmdm_menu_file", "导入 PMX · VMD", "open_model", 2, false,
         "File：导入 PMX / VMD（真对话框与错误面 = 票 02）"},
        {"mmdm_action_open_project", "mmdm_menu_file", "打开工程", "open_project", 2, false,
         "File：打开工程文件（= 票 02）"},
        {"mmdm_action_save_project", "mmdm_menu_file", "保存工程", "save_project", 2, false,
         "File：保存工程文件（= 票 02）"},
        {"mmdm_action_export_baked_vmd", "mmdm_menu_file", "导出烘焙 VMD", "export_baked_vmd", 5, false,
         "File：导出烘焙 VMD（走算子，与 CLI 逐字节对账 = 票 05）"},
        {"mmdm_action_quit", "mmdm_menu_file", "退出", "quit", 0, true, "File：退出（QApplication::quit）"},
        {"mmdm_action_undo", "mmdm_menu_edit", "撤销", "undo", 0, false, "Edit：撤销（一次手势 = 一步）"},
        {"mmdm_action_redo", "mmdm_menu_edit", "重做", "redo", 0, false, "Edit：重做"},
        {"mmdm_action_keypose", "mmdm_menu_edit", "打关键帧", "keypose", 3, false,
         "Edit：打关键帧（位姿就地编辑 + 写回缝 = 票 03）"},
        {"mmdm_action_view_viewport", "mmdm_menu_view", "视口", "toggle_viewport", 0, false,
         "View：视口的显隐"},
        {"mmdm_action_view_timeline", "mmdm_menu_view", "时间轴", "toggle_timeline", 0, false,
         "View：时间轴的显隐"},
        {"mmdm_action_view_panels", "mmdm_menu_view", "面板", "toggle_panels", 0, false,
         "View：面板（大纲 + 属性两个 dock）的显隐"},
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

std::string not_implemented_text(const AppAction &action) {
    std::string number = std::to_string(action.ticket);
    if (number.size() < 2) number = "0" + number;
    return std::string(action.label) + "：这一票还没做（票 " + number + "）—— " + action.what;
}

// ============================ 文件对话框的答案队列 ============================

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
        if (error != nullptr) {
            *error = "[FAIL] " + what +
                     "：要一个真文件对话框，可是这一票**没有**接它（票 02 的菜单路径会接）。"
                     "无头下 QFileDialog 会永远等下去，所以这里**点名拒绝**，不假装「用户取消了」。"
                     "要驱动这条路：设 $MMDM_FILE_DIALOG_ANSWERS=<path>[;<path>...] 注入答案。";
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

// ============================ 脚本 op 的解析（唯一一份）============================

std::string window_op_grammar() {
    return "trigger:<动作稳定名> | open-model:<path> | open-motion:<path> | frame:<n> | undo | redo | "
           "select:<骨下标>";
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
        if (find_app_action(tail) == nullptr) {
            std::string names;
            for (const AppAction &action : app_actions()) {
                if (!names.empty()) names += ", ";
                names += action.name;
            }
            return fail("动作稳定名 " + quote(tail) + " 不在动作清单（app_actions()）里；清单：" + names);
        }
        op->kind = WindowOpKind::Trigger;
        op->name = tail;
        return true;
    }
    if (head == "open-model" || head == "open-motion") {
        if (colon == std::string::npos) {
            return fail(head + " 后面要有一个 ':'（**路径可以留空** = 走文件对话框注入）");
        }
        op->kind = head == "open-model" ? WindowOpKind::OpenModel : WindowOpKind::OpenMotion;
        op->path = tail;   // 空 = 走对话框（$MMDM_FILE_DIALOG_ANSWERS）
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
    if (colon == std::string::npos && head == "undo") {
        op->kind = WindowOpKind::Undo;
        return true;
    }
    if (colon == std::string::npos && head == "redo") {
        op->kind = WindowOpKind::Redo;
        return true;
    }
    return fail("只认这些前缀");
}

// ============================ 会话 ============================

AppSession::AppSession() = default;
AppSession::~AppSession() = default;

AppOutcome AppSession::begin(const char *command, const std::string &action) const {
    AppOutcome outcome;
    outcome.command = command;
    outcome.action = action.empty() ? std::string(command) : action;
    return outcome;
}

AppState AppSession::state() const {
    AppState state;
    state.commands = log_.size();
    state.selected_bone = selected_bone_;
    state.selected_bone_name = selected_bone_name_;
    if (session_ == nullptr) return state;

    const TimelineRun &meta = session_->meta();
    const Scene &scene = session_->scene();
    state.has_session = true;
    state.has_model = !scene.models.empty();
    state.has_motion = !meta.motion_path.empty();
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
    return state;
}

std::string AppSession::state_text() const { return describe_state(state()); }

AppOutcome AppSession::finish(AppOutcome outcome) {
    // 日志那一行与结论里的状态读的是**同一份** state()：先拼一遍（这一行还没进日志），推完之后
    // 再拼一遍（commands 把这一行算进去）并把日志里那一格改写掉 —— 两处不许漂。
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
    fill_upload(&outcome);
    return outcome;
}

void AppSession::fill_upload(AppOutcome *outcome) {
    if (session_ == nullptr) return;
    const Scene &scene = session_->scene();
    if (scene.models.empty()) return;   // 没有几何可装配（"没有模型"不是装配失败，是没有东西要画）
    outcome->upload_attempted = true;
    SessionSceneRequest request;
    request.frame = session_->display_frame();
    request.width = kAppSessionViewportWidth;
    request.height = kAppSessionViewportHeight;
    ViewportScene assembled = build_viewport_scene_from_session(request, *session_);
    if (!assembled.ok) {
        outcome->upload_error = assembled.error;   // 点名（例如会话还没求值到那一帧）
        return;
    }
    outcome->upload_ok = true;
    outcome->upload_fingerprint = assembled.fingerprint;
    outcome->upload_frame = assembled.frame;
    if (!assembled.instances.empty()) {
        outcome->upload_vertices = assembled.instances[0].vertex_count;
        outcome->upload_indices = assembled.instances[0].indices.size();
    }
    outcome->upload_scene = std::move(assembled);
}

bool AppSession::load(const std::string &model_path, const std::string &motion_path, std::string *error) {
    TimelineRequest request;
    request.model_path = model_path;
    request.motion_path = motion_path;
    request.start_frame = 0;
    request.end_frame = -1;
    request.frame_cache = true;
    request.profile = kAppSessionProfile;
    request.substeps = kAppSessionSubsteps;
    request.camera_aspect = kAppSessionAspect;

    // ★ 装进一个**新对象**，成功了才换上来 ★ —— 装载失败（文件不在 / 读不动）时旧会话**原样留着**：
    // 半个产物（模型读进来了、动作没读进来）不许留在窗口里。
    auto fresh = std::make_unique<TimelineSession>();
    if (!fresh->open(request, error)) return false;
    // 装载完就求值到起始帧：视口要的那批字节必须属于会话**当前**那一帧（票 18 的守卫）。
    fresh->go_to(static_cast<FrameIndex>(fresh->meta().start_frame));
    if (!fresh->last_error().empty()) {
        if (error != nullptr) *error = fresh->last_error();
        return false;
    }
    session_ = std::move(fresh);
    model_path_ = model_path;
    motion_path_ = motion_path;
    selected_bone_ = -1;
    selected_bone_name_.clear();
    return true;
}

AppOutcome AppSession::new_project(const std::string &action) {
    AppOutcome outcome = begin("new_project", action);
    const bool had = session_ != nullptr;
    session_.reset();
    model_path_.clear();
    motion_path_.clear();
    selected_bone_ = -1;
    selected_bone_name_.clear();
    last_error_.clear();
    outcome.ok = true;
    outcome.status = "ok";
    // 命令日志**不清空**：它是探针数"这一项接上了没有"的仪器（不是会话状态的一部分）。
    outcome.message = had ? "新建工程：会话回到空（模型 / 动作 / 撤销栈 / 选择都清掉）"
                          : "新建工程：本来就是空会话（这一步仍然是一条命令，照样记一行）";
    return finish(std::move(outcome));
}

AppOutcome AppSession::open_model(const std::string &path, const std::string &action) {
    AppOutcome outcome = begin("open_model", action);
    std::string resolved = path;
    if (resolved.empty()) {
        // 路径留空 = 走**文件对话框**（唯一入口；注入时从 $MMDM_FILE_DIALOG_ANSWERS 取下一个答案）。
        std::string note;
        std::string error;
        if (!dialogs_.next("导入 PMX / VMD：打开模型", &resolved, &note, &error)) {
            outcome.status = "refused";
            outcome.message = error;
            last_error_ = error;
            return finish(std::move(outcome));
        }
        outcome.notes.push_back(note);
    }
    std::string error;
    if (!load(resolved, motion_path_, &error)) {
        outcome.status = "refused";
        outcome.message = "打开模型 " + quote(resolved) + " 失败：" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "打开模型 " + quote(resolved) + "：模型名 " + quote(now.model_name) + "，" +
                      std::to_string(now.bones) + " 根骨" +
                      (now.has_motion ? ("；已打开的动作 " + quote(now.motion_path) + " 照旧带着")
                                      : "；还没有动作");
    return finish(std::move(outcome));
}

AppOutcome AppSession::open_motion(const std::string &path, const std::string &action) {
    AppOutcome outcome = begin("open_motion", action);
    if (session_ == nullptr || model_path_.empty()) {
        outcome.status = "refused";
        outcome.message = "打开动作：还没有模型 —— 动作是挂在模型上的，先导入一个 PMX";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::string resolved = path;
    if (resolved.empty()) {
        std::string note;
        std::string error;
        if (!dialogs_.next("导入 PMX / VMD：打开动作", &resolved, &note, &error)) {
            outcome.status = "refused";
            outcome.message = error;
            last_error_ = error;
            return finish(std::move(outcome));
        }
        outcome.notes.push_back(note);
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
        // 越界的擦洗**不许**静默夹取：go_to 在越界时先返回、一个字段都不写（帧号留在原地）。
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
        // **点名**：编辑让活范围变小到装不下原来那一帧 —— 不许静默夹取，也不许留着旧的一帧。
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
        // 空栈 / 算子拒绝：游标**不动**（那一步没做成），点名。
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
    // 编辑之后帧缓存与世界都作废了 ⇒ **同一帧重跑求值**（否则上传的是编辑前的字节）。
    reevaluate_after_edit(&outcome);
    return finish(std::move(outcome));
}

AppOutcome AppSession::undo(const std::string &action) { return undo_or_redo(true, action); }
AppOutcome AppSession::redo(const std::string &action) { return undo_or_redo(false, action); }

AppOutcome AppSession::select_bone(int index, const std::string &action) {
    AppOutcome outcome = begin("select_bone", action);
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
    selected_bone_ = index;
    selected_bone_name_ = skeleton.bones[static_cast<std::size_t>(index)].name;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "选中骨 #" + std::to_string(index) + " " + quote(selected_bone_name_) +
                      "（视口/大纲的双向同步是票 03 的活；这里先有那个状态）";
    return finish(std::move(outcome));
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

AppOutcome AppSession::help_usage(const std::string &action) {
    AppOutcome outcome = begin("help_usage", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "用法：File → 新建工程 / 导入 PMX · VMD / 打开工程 / 保存工程 / 导出烘焙 VMD / 退出；"
        "Edit → 撤销 / 重做 / 打关键帧；View → 视口 / 时间轴 / 面板；Help → 用法 / 关于。"
        "无头验收：mmdm_gui --window-probe --window-op trigger:<动作稳定名>（见 docs/build/qt-gui.md）。";
    return finish(std::move(outcome));
}

AppOutcome AppSession::help_about(const std::string &action) {
    AppOutcome outcome = begin("help_about", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = std::string("关于 MikuMikuDream：这是默认窗口（双击启动的那一个）里的会话外壳；"
                                  "Qt build " QT_VERSION_STR " / runtime ") +
                      qVersion() + "；平台 " + QGuiApplication::platformName().toStdString() +
                      "。会话状态见状态栏那一行（state_text() 的唯一拼写）。";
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

AppOutcome AppSession::trigger_action(const AppAction &action) {
    const std::string name = action.name;
    if (action.ticket != 0) {
        // 本票**没有**实现的菜单项：不许是死项 —— 返回 ok=false + 点名"这一票还没做（票 0X）"。
        AppOutcome outcome = begin(action.command, name);
        outcome.status = "not-implemented";
        outcome.message = not_implemented_text(action);
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::string command = action.command;
    if (command == "new_project") return new_project(name);
    if (command == "undo") return undo(name);
    if (command == "redo") return redo(name);
    if (command == "quit") return quit(name);
    if (command == "help_usage") return help_usage(name);
    if (command == "help_about") return help_about(name);
    if (command == "toggle_viewport") return toggle_view("viewport", name);
    if (command == "toggle_timeline") return toggle_view("timeline", name);
    if (command == "toggle_panels") return toggle_view("panels", name);
    AppOutcome outcome = begin(command.c_str(), name);
    outcome.status = "refused";
    outcome.message = "动作 " + quote(name) + " 接到的命令 " + quote(command) +
                      " 在命令面里没有实现 —— 动作清单与命令面漂了（这是缺陷，不是「没做」）";
    last_error_ = outcome.message;
    return finish(std::move(outcome));
}

}  // namespace gui
}  // namespace mmdm
