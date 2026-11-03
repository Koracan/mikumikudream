#include "gui/structure_view.h"

#include "gui/i18n.h"
#include "io/json_writer.h"
#include "session/app_session.h"
#include "session/phase_ledger.h"
#include "session/row_model.h"
#include "session/timeline.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QElapsedTimer>
#include <QtCore/QHash>
#include <QtCore/QItemSelectionModel>
#include <QtCore/QString>
#include <QtGui/QAction>
#include <QtGui/QContextMenuEvent>
#include <QtGui/QFont>
#include <QtGui/QFontMetrics>
#include <QtGui/QGuiApplication>
#include <QtGui/QKeyEvent>
#include <QtGui/QMouseEvent>
#include <QtGui/QPainter>
#include <QtGui/QPalette>
#include <QtGui/QStyleHints>
#include <QtWidgets/QAbstractItemView>
#include <QtWidgets/QHeaderView>
#include <QtWidgets/QMenu>
#include <QtWidgets/QScrollBar>
#include <QtWidgets/QStyle>
#include <QtWidgets/QStyleOptionViewItem>
#include <QtWidgets/QTreeWidgetItem>

#include <algorithm>
#include <functional>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

constexpr int kIdentityRole = Qt::UserRole;
constexpr int kKindRole = Qt::UserRole + 1;

std::string identity_of_index(const QModelIndex &index) {
    return index.isValid() ? index.data(kIdentityRole).toString().toStdString() : std::string();
}

const char *the_paint_name(RowPaint paint) {
    switch (paint) {
    case RowPaint::Main:
        return "main";
    case RowPaint::Member:
        return "member";
    case RowPaint::None:
        break;
    }
    return "none";
}

std::string identity_of(const QTreeWidgetItem *item) {
    return item == nullptr ? std::string() : item->data(0, kIdentityRole).toString().toStdString();
}

//   这一行量它自己的字时用哪一格：与画家交给基类的那一格同源，当家的那一行才是加粗的。
QFont the_font_of(const StructureTree *tree, const QTreeWidgetItem *item) {
    QFont font = item == nullptr ? QFont() : item->font(0).resolve(tree->font());
    font.setBold(selection_style(tree->paint_of(identity_of(item))).bold);
    return font;
}

QString kind_label(const session::Row &row) {
    switch (row.identity.kind) {
    case session::RowKind::Model:
        return i18n::tr("structure.kind.model");
    case session::RowKind::Group:
        if (row.special)
            return i18n::tr("structure.kind.special_frame");
        if (row.identity.tag == "ungrouped")
            return i18n::tr("structure.kind.ungrouped");
        if (row.identity.tag.rfind("morph.", 0) == 0)
            return i18n::tr("structure.kind.morph_category");
        return i18n::tr("structure.kind.display_frame");
    case session::RowKind::Bone:
        return i18n::tr("structure.kind.bone");
    case session::RowKind::Morph:
        return i18n::tr("structure.kind.morph");
    case session::RowKind::Camera:
        return i18n::tr("structure.kind.camera");
    case session::RowKind::Ik:
        return i18n::tr("structure.kind.ik");
    }
    return QString();
}

}

StructureTree::StructureTree(QWidget *parent) : QTreeWidget(parent) {}

RowPaint StructureTree::paint_of(const std::string &identity) const {
    if (identity.empty() || std::find(the_members_.begin(), the_members_.end(), identity) == the_members_.end())
        return RowPaint::None;
    return identity == the_main_ ? RowPaint::Main : RowPaint::Member;
}

void StructureTree::set_the_selection(std::vector<std::string> members, std::string main) {
    if (the_members_ == members && the_main_ == main)
        return;
    the_members_ = std::move(members);
    the_main_ = std::move(main);
    viewport()->update();
}

void StructureTree::keyPressEvent(QKeyEvent *event) {
    if (event != nullptr && event->key() == Qt::Key_Delete) {
        //   结构视图只选不删：删除键被接住，什么也不删。
        ++delete_keys_ignored_;
        event->accept();
        return;
    }
    QTreeWidget::keyPressEvent(event);
}

QRect StructureTree::indicator_cell(const QModelIndex &index) const {
    if (model() == nullptr || !index.isValid() || model()->rowCount(index) == 0)
        return QRect();
    const QRect content = visualRect(index);
    if (!content.isValid())
        return QRect();
    return QRect(content.x() - indentation(), content.y(), indentation(), content.height());
}

