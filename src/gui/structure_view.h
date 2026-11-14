#pragma once

#include "gui/selection_paint.h"
#include "operators/row_model.h"
#include "session/view_write.h"

#include <QtWidgets/QTreeWidget>

#include <functional>
#include <string>
#include <vector>

class QAction;
class QMenu;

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

//   The structure view's tree: the row model as a tree, three columns, a click that names the row and the way it changes
//   the selection, and the right-click menu of one row.
class StructureView {
  public:
    static const char *tree_object_name() { return "mmdm_structure_tree"; }

    static constexpr int kDefaultObjectWidth = 150;
    static constexpr int kDefaultKindWidth = 100;
    static constexpr int kDefaultKeysWidth = 120;

    struct Columns {
        int object = kDefaultObjectWidth;
        int kind = kDefaultKindWidth;
        int keys = kDefaultKeysWidth;
    };

    explicit StructureView(QTreeWidget *tree);
    ~StructureView();

    void set_row_clicked(std::function<void(const std::string &, values::SelectMode)> callback);
    void set_the_row_menu(std::function<std::vector<RowMenuItem>(const std::string &)> items,
                          std::function<std::string(const std::string &name, const std::string &identity)> run);

    //   The rows on show, and which of them stand in the selection: the tree draws what the session says and nothing
    //   else, so a click that was refused leaves the marks where they were.
    void show_rows(const values::RowModel &rows, const std::vector<std::string> &marked, const std::string &the_main);
    void retranslate();

    //   Which tier of the selection this row stands in. The painter of this view and the reader of both readings ask
    //   this one question; a main row that is not also a member stands in none, because the set is what is drawn.
    SelectionPaint paint_of(const std::string &identity) const;

    Columns columns() const;
    void set_columns(int object, int kind, int keys);
    int rows() const;
    int top_level_rows() const;
    std::vector<std::string> identities() const;
    const std::string &the_current_row() const { return current_; }
    //   The rows drawn in the selection, in the order the answer named them: the reader of the two panels' marks.
    const std::vector<std::string> &the_marked_rows() const { return marked_; }

    //   One row's menu, answered as a reading: what it holds, which item was chosen and where that item landed. The
    //   right button and a call both come through here, so a menu item is the same door a click on the menu row is.
    RowMenu open_the_menu(const std::string &identity, int item);

  private:
    void build_the_menu();
    //   The menu's items, put in place and answered back in order: the reading asks what they hold, the right button
    //   connects each one to the row it was opened for.
    std::vector<QAction *> put_the_items(const std::vector<RowMenuItem> &items);
    //   The button press under a row's menu: that row becomes the current one, and a row with nothing to offer opens
    //   no menu at all (there is nothing to choose, and an empty menu is not the same answer as no menu).
    void show_the_menu_at(const QPoint &at);
    QTreeWidgetItem *find_the_item(const std::string &identity) const;
    bool is_marked(const std::string &identity) const;

    QTreeWidget *tree_ = nullptr;
    QMenu *menu_ = nullptr;
    Columns columns_;
    std::string current_;
    std::vector<std::string> marked_;
    std::string the_main_;
    int rows_ = 0;
    std::function<void(const std::string &, values::SelectMode)> row_clicked_;
    std::function<std::vector<RowMenuItem>(const std::string &)> items_of_;
    std::function<std::string(const std::string &, const std::string &)> run_item_;
};

}
}
