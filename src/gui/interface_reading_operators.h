#pragma once

#include <string>
#include <vector>

namespace mmdm {

struct Operator;
class OperatorAnswer;

namespace session {
class AppSession;
}

namespace gui {

class MainWindow;

//   `window` 的答案只有一份：那个算子把它整个交出去，端口的 window 块从同一份里取它的两格几何。
struct TheWindowAnswer {
    std::string json;
    int width = 0;
    int height = 0;
};

TheWindowAnswer the_window_answer(const MainWindow &window, const std::string &surface);

//  这三格开关各有一份答案：写它们的那三条算子写的就是这几格，窗口那一半读的也是这几份（不是第二份）。
OperatorAnswer the_display_switches_answer(const session::AppSession &session, const std::string &surface);
OperatorAnswer the_panel_switches_answer(const session::AppSession &session, const std::string &surface);
OperatorAnswer the_playback_answer(const session::AppSession &session, const std::string &surface);

std::vector<Operator> interface_reading_operators();

}
}
