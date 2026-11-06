#pragma once

#include "cpu_render/display_options.h"

#include <string>
#include <vector>

namespace mmdm {

struct Operator;
class OperatorAnswer;
class SessionHost;

namespace session {
class AppSession;
}

namespace gui {

class MainWindow;

//  界面层读一格只有这一处：一次调用，答案按类型交回。文本那一半谁读谁生成，所以只读类型的那几处
//  一个字节都不付。
OperatorAnswer the_reading_answer(mmdm::SessionHost &host, const std::string &name, const std::string &surface);

//  窗口那一侧按名字读的那几条（声明在算子层那张表里，这里只是把同一串名字拿给它）：
//  state / row_model / timeline / export_progress / handles / properties / status 与那三格开关。
extern const char *const kStateReadingName;
extern const char *const kRowModelReadingName;
extern const char *const kTimelineReadingName;
extern const char *const kExportProgressReadingName;
extern const char *const kHandlesReadingName;
extern const char *const kPropertiesReadingName;
extern const char *const kStatusReadingName;
extern const char *const kDisplaySwitchesOperatorName;
extern const char *const kPanelSwitchesOperatorName;
extern const char *const kPlaybackOperatorName;

//  显示开关那三格（手柄 / 世界网格 / 世界轴）就是装配读的那一份声明：答案与画之间只有这一处换算。
cpu_render::DisplayOptions the_display_options(const OperatorAnswer &answer);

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
