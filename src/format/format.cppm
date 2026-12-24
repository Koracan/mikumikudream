module;

#include <cstddef>
#include <cstdint>
#include <iterator>
#include <limits>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

export module mmdm.format;

import mmdm.edit;
import mmdm.model;
import mmdm.physics;
import mmdm.project;
import mmdm.types;

export namespace mmdm {
namespace format {

//   One model of the document: the identity every reading names it by, the file it comes from, and the motion that
//   came with it. Where the model stands is a key of that motion, on its root bone.
struct ProjectModel {
    int identity = 0;
    std::string reference;
    Motion motion;
};

//   The span of the timeline: the frame it starts on and the frame rate its numbers are read at.
struct ProjectTimeline {
    int fps = kTimelineFPS;
    FrameIndex start = 0;
};

//   The physics segment of a document: the gravity it starts from, in MMD's units (one unit is about 8cm), and the
//   pre-roll it declares for itself - all four cells of the profile's own segment, or none of them.
struct ProjectPhysics {
    Vec3 gravity = kDefaultGravity;
    PrerollOverride preroll;
};

struct ProjectScene {
    std::vector<ProjectModel> models;
    std::vector<SceneObject> objects;
    std::vector<CameraKeyframe> camera_keys;
    ProjectTimeline timeline;
    ProjectPhysics physics;
};

//   A project file's document: the scene, the viewport a call opens it with, and the session options a run takes.
struct ProjectDocument {
    ProjectScene scene;
    ProjectViewport viewport;
    ProjectSessionOptions session;
};

struct ProjectDocument;

constexpr char kHexDigits[] = "0123456789abcdef";

//   The names a closed set spells, in the order its ordinals run.
struct ClosedSet {
    const char *const *names = nullptr;
    std::size_t count = 0;
};

//   What a row says beyond its member pointer: the values it holds, and the names a closed set spells. A row with
//   nothing to say holds every value its type holds, so the default one is the common case.
struct Rules {
    bool bounded = false;
    long long minimum = 0;
    long long maximum = 0;
    bool positive = false;
    ClosedSet closed;
};

//   A place in a document: a member and the member above it, or one element of an array and the array above it. It is
//   a chain of pointers turned into text only when a rejection names it, so walking a document spells no path. A
//   member also knows which row of its structure's table it is, because an encoding that writes no member names finds
//   a member by that number alone.
class Path {
  public:
    explicit Path(std::string_view name) : name_(name) {}

    Path member(std::string_view name, std::size_t row) const { return Path(this, name, row); }
    Path element(std::size_t index) const { return Path(this, index); }

    std::string_view name() const { return name_; }
    std::size_t row() const { return row_; }
    bool is_element() const { return is_element_; }
    std::size_t index() const { return index_; }

    std::string text() const;

  private:
    Path(const Path *parent, std::string_view name, std::size_t row) : parent_(parent), name_(name), row_(row) {}
    Path(const Path *parent, std::size_t index)
        : parent_(parent), name_(parent->name_), row_(parent->row_), index_(index), is_element_(true) {}

    void append_to(std::string *out) const;

    const Path *parent_ = nullptr;
    std::string_view name_;
    std::size_t row_ = 0;
    std::size_t index_ = 0;
    bool is_element_ = false;
};

//   The writing side of one encoding: the traversal says what a document holds, an encoder says what those bytes look
//   like. There is one seam per type a table can name, so a member whose type has no seam does not compile.
class Encoder {
  public:
    virtual ~Encoder() = default;

    virtual bool begin_document() = 0;
    virtual bool end_document() = 0;

    //   How many rows the structure at "at" has: an encoding that writes no member names needs that count to know how
    //   long its presence bits are.
    virtual bool begin_object(const Path &at, std::size_t rows) = 0;
    virtual bool end_object() = 0;
    virtual bool begin_array(const Path &at, std::size_t count) = 0;
    virtual bool end_array() = 0;
    virtual bool begin_inline_array(const Path &at, std::size_t count) = 0;
    virtual bool end_inline_array() = 0;

