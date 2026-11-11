#pragma once

#include "core/edit_data.h"
#include "core/edit_delta.h"

#include <functional>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

namespace session {
struct AppState;
struct AppProperties;
struct AppStatus;
struct AppExportProgressReport;
struct AppTimeline;
struct AppAppearance;
struct AppDigest;
struct AppGizmoReading;
struct AppOutcome;
struct RowModel;
}

using Params = std::map<std::string, std::string>;

//  这一次调用落下的一笔：新的编辑数据，与这一笔的账。一次调用可以落几笔（一条骨键之后丢掉同名的控制器轨
//  是两笔，两个 delta），顺序就是落下的顺序。
struct TheEditThisCall {
    EditData value;
    EditDelta delta;
};

using TheEdits = std::vector<TheEditThisCall>;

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

}
