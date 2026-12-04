from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Literal


FIXED_DT: float = 0.1
FIXED_SCAN_INTERVAL: float = 0.5


class ChipType(str, Enum):
    RADAR = "レーダー"
    ANALYZE = "解析"
    PULSE = "パルス"
    SHIELD = "シールド"


class ConditionType(str, Enum):
    ALWAYS = "常時"
    NOT_CAPTURED = "敵を未捕捉"
    CAPTURED = "敵を捕捉中"
    CAPTURED_AND_ANALYZE_UNDER_100 = "敵を捕捉中 かつ 解析度100%未満"
    ANALYZE_100 = "解析完了（100%）"
    EN_GTE_40 = "EN残量 >= 40"
    EN_GTE_50 = "EN残量 >= 50"
    RECENT_HIT = "直近被弾あり（1.0s以内）"


@dataclass(frozen=True)
class ChipSpec:
    chip_type: ChipType
    en_cost: int
    exec_time: float
    cooldown: float


CHIP_SPECS: dict[ChipType, ChipSpec] = {
    ChipType.RADAR: ChipSpec(ChipType.RADAR, en_cost=10, exec_time=0.4, cooldown=2.0),
    ChipType.ANALYZE: ChipSpec(ChipType.ANALYZE, en_cost=15, exec_time=0.6, cooldown=2.0),
    ChipType.PULSE: ChipSpec(ChipType.PULSE, en_cost=20, exec_time=0.5, cooldown=2.0),
    ChipType.SHIELD: ChipSpec(ChipType.SHIELD, en_cost=15, exec_time=0.3, cooldown=4.0),
}

# --- 実験用スイッチ（Phase 2 シールド／タイムアップ実験ブランチ専用） ---
EXP_SHARED_SHIELD_CD = False   # True: シールド起動時に自軍の全シールドスロットへCD
EXP_TIMEOUT_RULE = "A0"        # A0:現行 / A1:残HP->与ダメ->吸収 / A2:残HP+吸収の実効スコア
EXP_SHIELD_VALUE = None        # None:既定25 / 数値: シールド耐久の上書き
EXP_SHIELD_LOCK = 0.0          # >0: シールド消滅後、その秒数は自軍の全シールドが展開不可（共通ロック）
EXP_SHIELD_MAX1 = False        # True: シールドは最初に起動した1スロットのみ使用可（搭載制限の近似）


@dataclass(frozen=True)
class SlotConfig:
    slot_no: int
    chip_type: ChipType
    condition: ConditionType


@dataclass(frozen=True)
class BuildConfig:
    name: str
    slots: tuple[SlotConfig, ...]

    def __post_init__(self) -> None:
        # リストで渡されてもtupleに変換して不変化する
        object.__setattr__(self, "slots", tuple(self.slots))

        if not self.slots:
            raise ValueError(f"[{self.name}] スロットが1つも設定されていません。")

        nos = [s.slot_no for s in self.slots]

        if len(nos) != len(set(nos)):
            raise ValueError(f"[{self.name}] スロット番号が重複しています: {nos}")

        expected = list(range(1, len(nos) + 1))

        if sorted(nos) != expected:
            raise ValueError(
                f"[{self.name}] スロット番号は 1..{len(nos)} の連番にしてください: {sorted(nos)}"
            )


@dataclass
class ActiveExecution:
    slot_no: int
    chip_type: ChipType
    remaining_time: float
    reserved_multiplier: float = 1.0
    reserved_tags: list[str] = field(default_factory=list)


@dataclass
class SkipEvent:
    time_sec: float
    reason: str


@dataclass
class SlotRuntime:
    config: SlotConfig
    cd_remaining: float = 0.0
    is_running: bool = False
    run_count: int = 0
    skip_reasons: dict[str, int] = field(default_factory=dict)
    skip_history: list[SkipEvent] = field(default_factory=list)

    def record_skip(self, time_sec: float, reason: str) -> None:
        self.skip_reasons[reason] = self.skip_reasons.get(reason, 0) + 1
        self.skip_history.append(SkipEvent(time_sec=time_sec, reason=reason))


@dataclass
class CombatantState:
    side: str
    build_name: str
    hp: float = 100.0
    max_hp: float = 100.0
    en: float = 100.0
    max_en: float = 100.0
    en_regen_per_sec: float = 8.0

    # 対相手情報
    captured_remaining: float = 0.0
    capture_duration: float = 5.0
    analyze_progress: int = 0  # 0..100

    # 自軍防御・被弾管理
    shield_value: float = 0.0
    shield_remaining: float = 0.0
    shield_duration: float = 3.0
    shield_base_value: float = 25.0
    recent_hit_timer: float = 0.0  # > 0 なら直近1.0s以内に被弾

    # 統計・実行管理（damage_dealt はシールドを突破して与えたHPダメージ）
    damage_dealt: float = 0.0
    shield_absorbed: float = 0.0
    shield_deploys: int = 0
    pulse_fires: int = 0
    en_consumed: float = 0.0
    shield_uptime: float = 0.0
    shield_gap: float = 0.0
    en_by_chip: dict = field(default_factory=dict)
    analyze_reached: int = 0
    analyze_consumed: int = 0
    shield_lock_remaining: float = 0.0
    shield_slots_used: set = field(default_factory=set)
    pulses_through: int = 0
    scan_count: int = 0
    analyze_events: list = field(default_factory=list)
    analyze_pending: object = None
    slots: list[SlotRuntime] = field(default_factory=list)
    slot_by_no: dict[int, SlotRuntime] = field(default_factory=dict)
    active_executions: list[ActiveExecution] = field(default_factory=list)

    @property
    def is_captured(self) -> bool:
        return self.captured_remaining > 0.0

    @property
    def is_shield_active(self) -> bool:
        return self.shield_remaining > 0.0 and self.shield_value > 0.0

    @property
    def is_shield_pending(self) -> bool:
        return any(exe.chip_type == ChipType.SHIELD for exe in self.active_executions)


