#include "operators/digest_family.h"

#include "core/switch.h"
#include "io/text_builder.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The scopes a call may ask the digest of, in one table: a name that is not on it is refused by name rather than
//   guessed, and the same table spells the parameter's closed set and the refusal that lists it.
enum class ScopeReport { EditData, ViewportBatch, Frame };

struct ADigestScope {
    const char *name;
    const char *help;
    ScopeReport scope;
};

const std::vector<ADigestScope> &scopes_of_digest() {
    static const std::vector<ADigestScope> table = {
        {"edit_data",
         "the whole edit data of this session: every model's source bytes, vertices, indices, morphs, bones and"
         " motion keys, and the scene camera track",
         ScopeReport::EditData},
        {"viewport_batch",
         "the batch of bytes the viewport would upload: the still mesh of every instance, followed by this beat's"
         " bone matrix stream and morph weights",
         ScopeReport::ViewportBatch},
        {"frame",
         "one frame: the bones, the vertices and the normals skinned from that frame's bone stream, the pose channel,"
         " and the digest those six are combined into",
         ScopeReport::Frame},
    };
    return table;
}

std::string names_of_scopes(std::string_view separator) {
    io::TextBuilder out;
    for (std::size_t at = 0; at < scopes_of_digest().size(); at++) {
        if (at != 0)
            out.literal(separator);
        out.literal(scopes_of_digest()[at].name);
    }
    return out.take();
}

//   The previews a call may pin the digest to, beside the reserved word that means the call left the pin out.
enum class PreviewPin { Export, RealTime, None, kCount };

const char *const kPreviewPinNames[] = {session::kPreviewExport, session::kPreviewRealTime, reserved_none_text()};
static_assert(std::size(kPreviewPinNames) == static_cast<std::size_t>(PreviewPin::kCount));

bool preview_pin_from(std::string_view text, PreviewPin *out) {
    for (std::size_t at = 0; at < static_cast<std::size_t>(PreviewPin::kCount); at++) {
        if (text != kPreviewPinNames[at])
            continue;
        *out = static_cast<PreviewPin>(at);
        return true;
    }
    return false;
}

bool a_pinned_preview_is_this_sessions(const session::View &view, std::string_view pinned) {
    if (pinned.empty())
        return true;
    PreviewPin named = PreviewPin::None;
    if (!preview_pin_from(pinned, &named))
        return false;
    if (named == PreviewPin::None)
        return true;
    PreviewPin standing = PreviewPin::None;
    return preview_pin_from(view.preview(), &standing) && named == standing;
}

std::string preview_pins(std::string_view separator) {
    io::TextBuilder out;
    for (std::size_t at = 0; at < static_cast<std::size_t>(PreviewPin::kCount); at++) {
        if (at != 0)
            out.literal(separator);
        out.literal(kPreviewPinNames[at]);
    }
    return out.take();
}

std::string help_of_scopes() {
    io::TextBuilder out;
    out.literal("which bytes of this session to digest (a content digest is sha256, 64 hex digits, and the edit_data"
                " scope answers this version's identity instead - 64 hex digits that are not sha256; the values are a"
                " closed set: ")
        .literal(names_of_scopes(" / "))
        .literal("). ");
    for (const ADigestScope &scope : scopes_of_digest())
        out.literal(scope.name).literal(" = ").literal(scope.help).literal(". ");
    out.literal("A name outside that set is refused by name rather than guessed");
    return out.take();
}

bool scope_this_call_names(const std::string &name, ScopeReport *scope) {
    for (const ADigestScope &one : scopes_of_digest()) {
        if (name != one.name)
            continue;
        *scope = one.scope;
        return true;
    }
    return false;
}

//   A text parameter this call pinned: one that is there and says something. An empty value and the reserved word for
//   "nothing" both mean the call left the pin out, and then the session's own cell is what the answer is about.
bool a_pinned_text(const Params &params, const char *name, std::string *out) {
    const std::string_view text = param_text(params, name);
    if (text.empty() || text == reserved_none_text())
        return false;
    *out = text;
    return true;
}

//   A number this call pinned: naming it at all is the pin, because a number has no word for "nothing".
bool a_pinned_number(const Params &params, const char *name, long long *out) {
    if (!param_named(params, name))
        return false;
    *out = param_integer(params, name);
    return true;
}

bool a_sha256_shape(const std::string &text) {
    if (text.size() != 64)
        return false;
    for (const char digit : text) {
        const bool number = digit >= '0' && digit <= '9';
        const bool letter = digit >= 'a' && digit <= 'f';
        if (!number && !letter)
            return false;
    }
    return true;
}

io::TextBuilder &pin_refused(io::TextBuilder &why) {
    return why.literal(" - the digest of a request is always the digest of the bytes this session is on (the frame,"
                       " the start frame and the preview are what those bytes are made of), so ask for the session's"
                       " own value or make the session be the one you mean first; nothing was computed");
}

