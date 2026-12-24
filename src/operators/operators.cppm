module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"

#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include "io/declared_shape.h"
#include <array>
#include <concepts>
#include <cstdint>
#include <string_view>
#include <type_traits>
#include <utility>
#include "core/viewport_site.h"
#include <cstddef>
#include "core/physics_profile.h"
#include <optional>
#include <algorithm>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <span>

export module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

export namespace mmdm {
namespace operators {
class OperatorDoor;
}
namespace session {

//   The session is its three values and nothing else: it is built once, read through three accessors, and only a
//   landing replaces it.
class Session {
  public:
    Session(EditData edit, View view, EditStack history)
        : edit_(std::move(edit)), view_(std::move(view)), history_(std::move(history)) {}

    const EditData &edit() const { return edit_; }
    const View &view() const { return view_; }
    const EditStack &history() const { return history_; }

  private:
    friend class operators::OperatorDoor;
    template <class Given> void land(Given &&given);

    EditData edit_;
    View view_;
    EditStack history_;
};

//   Landing: the cells the answer wrote come out of it into the session it lands on, and every other cell is the one that
//   session already holds. The session is landed where it stands, so a call moves the cells it wrote and not the session
//   itself around them; an answer that wrote nothing writes no cell at all.
//
//   A whole session is the other shape a landing takes: every cell of the one given comes over, which is what a failed
//   layer puts back, and it is still this one place that writes a session.
template <class Given> void Session::land(Given &&given) {
    if constexpr (std::is_same_v<std::decay_t<Given>, Session>) {
        edit_ = std::move(given.edit_);
        view_ = std::move(given.view_);
        history_ = std::move(given.history_);
    } else if constexpr (written_cells::pack_of<Given>::there) {
        written_cells::land_cell(edit_, given.cells);
        written_cells::land_cell(view_, given.cells);
        written_cells::land_cell(history_, given.cells);
    }
}

}
}

export namespace mmdm::operators {

namespace op {
struct push_checkpoint;
struct undo;
struct redo;
}

class HistoryWriterKey {
    HistoryWriterKey() {}
    friend struct op::push_checkpoint;
    friend struct op::undo;
    friend struct op::redo;
};

}

export namespace mmdm {
namespace operators {

//   One product a batch landed: the file, the manifest beside it, and the model it carries.
struct ExportProduct {
    std::string path;
    std::string manifest;
    long long bytes = 0;
    std::string sha256;
    std::string model_identity;
    std::string model_name;
    void write(OperatorData data) const;
};

struct ExportProgress {
    bool started = false;
    bool finished = false;
    bool ok = false;
    bool cancelled = false;
    long long frames = 0;
    long long frame_last = 0;
    long long frame_total = 0;
    long long stages = 0;
    std::string stage;
    long long stage_step = 0;
    long long stage_steps = 0;
    long long products_wanted = 0;
    std::vector<ExportProduct> products;
    std::string scratch;
    std::string problem;
    void write(OperatorData data) const;
};

using ExportTerminalSink = std::function<void(const ExportProgress &)>;

//   One process-wide reader of an export's own terminal record; it is told once per flight, off every lock, and a
//   reader that throws changes nothing about the export that already ended.
void set_export_terminal_sink(ExportTerminalSink sink);
void note_export_terminal(const ExportProgress &report);

//   One export flight: the record its worker folds events into, the stop it is asked for, and the thread it runs on.
//   It outlives the call that started it, so the verdict it reached and the product it installed stay readable.
struct ExportFlight {
    std::mutex mutex;
    std::condition_variable finished_cv;
    ExportProgress report;
    std::atomic<bool> cancel{false};
    //   The worker thread's own end: later than the record's finished, and what both a join and a waiting reader
    //   are answered by.
    std::atomic<bool> done{false};
    //   The files this flight would install into, in product order, and how many of them were files before the bake
    //   began: a cancel says what was left alone, and which of those files it left alone was already there is half of
    //   that sentence.
    std::vector<std::string> targets;
    long long targets_existed = 0;
    std::thread worker;
};

//   The export table: the flights still winding down, the one this run ran last, and - through each flight's own flag -
//   the stop a cancel asks for. A flight owns a thread, so the table cancels and joins what it still holds before it
//   goes: a joinable thread reaching its destructor is a terminate.
struct ExportTable {
    ExportTable() = default;
    ~ExportTable();
    ExportTable(const ExportTable &) = delete;
    ExportTable &operator=(const ExportTable &) = delete;

    void cancel_and_join();

    std::mutex mutex;
    std::vector<std::shared_ptr<ExportFlight>> flying;
    std::shared_ptr<ExportFlight> last;
};

}
}

export namespace mmdm {
namespace operators {

//   Where the edit data was last saved: its identity at that moment, and the file it stands on disk.
struct SavePoint {
    Identity identity;
};

//   What an operator that touches the outside world may write, and a pure one may not: the layer's own state, held
//   beside the store. An implementation that takes it is impure, and its signature is the one place that says so.
struct State {
    SavePoint save_point;
    std::string project_path;
    ExportTable exports;
    //   The shape of this run, written once by the host that is born with it: whether a real window stands in front of
    //   the session. It is the one form a birth view is drawn from, and this layer has no other way to ask.
    bool real_window = false;
};

//   The one instance: this layer holds it, one per process, and the door hands it to the implementations whose
//   signature asks for it.
State &state();

}
}

export namespace mmdm {
namespace operators {

enum class ParamType {
    Text,
    Texts,
    TextGroups,
    Integer,
    Number,
    Switch,
    Numbers,
    ChannelCurves,
    PoseGroups,
};

const char *param_type_name(ParamType type);

struct Operator;

//   Every list a parameter declares is three or four numbers long and the declaration says which, so the value carries
//   at most four.
struct Numbers {
    std::array<double, 4> value{};
    std::uint8_t count = 0;
};

static_assert(sizeof(Numbers) == 40);
static_assert(std::is_trivially_copyable_v<Numbers>);

//   A channel map's value: the four numbers the call gave for each channel of the parameter's declared closed set, one
//   slot per channel in the order that set names them, and which of those slots it named. Six is the widest set a
//   parameter declares, so the value is a fixed field and a copied call still allocates nothing.
constexpr std::size_t kChannelCurvesAtMost = 6;
constexpr std::size_t kCurveNumbers = 4;

struct ChannelCurves {
    std::array<std::array<double, kCurveNumbers>, kChannelCurvesAtMost> value{};
    std::uint8_t given = 0;

