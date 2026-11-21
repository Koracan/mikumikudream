# 06: 两个开关说目标，不翻转

**What to build:** `play_pause` 与 `attach_view` 的参数变成必填，语义是"要到的状态"而不是"翻过去"。界面上三处（View 菜单的播放行、时间视图的播放按钮、View 菜单的附着行）改为先读当前状态、再传相反值：播放状态用新转 visible 的 `playback` 读，附着状态由窗口画菜单勾选时本来就在读的那一格读。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `play_pause(playing=true)` 在停止时开始播放、在播放时答复 `no_op`；`play_pause()` 无参被拒
- [ ] `attach_view(attached=true)` 在已附着时答复 `no_op`；无参被拒
- [ ] 按 P、点时间视图的播放按钮、点 View 菜单的播放行，三者行为一致且仍然一次调用
- [ ] 点 View 菜单的附着行仍然一点就切，菜单勾选跟着变
- [ ] 剧本跑完不会因为菜单行而多出撤销项
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染
- [ ] 注：这里的实现选择与表格注记（"用内置脚本先读再写"）不同，理由见 spec 的第四节；若否决，本票改为两条脚本落地
