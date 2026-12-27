"""
PC 상태 인식 (기획서 6장 / 7장 대응).

psutil로 CPU/RAM/디스크 사용량만 가볍게 확인합니다. 화면 내용이나 활성 창 제목을
몰래 읽는 기능은 넣지 않았습니다 (기획서 7장의 "무엇을 수집하는지 명확히 보여준다"는
원칙을 지키기 위해, 지금은 딱 이 세 가지 수치만 봅니다).
"""

import os
import platform

import psutil

# 이 값을 넘으면 펫이 "worried" 상태가 됩니다.
CPU_WARN_PERCENT = 85
RAM_WARN_PERCENT = 90

if platform.system() == "Windows":
    DISK_PATH = os.getenv("SystemDrive", "C:") + "\\"
else:
    DISK_PATH = "/"


def prime():
    """cpu_percent()는 첫 호출 시 부정확한 값을 주기 때문에, 시작할 때 한 번 불러서
    기준점을 잡아둡니다. 이후 호출부터는 마지막 호출 이후의 평균 사용량을 즉시 돌려줍니다."""
    psutil.cpu_percent(interval=None)


def get_status():
    """현재 PC 상태 딕셔너리를 반환합니다."""
    try:
        cpu = psutil.cpu_percent(interval=None)
        ram = psutil.virtual_memory().percent
        disk = psutil.disk_usage(DISK_PATH).percent
    except Exception:
        return {"cpu": 0.0, "ram": 0.0, "disk": 0.0, "warning": None}

    warning = None
    if cpu >= CPU_WARN_PERCENT:
        warning = f"CPU 사용량이 {cpu:.0f}%나 돼요!"
    elif ram >= RAM_WARN_PERCENT:
        warning = f"메모리 사용량이 {ram:.0f}%예요, 너무 높아요!"

    return {"cpu": cpu, "ram": ram, "disk": disk, "warning": warning}
