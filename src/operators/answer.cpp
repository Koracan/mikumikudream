#include "operators/answer.h"

#include "core/log_line.h"

#include <cstddef>

namespace mmdm {
namespace operators {

AnswerWith<EditData> keep_edit_data(AnswerWith<EditData> answer, const EditData &edit, const std::string &why) {
    answer.edit() = edit;
    answer.refuse(why);
    return answer;
}

AnswerWith<EditData> keep_edit_data(AnswerWith<EditData> answer, const EditData &edit, const TextBuilder &why) {
    return keep_edit_data(std::move(answer), edit, std::string(why.value()));
}

AnswerWith<EditData, session::View> keep_both(AnswerWith<EditData, session::View> answer, const EditData &edit,
                                              const session::View &view, const std::string &why) {
    answer.edit() = edit;
    answer.view() = view;
    answer.refuse(why);
    return answer;
}

AnswerWith<EditData, session::View> keep_both(AnswerWith<EditData, session::View> answer, const EditData &edit,
                                              const session::View &view, const TextBuilder &why) {
    return keep_both(std::move(answer), edit, view, std::string(why.value()));
}

}
}
