#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""拖动 vs 播放：同一次跑、同一份会话的两臂，一臂是一个播放拍，一臂是一个拖动帧（只记不判）。

两臂量的都是产品自己报的相位账（phases 算子的调用数与毫秒数），按名字取：

* 播放（实时预览）：等 N 个常驻拍过去，一次拍的价钱是那四格之和 —— 世界推进、装配、交接、上传+画。
* 拖动（导出预览）：一次模态拖拽里跟 M 个显示帧，每个显示帧的价钱是它在账上有的那三格（装配、交接、
  上传+画）。它不含求值：拖动那一帧的求值没有自己的相位格（相位表是算子层的读数，加一格要升协议号），
  所以那一半由同一跑里一次空请求的往返对照着看：每个拖动帧的整趟往返也记在读数里。

两臂在同一份会话上、隔着一次 set_preview：播放那一臂要常驻拍真的在走，拖动那一臂要那些拍不掺进来。
绝对读数只记不判：这里没有门槛，也没有与存盘基线的比较。
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT, os.path.join(ROOT, 'tests'), os.path.join(ROOT, 'tools')):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import MODEL, MOTION  # noqa: E402 - 夹具的位置只有那一份
from gui_shell_support import gui_environment  # noqa: E402 - 窗口二进制在哪：只有一份实现

#: 拖的那根骨：这台样机的 1 号骨（支点），手柄与像素都落在它上面
BONE = 1
from control_port_support import (  # noqa: E402 - 起窗口 / 发一条请求只有那一份
    Port,
    ask_the_wire,
    run_code,
)

from door import door_script                                   # noqa: E402 - 开场那两次调用只有一份实现
from registry import bench_item                                # noqa: E402 - 待测项的声明只有那一份

#: 逐字那条只读请求（声明里那一格 command 与它逐字相同）：只读相位那一笔。
PHASES_CODE = "import mmdm\nresult = mmdm.invoke_operator('phases')['data']"
COMMAND = ('{"type": "run_script", "code": "import mmdm\\n'
           'result = mmdm.invoke_operator(\'phases\')[\'data\']"}')

RESIDENT_PHASE = 'real_time_world_advance'
BEAT_PHASES = ('real_time_world_advance', 'viewport_assembly',
               'viewport_beat_hand_over', 'viewport_beat_upload', 'viewport_beat_draw')
DRAG_PHASES = ('viewport_assembly', 'viewport_beat_hand_over', 'viewport_beat_upload', 'viewport_beat_draw')

BEATS = 30
FRAMES = 30
#: 等拍的那一串问法的间隔与上限：端口不接受有人拿满速轰它（问一次就等一会儿，等的还是产品自报的拍数）。
POLL_SECONDS = 0.02
POLL_LIMIT = 4000
REAL_DISPLAY = {'QT_QPA_PLATFORM': 'windows'}

#: 装载：只装模型与动作，**不**移游标 —— 播放那一臂要世界从它会走的地方开始走（一次跳帧之后常驻拍会停，
#: 那是别的一票在管的事，不是这一条读数）。
LOAD = ("import mmdm\n" + door_script(MODEL, MOTION) +
        "mmdm.invoke_operator('select_bone', index=%d)['data']\n"
        "print('loaded')" % BONE)


def calls_of(block, name):
    reading = block.get(name) if isinstance(block, dict) else None
    if not isinstance(reading, dict):
        return -1
    value = reading.get('calls')
    return -1 if isinstance(value, bool) or not isinstance(value, int) else value


def ms_of(block, name):
    reading = block.get(name) if isinstance(block, dict) else None
    if not isinstance(reading, dict):
        return None
    value = reading.get('ms')
    return None if isinstance(value, bool) or not isinstance(value, (int, float)) else float(value)


def delta(before, after):
    cells = {}
    for name in sorted(set(before) | set(after)):
        was = ms_of(before, name)
        now = ms_of(after, name)
        cells[name] = {'calls': calls_of(after, name) - calls_of(before, name),
                       'ms': round((now or 0.0) - (was or 0.0), 6) if (was is not None and now is not None) else None}
    return cells


def per(items, cells, count):
    out = {}
    for name in items:
        cell = cells.get(name) or {}
        ms = cell.get('ms')
        out[name] = {'calls': cell.get('calls'),
                     'ms': ms,
                     'ms_per_item': round(ms / count, 6) if (ms is not None and count) else None}
    return out


