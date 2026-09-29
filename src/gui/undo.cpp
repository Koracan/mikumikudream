// 票 17：撤销栈的实现（设计理由见 gui/undo.h —— 那份是承诺，这里是落地）。
#include "gui/undo.h"

#include "io/json_writer.h"   // json::number（%.9g：float32 逐位往返，与别处的键值文本同一把尺子）
#include "report/sha256.h"

#include <cstdio>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

std::string number_text(float value) { return json::number(value); }

std::string vec3_text(const Vec3 &value) {
    return number_text(value.x) + "," + number_text(value.y) + "," + number_text(value.z);
}

std::string vec4_text(const Vec4 &value) {
    return number_text(value.x) + "," + number_text(value.y) + "," + number_text(value.z) + "," +
           number_text(value.w);
}

std::string curve_text(const InterpolationCurve &curve) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%u,%u,%u,%u", static_cast<unsigned>(curve.x1),
                  static_cast<unsigned>(curve.y1), static_cast<unsigned>(curve.x2),
                  static_cast<unsigned>(curve.y2));
    return buffer;
}

// 原字节向量：空 = "absent"（**点名的**取值）；否则 "len=<n>,sha256=<hex>"（逐位可比且不会把日志撑爆）。
std::string bytes_text(const std::vector<std::uint8_t> &bytes) {
    if (bytes.empty()) return "absent";
    Sha256 hash;
    hash.update(bytes.data(), bytes.size());
    return "len=" + std::to_string(bytes.size()) + ",sha256=" + hash.hex_digest();
}

// 一条键的**全部字段**（少一个字段 = 判据看不见的那个洞）。
std::string key_text(const BoneKeyframe &key) {
    return "frame=" + std::to_string(static_cast<long long>(key.frame)) + ",tr=(" + vec3_text(key.translation) +
           "),rot=(" + vec4_text(key.rotation) + "),ix=(" + curve_text(key.ix) + "),iy=(" + curve_text(key.iy) +
           "),iz=(" + curve_text(key.iz) + "),irot=(" + curve_text(key.irotation) +
           "),phys=" + (key.physics_simulation_enabled ? "1" : "0") +
           ",file_record=" + std::to_string(key.file_record) + ",raw_name={" + bytes_text(key.raw_name_field) +
           "},raw_interp={" + bytes_text(key.raw_interpolation) + "}";
}

std::string bool_text(bool value) { return value ? "1" : "0"; }

}  // namespace

// ★ 票 40：图那一半的 delta —— 也覆盖**每一格**（与键那一半同一条纪律：少一格就有一条判据看不见的洞）★
// 两份整图文本按 sha256 印（长度 + 摘要：逐位可比、不会把日志撑爆 —— 与两个原字节向量同一个口径）。
std::string graph_delta_text(const IkTakeoverDelta &graph) {
    return "delta[kind=ik_takeover,model=" + std::to_string(graph.model) + ",chain='" + graph.chain +
           "',frame=" + std::to_string(static_cast<long long>(graph.frame)) +
           ",had_mark=" + bool_text(graph.had_mark) + ",has_mark=" + bool_text(graph.has_mark) +
           ",graph_before={" + bytes_text(std::vector<std::uint8_t>(graph.graph_before.begin(), graph.graph_before.end())) +
           "},graph_after={" + bytes_text(std::vector<std::uint8_t>(graph.graph_after.begin(), graph.graph_after.end())) + "}]";
}

std::string edit_delta_text(const EditDelta &delta) {
    if (delta.kind == EditDeltaKind::IkTakeover) return graph_delta_text(delta.graph);   // 票 40 的 variant
    if (delta.kind != EditDeltaKind::BoneKey) return "delta[kind=?]";   // 未知种类：不许静默当成键
    const BoneKeyDelta &bone = delta.bone;
    return "delta[kind=bone_key,model=" + std::to_string(bone.model) + ",bone='" + bone.bone +
           "',frame=" + std::to_string(static_cast<long long>(bone.frame)) +
           ",track_created=" + bool_text(bone.track_created) + ",had_key=" + bool_text(bone.had_key) +
           ",has_key=" + bool_text(bone.has_key) + ",before={" + key_text(bone.before) + "},after={" +
           key_text(bone.after) + "}]";
}

