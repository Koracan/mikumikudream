// 票 02（.scratch/gui-wiring）：文件对话框的**薄壳** —— "路径从哪来"的那一层。
//
// 为什么单独一个文件、而且必须这么薄（四条纪律；票 02 的验收就钉在这几条上）：
//
//   ① **两条路交出同一个结果**：交互路（真窗口）= 真 QFileDialog；注入路（无头判据）=
//      $MMDM_FILE_DIALOG_ANSWERS 那个队列（票 01 立的规矩）。两条路都从 ask_file() 的**一个**返回值
//      出去，然后交给**同一条命令** —— 于是"人点出来的路径"与"注入进来的路径"不可能走两套逻辑。
//   ② **注入的入口只有一处**：FileDialogAnswers（票 01；唯一读那个环境变量的人）由调用方持有并传进来。
//      本文件、以及别的任何地方都**不许**再 getenv("MMDM_FILE_DIALOG_ANSWERS")。
//   ③ **offscreen 下绝不弹模态框**：无头平台插件里没有人可点 QFileDialog::exec —— 弹了就是挂住
//      （--window-probe / --smoke-test / --python / 便携包验收全会永远等下去）。无头 + 没注入 ⇒
//      **点名拒绝**，并说清两条驱动办法（注入答案 / 真窗口）。
//   ④ **交出去之前做存在性检查**（票 02 的反证 A 钉的就是它）：
//        打开：文件必须真的在、且是普通文件（不存在 / 是目录 ⇒ 点名拒绝，**不**交给命令）；
//        保存：目标**目录**必须真的在、目标不是目录（不存在 ⇒ 点名拒绝）。
//      为什么这一层做、而不是让下面的读盘 / 写盘报错：这两种坏法都要在"什么都没发生"之前说清楚
//      （保存失败**不许**留下半个文件；打开失败**不许**动会话）。被判据看着的那句话是
//      「**文件对话框**（谁在问）：<文件>：<原因> —— <怎么办>」这一层名字。反证 A 把这层检查摘掉 ⇒
//      tests/test_60_file_actions.py 里 assert_named_refusal()（**两条反证共用**的那一个判据函数）
//      在「对话框包装器点了名」这一条上红（它下面那几条 —— rc 非零 / 不留半成品 —— 由命令自己兜底，
//      这是如实登记：那一层兜底不是这一层的功劳）。
//
// 不做的事：不替你建目录、不重试、不记"最近用过的目录"、**不弹模态消息框**
// （失败面 = 状态栏 + stderr 一行 + 结论里的点名文本；见 ADR-0017 决定 4 与 gui/shell.cpp 的 apply_outcome()）。
#pragma once

#include "gui/app_session.h"   // FileDialogAnswers（注入队列的**唯一**入口）

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 一次"要一个文件路径"的问法。kind 决定过滤器、标题与保存对话框的默认名（唯一实现在 .cpp）。
enum class FileDialogKind {
    ImportPmxVmd,   // ★ 票 02 的「导入 PMX · VMD」：**一个**对话框，过滤器同时收 *.pmx 与 *.vmd ★
    OpenModel,      // 只要 PMX（探针的 open-model: 留空走这条；票 01 立的）
    OpenMotion,     // 只要 VMD（探针的 open-motion: 留空走这条）
    OpenProject,    // 只要工程文件（打开工程）
    SaveProject,    // 保存工程（给默认文件名）
    // ★ 票 05 ★ 导出烘焙 VMD：**保存**类对话框（只收 *.vmd，给默认文件名 <模型主干>_baked.vmd）。
    // 它走的是与 SaveProject **同一套**目标检查（目标目录必须在、目标不能是目录）—— 产物的路径
    // 就是"人要写进哪个文件"，与保存工程同一个形状。
    ExportBakedVmd,
};

struct FileDialogRequest {
    FileDialogKind kind = FileDialogKind::OpenModel;
    std::string what;       // 点名文本里的"谁在问"（"导入 PMX / VMD"）
    std::string caption;    // 真对话框的标题
    std::string filter;     // QFileDialog 的过滤器（"名称 (*.ext);;..."；两路都记它）
    std::string suggested;  // 保存对话框的默认文件名（其它 kind 忽略）
};

// kind -> 问法（**唯一一份**：过滤器文本 / 标题 / 默认名都从这来，报告里印的也是它）。
FileDialogRequest file_dialog_request(FileDialogKind kind);
// kind 的稳定名（报告里那一格："import-pmx-vmd" / "open-model" / …）。
const char* file_dialog_kind_name(FileDialogKind kind);

// 一次问出来的结果（**两条路共用**这一个形状）。
struct FileDialogResult {
    bool answered = false;      // 拿到一个**通过检查**的路径
    std::string path;           // answered 时有效；**原样**（不绝对化 —— 日志里要仓库相对路径）
    bool from_queue = false;    // 路径来自注入队列（真对话框那条路是 false）
    std::string source;         // "queue" / "dialog" / "queue-exhausted" / "offscreen" / "cancel" / "<...>-rejected"
    std::string error;          // answered=false 时的点名（文件名 + 原因 + 怎么办）
    std::string report;         // 一行 [DIALOG] 报告（两条路都打它；探针原样打印）
    std::vector<std::string> notes;   // 额外要打印的行（注入那条 [INFO]；**不进**命令日志）
};

// **唯一的入口**：两条路（真 QFileDialog / 注入队列）在这里分岔，然后交出同一个 FileDialogResult。
// answers 由调用方持有（AppSession 的那个）；本函数**不**读任何环境变量。
// answers==nullptr 或没注入 ⇒ 走去两种：非 offscreen 弹真对话框；offscreen 点名拒绝。
FileDialogResult ask_file(const FileDialogRequest& request, FileDialogAnswers* answers);

// 存在性检查（见文件头 ④）。true ⇒ 可以把 path 交给命令；false ⇒ error 是点名文本。
// 单独开一个函数是为了让反证 A（把这层检查摘掉）只动一行调用点。
bool file_dialog_answer_is_usable(const FileDialogRequest& request, const std::string& path,
                                  std::string* error);

}  // namespace gui
}  // namespace mmdm
