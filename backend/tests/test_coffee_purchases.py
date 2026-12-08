import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook

from app.modules.coffee import purchases

HEADER = ["申请单号", "入库类型", "审核状态", "往来单位", "入库原因", "创建时间",
          "货品编号", "货品名称", "入库数量", "关闭状态", "货品入库状态", "1688采购订单", "采购总金额"]


def build(rows: list[list]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(HEADER)
    for row in rows:
        sheet.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def row(doc="RK001", code="CB-1", name="冷萃咖啡液", qty=100, amount=850,
        occurred="2026-01-05 10:00", inbound_type="采购入库", supplier="鸿鲲食品"):
    return [doc, inbound_type, "已审核", supplier, "采购", occurred, code, name, qty,
            "未关闭", "入库完成", "PO-1", amount]


class PurchasesTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.base = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def test_parse_quantity_amount_unit_price(self):
        records = purchases.parse_workbook(build([row(qty=100, amount=850)]))
        self.assertEqual(len(records), 1)
        item = records[0]
        self.assertEqual(item["quantity"], "100")
        self.assertEqual(item["amount"], "850.00")
        self.assertEqual(item["unit_price"], "8.500000")
        self.assertFalse(item["price_missing"])
        self.assertTrue(item["cost_eligible"])

    def test_quantity_never_scientific_notation(self):
        records = purchases.parse_workbook(build([row(qty=1000, amount=8500)]))
        self.assertEqual(records[0]["quantity"], "1000")
        self.assertNotIn("E", records[0]["quantity"])

    def test_zero_amount_marked_missing_price_but_quantity_kept(self):
        records = purchases.parse_workbook(build([row(qty=31, amount=0)]))
        item = records[0]
        self.assertEqual(item["quantity"], "31")
        self.assertEqual(item["unit_price"], "")
        self.assertTrue(item["price_missing"])

    def test_import_reports_missing_price(self):
        report = purchases.import_workbook(
            build([row(doc="RK1", amount=0, qty=31), row(doc="RK2", code="CB-2", amount=900, qty=100)]),
            "入库单.xlsx", base_dir=self.base)
        self.assertEqual(report["imported"], 2)
        self.assertEqual(report["missingPriceRows"], 1)
        self.assertEqual(report["missingPriceQuantity"], "31")
        self.assertEqual(report["amountTotal"], "900.00")
        self.assertEqual(report["docs"], 2)
        self.assertEqual(report["missingPriceSamples"][0]["doc_no"], "RK1")

    def test_reimport_is_idempotent(self):
        data = build([row(), row(doc="RK2", code="CB-2")])
        first = purchases.import_workbook(data, base_dir=self.base)
        second = purchases.import_workbook(data, base_dir=self.base)
        self.assertEqual(first["imported"], 2)
        self.assertEqual(second["imported"], 0)
        self.assertEqual(second["duplicates"], 2)
        self.assertEqual(len(purchases.all_rows(base_dir=self.base)), 2)
        self.assertEqual(len(purchases.list_batches(base_dir=self.base)), 1)

    def test_non_purchase_inbound_excluded_from_cost(self):
        data = build([
            row(doc="RK1", code="CB-1"),
            row(doc="RK2", code="CB-1", inbound_type="组装拆卸入库", amount=0),
        ])
        purchases.import_workbook(data, base_dir=self.base)
        rows = purchases.all_rows(base_dir=self.base)
        self.assertFalse([r for r in rows if r["doc_no"] == "RK2"][0]["cost_eligible"])
        inbound = purchases.fifo_inbound(base_dir=self.base)
        self.assertEqual([item["doc_no"] for item in inbound], ["RK1"])

    def test_suspicious_same_amount_multi_sku_doc_detected(self):
        # 同一单据两个不同货品金额完全相同 → 提示可能是「单据级金额」被当行级
        data = build([row(doc="RK9", code="CB-1", amount=500), row(doc="RK9", code="CB-2", amount=500)])
        report = purchases.import_workbook(data, base_dir=self.base)
        self.assertEqual(report["suspiciousDocCount"], 1)
        self.assertEqual(report["suspiciousDocs"][0]["doc_no"], "RK9")

    def test_zero_amount_doc_not_reported_suspicious(self):
        data = build([row(doc="RK9", code="CB-1", amount=0), row(doc="RK9", code="CB-2", amount=0)])
        report = purchases.import_workbook(data, base_dir=self.base)
        self.assertEqual(report["suspiciousDocCount"], 0)

    def test_query_filters_and_missing_price_only(self):
        purchases.import_workbook(build([
            row(doc="RK1", code="CB-1", amount=0, occurred="2026-01-01 09:00"),
            row(doc="RK2", code="CB-2", amount=900, occurred="2026-02-01 09:00"),
        ]), base_dir=self.base)

        all_rows = purchases.query_rows(base_dir=self.base)
        self.assertEqual(all_rows["total"], 2)
        self.assertEqual(all_rows["summary"]["missingPriceRows"], 1)

        only_missing = purchases.query_rows(missing_price_only=True, base_dir=self.base)
        self.assertEqual(only_missing["total"], 1)
        self.assertEqual(only_missing["rows"][0]["doc_no"], "RK1")

        by_date = purchases.query_rows(date_from="2026-02-01", date_to="2026-02-02", base_dir=self.base)
        self.assertEqual(by_date["total"], 1)
        self.assertEqual(by_date["rows"][0]["doc_no"], "RK2")

        by_keyword = purchases.query_rows(query="CB-1", base_dir=self.base)
        self.assertEqual(by_keyword["total"], 1)

    def test_missing_required_column_rejected(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["申请单号", "货品编号"])
        sheet.append(["RK1", "CB-1"])
        buffer = BytesIO()
        workbook.save(buffer)
        with self.assertRaises(ValueError) as ctx:
            purchases.parse_workbook(buffer.getvalue())
        self.assertIn("缺少必要列", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