    bool named(std::size_t slot) const { return slot < kChannelCurvesAtMost && (given & (1u << slot)) != 0; }
};

static_assert(std::is_trivially_copyable_v<ChannelCurves>);

//   One bone of a candidate pose: the bone it names and the x,y,z,w quaternion a key on it would carry, in the order the
//   key-writing operators take it. The name is a view into what the caller handed the boundary, so it lives exactly as
//   long as a text parameter's view does.
struct PoseTurn {
    std::string_view bone;
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
    double w = 0.0;
};

//   A pose parameter's value: the turns of every candidate laid out end to end, one bound per candidate, so a copied
//   call allocates nothing. A call may carry 32 candidates and 96 turns over all of them and is refused by name over
//   either.
constexpr std::size_t kPoseGroupsAtMost = 32;
constexpr std::size_t kPoseTurnsAtMost = 96;

struct PoseGroups {
    std::array<PoseTurn, kPoseTurnsAtMost> turns{};
    //   One row per candidate: one past that candidate's last turn in turns, so a candidate's turns are the run its own
    //   two bounds name.
    std::array<std::uint8_t, kPoseGroupsAtMost> ends{};
    std::uint8_t groups = 0;
    std::uint8_t count = 0;

    std::size_t begin_of(std::size_t group) const { return group == 0 || group >= groups ? 0 : ends[group - 1]; }
    std::size_t end_of(std::size_t group) const {
        if (group >= groups)
            return count;
        return ends[group];
    }
};

static_assert(std::is_trivially_copyable_v<PoseGroups>);

//   A text list's value: one view per entry the call gave, and how many it gave. 32 is the widest list a parameter
//   declares, so the value is a fixed field and a copied call still allocates nothing.
constexpr std::size_t kTextsAtMost = 32;

struct Texts {
    std::array<std::string_view, kTextsAtMost> value{};
    std::uint8_t count = 0;
};

static_assert(std::is_trivially_copyable_v<Texts>);

//   A group list's value: every group's names laid end to end, one bound per group, so what a group holds is the run its
//   own two bounds name. A call names at most eight groups of a hundred and twenty-eight names over all of them.
constexpr std::size_t kGroupsAtMost = 8;
constexpr std::size_t kGroupNamesAtMost = 128;

struct TextGroups {
    std::array<std::string_view, kGroupNamesAtMost> names{};
    std::array<std::uint8_t, kGroupsAtMost> ends{};
    std::uint8_t groups = 0;
    std::uint8_t count = 0;

    std::size_t begin_of(std::size_t group) const { return group == 0 || group >= groups ? 0 : ends[group - 1]; }
    std::size_t end_of(std::size_t group) const { return group >= groups ? count : ends[group]; }
};

static_assert(std::is_trivially_copyable_v<TextGroups>);

template <std::size_t N>
inline bool bounded_groups(const std::array<std::uint8_t, N> &ends, std::size_t groups, std::size_t count,
                           std::size_t capacity, bool allow_empty) {
    if (groups > ends.size() || count > capacity)
        return false;
    std::size_t previous = 0;
    for (std::size_t group = 0; group < groups; ++group) {
        const std::size_t end = ends[group];
        if (end < previous || (!allow_empty && end == previous) || end > count)
            return false;
        previous = end;
    }
    return previous == count;
}

//   The entries a text list parameter carries, as the call gave them: a view into that value, valid while the call's
//   parameters are. A list the call did not give is empty.
struct TextsView {
    const std::string_view *value = nullptr;
    std::uint8_t count = 0;

    std::size_t size() const { return count; }
    bool empty() const { return count == 0; }
    std::string_view operator[](std::size_t at) const { return at < count ? value[at] : std::string_view(); }
};

struct OperatorParam {
    OperatorParam(std::string param_name, bool param_required, std::string param_help, ParamType param_type,
                  std::vector<std::string> param_values = {})
        : name(std::move(param_name)), required(param_required), help(std::move(param_help)),
          values(std::move(param_values)), type(param_type) {
        if (type == ParamType::Switch)
            values = {"true", "false"};
    }

    OperatorParam(std::string, bool, std::string, ParamType, std::same_as<bool> auto) = delete;

    std::string name;
    bool required = false;
    std::string help;
    std::vector<std::string> values;
    ParamType type;
    //   How many numbers a list parameter is; 0 for every other type.
    std::uint8_t count = 0;
};

bool is_a_promised_name(std::string_view name);

//   One operator: the parameters it declares, the answer shape it declares, and the face its typed implementation
//   writes. Only the door builds one.
struct Operator {
    Writes writes() const { return writes_; }

    OperatorId id;
    std::string summary;
    std::vector<OperatorParam> params;
    io::DeclaredNode data;

  private:
    //   The door is the only caller an implementation has.
    friend class OperatorDoor;

    Operator() = default;
    Writes writes_;
};

}
}

export namespace mmdm {
namespace operators {

//   The type a declaration names for the stored value of a typed parameter.
template <class Stored> struct ParamTypeOf;
template <> struct ParamTypeOf<std::string_view> {
    static constexpr ParamType type = ParamType::Text;
};
template <> struct ParamTypeOf<Texts> {
    static constexpr ParamType type = ParamType::Texts;
};
template <> struct ParamTypeOf<TextGroups> {
    static constexpr ParamType type = ParamType::TextGroups;
};
template <> struct ParamTypeOf<long long> {
    static constexpr ParamType type = ParamType::Integer;
};
template <> struct ParamTypeOf<double> {
    static constexpr ParamType type = ParamType::Number;
};
template <> struct ParamTypeOf<bool> {
    static constexpr ParamType type = ParamType::Switch;
};
template <> struct ParamTypeOf<Numbers> {
    static constexpr ParamType type = ParamType::Numbers;
};
template <> struct ParamTypeOf<ChannelCurves> {
    static constexpr ParamType type = ParamType::ChannelCurves;
};
template <> struct ParamTypeOf<PoseGroups> {
    static constexpr ParamType type = ParamType::PoseGroups;
};

//   What a fill may hand a parameter: a text is a view, a literal, or a string the caller owns (a temporary would leave
//   the call holding a view into something that dies before the operator runs), a whole number fills an integer or a
//   number, a number fills only a number, and a fixed field fills its own kind.
template <class Value>
constexpr bool fills_as_text =
    std::convertible_to<Value, std::string_view> &&
    !(std::same_as<std::remove_cvref_t<Value>, std::string> && !std::is_lvalue_reference_v<Value &&>);

template <class Value>
constexpr bool fills_as_whole =
    std::same_as<std::remove_cvref_t<Value>, long long> || std::same_as<std::remove_cvref_t<Value>, int>;

//   A number parameter takes every number a call carries: a whole number and a single-precision one widen into the
//   double the call keeps, and a double fills it as it stands.
template <class Value>
constexpr bool fills_as_number = fills_as_whole<Value> || std::same_as<std::remove_cvref_t<Value>, float> ||
                                 std::same_as<std::remove_cvref_t<Value>, double>;

template <class Stored, class Value> constexpr bool a_fill_of = std::same_as<std::remove_cvref_t<Value>, Stored>;
template <class Value> constexpr bool a_fill_of<std::string_view, Value> = fills_as_text<Value>;
template <class Value> constexpr bool a_fill_of<long long, Value> = fills_as_whole<Value>;
template <class Value> constexpr bool a_fill_of<double, Value> = fills_as_number<Value>;

}
}

