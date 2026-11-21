# 37: 选择集合自带 identity

**What to build:** 把 Selection / KeySelection 里的容器换成持久化向量，收益有两条，不是一条。

**Why（用户定的）**：

1. **n 次 add 从 O(n²) 变 O(n)**：普通 vector 每次算子调用复制整个容器是 O(n)；持久化向量免去全量复制。代价是常数大得多，小 n 上更慢。
2. **自带 identity，不用再算**：View 现在每次构造都算三个 identity（compute / compute_frame_key / compute_picture_key），其中 compute 会把整个 selection 写进 canonical bytes 再哈希——O(n)。持久化向量带着自己的哈希，父节点哈希它那一格就够，不用再走一遍。

**Evidence（票开时量的，CLI，miku.pmx + lamb-long.vmd）**：

```
选中   10 键：一次 add 19.1 µs
选中  100 键：一次 add 25.8 µs
选中  500 键：一次 add 91.1 µs
set_frame：选中 1 键 16.0 µs / 200 键 18.6 µs
```

第二条那 2.6 µs 的增量就是「构造 View 时把选择写进 canonical bytes 再哈希」。

**Blocked by:** 33

**Status:** done（读数在下面）

## 判据

- [x] 一次 add 在 10/100/500/2000 键上的耗时不再随 n 线性增长：**19.4 / 25.2 / 52.6 / 150.0 µs → 16.1 / 16.9 / 20.4 / 26.1 µs**（10 → 2000 的倍数从 7.7× 落到 1.6×）。
- [x] View 构造不再为 selection 走一遍 canonical bytes：set_frame 在 1 / 200 / 2000 键上 **9.8 / 11.2 / 23.2 → 9.6 / 9.4 / 9.6 µs**；真正构造 View 的那扇门（select_bone）**12.2 / 23.8 / 134.9 → 12.5 / 12.4 / 12.5 µs**。
- [x] identity 的取值换了一份（用户已定：不留兼容垫片），新值记在下面。
- [x] readings/16–33、35、41 全过；像素基线 6dbc050f… / 8cad552d… 不变。

## 落地记录（分支 gui-next/37-the-selection-carries-its-identity，从 main 的 b91ea1ea 起）

### 换掉的是什么

Selection 的三个集合与 KeySelection 的键集合都成了 core/persistent_vector.h 里那一个容器，没有第二个实现：

    Selection
      bones   : PersistentVector<BoneIndex>      （BoneIndex 就是 int，写 int 的那份 Bytes 在容器头里）
      morphs  : PersistentVector<std::string>
      keys    : KeySelection
                  keys   : SelectedKeys = PersistentVector<SelectedKey, SelectedKeyBytes>
                  anchor : SelectedKey

SelectedKey 不是 VectorElementBytes 的特化，而是容器自己的 Bytes 形参：它在 mmdm::session 里，而在嵌套命名空间里特化 mmdm 的模板只是 MSVC 扩展。

容器多出三样，都不是另一个容器：

- index_of(value)：size() 表示没有。它接住的正是原来 holds()、std::find、erase(iterator) 三处的同一个读者。
- operator== 与 !=：比 size 与 root 的 identity。一个序列是它自己的 identity，于是 KeySelection 的 operator== = default 照旧成立，窗口那处 selected_keys != published_.selected_keys 一个字没改。
- VectorElementBytes<int> 与 VectorElementBytes<std::string> 从 core/edit_values.h 搬进 core/persistent_vector.h：一个数与一段文本就是字节约定本身，不需要谁替它们拿主意，而 session/view.h 要 PersistentVector<BoneIndex> 却够不到 edit_values.h。

### compute() 改的是哪一段

View::compute() 本身一行没动。它读的那一份 write_the_selection（session/view.cpp）原来对一个集合写 size() 加每一个元素，现在每个集合只写一次 identity()：

    之前                                    现在
    i64(model_identity)                     i64(model_identity)
    size(bones.size()); 每个 bone 写 i64     identity(bones.identity())
    text(controller)                        text(controller)
    size(morphs.size()); 每个 morph 写 text  identity(morphs.identity())
    flag(on_the_scene_camera)               flag(on_the_scene_camera)
    size(keys.size()); 每个 key 写 row+i64   identity(keys.keys.identity())
    text(anchor.row); i64(anchor.frame)     text(anchor.row); i64(anchor.frame)

所以 compute() 与 compute_picture_key()（它也读这一份）都不再走元素：两个 identity 现在只哈希子容器的 32 字节 identity。compute_frame_key() 从不读 selection，没有变化。

### 一处迭代方式

集合的读者一律 for_each：row_model.cpp（成员行）、key_writes.cpp（key pose 的骨名）、values.cpp（骨名与表情下标）、gizmo_gesture.cpp（拖动的骨）、state_family.cpp、picture.cpp、interface_viewport.cpp、rows_model.cpp（握着哪些键）、interface_time.cpp（time_view 的两份 JSON）。没有一处留 range-for，也没有一处新开按 index 走 at() 的读法（那是 O(n log n)）。