@dataclass
class PendingHit:
    attacker: CombatantState
    defender: CombatantState
    raw_damage: float
    label: str


@dataclass
class TimelineSample:
    time_sec: float
    a_hp: float
    a_en: float
    a_analyze: int
    b_hp: float
    b_en: float
    b_analyze: int


@dataclass
class BattleResult:
    winner: Literal["A", "B", "DRAW"]
    reason: str
    duration_sec: float
    state_a: CombatantState
    state_b: CombatantState
    logs: list[str]
    timeline: list[TimelineSample]


def create_presets() -> dict[str, BuildConfig]:
    return {
        "速攻型": BuildConfig(
            name="速攻型",
            slots=(
                SlotConfig(1, ChipType.PULSE, ConditionType.ALWAYS),
                SlotConfig(2, ChipType.PULSE, ConditionType.EN_GTE_40),
                SlotConfig(3, ChipType.SHIELD, ConditionType.RECENT_HIT),
                SlotConfig(4, ChipType.RADAR, ConditionType.NOT_CAPTURED),
            ),
        ),
        "精密型": BuildConfig(
            name="精密型",
            slots=(
                SlotConfig(1, ChipType.PULSE, ConditionType.ANALYZE_100),
                SlotConfig(2, ChipType.RADAR, ConditionType.NOT_CAPTURED),
                SlotConfig(3, ChipType.ANALYZE, ConditionType.CAPTURED_AND_ANALYZE_UNDER_100),
                SlotConfig(4, ChipType.SHIELD, ConditionType.RECENT_HIT),
            ),
        ),
        "防御型": BuildConfig(
            name="防御型",
            slots=(
                SlotConfig(1, ChipType.SHIELD, ConditionType.RECENT_HIT),
                SlotConfig(2, ChipType.RADAR, ConditionType.NOT_CAPTURED),
                SlotConfig(3, ChipType.PULSE, ConditionType.EN_GTE_50),
                SlotConfig(4, ChipType.ANALYZE, ConditionType.CAPTURED_AND_ANALYZE_UNDER_100),
            ),
        ),
        "標準型": BuildConfig(
            name="標準型",
            slots=(
                SlotConfig(1, ChipType.RADAR, ConditionType.NOT_CAPTURED),
                SlotConfig(2, ChipType.ANALYZE, ConditionType.CAPTURED_AND_ANALYZE_UNDER_100),
                SlotConfig(3, ChipType.PULSE, ConditionType.ALWAYS),
                SlotConfig(4, ChipType.SHIELD, ConditionType.RECENT_HIT),
            ),
        ),
    }


def _init_combatant(side: str, build: BuildConfig, initial_hp: float = 100.0) -> CombatantState:
    ordered = [SlotRuntime(config=s) for s in sorted(build.slots, key=lambda x: x.slot_no)]
    by_no = {rt.config.slot_no: rt for rt in ordered}
    return CombatantState(
        side=side,
        build_name=build.name,
        hp=initial_hp,
        max_hp=100.0,
        slots=ordered,
        slot_by_no=by_no,
    )


def _check_condition(cond: ConditionType, self_s: CombatantState) -> str | None:
    if cond == ConditionType.ALWAYS:
        return None
    if cond == ConditionType.NOT_CAPTURED:
        return None if not self_s.is_captured else "条件未達:既に捕捉中"
    if cond == ConditionType.CAPTURED:
        return None if self_s.is_captured else "条件未達:未捕捉"
    if cond == ConditionType.CAPTURED_AND_ANALYZE_UNDER_100:
        if not self_s.is_captured:
            return "条件未達:未捕捉"
        if self_s.analyze_progress >= 100:
            return "条件未達:解析100%到達済み"
        return None
    if cond == ConditionType.ANALYZE_100:
        return None if self_s.analyze_progress >= 100 else f"条件未達:解析度{self_s.analyze_progress}%"
    if cond == ConditionType.EN_GTE_40:
        return None if self_s.en >= 40.0 else f"条件未達:EN<40(残{self_s.en:.1f})"
    if cond == ConditionType.EN_GTE_50:
        return None if self_s.en >= 50.0 else f"条件未達:EN<50(残{self_s.en:.1f})"
    if cond == ConditionType.RECENT_HIT:
        return None if self_s.recent_hit_timer > 0.0 else "条件未達:直近被弾なし"
    return "条件未達:不明条件"