QRect StructureTree::text_rect(const QModelIndex &index, const QFont &font) const {
    if (model() == nullptr || !index.isValid())
        return QRect();
    const QRect content = visualRect(index);
    if (!content.isValid())
        return QRect();
    QStyleOptionViewItem option;
    initViewItemOption(&option);
    option.rect = content;
    QRect area = style()->subElementRect(QStyle::SE_ItemViewItemText, &option, this);
    if (!area.isValid())
        area = content;
    //   画字的那条路把这个框再往里让 "这一格 + 1" 个像素：量文字左沿要用同一个数，否则量出来的是格子不是字。
    const int margin = style()->pixelMetric(QStyle::PM_FocusFrameHMargin, &option, this) + 1;
    area.adjust(margin, 0, -margin, 0);
    const int width = qMin(area.width(), QFontMetrics(font).horizontalAdvance(model()->data(index).toString()));
    return QRect(area.x(), content.y(), width, content.height());
}

bool StructureTree::press_the_indicator(const QPoint &position) {
    const QModelIndex index = indexAt(position);
    const QRect cell = indicator_cell(index);
    if (!cell.isValid() || !cell.contains(position))
        return false;
    ++indicator_presses_;
    const bool was = isExpanded(index);
    setExpanded(index, !was);
    if (isExpanded(index) != was)
        ++indicator_toggles_;
    return true;
}

void StructureTree::click_the_indicator(const QModelIndex &index) {
    const QRect cell = indicator_cell(index);
    if (!cell.isValid())
        return;
    const QPoint at = cell.center();
    const QStyleHints *hints = QGuiApplication::styleHints();
    const bool again = since_the_last_press_.isValid() && hints != nullptr &&
                       since_the_last_press_.elapsed() <= hints->mouseDoubleClickInterval() &&
                       (the_last_press_at_ - at).manhattanLength() <= hints->mouseDoubleClickDistance();
    since_the_last_press_.start();
    the_last_press_at_ = at;
    //   平台只把双击里的第二次按翻成双击，再往后的一次又是按下：这里照同一个节奏交。
    if (again)
        since_the_last_press_.invalidate();
    QMouseEvent event(again ? QEvent::MouseButtonDblClick : QEvent::MouseButtonPress, at, viewport()->mapToGlobal(at),
                      Qt::LeftButton, Qt::LeftButton, Qt::NoModifier);
    QCoreApplication::sendEvent(viewport(), &event);
}

void StructureTree::set_the_menu(std::function<std::vector<RowMenuItem>(const std::string &)> items,
                                 std::function<void(const std::string &, const std::string &)> chosen) {
    menu_items_ = std::move(items);
    menu_chosen_ = std::move(chosen);
}

void StructureTree::close_the_menu() {
    if (!menu_)
        return;
    menu_->close();
    menu_.reset();
}

std::vector<RowMenuItem> StructureTree::show_the_menu(const std::string &identity, const QPoint &at) {
    close_the_menu();
    menu_row_ = identity;
    if (!menu_items_)
        return {};
    const std::vector<RowMenuItem> asked = menu_items_(identity);
    if (asked.empty())
        return {};
    menu_ = std::make_unique<QMenu>(this);
    for (const RowMenuItem &item : asked) {
        QAction *action = menu_->addAction(QString::fromStdString(item.label));
        action->setObjectName(QString::fromStdString(item.name));
        action->setCheckable(item.checkable);
        action->setChecked(item.checked);
        action->setEnabled(item.enabled);
        const std::string name = item.name;
        QObject::connect(action, &QAction::triggered, this, [this, name]() {
            if (menu_chosen_)
                menu_chosen_(name, menu_row_);
        });
    }
    std::vector<RowMenuItem> held;
    for (const QAction *action : menu_->actions())
        held.push_back(RowMenuItem{action->objectName().toStdString(), action->text().toStdString(),
                                   action->isEnabled(), action->isCheckable(), action->isChecked()});
    menu_->popup(viewport()->mapToGlobal(at));
    return held;
}

void StructureTree::open_the_menu_at(const QPoint &at) {
    menu_now_.clear();
    const QModelIndex index = indexAt(at);
    if (index.isValid())
        menu_now_ = show_the_menu(identity_of_index(index), at);
}

bool StructureTree::choose_the_menu_item(int index) {
    if (!menu_ || index < 0 || index >= menu_->actions().size())
        return false;
    QAction *action = menu_->actions().at(index);
    if (!action->isEnabled())
        return false;
    action->trigger();
    return true;
}

