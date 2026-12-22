# ADR 索引

每条一句话，定论与理由以那一份原文为准。

- [0001](0001-physics-reproduces-the-authors-intent.md)：物理复原作者意图，产物是纯 FK；判据只看稳态
- [0002](0002-internal-coordinates-are-mmd-s.md)：内部一律采用 MMD 坐标系与单位，只在导入导出边界转换
- [0003](0003-the-output-is-byte-identical.md)：同一份输入必须给出同一份字节，并行因此默认关闭
- [0004](0004-time-has-one-writable-end.md)：时间轴只有起始帧可写，末尾由关键帧算出；烘焙范围是写窗口不是种子
- [0005](0005-the-delivery-is-untouched-pmx-and-baked-motion.md)：对外只给未改的 PMX 与烘焙动作，内部构造不进交付面
- [0006](0006-mit-release-and-a-dynamic-qt.md)：MIT 发布，分发的二进制动态链接 Qt，第三方声明只有一个出处
- [0007](0007-controllers-the-graph-and-the-values.md)：MMDM 生成的控制器与 PMX 自带 IK 统一表示、统一求值
- [0008](0008-the-pole-vector-carries-its-own-fallback.md)：极向量自带主分支约定与兜底，永不为直链拒绝生成
- [0009](0009-the-session-has-one-entry-and-three-values.md)：会话只有算子调用口一个入口，内部只装三份值，派生值在算子层
- [0010](0010-the-undo-history-is-a-string-of-values.md)：撤销史保存检查点值序列，一步是原子作用域，失败整份换回
- [0011](0011-the-inputs-are-immutable-values.md)：输入是不可变持久值，身份由内容哈希决定，旧值可直接复用
- [0012](0012-key-edits-are-built-in-or-a-plugin-over-one-library.md)：键编辑基础操作内置，高级变换放在可移除插件，两半共用一份实现
- [0013](0013-the-window-is-a-projection.md)：窗口是会话的投影，beat 与发布是两条独立的路径
- [0014](0014-the-project-file-is-defined-by-one-layout-table.md)：工程由一份布局表定义，两种编码与 Schema 都由它生成，文件头标明格式
- [0015](0015-the-world-is-a-value.md)：世界是不可变值，导出预览与穿插判定按物理输入前缀共享历史
