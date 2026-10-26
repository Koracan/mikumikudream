# 04: 纹理判据只留值、条数与像素关系

**What to build:** 按 `audit-03.md` §2.4 的第 2、3、4、5、7、9 条改 `tests/test_166_the_textures_alpha_test_and_the_cannot_draw_gate.py`。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc04`（branch `test-cleanup/04-textures`）
**Files:** 只改 `tests/test_166_the_textures_alpha_test_and_the_cannot_draw_gate.py`。
**Depends on:** 无

- 删 `MISSING_NEEDLES` / `BITS_NEEDLES` / `RLE_NEEDLES` 与 `decode_warning_problems` 里的成因词匹配；保留"每材质恰好一行、行里点名贴图路径"。
- 删 `decode_warning_problems` 与 `warning_line_problems` 里的"去掉名字后至少 40 字符"长度断言。
- 删 `test_03` 的 `" texture '"` 短语区分与 `test_06` 的"任何点名该材质的 WARN 都红"。
- 背景色不再硬编码 `(63,63,63)`：从这张图的四角取背景色，再判"该是背景的地方是背景、该有东西的地方不是背景"。

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --pattern 'test_166*' -j 2` 绿。
- [x] 两条反证：换一句同义警告但保留材质名与路径 → 绿；把一块该画的像素改成背景色 → 红。
- [x] 删掉的"成因是否点明"写清：产品没有 `reason=` 读数之前判不了。
- [x] 只改上述文件；没有新测试文件。
- [x] 提交到分支，回报 branch + sha + 原始读数。

## Readings

只改了 `tests/test_166_the_textures_alpha_test_and_the_cannot_draw_gate.py`；没有新测试文件，`src/` 与其它 `tests/` 未动，没有新开关。

### 改了什么

- 删 `MISSING_NEEDLES` / `BITS_NEEDLES` / `RLE_NEEDLES` 三张成因词表；`decode_warning_problems` 只判两件事：同一材质在这一帧恰好一行 `[WARN]`、行里点名贴图路径。三个调用点（`test_04`、`test_05` 的两份拷贝）不再传词表。
- 删 `decode_warning_problems` 与 `warning_line_problems` 里两条"去掉名字后至少 40 字符"的长度断言；后者只剩"点名那个渲染器 + 点名这台留下的 cpu"。
- 删 `test_03` 的 `" texture '"` 短语区分，用例随之由 `..._keeps_its_own_colour_and_says_nothing` 改名为 `..._keeps_its_own_colour`（"什么也不说"这一面不再判）。
- 删 `test_06` 的"解开了就不得有任何点名该材质的 `[WARN]`"。
- 删常量 `BACKGROUND = (63, 63, 63)`，换成 `background_of(picture)`：从这张图自己的四角取背景色，四角不一致就报"这张图没有一份背景"；`background_problems` / `drawn_pixels` / `marker_problems` / `low_opacity_problems` / `material_colour_problems` 全部改用这张图的四角，不再有常量可抄。`test_00` 把四角那一格打进读数。
- `decode_warning_problems` 增一行 `[T166-warning]` 读数（把捕获到的那行日志原样打出来），反证 4 的原始材料就是它。

### 删了什么覆盖

- 成因是否点明（`not there` / `missing` / `cannot be read` / `16` / `rle` 那几族词）：产品没有 `reason=` 读数之前判不了。今天这行日志确实写了成因，但成因只在散文里，判据只能靠抄词表；实测这条规则在本 fixture 上是靠路径里那段目录名 `missing` 才绿的（下面反证 4 第三行），也即它判的是路径的拼写，不是原因。重新立的条件：产品把成因做成具名格（与材质名、路径同在一行），那时判"这一格是这几类值之一"。
- 理由的长度（两处 ≥40 字符）：长度不是"有没有写理由"的度量；一段凑字数的散文照样绿。重新立的条件同上：具名格在或不在。
- "没挂贴图的材质什么也不说"（`test_03` 的 `" texture '"` 扫描）：按短语把 toon 那一族与 texture 那一族分开是措辞判断；产品没有按 cause 分类的读数之前，判不了"这条警告是关于贴图的"。重新立的条件：警告行带 `cause=` 这类具名格。
- "解开了就不得有任何点名该材质的警告"（`test_06`）：对同一块材质合法地报另一条无关警告会红。要判的是"没有解码失败的警告"，没有具名 cause 就判不了。解开了的那两份拷贝与 24 位那张的像素对照仍在，像素那一面没丢。

### 绿读数

`mise run build`（exit 0，产物 `build/mmdm.exe`）之后 `mise run test --no-build --pattern 'test_166*' -j 2`，三趟隔离跑，收尾复跑一趟：