def _apply_regen_and_timers(s: CombatantState, dt: float, logs: list[str], t_str: str) -> None:
    s.en = min(s.max_en, round(s.en + s.en_regen_per_sec * dt, 4))

    for slot in s.slots:
        if slot.cd_remaining > 0.0:
            slot.cd_remaining = max(0.0, round(slot.cd_remaining - dt, 4))
    if s.recent_hit_timer > 0.0:
        s.recent_hit_timer = max(0.0, round(s.recent_hit_timer - dt, 4))

    if s.captured_remaining > 0.0:
        s.captured_remaining = max(0.0, round(s.captured_remaining - dt, 4))
        if s.captured_remaining == 0.0:
            if s.analyze_progress > 0:
                logs.append(f"{t_str} | {s.side}({s.build_name}) | 捕捉切れ | 解析度が0%にリセット")
            if s.analyze_pending is not None and s.analyze_progress >= 100:
                s.analyze_events.append({**s.analyze_pending, "outcome": "捕捉切れで浪費", "wait": None})
                s.analyze_pending = None
            s.analyze_progress = 0

    if s.shield_lock_remaining > 0.0:
        s.shield_lock_remaining = max(0.0, round(s.shield_lock_remaining - dt, 4))
    if s.shield_remaining > 0.0:
        s.shield_remaining = max(0.0, round(s.shield_remaining - dt, 4))
        if s.shield_remaining == 0.0:
            if s.shield_value > 0.0 and EXP_SHIELD_LOCK > 0.0:
                s.shield_lock_remaining = EXP_SHIELD_LOCK
            s.shield_value = 0.0


def _complete_executions(
    attacker: CombatantState,
    defender: CombatantState,
    dt: float,
    pending_hits: list[PendingHit],
    logs: list[str],
    t_str: str,
) -> None:
    still_running: list[ActiveExecution] = []
    for exe in attacker.active_executions:
        exe.remaining_time = round(exe.remaining_time - dt, 4)
        if exe.remaining_time > 0.0:
            still_running.append(exe)
            continue

        slot_rt = attacker.slot_by_no[exe.slot_no]
        slot_rt.is_running = False

        if exe.chip_type == ChipType.RADAR:
            attacker.captured_remaining = attacker.capture_duration
            logs.append(
                f"{t_str} | {attacker.side}({attacker.build_name}) | S{exe.slot_no}レーダー | "
                f"完了:敵を捕捉(有効{attacker.capture_duration:.1f}s)"
            )
        elif exe.chip_type == ChipType.ANALYZE:
            if attacker.is_captured:
                before = attacker.analyze_progress
                attacker.analyze_progress = min(100, attacker.analyze_progress + 50)
                if before < 100 and attacker.analyze_progress >= 100:
                    attacker.analyze_reached += 1
                    attacker.analyze_pending = {"scan": attacker.scan_count, "acts": []}
                status = (
                    "解析完了(100%)"
                    if attacker.analyze_progress >= 100
                    else f"解析度{attacker.analyze_progress}%"
                )
                logs.append(
                    f"{t_str} | {attacker.side}({attacker.build_name}) | S{exe.slot_no}解析 | "
                    f"完了:{before}%->{status}"
                )
            else:
                logs.append(
                    f"{t_str} | {attacker.side}({attacker.build_name}) | S{exe.slot_no}解析 | "
                    f"不発:完了時に捕捉切れ"
                )
        elif exe.chip_type == ChipType.SHIELD:
            attacker.shield_deploys += 1
            attacker.shield_value = attacker.shield_base_value
            attacker.shield_remaining = attacker.shield_duration
            logs.append(
                f"{t_str} | {attacker.side}({attacker.build_name}) | S{exe.slot_no}シールド | "
                f"完了:シールド{attacker.shield_value:.0f}展開(持続{attacker.shield_duration:.1f}s)"
            )
        elif exe.chip_type == ChipType.PULSE:
            attacker.pulse_fires += 1
            base_dmg = 15.0
            dmg = round(base_dmg * exe.reserved_multiplier, 2)
            tag_str = f"[{'+'.join(exe.reserved_tags)}]" if exe.reserved_tags else "[通常1.0x]"
            pending_hits.append(
                PendingHit(
                    attacker=attacker,
                    defender=defender,
                    raw_damage=dmg,
                    label=f"S{exe.slot_no}パルス{tag_str}",
                )
            )

    attacker.active_executions = still_running


def _allocate_shield_absorbs(
    hits: list[PendingHit],
    total_absorbed: float,
) -> list[float]:
    """各ヒットのraw_damage以下に収め、シールド吸収量を比例配分する。"""
    if not hits or total_absorbed <= 0.0:
        return [0.0 for _ in hits]

    total_raw = sum(max(0.0, h.raw_damage) for h in hits)

    if total_raw <= 0.0:
        return [0.0 for _ in hits]

    cap_total = min(max(0.0, total_absorbed), total_raw)

    allocated: list[float] = []
    remaining_pool = cap_total

    for idx, hit in enumerate(hits):
        max_for_hit = max(0.0, hit.raw_damage)

        if idx == len(hits) - 1:
            # 最後の攻撃に残量を割り当てる
            abs_i = min(max_for_hit, remaining_pool)
        else:
            share = cap_total * (max_for_hit / total_raw)
            abs_i = min(max_for_hit, remaining_pool, share)

        allocated.append(abs_i)
        remaining_pool = max(0.0, remaining_pool - abs_i)

    return allocated


