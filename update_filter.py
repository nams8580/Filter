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
            if b_tier == "c":
                return mute_block(
                    edit_block_basetypes(block, remove_items={"Greater Jeweller's Orb", "Vaal Orb"} | HIDE_ENDGAME_CURRENCY)
                )
            if b_tier == "d":
                return mute_block(
                    edit_block_basetypes(
                        block,
                        add_items={"Greater Jeweller's Orb", "Vaal Orb"} - HIDE_ENDGAME_CURRENCY,
                        remove_items=HIDE_ENDGAME_CURRENCY,
                    )
                )
            if b_tier == "e" and HIDE_ENDGAME_CURRENCY:
                return convert_block_to_hide(
                    edit_block_basetypes(block, add_items=HIDE_ENDGAME_CURRENCY)
                )

        # 9. [[2701]] / [[2703]] / [[2704]] 감정·에센스·징조 S티어 승격
        if b_type == "currency->emotions" and b_tier == "s":
            return edit_block_basetypes(
                block,
                add_items={
                    "Concentrated Liquid Fear",
                    "Concentrated Liquid Suffering",
                    "Potent Liquid Ferocity",
                },
            )
        if b_type == "currency->essence" and b_tier == "a":
            return essence_s_block + "\n\n" + edit_block_basetypes(
                block, remove_items={"Essence of Hysteria"}
            )
        if b_type == "currency->omen" and b_tier == "s":
            return edit_block_basetypes(block, add_items={"Omen of Abyssal Echoes"})

        # 10. [[2800]] / [[2900]] 고유템 T1 승격, S티어 소리 제외 베이스 표시 유지, 저가 earlyleague·T4 숨김
        if b_type == "uniques":
            exclude_from_top = hide_early_targets | IGNORED_UNIQUE_BASES
            if b_tier == "t1":
                return edit_block_basetypes(
                    block,
                    add_items=FUBGUN_T1_UNIQUE_BASES - exclude_from_top,
                    remove_items=exclude_from_top,
                )
            if b_tier in {"t2", "multispecialhigh"}:
                return edit_block_basetypes(block, remove_items=exclude_from_top)
            if b_tier == "multispecial":
                edited = edit_block_basetypes(block, remove_items=exclude_from_top)
                return f"{soft_unique_show_block}\n\n{edited}" if soft_unique_show_block else edited
            if b_tier == "earlyleague":
                return f"{early_unique_hide_block}\n\n{block}" if early_unique_hide_block else block
            if b_tier == "hideable":
                return convert_block_to_hide(block)

        # 11. [[3100]] Djinn Barya · Inscribed Ultimatum 전량 숨김 (Vault Keys 제외)
        if b_type == "miscmapitemsextra" and b_tier != "relickeyssafe":
            return convert_block_to_hide(block)

        return block

    parts = re.split(r"(\n\s*\n)", base_text)
    patched = "".join(patch_block(p) if p.strip() else p for p in parts)

    # 12. 펍건 최상단 메타 베이스 ([[0100]] 앞) + [[0300]] 예외 이후 메타 베이스 ([0301] 앞) 삽입
    patched = inject_before_section(patched, "0100", build_fubgun_top_meta_bases())
    patched = inject_before_subsection(patched, "0301", FUBGUN_MID_META_BASES)
    return patched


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

    pattern = r'(Hide\s*#[^\n]*\$type->gold[^\n]*\n\s*BaseType\s*==\s*"Gold")'
    new_text, count = re.subn(
        pattern,
        lambda m: gold_show_rule + "\n" + m.group(1),
        base_text,
        count=1,
    )
    if count == 0:
        print("[경고] [[0100]] Gold Hide 블록을 찾지 못해 바닥 골드 완화를 건너뛰었습니다.")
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


def make_socketed_base_blocks(
    tier_label: str, by_sockets: dict[int, set[str]], styles: list[str]
) -> list[str]:
    blocks = []
    for min_sockets in sorted(by_sockets.keys(), reverse=True):
        items = by_sockets[min_sockets]
        if not items:
            continue
        blocks.append(
            make_block(
                f"{tier_label} ({min_sockets}소켓 이상)",
                [f"Sockets >= {min_sockets}"],
                styles,
                items,
            )
        )
    return blocks


