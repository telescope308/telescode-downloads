"""
Gecko Pet
-----------------
Windows 11 / 리눅스(X11) 데스크톱 위에 항상 떠 있는 2D 애니메이션 펫.

`Windows 11 AI 데스크톱 펫 프로젝트 기획서`의 로드맵 중
1단계(화면 위에 떠 있기), 2단계(이동 및 상태별 애니메이션),
3단계(채팅창, chat_window.py), 4단계(LLM 연결 - 로컬 Ollama, ollama_client.py),
5단계(SQLite 기억, memory.py), 6단계(CPU/RAM 상태 인식, pc_status.py)까지 구현한 버전입니다.
음성 인식/TTS(8단계)는 아직 없습니다. State 이름과 구조는 기획서의 "5. 캐릭터 상태 설계"를 따릅니다.

상태(state) 매핑 (스프라이트 시트 기준):
    idle          - 평상시 (앉아서 눈 깜빡이는 여러 프레임)
    walk          - 화면 위를 이동할 때
    angry         - 빠르게 뛰어다니는 모션 (기획서의 "angry"에 대응, 추후 이벤트 트리거용)
    happy         - 손을 흔드는 모션 (클릭했을 때)
    sad           - 우는 모션 (1시간 이상 펫과 상호작용이 없을 때)
    sleep         - 눈을 감은 모습 + Zzz (컴퓨터를 오래 사용하지 않을 때, Windows/리눅스 감지)
    working       - 노트북으로 코딩하는 모션 (Ollama 응답을 기다릴 때 + 코딩 앱을 쓰고 있을 때)
    worried       - 손짓하는 모션 (CPU/RAM 경고용)
    writing_docs  - 화난 표정으로 펜을 든 모션 (PPT/워드/한글 등 문서 작업 중일 때)
    reading_app   - 책 읽는 모션 (브라우저/PDF/메모 앱 등을 쓰고 있을 때)
"""

import math
import os
import random
import sys
import time
import platform

from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtGui import QPixmap, QIcon, QAction, QGuiApplication, QCursor, QColor, QTransform, QFontMetrics
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QVBoxLayout,
    QMenu,
    QSystemTrayIcon,
    QMessageBox,
    QGraphicsDropShadowEffect,
)

from memory import PetMemory
import pc_status
import app_detect
import window_detect
from chat_window import ChatWindow

# ---------------------------------------------------------------------------
# 설정
# ---------------------------------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SPRITE_DIR = os.path.join(BASE_DIR, "assets", "sprites")
DB_PATH = os.path.join(BASE_DIR, "gecko_pet_memory.db")

SCALE = 0.55  # 스프라이트 확대 배율 (이전보다 더 작게)
FRAME_SIZE = (192, 208)  # 원본 스프라이트 한 칸 크기
SPRITE_W = int(FRAME_SIZE[0] * SCALE)
SPRITE_H = int(FRAME_SIZE[1] * SCALE)
BUBBLE_AREA_H = 60
WINDOW_W = max(190, SPRITE_W)
WINDOW_H = SPRITE_H + BUBBLE_AREA_H

# 프레임 전환 속도(ms). 값이 클수록 천천히 움직입니다.
ANIM_FPS_MS = {
    "idle": 420,
    "walk": 220,
    "walk_left": 220,
    "walk_right": 220,
    "angry": 150,
    "happy": 260,
    "surprised": 180,
    "sad": 380,
    "sleep": 1400,
    "working": 380,
    "working_left": 380,
    "working_right": 380,
    "worried": 420,
    "writing_docs": 260,
    "reading_app": 420,
}

# 자율행동 타이밍 (초) — 값이 클수록 펫이 차분하게, 뜸하게 움직입니다.
FLOURISH_MIN, FLOURISH_MAX = 25, 55      # 랜덤 감정 표현 간격
WALK_MIN, WALK_MAX = 35, 80              # 랜덤 이동 간격
WALK_STEP_PX = 2                         # 걸을 때 한 스텝에 움직이는 픽셀 (작을수록 느림)
WALK_DASH_STEP_PX = 3                    # 빠르게 뛸 때(angry) 스텝
WALK_STEP_INTERVAL_MS = 28               # 스텝 사이 간격 (클수록 느림)
DASH_PROBABILITY = 0.12                  # 이동할 때 빠르게 뛸 확률
NUDGE_AFTER_SEC = 300                    # 5분 동안 상호작용 없으면 "말 걸어보세요" 넛지
SAD_AFTER_SEC = 3600                     # 1시간 동안 상호작용 없으면 시무룩
SLEEP_AFTER_IDLE_SEC = 600               # 컴퓨터를 10분 이상 안 쓰면 잠듦
POLL_MS = 5000                           # 상태 체크 주기
PC_POLL_MS = 7000                        # PC 상태(CPU/RAM) 체크 주기 (좀 더 자주 확인)
PC_WARNING_COOLDOWN_SEC = 240            # worried 상태를 다시 트리거하기까지 최소 간격
GAZE_POLL_MS = 900                       # 마우스 커서 방향을 확인하는 주기 (느긋하게)
GAZE_MARGIN_PX = 130                     # 커서가 이만큼 확실히 벗어나야 방향 전환을 고려함 (도로 갔다갔다 방지)
GAZE_DEBOUNCE_TICKS = 2                  # 같은 방향이 이만큼 연속으로 감지돼야 실제로 고개를 돌림
APP_POLL_MS = 4000                       # 지금 활성화된 프로그램(앱) 확인 주기

# 이동 중(걷기/빠르게 뛰기) 상태들. 이동 중에는 시선 추적 등 다른 로직이 방향을 건드리지 않음.
WALK_STATES = ("walk", "walk_left", "walk_right", "angry")

# ---------------------------------------------------------------------------
# 자율 행동 / 선제적 대화 (기획서 7단계): PC 상태·시간대·친밀도에 따라
# 게코가 먼저 채팅창을 열고 말을 겁니다.
# ---------------------------------------------------------------------------
PROACTIVE_POLL_MS = 60000                # 선제적 대화 조건은 1분마다 확인
PROACTIVE_COOLDOWN_SEC = 3 * 3600        # 한 번 먼저 말 걸면 최소 이만큼은 다시 안 함
MORNING_HOUR = 9                         # 이 시각 이후 하루 한 번 아침 인사
NIGHT_HOUR = 23                          # 이 시각 이후 하루 한 번 야간 인사(너무 늦게까지 켜져있으면)
PC_WARNING_STREAK_FOR_CHAT = 8           # PC 경고가 이만큼 연속되면 채팅창을 열고 말을 검 (7초 주기 기준 약 1분)
AFFECTION_CHAT_THRESHOLD = 10            # 이 친밀도 이상일 때만 심심하면 먼저 말 걸기 시도
AFFECTION_CHAT_MIN_NEGLECT_SEC = 900     # 너무 방금 대화했으면 또 걸지 않도록
AFFECTION_CHAT_PROBABILITY = 0.15        # 조건 만족 시에도 매번 걸지 않도록 확률을 둠

# "읽는 중(reading_app)" 상태일 때 완전히 멈춰있지 않도록 좌우로 살짝만 흔들리게 함
SWAY_INTERVAL_MS = 400
SWAY_TILT_DEG = 7          # 좌우로 이만큼 살짝 기울어짐 (각도)
SWAY_STEP = 0.5
SWAY_STATES = ("reading_app",)

