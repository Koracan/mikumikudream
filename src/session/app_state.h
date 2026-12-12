#pragma once

#include "core/merkle.h"

#include "session/session_state.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace values {

struct AppState {
    bool has_model = false;
    bool has_motion = false;
    std::string model_path;
    std::string model_name;
    //   当前模型就是选择里那一格：present=false 就是"没有"，这一格自己说，不留一个并行的 bool。
    session::CurrentModel current_model;
    //   它的身份（#3 那种形式，与下标是两件事）：窗口、结构视图与读数报的是同一串。
    std::string model_identity;
    std::string model_reference;
    //   场景里有几份模型：装载与追加的读数与这一格读的是同一个数（Scene::models 的大小）。
    std::size_t instances = 0;
    //   场景的模型（每一份的位置、身份与名字，位置序）：顺序是编辑数据，所以在读数里它自己是一格，不由下标反推。
    std::vector<session::ModelRow> models;
    int frame = -1;
    int start_frame = 0;
    //   镜头轨与全部模型的键里最大的那个帧号（算出来的，不是编辑数据的一格）。
    int max_key_frame = 0;
    std::size_t undo_depth = 0;
    std::size_t undo_cursor = 0;
    //   手上的值那一份的身份与撤销史游标所站那个检查点的身份：两个相等就是不变量（值变了就必须有检查点）。
    std::string edit_identity;
    std::string history_checkpoint_identity;
    int selected_bone = -1;
    std::string selected_bone_name;
    //   整组选中的骨（身份 = 骨的名字，按点击顺序，最后一个就是主选中）：单值那一格是它的最后一个。
    std::vector<std::string> selected_bones;
    //   同一组的骨下标（窗口那一侧的读者用它把身份数组翻成行身份；不进机读状态）。
    std::vector<int> selected_bone_indices;
    //   整组选中的形态（身份 = 形态的名字，按点击顺序，最后一个就是主选中）：与骨那一对同形。
    std::vector<std::string> selected_morphs;
    std::string selected_morph;
    //   选择此刻站在场景相机上（一份场景一台）：选中它时骨那一组是空的，它也不在骨、形态与控制器任何一组里。
    bool selected_camera = false;
    //   选中的那一个非骨控制器（名字即身份，与选择里那一格同源）：空 = 控制器不在选择里。
    std::string selected_controller;
    //   视角附着那一格：视口此刻用的是场景相机这一帧的取景（View 菜单那一行与读数读的是同一格）。
    bool view_attached = false;
    //   同一组的形态下标（窗口那一侧的行身份读它；不进机读状态）。
    std::vector<int> selected_morph_indices;
    std::size_t bones = 0;
    std::string project_path;
    std::string profile;
    std::string profile_origin;
    //   生效的预滚四格与它的来源（profile / document）：读数报的是它，不是 profile 那份默认。
    std::string preroll_seed;
    int preroll_blend_steps = 0;
    int preroll_hold_steps = 0;
    InterpolationCurve preroll_curve;
    std::string preroll_source;
    int substeps = 0;
    double step_seconds = 0.0;
    //   The gravity the edit data this session runs on carries: the one cell every world input is resolved from.
    Vec3 gravity;
    bool physics = false;
    //  这一帧世界做了什么：它推进了没有，以及它那一帧的姿态水印（廉价水印：答"姿态变了没有"，不答内容）。
    bool physics_advanced = false;
    std::string pose_sha256;
    std::string preview;
    std::string render_device;
    //   手势覆盖握着的那几根骨（身份 = 骨的名字；空 = 手上没有候选姿态），候选的帧不在这里。
    std::vector<std::string> gesture_bones;
    //   此刻有几根骨握着候选姿态（0 = 没有候选）：状态行那一格读它，身份数组由 gesture_bones 说。
    int candidate_poses = 0;
    //   候选姿态里形态权重那几格（身份 = 形态的名字），与骨头那一对同形：一个数组说身份，一格说个数。
    std::vector<std::string> gesture_morphs;
    int candidate_morphs = 0;
    bool dirty = false;
};

}
}
