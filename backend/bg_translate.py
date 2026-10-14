"""Bulgarian → English preprocessing for ScriptForge and the Prompt Builder.

Design decision (2026-08-30): **Bulgarian goes in, English comes out.** Server
owners type in Bulgarian; everything downstream — the ScriptForge system prompt,
the Prompt Builder's expanded spec, and the generated Lua and its comments —
stays English. The models reason better about Lua in English, and server owners
share code with each other in English. Nothing here ever touches generated code.

Pure string analysis: no I/O, no model calls, no dependencies. Unit-tested in
`tests/test_bg_translate.py`.

The translation is a domain glossary, not a general MT engine, and that is
deliberate: the vocabulary of a FiveM script request is small and highly
repetitive ("искам магазин за оръжия с цена 5000"), while the parts that must
survive *exactly* — amounts, key names, item names, command names, cooldowns —
are the parts a statistical translator is most likely to paraphrase. So:

1. Everything that must survive verbatim is masked out first (numbers, quoted
   strings, Latin-script tokens like ``weed_baggy`` / ``/sellweed`` / ``F7``).
2. The remaining Cyrillic words are looked up in the glossary, after stripping
   Bulgarian definite articles and plural endings.
3. A word with no glossary entry is transliterated rather than dropped, so a
   server's own jargon still reaches the model in a readable form.
"""
import re
from typing import Optional

# ─── Detection ────────────────────────────────────────────────────────────────

_CYRILLIC_RE = re.compile(r"[Ѐ-ӿ]")


def contains_cyrillic(text: str) -> bool:
    """True when the text contains any Cyrillic letter."""
    return bool(_CYRILLIC_RE.search(text or ""))


def cyrillic_ratio(text: str) -> float:
    """Share of the text's letters that are Cyrillic (0.0–1.0).

    Used to tell "a Bulgarian request" from "an English request that happens to
    name a Cyrillic item label".
    """
    letters = [c for c in (text or "") if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if _CYRILLIC_RE.match(c)) / len(letters)


# ─── Glossary ─────────────────────────────────────────────────────────────────
# Multi-word phrases are matched first, longest first, so "мръсни пари" becomes
# "black money" rather than "dirty money" word by word.

_PHRASES: "dict[str, str]" = {
    "мръсни пари": "black money",
    "черни пари": "black money",
    "банкова сметка": "bank account",
    "в брой": "cash",
    "на ръка": "cash",
    "база данни": "database",
    "прогрес бар": "progress bar",
    "лента за прогрес": "progress bar",
    "сървърна страна": "server side",
    "от страна на сървъра": "server side",
    "клиентска страна": "client side",
    "полицейска работа": "police job",
    "полицейски участък": "police station",
    "превозно средство": "vehicle",
    "превозни средства": "vehicles",
    "минимален ранг": "minimum grade",
    "минимално ниво": "minimum grade",
    "на смяна": "on duty",
    "по дежурство": "on duty",
    "извън смяна": "off duty",
    "автоматично зареждане": "auto reload",
    "изскачащо съобщение": "notification",
    "текстово меню": "text menu",
    "падащо меню": "dropdown menu",
    "странично меню": "side menu",
    "интерфейс на потребителя": "UI",
    "потребителски интерфейс": "UI",
    "лента на живота": "health bar",
    "ниво на гориво": "fuel level",
    "полицейски сигнал": "police alert",
    "сигнал до полицията": "police alert",
    "обир на банка": "bank heist",
    "кражба на кола": "car theft",
    "черен пазар": "black market",
    "лов на глави": "bounty hunting",
    "спедиция товари": "trucking job",
    "работа с камион": "trucking job",
    "събиране на боклук": "garbage collection",
    "извозване на боклук": "garbage collection",
    "доставка на колети": "parcel delivery",
    "доставка на пратки": "parcel delivery",
    "шофьор на такси": "taxi driver",
    "таксиметров шофьор": "taxi driver",
    "шофьор на автобус": "bus driver",
    "автобусен шофьор": "bus driver",
    "шофьор на камион": "truck driver",
    "магазин за оръжия": "weapon shop",
    "магазин за дрехи": "clothing shop",
    "система за крафт": "crafting system",
    "система за нива": "level system",
    "за да": "to",
    "искам да": "I want to",
    "трябва да": "should",
    "може да": "can",
}

