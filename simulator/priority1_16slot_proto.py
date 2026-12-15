# -*- coding: utf-8 -*-
"""
PULSE//CIRCUIT 優先1：16チップエンジン検証プロトタイプ

仕様：docs/specification/SPEC_PRIORITY1_VERIFICATION_DRAFT_20261205.md（検証仕様書 v0.4 Draft）
正本：戦闘システム全体仕様書 v0.4 §12-2

- 16スロットの評価・起動・実行・ポインタの基本挙動をダミーチップで検証する
- Phase 1 の既存シミュレーター（phase1_sim.py）とは無関係の新規コード。そちらは変更しない
- 時間は 0.1 秒 = 1 ティックの整数で管理する（浮動小数点の誤差を避けるため）
- EN は 0.1 単位の整数で管理する（最大1000 = 100.0）
- 乱数要素はなく、同一設定ではイベントログが完全一致する（決定論）
"""

from dataclasses import dataclass, field

# ---------------------------------------------------------------- 定数

TICKS_TOTAL = 300          # 30.0 秒（t=0.1 .. 30.0 の300ティック）
SLOTS = 16

EN_MAX = 1000              # 100.0
EN_INIT = 1000
EN_REGEN_PER_TICK = 8      # 0.8 / 0.1秒 = 8.0 / 秒

# ダミーチップ定義（時間はティック数、ENコストは0.1単位）
CHIP_TYPES = {
    #          start exec cd   bw  en_cost
    "LIGHT":  (1,    2,   10,  1,  50),    # 0.1s / 0.2s / 1.0s, bw1, EN 5
    "NORMAL": (2,    5,   20,  2,  100),   # 0.2s / 0.5s / 2.0s, bw2, EN 10
    "HEAVY":  (4,    10,  35,  3,  200),   # 0.4s / 1.0s / 3.5s, bw3, EN 20
}

IDLE, STARTING, EXECUTING, COOLDOWN = "IDLE", "STARTING", "EXECUTING", "COOLDOWN"


@dataclass
class Config:
    en_mode: str = "UNLIMITED"        # UNLIMITED = 1-A / SIMPLE_EN = 1-B
    activation: str = "A"             # A / B / C
    pointer: str = "P1"               # P1 / P3
    scan_interval_ticks: int = 5      # 0.5s（2=0.2s, 5=0.5s, 10=1.0s）
    max_bw: int = 3
    board: tuple = ("NORMAL",) * SLOTS   # 各スロットのチップ種別（None = EMPTY）
    # 優先2 Step A 拡張（2026-12-16）：ENコストと回復量を設定可能化。
    # 既定値は優先1と同一で、既存の検証結果・テストには影響しない
    en_costs: object = None              # dict: 種別 -> ENコスト（0.1単位）。None = CHIP_TYPES の値
    en_regen_per_tick: int = EN_REGEN_PER_TICK   # 0.1秒あたりのEN回復（0.1単位）
    # 優先2 Step B 拡張（2026-12-16）：帯域コストを設定可能化。既定値は現行1/2/3
    bw_costs: object = None              # dict: 種別 -> 帯域コスト。None = CHIP_TYPES の値

    def label(self):
        en = "1-A" if self.en_mode == "UNLIMITED" else "1-B"
        return "%s_%s_%s_scan%d" % (en, self.activation, self.pointer,
                                   self.scan_interval_ticks)


@dataclass
class Chip:
    kind: str                      # LIGHT / NORMAL / HEAVY
    state: str = IDLE
    state_end_tick: int = -1       # 現在の状態が完了するティック
    state_enter_tick: int = 0      # 現在の状態に入ったティック
    eligible_since: object = 0     # latency計測開始ティック（None = 未計測）