def run(port, code):
    return run_code(port.port, 'import mmdm\n' + code)


def phases(port):
    block = ask_the_wire(port.port, json.loads(COMMAND)).get('result')
    return block if isinstance(block, dict) else {}


SCALARS = ('ms_per_beat_total', 'ms_per_frame_total', 'resident_beats_during_the_arm',
           'harness.request_ms_per_frame', 'harness.request_ms_empty',
           'harness.request_ms_per_frame_less_empty')


def total_per_item(arm, count_key):
    cells = [cell.get('ms_per_item') or 0.0 for name, cell in arm.items()
             if name not in SCALARS and name != count_key]
    return round(sum(cells), 6)


def drag_vs_play():
    readings = {}
    with Port(label='bench-drag-vs-play', env=dict(REAL_DISPLAY)) as port:
        if port.port is None:
            raise AssertionError('the window opened no control port at all: %r' % (port.lines[-20:],))
        run(port, LOAD)

        #   空请求的往返：拖动那一臂的整趟往返里减掉它，才是这一帧自己那一半（同一跑、同一条缝）。
        empty = []
        for _ in range(5):
            began = time.perf_counter()
            run(port, "print('x')")
            empty.append((time.perf_counter() - began) * 1000.0)
        empty_ms = round(sum(empty) / float(len(empty)), 6)

        #   臂一：播放。实时预览下等产品自报的拍数自己走过去（等的是那个数，不是钟）。
        run(port, "mmdm.invoke_operator('set_preview', name='real-time')\nprint('x')")
        standing = phases(port)
        start_calls = calls_of(standing, RESIDENT_PHASE)
        polls = 0
        while calls_of(phases(port), RESIDENT_PHASE) - start_calls < BEATS:
            polls += 1
            if polls > POLL_LIMIT:
                raise AssertionError("the resident beat did not walk %d beats in %d polls (it walked %d): the"
                                     " real-time preview is not running"
                                     % (BEATS, polls, calls_of(phases(port), RESIDENT_PHASE) - start_calls))
            time.sleep(POLL_SECONDS)
        played = phases(port)
        beats = calls_of(played, RESIDENT_PHASE) - start_calls
        readings['play'] = per(BEAT_PHASES, delta(standing, played), beats)
        readings['play']['beats'] = beats
        readings['play']['ms_per_beat_total'] = total_per_item(readings['play'], 'beats')
        print('[BENCH] the play arm walked %d beats: %s' % (beats, json.dumps(readings['play'], sort_keys=True)),
              flush=True)

        #   臂二：拖动。导出预览下世界不动，于是那些拍不会掺进这一臂的账里。
        run(port, "mmdm.invoke_operator('set_preview', name='export')\nprint('x')")
        pixel = run(port, "p = mmdm.invoke_operator('pixel_of', bone=%d)['data']\n"
                          "print('PIXEL', p['pixel_x'], p['pixel_y'])" % BONE)
        text = pixel.get('stdout') or ''
        if 'PIXEL' not in text:
            raise AssertionError('the session never reported the pixel of the handle: %r' % (pixel,))
        px, py = [float(value) for value in text.split('PIXEL', 1)[1].split()[:2]]
        run(port, "mmdm.invoke_operator('viewport_key', key='g')\nprint('x')")
        frame_ms = []
        dragging = phases(port)
        for step in range(FRAMES):
            began = time.perf_counter()
            run(port, "mmdm.invoke_operator('gizmo_mouse', phase='move', x=%r, y=%r)\nprint('x')"
                       % (px + float(step), py))
            frame_ms.append((time.perf_counter() - began) * 1000.0)
        dragged = phases(port)
        drag_cells = delta(dragging, dragged)
        readings['drag'] = per(DRAG_PHASES, drag_cells, FRAMES)
        readings['drag']['frames'] = FRAMES
        readings['drag']['ms_per_frame_total'] = total_per_item(readings['drag'], 'frames')
        readings['drag']['harness.request_ms_per_frame'] = round(sum(frame_ms) / float(len(frame_ms)), 6)
        readings['drag']['harness.request_ms_empty'] = empty_ms
        readings['drag']['harness.request_ms_per_frame_less_empty'] = round(
            readings['drag']['harness.request_ms_per_frame'] - empty_ms, 6)
        readings['drag']['resident_beats_during_the_arm'] = drag_cells.get(RESIDENT_PHASE, {}).get('calls')
        run(port, "mmdm.invoke_operator('viewport_key', key='escape')\nprint('x')")
        closed = run(port, "result = mmdm.invoke_operator('state')['data']")
        print('[BENCH] the drag arm drove %d frames: %s' % (FRAMES, json.dumps(readings['drag'], sort_keys=True)),
              flush=True)
    state = closed.get('result') if isinstance(closed.get('result'), dict) else {}

    #   两臂之差：同名的格子各减一遍（只记，不判）。
    difference = {}
    for name in DRAG_PHASES:
        play = (readings['play'].get(name) or {}).get('ms_per_item')
        drag = (readings['drag'].get(name) or {}).get('ms_per_item')
        difference[name] = round(drag - play, 6) if (play is not None and drag is not None) else None
    readings['drag_minus_play_ms_per_item'] = difference
    readings['note.evaluation'] = ('the two arms are compared on the cells they share; a dragged frame pays one'
                                   ' more cost that has no cell of its own - the evaluation with the candidate pose'
                                   ' (the phase table is the operator layer reading, one more cell would bump the'
                                   ' protocol number), so the drag arm reads low by that much. The harness.* cells'
                                   ' are the caller side round trip of one request around one dragged frame: each'
                                   ' such request carries one turn of the embedded interpreter, so those are the'
                                   ' harness, not the drag path')
    #   这一条读数的"耗时"那一格：一次播放拍自己的花费（拖动那一臂的同族数在 drag 那几格里）。
    readings['duration_ms'] = readings['play']['ms_per_beat_total']
    readings['duration_ms.source'] = 'one beat of the resident real-time preview, the four beat phases summed'
    readings['arms'] = ('one window on the real display, one session: arm play waits %d resident'
                        ' beats in the real-time preview; arm drag drives %d dragged frames of one modal drag'
                        ' in the export preview, so no beat joins that arm' % (BEATS, FRAMES))
    for arm in ('play', 'drag'):
        print('[BENCH] %s: %s' % (arm, json.dumps(readings[arm], sort_keys=True)))
    print('[BENCH] drag minus play (ms per item, the cells the two arms share): %s' % (difference,))
    print('[BENCH] one request around a dragged frame: %s ms, an empty one %s ms, per frame %s ms'
          ' (the harness, not the drag path)'
          % (readings['drag']['harness.request_ms_per_frame'], readings['drag']['harness.request_ms_empty'],
             readings['drag']['harness.request_ms_per_frame_less_empty']))
    return {'command': COMMAND,
            'guest_exe': os.path.abspath(gui_environment().exe),
            'preview': 'play: real-time / drag: export',
            'world_frame': "cursor frame %s (the world's own position is not a reading)"
                           % (state or {}).get('frame'),
            'start_frame': str((state or {}).get('start_frame')),
            'readings': readings}