_WORDS: "dict[str, str]" = {
    # ── verbs / intent
    "искам": "I want", "иска": "wants", "искаме": "we want",
    "трябва": "should", "трябват": "should",
    "може": "can", "можеш": "can", "мога": "can",
    "направи": "make", "направете": "make", "направя": "make", "правя": "make",
    "създай": "create", "създаде": "create", "създавам": "create",
    "напиши": "write", "пиша": "write",
    "добави": "add", "добавя": "add", "добавяне": "adding",
    "премахни": "remove", "премахва": "removes", "махни": "remove",
    "покажи": "show", "показва": "shows", "показване": "display",
    "скрий": "hide", "скрива": "hides",
    "продава": "sells", "продавам": "sell", "продаване": "selling",
    "продажба": "sale", "продажби": "sales",
    "купува": "buys", "купувам": "buy", "купуване": "buying",
    "купи": "buy", "закупуване": "purchase",
    "плаща": "pays", "плащам": "pay", "плащане": "payment",
    "печели": "earns", "печеля": "earn", "печалба": "profit",
    "губи": "loses", "губя": "lose",
    "краде": "steals", "крада": "steal", "кражба": "theft",
    "обира": "robs", "обир": "robbery", "ограбва": "robs",
    "работи": "works", "работя": "work",
    "използва": "uses", "използвам": "use", "ползва": "uses",
    "натисне": "presses", "натисни": "press", "натискане": "pressing",
    "получава": "receives", "получи": "receive",
    "дава": "gives", "дай": "give",
    "взема": "takes", "вземе": "take",
    "проверява": "checks", "провери": "check", "проверка": "check",
    "отваря": "opens", "отвори": "open",
    "затваря": "closes", "затвори": "close",
    "започва": "starts", "започне": "start",
    "спира": "stops", "спре": "stop",
    "чака": "waits", "изчаква": "waits",
    "запазва": "saves", "запази": "save", "запазване": "saving",
    "зарежда": "loads", "зареди": "load",
    "обновява": "updates", "обнови": "update",
    "изтрива": "deletes", "изтрий": "delete",
    "избира": "selects", "избери": "select",
    "влиза": "enters", "влезе": "enter",
    "излиза": "leaves", "излезе": "leave",
    "умира": "dies", "умре": "die", "смърт": "death",
    "ражда": "spawns", "спавне": "spawn",
    "кара": "drives", "карам": "drive",
    "ремонтира": "repairs", "ремонт": "repair",
    "лекува": "heals", "лекуване": "healing",
    "арестува": "arrests", "арест": "arrest",
    "глобява": "fines", "глоба": "fine",
    "крафтва": "crafts", "крафт": "crafting",
    "сменя": "changes", "смени": "change",
    "ограничава": "limits", "ограничение": "limit",

    # ── nouns: core
    "скрипт": "script", "скриптове": "scripts",
    "ресурс": "resource", "ресурси": "resources",
    "сървър": "server", "сървъри": "servers",
    "играч": "player", "играчи": "players", "играчът": "the player",
    "потребител": "user", "потребители": "users",
    "админ": "admin", "админи": "admins", "администратор": "admin",
    "команда": "command", "команди": "commands",
    "чат": "chat", "съобщение": "message", "съобщения": "messages",
    "известие": "notification", "известия": "notifications",
    "нотификация": "notification",
    "меню": "menu", "менюта": "menus",
    "бутон": "button", "бутони": "buttons",
    "клавиш": "key", "клавиши": "keys",
    "хъд": "HUD", "худ": "HUD", "хът": "HUD",
    "интерфейс": "UI", "екран": "screen",
    "прозорец": "window", "панел": "panel",
    "икона": "icon", "иконка": "icon",
    "текст": "text", "надпис": "label",
    "цвят": "color", "цветове": "colors",
    "звук": "sound", "музика": "music",
    "анимация": "animation", "анимации": "animations",
    "маркер": "marker", "маркери": "markers",
    "зона": "zone", "зони": "zones",
    "точка": "point", "точки": "points",
    "координати": "coordinates", "координата": "coordinate",
    "карта": "map", "минимап": "minimap",
    "блип": "blip", "блипове": "blips",
    "таблица": "table", "таблици": "tables",
    "файл": "file", "файлове": "files",
    "настройка": "config option", "настройки": "config",
    "конфиг": "config", "конфигурация": "config",
    "версия": "version",
    "система": "system", "системи": "systems",
    "функция": "function", "функции": "functions",
    "събитие": "event", "събития": "events",
    "грешка": "error", "грешки": "errors",
    "бъг": "bug", "бъгове": "bugs",

    # ── nouns: RP domain
    "пари": "money", "паричка": "money",
    "лев": "lv", "лева": "lv", "долар": "dollar", "долара": "dollars",
    "банка": "bank", "банков": "bank",
    "сметка": "account", "сметки": "accounts",
    "кеш": "cash",
    "предмет": "item", "предмети": "items",
    "инвентар": "inventory",
    "оръжие": "weapon", "оръжия": "weapons",
    "патрон": "ammo", "патрони": "ammo",
    "кола": "car", "коли": "cars",
    "автомобил": "vehicle", "автомобили": "vehicles",
    "мотор": "motorcycle", "камион": "truck", "лодка": "boat",
    "хеликоптер": "helicopter", "самолет": "plane",
    "гараж": "garage", "гаражи": "garages",
    "къща": "house", "къщи": "houses", "апартамент": "apartment",
    "имот": "property", "имоти": "properties",
    "магазин": "shop", "магазини": "shops",
    "склад": "warehouse", "складове": "warehouses",
    "фирма": "business", "бизнес": "business",
    "работа": "job", "работи": "jobs",
    "куриер": "courier", "куриери": "couriers", "куриерска": "courier", "куриерски": "courier",
    "колет": "parcel", "колети": "parcels", "пратка": "package", "пратки": "packages",
    "доставка": "delivery", "доставки": "deliveries", "доставчик": "delivery driver",
    "доставчици": "delivery drivers", "доставя": "delivers", "доставям": "deliver", "доставяш": "deliver",
    "достави": "deliver", "доставяне": "delivering",
    "боклук": "garbage", "боклуци": "garbage", "боклукчия": "garbage collector", "боклукчии": "garbage collectors",
    "сметосъбирач": "garbage collector", "сметосъбирачи": "garbage collectors",
    # "такси" before "такса": the stem they share means taxi, and "такса" (a fee)
    # matches exactly. "такса за паркиране" reached the Prompt Builder as
    # "taxi for parkirane", a paid job.
    "такси": "taxi", "такса": "fee", "таксиметров": "taxi", "таксиметрова": "taxi", "таксиметрови": "taxi",
    "таксиджия": "taxi driver", "паркиране": "parking",
    "руда": "ore", "рудник": "mine", "миньор": "miner", "дървосекач": "lumberjack",
    "дървар": "lumberjack", "дървари": "lumberjacks", "дърводобив": "wood cutting",
    "маршрут": "route", "маршрути": "routes", "депо": "depot", "смяна": "shift",
    "спирка": "stop", "спирки": "stops", "тракер": "tracker",
    "таблет": "tablet", "таблети": "tablets", "таблетка": "pill", "бус": "van", "ван": "van",
    "шофьор": "driver", "шофьори": "drivers",
    "автобус": "bus", "автобуси": "buses", "автобусен": "bus", "автобусна": "bus",
    "пакет": "package", "пакети": "packages",
    "поща": "post office", "пощенски": "postal", "пощенска": "postal", "пощенско": "postal",
    "пощальон": "postman", "пощальони": "postmen", "гопостал": "GoPostal", "постоп": "PostOP",
    "рибар": "fisherman", "рибари": "fishermen", "ловец": "hunter", "ловци": "hunters",
    "фермер": "farmer", "фермери": "farmers", "електротехник": "electrician",
    "платен": "paid", "платена": "paid", "платено": "paid", "платени": "paid",
    "заплата": "salary", "заплати": "salaries",
    "ранг": "grade", "рангове": "grades", "грейд": "grade",
    "ниво": "level", "нива": "levels",
    "опит": "xp",
    "банда": "gang", "банди": "gangs",
    "организация": "organization",
    "полиция": "police", "полицай": "police officer", "полицаи": "police officers",
    "ченге": "cop", "ченгета": "cops",
    "линейка": "ambulance", "болница": "hospital",
    "лекар": "doctor", "медик": "EMS",
    "механик": "mechanic", "механици": "mechanics",
    "съдия": "judge", "адвокат": "lawyer",
    "затвор": "prison", "килия": "cell",
    "дрога": "drugs", "наркотик": "drug", "наркотици": "drugs",
    "трева": "weed", "марихуана": "weed",
    "кокаин": "cocaine", "метамфетамин": "meth", "мет": "meth",
    "хапче": "pill", "хапчета": "pills",
    "лаборатория": "lab", "лаборатории": "labs",
    "мисия": "mission", "мисии": "missions",
    "задача": "task", "задачи": "tasks",
    "награда": "reward", "награди": "rewards",
    "цена": "price", "цени": "prices",
    "стойност": "value", "количество": "quantity", "брой": "count",
    "шанс": "chance", "процент": "percent",
    "кулдаун": "cooldown", "изчакване": "cooldown",
    "таймер": "timer", "време": "time",
    "секунда": "second", "секунди": "seconds", "сек": "seconds",
    "минута": "minute", "минути": "minutes", "мин": "minutes",
    "час": "hour", "часа": "hours", "ден": "day", "дни": "days",
    "скорост": "speed", "километри": "kilometers",
    "гориво": "fuel", "бензин": "fuel",
    "здраве": "health", "живот": "health",
    "броня": "armor", "армор": "armor",
    "глад": "hunger", "жажда": "thirst", "стрес": "stress",
    "щета": "damage", "щети": "damage",
    "двигател": "engine", "гуми": "tires",
    "телефон": "phone", "радио": "radio",
    "документ": "document", "документи": "documents",
    "лиценз": "license", "книжка": "license",
    "значка": "badge", "униформа": "uniform",
    "статистика": "stats", "статистики": "stats",
    "класация": "leaderboard",
    "магазинер": "shopkeeper", "продавач": "vendor",
    "клиент": "customer", "клиенти": "customers",
    "нпс": "NPC", "енпис": "NPC",
    "бот": "bot", "ботове": "bots",

    # ── modifiers / glue
    "и": "and", "или": "or", "но": "but",
    "с": "with", "със": "with", "без": "without",
    "за": "for", "от": "from", "до": "to", "към": "to",
    "в": "in", "във": "in", "на": "on", "по": "by", "при": "at",
    "като": "as", "ако": "if", "когато": "when", "докато": "while",
    "защото": "because", "затова": "so",
    "не": "not", "нито": "nor",
    "също": "also", "още": "more", "пак": "again",
    "само": "only", "всеки": "every", "всички": "all", "всичко": "everything",
    "някой": "some", "някакъв": "some", "нещо": "something",
    "друг": "other", "други": "other", "различен": "different",
    "същия": "the same", "същото": "the same",
    "нов": "new", "нова": "new", "ново": "new", "нови": "new",
    "стар": "old", "стара": "old", "стари": "old",
    "голям": "large", "голяма": "large", "големи": "large",
    "малък": "small", "малка": "small", "малки": "small",
    "бърз": "fast", "бърза": "fast", "бързо": "quickly",
    "бавен": "slow", "бавно": "slowly",
    "прост": "simple", "проста": "simple", "просто": "simple",
    "сложен": "complex", "сложна": "complex",
    "хубав": "nice", "хубава": "nice", "хубаво": "nice",
    "готин": "cool", "готина": "cool",
    "максимум": "maximum", "максимален": "maximum",
    "минимум": "minimum", "минимален": "minimum",
    "около": "around", "между": "between",
    "преди": "before", "след": "after", "после": "then",
    "сега": "now", "винаги": "always", "никога": "never",
    "тук": "here", "там": "there", "където": "where",
    "как": "how", "какво": "what", "кой": "who", "кога": "when",
    "аз": "I", "ми": "me", "ме": "me", "мой": "my", "моя": "my", "моят": "my",
    "ти": "you", "твой": "your", "си": "your",
    "той": "he", "тя": "she", "то": "it", "те": "they",
    "се": "", "да": "to", "ще": "will", "е": "is", "са": "are",
    "има": "has", "имам": "have", "няма": "has no",
    "този": "this", "тази": "this", "това": "this", "тези": "these",
    "онзи": "that", "онова": "that",
    "един": "one", "една": "one", "едно": "one",
    "два": "two", "две": "two", "три": "three", "четири": "four", "пет": "five",
    "първи": "first", "втори": "second", "трети": "third", "последен": "last",
    "ляв": "left", "десен": "right", "горе": "top", "долу": "bottom",
    "среда": "center", "център": "center",
    "процента": "percent", "процентa": "percent",
}

