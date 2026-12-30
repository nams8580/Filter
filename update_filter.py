import datetime
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

# === 기본 설정 ===
USER_AGENT = "PoE2FriendFilter/4.8 (github.com/nams8580/Filter)"
SOUND_FILE = "1_currency_s.mp3"
BASE_FILTER_FILE = Path("base_neversink.filter")
OUTPUT_FILTER_FILE = Path("MyFilter.filter")
CACHE_FILE = Path("price_cache.json")

# 네버싱크 PoE 2 엄격도 선택:
# "3-STRICT" / "4-VERY-STRICT" / "5-UBER-STRICT" (고속 엔드게임 추천) / "6-UBER-PLUS-STRICT"
NEVERSINK_STRICTNESS = "5-UBER-STRICT"
NEVERSINK_REPO_RAW = "https://raw.githubusercontent.com/NeverSinkDev/NeverSink-Filter-for-PoE2/main"

# === 펍건(Fubgun) 스타일 엔드게임 튜닝 ===
ENABLE_FUBGUN_TUNING = True           # False로 바꾸면 네버싱크 순정 기반으로 복원

# === 저레벨 마법·희귀 장비 숨김 설정 (엔드게임 맵 AreaLevel >= 65 전용) ===
ENABLE_HIDE_LOW_ILVL_MAGIC_RARE = True
HIDE_MAGIC_RARE_MAX_ILVL = 81         # 일반 장비: 81레벨 이하 숨김 -> 82레벨부터 표시
HIDE_RING_AMULET_MR_MAX_ILVL = 80     # 반지·목걸이: 80레벨 이하 숨김 -> 81레벨부터 표시
KEEP_LOW_ILVL_UNID_T5 = True          # True: 컷라인 이하라도 최상위 베이스 미확인 5티어(T5)는 유지
# 컷라인 이하 마법·희귀여도 무조건 표시할 특별히 비싼 베이스 (엑조틱/초과소켓/초과퀄리티/2중타락은 자동 유지)
KEEP_LOW_ILVL_MAGIC_RARE_BASES = {
    "Breach Ring",
    "Solar Amulet",
}

# === 골드 수급 최적화 설정 ===
GOLD_MIN_STACK = 300                  # 바닥 골드 최소 표시량 (네버싱크 기본 숨김 완화)
ENABLE_GOLD_VENDOR_RARES = True       # False로 바꾸면 골드용 희귀템 표시 전체 끄기
GOLD_VENDOR_MIN_ILVL = 75             # 골드용 희귀템 최소 아이템 레벨 (위 숨김 활성화 시 반지·목걸이 81+, 기타 82+ 표시)
GOLD_VENDOR_MAX_WIDTH = 2             # 1: 1칸(반지·목걸이)만 / 2: 2칸(허리띠)까지 포함
INCLUDE_GOLD_SOCKETED_SMALL = True    # True: 소켓 달린 2x2 이하 희귀템도 연두색 무음 표시
INCLUDE_GOLD_WANDS = False            # True: 숨겨지던 1x3 희귀 마법봉도 연두색 무음 표시

# === 패치로 삭제·변경된 구버전 베이스 자동 제거 목록 ===
DEPRECATED_BASETYPES = {
    "Crimson Copper",
}

# === 엔드게임([[2600]])에서 완전히 숨길 화폐 목록 ===
HIDE_ENDGAME_CURRENCY = {
    "Lesser Jeweller's Orb",
}

# === 고가 고유템 S/S+ 소리 제외 목록 (숨기지 않고 멀티 베이스로 표시만 유지) ===
IGNORED_UNIQUE_BASES = {
    "Amethyst Ring",
    "Bloodstone Amulet",
    "Prismatic Ring",
}
MUTE_IGNORED_UNIQUE_BASES = False     # False: 일반 고유음(3번) 사용 / True: 소리 완전 끄기

