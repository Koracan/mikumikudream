#include "gui/structure_view.h"

#include "gui/language.h"

#include <QtCore/QEvent>
#include <QtCore/QMetaObject>
#include <QtCore/QModelIndex>
#include <QtCore/QString>
#include <QtGui/QKeyEvent>
#include <QtGui/QMouseEvent>
#include <QtGui/QAction>
#include <QtGui/QFontMetrics>
#include <QtGui/QPainter>
#include <QtGui/QPalette>
#include <QtWidgets/QHeaderView>
#include <QtWidgets/QMenu>
#include <QtWidgets/QScrollBar>
#include <QtWidgets/QStyledItemDelegate>
#include <QtWidgets/QStyle>
#include <QtWidgets/QStyleOptionViewItem>
#include <QtWidgets/QTreeWidgetItem>

#include <algorithm>
#include <cstddef>

namespace mmdm {
namespace gui {
namespace {

QString a_column_label(const char *key) { return mmdm::gui::tr(key); }

//  一行是哪一种行只有一处说（行模型给的那一类），这里只把它翻成目录里的那一条。
const char *the_kind_key(values::RowClass one) {
    switch (one) {
    case values::RowClass::Model:
        return "structure.kind.model";
    case values::RowClass::DisplayFrame:
        return "structure.kind.display_frame";
    case values::RowClass::SpecialFrame:
        return "structure.kind.special_frame";
    case values::RowClass::Ungrouped:
        return "structure.kind.ungrouped";
    case values::RowClass::MorphCategory:
        return "structure.kind.morph_category";
    case values::RowClass::Controllers:
        return "structure.kind.controllers";
    case values::RowClass::Bone:
        return "structure.kind.bone";
    case values::RowClass::Morph:
        return "structure.kind.morph";
    case values::RowClass::Camera:
        return "structure.kind.camera";
    case values::RowClass::Ik:
        return "structure.kind.ik";
    case values::RowClass::Controller:
        return "structure.kind.controller";
    }
    return "structure.kind.model";
}

QString a_kind_cell(const values::Row &row) { return mmdm::gui::tr(the_kind_key(values::row_class_of(row))); }

std::string identity_of_index(const QModelIndex &index) {
    return index.isValid() ? index.data(Qt::UserRole).toString().toStdString() : std::string();
}

//   这一行量它自己的字时用哪一格：与画家交给基类的那一格同源，当家的那一行才是加粗的。
QFont the_font_of(const QTreeView &tree, const QTreeWidgetItem *item, SelectionPaint paint) {
    QFont font = item == nullptr ? QFont() : item->font(0).resolve(tree.font());
    font.setBold(selection_style(paint).bold);
    return font;
}

//   这一行文字的左沿与宽：左沿是样式给文字的那一格的左沿，宽是这一行自己的字量出来的宽。
QRect the_text_rect(const QTreeView &tree, const QModelIndex &index, const QFont &font) {
    if (index.model() == nullptr || !index.isValid())
        return QRect();
    const QRect content = tree.visualRect(index);
    if (!content.isValid())
        return QRect();
    QStyleOptionViewItem option;
    option.rect = content;
    QRect area = tree.style()->subElementRect(QStyle::SE_ItemViewItemText, &option, &tree);
    if (!area.isValid())
        area = content;
    //   画字的那条路把这个框再往里让 "这一格 + 1" 个像素：量文字左沿要用同一个数，否则量出来的是格子不是字。
    const int margin = tree.style()->pixelMetric(QStyle::PM_FocusFrameHMargin, &option, &tree) + 1;
    area.adjust(margin, 0, -margin, 0);
    const int width = std::min(area.width(), QFontMetrics(font).horizontalAdvance(index.data().toString()));
    return QRect(area.x(), content.y(), width, content.height());
}

//  展开符号那一格：这一行的内容左沿往左一格（没有子项的行走不过这一格）。
QRect the_indicator_cell(const QTreeView &tree, const QModelIndex &index) {
    if (!index.isValid() || index.model() == nullptr || index.model()->rowCount(index) == 0)
        return QRect();
    const QRect content = tree.visualRect(index);
    if (!content.isValid())
        return QRect();
    return QRect(content.x() - tree.indentation(), content.y(), tree.indentation(), content.height());
}

//  一档的那一笔记在行上：整棵树的每一行只由这一处上色（符号那一格与右边没被三栏占满的那一截也算在行里）。
class RowPaintDelegate : public QStyledItemDelegate {
  public:
    RowPaintDelegate(const StructureView &view, QTreeView &tree) : view_(view), tree_(tree) {}