# Bulgarian attaches its definite article as a suffix and pluralises by suffix
# too. Longest first: "ите" must be tried before "те" and "и".
_SUFFIXES = (
    "ите", "ята", "ове", "ева", "ият", "ъът",
    "ът", "ят", "та", "то", "те", "ия",
    "а", "я", "и", "ове", "е", "о", "ъ",
)


# Suffixes that mark a plural rather than a definite singular. When one of
# these is what got stripped, the English singular is pluralised back.
_PLURALISING = {"ите", "ове", "ята", "и"}

# Bulgarian verbs conjugate for person and number ("купува" → "купуват",
# "натисне" → "натисна"), far more than the noun suffix list can absorb. A stem
# index catches those: every glossary key contributes its stem, and a word that
# starts with a known stem inherits its translation.
_MIN_STEM = 4
_VERB_TAILS = ("увате", "уваме", "уват", "уваш", "увам",
               "ате", "ете", "аме", "еме", "яват", "ват",
               "ат", "ят", "ам", "аш", "ем", "еш", "им", "иш",
               "ва", "на", "ня", "не", "а", "я", "е", "и", "о", "ъ")


def _stem(word: str) -> str:
    for tail in _VERB_TAILS:
        if len(word) - len(tail) >= _MIN_STEM and word.endswith(tail):
            return word[: -len(tail)]
    return word