//   One scope of the three values reduced to its 64 hex digits. The edit data's digest is the identity the value was
//   built with, so naming that scope computes nothing and answers a version that is already this one. The two scopes
//   whose bytes are what an assembly or an evaluation produces are refused here: this layer holds the three values
//   and nothing else, so it has no picture to weigh and no frame to skin.
struct BytesOfOneScope {
    std::string value;
    std::string problem;
};

BytesOfOneScope bytes_of_one_scope(ScopeReport scope, const EditData &edit) {
    BytesOfOneScope out;
    switch (scope) {
    case ScopeReport::EditData:
        out.value = edit.identity().hex();
        return out;
    case ScopeReport::ViewportBatch:
        out.problem = "the batch of bytes the viewport would upload is what an assembly of the picture produces, and"
                      " this layer assembles nothing";
        return out;
    case ScopeReport::Frame:
        out.problem = "the bytes of one frame are what an evaluation of that frame produces, and this layer holds no"
                      " evaluated frame";
        return out;
    }
    return out;
}

//   One digest's cells: the scope of this session's bytes it was taken over, the digest itself and the frame it is
//   about (-1 when the scope is the edit data, which is no frame).
struct DigestCells {
    std::string scope;
    std::string value;
    int frame = -1;
};

//   The timeline's cells: the start frame the document's own cell carries, the frame rate, and the last frame the
//   keys of every motion and of the camera track reach, beside the camera track itself.
struct TimelineCells {
    int start_frame = 0;
    int fps = 0;
    int max_key_frame = 0;
    std::size_t camera_keys = 0;
    int camera_end = -1;
};

void write_digest_data(OperatorData &data, const DigestCells &cells) {
    data.key("scope").text(cells.scope);
    data.key("value").text(cells.value);
    data.key("frame").integer(cells.frame);
}

void write_timeline_data(OperatorData &data, const TimelineCells &cells) {
    data.key("start_frame").integer(cells.start_frame);
    data.key("fps").integer(cells.fps);
    data.key("max_key_frame").integer(cells.max_key_frame);
    data.key("camera_keys").integer(static_cast<long long>(cells.camera_keys));
    data.key("camera_end").integer(cells.camera_end);
}

//   One call's digest answer, filled once and said by the one digest reading.
struct DigestOfACall {
    DigestCells cells;
    bool ok = true;
    std::string refusal;
};

DigestOfACall digest_of_a_call(const Params &params, const EditData &edit, const session::View &view) {
    DigestOfACall out;
    const std::string op = "digest";
    std::string named;
    if (!a_pinned_text(params, "scope", &named)) {
        out.ok = false;
        out.refusal = io::TextBuilder()
                          .literal(op)
                          .literal(": refusing: --scope is required and it names which bytes to digest (it declares: ")
                          .literal(names_of_scopes(" / "))
                          .literal("); nothing was computed")
                          .take();
        return out;
    }
    ScopeReport scope = ScopeReport::EditData;
    if (!scope_this_call_names(named, &scope)) {
        out.ok = false;
        out.refusal = io::TextBuilder()
                          .literal(op)
                          .literal(": refusing: '")
                          .literal(named)
                          .literal("' is not one of the scopes this operator digests (--scope declares: ")
                          .literal(names_of_scopes(" / "))
                          .literal(") - an unknown name is refused by name rather than guessed; nothing was computed")
                          .take();
        return out;
    }
    const int standing = display_frame(edit, view);
    long long pin = 0;
    if (a_pinned_number(params, "frame", &pin) && pin != standing) {
        io::TextBuilder why;
        why.literal(op).literal(": refusing: --frame says ").integer(pin).literal(" but this session says ");
        if (standing < 0)
            why.literal("(no frame has been evaluated yet)");
        else
            why.integer(standing);
        out.ok = false;
        out.refusal = pin_refused(why).take();
        return out;
    }
    if (a_pinned_number(params, "start_frame", &pin) && pin != static_cast<long long>(edit.start_frame())) {
        io::TextBuilder why;
        why.literal(op)
            .literal(": refusing: --start_frame says ")
            .integer(pin)
            .literal(" but this session says ")
            .integer(edit.start_frame());
        out.ok = false;
        out.refusal = pin_refused(why).take();
        return out;
    }
    const std::string_view pinned_preview = param_text(params, "preview");
    if (!a_pinned_preview_is_this_sessions(view, pinned_preview)) {
        io::TextBuilder why;
        why.literal(op)
            .literal(": refusing: --preview says ")
            .literal(pinned_preview)
            .literal(" but this session says ")
            .literal(view.preview());
        out.ok = false;
        out.refusal = pin_refused(why).take();
        return out;
    }
    const BytesOfOneScope bytes = bytes_of_one_scope(scope, edit);
    if (!bytes.problem.empty()) {
        out.ok = false;
        out.refusal = io::TextBuilder()
                          .literal(op)
                          .literal(": the ")
                          .literal(named)
                          .literal(" digest cannot be computed (")
                          .literal(bytes.problem)
                          .literal("); nothing was computed")
                          .take();
        return out;
    }
    if (!a_sha256_shape(bytes.value)) {
        io::TextBuilder why;
        why.literal(op)
            .literal(": the digest sources handed back something that is not a 64 digit lowercase hex value for the"
                     " scope '")
            .literal(named)
            .literal("' (");
        if (bytes.value.empty())
            why.literal("an empty value");
        else
            why.literal(bytes.value);
        why.literal(") - a value that is not 64 lowercase hex digits is not a digest this operator hands out, so it is"
                    " refused instead of being handed out");
        out.ok = false;
        out.refusal = why.take();
        return out;
    }
    out.cells.scope = named;
    out.cells.value = bytes.value;
    if (scope != ScopeReport::EditData)
        out.cells.frame = standing;
    return out;
}