void StructureTree::contextMenuEvent(QContextMenuEvent *event) {
    //   右键先由控件自己的默认落到那一行上；这一处只搭那一行的菜单。位置从屏幕坐标换回来，
    //   这个事件是走视口还是走树都不影响落到哪一行。
    if (event == nullptr)
        return;
    open_the_menu_at(viewport()->mapFromGlobal(event->globalPos()));
    event->accept();
}

void StructureTree::mousePressEvent(QMouseEvent *event) {
    //   符号那一格只切换展开：这一下不再往下走控件的选中那条路，当前行与选中都不动。
    if (event != nullptr && event->button() == Qt::LeftButton && press_the_indicator(event->position().toPoint())) {
        event->accept();
        return;
    }
    QTreeWidget::mousePressEvent(event);
}

void StructureTree::mouseDoubleClickEvent(QMouseEvent *event) {
    //   平台把同一个格子上的第二次快按翻成双击、不再发一次按下：符号这一格若只认按下，连点的偶数次就被吞掉。
    if (event != nullptr && event->button() == Qt::LeftButton && press_the_indicator(event->position().toPoint())) {
        event->accept();
        return;
    }
    QTreeWidget::mouseDoubleClickEvent(event);
}

QItemSelectionModel::SelectionFlags StructureTree::selectionCommand(const QModelIndex &index,
                                                                    const QEvent *event) const {
    (void)index;
    (void)event;
    //   控件自己不留选中态：整组选中只有会话那一份，选中表里一格都没有，样式也就没有第二笔可画。
    return QItemSelectionModel::NoUpdate;
}

void StructureTree::drawRow(QPainter *painter, const QStyleOptionViewItem &option, const QModelIndex &index) const {
    if (painter == nullptr) {
        QTreeView::drawRow(painter, option, index);
        return;
    }
    //   一行只由这一处上色：底色是这样，白的字与加粗的字重也是这样交给基类的那一格。
    QStyleOptionViewItem row = option;
    row.state &= ~QStyle::State_Selected;
    const RowPaint paint = paint_of(identity_of_index(index));
    if (paint != RowPaint::None) {
        const SelectionStyle style = selection_style(paint);
        painter->fillRect(row.rect, style.fill);
        row.palette.setColor(QPalette::Text, style.text);
        row.font.setBold(style.bold);
    }
    QTreeView::drawRow(painter, row, index);
}

StructureView::StructureView(StructureTree *tree) : QObject(nullptr), tree_(tree) {
    if (tree_ == nullptr)
        return;
    //   一行可以被标成选中：整组选中只住在会话那一份里，画它的是 drawRow 那一处，控件自己的选中表留空。
    tree_->setSelectionMode(QAbstractItemView::ExtendedSelection);
    tree_->setIndentation(kIndentation);
    if (QHeaderView *header = tree_->header()) {
        //   三栏只由人拖与那条窗口算子改：默认值只有这一份，刷新行模型不重算宽度。
        header->setSectionResizeMode(QHeaderView::Interactive);
        header->setStretchLastSection(false);
        header->setMinimumSectionSize(kMinColumnWidth);
    }
    set_columns(kDefaultObjectWidth, kDefaultKindWidth, kDefaultKeysWidth);
    QObject::connect(tree_, &QTreeWidget::currentItemChanged, this,
                     [this](QTreeWidgetItem *current, QTreeWidgetItem *previous) {
                         if (updating_ || current == nullptr)
                             return;
                         notify_a_click(current, previous);
                     });
}

StructureView::Columns StructureView::columns() const {
    Columns out;
    if (tree_ == nullptr || tree_->header() == nullptr)
        return out;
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
    for (int column = 0; column < 3; ++column)
        tree_->header()->resizeSection(column, qBound(kMinColumnWidth, wanted[column], kMaxColumnWidth));
    const Columns after = columns();
    const int changed = (after.object != before.object ? 1 : 0) + (after.kind != before.kind ? 1 : 0) +
                        (after.keys != before.keys ? 1 : 0);
    if (changed != 0)
        tree_->sync_the_scroll_ranges();
    return changed;
}

std::vector<QTreeWidgetItem *> StructureView::all_items() const {
    std::vector<QTreeWidgetItem *> out;
    if (tree_ == nullptr)
        return out;
    std::function<void(QTreeWidgetItem *)> walk = [&](QTreeWidgetItem *item) {
        out.push_back(item);
        for (int index = 0; index < item->childCount(); ++index)
            walk(item->child(index));
    };
    for (int index = 0; index < tree_->topLevelItemCount(); ++index)
        walk(tree_->topLevelItem(index));
    return out;
}

