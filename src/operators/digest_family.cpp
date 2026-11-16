#include "operators/digest_family.h"

#include "core/log_line.h"
#include "core/switch.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/answer.h"
#include "operators/reading_text.h"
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

const std::vector<ADigestScope> &the_scopes_of_the_digest() {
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

std::string the_names_of_the_scopes(const char *separator) {
    std::string out;
    for (const ADigestScope &scope : the_scopes_of_the_digest()) {
        if (!out.empty())
            out += separator;
        out += scope.name;
    }
    return out;
}

std::string the_help_of_the_scopes() {
    std::string out = "which bytes of this session to digest (a content digest is sha256, 64 hex digits, and the"
                      " edit_data scope answers this version's identity instead - 64 hex digits that are not sha256;"
                      " the values are a closed set: " +
                      the_names_of_the_scopes(" / ") + "). ";
    for (const ADigestScope &scope : the_scopes_of_the_digest())
        out += std::string(scope.name) + " = " + scope.help + ". ";
    return out + "A name outside that set is refused by name rather than guessed";
}

bool the_scope_this_call_names(const std::string &name, ScopeReport *scope) {
    for (const ADigestScope &one : the_scopes_of_the_digest()) {
        if (name != one.name)
            continue;
        *scope = one.scope;
        return true;
    }
    return false;
}

//   A parameter this call pinned: one that is there and says something. An empty value and the reserved word for
//   "nothing" both mean the call left the pin out, and then the session's own cell is what the answer is about.
const std::string *a_pinned_param(const Params &params, const char *name) {
    const auto found = params.find(name);
    if (found == params.end())
        return nullptr;
    if (found->second.empty() || found->second == reserved_none_text())
        return nullptr;
    return &found->second;
}

std::string the_frame_text_of(int frame) {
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

std::string the_pin_problem(const std::string &what, const std::string &asked, const std::string &said) {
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

BytesOfOneScope the_bytes_of_one_scope(ScopeReport scope, const EditData &edit) {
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

//   One call's digest answer, filled once and said by both names this family answers to.
struct DigestOfACall {
    DigestReading cells;
    bool ok = true;
    std::string refusal;
};

DigestOfACall the_digest_of_a_call(const Params &params, const EditData &edit, const session::View &view) {
    DigestOfACall out;
    //   The refusal names the operator the digest is computed by, not the name this call came in on: one implementation
    //   answers both, and a line that named whichever name was asked would be two sources for one sentence.
    const std::string op = "content_digest";
    const std::string *named = a_pinned_param(params, "scope");
    if (named == nullptr) {
        out.ok = false;
        out.refusal = op + ": refusing: --scope is required and it names which bytes to digest (it declares: " +
                      the_names_of_the_scopes(" / ") + "); nothing was computed";
        return out;
    }
    ScopeReport scope = ScopeReport::EditData;
    if (!the_scope_this_call_names(*named, &scope)) {
        out.ok = false;
        out.refusal =
            op + ": refusing: '" + *named +
            "' is not one of the scopes this operator digests (--scope declares: " + the_names_of_the_scopes(" / ") +
            ") - an unknown name is refused by name rather than guessed; nothing was computed";
        return out;
    }
    const int standing = the_display_frame(edit, view);
    if (const std::string *pin = a_pinned_param(params, "frame")) {
        int frame = 0;
        (void)param_integer(params, op, "frame", &frame);
        if (frame != standing) {
            out.ok = false;
            out.refusal = op + ": " + the_pin_problem("--frame", *pin, the_frame_text_of(standing));
            return out;
        }
    }
    if (const std::string *pin = a_pinned_param(params, "start_frame")) {
        int start = 0;
        (void)param_integer(params, op, "start_frame", &start);
        if (start != static_cast<int>(edit.start_frame())) {
            out.ok = false;
            out.refusal = op + ": " + the_pin_problem("--start_frame", *pin, std::to_string(edit.start_frame()));
            return out;
        }
    }
    if (const std::string *pin = a_pinned_param(params, "preview")) {
        if (*pin != view.preview()) {
            out.ok = false;
            out.refusal = op + ": " + the_pin_problem("--preview", *pin, view.preview());
            return out;
        }
    }
    const BytesOfOneScope bytes = the_bytes_of_one_scope(scope, edit);
    if (!bytes.problem.empty()) {
        out.ok = false;
        out.refusal =
            op + ": the " + *named + " digest cannot be computed (" + bytes.problem + "); nothing was computed";
        return out;
    }
    if (!a_sha256_shape(bytes.value)) {
        out.ok = false;
        out.refusal = op +
                      ": the digest sources handed back something that is not a 64 digit lowercase hex value"
                      " for the scope '" +
                      *named + "' (" + (bytes.value.empty() ? std::string("an empty value") : bytes.value) +
                      ") - a value that is not 64 lowercase hex digits is not a digest this operator hands out, so it"
                      " is refused instead of being handed out";
        return out;
    }
    out.cells.scope = *named;
    out.cells.value = bytes.value;
    if (scope != ScopeReport::EditData)
        out.cells.frame = standing;
    return out;
}

std::string the_line_of_the_digest(const DigestReading &digest) {
    return "content_digest: scope=" + digest.scope + " value=" + digest.value +
           " (named by this request; the 64 hex digits are the sha256 of the bytes of that scope, except the"
           " edit-data scope: it answers this version's identity, 64 hex digits that are not sha256, so a version"
           " that is still this one costs nothing to name)";
}

Answer an_answer_of_the_digest(const DigestOfACall &computed, AnswerShape shape) {
    Answer answer;
    answer.reading.shape = shape;
    answer.reading.text = the_digest_text(computed.cells);
    if (!computed.ok)
        answer.refuse(computed.refusal);
    else
        answer.log.assign(1, log_line(LogLevel::Ok, the_line_of_the_digest(computed.cells)));
    return answer;
}

//   The reading-shaped face of the content digest: the scope, the value and the frame of it.
Answer the_digest(const Params &params, const EditData &edit, const session::View &view, const session::EditStack &) {
    return an_answer_of_the_digest(the_digest_of_a_call(params, edit, view), AnswerShape::Digest);
}

//   The operator's own face: one scope's bytes reduced to 64 hex digits, said in its one line.
Answer the_content_digest(const Params &params, const EditData &edit, const session::View &view,
                          const session::EditStack &) {
    return an_answer_of_the_digest(the_digest_of_a_call(params, edit, view), AnswerShape::Text);
}

//   The timeline itself: the span the document's own cell carries, the end derived from the keys of every motion and
//   the camera track, and the track beside it. Nothing here assembles a picture or moves the cursor.
Answer the_timeline(const Params &, const EditData &edit, const session::View &, const session::EditStack &) {
    const TimelineValue &timeline = edit.project().timeline();
    TimelineReading reading;
    reading.start_frame = static_cast<int>(edit.start_frame());
    reading.end_frame = static_cast<int>(the_end_of_the_timeline(edit));
    reading.fps = timeline.fps();
    reading.end_pinned = timeline.end_pinned();
    reading.pinned_end = static_cast<int>(timeline.pinned_end());
    reading.camera_keys = the_camera_keys(edit);
    reading.camera_end = reading.camera_keys == 0 ? -1 : static_cast<int>(the_camera_track_end(edit));
    Answer answer;
    answer.reading.shape = AnswerShape::Timeline;
    answer.reading.text = the_timeline_text(reading);
    answer.log.assign(
        1,
        log_line(LogLevel::Ok,
                 "timeline: this session's timeline starts at " + std::to_string(reading.start_frame) + ", runs at " +
                     std::to_string(reading.fps) + " frame(s) per second, and is laid out to frame " +
                     std::to_string(reading.end_frame) +
                     " (the right edge the time view is drawn to; the end is derived from the keys of every motion"
                     " and the camera track, and it answers again while the value stands where it stood). Its end is " +
                     (reading.end_pinned ? "pinned to frame " + std::to_string(reading.pinned_end)
                                         : std::string("not pinned")) +
                     (reading.camera_keys == 0
                          ? std::string(" and the camera track holds no key")
                          : " and the camera track holds " + std::to_string(reading.camera_keys) +
                                " key(s), the last of them at frame " + std::to_string(reading.camera_end)) +
                     "; this is a reading: it wrote nothing"));
    return answer;
}

//   The face and the form are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_the_implementation<decltype(&the_digest)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_content_digest)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_timeline)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_digest)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_content_digest)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_timeline)>);

template <class Implementation>
Operator a_digest_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

//   Both names of the content digest declare the same four parameters: the scope, and the three cells a request may
//   pin the answer to.
std::vector<OperatorParam> the_params_of_a_digest() {
    std::vector<OperatorParam> params;
    params.push_back(
        OperatorParam{"scope", true, the_help_of_the_scopes(), the_names_of_the_scopes(","), ParamType::Text});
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
    Operator digest = a_digest_reading("digest", OperatorVisibility::Visible, the_digest);
    digest.summary = "the digest of one scope of this session: the edit data, the batch of bytes the viewport would"
                     " upload, or one frame of it. Two of the scopes are content digests (sha256, 64 hex digits); the"
                     " edit-data scope answers this version's identity instead, 64 hex digits that are not sha256."
                     " The answer names the scope, the 64 hex digits and the frame it is about; a request that pins a"
                     " frame, a start frame or a preview to something this session is not on is refused by name";
    digest.params = the_params_of_a_digest();
    digest.answer_data =
        AnswerData{"the scope of this session's bytes the digest was taken over, the digest itself, and the"
                   " frame it is about",
                   {{"scope", DataType::Text}, {"value", DataType::Text}, {"frame", DataType::Integer}}};
    add_operator(digest);

    Operator content_digest = a_digest_reading("content_digest", OperatorVisibility::Visible, the_content_digest);
    content_digest.summary = "compute the digest of one scope of this session in its one line: the same scopes the"
                             " digest reading answers with (the edit-data scope is this version's identity, 64 hex"
                             " digits that are not sha256; the other two are sha256 content digests)";
    content_digest.params = the_params_of_a_digest();
    content_digest.answer_data =
        AnswerData{"the scope of this session's bytes the digest was taken over, the digest itself, and the"
                   " frame it is about",
                   {{"scope", DataType::Text}, {"value", DataType::Text}, {"frame", DataType::Integer}}};
    add_operator(content_digest);

    Operator timeline = a_digest_reading("timeline", OperatorVisibility::Internal, the_timeline);
    timeline.summary = "the timeline this session holds, read now: where it starts, where it ends (the right edge the"
                       " time view is drawn to), how fast it runs, whether its end was pinned and to which frame, and"
                       " the camera track beside it (how many keys it holds and where the last one stands). The end is"
                       " derived from the keys of every motion and the camera track";
    timeline.answer_data =
        AnswerData{"the span this session's timeline carries, where its end comes from, and the camera track beside it",
                   {{"start_frame", DataType::Integer},
                    {"end_frame", DataType::Integer},
                    {"fps", DataType::Integer},
                    {"end_pinned", DataType::Boolean},
                    {"pinned_end", DataType::Integer},
                    {"camera_keys", DataType::Integer},
                    {"camera_end", DataType::Integer}}};
    add_operator(timeline);
}

}
}
