#include "operators/content_digest_operator.h"

#include "session/content_digest.h"
#include "core/log_line.h"

#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <cstdlib>
#include <string>

namespace mmdm {
namespace session {
namespace {

const std::string *present(const Params &params, const char *key) {
    const auto found = params.find(key);
    if (found == params.end())
        return nullptr;
    if (found->second.empty() || found->second == "None")
        return nullptr;
    return &found->second;
}

bool parse_whole(const std::string &text, int *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long value = std::strtol(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    if (value < 0 || value > 0x7fffffffL)
        return false;
    *out = static_cast<int>(value);
    return true;
}

std::string frame_text_of(int frame) {
    return frame < 0 ? std::string("(no frame has been evaluated yet)") : std::to_string(frame);
}

bool is_sha256_hex(const std::string &text) {
    if (text.size() != 64)
        return false;
    for (const char c : text) {
        const bool digit = c >= '0' && c <= '9';
        const bool letter = c >= 'a' && c <= 'f';
        if (!digit && !letter)
            return false;
    }
    return true;
}

OperatorResult fail(const std::string &text) {
    OperatorResult result;
    result.ok = false;
    result.log.push_back(log_line(LogLevel::Fail, text));
    return result;
}

std::string pin_problem(const std::string &what, const std::string &asked, const std::string &said) {
    return "refusing: " + what + " says " + asked + " but this session says " + said +
           " - the digest of a request is always the digest of the bytes THIS session is on"
           " (the frame, the start frame and the preview are what those bytes are made of), so ask for the"
           " session's own value or make the session be the one you mean first (session set_frame /"
           " set_preview); nothing was computed";
}

} // namespace

OperatorResult run_the_content_digest(const Params &params, const ReadingContext &ctx) {
    const std::string op = kContentDigestOperatorName;
    DigestSources *sources = ctx.digest_sources;
    if (sources == nullptr) {
        return fail(op + ": refusing: this front end drives no session, so there are no bytes to digest"
                         " (the interactive context carries no digest sources); nothing was computed. A content"
                         " digest is only ever produced by this operator, and only for the bytes of a session"
                         " that is there");
    }
    const std::string *scope = present(params, "scope");
    if (scope == nullptr) {
        return fail(op + ": refusing: --scope is required and it names which bytes to digest (it declares: " +
                    digest_scope_names_text(" / ") + "); nothing was computed");
    }
    const int slot = digest_scope_slot(*scope);
    if (slot < 0) {
        return fail(op + ": refusing: '" + *scope +
                    "' is not one of the scopes this operator digests"
                    " (--scope declares: " +
                    digest_scope_names_text(" / ") +
                    ") - an unknown name is refused by name rather than guessed; nothing was computed");
    }
    const std::string scope_name = digest_scope_decls()[static_cast<std::size_t>(slot)].name;

    const std::string *frame_arg = present(params, "frame");
    const std::string *start_arg = present(params, "start_frame");
    const std::string *preview_arg = present(params, "preview");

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
            return fail(op + ": " + pin_problem("--start_frame", *start_arg, std::to_string(sources->start_frame())));
        }
    }
    if (preview_arg != nullptr && *preview_arg != sources->preview()) {
        return fail(op + ": " + pin_problem("--preview", *preview_arg, sources->preview()));
    }

    std::string hex;
    std::string problem;
    const bool computed = slot == 0   ? sources->edit_data(&hex, &problem)
                          : slot == 1 ? sources->viewport_batch(&hex, &problem)
                                      : sources->one_frame(frame, &hex, &problem);
    if (!computed) {
        return fail(op + ": the " + scope_name + " digest cannot be computed" +
                    (problem.empty() ? std::string() : (": " + problem)) + "; nothing was computed");
    }
    if (!is_sha256_hex(hex)) {
        return fail(op +
                    ": the digest sources handed back something that is not a sha256 hex value for the"
                    " scope '" +
                    scope_name + "' (" + (hex.empty() ? std::string("an empty value") : hex) +
                    ") - a value that is not a 64 digit lowercase sha256 is not a content digest, so it is"
                    " refused instead of being handed out");
    }

    OperatorResult result;
    result.log.push_back(
        log_line(LogLevel::Ok, op + ": scope=" + scope_name + " value=" + hex +
                                   " (named by this"
                                   " request; the 64 hex digits are the sha256 of the bytes of that scope, fed"
                                   " in exactly the order that scope has always been fed in, and the edit-data"
                                   " scope answers a version this session has already digested without"
                                   " computing it again)"));
    return result;
}

Operator make_content_digest_operator() {
    Operator op{kContentDigestOperatorName, {AnswerShape::None, OperatorVisibility::Visible, kWritesNothing}};
    op.summary = "compute the content digest (sha256, 64 hex digits) of the bytes of one scope of this session;"
                 " the only place in this repository that computes a content digest on request";
    op.params = {
        {"scope", true, digest_scope_help_text(), "", ParamType::Text},
        {"frame", false,
         "the frame this digest is about, as a whole number, or left out (or None) for the frame the session"
         " stands on. It is a pin: a frame this session does not stand on is refused by name (a digest is"
         " always the digest of the bytes the session is on)",
         "", ParamType::Integer},
        {"start_frame", false,
         "the start frame this digest is about, as a whole number, or left out (or None) for this session's"
         " own start frame. It is a pin: a different one is refused by name (the world of a frame is replayed"
         " FROM the start frame, so the two are not the same bytes)",
         "", ParamType::Integer},
        {"preview", false,
         "the preview this digest is about, spelled the way this session spells it (the two names the"
         " preview switch's declaration carries), or left out (or None) for the preview this session is in."
         " It is a pin: the other one is refused by name (the two advance the world differently, so the"
         " bytes behind this digest differ)",
         "", ParamType::Text},
    };
    op.set_the_implementation(
        [](const Params &params, const ReadingContext &ctx) { return run_the_content_digest(params, ctx); });
    return op;
}

} // namespace session
}