export namespace mmdm {
namespace operators {

//   The pixel pair a call stands on, read off the two cells the call itself names: the canvas belongs to whoever asked
//   (the window's own widget, a script's own declaration) and this layer reaches no widget, so a call that names none is
//   refused here by name instead of being handed one nobody asked for.
template <class Args> ViewportSite canvas_a_call_names(const Args &params, std::string *refusal) {
    const OperatorId op = params.operator_id;
    ViewportSite site;
    const bool named_width = static_cast<bool>(params.width);
    const bool named_height = static_cast<bool>(params.height);
    if (named_width)
        site.width = static_cast<int>(*params.width);
    if (named_height)
        site.height = static_cast<int>(*params.height);
    if (!named_width || !named_height) {
        TextBuilder why;
        why.literal(name_of(op)).literal(": refusing: this call names no canvas (");
        if (!named_width)
            why.literal("width");
        if (!named_width && !named_height)
            why.literal(" and ");
        if (!named_height)
            why.literal("height");
        why.literal(
            " of the viewport that asked): a canvas belongs to the caller, so there is none to stand on; nothing"
            " was done");
        refuse(refusal, why);
        return ViewportSite();
    }
    if (!site.known()) {
        refuse(refusal, TextBuilder()
                            .literal(name_of(op))
                            .literal(": refusing: the canvas this call names is ")
                            .integer(site.width)
                            .literal("x")
                            .integer(site.height)
                            .literal(" (both sides must be > 0), so it stands on no pixels; nothing was done"));
        return ViewportSite();
    }
    return site;
}
//   The sentences the three calls that stand on a canvas carry in their parameter tables, so the two cells are
//   described in one place instead of three paraphrases of one fact.
const char *width_parameter_summary();
const char *height_parameter_summary();

void install_cpu_renderer_once();

//   Where one bone of the model this session stands on lands in a viewport of this size, on the frame the session
//   stands on: the same camera, pose and projection the picture is drawn and the pick is judged by, so a script that
//   aims a pointer at a bone aims it at the pixel the picture puts it on. A reading: nothing is written.
struct BonePixel {
    bool ok = false;
    std::string refusal;
    int model = -1;
    std::string model_cell;
    int bone = -1;
    std::string bone_name;
    int frame = -1;
    int width = 0;
    int height = 0;
    float pixel_x = 0.0f;
    float pixel_y = 0.0f;
    Vec3 world;
};
BonePixel pixel_of_a_bone(const EditData &edit, const session::View &view, ViewportSite site, int bone);

}
}

export namespace mmdm {
namespace operators {

std::vector<std::string> preview_choices();
std::string render_device_parameter_help();
std::vector<std::string> render_device_choices();
std::vector<std::string> editor_camera_gesture_choices();
std::string key_row_parameter_help();
std::string row_selection_parameter_help();
std::vector<std::string> select_mode_choices();
std::vector<std::string> panel_choices();
std::vector<std::string> render_frame_device_choices();
std::string dump_bones_format_help();
std::vector<std::string> dump_bones_format_choices();
std::vector<std::string> viewport_key_choices();
std::vector<std::string> view_pointer_phase_choices();
std::vector<std::string> view_pointer_button_choices();

}
}

export namespace mmdm::operators {

using PlotPair = std::array<double, 2>;

std::string analysis_curve_help();

}

export namespace mmdm {
namespace operators {

std::string digest_scope_help();
std::vector<std::string> digest_scope_names();
std::vector<std::string> digest_preview_values();

}
}

export namespace mmdm {
namespace operators {

//   The parameter help of "which model this call is about", spelled once for the family: it is a promise the interface
//   table reads, and two spellings of it would be two promises.
inline constexpr const char *kModelNamedHelp =
    "which model this call is about, by the identity the readings report (#3); left out (or None) means the model this"
    " session is on. A position is not an identity, and a name no model of this scene carries is refused by name";

}
}

export namespace mmdm {
namespace operators {

std::string editing_draft_curve_help();
std::string editing_preroll_curve_help();
std::vector<std::string> editing_preroll_seeds();

struct BoneCurves {
    std::array<std::optional<std::array<double, 4>>, kBoneCurveChannelCount> channels;
    auto &operator[](BoneCurveChannel channel) { return channels[static_cast<std::size_t>(channel)]; }
    const auto &operator[](BoneCurveChannel channel) const { return channels[static_cast<std::size_t>(channel)]; }
};

}
}

export namespace mmdm::operators {

class Target {
  public:
    explicit Target(session::Session &session) : session_(&session) {}
    static Target script() { return Target{}; }

  private:
    Target() = default;
    friend class OperatorDoor;
    session::Session *session_ = nullptr;
};

template <class T> class Required {
  public:
    template <class U>
        requires a_fill_of<T, U>
    Required(U &&value) : value_(std::forward<U>(value)) {}
    const T &operator*() const { return value_; }
    const T *operator->() const { return &value_; }

  private:
    T value_;
};

template <class T> class Optional {
  public:
    Optional() = default;
    template <class U>
        requires a_fill_of<T, U>
    Optional(U &&value) : value_(std::forward<U>(value)) {}
    const T &operator*() const { return *value_; }
    const T *operator->() const { return &*value_; }
    explicit operator bool() const { return value_.has_value(); }
    T value_or(T fallback) const { return value_.value_or(fallback); }

  private:
    std::optional<T> value_;
};

using Triple = std::array<double, 3>;
using Quad = std::array<double, 4>;

struct CameraCurves {
    std::array<std::optional<Quad>, kCameraCurveChannelCount> channels;
    auto &operator[](CameraCurveChannel channel) { return channels[static_cast<std::size_t>(channel)]; }
};

template <class T> struct Input {
    using Stored = T;
    static T convert(const T &value) { return value; }
    static void describe(OperatorParam &) {}
};

template <std::size_t N> struct Input<std::array<double, N>> {
    static_assert(N <= std::tuple_size_v<decltype(Numbers::value)>);
    using Stored = Numbers;
    static std::array<double, N> convert(const Numbers &numbers) {
        std::array<double, N> result;
        std::copy_n(numbers.value.begin(), N, result.begin());
        return result;
    }
    static void describe(OperatorParam &field) { field.count = N; }
};

template <> struct Input<CameraCurves> {
    using Stored = ChannelCurves;
    static CameraCurves convert(const ChannelCurves &curves) {
        CameraCurves result;
        for (std::size_t i = 0; i < result.channels.size(); ++i)
            if (curves.named(i))
                result.channels[i] = curves.value[i];
        return result;
    }
    static void describe(OperatorParam &field) { field.values = camera_curve_channel_names(); }
};
#include "operators/editing_input.inc"

template <template <class> class Presence, class T>
OperatorParam field_of(std::string_view name, std::string help, std::vector<std::string> choices = {}) {
    if (name.ends_with('_'))
        name.remove_suffix(1);
    OperatorParam spec(std::string(name), std::same_as<Presence<T>, Required<T>>, std::move(help),
                       ParamTypeOf<typename Input<T>::Stored>::type, std::move(choices));
    Input<T>::describe(spec);
    return spec;
}

std::string camera_interpolation_help();

std::vector<std::string> project_encoding_choices();

namespace op {

#define MMDM_MEMBER(presence, type, field, ...) presence<type> field;
#define MMDM_METADATA(presence, type, field, ...) field_of<presence, type>(#field, __VA_ARGS__),
#define MMDM_READ(presence, type, field, ...) source.template next<presence, type>(),
#define MMDM_CALL(id, fields)                                                                                          \
    struct id final {                                                                                                  \
        fields(MMDM_MEMBER) inline static constexpr OperatorId operator_id = OperatorId::id;                           \
        static std::vector<OperatorParam> parameters() { return {fields(MMDM_METADATA)}; }                             \
        static Operator describe();                                                                                    \
        Error invoke(Target target, io::DataSink &sink, CallStatus &status) const;                                     \
    };                                                                                                                 \
    template <class Source> id decode(std::type_identity<id>, Source &source) { return {fields(MMDM_READ)}; }
#include "operators/catalog.inc"
#undef MMDM_CALL
#undef MMDM_READ
#undef MMDM_METADATA
#undef MMDM_MEMBER

}

template <class Args>
concept RegisteredCall = false
#define MMDM_CALL(id, fields) || std::same_as<Args, op::id>
#include "operators/catalog.inc"
#undef MMDM_CALL
    ;

}

