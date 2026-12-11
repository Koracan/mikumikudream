# ADR 索引

每条一句话，定论与理由以那一份原文为准。

- [0001](0001-physics-reproduces-the-authors-intent.md)：物理复原作者意图，产物是纯 FK；同一份输入给出同一份字节，并行默认关
- [0002](0002-the-frame-range-has-one-end-and-the-preroll-seeds-it.md)：时间只有起始帧一个端点，预滚从它起跑；烘焙的写窗口不是种子
- [0003](0003-the-delivery-is-untouched-pmx-and-baked-motion.md)：对外只给原件与烘焙，读侧借 nanoem、写侧自研，许可宽松
- [0004](0004-qt-shell-two-layers-one-table-one-refusal.md)：控件借 Qt，内核自研；两层、一张算子表、一种拒绝
- [0005](0005-controllers-the-graph-and-takeover.md)：链的静态事实不进编辑数据，值按名字住进骨键，写侧只有看链与写开关两门，极向量自带兜底
- [0006](0006-one-entry-three-values-and-a-control-port.md)：读写会话只有口一条路，会话只装三份值，端口把线上那一侧搬出 GUI 线程
- [0007](0007-the-undo-history-is-a-string-of-values.md)：撤销写回旧记录，一步是一层原子的作用域，失败整份换回
- [0008](0008-the-inputs-are-immutable-values.md)：输入是不可变持久值，身份是内容的函数，高度不进身份
- [0009](0009-the-world-is-one-resource.md)：内存里只有一份世界，键决定重建还是留住，快照环只服务导出
- [0010](0010-the-pool-and-a-model-without-a-model-matrix.md)：号只增不回收，事实跟着模型，模型没有模型级矩阵
- [0011](0011-the-row-model-and-the-selection.md)：行按结构寻址，两块视图共用一份森林，换文档时选择站到一份模型上
- [0012](0012-interface-state-homes-and-the-key-clipboard.md)：界面状态三档归属定死，新建项目换整份值，键剪贴板住在库里一格
- [0013](0013-the-window-is-a-projection.md)：窗口是会话的投影，一步是两条正交算子，读数、话与进展各占一处
- [0014](0014-the-editing-surface-drag-curves-and-constraints.md)：拖动只改覆盖，落笔写一格的原生值，曲线是键的字段，约束只筛手势
- [0015](0015-the-scene-camera-and-the-camera-track.md)：镜头轨归场景，一台相机两种身份，相机键的旋转存四元数
- [0016](0016-the-project-file-is-defined-by-one-layout-table.md)：工程由一份布局表定义，头部自报形状，写回不承诺源字节
- [0017](0017-text-is-split-by-its-reader.md)：文本按读者分三档，身份不是文本，诊断不翻译
- [0018](0018-the-bake-reads-the-world-the-preview-reads.md)：烘焙读的是导出预览那一份世界，一趟走完落若干份产物
- [0019](0019-the-external-parent-is-a-scene-edge-the-bake-folds.md)：外部親是编辑期的场景边，烘焙折进被绑节点自己的键
- [0020](0020-a-crossing-is-bounded-between-two-bone-subtrees.md)：穿插有界在探距之内，两侧是骨子树，答骨对与组对，下限由调用者点名
- [0021](0021-a-candidate-is-the-key-about-to-be-written.md)：候选就是即将写入的键，产品答代价与留不住的骨，策略留在脚本
- [0022](0022-the-assembly-crosses-as-a-snapshot-and-skinning-is-the-renderers.md)：一批字节以快照跨到绘制线程，骨流走贴图，蒙皮归渲染器
- [0023](0023-the-runtime-data-root-and-the-extension-surfaces.md)：运行期贴 exe，数据根可退，用户的包装进一格，插件同级信任
- [0024](0024-readings-criteria-and-fixtures.md)：读数不进答案，样机只提交不重造，bench 只交读数不判红
- [0025](0025-a-material-morph-rewrites-this-beats-colours.md)：材质形态只改颜色那几格，颜色进每拍那一半，灰模不动
- [0026](0026-window-only-facilities-live-on-the-window-handle.md)：只有窗口才成立的东西住 mmdm.window 这把把手，算子表只留原语与窗口真作答的读写；全选走脚本，语言由收尾的发布重译
- [0027](0027-operators-hold-the-sessions-facts.md)：算子只有会话的事实，界面层不注册算子；窗口的能力在它的 Qt 面上，两样都要的实现拆两半、拆不干净才留
- [0028](0028-mmdm-ops-is-the-registrys-projection.md)：mmdm.ops 在初始化时按注册表逐个造出，不扫源码、不另写名单；.pyi 是同一份导出的渲染
- [0029](0029-the-double-click-entry-is-a-launcher.md)：双击入口只起窗口、窗口本体仍是 console 子系统，Windows 的包里是三个程序
- [0030](0030-the-packages-libraries-live-in-lib-and-a-manifest-finds-them.md)：库在 lib/，exe 的清单声明同名私有程序集依赖，目录里那份清单由打包器生成；只在便携构建挂
