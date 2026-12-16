import datetime
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

# === 기본 설정 ===
USER_AGENT = "PoE2FriendFilter/3.3 (github.com/nams8580/Filter)"
SOUND_FILE = "1_currency_s.mp3"
BASE_FILTER_FILE = Path("base_neversink.filter")
OUTPUT_FILTER_FILE = Path("MyFilter.filter")
CACHE_FILE = Path("price_cache.json")

# 네버싱크 PoE 2 엄격도 선택:
# "3-STRICT" / "4-VERY-STRICT" (엔드게임 추천) / "5-UBER-STRICT" / "6-UBER-PLUS-STRICT"
NEVERSINK_STRICTNESS = "4-VERY-STRICT"
NEVERSINK_REPO_RAW = "https://raw.githubusercontent.com/NeverSinkDev/NeverSink-Filter-for-PoE2/main"

# === 골드 수급 최적화 설정 ===
GOLD_MIN_STACK = 300                  # 바닥 골드 최소 표시량 (네버싱크 기본 650 -> 300으로 완화)
ENABLE_GOLD_VENDOR_RARES = True       # False로 바꾸면 골드용 희귀템 표시 전체 끄기
GOLD_VENDOR_MIN_ILVL = 75             # 골드용 희귀템 최소 아이템 레벨
GOLD_VENDOR_MAX_WIDTH = 2             # 1: 1칸(반지·목걸이)만 / 2: 2칸(허리띠)까지 포함
INCLUDE_GOLD_SOCKETED_SMALL = True    # True: 소켓 달린 2x2 이하 희귀템도 연두색 무음 표시
INCLUDE_GOLD_WANDS = False            # True: 숨겨지던 1x3 희귀 마법봉도 연두색 무음 표시

# poe.ninja PoE 2 거래소(Exchange) 카테고리
EXCHANGE_CATEGORIES = [
    "Currency",
    "Fragments",
    "Abyss",
    "LineageGems",
    "LineageSupportGems",
    "Essences",
    "SoulCores",
    "Idols",
    "Runes",
    "Ritual",
    "Expedition",
    "Delirium",
    "Breach",
    "Ultimatum",
    "Talismans",
]

# poe.ninja PoE 2 고유 아이템(Stash) 카테고리
UNIQUE_CATEGORIES = [
    "UniqueWeapons",
    "UniqueArmours",
    "UniqueAccessories",
    "UniqueFlasks",
    "UniqueCharms",
    "UniqueJewels",
    "UniqueSanctumRelics",
    "UniqueTablets",
]

CHANCEABLE_UNIQUE_CATEGORIES = {
    "UniqueWeapons",
    "UniqueArmours",
    "UniqueAccessories",
}

# 가격 컷라인
TIER_S_PLUS_DIV = 3.0       # 3 디바인 이상 (S+ 초강조 + 1_currency_s.mp3)
TIER_S_DIV = 1.0            # 1 디바인 이상 (S 강조 + 1_currency_s.mp3)
BASE_MIN_EXALTED = 30.0     # 기준 표기용 (30 엑잘티드)

# 이상치 방어 기준
MIN_EXCHANGE_VOLUME = 2.0
MIN_STASH_LISTINGS = 5

# 시세와 무관하게 무조건 S+/S에 고정할 화폐
ALWAYS_TIER_S_PLUS = {
    "Mirror of Kalandra",
    "Hinekora's Lock",
}
ALWAYS_TIER_S = {
    "Divine Orb",
    "Perfect Jeweller's Orb",
}

# 네버싱크 [0700] 외에 본인이 추가로 30엑잘+ 표기할 크래프팅 베이스 (ilvl: {베이스명})
MANUAL_CRAFT_BASES: dict[int, set[str]] = {
    # 예시: 82: {"Gemini Bow", "Warmonger Bow"},
}

# 찬스 오브용 고가 일반(Normal) 베이스 기본 고정 목록
MANUAL_CHANCE_BASES: set[str] = {
    "Stellar Amulet",
    "Heavy Belt",
    "Sapphire Ring",
}


def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_current_league() -> str:
    leagues = fetch_json("https://poe.ninja/poe2/api/economy/leagues")
    if not leagues:
        raise RuntimeError("활성 리그 목록을 불러오지 못했습니다.")
    first = leagues[0]
    return (first.get("id") or first.get("name")) if isinstance(first, dict) else str(first)


def load_latest_neversink_base() -> str:
    """네버싱크 공식 GitHub에서 최신 PoE 2 필터를 받아오고, 실패 시 로컬 백업본 사용"""
    filename = f"NeverSink's filter 2 - {NEVERSINK_STRICTNESS}.filter"
    url = f"{NEVERSINK_REPO_RAW}/{urllib.parse.quote(filename)}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=20) as resp:
            content = resp.read().decode("utf-8-sig")
        if "Show" in content and len(content) > 10000:
            BASE_FILTER_FILE.write_text(content, encoding="utf-8")
            print(f"[동기화 성공] 네버싱크 최신본 다운로드 완료: {filename}")
            return content
    except Exception as e:
        print(f"[경고] 네버싱크 최신본 다운로드 실패({e}) -> 기존 로컬 백업본 사용")

    if BASE_FILTER_FILE.exists():
        return BASE_FILTER_FILE.read_text(encoding="utf-8-sig")
    raise RuntimeError("네버싱크 원본을 다운로드하지 못했고 백업 파일도 없습니다.")


def extract_neversink_eco_bases(base_text: str) -> dict[int, set[str]]:
    """네버싱크 [[0700]] Economy Crafting Bases 실제 본문에서 활성화된 ilvl별 고가 베이스 추출"""
    result: dict[int, set[str]] = defaultdict(set)
    match = re.search(
        r"#={10,}\r?\n#\s*[[0700]].*?(?=#={10,}\r?\n#\s*[[0800]])",
        base_text,
        flags=re.DOTALL,
    )
    if not match:
        return result

    section = match.group(0)
    for block in re.split(r"\r?\n\s*\r?\n", section):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines or not lines[0].startswith("Show"):
            continue
        ilvl_m = re.search(r"ItemLevel\s*>=\s*(\d+)", block)
        bt_m = re.search(r"BaseType\s*==\s*(.+)", block)
        if not ilvl_m or not bt_m:
            continue
        ilvl = int(ilvl_m.group(1))
        names = re.findall(r'"([^"]+)"', bt_m.group(1))
        result[ilvl].update(names)

    return result


def patch_gold_stack_threshold(base_text: str) -> str:
    """[[0100]] Gold 섹션의 Hide 직전에 GOLD_MIN_STACK 이상 표시 규칙 삽입"""
    if GOLD_MIN_STACK <= 0:
        return base_text

    gold_show_rule = "\n".join(
        [
            f"# [골드 수급용] {GOLD_MIN_STACK}골드 이상 바닥 골드 더미 표시 (기존 650 미만 숨김 완화)",
            "Show",
            f"    StackSize >= {GOLD_MIN_STACK}",
            '    BaseType == "Gold"',
            "    SetFontSize 34",
            "    SetTextColor 235 215 140 255",
            "    SetBorderColor 180 150 60 220",
            "    SetBackgroundColor 20 20 0 215",
            "