QTreeWidgetItem *StructureView::item_of(const std::string &identity) const {
    for (QTreeWidgetItem *item : all_items()) {
        if (identity_of(item) == identity)
            return item;
    }
    return nullptr;
}

void StructureView::refresh(session::AppSession &session) {
    if (tree_ == nullptr)
        return;
    //  这一份与时间视图那一份是同一个键下的同一格：两块视图谁先问谁问，拼的还是那一份。
    const session::RowModel &model = session.the_row_model();
    std::vector<QTreeWidgetItem *> items = all_items();
    bool same = items.size() == model.rows.size();
    for (std::size_t index = 0; same && index < items.size(); ++index)
        same = identity_of(items[index]) == model.rows[index].identity.text();
    const bool previous = updating_;
    updating_ = true;
    if (same) {
        //   同一份行模型（身份与顺序都没变）就只是把这一刻的读数写回那几个格子：一次选择不该把树拆了重搭
        //   （那会把信号里还在用的那一项删掉）。
        for (std::size_t index = 0; index < items.size(); ++index) {
            const session::Row &row = model.rows[index];
            const QString name = QString::fromStdString(row.name);
            items[index]->setText(0, name);
            items[index]->setToolTip(0, name);
            items[index]->setText(1, kind_label(row));
            items[index]->setText(2, QString::number(static_cast<qulonglong>(row.key_frames.size())));
        }
        sync_selection(session);
        updating_ = previous;
        return;
    }
    std::vector<std::string> folded;
    for (QTreeWidgetItem *item : items) {
        if (item->childCount() > 0 && !item->isExpanded())
            folded.push_back(identity_of(item));
    }
    tree_->clear();
    QHash<QString, QTreeWidgetItem *> by_identity;
    for (const session::Row &row : model.rows) {
        const QString identity = QString::fromStdString(row.identity.text());
        QTreeWidgetItem *parent_item =
            row.parent.empty() ? nullptr : by_identity.value(QString::fromStdString(row.parent), nullptr);
        QTreeWidgetItem *item = parent_item != nullptr ? new QTreeWidgetItem(parent_item) : new QTreeWidgetItem(tree_);
        const QString name = QString::fromStdString(row.name);
        item->setText(0, name);
        item->setToolTip(0, name);
        item->setText(1, kind_label(row));
        item->setText(2, QString::number(static_cast<qulonglong>(row.key_frames.size())));
        item->setData(0, kIdentityRole, identity);
        item->setData(0, kKindRole, QString::fromUtf8(row_kind_name(row.identity.kind)));
        by_identity.insert(identity, item);
    }
    for (QTreeWidgetItem *item : all_items())
        item->setExpanded(true);
    for (const std::string &identity : folded) {
        if (QTreeWidgetItem *item = item_of(identity))
            item->setExpanded(false);
    }
    sync_selection(session);
    updating_ = previous;
}

void StructureView::sync_selection(session::AppSession &session) {
    if (tree_ == nullptr)
        return;
    const session::AppState state = session.state();
    //   整组选中读的是会话那一格身份数组；主选中是它最后那一根，也就是控件的当前行。
    //   身份带模型：树里摆的是当前模型那一支行，选中项的名字也按它拼。
    const int the_model = static_cast<int>(state.current_model.index);
    std::vector<std::string> selected;
    if (state.has_model) {
        for (const int bone : state.selected_bone_indices)
            selected.push_back(row_identity_text(session::RowKind::Bone, bone, std::string(), the_model));
        for (const int morph : state.selected_morph_indices)
            selected.push_back(row_identity_text(session::RowKind::Morph, morph, std::string(), the_model));
    }
    std::string wanted;
    if (state.has_model) {
        if (state.selected_bone >= 0)
            wanted = row_identity_text(session::RowKind::Bone, state.selected_bone, std::string(), the_model);
        else if (!state.selected_morph_indices.empty())
            wanted = row_identity_text(session::RowKind::Morph, state.selected_morph_indices.back(), std::string(),
                                       the_model);
        else
            wanted = row_identity_text(session::RowKind::Model, 0, std::string(), the_model);
    }
    QTreeWidgetItem *main_item = wanted.empty() ? nullptr : item_of(wanted);
    const bool previous = updating_;
    updating_ = true;
    //   整组与当家的那一行只记在控件那一份里：底色、字重与读数都问它那一句判定，条目自己不再带字重与底色。
    tree_->set_the_selection(selected, wanted);
    //   当前行要先落：控件落当前行时会清掉别的选中，整组得在它之后才落得上去。
    //   折叠是窗口私有的状态：刷新不替人展开一个组（选中项落在折起来的组里时它就那么待着）。
    tree_->setCurrentItem(main_item);
    //   控件自己的选中表一直是空的（见 selectionCommand）：画选中的只有 drawRow 那一处。
    tree_->clearSelection();
    updating_ = previous;
}