# BENCH-ITEM: drag_vs_play -- one played beat against one dragged frame, the same session in one run, both arms read off the phase account the product keeps itself
BENCH_ITEMS = (
    bench_item('drag_vs_play',
               'ONE window on the real display with the fixture session, and the two arms are one'
               ' process apart: the play arm waits a run of resident beats in the real-time preview (the beats'
               ' the product counts itself) and the drag arm drives a run of dragged frames of one modal drag in'
               ' the export preview, where no beat joins it. Both arms read the same phase account (the phases'
               ' operator, through one request per reading), so the difference of the two is a same-run'
               ' comparison; a drag frame own evaluation has no phase cell (one more cell would bump the'
               ' control port protocol number), so the caller side round trip of a whole drag request - and of'
               ' an empty request beside it - is recorded as well. Nothing is judged here: an'
               ' absolute reading is the reader to place, and the machine mood is in the numbers',
               '{"type": "run_script", "code": "import mmdm\\n'
               'result = mmdm.invoke_operator(\'phases\')[\'data\']"}',
               drag_vs_play),
)


def run_item(name):
    for entry in BENCH_ITEMS:
        if entry['name'] == name:
            return entry['run']()
    raise KeyError('this module declares no item named %r (it declares %s)'
                   % (name, ', '.join(entry['name'] for entry in BENCH_ITEMS)))


if __name__ == '__main__':
    print('[BENCH-ITEM-LOCAL] %s' % json.dumps(run_item(BENCH_ITEMS[0]['name']), ensure_ascii=False,
                                                sort_keys=True))
