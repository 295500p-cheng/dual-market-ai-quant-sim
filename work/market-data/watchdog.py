import os
import subprocess
from pathlib import Path
from datetime import datetime, timedelta, timezone

from cloud_schedule import active_markets
from notify_serverchan import MARKETS, STATE_PATH, read_json, send, write_json_atomic


def overdue(now, state):
    for market in active_markets(now):
        label, zone, _ = MARKETS[market]
        local = now.astimezone(zone)
        afternoon = market == "a_share" and local.hour >= 13
        start = local.replace(hour=13 if afternoon else 9, minute=0 if afternoon else 30,
                              second=0, microsecond=0)
        last = state.get("heartbeat", {}).get(market)
        baseline = max(start, datetime.fromisoformat(last)) if last else start
        if local - baseline >= timedelta(minutes=45):
            yield market, label, start.isoformat()


def check(now, cache=Path("watchdog.json")):
    state = read_json(cache, {"sent": []})
    state["sent"] = state["sent"][-30:]
    for market, label, session in overdue(now, read_json(STATE_PATH)):
        marker = f"gap:{market}:{session}"
        sent = state.setdefault("sent", [])
        if marker not in sent:
            try:
                subprocess.run(["gh", "workflow", "run", "cloud-simulation.yml",
                                "--ref", "main", "-f", "market=auto"], check=True, timeout=30)
            except (OSError, subprocess.SubprocessError):
                if marker + ":failed" not in sent and os.environ.get("SERVERCHAN_SENDKEY"):
                    send(f"{label}模拟任务补跑未确认", "盘中至少45分钟未更新，补跑请求未确认，请检查 GitHub Actions。",
                         os.environ["SERVERCHAN_SENDKEY"])
                    sent.append(marker + ":failed")
                    write_json_atomic(cache, state)
                raise
            sent.append(marker)
            write_json_atomic(cache, state)
        if marker + ":alert" not in sent:
            send(f"{label}模拟交易更新延迟",
                 "盘中至少45分钟未记录成功心跳，已请求重新检查当前市场。"
                 "不补历史成交，节假日也可能触发。请查看 GitHub Actions。",
                 os.environ["SERVERCHAN_SENDKEY"])
            sent.append(marker + ":alert")
            write_json_atomic(cache, state)


if __name__ == "__main__":
    check(datetime.now(timezone.utc))