export namespace mmdm {
namespace operators {

class Scope;

//   What one call leaves behind for the listeners: its identity, the face it declared, how deep it ran, and the answer the
//   door handed back.
struct OperatorCallEvent {
    OperatorId id;
    Writes writes;
    int depth = 0;
    CallStatus status = CallStatus::Ran;
    Error error;
};

//   What a scope says when it closes.
struct OperatorScopeReport {
    //   The last call in this scope that declared writing the edit data: the operator the checkpoint this close pushes
    //   takes.
    std::optional<OperatorId> last_write;
    //   Whether this layer failed, and so pushes no cell and left the value it started from standing.
    bool it_failed = false;
    //   Whether the whole session really went back: a layer that never landed has nothing to put back, and an empty
    //   rollback is not a rollback.
    bool it_was_rolled_back = false;
    //   Why this layer failed: for the report, never parsed.
    std::string failure;
};

//   A listener reads what the door says and cannot refuse it. It registers and unregisters with its own scope, on
//   one thread; the door takes no lock. A call a listener makes from a callback is a call of its own and is told
//   too. The door tells them in the order they registered.
class OperatorCallListener {
  public:
    virtual ~OperatorCallListener() = default;

    //   Whether this listener reads this call at all: the door builds the event with the whole answer only for a call
    //   one listener says it reads, and a listener that reads none of them never sees one, so such a listener leaves
    //   note_call out; a listener that reads failures too is told a failed call through reads_failures.
    virtual bool reads_call(OperatorId, const Writes &, CallStatus, int) const { return false; }

    //   Whether this listener wants a call that failed even when reads_call said no: the door builds an event for a
    //   failed call when any listener reads failures, so a listener that only watches failures leaves ordinary success
    //   calls without an event.
    virtual bool reads_failures() const { return false; }

    virtual void note_call(const OperatorCallEvent &) {}
    virtual void note_scope_closed(const OperatorScopeReport &scope) {}
};

//   The door: the one place an implementation runs, the one place a landing happens, and the one place that knows
//   which scope is open and how many calls are running.
class OperatorDoor {
  public:
    static OperatorDoor &instance();

    //   These two answer whether the table took or let go of the listener: a second registration of the one already
    //   there, or either one from inside a callback, is refused and the table is not touched.
    bool listen(OperatorCallListener &listener);
    bool stop_listening(OperatorCallListener &listener);

    //   Whether a scope is open right now: a process has at most one, and a caller that finds one open joins it
    //   instead of making a second.
    bool a_scope_is_open() const { return scope_ != nullptr; }

  private:
    OperatorDoor() = default;
    OperatorDoor(const OperatorDoor &) = delete;
    OperatorDoor &operator=(const OperatorDoor &) = delete;

    friend class Scope;
#define MMDM_CALL(id, fields) friend struct op::id;
#include "operators/catalog.inc"
#undef MMDM_CALL

    class Frame;
    template <class Run> CallStatus dispatch(Target target, OperatorId id, Writes writes, Error &out, Run run);

    template <class Args, auto Body, auto Rule, class... Keys>
    static Operator describe(std::string summary, void (&declare)(io::DataSink &), Keys...);
    template <auto Body, auto Rule, class Args, class... Keys>
    Error invoke(Target target, const Args &args, io::DataSink &sink, CallStatus &status, Keys...);
    template <auto Body, auto Rule, class Args>
    CallStatus execute(session::Session &session, const Args &args, io::DataSink &sink, Error &out);

    session::Session *context(Target target, OperatorId id, Error &out);
    void complete(OperatorId id, Writes writes, CallStatus status, const Error &out);
    void poison();
    //   A scope registers itself here when it is made and closes here when it is let go; the door is the only writer
    //   of what a scope reports.
    void enter(Scope &scope);
    void leave(Scope &scope);
    //   The whole session put back where a failed layer started. A rollback is a landing like any other, so this goes
    //   through the one place that writes a session.
    void put_the_session_back(Scope &scope);
    void say_call(const OperatorCallEvent &call);
    void say_scope_closed(const OperatorScopeReport &scope);
    //   A layer that already failed refuses every call that comes after it: it is going to be rolled back, so nothing
    //   those calls would land could stay. The close is the one stretch this is not true of.
    bool the_open_scope_is_doomed() const;

    std::vector<OperatorCallListener *> listeners_;
    //   The one scope open right now, or null.
    Scope *scope_ = nullptr;
    //   How many calls are running right now: a call with no scope open opens one, a call inside one joins it.
    int call_depth_ = 0;
    //   How many listeners are hearing something right now: a listener that comes or goes inside a callback would
    //   walk the table the door is walking.
    int a_listener_is_running_ = 0;
    //   Whether the one open scope is hearing its close right now: the reads a listener makes from there are what the
    //   value a rollback put back is shown by, so the refusal above holds for every call but those.
    bool a_scope_is_closing_ = false;
};

}
}

export namespace mmdm {
namespace operators {

//   The one scope this process has open at a time: the session the calls made inside it land on, and the facts its
//   close reports. A front end makes it to open a layer and lets it go to close one; a front end that finds one open
//   joins it instead of making a second.
//
//   A layer either completes - the checkpoint is pushed, as it always was - or it fails: the whole session goes back to
//   the value the layer started from, no cell is pushed, and the listeners hear a close that carries the verdict.
class Scope {
  public:
    explicit Scope(session::Session &session);
    ~Scope();
    Scope(const Scope &) = delete;
    Scope &operator=(const Scope &) = delete;

    const session::Session &session() const { return session_; }
    //   The facts a close reports, as they stand now: the checkpoint skips a failed layer and the window refreshes on
    //   the value a rollback left behind.
    OperatorScopeReport report() const;

