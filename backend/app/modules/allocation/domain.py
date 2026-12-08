"""Pure domain rules. This module does not persist, post, or grant permissions."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, localcontext
from enum import Enum
from typing import Mapping, Sequence


class DomainError(ValueError):
    pass


class BusinessLine(str, Enum):
    COFFEE = "COFFEE"
    BICYCLE = "BICYCLE"
    EXHIBITION = "EXHIBITION"
    COMMON = "COMMON"


class AllocationStatus(str, Enum):
    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"


def decimal_string(value: str) -> Decimal:
    if not isinstance(value, str) or not value.strip():
        raise DomainError("数值必须以十进制字符串提供")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise DomainError("无效的十进制数值") from exc
    if not result.is_finite() or result.adjusted() > 19 or result.as_tuple().exponent < -8:
        raise DomainError("数值超出支持范围")
    return result


@dataclass(frozen=True)
class Currency:
    code: str
    minor_unit: int

    def __post_init__(self):
        if len(self.code) != 3 or not self.code.isascii() or not self.code.isalpha() or self.code != self.code.upper():
            raise DomainError("币种代码必须是三位大写字母")
        if not 0 <= self.minor_unit <= 4:
            raise DomainError("币种精度不受支持")

    @property
    def quantum(self):
        return Decimal(1).scaleb(-self.minor_unit)

    def money(self, value: str) -> Decimal:
        amount = decimal_string(value)
        with localcontext() as context:
            context.prec = 60
            if amount != amount.quantize(self.quantum):
                raise DomainError("金额超出币种精度")
        return amount


@dataclass(frozen=True)
class Project:
    id: str
    code: str
    entity_id: str
    business_line: BusinessLine

    def __post_init__(self):
        if not all(isinstance(x, str) and x.strip() for x in (self.id, self.code, self.entity_id)):
            raise DomainError("项目须有标识、编号和经营主体")
        if not isinstance(self.business_line, BusinessLine):
            raise DomainError("业务线无效")


@dataclass(frozen=True)
class Document:
    id: str
    entity_id: str


@dataclass(frozen=True)
class InvoiceLine:
    id: str
    net: str
    tax: str
    gross: str
    tax_rate: str


@dataclass(frozen=True)
class Invoice:
    id: str
    entity_id: str
    currency: Currency
    lines: tuple[InvoiceLine, ...]


@dataclass(frozen=True)
class Allocation:
    invoice_line_id: str
    business_line: BusinessLine
    project_id: str
    net: str
    tax: str
    gross: str
    ratio: str | None = None


def validate_allocations(invoice: Invoice, allocations: Sequence[Allocation], projects: Mapping[str, Project]) -> None:
    """Check a complete proposed allocation per invoice line; does not confirm it."""
    if not invoice.id or not invoice.entity_id or not invoice.lines or not allocations:
        raise DomainError("发票明细或分配记录缺失")
    lines = {line.id: line for line in invoice.lines}
    if len(lines) != len(invoice.lines) or any(not item for item in lines):
        raise DomainError("发票明细标识重复或为空")
    totals = {key: [Decimal(0), Decimal(0), Decimal(0)] for key in lines}
    ratios: dict[str, list[Decimal | None]] = {key: [] for key in lines}
    currency = invoice.currency
    for line in invoice.lines:
        net, tax, gross = (currency.money(x) for x in (line.net, line.tax, line.gross))
        rate = decimal_string(line.tax_rate)
        if not Decimal(0) <= rate <= Decimal(1) or net + tax != gross:
            raise DomainError("发票明细税率或价税关系无效")
    for item in allocations:
        if item.invoice_line_id not in lines:
            raise DomainError("分配关联了不存在的发票明细")
        project = projects.get(item.project_id)
        if project is None or project.id != item.project_id:
            raise DomainError("项目不存在")
        if project.entity_id != invoice.entity_id or project.business_line != item.business_line:
            raise DomainError("项目与发票的经营主体或业务线不一致")
        amounts = [currency.money(x) for x in (item.net, item.tax, item.gross)]
        original = lines[item.invoice_line_id]
        source = [currency.money(x) for x in (original.net, original.tax, original.gross)]
        if amounts[0] + amounts[1] != amounts[2]:
            raise DomainError("分配金额与税额之和必须等于价税合计")
        for allocated, total in zip(amounts, source):
            if (total > 0 and allocated < 0) or (total < 0 and allocated > 0) or (total == 0 and allocated != 0):
                raise DomainError("分配金额方向与原明细不一致")
        totals[item.invoice_line_id] = [a + b for a, b in zip(totals[item.invoice_line_id], amounts)]
        ratio = decimal_string(item.ratio) if item.ratio is not None else None
        if ratio is not None and (ratio <= 0 or ratio > 1 or ratio.as_tuple().exponent < -6):
            raise DomainError("分配比例无效")
        ratios[item.invoice_line_id].append(ratio)
    for line_id, line in lines.items():
        if totals[line_id] != [currency.money(x) for x in (line.net, line.tax, line.gross)]:
            raise DomainError("分配金额未与发票明细核平")
        values = ratios[line_id]
        if any(value is not None for value in values):
            if any(value is None for value in values) or sum(values, Decimal(0)) != Decimal(1):
                raise DomainError("同一明细的分配比例必须完整且合计为 1")
            actual = [item for item in allocations if item.invoice_line_id == line_id]
            expected = split_line_by_ratio(line, currency, [(projects[item.project_id], item.ratio) for item in actual])
            for item, calculated in zip(actual, expected):
                if any(currency.money(getattr(item, name)) != currency.money(getattr(calculated, name)) for name in ("net", "tax", "gross")):
                    raise DomainError("分配金额与所选比例不一致")


def split_line_by_ratio(line: InvoiceLine, currency: Currency, targets: Sequence[tuple[Project, str]]) -> tuple[Allocation, ...]:
    """Split net and tax using largest remainders, preserving currency units."""
    if not targets:
        raise DomainError("至少需要一个分配项目")
    ratios = [decimal_string(ratio) for _, ratio in targets]
    if any(r <= 0 or r > 1 or r.as_tuple().exponent < -6 for r in ratios) or sum(ratios, Decimal(0)) != 1:
        raise DomainError("分配比例必须大于零且合计为 1")
    net, tax, gross = (currency.money(x) for x in (line.net, line.tax, line.gross))
    if net + tax != gross:
        raise DomainError("发票明细价税关系无效")
    result = []
    with localcontext() as context:
        context.prec = 60
        def split_amount(total):
            sign = Decimal(-1) if total < 0 else Decimal(1)
            units = int(abs(total) / currency.quantum)
            exact = [Decimal(units) * ratio for ratio in ratios]
            base = [int(value.to_integral_value(rounding=ROUND_FLOOR)) for value in exact]
            remaining = units - sum(base)
            order = sorted(range(len(base)), key=lambda i: (-(exact[i] - base[i]), i))
            for i in order[:remaining]:
                base[i] += 1
            return [sign * Decimal(value) * currency.quantum for value in base]
        net_parts = split_amount(net)
        tax_parts = split_amount(tax)
        for i, ((project, ratio_text), ratio) in enumerate(zip(targets, ratios)):
            part_net, part_tax = net_parts[i], tax_parts[i]
            result.append(Allocation(line.id, project.business_line, project.id, str(part_net), str(part_tax), str(part_net + part_tax), ratio_text))
    return tuple(result)