@dataclass
class Result:
    config: Config
    log: list = field(default_factory=list)          # イベントログ（dict の列）
    scan_count: int = 0
    evaluation_count: int = 0
    slot_visit_count: list = field(default_factory=lambda: [0] * SLOTS)
    activations_per_slot: list = field(default_factory=lambda: [0] * SLOTS)
    activation_times: list = field(default_factory=list)   # 起動ティックの列
    start_count: int = 0
    completion_count: int = 0
    busy_duration: list = field(default_factory=lambda: [0] * SLOTS)      # ティック数
    cooldown_duration: list = field(default_factory=lambda: [0] * SLOTS)  # ティック数
    active_samples: list = field(default_factory=list)  # ティックごとの EXECUTING 数
    latencies: list = field(default_factory=list)       # 完了した latency（ティック数）
    latency_cancelled_count: int = 0
    latency_pending_count: int = 0
    lap_count: int = 0
    lap_durations: list = field(default_factory=list)   # lap_time（ティック数）
    skip_state: dict = field(default_factory=lambda: {STARTING: 0, EXECUTING: 0, COOLDOWN: 0})
    skip_en: int = 0
    skip_bw: int = 0
    bw_used_total: int = 0   # 全スキャンで実際に消費した帯域予算の合計（Step B）
    skip_empty: int = 0
    idle_scan_count: int = 0
    end_state_count: dict = field(default_factory=dict)
    en_min: object = None
    en_overflow: int = 0
    en_final: object = None


# ---------------------------------------------------------------- 本体

