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
            request.what = "导入 PMX / VMD";
            request.caption = "导入 PMX · VMD（PMX 模型或 VMD 动作）";
            request.filter =
                "模型 / 动作 (*.pmx *.vmd);;PMX 模型 (*.pmx);;VMD 动作 (*.vmd);;全部文件 (*)";
            break;
        case FileDialogKind::OpenModel:
            request.what = "导入 PMX / VMD：打开模型";
            request.caption = "打开 PMX 模型";
            request.filter = "PMX 模型 (*.pmx);;全部文件 (*)";
            break;
        case FileDialogKind::OpenMotion:
            request.what = "导入 PMX / VMD：打开动作";
            request.caption = "打开 VMD 动作";
            request.filter = "VMD 动作 (*.vmd);;全部文件 (*)";
            break;
        case FileDialogKind::OpenProject:
            request.what = "打开工程";
            request.caption = "打开工程文件";
            request.filter = "工程文件 (*.project.json *.json);;全部文件 (*)";
            break;
        case FileDialogKind::SaveProject:
            request.what = "保存工程";
            request.caption = "保存工程文件";
            request.filter = "工程文件 (*.project.json *.json);;全部文件 (*)";
            request.suggested = "未命名.project.json";
            break;
        case FileDialogKind::ExportBakedVmd:   // ★ 票 05 ★（保存类：默认文件名由调用方按模型名给）
            request.what = "导出烘焙 VMD";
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
        case FileDialogKind::ExportBakedVmd: return "export-baked-vmd";   // ★ 票 05 ★
    }
    return "unknown";
}

bool file_dialog_answer_is_usable(const FileDialogRequest &request, const std::string &path,
                                  std::string *error) {
    const QFileInfo info(QString::fromUtf8(path.c_str()));
    const auto fail = [&](const std::string &why) {
        if (error != nullptr) *error = "[FAIL] 文件对话框（" + request.what + "）：" + why;
        return false;
    };
    if (is_save_kind(request.kind)) {
        const QDir parent = info.absoluteDir();
        if (!parent.exists()) {
            return fail("要写进去的**目录**不存在：" + quote(parent.absolutePath().toStdString()) +
                        "（目标 " + quote(path) +
                        "）—— 先建目录再存；这一层**不**替你建目录，也**不留**下半个文件。");
        }
        if (info.exists() && info.isDir()) {
            return fail("目标 " + quote(path) +
                        " 已经是一个**目录**，写不进去 —— 换一个文件名（这一层不猜你要写哪一个）。");
        }
        return true;
    }
    if (!info.exists()) {
        return fail("选的文件**不存在**：" + quote(path) + " —— " +
                    quote(info.absolutePath().toStdString()) +
                    " 里没有这个名字（打错了？文件被挪走了？）。换一个存在的文件；"
                    "$MMDM_FILE_DIALOG_ANSWERS 注入进来的路径也要真的在盘上。");
    }
    if (!info.isFile()) {
        return fail(quote(path) + " 不是普通文件（是个目录？）—— 换一个文件（不许拿目录冒充模型 / 动作 / 工程）。");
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
        result.error = "[FAIL] 文件对话框（" + request.what +
                       "）：要一个**真**文件对话框，可是现在是**无头**（platform=" +
                       QGuiApplication::platformName().toStdString() +
                       "）—— 无头下**绝不**弹模态框（没有人可点，QFileDialog 会永远等下去，"
                       "那会变成「挂住」而不是一个有结论的红），也**不假装**用户取消了。要驱动这条路："
                       "① 无头判据设 $MMDM_FILE_DIALOG_ANSWERS=<path>[;<path>...] 注入答案"
                       "（唯一入口是 FileDialogAnswers）；② 真窗口（set QT_QPA_PLATFORM=windows）"
                       "下这一项会弹真 QFileDialog。";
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
            result.error = "[FAIL] 文件对话框（" + request.what +
                           "）：真对话框里**没有**拿到路径（用户取消了）—— **点名**说清楚，"
                           "不假装成功（与注入队列那条规矩同源：不把「没反应」当成绿）。";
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
