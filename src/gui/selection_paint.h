#pragma once

#include <QtGui/QColor>

namespace mmdm {
namespace gui {

//   一行在选中里站哪一档：集合里当家的那一行 / 集合里的其余行 / 不在这份集合里。
//   两扇视图的行标记都是这一格（各自由会话那一格判定），画成什么样只从这一处取。
enum class SelectionPaint { None, Member, Main };

//   一档的那一笔：底色、压在上面的字色、字加不加粗。三样一起给，于是没有谁只取颜色、另写一份字重。
struct SelectionStyle {
    QColor fill;
    QColor text;
    bool bold = false;
};

//   两档底色是用户在自己那台 Blender 里量出来的两个值：成员一档、当家的那一行再亮一档；
//   两档都是深底，字一律白，只有当家的那一行加粗。数值照抄，不为了"看清"再调。
inline SelectionStyle selection_style(SelectionPaint paint) {
    SelectionStyle style;
    if (paint == SelectionPaint::None)
        return style;
    style.fill = paint == SelectionPaint::Main ? QColor(0x33, 0x4D, 0x80) : QColor(0x1D, 0x31, 0x4D);
    style.text = QColor(0xFF, 0xFF, 0xFF);
    style.bold = paint == SelectionPaint::Main;
    return style;
}

}
}