    virtual bool integer(const Path &at, long long value) = 0;
    virtual bool real(const Path &at, float value) = 0;
    virtual bool flag(const Path &at, bool value) = 0;
    virtual bool text(const Path &at, const std::string &bytes) = 0;
    virtual bool named(const Path &at, const ClosedSet &names, int ordinal) = 0;

    //   Whether this encoding leaves out a member that holds exactly what a default-constructed structure holds.
    virtual bool leaves_defaults_out() const = 0;

    //   The walk itself refuses a value no encoding may carry, so the rule that refuses it lives in one place rather
    //   than once per encoding.
    virtual void refuse(std::string why) = 0;

    virtual const std::string &error() const = 0;
};

//   The reading side of one encoding, the mirror of an Encoder seam for seam. What a member may hold comes back in
//   the Rules its row carries, so the decoder refuses an out of range value at the same place it reads it.
class Decoder {
  public:
    virtual ~Decoder() = default;

    virtual bool begin_document() = 0;
    virtual bool end_document() = 0;

    virtual bool begin_object(const Path &at, std::size_t rows) = 0;
    virtual bool end_object(const Path &at) = 0;
    virtual bool begin_array(const Path &at, std::size_t *count) = 0;
    virtual bool end_array() = 0;
    virtual bool begin_inline_array(const Path &at, std::size_t count) = 0;
    virtual bool end_inline_array() = 0;

    virtual bool integer(const Path &at, const Rules &rules, long long *out) = 0;
    virtual bool real(const Path &at, const Rules &rules, float *out) = 0;
    virtual bool flag(const Path &at, bool *out) = 0;
    virtual bool text(const Path &at, std::string *out) = 0;
    virtual bool named(const Path &at, const ClosedSet &names, int *ordinal) = 0;

    //   Whether this file wrote the member at "at": an encoding that leaves default members out says no, and the
    //   reader then keeps the default the member already holds instead of reading bytes that are not there.
    virtual bool present(const Path &at) = 0;

    //   The walk itself refuses a value no encoding may carry, so the rule that refuses it lives in one place rather
    //   than once per encoding.
    virtual void refuse(std::string why) = 0;