# 장비 클래스 목록 (주얼·경로석·플라스크·호신부·유물·서판 제외)
RING_AMULET_CLASS_LINE = 'Class == "Amulets" "Rings"'
OTHER_EQUIPMENT_CLASS_LINE = (
    'Class == "Belts" "Body Armours" "Boots" "Bows" "Bucklers" '
    '"Crest Shields" "Crossbows" "Daggers" "Foci" "Gloves" "Helmets" '
    '"One Hand Maces" "One Hand Swords" "Quarterstaves" "Quivers" '
    '"Sceptres" "Spears" "Staves" "Talismans" "Targes" "Tower Shields" '
    '"Traps" "Two Hand Maces" "Two Hand Swords" "Wands"'
)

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

# 시세와 무관하게 무조건 S+/S(1_currency_s.mp3)에 고정할 화폐
ALWAYS_TIER_S_PLUS = {
    "Mirror of Kalandra",
    "Hinekora's Lock",
}
ALWAYS_TIER_S = {
    "Divine Orb",
}

# 1_currency_s.mp3 대신 기본 6번 사운드(PlayAlertSound 6 300)로 고정할 화폐
DEFAULT_SOUND6_CURRENCY = {
    "Perfect Jeweller's Orb",
}

# S티어(1D+)로 무조건 고정할 일반(Normal) 베이스 목록
ALWAYS_S_NORMAL_BASES: set[str] = set()

# S티어(1_currency_s.mp3)로 무조건 고정할 소켓 조건 베이스 목록 (최소 소켓 수: {베이스명})
# 모든 희귀도(일반·마법·희귀·고유) 포함
ALWAYS_S_SOCKETED_BASES: dict[int, set[str]] = {
    2: {"Twilight Longsword"},
}

# 최상위(T1) 일반 크래프팅 베이스에 추가로 고정할 목록 (ilvl: {베이스명})
MANUAL_TOP_CRAFT_BASES: dict[int, set[str]] = {}

# 일반 고가 크래프팅 베이스(T2)에 추가로 고정할 목록 (ilvl: {베이스명})
MANUAL_CRAFT_BASES: dict[int, set[str]] = {
    80: {"Gold Amulet"},
}

# 찬스 오브용 고가 일반(Normal) 베이스 기본 고정 목록
MANUAL_CHANCE_BASES: set[str] = {
    "Stellar Amulet",
    "Heavy Belt",
    "Sapphire Ring",
}

# === 펍건(Fubgun) 필터 이식 데이터 ===
FUBGUN_S_AUGMENTS = {
    "Aldur's Legacy", "Amanamu's Gaze", "Astrid's Creativity", "Carved Cunning",
    "Carved Majesty", "Carved Tenacity", "Charging Rune", "Emergent Possibility",
    "Emergent Protection", "Emergent Vigour", "Fox Idol",
    "Greater Rune of Alacrity", "Greater Rune of Leadership", "Greater Rune of Nobility",
    "Guatelitzi's Thesis", "Idol of Eeshta", "Idol of Eramir", "Idol of Ralakesh",
    "Idol of Sirrius", "Jiquani's Soul Core of Malediction",
    "Jiquani's Soul Core of Quaking", "Jiquani's Soul Core of Radiance",
    "Jiquani's Soul Core of Severing", "Jiquani's Thesis", "Katla's Gloom",
    "Kurgal's Gaze", "Lesser Charging Rune", "Masterwork Rune",
    "Opiloti's Soul Core of Assault", "Perfect Adept Rune", "Perfect Body Rune",
    "Perfect Charging Rune", "Perfect Desert Rune", "Perfect Glacial Rune",
    "Perfect Inspiration Rune", "Perfect Iron Rune", "Perfect Mind Rune",
    "Perfect Rebirth Rune", "Perfect Resolve Rune", "Perfect Robust Rune",
    "Perfect Stone Rune", "Perfect Storm Rune", "Perfect Ward Rune",
    "Quipolatl's Thesis", "Rabbit Idol", "Raven-Touched Shard", "Serle's Triumph",
    "Soul Core of Azcapa", "Soul Core of Jiquani", "Soul Core of Quipolatl",
    "Soul Core of Vizoma", "Tecrod's Gaze", "Tzamoto's Soul Core of Ferocity",
    "Ulaman's Gaze",
}

