//   节拍日程那一份**小读数**：名义节拍周期、它的毫秒文本、以及
//   "拍号 -> 到点时刻"那一串。
//
//   那三样事实的**唯一**出处是会话层：kBeatPeriodNs 住 session/timeline.h，nominal_beat_period_ms_text()
//   与 beat_due_ns() 住 session/timeline.cpp（钟与读数走的是同一个算式，这里不抄第二份）。
//   为什么这条算子的工厂也住会话这一侧（src/session）：src/session/CMakeLists.txt 让 mmdm_session 链
//   mmdm_eval —— 一个去调会话层符号的工厂如果住 src/eval，那条边就回过头来成了库循环。
//
//   为什么是**内部**算子（OperatorVisibility::Internal）：它是自检 / 验收器械（从前它是窗口探针那两行
//   [BEAT] 的读数），照样注册、照样可被点名调用，只是不进用户的清单。先例：
//   src/eval/ik_takeover_probe_operator.cpp 的那一行。判"这条读数对不对"的判据在
//   tests/test_15_timeline.py（它的期望值从定义来，不从这份实现现读）。
//
//   纯算式、不需要会话、**不写文件**：这是一条小读数，走答案的 data 那一半
//   （Operator::answer_carries_data）。入口那一侧写死的两个**展示格**不进口 —— 收多少拍、锚在哪一刻是
//   **调用方**的事实（条数与锚点由参数给），产品的事实只有上面那三样。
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

//   那三样事实的**唯一**出处就在隔壁那个头 / 那个实现（session/timeline.h / timeline.cpp）。
//   它们的命名空间叫 gui 是历史（那一批符号是从界面层搬进这个不链 Qt 的库里的），这里用同一份定义，
//   不抄第二份常量、也不抄第二份算式。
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

}  // namespace

Operator make_beat_schedule_operator() {
    Operator op;
    op.name = "beat_schedule";
    op.visibility = OperatorVisibility::Internal;   // 自检用的验收器械：注册、可点名调用，不进帮助与搜索
    op.summary =
        "the beat clock's own schedule arithmetic: the nominal beat period, its millisecond text, and the due"
        " instant of every ordinal (a pure calculation: no session, no window, no file)";
    op.params = {
        {"anchor_ns", true, true,
         "the instant the schedule starts from, in whole nanoseconds: the due time at ordinal 0 is exactly this",
         "", ParamType::Integer},
        {"ordinals", true, true,
         "how many beats the schedule covers: the due times of the ordinals 0..N are reported (N >= 0); the"
         " anchor and this bound are the caller's own facts, so they are parameters and not constants here",
         "", ParamType::Integer},
    };
    op.answer_carries_data = true;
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
        //   一条日程没有"负数拍"：那是调用方写错了，不是一个更小的日程（点名拒绝，什么都不做）。
        if (ordinals < 0) {
            result.refuse("--ordinals must not be negative (it is how many beats the schedule covers), got '" +
                          ordinals_param->second + "'");
            return result;
        }
        //   到点时刻是"锚 + 拍号 x 名义周期"：乘出来放不进 64 位就不是一条日程，而是一个溢出的数
        //   （静默回绕会把读数变成一个看不见的谎）。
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

}  // namespace mmdm

namespace {
const bool k_beat_schedule_registered = mmdm::add_operator(mmdm::make_beat_schedule_operator());
}  // namespace
