"""Filter historical closed entries only; never write to the simulation ledger."""
import csv
import json
from pathlib import Path

from performance_summary import closed_round_trips, simulated_cost


DATA = Path(__file__).resolve().parents[2] / "outputs/daily-quant"


def replay(rows, sectors, cap=False, chase=False):
    confirmations = {}
    entries = {}
    for row in sorted(rows, key=lambda r: r["updated_at"]):
        key = row["market"], row["symbol"], row["updated_at"][:10]
        if row["entry_status"] == "模拟买入":
            entries[key, row["updated_at"]] = confirmations.pop(key, None)
        elif "连续确认" in row["risk_note"] and row["current_price"]:
            confirmations.setdefault(key, float(row["current_price"]))

    trades = [t for t in closed_round_trips(rows) if t["isCurrentRule"] and t["matchedEntry"]]
    occupied = {}
    kept = []
    for t in sorted(trades, key=lambda r: (r["entryUpdatedAt"], r["market"], r["symbol"])):
        start = t["entryUpdatedAt"]
        key = t["market"], t["symbol"]
        first = entries.get(((*key, start[:10]), start))
        if chase and first and float(t["entry_price"]) > first * 1.005:
            continue
        sector = (sectors.get(key) or "").split("/")[0]
        group = key[0], sector
        if cap and sector and occupied.get(group, "") > start:
            continue
        occupied[group] = t["updated_at"]
        kept.append(t)
    return kept


def snapshot_pnl(trade):
    entry = float(trade["entry_price"])
    return simulated_cost(trade["market"], entry) * (float(trade["current_price"]) / entry - 1)


def main():
    with (DATA / "execution/execution-ledger.csv").open() as f:
        rows = list(csv.DictReader(f))
    records = json.loads((DATA / "live/market-snapshot.json").read_text())["records"]
    sectors = {(r["market"], r["symbol"]): r.get("sector") for r in records}
    print("### 现行规则已平仓样本对照（仅模拟）")
    print("按当前行业首标签分组，同刻按代码排序。仅过滤已配对交易，不补仓、不改变退出价，非样本外验证。")
    print("\n|规则|笔数|账本胜率|账本盈亏|退出快照胜率|退出快照盈亏|\n|---|---:|---:|---:|---:|---:|")
    for label, cap, chase in [("原规则", False, False), ("同行业限一只", True, False),
                              ("高于首次确认价0.5%跳过", False, True), ("两者组合", True, True)]:
        trades = replay(rows, sectors, cap, chase)
        wins = sum(t["pnl"] > 0 for t in trades)
        rate = f"{wins / len(trades):.1%}" if trades else "暂无"
        pnl = sum(t["pnl"] for t in trades)
        comparison = "暂无|暂无"
        if trades and all(float(t["current_price"] or 0) > 0 for t in trades):
            values = [snapshot_pnl(t) for t in trades]
            comparison = f"{sum(v > 0 for v in values)/len(values):.1%}|{sum(values):+.2f}"
        print(f"|{label}|{len(trades)}|{rate}|{pnl:+.2f}|{comparison}|")


if __name__ == "__main__":
    main()