FUBGUN_T1_UNIQUE_BASES = {
    "Anemic Flask", "Blacksteel Tower Shield", "Chain Tiara", "Coffer Relic",
    "Diamond", "Effigial Tower Shield", "Embroidered Gloves", "Engraved Bracers",
    "Enlightened Robe", "Fanatic Bow", "Gargantuan Mana Flask", "Giant Maul",
    "Glacial Fortress", "Heartwood Shortbow", "Intricate Crest Shield",
    "Ironclad Vestments", "Lattice Sandals", "Linen Wraps", "Loaded Belt",
    "Mail Belt", "Morning Star", "Pelage Targe", "Perching Staff",
    "Plated Mace", "Primordial Blade", "Pronged Spear", "Raider Plate",
    "Scalper's Jacket", "Scarlet Pendant", "Silver Charm", "Smithing Hammer",
    "Stoic Sceptre", "Stone Tower Shield", "Temple Tablet", "Totemic Greatclub",
    "Twisted Wand", "Two-Stone Ring", "Ultimate Mana Flask", "Viper Cap",
}

# 아예 숨김(Hide) 처리할 저가 고유템 베이스 목록
FUBGUN_HIDE_EARLY_UNIQUES = {
    "Bolstered Mitts", "Emerald Ring", "Execratus Hammer",
    "Firm Bracers", "Hunter Hood", "Ornate Buckler",
    "Ruby Ring", "Tense Crossbow", "Topaz Ring", "Wayfarer Jacket",
}

FUBGUN_UT_RARE_HIDE = {
    "gear4b", "gear3b", "gear4c",
    "j5c", "j4c", "j3c", "j2c",
    "anyremaining5gear", "anyremaining4gear",
    "anyremaining5j", "anyremaining4j",
}
FUBGUN_UT_RARE_MUTE = {
    "gear4a", "gear3a",
    "j4a", "j3a", "j2a",
    "j4b", "j3b", "j2b",
}
FUBGUN_UT_MAGIC_HIDE = {
    "gear2a", "gear5b", "gear4b", "gear3b", "gear2b", "gear4c",
    "j5b", "j4b", "j3b", "j2b", "j5c", "j4c", "j3c", "j2c",
    "anyremaining5gear", "anyremaining4gear", "anyremaining4j",
}
FUBGUN_UT_MAGIC_MUTE = {
    "gear4a", "gear3a", "j4a", "j3a", "anyremaining5j",
}

FUBGUN_META_BOOTS_LINE = (
    'BaseType == "Drakeskin Boots" "Daggerfoot Shoes" "Cryptic Leggings" '
    '"Blacksteel Sabatons" "Sekhema Sandals" "Sandsworn Sandals" '
    '"Quickslip Shoes" "Dragonscale Boots" "Tasalian Greaves" "Vaal Greaves"'
)

FUBGUN_MID_META_BASES = '''# ======================================================================
# [FUBGUN 메타 베이스] [[0300]] 예외/초과소켓 이후 추가 강조 (소리 없음)
# ======================================================================
Show
    SetBackgroundColor 60 0 0
    SetBorderColor 200 0 0
    SetFontSize 45
    SetTextColor 255 149 244
    MinimapIcon 0 Blue Circle
    BaseType == "Warmonger Bow" "Sinister Quarterstaff" "Flying Spear" "Striking Quarterstaff"
    Rarity Normal Unique
    ItemLevel >= 81

Show
    SetBackgroundColor 60 0 0
    SetBorderColor 200 0 0
    SetFontSize 45
    BaseType == "Visceral Quiver" "Breach Ring" "Primed Quiver"
    Rarity Normal Unique
    MinimapIcon 0 Blue Circle
    ItemLevel >= 75

Show
    SetBackgroundColor 60 0 0
    SetBorderColor 200 0 0
    SetFontSize 45
    MinimapIcon 0 Blue Circle
    Rarity Normal Unique
    ItemLevel >= 75
    SetTextColor 255 149 244
    BaseType == "Sinister Quarterstaff" "Ashen Staff" "Pyrophyte Staff" "Chiming Staff" "Sanctified Staff" "Roaring Staff" "Soaring Spear" "Dueling Wand" "Reaping Staff" "Warbow" "Masterwork Trap" "Mechanised Trap" "Hook Trap" "Voltaic Trap" "Lethal Trap" "Storm Dagger" "Midnight Dirk" "Ornate Knife" "Voltaic Staff" "Desolate Crossbow" "Warmonger Bow" "Montante" "Rending Staff" "Greatsword"'''


