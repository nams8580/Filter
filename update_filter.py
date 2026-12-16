import datetime
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

# === 기본 설정 ===
USER_AGENT = "PoE2FriendFilter/3.1 (github.com/nams8580/Filter)"
SOUND_FILE = "1_currency_s.mp3"
BASE_FILTER_FILE = Path("base_neversink.filter")
OUTPUT_FILTER_FILE = Path("MyFilter.filter")
CACHE_FILE = Path("price_cache.json")

# 네버싱크 PoE 2 엄격도 선택:
# "3-STRICT" / "4-VERY-STRICT" (엔드게임 추천) / "5-UBER-STRICT" / "6-UBER-PLUS-STRICT"
NEVERSINK_STRICTNESS = "4-VERY-STRICT"
NEVERSINK_REPO_RAW = "https://raw.githubusercontent.com/NeverSinkDev/NeverSink-Filter-for-PoE2/main"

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

# poe.ninja PoE 2 고유 아이템(Stash) 카테고리 — PoE 2는 복수형 필수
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

# 찬스 오브로 노릴 수 있는 장비류 카테고리 (주얼/서판/유물/플라스크/부적 제외)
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
MIN_EXCHANGE_VOLUME = 2.0   # 화폐/거래소 품목 최소 거래량
MIN_STASH_LISTINGS = 5      # 고유 아이템 최소 매물 수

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

# 찬스 오브용 고가 일반(Normal) 베이스 기본 고정 목록 (3D+ 고유템 베이스가 여기에 자동 추가됨)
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
    """네버싱크 [[0700]] Economy Crafting Bases 구간에서 활성화된 ilvl별 고가 베이스 추출"""
    result: dict[int, set[str]] = defaultdict(set)
    match = re.search(
        r"#\s*\[\[0700\]\].*?(?=#\s*\[\[0800\]\])",
        base_text,
        flags=re.DOTALL,
    )
    if not match:
        return result

    section = match.group(0)
    # 빈 줄 기준으로 블록 분리 (주석 처리된 #Show 블록은 자동 제외)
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


def extract_stash_divine_value(line: dict, core: dict, divine_per_exalted: float) -> float | None:
    """PoE 2 Stash API의 다양한 가격 필드(divineValue / primaryValue / exaltedValue) 안전 파싱"""
    if line.get("divineValue") is not None:
        return float(line["divineValue"])
    if line.get("primaryValue") is not None:
        return to_divine_value(float(line["primaryValue"]), core)
    if line.get("exaltedValue") is not None and divine_per_exalted > 0:
        return float(line["exaltedValue"]) * divine_per_exalted
    return None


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
                ["Mirrored False", "Corrupted False", "Rarity Normal", f"ItemLevel >= {ilvl}"],
                styles,
                items,
            )
        )
    return blocks


