// 故意不用 assert：Release 构建把它优化掉，判据里那句检查会静默消失
#include "cli/embedded_python.h"
#include "core/log_line.h"
#include "no_session_lender.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "registration/registration.h"

#include <cstdio>
#include <string>
#include <vector>

namespace {

int checks = 0;
int failures = 0;

void check(bool ok, const std::string &what) {
    checks++;
    std::printf("[%s] %s\n", ok ? " ok " : "FAIL", what.c_str());
    if (!ok)
        failures++;
}

const char kProbeData[] = "{\"probe\": \"answer_probe\", \"nested\": {\"n\": 7, \"flag\": true}}";

mmdm::Operator make_instrument(const char *name, mmdm::AnswerShape shape, const std::string &data) {
    mmdm::Operator op{name, {shape, mmdm::OperatorVisibility::Visible, mmdm::kWritesNothing}};
    op.summary = "acceptance instrument: the answer's data half, driven by its own criterion";
    op.set_the_implementation([name, data](const mmdm::Params &, mmdm::ReadingContext &) -> mmdm::OperatorResult {
        mmdm::OperatorResult result;
        result.log.push_back(mmdm::log_line(mmdm::LogLevel::Ok, std::string(name) + ": ran"));
        result.data_json = data;
        return result;
    });
    return op;
}

const char *shape_name(mmdm::AnswerShape shape) {
    switch (shape) {
    case mmdm::AnswerShape::None:
        return "none";
    case mmdm::AnswerShape::Text:
        return "text";
    case mmdm::AnswerShape::State:
        return "state";
    case mmdm::AnswerShape::RowModel:
        return "row_model";
    case mmdm::AnswerShape::Switches:
        return "switches";
    case mmdm::AnswerShape::Handles:
        return "handles";
    case mmdm::AnswerShape::Timeline:
        return "timeline";
    case mmdm::AnswerShape::Properties:
        return "properties";
    case mmdm::AnswerShape::Status:
        return "status";
    case mmdm::AnswerShape::Appearance:
        return "appearance";
    case mmdm::AnswerShape::Digest:
        return "digest";
    case mmdm::AnswerShape::ExportProgress:
        return "export_progress";
    }
    return "unknown";
}

std::string declared_table() {
    std::string out;
    for (const std::string &name : mmdm::Registry::instance().names()) {
        const mmdm::Operator *op = mmdm::Registry::instance().find(name);
        if (op == nullptr)
            continue;
        if (!out.empty())
            out += " ";
        out += name + "=" + shape_name(op->declaration.answer_shape);
    }
    return out;
}

bool has_line(const std::string &text, const std::string &wanted) {
    std::size_t at = 0;
    while (at <= text.size()) {
        std::size_t end = text.find('\n', at);
        if (end == std::string::npos)
            end = text.size();
        std::string line = text.substr(at, end - at);
        if (!line.empty() && line.back() == '\r')
            line.pop_back();
        if (line == wanted)
            return true;
        if (end == text.size())
            break;
        at = end + 1;
    }
    return false;
}

const char kScript[] = "import mmdm\n"
                       "probe = mmdm.invoke_operator('answer_probe')\n"
                       "print('KEYS', sorted(probe))\n"
                       "print('DATA_TYPE', type(probe['data']).__name__)\n"
                       "print('DATA_PROBE', probe['data']['probe'])\n"
                       "print('DATA_N', probe['data']['nested']['n'])\n"
                       "print('DATA_FLAG', probe['data']['nested']['flag'])\n"
                       "print('PLAIN', sorted(mmdm.invoke_operator('answer_probe_plain')))\n"
                       "print('UNDECLARED', sorted(mmdm.invoke_operator('answer_probe_undeclared')))\n"
                       "try:\n"
                       "    mmdm.invoke_operator('answer_probe_bad')\n"
                       "    print('BAD', 'no refusal at all')\n"
                       "except mmdm.ContextRefusedError as exc:\n"
                       "    print('BAD', exc.exit_code)\n"
                       "    print('WHY', str(exc))\n";

}

