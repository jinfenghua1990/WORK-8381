import unittest

from app.modules.coffee import fifo


def inbound(doc, code, occurred_at, quantity, unit_price):
    return {"doc_no": doc, "code": code, "occurred_at": occurred_at,
            "quantity": quantity, "unit_price": unit_price}


def outbound(key, code, occurred_at, quantity):
    return {"key": key, "code": code, "occurred_at": occurred_at, "quantity": quantity}


class FifoTest(unittest.TestCase):
    def test_single_batch_covers_outbound(self):
        result = fifo.allocate_outbound(
            [inbound("RK1", "CB-1", "2026-01-01", 100, "8.50")],
            [outbound("S1", "CB-1", "2026-02-01", 3)],
        )
        line = result["lines"][0]
        self.assertEqual(line["cost"], "25.50")
        self.assertEqual(line["unit_cost"], "8.500000")
        self.assertEqual(line["cost_source"], "fifo")
        self.assertEqual(result["summary"]["costTotal"], "25.50")

    def test_fifo_order_across_batches(self):
        result = fifo.allocate_outbound(
            [
                inbound("RK1", "CB-1", "2026-01-01", 10, "8.00"),
                inbound("RK2", "CB-1", "2026-01-10", 10, "10.00"),
                inbound("RK3", "CB-1", "2026-01-20", 10, "12.00"),
            ],
            [outbound("S1", "CB-1", "2026-02-01", 15)],
        )
        line = result["lines"][0]
        # 10×8 + 5×10 = 130
        self.assertEqual(line["cost"], "130.00")
        self.assertEqual([layer["doc_no"] for layer in line["layers"]], ["RK1", "RK2"])
        self.assertEqual(line["layers"][1]["quantity"], "5")

    def test_negative_stock_estimated_from_latest_priced_batch(self):
        result = fifo.allocate_outbound(
            [
                inbound("RK1", "CB-1", "2026-01-01", 5, "8.00"),
                inbound("RK2", "CB-1", "2026-01-10", 3, "9.50"),
            ],
            [outbound("S1", "CB-1", "2026-02-01", 12)],
        )
        line = result["lines"][0]
        # 5×8 + 3×9.5 + 缺 4×9.5（负库存暂估，取最近有价批次）= 40 + 28.5 + 38
        self.assertEqual(line["cost"], "106.50")
        self.assertEqual(line["shortage_qty"], "4")
        self.assertEqual(line["cost_source"], "estimated")
        self.assertEqual(result["summary"]["lineCounts"]["estimated"], 1)
        self.assertEqual(result["summary"]["estimatedCostTotal"], "106.50")
        self.assertIn("CB-1", result["summary"]["shortageCodes"])

    def test_negative_stock_without_any_price_is_unknown_not_zero_cost(self):
        result = fifo.allocate_outbound(
            [inbound("RK1", "CB-9", "2026-01-01", 2, None)],
            [outbound("S1", "CB-9", "2026-02-01", 5)],
        )
        line = result["lines"][0]
        self.assertEqual(line["cost_source"], "unknown")
        self.assertEqual(line["cost_missing_qty"], "2")
        self.assertEqual(line["shortage_qty"], "3")
        self.assertEqual(result["summary"]["unknownCostLines"], 1)
        self.assertIn("CB-9", result["summary"]["unknownCostCodes"])

    def test_missing_price_batch_keeps_quantity_unaccounted(self):
        result = fifo.allocate_outbound(
            [
                inbound("RK1", "CB-1", "2026-01-01", 10, None),
                inbound("RK2", "CB-1", "2026-01-10", 10, "9.00"),
            ],
            [outbound("S1", "CB-1", "2026-02-01", 12)],
        )
        line = result["lines"][0]
        # 10 件无价（成本不计）+ 2 件×9
        self.assertEqual(line["cost"], "18.00")
        self.assertEqual(line["cost_missing_qty"], "10")
        self.assertEqual(line["cost_source"], "missing")
        self.assertEqual(result["summary"]["missingCostQuantity"], "10")
        self.assertIn("CB-1", result["summary"]["missingPriceCodes"])

    def test_out_of_order_input_is_sorted_by_time(self):
        result = fifo.allocate_outbound(
            [
                inbound("RK2", "CB-1", "2026-03-01", 10, "20.00"),
                inbound("RK1", "CB-1", "2026-01-01", 10, "10.00"),
            ],
            [
                outbound("S2", "CB-1", "2026-04-01", 5),
                outbound("S1", "CB-1", "2026-02-01", 5),
            ],
        )
        # 先出 S1 取 RK1 的 10 元，再出 S2 取 RK1 剩余 5 件
        by_key = {line["key"]: line for line in result["lines"]}
        self.assertEqual(by_key["S1"]["cost"], "50.00")
        self.assertEqual(by_key["S2"]["cost"], "50.00")

    def test_codes_are_isolated(self):
        result = fifo.allocate_outbound(
            [
                inbound("RK1", "CB-1", "2026-01-01", 10, "8.00"),
                inbound("RK2", "CB-2", "2026-01-02", 10, "15.00"),
            ],
            [outbound("S1", "CB-1", "2026-02-01", 2), outbound("S2", "CB-2", "2026-02-01", 2)],
        )
        by_key = {line["key"]: line for line in result["lines"]}
        self.assertEqual(by_key["S1"]["cost"], "16.00")
        self.assertEqual(by_key["S2"]["cost"], "30.00")
        self.assertEqual(result["summary"]["costTotal"], "46.00")
        self.assertEqual(result["summary"]["shortageLines"], 0)

    def test_zero_and_negative_quantity_rows_ignored(self):
        result = fifo.allocate_outbound(
            [inbound("RK1", "CB-1", "2026-01-01", 0, "8.00")],
            [outbound("S1", "CB-1", "2026-02-01", 0)],
        )
        self.assertEqual(result["lines"], [])
        self.assertEqual(result["summary"]["costTotal"], "0.00")

    def test_decimal_precision_not_float(self):
        # 0.1+0.2 类问题：3 件 × 3.333333
        result = fifo.allocate_outbound(
            [inbound("RK1", "CB-1", "2026-01-01", 10, "3.333333")],
            [outbound("S1", "CB-1", "2026-02-01", 3)],
        )
        self.assertEqual(result["lines"][0]["cost"], "10.00")  # 9.999999 → 10.00
        self.assertIsInstance(result["lines"][0]["cost"], str)


if __name__ == "__main__":
    unittest.main()
