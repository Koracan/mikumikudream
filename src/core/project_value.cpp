module;

#include <memory>
#include <string>
#include <utility>
#include <vector>

module mmdm.project;

import mmdm.merkle;
import mmdm.model;
import mmdm.physics;
import mmdm.types;

namespace mmdm {

namespace {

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

TimelineValue::TimelineValue(FrameIndex start_frame, int fps) : start_frame_(start_frame), fps_(fps) {
    identity_ = compute();
}

Identity TimelineValue::compute() const {
    CanonicalBytes payload;
    payload.i64(start_frame_);
    payload.i64(fps_);
    return merkle_identity("edit-data.timeline", nullptr, 0, payload.value());
}

ProjectValue::ProjectValue() {
    body_ = std::make_shared<const Body>();
    identity_ = compute();
}

ProjectValue::ProjectValue(TimelineValue timeline, int identity_cursor, Vec3 gravity, PrerollOverride preroll,
                           std::vector<SceneObject> objects, ProjectViewport viewport, ProjectSessionOptions session) {
    auto body = std::make_shared<Body>();
    body->timeline = std::move(timeline);
    body->identity_cursor = identity_cursor;
    body->gravity = gravity;
    body->preroll = std::move(preroll);
    body->objects = std::move(objects);
    body->viewport = std::move(viewport);
    body->session = std::move(session);
    body_ = std::move(body);
    identity_ = compute();
}

Identity ProjectValue::compute() const {
    const Identity children[1] = {body_->timeline.identity()};
    CanonicalBytes payload;
    payload.i64(body_->identity_cursor);
    payload.vec3(body_->gravity);
    payload.flag(body_->preroll.overridden);
    payload.i64(static_cast<long long>(body_->preroll.settings.seed));
    payload.i64(body_->preroll.settings.blend_steps);
    payload.i64(body_->preroll.settings.hold_steps);
    payload.i64(body_->preroll.settings.curve.x1);
    payload.i64(body_->preroll.settings.curve.y1);
    payload.i64(body_->preroll.settings.curve.x2);
    payload.i64(body_->preroll.settings.curve.y2);
    write_objects(payload, body_->objects);
    //   The edit data's viewport carries the frame the cursor stands on and the aspect the call brings in; neither
    //   is an input of the edit data, so the viewport is not part of what this edit data is.
    //   The session cells that change what a frame evaluates to are part of what this edit data is: edit data run on
    //   another profile, on another substep count or with its stepper off answers with other bytes.
    payload.text(body_->session.profile);
    payload.i64(body_->session.substeps);
    payload.flag(body_->session.physics);
    return merkle_identity("edit-data.project", children, 1, payload.value());
}

ProjectValue project_with_gravity(const ProjectValue &value, Vec3 gravity) {
    return ProjectValue(value.timeline(), value.identity_cursor(), gravity, value.preroll(), value.objects(),
                        value.viewport(), value.session());
}

ProjectValue project_with_preroll(const ProjectValue &value, PrerollOverride preroll) {
    return ProjectValue(value.timeline(), value.identity_cursor(), value.gravity(), std::move(preroll), value.objects(),
                        value.viewport(), value.session());
}

ProjectValue project_with_run_options(const ProjectValue &value, float camera_aspect, const std::string &profile,
                                      int substeps, bool physics) {
    ProjectViewport viewport = value.viewport();
    viewport.camera_aspect = camera_aspect;
    ProjectSessionOptions session = value.session();
    session.profile = profile;
    session.substeps = substeps;
    session.physics = physics;
    return ProjectValue(value.timeline(), value.identity_cursor(), value.gravity(), value.preroll(), value.objects(),
                        std::move(viewport), std::move(session));
}

ProjectValue project_with_timeline(const ProjectValue &value, TimelineValue timeline) {
    return ProjectValue(std::move(timeline), value.identity_cursor(), value.gravity(), value.preroll(), value.objects(),
                        value.viewport(), value.session());
}

}
