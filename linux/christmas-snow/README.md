# 크리스마스 눈 — 리눅스판

바탕화면 위로 아스키 문자 눈과 트리, 산타 마을이 덮이는 겨울 오버레이의 리눅스판입니다.
눈은 화면 맨 위에 깔리지만 클릭은 아래 창으로 그대로 지나가서, 하던 일을 계속할 수 있습니다.

## 설치 (한 줄)

터미널에 붙여넣으면 필요한 부품 설치, 프로그램 메뉴 등록, 실행까지 한 번에 됩니다.

```bash
curl -fsSL https://raw.githubusercontent.com/telescope308/telescode-downloads/main/linux/christmas-snow/install.sh | bash
```

- 부품을 설치할 때 컴퓨터 비밀번호를 물어볼 수 있습니다.
- 처음 켤 때 **컴퓨터를 켤 때마다 자동으로 실행할지** 물어봅니다.

## 켜기 · 끄기 · 지우기

| | 프로그램 메뉴 | 터미널 |
|---|---|---|
| 켜기 | 크리스마스 눈 | `christmas-snow` |
| 끄기 | 크리스마스 눈 끄기 | `christmas-snow --quit` |
| 지우기 | | `christmas-snow --uninstall` |

## 되는 환경

- 우분투, 리눅스 민트, 페도라, 아치 같은 데스크톱 리눅스 (GTK 3, 파이썬 3)
- 투명한 창을 쓰기 때문에 **화면 합성(컴포지터)** 이 켜져 있어야 합니다. 우분투·민트·KDE는 기본으로 켜져 있고, XFCE는 *창 관리자 조정 → 화면 합성*에서 켤 수 있습니다.
- 웨이랜드 화면에서는 X11 호환층(XWayland)을 거쳐 실행합니다.
- 시계 옆 눈송이 아이콘 메뉴는 알림 영역 아이콘을 지원하는 데스크톱에서 나옵니다. 우분투는 기본으로 지원합니다.
- 단축키(`Ctrl`+`Alt`+`↑`/`↓` 눈 양, `←`/`→` 바람, `S` 산타 썰매, `P` 잠깐 멈추기, `Q` 끄기)는 X11 화면에서만 됩니다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `christmas_snow.pyw` | 윈도우판과 같은 본체 (눈, 트리, 산타, 오두막 그리는 코드) |
| `christmas_snow_linux.py` | 리눅스에서 투명 창·마우스 통과·아이콘 메뉴·단축키·자동 실행을 맡는 부분 |
| `install.sh` | 한 줄 설치 스크립트 |

설정은 `~/.config/christmas-snow`, 프로그램은 `~/.local/share/christmas-snow`에 들어갑니다.

사용법은 [telescode.dev/download](https://telescode.dev/download/#snow-linux)에도 있습니다.
