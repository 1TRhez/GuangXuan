"""Offline update UI lifecycle tests; fake Tk avoids opening a real desktop."""
import importlib.util
import json
from pathlib import Path
import queue
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch


class UpdateUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core=types.ModuleType('updater')
        version=types.ModuleType('version')
        version.VERSION='2.3.0'
        library=types.ModuleType('library')
        tkinter=types.ModuleType('tkinter')
        tkinter.filedialog=Mock()
        tkinter.messagebox=Mock()
        tkinter.ttk=Mock()
        cls.dialogs=tkinter.messagebox
        modules={'updater':cls.core,'version':version,'library':library,
                 'collections_gx':types.ModuleType('collections_gx'), 'tkinter':tkinter}
        spec=importlib.util.spec_from_file_location('desktop_update_test',Path(__file__).resolve().parents[1]/'app'/'desktop.py')
        cls.module=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,modules):spec.loader.exec_module(cls.module)

    def setUp(self):
        self.ui=self.module.Desktop.__new__(self.module.Desktop)
        self.ui.root=Mock()
        self.ui.closing=False
        self.ui.update_busy=False
        self.ui.update_release=None
        self.ui.update_ready=None
        self.ui.pending_update=None
        self.ui.update_events=queue.Queue()
        self.ui.update_label=Mock()
        self.ui.update_button=Mock()
        self.ui.session=None
        self.dialogs.reset_mock()

    def test_queue_drives_ui_without_worker_tk_access(self):
        self.ui.update_busy=True
        release={'available':True,'latest':'2.4.0'}
        self.ui.update_events.put(('checked',release))
        self.ui.poll_updates()
        self.assertIs(self.ui.update_release,release)
        self.assertFalse(self.ui.update_busy)
        self.assertIn('2.4.0',self.ui.update_text)
        self.ui.root.after.assert_called_once_with(150,self.ui.poll_updates)
        self.dialogs.showerror.assert_not_called()

    def test_failures_are_quiet_and_retryable(self):
        self.ui.update_busy=True
        self.ui.update_events.put(('error','检查失败，可点击重试'))
        self.ui.poll_updates()
        self.assertFalse(self.ui.update_busy)
        self.ui.update_button.configure.assert_called_with(text='检查更新',state='normal')
        self.dialogs.showerror.assert_not_called()

    def test_cancel_install_keeps_current_session(self):
        self.ui.update_ready=Path('new/光选.exe')
        self.dialogs.askokcancel.return_value=False
        self.ui.quit=Mock()
        self.ui.install_update()
        self.ui.quit.assert_not_called()
        self.assertIsNone(self.ui.pending_update)

    def test_confirm_install_uses_safe_quit(self):
        self.ui.update_ready=Path('new/光选.exe')
        self.dialogs.askokcancel.return_value=True
        self.ui.quit=Mock()
        self.ui.install_update()
        self.ui.quit.assert_called_once_with(confirmed=True)
        self.assertEqual(self.ui.pending_update,self.ui.update_ready)

    def test_download_disables_repeat_action(self):
        self.ui.update_busy=True
        self.ui.check_update=Mock()
        self.ui.update_action()
        self.ui.check_update.assert_not_called()
        self.dialogs.askokcancel.assert_not_called()

    def test_prepare_uses_install_root_and_only_queues_worker_result(self):
        self.ui.update_release={'available':True,'latest':'2.4.0'}
        self.dialogs.askokcancel.return_value=True
        self.module.L.BASE=Path('install/app')
        queued=[]
        class Thread:
            def __init__(self,**kwargs):queued.append(kwargs['target'])
            def start(self):pass
        self.core.prepare=Mock(return_value=Path('new/光选.exe'))
        with patch.object(self.module.threading,'Thread',Thread):self.ui.update_action()
        self.assertTrue(self.ui.update_busy)
        self.ui.update_label.reset_mock()
        self.ui.update_button.reset_mock()
        queued[0]()
        self.core.prepare.assert_called_once()
        self.assertEqual(self.core.prepare.call_args.args[1],Path('install'))
        self.ui.update_label.configure.assert_not_called()
        self.ui.update_button.configure.assert_not_called()
        self.ui.poll_updates()
        self.assertEqual(self.ui.update_ready,Path('new/光选.exe'))
        self.ui.root.destroy.assert_not_called()

    def test_quit_while_preparing_does_not_destroy_session(self):
        self.ui.update_busy=True
        self.ui.root.grab_current.return_value=None
        self.ui.quit()
        self.ui.root.destroy.assert_not_called()
        self.assertFalse(self.ui.closing)

    def test_update_settings_are_separate(self):
        with tempfile.TemporaryDirectory() as directory:
            self.ui.update_settings=Path(directory)/'update-settings.json'
            gallery=Path(directory)/'settings.json'
            gallery.write_text('{"source":"keep"}',encoding='utf8')
            self.ui.auto_update=Mock()
            self.ui.auto_update.get.return_value=False
            self.ui.save_update_settings()
            self.assertEqual(json.loads(self.ui.update_settings.read_text('utf8')),{'auto_check':False})
            self.assertEqual(gallery.read_text('utf8'),'{"source":"keep"}')


if __name__=='__main__':unittest.main()
