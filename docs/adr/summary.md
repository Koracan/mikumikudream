# ADR 索引

每条一句话，定论与理由以那一份原文为准。

- [0001](0001-physics-reproduces-the-authors-intent.md)：物理只是手段，产物是纯 FK 与逐位确定性
- [0002](0002-the-delivery-is-untouched-pmx-and-baked-motion.md)：对外只给原件与烘焙，许可宽松
- [0003](0003-third-party-boundary.md)：读侧用 vendored 库，写出端必须自研
- [0004](0004-qt-shell-and-own-kernel.md)：控件借 Qt，operator 与撤销自研
- [0005](0005-own-project-format-and-line-endings.md)：工程是可迁移的文本 JSON，行尾按路径钉
- [0006](0006-two-layers-one-table-one-refusal.md)：两层各自一个出口，拒绝只有一个码
- [0007](0007-space-conventions.md)：坐标与单位随 MMD，极向量自带兜底
- [0008](0008-controllers-the-graph-and-takeover.md)：转换只建约束，动过的帧才改由 IK 驱动
- [0009](0009-the-undo-history-is-a-string-of-values.md)：撤销写回旧记录，收尾时压成一格
- [0010](0010-build-cache-and-runtime-location.md)：缓存按内容接 ccache，数据根贴着 exe
- [0011](0011-what-a-criterion-may-read.md)：判据不看文档文本，PHILOSOPHY 在上
- [0012](0012-test-tiers-and-judgement-discipline.md)：默认快档，块是调度单位，红不靠钟
- [0013](0013-interrupt-and-the-control-port.md)：打断的代价按类处置，端口以 kill 为出口
- [0014](0014-identities-and-content-digests.md)：身份拼自两个种子，摘要仍是 SHA-256
- [0015](0015-render-members-and-skinning.md)：装配只交身份与骨矩阵流，蒙皮归渲染器
- [0016](0016-the-drag-is-an-overlay-and-the-write-back-keeps-its-pose.md)：手势只改覆盖，写回按记下的那份姿态搬
- [0017](0017-interface-state-homes-and-a-new-project.md)：三档归属定死，新建项目只换编辑数据
- [0018](0018-the-row-model-and-the-outline.md)：行按身份寻址，两块视图共用一份森林
- [0019](0019-operating-constraints-lock-the-editing-surface.md)：骨上的锁只挡编辑面，求值照旧
- [0020](0020-the-window-is-a-projection.md)：菜单只是接线，一次只推一条正交命令
- [0021](0021-the-world-is-one-resource-pushed-by-the-beat.md)：内存里只有一份，身份是键加路径
- [0022](0022-when-the-world-is-kept-and-when-it-is-rebuilt.md)：键与路径决定重建还是重放尾段
- [0023](0023-the-pool-and-the-session.md)：号只增不回收，模型的事实跟着模型
- [0024](0024-the-scene-camera-and-the-camera-track.md)：镜头轨归场景，视角手势落在一台相机上
- [0025](0025-parallel-is-an-opt-in.md)：并行的前提是逐字节相同，默认不开
- [0026](0026-every-operator-call-has-one-door.md)：拒绝只有两条路，撤销层由口来收
- [0027](0027-the-session-has-one-entry.md)：界面只经算子与脚本，手里没有会话
- [0028](0028-the-session-holds-three-values.md)：编辑数据、视图、编辑史，一样都不多
- [0029](0029-the-inputs-are-immutable-values.md)：写门是纯函数，键按叶子组合
- [0030](0030-the-diagnostics-are-not-the-answer.md)：账与宿主事实另放一条读数，不进答案
- [0031](0031-the-record-stream-is-a-function-of-the-value.md)：次序由值定，写回只承诺自洽
- [0032](0032-a-batch-is-named-by-what-it-is.md)：批名只取这批的事实，不带计数器
- [0033](0033-fixtures-are-registered-not-rebuilt.md)：登记册当事实，生成器只在写侧
- [0034](0034-the-height-of-a-frame-map-follows-its-frames.md)：帧映射的高度由内容决定，单孩子层不进身份
- [0035](0035-only-the-operator-table-carries-a-version.md)：号只给算子表的形状，其余一律不带
- [0036](0036-the-frame-range-has-one-end.md)：帧范围只有一个端点，烘焙的写窗口不是它的种子
