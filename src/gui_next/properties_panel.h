#pragma once

#include <QtWidgets/QWidget>

#include <functional>
#include <string>

class QLabel;
class QLineEdit;
class QCheckBox;

namespace mmdm {
namespace gui {

//   The properties panel's body: the pose of the selection as seven cells, the selected morph's weight, and the scene
//   camera's framing. A cell hands its number to the window, and the window turns it into one call; the panel changes
//   no value itself.
class PropertiesPanel {
  public:
    static const char *body_object_name() { return "mmdm_properties_body"; }
    static const char *state_label_name() { return "mmdm_properties_state"; }
    static const char *pose_label_name() { return "mmdm_prop_pose_line"; }

    static int minimum_width() { return 320; }

    //   The seven pose cells, then the two rows that are not a pose: the morph weight and the scene camera's numbers.
    static const std::vector<std::string> &the_components();
    static std::string the_field_object_name(const std::string &component);
    static bool is_a_camera_component(const std::string &component);
    static std::string the_morph_component();

    explicit PropertiesPanel(QWidget *body);

    void set_preview_callback(std::function<bool(const std::string &, double, std::string *)> callback);
    void set_commit_callback(std::function<bool(const std::string &, double, std::string *)> callback);
    void set_cancel_callback(std::function<void()> callback);

    //   The panel reads the properties answer's own text: the pose, the morph and the framing are cells of that answer,
    //   and a field shows what the answer says rather than a second copy of it.
    void refresh(const std::string &the_reading);
    void retranslate();

    std::string selected_morph() const;
    std::string field_text(const std::string &component) const;
    void type_into(const std::string &component, const std::string &text);
    bool commit(const std::string &component, double value, std::string *problem);
    bool preview(const std::string &component, double value, std::string *problem);
    void cancel();

    QWidget *body() const { return body_; }

  private:
    QWidget *body_ = nullptr;
    QLabel *state_label_ = nullptr;
    QLabel *pose_label_ = nullptr;
    QLabel *morph_label_ = nullptr;
    QLabel *camera_label_ = nullptr;
    QLineEdit *morph_field_ = nullptr;
    QCheckBox *perspective_ = nullptr;
    std::vector<QLineEdit *> fields_;
    std::function<bool(const std::string &, double, std::string *)> preview_;
    std::function<bool(const std::string &, double, std::string *)> commit_;
    std::function<void()> cancel_;
};

}
}
