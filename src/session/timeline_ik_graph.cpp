#include "session/timeline.h"
#include "core/edit_data_write.h"

#include "eval/ik_derive.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace session {

bool TimelineSession::build_ik_graph_from_model(std::size_t index, bool force, IkGraphBuildReport *report,
                                                std::string *problem) {
    const auto fail = [problem](const std::string &message) {
        if (problem != nullptr)
            *problem = message;
        return false;
    };
    if (problem != nullptr)
        problem->clear();
    if (edit_.models() == 0)
        return fail("build_ik_graph: refusing: this session holds no model instance, so there is no PMX IK to derive a "
                    "constraint graph from - nothing was written");
    const ModelAsset *model = asset_of(index);
    if (model == nullptr)
        return fail("build_ik_graph: refusing: there is no model " + std::to_string(index) + " in this session (" +
                    std::to_string(edit_.models()) +
                    " model instance(s)) - the graph is derived from the model it names, and an out of range index is"
                    " not read as model 0; nothing was written");

    std::vector<IkConstraint> constraints;
    IkDeriveReport derived;
    std::string derive_error;
    if (!ik_derive_constraints(model->skeleton, constraints, derived, derive_error)) {
        return fail("build_ik_graph: this model's own PMX IK cannot be turned into a constraint graph:" + derive_error +
                    " - nothing was written");
    }

    IkConstraintGraph built;
    ik_constraint_graph_capture_model(built, model->skeleton, model->name);
    built.constraints = constraints;
    const std::string after = ik_constraint_graph_to_text(built);
    const std::string before = ik_graph_text(index);
    const std::string source_before = ik_graph_source(index);
    const std::string origin_before = ik_graph_origin(index);
    //   派生是确定性的：手上这份与此刻派生出来的那一份比一次文本就够（0027）。
    //   不一样就点名拒绝，显式的强制才覆盖，整体是一次事务、撤销得掉。
    const bool differs = has_ik_graph(index) && (after != before);
    if (differs && !force) {
        return fail("build_ik_graph: refusing: the graph held for '" + model->name +
                    "' is not the one a derivation from it produces. Something was changed after the last"
                    " derivation, and deriving now would replace it with nothing left to say it was there (the graph"
                    " is not in any file yet unless the project was saved). Ask for force to replace it as ONE undoable"
                    " action - nothing was written");
    }

    EditGesture gesture(undo_stack_, edit_, "build-ik-graph");
    std::string install_error;
    if (!set_ik_graph_text(index, after, kIkGraphOriginModel, kIkGraphOriginModel, &install_error)) {
        return fail("build_ik_graph: the graph derived from '" + model->name +
                    "' cannot be installed into this session:" + install_error + " - nothing was written");
    }

    IkGraphDelta delta;
    delta.model = index;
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
        report->replaced_a_different_graph = differs;
        report->forced = force && differs;
        report->source = kIkGraphOriginModel;
    }
    log_.push_back("[INFO] timeline: the constraint graph was derived from the model '" + model->name + "' (" +
                   std::to_string(derived.ik_bones) + " enabled PMX IK -> " + std::to_string(constraints.size()) +
                   " constraint(s), " + std::to_string(derived.links) + " chain link(s), " +
                   std::to_string(derived.limit_boxes) + " limit box(es)); every constraint says source=model" +
                   (differs ? std::string(" (the graph it replaced was not the derived one, and force was asked for)")
                            : std::string()) +
                   "; one undo step restores what this session held before");
    return true;
}

//   页面上"当前模型"落到哪一份，那一份就该有一张图可以回答：这一格就是它的填充处，而且只填空的。
//   不是一次编辑，所以不进撤销栈；派生不出来的模型留空，并点名说清为什么。
void TimelineSession::derive_the_ik_graph_for(std::size_t index) {
    if (has_ik_graph(index))
        return;
    const ModelAsset *model = asset_of(index);
    if (model == nullptr)
        return;
    std::vector<IkConstraint> constraints;
    IkDeriveReport derived;
    std::string derive_error;
    if (!ik_derive_constraints(model->skeleton, constraints, derived, derive_error)) {
        log_.push_back("[WARN] timeline: model " + std::to_string(index) + " ('" + model->name +
                       "') keeps an empty constraint graph slot: its own PMX IK cannot be turned into a graph (" +
                       derive_error + ")");
        return;
    }
    IkConstraintGraph built;
    ik_constraint_graph_capture_model(built, model->skeleton, model->name);
    built.constraints = constraints;
    const std::string text = ik_constraint_graph_to_text(built);
    std::string install_error;
    if (!set_ik_graph_text(index, text, kIkGraphOriginModel, kIkGraphOriginModel, &install_error)) {
        log_.push_back("[WARN] timeline: model " + std::to_string(index) + " ('" + model->name +
                       "') keeps an empty constraint graph slot: " + install_error);
        return;
    }
    log_.push_back("[INFO] timeline: the graph of model " + std::to_string(index) + " ('" + model->name +
                   "') was derived from its own PMX IK when it became the current model (" +
                   std::to_string(derived.ik_bones) + " enabled PMX IK -> " + std::to_string(constraints.size()) +
                   " constraint(s)); deriving is not an edit, so it is not on the undo stack");
}

}
}