| 读数 | 结论 |
|---|---|
| `build/test-results/20261026T133624Z-pattern-j2.txt` | `counts: cases=13 passed=13 failed=0 errored=0 skipped=0 unknown=0 => green` |
| `build/test-results/20261026T133814Z-pattern-j2.txt` | 同上，green |
| `build/test-results/20261026T133831Z-pattern-j2.txt` | 同上，green |
| `build/test-results/20261026T134026Z-pattern-j2.txt` | 同上，green（去掉一个未用的参数后复跑） |

第一趟里的原话：

```
[T166-background] the four corners of the picture: (63, 63, 63)
[T166-missing] diffuse-map centre=(250, 14, 255), drawn pixels=3834 (the material's own colour is (0.9, 0.4, 0.2))
[T166-warning] the frame whose texture file is not there: [WARN] render: material 'diffuse-map' texture 'tex/material-facts/diffuse.tga' cannot be decoded: the file '.../missing/tex/material-facts/diffuse.tga' is not there; this material is drawn magenta
[T166-warning] the frame of 'refused-16bit': [WARN] render: material 'diffuse-map' texture 'tex/material-facts/diffuse.tga' cannot be decoded: the TGA '.../refused-16bit/tex/material-facts/diffuse.tga' is 16 bits per pixel and this decoder reads 24 and 32 bits of true colour; nothing was guessed; this material is drawn magenta
[T166-warning] the frame of 'refused-rle-bmp': [WARN] render: material 'diffuse-map' texture 'tex/material-facts/diffuse.tga' cannot be decoded: the BMP '.../refused-rle-bmp/tex/material-facts/diffuse.tga' is compressed with method 1 (BI_RLE8) and this decoder reads uncompressed 24 and 32 bit bitmaps only; nothing was guessed; this material is drawn magenta
[T166-decodable] rle-tga vs the 24-bit tga: 0 pixel(s) apart, one channel by up to 0
[T166-decodable] bmp-32 vs the 24-bit tga: 0 pixel(s) apart, one channel by up to 0
[T166-gate-real] 0 warning line(s) about 'gpu' on the real window: none
Ran 13 tests in 11.002s
OK
```

四角读出来的背景色仍是 `(63, 63, 63)`：这条改写没有动到任何像素读数。

### 红读数

反证材料是真窗口在这三趟里画出来的那批 PNG（`build/test-tmp/t166-textures/<case>/the-frame.png`）与读数里照抄的那行 `[WARN]`。破坏只发生在内存副本上，盘上的捕获没有动，产品源码没有动，跑完没有需要还原的副本。脚本留在 `build/test-tmp/t166-textures/proof/proof.py`（`build/` 不入库）。

1. 先确认这批捕获本身是绿的：
   `PROOF 1 the captured picture: 0 problem(s) []`
2. 红（把该画的那块像素涂成这张图的背景色）：

   ```
   PROOF 2 the patch at (67, 247) painted (63, 63, 63): 1 problem(s)
   the same picture with one patch painted over with the background (top-left): the pixel (63, 63, 63) minus the
   ambient and the highlight is (53.3, 48.5, 43.6), which is not one scalar times 材质色 (0.9, 0.4, 0.2) ×
   贴图色 (0.902, 0.349, 0.949) (the per-channel scalars [65.671, 347.141, 229.806] differ by 69%, allowed 12%):
   the texture's colour and the material's colour do not multiply the way the sample says
   ```
3. 背景跟着图走（把整张背景改成 `(20, 30, 40)`）：`PROOF 3 the four quadrants: 0 problem(s) []`、`PROOF 3 the alpha halves: 0 problem(s) []`。同一批字节上，删掉的那条硬编码 `(63, 63, 63)` 会红：`the alpha picture's left half: the patch is (20, 30, 40) and this sample's background is (63, 63, 63)`。
4. 同义警告、材质名与路径都留着 -> 仍绿：`PROOF 4 kept check: 0 problem(s) []`（`cannot be decoded` 换成 `could not be read`、`is not there` 换成 `is absent`）。同一句在删掉的那张词表下：本 fixture 绿（路径目录名 `missing` 正好命中），把目录名换成 `no-texture` 就红 `names none of the causes ['not there', 'missing', 'cannot be read', 'no such file', 'cannot open']`。
5. 留下的那一半仍然咬人（把行里的贴图路径删掉）：

   ```
   PROOF 5 the kept check on a line that lost the path: 1 problem(s)
   the same line with the texture path dropped: the line "[WARN] render: material 'diffuse-map' cannot be decoded:
   this material is drawn magenta" does not name the texture path 'tex/material-facts/diffuse.tga': a reader
   cannot tell which file to fix
   ```
