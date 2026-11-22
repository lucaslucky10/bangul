"""방울이 데스크톱 펫 진입점: 앱·오버레이·트레이 초기화.

이미 실행 중이면 그쪽을 끄고 끝난다 (같은 단축키로 켜기·끄기). 그쪽이 멈춰 있으면 정리하고 대신 켜진다.
오류는 logs/error.log, 갑자기 죽으면 logs/crash.log에 남긴다 (창 없는 pythonw·exe에서도).
"""
import argparse
import datetime
import os
import sys
import traceback

from config import app_dir

LOG_DIR = os.path.join(app_dir(), "logs")


def log_error(text):
    """logs/error.log 끝에 덧붙인다 (1MB가 넘으면 처음부터 다시)."""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        path = os.path.join(LOG_DIR, "error.log")
        mode = "w" if os.path.exists(path) and os.path.getsize(path) > 1_000_000 else "a"
        with open(path, mode, encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] pid {os.getpid()}\n{text.rstrip()}\n\n")
    except OSError:
        pass


def log_run(text):
    """logs/run.log에 켜짐·꺼짐을 한 줄씩 남긴다 (자동 실행이 됐는지, 왜 꺼졌는지 나중에 알 수 있게)."""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        path = os.path.join(LOG_DIR, "run.log")
        mode = "w" if os.path.exists(path) and os.path.getsize(path) > 200_000 else "a"
        with open(path, mode, encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] pid {os.getpid()}  {text}\n")
    except OSError:
        pass


def _excepthook(kind, value, tb):
    log_error("".join(traceback.format_exception(kind, value, tb)))
    if sys.__stderr__:
        sys.__stderr__.write("".join(traceback.format_exception(kind, value, tb)))


def watch_errors():
    """잡히지 않은 예외(Qt 이벤트 안에서 난 것 포함)와 갑작스런 죽음을 기록한다."""
    import faulthandler
    sys.excepthook = _excepthook
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        watch_errors.crash_file = open(os.path.join(LOG_DIR, "crash.log"), "a", encoding="utf-8")
        faulthandler.enable(watch_errors.crash_file)
    except OSError:
        pass


def parse_args(argv):
    ap = argparse.ArgumentParser(description="방울이 데스크톱 펫")
    ap.add_argument("--config", help="config.json 경로")
    ap.add_argument("--spawn", help="방울이가 떨어지기 시작할 위치 x,y (논리 픽셀)")
    ap.add_argument("--debug", nargs="?", const=os.path.join(app_dir(), "logs", "debug.jsonl"),
                    help="상태를 JSON 줄로 기록할 파일")
    ap.add_argument("--quit-after", type=float, help="이 시간(초)이 지나면 종료")
    from reactions import REACTIONS
    ap.add_argument("--react", choices=list(REACTIONS) + ["none"],
                    help="활성 창과 상관없이 이 반응을 보인다 (확인용)")
    ap.add_argument("--allow-multiple", action="store_true",
                    help="이미 실행 중이어도 끄지 않고 하나 더 띄운다 (점검 도구용)")
    ap.add_argument("--data", help="비서 자료(일정) 폴더. 기본은 data")
    ap.add_argument("--no-assistant", action="store_true", help="비서 없이 방울이만")
    ap.add_argument("--autostart", action="store_true",
                    help="윈도우 시작 시 자동 실행: 이미 떠 있으면 끄지 않고 두며, 바탕화면이 준비되면 커서 쪽으로 불러온다")
    ap.add_argument("--after", type=int, help=argparse.SUPPRESS)        # 멈춘 방울이가 스스로 다시 켤 때: 그 PID가 끝나면 켠다
    ap.add_argument("--test-hang", type=float, help=argparse.SUPPRESS)   # 점검용: 이 시간 뒤 멈춘다
    return ap.parse_args(argv)


SIZES = (("작게", 26), ("보통", 34), ("크게", 44), ("아주 크게", 56))


def build_menu(app, overlay, cfg, config_file):
    import autostart
    from PySide6.QtGui import QAction, QActionGroup
    from PySide6.QtWidgets import QMenu

    from config import save_setting

    menu = QMenu()
    size_menu = menu.addMenu("크기")
    group = QActionGroup(size_menu)
    for label, r in SIZES:
        a = QAction(label, size_menu, checkable=True)
        a.setChecked(cfg["pet"]["radius"] == r)
        a.triggered.connect(lambda _=False, r=r: (overlay.set_size(r),
                                                  save_setting(["pet", "radius"], r, config_file)))
        group.addAction(a)
        size_menu.addAction(a)

    pause = QAction("일시정지", menu, checkable=True)
    pause.toggled.connect(overlay.set_paused)
    hide = QAction("숨기기", menu, checkable=True)
    hide.toggled.connect(lambda on: overlay.hide() if on else overlay.show())
    glass = QAction("OneGlass 유리 위에서 놀기", menu, checkable=True)   # 독 캡슐·패널 테두리를 따라 걷는다
    glass.setChecked(bool(cfg["glass"]["enabled"]))
    glass.toggled.connect(lambda on: (overlay.set_glass(on), save_setting(["glass", "enabled"], on, config_file)))
    boot = QAction("윈도우 시작 시 자동 실행", menu, checkable=True)
    boot.setChecked(autostart.registered() is not None)
    boot.toggled.connect(autostart.set_enabled)
    hotkey = cfg["app"]["hotkey"]
    quit_ = QAction(f"종료\t{hotkey}" if hotkey else "종료", menu)
    quit_.triggered.connect(app.quit)
    summon = QAction("방울이 불러오기 (커서로)", menu)
    summon.triggered.connect(lambda: (hide.setChecked(False), pause.setChecked(False), overlay.summon()))
    menu.addAction(summon)
    menu.summon_action = summon
    menu.addSeparator()
    for a in (pause, hide, glass):
        menu.addAction(a)
    menu.addSeparator()
    menu.addAction(boot)
    menu.addSeparator()
    menu.addAction(quit_)
    return menu


