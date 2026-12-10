#include "gui/interface_help.h"

#include "core/text_builder.h"

#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>

#include <string>

namespace mmdm {
namespace gui {
namespace {

//   What this build is: the versions it was built with and the front end that holds this window.
std::string help_about_text() {
    return TextBuilder()
        .literal("MikuMikuDream mmdm_gui\n")
        .literal("  Qt: build ")
        .literal(QT_VERSION_STR)
        .literal(" / runtime ")
        .literal(qVersion())
        .literal("\n  platform: ")
        .literal(QGuiApplication::platformName().toStdString())
        .literal("\n  this front end: the interface layer; it holds the three values and asks the operator door"
                 " for every write\n")
        .take();
}

//   The lines this front end takes on the command line, as the help panel shows them.
std::string help_usage_text() {
    return TextBuilder()
        .literal("mmdm_gui (MikuMikuDream) - the interface layer\n\n")
        .literal("  python <script.py|-> [-- args...]  one Python script on this window's session ('-' reads it from"
                 " standard input)\n")
        .literal("  --api-json     the operator table, the exit codes and the schema string, as JSON\n")
        .literal("  --version      this program's version\n")
        .literal("  --help         this text\n\n")
        .literal("Everything else this window can do is a name in its operator table: read it with --api-json, and call"
                 " it from a script. A call is answered by the same door the readings come from, so the answer says"
                 " what it read or what it wrote.\n")
        .take();
}

//   The pages this window shows, by the name the face that puts one up spells: the reading, the refusal that lists them
//   and the page itself are this one table.
struct HelpPage {
    const char *name;
    std::string (*text)();
};

const HelpPage kTheHelpPages[] = {
    {"about", &help_about_text},
    {"usage", &help_usage_text},
};

}

bool a_help_page_text(const std::string &page, std::string *text) {
    if (text == nullptr)
        return false;
    for (const HelpPage &one : kTheHelpPages) {
        if (page != one.name)
            continue;
        *text = one.text();
        return true;
    }
    return false;
}

std::string help_page_names_text(const std::string &separator) {
    TextBuilder names;
    for (const HelpPage &one : kTheHelpPages) {
        if (names.value().size() != 0)
            names.literal(separator);
        names.literal(one.name);
    }
    return names.take();
}

}
}
