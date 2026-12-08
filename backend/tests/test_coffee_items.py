import tempfile
import unittest
from pathlib import Path

from app.modules.coffee import items


class CoffeeItemsTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.base = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def test_create_normalizes_and_defaults(self):
        record = items.create_item(
            {"code": "  CB-001 ", "name": " 冷萃咖啡液 ", "uom": ""}, base_dir=self.base
        )
        self.assertEqual(record["code"], "CB-001")
        self.assertEqual(record["name"], "冷萃咖啡液")
        self.assertEqual(record["uom"], "盒")
        self.assertEqual(record["status"], items.STATUS_ACTIVE)
        self.assertEqual(record["category"], "")
        self.assertTrue(record["id"])

    def test_required_fields_rejected(self):
        with self.assertRaises(ValueError):
            items.create_item({"code": "", "name": "无编号"}, base_dir=self.base)
        with self.assertRaises(ValueError):
            items.create_item({"code": "CB-002", "name": "  "}, base_dir=self.base)

    def test_code_charset_restricted(self):
        for bad in ["CB 001", "咖啡-001", "CB@001", "C" * 41]:
            with self.assertRaises(ValueError):
                items.create_item({"code": bad, "name": "测试"}, base_dir=self.base)

    def test_duplicate_code_is_case_insensitive(self):
        items.create_item({"code": "CB-003", "name": "原味"}, base_dir=self.base)
        with self.assertRaises(ValueError) as ctx:
            items.create_item({"code": "cb-003", "name": "重复"}, base_dir=self.base)
        self.assertIn("已存在", str(ctx.exception))

    def test_update_keeps_identity_and_allows_own_code(self):
        created = items.create_item({"code": "CB-004", "name": "原味"}, base_dir=self.base)
        updated = items.update_item(
            created["id"], {"code": "CB-004", "name": "原味 250ml", "spec": "250ml"}, base_dir=self.base
        )
        self.assertEqual(updated["id"], created["id"])
        self.assertEqual(updated["created_at"], created["created_at"])
        self.assertEqual(updated["name"], "原味 250ml")
        self.assertEqual(updated["spec"], "250ml")

    def test_update_rejects_conflicting_code(self):
        first = items.create_item({"code": "CB-005", "name": "A"}, base_dir=self.base)
        items.create_item({"code": "CB-006", "name": "B"}, base_dir=self.base)
        with self.assertRaises(ValueError):
            items.update_item(first["id"], {"code": "CB-006", "name": "A"}, base_dir=self.base)

    def test_update_missing_record(self):
        with self.assertRaises(LookupError):
            items.update_item("no-such-id", {"code": "CB-007", "name": "X"}, base_dir=self.base)

    def test_status_toggle_keeps_record(self):
        created = items.create_item({"code": "CB-008", "name": "试喝装"}, base_dir=self.base)
        stopped = items.set_status(created["id"], items.STATUS_INACTIVE, base_dir=self.base)
        self.assertEqual(stopped["status"], items.STATUS_INACTIVE)
        self.assertEqual(len(items.list_items(base_dir=self.base)), 1)
        with self.assertRaises(ValueError):
            items.set_status(created["id"], "deleted", base_dir=self.base)
        with self.assertRaises(LookupError):
            items.set_status("no-such-id", items.STATUS_ACTIVE, base_dir=self.base)

    def test_list_filters_and_sorts(self):
        items.create_item({"code": "CB-010", "name": "美式", "category": "咖啡液"}, base_dir=self.base)
        items.create_item({"code": "CB-009", "name": "拿铁", "category": "咖啡液"}, base_dir=self.base)
        stopped = items.create_item({"code": "CB-011", "name": "赠品"}, base_dir=self.base)
        items.set_status(stopped["id"], items.STATUS_INACTIVE, base_dir=self.base)

        self.assertEqual([i["code"] for i in items.list_items(base_dir=self.base)], ["CB-009", "CB-010", "CB-011"])
        self.assertEqual([i["code"] for i in items.list_items(status="inactive", base_dir=self.base)], ["CB-011"])
        self.assertEqual([i["code"] for i in items.list_items(query="拿铁", base_dir=self.base)], ["CB-009"])
        self.assertEqual([i["code"] for i in items.list_items(query="咖啡液", base_dir=self.base)], ["CB-009", "CB-010"])
        with self.assertRaises(ValueError):
            items.list_items(status="deleted", base_dir=self.base)

    def test_records_persist_one_file_per_item(self):
        items.create_item({"code": "CB-012", "name": "挂耳"}, base_dir=self.base)
        items.create_item({"code": "CB-013", "name": "冻干"}, base_dir=self.base)
        self.assertEqual(len(list(self.base.glob("*.json"))), 2)
        self.assertEqual(list(self.base.glob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
