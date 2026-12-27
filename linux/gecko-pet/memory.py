"""
SQLite 기반 장기 기억 (기획서 6장 대응).

지금은 AI 대화가 없어서 "사용자가 좋아하는 것 / 최근 대화 요약" 같은 값은
비어있는 채로 시작하지만, 나중에 LLM을 연결하면 이 클래스의 set()/get()으로
바로 채워 넣을 수 있도록 필드를 미리 만들어뒀습니다.

값은 전부 문자열로 저장되는 간단한 key-value 테이블이라, 앱을 껐다 켜도
친밀도(affection)와 마지막 상호작용 시간 같은 정보가 유지됩니다.
"""

import json
import sqlite3
import time

DEFAULTS = {
    "user_name": "",
    "likes": "[]",             # JSON 리스트, 나중에 LLM이 채움
    "dislikes": "[]",          # JSON 리스트, 나중에 LLM이 채움
    "last_conversation_summary": "",
    "mood": "idle",
    "affection": "0",          # 친밀도
    "last_interaction_at": "0",
    "created_at": "0",
}


class PetMemory:
    def __init__(self, db_path):
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS memory (key TEXT PRIMARY KEY, value TEXT)"
        )
        self.conn.commit()
        if self.get("created_at", "0") == "0":
            self.set("created_at", str(time.time()))

    def get(self, key, default=None):
        row = self.conn.execute(
            "SELECT value FROM memory WHERE key = ?", (key,)
        ).fetchone()
        if row is not None:
            return row[0]
        return DEFAULTS.get(key, default)

    def set(self, key, value):
        self.conn.execute(
            "INSERT INTO memory (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )
        self.conn.commit()

    # ---- 자주 쓰는 값들을 위한 편의 메서드 ----

    def get_affection(self):
        try:
            return int(self.get("affection", "0"))
        except (TypeError, ValueError):
            return 0

    def add_affection(self, amount):
        new_value = self.get_affection() + amount
        self.set("affection", new_value)
        return new_value

    def get_last_interaction_at(self):
        try:
            return float(self.get("last_interaction_at", "0"))
        except (TypeError, ValueError):
            return 0.0

    def record_interaction(self, mood=None):
        self.set("last_interaction_at", time.time())
        if mood:
            self.set("mood", mood)

    def get_likes(self):
        try:
            return json.loads(self.get("likes", "[]"))
        except (TypeError, ValueError):
            return []

    def get_dislikes(self):
        try:
            return json.loads(self.get("dislikes", "[]"))
        except (TypeError, ValueError):
            return []

    def _get_int(self, key):
        try:
            return int(self.get(key, "0") or "0")
        except (TypeError, ValueError):
            return 0

    def summary_text(self):
        """우클릭 메뉴 '펫 정보 보기'에 쓸 요약 문자열."""
        affection = self.get_affection()
        last_at = self.get_last_interaction_at()
        last_str = (
            time.strftime("%Y-%m-%d %H:%M", time.localtime(last_at))
            if last_at
            else "기록 없음"
        )
        name = self.get("user_name") or "(아직 몰라요)"
        return (
            f"사용자 이름: {name}\n"
            f"친밀도: {affection}\n"
            f"마지막 상호작용: {last_str}\n"
            f"최근 기분: {self.get('mood', 'idle')}"
        )

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass
