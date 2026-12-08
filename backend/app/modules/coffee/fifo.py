"""FIFO 出库成本结转。

只做一件事：给定「采购入库批次」与「销售出库明细」，按先进先出算出每一条出库行的成本。

口径（与 docs/ARCHITECTURE.md 一致）：
- 成本唯一来源是采购入库单价；平台导出的「货品成本 / 毛利」永远不参与。
- 金额与单价一律 Decimal，禁止 float。
- 允许负库存出库（先卖后进、入库单漏录）。队列耗尽后按「该货号在出库时点之前最近一次
  有价批次单价」暂估，并标记 `estimated`；该货号完全没有价格时成本记 0、标记 `unknown`，
  绝不按 0 静默当真实成本。
- 批次没单价时该部分数量记入 `cost_missing_qty`，成本不计，标记 `missing`。
- 每一行都保留扣减层级（哪张入库单、几个、什么价），可逐笔回溯。
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

MONEY = Decimal("0.01")
UNIT_PRICE_PLACES = Decimal("0.000001")

SOURCE_FIFO = "fifo"           # 全部来自有价批次
SOURCE_ESTIMATED = "estimated"  # 含负库存暂估
SOURCE_MISSING = "missing"      # 含无价批次，成本不完整
SOURCE_UNKNOWN = "unknown"      # 完全无价可依，成本记 0

_SOURCE_RANK = {SOURCE_FIFO: 0, SOURCE_ESTIMATED: 1, SOURCE_MISSING: 2, SOURCE_UNKNOWN: 3}


def _dec(value) -> Decimal:
    if value is None or value == "":
        return Decimal(0)
    try:
        return Decimal(str(value).strip().replace(",", ""))
    except (InvalidOperation, ValueError):
        return Decimal(0)


def _money(value: Decimal) -> str:
    return str(value.quantize(MONEY, rounding=ROUND_HALF_UP))


def _price(value: Decimal) -> str:
    return str(value.quantize(UNIT_PRICE_PLACES, rounding=ROUND_HALF_UP))


def _worst(current: str, candidate: str) -> str:
    return candidate if _SOURCE_RANK[candidate] > _SOURCE_RANK[current] else current


def allocate_outbound(inbound: list[dict], outbound: list[dict]) -> dict:
    """按 FIFO 结转出库成本。

    inbound 行：{code, doc_no, occurred_at, quantity, unit_price}
    outbound 行：{key, code, occurred_at, quantity}
    unit_price 为 None/空 表示该批次没有采购单价。
    """
    batches: dict[str, list[dict]] = {}
    for row in sorted(inbound, key=lambda item: (str(item.get("occurred_at") or ""), str(item.get("doc_no") or ""))):
        code = str(row.get("code") or "").strip()
        if not code:
            continue
        quantity = _dec(row.get("quantity"))
        if quantity <= 0:
            continue
        raw_price = row.get("unit_price")
        has_price = raw_price not in (None, "")
        batches.setdefault(code, []).append({
            "doc_no": str(row.get("doc_no") or ""),
            "occurred_at": str(row.get("occurred_at") or ""),
            "remaining": quantity,
            "unit_price": _dec(raw_price) if has_price else None,
        })

    # 每个货号的有价批次时间线，用于负库存暂估取价
    price_timeline: dict[str, list[tuple[str, Decimal]]] = {
        code: sorted((item["occurred_at"], item["unit_price"]) for item in items if item["unit_price"] is not None)
        for code, items in batches.items()
    }

    lines: list[dict] = []
    for row in sorted(outbound, key=lambda item: (str(item.get("occurred_at") or ""), str(item.get("key") or ""))):
        code = str(row.get("code") or "").strip()
        quantity = _dec(row.get("quantity"))
        occurred_at = str(row.get("occurred_at") or "")
        if not code or quantity <= 0:
            continue

        queue = batches.get(code, [])
        need = quantity
        cost = Decimal(0)
        layers: list[dict] = []
        missing_qty = Decimal(0)
        source = SOURCE_FIFO

        while need > 0 and queue:
            batch = queue[0]
            take = min(need, batch["remaining"])
            if batch["unit_price"] is None:
                missing_qty += take
                source = _worst(source, SOURCE_MISSING)
                layers.append({
                    "doc_no": batch["doc_no"],
                    "occurred_at": batch["occurred_at"],
                    "quantity": str(take),
                    "unit_price": "",
                    "amount": "",
                    "note": "该批次无采购单价，成本未计",
                })
            else:
                amount = take * batch["unit_price"]
                cost += amount
                layers.append({
                    "doc_no": batch["doc_no"],
                    "occurred_at": batch["occurred_at"],
                    "quantity": str(take),
                    "unit_price": _price(batch["unit_price"]),
                    "amount": _money(amount),
                    "note": "",
                })
            batch["remaining"] -= take
            need -= take
            if batch["remaining"] <= 0:
                queue.pop(0)

        shortage_qty = Decimal(0)
        if need > 0:
            # 负库存：队列已空但仍需出库，按出库时点之前最近一次有价批次暂估
            shortage_qty = need
            timeline = price_timeline.get(code, [])
            estimate = None
            estimate_from = ""
            for moment, price in reversed(timeline):
                if not occurred_at or moment <= occurred_at:
                    estimate = price
                    estimate_from = moment
                    break
            if estimate is None and timeline:
                estimate_from, estimate = timeline[-1]
            if estimate is None:
                source = _worst(source, SOURCE_UNKNOWN)
                layers.append({
                    "doc_no": "",
                    "occurred_at": "",
                    "quantity": str(shortage_qty),
                    "unit_price": "",
                    "amount": "",
                    "note": "负库存且该货号无任何采购单价，成本记 0",
                })
            else:
                amount = shortage_qty * estimate
                cost += amount
                source = _worst(source, SOURCE_ESTIMATED)
                layers.append({
                    "doc_no": f"暂估@{estimate_from}",
                    "occurred_at": occurred_at,
                    "quantity": str(shortage_qty),
                    "unit_price": _price(estimate),
                    "amount": _money(amount),
                    "note": "负库存暂估",
                })

        lines.append({
            "key": str(row.get("key") or ""),
            "code": code,
            "occurred_at": occurred_at,
            "quantity": str(quantity),
            "cost": _money(cost),
            "unit_cost": _price(cost / quantity) if quantity else "",
            "cost_source": source,
            "cost_missing_qty": str(missing_qty),
            "shortage_qty": str(shortage_qty),
            "layers": layers,
        })

    cost_total = sum((_dec(line["cost"]) for line in lines), Decimal(0))
    estimated_total = sum(
        (_dec(line["cost"]) for line in lines if line["cost_source"] == SOURCE_ESTIMATED), Decimal(0))
    unknown_lines = [line for line in lines if line["cost_source"] == SOURCE_UNKNOWN]
    missing_lines = [line for line in lines if line["cost_source"] == SOURCE_MISSING]
    shortage_lines = [line for line in lines if line["shortage_qty"] != "0"]

    return {
        "lines": lines,
        "summary": {
            "outboundLines": len(lines),
            "outboundQuantity": str(sum((_dec(line["quantity"]) for line in lines), Decimal(0))),
            "costTotal": _money(cost_total),
            "lineCounts": {
                SOURCE_FIFO: sum(1 for line in lines if line["cost_source"] == SOURCE_FIFO),
                SOURCE_ESTIMATED: sum(1 for line in lines if line["cost_source"] == SOURCE_ESTIMATED),
                SOURCE_MISSING: len(missing_lines),
                SOURCE_UNKNOWN: len(unknown_lines),
            },
            "estimatedCostTotal": _money(estimated_total),
            "estimatedQuantity": str(sum((_dec(line["shortage_qty"]) for line in shortage_lines), Decimal(0))),
            "missingCostQuantity": str(sum((_dec(line["cost_missing_qty"]) for line in lines), Decimal(0))),
            "shortageLines": len(shortage_lines),
            "shortageCodes": sorted({line["code"] for line in shortage_lines}),
            "missingPriceCodes": sorted({line["code"] for line in missing_lines}),
            "unknownCostLines": len(unknown_lines),
            "unknownCostCodes": sorted({line["code"] for line in unknown_lines}),
        },
    }
