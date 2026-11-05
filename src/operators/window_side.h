#pragma once

#include "operators/registry.h"

#include <string>
#include <vector>

namespace mmdm {

//  一次问人：问一个路径（dialog_kind 说哪一种）或者问一个问题（question 与它收的 answers）。
struct TheQuestion {
    std::string dialog_kind;
    std::string question;
    std::vector<std::string> answers;
};

//  这一跑能对窗口做的那五件事。宿主在借条上填这一格，填的是它手里那扇窗口；
//  没有窗口的那一跑里这一格是空的，而这一版程序里要窗口的算子根本没有名字。
class WindowSide {
  public:
    virtual ~WindowSide() = default;

    virtual OperatorResult capture_a_shot(const std::string &name, const std::string &path,
                                          const std::string &surface) = 0;
    virtual OperatorResult pump_the_beat_once(const std::string &name, const std::string &surface) = 0;
    virtual OperatorResult run_a_console_scrap(const std::string &name, const std::string &code,
                                               const std::string &surface) = 0;
    virtual OperatorResult press_a_menu_row(const std::string &name, const std::string &action,
                                            const std::string &surface) = 0;
    virtual OperatorResult ask_the_person(const std::string &name, const TheQuestion &question,
                                          const std::string &surface) = 0;
};

}