def _build_stem_index() -> "dict[str, str]":
    index: "dict[str, str]" = {}
    # Shorter keys first: "работа" should own the "работ" stem, not "работите".
    for key in sorted(_WORDS, key=len):
        stem = _stem(key)
        if len(stem) >= _MIN_STEM:
            index.setdefault(stem, _WORDS[key])
    return index


_STEM_INDEX = _build_stem_index()


def _pluralise(english: str) -> str:
    """Crude English pluralisation, only ever applied to a one-word noun."""
    if not english or " " in english or english.endswith("s"):
        return english
    if english.endswith(("sh", "ch", "x", "z")):
        return english + "es"
    if english.endswith("y") and english[-2:-1] not in "aeiou":
        return english[:-1] + "ies"
    return english + "s"


def _lookup(word: str) -> Optional[str]:
    """Glossary lookup for one Cyrillic word, trying progressively shorter stems
    as Bulgarian definite-article, plural and verb endings are stripped."""
    w = word.lower()
    if w in _WORDS:
        return _WORDS[w]
    for suf in _SUFFIXES:
        if len(w) > len(suf) + 1 and w.endswith(suf):
            stem = w[: -len(suf)]
            hit = _WORDS.get(stem) or _WORDS.get(stem + "а")
            if hit is not None:
                return _pluralise(hit) if suf in _PLURALISING else hit
    # Conjugated / declined form the suffix list didn't cover.
    stem = _stem(w)
    if len(stem) >= _MIN_STEM:
        hit = _STEM_INDEX.get(stem)
        if hit is not None:
            return hit
        # Fall back to the longest known stem this word starts with.
        best = ""
        for known in _STEM_INDEX:
            if len(known) > len(best) and w.startswith(known):
                best = known
        if best:
            return _STEM_INDEX[best]
    return None


