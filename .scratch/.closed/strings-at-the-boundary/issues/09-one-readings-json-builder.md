# 09: 读数 JSON 一份构建器

**What to build:** 拾取与手柄的答案、行模型与选路的那几份 JSON 目前各自用加号与"返回字符串"的写入函数拼。统一成一个构建器：一次调用一个缓冲，写完交出；同一形状只留一份构建器，重复的那一份删掉。

**Blocked by:** 03, 02

**Status:** resolved

- [x] 这些读数各自只有一个构建器，且都经文本构建器写
- [x] 读数的字段集与字段顺序与改前一致（答复形状自检干净）
- [x] 同一形状不再有第二份构建器

## Comments

- 22d4df41 reading_text.cpp's private duplicates are gone: the row model's four helpers (frames_json, strings_json,
  picture_json, row_json) and the five dead cell writers beside them, with the declarations that described them. The
  model-usage rows and columns, the gizmo's transform list and every digest sentence are now one buffer each, handed
  over once. digest's preview pin became PreviewPin + kCount + a names table (session::kPreviewExport,
  session::kPreviewRealTime, reserved_none_text()) + from(text, out), and the parameter's values cell is generated from
  that table; the pin is parsed once and compared as an enum. 42 probe calls over digest, timeline, row_model,
  model_usage, handles, pick and render_frame answered byte for byte the same under the old and the new binary, and
  --api-json is identical whole. reserved_none_text() stays: ik_snapshot.cpp and ik_writes.cpp still read it, and
  digest still folds it in for the scope's absent word.
