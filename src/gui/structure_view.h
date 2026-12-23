#pragma once

#include "gui/rows_model.h"
#include "gui/selection_paint.h"
#include "operators/row_model.h"
#include "session/gizmo.h"
#include "session/view_write.h"

#include <QtCore/QAbstractListModel>
#include <QtCore/QObject>
#include <QtCore/QPointer>
#include <QtCore/QRect>
#include <QtCore/QSortFilterProxyModel>
#include <QtCore/QString>
#include <QtCore/QVariant>
#include <QtCore/QVariantMap>

#include <functional>
#include <optional>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

class QQuickItem;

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

//   The items a row's menu holds, as the scene reads them: one reset per row, because a menu belongs to one row.
class RowMenuModel : public QAbstractListModel {
    Q_OBJECT
  public:
    enum Role {
        NameRole = Qt::UserRole + 1,
        LabelRole,
        EnabledRole,
        CheckableRole,
        CheckedRole,
    };

    explicit RowMenuModel(QObject *parent = nullptr);

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QVariant data(const QModelIndex &index, int role) const override;
    QHash<int, QByteArray> roleNames() const override;

    void show(const std::vector<RowMenuItem> &items);
    const std::vector<RowMenuItem> &items() const { return items_; }

  private:
    std::vector<RowMenuItem> items_;
};

//   The one table as the structure view shows it: a row hangs under the nearest row above it with a smaller level, and
//   a row whose ancestor is folded is not in this filter. Everything else is the table's own answer.
class StructureRowsFilter : public QSortFilterProxyModel {
    Q_OBJECT
  public:
    explicit StructureRowsFilter(QObject *parent = nullptr);

    void refilter();
    bool row_is_visible(int row) const;
    int visible_index_of(int row) const;

  protected:
    bool filterAcceptsRow(int row, const QModelIndex &parent) const override;

  private:
    void rebuild_parents() const;

    mutable std::vector<int> parents_;
};

