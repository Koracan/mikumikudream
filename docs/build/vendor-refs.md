# vendor 参考源

## 0. 取回

    mise run fetch_vendor_refs        # nanoem 的只读 clone + Bullet 2.76 tarball + Vulkan-Headers tarball
    mise run fetch_saba_harness       # saba oracle harness：取回 + 部署 + 编译 + 校验

`--fetch` 时就把 pin 核过：nanoem 认 commit，bullet 与 Vulkan-Headers 认 tarball 的 sha256，不符当场红（rc 2/3/4），没有「取回来再说」。单取一份：`tools/vendor/verify_<name>_vendor.py --fetch`。pin 只写在各自的校验脚本里，`tools/vendor/vendor_refs.py` 给地址与机制。

参考源全机一份（`<repo>/.local/vendor`，寻址见 `docs/agents/workspace-layout.md`），不按工作树各存一份。

## 1. 怎么证明盘上的是 pin 的那一份

每次都真跑：nanoem 取 pin 处 commit 的 blob 字节（`git ls-tree` + `git cat-file`；`git archive` 会按 `core.autocrlf` 改写行尾，不能当上游字节）与 `third_party/nanoem/**` 逐字节比；bullet 解开后与 `third_party/bullet-2.76/src/**` 逐字节比；Vulkan-Headers 解开后与 `third_party/vulkan-headers/**` 逐字节比——只比 `include/` 下的 C 头与那三份许可正文，两个方向都不许多不许少。上游 HEAD 漂了不算 pin 不符，只打一行 `[WARN]` 留痕。

## 2. 谁在跑

- 构建：Vulkan 的头是 vendored 进仓库的那一份，构建期接进 include 路径，configure 期断言它在（缺了是红，不是「编一版没有 Vulkan 的」）。
- 测试：`tests/modules/test_07_vendor_verify.py` 在盘上时真跑有的那几份校验脚本、断言 rc=0；不在盘上按跳过契约 skip（理由带全部候选与取回命令）。同文件另有几条反证：坏 sha256 的 tarball、改 pin 一个字符、改一个 vendored 字节、显式指了一个没有这份参考源的根，每条都必须红。
- 通报：`THIRD_PARTY_NOTICES` 记每份 vendored 代码的 pin 与取回配方。
- 手工：上游换了版本、或删掉了 `.local/vendor` 之后，跑 §0 那条命令就复现。

## 3. saba oracle harness

配方进 git（`tools/vendor/saba_harness/` 的源码与 `CMakeLists.txt`），产物不进（`saba_dump.exe` 是构建产物）。

    mise run fetch_saba_harness
    <python> tools/vendor/verify_saba_harness.py [--deploy|--status]

校验两层：① 永远要：`REVISION.txt` 的 revision == pin、配方文件齐、产物在、部署的副本与仓库配方逐字节相同；② 有上游 clone 时：clone 的 HEAD == pin，部署的 `src/` 与 clone 逐字节相同。`$MMDM_SABA_UPSTREAM` 可以指一个已有的干净 clone；显式指定了却不可用就是红。

缺它时那几条用例按跳过契约 skip（理由带全部候选与取回命令）；`$MMDM_VENDOR_DIR` 显式指了却没有这一份就是红。
