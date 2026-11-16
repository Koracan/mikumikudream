#pragma once

#include "gui_next/selection_paint.h"
#include "operators/row_model.h"
#include "session/gizmo.h"
#include "session/view_write.h"

#include <QtCore/QObject>
#include <QtCore/QRect>
#include <QtCore/QString>

#include <functional>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

//   One item of a row's right-click menu: what it runs, what it says, and whether this row can run it now.
struct RowMenuItem {
    std::string name;
    std::string label;
    bool enabled = false;
    bool checkable = false;
    bool checked = false;
};

//   What one right-click answered: which row, whether it is there, whether a menu opened, what the menu holds, which
//   item was chosen and where that item landed.
struct RowMenu {
    std::string identity;
    bool found = false;
    bool opened = false;
    std::vector<RowMenuItem> items;
    int chosen = -1;
    std::string landed;
};

//   The structure view: the row model as a tree, and the one cell the panel draws it from. This ticket carries the
//   surface and the selection rules a click already needs; the drawing arrives with the panel's own ticket.
class StructureView : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString currentRow READ current_row_text NOTIFY changed)

  public:
    static const char *tree_object_name() { return "mmdm_structure_tree"; }

    static constexpr int kIndentation = 6;
    static constexpr int kDefaultObjectWidth = 150;
    static constexpr int kDefaultKindWidth = 100;
    static constexpr int kDefaultKeysWidth = 60;
    static constexpr int kMinColumnWidth = 24;
    static constexpr int kMaxColumnWidth = 4000;

    struct Columns {
        int object = kDefaultObjectWidth;
        int kind = kDefaultKindWidth;
        int keys = kDefaultKeysWidth;
    };

    struct Scrollbar {
        int minimum = 0;
        int maximum = 0;
        int page_step = 0;
        int value = 0;
    };

    struct ElidedName {
        std::string identity;
        std::string name;
        std::string tooltip;
    };

    struct RowIndent {
        std::string identity;
        int indent = 0;
    };

    struct PaintedRow {
        std::string identity;
        SelectionPaint paint = SelectionPaint::None;
        bool bold = false;
    };

    struct LiveReading {
        int rows = 0;
        int visible_rows = 0;
        std::vector<std::string> identities;
        std::vector<std::string> folded;
        bool has_current = false;
        std::string current;
        std::vector<std::string> marked;
        std::size_t painted_rows = 0;
        std::vector<std::string> painted_identities;
        std::size_t main_rows = 0;
        std::string main_identity;
        std::vector<PaintedRow> paints;
        int indentation = 0;
        std::vector<RowIndent> indents;
        int current_indent = -1;
        QRect indicator_rect;
        QRect text_rect;
        long long indicator_presses = 0;
        long long indicator_toggles = 0;
        long long delete_keys_ignored = 0;
        long long rebuilds = 0;
        Columns columns;
        int columns_total = 0;
        int panel_width = 0;
        int first_column_x = 0;
        Scrollbar hscroll;
        std::vector<ElidedName> elided;
        std::vector<std::string> missing;
    };

    explicit StructureView(QObject *parent = nullptr);

    void set_row_clicked(std::function<void(const std::string &, values::SelectMode)> callback);
    void set_the_row_menu(std::function<std::vector<RowMenuItem>(const std::string &)> items,
                          std::function<std::string(const std::string &name, const std::string &identity)> run);

    void show_rows(const values::RowModel &rows, const std::vector<std::string> &marked, const std::string &the_main);
    void retranslate();

    SelectionPaint paint_of(const std::string &identity) const;

    Columns columns() const { return columns_; }
    int set_columns(int object, int kind, int keys);
    long long rebuilds() const { return rebuilds_; }
    int rows() const { return static_cast<int>(identities_.size()); }
    int top_level_rows() const { return static_cast<int>(roots_.size()); }
    int visible_rows() const;
    std::vector<std::string> folded_rows() const;
    long long indicator_presses() const { return indicator_presses_; }
    long long indicator_toggles() const { return indicator_toggles_; }
    long long delete_keys_ignored() const { return delete_keys_ignored_; }
    bool press_the_indicator(const std::string &identity);
    std::vector<std::string> identities() const { return identities_; }
    std::string the_current_row() const { return current_; }
    const std::vector<std::string> &the_marked_rows() const { return marked_; }

    enum class ClickGesture { Replace, Add, Remove, Extend };

    static constexpr const char *kClickGestureNames = "replace,add,remove,extend";
    static const char *a_click_gesture_name(ClickGesture gesture);
    static bool a_click_gesture_named(const std::string &name, ClickGesture *out);

    std::vector<std::pair<std::string, values::SelectMode>> the_rows_this_click_names(const std::string &identity,
                                                                                      ClickGesture gesture) const;
    void click_the_row(const std::string &identity, ClickGesture gesture);
    void set_the_current_row(const std::string &identity);

    RowMenu open_the_menu(const std::string &identity, int item);

    LiveReading live_reading() const;

    QString current_row_text() const { return QString::fromStdString(current_); }

  signals:
    void changed();

  private:
    bool the_row_is_a_group(const std::string &identity) const;
    void notify_the_click(const std::string &identity, ClickGesture gesture);

    Columns columns_;
    std::vector<std::string> identities_;
    std::vector<std::string> roots_;
    std::vector<std::string> marked_;
    std::vector<std::string> folded_;
    std::string the_main_;
    std::string current_;
    long long rebuilds_ = 0;
    long long indicator_presses_ = 0;
    long long indicator_toggles_ = 0;
    long long delete_keys_ignored_ = 0;
    std::function<void(const std::string &, values::SelectMode)> row_clicked_;
    std::function<std::vector<RowMenuItem>(const std::string &)> items_of_;
    std::function<std::string(const std::string &, const std::string &)> run_item_;
};

}
}