def _resolve_hits(
    pending_hits: list[PendingHit],
    logs: list[str],
    t_str: str,
) -> list[tuple[PendingHit, float, float]]:
    """同一時刻の着弾をまとめて処理し、シールド吸収を公平に配分する。"""
    details: list[tuple[PendingHit, float, float]] = []
    if not pending_hits:
        return details

    by_defender: dict[int, list[PendingHit]] = {}
    for hit in pending_hits:
        by_defender.setdefault(id(hit.defender), []).append(hit)

    for hits in by_defender.values():
        defender = hits[0].defender
        total_raw = round(sum(h.raw_damage for h in hits), 4)
        available_shield = defender.shield_value if defender.is_shield_active else 0.0
        total_absorbed = min(available_shield, total_raw)

        allocated_absorbs = _allocate_shield_absorbs(hits, total_absorbed)
        actual_absorbed = sum(allocated_absorbs)

        if available_shield > 0.0 and actual_absorbed > 0.0:
            defender.shield_value = max(0.0, defender.shield_value - actual_absorbed)
            defender.shield_absorbed = defender.shield_absorbed + actual_absorbed
            if defender.shield_value <= 1e-9:
                defender.shield_value = 0.0
                defender.shield_remaining = 0.0
                if EXP_SHIELD_LOCK > 0.0:
                    defender.shield_lock_remaining = EXP_SHIELD_LOCK

        defender.recent_hit_timer = 1.0

        for h, abs_i in zip(hits, allocated_absorbs):
            hp_dmg = max(0.0, h.raw_damage - abs_i)
            if hp_dmg > 0.0 and available_shield <= 0.0:
                h.attacker.pulses_through += 1
            defender.hp = max(0.0, defender.hp - hp_dmg)
            h.attacker.damage_dealt = h.attacker.damage_dealt + hp_dmg
            details.append((h, abs_i, hp_dmg))
            logs.append(
                f"{t_str} | {h.attacker.side}({h.attacker.build_name}) | {h.label} | "
                f"着弾:計{h.raw_damage:.1f} (シールド吸収{abs_i:.1f} / HPダメ{hp_dmg:.1f} -> "
                f"{defender.side}残HP {defender.hp:.1f})"
            )

    return details


def _cpu_scan(self_s: CombatantState, t: float, logs: list[str], t_str: str) -> None:
    """上位スロットから順に評価し、最初に実行可能な1チップを起動する。"""
    self_s.scan_count += 1
    for slot_rt in self_s.slots:
        spec = CHIP_SPECS[slot_rt.config.chip_type]

        if slot_rt.config.chip_type == ChipType.SHIELD:
            if self_s.is_shield_active:
                slot_rt.record_skip(t, "シールド残存中")
                continue
            if self_s.is_shield_pending:
                slot_rt.record_skip(t, "シールド展開処理中")
                continue
            if EXP_SHIELD_LOCK > 0.0 and self_s.shield_lock_remaining > 0.0:
                slot_rt.record_skip(t, "シールド共通ロック中")
                continue
            if EXP_SHIELD_MAX1 and self_s.shield_slots_used and slot_rt.config.slot_no not in self_s.shield_slots_used:
                slot_rt.record_skip(t, "シールド搭載制限(実験)")
                continue

        if slot_rt.is_running:
            slot_rt.record_skip(t, "実行中")
            continue
        if slot_rt.cd_remaining > 0.0:
            slot_rt.record_skip(t, "クールダウン中")
            continue

        cond_err = _check_condition(slot_rt.config.condition, self_s)
        if cond_err is not None:
            slot_rt.record_skip(t, cond_err)
            continue

        if self_s.en < spec.en_cost:
            slot_rt.record_skip(t, f"EN不足(残{self_s.en:.1f}/要{spec.en_cost})")
            continue

        self_s.en = round(self_s.en - spec.en_cost, 2)
        self_s.en_consumed = round(self_s.en_consumed + spec.en_cost, 2)
        _chip = slot_rt.config.chip_type.value
        self_s.en_by_chip[_chip] = round(self_s.en_by_chip.get(_chip, 0.0) + spec.en_cost, 2)
        slot_rt.cd_remaining = spec.cooldown
        if slot_rt.config.chip_type == ChipType.SHIELD:
            self_s.shield_slots_used.add(slot_rt.config.slot_no)
        if EXP_SHARED_SHIELD_CD and slot_rt.config.chip_type == ChipType.SHIELD:
            for _o in self_s.slots:
                if _o.config.chip_type == ChipType.SHIELD:
                    _o.cd_remaining = max(_o.cd_remaining, spec.cooldown)
        slot_rt.is_running = True
        slot_rt.run_count += 1

        reserved_mult = 1.0
        reserved_tags: list[str] = []
        extra_note = ""

        if slot_rt.config.chip_type == ChipType.PULSE:
            if self_s.analyze_progress >= 100:
                self_s.analyze_consumed += 1
                if self_s.analyze_pending is not None:
                    ev = self_s.analyze_pending
                    self_s.analyze_events.append({**ev, "outcome": "消費", "wait": self_s.scan_count - ev["scan"]})
                    self_s.analyze_pending = None
                reserved_mult *= 1.4
                reserved_tags.append("解析1.4x")
                self_s.analyze_progress = 0
                extra_note += " / 解析100%消費(1.4x予約)"
            if not self_s.is_captured:
                reserved_mult *= 0.6
                reserved_tags.append("未捕捉0.6x")
                extra_note += " / 未捕捉(0.6x予約)"

        if self_s.analyze_pending is not None:
            self_s.analyze_pending["acts"].append(slot_rt.config.chip_type.value)
        self_s.active_executions.append(
            ActiveExecution(
                slot_no=slot_rt.config.slot_no,
                chip_type=slot_rt.config.chip_type,
                remaining_time=spec.exec_time,
                reserved_multiplier=round(reserved_mult, 4),
                reserved_tags=reserved_tags,
            )
        )
        logs.append(
            f"{t_str} | {self_s.side}({self_s.build_name}) | S{slot_rt.config.slot_no}{slot_rt.config.chip_type.value} | "
            f"起動(-{spec.en_cost}EN->残{self_s.en:.1f}, CD{spec.cooldown:.1f}s){extra_note}"
        )
        return