def main():
    league = get_current_league()
    encoded_league = urllib.parse.quote(league)
    cache = load_cache()
    base_text = load_latest_neversink_base()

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

        lines = data.get("lines", [])
        if not lines:
            continue
        print(f"[수집] Exchange/{cat}: {len(lines)}개 항목")

        core = data.get("core", {})
        id_to_name = {
            item["id"]: item["name"]
            for item in data.get("items", [])
            if "id" in item and "name" in item
        }

        for line in lines:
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

    # 2. 고유 아이템 수집 & 멀티 베이스 판별 (PoE 2 복수형 카테고리 적용)
    # base_type -> list of (unique_name, divine_price, is_chanceable)
    unique_by_base: dict[str, list[tuple[str, float, bool]]] = defaultdict(list)

    for cat in UNIQUE_CATEGORIES:
        url = f"https://poe.ninja/poe2/api/economy/stash/current/item/overview?league={encoded_league}&type={cat}"
        try:
            data = fetch_json(url)
        except Exception as e:
            print(f"[스킵] Stash/{cat}: {e}")
            continue

        lines = data.get("lines", [])
        print(f"[수집] Stash/{cat}: {len(lines)}개 항목")
        if not lines:
            continue

        core = data.get("core", {})
        is_chanceable = cat in CHANCEABLE_UNIQUE_CATEGORIES

        for line in lines:
            u_name = line.get("name")
            base = line.get("baseType")
            if not u_name or not base:
                continue

            div_val = extract_stash_divine_value(line, core, divine_per_exalted)
            raw_count = line.get("listingCount")
            if raw_count is None:
                raw_count = line.get("count")
            is_reliable = (int(raw_count) >= MIN_STASH_LISTINGS) if raw_count is not None else True

            price = safe_price(f"uq:{u_name}|{base}", div_val, is_reliable, cache)
            if price is not None:
                unique_by_base[base].append((u_name, price, is_chanceable))

    uq_s_plus_pure, uq_s_plus_multi = set(), set()
    uq_s_pure, uq_s_multi = set(), set()
    auto_chance_bases = set(MANUAL_CHANCE_BASES)

    for base, entries in unique_by_base.items():
        prices = [p for _, p, _ in entries]
        max_p, min_p = max(prices), min(prices)
        can_chance = any(c for _, p, c in entries if p >= TIER_S_PLUS_DIV)

        if max_p >= TIER_S_PLUS_DIV:
            if can_chance and base != "Ring":
                auto_chance_bases.add(base)
            if len(entries) > 1 and min_p < TIER_S_PLUS_DIV:
                uq_s_plus_multi.add(base)
            else:
                uq_s_plus_pure.add(base)
        elif max_p >= TIER_S_DIV:
            if len(entries) > 1 and min_p < TIER_S_DIV:
                uq_s_multi.add(base)
            else:
                uq_s_pure.add(base)

    # 3. 크래프팅 베이스 (네버싱크 [0700] 시세 베이스 자동 추출 + 수동 30엑잘+ 베이스 병합)
    eco_craft_bases = extract_neversink_eco_bases(base_text)
    for ilvl, names in MANUAL_CRAFT_BASES.items():
        eco_craft_bases[ilvl].update(names)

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
        f"# Thresholds: S+ >= {TIER_S_PLUS_DIV}D | S >= {TIER_S_DIV}D | 30Ex ≈ {base_30ex_div:.3f}D",
        "# ======================================================================\n",
        make_block("[S+ 3D+] 화폐/거래소 품목", [], STYLE_S_PLUS, ex_s_plus),
        make_block("[S+ 3D+] 고유 아이템 (확정 고가)", ["Rarity Unique"], STYLE_S_PLUS, uq_s_plus_pure),
        make_block("[S+ 3D+] 고유 아이템 (멀티 베이스 - 고가 가능성)", ["Rarity Unique"], STYLE_S_PLUS_MULTI, uq_s_plus_multi),
        make_block("[S 1D+] 화폐/거래소 품목", [], STYLE_S, ex_s),
        make_block("[S 1D+] 고유 아이템 (확정 고가)", ["Rarity Unique"], STYLE_S, uq_s_pure),
        make_block("[S 1D+] 고유 아이템 (멀티 베이스 - 고가 가능성)", ["Rarity Unique"], STYLE_S_MULTI, uq_s_multi),
        *make_ilvl_base_blocks("[고가 크래프팅 베이스] 네버싱크 시세 + 수동 30Ex+", eco_craft_bases, STYLE_BASE_30EX),
        make_block("[찬스 베이스] 3디바인+ 고유템 공유 일반(Normal) 베이스", ["Mirrored False", "Corrupted False", "Rarity Normal"], STYLE_CHANCE_BASE, auto_chance_bases),
        "# ======================================================================",
        "# [END OF DYNAMIC OVERLAY] 아래부터 NeverSink 원본 엔드게임 필터 시작",
        "# ======================================================================\n",
    ]

    overlay_text = "\n".join(part for part in overlay_parts if part)
    OUTPUT_FILTER_FILE.write_text(overlay_text + "\n" + base_text, encoding="utf-8")

    total_craft = sum(len(v) for v in eco_craft_bases.values())
    print(
        f"[{league}] 병합 완료 | "
        f"S+(3D+): 화폐 {len(ex_s_plus)}, 고유 {len(uq_s_plus_pure)}+{len(uq_s_plus_multi)}(멀티) | "
        f"S(1D+): 화폐 {len(ex_s)}, 고유 {len(uq_s_pure)}+{len(uq_s_multi)}(멀티) | "
        f"크래프팅 베이스: {total_craft} / 찬스 베이스: {len(auto_chance_bases)}"
    )


if __name__ == "__main__":
    main()