# ---------------------------------------------------------------------------
# 중력 & 다른 창(프로그램 창) 위에 올라타기 (Windows / 리눅스 X11 확장 기능)
# 다른 창의 "내용"은 전혀 읽지 않고, 창의 테두리 좌표(어디에 떠 있는지)만 확인해서
# 그 창 윗면을 하나의 "발판"처럼 취급합니다. 실제 점프 동작(도약 모션)은 없어서
# 살짝 높은 턱 정도는 걷다가 자동으로 올라서지만, 훨씬 높이 떠 있는 창 위로
# 뛰어오르지는 못해요 — 대신 사용자가 직접 펫을 그 창 위로 옮겨주면(드래그),
# 그 뒤로는 중력에 의해 자연스럽게 그 창을 발판 삼아 서 있거나, 창이 닫히거나
# 옮겨지면 다시 아래로 떨어집니다.
# ---------------------------------------------------------------------------
GRAVITY_ENABLED = True
GRAVITY_POLL_MS = 16              # 낙하 갱신 주기(약 60fps) — 너무 뜸하면 뚝뚝 끊겨 보임
GRAVITY_ACCEL = 1600.0            # 낙하 가속도 (px/초^2)
GRAVITY_MAX_FALL_SPEED = 900.0    # 최고 낙하 속도 (px/초)
STEP_UP_TOLERANCE_PX = 40         # 이보다 낮은 턱(창 위)은 걷다가 자동으로 '쓱' 올라섬
STEP_UP_SPEED = 500.0             # 턱을 올라설 때 부드럽게 보정하는 속도 (px/초)
WINDOW_SCAN_MS = 1200             # 다른 창들의 위치를 다시 스캔하는 주기(ms)
MIN_PLATFORM_W = 80               # 이보다 작은 창(알림창 등)은 발판으로 취급하지 않음
MIN_PLATFORM_H = 40
FOOT_PAD_PX = 8                   # 스프라이트 그림 아래 투명 여백(화면 기준 px)

# 말풍선 기본/최대 높이. 대사가 길면 이 안에서 자동으로 늘어남(잘리지 않도록).
MAX_BUBBLE_AREA_H = 132

# 활성 앱 이름(exe, 소문자) -> 펫 상태. 창 내용은 전혀 읽지 않고 실행 파일 이름만 봅니다.
APP_STATE_MAP = {
    # 문서 작업 -> 화난 표정으로 펜 든 모션
    "powerpnt.exe": "writing_docs",
    "winword.exe": "writing_docs",
    "excel.exe": "writing_docs",
    "hwp.exe": "writing_docs",
    "hwpx.exe": "writing_docs",
    "hancomoffice.exe": "writing_docs",
    "notepad.exe": "writing_docs",
    "notion.exe": "writing_docs",
    "obsidian.exe": "writing_docs",
    # 코딩 작업 -> 기존 "컴퓨터(노트북) 도마뱀" 모션 재사용
    "studio64.exe": "working",       # Android Studio
    "pycharm64.exe": "working",
    "pycharm.exe": "working",
    "python.exe": "working",
    "pythonw.exe": "working",
    "code.exe": "working",           # VS Code
    "devenv.exe": "working",         # Visual Studio
    "idea64.exe": "working",         # IntelliJ IDEA
    "webstorm64.exe": "working",
    "clion64.exe": "working",
    "sublime_text.exe": "working",
    "notepad++.exe": "working",
    "cursor.exe": "working",
    "windowsterminal.exe": "working",
    "cmd.exe": "working",
    "powershell.exe": "working",
    # 브라우저/문서 뷰어 -> 책 읽는 모션
    "chrome.exe": "reading_app",
    "msedge.exe": "reading_app",
    "firefox.exe": "reading_app",
    "whale.exe": "reading_app",      # 네이버 웨일
    "brave.exe": "reading_app",
    "acrobat.exe": "reading_app",
    "acrord32.exe": "reading_app",
    # 메신저/메일 -> 역시 "읽는 중" 모션으로 재사용
    "outlook.exe": "reading_app",
    "slack.exe": "reading_app",
    "discord.exe": "reading_app",
    "kakaotalk.exe": "reading_app",
}

# 리눅스 프로그램 이름(소문자) -> 펫 상태. Windows 표와 같은 기준으로 맞춰둠.
APP_STATE_MAP.update({
    # 문서 작업
    "soffice.bin": "writing_docs",       # LibreOffice (Writer/Calc/Impress)
    "libreoffice": "writing_docs",
    "onlyoffice": "writing_docs",
    "desktopeditors": "writing_docs",    # ONLYOFFICE
    "wps": "writing_docs",
    "gedit": "writing_docs",
    "gnome-text-editor": "writing_docs",
    "kate": "writing_docs",
    "kwrite": "writing_docs",
    "mousepad": "writing_docs",
    "xed": "writing_docs",
    "pluma": "writing_docs",
    "obsidian": "writing_docs",
    "notion-app": "writing_docs",
    # 코딩
    "code": "working",                   # VS Code
    "code-oss": "working",
    "codium": "working",
    "cursor": "working",
    "zed": "working",
    "zed-editor": "working",
    "sublime_text": "working",
    "pycharm": "working",
    "idea": "working",
    "webstorm": "working",
    "clion": "working",
    "goland": "working",
    "rider": "working",
    "studio": "working",                 # Android Studio
    "nvim": "working",
    "vim": "working",
    "emacs": "working",
    "gnome-terminal-server": "working",
    "kgx": "working",                    # GNOME Console
    "ptyxis": "working",
    "konsole": "working",
    "xfce4-terminal": "working",
    "tilix": "working",
    "terminator": "working",
    "alacritty": "working",
    "kitty": "working",
    "wezterm-gui": "working",
    "foot": "working",
    "xterm": "working",
    # 브라우저/문서 뷰어/메신저
    "firefox": "reading_app",
    "firefox-esr": "reading_app",
    "firefox-bin": "reading_app",
    "chrome": "reading_app",
    "chromium": "reading_app",
    "chromium-browser": "reading_app",
    "brave": "reading_app",
    "msedge": "reading_app",
    "vivaldi-bin": "reading_app",
    "whale": "reading_app",
    "evince": "reading_app",
    "papers": "reading_app",
    "okular": "reading_app",
    "atril": "reading_app",
    "xreader": "reading_app",
    "thunderbird": "reading_app",
    "evolution": "reading_app",
    "slack": "reading_app",
    "discord": "reading_app",
    "telegram-desktop": "reading_app",
    "signal-desktop": "reading_app",
})

