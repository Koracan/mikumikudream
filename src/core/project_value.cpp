#include "core/project_value.h"

#include <utility>

namespace mmdm {

namespace {

void write_unknown(CanonicalBytes &out, const std::vector<ProjectUnknownMember> &members) {
    out.size(members.size());
    for (const ProjectUnknownMember &member : members)
        out.text(member.text);
}

void write_objects(CanonicalBytes &out, const std::vector<SceneObject> &objects) {
    out.size(objects.size());
    for (const SceneObject &object : objects) {
        out.i64(static_cast<long long>(object.kind));
        out.size(object.index);
        out.text(object.name);
    }
}

}

TimelineValue::TimelineValue() { identity_ = compute(); }

TimelineValue::TimelineValue(FrameIndex start_frame, int fps, bool end_pinned, FrameIndex pinned_end)
    : start_frame_(start_frame), fps_(fps), end_pinned_(end_pinned), pinned_end_(pinned_end) {
    identity_ = compute();
}

Identity TimelineValue::compute() const {
    CanonicalBytes payload;
    payload.i64(start_frame_);
    payload.i64(fps_);
    payload.flag(end_pinned_);
    payload.i64(pinned_end_);
    return merkle_identity("edit-data.timeline", nullptr, 0, payload.value());
}

ProjectValue::ProjectValue() { identity_ = compute(); }

ProjectValue::ProjectValue(TimelineValue timeline, int identity_cursor, Vec3 gravity, std::vector<SceneObject> objects,
                           ProjectViewport viewport, ProjectSessionOptions session,
                           std::vector<ProjectUnknownMember> unknown,
                           std::vector<ProjectUnknownMember> transform_unknown,
                           std::vector<ProjectUnknownMember> timeline_unknown,
                           std::vector<ProjectUnknownMember> scene_unknown)
    : timeline_(std::move(timeline)), identity_cursor_(identity_cursor), gravity_(gravity),
      objects_(std::move(objects)), viewport_(std::move(viewport)), session_(std::move(session)),
      unknown_(std::move(unknown)), transform_unknown_(std::move(transform_unknown)),
      timeline_unknown_(std::move(timeline_unknown)), scene_unknown_(std::move(scene_unknown)) {
    identity_ = compute();
}

Identity ProjectValue::compute() const {
    const Identity children[1] = {timeline_.identity()};
    CanonicalBytes payload;
    payload.i64(identity_cursor_);
    payload.vec3(gravity_);
    write_objects(payload, objects_);
    //   The document's viewport carries the frame the cursor stands on and the aspect the call brings in; neither
    //   is an input of the document, so only what this version does not read goes in here.
    write_unknown(payload, viewport_.unknown);
    write_unknown(payload, session_.unknown);
    write_unknown(payload, unknown_);
    write_unknown(payload, transform_unknown_);
    write_unknown(payload, timeline_unknown_);
    write_unknown(payload, scene_unknown_);
    return merkle_identity("edit-data.project", children, 1, payload.value());
}

}
