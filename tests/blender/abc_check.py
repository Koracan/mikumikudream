# 票 07 的外部读取器验收：无头 Blender 5.2.1 导入我们写出的 .abc，逐帧逐顶点比对 + 面绕向判定。
#
# 离线人工跑（不进 tools/test.bat），由 tools/blender_abc_check.bat 驱动：
#   blender.exe --background --python tests/blender/abc_check.py -- \
#       --abc <file.abc> --expected <expected.json> --report <report.json> [--tol 1e-5]
#
# 这个脚本是 plan §11「遗留风险①：det=-1 镜像下的面绕向/法线方向」的收口证据：
# 合成网格是闭合非对称体，所以「右手定则法线 vs 面心-体质心方向」可以判定朝内/朝外。
import bpy
import json
import math
import sys


def parse_argv():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    out = {'tol': 1e-5}
    i = 0
    while i < len(argv):
        key = argv[i].lstrip('-')
        out[key.replace('-', '_')] = argv[i + 1]
        i += 2
    if 'abc' not in out or 'expected' not in out or 'report' not in out:
        raise SystemExit('usage: --abc <file.abc> --expected <expected.json> --report <report.json> [--tol 1e-5]')
    out['tol'] = float(out['tol'])
    return out


def newell_normal(pts):
    """右手定则一致的 Newell 法线（对非平面多边形也成立）。"""
    n = [0.0, 0.0, 0.0]
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n


def signed_volume(pts, polys):
    """闭合网格：正体积 <-> 右手定则朝外（扇形三角化）。"""
    vol = 0.0
    for poly in polys:
        v0 = pts[poly[0]]
        for i in range(1, len(poly) - 1):
            v1, v2 = pts[poly[i]], pts[poly[i + 1]]
            vol += (v0[0] * (v1[1] * v2[2] - v1[2] * v2[1])
                    - v0[1] * (v1[0] * v2[2] - v1[2] * v2[0])
                    + v0[2] * (v1[0] * v2[1] - v1[1] * v2[0])) / 6.0
    return vol


