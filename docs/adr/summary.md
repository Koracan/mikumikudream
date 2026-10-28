# ADR 索引

每条一句话，定论与理由以那一份原文为准。

- [0001](0001-physics-purpose-and-start.md)：物理复原作者意图，预滚是初始化
- [0002](0002-third-party-boundary.md)：读用 nanoem、写自研、求值从 saba 来
- [0003](0003-qt-shell-and-own-kernel.md)：Qt 外壳，像 Blender 的实质是自研内核
- [0004](0004-delivery-path.md)：只交未改的 PMX 与烘焙后的动作
- [0005](0005-mit-and-binary-release.md)：MIT 发布，Qt 只能动态链接
- [0006](0006-own-project-format.md)：自研文本 JSON，.pmm 永不写出
- [0007](0007-operators-and-frontends.md)：算子是唯一执行单元，四个前端都薄
- [0008](0008-mmd-coordinates.md)：内部沿用 MMD 的坐标系与单位
- [0009](0009-fk-ik-takeover.md)：FK→IK 只建约束，动过的帧才接管
- [0010](0010-undo-and-transactions.md)：撤销按记录恢复，一次手势一个事务
- [0011](0011-runtime-data-location.md)：运行时与数据都相对 exe 定位
- [0012](0012-line-endings.md)：被记了字节的路径要有确定行尾
- [0013](0013-window-holds-the-session.md)：窗口必须真能用，会话由宿主持有
- [0014](0014-text-is-not-contract.md)：判据读行为与字节，不读那份文本
- [0015](0015-test-tiers-and-blocks.md)：默认快档，调度单位是块
- [0016](0016-exit-codes.md)：拒绝只有一个退出码
- [0017](0017-agent-first.md)：agent 可以打断用户，出口是 kill
- [0018](0018-control-port.md)：端口自有线程，忙是排队
- [0019](0019-previews-and-the-beat.md)：两份预览，节拍走绝对日程
- [0020](0020-judgement-discipline.md)：判据不随机器忙闲，只判事实
- [0021](0021-digests-on-demand.md)：摘要只在被点名时算
- [0022](0022-philosophy-above-adrs.md)：上位口径压在本目录之上
- [0023](0023-render-and-assembly.md)：一份显示声明，cpu 是冻结的下限
- [0024](0024-drag-and-candidate-pose.md)：拖动是覆盖，落笔只在回车
- [0025](0025-build-and-toolchain.md)：编译缓存跨树共享，工具链当场解析
- [0026](0026-interface-state-homes.md)：界面状态每一格恰好一档归属
- [0027](0027-ik-graph.md)：约束图从模型派生或由控制器生成，每条自报来源，工程那份优先
- [0028](0028-layout-and-row-model.md)：版式固定，两块视图读一份行模型，且只读当前模型那一支行
- [0029](0029-controllers-are-what-you-grab.md)：控制器是唯一能拖的东西，模型自带的 IK 骨是其中一种，接管不另记账
- [0030](0030-fixtures-are-registered-not-rebuilt.md)：已提交的样机只登记不重造，新的样机由规格文本写
- [0031](0031-operating-constraints-lock-the-editing-surface-only.md)：操作约束只锁编辑面，不锁求值
- [0032](0032-world-snapshots-keep-the-world.md)：世界快照只在世界没被销毁时成立
- [0033](0033-who-skins.md)：蒙皮归渲染器，装配交出静置网格与骨矩阵流
- [0034](0034-the-pool-and-its-identity.md)：号由池发且不回收，动作跟着实例，顺序是编辑数据，0 份模型是一份工程
- [0035](0035-the-session-holds-no-model.md)：会话不持有模型的任何事实，开会话与装模型是两次调用，编译不红是硬线
- [0036](0036-the-camera-track-keeps-its-own-door.md)：镜头轨归场景，不是池里的成员，导入导出各走各的门