    virtual const std::string &error() const = 0;
};

//   The one walk of the table: every encoding reads and writes a document through these two and nothing else.
bool write_document(Encoder &out, const ProjectDocument &doc);
bool read_document(Decoder &in, ProjectDocument *doc);

//   The text encoding: two spaces of indent, LF, one member per line in table order, and a wrapper that says which
//   format the file is before the document starts.
bool write_text(const ProjectDocument &doc, std::string *out, std::string *error);
bool read_text(const std::string &text, ProjectDocument *out, std::string *error);

//   The binary encoding: the body is one structure deep after another with no member names, so the header that says
//   which format and which compression it is, is the only thing in the file that spells anything.
bool write_binary(const ProjectDocument &doc, std::string *out, std::string *error);
bool read_binary(const std::string &bytes, ProjectDocument *out, std::string *error);

//   The tag a row's seam is chosen by. The member's type says which one it is, so a table never spells a tag and a
//   type without a tag is a compile error at the row that names it.
enum class Tag { Integer, Real, Flag, Text, Kind, Vec3, Vec4, Curve, Object, Array };

template <class T> struct TagOf;

template <> struct TagOf<int> {
    static constexpr Tag tag = Tag::Integer;
    static constexpr std::string_view name = "int";
};
template <> struct TagOf<std::size_t> {
    static constexpr Tag tag = Tag::Integer;
    static constexpr std::string_view name = "size";
};
template <> struct TagOf<float> {
    static constexpr Tag tag = Tag::Real;
    static constexpr std::string_view name = "real";
};
template <> struct TagOf<bool> {
    static constexpr Tag tag = Tag::Flag;
    static constexpr std::string_view name = "flag";
};
template <> struct TagOf<std::string> {
    static constexpr Tag tag = Tag::Text;
    static constexpr std::string_view name = "text";
};
template <> struct TagOf<SceneObject::Kind> {
    static constexpr Tag tag = Tag::Kind;
    static constexpr std::string_view name = "kind";
};
template <> struct TagOf<Vec3> {
    static constexpr Tag tag = Tag::Vec3;
    static constexpr std::string_view name = "vec3";
};
template <> struct TagOf<Vec4> {
    static constexpr Tag tag = Tag::Vec4;
    static constexpr std::string_view name = "vec4";
};
template <> struct TagOf<InterpolationCurve> {
    static constexpr Tag tag = Tag::Curve;
    static constexpr std::string_view name = "curve";
};
template <> struct TagOf<ProjectModel> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "model";
};
template <> struct TagOf<ProjectTimeline> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "timeline";
};
template <> struct TagOf<PhysicsPrerollSettings> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "preroll-settings";
};
template <> struct TagOf<PrerollOverride> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "preroll";
};
template <> struct TagOf<PrerollSeed> {
    static constexpr Tag tag = Tag::Kind;
    static constexpr std::string_view name = "seed";
};
template <> struct TagOf<ProjectPhysics> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "physics";
};
template <> struct TagOf<ProjectScene> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "scene";
};
template <> struct TagOf<ProjectDocument> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "document";
};
template <> struct TagOf<ProjectViewport> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "viewport";
};
template <> struct TagOf<ProjectSessionOptions> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "session";
};
template <> struct TagOf<SceneObject> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "object";
};
template <> struct TagOf<CameraKeyframe> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "camera-key";
};
template <> struct TagOf<BoneKeyframe> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "bone-key";
};
template <> struct TagOf<BoneTrack> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "bone-track";
};
template <> struct TagOf<MorphKeyframe> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "morph-key";
};
template <> struct TagOf<ExternalParentKeyframe> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "external-parent-key";
};
template <> struct TagOf<ExternalParentTrack> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "external-parent-track";
};
template <> struct TagOf<MorphTrack> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "morph-track";
};
template <> struct TagOf<IkKeyframe> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "ik-key";
};
template <> struct TagOf<IkTrack> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "ik-track";
};
template <> struct TagOf<ControllerTrack> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "controller-track";
};
template <> struct TagOf<Motion> {
    static constexpr Tag tag = Tag::Object;
    static constexpr std::string_view name = "motion";
};
template <class T> struct TagOf<std::vector<T>> {
    static constexpr Tag tag = Tag::Array;
    static constexpr std::string_view name = TagOf<T>::name;
};

//   The names a scene object's kind spells, in the order its ordinals run.
inline constexpr const char *kSceneObjectKinds[] = {"model-instance", "accessory"};

//   Every channel of an interpolation curve is a byte; one range states that for the reader and the schema.
inline constexpr long long kCurveChannelMinimum = 0;
inline constexpr long long kCurveChannelMaximum = 255;

//   The constraint factories a row's rules come from. They are members so a table reads f.refuse(...) beside the
//   member pointer it constrains, and static so every visitor of the table answers the same spellings.
struct RulesFor {
    static Rules text() { return Rules{}; }
    static Rules refuse(long long minimum, long long maximum) {
        Rules rules;
        rules.bounded = true;
        rules.minimum = minimum;
        rules.maximum = maximum;
        return rules;
    }
    static Rules positive() {
        Rules rules;
        rules.positive = true;
        return rules;
    }
    static Rules named(const char *const *names, std::size_t count) {
        Rules rules;
        rules.closed.names = names;
        rules.closed.count = count;
        return rules;
    }
};

//   The tables. One row per member, in the order the file writes them; a member's default lives in its own
//   initializer and nowhere else, so no row repeats it.
//
template <class Visitor> void describe(const ProjectModel &v, Visitor &f) {
    f.field("identity", &ProjectModel::identity, f.refuse(1, 2147483647));
    f.field("reference", &ProjectModel::reference, f.text());
    f.field("motion", &ProjectModel::motion);
}