def _validate_time_params(max_time: float, dt: float, scan_interval: float) -> None:
    if abs(dt - FIXED_DT) > 1e-9:
        raise ValueError(f"Phase 1 では時間刻み dt は {FIXED_DT}s 固定です（指定値: {dt}）")
    if abs(scan_interval - FIXED_SCAN_INTERVAL) > 1e-9:
        raise ValueError(
            f"Phase 1 ではスキャン間隔 scan_interval は {FIXED_SCAN_INTERVAL}s 固定です（指定値: {scan_interval}）"
        )
    if max_time <= 0.0:
        raise ValueError(f"max_time は正の値にしてください（指定値: {max_time}）")
    ratio_max = max_time / dt
    if abs(ratio_max - round(ratio_max)) > 1e-6:
        raise ValueError(f"max_time ({max_time}) は dt ({dt}) の整数倍にしてください")


def simulate_battle(
    build_a: BuildConfig,
    build_b: BuildConfig,
    max_time: float = 60.0,
    dt: float = FIXED_DT,
    scan_interval: float = FIXED_SCAN_INTERVAL,
    initial_hp_a: float = 100.0,
    initial_hp_b: float = 100.0,
) -> BattleResult:
    _validate_time_params(max_time, dt, scan_interval)

    state_a = _init_combatant("A", build_a, initial_hp=initial_hp_a)
    state_b = _init_combatant("B", build_b, initial_hp=initial_hp_b)
    if EXP_SHIELD_VALUE is not None:
        state_a.shield_base_value = float(EXP_SHIELD_VALUE)
        state_b.shield_base_value = float(EXP_SHIELD_VALUE)
    logs: list[str] = []
    timeline: list[TimelineSample] = []

    steps = int(round(max_time / dt))
    scan_period_ticks = max(1, int(round(scan_interval / dt)))

    for tick in range(steps + 1):
        t = round(tick * dt, 1)
        t_str = f"{t:04.1f}s"

        if tick > 0:
            _apply_regen_and_timers(state_a, dt, logs, t_str)
            _apply_regen_and_timers(state_b, dt, logs, t_str)

        if tick > 0:
            for _s in (state_a, state_b):
                if _s.is_shield_active:
                    _s.shield_uptime = round(_s.shield_uptime + dt, 4)
                elif _s.shield_deploys > 0:
                    _s.shield_gap = round(_s.shield_gap + dt, 4)

        pending_hits: list[PendingHit] = []
        if tick > 0:
            _complete_executions(state_a, state_b, dt, pending_hits, logs, t_str)
            _complete_executions(state_b, state_a, dt, pending_hits, logs, t_str)

        if pending_hits:
            _resolve_hits(pending_hits, logs, t_str)

        if tick % scan_period_ticks == 0:
            timeline.append(
                TimelineSample(
                    time_sec=t,
                    a_hp=state_a.hp,
                    a_en=state_a.en,
                    a_analyze=state_a.analyze_progress,
                    b_hp=state_b.hp,
                    b_en=state_b.en,
                    b_analyze=state_b.analyze_progress,
                )
            )

        a_dead = state_a.hp <= 0.0
        b_dead = state_b.hp <= 0.0
        if a_dead or b_dead:
            if a_dead and b_dead:
                return BattleResult("DRAW", "同時撃破", t, state_a, state_b, logs, timeline)
            if b_dead:
                return BattleResult("A", "相手メイン基板破壊", t, state_a, state_b, logs, timeline)
            return BattleResult("B", "相手メイン基板破壊", t, state_a, state_b, logs, timeline)

        if tick == steps:
            break

        if tick % scan_period_ticks == 0:
            _cpu_scan(state_a, t, logs, t_str)
            _cpu_scan(state_b, t, logs, t_str)

    # タイムアップ判定（実験ブランチ：EXP_TIMEOUT_RULE で切替）
    ratio_a = state_a.hp / state_a.max_hp
    ratio_b = state_b.hp / state_b.max_hp
    if EXP_TIMEOUT_RULE == "A2":
        score_a = state_a.hp + state_a.shield_absorbed
        score_b = state_b.hp + state_b.shield_absorbed
        if abs(score_a - score_b) > 1e-6:
            winner = "A" if score_a > score_b else "B"
            return BattleResult(winner, f"タイムアップ実効スコア比較(A:{score_a:.1f} / B:{score_b:.1f})", max_time, state_a, state_b, logs, timeline)
        return BattleResult("DRAW", "タイムアップ実効スコア同点", max_time, state_a, state_b, logs, timeline)
    if abs(ratio_a - ratio_b) > 1e-6:
        winner = "A" if ratio_a > ratio_b else "B"
        return BattleResult(winner, f"タイムアップ残存HP比較(A:{state_a.hp:.1f} / B:{state_b.hp:.1f})", max_time, state_a, state_b, logs, timeline)
    if abs(state_a.damage_dealt - state_b.damage_dealt) > 1e-6:
        winner = "A" if state_a.damage_dealt > state_b.damage_dealt else "B"
        return BattleResult(winner, f"タイムアップ与HPダメ比較(A:{state_a.damage_dealt:.1f} / B:{state_b.damage_dealt:.1f})", max_time, state_a, state_b, logs, timeline)
    if EXP_TIMEOUT_RULE == "A1" and abs(state_a.shield_absorbed - state_b.shield_absorbed) > 1e-6:
        winner = "A" if state_a.shield_absorbed > state_b.shield_absorbed else "B"
        return BattleResult(winner, f"タイムアップ吸収量比較(A:{state_a.shield_absorbed:.1f} / B:{state_b.shield_absorbed:.1f})", max_time, state_a, state_b, logs, timeline)
    return BattleResult("DRAW", "タイムアップ同率引き分け", max_time, state_a, state_b, logs, timeline)


