import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook

from app.modules.coffee import sales_ledger

HEADER = [
    "下单时间", "订单编号", "网店订单号", "销售渠道", "物流公司", "物流单号", "发货仓库",
    "客户编号", "客户名称", "客户账号", "收货人", "地址", "货品编号", "货品名称", "规格",
    "货品条码", "数量", "单价", "优惠", "折扣", "金额", "货品成本", "分摊后单价", "分摊金额",
    "分摊后金额", "费用分摊", "毛利", "毛利率", "未税毛利", "未税毛利率(%)", "货品级发货时间",
]


def build(rows: list[list]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(HEADER)
    for row in rows:
        sheet.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def row(order="JY001", code="CB-1", name="冷萃咖啡液", spec="默认规格", qty=2, price=14.9833,
        amount=29.97, cost=10.5, gross=19.47, ordered="2026-12-08 13:37", shipped="2026-12-08 18:00",
        tracking="ZT123"):
    base = [ordered, order, "SHOP-" + order, "PDD-官方旗舰店", "中通", tracking, "常州仓",
            "K001", "张三", "zhangsan", "张三", "江苏常州", code, name, spec,
            code, qty, price, 0, "100.00%", amount, cost, price, 0, amount, 0,
            gross, "64.96%", gross, "58.46%", shipped]
    return base


class SalesLedgerTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.base = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def test_import_parses_rows_and_totals(self):
        data = build([row(), row(order="JY002", code="CB-2", qty=1, amount=5.5)])
        report = sales_ledger.import_workbook(data, "销售单明细账.xlsx", base_dir=self.base)
        self.assertEqual(report["totalRows"], 2)
        self.assertEqual(report["imported"], 2)
        self.assertEqual(report["duplicates"], 0)
        self.assertEqual(report["orders"], 2)
        self.assertEqual(report["quantityTotal"], 3)
        self.assertEqual(report["amountTotal"], "35.47")
        self.assertEqual(sales_ledger.list_batches(base_dir=self.base)[0]["filename"], "销售单明细账.xlsx")

    def test_money_is_decimal_string_with_fixed_places(self):
        sales_ledger.import_workbook(build([row()]), base_dir=self.base)
        saved = sales_ledger.all_rows(base_dir=self.base)[0]
        self.assertEqual(saved["price"], "14.983300")
        self.assertEqual(saved["amount"], "29.97")
        self.assertEqual(saved["quantity"], "2")

    def test_platform_cost_kept_but_flagged_reference_only(self):
        sales_ledger.import_workbook(build([row()]), base_dir=self.base)
        saved = sales_ledger.all_rows(base_dir=self.base)[0]
        # 原始值必须留存
        self.assertEqual(saved["platform_cost"], "10.50")
        self.assertEqual(saved["platform_gross_profit"], "19.47")
        self.assertIn("platform_cost", sales_ledger.REFERENCE_ONLY_FIELDS)
        self.assertIn("platform_gross_profit", sales_ledger.REFERENCE_ONLY_FIELDS)
        # 台账自己的成本/毛利字段一律不存在，避免被误当核算口径
        self.assertNotIn("cost", saved)
        self.assertNotIn("gross_profit", saved)

    def test_duplicate_rows_dropped_within_and_across_batches(self):
        data = build([row(), row(), row(order="JY002", code="CB-2")])
        first = sales_ledger.import_workbook(data, base_dir=self.base)
        self.assertEqual(first["imported"], 2)
        self.assertEqual(first["duplicates"], 1)

        second = sales_ledger.import_workbook(data, base_dir=self.base)
        self.assertEqual(second["imported"], 0)
        self.assertEqual(second["duplicates"], 3)
        self.assertEqual(len(sales_ledger.all_rows(base_dir=self.base)), 2)
        # 没有新行时不产生空批次
        self.assertEqual(len(sales_ledger.list_batches(base_dir=self.base)), 1)

    def test_same_order_different_sku_not_deduplicated(self):
        data = build([row(code="CB-1"), row(code="CB-2")])
        report = sales_ledger.import_workbook(data, base_dir=self.base)
        self.assertEqual(report["imported"], 2)
        self.assertEqual(report["duplicates"], 0)

    def test_near_duplicate_kept_and_reported(self):
        # 同订单同货品同数量同价同额，但物流单号不同 → 不判重，只提示核对
        report = sales_ledger.import_workbook(build([row(), row(tracking="ZT999")]), base_dir=self.base)
        self.assertEqual(report["imported"], 2)
        self.assertEqual(report["duplicates"], 0)
        self.assertEqual(report["possibleDuplicateCount"], 1)
        self.assertEqual(report["possibleDuplicates"][0]["order_no"], "JY001")
        self.assertEqual(len(sales_ledger.all_rows(base_dir=self.base)), 2)

    def test_gift_rows_flagged(self):
        data = build([row(amount=0, price=0), row(order="JY002", amount=12.5)])
        report = sales_ledger.import_workbook(data, base_dir=self.base)
        self.assertEqual(report["giftRows"], 1)
        rows = sales_ledger.query_rows(base_dir=self.base)["rows"]
        self.assertEqual(sum(1 for item in rows if item["amount_zero"]), 1)

    def test_query_filters_and_pagination(self):
        sales_ledger.import_workbook(build([
            row(order="JY001", code="CB-1", ordered="2026-11-01 10:00"),
            row(order="JY002", code="CB-2", ordered="2026-12-01 10:00"),
            row(order="JY003", code="CB-2", ordered="2026-12-05 10:00"),
        ]), base_dir=self.base)

        by_code = sales_ledger.query_rows(code="CB-2", base_dir=self.base)
        self.assertEqual(by_code["total"], 2)

        by_date = sales_ledger.query_rows(date_from="2026-12-01", date_to="2026-12-02", base_dir=self.base)
        self.assertEqual(by_date["total"], 1)
        self.assertEqual(by_date["rows"][0]["order_no"], "JY002")

        by_keyword = sales_ledger.query_rows(query="JY003", base_dir=self.base)
        self.assertEqual(by_keyword["total"], 1)

        paged = sales_ledger.query_rows(page=2, page_size=2, base_dir=self.base)
        self.assertEqual(paged["total"], 3)
        self.assertEqual(len(paged["rows"]), 1)
        # 按时间倒序
        first_page = sales_ledger.query_rows(page=1, page_size=2, base_dir=self.base)
        self.assertEqual(first_page["rows"][0]["order_no"], "JY003")
        self.assertEqual(paged["summary"]["quantity"], 6)
        self.assertEqual(paged["summary"]["orders"], 3)

    def test_duplicate_warning_survives_after_dialog_closed(self):
        # 导入回执弹窗关掉后，疑似重复必须仍然查得到、筛得出
        report = sales_ledger.import_workbook(build([row(), row(tracking="ZT999")]), base_dir=self.base)
        self.assertEqual(report["possibleDuplicateCount"], 1)
        # 回执里同时给出全表累计口径
        self.assertEqual(report["ledgerDuplicateGroups"], 1)
        self.assertEqual(report["ledgerDuplicateRows"], 2)

        summary = sales_ledger.query_rows(base_dir=self.base)["summary"]
        self.assertEqual(summary["duplicateRows"], 2)
        self.assertEqual(summary["duplicateGroups"], 1)

        flagged = sales_ledger.query_rows(duplicates_only=True, base_dir=self.base)
        self.assertEqual(flagged["total"], 2)
        self.assertTrue(all(item["possible_duplicate"] for item in flagged["rows"]))
        self.assertEqual(flagged["rows"][0]["duplicate_group"], flagged["rows"][1]["duplicate_group"])

        detail = sales_ledger.list_duplicates(base_dir=self.base)
        self.assertEqual(detail["groupCount"], 1)
        self.assertEqual(detail["rowCount"], 2)
        self.assertEqual(detail["amountTotal"], "59.94")
        group = detail["groups"][0]
        self.assertEqual(group["rows"], 2)
        self.assertEqual(group["totalQuantity"], 4)
        self.assertEqual({member["tracking_no"] for member in group["members"]}, {"ZT123", "ZT999"})
        # 报警不等于删除：两行都还在台账里
        self.assertEqual(len(sales_ledger.all_rows(base_dir=self.base)), 2)

    def test_duplicate_warning_across_batches(self):
        sales_ledger.import_workbook(build([row()]), base_dir=self.base)
        second = sales_ledger.import_workbook(build([row(tracking="ZT999")]), base_dir=self.base)
        self.assertEqual(second["imported"], 1)
        self.assertEqual(second["possibleDuplicateCount"], 1)
        self.assertEqual(sales_ledger.list_duplicates(base_dir=self.base)["rowCount"], 2)

    def test_clean_ledger_has_no_duplicate_warning(self):
        sales_ledger.import_workbook(build([row(), row(order="JY002", code="CB-2")]), base_dir=self.base)
        summary = sales_ledger.query_rows(base_dir=self.base)["summary"]
        self.assertEqual(summary["duplicateRows"], 0)
        self.assertEqual(summary["duplicateGroups"], 0)
        self.assertEqual(sales_ledger.list_duplicates(base_dir=self.base)["groupCount"], 0)

    def test_missing_required_column_rejected(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["下单时间", "货品名称", "数量"])
        sheet.append(["2026-12-08", "冷萃", 1])
        buffer = BytesIO()
        workbook.save(buffer)
        with self.assertRaises(ValueError) as ctx:
            sales_ledger.import_workbook(buffer.getvalue(), base_dir=self.base)
        self.assertIn("缺少必要列", str(ctx.exception))

    def test_header_order_independent(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["金额", "数量", "货品名称", "货品编号", "订单编号", "下单时间"])
        sheet.append([29.97, 2, "冷萃咖啡液", "CB-1", "JY900", "2026-12-08 09:00"])
        buffer = BytesIO()
        workbook.save(buffer)
        sales_ledger.import_workbook(buffer.getvalue(), base_dir=self.base)
        saved = sales_ledger.all_rows(base_dir=self.base)[0]
        self.assertEqual(saved["order_no"], "JY900")
        self.assertEqual(saved["amount"], "29.97")
        self.assertEqual(saved["platform_cost"], "")


if __name__ == "__main__":
    unittest.main()
