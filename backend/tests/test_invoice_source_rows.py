import hashlib
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from openpyxl import Workbook
from app.modules.treasury import invoice_source_rows as source


class InvoiceSourceRowsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        workbook=Workbook(); sheet=workbook.active; sheet.title='信息汇总表'; sheet.append(list(source.FIELDS))
        def row(no, number, name):
            values={key:'' for key in source.FIELDS}
            values.update({'序号':no,'数电发票号码':number,'开票日期':'2025-01-10 12:00:00','货物或应税劳务名称':name,'税率':'13%','金额':'12.34','备注':'原始备注'})
            return [values[key] for key in source.FIELDS]
        sheet.append(row(1,'number-a','商品甲')); sheet.append(row(2,'number-a','商品乙')); sheet.append(row(3,'number-unmatched','商品丙'))
        bio=BytesIO(); workbook.save(bio); data=bio.getvalue(); digest=hashlib.sha256(data).hexdigest()
        self.batch={'id':'input-'+digest,'direction':'input','sha256':digest,'filename':'源文件.xlsx', 'records':[{'row':2,'code':'','number':'number-a'}]}
        obj=Path(self.tmp.name)/'originals'/'invoices'/digest[:2]/(digest+'.xlsx'); obj.parent.mkdir(parents=True); obj.write_bytes(data)
        self.obj=obj
        self.patches=[patch.object(source,'DATA_ROOT',Path(self.tmp.name)),patch.object(source,'list_batches',return_value=[self.batch])]
        for item in self.patches: item.start(); self.addCleanup(item.stop)

    def test_all_27_fields_and_shared_invoice_mapping(self):
        before=self.obj.read_bytes(); rows=source.source_rows('input')
        self.assertEqual(len(rows),3)
        self.assertEqual(tuple(rows[0]['fields']), source.FIELDS)
        self.assertEqual(rows[0]['fields']['备注'],'原始备注')
        self.assertEqual(rows[1]['fields']['货物或应税劳务名称'],'商品乙')
        self.assertEqual([r['invoice_row'] for r in rows],[2,2,None])
        self.assertEqual([r['source_row'] for r in rows],[2,3,4])
        self.assertEqual(self.obj.read_bytes(),before)

    def test_ambiguous_matching_is_not_silently_assigned(self):
        self.batch['records'].append({'row':3,'code':'','number':'number-a'})
        self.assertIsNone(source.source_rows('input')[0]['invoice_row'])

    def test_tampered_original_rejected(self):
        self.obj.write_bytes(b'changed')
        with self.assertRaises(ValueError): source.source_rows('input')

    def test_invalid_direction_rejected(self):
        with self.assertRaises(ValueError): source.source_rows('other')

if __name__ == '__main__': unittest.main()