std::string UndoEntry::serialized() const {
    std::string out = "entry[label='" + label + "',deltas=" + std::to_string(deltas.size());
    for (const EditDelta &delta : deltas) out += "," + edit_delta_text(delta);
    out += "]";
    return out;
}

void EditStack::begin_gesture(const std::string &label) {
    if (gesture_open_) {
        // 嵌套手势：**点名 + 计数**，并且把它并进外层那一次（最外层才是那次手势的边界）。
        // 为什么不是"开一个新事务"：那会把一次手势的记录切成两条条目（撤销要按两次），
        // 而"一次手势 = 一步撤销"是票面的要求（"连续拖拽合并成一步"）。
        nested_gestures_++;
        if (nested_problem_.empty()) {
            nested_problem_ = "撤销栈：手势里又开了一次手势（外层 '" + gesture_label_ + "'，内层 '" + label +
                              "'）。它们被并成**一次**事务（一次手势 = 一步撤销），并且这里点名计数 —— "
                              "嵌套不是正常路径";
        }
        return;
    }
    gesture_open_ = true;
    gesture_label_ = label;
    pending_label_ = label;
    pending_.clear();
}

void EditStack::end_gesture() {
    if (!gesture_open_) return;   // 没开就关：静默无事（RAII 的析构在早退路径上会走到这里）
    gesture_open_ = false;
    if (pending_.empty()) {
        // ★ 0 条 delta 的事务**不压栈** ★（一次"拖了没动"不许在历史里留一条空记录 ——
        // 那会让判据 6 读到的 depth 自己长，而用户什么都没做）。
        pending_label_.clear();
        return;
    }
    UndoEntry entry;
    entry.label = pending_label_.empty() ? gesture_label_ : pending_label_;
    entry.deltas = std::move(pending_);
    pending_.clear();
    pending_label_.clear();
    // undo 之后又做了一次新编辑 ⇒ 重做尾巴失效（这是撤销栈的常识：历史分叉了）。
    if (cursor_ < entries_.size()) entries_.resize(cursor_);
    entries_.push_back(std::move(entry));
    cursor_ = entries_.size();
}

void EditStack::record(const EditDelta &delta) {
    record_calls_++;
    if (!gesture_open_) {
        // ★ 事务外收到 delta ⇒ 点名 + 计数，**绝不**静默并入上一个事务 ★
        // 并入会让"撤销一次手势"多撤一条（用户看见的与做的不一致），而且那条 delta 的归属根本无从判定。
        dangling_deltas_++;
        if (dangling_problem_.empty()) {
            dangling_problem_ = "撤销栈：**事务外**收到一条 delta（没有任何 begin_gesture/end_gesture 包着它）"
                                "：" + edit_delta_text(delta) +
                                "。这条记录**没有进栈**（不许静默并进上一个事务 —— 那会让一次撤销多撤一条）";
        }
        return;
    }
    pending_.push_back(delta);
}

std::string EditStack::top_serialized() const {
    if (cursor_ == 0 || entries_.empty()) return std::string();
    return entries_[cursor_ - 1].serialized();
}

const UndoEntry *EditStack::entry_above() const {
    if (cursor_ == 0 || cursor_ > entries_.size()) return nullptr;
    return &entries_[cursor_ - 1];
}

const UndoEntry *EditStack::entry_below() const {
    if (cursor_ >= entries_.size()) return nullptr;
    return &entries_[cursor_];
}

void EditStack::set_cursor(std::size_t cursor) {
    cursor_ = cursor > entries_.size() ? entries_.size() : cursor;
}

void EditStack::clear() {
    entries_.clear();
    cursor_ = 0;
    gesture_open_ = false;
    gesture_label_.clear();
    pending_.clear();
    pending_label_.clear();
    record_calls_ = 0;
    dangling_deltas_ = 0;
    nested_gestures_ = 0;
    dangling_problem_.clear();
    nested_problem_.clear();
}

}  // namespace gui
}  // namespace mmdm
