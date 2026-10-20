#include "gui/platform_plugin.h"

#include <QtCore/QByteArray>
#include <QtCore/QLibraryInfo>
#include <QtCore/QString>
#include <QtCore/qtenvironmentvariables.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "core/app_paths.h"
#include "operators/registry.h"

namespace mmdm {
namespace gui {
namespace {

//  Windows 是这份构建唯一的目标（cmake/mmdm_common.cmake 的运行时库与路径都按 MSVC 写），
//  所以路径列表分隔符固定是 ';'，不必为一个不存在的平台分支。
constexpr char kPathListSeparator = ';';

std::string env_text(const char *name) {
    const QByteArray value = qgetenv(name);
    return value.toStdString();
}

std::string trim(const std::string &text) {
    const std::size_t first = text.find_first_not_of(" \t\r\n");
    if (first == std::string::npos)
        return std::string();
    const std::size_t last = text.find_last_not_of(" \t\r\n");
    return text.substr(first, last - first + 1);
}

std::vector<std::string> split(const std::string &text, char separator) {
    std::vector<std::string> parts;
    std::size_t start = 0;
    for (;;) {
        const std::size_t at = text.find(separator, start);
        parts.push_back(text.substr(start, at == std::string::npos ? std::string::npos : at - start));
        if (at == std::string::npos)
            return parts;
        start = at + 1;
    }
}

void add_unique(std::vector<std::string> &dirs, const std::string &dir) {
    if (dir.empty())
        return;
    //  这一列会原样进用户读到的那句话：Qt 交回来的路径用 '/'，exe 目录用 '\\'，混在一行里像是两处不同的地方。
    std::string native = dir;
    std::replace(native.begin(), native.end(), '/', '\\');
    if (std::find(dirs.begin(), dirs.end(), native) == dirs.end())
        dirs.push_back(native);
}

//  Qt 建平台插件工厂之前按 ';' 拆 QT_QPA_PLATFORM、再按 ':' 拆掉每个名字的选项
//  （qguiapplication.cpp 的 createPlatformIntegration 与 init_platform）；这里照同一条语法读。
std::vector<std::string> requested_platforms(const std::string &raw) {
    std::vector<std::string> names;
    if (raw.empty()) {
#ifdef _WIN32
        //  Qt 没有点名平台时用的就是 Windows 构建的 QT_QPA_DEFAULT_PLATFORM_NAME（'windows'），
        //  用户双击落到的正是它；不查它的话那条路照旧挂在 Qt 的消息框上。
        names.push_back("windows");
#endif
        return names;
    }
    for (const std::string &item : split(raw, kPathListSeparator)) {
        std::string name = trim(item);
        const std::size_t colon = name.find(':');
        if (colon != std::string::npos)
            name.resize(colon);
        name = trim(name);
        if (!name.empty() && std::find(names.begin(), names.end(), name) == names.end())
            names.push_back(name);
    }
    if (names.empty())
        names.push_back(raw);
    return names;
}

//  Qt 找平台的目录：QT_QPA_PLATFORM_PLUGIN_PATH 原样（QFactoryLoader 的 extra search path），
//  然后每条库路径加 /platforms —— exe 目录是 Qt 的第一条库路径，Qt 自己的插件目录是最后一条。
std::vector<std::string> platform_plugin_dirs() {
    std::vector<std::string> dirs;
    for (const std::string &path : split(env_text("QT_QPA_PLATFORM_PLUGIN_PATH"), kPathListSeparator))
        add_unique(dirs, trim(path));
    const std::string exe_dir = mmdm::executable_dir();
    if (!exe_dir.empty())
        add_unique(dirs, exe_dir + "/platforms");
    for (const std::string &path : split(env_text("QT_PLUGIN_PATH"), kPathListSeparator)) {
        const std::string trimmed = trim(path);
        if (!trimmed.empty())
            add_unique(dirs, trimmed + "/platforms");
    }
    const std::string qt_plugins = QLibraryInfo::path(QLibraryInfo::PluginsPath).toStdString();
    if (!qt_plugins.empty())
        add_unique(dirs, qt_plugins + "/platforms");
    return dirs;
}

bool a_plugin_is_on_disk(const std::vector<std::string> &names, const std::vector<std::string> &dirs) {
    for (const std::string &name : names) {
        for (const std::string &dir : dirs) {
            if (mmdm::file_exists(dir + "/q" + name + ".dll"))
                return true;
        }
    }
    return false;
}

}

std::string platform_plugin_refusal() {
    const std::string raw = env_text("QT_QPA_PLATFORM");
    const std::vector<std::string> names = requested_platforms(raw);
    if (names.empty())
        return std::string();
    const std::vector<std::string> dirs = platform_plugin_dirs();
    if (a_plugin_is_on_disk(names, dirs))
        return std::string();

    std::string asked;
    std::string files;
    for (const std::string &name : names) {
        if (!asked.empty()) {
            asked += " or ";
            files += " or ";
        }
        asked += "'" + name + "'";
        files += "q" + name + ".dll";
    }
    std::string searched;
    for (const std::string &dir : dirs) {
        if (!searched.empty())
            searched += "; ";
        searched += dir;
    }
    if (searched.empty())
        searched = "there was no platform plugin directory to search";

    const std::string source = raw.empty() ? "Qt's default, because QT_QPA_PLATFORM is empty" : "QT_QPA_PLATFORM";
    return "[FAIL] the window program cannot start the Qt platform " + asked + " (" + source +
           "): no platform plugin directory it searched has " + files + " (searched: " + searched +
           "); nothing was done";
}

int say_platform_refusal(const std::string &refusal) {
    std::fprintf(stderr, "%s\n", refusal.c_str());
    std::fflush(stderr);
    return mmdm::exit_status(mmdm::exit_code_refused());
}

void use_offscreen_unless_overridden_or_stop() {
    if (qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM"))
        qputenv("QT_QPA_PLATFORM", "offscreen");
    const std::string refusal = platform_plugin_refusal();
    if (!refusal.empty())
        std::exit(say_platform_refusal(refusal));
}

}
}
