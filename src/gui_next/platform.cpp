#include "gui_next/platform.h"

#include <QtCore/QByteArray>
#include <QtCore/QLibraryInfo>
#include <QtCore/QString>
#include <QtCore/qtenvironmentvariables.h>

#include <algorithm>
#include <vector>

#include "core/app_paths.h"

namespace mmdm {
namespace gui {
namespace {

//   Windows is the only target of this build, so the list separator is ';' and there is no second spelling to carry.
constexpr char kListSeparator = ';';

std::string an_environment_text(const char *name) { return qgetenv(name).toStdString(); }

std::string trimmed(const std::string &text) {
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

void add_once(std::vector<std::string> &dirs, const std::string &dir) {
    if (dir.empty())
        return;
    std::string native = dir;
    std::replace(native.begin(), native.end(), '/', '\\');
    if (std::find(dirs.begin(), dirs.end(), native) == dirs.end())
        dirs.push_back(native);
}

//   Qt splits QT_QPA_PLATFORM on ';' and each name on ':' (the options after the colon are not part of the name), so the
//   check reads the same syntax Qt will read.
std::vector<std::string> the_platforms_asked_for(const std::string &raw) {
    std::vector<std::string> names;
    if (raw.empty()) {
        names.push_back("windows");
        return names;
    }
    for (const std::string &item : split(raw, kListSeparator)) {
        std::string name = trimmed(item);
        const std::size_t colon = name.find(':');
        if (colon != std::string::npos)
            name.resize(colon);
        name = trimmed(name);
        if (!name.empty() && std::find(names.begin(), names.end(), name) == names.end())
            names.push_back(name);
    }
    if (names.empty())
        names.push_back(raw);
    return names;
}

std::vector<std::string> the_places_a_plugin_may_stand() {
    std::vector<std::string> dirs;
    for (const std::string &path : split(an_environment_text("QT_QPA_PLATFORM_PLUGIN_PATH"), kListSeparator))
        add_once(dirs, trimmed(path));
    const std::string exe_dir = mmdm::executable_dir();
    if (!exe_dir.empty())
        add_once(dirs, exe_dir + "/platforms");
    for (const std::string &path : split(an_environment_text("QT_PLUGIN_PATH"), kListSeparator)) {
        const std::string one = trimmed(path);
        if (!one.empty())
            add_once(dirs, one + "/platforms");
    }
    const std::string qt_plugins = QLibraryInfo::path(QLibraryInfo::PluginsPath).toStdString();
    if (!qt_plugins.empty())
        add_once(dirs, qt_plugins + "/platforms");
    return dirs;
}

bool a_plugin_is_there(const std::vector<std::string> &names, const std::vector<std::string> &dirs) {
    for (const std::string &name : names)
        for (const std::string &dir : dirs)
            if (mmdm::file_exists(dir + "/q" + name + ".dll"))
                return true;
    return false;
}

}

std::string the_platform_refusal() {
    const std::string raw = an_environment_text("QT_QPA_PLATFORM");
    const std::vector<std::string> names = the_platforms_asked_for(raw);
    if (names.empty())
        return std::string();
    const std::vector<std::string> dirs = the_places_a_plugin_may_stand();
    if (a_plugin_is_there(names, dirs))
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
    return "[FAIL] mmdm_gui_next cannot start the Qt platform " + asked + " (" + source +
           "): no platform plugin directory it searched has " + files + " (searched: " + searched +
           "); nothing was done";
}

void start_on_the_offscreen_platform_unless_one_was_named() {
    if (qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM"))
        qputenv("QT_QPA_PLATFORM", "offscreen");
}

}
}
