#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
随机点名悬浮窗 - 单文件版（带右键菜单 + 自启动设置）
功能：
- 悬浮窗显示“点名”，可拖拽
- 单击悬浮窗随机显示一个名字（不重复，一轮结束后重新洗牌）
- 右键悬浮窗弹出菜单：设置（编辑名单）、退出
- 设置窗口可编辑名单，并可勾选/取消“开机自启动”（Windows）
- 名单存储在脚本同目录下的 names.txt 中，若不存在则自动创建默认名单
- 自动适配 Windows 深色/浅色主题（仅对话框）
- 高 DPI：正确启用 Qt 缩放（含 125%/150% 非整数缩放），并按屏幕高度自适应界面尺寸
依赖：PyQt5
"""

import os
import ntpath
import sys
import json
import logging
import random
from collections import Counter
from html import escape
import subprocess
import platform
import winreg
import ctypes
import ctypes.wintypes
from PyQt5.QtCore import Qt, QPoint, pyqtSignal, QTimer, QSaveFile, QIODevice
from PyQt5.QtGui import QIcon, QFont, QMouseEvent, QFontMetrics
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QDialog, QVBoxLayout,
    QPushButton, QHBoxLayout, QMenu,
    QCheckBox, QMessageBox, QGraphicsBlurEffect, QComboBox, QProgressBar
)

# 置顶相关常量
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010

# 必须声明参数类型：否则 ctypes 把 64 位 HWND 当 32 位 int 传，
# 句柄数值偏大时 SetWindowPos 会设错窗口（或直接失败），表现就是"有时候不置顶"。
_user32 = ctypes.windll.user32
_user32.SetWindowPos.argtypes = [
    ctypes.wintypes.HWND, ctypes.wintypes.HWND,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.wintypes.UINT,
]
_user32.SetWindowPos.restype = ctypes.wintypes.BOOL


def keep_topmost(hwnd):
    """强制窗口置顶；返回是否成功。"""
    try:
        return bool(_user32.SetWindowPos(
            ctypes.wintypes.HWND(hwnd), ctypes.wintypes.HWND(HWND_TOPMOST),
            0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
        ))
    except Exception:
        return False


# ------------------------------ 高 DPI / 分辨率自适应 ------------------------------
# 设计基准：1080p。逻辑屏幕高度 <= 1080 时缩放系数恒为 1.0（完全维持原样），
# 高于 1080（2K/4K 桌面）时按比例放大界面，避免大屏上界面显得过小。
REFERENCE_SCREEN_HEIGHT = 1080
MAX_UI_SCALE = 3.0

UI_SCALE = 1.0  # 由 init_ui_scale() 在 QApplication 创建之后写入


def configure_high_dpi():
    """启用 Qt 高 DPI 缩放。

    必须在 QApplication 创建【之前】调用：创建之后再设置
    AA_EnableHighDpiScaling，Qt 只会打印一条 warning 然后忽略。
    """
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    # 125% / 150% 这类非整数缩放不要被四舍五入成 1x / 2x（Qt 5.14+）
    policy = getattr(Qt, "HighDpiScaleFactorRoundingPolicy", None)
    if policy is not None:
        try:
            QApplication.setHighDpiScaleFactorRoundingPolicy(policy.PassThrough)
        except Exception:
            pass


def init_ui_scale(force=None, screen_height=None):
    """计算界面缩放系数。

    force：手动倍率（>0 时生效）；不传或传 0 表示自动
    screen_height：直接指定逻辑屏幕高度，默认取主屏可用高度
    """
    global UI_SCALE
    try:
        manual = float(force) if force is not None else 0.0
    except (TypeError, ValueError):
        manual = 0.0
    if manual > 0:
        UI_SCALE = max(0.5, min(MAX_UI_SCALE, manual))
    else:
        UI_SCALE = compute_auto_scale(screen_height)
    return UI_SCALE


def S(value):
    """把按 1080p 设计的像素值换算成当前屏幕下的像素值。"""
    return int(round(value * UI_SCALE))


# ------------------------------ 项目信息 ------------------------------
APP_NAME = "随机点名"
from build_info import VERSION as APP_VERSION, RELEASE_DATE
AUTHOR = "BCMOJANG"
PROJECT_URL = "https://bcmojang.github.io/RandomNamePicker/"
ISSUES_URL = "https://github.com/BCMOJANG/RandomNamePicker/issues"
logger = logging.getLogger(__name__)


def app_dir():
    """程序所在目录：名单和配置都放这里。

    打包成 exe 后 __file__ 指向 PyInstaller 的临时解包目录（_MEIxxxx），
    必须改用 exe 自身所在目录，否则名单/配置每次启动都是空的、退出就丢。
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


# ------------------------------ 配置文件（config.json） ------------------------------
CONFIG_PATH = os.path.join(app_dir(), "config.json")


def load_config():
    """读取 config.json；不存在或损坏时返回空字典。"""
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_config(updates):
    """把若干键写回 config.json（保留原有键）。"""
    data = load_config()
    data.update(updates)
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        logger.warning("保存 config.json 失败: %s", e)
        return False


def load_progress(path):
    """只恢复已点记录，未点名额由当前名单重新计算。"""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            drawn = json.load(f)
        if not isinstance(drawn, list) or not all(
                isinstance(n, str) and n.strip() for n in drawn):
            raise ValueError("点名记录格式错误")
        return drawn, ""
    except FileNotFoundError:
        return [], ""
    except (OSError, ValueError, RecursionError):
        return [], "无法读取点名进度，已从新一轮开始。"


def save_progress(path, drawn):
    """写入成功后原子替换，避免写到一半破坏上次记录。"""
    return save_bytes(path, json.dumps(drawn).encode("utf-8"))


