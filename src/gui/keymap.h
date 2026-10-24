#pragma once

#include <string>
#include <vector>

class QKeySequence;

namespace mmdm {
namespace gui {

//  一份键位表，两个读者：菜单项的快捷键（QAction::setShortcut）与下面那条窗口级按键入口。
//  一行指向菜单项的稳定名（app_actions()），所以"哪个键做哪件事"只有这里一处。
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
