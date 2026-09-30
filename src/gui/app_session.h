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
#pragma once

#include "gui/timeline.h"          // TimelineSession（装载 / 逐帧求值 / 撤销栈）+ UndoOutcome
#include "gui/viewport_scene.h"    // ViewportScene（"要上传的那批字节"）+ build_viewport_scene_from_session

#include <cstddef>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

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
// frame:<n>                —— 擦洗到第 n 帧
// undo / redo              —— 一步撤销 / 一步重做（一次手势 = 一步）
// select:<骨下标>          —— 选中一根骨（大纲/视口双向同步是票 03 的活；这里先有那个状态）
enum class WindowOpKind {
    Trigger, OpenModel, OpenMotion, OpenProject, SaveProject, SetFrame, Undo, Redo, SelectBone
};

struct WindowOp {
    WindowOpKind kind = WindowOpKind::Trigger;
    std::string text;        // 原样（报告里点名用）
    std::string name;        // Trigger：动作稳定名
    std::string path;        // OpenModel / OpenMotion / OpenProject / SaveProject：路径（空 = 走对话框）
    int frame = 0;           // SetFrame
    int bone = -1;           // SelectBone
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
    AppOutcome set_frame(int frame, const std::string& action = std::string());
    AppOutcome undo(const std::string& action = std::string());
    AppOutcome redo(const std::string& action = std::string());
    AppOutcome select_bone(int index, const std::string& action = std::string());
    AppOutcome toggle_view(const std::string& which, const std::string& action = std::string());
    AppOutcome help_usage(const std::string& action = std::string());
    AppOutcome help_about(const std::string& action = std::string());
    AppOutcome quit(const std::string& action = std::string());

    // ---- 只读面（控件与探针读**同一份**）----
    AppState state() const;
    // 会话状态的那**一行**（机器可读；状态栏与探针都用它 —— 一处拼写，不许两处）。
    // 形式：has_session=1 has_model=1 has_motion=1 frame=0 start=0 end=515 load_end=518
    //       undo_depth=2 undo_cursor=2 selected_bone=-1 bones=206 commands=7 model='初音ミク'
    std::string state_text() const;
    const std::vector<std::string>& command_log() const { return log_; }
    AppViewFlags views() const { return views_; }
    bool has_session() const { return session_ != nullptr; }
    // 会话本体（时间轴控件挂的、要上传的那批字节的主人是它）。没有会话 ⇒ nullptr。
    TimelineSession* timeline_session() { return session_.get(); }
    const std::string& last_error() const { return last_error_; }
    FileDialogAnswers& dialogs() { return dialogs_; }
    // 这个会话是从哪个工程文件开的（"" = 不是）。与 state().project_path 同一份数据。
    const std::string& project_path() const { return project_path_; }

private:
    AppOutcome begin(const char* command, const std::string& action) const;
    AppOutcome finish(AppOutcome outcome);
    AppOutcome undo_or_redo(bool undo_direction, const std::string& action);
    bool load(const std::string& model_path, const std::string& motion_path, std::string* error);
    // ★ 票 02 ★ 装载 / 存的动作本身（与上面两条命令分开：命令负责"路径从哪来"，这两个负责"做事"）。
    //   * load_project：走 TimelineSession::open() 的 project_load_path 那一支（**同一份**实现）；
    //     装进一个**新对象**，成功了才换上来（失败 ⇒ 旧会话原样留着、盘上什么都没建）；
    //   * do_open_model / do_open_motion：把已经拿到的路径交给既有的装载路径（open_model / open_motion
    //     命令的**唯一**实现 —— 导入那一项的扩展名分支也调它们，两条路共用）。
    bool load_project(const std::string& path, std::string* error);
    AppOutcome do_open_model(const std::string& resolved, const std::string& action,
                             std::vector<std::string> notes);
    AppOutcome do_open_motion(const std::string& resolved, const std::string& action,
                              std::vector<std::string> notes);
    // 文件对话框的结论 -> 命令结论（点名文本去掉 [FAIL] 前缀：日志行自己带，不然一条日志里两个 [FAIL]）。
    AppOutcome dialog_outcome(const char* command, const std::string& action,
                              const struct FileDialogResult& answer);
    // 保存工程对话框的默认文件名（从会话来的一个**人读**建议，不是真值）。
    std::string suggested_project_name() const;
    // 编辑（撤销/重做）让帧缓存与世界都作废了 ⇒ **同一帧重跑求值**（否则上传的是编辑前的字节）。
    // 目标帧不在活范围里时停在起始帧，并把这件事写进结论的消息（**点名**，不静默）。
    void reevaluate_after_edit(AppOutcome* outcome);
    void fill_upload(AppOutcome* outcome);

    std::unique_ptr<TimelineSession> session_;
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
    int selected_bone_ = -1;
    std::string selected_bone_name_;
    AppViewFlags views_;
    std::string last_error_;
    FileDialogAnswers dialogs_;
    std::vector<std::string> log_;    // **只追加**的命令日志（探针数行数用的就是它）
};

}  // namespace gui
}  // namespace mmdm
