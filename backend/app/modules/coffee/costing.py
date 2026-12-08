"""咖啡成本：把采购入库批次与销售出库按 FIFO 结成成本，给出收入、成本、毛利。

口径：
- 收入只认销售台账金额（含 0 元赠品行，本身就是 0）。
- 成本只认采购入库单价经 FIFO 结转；平台参考值一律不读。
- 待补成本（无价批次、完全无价、负库存暂估）必须显式暴露，不允许混进毛利里假装准确。
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from app.modules.coffee import fifo, purchases, sales_ledger

MONEY = Decimal("0.01")


def _money(value: Decimal) -> str:
    return str(value.quantize(MONEY, rounding=ROUND_HALF_UP))


def _dec(value) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return Decimal(0)


def _outbound_rows() -> list[dict]:
    rows = []
    for row in sales_ledger.all_rows():
        rows.append({
            "key": row["key"],
            "code": row["code"],
            "occurred_at": (row.get("shipped_at") or row.get("ordered_at") or "")[:16],
            "quantity": row["quantity"],
            "amount": row["amount"] or "0",
            "name": row.get("name", ""),
        })
    return rows


def compute(code: str = "") -> dict:
    outbound = _outbound_rows()
    result = fifo.allocate_outbound(purchases.fifo_inbound(), outbound)
    cost_by_key = {line["key"]: line for line in result["lines"]}

    # 每个货号的入库侧数据，用于对照「售价是进价的几倍」，帮助发现异常进价
    inbound: dict[str, dict] = {}
    for row in purchases.all_rows():
        bucket = inbound.setdefault(row["code"], {"quantity": Decimal(0), "amount": Decimal(0), "missing": Decimal(0)})
        bucket["quantity"] += _dec(row["quantity"])
        bucket["amount"] += _dec(row["amount"] or "0")
        if row.get("price_missing"):
            bucket["missing"] += _dec(row["quantity"])

    by_code: dict[str, dict] = {}
    for row in outbound:
        if code and row["code"] != code:
            continue
        bucket = by_code.setdefault(row["code"], {
            "code": row["code"],
            "name": row.get("name", ""),
            "quantity": Decimal(0),
            "revenue": Decimal(0),
            "cost": Decimal(0),
            "shortage_quantity": Decimal(0),
            "missing_cost_quantity": Decimal(0),
            "lines": 0,
            "estimated_lines": 0,
            "unknown_lines": 0,
        })
        line = cost_by_key.get(row["key"])
        bucket["quantity"] += _dec(row["quantity"])
        bucket["revenue"] += _dec(row["amount"])
        bucket["lines"] += 1
        if line is None:
            continue
        bucket["cost"] += _dec(line["cost"])
        bucket["shortage_quantity"] += _dec(line["shortage_qty"])
        bucket["missing_cost_quantity"] += _dec(line["cost_missing_qty"])
        if line["cost_source"] == fifo.SOURCE_ESTIMATED:
            bucket["estimated_lines"] += 1
        if line["cost_source"] == fifo.SOURCE_UNKNOWN:
            bucket["unknown_lines"] += 1

    codes = []
    for bucket in by_code.values():
        gross = bucket["revenue"] - bucket["cost"]
        purchased = inbound.get(bucket["code"], {"quantity": Decimal(0), "amount": Decimal(0), "missing": Decimal(0)})
        inbound_avg = (purchased["amount"] / purchased["quantity"]) if purchased["quantity"] > 0 else Decimal(0)
        sale_avg = (bucket["revenue"] / bucket["quantity"]) if bucket["quantity"] > 0 else Decimal(0)
        ratio = (sale_avg / inbound_avg) if inbound_avg > 0 else Decimal(0)
        # 只在进价存在时判断；进价为 0 已在 costQuality=unknown 里暴露
        price_flag = ""
        if inbound_avg > 0 and ratio >= 3:
            price_flag = "high_markup"      # 售价是进价 3 倍以上，需确认进价是否漏了包装/加工费
        elif inbound_avg > 0 and ratio <= 0.9:
            price_flag = "below_cost"       # 售价低于进价，需确认是否赠品或降价清仓
        item = {
            "code": bucket["code"],
            "name": bucket["name"],
            "quantity": str(bucket["quantity"].normalize()),
            "revenue": _money(bucket["revenue"]),
            "cost": _money(bucket["cost"]),
            "gross": _money(gross),
            "grossRate": str((gross / bucket["revenue"] * 100).quantize(Decimal("0.01")))
            if bucket["revenue"] > 0 else "",
            "lines": bucket["lines"],
            "estimatedLines": bucket["estimated_lines"],
            "unknownLines": bucket["unknown_lines"],
            "shortageQuantity": str(bucket["shortage_quantity"].normalize()),
            "missingCostQuantity": str(bucket["missing_cost_quantity"].normalize()),
            "inboundQuantity": str(purchased["quantity"].normalize()),
            "inboundAmount": _money(purchased["amount"]),
            "inboundAvgPrice": str(inbound_avg.quantize(Decimal("0.01"))) if inbound_avg > 0 else "",
            "saleAvgPrice": str(sale_avg.quantize(Decimal("0.01"))) if sale_avg > 0 else "",
            "priceRatio": str(ratio.quantize(Decimal("0.1"))) if ratio > 0 else "",
            "priceFlag": price_flag,
            # 成本可信度：unknown 表示完全无价，estimated 表示含负库存暂估
            "costQuality": "unknown" if bucket["unknown_lines"]
            else "estimated" if bucket["estimated_lines"]
            else "partial" if bucket["missing_cost_quantity"] > 0
            else "ok",
        }
        codes.append(item)
    codes.sort(key=lambda item: _dec(item["revenue"]), reverse=True)

    revenue_total = sum((_dec(item["revenue"]) for item in codes), Decimal(0))
    cost_total = sum((_dec(item["cost"]) for item in codes), Decimal(0))
    gross_total = revenue_total - cost_total
    incomplete = [item for item in codes if item["costQuality"] != "ok"]
    summary = result["summary"]
    return {
        "summary": {
            "outboundLines": sum(item["lines"] for item in codes),
            "quantity": str(sum((_dec(item["quantity"]) for item in codes), Decimal(0)).normalize()),
            "revenue": _money(revenue_total),
            "cost": _money(cost_total),
            "gross": _money(gross_total),
            "grossRate": str((gross_total / revenue_total * 100).quantize(Decimal("0.01")))
            if revenue_total > 0 else "",
            "costQuality": "incomplete" if incomplete else "ok",
            "codes": len(codes),
            "incompleteCodes": len(incomplete),
            "estimatedCost": _money(_dec(summary["estimatedCostTotal"])),
            "estimatedQuantity": summary["estimatedQuantity"],
            "missingCostQuantity": summary["missingCostQuantity"],
            "shortageLines": summary["shortageLines"],
            "unknownCostLines": summary["unknownCostLines"],
            "unknownCostCodes": summary["unknownCostCodes"],
            "highMarkupCodes": [item["code"] for item in codes if item["priceFlag"] == "high_markup"],
            "belowCostCodes": [item["code"] for item in codes if item["priceFlag"] == "below_cost"],
        },
        "byCode": codes,
        "warnings": {
            "shortageCodes": summary["shortageCodes"],
            "missingPriceCodes": summary["missingPriceCodes"],
            "unknownCostCodes": summary["unknownCostCodes"],
            "highMarkupCodes": [item["code"] for item in codes if item["priceFlag"] == "high_markup"],
            "belowCostCodes": [item["code"] for item in codes if item["priceFlag"] == "below_cost"],
        },
    }