def main():
    args = parse_argv()
    exp = json.load(open(args['expected'], 'r'))
    report = {'abc': args['abc'], 'expected': args['expected'], 'tol': args['tol']}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    # ABC 文件里没有 fps：Blender 的时间->帧换算用的是**当前场景的 fps**（实测 5 个 1/30s 采样
    # 在默认的 24fps 场景里只覆盖到帧 3）。所以先按 expected.json 把场景 fps 设成 30，
    # 导入后帧范围才是 [0, 4]、逐帧采样才对得上。
    bpy.context.scene.render.fps = int(round(float(exp['fps'])))
    props = sorted(bpy.ops.wm.alembic_import.get_rna_type().properties.keys())
    report['operator_props'] = props
    kwargs = {'filepath': args['abc']}
    for k, v in (('set_frame_range', True), ('validate_meshes', False), ('global_scale', 1.0)):
        if k in props:
            kwargs[k] = v
    report['operator_kwargs'] = dict((k, str(v)) for k, v in kwargs.items())
    report['operator_result'] = [str(x) for x in bpy.ops.wm.alembic_import(**kwargs)]

    sc = bpy.context.scene
    report['scene_fps'] = float(sc.render.fps)
    report['frame_range'] = [int(sc.frame_start), int(sc.frame_end)]

    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    report['n_mesh_objects'] = len(meshes)
    report['object_names'] = [o.name for o in meshes]
    checks = []

    def check(name, ok, detail):
        checks.append({'name': name, 'ok': bool(ok), 'detail': detail})

    if not meshes:
        report['checks'] = checks
        json.dump(report, open(args['report'], 'w'), indent=1)
        raise RuntimeError('no MESH object was imported from %s (objects=%s)'
                           % (args['abc'], [o.name for o in bpy.data.objects]))

    mo = meshes[0]
    report['mesh_object'] = mo.name
    report['object_matrix_translation'] = [round(float(c), 9) for c in mo.matrix_world.translation]
    report['modifiers'] = [[m.name, m.type] for m in mo.modifiers]
    data = mo.data
    n_expect_verts = int(exp['vertex_count'])
    n_expect_frames = int(exp['frame_count'])
    faces = [list(p.vertices) for p in data.polygons]
    report['n_verts_data'] = len(data.vertices)
    report['n_polys_data'] = len(data.polygons)
    report['poly_vertex_counts'] = sorted(set(len(f) for f in faces))
    report['expected_poly_vertex_counts'] = sorted(set(int(c) for c in exp['face_vertex_counts']))

    check('mesh object imported', True, mo.name)
    check('vertex count == expected', len(data.vertices) == n_expect_verts,
          'blender %d vs expected %d' % (len(data.vertices), n_expect_verts))
    check('frame count == expected', report['frame_range'][1] - report['frame_range'][0] + 1 == n_expect_frames,
          'blender range %s vs expected %d samples' % (report['frame_range'], n_expect_frames))
    check('fps == expected', abs(report['scene_fps'] - float(exp['fps'])) < 1e-6,
          'blender %s vs expected %s' % (report['scene_fps'], exp['fps']))
    check('polygon count == expected', len(data.polygons) == len(exp['face_vertex_counts']),
          'blender %d vs expected %d' % (len(data.polygons), len(exp['face_vertex_counts'])))

    # ---- 逐帧逐顶点：Blender 世界坐标 vs expected.frames[i].blender_vertices ----
    per_frame = []
    worst = 0.0
    worst_frame = -1
    for f in range(int(sc.frame_start), int(sc.frame_end) + 1):
        sc.frame_set(f)
        deps = bpy.context.evaluated_depsgraph_get()
        ob = mo.evaluated_get(deps)
        me = ob.to_mesh()
        mw = ob.matrix_world
        world = [tuple(float(c) for c in (mw @ v.co)) for v in me.vertices]
        want = [tuple(float(c) for c in v) for v in exp['frames'][f - int(sc.frame_start)]['blender_vertices']]
        diff = None
        if len(world) == len(want):
            diff = max(max(abs(world[k][a] - want[k][a]) for a in range(3)) for k in range(len(world)))
        # 自动对齐：区分「帧偏一帧」和「顶点错位」
        best = None
        for si in range(n_expect_frames):
            e = [tuple(float(c) for c in v) for v in exp['frames'][si]['blender_vertices']]
            if len(e) != len(world):
                continue
            d = max(max(abs(world[k][a] - e[k][a]) for a in range(3)) for k in range(len(world)))
            if best is None or d < best[1]:
                best = (si, d)
        per_frame.append({'frame': f, 'n_verts_eval': len(world), 'max_abs_diff': diff,
                          'best_match_sample': best[0] if best else None,
                          'best_match_max_abs_diff': best[1] if best else None})
        if diff is not None and diff > worst:
            worst, worst_frame = diff, f
        ob.to_mesh_clear()
    report['per_frame'] = per_frame
    report['max_abs_diff'] = worst
    report['max_abs_diff_frame'] = worst_frame
    check('per-frame per-vertex max error <= tol', worst <= args['tol'],
          'max |dx| = %.3e at frame %d (tol %.1e)' % (worst, worst_frame, args['tol']))
    check('every frame matched the same-index sample',
          all(p['best_match_sample'] == p['frame'] - int(sc.frame_start) for p in per_frame),
          'sample alignment: %s' % [p['best_match_sample'] for p in per_frame])

    # ---- 面绕向 / 法线（plan §11 遗留风险①）----
    # 必须在**求值后的世界坐标网格**上判：mo.data 里那份静态顶点是另一种（y/z 互换、不取负的）
    # 排布，用它会得到相反的结论。这里取 frame_start 的 evaluated mesh，与上面逐帧比对同一个空间。
    sc.frame_set(int(sc.frame_start))
    deps = bpy.context.evaluated_depsgraph_get()
    ob = mo.evaluated_get(deps)
    me = ob.to_mesh()
    mw = ob.matrix_world
    pts = [tuple(float(c) for c in (mw @ v.co)) for v in me.vertices]
    faces_eval = [list(p.vertices) for p in me.polygons]
    normals_eval = [tuple(float(c) for c in p.normal) for p in me.polygons]
    ob.to_mesh_clear()

    centroid = [sum(p[a] for p in pts) / len(pts) for a in range(3)]
    outward = 0
    normal_outward = 0
    dots = []
    for poly, pn in zip(faces_eval, normals_eval):
        poly_pts = [pts[i] for i in poly]
        n = newell_normal(poly_pts)
        fc = [sum(p[a] for p in poly_pts) / len(poly_pts) for a in range(3)]
        d = sum(n[a] * (fc[a] - centroid[a]) for a in range(3))
        dots.append(d)
        if d > 0:
            outward += 1
        if sum(pn[a] * (fc[a] - centroid[a]) for a in range(3)) > 0:
            normal_outward += 1
    vol = signed_volume(pts, faces_eval)
    # exp['abc_face_indices'] = 真正写进 .abc 的顺序（内部约定已逐面反转）。
    written_faces = [exp['abc_face_indices'][i:i + len(f)]
                     for i, f in zip(range(0, len(exp['abc_face_indices']), 4), faces_eval)]
    report['winding'] = {
        'n_faces': len(faces_eval),
        'outward_faces': outward,
        'outward_fraction': outward / float(len(faces_eval)),
        'min_face_dot': min(dots),
        'max_face_dot': max(dots),
        'signed_volume_rhs': vol,
        'blender_polygon_normal_outward_fraction': normal_outward / float(len(faces_eval)),
        # Blender 的 Alembic 导入端会把每个 loop 反转一次（这才是 Alembic 的 CW-from-outside 约定
        # 能被 Blender 读成朝外的原因），所以这里应该是 True。
        'blender_loop_equals_reversed_abc_face_indices': all(
            list(reversed(b)) == o for b, o in zip(faces_eval, written_faces)),
        'sample_pair': {'blender_polygon_0': faces_eval[0], 'abc_face_0': written_faces[0]},
    }
    check('blender loop order == reverse(abc faceIndices) (Alembic CW-from-outside)',
          report['winding']['blender_loop_equals_reversed_abc_face_indices'],
          'blender %s vs abc %s' % (faces_eval[0], written_faces[0]))
    check('closed body is wound outward in Blender (det = -1 mirror handled once)',
          outward == len(faces) and vol > 0,
          'outward %d/%d, signed volume %.6f' % (outward, len(faces), vol))
    check('all face counts match the expected topology',
          sorted(len(f) for f in faces) == sorted(int(c) for c in exp['face_vertex_counts']),
          'blender %s' % sorted(set(len(f) for f in faces)))

    report['checks'] = checks
    json.dump(report, open(args['report'], 'w'), indent=1)

    print('[INFO] abc        : %s' % args['abc'])
    print('[INFO] mesh object: %s (%d verts / %d faces / %d samples @%g fps)'
          % (mo.name, len(data.vertices), len(data.polygons), n_expect_frames, report['scene_fps']))
    print('[INFO] frame range: %s' % report['frame_range'])
    print('[INFO] max |dx|   : %.3e (frame %d, tol %.1e)' % (worst, worst_frame, args['tol']))
    print('[INFO] winding    : outward %d/%d faces, signed volume %.6f'
          % (outward, len(faces), vol))
    failed = [c for c in checks if not c['ok']]
    for c in checks:
        print('[%s] %s: %s' % ('OK' if c['ok'] else 'FAIL', c['name'], c['detail']))
    print('[INFO] report     : %s' % args['report'])
    if failed:
        raise RuntimeError('%d check(s) failed' % len(failed))
    print('[OK] blender abc check: all checks passed')


main()
