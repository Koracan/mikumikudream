#pragma once

#include "core/digest_sources.h"
#include "core/edit_data.h"
#include "core/edit_delta.h"
#include "core/edit_payloads.h"
#include "core/model_asset.h"
#include "core/viewport_site.h"

#include <cstddef>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

namespace session {
struct AppState;
struct AppMorphWeight;
struct AppCameraFraming;
struct AppPose;
struct AppProperties;
struct AppStatus;
struct AppExportProgressReport;
struct AppTimeline;
struct AppAppearance;
struct AppDigest;
struct AppGizmoReading;
struct AppOutcome;
struct RowModel;
struct AppVerdict;
struct GizmoGesture;
class View;
class EditStack;
}

struct IkConstraintGraph;
struct OperatorScopeReport;

using Params = std::map<std::string, std::string>;

//  这一次调用落下的一笔：新的编辑数据，与这一笔的账。一次调用可以落几笔（一条骨键之后丢掉同名的控制器轨
//  是两笔，两个 delta），顺序就是落下的顺序。
struct TheEditThisCall {
    EditData value;
    EditDelta delta;
};

using TheEdits = std::vector<TheEditThisCall>;

//  一条调用交回的那一份答案，与它顺手交回去的那几份值。写面由返回类型说：Answer 是一份都不写，
//  AnswerWith<那几份值> 是写这几份值。注册表那一格由类型算出来，声明没有第二个地方可以写错。
struct Answer {};

template <typename... Payloads> struct AnswerWith {};

//  一条算子的可写面：这一次调用可以写哪几份输入。空集是一份都不写，与它写不写文件、写不写屏幕无关。
struct Writes {
    bool document = false;
    bool view = false;
    bool history = false;

    bool empty() const { return !document && !view && !history; }
    bool operator==(const Writes &other) const {
        return document == other.document && view == other.view && history == other.history;
    }
    bool operator!=(const Writes &other) const { return !(*this == other); }
};

//  两份写面的并：一条调用可以同时写这几份值。
constexpr Writes operator|(const Writes &left, const Writes &right) {
    return Writes{left.document || right.document, left.view || right.view, left.history || right.history};
}

//  可写面的四个取值，声明与报告共用这一组名字。
constexpr Writes kWritesNothing{};
constexpr Writes kWritesTheView{false, true};
constexpr Writes kWritesTheDocument{true, false};
constexpr Writes kWritesBoth{true, true};
//   只写编辑史：推检查点压一格，撤销与重做把它那一个游标挪一格。两条都不写编辑数据的算子才有这一格。
constexpr Writes kWritesTheHistory{false, false, true};

//  一份交回去的值是哪一格写面：写面只有这三格，值也只有这三个名字。
template <typename Payload> struct the_face_of_payload;

template <> struct the_face_of_payload<EditData> {
    static constexpr Writes value = kWritesTheDocument;
};

template <> struct the_face_of_payload<session::View> {
    static constexpr Writes value = kWritesTheView;
};

template <> struct the_face_of_payload<session::EditStack> {
    static constexpr Writes value = Writes{false, false, true};
};

//  注册处读的就是这一格：这一条调用写哪几份值，只由它的返回类型说。
template <typename TheAnswer> struct the_write_face;

template <> struct the_write_face<Answer> {
    static constexpr Writes value = kWritesNothing;
};

template <typename... Payloads> struct the_write_face<AnswerWith<Payloads...>> {
    static constexpr Writes value = (kWritesNothing | ... | the_face_of_payload<Payloads>::value);
};

struct OperatorOutput {
    std::string role;
    std::string path;
    long long bytes = 0;
    std::string sha256;
};

//  一条算子的答案形状：None = 这条答案没有数据那一半；Text = 那一半是这一条自己写下的文本；
//  其余的是那个类型的答案本身，文本只是它的一个读者。声明与答案读的是同一格。

enum class AnswerShape {
    None,
    Text,
    State,
    RowModel,
    Switches,
    Handles,
    Timeline,
    Properties,
    Status,
    Appearance,
    Digest,
    ExportProgress,
};

//  一条读数答的那几格开关：一格是写它的算子收的那个名字，值只分开关。读者按名字取，取不到就是这一份答案
//  没有答那一格（不是答了"关"）。
struct SwitchCells {
    struct Cell {
        std::string name;
        bool on = false;
    };
    std::vector<Cell> cells;

    bool the_cell(const std::string &name, bool *on) const;
};

//  一条读数交回的答案本身：一个形状，与那个形状的类型（Text 的答案仍然只有 data_json 那一份文本）。
//  文本那一半按需生成：控件只读类型，口只在按名调用那一条路上读文本，于是没有人读的那一份不必存在。
class OperatorAnswer {
  public:
    OperatorAnswer() = default;