    //   The one place this layer's verdict is written. The first reason is the one it keeps; one that arrives later -
    //   a listener that threw while the layer closed - joins it and does not replace it.
    void it_failed(std::string why);
    bool it_failed() const { return failed_; }

    //   What the door calls before it runs a call that can write one of the three values: the whole session is kept
    //   once, so the value the layer started from is still there if it fails. A layer that never lands keeps nothing.
    void it_is_about_to_land();

  private:
    friend class OperatorDoor;

    session::Session &session_;
    //   What the calls inside this layer leave for the door: the operator a checkpoint takes. The verdict below is the
    //   one source of the other three facts, and report() joins them.
    OperatorScopeReport report_;
    //   The session as it stood just before this layer first landed something, or nothing when it never landed.
    std::optional<session::Session> started_from_;
    bool failed_ = false;
    std::string failure_;
    bool rolled_back_ = false;
    //   How many exceptions were in flight when this layer opened: more than that when it closes means one is leaving
    //   this layer, which is a failure.
    int uncaught_at_birth_ = 0;
};

}
}

export namespace mmdm::operators {

inline void declare_nothing(io::DataSink &) {}

class OperatorDoor::Frame {
  public:
    Frame(OperatorDoor &door, session::Session &session);
    ~Frame();

  private:
    int &depth_;
    std::optional<Scope> own_scope_;
};

template <class Run>
CallStatus OperatorDoor::dispatch(Target target, OperatorId id, Writes writes, Error &out, Run run) {
    auto *session = context(target, id, out);
    if (!session) {
        complete(id, writes, CallStatus::ContextRefused, out);
        return CallStatus::ContextRefused;
    }
    Frame frame(*this, *session);
    try {
        const CallStatus status = run(*session);
        complete(id, writes, status, out);
        return status;
    } catch (...) {
        poison();
        throw;
    }
}

template <auto Body, class Args> auto run_body(const Args &args, io::DataSink &sink, const session::Session &session) {
    const auto &edit = session.edit();
    const auto &view = session.view();
    const auto &history = session.history();
    OperatorData data(sink);
    if constexpr (requires { Body(args, data, edit, view, history, state()); })
        return Body(args, data, edit, view, history, state());
    else if constexpr (requires { Body(args, data, edit, view, history); })
        return Body(args, data, edit, view, history);
    else
        return Body(args, edit, view, history);
}

template <auto Body, class Args, class... Keys> consteval Writes authority() {
    using AnswerType = decltype(run_body<Body>(std::declval<const Args &>(), std::declval<io::DataSink &>(),
                                               std::declval<const session::Session &>()));
    constexpr Writes writes = writes_of<AnswerType>::value;
    static_assert(std::same_as<std::tuple<Keys...>,
                               std::conditional_t<writes.history, std::tuple<HistoryWriterKey>, std::tuple<>>>,
                  "history writes require HistoryWriterKey");
    return writes;
}

template <auto Body, auto Rule, class Args>
CallStatus OperatorDoor::execute(session::Session &session, const Args &args, io::DataSink &sink, Error &out) {
    if constexpr (Rule != nullptr) {
        if (const auto reason = Rule(args); !reason.empty()) {
            out = reason;
            return CallStatus::InvalidParams;
        }
    }
    using AnswerType = decltype(run_body<Body>(args, sink, session));
    if constexpr (!writes_of<AnswerType>::value.empty())
        scope_->it_is_about_to_land();
    auto answer = run_body<Body>(args, sink, session);
    session.land(std::move(answer));
    out = std::move(answer.error);
    return CallStatus::Ran;
}

template <auto Body, auto Rule, class Args, class... Keys>
Error OperatorDoor::invoke(Target target, const Args &args, io::DataSink &sink, CallStatus &status, Keys...) {
    Error error;
    status = dispatch(target, Args::operator_id, authority<Body, Args, Keys...>(), error,
                      [&](session::Session &session) { return execute<Body, Rule>(session, args, sink, error); });
    return error;
}

template <class Args, auto Body, auto Rule, class... Keys>
Operator OperatorDoor::describe(std::string summary, void (&declare)(io::DataSink &), Keys...) {
    Operator op;
    op.id = Args::operator_id;
    op.summary = std::move(summary);
    op.params = Args::parameters();
    io::DeclaringSink sink;
    declare(sink);
    op.data = std::move(sink).take();
    op.writes_ = authority<Body, Args, Keys...>();
    return op;
}

}

