//   摘要算子：**本仓唯一**按请求去算内容摘要（那 64 位 sha256）的地方。
//
//   它自己**不喂字节**：三个作用域今天各自产值的代码住在 gui（整份编辑数据的口径在
//   TimelineSession::edit_digest_now，视口那一批在装配出来那一刻，某一帧在帧摘要里），算子层看不见
//   会话（interaction_context.h 那条规矩）。所以字节由宿主借进来的 DigestSources 交（接口住在那
//   一份里，实现住在 session/digest_sources.cpp）—— 照抄一遍喂法就是第二份定义，两处迟早会漂。
//
//   这个算子管的是**请求的形状**：
//     * 作用域取值是闭集（只认 session/content_digest.h 那一份符号，不认识的名字具名拒绝）；
//     * 上下文那三格是**钉子**：点名了就必须与会话说的一致，对不上就具名拒绝（静默用会话那一份
//       顶替，调用方会以为自己要的那一份真的被算出来了）；
//     * 交回来的必须真的是 sha256 的 64 位小写 hex，否则拒绝 —— 不许把一份不是摘要的东西
//       当成摘要发出去（"实现被摘掉"那种局面的出口是**红并点名**，不是一份空值）。
#include "session/content_digest.h"

#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <cstdlib>
#include <string>

