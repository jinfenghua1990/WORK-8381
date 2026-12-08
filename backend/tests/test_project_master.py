import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app.modules.foundation import entities, projects
from app.modules.treasury import invoice_enrichment
from app.modules.foundation.router import projects as filter_projects
from fastapi import HTTPException


class ProjectMasterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name)
        self.patches=[patch.object(entities,'ENTITY_DIR',root/'entities'),patch.object(projects,'PROJECT_DIR',root/'projects')]
        for item in self.patches: item.start()
        self.addCleanup(self.tmp.cleanup)
        for item in self.patches: self.addCleanup(item.stop)

    def test_entity_and_project_persist_with_business(self):
        entity=entities.create_entity('ent-001','实际主体')
        project=projects.create_project('上海项目','exhibition',entity['id'],'prj-001')
        self.assertEqual((project['entity_id'],project['code'],project['business_line_id']), (entity['id'],'PRJ-001','EXHIBITION'))
        self.assertEqual(projects.list_projects()[0],project)

    def test_project_code_is_unique_across_businesses_and_entities(self):
        a=entities.create_entity('a','主体一'); b=entities.create_entity('b','主体二')
        projects.create_project('项目一','coffee',a['id'],'same')
        with self.assertRaises(ValueError): projects.create_project('项目二','exhibition',b['id'],'SAME')

    def test_project_requires_valid_entity_and_code(self):
        for entity,code in [('', 'ok'),('unknown','ok'),('unknown','../../x')]:
            with self.assertRaises(ValueError): projects.create_project('项目','coffee',entity,code)
        self.assertEqual(projects.list_projects(),[])

    def test_business_filter(self):
        entity=entities.create_entity('a','主体')
        coffee=projects.create_project('咖啡项目','coffee',entity['id'],'c1')
        projects.create_project('展会项目','exhibition',entity['id'],'e1')
        self.assertEqual(filter_projects('COFFEE'),[coffee])
        with self.assertRaises(HTTPException): filter_projects('UNKNOWN')

    def test_business_line_allows_common_but_rejects_unknown(self):
        entity=entities.create_entity('a','主体')
        self.assertEqual(projects.create_project('公用','common',entity['id'],'x')['business_line_id'],'COMMON')
        with self.assertRaises(ValueError): projects.create_project('错误','invalid',entity['id'],'y')

    def test_entity_duplicate_and_invalid_codes_rejected(self):
        entities.create_entity('a','主体')
        with self.assertRaises(ValueError): entities.create_entity('A','另一个主体')
        with self.assertRaises(ValueError): entities.create_entity('../x','主体')

    def test_invoice_draft_business_validation_and_source_untouched(self):
        entity=entities.create_entity('a','主体')
        project=projects.create_project('项目','coffee',entity['id'],'c1')
        batch_id='input-'+'a'*64
        directory=Path(self.tmp.name)/'annotations'
        with patch.object(invoice_enrichment,'ANNOTATIONS',directory), patch.object(invoice_enrichment,'get_record',return_value=({},{})):
            with self.assertRaises(ValueError): invoice_enrichment.save_project(batch_id,2,project['id'],'EXHIBITION')
            self.assertFalse(directory.exists())
            self.assertEqual(invoice_enrichment.save_project(batch_id,2,project['id'],'COFFEE'),project['id'])
            self.assertEqual(invoice_enrichment.list_projects()[batch_id+':2'], project['id'])
            self.assertEqual(invoice_enrichment.save_project(batch_id,2,'',None),'')

if __name__ == '__main__': unittest.main()
