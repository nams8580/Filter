import datetime
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

# === 기본 설정 ===
USER_AGENT = "PoE2FriendFilter/3.5 (github.com/nams8580/Filter)"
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

# === 패치로 삭제·변경된 구버전 베이스 자동 제거 목록 ===
DEPRECATED_BASETYPES = {
    "Crimson Copper",
}

# === 고가 고유템 베이스 오탐 방지: 상단 1D+/3D+ 고유 블록에서 제외할 베이스 ===
IGNORED_UNIQUE_BASES = {
    "Amethyst Ring",
}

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
MIN_STASH_LISTINGS = 15

# 시세와 무관하게 무조건 S+/S에 고정할 화폐
ALWAYS_TIER_S_PLUS = {
    "Mirror of Kalandra",
    "Hinekora's Lock",
}
ALWAYS_TIER_S = {
    "Divine Orb",
    "Perfect Jeweller's Orb",
}

# S티어(1D+)로 무조건 고정할 일반(Normal) 베이스 목록
ALWAYS_S_NORMAL_BASES: set[str] = {
    "Tribal Mask",
}

# 네버싱크 [0700] 외에 본인이 추가로 30엑잘+ 표기할 크래프팅 베이스 (ilvl: {베이스명})
MANUAL_CRAFT_BASES: dict[int, set[str]] = {}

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
        r"#={10,}\r?\n#\s*\[\[0700\]\].*?(?=#={10,}\r?\n#\s*\[\[0800\]\])",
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


def remove_deprecated_basetypes(text: str) -> str:
    """패치로 삭제·변경되어 오류를 유발하는 BaseType 문자열을 필터에서 자동 제거"""
    for item in DEPRECATED_BASETYPES:
        text = (
            text.replace(f' "{item}"', "")
            .replace(f'"{item}" ', "")
            .replace(f'"{item}"', "")
        )
    return text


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
            "    DisableDropSound True",
            "",
        ]
    )

    pattern = r'(Hide\s*#[^\r\n]*\$type->gold[^\r\n]*\r?\n\s*BaseType\s*==\s*"Gold")'
    new_text, count = re.subn(
        pattern,
        lambda m: gold_show_rule + "\n" + m.group(1),
        base_text,
        count=1,
    )
    if count == 0:
        print("[경고] [[0100]] Gold Hide 블록을 찾지 못해 바닥 골드 완화를 건너뛰었습니다.")
    return new_text


def inject_before_section(base_text: str, section_code: str, snippet: str) -> str:
    """목차가 아닌 네버싱크 실제 본문 섹션([[xxxx]]) 바로 위에 커스텀 규칙 삽입"""
    if not snippet.strip():
        return base_text
    pattern = rf"(#={{10,}}\r?\n#\s*\[\[{section_code}\]\])"
    new_text, count = re.subn(
        pattern,
        lambda m: snippet.rstrip() + "\n\n" + m.group(1),
        base_text,
        count=1,
    )
    if count == 0:
        print(f"[경고] 네버싱크 [[{section_code}]] 섹션을 찾지 못해 삽입을 건너뛰었습니다.")
    return new_text


def build_gold_vendor_blocks() -> tuple[str, str]:
    """골드 수급용 1~2칸 희귀 장신구 블록 + 소켓 소형 희귀템/마법봉 블록 생성 (무음 / 연두색)"""
    if not ENABLE_GOLD_VENDOR_RARES:
        return "", ""

    gold_style = [
        "    SetFontSize 36",
        "    SetTextColor 200 245 120 255",
        "    SetBorderColor 140 220 90 255",
        "    SetBackgroundColor 20 40 25 235",
        "    DisableDropSound True",
    ]

    jewellery_block = "\n".join(
        [
            "# ======================================================================",
            f"# [골드 수급용] 1~{GOLD_VENDOR_MAX_WIDTH}칸 희귀 장신구 (ilvl {GOLD_VENDOR_MIN_ILVL}+ / 무음 / 전용 연두색)",
            "# 엑조틱·특수·고티어 미확인(T2~T5) 장신구는 상단 네버싱크 규칙 그대로 유지",
            "# ======================================================================",
            "Show",
            "    Rarity Rare",
            f"    ItemLevel >= {GOLD_VENDOR_MIN_ILVL}",
            f"    Width <= {GOLD_VENDOR_MAX_WIDTH}",
            "    Height <= 1",
            '    Class == "Amulets" "Belts" "Rings"',
            *gold_style,
        ]
    )

    extra_blocks = []
    if INCLUDE_GOLD_SOCKETED_SMALL:
        extra_blocks.append(
            "\n".join(
                [
                    f"# [골드 수급용] 소켓 달린 소형(2x2 이하) 희귀템 (ilvl {GOLD_VENDOR_MIN_ILVL}+ / 무음 / 전용 연두색)",
                    "Show",
                    "    Rarity Rare",
                    f"    ItemLevel >= {GOLD_VENDOR_MIN_ILVL}",
                    "    Sockets > 0",
                    "    Width <= 2",
                    "    Height <= 2",
                    *gold_style,
                ]
            )
        )

    if INCLUDE_GOLD_WANDS:
        extra_blocks.append(
            "\n".join(
                [
                    f"# [골드 수급용] 숨겨지던 1x3 희귀 마법봉 구조 (ilvl {GOLD_VENDOR_MIN_ILVL}+ / 무음 / 전용 연두색)",
                    "Show",
                    "    Rarity Rare",
                    f"    ItemLevel >= {GOLD_VENDOR_MIN_ILVL}",
                    "    Width <= 1",
                    "    Height <= 3",
                    '    Class == "Wands"',
                    *gold_style,
                ]
            )
        )

    return jewellery_block, "\n\n".join(extra_blocks)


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
    if line.get("divineValue") is not None:
        return float(line["divineValue"])
    if line.get("primaryValue") is not None:
        return to_divine_value(float(line["primaryValue"]), core)
    if line.get("exaltedValue") is not None and divine_per_exalted > 0:
        return float(line["exaltedValue"]) * divine_per_exalted
    return None


