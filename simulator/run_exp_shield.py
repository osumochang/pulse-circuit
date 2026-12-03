# Phase 2 シールド／タイムアップ実験ランナー（シーモ指定 実験1〜3）
# 土台: exp_shield_sim.py（v2＋計装・実験スイッチ。正本は変更しない）
import importlib.util, sys

spec = importlib.util.spec_from_file_location("exp", "exp_shield_sim.py")
sim = importlib.util.module_from_spec(spec); sys.modules["exp"] = sim; spec.loader.exec_module(sim)
CT, CD, S = sim.ChipType, sim.ConditionType, sim.SlotConfig
presets = sim.create_presets()

NEBA = sim.BuildConfig(name="盾2枚型", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.SHIELD, CD.ALWAYS),
    S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.PULSE, CD.ALWAYS)))

def judge_timeout(sa, sb, rule):
    """最終状態からタイムアップ勝者を再判定する（進行はルールに依存しないため再計算で比較できる）"""
    if rule == "A2":
        a, b = sa.hp + sa.shield_absorbed, sb.hp + sb.shield_absorbed
        if abs(a - b) <= 1e-6: return "DRAW"
        return "A" if a > b else "B"
    ra, rb = sa.hp / sa.max_hp, sb.hp / sb.max_hp
    if abs(ra - rb) > 1e-6: return "A" if ra > rb else "B"
    if abs(sa.damage_dealt - sb.damage_dealt) > 1e-6:
        return "A" if sa.damage_dealt > sb.damage_dealt else "B"
    if rule == "A1" and abs(sa.shield_absorbed - sb.shield_absorbed) > 1e-6:
        return "A" if sa.shield_absorbed > sb.shield_absorbed else "B"
    return "DRAW"

def neba_matches():
    """盾2枚型 vs 現行4プリセット（左右両配置）"""
    out = []
    for name, opp in presets.items():
        for first, second in ((NEBA, opp), (opp, NEBA)):
            r = sim.simulate_battle(first, second)
            mine = "A" if first is NEBA else "B"
            me = r.state_a if mine == "A" else r.state_b
            op = r.state_b if mine == "A" else r.state_a
            res = "引分" if r.winner == "DRAW" else ("勝" if r.winner == mine else "敗")
            out.append((name, mine, res, r, me, op))
    return out

print("=" * 100)
print("実験1：盾2枚構成の詳細測定（CD共有なし／あり）")
for shared in (False, True):
    sim.EXP_SHARED_SHIELD_CD = shared
    print(f"--- CD共有: {'あり' if shared else 'なし'} ---")
    W = L = D = 0
    for name, mine, res, r, me, op in neba_matches():
        if res == "勝": W += 1
        elif res == "敗": L += 1
        else: D += 1
        print(f"vs {name}({mine}): {res} | {r.duration_sec:4.0f}s | 自HP {me.hp:5.0f} 敵HP {op.hp:5.0f} | "
              f"吸収 {me.shield_absorbed:5.0f} 展開 {me.shield_deploys}回 展開時間 {me.shield_uptime:4.1f}s 非展開 {me.shield_gap:4.1f}s | "
              f"パルス {me.pulse_fires}回 EN消費 {me.en_consumed:.0f}")
    print(f"  合計: {W}勝{L}敗{D}分")
sim.EXP_SHARED_SHIELD_CD = False

print()
print("=" * 100)
print("実験2：シールド性能の個別変更（盾2枚型 vs 現行4プリセット、8試合）")
orig_spec = sim.CHIP_SPECS[CT.SHIELD]
for label, value, en in (("現行", 25, 15), ("B-1", 20, 15), ("B-2", 15, 15), ("B-3", 25, 20), ("B-4", 25, 25)):
    sim.CHIP_SPECS[CT.SHIELD] = sim.ChipSpec(CT.SHIELD, en_cost=en, exec_time=orig_spec.exec_time, cooldown=orig_spec.cooldown)
    sim.EXP_SHIELD_VALUE = value
    rows = neba_matches()
    W = sum(1 for x in rows if x[2] == "勝"); L = sum(1 for x in rows if x[2] == "敗"); D = sum(1 for x in rows if x[2] == "引分")
    avg_abs = sum(x[4].shield_absorbed for x in rows) / len(rows)
    avg_hp = sum(x[4].hp for x in rows) / len(rows)
    avg_t = sum(x[3].duration_sec for x in rows) / len(rows)
    avg_dep = sum(x[4].shield_deploys for x in rows) / len(rows)
    print(f"{label}（耐久{value}/EN{en}）: {W}勝{L}敗{D}分 | 平均吸収 {avg_abs:.0f} 平均自HP {avg_hp:.0f} 平均決着 {avg_t:.0f}s 平均展開 {avg_dep:.1f}回")
sim.CHIP_SPECS[CT.SHIELD] = orig_spec
sim.EXP_SHIELD_VALUE = None

print()
print("=" * 100)
print("実験3：タイムアップ判定の比較（現行4プリセット総当たり16戦のうち、60秒に到達した試合）")
count = 0
for an, a in presets.items():
    for bn, b in presets.items():
        r = sim.simulate_battle(a, b)
        if r.duration_sec < 59.9:
            continue
        count += 1
        j = {rule: judge_timeout(r.state_a, r.state_b, rule) for rule in ("A0", "A1", "A2")}
        def nm(w): return "引分" if w == "DRAW" else (f"{an}勝" if w == "A" else f"{bn}勝")
        sa, sb = r.state_a, r.state_b
        print(f"{an} vs {bn}: HP {sa.hp:.0f}/{sb.hp:.0f} 与ダメ {sa.damage_dealt:.0f}/{sb.damage_dealt:.0f} 吸収 {sa.shield_absorbed:.0f}/{sb.shield_absorbed:.0f}")
        print(f"   A0={nm(j['A0'])} | A1={nm(j['A1'])} | A2={nm(j['A2'])}")
print(f"タイムアップ到達: {count}/16試合")