def save_bytes(path, data, expected=None):
    output = QSaveFile(os.fspath(path))
    if not output.open(QIODevice.WriteOnly):
        return False
    if output.write(data) != len(data):
        output.cancelWriting()
        return False
    if expected is not None:
        # 编辑器可能已再次保存，不能用上一份名单覆盖新内容。
        try:
            with open(path, "rb") as source:
                if source.read() != expected:
                    output.cancelWriting()
                    return False
        except OSError:
            output.cancelWriting()
            return False
    return output.commit()


def roster_warning(counts):
    if not counts:
        return "名单为空，请打开名单文件，每行填写一个姓名。"
    duplicates = [(n, count) for n, count in counts.items() if count > 1]
    if not duplicates:
        return ""
    examples = "、".join(f"{n[:16]}{'…' if len(n) > 16 else ''}（{c} 次）"
                        for n, c in duplicates[:3])
    if len(duplicates) > 3:
        examples += f"等 {len(duplicates)} 个姓名"
    return f"发现重名：{examples}。每行均占一个名额，请核对。"


def compute_auto_scale(screen_height=None):
    """自动缩放系数：以 1080p 为基准，1080p 及以下恒为 1.0。"""
    if screen_height is None:
        try:
            screen_height = QApplication.primaryScreen().availableGeometry().height()
        except Exception:
            screen_height = REFERENCE_SCREEN_HEIGHT
    return max(1.0, min(MAX_UI_SCALE, float(screen_height) / REFERENCE_SCREEN_HEIGHT))


def apply_ui_scale_setting(value=None):
    """value 为空/0 表示自动；否则是手动倍率。返回实际生效的倍率。"""
    try:
        v = float(value or 0)
    except (TypeError, ValueError):
        v = 0.0
    return init_ui_scale(force=v) if v > 0 else init_ui_scale()


# ------------------------------ 自启动相关函数 (Windows) ------------------------------
def startup_target():
    """获取自启动命令字符串"""
    # 打包成 exe 后直接注册 exe 自己（无控制台窗口，不需要 pythonw）
    if getattr(sys, "frozen", False):
        return f'"{os.path.abspath(sys.executable)}"'
    # 源码运行时用 pythonw.exe 静默启动
    # 获取 Python 解释器路径，优先使用 pythonw.exe
    if sys.executable.endswith('pythonw.exe'):
        python_path = sys.executable
    else:
        python_dir = os.path.dirname(sys.executable)
        pythonw_path = os.path.join(python_dir, 'pythonw.exe')
        if os.path.exists(pythonw_path):
            python_path = pythonw_path
        else:
            python_path = sys.executable  # 回退到 python.exe（会显示控制台）
    script_path = os.path.abspath(__file__)
    # 用双引号包裹路径以处理空格
    command = f'"{python_path}" "{script_path}"'
    return command

def get_startup_command():
    return startup_target() + " --autostart"


def is_auto_start_enabled():
    """只有注册表命令指向当前副本时，才显示已启用。"""
    if platform.system() != 'Windows':
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Run",
                            0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, "RandomNameCaller")
        return (isinstance(value, str) and
                ntpath.normcase(value.strip()) in (ntpath.normcase(get_startup_command()), ntpath.normcase(startup_target())))
    except FileNotFoundError:
        return False
    except Exception:
        return False

def enable_auto_start():
    """添加开机自启动（Windows）"""
    if platform.system() != 'Windows':
        return False
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Run",
                             0, winreg.KEY_SET_VALUE)
        command = get_startup_command()
        winreg.SetValueEx(key, "RandomNameCaller", 0, winreg.REG_SZ, command)
        winreg.CloseKey(key)
        return True
    except Exception as e:
        logger.warning("添加自启动失败: %s", e)
        return False

def disable_auto_start():
    """删除开机自启动（Windows）"""
    if platform.system() != 'Windows':
        return False
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Run",
                             0, winreg.KEY_SET_VALUE)
        winreg.DeleteValue(key, "RandomNameCaller")
        winreg.CloseKey(key)
        return True
    except FileNotFoundError:
        return True  # 键不存在也算成功
    except Exception as e:
        logger.warning("删除自启动失败: %s", e)
        return False


# ------------------------------ 工具函数 ------------------------------
# 名单文件轮询间隔（毫秒）：只比对内容，便宜到可以忽略
NAMES_POLL_MS = 1500
# 置顶看护间隔（毫秒）
TOPMOST_POLL_MS = 1500


def file_stamp(path):
    """返回 (修改时间, 大小) 作为廉价指纹；文件不存在返回 None。"""
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


LEGACY_NAMES = ["小明", "李华", "张四", "小五"]
DEFAULT_NAMES = LEGACY_NAMES + ["陈晨", "林雨桐", "王浩", "赵欣", "周子轩", "孙悦"]


def is_sample_roster(path):
    # 只识别程序生成的原始内容，保留修改过的空行、备注等。
    try:
        with open(path, encoding="utf-8-sig") as f:
            content = f.read(256)
    except (OSError, UnicodeError):
        return False
    return any(content == "\n".join(names) for names in (LEGACY_NAMES, DEFAULT_NAMES))


def create_names_file(file_path, names):
    """仅在文件缺失时创建，避免覆盖编辑器刚保存的版本。"""
    try:
        with open(file_path, "x", encoding="utf-8") as f:
            f.write("\n".join(names))
    except FileExistsError:
        pass


def read_names_from_file(file_path, create_default=True):
    roster = read_roster(file_path, create_default)
    return roster[0] if roster is not None else None