export namespace mmdm {
namespace operators {

//   The write doors of this family and the arithmetic they share, declared once so the four files that carry them are
//   one family and not four: the keys, the recorded keys and the camera track, and the edit data's own two physics
//   cells.

constexpr FrameIndex kTheAbsurdFrameBound = 1000000;
constexpr FrameIndex kTheCameraFrameBound = 2147483647;
constexpr int kTheSubstepsWithoutPhysics = 2;
constexpr const char *kTheDefaultProfileName = "stable";
constexpr const char *kTheNoPhysicsSpelling = "none";

void write_bone_name_list(TextBuilder &out, const Skeleton &skeleton, std::size_t cap = 16);
void write_morph_name_list(TextBuilder &out, const ModelAsset *asset, std::size_t cap = 16);
//   Whether this model carries a morph of that name: a key nothing can reach is refused rather than written or read.
bool model_carries_morph(const ModelAsset &asset, const std::string &morph);
//   Whether two curves carry the same four numbers, and the sentence that refuses numbers a curve cannot carry: the VMD
//   format quantises a curve to whole numbers in kCurveByteMaximum, so a number that is not one of them is named with
//   the channel it was given for and the place it stands in.
bool same_curve(const InterpolationCurve &left, const InterpolationCurve &right);
std::string curve_problem(std::string_view channel, const std::array<double, kCurveNumbers> &numbers);
//   That range as the calls that take curves spell it in their help, so the two never say different bounds.
std::string curve_range_text();
std::string frame_refused(OperatorId op, FrameIndex frame);
Vec4 vec4(const Quat &rotation);
ChannelCurves channel_curves_of(const BoneCurves &given);

//   The answer of a call that wrote the edit data: the value and the one line it says.
VerdictWith<EditData> an_answer(EditData landing);
VerdictWith<EditData> an_answer(WrittenEdit written);
VerdictWith<EditData> an_answer_that_moved_nothing(const EditData &edit);
VerdictWith<EditData> a_refusal(const EditData &edit, const std::string &why);

struct ModelCells {
    std::size_t index = 0;
    const Model *model = nullptr;
    const MotionValue *motion = nullptr;
    const ModelAsset *asset = nullptr;
};
bool model_of_this_call(const Optional<std::string_view> &model, const EditData &edit, const session::View &view,
                        ModelCells *cells, std::string *refusal);
std::string model_refused(OperatorId op, const std::string &why);

//   Where one name stands in one model: the place locate_controller answers, which is the one judge of whether a name
//   is a bone of the model or a controller its chain plan names. A name that is neither is Missing here and refused
//   with both readings named wherever a key was to be read or written.
ControllerPlace place_of_a_name(const ModelAsset &asset, const std::string &name);
std::string name_refused(OperatorId op, const ModelAsset &asset, const std::string &name, const char *nothing);

struct BoneKeyOutcome {
    bool ok = false;
    std::string refusal;
    //   The value the write landed, and nothing at all before it lands: an EditData built to be overwritten is a whole
    //   project body allocated for no reader.
    std::optional<EditData> value;
    bool changed = false;
};
//   One bone key's own record and one camera key's own record, without the address a query asked by.
void write_bone_key_record(OperatorData &data, const BoneKeyframe &key);
void write_camera_key_record(OperatorData &data, const CameraKeyframe &key);

//   The numbers one call gives one bone key: the halves it names. A half it does not name keeps what the key already
//   reads, and a frame with no key reads the motion's own sampling there.
struct BoneKeyNumbers {
    bool has_translation = false;
    Vec3 translation;
    bool has_rotation = false;
    Vec4 rotation;
    ChannelCurves curves;
};

//   One key of one name: the bone's own key, or the controller track's. The one judge is locate_controller, so a name
//   that is a bone is written as a bone key and a name the plan names is written as that controller's own key, and the
//   caller says one name and no kind. The fixed axes, the movable slots and the IK chain's protection are the bone
//   branch's own; only this layer knows which of the two branches the name landed on.
BoneKeyOutcome motion_key_written(const EditData &edit, const ModelCells &cells, OperatorId op, BoneKeyEditKind kind,
                                  const std::string &name, FrameIndex frame, const BoneKeyNumbers &numbers);
BoneKeyOutcome bone_key_written(const EditData &edit, const ModelCells &cells, OperatorId op, const std::string &bone,
                                FrameIndex frame, const BoneKeyNumbers &numbers);
//   A run of one track's keys gone in one write: every frame is judged first, and the value is what the same deletions one
//   key at a time would leave. A key deleted on its own is a run of one.
BoneKeyOutcome motion_keys_deleted(const EditData &edit, const ModelCells &cells, OperatorId op,
                                   const std::string &name, std::vector<FrameIndex> frames);
//   A track that loses its last key leaves the action: this makes that write when there is one. A controller track is
//   the plan's name for a value, so dropping an empty one takes nothing away.
EditData morph_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &morph);
EditData controller_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &name);
//   The one morph-key deletion, and the only thing the door and _delete_key's morph row both call: the key at that frame
//   goes, a track that loses its last key goes with it, and the refusal is answered as a sentence.
std::string morph_key_taken_away(const EditData &edit, std::size_t model, const std::string &morph, FrameIndex frame,
                                 EditData *landing);
//   The same deletion for a run of one morph's keys: a track that keeps no key goes with the last one, and the refusal is
//   answered as a sentence, or empty when it landed.
std::string morph_keys_taken_away(const EditData &edit, std::size_t model, const std::string &morph,
                                  std::vector<FrameIndex> frames, EditData *landing);

std::size_t camera_keys_at(const EditData &edit, FrameIndex frame);
//   One framing written as the six numbers of a camera key, one spelling: the calls that hand a framing to the
//   camera-key writer agree on it.
op::camera_set_key framing_as_a_key(const CameraParameters &framing);

//   One call's numbers landed on the framing of one frame: the five it names in the place of the ones it leaves out.
//   The key writer and the call that seats the viewport's camera read them through here, so a script hands both the same
//   numbers.
bool camera_framing_of_a_call(OperatorId op, const op::set_view &, const CameraParameters &base,
                              CameraParameters *framing, std::string *refusal);

//   One camera key written into the scene's own track: only the frame is required, and every other field the call names
//   is the one this write replaces. The caller names itself, because the refusal it can get back is read by whoever
//   called it and must not name another operator.
VerdictWith<EditData> camera_key_written(OperatorId op, const op::camera_set_key &, const EditData &);

struct MorphKeyOutcome {
    bool ok = false;
    std::string refusal;
    std::optional<EditData> value;
    bool changed = false;
};
MorphKeyOutcome morph_key_written(const EditData &edit, const ModelCells &cells, const std::string &morph,
                                  long long frame, double weight);

}
}

export namespace mmdm {
namespace operators {

//   The one table of operators a call can name: assembled once out of this layer's business files, ordered by name so
//   a lookup is a binary search, and read-only from then on.
class OperatorTable {
  public:
    static const OperatorTable &instance();

    const Operator *find(std::string_view name) const;
    const Operator &get(OperatorId id) const;

    const std::vector<Operator> &operators() const { return operators_; }

  private:
    OperatorTable();

    std::vector<Operator> operators_;
    std::array<std::size_t, kOperatorCount> by_id_{};
};

}
}

export namespace mmdm {
namespace operators {

//   One turn a candidate asks for, resolved against this model's skeleton: the bone it names and the rotation a key on it
//   carries. The rotation is the bone's own local rotation, laid as it stands and not as a turn on top of what the frame
//   already reads, so the quaternion a caller is about to write is the quaternion this call answers.
struct CrossingsTurn {
    BoneIndex bone = -1;
    Quat rotation;
};

//   The turns of one candidate, and why there are none when one of them cannot be read: a bone this model's skeleton
//   does not carry, or four numbers that are no quaternion. A turn that asks for the rotation this frame already reads
//   is not a turn here, so a candidate asking for the pose the frame stands on is the frame as it stands.
struct CrossingsCandidate {
    std::vector<CrossingsTurn> turns;
    std::string refusal;
};

//   The relations that turn one bone's numbers into another's, and the three reverse dependencies a turn cannot
//   reproduce: an enabled IK block's link and its target, a bone a frame's physics wrote back, and a bone another model
//   holds. A bone in none of them is a function of its own settled numbers and of the turn above it.
struct CrossingsDependency {
    bool append = false;
    bool ik_link = false;
    bool ik_target = false;
    bool physics = false;
    bool hangs = false;
};

//   The same relations for one frame: a chain this frame's own switch turns off does not drive its links, so neither
//   they nor its target are slow here, and a key written on a link holds.
std::vector<CrossingsDependency> the_dependencies_of(const Skeleton &skeleton,
                                                     std::span<const WorldWrittenRow> written_back, std::size_t model,
                                                     std::span<const int> hanging_of_bone, const SampledIk &switches);

//   One candidate's turns composed onto one frame: the world matrices, the bones the turns reach, and the count of the
//   ones this layer cannot reproduce. A bone is slow when it is an IK link, an IK target, physics-written, held by
//   another model - when it appends, directly or through the hierarchy, a bone of those - and every bone that appends a
//   slow bone is slow too, because its append reads that bone.
struct CrossingsComposition {
    std::vector<Mat4> world;
    std::vector<char> affected;
    std::vector<char> slow;
    std::uint32_t affected_bones = 0;
    std::uint32_t slow_bones = 0;
    std::uint32_t append_bones = 0;
    std::uint32_t ik_bones = 0;
    std::uint32_t physics_bones = 0;
    std::uint32_t plain_bones = 0;
    std::uint32_t append_source_uncomposed = 0;
    bool fast_path = false;
};

//   The frame's settled world matrices with the turned bones' subtrees recomposed locally: no evaluation door, no
//   motion sampling, no IK solve. The append rotation and the append translation are reproduced with the evaluator's own
//   formulas from the settled parent numbers.
void compose_the_turns(const ModelAsset &asset, const CrossingsPose &settled,
                       const std::vector<CrossingsDependency> &deps, const std::vector<CrossingsTurn> &turns,
                       CrossingsComposition *out);

//   The pose side of one call about candidates: the frame's settled pose read once, then one candidate's pose at a
//   time, composed when the composition can reproduce it and taken through the evaluation door when it cannot.
class TheCandidatesOfOneFrame {
  public:
    TheCandidatesOfOneFrame(const EditData &edit, const session::View &view, FrameIndex frame, std::size_t model,
                            const ModelAsset &asset, std::span<const WorldWrittenRow> written_back);