def run(cfg: Config) -> Result:
    res = Result(config=cfg)
    simple_en = (cfg.en_mode == "SIMPLE_EN")
    en = EN_INIT

    def cost_of(kind):
        if cfg.en_costs is not None:
            return cfg.en_costs[kind]
        return CHIP_TYPES[kind][4]

    def bw_of(kind):
        if cfg.bw_costs is not None:
            return cfg.bw_costs[kind]
        return CHIP_TYPES[kind][3]

    chips = []
    for kind in cfg.board:
        if kind is None:
            chips.append(None)
        else:
            # 初期状態：全チップ IDLE かつ EN は満タンなので t=0 から計測開始
            chips.append(Chip(kind=kind, eligible_since=0))

    pointer_u = 1                    # P3 用の通算ポインタ位置（1始まり、折り返しを数えるため）
    scan_id = 0
    first_scan_tick = cfg.scan_interval_ticks
    last_lap_tick = None

    def log(tick, event, scan=None, slot=None, kind=None, result=None,
            frm=None, to=None, bw_left=None, ptr_before=None, ptr_after=None):
        res.log.append({
            "time": "%.1f" % (tick / 10.0),
            "event": event,
            "scan_id": "" if scan is None else scan,
            "slot": "" if slot is None else "%02d" % (slot + 1),
            "chip_type": "" if kind is None else kind,
            "result": "" if result is None else result,
            "from_state": "" if frm is None else frm,
            "to_state": "" if to is None else to,
            "en": "" if not simple_en else "%.1f" % (en / 10.0),
            "bw_left": "" if bw_left is None else bw_left,
            "ptr_before": "" if ptr_before is None else "%02d" % ptr_before,
            "ptr_after": "" if ptr_after is None else "%02d" % ptr_after,
        })

    for tick in range(1, TICKS_TOTAL + 1):
        # --- 1. EN回復（1-Bのみ。t=0.1 から300回） ---
        if simple_en:
            add = min(EN_MAX - en, cfg.en_regen_per_tick)
            res.en_overflow += cfg.en_regen_per_tick - add
            en += add
            # 回復でコスト以上になった IDLE チップは計測を開始する
            for ch in chips:
                if ch is not None and ch.state == IDLE and ch.eligible_since is None:
                    if en >= cost_of(ch.kind):
                        ch.eligible_since = tick

        # --- 2〜4. 状態完了（起動完了 → 効果完了 → CD完了の順） ---
        for frm, to in ((STARTING, EXECUTING), (EXECUTING, COOLDOWN), (COOLDOWN, IDLE)):
            for i, ch in enumerate(chips):
                if ch is None or ch.state != frm or ch.state_end_tick != tick:
                    continue
                dur = tick - ch.state_enter_tick
                if frm in (STARTING, EXECUTING):
                    res.busy_duration[i] += dur
                else:
                    res.cooldown_duration[i] += dur
                if frm == EXECUTING:
                    res.completion_count += 1
                ch.state = to
                ch.state_enter_tick = tick
                start_t, exec_t, cd_t, _bw, _cost = CHIP_TYPES[ch.kind]
                if to == EXECUTING:
                    ch.state_end_tick = tick + exec_t
                elif to == COOLDOWN:
                    ch.state_end_tick = tick + cd_t
                else:  # IDLE に戻った
                    ch.state_end_tick = -1
                    if (not simple_en) or en >= cost_of(ch.kind):
                        ch.eligible_since = tick
                    else:
                        ch.eligible_since = None
                log(tick, "STATE_CHANGE", slot=i, kind=ch.kind, frm=frm, to=to)

        # active_chip_count のサンプリング（状態更新完了後・CPU評価直前）
        res.active_samples.append(sum(1 for ch in chips
                                      if ch is not None and ch.state == EXECUTING))

        # --- 5. CPU評価スキャン ---
        if tick % cfg.scan_interval_ticks == 0:
            scan_id += 1
            res.scan_count += 1
            if cfg.pointer == "P1":
                start_u = 1
            else:
                start_u = pointer_u
            ptr_before_slot = (start_u - 1) % SLOTS + 1
            bw_left = cfg.max_bw
            activations_this_scan = 0
            last_act_u = None
            log(tick, "SCAN_START", scan=scan_id, ptr_before=ptr_before_slot)

            for offset in range(SLOTS):
                u = start_u + offset
                i = (u - 1) % SLOTS
                res.evaluation_count += 1
                res.slot_visit_count[i] += 1
                kind = cfg.board[i]
                if kind is None:
                    res.skip_empty += 1
                    log(tick, "EVAL", scan=scan_id, slot=i, result="SKIP_EMPTY",
                        bw_left=(bw_left if cfg.activation == "C" else None))
                    continue
                ch = chips[i]
                _s, _e, _c, _default_bw, _default_cost = CHIP_TYPES[kind]
                bw = bw_of(kind)
                cost = cost_of(kind)
                if ch.state != IDLE:
                    res.skip_state[ch.state] += 1
                    log(tick, "EVAL", scan=scan_id, slot=i, kind=kind,
                        result="SKIP_STATE_" + ch.state,
                        bw_left=(bw_left if cfg.activation == "C" else None))
                    continue
                if simple_en and en < cost:
                    res.skip_en += 1
                    log(tick, "EVAL", scan=scan_id, slot=i, kind=kind, result="SKIP_EN",
                        bw_left=(bw_left if cfg.activation == "C" else None))
                    continue
                if cfg.activation == "C" and bw > bw_left:
                    res.skip_bw += 1
                    log(tick, "EVAL", scan=scan_id, slot=i, kind=kind, result="SKIP_BW",
                        bw_left=bw_left)
                    continue
                # 起動
                if simple_en:
                    en -= cost
                bw_left -= bw
                activations_this_scan += 1
                last_act_u = u
                res.start_count += 1
                res.activations_per_slot[i] += 1
                res.activation_times.append(tick)
                if ch.eligible_since is not None:
                    res.latencies.append(tick - ch.eligible_since)
                ch.eligible_since = None
                ch.state = STARTING
                ch.state_enter_tick = tick
                ch.state_end_tick = tick + CHIP_TYPES[kind][0]
                log(tick, "EVAL", scan=scan_id, slot=i, kind=kind, result="ACTIVATE",
                    bw_left=(bw_left if cfg.activation == "C" else None))
                log(tick, "STATE_CHANGE", scan=scan_id, slot=i, kind=kind,
                    frm=IDLE, to=STARTING)
                if cfg.activation == "A":
                    break

            if activations_this_scan == 0:
                res.idle_scan_count += 1
            res.bw_used_total += cfg.max_bw - bw_left

            # ポインタ更新（P3：評価順で最後に起動したスロットの次）
            if cfg.pointer == "P3" and last_act_u is not None:
                new_u = last_act_u + 1
                laps_before = (pointer_u - 1) // SLOTS
                laps_after = (new_u - 1) // SLOTS
                if laps_after > laps_before:
                    res.lap_count += laps_after - laps_before
                    base = first_scan_tick if last_lap_tick is None else last_lap_tick
                    res.lap_durations.append(tick - base)
                    last_lap_tick = tick
                pointer_u = new_u
            ptr_after_slot = ((pointer_u - 1) % SLOTS + 1) if cfg.pointer == "P3" else 1
            log(tick, "SCAN_END", scan=scan_id, ptr_after=ptr_after_slot)

            # EN不足による latency 計測キャンセル（消費はスキャン内でのみ起きる）
            if simple_en:
                for ch in chips:
                    if (ch is not None and ch.state == IDLE
                            and ch.eligible_since is not None
                            and en < cost_of(ch.kind)):
                        ch.eligible_since = None
                        res.latency_cancelled_count += 1

        if simple_en:
            res.en_min = en if res.en_min is None else min(res.en_min, en)

    # --- 終了時集計（t=30.0 で打ち切り） ---
    for i, ch in enumerate(chips):
        if ch is None:
            continue
        res.end_state_count[ch.state] = res.end_state_count.get(ch.state, 0) + 1
        if ch.state in (STARTING, EXECUTING):
            res.busy_duration[i] += TICKS_TOTAL - ch.state_enter_tick
        elif ch.state == COOLDOWN:
            res.cooldown_duration[i] += TICKS_TOTAL - ch.state_enter_tick
        if ch.state == IDLE and ch.eligible_since is not None:
            res.latency_pending_count += 1
    if simple_en:
        res.en_final = en
    return res