# ─── Transliteration (fallback for words with no glossary entry) ──────────────

_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n",
    "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
    "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sht", "ъ": "a",
    "ь": "y", "ю": "yu", "я": "ya",
}


def transliterate(text: str) -> str:
    """Latinise Cyrillic characters (BGN/PCGN-ish). Used for words the glossary
    doesn't know, so a server's own jargon still reaches the model readably."""
    out = []
    for ch in text:
        low = ch.lower()
        rep = _TRANSLIT.get(low)
        if rep is None:
            out.append(ch)
        elif ch.isupper():
            out.append(rep.capitalize())
        else:
            out.append(rep)
    return "".join(out)


# ─── Verbatim-preserved spans ─────────────────────────────────────────────────
# Everything the user was specific about must survive the translation byte for
# byte: amounts, percentages, key names, command names, item names, and anything
# they quoted.

_PRESERVE_PATTERNS = [
    r"`[^`]+`",                        # backtick-quoted
    r"\"[^\"]+\"",                     # double-quoted
    r"'[^']+'",                        # single-quoted
    r"„[^“]+“",                        # Bulgarian quotation marks
    r"/[A-Za-z0-9_\-]+",               # /command names
    r"\$\s?\d[\d\s.,]*",               # $150, $ 1 500
    r"\d+(?:[.,]\d+)?\s*%",            # 25%
    r"\d+(?:[.,]\d+)?",                # bare numbers (amounts, cooldowns)
    r"[A-Za-z][A-Za-z0-9_\-]*(?:\.[A-Za-z0-9_]+)+",  # qualified.names, file.lua
    r"\b[A-Za-z][A-Za-z0-9_\-]*\b",    # any Latin token: F7, weed_baggy, ox_lib
]
_PRESERVE_RE = re.compile("|".join(_PRESERVE_PATTERNS))

