# -*- coding: utf-8 -*-
"""
優先1 1-B（簡易EN）：候補方式の検証

候補（シーモ見解 2026-12-10）：C×P3（第一候補）／B×P1／B×P3
- ボード：NORMAL×16（Step 2 相当）＋混在 B1／B2／B3
- スキャン間隔：0.5s（検証仕様書の基準条件）と 0.2s（基準クロック候補、シーモ追加条件）
- EN：最大100・初期100・回復8/s、コスト LIGHT 5／NORMAL 10／HEAVY 20（暫定値）
- 計 3 × 4 × 2 = 24 ラン

スキップ理由の記録順序（実装仕様）：SKIP_EMPTY → SKIP_STATE → SKIP_EN → SKIP_BW
（EN不足と帯域不足が同時の場合は SKIP_EN として記録する）

出力：step1b_summary.csv（チップ種別ごとの起動回数・1チップ平均・EN消費を含む）
"""

import csv
import io
import statistics

from priority1_16slot_proto import Config, run, summary_row, CHIP_TYPES

PATTERNS = [("C", "P3"), ("B", "P1"), ("B", "P3")]
BOARDS = [
    ("NORMAL16", ("NORMAL",) * 16),
    ("B1", tuple("NORMAL" if i % 2 == 0 else None for i in range(16))),
    ("B2", ("HEAVY",) * 4 + ("NORMAL",) * 6 + ("LIGHT",) * 6),
    ("B3", ("HEAVY", "NORMAL", "LIGHT", None) * 4),
]
INTERVALS = [5, 2]

rows = []
for board_name, board in BOARDS:
    for interval in INTERVALS:
        for act, ptr in PATTERNS:
            cfg = Config(en_mode="SIMPLE_EN", activation=act, pointer=ptr,
                         scan_interval_ticks=interval, board=board)
            res = run(cfg)
            row = summary_row(res)
            row["board"] = board_name
            for t in ("HEAVY", "NORMAL", "LIGHT"):
                n_chips = sum(1 for b in board if b == t)
                n_act = sum(n for n, b in zip(res.activations_per_slot, board) if b == t)
                row["act_" + t] = n_act
                row["act_per_chip_" + t] = ("%.2f" % (n_act / n_chips)) if n_chips else ""
                row["en_used_" + t] = n_act * CHIP_TYPES[t][4]
            row["act_zero_chips"] = sum(1 for n, b in zip(res.activations_per_slot, board)
                                        if b is not None and n == 0)
            row["latency_median_s"] = ("%.2f" % (statistics.median(res.latencies) / 10.0)
                                       if res.latencies else "")
            rows.append(row)
            print("done", board_name, cfg.label())

with io.open("step1b_summary.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    for r in rows:
        w.writerow(r)
print("wrote step1b_summary.csv (%d rows)" % len(rows))