def read_roster(file_path, create_default):
    """读取名单文件。

    - 文件不存在且 create_default=True 时创建默认名单
    - 读不出来（编码/IO 出错）返回 None，由调用方决定是否保留旧名单
    - 兼容记事本存出的 UTF-8 BOM 与 ANSI(GBK)
    """
    if not os.path.exists(file_path):
        if not create_default:
            return None
        try:
            create_names_file(file_path, DEFAULT_NAMES)
        except OSError as e:
            logger.warning("创建名单失败: %s", e)
            return None

    try:
        with open(file_path, "rb") as f:
            raw = f.read()
    except OSError as e:
        logger.warning("读取文件出错: %s", e)
        return None

    utf8 = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
    for encoding in (utf8, "gbk"):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        # 保留原编码、空行、每行的换行符以及短语内部的所有空格。
        names, lines = [], []
        for body, line in zip(text.splitlines(), text.splitlines(keepends=True)):
            name = body.strip()
            if name:
                names.append(name)
            lines.append(name + line[len(body):])
        return names, raw, "".join(lines).encode(encoding)
    logger.warning("读取名单失败：文件既不是 UTF-8 也不是 GBK 编码")
    return None


def open_file_with_default_app(file_path):
    """使用系统默认应用打开文件"""
    if platform.system() == "Windows":
        os.startfile(file_path)
    elif platform.system() == "Darwin":
        subprocess.call(["open", file_path])
    else:  # Linux
        subprocess.call(["xdg-open", file_path])


def open_url(url):
    """用默认浏览器打开链接；返回是否成功。

    Windows 下 os.startfile 对 http(s) 链接同样有效（交给系统默认浏览器）。
    """
    try:
        open_file_with_default_app(url)
        return True
    except Exception as e:
        logger.warning("打开链接失败: %s", e)
        return False


def get_windows_theme():
    """检测 Windows 系统主题，返回 True 为浅色，False 为深色"""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        ) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return value == 1
    except:
        return True  # 默认浅色


# ------------------------------ 设置对话框 ------------------------------
class UpdateStatusLabel(QLabel):
    """Keep wrapped download details fully visible in narrow settings windows."""
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setMinimumHeight(self.heightForWidth(self.width()))

    def setText(self, text):
        super().setText(text)
        self.setMinimumHeight(self.heightForWidth(self.width()))