QUOTES = {
    "idle": [
        "오늘 날씨 완전 좋아용 ☀️",
        "심심하면 저 콕 눌러보세용",
        "저 여기 있어용~ 헤헤",
        "꾸벅... 졸리진 않아용",
        "오늘은 뭐 하고 지내세용?",
        "저를 콕콕 두 번 누르면 얘기할 수 있어용",
        "가만히 있는 것도 은근 재밌어용 ㅎㅎ",
        "심심할 땐 저랑 눈 마주쳐요 👀",
        "오늘도 화이팅이에용, 헤헤",
        "히히, 그냥 있어봤어용~",
        "저 지금 기분 좋아용, 왜냐면 그냥이에용 헤헤",
        "꼬리 살랑살랑~ 저 보이세용?",
        "오늘의 저는 백 점이에용 ㅎㅎ",
        "음냐... 아 안 잤어용! 눈만 감았어용",
        "저랑 눈 마주치면 기분 좋아져요, 헤헤",
        "이 자리 완전 맘에 들어용~",
    ],
    "happy": [
        "반가워용! 🦎💛",
        "불러줘서 고마워용, 헤헤",
        "오늘 기분 완전 최고예용",
        "당신 덕분에 힘이 불끈 나요",
        "저랑 놀아줘서 고마워요, 짱이에요",
        "히히 기분 좋아용~",
        "심장이 콩닥콩닥해요, 좋아서 그런거예용 헤헤",
        "저 지금 완전 방긋 웃고 있어요 😄",
        "꺄 좋아용좋아용, 한 번 더 눌러주세요!",
        "당신 최고예용, 진짜루",
        "오늘 하루 중에 제일 행복한 순간이에용 ㅎㅎ",
    ],
    "surprised": [
        "으악 깜짝이야?!",
        "뭐, 뭐지 방금 그 소리는?!",
        "심장 떨어질 뻔했어요 헉",
    ],
    "sad": [
        "저 좀 잊으신 거 아니죠...? 흑",
        "심심해요... 놀아주세용",
        "혼자 있으니까 좀 외로워요",
        "한 번만 콕 눌러주세요... 네?",
        "저 삐진거 아니에요... 그냥 조금 서운해요 ㅠㅠ",
        "흑흑, 저 여기 있는데 아무도 안 봐줘요",
        "심심함이 콕콕 쌓이고 있어용...",
        "잠깐이라도 좋으니 저 좀 봐주세요, 네...?",
    ],
    "sleep": [
        "Zzz... 쿨쿨...",
        "새근새근...",
        "조용히 꿈꾸는 중이에용",
        "꿈나라 여행 중 ✨",
        "쿨쿨... 베개 폭신해용",
        "음냐음냐... 맛있는 꿈 꾸는 중이에용",
        "조용히조용히... 깨우지 마세용, 헤헤",
        "쿨... 오늘도 잘 자고 있어용",
    ],
    "working": [
        "코딩 중이니 방해 금지예용! 🧑‍💻",
        "버그 잡는 중... 요 녀석 어디 있니",
        "좋은 아이디어가 떠올랐어요! 💡",
        "오늘도 커밋 가즈아 ✊",
        "생각 중이에용, 조금만 기다려주세요",
        "터미널 명령어 멋있어요 ㅎㅎ",
        "에러 나면 저한테 화풀이해도 돼용",
        "타다다닥 타이핑 소리 듣기 좋아용",
        "이 함수... 뭔가 어려워 보여용 화이팅!",
        "오늘도 열심히 하는 모습 멋있어요 ✨",
        "저장은 하셨어요? 헤헤 그냥 물어봤어용",
    ],
    "worried": [
        "음... 이거 좀 볼게요 🤔",
        "뭔가 쪼끔 이상한데...?",
        "확인해볼게용",
        "이거 괜찮은 걸까요...?",
        "흐음... 저도 같이 고민해볼게용",
        "잠깐만요, 뭔가 짚이는 게 있어요",
        "이거 다시 한 번 보는 게 좋을 것 같아용",
    ],
    "wake": [
        "잘 잤다! 다시 나왔어용 ㅎㅎ",
        "일어났어요~ 뿅",
        "다시 만나서 반가워요!",
        "눈 비비적... 개운하게 잘 잤어용",
        "다시 팔팔해졌어요, 헤헤",
    ],
    "writing_docs": [
        "이 문서... 살짝 맘에 안 드는데요 😤",
        "왜 자꾸 줄이 안 맞을까요, 흠",
        "발표자료 화이팅이에용!",
        "글씨체 하나로 30분째... 아이고",
        "표 정렬은 언제 봐도 힘들어요",
        "메모 정리하시는 거예용? 저도 도와드리고 싶어요",
        "오타 없나 저도 같이 봐드릴까요? 헤헤",
        "문서 작업 진짜 대단해요, 저는 못할 것 같아용",
        "줄바꿈 하나에 인생이 걸린 기분이죠, 응원해요",
    ],
    "reading_app": [
        "오, 뭐 읽고 계세용?",
        "저도 같이 읽어도 될까요? 헤헤",
        "집중하시는 모습 멋져요 ✨",
        "좋은 글이었으면 좋겠네용",
        "저도 옆에서 조용히 읽는 척 할게용",
        "새 메시지 왔어용?",
        "너무 오래 보면 눈 좀 쉬어주세요",
        "재밌는 내용이면 저한테도 알려주세용",
        "고개 갸웃갸웃, 뭔가 흥미로운가봐용",
        "눈이 반짝반짝하시네요, 재밌나봐요 ㅎㅎ",
    ],
    "nudge": [
        "고민되는 거 있으면 저한테 물어보세용! 🥺",
        "심심하면 저 콕콕 두 번 눌러서 말 걸어보세요",
        "저 여기 있어용, 얘기하고 싶으면 불러주세요 💛",
        "저랑 얘기하면 기분 좋아질지도 몰라용, 헤헤",
        "가끔은 저한테도 말 걸어주세요, 기다리고 있어요",
    ],
    # 아래부터는 펫이 "먼저" 채팅창을 열고 거는 선제적 대화 대사들
    "proactive_morning": [
        "좋은 아침이에용! 오늘도 화이팅하세요 ☀️",
        "일어나셨네용, 오늘 하루도 잘 부탁해요!",
        "굿모닝~ 오늘은 어떤 하루가 될까요?",
    ],
    "proactive_night": [
        "아직도 컴퓨터 하고 계세요? 너무 늦게까지 무리하지 마세용 🌙",
        "슬슬 쉬어야 할 시간 아니에용? 걱정돼요",
        "밤이 늦었어요, 오늘 하루도 고생 많으셨어요",
    ],
    "proactive_pc_warning": [
        "컴퓨터가 계속 힘들어하는 것 같아요... 잠깐 확인해보실래요?",
        "아까부터 계속 버벅이는데, 무거운 프로그램 너무 많이 켜신 거 아니에용?",
        "PC가 좀 지친 것 같아요, 잠깐 정리해주면 좋을 것 같아요",
    ],
    "proactive_affection": [
        "저랑 얘기 안 한지 좀 됐네용, 심심해서 먼저 왔어요 헤헤",
        "요즘 저랑 많이 친해진 것 같아서 괜히 말 걸어봤어요!",
        "딱히 할 말은 없는데... 그냥 불러봤어요 ㅎㅎ",
    ],
}

# CPU/RAM 경고일 때는 실제 수치를 넣어서 말하므로 별도로 관리
def pc_warning_quote(status):
    return status["warning"] or "PC 상태를 확인해볼게요"


def resource_frames(state):
    """지정한 상태 폴더 안의 프레임 파일 경로를 정렬해서 반환."""
    folder = os.path.join(SPRITE_DIR, state)
    if not os.path.isdir(folder):
        return []
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith(".png"))
    return [os.path.join(folder, f) for f in files]


# ---------------------------------------------------------------------------
# 시스템 유휴 시간(초) 감지 (Windows: GetLastInputInfo / 리눅스: XScreenSaver·GNOME)
# ---------------------------------------------------------------------------


def _mirror_h(image):
    """QImage 좌우 반전. 새 PySide6(6.9+)에서는 mirrored()가 deprecated라 flipped()를 씀."""
    if hasattr(image, "flipped"):
        return image.flipped(Qt.Orientation.Horizontal)
    return image.mirrored(True, False)


def get_system_idle_seconds():
    """마지막 마우스/키보드 입력 이후 지난 시간(초). 확인할 수 없으면 0을 반환."""
    if platform.system() == "Linux":
        try:
            import linux_desktop

            return linux_desktop.get_idle_seconds()
        except Exception:
            return 0
    if platform.system() != "Windows":
        return 0
    try:
        import ctypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            millis = ctypes.windll.kernel32.GetTickCount() - info.dwTime
            return millis / 1000.0
    except Exception:
        pass
    return 0


# ---------------------------------------------------------------------------
# 메인 펫 위젯
# ---------------------------------------------------------------------------


