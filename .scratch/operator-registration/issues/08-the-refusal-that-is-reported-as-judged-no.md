# 08: 一次拒绝被报成"判定否"（文本说 refusing，答案那一格却说 judged no）

**What to build:** 把 12 处"这条路不收这个参数"的拒绝从算子的实现里搬进**它自己的 `flag_scope_error`**（文本
**逐字不变**），于是它们走"拒绝"那一档：`OperatorResult::refused = true`、退出码 2。同一票把这些参数的
`ways` 写成诚实的"它本来的那几条路"（12 处 + `dump_bones` 那六个已经在票 05 落地 + `motion_restore_record`
那三个要一并定下来怎么表达"哪条路都不履行"）。两者必须同一票落地：只搬声明不搬拒绝 = "声明说只有一条路、
而另一条路上没人拒它"（那就是收下不动）；只搬拒绝不改声明 = 声明继续说"两条路都收",而框架那一句永远不响。

**Why:** 这 12 处今天用的是 `fail()` / `fail_quiet()`：

```cpp
OperatorResult fail(const std::string& message) {
    OperatorResult result;
    result.ok = false;                                        // 判定否
    result.log.push_back(log_line(LogLevel::Fail, message));
    return result;                                            // refused 留在 false
}
```

于是答案读起来是"跑了但判定否"（rc=1），而它那一行文本的第一句是 "… is not accepted by the interactive
entry"、最后一句是 "refusing instead"、"so the file you named would be silently ignored"。**同一份答案里两格
在说反话**：它一个字节都没做，而答案说"跑了"。ADR-0024 那四值闭集里"拒绝 = 什么都没做 = 2"就是这一段。

票 05 只能把它写成"已知缺口"而不能顺手改：那一票的硬条件是**拒绝文本逐字节不变**，spec 还写着**退出码也
不变** —— 一次重构不许捎带改退出码，所以那一票选了 C（声明乐观、行为零变化），把这个缺口记成这张票。
它同时是票 05 那个"声明乐观"缺口的收口：诚实声明只有在"拒绝先于框架那句"时才不改变用户看得见的东西。

顺带一条同形状的观察（不在这张票的理由里，但同一处）：
`motion_restore_record` 的 `--model` / `--motion` / `--output` 在它**唯一**那条路上也是这样报的 —— 那三个
名字要不要留在参数表里（这套位说不出来"哪条路都不履行"），在这张票里一起定。

**Blocked by:** 无（本 feature 之外：01-07 的 frontier 不含它）。但落地时它会让机读出口里"参数的适用域"
那一格的值变化（`both` → 一条路），所以**排在 07 之后、与下一次涨号一起走** —— 名字、数字、身份可以改，
但要带版本。

**Status:** open

- [ ] 12 处拒绝搬进各自的 `flag_scope_error`：文本逐字不变（把每一句从实现里整句搬过去，不改标点）
  - `ik_takeover` `model` / `bindings` / `motion` / `frames` / `goal`（交互那条路，`ik_takeover_operator.cpp:166/174/181`）
  - `ik_takeover` `chain`（execute 那条路，`:297`）
  - `motion_set_key` 与 `motion_delete_key` 的 `model` / `motion` / `output`（交互那条路，`motion_edit_operator.cpp:178`）
- [ ] 这 12 处的答案 `refused = true`、退出码 2；而"什么都没做"仍然成立（会话一格没动、盘上不留半个产物 ——
      既有那几条判据照旧判）
- [ ] 这 12 个参数的 `ways` 写成诚实值（`kWayExecute` 或 `kWayInvoke`）；`motion_restore_record` 那三个
      文件参数按本票的结论处理（给它一种"哪条路都不履行"的写法，或者把名字从参数表里去掉）
- [ ] 判据按事实改两处（判的还是同一件事，只是今天被判的那个码是错的）：
      `tests/test_32_invoke_identity.cpp` 的 "invoke refuses --output instead of silently ignoring it" 那一条
      （今天期望 `InvokeStatus::Ok && !ok`），以及 `src/eval/ik_takeover_probe_operator.cpp` 里
      `bad_status == InvokeStatus::Ok && !bad_result.ok` 那一组状态判据
- [ ] 机读出口里参数适用域那一格的值变了 ⇒ 与 `mmdm.api` 的涨号一起交付
- [ ] 反证：把某一处搬回去（改回 `fail()`）⇒ 该判据红并点名；把某个参数的 `ways` 改回两条路 ⇒
      那条"声明与实际不一致"的判据红并点名