//   The structure view: the row table as a tree, the selection gestures a press carries, the one cell the panel draws
//   from, and the readings both its calls and its picture stand on. The row table itself is RowsModel; this view adds
//   the folded groups and the current row, which are window state and enter no value.
class StructureView : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString currentRow READ current_row_text NOTIFY changed)
    Q_PROPERTY(int currentVisibleIndex READ current_visible_index NOTIFY changed)
    Q_PROPERTY(QObject *rowsModel READ rows_model_object CONSTANT)
    Q_PROPERTY(QObject *rowMenu READ row_menu_object CONSTANT)
    Q_PROPERTY(int objectWidth READ object_width NOTIFY columns_changed)
    Q_PROPERTY(int kindWidth READ kind_width NOTIFY columns_changed)
    Q_PROPERTY(int keysWidth READ keys_width NOTIFY columns_changed)
    Q_PROPERTY(int columnsTotal READ columns_total NOTIFY columns_changed)
    Q_PROPERTY(int indentation READ indentation CONSTANT)
    Q_PROPERTY(QString objectColumnLabel READ object_column_label NOTIFY language_changed)
    Q_PROPERTY(QString kindColumnLabel READ kind_column_label NOTIFY language_changed)
    Q_PROPERTY(QString keysColumnLabel READ keys_column_label NOTIFY language_changed)

  public:
    static const char *tree_object_name() { return "mmdm_structure_tree"; }

    static constexpr int kIndentation = 6;
    static constexpr int kIndicatorBand = 16;
    static constexpr int kRowHeight = 18;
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

    //   The one table both panels read. The scene hands this view the window's own model once, at the moment the panel
    //   exists; no second copy of the rows is made here.
    Q_INVOKABLE void set_rows_model(QObject *model);
    QObject *rows_model_object();
    QObject *row_menu_object();

    void set_row_clicked(std::function<void(const values::RowIdentity &, values::SelectMode)> callback);
    void set_row_menu(std::function<std::vector<RowMenuItem>(const values::RowIdentity &)> items,
                      std::function<std::string(const std::string &name, const values::RowIdentity &identity)> run);

    void show_rows(const values::RowModel &rows, const std::vector<values::RowIdentity> &marked,
                   const std::optional<values::RowIdentity> &main);
    void retranslate();

    SelectionPaint paint_of(const values::RowIdentity &identity) const;

    Columns columns() const { return columns_; }
    int set_columns(int object, int kind, int keys);
    long long rebuilds() const;
    int rows() const;
    int top_level_rows() const;
    int visible_rows() const;
    std::vector<std::string> folded_rows() const;
    long long indicator_presses() const { return indicator_presses_; }
    long long indicator_toggles() const { return indicator_toggles_; }
    long long delete_keys_ignored() const { return delete_keys_ignored_; }
    bool press_indicator(const values::RowIdentity &identity);
    const std::vector<values::RowIdentity> &identities() const { return order_; }
    std::string current_row() const { return current_ ? current_->text() : std::string(); }
    //   The marked rows, in the order the selection gave them: a reading that listed them in another order would say
    //   something the selection did not.
    const std::vector<values::RowIdentity> &marked_rows() const { return marked_; }

    enum class ClickGesture { Replace, Add, Remove, Extend };

    static constexpr const char *kClickGestureNames = "replace,add,remove,extend";
    static const char *a_click_gesture_name(ClickGesture gesture);
    static bool a_click_gesture_named(const std::string &name, ClickGesture *out);
    //   Which gesture one press carries, read from that press's own modifiers: control adds, shift extends, else
    //   replaces. Never the keyboard's global state.
    static ClickGesture a_click_gesture_of(int modifiers);

    std::vector<std::pair<values::RowIdentity, values::SelectMode>>
    rows_this_click_names(const values::RowIdentity &identity, ClickGesture gesture) const;
    void click_row(const values::RowIdentity &identity, ClickGesture gesture);
    void set_current_row(const values::RowIdentity &identity);

    RowMenu open_menu(const values::RowIdentity &identity, int item);

    LiveReading live_reading(int panel_inset) const;
    Q_INVOKABLE QVariantMap liveReading() const;

    QString current_row_text() const { return QString::fromStdString(current_row()); }
    int current_visible_index() const;
    int object_width() const { return columns_.object; }
    int kind_width() const { return columns_.kind; }
    int keys_width() const { return columns_.keys; }
    int columns_total() const { return columns_.object + columns_.kind + columns_.keys; }
    int indentation() const { return kIndentation; }
    QString object_column_label() const;
    QString kind_column_label() const;
    QString keys_column_label() const;

    //   What the scene tells this view about the press it just took: the row, the modifiers of that press, the
    //   indicator cell, focus, the delete key, the view's own pixels, and the menu it opened.
    Q_INVOKABLE void row_pressed(const QString &identity, int modifiers);
    Q_INVOKABLE void indicator_pressed(const QString &identity);
    Q_INVOKABLE void delete_pressed();
    Q_INVOKABLE void move_current_row(int delta);
    Q_INVOKABLE void note_list(QObject *item);
    Q_INVOKABLE void note_view(int panel_width, int content_x, int content_y);
    Q_INVOKABLE bool open_row_menu(const QString &identity);
    Q_INVOKABLE QString choose_menu_item(int item);
    //   One header handle's drag, landed as the width of one column: which 0 is the object column, 1 the kind column,
    //   and the clamp is set_columns' own, so a drag and structure_display write the same two cells.
    Q_INVOKABLE void set_column_width(int which, int width);

  signals:
    void changed();
    void columns_changed();
    void language_changed();
    void current_row_moved(int visible_index);

  private:
    //   The one place QML's text becomes a row: every Q_INVOKABLE entrance of this view comes through it once.
    static bool row_named_in_entry(const QString &identity, values::RowIdentity *out);
    bool is_marked(const values::RowIdentity &identity) const;
    int row_of(const values::RowIdentity &identity) const;
    bool row_is_a_group(const values::RowIdentity &identity) const;
    std::vector<values::RowIdentity> range_between(const values::RowIdentity &anchor,
                                                   const values::RowIdentity &target) const;
    void notify_click(const values::RowIdentity &identity, ClickGesture gesture);

    Columns columns_;
    std::vector<values::RowIdentity> order_;
    std::unordered_map<values::RowIdentity, int, values::RowIdentityHash> at_row_;
    std::vector<values::RowIdentity> marked_;
    std::optional<values::RowIdentity> main_;
    std::optional<values::RowIdentity> current_;
    std::optional<values::RowIdentity> menu_identity_;
    long long indicator_presses_ = 0;
    long long indicator_toggles_ = 0;
    long long delete_keys_ignored_ = 0;
    int panel_width_ = 0;
    int content_x_ = 0;
    int content_y_ = 0;
    RowsModel *rows_model_ = nullptr;
    StructureRowsFilter *filter_ = nullptr;
    RowMenuModel *menu_model_ = nullptr;
    QPointer<QQuickItem> list_;
    std::function<void(const values::RowIdentity &, values::SelectMode)> row_clicked_;
    std::function<std::vector<RowMenuItem>(const values::RowIdentity &)> items_of_;
    std::function<std::string(const std::string &, const values::RowIdentity &)> run_item_;
};

}
}
