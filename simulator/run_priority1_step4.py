# -*- coding: utf-8 -*-
"""
優先1 Step 4：混在ボードでの確認（1-A、6パターンすべて）

- B1：奇数スロット NORMAL / 偶数スロット EMPTY（8チップ）
- B2：01〜04 HEAVY、05〜10 NORMAL、11〜16 LIGHT
- B3：HEAVY / NORMAL / LIGHT / EMPTY の周期配置
- スキャン間隔：0.5s（検証仕様書の基準条件）と 0.2s（Step 3 の基準クロック候補の補足確認）
- 計 3 × 2 × 6 = 36 ラン

出力：step4_summary.csv（チップ種別ごとの起動回数を含む）
"""

import csv
import io
import statistics

from priority1_16slot_proto import Config, run, summary_row

PATTERNS = [("A", "P1"), ("A", "P3"), ("B", "P1"), ("B", "P3"), ("C", "P1"), ("C", "P3")]
BOARDS = [
    ("B1", tuple("NORMAL" if i % 2 == 0 else None for i in range(16))),
    ("B2", ("HEAVY",) * 4 + ("NORMAL",) * 6 + ("LIGHT",) * 6),
    ("B3", ("HEAVY", "NORMAL", "LIGHT", None) * 4),
]
INTERVALS = [5, 2]   # 0.5s（基準）/ 0.2s（補足）

rows = []
for board_name, board in BOARDS:
    for interval in INTERVALS:
        for act, ptr in PATTERNS:
            cfg = Config(en_mode="UNLIMITED", activation=act, pointer=ptr,
                         scan_interval_ticks=interval, board=board)
            res = run(cfg)
            row = summary_row(res)
            row["board"] = board_name
            for t in ("HEAVY", "NORMAL", "LIGHT"):
                row["act_" + t] = sum(n for n, b in zip(res.activations_per_slot, board) if b == t)
            row["act_zero_chips"] = sum(1 for n, b in zip(res.activations_per_slot, board)
                                        if b is not None and n == 0)
            row["latency_median_s"] = ("%.2f" % (statistics.median(res.latencies) / 10.0)
                                       if res.latencies else "")
            rows.append(row)
            print("done", board_name, cfg.label())

with io.open("step4_summary.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    for r in rows:
        w.writerow(r)
print("wrote step4_summary.csv (%d rows)" % len(rows))
