"""
게코 펫과 대화하는 채팅창 (기획서 3단계 채팅창 + 4단계 LLM 연결, 로컬 Ollama 버전).

말풍선 스타일 UI + 빠른 질문 버튼을 넣어서 밋밋하지 않게 꾸몄습니다.
"""

from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QLabel,
    QFrame,
    QScrollArea,
    QSizePolicy,
    QComboBox,
)

import ollama_client
import openai_client

# 대화 상대(LLM 제공자). "ollama" = 로컬(오프라인), "openai" = 온라인.
PROVIDERS = {
    "ollama": {"label": "로컬 · Ollama", "default_model": ollama_client.DEFAULT_MODEL},
    "openai": {"label": "온라인 · OpenAI", "default_model": openai_client.DEFAULT_MODEL},
}

SYSTEM_PROMPT = (
    "너는 사용자의 컴퓨터 바탕화면 위에서 함께 지내는 노란 게코 펫이야. "
    "귀엽고 다정한 성격이고, 존댓말로 짧고 자연스럽게 대답해. "
    "한 번에 2~4문장 정도로만 답하고, 이모지는 가끔만 써. "
    "너는 사용자의 컴퓨터를 실제로 조작할 수는 없고, 대화 상대이자 말동무 역할이야."
)

MAX_HISTORY_MESSAGES = 16  # 시스템 프롬프트를 빼고 최근 이만큼만 모델에게 같이 보냄

QUICK_PROMPTS = [
    "오늘 기분 어때?",
    "농담 하나 해줘",
    "나 좀 응원해줘",
    "너는 누구야?",
]

# ---------------------------------------------------------------------------
# 색상 팔레트 (게코 색깔에 맞춘 따뜻한 톤)
# ---------------------------------------------------------------------------
BG_COLOR = "#fffaf0"
HEADER_BG = "#f6d81c"
USER_BUBBLE = "#4a4a4a"
USER_TEXT = "#ffffff"
ASSISTANT_BUBBLE = "#ffffff"
ASSISTANT_TEXT = "#3a2a20"
SYSTEM_TEXT = "#9a8a70"
ACCENT = "#e0a300"


class LLMWorker(QThread):
    """로컬(Ollama)/온라인(OpenAI) 다 같은 방식으로 처리하는 작업 스레드."""

    finished_ok = Signal(str)
    finished_err = Signal(str)

    def __init__(self, provider, messages, model):
        super().__init__()
        self.provider = provider
        self.messages = messages
        self.model = model

    def run(self):
        try:
            if self.provider == "openai":
                reply = openai_client.chat(self.messages, model=self.model)
            else:
                reply = ollama_client.chat(self.messages, model=self.model)
            self.finished_ok.emit(reply)
        except (ollama_client.OllamaError, openai_client.OpenAIError) as e:
            self.finished_err.emit(str(e))
        except Exception as e:  # noqa: BLE001
            self.finished_err.emit(f"예상치 못한 오류: {e}")


class Bubble(QFrame):
    """채팅 메시지 하나를 말풍선 모양으로 그리는 위젯."""

    def __init__(self, text, who):
        super().__init__()
        is_user = who == "user"
        is_system = who == "system"

        label = QLabel(text)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        label.setMaximumWidth(240)

        if is_system:
            label.setStyleSheet(f"color: {SYSTEM_TEXT}; font-size: 11px; padding: 2px 6px;")
        else:
            bg = USER_BUBBLE if is_user else ASSISTANT_BUBBLE
            fg = USER_TEXT if is_user else ASSISTANT_TEXT
            border = "border: none;" if is_user else f"border: 1px solid #eee2c0;"
            label.setStyleSheet(
                f"""
                background-color: {bg};
                color: {fg};
                {border}
                border-radius: 12px;
                padding: 8px 12px;
                font-size: 13px;
                """
            )

        row = QHBoxLayout(self)
        row.setContentsMargins(4, 2, 4, 2)
        if is_system:
            row.addStretch(1)
            row.addWidget(label)
            row.addStretch(1)
        elif is_user:
            row.addStretch(1)
            row.addWidget(label)
        else:
            icon = QLabel("🦎")
            icon.setStyleSheet("font-size: 18px;")
            icon.setAlignment(Qt.AlignTop)
            row.addWidget(icon)
            row.addWidget(label)
            row.addStretch(1)


