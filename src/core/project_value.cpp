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
                           std::vector<ProjectUnknownMember> scene_unknown, std::string format, int end_record,
                           int end_live)
    : timeline_(std::move(timeline)), identity_cursor_(identity_cursor), gravity_(gravity),
      objects_(std::move(objects)), viewport_(std::move(viewport)), session_(std::move(session)),
      unknown_(std::move(unknown)), transform_unknown_(std::move(transform_unknown)),
      timeline_unknown_(std::move(timeline_unknown)), scene_unknown_(std::move(scene_unknown)),
      format_(std::move(format)), end_record_(end_record), end_live_(end_live) {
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
    //   The two session cells that change what a frame evaluates to are part of what this document is: a document
    //   run on another profile or on another substep count answers with other bytes. The frame cache switch does not
    //   (it changes only how fast), so it is not here.
    payload.text(session_.profile);
    payload.i64(session_.substeps);
    write_unknown(payload, session_.unknown);
    write_unknown(payload, unknown_);
    write_unknown(payload, transform_unknown_);
    write_unknown(payload, timeline_unknown_);
    write_unknown(payload, scene_unknown_);
    //   The two end records are written down, so they are part of what this value is: a document that records another
    //   end is another document. The format tag is not: it is the writer's (a value that never came from a file holds
    //   an empty one), so hashing it would make the same project another document after its own save.
    payload.i64(end_record_);
    payload.i64(end_live_);
    return merkle_identity("edit-data.project", children, 1, payload.value());
}

ProjectValue the_project_with_gravity(const ProjectValue &value, Vec3 gravity) {
    return ProjectValue(value.timeline(), value.identity_cursor(), gravity, value.objects(), value.viewport(),
                        value.session(), value.unknown(), value.transform_unknown(), value.timeline_unknown(),
                        value.scene_unknown(), value.format(), value.end_record(), value.end_live());
}

ProjectValue the_project_with_the_run_options(const ProjectValue &value, float camera_aspect,
                                              const std::string &profile, int substeps, bool frame_cache) {
    ProjectViewport viewport = value.viewport();
    viewport.camera_aspect = camera_aspect;
    ProjectSessionOptions session = value.session();
    session.profile = profile;
    session.substeps = substeps;
    session.frame_cache = frame_cache;
    return ProjectValue(value.timeline(), value.identity_cursor(), value.gravity(), value.objects(),
                        std::move(viewport), std::move(session), value.unknown(), value.transform_unknown(),
                        value.timeline_unknown(), value.scene_unknown(), value.format(), value.end_record(),
                        value.end_live());
}

ProjectValue the_project_with_the_timeline(const ProjectValue &value, TimelineValue timeline) {
    return ProjectValue(std::move(timeline), value.identity_cursor(), value.gravity(), value.objects(),
                        value.viewport(), value.session(), value.unknown(), value.transform_unknown(),
                        value.timeline_unknown(), value.scene_unknown(), value.format(), value.end_record(),
                        value.end_live());
}

}
