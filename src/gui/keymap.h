#pragma once

#include <string>
#include <vector>

class QKeySequence;

namespace mmdm {
namespace gui {

//  一份键位表，两个读者：菜单项的快捷键（QAction::setShortcut）与下面那条窗口级按键入口。
//  一行指向一个稳定名：多数是菜单项的名字（app_actions()），手势那几行不是菜单项，它们指向视口那条
//  手势入口（the_row_is_a_gesture_key）。所以"哪个键做哪件事"只有这里一处。
struct KeyRow {
    const char *key;
    bool ctrl;
    bool shift;
    bool alt;
    const char *action;
    const char *what;
};

const std::vector<KeyRow> &keymap();

const KeyRow *find_key_row(int key, bool ctrl, bool shift, bool alt);
const KeyRow *find_key_row_for_action(const std::string &action);

//  手势行是哪几行、每一行要的是哪一件事。这几行的处理者只有一处：视口那条手势入口（它去问会话"当前的
//  手势目标是谁"），窗口那条按键入口读这一格决定这一下交给手势入口去做什么、答案里点哪一件事。
enum class GestureKey { Translate, Rotate, Confirm, Cancel, Axis };

bool the_row_is_a_gesture_key(const KeyRow &row, GestureKey *out);
//  答案里那一格：这一下点的是哪一件事（与枚举一一对应，读的人不必去猜）。
const char *gesture_key_name(GestureKey key);

//  ctrl+shift+z 这一种拼法：参数面、答案与拒词读的是同一份（命不中表的那一下也拼得出来）。
std::string key_combination_text(bool ctrl, bool shift, bool alt, const std::string &key);
std::string key_combination_text(const KeyRow &row);
QKeySequence key_sequence(const KeyRow &row);

//  一个键名（"z" / "space"）与它按下去时带的那段文本（打字要它）。
bool key_named(const std::string &name, int *key);
std::string key_text_of(int key, bool shift);
std::string key_names_text();
//  这张表有哪几个组合（拒词要把它点全，读的人才看得见该按什么）。
std::string keymap_text();

}
}
