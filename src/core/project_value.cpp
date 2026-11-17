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

ProjectValue::ProjectValue() {
    body_ = std::make_shared<const Body>();
    identity_ = compute();
}

ProjectValue::ProjectValue(TimelineValue timeline, int identity_cursor, Vec3 gravity, std::vector<SceneObject> objects,
                           ProjectViewport viewport, ProjectSessionOptions session,
                           std::vector<ProjectUnknownMember> unknown,
                           std::vector<ProjectUnknownMember> transform_unknown,
                           std::vector<ProjectUnknownMember> timeline_unknown,
                           std::vector<ProjectUnknownMember> scene_unknown, std::string format, int end_record,
                           int end_live) {
    auto body = std::make_shared<Body>();
    body->timeline = std::move(timeline);
    body->identity_cursor = identity_cursor;
    body->gravity = gravity;
    body->objects = std::move(objects);
    body->viewport = std::move(viewport);
    body->session = std::move(session);
    body->unknown = std::move(unknown);
    body->transform_unknown = std::move(transform_unknown);
    body->timeline_unknown = std::move(timeline_unknown);
    body->scene_unknown = std::move(scene_unknown);
    body->format = std::move(format);
    body->end_record = end_record;
    body->end_live = end_live;
    body_ = std::move(body);
    identity_ = compute();
}

Identity ProjectValue::compute() const {
    const Identity children[1] = {body_->timeline.identity()};
    CanonicalBytes payload;
    payload.i64(body_->identity_cursor);
    payload.vec3(body_->gravity);
    write_objects(payload, body_->objects);
    //   The document's viewport carries the frame the cursor stands on and the aspect the call brings in; neither
    //   is an input of the document, so only what this version does not read goes in here.
    write_unknown(payload, body_->viewport.unknown);
    //   The session cells that change what a frame evaluates to are part of what this document is: a document run on
    //   another profile, on another substep count or with its stepper off answers with other bytes.
    payload.text(body_->session.profile);
    payload.i64(body_->session.substeps);
    payload.flag(body_->session.physics);
    write_unknown(payload, body_->session.unknown);
    write_unknown(payload, body_->unknown);
    write_unknown(payload, body_->transform_unknown);
    write_unknown(payload, body_->timeline_unknown);
    write_unknown(payload, body_->scene_unknown);
    //   The two end records are written down, so they are part of what this value is: a document that records another
    //   end is another document. The format tag is not: it is the writer's (a value that never came from a file holds
    //   an empty one), so hashing it would make the same project another document after its own save.
    payload.i64(body_->end_record);
    payload.i64(body_->end_live);
    return merkle_identity("edit-data.project", children, 1, payload.value());
}

ProjectValue the_project_with_gravity(const ProjectValue &value, Vec3 gravity) {
    return ProjectValue(value.timeline(), value.identity_cursor(), gravity, value.objects(), value.viewport(),
                        value.session(), value.unknown(), value.transform_unknown(), value.timeline_unknown(),
                        value.scene_unknown(), value.format(), value.end_record(), value.end_live());
}

ProjectValue the_project_with_the_run_options(const ProjectValue &value, float camera_aspect,
                                              const std::string &profile, int substeps, bool physics) {
    ProjectViewport viewport = value.viewport();
    viewport.camera_aspect = camera_aspect;
    ProjectSessionOptions session = value.session();
    session.profile = profile;
    session.substeps = substeps;
    session.physics = physics;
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
