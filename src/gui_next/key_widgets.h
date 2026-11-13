#pragma once

#include <QtCore/QString>

#include <string>
#include <vector>

class QMainWindow;

namespace mmdm {
namespace gui {

//   What a key widget is checked for: a menu or the menu bar (it has to hold the entries this window builds), a
//   widget (it has to be visible, have a size, and be laid out by its parent), or a panel that is hidden until the
//   View menu turns it on. The checks are about shape, not about the size a font and a language happen to produce.
enum class KeyKind { Node, Widget, HiddenPanel };

struct KeyWidget {
    const char *name;
    KeyKind kind;
    const char *what;
    //   The entries a menu or the menu bar holds, separators included; zero means only that it must not be empty.
    int expected_entries = 0;
};

//   The widgets this window is checked by. They are found by objectName only: a rename is a failure, and the list is
//   the one place the names live.
const std::vector<KeyWidget> &the_key_widgets();

int the_size_checked_count();

struct KeyCheck {
    bool ok = false;
    std::string line;
};

KeyCheck check_a_key_widget(const QMainWindow &window, const KeyWidget &key);

//   The sentence the smoke entry prints when one of them does not pass; empty when every one of them does.
std::string the_smoke_report(const QMainWindow &window);

//   One line per key widget that passed, in the order the list holds them.
std::string the_widget_dump(const QMainWindow &window);

}
}