    void paint(QPainter *painter, const QStyleOptionViewItem &option, const QModelIndex &index) const override {
        if (painter == nullptr) {
            QStyledItemDelegate::paint(painter, option, index);
            return;
        }
        QStyleOptionViewItem row = option;
        row.state &= ~QStyle::State_Selected;
        const SelectionPaint paint = view_.paint_of(identity_of_index(index));
        const SelectionStyle style = selection_style(paint);
        const bool filled = paint != SelectionPaint::None && index.column() == 0;
        if (filled) {
            //   一行只由这一处上色：符号那一格、三栏，以及右栏没占满的那一截都在这一格里。
            const int width = tree_.viewport() != nullptr ? tree_.viewport()->width() : option.rect.width();
            painter->fillRect(QRect(0, option.rect.y(), width, option.rect.height()), style.fill);
        }
        if (paint != SelectionPaint::None) {
            row.palette.setColor(QPalette::Text, style.text);
            row.palette.setColor(QPalette::HighlightedText, style.text);
            row.font.setBold(style.bold);
        }
        QStyledItemDelegate::paint(painter, row, index);
        if (filled && index.model() != nullptr && index.model()->rowCount(index) > 0) {
            //   符号是控件在行之前画的，填上颜色就把它盖住了：填完之后在那一格上再画一次。
            QStyleOptionViewItem branch = row;
            branch.rect = the_indicator_cell(tree_, index);
            branch.state = QStyle::State_Enabled | QStyle::State_Children;
            if (tree_.isExpanded(index))
                branch.state |= QStyle::State_Open;
            tree_.style()->drawPrimitive(QStyle::PE_IndicatorBranch, &branch, painter, &tree_);
        }
    }