//   A model's motion writes its five track lists and nothing else: the last frame and the model a file was made for
//   are facts about the keys, so they are read off the tracks rather than stored beside them.
template <class Visitor> void describe(const Motion &v, Visitor &f) {
    f.field("bone_tracks", &Motion::bone_tracks);
    f.field("morph_tracks", &Motion::morph_tracks);
    f.field("ik_tracks", &Motion::ik_tracks);
    f.field("controller_tracks", &Motion::controller_tracks);
    f.field("external_parent_tracks", &Motion::external_parent_tracks);
    f.field("camera_keys", &Motion::camera_keyframes);
}

template <class Visitor> void describe(const ExternalParentTrack &v, Visitor &f) {
    f.field("name", &ExternalParentTrack::node_name, f.text());
    f.field("keys", &ExternalParentTrack::keyframes);
}

template <class Visitor> void describe(const ExternalParentKeyframe &v, Visitor &f) {
    f.field("frame", &ExternalParentKeyframe::frame);
    f.field("target_model", &ExternalParentKeyframe::target_model, f.refuse(0, 2147483647));
    f.field("target_bone", &ExternalParentKeyframe::target_bone, f.text());
}

template <class Visitor> void describe(const BoneTrack &v, Visitor &f) {
    f.field("name", &BoneTrack::bone_name, f.text());
    f.field("keys", &BoneTrack::keyframes);
}

template <class Visitor> void describe(const BoneKeyframe &v, Visitor &f) {
    f.field("frame", &BoneKeyframe::frame);
    f.field("translation", &BoneKeyframe::translation);
    f.field("rotation", &BoneKeyframe::rotation);
    f.field("ix", &BoneKeyframe::ix);
    f.field("iy", &BoneKeyframe::iy);
    f.field("iz", &BoneKeyframe::iz);
    f.field("irotation", &BoneKeyframe::irotation);
    f.field("physics", &BoneKeyframe::physics_simulation_enabled);
    f.field("file_record", &BoneKeyframe::file_record);
}

template <class Visitor> void describe(const MorphTrack &v, Visitor &f) {
    f.field("name", &MorphTrack::morph_name, f.text());
    f.field("keys", &MorphTrack::keyframes);
}

template <class Visitor> void describe(const MorphKeyframe &v, Visitor &f) {
    f.field("frame", &MorphKeyframe::frame);
    f.field("weight", &MorphKeyframe::weight);
    f.field("file_record", &MorphKeyframe::file_record);
}

template <class Visitor> void describe(const IkTrack &v, Visitor &f) {
    f.field("name", &IkTrack::bone_name, f.text());
    f.field("keys", &IkTrack::keyframes);
}

template <class Visitor> void describe(const IkKeyframe &v, Visitor &f) {
    f.field("frame", &IkKeyframe::frame);
    f.field("enabled", &IkKeyframe::enabled);
}

template <class Visitor> void describe(const ControllerTrack &v, Visitor &f) {
    f.field("name", &ControllerTrack::name, f.text());
    f.field("keys", &ControllerTrack::keyframes);
}

template <class Visitor> void describe(const ProjectTimeline &v, Visitor &f) {
    f.field("fps", &ProjectTimeline::fps);
    f.field("start", &ProjectTimeline::start);
}

//   The four cells a pre-roll is made of, each row with the bounds a file may state for it: the start is one of the
//   names the seed layer spells, and a length is a physics step count, so a negative one is no value at all.
template <class Visitor> void describe(const PhysicsPrerollSettings &v, Visitor &f) {
    const PrerollSeedNames seeds = preroll_seed_names();
    f.field("seed", &PhysicsPrerollSettings::seed, f.named(seeds.names, seeds.count));
    f.field("blend_steps", &PhysicsPrerollSettings::blend_steps, f.refuse(0, std::numeric_limits<int>::max()));
    f.field("hold_steps", &PhysicsPrerollSettings::hold_steps, f.refuse(0, std::numeric_limits<int>::max()));
    f.field("curve", &PhysicsPrerollSettings::curve);
}