class SettingsDialog(QDialog):
    """设置窗口：显示说明、打开名单文件按钮、自启动复选框"""
    def __init__(self, names_path, parent=None):
        super().__init__(parent)
        self.names_path = names_path
        self.setWindowTitle("随机点名 - 设置")
        self.init_ui()
        self.reapply_ui_scale()

    def init_ui(self):
        layout = QVBoxLayout(self)
        heading = QHBoxLayout()
        title = QLabel("名单")
        title.setObjectName("title")
        heading.addWidget(title)

        self.roster_status = QLabel()
        self.roster_status.setObjectName("status")
        heading.addWidget(self.roster_status)
        layout.addLayout(heading)

        self.open_btn = QPushButton("编辑名单")
        self.open_btn.setObjectName("edit")
        self.open_btn.setToolTip(self.names_path)
        self.open_btn.setAutoDefault(False)
        self.open_btn.clicked.connect(self.open_names_file)
        heading.addStretch()
        heading.addWidget(self.open_btn)
        hint = QLabel("每行一个姓名，保存后生效。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.warning_label = QLabel()
        self.warning_label.setTextFormat(Qt.PlainText)
        self.warning_label.setWordWrap(True)
        self.warning_label.hide()
        layout.addWidget(self.warning_label)
        if isinstance(self.parent(), FloatingWindow):
            self.parent().warning_changed.connect(self.show_warning)
            self.parent().progress_changed.connect(self.update_progress)
            self.show_warning(self.parent().warning)
            self.update_progress()

        self.add_divider()
        scale_row = QHBoxLayout()
        scale_row.addWidget(QLabel("界面缩放"))
        scale_row.addStretch()
        self.scale_combo = QComboBox()
        self.scale_combo.addItem("跟随屏幕", 0.0)
        for v in (0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0):
            self.scale_combo.addItem("%d%%" % round(v * 100), v)
        try:
            current_scale = float(load_config().get("ui_scale") or 0)
        except (TypeError, ValueError):
            current_scale = 0.0
        index = self.scale_combo.findData(current_scale)
        if index < 0:                        # 配置里存的是预设之外的值
            self.scale_combo.addItem("%d%%" % round(current_scale * 100), current_scale)
            index = self.scale_combo.count() - 1
        # 先设初值再连信号，避免初始化时就触发一次保存
        self.scale_combo.setCurrentIndex(index)
        self.scale_combo.currentIndexChanged.connect(self.on_scale_changed)
        scale_row.addWidget(self.scale_combo)
        layout.addLayout(scale_row)

        self.scale_hint = QLabel()
        self.scale_hint.setObjectName("hint")
        layout.addWidget(self.scale_hint)
        self.update_scale_hint()

        # 自启动复选框
        self.auto_start_checkbox = QCheckBox("开机自启动")
        self.auto_start_checkbox.setChecked(is_auto_start_enabled())
        self.auto_start_checkbox.stateChanged.connect(self.on_auto_start_changed)
        layout.addWidget(self.auto_start_checkbox)
        self.add_divider()

        footer = QHBoxLayout()
        self.about_label = QLabel()
        self.about_label.setObjectName("hint")
        self.about_label.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.about_label.setOpenExternalLinks(True)
        footer.addWidget(self.about_label)
        footer.addStretch()
        self.update_btn = QPushButton("检查更新")
        self.update_btn.setAutoDefault(False)
        updates = getattr(self.parent(), "updates", None)
        self.update_btn.setEnabled(updates is not None)
        footer.addWidget(self.update_btn)
        layout.addLayout(footer)
        self.update_status = UpdateStatusLabel()
        self.update_status.setWordWrap(True)
        self.update_status.setObjectName("hint")
        self.update_status.hide()
        self.update_bar = QProgressBar()
        self.update_bar.setRange(0, 100)
        self.update_bar.hide()
        layout.addWidget(self.update_status)
        layout.addWidget(self.update_bar)
        if updates:
            updates.changed.connect(self.refresh_update)
            self.update_btn.clicked.connect(updates.manual)
            self.refresh_update()
        self.close_btn = QPushButton("关闭")
        self.close_btn.setDefault(True)
        self.close_btn.clicked.connect(self.accept)
        layout.addWidget(self.close_btn, alignment=Qt.AlignRight)

    def refresh_update(self):
        updates = self.parent().updates
        visible = updates.manual_request
        self.update_btn.setEnabled(not (visible and updates.busy))
        self.update_status.setText(updates.message)
        self.update_status.setVisible(visible)
        self.update_bar.setVisible(visible and updates.percent >= 0)
        self.update_bar.setValue(updates.percent)

    def add_divider(self):
        line = QWidget()
        line.setObjectName("divider")
        line.setFixedHeight(1)
        self.layout().addWidget(line)

    def update_progress(self):
        window = self.parent()
        total = len(window.names)
        remaining = len(window.shuffled_names) - window.current_index
        self.roster_status.setText(f"本轮已点 {total - remaining} / {total}")

    def apply_theme(self, unit):
        is_light = get_windows_theme()
        link_color = "#405870" if is_light else "#91d8c6"
        self.about_label.setText(
            f'<style>a {{ color: {link_color} }}</style>'
            f'{APP_NAME} v{APP_VERSION}　{RELEASE_DATE}<br>'
            f'<a href="{PROJECT_URL}">项目主页</a>&nbsp;&nbsp;&nbsp;'
            f'<a href="{PROJECT_URL}#downloads">下载</a>&nbsp;&nbsp;&nbsp;'
            f'<a href="{ISSUES_URL}">反馈</a>'
        )
        if is_light:
            bg, fg, muted, surface, border = "#e5e5e5", "#24272b", "#595f67", "#ffffff", "#cbd5e2"
            warning, tint = "#864200", "#fff0d5"
        else:
            bg, fg, muted, surface, border = "#202624", "#f4f7fc", "#b3c2d7", "#303936", "#48576d"
            warning, tint = "#ffd28a", "#443522"
        self.warning_label.setStyleSheet(
            f"color:{warning}; background:{tint}; padding:{unit(8)}px; border-radius:{unit(6)}px;")
        self.setStyleSheet(f"""
            QDialog {{ background:{bg}; }}
            QLabel, QCheckBox, QPushButton, QComboBox {{
                color:{fg}; font-size:{unit(15)}px;
            }}
            QLabel#title {{ font-size:{unit(15)}px; font-weight:bold; }}
            QLabel#hint, QLabel#status {{ color:{muted}; font-size:{unit(13)}px; }}
            QWidget#divider {{ background:{border}; }}
            QCheckBox {{ spacing:{unit(8)}px; }}
            QPushButton, QComboBox {{
                background:{surface}; border:1px solid {border};
                border-radius:{unit(3)}px; padding:{unit(7)}px {unit(14)}px;
            }}
            QComboBox QAbstractItemView {{
                color:{fg}; background:{surface}; selection-background-color:#405870;
                selection-color:white; font-size:{unit(15)}px;
            }}
            QPushButton:hover, QComboBox:hover {{ border-color:{link_color}; }}
        """)

    def show_warning(self, message):
        self.warning_label.setText(message)
        self.warning_label.setVisible(bool(message))
        if self.isVisible():
            self.reapply_ui_scale()

    def open_names_file(self):
        try:
            if not os.path.exists(self.names_path):
                create_names_file(self.names_path, getattr(self.parent(), "names", []))
            open_file_with_default_app(self.names_path)
        except (OSError, NotImplementedError) as e:
            QMessageBox.warning(self, "打开名单失败", f"请检查文件权限和默认编辑器。\n{e}")

    def update_scale_hint(self):
        """显示当前生效的缩放，以及自动计算的参考值。"""
        self.scale_hint.setText("当前生效 %d%%，自动值 %d%%"
                                % (round(UI_SCALE * 100), round(compute_auto_scale() * 100)))

    def on_scale_changed(self):
        try:
            value = float(self.scale_combo.currentData() or 0)
        except (TypeError, ValueError):
            value = 0.0
        if not save_config({"ui_scale": value}):
            QMessageBox.warning(self, "无法保存设置", "本次缩放仍然生效，请检查程序目录的写入权限。")
        apply_ui_scale_setting(value)
        parent = self.parent()
        if hasattr(parent, "reapply_ui_scale"):
            parent.reapply_ui_scale()        # 悬浮球 + 结果窗立即生效
        self.reapply_ui_scale()

    def reapply_ui_scale(self):
        """缩放改变后，本窗口自身也重排一次。"""
        # 设置窗口必须始终能操作，以便在小屏幕上调回合适的倍率。
        anchor = self if self.isVisible() else self.parent() or self
        screen = QApplication.screenAt(anchor.frameGeometry().center()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        scale = min(max(UI_SCALE, 0.85), area.width() / 470, area.height() / 570)

        def unit(px):
            return max(1, round(px * scale))

        margin = unit(24)
        self.layout().setContentsMargins(margin, margin, margin, margin)
        self.layout().setSpacing(unit(13))
        self.apply_theme(unit)
        self.update_scale_hint()
        self.layout().activate()
        width = max(unit(430), self.minimumSizeHint().width())
        self.resize(width, self.layout().totalHeightForWidth(width))
        if self.isVisible():
            frame = self.frameGeometry()
            self.move(max(area.left(), min(frame.x(), area.right() - frame.width() + 1)),
                      max(area.top(), min(frame.y(), area.bottom() - frame.height() + 1)))

    def on_auto_start_changed(self, state):
        current_state = is_auto_start_enabled()
        if state == Qt.Checked and not current_state:
            if enable_auto_start():
                QMessageBox.information(self, "成功", "已添加开机自启动")
            else:
                QMessageBox.warning(self, "失败", "添加自启动失败，请检查权限")
                self.auto_start_checkbox.setChecked(False)
        elif state != Qt.Checked and current_state:
            if disable_auto_start():
                QMessageBox.information(self, "成功", "已取消开机自启动")
            else:
                QMessageBox.warning(self, "失败", "取消自启动失败，请检查权限")
                self.auto_start_checkbox.setChecked(True)


# ------------------------------ 随机点名对话框 ------------------------------
class NameDialog(QDialog):
    """显示随机点名的姓名对话框"""
    hidden = pyqtSignal()

    def __init__(self, name, parent=None):
        super().__init__(parent)
        self.setWindowTitle("随机点名结果")
        # 无边框 + 自绘标题栏：原生标题栏里塞不进自己的按钮，
        # 只有这样「?」才能贴着关闭按钮的左边显示。
        self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint)
        self._drag_offset = None
        self.default_font_size = S(100)
        self.min_font_size = S(30)
        self.margin = S(40)
        self.bar_height = S(48)       # 自绘标题栏高度（不参与文字尺寸）
        # 短名字会让点名框窄得突兀：框宽至少按这么多个汉字计算
        # （4 个字 ≈ 615px @100pt；改成 3 约 478px，5 约 749px）
        self.min_text_chars = 4
        self.fixed_text_size = None   # 由 fit_to_pool() 按整份名单预置；None = 按单条名字自适应
        self.pool_widest = None       # 名单里最宽的那条名字（缩字号时只需实测它）
        self.current_font_size = self.default_font_size
        
        # 获取屏幕尺寸
        screen = QApplication.primaryScreen().availableGeometry()
        self.max_width = int(screen.width() * 0.8)
        self.max_height = int(screen.height() * 0.8)
        
        self.init_ui(name)
        self.adjust_to_content(name)
        self.apply_theme()
        
        # 强制定时器
        self.topmost_timer = QTimer(self)
        self.topmost_timer.timeout.connect(self._enforce_topmost)
        self.topmost_timer.setInterval(500)

    def init_ui(self, name):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---------------- 自绘标题栏：问号 + 关闭（问号在关闭左边）----------------
        self.bar_layout = QHBoxLayout()
        self.bar_layout.setContentsMargins(S(12), S(8), S(8), 0)
        self.bar_layout.setSpacing(S(6))

        self.bar_layout.addStretch()

        self.help_btn = QPushButton("?")
        self.help_btn.setAutoDefault(False)
        self.help_btn.setObjectName("helpButton")
        self.help_btn.setFixedSize(S(36), S(36))
        self.help_btn.setCursor(Qt.PointingHandCursor)
        self.help_btn.setToolTip("%s v%s · 关于本项目 / 使用说明\n%s"
                                 % (APP_NAME, APP_VERSION, PROJECT_URL))
        self.help_btn.clicked.connect(self.open_project_page)
        self.bar_layout.addWidget(self.help_btn)

        self.close_btn = QPushButton("×")
        self.close_btn.setAutoDefault(False)
        self.close_btn.setObjectName("closeButton")
        self.close_btn.setFixedSize(S(36), S(36))
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.setToolTip("关闭")
        self.close_btn.clicked.connect(self.close)
        self.bar_layout.addWidget(self.close_btn)

        outer.addLayout(self.bar_layout)

        # ---------------- 内容区 ----------------
        self.content_layout = QVBoxLayout()
        self.content_layout.setContentsMargins(S(20), S(10), S(20), S(20))
        self.content_layout.setSpacing(S(10))

        self.name_label = QLabel(name)
        self.name_label.setTextFormat(Qt.PlainText)
        self.name_label.setAlignment(Qt.AlignCenter)
        self.name_label.setWordWrap(True)  # 允许换行
        self.content_layout.addWidget(self.name_label)

        self.confirm_btn = QPushButton("确定")
        self.confirm_btn.setDefault(True)
        self.confirm_btn.setFixedSize(S(100), S(40))
        self.confirm_btn.clicked.connect(self.close)
        self.content_layout.addWidget(self.confirm_btn, alignment=Qt.AlignCenter)

        outer.addLayout(self.content_layout)

    def mousePressEvent(self, event):
        """无边框窗口：按住空白处即可拖动。"""
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPos() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        event.accept()

    def apply_theme(self):
        self.setStyleSheet(f"""
            QDialog {{ background:#e5e5e5; border:2px solid #999999; }}
            QLabel {{ color:#202020; }}
            QPushButton {{ color:#ffffff; background:#45494f; border:0;
                           border-radius:{S(4)}px; font-size:{S(16)}px; }}
            QPushButton:hover {{ background:#30343a; }}
            QPushButton#helpButton, QPushButton#closeButton {{
                background:white; color:#202020; font:bold {S(23)}px "Arial";
                border:1px solid #888; border-radius:{S(18)}px;
            }}
            QPushButton#helpButton:hover {{ background:#d2d6da; }}
            QPushButton#closeButton:hover {{ background:#af3636; color:white; }}
        """)

    def open_project_page(self):
        """点击问号：用默认浏览器打开项目主页。"""
        open_url(PROJECT_URL)

    def calculate_text_size(self, text, font_size):
        """计算文本在指定字体大小下的尺寸。

        已按名单预置尺寸时：默认字号直接用预置值；其它字号必须**实测**名单里最宽的
        那个名字——不能按字号等比缩放，字体度量不是严格线性的，差几像素就会裁掉名字。
        """
        font = QFont("Microsoft YaHei", font_size)
        font.setBold(True)
        metrics = QFontMetrics(font)
        if self.fixed_text_size is not None and font_size == self.default_font_size:
            return self.fixed_text_size
        if self.fixed_text_size is not None and self.pool_widest:
            target = self.pool_widest
        else:
            target = text
        rect = metrics.boundingRect(target)
        width, height = rect.width(), rect.height()
        if self.min_text_chars > 0:
            ref = metrics.boundingRect("字" * self.min_text_chars)
            width = max(width, ref.width())
            height = max(height, ref.height())
        return width, height

    def fit_to_pool(self, names):
        """按整份名单预置一个固定框尺寸。

        这样滚动时只换文字，不再逐帧 resize + 重新居中：既不跳，也不卡。
        名单为空时退回按单条名字自适应。
        """
        if not names:
            self.fixed_text_size = None
            self.adjust_to_content(self.name_label.text())
            return
        font = QFont("Microsoft YaHei", self.default_font_size)
        font.setBold(True)
        metrics = QFontMetrics(font)
        rects = [(metrics.boundingRect(n), n) for n in names]
        widest_rect, widest_name = max(rects, key=lambda t: t[0].width())
        width = widest_rect.width()
        height = max(r.height() for r, _ in rects)
        if self.min_text_chars > 0:
            ref = metrics.boundingRect("字" * self.min_text_chars)
            width = max(width, ref.width())
            height = max(height, ref.height())
        self.pool_widest = widest_name
        self.fixed_text_size = (width, height)
        self.adjust_to_content(self.name_label.text())

    def adjust_to_content(self, text):
        """根据文本内容调整窗口大小和字体大小"""
        # 计算理想的文本区域大小（使用默认字体）
        text_width, text_height = self.calculate_text_size(text, self.default_font_size)
        
        # 加上边距和按钮高度
        ideal_width = text_width + self.margin * 2
        ideal_height = text_height + self.margin * 2 + 60 + self.bar_height  # 60是按钮高度+间距
        
        # 检查是否超过屏幕限制
        if ideal_width <= self.max_width and ideal_height <= self.max_height:
            # 在限制内，使用理想大小
            self.current_font_size = self.default_font_size
            self.resize(ideal_width, ideal_height)
        else:
            # 超过限制，缩小字体
            self.current_font_size = self.default_font_size
            while self.current_font_size > self.min_font_size:
                text_width, text_height = self.calculate_text_size(text, self.current_font_size)
                window_width = text_width + self.margin * 2
                window_height = text_height + self.margin * 2 + 60 + self.bar_height
                
                if window_width <= self.max_width and window_height <= self.max_height:
                    self.resize(window_width, window_height)
                    break
                
                self.current_font_size -= 5
            
            # 如果缩小到最小字体还是太大，使用最大窗口
            if self.current_font_size <= self.min_font_size:
                self.current_font_size = self.min_font_size
                self.resize(self.max_width, self.max_height)
        
        # 应用字体
        font = QFont("Microsoft YaHei", self.current_font_size)
        font.setBold(True)
        self.name_label.setFont(font)
        

    def update_content(self, new_name):
        self.name_label.setText(new_name)
        if self.fixed_text_size is None:
            self.adjust_to_content(new_name)   # 未预置（名单为空）时退回逐条自适应

    def reapply_scale(self):
        """界面缩放改变后重算字号与边距；框尺寸随后由 fit_to_pool() 重算。"""
        self.default_font_size = S(100)
        self.min_font_size = S(30)
        self.margin = S(40)
        self.bar_height = S(48)
        self.current_font_size = self.default_font_size
        self.fixed_text_size = None
        self.pool_widest = None
        self.confirm_btn.setFixedSize(S(100), S(40))
        self.help_btn.setFixedSize(S(36), S(36))
        self.close_btn.setFixedSize(S(36), S(36))
        self.bar_layout.setContentsMargins(S(12), S(8), S(8), 0)
        self.bar_layout.setSpacing(S(6))
        self.content_layout.setContentsMargins(S(20), S(10), S(20), S(20))
        self.content_layout.setSpacing(S(10))
        self.apply_theme()               # 问号/关闭的圆角与字号也要跟着倍率走

    def showEvent(self, event):
        """窗口显示时强制置顶"""
        super().showEvent(event)
        self.confirm_btn.setFocus()
        self.topmost_timer.start()
        self._enforce_topmost()

    def _enforce_topmost(self):
        """强制置顶窗口"""
        try:
            hwnd = int(self.winId())
            if hwnd:
                keep_topmost(hwnd)
        except:
            pass

    def hideEvent(self, event):
        """关闭按钮、Esc 和 hide() 都会经过这里。"""
        self.topmost_timer.stop()
        self.hidden.emit()
        super().hideEvent(event)

    def move_center(self):
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.center() - self.rect().center())


