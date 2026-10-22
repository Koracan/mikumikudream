#pragma once

#include <string>
#include <vector>

namespace mmdm {

struct Operator;

namespace gui {

class MainWindow;

//   `window` 的答案只有一份：那个算子把它整个交出去，端口的 window 块从同一份里取它的两格几何。
struct TheWindowAnswer {
    std::string json;
    int width = 0;
    int height = 0;
};

TheWindowAnswer the_window_answer(const MainWindow &window, const std::string &surface);

std::vector<Operator> interface_reading_operators();

}
}
