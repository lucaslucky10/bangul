"""설정 불러오기.

config.json이 없으면 기본값으로 새로 만든다. 있으면 기본값 위에 파일 내용을 덮어써서
쓰고, 파일 자체는 건드리지 않는다.
"""
import copy
import json
import os
import sys

from assistant import DEFAULTS as ASSISTANT
from reactions import DEFAULT_RULES

DEFAULTS = {
    "app": {
        "hotkey": "Ctrl+Alt+B",   # 켜기·끄기 단축키 (시작 메뉴 '방울이' 바로가기에 걸린다. 바꾸면 다음 실행 때 반영)
        "hang_restart": 15.0,     # 화면이 이 시간(초) 넘게 멈추면 스스로 다시 켠다 (0이면 끔, watchdog.py)
    },
    "pet": {
        "radius": 34,          # 방울이 반지름 (논리 픽셀)
        "points": 20,          # 외곽선 질점 수
    },
    "loop": {
        "fps": 60,             # 날거나 잡혔을 때 갱신 주기
        "calm_fps": 30,        # 땅 위에서 걷거나 출렁일 때
        "idle_fps": 20,        # 가만히 있을 때
        "sleep_fps": 8,        # 잠들었을 때 (숨쉬기와 Zzz만)
    },
    "physics": {
        "gravity": 2400.0,         # px/s²
        "air_drag": 0.1,           # 1/s
        "restitution": 0.45,       # 바닥·창 윗변 반발계수 e
        "wall_restitution": 0.6,   # 벽·천장 반발계수
        "friction": 0.6,           # 충돌 마찰계수 μ
        "rest_speed": 90.0,        # 이보다 느리게 튕기면 착지로 본다 (px/s)
        "throw_window": 0.1,       # 던지기 속도 추정에 쓰는 최근 시간 (s)
        "max_throw_speed": 5000.0,
    },
    "softbody": {
        "edge_k": 900.0,       # 이웃 질점 스프링
        "edge_damping": 6.0,
        "radial_k": 420.0,     # 중심 스프링
        "bend_k": 900.0,       # 한 칸 건너 이웃 스프링 (외곽선이 뾰족하게 접히지 않게)
        "area_k": 700.0,       # 면적 보존
        "anchor_k": 160.0,     # 모양 중심을 강체 중심에 붙잡는 힘
        "damping": 4.0,        # 1/s
        "substeps": 2,
        "inertia": 0.4,        # 강체 가속도가 말랑함에 전해지는 비율
        "max_kick": 700.0,     # 한 스텝에 질점이 받는 충격 상한 (px/s)
        "contact_friction": 0.35,
    },
    "windows": {
        "enabled": True,
        "refresh_hz": 10,
        "grip": 4.0,           # 탄 창을 붙잡는 마찰계수. 창이 이보다 급하게 움직이면 미끄러진다
        "drop_speed": 1400.0,  # 탄 창이 이보다 빨리 내려가면 떨어진다 (px/s)
        "min_width": 120,      # 이보다 좁은 창은 무시
    },
    "glass": {
        # OneGlass(바탕화면 셸)의 유리 독 캡슐·패널 테두리도 창 윗변처럼 올라서서 걷는다.
        # OneGlass가 %LOCALAPPDATA%\OneGlass\glass-edges.json에 내보내는 모양을 읽는다 (없으면 아무 일도 없다)
        "enabled": True,
        "poll_ms": 250,        # 파일이 바뀌었는지 보는 간격
        "max_slope": 60.0,     # 둥근 모서리를 따라 이 기울기(도)까지 내려갔다가 돌아서거나 미끄러져 내린다
        "hop_up": True,        # 바닥에 있는데 독이 몸 밑으로 올라오면 폴짝 뛰어 올라탄다
    },
    "behavior": {
        # 다음 상태를 고르는 가중치와, 한 번 한 뒤 다시 고를 수 있을 때까지의 쿨다운 (s)
        "weights": {"idle": 3.0, "walk": 4.0, "sit": 1.5, "jump": 1.5},
        "cooldowns": {"sit": 20.0, "jump": 6.0, "chase": 12.0, "flee": 10.0, "climb": 25.0},
        "idle_time": [2.0, 5.0],
        "walk_time": [2.5, 6.0],
        "sit_time": [5.0, 12.0],
        "walk_speed": 45.0,
        "step_period": 0.55,
        "edge_turn_chance": 0.85,
        # 점프: 이 범위 안의 다른 창 윗변으로 포물선을 그리며 뛴다
        "jump_range": 320.0,
        "jump_height": 260.0,
        "glass_jump": 0.5,     # OneGlass 유리로 뛰어오르는 가중치 배율 (가끔만 올라가게)
        "crouch_time": 0.3,
        # 커서가 notice_dist 안에서 notice_speed보다 빠르게 움직이면 쫓거나 피한다
        "notice_dist": 260.0,
        "notice_speed": 350.0,
        "flee_chance": 0.35,
        "chase_speed": 95.0,
        "flee_speed": 140.0,
        "chase_time": [3.0, 6.0],
        "flee_time": [1.0, 2.0],
        # 잠: 입력이 sleep_after초 없거나 night_hours(시작, 끝) 사이면 doze_time만큼 졸다가 잠든다
        "sleep_after": 180.0,
        "night_hours": [0, 6],
        "doze_time": 5.0,
        "wake_block": 60.0,
        # 벽: 걷다가 화면 벽을 만나면 climb_chance 확률로 타고 오른다. wall_time초쯤 지나면
        # wall_letgo_chance 확률로 놓쳐서 떨어지고, 아니면 내려온다
        "climb_speed": 38.0,
        "climb_chance": 0.3,
        "wall_time": [12.0, 35.0],
        "wall_letgo_chance": 0.35,
        # 같은 프로그램을 계속 쓰면 이 범위(초)마다 그 일에 맞춘 말을 다시 한다
        "chatter_time": [300.0, 600.0],
    },
    "fun": {
        "wall_stick_speed": 700.0,   # 이보다 느리게 벽에 놓거나 던지면 벽에 붙는다
        "wall_stick_chance": 0.6,    # 던져서 벽에 맞았을 때 붙을 확률
        "wall_grip": 3.0,
        "wall_press": 1500.0,
        "splat_speed": 1700.0,       # 이보다 세게 부딪히면 철퍽 (물방울이 튄다)
        "dizzy_speed": 2800.0,       # 이보다 세게 부딪히면 어지러워한다
        "swipe_speed": 700.0,        # 커서가 이보다 빠르게 몸을 뚫고 지나가면 밀려난다
        "whoosh_speed": 1800.0,      # 커서가 이보다 빠르게 옆을 지나가면 깜짝 놀란다
        "pet_time": 0.6,             # 이만큼 문지르면 쓰다듬는 걸로 안다
        "circle_turns": 2.5,         # 커서가 이만큼 빙빙 돌면 어지러워한다
        "shake_count": 5,            # 잡고 이만큼 좌우로 흔들면 어지러워한다
    },
    "speech": {
        "enabled": True,
        "chance": 0.7,               # 말할 만한 일이 생겼을 때 말풍선을 띄울 확률
        "min_gap": 7.0,              # 말풍선 사이 최소 간격 (s)
        "duration": 2.4,
    },
    "look": {
        "time_tint": True,           # 아침·낮·저녁·밤에 따라 몸 색이 조금 바뀐다
    },
    "reactions": {
        "enabled": True,
        "rules": DEFAULT_RULES,
    },
    "assistant": dict(ASSISTANT),   # 비서: 일정·타이머·응원 (assistant.py의 DEFAULTS에 설명)
}