class GeckoPet(QWidget):
    def __init__(self):
        super().__init__()
        self._said_sad = False
        self._saved_mood = None
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(WINDOW_W, WINDOW_H)

        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - WINDOW_W - 40, screen.bottom() - WINDOW_H - 10)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.bubble = QLabel("", self)
        self.bubble.setFixedHeight(BUBBLE_AREA_H)
        self.bubble.setAlignment(Qt.AlignCenter)
        self.bubble.setWordWrap(True)
        self.bubble.setStyleSheet(
            """
            QLabel {
                background-color: #fff6da;
                border: 2px solid #f3bb3d;
                border-radius: 16px;
                padding: 6px 12px;
                font-size: 12.5px;
                font-weight: 600;
                color: #6b4a20;
            }
            """
        )
        bubble_shadow = QGraphicsDropShadowEffect(self.bubble)
        bubble_shadow.setBlurRadius(16)
        bubble_shadow.setOffset(0, 3)
        bubble_shadow.setColor(QColor(120, 90, 30, 90))
        self.bubble.setGraphicsEffect(bubble_shadow)
        # 말풍선이 숨겨져 있어도 자리는 그대로 차지하게 함. 안 그러면 숨겨질 때 레이아웃이
        # 스프라이트를 창 가운데로 옮겨서, 펫 발밑이 창 아래쪽보다 30px쯤 위에 떠버림
        # (다른 창 위에 올라탔을 때 붕 떠 보이던 원인).
        bubble_policy = self.bubble.sizePolicy()
        bubble_policy.setRetainSizeWhenHidden(True)
        self.bubble.setSizePolicy(bubble_policy)
        self.bubble.hide()
        layout.addWidget(self.bubble)

        self.sprite_label = QLabel(self)
        self.sprite_label.setAlignment(Qt.AlignCenter)
        self.sprite_label.setFixedSize(WINDOW_W, SPRITE_H)
        layout.addWidget(self.sprite_label)

        # ---- 프레임 캐시 ----
        self.frames = {}       # state -> [QPixmap, ...] (오른쪽을 보는 원본)
        self.frames_flip = {}  # state -> [QPixmap, ...] (왼쪽을 보는 반전본, 지연 생성)
        _SPLIT_LATER = ("walk_left", "walk_right", "working_left", "working_right")
        for state in ANIM_FPS_MS:
            if state in _SPLIT_LATER:
                continue  # 원본 폴더 하나에서 미리 좌/우 두 방향을 만들어 둠 (아래)
            pixmaps = [QPixmap(p) for p in resource_frames(state)]
            self.frames[state] = pixmaps if pixmaps else [QPixmap()]

        # 걷기: walk 폴더의 원본 시트가 사실 위쪽 절반(오른쪽 보고 걷기) +
        # 아래쪽 절반(왼쪽 보고 걷기)이 이미 따로 그려진 시트라서, 절반씩 잘라서
        # 각자 다른 상태로 씀 (전체를 다 뒤집으면 절반은 다시 방향이 뒤집혀서 왔다갔다해 보임).
        walk_base = self.frames.get("walk") or [QPixmap()]
        half = max(1, len(walk_base) // 2)
        self.frames["walk_right"] = walk_base[:half] if len(walk_base) > 1 else walk_base
        self.frames["walk_left"] = walk_base[half:] if len(walk_base) > 1 else walk_base

        # 코딩 중(working): 원본은 방향 구분 없이 한 벌뿐이라, 오른쪽은 그대로 쓰고
        # 왼쪽은 한 번만 미리 반전해서 만들어 둠. 이후엔 마우스 커서를 따라 매 프레임
        # 다시 뒤집지 않고, "코딩 중" 상태에 처음 들어갈 때 딱 한 번만 방향을 정함
        # (계속 뒤집히면서 왔다갔다해 보이는 것을 방지).
        working_base = self.frames.get("working") or [QPixmap()]
        self.frames["working_right"] = working_base
        self.frames["working_left"] = [
            QPixmap.fromImage(_mirror_h(p.toImage())) for p in working_base
        ]

        # ---- 기억 (SQLite) ----
        self.memory = PetMemory(DB_PATH)
        stored_last_interaction = self.memory.get_last_interaction_at()
        self.affection = self.memory.get_affection()

        # ---- PC 상태 인식 ----
        pc_status.prime()
        self.last_pc_warning_at = 0.0

        # ---- 상태 ----
        self.state = "idle"
        self.facing_left = False
        self.frame_index = 0
        self.busy_until = 0.0          # 이 시각까지는 랜덤 감정표현/걷기로 상태를 덮어쓰지 않음
        # 이전 실행에서 기록이 있으면 그 시간을 이어받고, 없으면 지금을 기준으로 시작
        self.last_petted_at = stored_last_interaction or time.time()
        self.was_sleeping = False
        self.nudged_since_interaction = False   # 5분 넛지를 한 번만 보여주기 위한 플래그
        self.app_forced_state = None            # 지금 활성 앱이 원하는 상태 (없으면 None)
        self._gaze_pending_dir = None            # 시선 방향 전환 디바운스용
        self._gaze_pending_count = 0

        # ---- 선제적 대화용 상태 ----
        self.pc_warning_streak = 0
        self.last_proactive_chat_at = 0.0
        self._sway_phase = 0
        self._sway_angle = 0.0
        self._walk_token = 0    # 진행 중인 걷기를 취소할 때 증가시켜서 예전 step()들을 무효화함

        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._advance_frame)
        self._restart_anim_timer()

        self.mood_timer = QTimer(self)
        self.mood_timer.timeout.connect(self._poll_mood)
        self.mood_timer.start(POLL_MS)

        self.flourish_timer = QTimer(self)
        self.flourish_timer.setSingleShot(True)
        self.flourish_timer.timeout.connect(self._random_flourish)
        self._schedule_flourish()

        self.walk_timer = QTimer(self)
        self.walk_timer.setSingleShot(True)
        self.walk_timer.timeout.connect(self._start_random_walk)
        self._schedule_walk()

        self.pc_timer = QTimer(self)
        self.pc_timer.timeout.connect(self._poll_pc_status)
        self.pc_timer.start(PC_POLL_MS)

        self.gaze_timer = QTimer(self)
        self.gaze_timer.timeout.connect(self._update_gaze)
        self.gaze_timer.start(GAZE_POLL_MS)

        self.app_timer = QTimer(self)
        self.app_timer.timeout.connect(self._poll_active_app)
        self.app_timer.start(APP_POLL_MS)

        self.proactive_timer = QTimer(self)
        self.proactive_timer.timeout.connect(self._poll_proactive_chat)
        self.proactive_timer.start(PROACTIVE_POLL_MS)

        self.sway_timer = QTimer(self)
        self.sway_timer.timeout.connect(self._update_sway)
        self.sway_timer.start(SWAY_INTERVAL_MS)

        # ---- 중력 & 다른 창 위 올라타기용 상태 ----
        self._cached_platforms = []       # [(left, top, right, bottom), ...] 다른 창들
        self._last_window_scan_at = 0.0
        self._fall_speed = 0.0
        self._is_falling = False

        if GRAVITY_ENABLED:
            self.gravity_timer = QTimer(self)
            self.gravity_timer.timeout.connect(self._poll_gravity)
            self.gravity_timer.start(GRAVITY_POLL_MS)

        self._drag_offset = None
        self.chat_window = None

        self._render_frame()

    # ------------------------------------------------------------------
    # 대화창 (로컬 Ollama 연결)
    # ------------------------------------------------------------------

    def open_chat(self):
        self._cancel_walk()
        if self.chat_window is None:
            self.chat_window = ChatWindow(self)
        self.chat_window.show()
        self.chat_window.raise_()
        self.chat_window.activateWindow()

    # ------------------------------------------------------------------
    # 애니메이션 / 렌더링
    # ------------------------------------------------------------------

    def _restart_anim_timer(self):
        self.anim_timer.start(ANIM_FPS_MS.get(self.state, 200))

    def _advance_frame(self):
        frames = self.frames.get(self.state) or [QPixmap()]
        self.frame_index = (self.frame_index + 1) % len(frames)
        self._render_frame()

    def _render_frame(self):
        frames = self.frames.get(self.state) or [QPixmap()]
        if self.frame_index >= len(frames):
            self.frame_index = 0
        pix = frames[self.frame_index]
        if pix.isNull():
            return

        # walk_left/walk_right는 이미 방향별로 미리 만들어 둔 프레임이라 여기서 또 뒤집지 않음
        if self.facing_left and self.state not in (
            "walk_left",
            "walk_right",
            "working_left",
            "working_right",
        ):
            cache = self.frames_flip.setdefault(self.state, {})
            flipped = cache.get(self.frame_index)
            if flipped is None:
                flipped = QPixmap.fromImage(_mirror_h(pix.toImage()))
                cache[self.frame_index] = flipped
            pix = flipped

        scaled = pix.scaled(
            WINDOW_W,
            SPRITE_H,
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )

        if self.state in SWAY_STATES and self._sway_angle:
            transform = QTransform().rotate(self._sway_angle)
            scaled = scaled.transformed(transform, Qt.SmoothTransformation)

        self.sprite_label.setPixmap(scaled)

    def _is_state(self, name):
        """self.state가 논리적으로 name 상태인지 확인.
        working_left/working_right 는 방향만 다를 뿐 둘 다 "working" 으로 취급함
        (그래야 방향 판단 후 계속 같은 걸로 착각해서 다시 뒤집는 일이 없음)."""
        if self.state == name:
            return True
        if name == "working" and self.state in ("working_left", "working_right"):
            return True
        return False

    def set_state(self, state, hold_seconds=0.0):
        """상태를 바꾼다. hold_seconds > 0 이면 그 시간 동안 다른 자동 상태전환을 막는다."""
        if state == "working" and not self._is_state("working"):
            # "코딩 중"으로 새로 들어갈 때만 방향을 한 번 정하고, 그 뒤로는 안 바꿈
            # (마우스를 계속 움직여도 코딩 중엔 왔다갔다 뒤집히지 않도록).
            state = "working_left" if self.facing_left else "working_right"

        if state not in self.frames:
            return
        if self.state != state:
            self.state = state
            self.frame_index = 0
            self._restart_anim_timer()
            self._render_frame()
        if hold_seconds:
            self.busy_until = max(self.busy_until, time.time() + hold_seconds)

    # ------------------------------------------------------------------
    # 살짝 흔들리기: "읽는 중"처럼 완전히 정지된 상태가 심심해 보이지 않도록
    # ------------------------------------------------------------------

    def _update_sway(self):
        if self.state not in SWAY_STATES or self._drag_offset is not None:
            if self._sway_angle != 0:
                self._sway_angle = 0.0
                self._render_frame()  # 기울기 원상복구
            self._sway_phase = 0
            return

        self._sway_phase += 1
        self._sway_angle = SWAY_TILT_DEG * math.sin(self._sway_phase * SWAY_STEP)
        self._render_frame()

    # ------------------------------------------------------------------
    # 시선 처리: 마우스 커서가 있는 쪽을 바라보게 함
    # ------------------------------------------------------------------

    def _update_gaze(self):
        # 걷는 중(walk/angry)이거나 드래그 중일 때는 이동 방향/드래그가 우선이라 건드리지 않음
        if self.state in WALK_STATES or self._drag_offset is not None:
            return

        cursor_x = QCursor.pos().x()
        pet_center_x = self.x() + WINDOW_W // 2

        # 커서가 중앙 근처(데드존)에 있으면 방향을 정하지 않고 지금 보고 있는 쪽을 유지함
        # -> 마우스가 살짝만 움직여도 계속 홱홱 뒤집히는 것을 방지
        if cursor_x < pet_center_x - GAZE_MARGIN_PX:
            candidate = True
        elif cursor_x > pet_center_x + GAZE_MARGIN_PX:
            candidate = False
        else:
            candidate = None

        if candidate is None or candidate == self.facing_left:
            self._gaze_pending_dir = None
            self._gaze_pending_count = 0
            return

        # 같은 방향이 몇 번 연속으로 감지돼야 실제로 고개를 돌림 (순간적인 왔다갔다 방지)
        if candidate == self._gaze_pending_dir:
            self._gaze_pending_count += 1
        else:
            self._gaze_pending_dir = candidate
            self._gaze_pending_count = 1

        if self._gaze_pending_count >= GAZE_DEBOUNCE_TICKS:
            self.facing_left = candidate
            self._render_frame()
            self._gaze_pending_dir = None
            self._gaze_pending_count = 0

    # ------------------------------------------------------------------
    # 말풍선
    # ------------------------------------------------------------------

    def say(self, text, duration_ms=3000):
        self.bubble.setText(text)
        self._fit_bubble_height(text)
        self.bubble.show()
        # 말풍선 숨김 타이머는 하나만 씀 — 대사가 연달아 나오면 이전 대사의 타이머가
        # 새 대사를 일찍 지워버리던 문제 방지
        if getattr(self, "_bubble_timer", None) is None:
            self._bubble_timer = QTimer(self)
            self._bubble_timer.setSingleShot(True)
            self._bubble_timer.timeout.connect(self._hide_bubble)
        self._bubble_timer.start(duration_ms)

    def _hide_bubble(self):
        self.bubble.hide()
        self._resize_bubble_area(BUBBLE_AREA_H)  # 원래 높이로 복구

    def _resize_bubble_area(self, new_bubble_h):
        """말풍선 높이를 바꾸고, 그만큼 창 전체 높이도 같이 늘리거나 줄임.
        스프라이트(펫 본체)가 화면상에서 위아래로 튀지 않도록, 창의 '아래쪽'을
        기준점으로 고정한 채 위쪽으로만 늘어나게(또는 줄어들게) 함."""
        new_total_h = SPRITE_H + new_bubble_h
        if self.bubble.height() == new_bubble_h and self.height() == new_total_h:
            return
        bottom = self.y() + self.height()
        self.bubble.setFixedHeight(new_bubble_h)
        # 그냥 resize()만 하면, 말풍선이 커졌을 때 레이아웃이 잡아둔 "최소 높이"가 아직
        # 안 풀려서 줄어들지 않는 경우가 있었음(말풍선이 사라져도 창이 큰 채로 남아서
        # 펫이 화면 아래로 밀려 내려가던 버그). 창 크기를 직접 고정해서 확실히 바꿈.
        self.setFixedSize(WINDOW_W, new_total_h)
        self.move(self.x(), bottom - new_total_h)

    def _fit_bubble_height(self, text):
        """대사가 길면 말풍선(및 창)을 조금 더 키워서 글자가 잘리지 않게 함
        (최대 MAX_BUBBLE_AREA_H까지만 — 그 이상 긴 대사는 애초에 짧게 쓰는 게 좋음)."""
        fm = self.bubble.fontMetrics()
        inner_w = max(40, WINDOW_W - 40)  # 좌우 패딩/보더 감안한 실제 줄바꿈 폭
        rect = fm.boundingRect(0, 0, inner_w, 10000, Qt.TextWordWrap, text)
        needed_h = rect.height() + 28  # 위아래 패딩/보더 여유
        new_h = max(BUBBLE_AREA_H, min(needed_h, MAX_BUBBLE_AREA_H))
        self._resize_bubble_area(new_h)

    def say_for_state(self, state, duration_ms=3000):
        pool = QUOTES.get(state)
        if pool:
            self.say(random.choice(pool), duration_ms)

    # ------------------------------------------------------------------
    # 자율 행동: 랜덤 감정 표현
    # ------------------------------------------------------------------

    def _schedule_flourish(self):
        delay = random.randint(FLOURISH_MIN, FLOURISH_MAX) * 1000
        self.flourish_timer.start(delay)

    def _random_flourish(self):
        if time.time() < self.busy_until or self.state == "sleep" or self.state in WALK_STATES:
            self._schedule_flourish()
            return
        choice = random.choice(["happy", "worried", "working"])
        self.set_state(choice, hold_seconds=2.6)
        self.say_for_state(choice, 2400)
        QTimer.singleShot(2600, self._back_to_idle_if_free)
        self._schedule_flourish()

    def _back_to_idle_if_free(self):
        if time.time() >= self.busy_until and self.state not in (("sleep", "sad") + WALK_STATES):
            self.set_state(self.app_forced_state or "idle")

    def mark_interaction(self):
        """펫과 실제로 상호작용했을 때(클릭, 대화 등) 호출. 시무룩/넛지 타이머를 리셋함."""
        self.last_petted_at = time.time()
        self.nudged_since_interaction = False
        self._said_sad = False

    # ------------------------------------------------------------------
    # 자율 행동: 화면 위를 랜덤하게 이동
    # ------------------------------------------------------------------

    def _schedule_walk(self):
        delay = random.randint(WALK_MIN, WALK_MAX) * 1000
        self.walk_timer.start(delay)

    def _cancel_walk(self):
        """지금 걷는/뛰는 중이면 즉시 멈추고 앉은 모습으로 바꿈
        (상호작용했는데 애니메이션은 계속 걷는 것처럼 제자리걸음 하던 문제 방지)."""
        if self.state in WALK_STATES:
            self._walk_token += 1  # 진행 중이던 step() 반복을 무효화함
            self.busy_until = 0
            self.set_state("idle")  # 붙잡거나 만지면 바로 앉은 모습으로
            self._schedule_walk()  # 다음 걷기는 다시 랜덤하게 예약

    def _start_random_walk(self):
        if time.time() < self.busy_until or self.state == "sleep":
            self._schedule_walk()
            return

        screen = QGuiApplication.primaryScreen().availableGeometry()
        min_x = screen.left() + 10
        max_x = screen.right() - WINDOW_W - 10
        target_x = random.randint(min_x, max(min_x, max_x))
        target_y = self.y()

        dashing = random.random() < DASH_PROBABILITY  # 가끔은 빠르게(angry 모션) 이동
        going_left = target_x < self.x()
        # 걷기는 왼쪽/오른쪽 상태를 아예 분리해서 씀 (이동 중에 방향이 헷갈려 보이지 않도록)
        move_state = "angry" if dashing else ("walk_left" if going_left else "walk_right")
        speed = WALK_DASH_STEP_PX if dashing else WALK_STEP_PX

        self.facing_left = going_left
        self.set_state(move_state, hold_seconds=999)  # 도착할 때까지 다른 상태 방지

        self._walk_token += 1
        my_token = self._walk_token

        def step():
            if my_token != self._walk_token:
                return  # 그 사이에 상호작용 등으로 취소된 걷기
            # y(높이)는 여기서 건드리지 않고 그대로 둠 — 중력(_poll_gravity)이 따로
            # 동시에 계산해서 발판(다른 창 위/바닥)에 맞춰 자연스럽게 조정합니다.
            dx = target_x - self.x()
            if abs(dx) <= speed:
                self.move(target_x, self.y())
                self.busy_until = 0
                self.set_state("idle")
                self._schedule_walk()
                return
            self.move(self.x() + (speed if dx > 0 else -speed), self.y())
            QTimer.singleShot(WALK_STEP_INTERVAL_MS, step)

        step()

    # ------------------------------------------------------------------
    # 중력 & 다른 창 위 올라타기 (Windows / 리눅스 X11, 그 외 환경에서는 항상 바닥에만 있음)
    # ------------------------------------------------------------------

    def _rescan_platforms_if_needed(self):
        now = time.time()
        if now - self._last_window_scan_at < WINDOW_SCAN_MS / 1000:
            return
        self._last_window_scan_at = now

        exclude_titles = set()
        try:
            if self.chat_window is not None:
                exclude_titles.add(self.chat_window.windowTitle())
        except Exception:
            pass

        rects = window_detect.get_other_window_rects(exclude_titles=exclude_titles)

        # OS가 알려주는 창 좌표는 실제 픽셀 단위인데, Qt 창 좌표는 화면 배율(125%,
        # 200% 등)이 적용된 논리 단위라서 배율만큼 나눠서 맞춰줌. (배율 100%면 그대로)
        try:
            dpr = QGuiApplication.primaryScreen().devicePixelRatio() or 1.0
        except Exception:
            dpr = 1.0
        if dpr != 1.0:
            rects = [tuple(int(round(v / dpr)) for v in r) for r in rects]

        self._cached_platforms = [
            r for r in rects
            if (r[2] - r[0]) >= MIN_PLATFORM_W and (r[3] - r[1]) >= MIN_PLATFORM_H
        ]

    def _ground_y_at(self, x_left, width, current_y):
        """이 x 구간(x_left ~ x_left+width) 아래에서 지금 서 있을 수 있는 '바닥'의
        y좌표(펫의 top 기준)를 계산합니다.

        화면 바닥은 항상 후보이고, 다른 창의 윗면도 그 창의 가로 범위와 겹치면
        후보가 됩니다(그 위에 올라탈 수 있음). STEP_UP_TOLERANCE_PX 이내로 살짝
        높은 턱은 걷다가 자동으로 올라서지만, 그보다 훨씬 높은 창 위로는(점프 동작이
        없어서) 걸어서 올라가지 못합니다 — 대신 사용자가 직접 그 위로 드래그해서
        옮겨주면, 그 뒤로는 여기서 계속 발판으로 인식해서 자연스럽게 서 있습니다."""
        screen = QGuiApplication.primaryScreen().availableGeometry()
        # self.y()는 위젯 맨 위(말풍선 영역 포함) 좌표라, "펫이 실제로 서 있는 발밑
        # 위치"로 맞추려면 말풍선까지 포함한 전체 높이(self.height())를 빼줘야 함.
        # (SPRITE_H만 빼면 말풍선 높이만큼 어긋나서 창 위에 이상하게 붕 뜬 것처럼
        # 보이는 버그가 있었음 — 여기서 self.height() 기준으로 고정.)
        my_h = self.height()
        floor_y = screen.bottom() - my_h - 10
        x_right = x_left + width

        # 펫 그림이 실제로 있는 가운데 부분 (창 폭 양옆은 투명한 여백이라 제외)
        center = x_left + width // 2
        body_left, body_right = center - 35, center + 35

        candidates = [floor_y]
        for idx, (l, t, r, b) in enumerate(self._cached_platforms):
            if r <= x_left or l >= x_right:
                continue  # 가로로 안 겹치면 발판이 아님
            # 이 창의 윗면이 그보다 앞(위)에 떠 있는 다른 창에 가려져 있으면 발판이 아님.
            # (안 그러면 뒤에 숨은 창 위에 서서, 앞 창 한가운데 붕 떠 있는 것처럼 보임)
            covered = any(
                l2 < body_right and r2 > body_left and t2 < t < b2
                for (l2, t2, r2, b2) in self._cached_platforms[:idx]
            )
            if covered:
                continue
            # 그 창 위에 올라섰을 때 펫(위젯 top) 좌표. 스프라이트 그림 아래쪽의 투명한
            # 여백만큼(FOOT_PAD_PX) 살짝 내려서 발이 창 윗면에 딱 닿아 보이게 함.
            platform_y = t - my_h + FOOT_PAD_PX
            if platform_y < screen.top() or platform_y > floor_y:
                continue  # 화면 밖이거나 바닥보다 낮은 창은 무시
            candidates.append(platform_y)

        reachable = [c for c in candidates if c >= current_y - STEP_UP_TOLERANCE_PX]
        if not reachable:
            return floor_y  # 갈 수 있는 발판이 없으면 결국 바닥으로
        return min(reachable)

    def _poll_gravity(self):
        if not GRAVITY_ENABLED:
            return

        if self._drag_offset is not None:
            # 사용자가 직접 드래그로 잡고 있을 땐 중력 계산을 쉼(놓으면 그때부터 다시 낙하)
            self._fall_speed = 0.0
            self._is_falling = False
            return

        # 실제 흐른 시간(time.time() 차이)을 dt로 쓰면, 시스템/타이머 시계 오차로
        # dt가 0에 가깝게 나오는 경우 낙하 속도가 전혀 안 늘고(가속도 * 0), 그 결과
        # 스프라이트만 "걷기(달리기)"로 바뀐 채 실제로는 한 픽셀도 안 움직이고 영원히
        # 멈춰있는 것처럼 보이는 문제가 있었음. 타이머 주기(GRAVITY_POLL_MS)를 그대로
        # dt로 고정해서 쓰면 시계 오차와 무관하게 매 tick마다 반드시 진행되도록 함.
        dt = GRAVITY_POLL_MS / 1000.0

        self._rescan_platforms_if_needed()
        ground_y = self._ground_y_at(self.x(), WINDOW_W, self.y())
        diff = ground_y - self.y()

        if abs(diff) <= 1:
            # 착지 완료. 낙하 중이었다면 자연스럽게 원래 상태로 돌아감
            if self._is_falling:
                self._is_falling = False
                self._fall_speed = 0.0
                if self.state in WALK_STATES and time.time() >= self.busy_until:
                    self.set_state(self.app_forced_state or "idle")
            return

        if diff > 0:
            # 발밑에 바닥/창이 없어짐(창이 닫히거나 옮겨짐) -> 자연스럽게 낙하
            if not self._is_falling:
                self._is_falling = True
                if self.state not in WALK_STATES and self.state != "sleep":
                    # 걷기 모션을 재사용해서 자연스럽게 떨어지는 모습을 보여줌
                    # (놀람/점프 모션 없이도 충분히 자연스러움)
                    self.set_state("walk_left" if self.facing_left else "walk_right", hold_seconds=0.3)
            self._fall_speed = min(self._fall_speed + GRAVITY_ACCEL * dt, GRAVITY_MAX_FALL_SPEED)
            # 계산된 속도가 어떤 이유로든 너무 작더라도(반올림 등) 매 tick 최소 1px은
            # 반드시 움직여서, 화면상 "멈춘 것처럼" 보이는 일이 없도록 함
            step = max(min(self._fall_speed * dt, diff), min(1, diff))
            self.move(self.x(), int(self.y() + step))
        else:
            # 바로 아래에 살짝 높은 턱(창 위)이 있음 -> 계단 오르듯 부드럽게 올라섬
            self._fall_speed = 0.0
            self._is_falling = False
            step = min(max(diff, -STEP_UP_SPEED * dt), max(diff, -1))
            self.move(self.x(), int(self.y() + step))

    # ------------------------------------------------------------------
    # 기분 상태 체크 (상호작용 / 컴퓨터 유휴 시간 기반)
    # ------------------------------------------------------------------

    def _poll_mood(self):
        if time.time() < self.busy_until or self.state in WALK_STATES:
            return  # 걷는 중이거나 방금 감정표현 중이면 방해하지 않음

        idle_sec = get_system_idle_seconds()

        if idle_sec >= SLEEP_AFTER_IDLE_SEC:
            if self.state != "sleep":
                self.set_state("sleep")
                self.say_for_state("sleep", 4000)
                self.was_sleeping = True
            return

        if self.was_sleeping:
            # 방금 컴퓨터를 다시 사용하기 시작함
            self.was_sleeping = False
            self.mark_interaction()
            self.set_state("happy", hold_seconds=2.4)
            self.say_for_state("wake", 2400)
            QTimer.singleShot(2600, self._back_to_idle_if_free)
            return

        neglected_sec = time.time() - self.last_petted_at
        if neglected_sec >= SAD_AFTER_SEC:
            if self.state != "sad":
                self.set_state("sad")
                # 걷거나 앱이 바뀌어 잠깐 다른 표정이었다가 돌아올 때마다 또 말하지 않도록 한 번만
                if not self._said_sad:
                    self._said_sad = True
                    self.say_for_state("sad", 3000)
            return

        if not self.nudged_since_interaction and neglected_sec >= NUDGE_AFTER_SEC:
            # 5분 정도 조용하면 한 번만 "말 걸어보세요" 하고 지나감 (상태는 안 바꿈)
            self.nudged_since_interaction = True
            self.say(random.choice(QUOTES["nudge"]), 3400)

        baseline = self.app_forced_state or "idle"
        if not self._is_state(baseline):
            self.set_state(baseline)

        # 기분은 주기적으로만 기억에 남김 (매 클릭마다가 아니라도 상태가 유지되도록)
        if self.state != self._saved_mood:  # 5초마다 디스크에 쓰지 않도록 바뀌었을 때만
            self._saved_mood = self.state
            self.memory.set("mood", self.state)

    # ------------------------------------------------------------------
    # PC 상태 인식 (CPU/RAM 사용량이 높으면 걱정하는 표정)
    # ------------------------------------------------------------------

    def _poll_pc_status(self):
        if time.time() < self.busy_until or self.state in WALK_STATES or self.state == "sleep":
            return

        status = pc_status.get_status()
        if not status["warning"]:
            self.pc_warning_streak = 0
            return

        self.pc_warning_streak += 1

        if time.time() - self.last_pc_warning_at < PC_WARNING_COOLDOWN_SEC:
            return  # 너무 자주 걱정하지 않도록 쿨다운

        self.last_pc_warning_at = time.time()
        self.set_state("worried", hold_seconds=3.2)
        self.say(pc_warning_quote(status), 3200)
        QTimer.singleShot(3400, self._back_to_idle_if_free)

    # ------------------------------------------------------------------
    # 선제적 대화 (기획서 7단계): PC 상태 / 시간대 / 친밀도 조건에 따라
    # 펫이 먼저 채팅창을 열고 말을 겁니다.
    # ------------------------------------------------------------------

    def _open_proactive_chat(self, quote_key, mood_state="happy"):
        self.open_chat()
        line = random.choice(QUOTES[quote_key])
        self.chat_window.open_with_greeting(line)
        self.set_state(mood_state, hold_seconds=2.0)
        self.say(line, 3000)
        QTimer.singleShot(2200, self._back_to_idle_if_free)
        self.last_proactive_chat_at = time.time()

    def _poll_proactive_chat(self):
        # 이미 대화창이 열려 있으면 방해하지 않음
        if self.chat_window is not None and self.chat_window.isVisible():
            return
        if self.state in WALK_STATES or self.state == "sleep":
            return
        if time.time() - self.last_proactive_chat_at < PROACTIVE_COOLDOWN_SEC:
            return

        now = time.localtime()
        today = time.strftime("%Y-%m-%d", now)

        # 1) PC 상태가 계속 안 좋으면 최우선으로 먼저 말을 검
        if self.pc_warning_streak >= PC_WARNING_STREAK_FOR_CHAT:
            self.pc_warning_streak = 0
            self._open_proactive_chat("proactive_pc_warning", "worried")
            return

        # 2) 아침 인사 (하루 한 번)
        if now.tm_hour >= MORNING_HOUR and now.tm_hour < NIGHT_HOUR:
            if self.memory.get("last_morning_greet_date") != today and now.tm_hour < MORNING_HOUR + 2:
                self.memory.set("last_morning_greet_date", today)
                self._open_proactive_chat("proactive_morning", "happy")
                return

        # 3) 밤 늦게까지 켜져 있으면 하루 한 번 걱정
        if now.tm_hour >= NIGHT_HOUR:
            if self.memory.get("last_night_greet_date") != today:
                self.memory.set("last_night_greet_date", today)
                self._open_proactive_chat("proactive_night", "worried")
                return

        # 4) 친밀도가 높고, 너무 방금 대화한 게 아니면 가끔 심심해서 먼저 말 검
        neglected_sec = time.time() - self.last_petted_at
        if (
            self.affection >= AFFECTION_CHAT_THRESHOLD
            and neglected_sec >= AFFECTION_CHAT_MIN_NEGLECT_SEC
            and random.random() < AFFECTION_CHAT_PROBABILITY
        ):
            self._open_proactive_chat("proactive_affection", "happy")

    # ------------------------------------------------------------------
    # 현재 활성 앱 인식 (문서 작업 중 / 코딩 중 / 읽는 중일 때 다른 모션)
    # ------------------------------------------------------------------

    def _poll_active_app(self):
        if time.time() < self.busy_until or self.state in WALK_STATES or self.state == "sleep":
            return

        exe_name = app_detect.get_foreground_process_name()
        mapped_state = APP_STATE_MAP.get(exe_name.lower()) if exe_name else None

        if mapped_state == self.app_forced_state:
            # 앱이 바뀌지 않았음. 다른 이유로 애니메이션이 바뀌어 있었다면만 복구
            # (시무룩할 때는 두기 — 안 그러면 "슬픔"과 "코딩 중"을 5초마다 오가며 계속 말함)
            if mapped_state and self.state != "sad" and not self._is_state(mapped_state):
                self.set_state(mapped_state)
            return

        self.app_forced_state = mapped_state
        if self.state == "sad":
            return
        if mapped_state:
            self.set_state(mapped_state)
            self.say_for_state(mapped_state, 2600)
        elif self.state not in ("sad",):
            self.set_state("idle")

    # ------------------------------------------------------------------
    # 마우스 상호작용: 클릭하면 반응, 드래그하면 이동
    # ------------------------------------------------------------------

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._cancel_walk()  # 걷는 중에 잡으면 그 자리에서 바로 멈추게
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
            self._press_pos = event.globalPosition().toPoint()
        elif event.button() == Qt.RightButton:
            self._cancel_walk()
            self._show_context_menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._drag_offset is not None:
            moved = (event.globalPosition().toPoint() - self._press_pos).manhattanLength()
            self._drag_offset = None
            if moved < 6:  # 드래그가 아니라 그냥 클릭이었을 때만 반응
                self.pet_clicked()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._cancel_walk()
            self.open_chat()

    def pet_clicked(self):
        self._cancel_walk()
        self.mark_interaction()
        self.was_sleeping = False
        self.affection = self.memory.add_affection(1)
        self.memory.record_interaction(mood="happy")
        self.set_state("happy", hold_seconds=2.2)
        self.say_for_state("happy", 2200)
        QTimer.singleShot(2400, self._back_to_idle_if_free)

    # ------------------------------------------------------------------
    # 우클릭 메뉴
    # ------------------------------------------------------------------

    def _show_context_menu(self, global_pos):
        menu = QMenu(self)

        chat_action = QAction("💬 대화하기 (로컬 AI)", self)
        chat_action.triggered.connect(self.open_chat)
        menu.addAction(chat_action)
        menu.addSeparator()

        state_menu = menu.addMenu("상태 바꿔보기")
        for label, state in [
            ("평상시", "idle"),
            ("행복 (인사)", "happy"),
            ("슬픔", "sad"),
            ("코딩 중", "working"),
            ("고민 중", "worried"),
            ("문서 작업 중", "writing_docs"),
            ("읽는 중", "reading_app"),
            ("잠자기", "sleep"),
        ]:
            action = QAction(label, self)
            action.triggered.connect(lambda checked=False, s=state: self._manual_state(s))
            state_menu.addAction(action)

        menu.addSeparator()
        info_action = QAction("펫 정보 보기 (기억 / PC 상태)", self)
        info_action.triggered.connect(self._show_info)
        menu.addAction(info_action)

        menu.addSeparator()
        quit_action = QAction("종료", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_action)

        menu.exec(global_pos)

    def _manual_state(self, state):
        self._cancel_walk()
        self.mark_interaction()
        self.was_sleeping = state == "sleep"
        self.memory.record_interaction(mood=state)
        self.set_state(state, hold_seconds=3.0)
        self.say_for_state(state, 2600)
        QTimer.singleShot(3200, self._back_to_idle_if_free)

    def _show_info(self):
        status = pc_status.get_status()
        text = (
            f"{self.memory.summary_text()}\n\n"
            f"--- 지금 PC 상태 ---\n"
            f"CPU: {status['cpu']:.0f}%\n"
            f"RAM: {status['ram']:.0f}%\n"
            f"디스크: {status['disk']:.0f}%"
        )
        QMessageBox.information(self, "게코 펫 정보", text)