def safe_price(cache_key: str, new_val: float | None, is_reliable: bool, cache: dict) -> float | None:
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

    # 1. 화폐/거래소 품목 수집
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

    # 2. 고유 아이템 수집 & 멀티 베이스 판별
    unique_by_base: dict[str, list[tuple[str, float, bool]]] = defaultdict(list)

    for cat in UNIQUE_CATEGORIES:
        url = f"https://poe.ninja/poe2/api/economy/stash/current/item/overview?league={encoded_league}&type={cat}"
        try:
            data = fetch_json(url)
        except Exception as e:
            print(f"[스킵] Stash/{cat}: {e}")
            continue

        lines = data.get("lines", [])
        if not lines:
            continue

        core = data.get("core", {})
        is_chanceable = cat in CHANCEABLE_UNIQUE_CATEGORIES

        for line in lines:
            u_name = line.get("name")
            base = line.get("baseType")
            if not u_name or not base or base in IGNORED_UNIQUE_BASES:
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
        if base in IGNORED_UNIQUE_BASES:
            continue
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

    # 3. 네버싱크 [0700] 고가 크래프팅 베이스 추출 + 수동 30Ex+ 병합
    eco_craft_bases = extract_neversink_eco_bases(base_text)
    for ilvl, names in MANUAL_CRAFT_BASES.items():
        eco_craft_bases[ilvl].update(names)

    save_cache(cache)

    # 4. 스타일 프리셋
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
        f"# Thresholds: S+ >= {TIER_S_PLUS_DIV}D | S >= {TIER_S_DIV}D | 30Ex ≈ {base_30ex_div:.3f}D | Gold >= {GOLD_MIN_STACK}",
        "# ======================================================================\n",
        make_block(
            "[S티어 고정] 일반(Normal) 고가 베이스",
            ["Mirrored False", "Corrupted False", "Rarity Normal"],
            STYLE_S,
            ALWAYS_S_NORMAL_BASES,
        ),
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

    # 5. 네버싱크 본문에 삭제 베이스 제거 + 바닥 골드 완화 + 골드 수급용 희귀템 규칙 삽입
    patched_base = remove_deprecated_basetypes(base_text)
    patched_base = patch_gold_stack_threshold(patched_base)
    gold_jewellery_block, gold_extra_block = build_gold_vendor_blocks()
    patched_base = inject_before_section(patched_base, "1400", gold_jewellery_block)
    patched_base = inject_before_section(patched_base, "1700", gold_extra_block)

    overlay_text = "\n".join(part for part in overlay_parts if part)
    OUTPUT_FILTER_FILE.write_text(overlay_text + "\n" + patched_base, encoding="utf-8")

    total_craft = sum(len(v) for v in eco_craft_bases.values())
    print(
        f"[{league}] 병합 완료 | "
        f"S+(3D+): 화폐 {len(ex_s_plus)}, 고유 {len(uq_s_plus_pure)}+{len(uq_s_plus_multi)}(멀티) | "
        f"S(1D+): 화폐 {len(ex_s)}, 고유 {len(uq_s_pure)}+{len(uq_s_multi)}(멀티) | "
        f"크래프팅 베이스: {total_craft} / 찬스 베이스: {len(auto_chance_bases)} | "
        f"골드({GOLD_MIN_STACK}+), 소형소켓={INCLUDE_GOLD_SOCKETED_SMALL}, 마법봉={INCLUDE_GOLD_WANDS}"
    )


if __name__ == "__main__":
    main()
