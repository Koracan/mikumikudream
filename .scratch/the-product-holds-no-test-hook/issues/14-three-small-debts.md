# 14: 三处小债：第三份产物、空话注释、删掉名字的残影

**Status:** claimed

票 13 收尾时留下三处小债，都不改行为，但都该有人接。

## 要做的

1. `tests/test_379` 的 A/B/C 三臂现在只量 `build/mmdm.exe` 与 `build/mmdm_gui.exe` 两份；**第三份交付产物 `build/portable-build/mmdm.exe`** 也要量（它今天同样是 4 个名字 / 6 处、`TEST INJECTION` 0 处）。若那份产物不存在（没跑过 `mise run portable-build`），按既有规矩 skip 并打印缺哪个文件、找过哪些候选路径与取回命令，不许静默绿。
2. `src/core/physics_snapshot.h:189` 那三行注释（“只在 contact-lifecycle 那套状态开着时才量”）在票 11 删掉那个开关之后是空话：删掉或改成今天的事实。`src/core` 此前不在任何票的边界里，这一票认领它。
3. `tests/` 里还有 9 个 `.py`、27 处引用着票 11 删掉的 7 个名字（清不存在的环境变量是无操作，但那是历史清单）：清掉。**只清清理清单里的字符串，不许顺手改任何断言。**

## 边界

- 产品只许动 `src/core/physics_snapshot.h` 的注释；判据只许动 `tests/test_379*` 与那 9 个文件里的清场清单。
- 不改任何读数、不改任何断言、不加任何 `$MMDM_*` 开关。
- 判据不读 `src/` 文本、不取钟、不 sleep；`mise run lint` 绿；`-j 4`。

## 验收

`mise run build` 绿（两份产物）；`test_379*` 绿（含第三份产物的那一臂）；整档 `mise run test --tier fast --no-build -j 4` 绿（`unknown` 也不许有）；`mise run lint` 绿。

## 判不了什么

写清：第三份产物若不存在时那一臂 skip 掉了什么；那份产物与 `build/` 那一对是不是同一份源码构建的（若不能证明就写清）。
