#include "gui/platform.h"

#include <QtCore/QByteArray>
#include <QtCore/QFileInfo>
#include <QtCore/QLibraryInfo>
#include <QtCore/QStandardPaths>
#include <QtCore/QString>
#include <QtCore/QStringList>
#include <QtCore/qtenvironmentvariables.h>

#include <algorithm>
#include <vector>

#include "core/app_paths.h"
#include "core/text_builder.h"
#include "runtime/process_log.h"

namespace mmdm {
namespace gui {
namespace {

//   The list separator and the plugin file name are the two things each platform spells its own way here.
#ifdef _WIN32
constexpr char kListSeparator = ';';
constexpr char kTheDefaultPlatform[] = "windows";
#else
constexpr char kListSeparator = ':';
constexpr char kTheDefaultPlatform[] = "xcb";
#endif

//   Qt 在每一个平台上都按 ';' 切 QT_QPA_PLATFORM，这跟 PATH 那种按平台拼的列表不是一件事。
constexpr char kPlatformListSeparator = ';';

//   包里的 Qt 插件根：安装里它们在 <Qt 前缀>/plugins 下，包里与 Qt 的库同住 lib/。应用程序存在之前 Qt 只答安装那一条，
//   所以程序自己这一条得自己说。
constexpr char kPackageQtPluginRoot[] = "lib";

std::string plugin_file_name(const std::string &name) {
#ifdef _WIN32
    return TextBuilder().literal("q").literal(name).literal(".dll").take();
#else
    return TextBuilder().literal("libq").literal(name).literal(".so").take();
#endif
}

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
#ifdef _WIN32
    std::replace(native.begin(), native.end(), '/', '\\');
#endif
    if (std::find(dirs.begin(), dirs.end(), native) == dirs.end())
        dirs.push_back(native);
}

//   Qt splits QT_QPA_PLATFORM on ';' and each name on ':' (the options after the colon are not part of the name), so the
//   check reads the same syntax Qt will read.
std::vector<std::string> platforms_asked_for(const std::string &raw) {
    std::vector<std::string> names;
    if (raw.empty()) {
        names.push_back(kTheDefaultPlatform);
        return names;
    }
    for (const std::string &item : split(raw, kPlatformListSeparator)) {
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

std::vector<std::string> places_a_plugin_may_stand() {
    std::vector<std::string> dirs;
    for (const std::string &path : split(an_environment_text("QT_QPA_PLATFORM_PLUGIN_PATH"), kListSeparator))
        add_once(dirs, trimmed(path));
    for (const std::string &path : split(an_environment_text("QT_PLUGIN_PATH"), kListSeparator)) {
        const std::string one = trimmed(path);
        if (!one.empty())
            add_once(dirs, TextBuilder().literal(one).literal("/platforms").take());
    }
    const std::string qt_plugins = QLibraryInfo::path(QLibraryInfo::PluginsPath).toStdString();
    if (!qt_plugins.empty())
        add_once(dirs, TextBuilder().literal(qt_plugins).literal("/platforms").take());
    const std::string program_dir = executable_dir();
    if (!program_dir.empty())
        add_once(
            dirs,
            TextBuilder().literal(program_dir).literal("/").literal(kPackageQtPluginRoot).literal("/platforms").take());
    return dirs;
}

bool a_plugin_is_there(const std::vector<std::string> &names, const std::vector<std::string> &dirs) {
    for (const std::string &name : names)
        for (const std::string &dir : dirs)
            if (mmdm::file_exists(TextBuilder().literal(dir).literal("/").literal(plugin_file_name(name)).take()))
                return true;
    return false;
}

}

std::string platform_refusal() {
    const std::string raw = an_environment_text("QT_QPA_PLATFORM");
    const std::vector<std::string> names = platforms_asked_for(raw);
    if (names.empty())
        return std::string();
    const std::vector<std::string> dirs = places_a_plugin_may_stand();
    if (a_plugin_is_there(names, dirs))
        return std::string();
    TextBuilder asked;
    TextBuilder files;
    for (const std::string &name : names) {
        if (asked.value().size() != 0) {
            asked.literal(" or ");
            files.literal(" or ");
        }
        asked.literal("'").literal(name).literal("'");
        files.literal(plugin_file_name(name));
    }
    TextBuilder searched;
    for (const std::string &dir : dirs) {
        if (searched.value().size() != 0)
            searched.literal("; ");
        searched.literal(dir);
    }
    const std::string source = raw.empty() ? "Qt's default, because QT_QPA_PLATFORM is empty" : "QT_QPA_PLATFORM";
    return TextBuilder()
        .literal("mmdm_gui cannot start the Qt platform ")
        .literal(asked.value())
        .literal(" (")
        .literal(source)
        .literal("): no platform plugin directory it searched has ")
        .literal(files.value())
        .literal(" (searched: ")
        .literal(dirs.empty() ? std::string("there was no platform plugin directory to search") : searched.value())
        .literal("); nothing was done")
        .take();
}

//   Qt 6 ships no fonts, and the headless platform looks for them in a directory next to the executable: a package
//   need not carry one, and a scene laid out with no text at all is not the scene this program draws. The fonts a
//   person already has are the machine's own, and Qt names that directory on every platform it builds for.
std::string font_directory_this_machine_has() {
    const QStringList places = QStandardPaths::standardLocations(QStandardPaths::FontsLocation);
    for (const QString &one : places) {
        if (QFileInfo(one).isDir())
            return one.toStdString();
    }
    return std::string();
}

namespace {

//   Does this machine have a display to put a window on? Windows processes always run on a window station (a service
//   session has one too), so that question has one answer there; on the other platforms the two variables below are
//   how a session says where its display is.
bool machine_has_a_display() {
#ifdef _WIN32
    return true;
#else
    return !an_environment_text("DISPLAY").empty() || !an_environment_text("WAYLAND_DISPLAY").empty();
#endif
}

//   The headless platform is the one that needs a directory named for it, and this program is the one that chose it,
//   so this program points it at the fonts the machine has: a directory a caller set on purpose is never overridden,
//   and a named platform is left alone. The platforms whose font database already reads the machine's own fonts ignore
//   this name, so it decides nothing where it is not the missing piece.
void point_the_headless_platform_at_the_fonts() {
    if (!qEnvironmentVariableIsEmpty("QT_QPA_FONTDIR"))
        return;
    const std::string fonts = font_directory_this_machine_has();
    if (!fonts.empty())
        qputenv("QT_QPA_FONTDIR", QByteArray::fromStdString(fonts));
}

void switch_to_offscreen_platform() {
    qputenv("QT_QPA_PLATFORM", "offscreen");
    point_the_headless_platform_at_the_fonts();
}

//   The platforms that own a display: the one Qt's own default names here, and on the platforms where a session may
//   speak either protocol the second name such a session answers to.
std::string the_platforms_that_own_a_display() {
#ifdef Q_OS_WIN
    return kTheDefaultPlatform;
#else
    return TextBuilder().literal(kTheDefaultPlatform).literal(";wayland").take();
#endif
}

//   A VkInstance comes into being only through the platform plugin's createPlatformVulkanInstance(), and the offscreen
//   plugin has none to offer: QVulkanInstance::create() fails there, and QRhi refuses an instance that is not valid. So
//   a Vulkan run names the platforms that own a display first, with the headless one behind them: Qt keeps the first
//   name of such a list that initializes, so a machine without a display lands on the headless platform instead of
//   aborting, and answers with the honest sentence about a device that could not be built.
std::string platforms_that_hand_out_a_vulkan_instance() {
    if (!machine_has_a_display())
        return "offscreen";
    return TextBuilder().literal(the_platforms_that_own_a_display()).literal(";offscreen").take();
}

}

void start_on_offscreen_platform_unless_one_was_named(bool vulkan_is_requested) {
    if (!qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM"))
        return;
    const std::string asked = vulkan_is_requested ? platforms_that_hand_out_a_vulkan_instance() : "offscreen";
    qputenv("QT_QPA_PLATFORM", QByteArray::fromStdString(asked));
    if (asked == "offscreen")
        point_the_headless_platform_at_the_fonts();
}

void use_display_unless_machine_has_none() {
    if (!qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM"))
        return;
    if (machine_has_a_display())
        return;
    ProcessLog::instance().note_front_warning(
        "gui: this machine has no display (neither $DISPLAY nor $WAYLAND_DISPLAY), so this run draws on the offscreen "
        "platform and shows its window to nobody; set QT_QPA_PLATFORM to name another one");
    switch_to_offscreen_platform();
}

bool the_named_platform_hands_out_a_vulkan_instance() {
    const QByteArray named = qgetenv("QT_QPA_PLATFORM");
    if (named.isEmpty())
        return true;
    const std::string list = named.toStdString();
    const std::size_t separator = list.find(';');
    return list.substr(0, separator) != "offscreen";
}

}
}