    //   The frame's own pose, taken from the one settled read this call makes of that frame, and the dependencies read
    //   off this skeleton and this frame's write-back: a property of the call rather than of a candidate.
    bool settle(const std::vector<ModelEvaluation> &settled_poses, std::string *refusal);
    const CrossingsPose &settled() const { return settled_; }

    //   One candidate's pose, in centimetres of world matrix per bone. False means the pose this frame answers does not
    //   line up with the skeleton of the asset and refusal says so; nothing is posed then.
    bool pose_of(const CrossingsGeometry &geometry, const std::vector<CrossingsTurn> &turns, CrossingsPose *out,
                 std::string *refusal);

    //   One candidate's turns, resolved against this skeleton and this frame: a bone the skeleton does not carry or a
    //   quaternion of no length refuses the call, and a turn that reads what the frame already reads is dropped.
    CrossingsCandidate turns_of(const PoseGroups &candidates, std::size_t group) const;

    //   What each bone of this skeleton cannot be keyed for at this frame, in the order the skeleton lists them.
    const std::vector<CrossingsDependency> &dependencies() const { return deps_; }

  private:
    bool pose_through_the_door(const std::vector<CrossingsTurn> &turns, CrossingsPose *out, std::string *refusal);
    std::string the_pose_is_not_this_skeleton(std::size_t bones_answered) const;

    const EditData *edit_ = nullptr;
    const session::View *view_ = nullptr;
    FrameIndex frame_ = 0;
    std::size_t model_ = 0;
    const ModelAsset *asset_ = nullptr;
    std::span<const WorldWrittenRow> written_back_;

    CrossingsPose settled_;
    std::vector<CrossingsDependency> deps_;
    CrossingsComposition composition_;
};

//   One candidate's rigid motion of every bone against the settled frame, read off the two poses.
void prepare_candidate(const CrossingsFixture &fixture, const CrossingsPose &settled, const CrossingsPose &candidate,
                       CrossingsDelta *out);

//   One bone-pair record of the answer: the two bones and the reading of the direction a to b.
struct CrossingsPairRecord {
    std::uint32_t a = 0;
    std::uint32_t b = 0;
    CrossingsReading reading;
    CrossingsReading before;
};

//   One candidate's answer: the bone pairs it touched, each with the reading it now has and the reading this frame had
//   for it, so both the sums and the signed difference against the frame are this pair or that one, added up.
struct CrossingsCandidateReading {
    std::vector<CrossingsPairRecord> pairs;
    std::uint32_t pairs_touched = 0;
    std::uint32_t touched_hits = 0;
    float touched_deepest = 0.0f;
    long long delta_hits = 0;
    float delta_depth = 0.0f;
};

void measure_candidate(CrossingsFixture &fixture, const CrossingsGeometry &geometry, const CrossingsDelta &candidate,
                       float reach, float min_depth, CrossingsCandidateReading *out);

//   What a candidate pose costs the frame it moves, read two ways: how the joints turned - the angle the one that turned
//   most went through, the mean over the bones that turned at all (a caller adds them up by multiplying with the count),
//   how many those were and which turned most - and how far the pose carried the body - the farthest a bone's own
//   position travelled, the mean over the bones that travelled, how many those were and which one went farthest. The two
//   read apart: a leaf bone turned in place moves no position at all, while a chain turned at its root and a chain turned
//   half at the root and half back one joint down carry the body very differently over the same set of angles. A bone
//   that moved by less than the pipeline's own noise neither turned nor travelled, so a candidate of no turns costs
//   nothing and names no bone.
struct CrossingsPoseCost {
    float max_degrees = 0.0f;
    float mean_degrees = 0.0f;
    std::uint32_t turned_bones = 0;
    BoneIndex worst_bone = -1;
    float farthest = 0.0f;
    float mean_travel = 0.0f;
    std::uint32_t travelled_bones = 0;
    BoneIndex farthest_bone = -1;
};

CrossingsPoseCost the_pose_cost_of(const CrossingsPose &settled, const CrossingsPose &candidate);

//   How far one bone's own position travelled between two poses, and whether it travelled at all: the pipeline's own
//   noise is the line, so every pose cost in this layer counts the same bones as moved.
bool a_bone_travelled(const Vec3 &settled, const Vec3 &now, float *travel);

}
}

export namespace mmdm {

namespace operators {

//   The cell the panel's one line and the dialog both stand on the selection: where the node at that frame hangs on,
//   whether that target still stands, the frames it is bound on, whether this frame carries a record of its own, and the
//   models it could hang on here. A node the model cannot index a record by answers selected=false and says why; nothing
//   is written.
ExternalParentCellReading external_parent_cell_of(const EditData &edit, std::size_t model, const std::string &node,
                                                  FrameIndex frame);

}
}

export namespace mmdm {
namespace operators {

//   The handles the selection puts on screen at one frame, on one pixel pair: the handles reading spells its answer from
//   this one, and the interface layer's viewport draws its segments from the same table - so what is drawn and what a
//   click can hit are one set of candidates.
HandleOverlay handle_overlay_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                const ViewportSite &site);
HandlesReading handles_of(const EditData &edit, const session::View &view, FrameIndex frame, const ViewportSite &site);

}
}

export namespace mmdm {
namespace operators {

//   The rows the timeline panel shows, spelled from this value and from the assets its own records name: the scene's
//   camera lane at the top level, then one tree per model. The store holds the one copy, and the key it stands on is
//   the value's identity together with the identity of every asset those rows were spelled from.
const values::RowModel &rows_of(const EditData &edit);

}
}

export namespace mmdm {
namespace operators {

//   The batch a beat assembled, moved out of the store. The drawing layer takes it once per beat; a batch nobody takes
//   is the only one the cell keeps.
BeatBatchSlot take_beat_batch();

}
}

