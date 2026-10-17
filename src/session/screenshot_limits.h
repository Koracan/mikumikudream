#pragma once

//   一张图最宽（也最高）能有多少像素：这一版**分配**得出来的那一对边的上界，只有这一份。
//
//   为什么它住在会话库（一个不链 Qt 的库）而不是界面层：读它的有两个读者，而它们分居两层。
//   * 界面层（gui/screenshot.h 那两个常量）—— 它要把窗口存成 PNG（--screenshot / 会话上那条
//     screenshot 动作），那一路上这条界是"这张图要不要真的分配出来"；
//   * 算子层（session/viewport_dump_operator.cpp 的 --viewport-size）—— 它一张图都不分配，可它报的
//     是**同一族**的像素（装配与相机矩阵读的就是这一对），所以它对同一个尺寸给同一个结论。
//   那个尺寸在两条路上是同一件事：旧入口拒绝的尺寸，新的读数也不收（删掉旧入口不该顺手改掉产品
//   收不收这个尺寸）。住界的那一份从前只在 gui/screenshot.h 里，而那个头链 Qt，这个库 include 不到；
//   搬到这里之后界面层那个头成了薄壳，两层的读者读的仍是同一个符号。
namespace mmdm {
namespace gui {

constexpr int kMaxScreenshotSide = 16384;

}  // namespace gui
}  // namespace mmdm
