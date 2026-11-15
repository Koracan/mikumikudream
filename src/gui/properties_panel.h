#pragma once

#include <QtWidgets/QWidget>

#include <functional>
#include <string>
#include <utility>
#include <vector>

class QLabel;
class QDoubleSpinBox;
class QCheckBox;
class QVBoxLayout;

namespace mmdm {
namespace gui {

//   The properties panel's body: the summary of the session it stands on, the pose of the selection as seven cells, the
//   selected morph's weight, and the scene camera's framing. A cell hands its number to the window, and the window
//   turns it into one call; the panel changes no value itself. It reads two answers (the session's state and the
//   properties of the selection) and keeps no conclusion of its own beside them.
class PropertiesPanel {
  public:
    static const char *body_object_name() { return "mmdm_properties_body"; }
    static const char *state_label_name() { return "mmdm_properties_state"; }
    static const char *pose_label_name() { return "mmdm_prop_pose_line"; }
    static const char *bone_page_name() { return "mmdm_prop_bone_page"; }
    static const char *transform_page_name() { return "mmdm_prop_transform_page"; }
    static const char *morph_page_name() { return "mmdm_prop_morph_page"; }
    static const char *camera_page_name() { return "mmdm_prop_camera_page"; }

    static int minimum_width() { return 320; }

    //   The seven pose cells, then the two rows that are not a pose: the morph weight and the scene camera's numbers.
    static const std::vector<std::string> &the_components();
    static std::string the_field_object_name(const std::string &component);
    static bool is_a_camera_component(const std::string &component);
    static std::string the_morph_component();
    //   The number a person reads turned back into the number the data layer stores: the inverse of the conversion the
    //   panel applies to every cell it fills. A call that writes a field starts from what the cell shows, so the door is
    //   handed the data layer's own spelling.
    static double as_stored(const std::string &component, double shown);
    //   The one turn a camera angle is spelled by, in the degrees the cell shows: 200 and -160 are the same heading, so a
    //   confirm writes the smaller spelling of the turn and the hand reads which one it landed. A weight outside [0, 1]
    //   has no equivalent inside and is clamped instead; an angle always has one, so this folds and does not clamp.
    static double the_angle_folded(double degrees);

    //   Which of the four pages the panel shows right now: a page whose subject the selection does not stand on is not
    //   on the panel at all, title and cells together.
    struct PageVisibility {
        bool bone = false;
        bool transform = false;
        bool morph = false;
        bool camera = false;
    };

    //   One row of the panel as it stands: which cell it is, the number it shows a person (degrees and a positive
    //   distance, not the data layer's radians and negative), and whether the cell can be typed into.
    struct Cell {
        std::string component;
        double value = 0.0;
        bool enabled = false;
        //   The words the cell shows: a confirm writes the landed number back and the hand reads it there, so the text
        //   is a cell of its own and not a rendering of the number.
        std::string text;
    };

    //   What the panel holds right now, read off its own widgets: the answer a script asks for. The pages are the
    //   containers' own visibility, which is not the same question as whether a cell holds a number.
    struct LiveFields {
        std::string pose_line;
        PageVisibility visible;
        std::vector<Cell> values;
        std::string morph;
        double morph_weight = 0.0;
        bool morph_enabled = false;
        std::string morph_text;
        std::string camera_line;
        bool camera_perspective = false;
        std::vector<Cell> camera_values;
        std::string problem;
    };

    explicit PropertiesPanel(QWidget *body);

    void set_preview_callback(std::function<bool(const std::string &, double, std::string *)> callback);
    void set_commit_callback(std::function<bool(const std::string &, double, std::string *)> callback);
    void set_cancel_callback(std::function<void()> callback);

    //   The panel reads the two answers' own texts: the summary is the state's cells and the numbers are the properties
    //   of the selection, so the panel shows what those answers say instead of a second copy of them.
    void refresh(const std::string &the_state_reading, const std::string &the_properties_reading);
    void retranslate();

    LiveFields live_fields() const;

    std::string selected_morph() const;
    std::string field_text(const std::string &component) const;
    void type_into(const std::string &component, const std::string &text);
    //   What a confirm landed, shown in the cell it was typed in: the box's own six decimals, and past the gate that
    //   keeps a refresh out of a cell holding the keyboard, because this is that confirm and not a refresh.
    void show_the_confirmed(const std::string &component, double value);
    bool commit(const std::string &component, double value, std::string *problem);
    bool preview(const std::string &component, double value, std::string *problem);
    void cancel();

    QWidget *body() const { return body_; }

  private:
    void refresh_the_summary(const std::string &the_state_reading);
    void refresh_the_pages(const std::string &the_properties_reading);
    void build_the_bone_page(QVBoxLayout *column);
    void build_the_transform_page(QVBoxLayout *column);
    void build_the_morph_page(QVBoxLayout *column);
    void build_the_camera_page(QVBoxLayout *column);
    void enable_the_pose_cells(bool can_translate, bool can_rotate);
    QDoubleSpinBox *make_a_field(QWidget *parent, const std::string &component, double low, double high);
    QDoubleSpinBox *the_field(const std::string &component) const;
    void show_a_number(const std::string &component, double value);
    bool a_rotation_cell_holds_the_keyboard() const;
    void say_the_problem(const std::string &problem);
    static bool the_box_holds_the_keyboard(const QDoubleSpinBox *box);

    QWidget *body_ = nullptr;
    QLabel *state_label_ = nullptr;
    QWidget *bone_page_ = nullptr;
    QWidget *transform_page_ = nullptr;
    QWidget *morph_page_ = nullptr;
    QWidget *camera_page_ = nullptr;
    QLabel *pose_label_ = nullptr;
    QLabel *morph_label_ = nullptr;
    QLabel *camera_label_ = nullptr;
    QLabel *problem_label_ = nullptr;
    QDoubleSpinBox *morph_field_ = nullptr;
    QCheckBox *perspective_ = nullptr;
    std::vector<QDoubleSpinBox *> fields_;
    //   Each row's own label beside the catalog key it reads: a retranslation is the key read again, never a second
    //   copy of the text.
    std::vector<std::pair<std::string, QLabel *>> labels_;
    std::function<bool(const std::string &, double, std::string *)> preview_;
    std::function<bool(const std::string &, double, std::string *)> commit_;
    std::function<void()> cancel_;
};

}
}