def build_fubgun_top_meta_bases() -> str:
    """펍건 상단 메타 베이스 생성 (저레벨 희귀 숨김 활성화 시 부츠 희귀는 82+만 강조)"""
    if ENABLE_HIDE_LOW_ILVL_MAGIC_RARE:
        rare_boots_min_ilvl = HIDE_MAGIC_RARE_MAX_ILVL + 1
        boots_section = f'''Show
    SetBackgroundColor 60 0 0
    SetBorderColor 200 0 0
    SetFontSize 45
    {FUBGUN_META_BOOTS_LINE}
    Rarity Normal
    ItemLevel >= 78

Show
    SetBackgroundColor 60 0 0
    SetBorderColor 200 0 0
    SetFontSize 45
    {FUBGUN_META_BOOTS_LINE}
    Rarity Rare
    ItemLevel >= {rare_boots_min_ilvl}'''
    else:
        boots_section = f'''Show
    SetBackgroundColor 60 0 0
    SetBorderColor 200 0 0
    SetFontSize 45
    {FUBGUN_META_BOOTS_LINE}
    Rarity Normal Rare
    ItemLevel >= 78'''

    return f'''# ======================================================================
# [FUBGUN 메타 베이스] 상단 수동 강조 (소리 없음 / 짙은 빨강 배경)
# ======================================================================
{boots_section}

Show
    SetBackgroundColor 60 0 0
    SetBorderColor 200 0 0
    SetFontSize 45
    MinimapIcon 0 Blue Circle
    Rarity Normal Unique
    ItemLevel >= 80
    BaseType == "Chiming Staff" "Reaping Staff" "Dueling Wand"

Show
    SetBackgroundColor 60 0 0
    SetBorderColor 200 0 0
    SetFontSize 45
    BaseType == "Slipstrike Vest" "Vile Robe" "Sirenscale Gloves" "Sleek Jacket" "Death Mail" "Warlord Cuirass" "Imperial Greathelm" "Falconer's Jacket"
    Rarity Normal Unique
    ItemLevel >= 75

Show
    SetBackgroundColor 60 0 0
    SetBorderColor 200 0 0
    SetFontSize 45
    BaseType == "Ancestral Tiara" "Omen Sceptre" "Shrine Sceptre" "Rattling Sceptre" "Gladiatorial Helm"
    Rarity Normal Unique
    ItemLevel >= 78'''


