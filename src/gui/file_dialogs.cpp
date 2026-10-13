#include "gui/file_dialogs.h"

#include <QtCore/QDir>
#include <QtCore/QFileInfo>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QFileDialog>

namespace mmdm {
namespace gui {
namespace {

std::string quote(const std::string &text) { return std::string("'") + text + "'"; }

bool platform_cannot_show_dialogs() {
    return QGuiApplication::platformName() == QLatin1String("offscreen");
}

std::string report_line(const FileDialogRequest &request, const std::string &source,
                        const std::string &path) {
    return std::string("[DIALOG] kind=") + file_dialog_kind_name(request.kind) + " what=" +
           quote(request.what) + " filter=" + quote(request.filter) + " source=" + source + " path=" +
           (path.empty() ? std::string("-") : quote(path));
}

//   那一列答案的两句话：逐条列出来（"这一问收哪几个答复"），以及"这条答复在不在里面"。两处读的是
//   同一列，所以"合法答案"只有一处 —— 不存在能与它漂开的第二张名单。
std::string declared_options_text(const std::vector<std::string> &options) {
    std::string out;
    for (const std::string &option : options) {
        if (!out.empty()) out += ", ";
        out += option;
    }
    return out;
}

bool is_one_of(const std::vector<std::string> &options, const std::string &answer) {
    for (const std::string &option : options) {
        if (option == answer) return true;
    }
    return false;
}

//   那个闭集本身：枚举里的每一类各一次。列它的人与按名字找它的人读的都是这一份 —— 闭集加一类
//   只改这一行（这一类叫什么仍只有 file_dialog_kind_name 那一处知道）。
const FileDialogKind *all_file_dialog_kinds(std::size_t *count) {
    static const FileDialogKind kAll[] = {FileDialogKind::ImportPmxVmd, FileDialogKind::OpenModel,
                                          FileDialogKind::OpenMotion,    FileDialogKind::OpenProject,
                                          FileDialogKind::SaveProject,   FileDialogKind::ExportBakedVmd};
    if (count != nullptr) *count = sizeof(kAll) / sizeof(kAll[0]);
    return kAll;
}

}  // namespace

FileDialogRequest file_dialog_request(FileDialogKind kind) {
    FileDialogRequest request;
    request.kind = kind;
    switch (kind) {
        case FileDialogKind::ImportPmxVmd:
            request.what = "Import PMX / VMD";
            request.caption = "导入 PMX · VMD（PMX 模型或 VMD 动作）";
            request.filter =
                "模型 / 动作 (*.pmx *.vmd);;PMX 模型 (*.pmx);;VMD 动作 (*.vmd);;全部文件 (*)";
            break;
        case FileDialogKind::OpenModel:
            request.what = "Import PMX / VMD: open a model";
            request.caption = "打开 PMX 模型";
            request.filter = "PMX 模型 (*.pmx);;全部文件 (*)";
            break;
        case FileDialogKind::OpenMotion:
            request.what = "Import PMX / VMD: open a motion";
            request.caption = "打开 VMD 动作";
            request.filter = "VMD 动作 (*.vmd);;全部文件 (*)";
            break;
        case FileDialogKind::OpenProject:
            request.what = "Open Project";
            request.caption = "打开工程文件";
            request.filter = "工程文件 (*.project.json *.json);;全部文件 (*)";
            break;
        case FileDialogKind::SaveProject:
            request.what = "Save Project";
            request.caption = "保存工程文件";
            request.filter = "工程文件 (*.project.json *.json);;全部文件 (*)";
            request.suggested = "未命名.project.json";
            break;
        case FileDialogKind::ExportBakedVmd:   // 保存类：默认文件名由调用方按模型名给
            request.what = "Export Baked VMD";
            request.caption = "导出烘焙 VMD（产物是一个 .vmd）";
            request.filter = "VMD 动作 (*.vmd);;全部文件 (*)";
            request.suggested = "未命名_baked.vmd";
            break;
    }
    return request;
}

bool is_save_kind(FileDialogKind kind) {
    return kind == FileDialogKind::SaveProject || kind == FileDialogKind::ExportBakedVmd;
}

const char *file_dialog_kind_name(FileDialogKind kind) {
    switch (kind) {
        case FileDialogKind::ImportPmxVmd: return "import-pmx-vmd";
        case FileDialogKind::OpenModel: return "open-model";
        case FileDialogKind::OpenMotion: return "open-motion";
        case FileDialogKind::OpenProject: return "open-project";
        case FileDialogKind::SaveProject: return "save-project";
        case FileDialogKind::ExportBakedVmd: return "export-baked-vmd";
    }
    return "unknown";
}

bool file_dialog_answer_is_usable(const FileDialogRequest &request, const std::string &path,
                                  std::string *error) {
    const QFileInfo info(QString::fromUtf8(path.c_str()));
    const auto fail = [&](const std::string &why) {
        if (error != nullptr) *error = "[FAIL] file dialog (" + request.what + "): " + why;
        return false;
    };
    if (is_save_kind(request.kind)) {
        const QDir parent = info.absoluteDir();
        if (!parent.exists()) {
            return fail("the DIRECTORY to write into does not exist: " + quote(parent.absolutePath().toStdString()) +
                        " (target " + quote(path) +
                        ") - create the directory first, then save; this layer does NOT create the directory for you and leaves NO half file behind.");
        }
        if (info.exists() && info.isDir()) {
            return fail("the target " + quote(path) +
                        " is already a DIRECTORY, cannot write into it - choose another file name (this layer does not guess which one you meant).");
        }
        return true;
    }
    if (!info.exists()) {
        return fail("the chosen file does not exist: " + quote(path) + " - " +
                    quote(info.absolutePath().toStdString()) +
                    " has no file with that name (typo? the file was moved?). Choose a file that exists;"
                    " a path injected through $MMDM_FILE_DIALOG_ANSWERS must really be on disk too.");
    }
    if (!info.isFile()) {
        return fail(quote(path) + " is not a regular file (is it a directory?) - choose a file (a directory may not pass itself off as a model / motion / project).");
    }
    return true;
}

bool find_file_dialog_kind(const std::string &name, FileDialogKind *kind) {
    std::size_t count = 0;
    const FileDialogKind *all = all_file_dialog_kinds(&count);
    for (std::size_t i = 0; i < count; ++i) {
        if (name == file_dialog_kind_name(all[i])) {
            if (kind != nullptr) *kind = all[i];
            return true;
        }
    }
    return false;
}

std::string declared_file_dialog_kinds() {
    std::string out;
    std::size_t count = 0;
    const FileDialogKind *all = all_file_dialog_kinds(&count);
    for (std::size_t i = 0; i < count; ++i) {
        if (!out.empty()) out += ", ";
        out += file_dialog_kind_name(all[i]);
    }
    return out;
}

ChoiceAnswer ask_a_question(const std::string &question, const std::vector<std::string> &options,
                            FileDialogAnswers *answers) {
    ChoiceAnswer result;
    const std::string who = "question (" + question + ")";
    std::string answer;
    std::string note;
    std::string error;
    if (answers == nullptr || !answers->armed()) {
        result.source = "unarmed";
        result.error = "[FAIL] " + who +
                       ": nobody can answer this question - the answer queue "
                       "$MMDM_FILE_DIALOG_ANSWERS is not armed for this run (nothing was fed to it), and "
                       "asking a person needs a real window's own dialog. To drive this path: set "
                       "$MMDM_FILE_DIALOG_ANSWERS=<answer>[;<answer>...] (the answers this question takes: " +
                       declared_options_text(options) + "); nothing was done";
        return result;
    }
    if (!answers->next_answer("answer injection", who, &answer, &note, &error)) {
        result.source = "queue-exhausted";
        result.error = error;
        return result;
    }
    result.report.push_back(note);
    if (!is_one_of(options, answer)) {
        //   拒绝而不是猜：答复不在合法答案里时**不**退回默认值，也不当成"什么都没选"。
        result.source = "not-an-option";
        result.error = "[FAIL] " + who + ": the answer " + quote(answer) +
                       " is not one of the answers this question takes (" + declared_options_text(options) +
                       "), so nothing was done (this is not the person choosing the last of them)";
        return result;
    }
    result.answered = true;
    result.option = answer;
    return result;
}

FileDialogResult ask_file(const FileDialogRequest &request, FileDialogAnswers *answers) {
    FileDialogResult result;
    std::string path;
    if (answers != nullptr && answers->armed()) {
        std::string note;
        std::string error;
        //   那一条路在报告行里的自称："file dialog injection"（这一格的取法只有一处：
        //   FileDialogAnswers::next_answer，问一句那条路从**同一条队列**取答复）。
        if (!answers->next_answer("file dialog injection", request.what, &path, &note, &error)) {
            result.source = "queue-exhausted";
            result.error = error;
            result.report = report_line(request, result.source, std::string());
            return result;
        }
        result.from_queue = true;
        result.source = "queue";
        result.notes.push_back(note);
    } else if (platform_cannot_show_dialogs()) {
        result.source = "offscreen";
        result.error = "[FAIL] file dialog (" + request.what +
                       "): a REAL file dialog is required, but this is HEADLESS (platform=" +
                       QGuiApplication::platformName().toStdString() +
                       ") - under a headless platform a modal dialog is NEVER shown (nobody can click it and QFileDialog would wait forever,"
                       " which would turn into a hang rather than a red with a verdict), and the user is NOT pretended to have cancelled. To drive this path:"
                       " 1) a headless test sets $MMDM_FILE_DIALOG_ANSWERS=<path>[;<path>...] to inject the answers"
                       " (the only entry point is FileDialogAnswers); 2) under a real window (set QT_QPA_PLATFORM=windows)"
                       " this one shows a real QFileDialog.";
        result.report = report_line(request, result.source, std::string());
        return result;
    } else {
        const QString caption = QString::fromUtf8(request.caption.c_str());
        const QString filter = QString::fromUtf8(request.filter.c_str());
        QString chosen;
        if (is_save_kind(request.kind)) {
            chosen = QFileDialog::getSaveFileName(nullptr, caption,
                                                  QString::fromUtf8(request.suggested.c_str()), filter);
        } else {
            chosen = QFileDialog::getOpenFileName(nullptr, caption, QString(), filter);
        }
        if (chosen.isEmpty()) {
            result.source = "cancel";
            result.error = "[FAIL] file dialog (" + request.what +
                           "): the real dialog produced NO path (the user cancelled) - say so by name,"
                           " never pretend it succeeded (same rule as the injected queue: no-response is not green).";
            result.report = report_line(request, result.source, std::string());
            return result;
        }
        path = chosen.toStdString();
        result.source = "dialog";
    }

    std::string why;
    if (!file_dialog_answer_is_usable(request, path, &why)) {
        result.source += "-rejected";
        result.error = why;
        result.report = report_line(request, result.source, path);
        return result;
    }
    result.answered = true;
    result.path = path;
    result.report = report_line(request, result.source, path);
    return result;
}

}  // namespace gui
}  // namespace mmdm
