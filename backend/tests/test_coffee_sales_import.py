import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook

from app.modules.coffee import items, sales_import

HEADER = ["下单时间", "订单编号", "货品编号", "货品名称", "规格", "货品条码", "数量", "单价", "金额"]


def build_workbook(rows: list[list]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(HEADER)
    for row in rows:
        sheet.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


class SalesImportTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.base = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def test_creates_items_from_sheet(self):
        data = build_workbook([
            ["2026-12-08 13:37", "JY001", 6972175394878, "分享装 10号", "默认规格", 6972175394878, 3, 14.9833, 44.95],
            ["2026-12-08 12:58", "JY002", 6972175394878, "分享装 10号", "默认规格", 6972175394878, 3, 14.9833, 44.95],
            ["2026-12-08 11:49", "JY003", 20250528002, "意式特浓 2号", "默认规格", 20250528002, 1, 5.5, 5.5],
        ])
        report = sales_import.import_items(data, base_dir=self.base)
        self.assertEqual(report["totalRows"], 3)
        self.assertEqual(report["itemCount"], 2)
        self.assertEqual(report["created"], 2)
        self.assertEqual(report["skippedCount"], 0)

        saved = {item["code"]: item for item in items.list_items(base_dir=self.base)}
        # 数值型编号不能变成科学计数法
        self.assertIn("6972175394878", saved)
        self.assertEqual(saved["6972175394878"]["name"], "分享装 10号")
        self.assertEqual(saved["6972175394878"]["barcode"], "6972175394878")
        self.assertEqual(saved["6972175394878"]["source"], items.SOURCE_SALES)
        self.assertEqual(saved["6972175394878"]["status"], items.STATUS_ACTIVE)

    def test_multiple_names_become_aliases(self):
        data = build_workbook([
            ["t", "JY1", "20250528002", "意式特浓 2号", "", "", 1, 1, 1],
            ["t", "JY2", "20250528002", "意式特浓 2号", "", "", 1, 1, 1],
            ["t", "JY3", "20250528002", "意式特浓10颗/条", "", "", 1, 1, 1],
            ["t", "JY4", "20250528002", "意式特浓 2号 10颗/条", "", "", 1, 1, 1],
        ])
        sales_import.import_items(data, base_dir=self.base)
        record = items.list_items(base_dir=self.base)[0]
        self.assertEqual(record["name"], "意式特浓 2号")
        self.assertEqual(sorted(record["aliases"]), sorted(["意式特浓10颗/条", "意式特浓 2号 10颗/条"]))

    def test_reimport_is_idempotent(self):
        data = build_workbook([
            ["t", "JY1", "CB-1", "原味", "", "", 1, 1, 1],
            ["t", "JY2", "CB-1", "原味升级装", "", "", 1, 1, 1],
        ])
        first = sales_import.import_items(data, base_dir=self.base)
        second = sales_import.import_items(data, base_dir=self.base)
        self.assertEqual(first["created"], 1)
        self.assertEqual(second["created"], 0)
        self.assertEqual(second["unchanged"], 1)
        self.assertEqual(second["aliasAdded"], 0)
        self.assertEqual(len(items.list_items(base_dir=self.base)), 1)

    def test_existing_manual_item_keeps_name(self):
        manual = items.create_item({"code": "CB-9", "name": "人工维护名称", "uom": "盒"}, base_dir=self.base)
        data = build_workbook([
            ["t", "JY1", "CB-9", "平台叫法A", "", "", 1, 1, 1],
            ["t", "JY2", "CB-9", "平台叫法B", "", "", 1, 1, 1],
            ["t", "JY3", "CB-9", "平台叫法B", "", "", 1, 1, 1],
        ])
        report = sales_import.import_items(data, base_dir=self.base)
        self.assertEqual(report["created"], 0)
        self.assertEqual(report["aliased"], 1)
        saved = items.list_items(base_dir=self.base)[0]
        self.assertEqual(saved["id"], manual["id"])
        self.assertEqual(saved["name"], "人工维护名称")
        # 出现次数最多的“平台叫法B”之外的名称进别名，主名称不动
        self.assertEqual(saved["aliases"], ["平台叫法A"])

    def test_skips_rows_without_code(self):
        data = build_workbook([
            ["t", "JY1", "", "无编号货品", "", "", 1, 1, 1],
            ["t", "JY2", "CB-2", "", "", "", 1, 1, 1],
            ["t", "JY3", "CB 003", "含空格编号", "", "", 1, 1, 1],
            ["t", "JY4", "CB-4", "正常货品", "", "", 1, 1, 1],
        ])
        report = sales_import.import_items(data, base_dir=self.base)
        self.assertEqual(report["itemCount"], 1)
        self.assertEqual(report["created"], 1)
        self.assertEqual(report["skippedCount"], 3)
        reasons = " ".join(item["reason"] for item in report["skipped"])
        self.assertIn("编号为空", reasons)
        self.assertIn("名称为空", reasons)
        self.assertIn("字母、数字", reasons)

    def test_reports_same_name_on_different_codes(self):
        data = build_workbook([
            ["t", "JY1", "C-1", "同名货品", "", "", 1, 1, 1],
            ["t", "JY2", "C-2", "同名货品", "", "", 1, 1, 1],
        ])
        report = sales_import.import_items(data, base_dir=self.base)
        self.assertEqual(report["created"], 2)
        self.assertEqual(len(report["conflicts"]), 1)
        self.assertEqual(sorted(report["conflicts"][0]["codes"]), ["C-1", "C-2"])

    def test_missing_required_columns_rejected(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["订单编号", "数量"])
        sheet.append(["JY1", 3])
        buffer = BytesIO()
        workbook.save(buffer)
        with self.assertRaises(ValueError) as ctx:
            sales_import.import_items(buffer.getvalue(), base_dir=self.base)
        self.assertIn("缺少", str(ctx.exception))

    def test_header_lookup_ignores_column_order(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["金额", "货品名称", "数量", "货品编号"])
        sheet.append([44.95, "乱序表头货品", 3, "CB-7"])
        buffer = BytesIO()
        workbook.save(buffer)
        report = sales_import.import_items(buffer.getvalue(), base_dir=self.base)
        self.assertEqual(report["created"], 1)
        self.assertEqual(items.list_items(base_dir=self.base)[0]["name"], "乱序表头货品")


if __name__ == "__main__":
    unittest.main()
