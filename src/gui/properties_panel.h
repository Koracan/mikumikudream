#pragma once

#include <QtCore/QString>

#include <cstddef>
#include <functional>
#include <map>
#include <string>
#include <utility>
#include <vector>

class QDoubleSpinBox;
class QLabel;
class QWidget;

namespace mmdm {
namespace gui {

class AppSession;

class PropertiesPanel {
  public:
    explicit PropertiesPanel(QWidget *body);
    ~PropertiesPanel();

    static const char *body_object_name() { return "mmdm_properties_body"; }
    static const char *state_label_object_name() { return "mmdm_properties_state"; }
    static const char *problem_label_object_name() { return "mmdm_prop_problem"; }
    static std::string field_object_name(const std::string &component);

    void refresh(AppSession &session);

    bool commit_field(const std::string &component, double value);

    struct LiveFields {
        bool has_bone = false;
        int bone = -1;
        std::string bone_name;
        int frame = -1;
        std::size_t fields = 0;
        std::vector<std::pair<std::string, double>> values;
        std::string pose_line;
        std::string problem;
    };
    LiveFields live_fields() const;

    //  输入中的预览只喂求值（手势覆盖），落笔才经过写回缝：两条回调分得开，判据才判得出"这一下有没有写"。
    using PreviewCallback = std::function<bool(const std::string &component, double value, std::string *problem)>;
    using CommitCallback = std::function<bool(const std::string &component, double value, std::string *problem)>;
    using CancelCallback = std::function<void()>;

    void set_preview_callback(PreviewCallback callback) { preview_ = std::move(callback); }
    void set_commit_callback(CommitCallback callback) { commit_ = std::move(callback); }
    void set_cancel_callback(CancelCallback callback) { cancel_ = std::move(callback); }
    bool wired() const { return static_cast<bool>(commit_); }
    void clear_edit_callback() {
        preview_ = nullptr;
        commit_ = nullptr;
        cancel_ = nullptr;
    }

    //  这一格里的字与"用户打了这些字"是同一条路：控件自己收下文本、自己发信号，回调照旧从那条路上来。
    bool type_into(const std::string &component, const std::string &text, std::string *problem);
    bool commit(const std::string &component, std::string *problem);
    bool blur(const std::string &component, std::string *problem);
    bool cancel(const std::string &component, std::string *problem);
    bool step(const std::string &component, int steps, std::string *problem);
    std::string field_text(const std::string &component) const;
    std::string holding_component() const { return active_; }

  private:
    void typed(const std::string &component, const QString &text);
    void stepped(const std::string &component, double value);
    void finished(const std::string &component);
    void restore_the_field(const std::string &component);
    void set_problem(const std::string &problem);
    bool parse(const std::string &component, const std::string &text, double *value, std::string *problem) const;
    void build_fields(QWidget *body);

    QWidget *body_ = nullptr;
    QLabel *state_label_ = nullptr;
    QLabel *pose_label_ = nullptr;
    QLabel *problem_label_ = nullptr;
    std::map<std::string, QDoubleSpinBox *> fields_;
    std::map<std::string, std::string> typed_;
    std::map<std::string, double> shown_;
    std::map<std::string, bool> dirty_;
    std::size_t field_count_ = 0;
    int shown_bone_ = -1;
    std::string shown_bone_name_;
    int shown_frame_ = -1;
    bool refreshing_ = false;
    std::string active_;
    std::string problem_;
    PreviewCallback preview_;
    CommitCallback commit_;
    CancelCallback cancel_;
};

}
}