def print_battle_report(res: BattleResult, show_logs: int = 35, show_skips: int = 5) -> None:
    print("=" * 72)
    if res.winner == "DRAW":
        print(f"勝敗: 引き分け({res.reason}) | 決着時間: {res.duration_sec:.1f}s")
    else:
        print(f"勝敗: {res.winner} 勝利({res.reason}) | 決着時間: {res.duration_sec:.1f}s")

    for s in (res.state_a, res.state_b):
        print(
            f"  [{s.side}] {s.build_name:<4} | 残HP:{s.hp:5.1f} | 残EN:{s.en:5.1f} | "
            f"与HPダメ:{s.damage_dealt:5.1f} | シールド吸収:{s.shield_absorbed:5.1f}"
        )
        for slot in s.slots:
            skips = ", ".join(f"{k}:{v}" for k, v in slot.skip_reasons.items()) or "なし"
            recent_skip_str = ""
            if slot.skip_history:
                latest_skips = slot.skip_history[-show_skips:]
                sample_skips = ", ".join(f"{ev.time_sec:.1f}s({ev.reason})" for ev in latest_skips)
                recent_skip_str = f" | 直近{len(latest_skips)}件[{sample_skips}]"
            print(
                f"      S{slot.config.slot_no} {slot.config.chip_type.value:<4} "
                f"({slot.config.condition.value}) -> 起動:{slot.run_count}回 | 集計[{skips}]{recent_skip_str}"
            )
    print("-" * 72)
    print(f"ログ抜粋（先頭{min(show_logs, len(res.logs))}行 / 全{len(res.logs)}行）:")
    for line in res.logs[:show_logs]:
        print(" ", line)


def _assert_symmetry(a_name: str, b_name: str, res_ab: BattleResult, res_ba: BattleResult) -> None:
    flip_map = {"A": "B", "B": "A", "DRAW": "DRAW"}
    assert res_ab.winner == flip_map[res_ba.winner], (
        f"左右対称性エラー({a_name} vs {b_name}): 勝敗不一致 AB={res_ab.winner}, BA={res_ba.winner}"
    )
    assert abs(res_ab.duration_sec - res_ba.duration_sec) < 1e-6, (
        f"左右対称性エラー({a_name} vs {b_name}): 決着時間不一致 AB={res_ab.duration_sec}, BA={res_ba.duration_sec}"
    )
    assert abs(res_ab.state_a.hp - res_ba.state_b.hp) < 1e-6, (
        f"左右対称性エラー({a_name} vs {b_name}): A残HPとB'残HP不一致"
    )
    assert abs(res_ab.state_b.hp - res_ba.state_a.hp) < 1e-6, (
        f"左右対称性エラー({a_name} vs {b_name}): B残HPとA'残HP不一致"
    )
    assert abs(res_ab.state_a.en - res_ba.state_b.en) < 1e-6, (
        f"左右対称性エラー({a_name} vs {b_name}): A残ENとB'残EN不一致"
    )
    assert abs(res_ab.state_b.en - res_ba.state_a.en) < 1e-6, (
        f"左右対称性エラー({a_name} vs {b_name}): B残ENとA'残EN不一致"
    )
    assert abs(res_ab.state_a.damage_dealt - res_ba.state_b.damage_dealt) < 1e-6, (
        f"左右対称性エラー({a_name} vs {b_name}): A与HPダメとB'与HPダメ不一致"
    )
    assert abs(res_ab.state_b.damage_dealt - res_ba.state_a.damage_dealt) < 1e-6, (
        f"左右対称性エラー({a_name} vs {b_name}): B与HPダメとA'与HPダメ不一致"
    )
    assert abs(res_ab.state_a.shield_absorbed - res_ba.state_b.shield_absorbed) < 1e-6, (
        f"左右対称性エラー({a_name} vs {b_name}): A盾吸収とB'盾吸収不一致"
    )
    assert abs(res_ab.state_b.shield_absorbed - res_ba.state_a.shield_absorbed) < 1e-6, (
        f"左右対称性エラー({a_name} vs {b_name}): B盾吸収とA'盾吸収不一致"
    )


