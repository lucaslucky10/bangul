"""CPU 사용률 점검. 무작위 행동 때문에 숫자가 흔들리지 않도록 조건을 고정한다.

    .venv\\Scripts\\python.exe tools\\cpu_check.py [장면 이름 ...]

- 걷기: 바닥에서 쉬지 않고 걷는다 (가장 자주 보게 될 '움직이는 평상시')
- 쉬기: 바닥에서 가만히 있는다
- 타자: 한글 반응 (키보드를 두드리며 계속 들썩인다)
- 잠: 잠들어 숨쉬기와 Zzz만
- 음악: 헤드폰을 쓰고 들썩이며 음표가 떠오른다
- 벽 타기: 오른쪽 벽으로 걸어가 벽을 타고 오르내린다
커서·밤·입력 없음에 따른 행동 변화는 끄고 잰다.
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tools.live_check import cpu_seconds, real_pid  # noqa: E402

CALM = {"notice_speed": 1e9, "sleep_after": 1e9, "night_hours": [0, 0]}
ONLY_IDLE = {"idle": 1.0, "walk": 0.0, "sit": 0.0, "jump": 0.0}
SCENES = {
    "음악": ({**CALM, "weights": ONLY_IDLE}, "music"),
    "걷기": ({**CALM, "weights": {"idle": 0.0, "walk": 1.0, "sit": 0.0, "jump": 0.0},
             "idle_time": [0.05, 0.1], "walk_time": [30.0, 30.0]}, "none"),
    "쉬기": ({**CALM, "weights": ONLY_IDLE}, "none"),
    "타자": ({**CALM, "weights": ONLY_IDLE}, "typing"),
    "잠": ({**CALM, "weights": ONLY_IDLE, "night_hours": [0, 24], "doze_time": 1.0}, "none"),   # 늘 밤
    "벽 타기": ({**CALM, "weights": {"idle": 0.0, "walk": 1.0, "sit": 0.0, "jump": 0.0}, "climb_chance": 1.0,
               "wall_time": [60.0, 60.0], "idle_time": [0.05, 0.1], "walk_time": [30.0, 30.0]}, "none", "wall"),
}


def measure(behavior, react, spawn=None, seconds=15):
    cfg_path = os.path.join(ROOT, "logs", "cpu_config.json")
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump({"behavior": behavior}, f)
    log = os.path.join(ROOT, "logs", "cpu.jsonl")
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "main.py"), "--allow-multiple", "--debug", log,
                          "--config", cfg_path, "--react", react, "--quit-after", str(seconds + 15)]
                         + (["--spawn", spawn] if spawn else []))
    try:
        time.sleep(6)   # 떨어져서 자리 잡을 시간
        pid = real_pid(p)
        c0, w0 = cpu_seconds(pid), time.time()
        time.sleep(seconds)
        c1, w1 = cpu_seconds(pid), time.time()
    finally:
        p.terminate()
        p.wait(5)
    with open(log, encoding="utf-8") as f:
        recs = [json.loads(ln) for ln in f if ln.strip()]
    touched = any(r["pet"]["state"] == "held" or not r["transparent"] for r in recs if r["t"] > recs[0]["t"] + 6)
    return (c1 - c0) / (w1 - w0) * 100 / os.cpu_count(), touched


if __name__ == "__main__":
    worst = 0.0
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication([])
    g = app.primaryScreen().availableGeometry()
    only = sys.argv[1:]                    # 장면 이름을 주면 그것만 잰다
    for name, (beh, react, *where) in SCENES.items():
        if only and name not in only:
            continue
        spawn = f"{g.right() - 120},{g.bottom() - 60}" if where else None   # 벽 타기: 오른쪽 벽 가까이
        v, touched = measure(beh, react, spawn)
        worst = max(worst, v)
        note = "  ※ 측정 중 커서가 방울이에 닿았다 (값이 부풀었을 수 있음)" if touched else ""
        print(f"{name}: CPU 전체({os.cpu_count()}코어) 기준 {v:.2f}%{note}")
    print(f"\n[{'통과' if worst <= 3 else '실패'}] 최대 {worst:.2f}% (목표 3% 이하)")