//   A document's own pre-roll: whether it declares one at all, and the four cells it declares. A document that declares
//   none reads the profile's segment.
template <class Visitor> void describe(const PrerollOverride &v, Visitor &f) {
    f.field("overridden", &PrerollOverride::overridden);
    f.field("settings", &PrerollOverride::settings);
}

template <class Visitor> void describe(const ProjectPhysics &v, Visitor &f) {
    f.field("gravity", &ProjectPhysics::gravity);
    f.field("preroll", &ProjectPhysics::preroll);
}

template <class Visitor> void describe(const ProjectScene &v, Visitor &f) {
    f.field("models", &ProjectScene::models);
    f.field("objects", &ProjectScene::objects);
    f.field("camera_keys", &ProjectScene::camera_keys);
    f.field("timeline", &ProjectScene::timeline);
    f.field("physics", &ProjectScene::physics);
}

template <class Visitor> void describe(const ProjectDocument &v, Visitor &f) {
    f.field("scene", &ProjectDocument::scene);
    f.field("viewport", &ProjectDocument::viewport);
    f.field("session", &ProjectDocument::session);
}

template <class Visitor> void describe(const ProjectViewport &v, Visitor &f) {
    f.field("camera_aspect", &ProjectViewport::camera_aspect, f.positive());
    f.field("frame", &ProjectViewport::frame);
}

template <class Visitor> void describe(const ProjectSessionOptions &v, Visitor &f) {
    f.field("profile", &ProjectSessionOptions::profile, f.text());
    f.field("substeps", &ProjectSessionOptions::substeps);
    f.field("physics", &ProjectSessionOptions::physics);
}

template <class Visitor> void describe(const SceneObject &v, Visitor &f) {
    f.field("kind", &SceneObject::kind, f.named(kSceneObjectKinds, std::size(kSceneObjectKinds)));
    f.field("index", &SceneObject::index);
    f.field("name", &SceneObject::name, f.text());
}

template <class Visitor> void describe(const CameraKeyframe &v, Visitor &f) {
    f.field("frame", &CameraKeyframe::frame);
    f.field("look_at", &CameraKeyframe::look_at);
    f.field("rotation", &CameraKeyframe::rotation);
    f.field("distance", &CameraKeyframe::distance);
    f.field("fov", &CameraKeyframe::fov);
    f.field("perspective", &CameraKeyframe::perspective);
    f.field("ix", &CameraKeyframe::ix);
    f.field("iy", &CameraKeyframe::iy);
    f.field("iz", &CameraKeyframe::iz);
    f.field("irotation", &CameraKeyframe::irotation);
    f.field("idistance", &CameraKeyframe::idistance);
    f.field("ifov", &CameraKeyframe::ifov);
}

//   Whether a member holds exactly what a default-constructed structure holds, which is the one thing an encoding
//   that leaves defaults out has to know. Floats are compared by their bits, so -0.0 is a value of its own.
bool holds_default(float value, float def);
bool holds_default(int value, int def);
bool holds_default(std::size_t value, std::size_t def);
bool holds_default(bool value, bool def);
bool holds_default(const std::string &value, const std::string &def);
bool holds_default(const Vec3 &value, const Vec3 &def);
bool holds_default(const Vec4 &value, const Vec4 &def);
bool holds_default(const InterpolationCurve &value, const InterpolationCurve &def);
bool holds_default(SceneObject::Kind value, SceneObject::Kind def);
bool holds_default(PrerollSeed value, PrerollSeed def);

template <class T> bool holds_default(const T &value, const T &def);