def run_round_robin(presets: dict[str, BuildConfig]) -> None:
    names = list(presets.keys())
    all_results: dict[tuple[str, str], BattleResult] = {}

    print("\n" + "#" * 72)
    print("プリセット4体 総当たり（全16戦・左右対称性検証付き）")
    print("#" * 72)

    # 全16戦を実行して保存
    for a_name in names:
        for b_name in names:
            res = simulate_battle(presets[a_name], presets[b_name])
            all_results[(a_name, b_name)] = res

            if res.winner == "A":
                outcome = f"{a_name} 勝ち"
            elif res.winner == "B":
                outcome = f"{b_name} 勝ち"
            else:
                outcome = "引き分け"

            print(
                f"  {a_name:<4} vs {b_name:<4} -> {outcome:<10} "
                f"({res.duration_sec:4.1f}s / {res.reason})"
            )

    # 全16戦の左右対称性を検証
    for a_name in names:
        for b_name in names:
            _assert_symmetry(
                a_name,
                b_name,
                all_results[(a_name, b_name)],
                all_results[(b_name, a_name)],
            )

    print("\n左右対称性検証: 全16戦 合格")

    wins = {n: 0 for n in names}
    losses = {n: 0 for n in names}
    draws = {n: 0 for n in names}

    durations: dict[str, list[float]] = {n: [] for n in names}
    rem_hps: dict[str, list[float]] = {n: [] for n in names}

    def record_result(name: str, winner: str, side: str) -> None:
        if winner == "DRAW":
            draws[name] += 1
        elif winner == side:
            wins[name] += 1
        else:
            losses[name] += 1

    # 全16戦を集計
    # ミラー戦は1回、異なるビルド同士は双方の配置を集計する
    for a_name in names:
        for b_name in names:
            res = all_results[(a_name, b_name)]

            # A側のビルド
            durations[a_name].append(res.duration_sec)
            rem_hps[a_name].append(res.state_a.hp)
            record_result(a_name, res.winner, "A")

            # B側のビルド（ミラー戦は二重計上しない）
            if a_name != b_name:
                durations[b_name].append(res.duration_sec)
                rem_hps[b_name].append(res.state_b.hp)
                record_result(b_name, res.winner, "B")

    print("-" * 72)
    print("バランス評価サマリー（全16戦ベース・各ビルド7試合）")
    print("勝率＝勝利数÷対戦数（引き分けを含む）")
    print("-" * 72)

    for n in names:
        total_games = len(durations[n])

        assert total_games == 7, (
            f"集計エラー: {n} の対戦数が7試合ではありません ({total_games})"
        )
        assert wins[n] + losses[n] + draws[n] == total_games, (
            f"勝敗分集計エラー: {n} の合計が {total_games} ではありません"
        )

        win_rate = (wins[n] / total_games) * 100.0
        avg_dur = sum(durations[n]) / total_games
        avg_hp = sum(rem_hps[n]) / total_games

        print(
            f"  {n:<4} | 対戦:{total_games} "
            f"(勝:{wins[n]} 敗:{losses[n]} 分:{draws[n]}) | "
            f"勝率:{win_rate:5.1f}% | "
            f"平均決着:{avg_dur:4.1f}s | "
            f"平均残HP:{avg_hp:5.1f}"
        )