def build_low_ilvl_magic_rare_hide_block(eco_t1_bases: dict[int, set[str]]) -> str:
    """[[0600]] 구간에 일반 장비 ilvl 81 이하 / 반지·목걸이 ilvl 80 이하 마법·희귀 숨김 규칙 생성"""
    if not ENABLE_HIDE_LOW_ILVL_MAGIC_RARE:
        return ""

    parts = [
        "# ======================================================================",
        f"# [저레벨 마법·희귀 정리] 일반 장비 ilvl {HIDE_MAGIC_RARE_MAX_ILVL} 이하 / 반지·목걸이 ilvl {HIDE_RING_AMULET_MR_MAX_ILVL} 이하 숨김",
        "# 상단 [[0200]] 엑조틱, [[0300]] 초과소켓/초과퀄리티/2중타락, [[0400]] 감정 고티어는 이미 유지됨",
        "# ======================================================================",
    ]

    if KEEP_LOW_ILVL_UNID_T5:
        t5_keep_bases = set(KEEP_LOW_ILVL_MAGIC_RARE_BASES) | {
            "Amethyst Ring",
            "Breach Ring",
            "Gold Amulet",
            "Prismatic Ring",
            "Solar Amulet",
            "Stellar Amulet",
        }
        for names in eco_t1_bases.values():
            t5_keep_bases.update(names)

        if t5_keep_bases:
            t5_formatted = format_basetypes(t5_keep_bases)
            parts.append(
                "\n".join(
                    [
                        f"# [일반 장비 ilvl {HIDE_MAGIC_RARE_MAX_ILVL} 이하 예외] 최상위 베이스 미확인 5티어(T5) 마법·희귀 유지",
                        "Show",
                        f"    ItemLevel <= {HIDE_MAGIC_RARE_MAX_ILVL}",
                        "    AreaLevel >= 65",
                        "    UnidentifiedItemTier >= 5",
                        "    Rarity Magic Rare",
                        f"    {OTHER_EQUIPMENT_CLASS_LINE}",
                        f"    BaseType == {t5_formatted}",
                        "    SetFontSize 42",
                        "    SetTextColor 0 240 190 255",
                        "    SetBorderColor 0 240 190 255",
                        "    SetBackgroundColor 0 75 30 255",
                        "    PlayAlertSound 3 300",
                        "    PlayEffect Blue",
                        "    MinimapIcon 0 Blue Diamond",
                    ]
                )
            )
            parts.append(
                "\n".join(
                    [
                        f"# [반지·목걸이 ilvl {HIDE_RING_AMULET_MR_MAX_ILVL} 이하 예외] 최상위 베이스 미확인 5티어(T5) 마법·희귀 유지",
                        "Show",
                        f"    ItemLevel <= {HIDE_RING_AMULET_MR_MAX_ILVL}",
                        "    AreaLevel >= 65",
                        "    UnidentifiedItemTier >= 5",
                        "    Rarity Magic Rare",
                        f"    {RING_AMULET_CLASS_LINE}",
                        f"    BaseType == {t5_formatted}",
                        "    SetFontSize 42",
                        "    SetTextColor 0 240 190 255",
                        "    SetBorderColor 0 240 190 255",
                        "    SetBackgroundColor 0 75 30 255",
                        "    PlayAlertSound 3 300",
                        "    PlayEffect Blue",
                        "    MinimapIcon 0 Blue Diamond",
                    ]
                )
            )

    if KEEP_LOW_ILVL_MAGIC_RARE_BASES:
        keep_formatted = format_basetypes(KEEP_LOW_ILVL_MAGIC_RARE_BASES)
        parts.append(
            "\n".join(
                [
                    f"# [일반 장비 ilvl {HIDE_MAGIC_RARE_MAX_ILVL} 이하 예외] 특별히 비싼 베이스 마법·희귀 유지",
                    "Show",
                    f"    ItemLevel <= {HIDE_MAGIC_RARE_MAX_ILVL}",
                    "    AreaLevel >= 65",
                    "    Rarity Magic Rare",
                    f"    {OTHER_EQUIPMENT_CLASS_LINE}",
                    f"    BaseType == {keep_formatted}",
                    "    SetFontSize 40",
                    "    SetTextColor 0 240 190 255",
                    "    SetBorderColor 0 240 190 255",
                    "    SetBackgroundColor 0 75 30 255",
                    "    PlayEffect Blue",
                    "    MinimapIcon 1 Blue Diamond",
                ]
            )
        )
        parts.append(
            "\n".join(
                [
                    f"# [반지·목걸이 ilvl {HIDE_RING_AMULET_MR_MAX_ILVL} 이하 예외] 특별히 비싼 베이스 마법·희귀 유지",
                    "Show",
                    f"    ItemLevel <= {HIDE_RING_AMULET_MR_MAX_ILVL}",
                    "    AreaLevel >= 65",
                    "    Rarity Magic Rare",
                    f"    {RING_AMULET_CLASS_LINE}",
                    f"    BaseType == {keep_formatted}",
                    "    SetFontSize 40",
                    "    SetTextColor 0 240 190 255",
                    "    SetBorderColor 0 240 190 255",
                    "    SetBackgroundColor 0 75 30 255",
                    "    PlayEffect Blue",
                    "    MinimapIcon 1 Blue Diamond",
                ]
            )
        )

    parts.append(
        "\n".join(
            [
                f"# [일반 장비 ilvl {HIDE_MAGIC_RARE_MAX_ILVL} 이하 숨김] 82레벨부터 표시 (주얼·경로석·플라스크·호신부 제외)",
                "Hide",
                f"    ItemLevel <= {HIDE_MAGIC_RARE_MAX_ILVL}",
                "    AreaLevel >= 65",
                "    Rarity Magic Rare",
                f"    {OTHER_EQUIPMENT_CLASS_LINE}",
                "    SetFontSize 18",
                "    SetBorderColor 0 0 0 0",
                "    SetBackgroundColor 20 20 0 0",
                "    DisableDropSound True",
            ]
        )
    )
    parts.append(
        "\n".join(
            [
                f"# [반지·목걸이 ilvl {HIDE_RING_AMULET_MR_MAX_ILVL} 이하 숨김] 81레벨부터 표시",
                "Hide",
                f"    ItemLevel <= {HIDE_RING_AMULET_MR_MAX_ILVL}",
                "    AreaLevel >= 65",
                "    Rarity Magic Rare",
                f"    {RING_AMULET_CLASS_LINE}",
                "    SetFontSize 18",
                "    SetBorderColor 0 0 0 0",
                "    SetBackgroundColor 20 20 0 0",
                "    DisableDropSound True",
            ]
        )
    )

    return "\n\n".join(parts)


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