template <class U> bool holds_default(const std::vector<U> &value, const std::vector<U> &def) {
    if (value.size() != def.size())
        return false;
    for (std::size_t index = 0; index < value.size(); index++) {
        if (!holds_default(value[index], def[index]))
            return false;
    }
    return true;
}

//   A described structure holds its default when every one of its rows does.
template <class T> struct FieldComparer : RulesFor {
    FieldComparer(const T &mine, const T &def) : mine(mine), def(def) {}

    const T &mine;
    const T &def;
    bool same = true;

    template <class M> void field(const char *, M T::*member, const Rules & = Rules{}) {
        if (!same)
            return;
        same = holds_default(mine.*member, def.*member);
    }
};

template <class T> bool holds_default(const T &value, const T &def) {
    FieldComparer<T> comparer{value, def};
    describe(value, comparer);
    return comparer.same;
}

//   A visitor that writes the document it walks: each row hands its member to the encoder's seam for that type. The
//   row's number is the one the table gives it, and an encoding that writes no member names finds it by that number.
template <class T> struct FieldWriter : RulesFor {
    FieldWriter(Encoder &out, const Path &at, const T &value) : out(out), at(at), value(value) {}

    Encoder &out;
    const Path &at;
    const T &value;
    const T defaults{};
    std::size_t row = 0;
    bool ok = true;

    template <class M> void field(const char *name, M T::*member, const Rules &rules = Rules{});
};

//   A visitor that fills the document it walks, through the decoder's seam for the same types.
template <class T> struct FieldReader : RulesFor {
    FieldReader(Decoder &in, const Path &at, T &value) : in(in), at(at), value(value) {}

    Decoder &in;
    const Path &at;
    T &value;
    std::size_t row = 0;
    bool ok = true;

    template <class M> void field(const char *name, M T::*member, const Rules &rules = Rules{});
};

//   How many rows the structure at hand has: an encoding that writes no member names needs the count of a structure
//   before it can say which of its members are there.
template <class T> struct RowCounter : RulesFor {
    std::size_t rows = 0;
    template <class M> void field(const char *, M T::*, const Rules & = Rules{}) { rows++; }
};

template <class T> std::size_t row_count(const T &value) {
    RowCounter<T> counter;
    describe(value, counter);
    return counter.rows;
}

//   The values a row's Rules allow, refused in the one place both encodings read them, so an out of range number is
//   named the same way whichever encoding carried it.
bool check_integer(const Path &at, long long value, const Rules &rules, std::string *error);
bool check_real(const Path &at, float value, const Rules &rules, std::string *error);

bool encode_value(Encoder &out, const Path &at, int value, const Rules &rules);
bool encode_value(Encoder &out, const Path &at, std::size_t value, const Rules &rules);
bool encode_value(Encoder &out, const Path &at, float value, const Rules &rules);
bool encode_value(Encoder &out, const Path &at, bool value, const Rules &rules);
bool encode_value(Encoder &out, const Path &at, const std::string &value, const Rules &rules);
bool encode_value(Encoder &out, const Path &at, SceneObject::Kind value, const Rules &rules);
bool encode_value(Encoder &out, const Path &at, PrerollSeed value, const Rules &rules);
bool encode_value(Encoder &out, const Path &at, const Vec3 &value, const Rules &rules);
bool encode_value(Encoder &out, const Path &at, const Vec4 &value, const Rules &rules);
bool encode_value(Encoder &out, const Path &at, const InterpolationCurve &value, const Rules &rules);

bool decode_value(Decoder &in, const Path &at, int *out, const Rules &rules);
bool decode_value(Decoder &in, const Path &at, std::size_t *out, const Rules &rules);
bool decode_value(Decoder &in, const Path &at, float *out, const Rules &rules);
bool decode_value(Decoder &in, const Path &at, bool *out, const Rules &rules);
bool decode_value(Decoder &in, const Path &at, std::string *out, const Rules &rules);
bool decode_value(Decoder &in, const Path &at, SceneObject::Kind *out, const Rules &rules);
bool decode_value(Decoder &in, const Path &at, PrerollSeed *out, const Rules &rules);
bool decode_value(Decoder &in, const Path &at, Vec3 *out, const Rules &rules);
bool decode_value(Decoder &in, const Path &at, Vec4 *out, const Rules &rules);
bool decode_value(Decoder &in, const Path &at, InterpolationCurve *out, const Rules &rules);

