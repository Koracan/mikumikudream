#include "operators/digest_family.h"

#include "core/switch.h"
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

const std::vector<ADigestScope> &scopes_of_the_digest() {
    static const std::vector<ADigestScope> table = {
        {"edit_data",
         "the whole edit data of this session: every model's source bytes, vertices, indices, morphs, bones and"
         " motion keys, the scene camera track, and the IK constraint graph slot",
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

std::string names_of_the_scopes(const char *separator) {
    std::string out;
    for (const ADigestScope &scope : scopes_of_the_digest()) {
        if (!out.empty())
            out += separator;
        out += scope.name;
    }
    return out;
}

std::string help_of_the_scopes() {
    std::string out = "which bytes of this session to digest (a content digest is sha256, 64 hex digits, and the"
                      " edit_data scope answers this version's identity instead - 64 hex digits that are not sha256;"
                      " the values are a closed set: " +
                      names_of_the_scopes(" / ") + "). ";
    for (const ADigestScope &scope : scopes_of_the_digest())
        out += std::string(scope.name) + " = " + scope.help + ". ";
    return out + "A name outside that set is refused by name rather than guessed";
}

bool scope_this_call_names(const std::string &name, ScopeReport *scope) {
    for (const ADigestScope &one : scopes_of_the_digest()) {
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

std::string frame_text_of(int frame) {
    return frame < 0 ? std::string("(no frame has been evaluated yet)") : std::to_string(frame);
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

std::string pin_problem(const std::string &what, const std::string &asked, const std::string &said) {
    return "refusing: " + what + " says " + asked + " but this session says " + said +
           " - the digest of a request is always the digest of the bytes this session is on (the frame, the start"
           " frame and the preview are what those bytes are made of), so ask for the session's own value or make the"
           " session be the one you mean first; nothing was computed";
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

//   The timeline's cells: the span the document's own cell carries and the end derived from the keys of every motion
//   and the camera track, beside the camera track itself.
struct TimelineCells {
    int start_frame = 0;
    int end_frame = 0;
    int fps = 0;
    bool end_pinned = false;
    int pinned_end = 0;
    std::size_t camera_keys = 0;
    int camera_end = -1;
};

void write_the_digest_data(OperatorData &data, const DigestCells &cells) {
    data.key("scope").text(cells.scope);
    data.key("value").text(cells.value);
    data.key("frame").integer(cells.frame);
}

void write_the_timeline_data(OperatorData &data, const TimelineCells &cells) {
    data.key("start_frame").integer(cells.start_frame);
    data.key("end_frame").integer(cells.end_frame);
    data.key("fps").integer(cells.fps);
    data.key("end_pinned").truth(cells.end_pinned);
    data.key("pinned_end").integer(cells.pinned_end);
    data.key("camera_keys").integer(static_cast<long long>(cells.camera_keys));
    data.key("camera_end").integer(cells.camera_end);
}

//   One call's digest answer, filled once and said by both names this family answers to.
struct DigestOfACall {
    DigestCells cells;
    bool ok = true;
    std::string refusal;
};

DigestOfACall digest_of_a_call(const Params &params, const EditData &edit, const session::View &view) {
    DigestOfACall out;
    //   The refusal names the operator the digest is computed by, not the name this call came in on: one implementation
    //   answers both, and a line that named whichever name was asked would be two sources for one sentence.
    const std::string op = "content_digest";
    std::string named;
    if (!a_pinned_text(params, "scope", &named)) {
        out.ok = false;
        out.refusal = op + ": refusing: --scope is required and it names which bytes to digest (it declares: " +
                      names_of_the_scopes(" / ") + "); nothing was computed";
        return out;
    }
    ScopeReport scope = ScopeReport::EditData;
    if (!scope_this_call_names(named, &scope)) {
        out.ok = false;
        out.refusal =
            op + ": refusing: '" + named +
            "' is not one of the scopes this operator digests (--scope declares: " + names_of_the_scopes(" / ") +
            ") - an unknown name is refused by name rather than guessed; nothing was computed";
        return out;
    }
    const int standing = display_frame(edit, view);
    long long pin = 0;
    if (a_pinned_number(params, "frame", &pin) && pin != standing) {
        out.ok = false;
        out.refusal = op + ": " + pin_problem("--frame", std::to_string(pin), frame_text_of(standing));
        return out;
    }
    if (a_pinned_number(params, "start_frame", &pin) && pin != static_cast<long long>(edit.start_frame())) {
        out.ok = false;
        out.refusal = op + ": " + pin_problem("--start_frame", std::to_string(pin), std::to_string(edit.start_frame()));
        return out;
    }
    std::string pinned_preview;
    if (a_pinned_text(params, "preview", &pinned_preview) && pinned_preview != view.preview()) {
        out.ok = false;
        out.refusal = op + ": " + pin_problem("--preview", pinned_preview, view.preview());
        return out;
    }
    const BytesOfOneScope bytes = bytes_of_one_scope(scope, edit);
    if (!bytes.problem.empty()) {
        out.ok = false;
        out.refusal =
            op + ": the " + named + " digest cannot be computed (" + bytes.problem + "); nothing was computed";
        return out;
    }
    if (!a_sha256_shape(bytes.value)) {
        out.ok = false;
        out.refusal = op +
                      ": the digest sources handed back something that is not a 64 digit lowercase hex value"
                      " for the scope '" +
                      named + "' (" + (bytes.value.empty() ? std::string("an empty value") : bytes.value) +
                      ") - a value that is not 64 lowercase hex digits is not a digest this operator hands out, so it"
                      " is refused instead of being handed out";
        return out;
    }
    out.cells.scope = named;
    out.cells.value = bytes.value;
    if (scope != ScopeReport::EditData)
        out.cells.frame = standing;
    return out;
}

Answer an_answer_of_the_digest(const DigestOfACall &computed, OperatorData data) {
    Answer answer;
    if (!computed.ok) {
        answer.refuse(computed.refusal);
        return answer;
    }
    write_the_digest_data(data, computed.cells);
    return answer;
}

//   The reading-shaped face of the content digest: the scope, the value and the frame of it.
Answer digest(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
              const session::EditStack &) {
    return an_answer_of_the_digest(digest_of_a_call(params, edit, view), data);
}

//   The operator's own face: one scope's bytes reduced to 64 hex digits.
Answer content_digest(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                      const session::EditStack &) {
    return an_answer_of_the_digest(digest_of_a_call(params, edit, view), data);
}

//   The timeline itself: the span the document's own cell carries, the end derived from the keys of every motion and
//   the camera track, and the track beside it. Nothing here assembles a picture or moves the cursor.
Answer timeline(const Params &, OperatorData data, const EditData &edit, const session::View &,
                const session::EditStack &) {
    const TimelineValue &timeline_value = edit.project().timeline();
    TimelineCells cells;
    cells.start_frame = static_cast<int>(edit.start_frame());
    cells.end_frame = static_cast<int>(end_of_the_timeline(edit));
    cells.fps = timeline_value.fps();
    cells.end_pinned = timeline_value.end_pinned();
    cells.pinned_end = static_cast<int>(timeline_value.pinned_end());
    cells.camera_keys = camera_keys(edit);
    cells.camera_end = cells.camera_keys == 0 ? -1 : static_cast<int>(camera_track_end(edit));
    write_the_timeline_data(data, cells);
    Answer answer;
    return answer;
}

//   The face and the form are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_the_implementation<decltype(&digest)>.empty());
static_assert(writes_of_the_implementation<decltype(&content_digest)>.empty());
static_assert(writes_of_the_implementation<decltype(&timeline)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&digest)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&content_digest)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&timeline)>);

template <class Implementation>
Operator a_digest_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

//   Both names of the content digest declare the same four parameters: the scope, and the three cells a request may
//   pin the answer to.
std::vector<OperatorParam> params_of_a_digest() {
    std::vector<OperatorParam> params;
    params.push_back(OperatorParam{"scope", true, help_of_the_scopes(), names_of_the_scopes(","), ParamType::Text});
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
                                   std::string(session::kPreviewExport) + "," + session::kPreviewRealTime + "," +
                                       reserved_none_text(),
                                   ParamType::Text});
    return params;
}

}

void register_the_digest_family() {
    Operator digest_op = a_digest_reading("digest", OperatorVisibility::Visible, digest);
    digest_op.summary =
        "the digest of one scope of this session: the edit data, the batch of bytes the viewport would"
        " upload, or one frame of it. Two of the scopes are content digests (sha256, 64 hex digits); the"
        " edit-data scope answers this version's identity instead, 64 hex digits that are not sha256."
        " The answer names the scope, the 64 hex digits and the frame it is about; a request that pins a"
        " frame, a start frame or a preview to something this session is not on is refused by name";
    digest_op.params = params_of_a_digest();
    digest_op.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_digest_data(data, DigestCells{});
    };
    add_operator(digest_op);

    Operator content_digest_op = a_digest_reading("content_digest", OperatorVisibility::Visible, content_digest);
    content_digest_op.summary = "compute the digest of one scope of this session: the same scopes the digest reading"
                                " answers with (the edit-data scope is this version's identity, 64 hex digits that are"
                                " not sha256; the other two are sha256 content digests)";
    content_digest_op.params = params_of_a_digest();
    content_digest_op.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_digest_data(data, DigestCells{});
    };
    add_operator(content_digest_op);

    Operator timeline_op = a_digest_reading("timeline", OperatorVisibility::Internal, timeline);
    timeline_op.summary =
        "the timeline this session holds, read now: where it starts, where it ends (the right edge the"
        " time view is drawn to), how fast it runs, whether its end was pinned and to which frame, and"
        " the camera track beside it (how many keys it holds and where the last one stands). The end is"
        " derived from the keys of every motion and the camera track";
    timeline_op.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_timeline_data(data, TimelineCells{});
    };
    add_operator(timeline_op);
}

}
}