Answer an_answer_of_digest(const DigestOfACall &computed, OperatorData data) {
    Answer answer;
    if (!computed.ok) {
        answer.refuse(computed.refusal);
        return answer;
    }
    write_digest_data(data, computed.cells);
    return answer;
}

//   The reading-shaped face of the content digest: the scope, the value and the frame of it.
Answer digest(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
              const session::EditStack &) {
    return an_answer_of_digest(digest_of_a_call(params, edit, view), data);
}

//   The timeline itself: the start frame and the frame rate the document's own cell carries, the last frame the keys
//   of every motion and of the camera track reach, and the track beside it. Nothing here assembles a picture or moves
//   the cursor.
Answer timeline(const Params &, OperatorData data, const EditData &edit, const session::View &,
                const session::EditStack &) {
    const TimelineValue &timeline_value = edit.project().timeline();
    TimelineCells cells;
    cells.start_frame = static_cast<int>(timeline_value.start_frame());
    cells.fps = timeline_value.fps();
    cells.max_key_frame = static_cast<int>(max_key_frame(edit));
    cells.camera_keys = camera_keys(edit);
    cells.camera_end = cells.camera_keys == 0 ? -1 : static_cast<int>(camera_track_end(edit));
    write_timeline_data(data, cells);
    Answer answer;
    return answer;
}

//   The face and the form are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_implementation<decltype(&digest)>.empty());
static_assert(writes_of_implementation<decltype(&timeline)>.empty());
static_assert(!touches_state_of_implementation<decltype(&digest)>);
static_assert(!touches_state_of_implementation<decltype(&timeline)>);

template <class Implementation>
Operator a_digest_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_implementation(run);
    return op;
}

//   The digest declares four parameters: the scope, and the three cells a request may pin the answer to.
std::vector<OperatorParam> params_of_a_digest() {
    std::vector<OperatorParam> params;
    params.push_back(OperatorParam{"scope", true, help_of_scopes(), names_of_scopes(","), ParamType::Text});
    params.push_back(OperatorParam{"frame", false,
                                   "the frame this digest is about, as a whole number, or left out for the frame this"
                                   " session stands on. It is a pin: a frame this session does not stand on is"
                                   " refused by name (a digest is always the digest of the bytes this session is on)",
                                   "", ParamType::Integer});
    params.push_back(OperatorParam{"start_frame", false,
                                   "the start frame this digest is about, as a whole number, or left out for this"
                                   " session's own start frame. It is a pin: a different one is refused by name (a"
                                   " frame's world is replayed from the start frame, so the two are not the same"
                                   " bytes)",
                                   "", ParamType::Integer});
    params.push_back(OperatorParam{"preview", false,
                                   "the preview this digest is about, spelled the way this session spells it, or left"
                                   " out for the preview this session is in. It is a pin: the other one is refused by"
                                   " name (the two advance the world differently, so the bytes behind the digest"
                                   " differ)",
                                   preview_pins(","), ParamType::Text});
    return params;
}

}

void register_digest_family() {
    Operator digest_op = a_digest_reading("digest", OperatorVisibility::Visible, digest);
    digest_op.summary =
        "the digest of one scope of this session: the edit data, the batch of bytes the viewport would"
        " upload, or one frame of it. Two of the scopes are content digests (sha256, 64 hex digits); the"
        " edit-data scope answers this version's identity instead, 64 hex digits that are not sha256."
        " The answer names the scope, the 64 hex digits and the frame it is about; a request that pins a"
        " frame, a start frame or a preview to something this session is not on is refused by name";
    digest_op.params = params_of_a_digest();
    digest_op.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_digest_data(data, DigestCells{});
    };
    add_operator(digest_op);

    Operator timeline_op = a_digest_reading("timeline", OperatorVisibility::Visible, timeline);
    timeline_op.summary =
        "the timeline this session holds, read now: where it starts, how fast it runs, and the last frame"
        " the keys reach (the right edge the time view is drawn to), beside the camera track (how many"
        " keys it holds and where the last one stands). The last frame is derived from the keys of every"
        " motion and of the camera track and is never earlier than the start frame";
    timeline_op.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_timeline_data(data, TimelineCells{});
    };
    add_operator(timeline_op);
}

}
}
