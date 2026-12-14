import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from ultimate import backends, model_catalog
from ultimate.app import App

class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        cls.application=QApplication.instance() or QApplication([])

    def test_incomplete_files_not_downloaded_and_registration(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); entry={'relpath':'music/model.ckpt','config_relpath':'music/config.yaml','auxiliary_relpaths':['music/extra.bin'],'size_bytes':4}
            (root/'music').mkdir(); (root/'music/model.ckpt').write_bytes(b'1234'); (root/'music/config.yaml').write_text('config')
            self.assertFalse(model_catalog.is_downloaded(entry,root))
            (root/'music/extra.bin').write_bytes(b'extra')
            self.assertTrue(model_catalog.is_downloaded(entry,root))
            (root/'music/model.ckpt').write_bytes(b'12')
            self.assertFalse(model_catalog.is_downloaded(entry,root))
            user={'source':'user','model_path':str(root/'music/model.ckpt'),'config_path':str(root/'music/config.yaml')}
            self.assertTrue(model_catalog.is_downloaded(user,root))
            (root/'music/config.yaml').unlink(); self.assertFalse(model_catalog.is_downloaded(user,root))

    def test_offline_cache_separate_lists_and_selection(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends,'ROOT',Path(folder)):
            root=Path(folder); modelroot=root/'models'; modelroot.mkdir()
            (modelroot/'ready.ckpt').write_bytes(b'weights'); (modelroot/'ready.yaml').write_text('config')
            data={'model_root':str(modelroot),'models':[{'name':'ready','relpath':'ready.ckpt','config_relpath':'ready.yaml','target_stem':'piano/vocals','model_type':'test'}, {'name':'missing','relpath':'missing.ckpt','target_stem':'bass','model_type':'test'}]}
            cache=root/'data'/'pymss-catalog.json'; model_catalog.save_cache(cache,data)
            with patch.dict('os.environ',{'PYMSS_MODEL_DIR':str(modelroot)}):
                window=App(); self.assertTrue(window.catalog_requested)
                window.navigate(1)
                self.assertFalse(window.busy)
                self.assertEqual(window.catalog_tables[0].rowCount(),1)
                self.assertEqual(window.catalog_tables[1].rowCount(),1)
                window.catalog_tabs.setCurrentIndex(0); window.catalog_tables[0].selectRow(0)
                self.assertEqual(window.selected_model_name(),'ready')
                self.assertEqual([x.text() for x in window.stem_checks],['piano','vocals'])
                self.assertFalse(window.download_button.isEnabled())
                window.stem_checks[1].setChecked(False)
                window.catalog_tabs.setCurrentIndex(1); window.catalog_tables[1].selectRow(0)
                self.assertTrue(window.download_button.isEnabled())
                window.catalog_tabs.setCurrentIndex(0)
                self.assertEqual([x.isChecked() for x in window.stem_checks],[True,False])
                window.catalog_tabs.setCurrentIndex(1)
                (modelroot/'missing.ckpt').write_bytes(b'weights')
                window.task_done('Finished: Downloading missing')
                self.assertEqual(window.catalog_tables[0].rowCount(),2)
                self.assertEqual(window.selected_model_name(),'missing')
                window.search.setText('missing')
                self.assertEqual(window.catalog_tables[0].rowCount(),1)
                self.assertEqual(window.catalog_tables[1].rowCount(),0)
                window.close()
                window=App(); window.catalog_tabs.setCurrentIndex(0); window.catalog_tables[0].selectRow(0)
                self.assertEqual([x.isChecked() for x in window.stem_checks],[True,False])
                window.close()
            self.assertEqual(model_catalog.load_cache(cache),data)

    def test_invalid_cache_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'cache.json'; path.write_text('{')
            self.assertIsNone(model_catalog.load_cache(path))

if __name__ == '__main__': unittest.main()