def run_sanity_tests() -> None:
    """エンジン基本ルールの単体検証テスト（全8項目）。"""
    presets = create_presets()

    # 1. 同一条件で同一結果になる
    r1 = simulate_battle(presets["標準型"], presets["精密型"])
    r2 = simulate_battle(presets["標準型"], presets["精密型"])
    assert r1.winner == r2.winner and r1.duration_sec == r2.duration_sec and r1.logs == r2.logs, (
        "テスト1失敗: 同一条件で同一結果になりません"
    )

    # 2. A/Bを入れ替えて結果が反転する（基本確認）
    r_ab = simulate_battle(presets["速攻型"], presets["防御型"])
    r_ba = simulate_battle(presets["防御型"], presets["速攻型"])
    flip_map = {"A": "B", "B": "A", "DRAW": "DRAW"}
    assert r_ab.winner == flip_map[r_ba.winner], "テスト2失敗: A/B入替で勝敗が反転しません"
    assert abs(r_ab.state_a.hp - r_ba.state_b.hp) < 1e-6, "テスト2失敗: A/B入替で残HPが一致しません"

    # 3. シールド残存中は再展開されない
    shield_only = BuildConfig(
        name="盾連打",
        slots=(SlotConfig(1, ChipType.SHIELD, ConditionType.ALWAYS),),
    )
    pulse_only = BuildConfig(
        name="弾のみ",
        slots=(SlotConfig(1, ChipType.PULSE, ConditionType.ALWAYS),),
    )
    r_sh = simulate_battle(shield_only, pulse_only, max_time=5.0)
    sh_slot = r_sh.state_a.slot_by_no[1]
    assert "シールド残存中" in sh_slot.skip_reasons, "テスト3失敗: シールド残存中の再展開が防げていません"

    # 4. 解析100%のパルスが21.0ダメージになり、実HPダメージも21.0になる
    snipe_test = BuildConfig(
        name="解析100検証",
        slots=(
            SlotConfig(1, ChipType.RADAR, ConditionType.NOT_CAPTURED),
            SlotConfig(2, ChipType.ANALYZE, ConditionType.CAPTURED_AND_ANALYZE_UNDER_100),
            SlotConfig(3, ChipType.PULSE, ConditionType.ANALYZE_100),
        ),
    )
    dummy = BuildConfig(
        name="待機",
        slots=(SlotConfig(1, ChipType.SHIELD, ConditionType.RECENT_HIT),),
    )
    r_snipe = simulate_battle(snipe_test, dummy, max_time=10.0)
    assert r_snipe.state_a.damage_dealt >= 21.0, (
        f"テスト4失敗: 実HPダメージが21.0に達していません ({r_snipe.state_a.damage_dealt})"
    )
    assert any("計21.0" in line and "[解析1.4x]" in line and "HPダメ21.0" in line for line in r_snipe.logs), (
        "テスト4失敗: 解析100%パルスの21.0ダメージ着弾ログが確認できません"
    )

    # 5. 同時着弾時のシールド吸収が公平になり、各攻撃のダメージを超えない
    def _run_simultaneous_hit_case(order_a_first: bool) -> tuple[float, float, float, float, float, float]:
        attacker_1 = CombatantState(side="A1", build_name="攻撃A1")
        attacker_2 = CombatantState(side="A2", build_name="攻撃A2")
        defender = CombatantState(side="D", build_name="防御D")
        defender.shield_value = 25.0
        defender.shield_remaining = 3.0

        h1 = PendingHit(attacker=attacker_1, defender=defender, raw_damage=15.0, label="S1パルス")
        h2 = PendingHit(attacker=attacker_2, defender=defender, raw_damage=15.0, label="S1パルス")
        hits = [h1, h2] if order_a_first else [h2, h1]
        hit_logs: list[str] = []
        details = _resolve_hits(hits, hit_logs, "01.0s")

        abs_map: dict[str, float] = {}
        hp_dmg_map: dict[str, float] = {}
        for hit_item, abs_val, hp_val in details:
            assert abs_val <= hit_item.raw_damage + 1e-9, (
                f"テスト5失敗: シールド吸収量({abs_val})が攻撃ダメージ({hit_item.raw_damage})を超えています"
            )
            abs_map[hit_item.attacker.side] = abs_val
            hp_dmg_map[hit_item.attacker.side] = hp_val

        return (
            abs_map["A1"],
            abs_map["A2"],
            defender.shield_value,
            hp_dmg_map["A1"],
            hp_dmg_map["A2"],
            round(100.0 - defender.hp, 2),
        )

    res_1 = _run_simultaneous_hit_case(order_a_first=True)
    res_2 = _run_simultaneous_hit_case(order_a_first=False)
    expected_sim = (12.5, 12.5, 0.0, 2.5, 2.5, 5.0)
    assert res_1 == expected_sim, f"テスト5失敗: 期待値{expected_sim}と不一致 -> {res_1}"
    assert res_2 == expected_sim, f"テスト5失敗: 攻撃順入替で結果不一致 -> {res_2}"

    # 6. 同時撃破が simulate_battle() 経由で DRAW 判定になる
    r_draw = simulate_battle(pulse_only, pulse_only, max_time=5.0, initial_hp_a=10.0, initial_hp_b=10.0)
    assert r_draw.winner == "DRAW" and "同時撃破" in r_draw.reason, (
        f"テスト6失敗: 同時撃破でDRAWになりませんでした -> winner={r_draw.winner}, reason={r_draw.reason}"
    )

    # 7. スキャン間隔0.5秒以外を拒否する
    for bad_interval in (0.1, 0.2, 1.0):
        try:
            simulate_battle(pulse_only, pulse_only, max_time=5.0, scan_interval=bad_interval)
            raise AssertionError(f"テスト7失敗: scan_interval={bad_interval} が拒否されませんでした")
        except ValueError:
            pass

    # 8. スロット番号の重複・欠番を拒否する
    for bad_slots in (
        (
            SlotConfig(1, ChipType.PULSE, ConditionType.ALWAYS),
            SlotConfig(1, ChipType.SHIELD, ConditionType.ALWAYS),
        ),
        (
            SlotConfig(1, ChipType.PULSE, ConditionType.ALWAYS),
            SlotConfig(3, ChipType.SHIELD, ConditionType.ALWAYS),
        ),
    ):
        try:
            BuildConfig(name="不正構成", slots=bad_slots)
            raise AssertionError("テスト8失敗: 不正スロット番号が拒否されませんでした")
        except ValueError:
            pass

    print("全単体テスト（1〜8）に合格しました。")


if __name__ == "__main__":
    run_sanity_tests()
    presets = create_presets()
    single = simulate_battle(presets["標準型"], presets["精密型"])
    print_battle_report(single, show_logs=35, show_skips=4)
    run_round_robin(presets)