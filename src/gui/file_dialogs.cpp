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

FileDialogResult ask_file(const FileDialogRequest &request, FileDialogAnswers *answers) {
    FileDialogResult result;
    std::string path;
    if (answers != nullptr && answers->armed()) {
        std::string note;
        std::string error;
        if (!answers->next(request.what, &path, &note, &error)) {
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
