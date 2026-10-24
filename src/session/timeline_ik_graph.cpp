#include "session/timeline.h"

#include "eval/ik_derive.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

std::string frames_text(const std::vector<IkTakeoverFrame> &takeover) {
    std::string out;
    for (const IkTakeoverFrame &entry : takeover)
        out += (out.empty() ? "" : ",") + std::to_string(static_cast<long long>(entry.frame));
    return out;
}

}

bool TimelineSession::build_ik_graph_from_model(bool force, IkGraphBuildReport *report, std::string *problem) {
    const auto fail = [problem](const std::string &message) {
        if (problem != nullptr)
            *problem = message;
        return false;
    };
    if (problem != nullptr)
        problem->clear();
    if (scene_.models.empty())
        return fail("build_ik_graph: refusing: this session holds no model instance, so there is no PMX IK to derive a "
                    "constraint graph from - nothing was written");

    const ModelInstance &model = scene_.models[0];
    const std::size_t takeover_before = has_ik_graph_ ? ik_graph_.takeover.size() : 0;
    if (takeover_before != 0 && !force) {
        return fail("build_ik_graph: refusing: the session's constraint graph has " + std::to_string(takeover_before) +
                    " frame(s) taken over (frame " + frames_text(ik_graph_.takeover) +
                    "): a graph derived from the model starts with an empty takeover account, so deriving now would "
                    "drop those with nothing left to say they were there. The account is what makes a grabbed frame "
                    "solve on the graph instead of on the motion, and it is not in any file yet unless the project "
                    "was saved. Ask for force (the operator's own switch) to drop the account as ONE undoable action "
                    "- nothing was written");
    }

    std::vector<IkConstraint> constraints;
    IkDeriveReport derived;
    std::string derive_error;
    if (!ik_derive_constraints(model.skeleton, constraints, derived, derive_error)) {
        return fail("build_ik_graph: this model's own PMX IK cannot be turned into a constraint graph:" + derive_error +
                    " - nothing was written");
    }

    IkConstraintGraph built;
    ik_constraint_graph_capture_model(built, model);
    built.constraints = constraints;
    const std::string after = ik_constraint_graph_to_text(built);
    const std::string before = ik_graph_text();
    const std::string source_before = ik_graph_source_;
    const std::string origin_before = ik_graph_origin_;

    EditGesture gesture(undo_stack_, "build-ik-graph");
    std::string install_error;
    if (!set_ik_graph_text(after, kIkGraphOriginModel, kIkGraphOriginModel, &install_error)) {
        return fail("build_ik_graph: the graph derived from '" + model.name +
                    "' cannot be installed into this session:" + install_error + " - nothing was written");
    }

    IkGraphDelta delta;
    delta.model = 0;
    delta.source_before = source_before;
    delta.source_after = kIkGraphOriginModel;
    delta.origin_before = origin_before;
    delta.origin_after = kIkGraphOriginModel;
    delta.graph_before = before;
    delta.graph_after = after;
    EditDelta tagged;
    tagged.kind = EditDeltaKind::IkGraph;
    tagged.graph_image = std::move(delta);
    undo_stack_.record(tagged);

    if (report != nullptr) {
        report->ik_bones = derived.ik_bones;
        report->constraints = constraints.size();
        report->links = derived.links;
        report->limit_boxes = derived.limit_boxes;
        report->takeover_before = takeover_before;
        report->forced = takeover_before != 0;
        report->source = kIkGraphOriginModel;
    }
    log_.push_back("[INFO] timeline: the constraint graph was derived from the model '" + model.name + "' (" +
                   std::to_string(derived.ik_bones) + " enabled PMX IK -> " + std::to_string(constraints.size()) +
                   " constraint(s), " + std::to_string(derived.links) + " chain link(s), " +
                   std::to_string(derived.limit_boxes) + " limit box(es)); it starts with an empty takeover account" +
                   (takeover_before == 0 ? std::string(" (there was none to drop)")
                                         : (" and the " + std::to_string(takeover_before) +
                                            " entry/entries the former account held were dropped because force was "
                                            "asked for")) +
                   "; one undo step restores what this session held before, graph and account together");
    return true;
}

}
}