StructureView::Activation StructureView::activate(const std::string &identity, session::SelectMode mode) {
    QTreeWidgetItem *item = item_of(identity);
    if (item == nullptr)
        return Activation::Unknown;
    const std::string kind = item->data(0, kKindRole).toString().toStdString();
    if (kind == row_kind_name(session::RowKind::Group)) {
        //   点一个组行就是按它展开符号那一格：这一下走控件自己的命中那条路，与真的点一下是同一条。
        const QModelIndex index = tree_->indexFromItem(item);
        if (!tree_->indicator_cell(index).isValid())
            return Activation::Unknown;
        tree_->click_the_indicator(index);
        return Activation::Folded;
    }
    const bool previous = updating_;
    updating_ = true;
    for (QTreeWidgetItem *parent = item->parent(); parent != nullptr; parent = parent->parent())
        parent->setExpanded(true);
    tree_->setCurrentItem(item);
    tree_->scrollToItem(item);
    updating_ = previous;
    notify(identity, mode);
    return Activation::Selected;
}

void StructureView::set_the_row_menu(std::function<std::vector<RowMenuItem>(const std::string &)> items,
                                     std::function<void(const std::string &, const std::string &)> chosen) {
    if (tree_ == nullptr)
        return;
    tree_->set_the_menu(std::move(items), std::move(chosen));
}

RowMenu StructureView::open_the_menu(const std::string &identity, int item) {
    RowMenu out;
    out.identity = identity;
    if (tree_ == nullptr)
        return out;
    QTreeWidgetItem *row = item_of(identity);
    if (row == nullptr)
        return out;
    out.found = true;
    for (QTreeWidgetItem *parent = row->parent(); parent != nullptr; parent = parent->parent())
        parent->setExpanded(true);
    tree_->scrollToItem(row);
    const QModelIndex index = tree_->indexFromItem(row);
    const QRect cell = tree_->visualRect(index);
    if (cell.isValid()) {
        const QPoint at = cell.center();
        //   右键那一下先交给控件自己：落哪一行、改不改选中是控件的默认，这一处不替它决定。
        QMouseEvent press(QEvent::MouseButtonPress, at, tree_->viewport()->mapToGlobal(at), Qt::RightButton,
                          Qt::RightButton, Qt::NoModifier);
        QCoreApplication::sendEvent(tree_->viewport(), &press);
        //   菜单事件也交给控件自己走同一条路（真的右键走的就是它），这一处只读它搭出来的那一份。
        QContextMenuEvent menu_event(QContextMenuEvent::Mouse, at, tree_->viewport()->mapToGlobal(at));
        QCoreApplication::sendEvent(tree_->viewport(), &menu_event);
    }
    out.items = tree_->the_menu_now();
    out.opened = !out.items.empty();
    if (out.opened && item >= 0 && tree_->choose_the_menu_item(item))
        out.chosen = item;
    tree_->close_the_menu();
    return out;
}

void StructureView::notify_a_click(QTreeWidgetItem *current, QTreeWidgetItem *previous) {
    const std::string kind = current->data(0, kKindRole).toString().toStdString();
    //   组行不是可加的骨：点它不改选中。
    if (kind == row_kind_name(session::RowKind::Group))
        return;
    //   模型行选的是模型本身：它不是一个可以加进去的骨。
    if (kind == row_kind_name(session::RowKind::Model)) {
        notify(identity_of(current), session::SelectMode::Replace);
        return;
    }
    const Qt::KeyboardModifiers modifiers = QGuiApplication::keyboardModifiers();
    if ((modifiers & Qt::ShiftModifier) != 0) {
        notify_a_range(current, previous);
        return;
    }
    notify(identity_of(current),
           (modifiers & Qt::ControlModifier) != 0 ? session::SelectMode::Add : session::SelectMode::Replace);
}

