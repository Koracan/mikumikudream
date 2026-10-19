#include "io/json_writer.h"
#include "operators/registry.h"
#include "session/timeline.h"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <string>

namespace mmdm {
namespace {

using gui::beat_due_ns;
using gui::kBeatPeriodNs;
using gui::nominal_beat_period_ms_text;

bool parse_int(const std::string& text, long long& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

}

Operator make_beat_schedule_operator() {
    Operator op{"beat_schedule", {kWayExecute, false, true,
                                  OperatorVisibility::Internal}};
    op.summary =
        "the beat clock's own schedule arithmetic: the nominal beat period, its millisecond text, and the due"
        " instant of every ordinal (a pure calculation: no session, no window, no file)";
    op.params = {
        {"anchor_ns", true,
         "the instant the schedule starts from, in whole nanoseconds: the due time at ordinal 0 is exactly this",
         "", ParamType::Integer},
        {"ordinals", true,
         "how many beats the schedule covers: the due times of the ordinals 0..N are reported (N >= 0); the"
         " anchor and this bound are the caller's own facts, so they are parameters and not constants here",
         "", ParamType::Integer},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        const auto anchor_param = params.find("anchor_ns");
        const auto ordinals_param = params.find("ordinals");
        if (anchor_param == params.end() || anchor_param->second.empty()) {
            result.refuse("beat_schedule requires --anchor_ns <whole nanoseconds>");
            return result;
        }
        if (ordinals_param == params.end() || ordinals_param->second.empty()) {
            result.refuse("beat_schedule requires --ordinals <count>");
            return result;
        }
        long long anchor_ns = 0;
        long long ordinals = 0;
        if (!parse_int(anchor_param->second, anchor_ns)) {
            result.refuse("--anchor_ns must be a whole number of nanoseconds, got '" + anchor_param->second + "'");
            return result;
        }
        if (!parse_int(ordinals_param->second, ordinals)) {
            result.refuse("--ordinals must be a whole number, got '" + ordinals_param->second + "'");
            return result;
        }
        if (ordinals < 0) {
            result.refuse("--ordinals must not be negative (it is how many beats the schedule covers), got '" +
                          ordinals_param->second + "'");
            return result;
        }
        const long long room = (std::numeric_limits<long long>::max() - anchor_ns) / kBeatPeriodNs;
        if (anchor_ns > 0 && ordinals > room) {
            result.refuse("--anchor_ns " + anchor_param->second + " with --ordinals " + ordinals_param->second +
                          " overflows the whole nanoseconds a due instant is reported in");
            return result;
        }

        std::string dues;
        dues.reserve(static_cast<std::size_t>(ordinals + 1) * 24);
        for (long long ordinal = 0; ordinal <= ordinals; ordinal++) {
            if (ordinal != 0) dues += ",";
            dues += json::integer(beat_due_ns(anchor_ns, ordinal));
        }
        result.data_json = "{" + std::string(json::quote("anchor_ns")) + ":" + json::integer(anchor_ns) + "," +
                           json::quote("ordinals") + ":" + json::integer(ordinals) + "," +
                           json::quote("nominal_period_ns") + ":" +
                           json::integer(static_cast<long long>(kBeatPeriodNs)) + "," +
                           json::quote("interval_ms") + ":" + json::quote(nominal_beat_period_ms_text()) + "," +
                           json::quote("due_ns") + ":[" + dues + "]}";

        char summary[512];
        std::snprintf(summary, sizeof(summary),
                      "beat schedule: %lld due(s) from the anchor %lld ns, one nominal beat = %lld ns (%s ms)",
                      ordinals + 1, anchor_ns, static_cast<long long>(kBeatPeriodNs),
                      nominal_beat_period_ms_text().c_str());
        result.log.push_back(log_line(LogLevel::Ok, summary));
        return result;
    };
    return op;
}

}
