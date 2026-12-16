import datetime
import json
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

# === 기본 설정 ===
USER_AGENT = "PoE2FriendFilter/3.0 (github.com/nams8580/Filter)"
SOUND_FILE = "1_currency_s.mp3"
BASE_FILTER_FILE = Path("base_neversink.filter")
OUTPUT_FILTER_FILE = Path("MyFilter.filter")
CACHE_FILE = Path("price_cache.json")

# 네버싱크 PoE 2 엄격도 선택:
# "3-STRICT" / "4-VERY-STRICT" (엔드게임 추천) / "5-UBER-STRICT" / "6-UBER-PLUS-STRICT"
NEVERSINK_STRICTNESS = "4-VERY-STRICT"
NEVERSINK_REPO_RAW = "https://raw.githubusercontent.com/NeverSinkDev/NeverSink-Filter-for-PoE2/main"

# poe.ninja PoE 2 카테고리 (존재하지 않는 카테고리는 자동 스킵)
EXCHANGE_CATEGORIES = [
    "Currency",
    "Fragments",
    "Essences",
    "SoulCores",
    "Runes",
    "Ritual",
    "Delirium",
    "Expedition",
    "Ultimatum",
    "Idols",
    "Abyss",
    "Talismans",
]
UNIQUE_CATEGORIES = [
    "UniqueWeapon",
    "UniqueArmour",
    "UniqueAccessory",
    "UniqueFlask",
    "UniqueJewel",
    "UniqueRelic",
]
BASE_CATEGORIES = ["BaseType"]

# 가격 컷라인
TIER_S_PLUS_DIV = 3.0       # 3 디바인 이상 (S+ 초강조 + 1_currency_s.mp3)
TIER_S_DIV = 1.0            # 1 디바인 이상 (S 강조 + 1_currency_s.mp3)
BASE_MIN_EXALTED = 30.0     # 크래프팅 베이스 표기 기준 (30 엑잘티드 이상)
DEFAULT_CRAFT_ILVL = 81     # API에 레벨 정보가 없는 크래프팅 베이스 기본 ilvl 컷

# 이상치 방어 기준
MIN_EXCHANGE_VOLUME = 2.0   # 화폐/거래소 품목 최소 거래량
MIN_STASH_LISTINGS = 5      # 고유/베이스 최소 매물 수

# 시세와 무관하게 무조건 S+/S에 고정할 화폐
ALWAYS_TIER_S_PLUS = {
    "Mirror of Kalandra",
    "Hinekora's Lock",
}
ALWAYS_TIER_S = {
    "Divine Orb",
    "Perfect Jeweller's Orb",
}

# API에 누락될 경우 수동으로 30엑잘+ 표기할 크래프팅 베이스 (ilvl: {베이스명})
MANUAL_CRAFT_BASES: dict[int, set[str]] = {
    # 예시: 82: {"Gemini Bow"},
}

# 찬스 오브용 고가 일반(Normal) 베이스 수동 추가 (레벨 무관)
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


def load_cache() -> dict:
    if CACHE_FILE.exists():
        try:
            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_cache(cache: dict):
    CACHE_FILE.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def to_divine_value(raw_val: float, core: dict) -> float:
    primary = (core.get("primary") or "divine").lower()
    if primary == "divine":
        return raw_val
    rates = core.get("rates") or {}
    div_rate = rates.get("divine")
    if div_rate:
        rate = float(div_rate)
        return raw_val * rate if rate < 1 else raw_val / rate
    return raw_val


def safe_price(cache_key: str, new_val: float | None, is_reliable: bool, cache: dict) -> float | None:
    """이상치 방어: 거래량/매물이 부족하거나 0 이하 비정상 값이면 직전 캐시 유지"""
    prev = cache.get(cache_key)
    if new_val is None or new_val <= 0 or not is_reliable:
        return prev
    cache[cache_key] = round(new_val, 5)
    return new_val


def format_basetypes(names: set[str]) -> str:
    return " ".join(f'"{name}"' for name in sorted(names))


