#pragma once

#include "operators/registry.h"

namespace mmdm {

class EditData;
namespace session {
class View;
class EditStack;
}

//  一条调用交回的那一份答案，与它顺手交回去的那几份值。写面由返回类型说：Answer 是一份都不写，
//  AnswerWith<那几份值> 是写这几份值。注册表那一格由类型算出来，声明没有第二个地方可以写错。
struct Answer {};

template <typename... Payloads> struct AnswerWith {};

//  一份交回去的值是哪一格写面：写面只有这三格，值也只有这三个名字。
template <typename Payload> struct the_face_of_payload;

template <> struct the_face_of_payload<EditData> {
    static constexpr Writes value = kWritesTheDocument;
};

template <> struct the_face_of_payload<session::View> {
    static constexpr Writes value = kWritesTheView;
};

template <> struct the_face_of_payload<session::EditStack> {
    static constexpr Writes value = Writes{false, false, true};
};

//  注册处读的就是这一格：这一条调用写哪几份值，只由它的返回类型说。
template <typename TheAnswer> struct the_write_face;

template <> struct the_write_face<Answer> {
    static constexpr Writes value = kWritesNothing;
};

template <typename... Payloads> struct the_write_face<AnswerWith<Payloads...>> {
    static constexpr Writes value = (kWritesNothing | ... | the_face_of_payload<Payloads>::value);
};

}
