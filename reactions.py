"""활성 프로그램에 따른 반응.

어떤 프로그램에 어떤 반응을 보일지는 config.json의 reactions.rules에 있고, 반응마다 무엇을
쓰고 어떻게 움직이는지는 아래 REACTIONS 표에 있다.

규칙 하나: {"process": ["Code.exe"], "title": ["YouTube"](선택), "reaction": "focus"}
process는 대소문자를 가리지 않고 실행 파일 이름과 비교하고(비우면 모든 프로그램),
title을 주면 창 제목에 그 글자 가운데 하나가 들어 있어야 하고, url을 주면 브라우저 주소창의 주소에
그 글자 가운데 하나가 들어 있어야 한다(browser_url.py). 위에서부터 처음 맞는 규칙을 쓴다.
"""

# hat: 머리에 쓰는 것(반응하는 동안 늘), eyewear: 눈에 쓰는 것, prop: 앉아 있을 때 앞에 꺼내는 것
# eyes·mouth: 쉬거나 앉아 있을 때 표정, anim: 몸짓, fx: 주변에 떠오르는 효과, look: 시선 (x, y)
REACTIONS = {
    "focus":    {"eyewear": "glasses", "eyes": "focus", "mouth": "flat", "anim": "nod"},
    "typing":   {"prop": "keyboard", "anim": "type", "mouth": "cat"},
    "popcorn":  {"prop": "popcorn", "anim": "munch", "look": (0.0, -0.3)},
    "music":    {"hat": "headphones", "eyes": "happy", "mouth": "cat", "anim": "groove", "fx": "note"},
    "gaming":   {"prop": "gamepad", "eyes": "determined", "mouth": "flat", "anim": "jitter", "fx": "sweat"},
    "chat":     {"mark": "dots", "mouth": "smile", "anim": "bounce"},
    "meeting":  {"hat": "tie", "mouth": "flat", "anim": "nod"},
    "drawing":  {"hat": "beret", "prop": "brush", "mouth": "cat", "anim": "paint", "fx": "paint"},
    "sheet":    {"eyewear": "glasses", "prop": "calculator", "eyes": "focus", "anim": "nod", "fx": "num"},
    "reading":  {"prop": "book", "look": (0.0, 0.7), "mouth": "small", "anim": "page"},
    "terminal": {"eyewear": "sunglasses", "mouth": "smirk", "anim": "nod", "fx": "code"},
    # Claude·ChatGPT·Codex·Gemini 등 (앱이든 웹이든 똑같이): 키보드를 꺼내 같이 일하고 ⚡가 튄다
    "ai":       {"prop": "keyboard", "eyes": "determined", "mouth": "smile", "anim": "type", "fx": "zap"},
    "shopping": {"prop": "bag", "eyes": "love", "mouth": "grin", "anim": "bounce", "fx": "heart"},
    "mail":     {"prop": "letter", "mouth": "smile", "anim": "nod"},
    "study":    {"prop": "notebook", "look": (0.0, 0.6), "mouth": "small", "anim": "write"},
}

BROWSERS = ["chrome.exe", "msedge.exe", "firefox.exe", "whale.exe", "brave.exe", "opera.exe", "vivaldi.exe",
            "arc.exe", "zen.exe", "floorp.exe", "librewolf.exe", "naverwhale.exe"]
AI_SITES = ["chatgpt.com", "chat.openai.com", "claude.ai", "gemini.google.com", "aistudio.google.com",
            "perplexity.ai", "copilot.microsoft.com", "wrtn.ai", "chat.deepseek.com", "grok.com", "chat.mistral.ai",
            "notebooklm.google.com", "poe.com", "chat.qwen.ai"]
AI_APPS = ["claude.exe", "ChatGPT.exe", "Codex.exe", "Copilot.exe", "Microsoft.Copilot.exe", "Perplexity.exe",
           "Gemini.exe", "wrtn.exe", "DeepSeek.exe"]

