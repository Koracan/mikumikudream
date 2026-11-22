# 05: 一条写模型变换的算子

**What to build:** `set_model_transform(identity, translation, rotation)`：把场景里一个模型实例的平移与旋转写成给定值，写文档、一个调用一步撤销、数字必须有限、答案带上落地的变换；身份不存在时按名字拒绝。这条补上"会话能存、工程文件能写、门上没有"的缺口，也是多模型 `.pmm` 导入的前提。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 不建窗口跑脚本：加一个模型、写变换、存工程，工程文件里的 `transform` 是写进去的值
- [ ] 读回那个工程，变换还在
- [ ] 非有限数字被拒，什么都没写
- [ ] 不存在的身份被按名字拒
- [ ] 一次调用是一步撤销
- [ ] `--api-json` 里有它、摘要与参数齐；`MMDM_API_VERSION` 加一；包内文档渲染出这一节