def extract_neversink_eco_bases(
    base_text: str,
) -> tuple[dict[int, set[str]], dict[int, set[str]]]:
    """네버싱크 [[0700]] Economy Crafting Bases에서 ilvl별 최상위(T1)와 일반 고가(T2) 베이스를 분리 추출"""
    t1_bases: dict[int, set[str]] = defaultdict(set)
    t2_bases: dict[int, set[str]] = defaultdict(set)

    match = re.search(
        r"#={10,}\n#\s*\[\[0700\]\][^\n]*\n#={10,}.*?(?=#={10,}\n#\s*\[\[0800\]\])",
        base_text,
        flags=re.DOTALL,
    )
    if not match:
        return t1_bases, t2_bases

    section = match.group(0)
    for block in re.split(r"\n\s*\n", section):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines or not lines[0].startswith("Show"):
            continue
        ilvl_m = re.search(r"ItemLevel\s*>=\s*(\d+)", block)
        bt_m = re.search(r"BaseType\s*==\s*(.+)", block)
        if not ilvl_m or not bt_m:
            continue
        ilvl = int(ilvl_m.group(1))
        names = re.findall(r'"([^"]+)"', bt_m.group(1))
        is_t1 = bool(re.search(r"\$tier->group\d+t1\b", lines[0])) or (
            "!itemproperty_aecocraft" in lines[0]
        )
        if is_t1:
            t1_bases[ilvl].update(names)
        else:
            t2_bases[ilvl].update(names)

    return t1_bases, t2_bases


def remove_deprecated_basetypes(text: str) -> str:
    """패치로 삭제·변경되어 오류를 유발하는 BaseType 문자열을 필터에서 자동 제거"""
    for item in DEPRECATED_BASETYPES:
        text = (
            text.replace(f' "{item}"', "")
            .replace(f'"{item}" ', "")
            .replace(f'"{item}"', "")
        )
    return text


def comment_out_block(block: str) -> str:
    return "\n".join(
        f"#{ln}" if ln.strip() and not ln.lstrip().startswith("#") else ln
        for ln in block.splitlines()
    )


def mute_block(block: str) -> str:
    return "\n".join(
        ln for ln in block.splitlines()
        if not re.match(r"^\s*(PlayAlertSound|CustomAlertSound|CustomAlertSoundOptional)\b", ln)
    )


def convert_block_to_hide(block: str) -> str:
    lines = block.splitlines()
    if lines and lines[0].startswith("Show"):
        lines[0] = "Hide" + lines[0][4:]
    cleaned = [
        ln for ln in lines
        if not re.match(
            r"^\s*(PlayAlertSound|CustomAlertSound|CustomAlertSoundOptional|PlayEffect|MinimapIcon)\b",
            ln,
        )
    ]
    if not any("DisableDropSound" in ln for ln in cleaned):
        cleaned.append("\tDisableDropSound True")
    return "\n".join(cleaned)