_SENTINEL = "\x00{}\x00"
_SENTINEL_RE = re.compile(r"\x00(\d+)\x00")


def preserved_values(text: str) -> "list[str]":
    """The concrete values that must survive translation unchanged — amounts,
    percentages, key/command names, item names, quoted strings.

    Exposed so callers (and tests) can assert nothing was paraphrased away.
    """
    seen: "list[str]" = []
    for m in _PRESERVE_RE.finditer(text or ""):
        v = m.group(0).strip()
        if v and v not in seen:
            seen.append(v)
    return seen


_WORD_RE = re.compile(r"[Ѐ-ӿ]+")


def translate_bulgarian_to_english(text: str) -> str:
    """Translate Bulgarian request text to English, preserving every concrete
    value verbatim. English input is returned unchanged.

    Not a general-purpose translator — see the module docstring for why a
    glossary is the right tool for this particular input.
    """
    if not text or not contains_cyrillic(text):
        return text or ""

    # 1. Mask the spans that must survive untouched.
    masked: "list[str]" = []

    def _mask(m: "re.Match") -> str:
        masked.append(m.group(0))
        return _SENTINEL.format(len(masked) - 1)

    work = _PRESERVE_RE.sub(_mask, text)

    # 2. Multi-word phrases first (longest first so the longer phrase wins).
    for phrase in sorted(_PHRASES, key=len, reverse=True):
        work = re.sub(
            r"(?<![Ѐ-ӿ])" + re.escape(phrase) + r"(?![Ѐ-ӿ])",
            _PHRASES[phrase], work, flags=re.IGNORECASE,
        )

    # 3. Word-by-word glossary, transliterating what it doesn't know.
    def _word(m: "re.Match") -> str:
        raw = m.group(0)
        hit = _lookup(raw)
        if hit is None:
            return transliterate(raw)
        if hit and raw[:1].isupper() and not hit[:1].isupper():
            return hit[:1].upper() + hit[1:]
        return hit

    work = _WORD_RE.sub(_word, work)

    # 4. Restore the preserved spans and tidy the spacing the glossary leaves
    #    behind (dropped particles such as "се" leave double spaces).
    work = _SENTINEL_RE.sub(lambda m: masked[int(m.group(1))], work)
    work = re.sub(r"[ \t]{2,}", " ", work)
    work = re.sub(r"\s+([,.;:!?])", r"\1", work)
    return work.strip()


def to_english(text: str) -> dict:
    """Translate if the text is Bulgarian; report what happened.

    Returns ``{"text": English text, "translated": bool, "original": str,
    "preserved": [values that had to survive verbatim]}``. Callers put
    ``text`` in front of the model and keep ``original`` for the UI.
    """
    original = text or ""
    if not contains_cyrillic(original):
        return {"text": original, "translated": False,
                "original": original, "preserved": []}
    return {
        "text":       translate_bulgarian_to_english(original),
        "translated": True,
        "original":   original,
        "preserved":  preserved_values(original),
    }