def make_block(comment: str, conditions: list[str], styles: list[str], items: set[str]) -> str:
    if not items:
        return ""
    lines = [f"# {comment}", "Show"]
    for cond in conditions:
        lines.append(f"    {cond}")
    lines.append(f"    BaseType == {format_basetypes(items)}")
    for style in styles:
        lines.append(f"    {style}")
    return "\n".join(lines) + "\n"


def make_ilvl_base_blocks(tier_label: str, by_ilvl: dict[int, set[str]], styles: list[str]) -> list[str]:
    blocks = []
    for ilvl in sorted(by_ilvl.keys(), reverse=True):
        items = by_ilvl[ilvl]
        if not items:
            continue
        blocks.append(
            make_block(
                f"{tier_label} (ilvl {ilvl}+)",
                ["Rarity <= Rare", "Corrupted False", f"ItemLevel >= {ilvl}"],
                styles,
                items,
            )
        )
    return blocks


def main():
    league = get_current_league()
    encoded_league = urllib.parse.quote(league)
    cache = load_cache()

    # 1. 화폐/거래소 품목 수집 (1디바인 이상만 상단 오버레이에 배정)
    ex_s_plus = set(ALWAYS_TIER_S_PLUS)
    ex_s = set(ALWAYS_TIER_S) - ex_s_plus
    divine_per_exalted = cache.get("__rate_divine_per_exalted__", 0.01)

    for cat in EXCHANGE_CATEGORIES:
        url = f"https://poe.ninja/poe2/api/economy/exchange/current/overview?league={encoded_league}&type={cat}"
        try:
            data = fetch_json(url)
        except Exception as e:
            print(f"[스킵] Exchange/{cat}: {e}")
            continue

        core = data.get("core", {})
        id_to_name = {
            item["id"]: item["name"]
            for item in data.get("items", [])
            if "id" in item and "name" in item
        }

        for line in data.get("lines", []):
            name = id_to_name.get(line.get("id"))
            if not name:
                continue

            raw_val = line.get("primaryValue")
            vol = float(line.get("volumePrimaryValue") or 0)
            div_val = to_divine_value(float(raw_val), core) if raw_val is not None else None

            if name == "Exalted Orb" and div_val and div_val > 0:
                divine_per_exalted = div_val
                cache["__rate_divine_per_exalted__"] = round(div_val, 6)

            price = safe_price(f"ex:{name}", div_val, vol >= MIN_EXCHANGE_VOLUME, cache)
            if price is None or name in ex_s_plus or name in ex_s:
                continue

            if price >= TIER_S_PLUS_DIV:
                ex_s_plus.add(name)
            elif price >= TIER_S_DIV:
                ex_s.add(name)

    ex_s -= ex_s_plus
    base_30ex_div = BASE_MIN_EXALTED * divine_per_exalted

    # 2. 고유 아이템 수집 & 멀티 베이스 판별 (1디바인 미만은 오버레이 제외 -> 네버싱크 원복)
    unique_by_base: dict[str, list[tuple[str, float]]] = defaultdict(list)

    for cat in UNIQUE_CATEGORIES:
        url = f"https://poe.ninja/poe2/api/economy/stash/current/item/overview?league={encoded_league}&type={cat}"
        try:
            data = fetch_json(url)
        except Exception as e:
            print(f"[스킵] Stash/{cat}: {e}")
            continue

        core = data.get("core", {})
        for line in data.get("lines", []):
            u_name = line.get("name")
            base = line.get("baseType")
            if not u_name or not base:
                continue

            raw_val = line.get("primaryValue")
            if raw_val is None:
                raw_val = line.get("divineValue")
            listings = int(line.get("listingCount") or line.get("count") or 0)
            div_val = to_divine_value(float(raw_val), core) if raw_val is not None else None

            price = safe_price(f"uq:{u_name}|{base}", div_val, listings >= MIN_STASH_LISTINGS, cache)
            if price is not None:
                unique_by_base[base].append((u_name, price))

    uq_s_plus_pure, uq_s_plus_multi = set(), set()
    uq_s_pure, uq_s_multi = set(), set()

    for base, entries in unique_by_base.items():
        prices = [p for _, p in entries]
        max_p, min_p = max(prices), min(prices)

        if max_p >= TIER_S_PLUS_DIV:
            if len(entries) > 1 and min_p < TIER_S_PLUS_DIV:
                uq_s_plus_multi.add(base)
            else:
                uq_s_plus_pure.add(base)
        elif max_p >= TIER_S_DIV:
            if len(entries) > 1 and min_p < TIER_S_DIV:
                uq_s_multi.add(base)
            else:
                uq_s_pure.add(base)

    # 3. 30 엑잘티드 이상 베이스 아이템 수집 (ItemLevel별 분류)
    base_s_plus: dict[int, set[str]] = defaultdict(set)
    base_s: dict[int, set[str]] = defaultdict(set)
    base_30ex: dict[int, set[str]] = defaultdict(set)

    for ilvl, names in MANUAL_CRAFT_BASES.items():
        base_30ex[ilvl].update(names)

    for cat in BASE_CATEGORIES:
        url = f"https://poe.ninja/poe2/api/economy/stash/current/item/overview?league={encoded_league}&type={cat}"
        try:
            data = fetch_json(url)
        except Exception as e:
            print(f"[스킵] Stash/{cat}: {e}")
            continue

        core = data.get("core", {})
        for line in data.get("lines", []):
            base = line.get("baseType") or line.get("name")
            if not base:
                continue

            ilvl = int(line.get("levelRequired") or DEFAULT_CRAFT_ILVL)
            raw_val = line.get("primaryValue")
            if raw_val is None:
                raw_val = line.get("divineValue")
            listings = int(line.get("listingCount") or line.get("count") or 0)
            div_val = to_divine_value(float(raw_val), core) if raw_val is not None else None

            price = safe_price(f"base:{base}|{ilvl}", div_val, listings >= MIN_STASH_LISTINGS, cache)
            if price is None:
                continue

            if price >= TIER_S_PLUS_DIV:
                base_s_plus[ilvl].add(base)
            elif price >= TIER_S_DIV:
                base_s[ilvl].add(base)
            elif price >= base_30ex_div:
                base_30ex[ilvl].add(base)

    for ilvl in set(base_s.keys()) | set(base_30ex.keys()):
        base_s[ilvl] -= base_s_plus[ilvl]
        base_30ex[ilvl] -= (base_s_plus[ilvl] | base_s[ilvl])

    save_cache(cache)

    # 4. 스타일 프리셋 (1디바인 이상 전체에 1_currency_s.mp3 적용)
    STYLE_S_PLUS = [
        "SetFontSize 45",
        "SetTextColor 255 0 0 255",
        "SetBorderColor 255 0 255 255",
        "SetBackgroundColor 255 255 255 255",
        "MinimapIcon 0 Red Star",
        "PlayEffect Red",
        f'CustomAlertSoundOptional "{SOUND_FILE}" 300',
    ]
    STYLE_S_PLUS_MULTI = [
        "SetFontSize 45",
        "SetTextColor 255 255 255 255",
        "SetBorderColor 255 0 255 255",
        "SetBackgroundColor 175 0 40 255",
        "MinimapIcon 0 Purple Star",
        "PlayEffect Purple",
        f'CustomAlertSoundOptional "{SOUND_FILE}" 300',
    ]
    STYLE_S = [
        "SetFontSize 43",
        "SetTextColor 255 255 255 255",
        "SetBorderColor 255 215 0 255",
        "SetBackgroundColor 235 80 20 255",
        "MinimapIcon 0 Yellow Circle",
        "PlayEffect Yellow",
        f'CustomAlertSoundOptional "{SOUND_FILE}" 300',
    ]
    STYLE_S_MULTI = [
        "SetFontSize 43",
        "SetTextColor 255 215 0 255",
        "SetBorderColor 255 215 0 255",
        "SetBackgroundColor 120 45 10 255",
        "MinimapIcon 1 Orange Circle",
        "PlayEffect Orange",
        f'CustomAlertSoundOptional "{SOUND_FILE}" 300',
    ]
    STYLE_BASE_30EX = [
        "SetFontSize 40",
        "SetTextColor 0 255 230 255",
        "SetBorderColor 0 255 230 255",
        "SetBackgroundColor 15 55 65 245",
        "MinimapIcon 1 Cyan Diamond",
        "PlayEffect Cyan",
        "PlayAlertSound 6 280",
    ]
    STYLE_CHANCE_BASE = [
        "SetFontSize 38",
        "SetTextColor 180 255 255 255",
        "SetBorderColor 0 210 210 255",
        "SetBackgroundColor 20 40 50 235",
        "MinimapIcon 2 Cyan Square",
        "PlayAlertSound 6 220",
    ]

    now_kst = (
        datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)
    ).strftime("%Y-%m-%d %H:%M KST")

    overlay_parts = [
        "# ======================================================================",
        f"# [DYNAMIC ECONOMY OVERLAY] NeverSink {NEVERSINK_STRICTNESS} + Live Economy",
        f"# Updated: {now_kst} | League: {league}",
        f"# Thresholds: S+ >= {TIER_S_PLUS_DIV}D | S >= {TIER_S_DIV}D | Base >= {int(BASE_MIN_EXALTED)}Ex ({base_30ex_div:.3f}D)",
        "# ======================================================================\n",
        make_block("[S+ 3D+] 화폐/거래소 품목", [], STYLE_S_PLUS, ex_s_plus),
        make_block("[S+ 3D+] 고유 아이템 (확정 고가)", ["Rarity Unique"], STYLE_S_PLUS, uq_s_plus_pure),
        make_block("[S+ 3D+] 고유 아이템 (멀티 베이스 - 고가 가능성)", ["Rarity Unique"], STYLE_S_PLUS_MULTI, uq_s_plus_multi),
        *make_ilvl_base_blocks("[S+ 3D+] 크래프팅 베이스", base_s_plus, STYLE_S_PLUS),
        make_block("[S 1D+] 화폐/거래소 품목", [], STYLE_S, ex_s),
        make_block("[S 1D+] 고유 아이템 (확정 고가)", ["Rarity Unique"], STYLE_S, uq_s_pure),
        make_block("[S 1D+] 고유 아이템 (멀티 베이스 - 고가 가능성)", ["Rarity Unique"], STYLE_S_MULTI, uq_s_multi),
        *make_ilvl_base_blocks("[S 1D+] 크래프팅 베이스", base_s, STYLE_S),
        *make_ilvl_base_blocks("[30Ex+] 크래프팅 베이스", base_30ex, STYLE_BASE_30EX),
        make_block("[찬스 베이스] 고가 고유템용 일반(Normal) 베이스", ["Rarity Normal", "Corrupted False"], STYLE_CHANCE_BASE, MANUAL_CHANCE_BASES),
        "# ======================================================================",
        "# [END OF DYNAMIC OVERLAY] 아래부터 NeverSink 원본 엔드게임 필터 시작",
        "# ======================================================================\n",
    ]

    overlay_text = "\n".join(part for part in overlay_parts if part)
    base_text = load_latest_neversink_base()

    OUTPUT_FILTER_FILE.write_text(overlay_text + "\n" + base_text, encoding="utf-8")

    total_b_sp = sum(len(v) for v in base_s_plus.values())
    total_b_s = sum(len(v) for v in base_s.values())
    total_b_30 = sum(len(v) for v in base_30ex.values())
    print(
        f"[{league}] 네버싱크 병합 완료 | "
        f"S+(3D+): 화폐 {len(ex_s_plus)}, 고유 {len(uq_s_plus_pure)}+{len(uq_s_plus_multi)}(멀티), 베이스 {total_b_sp} | "
        f"S(1D+): 화폐 {len(ex_s)}, 고유 {len(uq_s_pure)}+{len(uq_s_multi)}(멀티), 베이스 {total_b_s} | "
        f"30Ex+ 베이스: {total_b_30}"
    )


if __name__ == "__main__":
    main()
