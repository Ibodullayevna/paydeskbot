"""Reads a wedding calculation written in free form in a Telegram group.

Pure text processing: no database and no guessing. A message is CLEAR only when every amount in it is
understood; CONFIRM means there is one reading that a person must approve; UNCLEAR means it has to be
written differently. The arithmetic itself is done by books.calc.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from books.calc import Currency, Line, LineKind, order_totals
from common.money import MAX_AMOUNT, format_money

SMALLEST_UZS = Decimal(10_000)  # "300" or "5.000" without a unit is more likely thousands than so'm.
MAX_ORDERS = 20


class Reading(StrEnum):
    IGNORED = "IGNORED"
    CLEAR = "CLEAR"
    CONFIRM = "CONFIRM"
    UNCLEAR = "UNCLEAR"


@dataclass(slots=True)
class Claim:
    """A total written by the admin, next to the one that follows from the amounts."""

    kind: str  # "net" or "expenses"
    claimed: Decimal
    actual: Decimal
    currency: str
    order: int | None  # index of the order, or None for the total of the whole message

    @property
    def correct(self) -> bool:
        return self.claimed == self.actual


@dataclass(slots=True)
class ParsedOrder:
    title: str = ""
    lines: list[Line] = field(default_factory=list)


@dataclass(slots=True)
class Parsed:
    reading: Reading
    orders: list[ParsedOrder] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    doubts: list[str] = field(default_factory=list)
    day: date | None = None

    @property
    def errors(self) -> list[Claim]:
        return [claim for claim in self.claims if not claim.correct]


# --- Normalisation --------------------------------------------------------------------------------

_CYRILLIC = dict(
    zip(
        "абвгдезийклмнопрстуфхцчшщъыьэқғҳўёюяж",
        [
            "a",
            "b",
            "v",
            "g",
            "d",
            "e",
            "z",
            "i",
            "y",
            "k",
            "l",
            "m",
            "n",
            "o",
            "p",
            "r",
            "s",
            "t",
            "u",
            "f",
            "x",
            "ts",
            "ch",
            "sh",
            "sh",
            "'",
            "i",
            "",
            "e",
            "q",
            "g'",
            "h",
            "o'",
            "yo",
            "yu",
            "ya",
            "j",
        ],
        strict=True,
    )
)
_CHARACTERS = str.maketrans(
    {
        **_CYRILLIC,
        **dict.fromkeys("‘’ʻʼ`´′", "'"),
        **dict.fromkeys("–—−‒", "-"),
        **dict.fromkeys("\u00a0\u2009\u202f\t", " "),
        "✕": "×",
        "*": "×",
    }
)


def normalise(text: str) -> str:
    return text.lower().translate(_CHARACTERS)


# --- Amounts --------------------------------------------------------------------------------------

_CURRENCY = r"so'?m\w*|sum\w*|uzs|\$|usd|dol+ar\w*|dol\b|y\.?e\b\.?"
_UNIT = r"mlrd|mil+i?ard|mln|mil+i?on|mil|m|ming|tis\w*|k"
_NUMBER = r"\d{1,3}(?:[ .,']\d{3})+(?!\d)|\d+(?:[.,]\d{1,2})?(?!\d)"
AMOUNT = re.compile(
    rf"(?P<sign>\$)?\s*(?P<number>{_NUMBER})\s*(?:(?P<unit>{_UNIT})\b\.?)?"
    rf"(?:\s*(?P<more>\d{{1,3}})\s*(?:ming|tis\w*|k)\b\.?)?\s*(?P<currency>{_CURRENCY})?"
)
_SCALE = {"mlrd": 10**9, "mil": 10**6, "mln": 10**6, "m": 10**6, "ming": 1000, "tis": 1000, "k": 1000}


@dataclass(slots=True)
class _Amount:
    value: Decimal
    currency: str | None
    problem: str = ""


def _scale(unit: str | None) -> int:
    if not unit:
        return 1
    if re.match(r"mil+i?ard", unit):
        return 10**9
    return next(
        (size for name, size in _SCALE.items() if unit.startswith(name) and (name != "m" or unit == "m")), 1
    )


def _amount(match: re.Match, tail: str) -> _Amount:
    raw, unit = match["number"], match["unit"]
    grouped = re.fullmatch(r"\d{1,3}(?:[ .,']\d{3})+", raw)
    scale = _scale(unit)
    shown = match[0].strip()
    currency = None
    if mark := match["sign"] or match["currency"]:
        currency = Currency.UZS if re.match(r"so|sum|uzs", mark) else Currency.USD
    try:
        value = Decimal(re.sub(r"\D", "", raw) if grouped else raw.replace(",", ".")) * scale
    except InvalidOperation:  # pragma: no cover - the pattern admits only digits
        return _Amount(Decimal(0), currency, f"“{shown}” summasini o'qib bo'lmadi.")
    if match["more"]:
        if scale < 10**6 or grouped:
            return _Amount(value, currency, f"“{shown}” summasi aniq emas.")
        value += Decimal(match["more"]) * 1000
    # "3.700 mln", "5 mln 500" and "5 000 000 000 000 000" can each be read in more than one way.
    if (grouped and scale > 1000) or (scale > 1 and re.match(r"\s*\d", tail)) or not 0 < value <= MAX_AMOUNT:
        return _Amount(value, currency, f"“{shown}” summasi aniq emas. Uni to'liq yozing, masalan 5 500 000.")
    return _Amount(value, currency)


_NO_AMOUNT = _Amount(Decimal(1), None)


# --- Labels ---------------------------------------------------------------------------------------

_RESULT = re.compile(r"qold|qolgan|qolad|kold|ostal|ostat|natija|\bsof\b|\btoza\b|\bitog")
_SPENT = r"xarajat|harajat|rasxod|chiqim|sarf"
_ALL = re.compile(r"\bjami|umumiy|hamma|\bitog|vsego")
_MUSICIANS = re.compile(r"m[uo][zs]i[kq]|sozanda|cholg'?u|ansambl|orkestr|\bmuz\b")
_CAR = re.compile(r"m[ao]shin|\bavto|taksi|benzin|transport|haydovchi|shofy?[oe]r|yo'?l ?kira")
_OTHER = re.compile(rf"{_SPENT}|ovqat|ap+arat|zvuk|\bovoz|operator|sahna|chiroq|kiyim|\bchoy|raqqos|kargo")
_INCOME = re.compile(
    r"\bto'?y(?!ot)|\btuy|kirim|tushum|tushdi|tushgan|birrov|kons?ert|nikoh|tadbir|\bbazm|xizmat haqi|yubiley"
    r"|tug'?ilgan kun|fotiha|buyurtma|zakaz|svadba|kelin salom"
)
_ADVANCE = re.compile(r"avans|zakla[dt]|oldindan")
_SHARE = re.compile(r"\badmin|xonanda|san'?atkor|produser|prod[yu]us")

_EVENT = r"to'?y|tuy|buyurtma|zakaz|tadbir|birrov|kons?ert|nikoh"
_HEADER = re.compile(rf"^\W*(?P<n>\d{{1,2}})\s*[-.)]?\s*(?:inchi|nchi|chi)?\s*(?P<event>{_EVENT})\w*")
_HEADER_AFTER = re.compile(rf"^\W*(?P<event>{_EVENT})\w*\s*(?:№|#)?\s*(?P<n>\d{{1,2}})(?=\s*(?:$|[:)-]))")
_BULLET = re.compile(r"^\s*\d{1,2}\s*[).]\s+(?=[^\d\s])")
_MONTHS = [
    "yanvar",
    "fevral",
    "mart",
    "aprel",
    "may",
    "iyun",
    "iyul",
    "avgust",
    "sentabr",
    "oktabr",
    "noyabr",
    "dekabr",
]
_MONEY_NEXT = rf"(?!\s*(?:{_UNIT}|{_CURRENCY})(?:\b|$|\s))"
_DATE = re.compile(
    rf"(?<![\d.,])(\d{{1,2}})[./](\d{{2}})(?:[./](\d{{4}}|\d{{2}}))?(?![\d.,]*\d){_MONEY_NEXT}"
)
_DATE_WORD = re.compile(rf"\b(\d{{1,2}})\s*-?\s*({'|'.join(_MONTHS)})\w*(?:\s+(\d{{4}})\b)?")
_NOISE = [
    re.compile(r"(?:\+?998[\s-]?)?\(?\b\d{2}\)?[\s-]\d{3}[\s-]\d{2}[\s-]\d{2}\b"),  # telephone
    re.compile(r"\+?998\d{9}\b"),
    re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b"),  # time of day
]
_COUNT = re.compile(r"\b\d{1,3}\s*(?:ta|kishi|nafar|soat)\b")
_TIMES = re.compile(r"\d\s*(?:ta\s*)?[x×]\s*\d")

_NET, _EXPENSES = "net", "expenses"


@dataclass(slots=True)
class _Item:
    kind: str | None  # a LineKind, "net", "expenses" or None when the label says nothing
    label: str
    amount: _Amount
    total: bool = False  # the label speaks of everything: "jami", "umumiy"
    problem: str = ""
    known: bool = True


def _classify(label: str, amount: _Amount) -> _Item:
    everything = bool(_ALL.search(label))
    spent = bool(re.search(_SPENT, label))
    if _SHARE.search(label):
        return _Item(
            None,
            label,
            amount,
            problem=(
                f"“{label}”: admin haqi va ulushlarni tizim o'zi hisoblaydi, pul olish esa platformada kiritiladi. "
                "Bu qatorni olib tashlab, qayta yozing."
            ),
        )
    if _ADVANCE.search(label):
        return _Item(None, label, amount, problem=f"“{label}”: avans yozilgan. To'yning jami pulini yozing.")
    if _RESULT.search(label):
        return _Item(_NET, label, amount, total=everything)
    if everything and spent:
        return _Item(_EXPENSES, label, amount, total=True)
    musicians, car = bool(_MUSICIANS.search(label)), bool(_CAR.search(label))
    if musicians and car:
        return _Item(
            None, label, amount, problem=f"“{label}”: muzikantlar va mashina summasini alohida yozing."
        )
    if musicians or car:
        return _Item(LineKind.MUSICIANS if musicians else LineKind.CAR, label, amount)
    if _OTHER.search(label):
        return _Item(LineKind.OTHER, label, amount)
    if _INCOME.search(label):
        return _Item(LineKind.INCOME, label, amount, total=everything)
    if everything:
        return _Item(
            None, label, amount, problem=f"“{label}”: jami kirimmi yoki qolgan summami? Aniq yozing."
        )
    return _Item(LineKind.OTHER, label, amount, known=False)


def _clean(label: str) -> str:
    return re.sub(r"\s+", " ", label).strip(' \t:;,.=-+()/|•·>"')


def _items(line: str, pending: str) -> list[_Item]:
    """Amounts of one line with their labels, written either before or after the number."""
    matches = [m for m in AMOUNT.finditer(line)]
    if not matches:
        return []
    amounts = [_amount(m, line[m.end() :]) for m in matches]
    gaps = [line[(matches[i - 1].end() if i else 0) : m.start()] for i, m in enumerate(matches)]
    tail = line[matches[-1].end() :]
    if _clean(gaps[0]) or pending:
        labels = [_clean(gap) or ("=" if "=" in gap else "") for gap in gaps]
        labels[0] = labels[0] or pending
        after = _clean(tail)
        if after and labels[-1] and _classify(labels[-1], amounts[-1]).known is False:
            labels[-1] = f"{labels[-1]} {after}"
    else:
        labels = [_clean(gap) for gap in [*gaps[1:], tail]]
        if not any(labels) or "=" in line:
            labels = ["=" if "=" in gap else "" for gap in gaps]
    items = []
    for label, amount in zip(labels, amounts, strict=True):
        if label == "=":
            items.append(_Item(_NET, "=", amount))
        elif label in ("va", "hamda", "yana") and items and items[-1].kind in LineKind.values:
            items.append(_Item(items[-1].kind, items[-1].label, amount))  # "1000$ va 2 000 000 so'm"
        elif label:
            items.append(_classify(label[:80], amount))
        else:
            items.append(_Item(None, "", amount, problem="Har bir summaning yonida nima ekanini yozing."))
    return items


def _find_day(line: str, today: date) -> tuple[str, date | None, str]:
    """Take a date out of the line. Without a year it is the nearest one that is not in the future."""
    for pattern in (_DATE, _DATE_WORD):
        if match := pattern.search(line):
            month = int(match[2]) if match[2].isdigit() else _MONTHS.index(match[2]) + 1
            year = int(match[3]) if match[3] else None
            if year is not None and year < 100:
                year += 2000
            try:
                day = date(year or today.year, month, int(match[1]))
                if year is None and (day - today).days > 180:
                    day = day.replace(year=today.year - 1)
            except ValueError:
                return line, None, f"“{match[0].strip()}” sanasi noto'g'ri."
            return line[: match.start()] + " " + line[match.end() :], day, ""
    return line, None, ""


# --- Message --------------------------------------------------------------------------------------


@dataclass(slots=True)
class _Draft:
    title: str = ""
    headed: bool = False
    items: list[_Item] = field(default_factory=list)

    def has(self, *kinds: str) -> bool:
        return any(item.kind in kinds for item in self.items)


_SPENDING = (LineKind.MUSICIANS, LineKind.CAR, LineKind.OTHER)


def parse(text: str, today: date) -> Parsed:
    original = [line for line in text.splitlines() if line.strip()]
    drafts = [_Draft()]
    problems: list[str] = []
    doubts: list[str] = []
    day: date | None = None
    pending = ""
    marked = False  # some amount is tied to its label with ":", "-" or "="

    for source in original[:200]:
        line = normalise(source)
        line, found, problem = _find_day(line, today)
        if problem:
            problems.append(problem)
        if found and day and found != day:
            problems.append("Xabarda ikki xil sana bor. Har bir kunni alohida xabar qilib yozing.")
        day = day or found
        for noise in _NOISE:
            line = noise.sub(" ", line)
        if header := _HEADER.match(line) or _HEADER_AFTER.match(line):
            line = f"{header['event']} {line[header.end() :]}"
            if drafts[-1].items:
                drafts.append(_Draft())
            drafts[-1].headed = True
            drafts[-1].title = (
                f"{header['n']}-to'y"
                if header["event"].startswith("t")
                else (f"{header['n']}-{header['event']}")
            )
        line = _BULLET.sub("", line)
        if _TIMES.search(line):
            problems.append(f"“{source.strip()[:60]}”: ko'paytmani emas, tayyor summani yozing.")
            continue
        line = _COUNT.sub(" ", line)
        if "%" in line:
            problems.append("Foizlarni yozish shart emas, admin haqi va ulushlarni tizim o'zi hisoblaydi.")
            continue
        items = _items(line, pending)
        if not items:
            label = _clean(line)
            if found and "20" not in source and _classify(label, _NO_AMOUNT).kind in (*_SPENDING, _NET):
                if (
                    label and _classify(label, _NO_AMOUNT).known
                ):  # "Mashina: 3.10" is not the third of October
                    problems.append(f"“{source.strip()[:60]}” summasi aniq emas. Uni to'liq yozing.")
            pending = label if 0 < len(label) <= 40 and _classify(label, _NO_AMOUNT).known else ""
            continue
        pending = ""
        marked = marked or bool(re.search(r"[:=]|\s-\s|\w-\s", line))
        for item in items:
            current = drafts[-1]
            if item.kind == LineKind.INCOME and current.has(LineKind.INCOME):
                if current.has(*_SPENDING, _NET, _EXPENSES):
                    drafts.append(_Draft())
                elif not any(i.amount.currency != item.amount.currency for i in current.items):
                    problems.append(
                        "Bir nechta kirim yozilgan. To'ylarni “1-to'y”, “2-to'y” deb ajratib yozing."
                    )
            drafts[-1].items.append(item)

    drafts = [draft for draft in drafts if draft.items]
    everything = [item for draft in drafts for item in draft.items]
    if not _relevant(everything, text, marked):
        return Parsed(Reading.IGNORED)

    problems += [
        item.problem or item.amount.problem for item in everything if item.problem or item.amount.problem
    ]
    if day and day > today:
        problems.append(f"Sana ({day:%d.%m.%Y}) hali kelmagan. Hisob-kitobni to'y kunidan boshlab yozing.")
    if len(drafts) > MAX_ORDERS:
        problems.append("Bitta xabarda juda ko'p to'y bor. Bo'lib yozing.")
    if len(everything) == 1 and not marked:
        doubts.append("Faqat to'y puli yozilgan, xarajat yo'q.")
    for item in everything:
        if item.kind == LineKind.OTHER:
            doubts.append(f"“{item.label}” boshqa xarajat deb olindi.")
    result = Parsed(
        Reading.CLEAR, problems=list(dict.fromkeys(problems)), doubts=list(dict.fromkeys(doubts)), day=day
    )
    if not result.problems:
        _build(result, drafts)
    if result.problems:
        result.reading, result.orders, result.claims = Reading.UNCLEAR, [], []
    elif result.doubts:
        result.reading = Reading.CONFIRM
    return result


def _relevant(items: list[_Item], text: str, marked: bool) -> bool:
    """Ordinary conversation in the group gets no answer."""
    known = [item for item in items if item.known and item.kind is not None]
    if any(item.kind == LineKind.INCOME for item in known):
        if len(items) > 1 or marked:
            return True
        return len(known[0].label.split()) <= 3 and "?" not in text
    if len(known) >= 2:
        return True
    return len(items) >= 3 and "=" in text


def _build(result: Parsed, drafts: list[_Draft]) -> None:
    """Turn drafts into orders and compare every written total with the computed one."""
    claims: list[tuple[int | None, _Item]] = []
    for index, draft in enumerate(drafts):
        order = ParsedOrder(title=draft.title)
        for item in draft.items:
            if item.kind in (_NET, _EXPENSES):
                claims.append((index, item))
                continue
            currency = item.amount.currency or Currency.UZS
            value = item.amount.value
            if currency == Currency.UZS and (value < SMALLEST_UZS or value != value.to_integral_value()):
                result.problems.append(
                    f"“{item.label}” summasi aniq emas: ming so'mmi, dollarmi? Masalan: 300 000 yoki 300 $."
                )
                continue
            order.lines.append(Line(LineKind(item.kind), value, currency, item.label))
        if not any(line.kind == LineKind.INCOME for line in order.lines):
            result.problems.append("To'y puli (kirim) yozilmagan.")
        result.orders.append(order)
    if result.problems:
        return

    totals = [order_totals(order.lines) for order in result.orders]
    for index, by_currency in enumerate(totals):
        for currency, money in by_currency.items():
            name = result.orders[index].title or "To'y"
            if money.income == 0:
                result.problems.append(
                    f"{name}: xarajat {Currency(currency).label}da, lekin {Currency(currency).label}da kirim yo'q. "
                    "Xarajatni to'y puli valyutasida yozing."
                )
            elif money.net < 0:
                result.problems.append(
                    f"{name}: xarajat ({format_money(money.deductions, currency)}) kirimdan "
                    f"({format_money(money.income, currency)}) katta. Summalarni tekshiring."
                )
    if result.problems:
        return

    many = len(result.orders) > 1
    last = len(result.orders) - 1
    earlier = any(index != last for index, _ in claims)
    for index, item in claims:
        # "Jami qoldi" after several weddings, or one closing total for all of them, covers the message.
        whole = many and index == last and (item.total or not earlier)
        scope = totals if whole else [totals[index]]
        currencies = {currency for part in scope for currency in part}
        currency = item.amount.currency or (next(iter(currencies)) if len(currencies) == 1 else None)
        if currency is None or currency not in currencies:
            result.problems.append(f"“{item.label}” qaysi valyutada ekanini yozing.")
            continue
        attribute = "net" if item.kind == _NET else "deductions"
        actual = sum((getattr(part[currency], attribute) for part in scope if currency in part), Decimal(0))
        if whole and not item.total and item.kind == _NET and item.amount.value != actual:
            own = totals[index].get(currency)
            if own is not None and own.net == item.amount.value:
                whole, actual = False, own.net
        result.claims.append(
            Claim(item.kind, item.amount.value, actual, currency, None if whole or not many else index)
        )