void StructureView::notify_a_range(QTreeWidgetItem *current, QTreeWidgetItem *previous) {
    session::RowIdentity current_row;
    session::RowIdentity anchor_row;
    if (session::parse_row_identity(identity_of(current), &current_row) &&
        session::parse_row_identity(identity_of(previous), &anchor_row) && current_row.model != anchor_row.model) {
        //   跨模型的连选整条被拒绝：只把点中的那一行交出去，会话点名理由，中间那几根一根都不加。
        notify(identity_of(current), session::SelectMode::Add);
        return;
    }
    const std::vector<QTreeWidgetItem *> items = all_items();
    int anchor = -1;
    int target = -1;
    for (std::size_t index = 0; index < items.size(); ++index) {
        if (items[index] == previous)
            anchor = static_cast<int>(index);
        if (items[index] == current)
            target = static_cast<int>(index);
    }
    const std::string kind = current->data(0, kKindRole).toString().toStdString();
    const bool a_bone = kind == row_kind_name(session::RowKind::Bone) || kind == row_kind_name(session::RowKind::Ik);
    if (anchor < 0 || target < 0 || !a_bone) {
        notify(identity_of(current), session::SelectMode::Add);
        return;
    }
    const int from = anchor < target ? anchor : target;
    const int to = anchor < target ? target : anchor;
    for (int index = from; index <= to; ++index) {
        if (items[static_cast<std::size_t>(index)] == current)
            continue;
        const std::string row_kind =
            items[static_cast<std::size_t>(index)]->data(0, kKindRole).toString().toStdString();
        if (row_kind != row_kind_name(session::RowKind::Bone) && row_kind != row_kind_name(session::RowKind::Ik))
            continue;
        notify(identity_of(items[static_cast<std::size_t>(index)]), session::SelectMode::Add);
    }
    //   最后点的那一根决定主选中，所以它永远最后交出去。
    notify(identity_of(current), session::SelectMode::Add);
}

bool StructureView::send_key(int key) {
    if (tree_ == nullptr)
        return false;
    const long long before = tree_->delete_keys_ignored();
    QKeyEvent event(QEvent::KeyPress, key, Qt::NoModifier);
    QCoreApplication::sendEvent(tree_, &event);
    return tree_->delete_keys_ignored() != before;
}

void StructureView::notify(const std::string &identity, session::SelectMode mode) {
    if (callback_)
        callback_(identity, mode);
}

