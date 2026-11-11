#include "fixtures/fixtures_operator.h"

#include "core/__TO_REMOVE_operator_call.h"
#include "core/app_paths.h"
#include "core/log_line.h"
#include "fixtures/dsl/spec_write.h"
#include "operators/operator_call.h"

#include <string>

namespace mmdm {
namespace fixtures {

Operator make_generate_fixtures_operator() {
    Operator op{"generate_fixtures", {AnswerShape::None, OperatorVisibility::Internal, kWritesNothing}};
    op.summary = "write the samples a spec directory declares: <id>.pmx and <id>.vmd for every .spec file";
    op.params = {OperatorParam{"output-dir", true, "directory to write the samples into (created if it does not exist)",
                               "", ParamType::Text},
                 OperatorParam{"spec-dir", false,
                               "directory of .spec files (default: <exe dir>/fixtures/specs, next to the executable)",
                               "", ParamType::Text}};
    op.set_the_implementation([](const Params &params, const ReadingContext &) -> OperatorResult {
        OperatorResult result;
        const std::string output_dir = params.at("output-dir");
        const auto named = params.find("spec-dir");
        if (named != params.end()) {
            dsl::generate_from_spec_dir(named->second, output_dir, result);
            return result;
        }
        const std::string spec_dir = dsl::default_spec_dir();
        if (!directory_exists(spec_dir)) {
            result.log.push_back(
                log_line(LogLevel::Fail,
                         "no spec dir: " + spec_dir +
                             " is where this operator reads the .spec files when --spec-dir is absent (it sits next to "
                             "the executable), and there is no such directory -- put the spec texts there, or name "
                             "another directory with --spec-dir"));
            result.ok = false;
            return result;
        }
        dsl::generate_from_spec_dir(spec_dir, output_dir, result);
        return result;
    });
    return op;
}

}
}
