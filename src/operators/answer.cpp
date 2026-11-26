#include "operators/answer.h"

#include "core/log_line.h"

#include <cstddef>

namespace mmdm {
namespace operators {

void AnswerCommon::refuse(const std::string &why) {
    ok = false;
    error = why;
}

void AnswerCommon::refuse(const io::TextBuilder &why) { refuse(std::string(why.value())); }

AnswerWith<EditData> keep_document(AnswerWith<EditData> answer, const EditData &edit, const std::string &why) {
    answer.edit() = edit;
    answer.refuse(why);
    return answer;
}

AnswerWith<EditData> keep_document(AnswerWith<EditData> answer, const EditData &edit, const io::TextBuilder &why) {
    return keep_document(std::move(answer), edit, std::string(why.value()));
}

AnswerWith<EditData, session::View> keep_both(AnswerWith<EditData, session::View> answer, const EditData &edit,
                                              const session::View &view, const std::string &why) {
    answer.edit() = edit;
    answer.view() = view;
    answer.refuse(why);
    return answer;
}

AnswerWith<EditData, session::View> keep_both(AnswerWith<EditData, session::View> answer, const EditData &edit,
                                              const session::View &view, const io::TextBuilder &why) {
    return keep_both(std::move(answer), edit, view, std::string(why.value()));
}

int exit_code_of(CallStatus status, const AnswerCommon &answer) {
    if (status != CallStatus::Ran)
        return kRefused;
    return answer.ok ? kJudgedYes : kJudgedNo;
}

std::string call_status_text(CallStatus status, bool ok) {
    switch (status) {
    case CallStatus::Ran:
        return ok ? "ok" : "operator-failed";
    case CallStatus::UnknownOperator:
        return "unknown-operator";
    case CallStatus::InvalidParams:
        return "invalid-params";
    case CallStatus::FlagScopeRefused:
        return "flag-scope-refused";
    case CallStatus::ContextRefused:
        return "context-refused";
    }
    return "unknown";
}

const char *call_status_name(CallStatus status) {
    switch (status) {
    case CallStatus::Ran:
        return "Ran";
    case CallStatus::UnknownOperator:
        return "UnknownOperator";
    case CallStatus::InvalidParams:
        return "InvalidParams";
    case CallStatus::FlagScopeRefused:
        return "FlagScopeRefused";
    case CallStatus::ContextRefused:
        return "ContextRefused";
    }
    return "Unknown";
}

}
}