    static OperatorAnswer of_state(std::shared_ptr<const session::AppState> state, std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::State, std::move(state), nullptr, nullptr, nullptr, nullptr, nullptr,
                              nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_row_model(std::shared_ptr<const session::RowModel> rows,
                                       std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::RowModel, nullptr, std::move(rows), nullptr, nullptr, nullptr, nullptr,
                              nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_switches(std::shared_ptr<const SwitchCells> switches, std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Switches, nullptr, nullptr, std::move(switches), nullptr, nullptr, nullptr,
                              nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_handles(std::shared_ptr<const session::AppGizmoReading> handles,
                                     std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Handles, nullptr, nullptr, nullptr, std::move(handles), nullptr, nullptr,
                              nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_timeline(std::shared_ptr<const session::AppTimeline> timeline,
                                      std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Timeline, nullptr, nullptr, nullptr, nullptr, std::move(timeline), nullptr,
                              nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_properties(std::shared_ptr<const session::AppProperties> properties,
                                        std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Properties, nullptr, nullptr, nullptr, nullptr, nullptr,
                              std::move(properties), nullptr, nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_status(std::shared_ptr<const session::AppStatus> status,
                                    std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Status, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,
                              std::move(status), nullptr, nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_appearance(std::shared_ptr<const session::AppAppearance> appearance,
                                        std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Appearance, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,
                              std::move(appearance), nullptr, nullptr, std::move(text));
    }
    static OperatorAnswer of_digest(std::shared_ptr<const session::AppDigest> digest,
                                    std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::Digest, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,
                              nullptr, std::move(digest), nullptr, std::move(text));
    }
    static OperatorAnswer of_export_progress(std::shared_ptr<const session::AppExportProgressReport> progress,
                                             std::function<std::string()> text) {
        return OperatorAnswer(AnswerShape::ExportProgress, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,
                              nullptr, nullptr, nullptr, std::move(progress), std::move(text));
    }

    AnswerShape shape() const { return shape_; }
    //  取法：形状对不上就是空的，调用方按"拿不到"拒绝，不必再解析文本。
    const session::AppState *state() const { return state_.get(); }
    const session::RowModel *row_model() const { return rows_.get(); }
    const SwitchCells *switches() const { return switches_.get(); }
    const session::AppGizmoReading *handles() const { return handles_.get(); }
    const session::AppTimeline *timeline() const { return timeline_.get(); }
    const session::AppProperties *properties() const { return properties_.get(); }
    const session::AppStatus *status() const { return status_.get(); }
    const session::AppAppearance *appearance() const { return appearance_.get(); }
    const session::AppDigest *digest() const { return digest_.get(); }
    const session::AppExportProgressReport *export_progress() const { return export_progress_.get(); }
    //  这条答案的文本读者：谁要文本谁读它，口不替别人写。第一次读它才生成那一份，之后读的是同一份。
    //  没有类型时是空的。
    const std::string &text() const {
        if (!text_written_) {
            if (text_)
                text_body_ = text_();
            text_written_ = true;
        }
        return text_body_;
    }
    bool typed() const { return shape_ != AnswerShape::None; }

  private:
    OperatorAnswer(
        AnswerShape the_shape, std::shared_ptr<const session::AppState> state,
        std::shared_ptr<const session::RowModel> rows, std::shared_ptr<const SwitchCells> switches,
        std::shared_ptr<const session::AppGizmoReading> handles, std::shared_ptr<const session::AppTimeline> timeline,
        std::shared_ptr<const session::AppProperties> properties, std::shared_ptr<const session::AppStatus> status,
        std::shared_ptr<const session::AppAppearance> appearance, std::shared_ptr<const session::AppDigest> digest,
        std::shared_ptr<const session::AppExportProgressReport> export_progress, std::function<std::string()> text)
        : shape_(the_shape), state_(std::move(state)), rows_(std::move(rows)), switches_(std::move(switches)),
          handles_(std::move(handles)), timeline_(std::move(timeline)), properties_(std::move(properties)),
          status_(std::move(status)), appearance_(std::move(appearance)), digest_(std::move(digest)),
          export_progress_(std::move(export_progress)), text_(std::move(text)) {}

    AnswerShape shape_ = AnswerShape::None;
    std::shared_ptr<const session::AppState> state_;
    std::shared_ptr<const session::RowModel> rows_;
    std::shared_ptr<const SwitchCells> switches_;
    std::shared_ptr<const session::AppGizmoReading> handles_;
    std::shared_ptr<const session::AppTimeline> timeline_;
    std::shared_ptr<const session::AppProperties> properties_;
    std::shared_ptr<const session::AppStatus> status_;
    std::shared_ptr<const session::AppAppearance> appearance_;
    std::shared_ptr<const session::AppDigest> digest_;
    std::shared_ptr<const session::AppExportProgressReport> export_progress_;
    std::function<std::string()> text_;
    mutable std::string text_body_;
    mutable bool text_written_ = false;
};

struct OperatorResult {
    bool ok = true;
    std::vector<std::string> log;
    std::vector<OperatorOutput> outputs;
    //  答案那一格；文本那一格（data_json）是它交出来的那一份，没有类型的答案仍然是这一条自己写下的文本。
    OperatorAnswer answer;
    std::string data_json;
    bool refused = false;
    std::string refusal;
    //  这一次调用在会话上留下的那几格（自己写下的话、点过的路径、挪过的相机、写回的那一笔）：造答案的那一处
    //  把会话动作交出来的那一份挂在这里，读者不必再回去翻会话。没有记录的动作（纯读数）这里是空的。
    std::shared_ptr<const session::AppOutcome> record;
    //  这一次写下来的那一串编辑：造它的那一处把它们交出来，由口按顺序交给落地点。没有写编辑数据的调用这里
    //  是空的（一份都不写）。
    TheEdits the_edits;

    void refuse(const std::string &why);
};

enum class CallStatus {
    Ran,
    UnknownOperator,
    InvalidParams,
    FlagScopeRefused,
    ContextRefused,
};

std::string call_status_text(CallStatus status, bool ok);
std::string first_fail_text(const std::vector<std::string> &log);
std::string joined_log_text(const std::vector<std::string> &log);

//  会话在算子层的那一面：一次调用做了什么，由算子告诉会话。借条从会话借出来，于是它手上这一格一定在，
//  谁也不必问"有没有会话"。
struct Session {
    virtual ~Session() = default;
    virtual void note_what_this_call_did(const std::string &command, const OperatorResult &answer) {
        (void)command;
        (void)answer;
    }
    //  换一份会话才长一格的号：口把它记进每一次调用的事件（调用前后各一次），算子层不另记一份。
    virtual long long session_generation() const { return 0; }
    //  这条调用走完了：它留下的派生量在这一处结算一次（带预算的存储会在这一下丢几格）。只读的那一半
    //  也留派生量，所以两头都说，与读写无关。
    virtual void the_call_ended() {}
};

//  一次调用写下的那一份新的编辑数据落在哪儿：口把答案里的那一份交给它，谁持有会话谁实现它。它不在借条上 ——
//  实现体拿不到它，于是"在一条只读的调用里写编辑数据"仍然是写不出来的一句话。
class LandTheEdit {
  public:
    virtual ~LandTheEdit() = default;
    //   The one place an edit lands: the new value and this edit's delta. It moves the value and notes the delta as
    //   written; it makes no history cell (the checkpoint does, at the close of the outermost scope), and an undo or a
    //   redo lands a value without noting one.
    virtual void take_the_edit(EditData edit, const EditDelta &delta) = 0;
};

//  借条的只读视图：一条只读的算子收到的就是这一份。可写场景、可写约束图、撤销栈与可写的那一份会话都不在
//  这个类型上，所以"在一次只读调用里写场景、写会话"不是一句纪律，是写不出来的一句话。
struct ReadingContext {
    explicit ReadingContext(const Session &the_session) : session(the_session) {}

    const Session &session;
    //  宿主那一格"上一句判词"：由铺这张借条的那一方填上（SessionBorrow），一次调用收尾时往那里写。
    //  库里自己铺的那些借条（写回缝落一笔写用的）上没有它：它们从不收尾一条调用。
    session::AppVerdict *verdict = nullptr;

    //   The edit data this call reads, and the derived quantities it may read: the parsed asset of every model
    //   position, the pose table, and the parsed graph of the model this call names. None of them is writable here.
    const EditData *edit = nullptr;
    //   The view this call reads: the cursor, the selection, the candidate pose, the preview, the editor camera,
    //   the panels and the display switches. None of it is writable here either.
    const session::View *view = nullptr;
    std::vector<const ModelAsset *> assets;
    const IkConstraintGraph *ik_graph_read = nullptr;
    std::size_t active_model = 0;
    const BoneKeyRestore *restore = nullptr;
    const MorphKeyRestore *morph_restore = nullptr;
    DigestSources *digest_sources = nullptr;
    std::string surface;
    //  这一次调用的现场（装配、拾取相机、平移算术读它）：由借出会话的那一方在借条构造那一处落下来。
    ViewportSite viewport;
    //  这一次调用带着的手势现场：它属于调用者，会话一个字节都不留。只读的那一半也读它（像素、算到的那一帧）。
    session::GizmoGesture *gesture = nullptr;
};

//  会改会话的调用借到的那一份：只读的那一半原样在里面（组合，不是继承），多出来的这一格就是可写的那一份会话。
//  两个名字各说一件事：read 是这一次调用读得到的东西，session 是它写得进去的那一份。只读的那一半造不出它，
//  于是"从一张只读的借条变成一张可写的借条"没有一条路。
struct WritingContext {
    explicit WritingContext(Session &the_session) : read(the_session), session(the_session) {}

    ReadingContext read;
    Session &session;
};

std::string missing_interface_layer_reason(const std::string &what);

}