namespace mmdm {
namespace {

//   "没点名"这一格的写法：空串与 "None" 都算（会话上那些动作沿用 keypose 的 None 约定）。
const std::string* present(const Params& params, const char* key) {
    const auto found = params.find(key);
    if (found == params.end()) return nullptr;
    if (found->second.empty() || found->second == "None") return nullptr;
    return &found->second;
}

bool parse_whole(const std::string& text, int* out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long value = std::strtol(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    if (value < 0 || value > 0x7fffffffL) return false;
    *out = static_cast<int>(value);
    return true;
}

std::string frame_text_of(int frame) {
    return frame < 0 ? std::string("(no frame has been evaluated yet)") : std::to_string(frame);
}

bool is_sha256_hex(const std::string& text) {
    if (text.size() != 64) return false;
    for (const char c : text) {
        const bool digit = c >= '0' && c <= '9';
        const bool letter = c >= 'a' && c <= 'f';
        if (!digit && !letter) return false;
    }
    return true;
}

OperatorResult fail(const std::string& text) {
    OperatorResult result;
    result.ok = false;
    result.log.push_back(log_line(LogLevel::Fail, text));
    return result;
}

//   上下文那三格：点名了就是钉子。对不上时那句话说出**两边**的值与下一步该做什么。
std::string pin_problem(const std::string& what, const std::string& asked, const std::string& said) {
    return "refusing: " + what + " says " + asked + " but this session says " + said +
           " - the digest of a request is always the digest of the bytes THIS session is on"
           " (the frame, the start frame and the preview are what those bytes are made of), so ask for the"
           " session's own value or make the session be the one you mean first (session set_frame /"
           " set_preview); nothing was computed";
}

OperatorResult run_content_digest_invoke(const Params& params, InteractionContext& ctx) {
    const std::string op = kContentDigestOperatorName;
    DigestSources* sources = ctx.digest_sources;
    if (sources == nullptr) {
        return fail(op + ": refusing: this front end drives no session, so there are no bytes to digest"
                    " (the interactive context carries no digest sources); nothing was computed. A content"
                    " digest is only ever produced by this operator, and only for the bytes of a session"
                    " that is there");
    }
    const std::string* scope = present(params, "scope");
    if (scope == nullptr) {
        return fail(op + ": refusing: --scope is required and it names which bytes to digest (it declares: " +
                    digest_scope_names_text(" / ") + "); nothing was computed");
    }
    const int slot = digest_scope_slot(*scope);
    if (slot < 0) {
        return fail(op + ": refusing: '" + *scope + "' is not one of the scopes this operator digests"
                    " (--scope declares: " + digest_scope_names_text(" / ") +
                    ") - an unknown name is refused by name rather than guessed; nothing was computed");
    }
    const std::string scope_name = digest_scope_decls()[static_cast<std::size_t>(slot)].name;

    const std::string* frame_arg = present(params, "frame");
    const std::string* start_arg = present(params, "start_frame");
    const std::string* preview_arg = present(params, "preview");

    const int current_frame = sources->current_frame();
    int frame = current_frame;
    if (frame_arg != nullptr) {
        if (!parse_whole(*frame_arg, &frame)) {
            return fail(op + ": refusing: --frame must be a whole number of a frame (got '" + *frame_arg +
                        "'); nothing was computed");
        }
        if (frame != current_frame) {
            return fail(op + ": " + pin_problem("--frame", *frame_arg, frame_text_of(current_frame)));
        }
    }
    if (start_arg != nullptr) {
        int start_frame = 0;
        if (!parse_whole(*start_arg, &start_frame)) {
            return fail(op + ": refusing: --start_frame must be a whole number of a frame (got '" + *start_arg +
                        "'); nothing was computed");
        }
        if (start_frame != sources->start_frame()) {
            return fail(op + ": " +
                        pin_problem("--start_frame", *start_arg, std::to_string(sources->start_frame())));
        }
    }
    if (preview_arg != nullptr && *preview_arg != sources->preview()) {
        return fail(op + ": " + pin_problem("--preview", *preview_arg, sources->preview()));
    }

    std::string hex;
    std::string problem;
    const bool computed = slot == 0 ? sources->edit_data(&hex, &problem)
                          : slot == 1 ? sources->viewport_batch(&hex, &problem)
                                      : sources->one_frame(frame, &hex, &problem);
    if (!computed) {
        return fail(op + ": the " + scope_name + " digest cannot be computed" +
                    (problem.empty() ? std::string() : (": " + problem)) + "; nothing was computed");
    }
    if (!is_sha256_hex(hex)) {
        return fail(op + ": the digest sources handed back something that is not a sha256 hex value for the"
                    " scope '" + scope_name + "' (" + (hex.empty() ? std::string("an empty value") : hex) +
                    ") - a value that is not a 64 digit lowercase sha256 is not a content digest, so it is"
                    " refused instead of being handed out");
    }

    OperatorResult result;
    result.log.push_back(log_line(LogLevel::Ok,
                                  op + ": scope=" + scope_name + " value=" + hex + " (computed because this"
                                  " request names it; the 64 hex digits are the sha256 of the bytes of that"
                                  " scope, fed in exactly the order that scope has always been fed in)"));
    return result;
}

}  // namespace

Operator make_content_digest_operator() {
    Operator op{kContentDigestOperatorName, {kWayInvoke, /*writes_edit_data=*/false,
                                             /*answer_carries_data=*/false, OperatorVisibility::Visible}};
    op.summary =
        "compute the content digest (sha256, 64 hex digits) of the bytes of one scope of this session;"
        " the only place in this repository that computes a content digest on request";
    //   声明写在工厂里（"我接受哪几个参数"是算子的事实）。scope 那一格的合法取值逐个来自
    //   digest_scope_decls() —— 与实现认作用域、与会话上那些动作的声明表里那一格读的是同一份符号。
    //   适用域：这一条只有交互那条路（下面那句注释解释了 execute 为什么故意留空），所以每个参数都是
    //   它 —— 四个参数全在这条路上被履行（三个钉子也是：点名了就必须与会话说的一致）。
    op.params = {
        {"scope", true, true, digest_scope_help_text(), "", ParamType::Text, kWayInvoke},
        {"frame", false, true,
         "the frame this digest is about, as a whole number, or left out (or None) for the frame the session"
         " stands on. It is a pin: a frame this session does not stand on is refused by name (a digest is"
         " always the digest of the bytes the session is on)", "", ParamType::Integer, kWayInvoke},
        {"start_frame", false, true,
         "the start frame this digest is about, as a whole number, or left out (or None) for this session's"
         " own start frame. It is a pin: a different one is refused by name (the world of a frame is replayed"
         " FROM the start frame, so the two are not the same bytes)", "", ParamType::Integer, kWayInvoke},
        {"preview", false, true,
         "the preview this digest is about, spelled the way this session spells it (the two names the"
         " preview switch's declaration carries), or left out (or None) for the preview this session is in."
         " It is a pin: the other one is refused by name (the two advance the world differently, so the"
         " bytes behind this digest differ)", "", ParamType::Text, kWayInvoke},
    };
    //   要一个会话：三个作用域的字节都住在会话里。无头那一条路**故意不声明** ⇒ CLI 上得到 rc=3
    //（这个前端没有这条入口），而不是一份看起来成功的空摘要。
    op.context_requirements = kNeedsSession;
    op.invoke = [](const Params& params, InteractionContext& ctx) {
        return run_content_digest_invoke(params, ctx);
    };
    return op;
}

}  // namespace mmdm