# ---------------------------------------------------------------- 集計

def summary_row(res: Result) -> dict:
    cfg = res.config
    total_act = res.start_count
    if len(res.activation_times) >= 2:
        gaps = [b - a for a, b in zip(res.activation_times, res.activation_times[1:])]
        avg_gap = "%.2f" % (sum(gaps) / len(gaps) / 10.0)
    else:
        avg_gap = ""
    if res.latencies:
        lat_avg = "%.2f" % (sum(res.latencies) / len(res.latencies) / 10.0)
        lat_max = "%.1f" % (max(res.latencies) / 10.0)
    else:
        lat_avg = lat_max = ""
    row = {
        "label": cfg.label(),
        "en_mode": cfg.en_mode,
        "activation": cfg.activation,
        "pointer": cfg.pointer,
        "scan_interval_s": "%.1f" % (cfg.scan_interval_ticks / 10.0),
        "scan_count": res.scan_count,
        "evaluation_count": res.evaluation_count,
        "total_activations": total_act,
        "avg_activation_interval_s": avg_gap,
        "completion_count": res.completion_count,
        "active_avg": "%.2f" % (sum(res.active_samples) / len(res.active_samples)),
        "active_max": max(res.active_samples),
        "busy_duration_total_s": "%.1f" % (sum(res.busy_duration) / 10.0),
        "cooldown_duration_total_s": "%.1f" % (sum(res.cooldown_duration) / 10.0),
        "latency_avg_s": lat_avg,
        "latency_max_s": lat_max,
        "latency_completed": len(res.latencies),
        "latency_cancelled": res.latency_cancelled_count,
        "latency_pending": res.latency_pending_count,
        "lap_count": res.lap_count if cfg.pointer == "P3" else "",
        "lap_time_avg_s": ("%.2f" % (sum(res.lap_durations) / len(res.lap_durations) / 10.0)
                           if res.lap_durations else ""),
        "skip_state_starting": res.skip_state[STARTING],
        "skip_state_executing": res.skip_state[EXECUTING],
        "skip_state_cooldown": res.skip_state[COOLDOWN],
        "skip_en": res.skip_en,
        "skip_bw": res.skip_bw,
        "skip_empty": res.skip_empty,
        "idle_scan_rate": "%.3f" % (res.idle_scan_count / res.scan_count),
        "end_state": ";".join("%s:%d" % (k, v) for k, v in sorted(res.end_state_count.items())),
        "en_min": "" if res.en_min is None else "%.1f" % (res.en_min / 10.0),
        "en_overflow": "" if cfg.en_mode == "UNLIMITED" else "%.1f" % (res.en_overflow / 10.0),
        "slot_activations": "/".join(str(x) for x in res.activations_per_slot),
        "slot_visits": "/".join(str(x) for x in res.slot_visit_count),
    }
    return row


def log_to_csv(res: Result) -> str:
    cols = ["time", "event", "scan_id", "slot", "chip_type", "result",
            "from_state", "to_state", "en", "bw_left", "ptr_before", "ptr_after"]
    lines = [",".join(cols)]
    for r in res.log:
        lines.append(",".join(str(r[c]) for c in cols))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import sys
    # 簡易実行：引数なしでは Step 1 の A×P1 を1本だけ回して要約を表示する
    cfg = Config()
    if len(sys.argv) > 1:
        cfg.activation = sys.argv[1]
    if len(sys.argv) > 2:
        cfg.pointer = sys.argv[2]
    r = run(cfg)
    for k, v in summary_row(r).items():
        print("%s = %s" % (k, v))