StructureView::LiveReading StructureView::live_reading(session::AppSession &session) {
    LiveReading out;
    if (tree_ == nullptr)
        return out;
    const std::vector<QTreeWidgetItem *> items = all_items();
    out.rows = items.size();
    const auto hidden = [](const QTreeWidgetItem *item) {
        for (const QTreeWidgetItem *parent = item->parent(); parent != nullptr; parent = parent->parent()) {
            if (!parent->isExpanded())
                return true;
        }
        return false;
    };
    for (QTreeWidgetItem *item : items) {
        out.identities.push_back(identity_of(item));
        if (!hidden(item))
            ++out.visible_rows;
        if (item->childCount() > 0 && !item->isExpanded())
            out.folded.push_back(identity_of(item));
        //   这一行退了多少像素：折起来的组里那些行控件没有摆出来，量不到就报 -1。
        const QRect placed = tree_->visualRect(tree_->indexFromItem(item));
        out.row_indents.push_back(RowIndent{identity_of(item), placed.isValid() ? placed.x() : -1});
        //   这一行被画成什么、字重是不是加粗：两格都问控件那一句判定（画家问的也是它）。
        const std::string identity = identity_of(item);
        const RowPaint paint = tree_->paint_of(identity);
        const bool bold = selection_style(paint).bold;
        out.row_paints.push_back(PaintedRow{identity, paint, bold});
        if (paint != RowPaint::None) {
            ++out.selected_rows;
            out.selected_row_identities.push_back(identity);
        }
        if (bold) {
            ++out.main_mark_rows;
            if (out.main_mark_identity.empty())
                out.main_mark_identity = identity;
        }
    }
    out.indentation = tree_->indentation();
    QTreeWidgetItem *current = tree_->currentItem();
    if (current != nullptr) {
        out.has_selection = true;
        out.selected_identity = identity_of(current);
    }
    const session::AppState state = session.state();
    const int the_model = static_cast<int>(state.current_model.index);
    for (const int bone : state.selected_bone_indices)
        out.selected_identities.push_back(row_identity_text(session::RowKind::Bone, bone, std::string(), the_model));
    for (const int morph : state.selected_morph_indices)
        out.selected_identities.push_back(row_identity_text(session::RowKind::Morph, morph, std::string(), the_model));
    if (state.has_model) {
        if (state.selected_bone >= 0)
            out.session_selected_identity =
                row_identity_text(session::RowKind::Bone, state.selected_bone, std::string(), the_model);
        else if (!state.selected_morph_indices.empty())
            out.session_selected_identity = row_identity_text(
                session::RowKind::Morph, state.selected_morph_indices.back(), std::string(), the_model);
        else
            out.session_selected_identity = row_identity_text(session::RowKind::Model, 0, std::string(), the_model);
    }
    out.selection_matches_the_session = out.has_selection && out.selected_identity == out.session_selected_identity;
    const session::RowModel &model = session.the_row_model();
    out.row_model_rows = model.rows.size();
    out.row_model_builds = session::phase_totals().phase[static_cast<int>(session::Phase::RowModel)].calls;
    out.identities_match_the_row_model = model.rows.size() == out.identities.size();
    for (std::size_t index = 0; out.identities_match_the_row_model && index < model.rows.size(); ++index) {
        if (model.rows[index].identity.text() != out.identities[index])
            out.identities_match_the_row_model = false;
    }
    out.delete_keys_ignored = tree_->delete_keys_ignored();
    out.indicator_presses = tree_->indicator_presses();
    out.indicator_toggles = tree_->indicator_toggles();
    //   展开符号那一格、文字的左沿与宽，以及这一行退了多少像素：都量的是控件画出来的那几格，
    //   取当前行（选中落在的那一行）。量文字用这一行真的用的那一格字（当家的那一行加粗）。
    if (QTreeWidgetItem *standing = tree_->currentItem()) {
        const QModelIndex standing_index = tree_->indexFromItem(standing);
        const QRect content = tree_->visualRect(standing_index);
        out.indent_px = content.isValid() ? content.x() : -1;
        out.indicator_rect = tree_->indicator_cell(standing_index);
        out.text_rect = tree_->text_rect(standing_index, the_font_of(tree_, standing));
    }
    out.columns = columns();
    out.columns_total = out.columns.object + out.columns.kind + out.columns.keys;
    out.panel_width = tree_->viewport() != nullptr ? tree_->viewport()->width() : 0;
    out.first_column_x = tree_->columnViewportPosition(0);
    if (const QScrollBar *bar = tree_->horizontalScrollBar()) {
        out.hscroll.minimum = bar->minimum();
        out.hscroll.maximum = bar->maximum();
        out.hscroll.page_step = bar->pageStep();
        out.hscroll.value = bar->value();
    }
    //   名字那一栏画不下的行：把它的完整名字与它此刻带着的悬停提示一起交出来。
    //   量的是这一行自己的字（主选中那一行重一格，换用树自己的字量会把它的宽度算小）。
    for (QTreeWidgetItem *item : items) {
        const QString name = item->text(0);
        const QFontMetrics metrics(the_font_of(tree_, item));
        if (metrics.horizontalAdvance(name) > out.columns.object)
            out.elided_names.push_back(
                ElidedName{identity_of(item), name.toStdString(), item->toolTip(0).toStdString()});
    }
    return out;
}

namespace {

std::string elided_list(const StructureView::LiveReading &reading) {
    std::string out;
    for (const StructureView::ElidedName &name : reading.elided_names) {
        if (!out.empty())
            out += ",";
        out += "{" + json::quote("identity") + ":" + json::quote(name.identity) + "," + json::quote("name") + ":" +
               json::quote(name.name) + "," + json::quote("tooltip") + ":" + json::quote(name.tooltip) + "}";
    }
    return out;
}

std::string indent_list(const StructureView::LiveReading &reading) {
    std::string out = "[";
    for (std::size_t index = 0; index < reading.row_indents.size(); ++index) {
        if (index != 0)
            out += ",";
        out += "{" + json::quote("identity") + ":" + json::quote(reading.row_indents[index].identity) + "," +
               json::quote("indent") + ":" + json::integer(reading.row_indents[index].indent) + "}";
    }
    return out + "]";
}

std::string paint_list(const StructureView::LiveReading &reading) {
    std::string out = "[";
    for (std::size_t index = 0; index < reading.row_paints.size(); ++index) {
        if (index != 0)
            out += ",";
        const StructureView::PaintedRow &painted = reading.row_paints[index];
        out += "{" + json::quote("identity") + ":" + json::quote(painted.identity) + "," + json::quote("paint") + ":" +
               json::quote(the_paint_name(painted.paint)) + "," + json::quote("bold") + ":" +
               (painted.bold ? "true" : "false") + "}";
    }
    return out + "]";
}

std::string rect_json(const QRect &rect) {
    return std::string("{") + json::quote("x") + ":" + json::integer(rect.x()) + "," + json::quote("y") + ":" +
           json::integer(rect.y()) + "," + json::quote("width") + ":" + json::integer(rect.width()) + "," +
           json::quote("height") + ":" + json::integer(rect.height()) + "}";
}

std::string quote_list(const std::vector<std::string> &values) {
    std::string out = "[";
    for (std::size_t index = 0; index < values.size(); ++index) {
        if (index != 0)
            out += ",";
        out += json::quote(values[index]);
    }
    out += "]";
    return out;
}

}