def main():
    league = get_current_league()
    encoded_league = urllib.parse.quote(league)
    cache = load_cache()
    base_text = load_latest_neversink_base().replace("\r\n", "\n")

    # 1. 화폐/거래소 품목 수집
    ex_s_plus = set(ALWAYS_TIER_S_PLUS) - DEFAULT_SOUND6_CURRENCY
    ex_s = set(ALWAYS_TIER_S) - ex_s_plus - DEFAULT_SOUND6_CURRENCY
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
            if (
                price is None
                or name in ex_s_plus
                or name in ex_s
                or name in DEFAULT_SOUND6_CURRENCY
            ):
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

    # 3. 네버싱크 [0700] 최상위(T1) / 일반 고가(T2) 크래프팅 베이스 분리 추출 + 수동 병합
    eco_t1_bases, eco_t2_bases = extract_neversink_eco_bases(base_text)
    for ilvl, names in MANUAL_TOP_CRAFT_BASES.items():
        eco_t1_bases[ilvl].update(names)
    for ilvl, names in MANUAL_CRAFT_BASES.items():
        eco_t2_bases[ilvl].update(names)
    for ilvl, names in eco_t1_bases.items():
        if ilvl in eco_t2_bases:
            eco_t2_bases[ilvl] -= names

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
    STYLE_SOUND6_CURRENCY = [
        "SetFontSize 45",
        "SetTextColor 255 0 0 255",
        "SetBorderColor 255 0 0 255",
        "SetBackgroundColor 255 255 255 255",
        "MinimapIcon 0 Red Star",
        "PlayEffect Red",
        "PlayAlertSound 6 300",
    ]
    STYLE_TOP_CRAFT_BASE = [
        "SetFontSize 43",
        "SetTextColor 255 245 160 255",
        "SetBorderColor 255 215 0 255",
        "SetBackgroundColor 0 105 115 255",
        "MinimapIcon 0 Cyan Diamond",
        "PlayEffect Cyan",
        "PlayAlertSound 6 300",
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
        f"# [DYNAMIC ECONOMY OVERLAY] NeverSink {NEVERSINK_STRICTNESS} + Live Economy + Fubgun Tuning",
        f"# Updated: {now_kst} | League: {league}",
        f"# Thresholds: S+ >= {TIER_S_PLUS_DIV}D | S >= {TIER_S_DIV}D | 30Ex ≈ {base_30ex_div:.3f}D | Gold >= {GOLD_MIN_STACK}",
        "# ======================================================================\n",
        *make_socketed_base_blocks("[S티어 고정] 특수 소켓 베이스", ALWAYS_S_SOCKETED_BASES, STYLE_S),
        make_block(
            "[S티어 고정] 일반(Normal) 고가 베이스",
            ["Mirrored False", "Corrupted False", "Rarity Normal"],
            STYLE_S,
            ALWAYS_S_NORMAL_BASES,
        ),
        make_block(
            "[기본 6번 사운드 고정] 화폐",
            [],
            STYLE_SOUND6_CURRENCY,
            DEFAULT_SOUND6_CURRENCY,
        ),
        make_block("[S+ 3D+] 화폐/거래소 품목", [], STYLE_S_PLUS, ex_s_plus),
        make_block("[S+ 3D+] 고유 아이템 (확정 고가)", ["Rarity Unique"], STYLE_S_PLUS, uq_s_plus_pure),
        make_block("[S+ 3D+] 고유 아이템 (멀티 베이스 - 고가 가능성)", ["Rarity Unique"], STYLE_S_PLUS_MULTI, uq_s_plus_multi),
        make_block("[S 1D+] 화폐/거래소 품목", [], STYLE_S, ex_s),
        make_block("[S 1D+] 고유 아이템 (확정 고가)", ["Rarity Unique"], STYLE_S, uq_s_pure),
        make_block("[S 1D+] 고유 아이템 (멀티 베이스 - 고가 가능성)", ["Rarity Unique"], STYLE_S_MULTI, uq_s_multi),
        *make_ilvl_base_blocks("[최상위 일반 크래프팅 베이스 T1] 시세 상위권", eco_t1_bases, STYLE_TOP_CRAFT_BASE),
        *make_ilvl_base_blocks("[고가 크래프팅 베이스 T2] 네버싱크 시세 + 수동 추가", eco_t2_bases, STYLE_BASE_30EX),
        make_block("[찬스 베이스] 3디바인+ 고유템 공유 일반(Normal) 베이스", ["Mirrored False", "Corrupted False", "Rarity Normal"], STYLE_CHANCE_BASE, auto_chance_bases),
        "# ======================================================================",
        "# [END OF DYNAMIC OVERLAY] 아래부터 NeverSink 원본 엔드게임 필터 시작",
        "# ======================================================================\n",
    ]

    # 5. 네버싱크 본문에 펍건 튜닝 + 바닥 골드 완화 + 저레벨 마법·희귀 숨김 + 골드 수급용 희귀템 규칙 삽입
    patched_base = apply_fubgun_tuning(base_text)
    patched_base = patch_gold_stack_threshold(patched_base)
    low_ilvl_hide_block = build_low_ilvl_magic_rare_hide_block(eco_t1_bases)
    patched_base = inject_before_section(patched_base, "0700", low_ilvl_hide_block)
    gold_jewellery_block, gold_extra_block = build_gold_vendor_blocks()
    patched_base = inject_before_section(patched_base, "1400", gold_jewellery_block)
    patched_base = inject_before_section(patched_base, "1700", gold_extra_block)

    overlay_text = "\n".join(part for part in overlay_parts if part)
    final_filter = remove_deprecated_basetypes(overlay_text + "\n" + patched_base)
    OUTPUT_FILTER_FILE.write_text(final_filter, encoding="utf-8")

    total_top_craft = sum(len(v) for v in eco_t1_bases.values())
    total_craft = sum(len(v) for v in eco_t2_bases.values())
    hide_status = (
        f"Equip<={HIDE_MAGIC_RARE_MAX_ILVL},RingAmu<={HIDE_RING_AMULET_MR_MAX_ILVL}"
        if ENABLE_HIDE_LOW_ILVL_MAGIC_RARE
        else "OFF"
    )
    print(
        f"[{league}] 병합 완료 | Base={NEVERSINK_STRICTNESS} | Fubgun={ENABLE_FUBGUN_TUNING} | "
        f"HideMR({hide_status}) | "
        f"S+(3D+): 화폐 {len(ex_s_plus)}, 고유 {len(uq_s_plus_pure)}+{len(uq_s_plus_multi)}(멀티) | "
        f"S(1D+): 화폐 {len(ex_s)}, 고유 {len(uq_s_pure)}+{len(uq_s_multi)}(멀티) | "
        f"최상위 크래프팅(T1): {total_top_craft} / 일반 크래프팅(T2): {total_craft} / 찬스 베이스: {len(auto_chance_bases)} | "
        f"골드({GOLD_MIN_STACK}+), 소형소켓={INCLUDE_GOLD_SOCKETED_SMALL}, 마법봉={INCLUDE_GOLD_WANDS}"
    )


if __name__ == "__main__":
    main()
