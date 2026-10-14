#include "session/file_dialogs.h"

namespace mmdm {
namespace gui {
namespace {

//   那个闭集本身：枚举里的每一类各一次。列它的人与按名字找它的人读的都是这一份 —— 闭集加一类
//   只改这一行（这一类叫什么仍只有 file_dialog_kind_name 那一处知道）。
const FileDialogKind *all_file_dialog_kinds(std::size_t *count) {
    static const FileDialogKind kAll[] = {FileDialogKind::OpenModel,  FileDialogKind::OpenMotion,
                                          FileDialogKind::OpenProject, FileDialogKind::SaveProject,
                                          FileDialogKind::ExportBakedVmd};
    if (count != nullptr) *count = sizeof(kAll) / sizeof(kAll[0]);
    return kAll;
}

}  // namespace

FileDialogRequest file_dialog_request(FileDialogKind kind) {
    FileDialogRequest request;
    request.kind = kind;
    switch (kind) {
        case FileDialogKind::OpenModel:
            request.what = "Import PMX: open a model";
            request.caption = "打开 PMX 模型";
            request.filter = "PMX 模型 (*.pmx);;全部文件 (*)";
            break;
        case FileDialogKind::OpenMotion:
            request.what = "Import VMD: open a motion";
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

const char *file_dialog_kind_name(FileDialogKind kind) {
    switch (kind) {
        case FileDialogKind::OpenModel: return "open-model";
        case FileDialogKind::OpenMotion: return "open-motion";
        case FileDialogKind::OpenProject: return "open-project";
        case FileDialogKind::SaveProject: return "save-project";
        case FileDialogKind::ExportBakedVmd: return "export-baked-vmd";
    }
    return "unknown";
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

}  // namespace gui
}  // namespace mmdm