template <class T> bool encode_value(Encoder &out, const Path &at, const T &value, const Rules &) {
    if (!out.begin_object(at, row_count(value)))
        return false;
    FieldWriter<T> writer{out, at, value};
    describe(value, writer);
    if (!writer.ok)
        return false;
    return out.end_object();
}

template <class T> bool decode_value(Decoder &in, const Path &at, T *out, const Rules &) {
    if (!in.begin_object(at, row_count(*out)))
        return false;
    FieldReader<T> reader{in, at, *out};
    describe(*out, reader);
    if (!reader.ok)
        return false;
    return in.end_object(at);
}

template <class U> bool encode_value(Encoder &out, const Path &at, const std::vector<U> &list, const Rules &) {
    if (!out.begin_array(at, list.size()))
        return false;
    for (std::size_t index = 0; index < list.size(); index++) {
        const Path element = at.element(index);
        if (!encode_value(out, element, list[index], Rules{}))
            return false;
    }
    return out.end_array();
}

template <class U> bool decode_value(Decoder &in, const Path &at, std::vector<U> *out, const Rules &) {
    std::size_t count = 0;
    if (!in.begin_array(at, &count))
        return false;
    out->clear();
    for (std::size_t index = 0; index < count; index++) {
        const Path element = at.element(index);
        U value{};
        if (!decode_value(in, element, &value, Rules{}))
            return false;
        out->push_back(std::move(value));
    }
    return in.end_array();
}

template <class T> template <class M> void FieldWriter<T>::field(const char *name, M T::*member, const Rules &rules) {
    const std::size_t index = row++;
    if (!ok)
        return;
    const Path child = at.member(name, index);
    if (out.leaves_defaults_out() && holds_default(value.*member, defaults.*member))
        return;
    ok = encode_value(out, child, value.*member, rules);
}

template <class T> template <class M> void FieldReader<T>::field(const char *name, M T::*member, const Rules &rules) {
    const std::size_t index = row++;
    if (!ok)
        return;
    const Path child = at.member(name, index);
    if (!in.present(child))
        return;
    ok = decode_value(in, child, &(value.*member), rules);
}

//   The canonical text the format number is a digest of: one ASCII line per row, in table order, defaults written by
//   their bits. It has to spell the same bytes in every compiler, or one table would answer with two numbers.
std::string canonical_text();

//   The encodings one layout is written in. This build has the text one; it refuses the other by name rather than
//   write a file the reader would refuse.
enum class Encoding { Binary, Text, kCount };

//   The names they spell, in the order their ordinals run: every list of them is read off this one table.
inline constexpr const char *kEncodingNames[] = {"binary", "text"};
static_assert(std::size(kEncodingNames) == static_cast<std::size_t>(Encoding::kCount));

const char *encoding_name(Encoding encoding);
bool encoding_from_name(std::string_view name, Encoding *encoding);

//   The eight lower case hex digits that name the layout: the first four bytes of the digest of every table's
//   canonical text. Every encoding writes this same string, so a file says which shape it is.
std::string_view format_number();

bool write_project(const ProjectDocument &doc, Encoding encoding, std::vector<std::uint8_t> *out, std::string *error);
bool read_project(const std::vector<std::uint8_t> &bytes, ProjectDocument *out, std::string *error);

//   The document's JSON Schema, generated from the same tables both encodings walk: draft 2020-12, with the format
//   number as its $id. It describes what a document may hold rather than what either encoding writes, and the rules
//   no keyword can state are named in its own description.
bool project_schema(std::string *out, std::string *error);

}
}