def app_dir():
    """config.json·logs·data 폴더가 놓이는 곳.

    exe로 묶었을 때는 %LOCALAPPDATA%\\Bangul (exe를 다운로드 폴더·바탕화면 어디에 두든, 옮기든 설정이 그대로 남는다).
    소스로 실행할 때는 이 폴더."""
    if getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        path = os.path.join(base, "Bangul")
        try:
            os.makedirs(path, exist_ok=True)
        except OSError:
            return os.path.dirname(sys.executable)
        return path
    return os.path.dirname(os.path.abspath(__file__))


def _merge(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v


def config_path(path=None):
    return path or os.path.join(app_dir(), "config.json")


def save_setting(keys, value, path=None):
    """config.json에서 keys 경로의 값 하나만 바꿔 저장한다. 다른 항목은 그대로 둔다.

    파일이 깨져 있으면 덮어쓰지 않고 False를 돌려준다.
    """
    path = config_path(path)
    data = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return False
    d = data
    for k in keys[:-1]:
        d = d.setdefault(k, {})
    d[keys[-1]] = value
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError:
        return False
    return True


def load_config(path=None):
    path = config_path(path)
    cfg = copy.deepcopy(DEFAULTS)
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                _merge(cfg, json.load(f))
        except (OSError, ValueError) as e:
            print(f"config.json을 읽지 못해 기본값을 씁니다: {e}", file=sys.stderr)
    else:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(DEFAULTS, f, ensure_ascii=False, indent=2)
        except OSError:
            pass
    return cfg