# 기본 규칙 (config.json의 reactions.rules가 이걸 대신한다)
DEFAULT_RULES = [
    # 주소로 아는 AI 사이트가 맨 앞 (ChatGPT 대화 화면은 제목에 'ChatGPT'가 없고 대화 제목만 있다)
    {"process": BROWSERS, "url": AI_SITES, "reaction": "ai"},
    {"process": BROWSERS, "title": ["YouTube Music", "Spotify", "멜론", "Melon", "벅스", "SoundCloud"],
     "reaction": "music"},
    {"process": BROWSERS, "title": ["YouTube", "Netflix", "넷플릭스", "Twitch", "치지직", "CHZZK", "Disney+",
                                    "TVING", "티빙", "wavve", "웨이브", "쿠팡플레이", "Coupang Play", "SOOP",
                                    "아프리카TV", "라프텔", "LAFTEL", "왓챠", "WATCHA"], "reaction": "popcorn"},
    {"process": BROWSERS, "title": ["Google Meet", "Meet -", "Zoom", "Webex"], "reaction": "meeting"},
    {"process": BROWSERS, "title": ["Claude", "ChatGPT", "Gemini", "Perplexity", "Copilot", "Codex", "DeepSeek", "뤼튼",
                                    "wrtn", "Grok", "NotebookLM"], "reaction": "ai"},
    {"process": BROWSERS, "title": ["Figma", "Canva", "Miro", "Excalidraw"], "reaction": "drawing"},
    {"process": BROWSERS, "title": ["Google Sheets", "Google 스프레드시트", "스프레드시트"], "reaction": "sheet"},
    {"process": BROWSERS, "title": ["Google Docs", "Google 문서", "Notion"], "reaction": "typing"},
    {"process": BROWSERS, "title": ["Gmail", "네이버 메일", "Daum 메일", "Outlook"], "reaction": "mail"},
    {"process": BROWSERS, "title": ["쿠팡", "Coupang", "11번가", "G마켓", "Gmarket", "옥션", "무신사", "29CM",
                                    "SSG", "네이버쇼핑", "네이버 쇼핑", "Amazon", "AliExpress", "알리익스프레스",
                                    "Temu", "오늘의집", "올리브영"], "reaction": "shopping"},
    {"process": BROWSERS, "title": ["GitHub", "Jupyter", "Colab", "Stack Overflow", "LeetCode", "백준"],
     "reaction": "focus"},
    {"process": BROWSERS, "title": [".pdf", "PDF"], "reaction": "reading"},
    {"process": ["Code.exe", "Cursor.exe", "devenv.exe", "pycharm64.exe", "idea64.exe", "rider64.exe",
                 "webstorm64.exe", "clion64.exe", "sublime_text.exe", "notepad++.exe", "Zed.exe", "Windsurf.exe",
                 "Arduino IDE.exe"], "reaction": "focus"},
    {"process": ["Hwp.exe", "WINWORD.EXE", "Notepad.exe", "Obsidian.exe", "Notion.exe", "Typora.exe",
                 "wordpad.exe", "Hword.exe"], "reaction": "typing"},
    {"process": ["vlc.exe", "PotPlayerMini64.exe", "PotPlayerMini.exe", "PotPlayer64.exe", "Video.UI.exe",
                 "mpc-hc64.exe", "mpc-be64.exe", "Netflix.exe", "Disney+.exe"], "reaction": "popcorn"},
    {"process": ["Spotify.exe", "Melon.exe", "MelOn.exe", "Genie.exe", "FLO.exe", "Bugs.exe", "iTunes.exe",
                 "AppleMusic.exe", "foobar2000.exe", "AIMP.exe", "Music.UI.exe"], "reaction": "music"},
    {"process": ["League of Legends.exe", "LeagueClientUx.exe", "VALORANT-Win64-Shipping.exe", "javaw.exe",
                 "Minecraft.Windows.exe", "MapleStory.exe", "Overwatch.exe", "RobloxPlayerBeta.exe",
                 "GenshinImpact.exe", "StarRail.exe", "ZenlessZoneZero.exe", "TslGame.exe", "LOSTARK.exe",
                 "osu!.exe", "steam.exe", "BlueArchive.exe", "Battle.net.exe", "Terraria.exe", "Stardew Valley.exe",
                 "eldenring.exe", "PalWorld-Win64-Shipping.exe", "fczf.exe", "suddenattack.exe"],
     "reaction": "gaming"},
    {"process": ["Zoom.exe", "CiscoCollabHost.exe", "webexmta.exe"], "reaction": "meeting"},
    {"process": ["KakaoTalk.exe", "Discord.exe", "slack.exe", "Telegram.exe", "LINE.exe", "WhatsApp.exe",
                 "ms-teams.exe", "Teams.exe", "Signal.exe", "Messenger.exe"], "reaction": "chat"},
    {"process": ["Photoshop.exe", "Illustrator.exe", "mspaint.exe", "CLIPStudioPaint.exe", "krita.exe",
                 "Figma.exe", "Aseprite.exe", "PaintDotNet.exe", "blender.exe", "SAI2.exe", "sai.exe",
                 "Affinity.exe", "Photo.exe", "Designer.exe", "Inkscape.exe", "AfterFX.exe", "Adobe Premiere Pro.exe"],
     "reaction": "drawing"},
    {"process": ["EXCEL.EXE", "Hcell.exe", "CalculatorApp.exe", "Calculator.exe", "scalc.exe"],
     "reaction": "sheet"},
    {"process": ["Acrobat.exe", "AcroRd32.exe", "SumatraPDF.exe", "FoxitPDFReader.exe", "FoxitPhantomPDF.exe",
                 "PDFXEdit.exe", "Kindle.exe", "Ridibooks.exe", "HwpViewer.exe"], "reaction": "reading"},
    {"process": ["WindowsTerminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "wsl.exe", "mintty.exe",
                 "alacritty.exe", "wezterm-gui.exe", "putty.exe", "conhost.exe"], "reaction": "terminal"},
    {"process": AI_APPS, "reaction": "ai"},
    {"process": ["OUTLOOK.EXE", "olk.exe", "HxOutlook.exe", "thunderbird.exe"], "reaction": "mail"},
    {"process": ["SamsungNotes.exe", "ONENOTE.EXE", "GoodNotes.exe", "Anki.exe", "Xodo.exe", "Notability.exe"],
     "reaction": "study"},
    {"process": ["POWERPNT.EXE", "Hshow.exe"], "reaction": "meeting"},
]