# ------------------------------ 悬浮窗主窗口 ------------------------------
class FloatingWindow(QWidget):
    closed = pyqtSignal()
    warning_changed = pyqtSignal(str)
    progress_changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.progress_path = os.path.join(app_dir(), "progress.json")
        self.shuffled_names, self.progress_warning = load_progress(self.progress_path)
        self.current_index = len(self.shuffled_names)
        self.warning = ""
        self.list_warning = ""
        self.read_warning = ""
        self._pending_round = None
        self.names = []
        self.names_path = os.path.join(app_dir(), "names.txt")
        self.pool_dirty = True
        self.names_stamp = None
        self.retry_trim = False

        self.drag_pos = QPoint()
        self.mouse_press_pos = QPoint()
        self.name_dialog = None
        
        # 动画相关
        self.animation_timer = QTimer(self)
        self.animation_timer.timeout.connect(self.update_animation)
        self.animation_running = False
        self.animation_step = 0

        # 名单文件监听：轻量轮询，只有内容真的变了才同步，滚动中不动手
        self.names_timer = QTimer(self)
        self.names_timer.timeout.connect(self.on_names_timer)
        self.names_timer.start(NAMES_POLL_MS)

        # 置顶看护：Qt 的 WindowStaysOnTopHint 只在窗口创建时保证在最上层，
        # 之后别的置顶窗口（手机助手/微信/输入法候选框等）可能压到它上面，
        # 所以定期重新压回顶层（带 SWP_NOACTIVATE，不抢焦点）。
        self.topmost_timer = QTimer(self)
        self.topmost_timer.timeout.connect(self._enforce_topmost)
        self.topmost_timer.start(TOPMOST_POLL_MS)
        
        # 模糊效果
        self.blur_effect = QGraphicsBlurEffect()
        self.blur_effect.setBlurRadius(0)
        self.blur_max = S(20)
        
        self.init_ui()
        self.sync_names()

    def init_ui(self):
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self.label = QLabel("点名", self)
        self.label.setAlignment(Qt.AlignCenter)
        self.apply_ball_style()
        self.move_to_corner()

        # 右键菜单
        self.menu = QMenu(self)
        self.menu.addAction("设置").triggered.connect(self.show_settings)
        self.menu.addAction("退出").triggered.connect(self.close_program)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)

    def apply_ball_style(self):
        """按当前缩放倍率设置悬浮球的大小与字号（可重复调用）。"""
        self.label.setStyleSheet("""
            QLabel {
                color: white;
                background-color: rgba(0, 0, 0, 153);
                font-family: "Microsoft YaHei";
                font-size: %dpx;
                font-weight: bold;
                border-radius: %dpx;
            }
        """ % (S(16), S(5)))
        self.label.setFixedSize(S(60), S(45))
        self.setFixedSize(S(60), S(45))

    def _enforce_topmost(self):
        """把悬浮球重新压回最顶层。"""
        try:
            hwnd = int(self.winId())
        except Exception:
            return
        if hwnd:
            keep_topmost(hwnd)

    def showEvent(self, event):
        super().showEvent(event)
        self._enforce_topmost()

    def reapply_ui_scale(self):
        """缩放倍率改变后，立即重算悬浮球与结果窗的尺寸。"""
        screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
        self.apply_ball_style()
        self.clamp_to_screen(screen.availableGeometry())
        if self.name_dialog is not None:
            self.name_dialog.reapply_scale()
        self.pool_dirty = True
        self.apply_pool_size()
        self._enforce_topmost()

    def move_to_corner(self):
        area = QApplication.primaryScreen().availableGeometry()
        self.move(area.right() + 1 - self.width() - 5, area.bottom() + 1 - S(72))
        self.clamp_to_screen(area)

    def clamp_to_screen(self, area):
        """使用当前屏幕的工作区坐标，副屏原点可能为负。"""
        x = max(area.left(), min(self.x(), area.right() + 1 - self.width()))
        y = max(area.top(), min(self.y(), area.bottom() + 1 - self.height()))
        self.move(x, y)

    def update_warning(self):
        message = "\n".join(filter(None, (self.read_warning or self.list_warning,
                                          self.progress_warning)))
        if message == self.warning:
            return
        self.warning = message
        tooltip = escape(message).replace("\n", "<br>")
        self.setToolTip(f"<qt>{tooltip}</qt>" if message else "")
        self.warning_changed.emit(message)

    def sync_names(self):
        """名单文件变了就同步：保留本轮已点过的人，不重置进度。

        返回 True 表示名单确实变了。没变时什么都不做（不会清空本轮进度）。
        """
        if self.animation_running:
            return False  # 设置窗口也可能在滚动中关闭，保持本次抽取的顺序不变
        stamp = file_stamp(self.names_path)
        if stamp is None and self.names_stamp is not None:
            # 编辑器原子替换的瞬间、或文件被临时移走：保持现状，绝不清空名单
            self.read_warning = "找不到名单文件，暂用上次名单。点击「编辑名单」可恢复。"
            self.update_warning()
            return False
        if stamp is not None and stamp == self.names_stamp and not self.retry_trim:
            if self.read_warning:
                self.read_warning = ""
                self.update_warning()
            return False        # 绝大多数轮询走这条：只花一次 os.stat
        roster = read_roster(self.names_path, create_default=self.names_stamp is None)
        if roster is None:
            self.read_warning = "名单读取失败，请检查文件权限和编码。"
            if self.names:
                self.read_warning += "暂用上次名单。"
            self.update_warning()
            return False        # 读失败（例如正被占用）：保留旧名单，下个周期再试
        after = file_stamp(self.names_path)
        if after is None or (stamp is not None and stamp != after):
            return False        # 读取期间文件又变了，下一次再试
        new_names, raw, cleaned = roster
        self.read_warning = ""
        self.names_stamp = after
        self.retry_trim = raw != cleaned and not save_bytes(self.names_path, cleaned, expected=raw)
        if self.retry_trim:
            self.read_warning = "名单已读取，暂时无法保存去掉首尾空格的名单，将自动重试。"
        counts = Counter(new_names)
        self.list_warning = roster_warning(counts)
        self.update_warning()
        if new_names == self.names:
            return False

        # 前缀是本轮完整记录。临时删行或清空文件时也要保留，恢复后按名额扣除。
        drawn = self.shuffled_names[:self.current_index]
        remaining = list((counts - Counter(drawn)).elements())
        random.shuffle(remaining)

        self.names = new_names
        self.shuffled_names = drawn + remaining
        self.progress_changed.emit()
        self._pending_round = None
        self.pool_dirty = True
        self.apply_pool_size()
        return True

    def apply_pool_size(self):
        """仅首次显示、名单或缩放倍率改变时测量整份名单。"""
        if self.name_dialog is None or not self.pool_dirty:
            return
        self.name_dialog.fit_to_pool(self.names)
        self.pool_dirty = False

    def on_names_timer(self):
        """定时轻量检查名单文件；滚动动画进行中就跳过这一次。"""
        if not self.animation_running:
            self.sync_names()

    def _prepare_next_round(self):
        """只预排下一轮。取消时保留此顺序，也保留上一轮的已点记录。"""
        if self._pending_round is None:
            order = self.names.copy()
            random.shuffle(order)
            last = self.shuffled_names[self.current_index - 1] if self.current_index else None
            if order and order[0] == last:
                # 从其他姓名的名额中等概率选一个交换，避免偏向固定位置。
                choices = [i for i, name in enumerate(order) if name != order[0]]
                if choices:
                    i = random.choice(choices)
                    order[0], order[i] = order[i], order[0]
            self._pending_round = order

    def reset_shuffle(self):
        self._prepare_next_round()
        self.shuffled_names = self._pending_round
        self._pending_round = None
        self.current_index = 0

    def get_next_name(self):
        if not self.names:
            return "名单为空" if self.names_stamp is not None else "名单读取失败"
        if self.current_index >= len(self.shuffled_names):
            self.reset_shuffle()
        name = self.shuffled_names[self.current_index]
        self.current_index += 1
        self.progress_changed.emit()
        saved = save_progress(self.progress_path, self.shuffled_names[:self.current_index])
        self.progress_warning = "" if saved else "进度保存失败，重启后可能重复点名。请检查目录写入权限。"
        self.update_warning()
        return name

    def show_random_name(self):
        if self.animation_running:
            return
        
        self.sync_names()   # 名单文件一改，下一次点名立刻用新名单（不清空本轮进度）
        if self.name_dialog is None:
            self.name_dialog = NameDialog("...", self)
            self.name_dialog.hidden.connect(self.cancel_animation)
            self.pool_dirty = True
        self.apply_pool_size()   # 框尺寸只在滚动开始前更新一次，滚动中绝不动窗口
        if self.names and self.current_index >= len(self.shuffled_names):
            self._prepare_next_round()
        self.name_dialog.update_content("…")
        self.animation_step = 0
        self.animation_running = True

        # 设置模糊效果（半径跟随设备像素比，高 DPI 屏上滚动同样模糊）
        self.blur_max = S(20) * self.devicePixelRatioF()
        self.blur_effect.setBlurRadius(self.blur_max)  # 初始模糊半径（加重）
        self.name_dialog.name_label.setGraphicsEffect(self.blur_effect)
        
        if not self.name_dialog.isVisible():
            self.name_dialog.move_center()
        self.name_dialog.show()
        self.animation_timer.start(30)  # 初始速度 30ms

    def cancel_animation(self):
        """中途关闭不消耗名额，保留队首供下次抽取。"""
        self.animation_timer.stop()
        self.animation_running = False
        self.blur_effect.setBlurRadius(0)

    def update_animation(self):
        """更新动画"""
        if not self.animation_running:
            return
        self.animation_step += 1
        
        # 随机显示名字
        random_name = random.choice(self.names) if self.names else "..."
        self.name_dialog.update_content(random_name)
        
        # 更新模糊效果（逐渐清晰，加重模糊）
        blur_radius = max(0.0, self.blur_max * (1 - self.animation_step / 10.0))
        self.blur_effect.setBlurRadius(blur_radius)
        
        # 逐渐减速（0.7秒完成，10步）
        if self.animation_step < 5:
            interval = 60  # 快速滚动
        else:
            interval = 80  # 减速
        
        self.animation_timer.setInterval(interval)
        
        # 结束动画（10步）
        if self.animation_step >= 10:
            self.stop_animation()

    def stop_animation(self):
        """仅在结果窗仍可见时提交一次点名。"""
        if not self.animation_running:
            return
        self.cancel_animation()
        if not self.name_dialog.isVisible():
            return
        self.name_dialog.update_content(self.get_next_name())

    def show_context_menu(self, pos):
        """显示右键菜单（设置 / 退出）"""
        self.menu.exec_(self.mapToGlobal(pos))

    def show_settings(self):
        self.sync_names()
        dlg = SettingsDialog(self.names_path, self)
        dlg.exec_()
        dlg.deleteLater()
        self.sync_names()   # 名单没变就什么都不做，不会清空本轮进度

    def close_program(self):
        """退出整个程序"""
        self.close()
        if self.name_dialog is not None:
            self.name_dialog.close()
        QApplication.quit()

    # ------------------ 鼠标拖拽和单击 ------------------
    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self.drag_pos = event.globalPos() - self.frameGeometry().topLeft()
            self.mouse_press_pos = event.globalPos()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent):
        if event.buttons() == Qt.LeftButton:
            self.move(event.globalPos() - self.drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            if (event.globalPos() - self.mouse_press_pos).manhattanLength() <= QApplication.startDragDistance():
                self.show_random_name()
            event.accept()

    def closeEvent(self, event):
        self.closed.emit()
        super().closeEvent(event)


# ------------------------------ 程序入口 ------------------------------
if __name__ == "__main__":
    if sys.argv[1:] == ["--check-sample-roster"]:
        sys.exit(0 if is_sample_roster(os.path.join(app_dir(), "names.txt")) else 1)
    import updater
    if len(sys.argv) in (3, 4) and sys.argv[1] == "--install-update":
        sys.exit(updater.install(sys.argv[2], "--handshake" in sys.argv))
    if sys.stderr is None:
        logger.addHandler(logging.NullHandler())
    # 高 DPI 属性必须在创建 QApplication 之前设置，否则 Qt 直接忽略
    configure_high_dpi()
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "picker.ico")))
    # 缩放：优先用 config.json 里的手动倍率，否则按屏幕高度自动（1080p 及以下为 1.0）
    apply_ui_scale_setting(load_config().get("ui_scale"))

    window = FloatingWindow()
    window.show()
    if "--smoke-test" in sys.argv or "--update-test" in sys.argv:
        # 让打包测试覆盖 Qt 平台插件、窗口显示和事件循环，不执行点名。
        QTimer.singleShot(500, lambda: app.exit(0 if window.isVisible() else 1))
    else:
        window.updates = updater.Updates(window, "--autostart" in sys.argv)
        if len(sys.argv) == 3 and sys.argv[1] == "--updated":
            QTimer.singleShot(1000, lambda: updater.acknowledge(sys.argv[2]) if window.isVisible() else None)
        if os.environ.get("NP_RESTART_SMOKE") == "1" and ("--updated" in sys.argv or "--rollback" in sys.argv):
            QTimer.singleShot(2200, app.quit)
        if "--rollback" in sys.argv:
            window.updates.manual_request = True
            window.updates.show_state("更新失败，已恢复上一版本")
    sys.exit(app.exec_())