# ---------------------------------------------------------------------------
# 시스템 트레이
# ---------------------------------------------------------------------------


def build_tray(app, pet):
    icon_path = resource_frames("idle")
    icon = QIcon(icon_path[0]) if icon_path else QIcon()
    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("도마뱀 펫")

    menu = QMenu()
    toggle_action = QAction("펫 숨기기/보이기", app)
    toggle_action.triggered.connect(lambda: pet.setVisible(not pet.isVisible()))
    menu.addAction(toggle_action)

    usage_action = QAction("📊 게코 정보 보기", app)
    usage_action.triggered.connect(pet._show_info)
    menu.addAction(usage_action)

    quit_action = QAction("종료", app)
    quit_action.triggered.connect(app.quit)
    menu.addAction(quit_action)

    tray.setContextMenu(menu)
    tray.show()
    return tray


def _prepare_linux_environment():
    """리눅스에서 QApplication을 만들기 전에 필요한 설정.

    Wayland는 보안상 창이 스스로 화면 위치를 정하거나(펫 이동/낙하), 다른 창 목록을
    볼 수 없게 막혀 있어요. 그래서 Wayland 세션이면 XWayland(xcb)로 실행해서 펫이
    자유롭게 움직일 수 있게 합니다. 이미 QT_QPA_PLATFORM을 직접 지정했다면 그대로 둬요."""
    if platform.system() != "Linux":
        return
    if os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")


def main():
    _prepare_linux_environment()
    app = QApplication(sys.argv)
    app.setApplicationName("gecko-pet")
    app.setApplicationDisplayName("도마뱀 펫")
    app.setDesktopFileName("gecko-pet")
    icon_frames = resource_frames("idle")
    if icon_frames:
        app.setWindowIcon(QIcon(icon_frames[0]))
    # 채팅창(별도 Window)을 닫아도 앱 전체가 꺼지면 안 되므로 False로 둠.
    # 종료는 트레이 메뉴의 "종료"로만 함.
    app.setQuitOnLastWindowClosed(False)

    pet = GeckoPet()
    pet.show()

    tray = build_tray(app, pet)  # noqa: F841  (참조 유지용, GC 방지)
    app.aboutToQuit.connect(pet.memory.close)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