def add_assistant(app, overlay, cfg, config_file, tray, menu, data_dir):
    """비서를 붙인다: 방울이를 누르면 비서 창, 일정·타이머·응원. 트레이 메뉴에도 항목을 넣는다."""
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QAction

    from assistant_ui import Assistant
    from config import save_setting

    assistant = Assistant(overlay, cfg, tray, data_dir)
    overlay.assistant = assistant
    app.aboutToQuit.connect(assistant.close)
    first = menu.actions()[0]
    ask = QAction("일정·타이머 맡기기 (방울이 클릭)", menu)
    ask.triggered.connect(lambda: (menu.summon_action.trigger(), QTimer.singleShot(900, assistant.toggle_panel)))
    menu.insertAction(first, ask)
    doc = QAction("일정 문서 열기", menu)
    doc.triggered.connect(assistant.open_doc)
    menu.insertAction(first, doc)
    for label, key in (("일할 때 응원하기", "cheer"), ("아침에 오늘 일정 알려 주기", "brief")):
        a = QAction(label, menu, checkable=True)
        a.setChecked(bool(cfg["assistant"][key]))
        a.toggled.connect(lambda on, key=key: (cfg["assistant"].__setitem__(key, on),
                                               save_setting(["assistant", key], on, config_file)))
        menu.insertAction(first, a)
    menu.insertSeparator(first)
    return assistant


def run(args, instance):
    import signal

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon

    from config import config_path, load_config
    from overlay import Overlay, make_icon
    from windows_env import WindowEnv

    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    config_file = config_path(args.config)
    cfg = load_config(config_file)

    spawn = tuple(float(v) for v in args.spawn.split(",")) if args.spawn else None
    force = None if args.react is None else ("" if args.react == "none" else args.react)
    overlay = Overlay(cfg, WindowEnv(), debug_log=args.debug, spawn=spawn, force_reaction=force)
    overlay.show()

    hotkey = cfg["app"]["hotkey"]
    menu = build_menu(app, overlay, cfg, config_file)
    overlay.context_menu = menu
    tray = QSystemTrayIcon(make_icon(cfg), app)
    tray.setToolTip(f"방울이 (클릭하면 불러오기, {hotkey}로 끄기)" if hotkey else "방울이 (클릭하면 불러오기)")
    tray.setContextMenu(menu)
    # 트레이 아이콘을 누르면 숨기기·일시정지를 풀고 방울이를 커서 쪽으로 불러온다
    summon = menu.summon_action
    tray.activated.connect(lambda reason: reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick)
                           and summon.trigger())
    tray.show()
    # 로그인 직후처럼 작업표시줄이 아직 준비되지 않았으면 준비될 때까지 다시 띄운다
    tray_retry = QTimer()
    tray_retry.timeout.connect(lambda: (tray.hide(), tray.show()) if not QSystemTrayIcon.isSystemTrayAvailable()
                               else tray_retry.stop())
    if not QSystemTrayIcon.isSystemTrayAvailable():
        tray_retry.start(2000)

    if cfg["assistant"]["enabled"] and not args.no_assistant:
        add_assistant(app, overlay, cfg, config_file, tray, menu, args.data or os.path.join(app_dir(), "data"))
    if args.quit_after:
        QTimer.singleShot(int(args.quit_after * 1000), app.quit)
    if not args.allow_multiple:
        keep_autostart()
        first = setup_shortcut(cfg)
        if first:                        # 처음 켰을 때: 쓰는 법을 알려 준다
            QTimer.singleShot(2500, lambda: welcome(overlay, tray, hotkey))
    if args.autostart:
        summon_when_desktop_ready(overlay)

    # 멈춤 지킴이: 화면 루프가 멈추면 어디서 멈췄는지 남기고 스스로 다시 켠다
    from watchdog import Watchdog, relaunch_command
    dog = Watchdog(relaunch_command(app_dir()), LOG_DIR, cfg["app"]["hang_restart"], log=log_error)
    overlay.heartbeat = dog.beat
    app.aboutToQuit.connect(dog.stop)    # 천천히 꺼지는 것을 멈춤으로 보지 않게 (맨 먼저)
    # 꺼지기 시작하면 바로 '실행 중' 표시를 내려놓는다 (다시 켜는 쪽이 기다리지 않게)
    app.aboutToQuit.connect(lambda: instance and instance.release())
    app.aboutToQuit.connect(overlay.hide)
    # 단축키로 다시 실행되면 종료 신호가 온다. 콘솔의 Ctrl+C도 이 틈에 처리된다
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    watch = QTimer()
    watch.timeout.connect(lambda: instance and instance.quit_requested() and app.quit())
    watch.start(200)
    if args.test_hang:                   # 점검용: 멈춘 방울이 흉내 (이벤트 루프를 막는다)
        import time
        QTimer.singleShot(int(args.test_hang * 1000), lambda: time.sleep(3600))

    dog.beat()
    dog.start()
    code = app.exec()
    dog.stop()
    overlay.close()
    return code


