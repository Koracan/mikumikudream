#pragma once

#include "gui/selection_paint.h"
#include "operators/row_model.h"
#include "session/view_write.h"

#include <QtCore/QObject>
#include <QtCore/QRect>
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
class StructureView : public QObject {
  public:
    static const char *tree_object_name() { return "mmdm_structure_tree"; }

    //   一级缩进的像素数：三级树（模型 -> 表示枠组 -> 骨）因此一共退 2 格。
    static constexpr int kIndentation = 6;
    static constexpr int kDefaultObjectWidth = 150;
    static constexpr int kDefaultKindWidth = 100;
    static constexpr int kDefaultKeysWidth = 60;
    //   三栏能拖到多窄、多宽：再窄就看不见字，再宽一张屏也放不下。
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

    //   名字那一栏装不下的行：完整名字与它此刻带着的悬停提示。
    struct ElidedName {
        std::string identity;
        std::string name;
        std::string tooltip;
    };

    //   一行此刻退了多少像素：量的是控件画出来的那一格，不是把层级再算一遍。
    struct RowIndent {
        std::string identity;
        int indent = 0;
    };

    //   一行被画成什么，以及这一行的字是不是加粗：两格都从控件那一句判定来，不是另写一份规则。
    struct PaintedRow {
        std::string identity;
        SelectionPaint paint = SelectionPaint::None;
        bool bold = false;
    };

    //   这一份视图此刻的那几格：行、档位、缩进、符号与文字的矩形、两个计数器、折叠身份、被省略的名字。
    //   一格都量不到的（没有窗口的那一跑）在 missing 里点名，答案照旧是一个对象。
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

    LiveReading live_reading() const;

    explicit StructureView(QTreeWidget *tree);
    ~StructureView() override;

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

    //   三栏此刻的宽度读的是表头自己的那三格，不另记一份（手拖与算子走的是同一条路）。
    Columns columns() const;
    //   把三栏收进能画出来的范围再交给表头；返回这一次真的变了的格数。
    int set_columns(int object, int kind, int keys);
    //   这一棵树从头搭过几次：身份与次序都没变的那一趟只把字写回那几个格子，不重建。
    long long rebuilds() const { return rebuilds_; }
    int rows() const;
    int top_level_rows() const;
    int visible_rows() const;
    //   折起来的组（有子项、又没展开的那几行）：折叠是窗口私有的状态，刷新不替人展开一个组。
    std::vector<std::string> folded_rows() const;
    //   展开符号那一格被按了几次，其中几次真的换了展开状态。
    long long indicator_presses() const { return indicator_presses_; }
    long long indicator_toggles() const { return indicator_toggles_; }
    //   结构视图只选不删：按下删除键的次数（它被接住，什么也不删）。
    long long delete_keys_ignored() const { return delete_keys_ignored_; }
    //   按一下某一行的符号：与真的按下那一格走同一处。没有符号的那一行什么也不做，返回 false。
    bool press_the_indicator(const std::string &identity);
    std::vector<std::string> identities() const;
    //   控件此刻的当前行读的是控件自己那一格：键盘把它挪走之后它与上一次点过的那一行不是同一行。
    std::string the_current_row() const;
    //   The rows drawn in the selection, in the order the answer named them: the reader of the two panels' marks.
    const std::vector<std::string> &the_marked_rows() const { return marked_; }

    //   一次点击按哪一样改集合：无修饰替换、Ctrl 加选（点已经选中的那一行是去掉）、Shift 从当前行连选。
    enum class ClickGesture { Replace, Add, Remove, Extend };

    static constexpr const char *kClickGestureNames = "replace,add,remove,extend";
    static const char *a_click_gesture_name(ClickGesture gesture);
    static bool a_click_gesture_named(const std::string &name, ClickGesture *out);

    //   这一次点击把哪几行按什么方式交给会话，按交出去的次序（最后一行是主选中）。组行不属于这一列：它只开合。
    std::vector<std::pair<std::string, values::SelectMode>> the_rows_this_click_names(const std::string &identity,
                                                                                      ClickGesture gesture) const;
    //   一次点击落在这一行上：组行按它自己的符号开合，其余按上面那一列交给窗口；当前行落到这一行。
    void click_the_row(const std::string &identity, ClickGesture gesture);
    //   当前行落到某一行（刷新之后把当前行钉回主选中那一行也走这里）。
    void set_the_current_row(const std::string &identity);

    //   One row's menu, answered as a reading: what it holds, which item was chosen and where that item landed. The
    //   right button and a call both come through here, so a menu item is the same door a click on the menu row is.
    RowMenu open_the_menu(const std::string &identity, int item);

  protected:
    bool eventFilter(QObject *watched, QEvent *event) override;

  private:
    std::vector<QTreeWidgetItem *> all_items() const;
    //   从锚点那一行到这一行之间那几根骨与 IK 骨，按行序，两头都不算。
    std::vector<std::string> the_range_between(const std::string &anchor, const std::string &target) const;
    bool the_row_is_a_group(const std::string &identity) const;
    void notify_the_click(const std::string &identity, ClickGesture gesture);
    //   按一下某一行的符号：真的按下与"点一下这个组行"那一处都走这里，计数与开合只有一份。
    void toggle_the_indicator(const QModelIndex &index);
    void build_the_tree(const values::RowModel &rows);
    //   一次刷新里不变的那几格（名字、类型、键数、悬停提示）写回行上：换语言与换帧号都走这一处。
    void write_the_row_texts(const values::RowModel &rows) const;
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
    long long rebuilds_ = 0;
    bool updating_ = false;
    //   上一次按下是这个视图接住的：它那一条松开也归这里，控件不拿它去挪当前行。
    bool the_press_is_ours_ = false;
    long long indicator_presses_ = 0;
    long long indicator_toggles_ = 0;
    long long delete_keys_ignored_ = 0;
    std::function<void(const std::string &, values::SelectMode)> row_clicked_;
    std::function<std::vector<RowMenuItem>(const std::string &)> items_of_;
    std::function<std::string(const std::string &, const std::string &)> run_item_;
};

}
}