export namespace mmdm {
namespace operators {
namespace gizmo_detail {

//   The frame this gesture stands on: its own cell when it landed on one, the frame the edit data recorded otherwise,
//   and the session's own frame when neither says anything. It reads the view and not a counter, so a gesture that
//   moves with the cursor cannot fall behind it.
FrameIndex frame_gesture_stands_on(const EditData &edit, const session::View &view);

//   The evaluator that holds this frame, asked for it: the pose is a store cell, so asking twice is one comparison.
const SkeletonEvaluator &machine_at(const EditData &edit, const session::View &view, FrameIndex frame);
//   The pose before write-back: the animated value the gesture writes into (physics drives a bone after this half).
const std::vector<ModelEvaluation> &pose_before_write_back(const EditData &edit, const session::View &view,
                                                           FrameIndex frame);
std::size_t model_selection_stands_on(const EditData &edit, const session::View &view);
const ModelAsset *standing_asset(const EditData &edit, const session::View &view);

//   The rotation of the world this bone is measured in on this frame: the bone it hangs on when it hangs on one of
//   another model's, its own parent otherwise. A root bone has no parent bone, so the rotation above it is read back out
//   of that bone's own world and local matrices instead of a second matrix built here.
Quat parent_world_rotation(const EditData &edit, const session::View &view, FrameIndex frame, BoneIndex bone);

//   The local space of one bone: its current pose rotation read together with the PMX local axes it wrote down,
//   never its parent's orientation.
Quat bone_local_basis(const Bone &bone, const Quat &bone_world_rotation);
Quat local_basis_of(const EditData &edit, const session::View &view, FrameIndex frame, BoneIndex bone);

//   The ray one pointer pixel casts: the pixels are the call's own (the widget that asked, or the pair a script
//   named), because a session may be asked by two differently sized canvases in the same breath.
bool pixel_ray(const EditData &edit, const session::View &view, const ViewportSite &site, FrameIndex frame, float px,
               float py, session::Ray *out, std::string *error);

Vec3 world_translation(const Mat4 &matrix);
std::string transform_text(const Mat4 &matrix);

//   Which families are drawn: one only when at least one selected bone can carry it. A controller is not a bone and
//   holds neither permission bit, so a selected controller draws both.
values::GizmoHandleFamilyReading families_to_draw(const EditData &edit, const session::View &view);

//   The request both the drawn handles and the hit test read: the pivot this frame puts the selection on, the local
//   axes' basis, and the pixels the call named. One request, so drawing and hitting cannot drift apart.
bool hit_request_of(const EditData &edit, const session::View &view, FrameIndex frame, const ViewportSite &site,
                    values::GizmoHitRequest *out, std::string *error);

//   The gesture a pointer or a key gave up on: the drag cells go and the rest of the cell (the frame it stands on, the
//   pixels it was opened on, the grab it was armed with) stays where it was. One answer for every door that lets a
//   drag go.
session::GizmoGesture gesture_after_drag_let_go(const session::GizmoGesture &gesture);

//   The key a gesture step is answered by: the stable inputs of the held drag, the frame and the pointer. It is not the
//   view's identity: the step writes the view, so the identity a replay asks with has already moved; and it is not the
//   gesture's output cells, which are what this key computes.
Identity drag_key_of(const session::GizmoGesture &gesture, const session::View &view, const ViewportSite &site,
                     float px, float py);

}
}
}

export namespace mmdm {
namespace operators {

//   The pointer at one moment: where it stands, in which pixels, and how a click changes the selection. The pixels are
//   the call's own site and not a cell of any value: the same session may be asked by two differently sized canvases.
struct GestureAt {
    float px = 0.0f;
    float py = 0.0f;
    ViewportSite site;
    values::SelectMode mode = values::SelectMode::Replace;
    bool shift = false;
    bool ctrl = false;
    bool alt = false;
};

//   A keyboard drag (G / R): no handle is hit first; whatever the selection names is the subject.
struct ModalDrag {
    session::GizmoDragSpec spec;
    float px = 0.0f;
    float py = 0.0f;
    ViewportSite site;
};

//   A pointer press: a plain pick when nothing is armed, or the drag whose spec the caller armed. The grab cells are
//   the ones a handle-first press reads, so the door that owns the keyboard decides them once.
struct GestureBegin {
    GestureAt at;
    bool drag_armed = false;
    session::GizmoDragSpec drag_spec;
    bool grab_armed = false;
    session::GizmoDragSpec grab_spec;
    values::GizmoHandleMode grab_mode = values::GizmoHandleMode::Translate;
};

//   What one gesture step did: the view it wrote, whether the store answered the step instead of computing it, and the
//   cells a reader names. A refusal is not an exception: the view it was handed is the view it hands back.
struct GestureStep {
    session::View view;
    bool ok = true;
    std::string problem;
    bool store_hit = false;
    std::size_t moved_bones = 0;
    std::string axis_name;
    float amount = 0.0f;
    bool snapped = false;
    std::string controller;
    bool moved_camera = false;
    values::GizmoFeedback feedback;
};

class GizmoMachine {
  public:
    //   The pointer went down. Armed, the drag begins on what the click picked; a handle under the pointer is grabbed
    //   first when the grab is armed. Nothing is armed: this is a pick and only the selection moves.
    GestureStep gesture_begins(const GestureBegin &request, const EditData &edit, const session::View &view,
                               const session::EditStack &history) const;
    //   A keyboard drag begins where the pointer stands: no handle, no pick, the selection is the subject.
    GestureStep gesture_begins_a_modal_drag(const ModalDrag &request, const EditData &edit, const session::View &view,
                                            const session::EditStack &history) const;
    //   The pointer moved while the drag is held: the drag math, the key-space conversion, the candidate pose, and the
    //   frame evaluated with that candidate.
    GestureStep gesture_moves(const GestureAt &request, const EditData &edit, const session::View &view,
                              const session::EditStack &history) const;
    //   The pointer let go: the drag ends and the candidate stays where the drag put it, until Return writes it or Esc
    //   drops it.
    GestureStep gesture_ends(const GestureAt &request, const EditData &edit, const session::View &view,
                             const session::EditStack &history) const;
    //   Esc: the drag and the candidate both go; no key is written.
    GestureStep gesture_is_cancelled(const EditData &edit, const session::View &view,
                                     const session::EditStack &history) const;
    //   A G / R axis key or an exclusion key changes the running modal drag in place: the snapshot it started on stays
    //   and the original motion is read again along the new axis, space or constraint.
    GestureStep gesture_reconstrains_modal(const ModalDrag &request, const EditData &edit, const session::View &view,
                                           const session::EditStack &history) const;
    //   One typing key (a digit, the point, a sign or backspace) edits the number the running drag previews.
    GestureStep gesture_types_a_key(const std::string &token, const EditData &edit, const session::View &view,
                                    const session::EditStack &history) const;

    //   A reading: which handle the pointer is over. It writes nothing, so asking does not move the gesture on.
    values::GizmoHandleHit handle_under_pointer(const GestureAt &request, const EditData &edit,
                                                const session::View &view) const;
};

GizmoMachine &gizmo_machine();

}
}
