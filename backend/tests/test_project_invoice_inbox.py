import tempfile
import unittest
from pathlib import Path
from io import BytesIO
from openpyxl import Workbook
from app.modules.treasury import invoice_import
from unittest.mock import patch

from app.modules.foundation import entities, projects
from app.modules.projects import invoice_inbox as service
from app.modules.treasury import invoice_enrichment

class InboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        for target, attr, value in [
            (entities,"ENTITY_DIR",root/"entities"), (projects,"PROJECT_DIR",root/"projects"),
            (service,"ROOT",root/"inbox")
        ]:
            p=patch.object(target,attr,value);p.start();self.addCleanup(p.stop)
        self.entity=entities.create_entity("A","本公司")
        self.project=projects.create_project("公立医院高质量发展","exhibition",self.entity["id"],"ZH-20261208-01")
        self.other=projects.create_project("咖啡","coffee",self.entity["id"],"C01")
        self.record={"number":"123456", "code":"", "date":"2026-12-08", "seller":"供应商", "buyer":"本公司", "net":"100", "tax":"6", "total":"106"}
    def assign(self, project=None, batch=None, direction="input"):
        batch=batch or direction+"-"+"a"*64
        with patch.object(invoice_enrichment,"get_record",return_value=({"direction":direction,"filename":"example.xlsx"},self.record)), patch.object(invoice_enrichment,"preview",return_value={"record":self.record}):
            return service.confirm(batch,2,(project or self.project)["id"])
    def test_confirm_idempotent_and_project_isolated(self):
        result=self.assign()
        self.assertEqual(self.assign(),result)
        self.assertEqual(service.inbox(self.other["id"])["invoices"],[])
        self.assertEqual(service.inbox(self.project["id"])["invoices"][0]["gross"],"106.00")
        self.assertEqual(result["posting_status"],"not_posted")
        with self.assertRaises(ValueError): self.assign(self.other)
        with self.assertRaises(ValueError): self.assign(batch="input-"+"b"*64)
    def test_output_and_entity_validation(self):
        with self.assertRaises(ValueError): self.assign(direction="output")
        self.record.update(seller="本公司",buyer="客户")
        self.assertEqual(self.assign(direction="output")["direction"],"output")
    def test_bad_amount(self):
        self.record["total"]="107"
        with self.assertRaises(ValueError): self.assign()
        self.assertEqual(service.confirmations(),{})
    def allocate(self, shares, revision=0, reason="", batch=None, direction="input"):
        with patch.object(invoice_enrichment,"get_record",return_value=({"direction":direction,"filename":"example.xlsx"},self.record)), patch.object(invoice_enrichment,"preview",return_value={"record":self.record}):
            return service.allocate(batch or direction+"-"+"a"*64,2,shares,revision,reason)
    def test_split_and_correction_and_revoke(self):
        shares=[{"project_id":self.project["id"],"net":"40","tax":"2.4"},{"project_id":self.other["id"],"net":"60","tax":"3.6"}]
        state=self.allocate(shares)
        self.assertEqual(state["revision"],1)
        self.assertEqual(len(state["allocations"]),2)
        self.assertEqual(service.inbox(self.project["id"])["invoices"][0]["gross"],"42.40")
        self.assertEqual(service.inbox(self.other["id"])["invoices"][0]["gross"],"63.60")
        with self.assertRaises(ValueError): self.allocate(shares,batch="input-"+"b"*64)
        with self.assertRaises(ValueError): self.allocate(shares,1)
        with self.assertRaises(ValueError): self.allocate(shares,0,"stale")
        whole=[{"project_id":self.other["id"],"net":"100","tax":"6"}]
        revised=self.allocate(whole,1,"重新分配")
        self.assertEqual(revised["revision"],2)
        self.assertEqual(service.inbox(self.project["id"])["invoices"],[])
        self.assertEqual(service.inbox(self.other["id"])["invoices"][0]["item_id"],None)
        revoked=self.allocate([],2,"撤回")
        self.assertEqual(revoked["allocations"],[])
        self.assertEqual(service.inbox(self.other["id"])["invoices"],[])
        self.assertEqual(len(service.history("input-"+"a"*64,2)),3)
        self.assertEqual(self.allocate(whole,3,"重新确认")["revision"],4)
    def test_split_invalid_and_legacy_upgrade(self):
        wrong=[{"project_id":self.project["id"],"net":"90","tax":"6"}]
        with self.assertRaises(ValueError): self.allocate(wrong)
        other_entity=entities.create_entity("B","其他公司")
        outsider=projects.create_project("其他","coffee",other_entity["id"],"C02")
        with self.assertRaises(ValueError): self.allocate([{"project_id":self.project["id"],"net":"50","tax":"3"},{"project_id":outsider["id"],"net":"50","tax":"3"}])
        self.assign()
        whole=[{"project_id":self.other["id"],"net":"100","tax":"6"}]
        self.assertEqual(self.allocate(whole,1,"更正")["revision"],2)
        self.assertEqual(service.inbox(self.project["id"])["invoices"],[])
        self.assertEqual(len(service.history("input-"+"a"*64,2)),2)
        with self.assertRaises(ValueError): self.assign()
    def test_output_red_invoice_split(self):
        self.record.update(seller="本公司",buyer="客户",net="-100",tax="-6",total="-106")
        shares=[{"project_id":self.project["id"],"net":"-40","tax":"-2.4"},{"project_id":self.other["id"],"net":"-60","tax":"-3.6"}]
        self.assertEqual(self.allocate(shares,direction="output")["allocations"][0]["gross"],"-42.40")
        self.assertEqual(service.inbox(self.other["id"])["invoices"][0]["direction"],"output")
    def test_real_workbook_archive_and_confirmation(self):
        wb=Workbook()
        base=wb.active; base.title="发票基础信息"
        base.append(["发票号码","数电发票号码","开票日期","金额","税额","价税合计","是否正数发票","销方名称","购买方名称","发票代码"])
        base.append(["","123456","2026-12-08",100,6,106,"是","供应商","本公司",""])
        detail=wb.create_sheet("信息汇总表")
        detail.append(["数电发票号码","货物或应税劳务名称","金额","税额"])
        detail.append(["123456","会议服务",100,6])
        data=BytesIO();wb.save(data)
        root=Path(self.tmp.name)
        with patch.object(invoice_import,"DATA_ROOT",root), patch.object(invoice_enrichment,"DATA_ROOT",root):
            result=invoice_import.import_invoice(data.getvalue(),"example.xlsx","input")
            allocation=service.confirm(result["id"],2,self.project["id"])
            self.assertEqual(allocation["number"],"123456")
            file=root/"originals"/"invoices"/result["sha256"][:2]/(result["sha256"]+".xlsx")
            self.assertEqual(file.read_bytes(),data.getvalue())
            file.write_bytes(b"tampered")
            with self.assertRaises(ValueError): service.confirm(result["id"],2,self.project["id"])
    def test_project_owns_classification(self):
        allocation=self.assign()
        item=service.create_item(self.project["id"],"会议场地")
        other_item=service.create_item(self.other["id"],"采购")
        with self.assertRaises(ValueError): service.classify(self.project["id"],allocation["id"],other_item["id"])
        with self.assertRaises(ValueError): service.classify(self.other["id"],allocation["id"],other_item["id"])
        service.classify(self.project["id"],allocation["id"],item["id"])
        self.assertEqual(service.inbox(self.project["id"])["invoices"][0]["item_id"],item["id"])
        service.classify(self.project["id"],allocation["id"],None)
        self.assertEqual(len(service.read_all("item-events")),2)
        self.assertEqual(service.confirmations()[allocation["batch_id"]+":2"],allocation)

if __name__=="__main__": unittest.main()
