# Phase 2 推奨順序②：プリセット再設計の実験（チップ仕様は一切変更しない）
import importlib.util
import sys

spec = importlib.util.spec_from_file_location("sim_stats", "phase1_sim_stats.py")
sim = importlib.util.module_from_spec(spec)
sys.modules["sim_stats"] = sim
spec.loader.exec_module(sim)

CT, CD, S = sim.ChipType, sim.ConditionType, sim.SlotConfig
presets = sim.create_presets()


def vs_field(build, field):
    """build が field の各プリセットと左右両配置で戦う。全試合の勝敗と、相手別内訳を返す"""
    w = l = d = 0
    detail = {}
    for opp_name, opp in field.items():
        ow = ol = od = 0
        for first, second in ((build, opp), (opp, build)):
            r = sim.simulate_battle(first, second)
            mine = "A" if first is build else "B"
            if r.winner == "DRAW":
                od += 1
            elif r.winner == mine:
                ow += 1
            else:
                ol += 1
        detail[opp_name] = (ow, ol, od)
        w += ow; l += ol; d += od
    return (w, l, d), detail


def show(label, build, field=None):
    field = field or presets
    (w, l, d), detail = vs_field(build, field)
    det = " ".join(f"{k}:{v[0]}-{v[1]}-{v[2]}" for k, v in detail.items())
    print(f"{label}: 合計 {w}勝{l}敗{d}分 | {det}")
    return w, l, d


print("=== 防御型：未実験セル（S3・常時）を含む完全比較 ===")
show("現行 防御型", presets["防御型"])
show("防御改A（S2・常時）", sim.BuildConfig(name="防御改A", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.PULSE, CD.ALWAYS),
    S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100))))
show("防御改D（S3・常時）", sim.BuildConfig(name="防御改D", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.RADAR, CD.NOT_CAPTURED),
    S(3, CT.PULSE, CD.ALWAYS), S(4, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100))))
show("防御改E（解析を外しレーダー2枚→捕捉維持）", sim.BuildConfig(name="防御改E", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.PULSE, CD.ALWAYS),
    S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.PULSE, CD.EN_GTE_50))))

print("\n=== 精密型：解析を無駄にしない構成 ===")
show("現行 精密型", presets["精密型"])
show("精密改A（解析2枚）", sim.BuildConfig(name="精密改A", slots=(
    S(1, CT.PULSE, CD.ANALYZE_100), S(2, CT.RADAR, CD.NOT_CAPTURED),
    S(3, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100), S(4, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100))))
show("精密改B（解析をS2へ前倒し）", sim.BuildConfig(name="精密改B", slots=(
    S(1, CT.PULSE, CD.ANALYZE_100), S(2, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100),
    S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.SHIELD, CD.RECENT_HIT))))
show("精密改C（パルス2枚：100%用と常時用）", sim.BuildConfig(name="精密改C", slots=(
    S(1, CT.PULSE, CD.ANALYZE_100), S(2, CT.RADAR, CD.NOT_CAPTURED),
    S(3, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100), S(4, CT.PULSE, CD.ALWAYS))))

print("\n=== 再設計セット同士の総当たり（改A防御・改A精密・現行速攻・現行標準） ===")
newset = {
    "速攻型": presets["速攻型"],
    "標準型": presets["標準型"],
    "防御改A": sim.BuildConfig(name="防御改A", slots=(
        S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.PULSE, CD.ALWAYS),
        S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100))),
    "精密改A": sim.BuildConfig(name="精密改A", slots=(
        S(1, CT.PULSE, CD.ANALYZE_100), S(2, CT.RADAR, CD.NOT_CAPTURED),
        S(3, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100), S(4, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100))),
}
names = list(newset.keys())
wins = {n: 0 for n in names}; losses = {n: 0 for n in names}; draws = {n: 0 for n in names}
for a in names:
    for b in names:
        if a == b:
            continue
        r = sim.simulate_battle(newset[a], newset[b])
        if r.winner == "DRAW":
            draws[a] += 1
        elif r.winner == "A":
            wins[a] += 1
        else:
            losses[a] += 1
for n in names:
    print(f"{n}: {wins[n]}勝{losses[n]}敗{draws[n]}分（他3種・左右両配置6試合）")