两处要一整条序列的地方用 to_a_sequence()，两处都点明了理由：delete_key 的整份计划要先判完再动笔（那个循环里有七处 return refused，正因如此才需要先拿到序列），keypose 的 morph 名单要交给一条按 std::vector 写的下游。

KeySelection 多一个 main()：present() ? keys.back() : anchor 这一句在 interface_time.cpp 里就叫「主键」，和 Selection 已有的 main_bone() / main_morph() 是同一个说法，于是它有了名字。

the_selection_after_a_key_click 原来走 std::remove 加 push_back 两遍、再加一次 holds() 复查（一次 add 要把集合扫三遍），现在 the_one_last / the_one_gone 用 index_of 找到位置就地搬动：一次扫描。三种模式里「点下的键是主键」由构造保证（Replace 与 Add 已经把它放在最后，Remove 已经把它拿掉），只有 block 那一支还要再搬一次，注释里写了这一句。

### 读数

一次 add（每轮里四个尺寸各量一遍，一次计时只夹一次调用，51 次取该轮中位数，7 轮中位数再取中位数；同一台机器、同一条算子门、同一个会话 miku.pmx + lamb-long.vmd）：

| 选中 | 改前 µs | 改后 µs |
| --- | --- | --- |
| 10 键 | 19.4 | 16.1 |
| 100 键 | 25.2 | 16.9 |
| 500 键 | 52.6 | 20.4 |
| 2000 键 | 150.0 | 26.1 |

剩下的那点增长不是容器复制：是 index_of 那一趟「这个键是不是已经在集合里」（「一次每个」这个不变量非搜不可），加上 2000 键时根在一层之上、push_back 要多重建一个 inner 节点。一次 add 里已经没有被复制走的整个容器，也没有被写第二遍的 canonical bytes。

两扇门（physics 关，同一切法）：

| 选中 | set_frame 交回 View（改前） | 交回（改后） | select_bone 构造 View（改前） | 构造（改后） |
| --- | --- | --- | --- | --- |
| 1 键 | 9.8 | 9.6 | 12.2 | 12.5 |
| 200 键 | 11.2 | 9.4 | 23.8 | 12.4 |
| 2000 键 | 23.2 | 9.6 | 134.9 | 12.5 |

set_frame 那一臂量的是「光标已经站在那一帧」：门把 view 原样交回，读数里只剩 View 自己那一次复制（改前是 n 个 SelectedKey 的 vector 复制）。select_bone 那一臂量的是构造：门写出一个带着整份键集合的 View，别的事都不随键数走。夹在两帧之间的 set_frame 没有用在这一臂：它要多算那一帧的姿势（几百微秒），把那 2–100 µs 整个盖住。

identity 的新值（appearance.view_key，也就是 picture_key；同一个集合每次跑都是同一个值）：

    选中   1 键  c654498dea2d6e60026865e0d1c422f2be501a0ad1a99ad5bd58f443532fac4a
    选中 200 键  c26c0229054ca0e377bcf0acade32613651e8b8841cb4d1c611722b7f9e3a46b
    选中 2000 键 0501d01eaaa1709df53bbd55eae3af1a74f489cfe7ab34406a33bdd45367fa56
    前三键再来一遍 99c3fc54196dc41049b1772bff9c2477ab58fa08f5fb71c3f3c2cfac86a21dbf
    前四键        da2f024b7541a475da0a5120ac02e5fde9372f8390c17ad08a02a51842e5a015

改前那五个值分别是 1e746327…、ea7e19fd…、865dd6de…、744379b8…、a9e2dd07…（同一个会话、同一串调用、同一份读数脚本）。还有一处的值也跟着动了：gizmo_machine.cpp 里 gizmo.drag 那一条原来把骨集合写成 size 加每个 i64，现在写它的 identity。那是拖动状态机自己的缓存键，不进项目文件、不进算子表。

集合本身在两种尺寸上都对（time_view 读回）：1035 键（比一个 32×32 的叶子多，根在一层之上）按拾取顺序读回 1035 条；隔 207 抽掉 5 条后剩 1030 条且顺序对得上；这 5 条再 add 回去，又一次 1035 条、每键一次、补上的五条按调用顺序排在最后。

### 验收

- mise run build 绿（clang-cl 23.1.4，无警告）。
- mise run test --tier fast：89 passed / 0 failed。
- mise run lint：rc=0（63 处 QML 的 backend 调用都可调用）。
- 七步（harness/window.py walk）：EXITCODE: 0 (0x0)。
- 像素基线：empty = 6dbc050f…、posed = 8cad552d…，两例 same。
- readings 15–33、35、41 全跑，每一份都 EXITCODE: 0 (0x0)：

      15 七步 walk   16 22/0   17 20/0   18 201/0  19 16/0   20 11/0   21 22/0   22 22/0
      23 25/0        24 17/0   25 25/0   26 8/0    27 47/0   28 20/0   29 36/0   30 16/0
      31 93/0        32 28/0   33 52/0   35 51/0   41 25/0

读数脚本 .scratch/gui-next/readings/37/the_readings.py，按 <窗口二进制> python … -- <miku.pmx> <lamb-long.vmd> <落点> 跑；截图、JSON 与日志只在本地，不进产物。