def keep_autostart():
    """자동 실행이 켜져 있는데 등록된 명령이 지금 것과 다르면(옛 형식·폴더 이동) 지금 것으로 고친다."""
    import autostart
    try:
        cur = autostart.registered()
        if cur is not None and cur != autostart.command():
            autostart.set_enabled(True)
            log_run(f"자동 실행 명령을 고쳤다: {cur} → {autostart.command()}")
    except OSError:
        pass


def setup_shortcut(cfg):
    """exe로 실행하면 시작 메뉴에 '방울이' 바로가기(켜기·끄기 단축키 포함)를 만들고, exe를 옮겼으면 고친다.
    처음 만든 것이면 True."""
    if not getattr(sys, "frozen", False):
        return False
    import shortcut
    try:
        return shortcut.ensure(sys.executable, cfg["app"]["hotkey"]) == "new"
    except Exception:
        log_error(traceback.format_exc())
        return False


def welcome(overlay, tray, hotkey):
    from PySide6.QtWidgets import QSystemTrayIcon
    overlay.pet.say_text("안녕! 나는 방울이야\n나를 잡아서 던지거나 창 위에 올려 봐!", 7.0)
    overlay.wake_loop()
    try:
        tray.showMessage("방울이가 왔어요!",
                         f"방울이를 누르면 일정·타이머 창, 오른쪽 클릭하면 메뉴가 떠요. {hotkey}로 켜고 끌 수 있어요. "
                         "트레이 메뉴의 '윈도우 시작 시 자동 실행'을 켜면 컴퓨터를 켤 때마다 나와요.",
                         QSystemTrayIcon.Information, 12000)
    except RuntimeError:
        pass


def summon_when_desktop_ready(overlay, least=8.0, most=60.0):
    """로그인 직후에는 작업표시줄·화면 배치가 아직 자리 잡는 중이다. 준비되면(최소 least초 뒤)
    방울이를 커서 쪽으로 불러와 인사시킨다. most초가 지나면 준비 여부와 상관없이 부른다."""
    import time

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QSystemTrayIcon

    start = time.monotonic()
    timer = QTimer(overlay)

    def check():
        age = time.monotonic() - start
        if age >= most or (age >= least and QSystemTrayIcon.isSystemTrayAvailable()):
            timer.stop()
            if overlay.isVisible() and not overlay.paused:
                overlay.summon()
            log_run(f"자동 실행: {age:.0f}초 뒤 커서 쪽으로 불러왔다")

    timer.timeout.connect(check)
    timer.start(2000)


def main(argv=None):
    watch_errors()
    args = parse_args(sys.argv[1:] if argv is None else argv)
    how = "자동 실행" if args.autostart else ("멈춤 뒤 다시 켬" if args.after else "켬")
    if args.after:                       # 멈췄던 내가 끝나기를 기다렸다가 켠다
        from watchdog import wait_for_exit
        wait_for_exit(args.after)
    instance = None
    if not args.allow_multiple:
        from instance import Instance
        instance = Instance()
        if not instance.primary:
            if args.autostart or args.after:
                log_run(f"{how}: 이미 떠 있어서 그대로 뒀다")
                return 0                 # 자동 실행·다시 켜기는 떠 있는 방울이를 끄지 않는다
            result = instance.turn_off_other()
            if result in ("off", "dup"):
                log_run("껐다 (다시 실행)" if result == "off" else "같은 키가 두 번 실행돼서 하나만 뒀다")
                return 0                 # 끄기 완료 (또는 같은 키가 두 번 실행된 것)
            if result == "replaced":
                log_error("멈춰 있던 방울이를 정리하고 새로 켰다")
                how = "멈춘 방울이를 정리하고 켬"
    log_run(f"켜짐 ({how})")
    try:
        code = run(args, instance)
        log_run(f"꺼짐 (코드 {code})")
        return code
    except Exception:
        log_error(traceback.format_exc())
        log_run("오류로 꺼짐 (logs\\error.log)")
        raise


if __name__ == "__main__":
    sys.exit(main())
