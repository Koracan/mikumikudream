#ifndef MMDM_SESSION_MODEL_ADDRESS_H
#define MMDM_SESSION_MODEL_ADDRESS_H

#include "session/timeline.h"

#include <string>

namespace mmdm {
namespace session {

//   一次调用写下的那一份模型：写了这一格（哪怕写的是空串）就是点了名，没写这一格就是没点名。
struct ModelAddress {
    bool written = false;
    std::string text;

    //   这一格指不指得出一个模型来：没写这一格，或者写的是平台表示"没有"的那一个值，都算没点名。
    bool names_a_model() const;
};

//   名字解析成场景下标只在这里一处：点名写的是读数报出的那个形式（#3），没点名就落在当前模型上。
//   认不出的名字按名拒绝并点名那个值，越界也按名拒绝；算子内部拿到的都是下标。
bool resolve_model_address(const TimelineSession &session, const ModelAddress &address, std::size_t standing,
                           std::size_t *index, std::string *refusal);

//   答案里"动的是哪一份"那一格：下标、身份、名字三样一起说，三样指的是同一份。
std::string model_cell(const TimelineSession &session, std::size_t index);

}
}

#endif