def apply_jackpot_style(block: str) -> str:
    kept = [
        ln for ln in block.splitlines()
        if not re.match(
            r"^\s*(SetFontSize|SetTextColor|SetBorderColor|SetBackgroundColor|"
            r"PlayAlertSound|CustomAlertSound|CustomAlertSoundOptional|PlayEffect|MinimapIcon)\b",
            ln,
        )
    ]
    kept.extend(
        [
            "\tSetFontSize 45",
            "\tSetTextColor 255 0 0 255",
            "\tSetBorderColor 255 0 0 255",
            "\tSetBackgroundColor 255 255 255 255",
            "\tPlayAlertSound 6 300",
            "\tPlayEffect Red",
            "\tMinimapIcon 0 Red Star",
        ]
    )
    return "\n".join(kept)


def edit_block_basetypes(
    block: str,
    add_items: set[str] | None = None,
    remove_items: set[str] | None = None,
) -> str:
    lines = block.splitlines()
    new_lines = []
    for ln in lines:
        m = re.match(r"^(\s*BaseType\s*==\s*)(.+)$", ln)
        if m:
            existing = set(re.findall(r'"([^"]+)"', m.group(2)))
            if add_items:
                existing.update(add_items)
            if remove_items:
                existing -= remove_items
            if not existing:
                return comment_out_block(block)
            formatted = " ".join(f'"{name}"' for name in sorted(existing))
            new_lines.append(m.group(1) + formatted)
        else:
            new_lines.append(ln)
    return "\n".join(new_lines)


def inject_before_section(base_text: str, section_code: str, snippet: str) -> str:
    """목차가 아닌 네버싱크 실제 본문 섹션([[xxxx]]) 바로 위에 커스텀 규칙 삽입"""
    if not snippet.strip():
        return base_text
    pattern = rf"(#={{10,}}\n#\s*\[\[{section_code}\]\][^\n]*\n#={{10,}})"
    new_text, count = re.subn(
        pattern,
        lambda m: snippet.rstrip() + "\n\n" + m.group(1),
        base_text,
        count=1,
    )
    if count == 0:
        print(f"[경고] 네버싱크 [[{section_code}]] 섹션을 찾지 못해 삽입을 건너뛰었습니다.")
    return new_text


def inject_before_subsection(base_text: str, subsection_code: str, snippet: str) -> str:
    """네버싱크 하위 섹션([xxxx]) 바로 위에 커스텀 규칙 삽입"""
    if not snippet.strip():
        return base_text
    pattern = rf"(#-{{10,}}\n#\s*\[{subsection_code}\])"
    new_text, count = re.subn(
        pattern,
        lambda m: snippet.rstrip() + "\n\n" + m.group(1),
        base_text,
        count=1,
    )
    if count == 0:
        print(f"[경고] 네버싱크 [{subsection_code}] 하위 섹션을 찾지 못해 삽입을 건너뛰었습니다.")
    return new_text