  private:
    const StructureView &view_;
    QTreeView &tree_;
};

}

StructureView::StructureView(QTreeWidget *tree) : tree_(tree) {
    if (tree_ == nullptr)
        return;
    tree_->setObjectName(QString::fromUtf8(tree_object_name()));
    tree_->setHeaderLabels({a_column_label("structure.column.object"), a_column_label("structure.column.kind"),
                            a_column_label("structure.column.keys")});
    tree_->setMinimumWidth(kDefaultObjectWidth + kDefaultKindWidth);
    tree_->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Ignored);
    //   The set the tree draws lives in this view and nowhere else: the widget's own selection table stays empty, so
    //   the style has no second stroke to paint and losing the focus cannot dim a row.
    tree_->setSelectionMode(QAbstractItemView::NoSelection);
    tree_->setIndentation(kIndentation);
    if (QHeaderView *header = tree_->header()) {
        //   三栏只由人拖与那条窗口算子改：默认值只有这一份，刷新行模型不重算宽度，末栏也不吃掉剩下的宽度。
        header->setSectionResizeMode(QHeaderView::Interactive);
        header->setStretchLastSection(false);
        header->setMinimumSectionSize(kMinColumnWidth);
    }
    tree_->setItemDelegate(new RowPaintDelegate(*this, *tree_));
    tree_->viewport()->installEventFilter(this);
    tree_->installEventFilter(this);
    set_columns(columns_.object, columns_.kind, columns_.keys);
    //   键盘把当前行挪走，与点一下那一行是同一件事：选择跟着走（组行除外：挪到一个组上不改选择，也不开合它）。
    QObject::connect(tree_, &QTreeWidget::currentItemChanged, tree_,
                     [this](QTreeWidgetItem *current, QTreeWidgetItem *) {
                         if (updating_ || current == nullptr)
                             return;
                         const std::string identity = current->data(0, Qt::UserRole).toString().toStdString();
                         if (identity.empty() || identity == current_ || the_row_is_a_group(identity))
                             return;
                         current_ = identity;
                         notify_the_click(identity, ClickGesture::Replace);
                     });
}

const char *StructureView::a_click_gesture_name(ClickGesture gesture) {
    switch (gesture) {
    case ClickGesture::Replace:
        return "replace";
    case ClickGesture::Add:
        return "add";
    case ClickGesture::Remove:
        return "remove";
    case ClickGesture::Extend:
        return "extend";
    }
    return "replace";
}

bool StructureView::a_click_gesture_named(const std::string &name, ClickGesture *out) {
    for (const ClickGesture gesture :
         {ClickGesture::Replace, ClickGesture::Add, ClickGesture::Remove, ClickGesture::Extend}) {
        if (name == a_click_gesture_name(gesture)) {
            *out = gesture;
            return true;
        }
    }
    return false;
}

bool StructureView::the_row_is_a_group(const std::string &identity) const {
    values::RowIdentity parsed;
    return values::parse_row_identity(identity, &parsed) && parsed.kind == values::RowKind::Group;
}

std::vector<std::string> StructureView::the_range_between(const std::string &anchor, const std::string &target) const {
    std::vector<std::string> out;
    const std::vector<QTreeWidgetItem *> items = all_items();
    int from = -1;
    int to = -1;
    for (std::size_t index = 0; index < items.size(); ++index) {
        const std::string identity = items[index]->data(0, Qt::UserRole).toString().toStdString();
        if (identity == anchor)
            from = static_cast<int>(index);
        if (identity == target)
            to = static_cast<int>(index);
    }
    if (from < 0 || to < 0)
        return out;
    const int first = from < to ? from : to;
    const int last = from < to ? to : from;
    for (int index = first; index <= last; ++index) {
        //   连选只连骨与 IK 骨：中间那些组行与形态行不进来。
        values::RowIdentity parsed;
        const std::string identity =
            items[static_cast<std::size_t>(index)]->data(0, Qt::UserRole).toString().toStdString();
        if (!values::parse_row_identity(identity, &parsed))
            continue;
        if (parsed.kind != values::RowKind::Bone && parsed.kind != values::RowKind::Ik)
            continue;
        if (index == from || index == to)
            continue;
        out.push_back(items[static_cast<std::size_t>(index)]->data(0, Qt::UserRole).toString().toStdString());
    }
    return out;
}

std::vector<std::pair<std::string, values::SelectMode>>
StructureView::the_rows_this_click_names(const std::string &identity, ClickGesture gesture) const {
    std::vector<std::pair<std::string, values::SelectMode>> out;
    values::RowIdentity target;
    if (!values::parse_row_identity(identity, &target))
        return out;
    if (gesture == ClickGesture::Remove) {
        out.emplace_back(identity, values::SelectMode::Remove);
        return out;
    }
    if (gesture == ClickGesture::Add) {
        //   Ctrl 点已经选中的那一行是去掉：加与去是同一个手势的两面。
        out.emplace_back(identity, is_marked(identity) ? values::SelectMode::Remove : values::SelectMode::Add);
        return out;
    }
    values::RowIdentity anchor;
    const bool have_anchor = values::parse_row_identity(current_, &anchor);
    const bool a_bone = target.kind == values::RowKind::Bone || target.kind == values::RowKind::Ik;
    if (gesture == ClickGesture::Extend && a_bone && have_anchor && anchor.model == target.model) {
        for (const std::string &one : the_range_between(current_, identity))
            out.emplace_back(one, values::SelectMode::Add);
        out.emplace_back(identity, values::SelectMode::Add);
        return out;
    }
    //   Shift 落到另一份模型的骨上（或者落在不是骨的行上）：只把点中的那一行交出去，跨模型的那一下由会话点名拒绝。
    out.emplace_back(identity, gesture == ClickGesture::Extend ? values::SelectMode::Add : values::SelectMode::Replace);
    return out;
}

void StructureView::notify_the_click(const std::string &identity, ClickGesture gesture) {
    if (!row_clicked_)
        return;
    for (const std::pair<std::string, values::SelectMode> &one : the_rows_this_click_names(identity, gesture))
        row_clicked_(one.first, one.second);
}

void StructureView::set_the_current_row(const std::string &identity) {
    current_ = identity;
    QTreeWidgetItem *item = find_the_item(identity);
    if (item == nullptr || !tree_)
        return;
    const bool previous = updating_;
    updating_ = true;
    tree_->setCurrentItem(item);
    updating_ = previous;
}

void StructureView::click_the_row(const std::string &identity, ClickGesture gesture) {
    if (the_row_is_a_group(identity)) {
        //   组行只开合：这一下与按它自己的符号是同一处，会话的选择一格不动。
        press_the_indicator(identity);
        return;
    }
    //   锚点读的是这一下之前的当前行，所以先把该交出去的那几行算出来，再落当前行。
    const std::vector<std::pair<std::string, values::SelectMode>> rows = the_rows_this_click_names(identity, gesture);
    set_the_current_row(identity);
    if (!row_clicked_)
        return;
    for (const std::pair<std::string, values::SelectMode> &one : rows)
        row_clicked_(one.first, one.second);
}

StructureView::LiveReading StructureView::live_reading() const {
    LiveReading out;
    if (tree_ == nullptr) {
        //   没有控件就没有一格量得到：缺的是哪几格由这里点名，整条读数不因此被拒。
        out.missing = {"rows",    "identities", "folded",  "current", "marked",  "paints",
                       "indents", "indicator",  "presses", "columns", "hscroll", "elided"};
        return out;
    }
    const std::vector<QTreeWidgetItem *> items = all_items();
    out.rows = static_cast<int>(items.size());
    out.marked = marked_;
    for (QTreeWidgetItem *item : items) {
        const std::string identity = item->data(0, Qt::UserRole).toString().toStdString();
        out.identities.push_back(identity);
        bool hidden = false;
        for (const QTreeWidgetItem *parent = item->parent(); parent != nullptr; parent = parent->parent())
            hidden = hidden || !parent->isExpanded();
        if (!hidden)
            ++out.visible_rows;
        //   这一行退了多少像素：折起来的组里那些行控件没有摆出来，量不到就报 -1。
        const QRect placed = tree_->visualRect(tree_->indexFromItem(item));
        out.indents.push_back(RowIndent{identity, placed.isValid() ? placed.x() : -1});
        //   这一行被画成什么、字重是不是加粗：两格都问控件那一句判定（画家问的也是它）。
        const SelectionPaint paint = paint_of(identity);
        const bool bold = selection_style(paint).bold;
        out.paints.push_back(PaintedRow{identity, paint, bold});
        if (paint != SelectionPaint::None) {
            ++out.painted_rows;
            out.painted_identities.push_back(identity);
        }
        if (bold)
            ++out.main_rows;
    }
    //   会话点名的那一行与真的画上了那一档的行是两件事：什么都没选时点名的是模型行，而它不上那一档。
    out.main_identity = the_main_;
    out.folded = folded_rows();
    out.indentation = tree_->indentation();
    out.current = the_current_row();
    out.has_current = !out.current.empty();
    out.rebuilds = rebuilds_;
    out.indicator_presses = indicator_presses_;
    out.indicator_toggles = indicator_toggles_;
    out.delete_keys_ignored = delete_keys_ignored_;
    out.columns = columns_;
    out.columns_total = columns_.object + columns_.kind + columns_.keys;
    out.panel_width = tree_->viewport() != nullptr ? tree_->viewport()->width() : 0;
    out.first_column_x = tree_->columnViewportPosition(0);
    if (const QScrollBar *bar = tree_->horizontalScrollBar()) {
        out.hscroll.minimum = bar->minimum();
        out.hscroll.maximum = bar->maximum();
        out.hscroll.page_step = bar->pageStep();
        out.hscroll.value = bar->value();
    }
    //   当前行退到哪一格、它左边那两格（符号那一格、文字的左沿与宽）：量的是控件画出来的那几格。
    if (QTreeWidgetItem *standing = tree_->currentItem()) {
        const QModelIndex index = tree_->indexFromItem(standing);
        const QRect content = tree_->visualRect(index);
        out.current_indent = content.isValid() ? content.x() : -1;
        out.indicator_rect = the_indicator_cell(*tree_, index);
        out.text_rect = the_text_rect(*tree_, index, the_font_of(*tree_, standing, paint_of(the_current_row())));
        if (out.current_indent < 0)
            out.missing.push_back("current_indent");
        if (!out.indicator_rect.isValid())
            out.missing.push_back("indicator_rect");
        if (!out.text_rect.isValid())
            out.missing.push_back("text_rect");
    } else {
        out.missing.push_back("current");
    }
    //   名字那一栏画不下的行：把它的完整名字与它此刻带着的悬停提示一起交出来。量的是这一行自己的字。
    for (QTreeWidgetItem *item : items) {
        const std::string identity = item->data(0, Qt::UserRole).toString().toStdString();
        const QString name = item->text(0);
        const QFont font = the_font_of(*tree_, item, paint_of(identity));
        if (QFontMetrics(font).horizontalAdvance(name) > columns_.object)
            out.elided.push_back(ElidedName{identity, name.toStdString(), item->toolTip(0).toStdString()});
    }
    return out;
}

StructureView::~StructureView() {
    if (tree_ == nullptr)
        return;
    tree_->viewport()->removeEventFilter(this);
    tree_->removeEventFilter(this);
    tree_->setItemDelegate(nullptr);
}

bool StructureView::eventFilter(QObject *watched, QEvent *event) {
    if (tree_ == nullptr || event == nullptr)
        return QObject::eventFilter(watched, event);
    if (watched == tree_ && event->type() == QEvent::KeyPress &&
        static_cast<QKeyEvent *>(event)->key() == Qt::Key_Delete) {
        //   结构视图只选不删：删除键在这里被接住，什么也不删，别的键照旧交给控件。
        ++delete_keys_ignored_;
        event->accept();
        return true;
    }
    if (watched != tree_->viewport())
        return QObject::eventFilter(watched, event);
    //   这一次点击的松开也留在这里：控件自己那一条松开会把当前行挪到鼠标下，而当前行就是连选的锚点，
    //   于是松开这一步会把按下刚写好的加选与连选换成一次替换。
    if (event->type() == QEvent::MouseButtonRelease && the_press_is_ours_) {
        the_press_is_ours_ = false;
        event->accept();
        return true;
    }
    //   同一个格子上的第二次快按会被平台翻成双击、不再发一次按下：符号这一格两种都认，连点几下就开合几下。
    if (event->type() != QEvent::MouseButtonPress && event->type() != QEvent::MouseButtonDblClick)
        return QObject::eventFilter(watched, event);
    const QMouseEvent *mouse = static_cast<const QMouseEvent *>(event);
    if (mouse->button() != Qt::LeftButton)
        return QObject::eventFilter(watched, event);
    const QModelIndex index = tree_->indexAt(mouse->position().toPoint());
    const QRect cell = the_indicator_cell(*tree_, index);
    if (cell.isValid() && cell.contains(mouse->position().toPoint())) {
        //   符号那一格只切换展开：这一下不再往下走控件"落当前行 / 改选中"的那条路。
        toggle_the_indicator(index);
        the_press_is_ours_ = event->type() == QEvent::MouseButtonPress;
        return true;
    }
    //   一次按下按的是这一下自己的修饰键，不是键鼠全局那一格：控件在按下时就改当前行（替换语义），
    //   等到松开才由 itemClicked 判手势，那时锚点已经不是按下之前那一行，连选与加选都塌成一次替换。
    if (event->type() != QEvent::MouseButtonPress || !index.isValid())
        return QObject::eventFilter(watched, event);
    //   indexAt 给的是鼠标下那一栏的那一格，而身份只写在第一栏上。
    const std::string identity = index.siblingAtColumn(0).data(Qt::UserRole).toString().toStdString();
    if (identity.empty())
        return QObject::eventFilter(watched, event);
    ClickGesture gesture = ClickGesture::Replace;
    if ((mouse->modifiers() & Qt::ControlModifier) != 0)
        gesture = ClickGesture::Add;
    else if ((mouse->modifiers() & Qt::ShiftModifier) != 0)
        gesture = ClickGesture::Extend;
    the_press_is_ours_ = true;
    tree_->setFocus(Qt::MouseFocusReason);
    click_the_row(identity, gesture);
    return true;
}

std::vector<QTreeWidgetItem *> StructureView::all_items() const {
    std::vector<QTreeWidgetItem *> out;
    if (tree_ == nullptr)
        return out;
    std::function<void(QTreeWidgetItem *)> walk = [&out, &walk](QTreeWidgetItem *item) {
        out.push_back(item);
        for (int index = 0; index < item->childCount(); ++index)
            walk(item->child(index));
    };
    for (int index = 0; index < tree_->topLevelItemCount(); ++index)
        walk(tree_->topLevelItem(index));
    return out;
}

int StructureView::visible_rows() const {
    int shown = 0;
    for (const QTreeWidgetItem *item : all_items()) {
        bool hidden = false;
        for (const QTreeWidgetItem *parent = item->parent(); parent != nullptr; parent = parent->parent())
            hidden = hidden || !parent->isExpanded();
        if (!hidden)
            ++shown;
    }
    return shown;
}

std::vector<std::string> StructureView::folded_rows() const {
    std::vector<std::string> out;
    for (const QTreeWidgetItem *item : all_items()) {
        if (item->childCount() > 0 && !item->isExpanded())
            out.push_back(item->data(0, Qt::UserRole).toString().toStdString());
    }
    return out;
}

void StructureView::toggle_the_indicator(const QModelIndex &index) {
    if (tree_ == nullptr || !index.isValid())
        return;
    ++indicator_presses_;
    const bool was = tree_->isExpanded(index);
    tree_->setExpanded(index, !was);
    if (tree_->isExpanded(index) != was)
        ++indicator_toggles_;
}

bool StructureView::press_the_indicator(const std::string &identity) {
    QTreeWidgetItem *row = find_the_item(identity);
    if (tree_ == nullptr || row == nullptr || row->childCount() == 0)
        return false;
    const QModelIndex index = tree_->indexFromItem(row);
    if (!the_indicator_cell(*tree_, index).isValid())
        return false;
    toggle_the_indicator(index);
    return true;
}

void StructureView::set_row_clicked(std::function<void(const std::string &, values::SelectMode)> callback) {
    row_clicked_ = std::move(callback);
}

void StructureView::set_the_row_menu(
    std::function<std::vector<RowMenuItem>(const std::string &)> items,
    std::function<std::string(const std::string &name, const std::string &identity)> run) {
    items_of_ = std::move(items);
    run_item_ = std::move(run);
    if (tree_ != nullptr) {
        tree_->setContextMenuPolicy(Qt::CustomContextMenu);
        QObject::connect(tree_, &QTreeWidget::customContextMenuRequested, tree_,
                         [this](const QPoint &at) { show_the_menu_at(at); });
    }
}

bool StructureView::is_marked(const std::string &identity) const {
    return std::find(marked_.begin(), marked_.end(), identity) != marked_.end();
}

std::string StructureView::the_current_row() const {
    const QTreeWidgetItem *item = tree_ != nullptr ? tree_->currentItem() : nullptr;
    return item == nullptr ? std::string() : item->data(0, Qt::UserRole).toString().toStdString();
}

SelectionPaint StructureView::paint_of(const std::string &identity) const {
    if (identity.empty() || !is_marked(identity))
        return SelectionPaint::None;
    return identity == the_main_ ? SelectionPaint::Main : SelectionPaint::Member;
}

StructureView::Columns StructureView::columns() const {
    Columns out;
    if (tree_ == nullptr || tree_->header() == nullptr)
        return columns_;
    out.object = tree_->header()->sectionSize(0);
    out.kind = tree_->header()->sectionSize(1);
    out.keys = tree_->header()->sectionSize(2);
    return out;
}

int StructureView::set_columns(int object, int kind, int keys) {
    if (tree_ == nullptr || tree_->header() == nullptr)
        return 0;
    const Columns before = columns();
    const int wanted[3] = {object, kind, keys};
    for (int column = 0; column < 3; ++column) {
        if (wanted[column] < 0)
            continue;
        tree_->header()->resizeSection(column, std::clamp(wanted[column], kMinColumnWidth, kMaxColumnWidth));
    }
    const Columns after = columns();
    const int changed = (after.object != before.object ? 1 : 0) + (after.kind != before.kind ? 1 : 0) +
                        (after.keys != before.keys ? 1 : 0);
    if (changed != 0) {
        //   三栏的宽是那条横向滚动条的唯一来源。控件把重算那一格只开成一个受保护的槽，这一处按名字叫它一次：
        //   不叫它，读数与滚条会落后一拍（改完宽度读到的是上一次的上下限）。
        QMetaObject::invokeMethod(tree_, "updateGeometries");
    }
    columns_ = after;
    return changed;
}

int StructureView::rows() const { return rows_; }

int StructureView::top_level_rows() const { return tree_ == nullptr ? 0 : tree_->topLevelItemCount(); }

std::vector<std::string> StructureView::identities() const {
    std::vector<std::string> out;
    if (tree_ == nullptr)
        return out;
    for (const QTreeWidgetItem *item : all_items()) {
        const std::string identity = item->data(0, Qt::UserRole).toString().toStdString();
        if (!identity.empty())
            out.push_back(identity);
    }
    return out;
}

void StructureView::build_the_tree(const values::RowModel &rows) {
    tree_->clear();
    rows_ = 0;
    //   The row model is a flat list whose order already puts every row under its parent, so the walk keeps one open
    //   item per level and needs no second index of the rows.
    std::vector<QTreeWidgetItem *> stack;
    for (const values::Row &row : rows.rows) {
        const QString identity = QString::fromStdString(row.identity.text());
        QStringList cells{QString::fromStdString(row.name), a_kind_cell(row),
                          QString::number(static_cast<qlonglong>(row.key_frames.size()))};
        QTreeWidgetItem *item = nullptr;
        if (row.level <= 0 || stack.empty()) {
            item = new QTreeWidgetItem(tree_, cells);
            stack.assign(1, item);
        } else {
            const std::size_t depth = std::min<std::size_t>(static_cast<std::size_t>(row.level), stack.size());
            QTreeWidgetItem *parent = stack[depth - 1];
            item = new QTreeWidgetItem(parent, cells);
            stack.resize(depth);
            stack.push_back(item);
        }
        item->setData(0, Qt::UserRole, identity);
        item->setToolTip(0, QString::fromStdString(row.name));
        ++rows_;
    }
}

void StructureView::write_the_row_texts(const values::RowModel &rows) const {
    const std::vector<QTreeWidgetItem *> items = all_items();
    for (std::size_t index = 0; index < items.size() && index < rows.rows.size(); ++index) {
        const values::Row &row = rows.rows[index];
        items[index]->setText(0, QString::fromStdString(row.name));
        items[index]->setToolTip(0, QString::fromStdString(row.name));
        items[index]->setText(1, a_kind_cell(row));
        items[index]->setText(2, QString::number(static_cast<qlonglong>(row.key_frames.size())));
    }
}

void StructureView::show_rows(const values::RowModel &rows, const std::vector<std::string> &marked,
                              const std::string &the_main) {
    if (tree_ == nullptr)
        return;
    marked_ = marked;
    the_main_ = the_main;
    //   折叠是窗口私有的状态：重建之前记下折起来的那几组，重建之后照身份放回去。
    const std::vector<std::string> folded = folded_rows();
    //   身份与次序都没变的那一趟不是一次重建：只把这一份答案的那几个字写回行上（换语言、换帧号都走这里）。
    const std::vector<QTreeWidgetItem *> items = all_items();
    bool the_same_rows = items.size() == rows.rows.size();
    for (std::size_t index = 0; the_same_rows && index < items.size(); ++index)
        the_same_rows =
            items[index]->data(0, Qt::UserRole).toString().toStdString() == rows.rows[index].identity.text();
    if (the_same_rows) {
        write_the_row_texts(rows);
    } else {
        build_the_tree(rows);
        ++rebuilds_;
    }
    for (QTreeWidgetItem *item : all_items())
        item->setExpanded(true);
    //   当前行每一趟都落回这一份答案说的那一行：控件自己的当前行会被右键与方向键挪走，而会话那一格没有动过，
    //   不落回来这条视图就与答案说的不是同一行了。落当前行会把它上面那几组展开，所以折叠在它之后才放回去。
    set_the_current_row(the_main_);
    for (const std::string &identity : folded) {
        if (QTreeWidgetItem *item = find_the_item(identity))
            item->setExpanded(false);
    }
    tree_->viewport()->update();
}

void StructureView::retranslate() {
    if (tree_ == nullptr)
        return;
    tree_->setHeaderLabels({a_column_label("structure.column.object"), a_column_label("structure.column.kind"),
                            a_column_label("structure.column.keys")});
}

QTreeWidgetItem *StructureView::find_the_item(const std::string &identity) const {
    if (tree_ == nullptr)
        return nullptr;
    for (QTreeWidgetItem *item : all_items()) {
        if (item->data(0, Qt::UserRole).toString().toStdString() == identity)
            return item;
    }
    return nullptr;
}

void StructureView::build_the_menu() {
    if (menu_ != nullptr || tree_ == nullptr)
        return;
    menu_ = new QMenu(tree_);
    menu_->setObjectName(QString::fromUtf8("mmdm_structure_row_menu"));
}

std::vector<QAction *> StructureView::put_the_items(const std::vector<RowMenuItem> &items) {
    std::vector<QAction *> actions;
    if (menu_ == nullptr)
        return actions;
    menu_->clear();
    for (const RowMenuItem &one : items) {
        QAction *action = menu_->addAction(QString::fromStdString(one.label));
        action->setObjectName(QString::fromStdString(one.name));
        action->setEnabled(one.enabled);
        action->setCheckable(one.checkable);
        action->setChecked(one.checked);
        actions.push_back(action);
    }
    return actions;
}

void StructureView::show_the_menu_at(const QPoint &at) {
    if (tree_ == nullptr || !items_of_)
        return;
    QTreeWidgetItem *row = tree_->itemAt(at);
    if (row == nullptr)
        return;
    const std::string identity = row->data(0, Qt::UserRole).toString().toStdString();
    if (identity.empty())
        return;
    current_ = identity;
    tree_->setCurrentItem(row);
    const std::vector<RowMenuItem> items = items_of_(identity);
    if (items.empty())
        return;
    build_the_menu();
    const std::vector<QAction *> actions = put_the_items(items);
    for (std::size_t index = 0; index < actions.size(); ++index) {
        //   One item acts on the row the menu was opened for, never on whatever the view holds by the time it is
        //   pressed: the identity travels with the item.
        const std::string name = items[index].name;
        QObject::connect(actions[index], &QAction::triggered, tree_, [this, name, identity] {
            if (run_item_)
                run_item_(name, identity);
        });
    }
    menu_->popup(tree_->viewport()->mapToGlobal(at));
}

RowMenu StructureView::open_the_menu(const std::string &identity, int item) {
    RowMenu out;
    out.identity = identity;
    if (tree_ == nullptr || !items_of_)
        return out;
    QTreeWidgetItem *row = find_the_item(identity);
    if (row == nullptr)
        return out;
    out.found = true;
    current_ = identity;
    tree_->setCurrentItem(row);
    out.items = items_of_(identity);
    build_the_menu();
    (void)put_the_items(out.items);
    out.opened = !out.items.empty();
    if (item < 0 || !out.opened)
        return out;
    if (item >= static_cast<int>(out.items.size()) || !out.items[static_cast<std::size_t>(item)].enabled)
        return out;
    out.chosen = item;
    if (run_item_)
        out.landed = run_item_(out.items[static_cast<std::size_t>(item)].name, identity);
    return out;
}

}
}
