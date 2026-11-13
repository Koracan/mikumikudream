#include "operators_next/answer.h"

#include "core/log_line.h"

#include <cstddef>

namespace mmdm {
namespace operators {

namespace {

constexpr const char *kFailPrefix = "[FAIL] ";
constexpr std::size_t kFailPrefixLength = 7;

}

void AnswerCommon::refuse(const std::string &why) {
    ok = false;
    refused = true;
    refusal = why;
    log.assign(1, log_line(LogLevel::Fail, why));
}

AnswerWith<EditData> keep_the_document(AnswerWith<EditData> answer, const EditData &edit, const std::string &why) {
    answer.edit() = edit;
    answer.refuse(why);
    answer.reading.text = answer.refusal;
    return answer;
}

AnswerWith<EditData, session::View> keep_both(AnswerWith<EditData, session::View> answer, const EditData &edit,
                                              const session::View &view, const std::string &why) {
    answer.edit() = edit;
    answer.view() = view;
    answer.refuse(why);
    answer.reading.text = answer.refusal;
    return answer;
}

int exit_code_of(CallStatus status, const AnswerCommon &answer) {
    if (status != CallStatus::Ran)
        return kRefused;
    if (answer.refused)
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

std::string first_fail_text(const std::vector<std::string> &log) {
    for (const std::string &line : log) {
        if (line.compare(0, kFailPrefixLength, kFailPrefix) == 0)
            return line.substr(kFailPrefixLength);
    }
    return std::string();
}

}
}
