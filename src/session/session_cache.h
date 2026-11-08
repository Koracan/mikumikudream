#pragma once

#include "eval/camera.h"
#include "session/app_state.h"
#include "session/edit_seam.h"
#include "session/row_model.h"
#include "eval/ik_constraint_graph.h"
#include "session/viewport_scene.h"

#include <cstddef>
#include <cstring>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace session {

//   会话手里那一批字节（一张画面）：装配那一处写它，交画面与它的读数都读它 —— 窗口与答案都不再各持一份。
struct AppViewport {
    bool attempted = false;
    bool ok = false;
    bool nothing_to_draw = false;
    std::string problem;
    int frame = 0;
    int width = 0, height = 0;
    ViewportScene scene;
};

//   缓存只有这一处：一个会话一格，算子可以借，不许自持。每一格都记得自己是按哪个键算出来的，
//   键不是"刚才用过没有"而是状态版本本身 —— 状态动一次，早先那些格就不再答。
struct SessionCache {
    struct StateSnapshot {
        AppState value;
        AppStateStamp stamp;
        bool holds = false;
        //   这一份状态算过几次：只有真的重算一格才长，读一次不动。
        long long changes = 0;
    };
    //   一版一格：那一格装着拼好的表与拼它时的那一脚键。行模型说的是整份场景（模型、镜头轨、顺序），
    //   所以它的键是会话自己那一个编辑版本号：任何一处编辑数据动了它都跟着动，镜头轨也算。
    struct RowModelSlot {
        RowModel rows;
        bool holds = false;
        long long session_generation = -1;
        //   这一份行模型是哪一份值拼出来的：那份值的身份。
        std::string edit_version;
    };
    struct ProductEvidenceSlot {
        std::string key;
        EditProductEvidence evidence;
        bool holds = false;
    };

    StateSnapshot state;
    RowModelSlot row_model;
    //   行模型那一格是第几次拼出来的（命中不换号，真拼一次才换）。
    long long row_model_cursor = 0;
    //   装配出来的那一份：常驻的缓冲与资产几何，以及最近装配出来的那一张画面。
    ViewportAssembly assembly;
    AppViewport view;
    //   编辑数据摘要与它是对哪个版本算出来的。
    std::string edit_digest_key;
    std::string edit_digest_value;
    bool edit_digest_holds = false;
    //   每一份模型的产物证据与它是对哪个版本算出来的（一格一对）。
    std::vector<ProductEvidenceSlot> product_evidence;
    //   相机摘要：这一对（宽高比、矩阵）交过的那一枚。
    bool camera_digest_valid = false;
    float camera_digest_aspect = 0.0f;
    CameraViewProjection camera_digest_matrices;
    std::string camera_digest_value;
    //   世界尾段被驳回一次：下一次问重建理由时答它，答过就清。
    bool the_world_tail_was_rejected = false;
    //   一份图的文本是值，解析出来的那一张是派生量：键是那份文本的身份，所以一份新的文本
    //   永远不会读到一张旧图；同一份文本问第二次不解析第二遍。
    struct ParsedGraphSlot {
        std::string identity;
        IkConstraintGraph graph;
        bool holds = false;
    };
    std::vector<ParsedGraphSlot> parsed_graphs;

    const IkConstraintGraph *the_graph_parsed_for(const std::string &identity) const {
        for (const ParsedGraphSlot &slot : parsed_graphs) {
            if (slot.holds && slot.identity == identity)
                return &slot.graph;
        }
        return nullptr;
    }

    void note_the_graph_parsed_for(const std::string &identity, IkConstraintGraph graph) {
        for (ParsedGraphSlot &slot : parsed_graphs) {
            if (!slot.holds || slot.identity == identity) {
                slot.identity = identity;
                slot.graph = std::move(graph);
                slot.holds = true;
                return;
            }
        }
        ParsedGraphSlot fresh;
        fresh.identity = identity;
        fresh.graph = std::move(graph);
        fresh.holds = true;
        parsed_graphs.push_back(std::move(fresh));
    }

    bool the_state_still_answers(const AppStateStamp &now) const {
        return state.holds && state.stamp.the_same_version(now);
    }

    void hold_the_state(const AppStateStamp &now, AppState snapshot) {
        state.stamp = now;
        state.changes += 1;
        snapshot.changes = state.changes;
        state.value = std::move(snapshot);
        state.holds = true;
    }

    const AppState &the_held_state() const { return state.value; }

    const std::string *the_edit_digest_for(const std::string &key) const {
        return edit_digest_holds && edit_digest_key == key ? &edit_digest_value : nullptr;
    }

    void note_the_edit_digest(const std::string &key, std::string value) {
        edit_digest_key = key;
        edit_digest_value = std::move(value);
        edit_digest_holds = true;
    }

    const EditProductEvidence *the_product_evidence_for(std::size_t model, const std::string &key) const {
        if (model >= product_evidence.size())
            return nullptr;
        const ProductEvidenceSlot &held = product_evidence[model];
        return held.holds && held.key == key ? &held.evidence : nullptr;
    }

    void note_the_product_evidence(std::size_t model, const std::string &key, EditProductEvidence evidence) {
        if (product_evidence.size() <= model)
            product_evidence.resize(model + 1);
        product_evidence[model].key = key;
        product_evidence[model].evidence = std::move(evidence);
        product_evidence[model].holds = true;
    }

    const std::string *the_camera_digest_for(float aspect, const CameraViewProjection &matrices) const {
        if (!camera_digest_valid || camera_digest_aspect != aspect)
            return nullptr;
        return std::memcmp(&camera_digest_matrices, &matrices, sizeof(matrices)) == 0 ? &camera_digest_value : nullptr;
    }

    void note_the_camera_digest(float aspect, const CameraViewProjection &matrices, std::string value) {
        camera_digest_valid = true;
        camera_digest_aspect = aspect;
        camera_digest_matrices = matrices;
        camera_digest_value = std::move(value);
    }
};

}
}
