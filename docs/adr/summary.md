# ADR 索引

每条一句话，定论与理由以那一份原文为准。

- [0001](0001-physics-reproduces-the-authors-intent.md)：物理复原作者意图，产物是纯 FK；判据只看稳态，Bullet 2.76 零补丁
- [0002](0002-internal-coordinates-are-mmd-s.md)：内部一律用 MMD 的坐标系与单位，只在边界转换
- [0003](0003-the-output-is-byte-identical.md)：同一份输入给出同一份字节是唯一的信任来源，并行因此默认关
- [0004](0004-time-has-one-writable-end.md)：时间只有一个可写的起始帧，末尾由键算出；烘焙的范围是写窗口不是种子
- [0005](0005-the-delivery-is-untouched-pmx-and-baked-motion.md)：对外只给未改的 PMX 与烘焙动作，内部构造不进交付面
- [0006](0006-mit-release-and-a-dynamic-qt.md)：MIT 发布，二进制动态链接 Qt，第三方声明只有一个出处
- [0007](0007-controllers-the-graph-and-the-values.md)：链的静态事实派生，控制器的值按名字住一处，驱动就是 IK 轨的一条记录
- [0008](0008-the-pole-vector-carries-its-own-fallback.md)：极向量自带主分支约定与兜底，永不为直链拒绝生成
- [0009](0009-the-session-has-one-entry-and-three-values.md)：会话只有口一条进路，只装三份值，派生值住在算子层
- [0010](0010-the-undo-history-is-a-string-of-values.md)：撤销写回旧记录，一步是一层原子的作用域，失败整份换回
- [0011](0011-the-inputs-are-immutable-values.md)：输入是不可变持久值，身份是内容的函数，高度不进身份
- [0012](0012-the-world-is-one-resource.md)：内存里只有一份世界，两把键决定重建还是留住，快照环只服务导出
- [0013](0013-key-edits-are-built-in-or-a-plugin-over-one-library.md)：选择与剪贴板内置，高级变换住可移除的插件，两半共用一份库实现，键位只认窗口自己的行
- [0014](0014-the-window-is-a-projection.md)：窗口是会话的投影，一步是 beat 与 refresh 两条正交的路
- [0015](0015-the-project-file-is-defined-by-one-layout-table.md)：工程由一份布局表定义，两种编码与 Schema 都由它生成，头部自报形状
