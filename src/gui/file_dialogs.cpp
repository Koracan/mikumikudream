#include "gui/file_dialogs.h"

#include "gui/i18n.h"
#include "gui/session_executor.h"

#include <QtCore/QDir>
#include <QtCore/QFileInfo>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QAbstractButton>
#include <QtWidgets/QFileDialog>
#include <QtWidgets/QMessageBox>
#include <QtWidgets/QPushButton>

namespace mmdm {
namespace gui {
namespace {

std::string quote(const std::string &text) { return std::string("'") + text + "'"; }

// 对话框的标题与过滤器是文案，键按 kind 派生，落在 i18n/catalog.tsv：会话层不链 Qt，
// 也就拿不到语言目录。过滤器里的 glob 段留在这里，目录缺行时它仍然成立。
std::string dialog_caption(session::FileDialogKind kind) {
    switch (kind) {
    case session::FileDialogKind::OpenModel:
        return i18n::tr("dialog.open-model.caption").toStdString();
    case session::FileDialogKind::OpenMotion:
        return i18n::tr("dialog.open-motion.caption").toStdString();
    case session::FileDialogKind::OpenProject:
        return i18n::tr("dialog.open-project.caption").toStdString();
    case session::FileDialogKind::SaveProject:
        return i18n::tr("dialog.save-project.caption").toStdString();
    case session::FileDialogKind::ExportBakedVmd:
        return i18n::tr("dialog.export-baked-vmd.caption").toStdString();
    }
    return std::string();
}

std::string dialog_filter(session::FileDialogKind kind) {
    const QString all = i18n::tr("dialog.filter.all") + QString::fromUtf8(" (*)");
    QString head;
    switch (kind) {
    case session::FileDialogKind::OpenModel:
        head = i18n::tr("dialog.filter.model") + QString::fromUtf8(" (*.pmx)");
        break;
    case session::FileDialogKind::OpenMotion:
    case session::FileDialogKind::ExportBakedVmd:
        head = i18n::tr("dialog.filter.motion") + QString::fromUtf8(" (*.vmd)");
        break;
    case session::FileDialogKind::OpenProject:
    case session::FileDialogKind::SaveProject:
        head = i18n::tr("dialog.filter.project") + QString::fromUtf8(" (*.project.json *.json)");
        break;
    }
    return (head + QString::fromUtf8(";;") + all).toStdString();
}

std::string report_line(const session::FileDialogRequest &request, const std::string &filter, const std::string &source,
                        const std::string &path) {
    return std::string("[DIALOG] kind=") + file_dialog_kind_name(request.kind) + " filter=" + quote(filter) +
           " source=" + source + " path=" + (path.empty() ? std::string("-") : quote(path));
}

std::string declared_options_text(const std::vector<std::string> &options) {
    std::string out;
    for (const std::string &option : options) {
        if (!out.empty())
            out += ", ";
        out += option;
    }
    return out;
}

bool is_one_of(const std::vector<std::string> &options, const std::string &answer) {
    for (const std::string &option : options) {
        if (option == answer)
            return true;
    }
    return false;
}

}

bool is_save_kind(session::FileDialogKind kind) {
    return kind == session::FileDialogKind::SaveProject || kind == session::FileDialogKind::ExportBakedVmd;
}

bool file_dialog_answer_is_usable(const session::FileDialogRequest &request, const std::string &path,
                                  std::string *error) {
    const QFileInfo info(QString::fromUtf8(path.c_str()));
    const auto fail = [&](const std::string &why) {
        if (error != nullptr)
            *error = "[FAIL] file dialog (" + std::string(file_dialog_kind_name(request.kind)) + "): " + why;
        return false;
    };
    if (is_save_kind(request.kind)) {
        const QDir parent = info.absoluteDir();
        if (!parent.exists()) {
            return fail(
                "the DIRECTORY to write into does not exist: " + quote(parent.absolutePath().toStdString()) +
                " (target " + quote(path) +
                ") - create the directory first, then save; this layer does NOT create the directory for you and leaves NO half file behind.");
        }
        if (info.exists() && info.isDir()) {
            return fail(
                "the target " + quote(path) +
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
        return fail(
            quote(path) +
            " is not a regular file (is it a directory?) - choose a file (a directory may not pass itself off as a model / motion / project).");
    }
    return true;
}

ChoiceAnswer ask_a_question(const std::string &question, const std::vector<std::string> &options,
                            session::FileDialogAnswers *answers) {
    ChoiceAnswer result;
    const std::string who = "question (" + question + ")";
    std::string answer;
    std::string note;
    std::string error;
    if (answers != nullptr && answers->armed()) {
        if (!answers->next_answer("answer injection", who, &answer, &note, &error)) {
            result.source = "queue-exhausted";
            result.error = error;
            return result;
        }
        result.report.push_back(note);
        if (!is_one_of(options, answer)) {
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
    if (!has_a_real_window()) {
        result.source = "unarmed";
        result.error = "[FAIL] " + who + ": nobody can answer this question - this is HEADLESS (platform=" +
                       QGuiApplication::platformName().toStdString() +
                       ") and the answer queue $MMDM_FILE_DIALOG_ANSWERS is not armed for this run (nothing"
                       " was fed to it): under a headless platform a modal question is NEVER shown (nobody can"
                       " click it and exec() would wait forever, which would turn into a hang rather than a red"
                       " with a verdict), and the user is NOT pretended to have cancelled. To drive this path:"
                       " 1) a headless test sets $MMDM_FILE_DIALOG_ANSWERS=<answer>[;<answer>...] to inject the"
                       " answers (the answers this question takes: " +
                       declared_options_text(options) +
                       "); 2) under a real window (set QT_QPA_PLATFORM=windows) this one asks a real modal"
                       " question. Nothing was done";
        return result;
    }
    QMessageBox box;
    box.setIcon(QMessageBox::Question);
    box.setWindowTitle(QString::fromUtf8(question.c_str()));
    box.setText(QString::fromUtf8(question.c_str()));
    std::vector<std::pair<QAbstractButton *, std::string>> buttons;
    for (const std::string &option : options) {
        QPushButton *button = box.addButton(QString::fromUtf8(option.c_str()), QMessageBox::AcceptRole);
        button->setObjectName(QString::fromUtf8(("mmdm_question_" + option).c_str()));
        buttons.push_back({button, option});
    }
    if (buttons.empty()) {
        result.source = "nothing-to-ask";
        result.error = "[FAIL] " + who +
                       ": this question was declared with NO legal answer at all, so there is"
                       " nothing to ask a person (that is a defect in the caller, not the person cancelling);"
                       " nothing was done";
        return result;
    }
    box.setDefaultButton(qobject_cast<QPushButton *>(buttons.front().first));
    box.exec();
    const QAbstractButton *clicked = box.clickedButton();
    if (clicked == nullptr) {
        result.source = "cancel";
        result.error = "[FAIL] " + who +
                       ": the real modal question was closed without an answer - say so by"
                       " name, never pretend it succeeded (same rule as the injected queue: no-response is not"
                       " green); nothing was done";
        return result;
    }
    for (const std::pair<QAbstractButton *, std::string> &pair : buttons) {
        if (pair.first == clicked) {
            result.source = "dialog";
            result.answered = true;
            result.option = pair.second;
            return result;
        }
    }
    result.source = "not-an-option";
    result.error = "[FAIL] " + who +
                   ": the modal question answered with a button this question never"
                   " declared (that is a defect, not a person choosing); nothing was done";
    return result;
}

session::FileDialogResult ask_file(const session::FileDialogRequest &request, session::FileDialogAnswers *answers) {
    session::FileDialogResult result;
    const std::string filter = dialog_filter(request.kind);
    std::string path;
    if (answers != nullptr && answers->armed()) {
        std::string note;
        std::string error;
        if (!answers->next_answer("file dialog injection", file_dialog_kind_name(request.kind), &path, &note, &error)) {
            result.source = "queue-exhausted";
            result.error = error;
            result.report = report_line(request, filter, result.source, std::string());
            return result;
        }
        result.from_queue = true;
        result.source = "queue";
        result.notes.push_back(note);
    } else if (!has_a_real_window()) {
        result.source = "offscreen";
        result.error =
            "[FAIL] file dialog (" + std::string(file_dialog_kind_name(request.kind)) +
            "): a REAL file dialog is required, but this is HEADLESS (platform=" +
            QGuiApplication::platformName().toStdString() +
            ") - under a headless platform a modal dialog is NEVER shown (nobody can click it and QFileDialog would wait forever,"
            " which would turn into a hang rather than a red with a verdict), and the user is NOT pretended to have cancelled. To drive this path:"
            " 1) a headless test sets $MMDM_FILE_DIALOG_ANSWERS=<path>[;<path>...] to inject the answers"
            " (the only entry point is FileDialogAnswers); 2) under a real window (set QT_QPA_PLATFORM=windows)"
            " this one shows a real QFileDialog.";
        result.report = report_line(request, filter, result.source, std::string());
        return result;
    } else {
        const QString caption = QString::fromStdString(dialog_caption(request.kind));
        const QString qt_filter = QString::fromStdString(filter);
        QString chosen;
        if (is_save_kind(request.kind)) {
            chosen =
                QFileDialog::getSaveFileName(nullptr, caption, QString::fromUtf8(request.suggested.c_str()), qt_filter);
        } else {
            chosen = QFileDialog::getOpenFileName(nullptr, caption, QString(), qt_filter);
        }
        if (chosen.isEmpty()) {
            result.source = "cancel";
            result.error = "[FAIL] file dialog (" + std::string(file_dialog_kind_name(request.kind)) +
                           "): the real dialog produced NO path (the user cancelled) - say so by name,"
                           " never pretend it succeeded (same rule as the injected queue: no-response is not green).";
            result.report = report_line(request, filter, result.source, std::string());
            return result;
        }
        path = chosen.toStdString();
        result.source = "dialog";
    }

    std::string why;
    if (!file_dialog_answer_is_usable(request, path, &why)) {
        result.source += "-rejected";
        result.error = why;
        result.report = report_line(request, filter, result.source, path);
        return result;
    }
    result.answered = true;
    result.path = path;
    result.report = report_line(request, filter, result.source, path);
    return result;
}

}
}