class Reactions:
    def __init__(self, cfg):
        self.enabled = cfg.get("enabled", True)
        self.rules = []
        for r in cfg.get("rules", DEFAULT_RULES):
            procs = r.get("process") or []
            if isinstance(procs, str):
                procs = [procs]
            titles = r.get("title") or []
            if isinstance(titles, str):
                titles = [titles]
            urls = r.get("url") or []
            if isinstance(urls, str):
                urls = [urls]
            self.rules.append(({p.lower() for p in procs}, [t.lower() for t in titles], [u.lower() for u in urls],
                               r.get("reaction")))

    def wants_url(self, process):
        """이 프로그램(브라우저)에 주소로 가르는 규칙이 있는가. 있을 때만 주소창을 읽는다."""
        process = (process or "").lower()
        return self.enabled and any(urls and (not procs or process in procs) for procs, _, urls, _ in self.rules)

    def match(self, process, title, url=""):
        if not self.enabled:
            return None
        process, title, url = (process or "").lower(), (title or "").lower(), (url or "").lower()
        if not process and not title:
            return None
        for procs, titles, urls, reaction in self.rules:
            if procs and process not in procs:
                continue
            if titles and not any(t in title for t in titles):
                continue
            if urls and not any(u in url for u in urls):
                continue
            return reaction if reaction in REACTIONS else None
        return None
