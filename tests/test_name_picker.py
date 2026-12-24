"""回归测试。使用临时名单、离屏 Qt 和模拟的 Windows 接口。"""
import ctypes
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QEvent, QPoint, QRect, Qt, QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QAction, QApplication, QMenu

# 在非 Windows 环境只替换导入时用到的系统接口，保留真实的 Qt 控件和信号。
if sys.platform == "win32":
    import name_picker as picker
else:
    with patch.dict(sys.modules, {"winreg": MagicMock()}), \
            patch.object(ctypes, "windll", create=True):
        import name_picker as picker


class PickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name, "names.txt")
        self.write(["甲", "乙", "丙"])
        for replacement in (
            patch.object(picker, "app_dir", return_value=tmp.name),
            patch.object(picker, "CONFIG_PATH", str(self.path.with_suffix(".json"))),
            patch.object(picker, "keep_topmost"),
            patch.object(picker, "winreg", MagicMock()),
        ):
            replacement.start()
            self.addCleanup(replacement.stop)
        picker.init_ui_scale(1)

    def write(self, names):
        self.path.write_text("\n".join(names), encoding="utf-8")

    def test_sample_roster(self):
        self.path.unlink()
        names = picker.read_names_from_file(self.path)
        self.assertEqual(len(set(names)), 10)
        self.assertTrue(picker.is_sample_roster(self.path))
        self.write(["小明", "李华", "张四", "小五"])
        self.assertTrue(picker.is_sample_roster(self.path))
        self.write(names + ["自定义"])
        self.assertFalse(picker.is_sample_roster(self.path))
        self.path.write_bytes(b"\xff")
        self.assertFalse(picker.is_sample_roster(self.path))

    def window(self):
        window = picker.FloatingWindow()
        self.addCleanup(self.dispose, window)
        window.show()
        return window

    def dispose(self, window):
        window.close()
        window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_result_position_until_closed(self):
        w = self.window()
        w.show_random_name()
        dialog = w.name_dialog
        center = QApplication.primaryScreen().availableGeometry().center()
        self.assertEqual(dialog.geometry().center(), center)
        dialog.move(42, 53)
        dragged = dialog.pos()
        w.stop_animation()
        self.assertEqual(dialog.pos(), dragged)
        w.show_random_name()
        w.stop_animation()
        self.assertEqual(dialog.pos(), dragged)
        dialog.close()
        w.show_random_name()
        self.assertEqual(dialog.geometry().center(), center)

    def test_ball_background_and_icon(self):
        w = self.window()
        image = w.grab().toImage()
        self.assertEqual(image.pixelColor(6, image.height() // 2).getRgb(), (0, 0, 0, 153))
        self.assertEqual(w.windowOpacity(), 1.0)
        icon = picker.QIcon(str(Path(picker.__file__).with_name("picker.ico")))
        self.assertFalse(icon.pixmap(32, 32).isNull())

    def test_one_slot_per_line_including_duplicates(self):
        names = ["甲", "甲", "乙", "丙"]
        self.write(names)
        w = self.window()
        for _ in range(100):
            self.assertCountEqual([w.get_next_name() for _ in names], names)

    def test_restart_keeps_only_confirmed_results(self):
        w = self.window()
        w.show_random_name()
        w.stop_animation()
        first = w.name_dialog.name_label.text()
        w.show_random_name()
        w.name_dialog.close()
        w.close()
        saved = json.loads(Path(w.progress_path).read_text(encoding="utf-8"))
        self.assertEqual(saved, [first])
        restored = self.window()
        self.assertEqual(restored.current_index, 1)
        self.assertCountEqual([restored.get_next_name() for _ in range(2)],
                              set(w.names) - {first})

    def test_restart_after_edits_and_empty_roster(self):
        w = self.window()
        first = w.get_next_name()
        w.close()
        self.write([])
        empty = self.window()
        self.assertEqual(empty.get_next_name(), "名单为空")
        empty.close()
        self.write([first, first, "丁"])
        restored = self.window()
        self.assertCountEqual([restored.get_next_name() for _ in range(2)], [first, "丁"])

    def test_boundary_after_restart_and_cancel(self):
        w = self.window()
        last = [w.get_next_name() for _ in w.names][-1]
        w.close()
        self.write([last, last] + sorted(set(w.names) - {last}))
        # 新增的同名名额仍属于上一轮。
        restored = self.window()
        self.assertEqual(restored.get_next_name(), last)
        restored.close()
        w = self.window()
        with patch.object(picker.random, "shuffle"):  # 强制上一轮末位排在开头
            w.show_random_name()
            w.name_dialog.close()
            self.assertEqual(self.window().current_index, 4)
            new_round = [w.get_next_name() for _ in w.names]
        self.assertNotEqual(new_round[0], last)
        self.assertCountEqual(new_round, w.names)

    def test_only_one_distinct_name_can_repeat(self):
        for names in (["甲"], ["甲", "甲"]):
            self.write(names)
            w = self.window()
            self.assertEqual([w.get_next_name() for _ in range(5)], ["甲"] * 5)
            w.close()

    def test_damaged_progress_recovers(self):
        for invalid in ("{", "{}", '["甲", 3]', '["  "]'):
            with self.subTest(data=invalid):
                self.path.with_name("progress.json").write_text(invalid, encoding="utf-8")
                w = self.window()
                self.assertIn("无法读取点名进度", w.warning)
                self.assertEqual(w.current_index, 0)
                self.assertIn(w.get_next_name(), w.names)
                self.assertFalse(w.warning)
                w.close()

    def test_save_failure_warns_and_retries(self):
        w = self.window()
        first = w.get_next_name()
        path = w.progress_path
        w.progress_path = str(self.path.parent / "missing" / "progress.json")
        second = w.get_next_name()
        self.assertIn("进度保存失败", w.warning)
        self.assertEqual(picker.load_progress(path)[0], [first])
        w.progress_path = path
        third = w.get_next_name()
        self.assertFalse(w.warning)
        self.assertEqual(picker.load_progress(path)[0], [first, second, third])

    def test_live_roster_warning_clears_after_edit(self):
        self.write(["  甲 ", "甲", "", "乙"])
        w = self.window()
        dlg = picker.SettingsDialog(w.names_path, w)
        self.assertIn("甲（2 次）", dlg.warning_label.text())
        self.assertEqual(w.label.text(), "点名")
        self.assertTrue(w.toolTip())
        self.assertEqual(w.names, ["甲", "甲", "乙"])
        self.write(["  ", "\t"])
        w.on_names_timer()
        self.assertIn("名单为空", dlg.warning_label.text())
        self.write(["甲", "乙"])
        w.on_names_timer()
        self.assertTrue(dlg.warning_label.isHidden())
        self.assertEqual(w.label.text(), "点名")
        self.assertFalse(w.toolTip())
        self.path.write_bytes(b"\xff")
        w.on_names_timer()
        self.assertIn("读取失败", dlg.warning_label.text())
        self.assertEqual(w.names, ["甲", "乙"])
        self.path.unlink()
        w.on_names_timer()
        self.assertIn("找不到名单", w.warning)
        self.write(["甲", "乙", "丙"])
        w.on_names_timer()
        self.assertFalse(w.warning)

    def test_cancel_before_final_frame_keeps_next_name(self):
        w = self.window()
        first = w.shuffled_names[0]
        for action in ("close", "escape", "confirm"):
            with self.subTest(action=action):
                w.show_random_name()
                dialog = w.name_dialog
                w.update_animation()
                if action == "escape":
                    QTest.keyClick(dialog, Qt.Key_Escape)
                else:
                    button = dialog.close_btn if action == "close" else dialog.confirm_btn
                    QTest.mouseClick(button, Qt.LeftButton)
                self.assertFalse(w.animation_timer.isActive())
                self.assertFalse(w.animation_running)
                w.update_animation()  # 迟到的计时器信号
                self.assertEqual(w.current_index, 0)
        w.show_random_name()
        for _ in range(10):
            w.update_animation()
        w.stop_animation()  # 重复结束不能多消耗一个名额
        self.assertEqual(dialog.name_label.text(), first)
        self.assertEqual(w.current_index, 1)

    def test_no_mid_animation_shuffle(self):
        w = self.window()
        first = w.shuffled_names[0]
        w.show_random_name()
        self.write(["甲", "乙", "丙", "丁"])
        w.sync_names()
        w.show_random_name()
        w.stop_animation()
        self.assertEqual(w.name_dialog.name_label.text(), first)
        w.on_names_timer()
        self.assertCountEqual(w.shuffled_names[w.current_index:], set(w.names) - {first})

    def test_temporary_removal_and_empty_file_preserve_progress(self):
        w = self.window()
        first = w.get_next_name()
        rest = set(w.names) - {first}
        self.write(list(rest))
        w.on_names_timer()
        self.write([])
        w.on_names_timer()
        self.assertEqual(w.get_next_name(), "名单为空")
        self.write(["甲", "乙", "丙", "丁", first])
        w.on_names_timer()
        self.assertCountEqual([w.get_next_name() for _ in range(4)], [*rest, "丁", first])
        self.assertCountEqual([w.get_next_name() for _ in w.names], w.names)

    def test_cancelled_rollover_preserves_previous_draws_on_restore(self):
        w = self.window()
        original = w.names.copy()
        first = w.get_next_name()
        self.write([first])
        w.show_random_name()  # 临时名单中没有未点过的人
        w.name_dialog.close()
        self.write(original)
        w.sync_names()
        self.assertCountEqual([w.get_next_name(), w.get_next_name()], set(original) - {first})

    def test_retry_after_rollover_cancellation_uses_same_order(self):
        w = self.window()
        for _ in w.names:
            w.get_next_name()
        with patch.object(picker.random, "shuffle", wraps=picker.random.shuffle) as shuffle:
            w.show_random_name()
            w.name_dialog.close()
            w.show_random_name()
            w.stop_animation()
            shuffle.assert_called_once()
        self.assertEqual(w.current_index, 1)
        self.assertCountEqual([w.name_dialog.name_label.text(), w.get_next_name(),
                               w.get_next_name()], w.names)

    def test_locked_file_at_start_retries_without_edit(self):
        with patch("builtins.open", side_effect=PermissionError):
            w = self.window()
        self.assertIsNone(w.names_stamp)
        w.on_names_timer()
        self.assertEqual(w.names, ["甲", "乙", "丙"])

    def test_creation_failure_can_recover(self):
        self.path.unlink()
        with patch.object(picker, "create_names_file", side_effect=PermissionError):
            w = self.window()
        self.assertEqual(w.get_next_name(), "名单读取失败")
        w.on_names_timer()
        self.assertTrue(self.path.is_file())
        self.assertTrue(w.names)

    def test_saved_phrases_keep_spacing_and_file_format(self):
        w = self.window()
        for encoding in ("utf-8", "utf-8-sig", "gbk"):
            with self.subTest(encoding=encoding):
                self.path.write_bytes("  apple \r\n  \n\tlook  up　\r\n　中文  短语 ".encode(encoding))
                w.on_names_timer()
                self.assertEqual(w.names, ["apple", "look  up", "中文  短语"])
                self.assertEqual(self.path.read_bytes(), "apple\r\n\nlook  up\r\n中文  短语".encode(encoding))
                with patch.object(picker, "save_bytes") as save:
                    w.on_names_timer()
                    save.assert_not_called()

    def test_trim_retries_without_resetting_progress(self):
        w = self.window()
        w.get_next_name()
        self.write([" 甲 ", "乙", "丙"])
        with patch.object(picker, "save_bytes", return_value=False):
            w.on_names_timer()
        self.assertTrue(w.read_warning)
        w.on_names_timer()
        self.assertFalse(w.read_warning)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "甲\n乙\n丙")
        self.assertEqual(w.current_index, 1)

    def test_trim_does_not_overwrite_later_save(self):
        self.path.write_bytes(b"new entry")
        self.assertFalse(picker.save_bytes(self.path, b"old", expected=b" old "))
        self.assertEqual(self.path.read_bytes(), b"new entry")

    def test_unstable_read_does_not_replace_current_list(self):
        w = self.window()
        old_stamp = w.names_stamp
        self.write(["丁"])
        with patch.object(picker, "file_stamp", side_effect=[(1, 3), (2, 6)]):
            self.assertFalse(w.sync_names())
        self.assertEqual(w.names_stamp, old_stamp)
        self.assertEqual(w.names, ["甲", "乙", "丙"])
        w.on_names_timer()
        self.assertEqual(w.names, ["丁"])

    def test_deleted_file_restores_last_list_on_edit(self):
        w = self.window()
        w.get_next_name()
        self.path.unlink()
        w.on_names_timer()
        self.assertFalse(self.path.exists())
        dlg = picker.SettingsDialog(w.names_path, w)
        with patch.object(picker, "open_file_with_default_app") as open_file:
            dlg.open_btn.click()
            open_file.assert_called_once_with(w.names_path)
        self.assertEqual(self.path.read_text(encoding="utf-8").splitlines(), w.names)
        w.sync_names()
        self.assertEqual(w.current_index, 1)

    def test_settings_progress_follows_current_roster(self):
        w = self.window()
        dlg = picker.SettingsDialog(w.names_path, w)
        dlg.show()
        self.assertIn("0 / 3", dlg.roster_status.text())
        first = w.get_next_name()
        self.assertIn("1 / 3", dlg.roster_status.text())
        self.write([n for n in w.names if n != first])
        w.sync_names()
        self.assertIn("0 / 2", dlg.roster_status.text())
        self.write([first, first, "丁", "戊"])
        w.sync_names()
        self.assertIn("1 / 4", dlg.roster_status.text())
        self.assertTrue(dlg.warning_label.isVisible())
        dlg.close_btn.click()
        self.assertFalse(dlg.isVisible())

    def test_settings_scale_keeps_controls_accessible(self):
        w = self.window()
        dlg = picker.SettingsDialog(w.names_path, w)
        dlg.show()
        for scale in (3, 0.75, 1.5):
            dlg.scale_combo.setCurrentIndex(dlg.scale_combo.findData(scale))
            self.app.processEvents()
            self.assertEqual(picker.UI_SCALE, scale)
            self.assertLessEqual(dlg.height(), self.app.primaryScreen().availableGeometry().height())
            self.assertTrue(dlg.rect().contains(dlg.close_btn.geometry()))
            self.assertLess(dlg.open_btn.y(), dlg.scale_combo.y())
            self.assertLess(dlg.scale_combo.y(), dlg.close_btn.y())

    def test_edit_errors_are_reported(self):
        w = self.window()
        dlg = picker.SettingsDialog(w.names_path, w)
        with patch.object(picker.QMessageBox, "warning") as warning, \
                patch.object(picker, "open_file_with_default_app", side_effect=OSError):
            dlg.open_btn.click()
            warning.assert_called_once()
            self.path.unlink()
            with patch.object(picker, "create_names_file", side_effect=PermissionError):
                dlg.open_btn.click()
            self.assertEqual(warning.call_count, 2)

    def test_unreadable_names_with_western_console(self):
        self.path.write_bytes(b"\xff")
        with io.TextIOWrapper(io.BytesIO(), encoding="cp1252") as console, \
                patch.object(sys, "stdout", console):
            w = self.window()
            self.assertIn("读取失败", w.warning)
            self.write(["甲", "乙"])
            w.on_names_timer()
            self.assertFalse(w.warning)

    def test_manual_check_and_progress_survive_settings_reopen(self):
        import updater
        w = self.window()
        w.updates = updater.Updates(w, False)
        w.updates.frozen = False
        dlg = picker.SettingsDialog(w.names_path, w)
        dlg.show()
        with patch.object(updater, "latest", return_value={"version": updater.VERSION}):
            dlg.update_btn.click()
            for _ in range(100):
                QTest.qWait(10)
                if not w.updates.busy:
                    break
        self.assertEqual(dlg.update_status.text(), "当前是最新版本")
        self.assertTrue(dlg.update_bar.isHidden())
        w.updates.busy = True
        w.updates.progress.emit(42, 42 * 1024**2, 100 * 1024**2, 512 * 1024)
        self.assertIn("42.0 MB / 100.0 MB", dlg.update_status.text())
        self.assertIn("512.0 KB/s", dlg.update_status.text())
        self.assertTrue(dlg.update_status.wordWrap())
        dlg.resize(360, dlg.height())
        self.app.processEvents()
        label = dlg.update_status
        self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))
        self.assertEqual(dlg.update_bar.value(), 42)
        self.assertFalse(dlg.update_btn.isEnabled())
        dlg.close()
        dlg = picker.SettingsDialog(w.names_path, w)
        dlg.show()
        self.assertEqual(dlg.update_bar.value(), 42)
        with patch.object(w, "close_program") as close:
            child = MagicMock()
            child.poll.return_value = 1
            w.updates.wait_ready(child, self.path.parent, 0)
            close.assert_not_called()
        self.assertTrue(dlg.update_btn.isEnabled())
        self.assertIn("已保留", dlg.update_status.text())
        dlg.close()

    def test_default_links_use_project_site(self):
        w = self.window()
        settings = picker.SettingsDialog(w.names_path, w)
        home = "https://bcmojang.github.io/RandomNamePicker/"
        self.assertIn(f'href="{home}"', settings.about_label.text())
        self.assertIn(f'href="{home}#downloads"', settings.about_label.text())
        self.assertIn('href="https://github.com/BCMOJANG/RandomNamePicker/issues"',
                      settings.about_label.text())
        w.show_random_name()
        with patch.object(picker, "open_url") as browser:
            w.name_dialog.help_btn.click()
            browser.assert_called_once_with(home)

    def test_enter_confirms_and_reshow_restarts_topmost(self):
        w = self.window()
        with patch.object(picker, "open_url") as browser:
            for key in (Qt.Key_Return, Qt.Key_Escape, Qt.Key_Enter):
                w.show_random_name()
                w.stop_animation()
                d = w.name_dialog
                self.assertTrue(d.topmost_timer.isActive())
                QTest.keyClick(d, key)
                self.assertFalse(d.isVisible())
                self.assertFalse(d.topmost_timer.isActive())
            browser.assert_not_called()

    def test_menu_objects_are_reused(self):
        w = self.window()
        for _ in range(5):
            QTimer.singleShot(0, w.menu.close)
            w.show_context_menu(QPoint())
        self.assertEqual(w.findChildren(QMenu), [w.menu])
        self.assertEqual(len(w.menu.actions()), 2)
        self.assertFalse([a for a in w.findChildren(QAction) if a.parent() is w])

    def test_scale_keeps_ball_inside_work_area(self):
        w = self.window()
        picker.init_ui_scale(3)
        w.reapply_ui_scale()
        self.assertTrue(self.app.primaryScreen().availableGeometry().contains(w.geometry()))
        secondary = QRect(-1920, 30, 1920, 1050)
        w.clamp_to_screen(secondary)
        self.assertTrue(secondary.contains(w.geometry()))

    def test_size_cache_invalidated_only_for_list_or_scale(self):
        w = self.window()
        w.show_random_name()
        w.stop_animation()
        with patch.object(w.name_dialog, "fit_to_pool", wraps=w.name_dialog.fit_to_pool) as fit:
            for _ in range(5):
                w.show_random_name()
                w.stop_animation()
            fit.assert_not_called()
            self.write(["甲", "乙", "丙", "丁"])
            w.show_random_name()
            w.stop_animation()
            fit.assert_called_once_with(w.names)
            picker.init_ui_scale(1.25)
            w.reapply_ui_scale()
            self.assertEqual(fit.call_count, 2)

    def test_startup_value_must_match_current_copy(self):
        command = r'"D:\new folder\点名.exe"'
        with patch.object(picker.platform, "system", return_value="Windows"), \
                patch.object(picker, "get_startup_command", return_value=command):
            query = picker.winreg.QueryValueEx
            query.return_value = (r'"D:\old folder\点名.exe"', 1)
            self.assertFalse(picker.is_auto_start_enabled())
            query.return_value = (command.lower(), 1)
            self.assertTrue(picker.is_auto_start_enabled())
            query.return_value = (command + " --other", 1)
            self.assertFalse(picker.is_auto_start_enabled())


if __name__ == "__main__":
    unittest.main()