int main() {
    mmdm::install_the_operators_or_stop();
    check(mmdm::add_operator(make_instrument("answer_probe", mmdm::AnswerShape::Text, kProbeData)) &&
              mmdm::add_operator(
                  make_instrument("answer_probe_bad", mmdm::AnswerShape::Text, "not one JSON object at all")) &&
              mmdm::add_operator(make_instrument("answer_probe_undeclared", mmdm::AnswerShape::None, kProbeData)) &&
              mmdm::add_operator(make_instrument("answer_probe_plain", mmdm::AnswerShape::None, "")),
          "decl: this criterion's own entries are in the registry now");
    const mmdm::Operator *declaring = mmdm::Registry::instance().find("answer_probe");
    const mmdm::Operator *plain = mmdm::Registry::instance().find("answer_probe_undeclared");
    check(declaring != nullptr && declaring->declaration.answer_shape == mmdm::AnswerShape::Text,
          "decl: the entry whose answer carries data declares its shape on the operator itself");
    check(plain != nullptr && plain->declaration.answer_shape == mmdm::AnswerShape::None,
          "decl: an entry that declares no shape never hands the data half out");

    mmdm_test::NoSessionLender access;
    const mmdm::OperatorDoor::ScriptAccess the_access(access);
    mmdm::OperatorResult carried;
    mmdm::OperatorDoor::instance().call("answer_probe", {}, carried, access.borrow_writing_context("answer_probe"),
                                        access.the_landing_pad());
    const bool had_the_data = carried.data_json == kProbeData;
    mmdm::OperatorDoor::instance().call("answer_probe_plain", {}, carried,
                                        access.borrow_writing_context("answer_probe_plain"),
                                        access.the_landing_pad());
    check(had_the_data && carried.data_json.empty(),
          "decl: a call assigns the whole result (another entry leaves no stale data half behind)");

    check(!declared_table().empty(),
          "decl: every entry's answer shape is read off the registry (" + declared_table() + ")");
    mmdm::ScriptInterpreter interpreter;
    const mmdm::ScriptReport report = interpreter.run(kScript);
    check(report.ready && report.ran && report.traceback.empty(),
          "decl: the embedded interpreter ran the probe script cleanly (" +
              (report.problem.empty() ? std::string("no problem") : report.problem) + ") " + report.traceback);
    const std::string &text = report.text;
    check(has_line(text, "KEYS ['data', 'log', 'ok', 'operator']"),
          "decl: the answer that declares the data half carries exactly one more cell than before");
    check(has_line(text, "DATA_TYPE dict") && has_line(text, "DATA_PROBE answer_probe") && has_line(text, "DATA_N 7") &&
              has_line(text, "DATA_FLAG True"),
          "decl: that cell is the parsed object itself (its cells are indexable, not a text to parse again)");
    check(has_line(text, "PLAIN ['log', 'ok', 'operator']"),
          "decl: an entry that declares nothing keeps today's cells exactly (no key, no empty value)");
    check(has_line(text, "UNDECLARED ['log', 'ok', 'operator']"),
          "decl: the declaration decides, not the slot (a filled slot is not handed out without it)");
    // 那句拒绝只写在算子层那一处：挪窝不许改措辞，两个出口里任何一处自己再写一份都要红
    const std::string shared_sentence = mmdm::not_one_json_object_refusal("answer_probe_bad");
    check(has_line(text, "BAD 2") && has_line(text, "WHY " + shared_sentence),
          "decl: a declared answer whose text is not one JSON object is the same named refusal"
          " (ContextRefusedError, exit_code 2), and it is that one sentence word for word");
    std::printf("SENTENCE %s\n", shared_sentence.c_str());

    std::printf("%d/%d 检查通过\n", checks - failures, checks);
    return failures == 0 ? 0 : 1;
}