class ChatWindow(QWidget):
    def __init__(self, pet):
        super().__init__()
        self.pet = pet
        self.setWindowTitle("게코와 대화하기")
        self.setWindowFlags(Qt.Window)
        self.resize(400, 520)
        self.setStyleSheet(f"background-color: {BG_COLOR};")

        self.history = []  # [{"role": "user"/"assistant", "content": str}]
        self.worker = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---- 헤더 ----
        header = QFrame()
        header.setStyleSheet(f"background-color: {HEADER_BG};")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 10, 14, 10)

        avatar = QLabel("🦎")
        avatar.setStyleSheet("font-size: 26px;")
        header_layout.addWidget(avatar)

        title_box = QVBoxLayout()
        title = QLabel("게코")
        title.setStyleSheet("font-size: 15px; font-weight: 700; color: #3a2a20;")
        self.subtitle = QLabel("")
        self.subtitle.setStyleSheet("font-size: 11px; color: #6b5a34;")
        title_box.setSpacing(0)
        title_box.addWidget(title)
        title_box.addWidget(self.subtitle)
        header_layout.addLayout(title_box)
        header_layout.addStretch(1)

        # ---- 로컬/온라인 선택 ----
        self.provider_combo = QComboBox()
        for key, info in PROVIDERS.items():
            self.provider_combo.addItem(info["label"], key)
        saved_provider = self.pet.memory.get("chat_provider", "ollama")
        idx = self.provider_combo.findData(saved_provider)
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)
        self.provider_combo.setStyleSheet(
            """
            QComboBox {
                background-color: white;
                border: 1px solid #e0d4b0;
                border-radius: 10px;
                padding: 3px 8px;
                font-size: 11px;
                color: #6b5a34;
            }
            """
        )
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        header_layout.addWidget(self.provider_combo)

        outer.addWidget(header)
        self._update_subtitle()

        # ---- 메시지 스크롤 영역 ----
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setStyleSheet(f"background-color: {BG_COLOR}; border: none;")

        self.messages_container = QWidget()
        self.messages_container.setStyleSheet(f"background-color: {BG_COLOR};")
        self.messages_layout = QVBoxLayout(self.messages_container)
        self.messages_layout.setContentsMargins(10, 10, 10, 10)
        self.messages_layout.setSpacing(6)
        self.messages_layout.addStretch(1)

        self.scroll.setWidget(self.messages_container)
        outer.addWidget(self.scroll, stretch=1)

        # ---- 빠른 질문 칩 ----
        chip_row = QHBoxLayout()
        chip_row.setContentsMargins(10, 4, 10, 4)
        for prompt in QUICK_PROMPTS:
            chip = QPushButton(prompt)
            chip.setCursor(Qt.PointingHandCursor)
            chip.setStyleSheet(
                f"""
                QPushButton {{
                    background-color: #fff3d0;
                    border: 1px solid {ACCENT};
                    border-radius: 12px;
                    padding: 4px 10px;
                    font-size: 11px;
                    color: #6b5a34;
                }}
                QPushButton:hover {{ background-color: #ffe9ab; }}
                """
            )
            chip.clicked.connect(lambda checked=False, p=prompt: self._quick_send(p))
            chip_row.addWidget(chip)
        outer.addLayout(chip_row)

        # ---- 입력창 ----
        input_row = QHBoxLayout()
        input_row.setContentsMargins(10, 4, 10, 12)

        self.input = QLineEdit()
        self.input.setPlaceholderText("게코에게 하고 싶은 말을 입력하세요...")
        self.input.returnPressed.connect(self.send)
        self.input.setStyleSheet(
            """
            QLineEdit {
                border: 1px solid #e0d4b0;
                border-radius: 16px;
                padding: 8px 14px;
                font-size: 13px;
                background-color: white;
            }
            QLineEdit:focus { border: 1px solid #e0a300; }
            """
        )
        input_row.addWidget(self.input)

        self.send_btn = QPushButton("보내기")
        self.send_btn.setCursor(Qt.PointingHandCursor)
        self.send_btn.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {ACCENT};
                color: white;
                border: none;
                border-radius: 16px;
                padding: 8px 16px;
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton:hover {{ background-color: #c98e00; }}
            QPushButton:disabled {{ background-color: #d8c9a0; }}
            """
        )
        self.send_btn.clicked.connect(self.send)
        input_row.addWidget(self.send_btn)

        outer.addLayout(input_row)

        self._append(
            "system",
            "안녕하세요! 게코예요 🦎 편하게 말 걸어보시거나, 아래 버튼을 눌러보세요. "
            "(오른쪽 위에서 로컬/온라인 AI를 바꿀 수 있어요)",
        )

    # ------------------------------------------------------------------

    def _current_provider(self):
        p = self.provider_combo.currentData() or "ollama"
        return p if p in PROVIDERS else "ollama"

    def _update_subtitle(self):
        provider = self._current_provider()
        model = self.pet.memory.get(f"model_{provider}") or PROVIDERS[provider]["default_model"]
        text = f"{PROVIDERS[provider]['label']} · {model}"
        self.subtitle.setText(text)

    def _missing_api_key_message(self, provider):
        if provider == "openai" and not openai_client.has_api_key():
            return "온라인(OpenAI)을 쓰려면 OPENAI_API_KEY 환경변수를 설정해야 해요."
        return None

    def _on_provider_changed(self, _index):
        provider = self._current_provider()
        self.pet.memory.set("chat_provider", provider)
        self._update_subtitle()
        msg = self._missing_api_key_message(provider)
        if msg:
            self._append("system", msg + " 설정 후 게코 펫을 다시 실행해주세요.")

    def _append(self, who, text):
        bubble = Bubble(text, who)
        # addStretch(1) 이 마지막에 있으므로 그 앞에 끼워 넣는다
        self.messages_layout.insertWidget(self.messages_layout.count() - 1, bubble)
        QTimer.singleShot(0, self._scroll_to_bottom)

    def _scroll_to_bottom(self):
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _quick_send(self, text):
        if self.worker is not None:
            return
        self.input.setText(text)
        self.send()

    def send(self):
        text = self.input.text().strip()
        if not text or self.worker is not None:
            return

        provider = self._current_provider()
        msg = self._missing_api_key_message(provider)
        if msg:
            self._append("system", msg)
            return

        self.input.clear()
        self._append("user", text)
        self.history.append({"role": "user", "content": text})

        self.input.setEnabled(False)
        self.send_btn.setEnabled(False)
        self.provider_combo.setEnabled(False)
        self.pet.set_state("working", hold_seconds=90)  # 답변 올 때까지 다른 상태로 안 바뀌게

        model = self.pet.memory.get(f"model_{provider}") or PROVIDERS[provider]["default_model"]
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages += self.history[-MAX_HISTORY_MESSAGES:]

        self.worker = LLMWorker(provider, messages, model=model)
        self.worker.finished_ok.connect(self._on_reply)
        self.worker.finished_err.connect(self._on_error)
        self.worker.start()

    def _on_reply(self, reply):
        self._append("assistant", reply)
        self.history.append({"role": "assistant", "content": reply})

        # 아주 단순한 "최근 대화 요약" 저장 (진짜 요약 모델은 아니고, 최근 교환을 그대로 남겨두는 정도)
        last_user = self.history[-2]["content"] if len(self.history) >= 2 else ""
        self.pet.memory.set(
            "last_conversation_summary", f"사용자: {last_user}\n게코: {reply}"
        )
        self.pet.memory.record_interaction(mood="happy")
        self.pet.affection = self.pet.memory.add_affection(1)
        self.pet.mark_interaction()

        self.pet.busy_until = 0
        self.pet.set_state("happy", hold_seconds=2.0)
        preview = reply if len(reply) <= 40 else reply[:40] + "…"
        self.pet.say(preview, 3000)
        QTimer.singleShot(2200, self.pet._back_to_idle_if_free)

        self._finish_turn()

    def _on_error(self, err):
        self._append("system", err)
        self.pet.mark_interaction()
        self.pet.busy_until = 0
        self.pet.set_state("worried", hold_seconds=2.0)
        QTimer.singleShot(2200, self.pet._back_to_idle_if_free)
        self._finish_turn()

    def _finish_turn(self):
        self.worker = None
        self.input.setEnabled(True)
        self.send_btn.setEnabled(True)
        self.provider_combo.setEnabled(True)
        self.input.setFocus()

    def open_with_greeting(self, text):
        """펫이 먼저 말을 걸 때(선제적 대화) 쓰는 진입점. LLM 호출 없이 미리 정해둔 대사를 보여줌."""
        self._append("assistant", text)
        self.history.append({"role": "assistant", "content": text})

    def closeEvent(self, event):
        self.pet.chat_window = None
        super().closeEvent(event)