def apply_fubgun_tuning(base_text: str) -> str:
    """네버싱크 원본 본문에 펍건(Fubgun) 필터의 핵심 규칙들을 자동 패치"""
    if not ENABLE_FUBGUN_TUNING:
        return base_text

    hide_early_targets = FUBGUN_HIDE_EARLY_UNIQUES - IGNORED_UNIQUE_BASES

    essence_s_block = "\n".join(
        [
            "# [FUBGUN S티어 승격] Essence of Hysteria",
            "Show",
            '\tClass == "Stackable Currency"',
            '\tBaseType == "Essence of Hysteria"',
            "\tSetFontSize 45",
            "\tSetTextColor 255 0 0 255",
            "\tSetBorderColor 255 0 0 255",
            "\tSetBackgroundColor 255 255 255 255",
            "\tPlayAlertSound 6 300",
            "\tPlayEffect Red",
            "\tMinimapIcon 0 Red Star",
        ]
    )

    soft_unique_sound = (
        "\tDisableDropSound True"
        if MUTE_IGNORED_UNIQUE_BASES
        else "\tPlayAlertSound 3 300"
    )
    soft_unique_show_block = (
        "\n".join(
            [
                "# [고유템 S티어 소리 제외] 같은 베이스에 고가 고유템 존재 -> 표시 유지 / S티어 사운드 미사용",
                "Show",
                "\tRarity Unique",
                f"\tBaseType == {format_basetypes(IGNORED_UNIQUE_BASES)}",
                "\tSetFontSize 42",
                "\tSetTextColor 0 0 0 255",
                "\tSetBorderColor 0 0 0 255",
                "\tSetBackgroundColor 188 96 37 255",
                soft_unique_sound,
                "\tPlayEffect Blue",
                "\tMinimapIcon 1 Blue Star",
            ]
        )
        if IGNORED_UNIQUE_BASES
        else ""
    )

    early_unique_hide_block = (
        "\n".join(
            [
                "# [FUBGUN 저가 고유템 숨김] 초반 저가 반지 및 장비 (완전 무음)",
                "Hide",
                "\tRarity Unique",
                f"\tBaseType == {format_basetypes(hide_early_targets)}",
                "\tSetFontSize 40",
                "\tSetTextColor 188 96 37 255",
                "\tDisableDropSound True",
            ]
        )
        if hide_early_targets
        else ""
    )

    def patch_block(block: str) -> str:
        first_line = block.splitlines()[0].strip()
        if not first_line.startswith(("Show", "Hide")):
            return block

        t_m = re.search(r"\$type->([\w>-]+)", first_line)
        r_m = re.search(r"\$tier->([\w-]+)", first_line)
        if not t_m or not r_m:
            return block

        b_type, b_tier = t_m.group(1), r_m.group(1)

        # 1. [[0300]] 초과 소켓 잭팟화 (S티어 흰 배경·빨간 별·소리 6)
        if b_type == "exotic->exceptional" and b_tier in {
            "oversockt1s3", "oversockt1s2",
            "chancingoversocket3", "chancingoversocket2",
        }:
            return apply_jackpot_style(block)

        # 2. [[0800]] 미확인 고티어 장비 다수 숨김 및 중위 티어 무음화
        if b_type == "ut->rare":
            if b_tier in FUBGUN_UT_RARE_HIDE:
                return comment_out_block(block)
            if b_tier in FUBGUN_UT_RARE_MUTE:
                return mute_block(block)
        if b_type == "ut->magic":
            if b_tier in FUBGUN_UT_MAGIC_HIDE:
                return comment_out_block(block)
            if b_tier in FUBGUN_UT_MAGIC_MUTE:
                return mute_block(block)

        # 3. [[1103]] ilvl 82+ 일반·매직 제작 숨김
        if b_type == "endgame->normalcraft->any" and b_tier == "t1ideallevel":
            return comment_out_block(block)

        # 4. [[1108]] / [[1600]] 모든 분해템 숨김
        if b_type in {"endgame->salvagable", "rare->salvagable"}:
            return comment_out_block(block)

        # 5. [[1500]] T1~T5 일반 희귀 방어구/무기 숨김
        if b_type == "rr":
            return comment_out_block(block)

        # 6. [[1900]] 룬·영혼 핵·우상 S티어 승격
        if b_type == "sockets->general" and b_tier == "s":
            return edit_block_basetypes(block, add_items=FUBGUN_S_AUGMENTS)

        # 7. [[2000]] 일반·마법·희귀 기본 주얼 무음화
        if b_type == "jewels->generic" and b_tier in {"anyrare", "anymagic"}:
            return mute_block(block)

        # 8. [[2600]] 화폐 재편 (Fracturing Orb S승격 / 중위 무음 / Greater Jeweller·Vaal D티어 무음 / 숨김 화폐 E티어 이동)
        if b_type == "currency":
            if b_tier == "s":
                return edit_block_basetypes(block, add_items={"Fracturing Orb"})
            if b_tier == "b":
                return mute_block(
                    edit_block_basetypes(block, remove_items={"Greater Jeweller's Orb"} | HIDE_ENDGAME_CURRENCY)
                )
            if b_tier ==