std::string structure_reading_json(const std::string &surface, const StructureView::LiveReading &reading) {
    return std::string("{") + json::quote("surface") + ":" + json::quote(surface) + "," + json::quote("has_window") +
           ":true," + json::quote("rows") + ":" + json::integer(static_cast<long long>(reading.rows)) + "," +
           json::quote("indent_px") + ":" + json::integer(reading.indent_px) + "," + json::quote("indicator_rect") +
           ":" + rect_json(reading.indicator_rect) + "," + json::quote("text_rect") + ":" +
           rect_json(reading.text_rect) + "," + json::quote("indicator_presses") + ":" +
           json::integer(reading.indicator_presses) + "," + json::quote("indicator_toggles") + ":" +
           json::integer(reading.indicator_toggles) + "," + json::quote("visible_rows") + ":" +
           json::integer(static_cast<long long>(reading.visible_rows)) + "," + json::quote("identities") + ":" +
           quote_list(reading.identities) + "," + json::quote("folded") + ":" + quote_list(reading.folded) + "," +
           json::quote("has_selection") + ":" + (reading.has_selection ? "true" : "false") + "," +
           json::quote("selected_identity") + ":" + json::quote(reading.selected_identity) + "," +
           json::quote("selected_identities") + ":" + quote_list(reading.selected_identities) + "," +
           json::quote("selected_rows") + ":" + json::integer(static_cast<long long>(reading.selected_rows)) + "," +
           json::quote("selected_row_identities") + ":" + quote_list(reading.selected_row_identities) + "," +
           json::quote("main_mark_rows") + ":" + json::integer(static_cast<long long>(reading.main_mark_rows)) + "," +
           json::quote("main_mark_identity") + ":" + json::quote(reading.main_mark_identity) + "," +
           json::quote("indentation") + ":" + json::integer(reading.indentation) + "," + json::quote("row_indents") +
           ":" + indent_list(reading) + "," + json::quote("row_paints") + ":" + paint_list(reading) + "," +
           json::quote("session_selected_identity") + ":" + json::quote(reading.session_selected_identity) + "," +
           json::quote("selection_matches_the_session") + ":" +
           (reading.selection_matches_the_session ? "true" : "false") + "," + json::quote("row_model_rows") + ":" +
           json::integer(static_cast<long long>(reading.row_model_rows)) + "," + json::quote("row_model_builds") + ":" +
           json::integer(reading.row_model_builds) + "," + json::quote("identities_match_the_row_model") + ":" +
           (reading.identities_match_the_row_model ? "true" : "false") + "," + json::quote("delete_keys_ignored") +
           ":" + json::integer(reading.delete_keys_ignored) + "," + json::quote("columns") + ":{" +
           json::quote("object") + ":" + json::integer(reading.columns.object) + "," + json::quote("kind") + ":" +
           json::integer(reading.columns.kind) + "," + json::quote("keys") + ":" + json::integer(reading.columns.keys) +
           "}," + json::quote("columns_total") + ":" + json::integer(reading.columns_total) + "," +
           json::quote("panel_width") + ":" + json::integer(reading.panel_width) + "," + json::quote("first_column_x") +
           ":" + json::integer(reading.first_column_x) + "," + json::quote("hscroll") + ":{" + json::quote("minimum") +
           ":" + json::integer(reading.hscroll.minimum) + "," + json::quote("maximum") + ":" +
           json::integer(reading.hscroll.maximum) + "," + json::quote("page_step") + ":" +
           json::integer(reading.hscroll.page_step) + "," + json::quote("value") + ":" +
           json::integer(reading.hscroll.value) + "}," + json::quote("elided_names") + ":[" + elided_list(reading) +
           "]}";
}

}
}
