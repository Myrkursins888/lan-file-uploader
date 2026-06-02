import os
import sys
import datetime
import socket
import webbrowser
from PySide6.QtCore import QObject, Signal, Qt
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QSpinBox, QPushButton, QFileDialog, QTextEdit,
    QFrame, QMessageBox, QScrollArea, QTabWidget
)
from PySide6.QtGui import QFont, QIcon, QDesktopServices
from werkzeug.serving import make_server
import threading

from web_server import app as flask_app, ServerState

class ServerSignaler(QObject):
    log_signal = Signal(str)
    clipboard_signal = Signal(str)

class ServerWorker:
    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.server = None
        self.thread = None

    def start(self):
        self.server = make_server(self.host, self.port, flask_app, threaded=True)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server = None
        if self.thread:
            self.thread.join(timeout=2)
            self.thread = None

def get_local_ips():
    ips = []
    try:
        hostname = socket.gethostname()
        _, _, ip_addresses = socket.gethostbyname_ex(hostname)
        for ip in ip_addresses:
            if not ip.startswith("127.") and ":" not in ip:
                ips.append(ip)
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        primary = s.getsockname()[0]
        s.close()
        if primary not in ips and not primary.startswith("127."):
            ips.append(primary)
    except Exception:
        pass
    return ips

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.signaler = ServerSignaler()
        self.signaler.log_signal.connect(self.add_log)
        self.signaler.clipboard_signal.connect(self.update_clipboard_text_from_web)
        ServerState.log_callback = self.signaler.log_signal.emit
        ServerState.clipboard_callback = self.signaler.clipboard_signal.emit
        
        self.init_ui()
        self.load_defaults()

    def init_ui(self):
        self.setWindowTitle("局域网快速上传与共享助手")
        self.resize(650, 680)
        self.setMinimumSize(550, 580)
        
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout(main_widget)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(10)

        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs)

        tab1 = QWidget()
        tab1_layout = QVBoxLayout(tab1)
        tab1_layout.setContentsMargins(10, 10, 10, 10)
        tab1_layout.setSpacing(12)

        title_label = QLabel("局域网文件传输服务")
        title_font = QFont("Microsoft YaHei", 14, QFont.Bold)
        title_label.setFont(title_font)
        title_label.setStyleSheet("color: #1e3a8a;")
        tab1_layout.addWidget(title_label)

        config_frame = QFrame()
        config_frame.setFrameShape(QFrame.StyledPanel)
        config_frame.setStyleSheet("QFrame { background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; }")
        config_layout = QVBoxLayout(config_frame)
        config_layout.setContentsMargins(12, 12, 12, 12)
        config_layout.setSpacing(10)

        config_title = QLabel("配置选项")
        config_title.setFont(QFont("Microsoft YaHei", 9, QFont.Bold))
        config_title.setStyleSheet("color: #475569; border: none; background: transparent;")
        config_layout.addWidget(config_title)

        port_layout = QHBoxLayout()
        port_label = QLabel("服务端口:")
        port_label.setStyleSheet("border: none; background: transparent;")
        port_label.setFixedWidth(80)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1024, 65535)
        self.port_spin.setValue(12345)
        self.port_spin.setStyleSheet("QSpinBox { padding: 5px; border: 1px solid #cbd5e1; border-radius: 4px; background: white; }")
        port_layout.addWidget(port_label)
        port_layout.addWidget(self.port_spin)
        config_layout.addLayout(port_layout)

        dir_layout = QHBoxLayout()
        dir_label = QLabel("接收目录:")
        dir_label.setStyleSheet("border: none; background: transparent;")
        dir_label.setFixedWidth(80)
        self.dir_input = QLineEdit()
        self.dir_input.setReadOnly(True)
        self.dir_input.setStyleSheet("QLineEdit { padding: 5px; border: 1px solid #cbd5e1; border-radius: 4px; background: #f1f5f9; }")
        self.browse_btn = QPushButton("浏览...")
        self.browse_btn.setStyleSheet("""
            QPushButton { padding: 6px 12px; background-color: #e2e8f0; border: 1px solid #cbd5e1; border-radius: 4px; }
            QPushButton:hover { background-color: #cbd5e1; }
        """)
        self.browse_btn.clicked.connect(self.browse_directory)
        dir_layout.addWidget(dir_label)
        dir_layout.addWidget(self.dir_input)
        dir_layout.addWidget(self.browse_btn)
        config_layout.addLayout(dir_layout)

        tab1_layout.addWidget(config_frame)

        self.control_btn = QPushButton("启动服务")
        self.control_btn.setFont(QFont("Microsoft YaHei", 11, QFont.Bold))
        self.control_btn.setFixedHeight(40)
        self.control_btn.setStyleSheet("""
            QPushButton { background-color: #2563eb; color: white; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #1d4ed8; }
            QPushButton:pressed { background-color: #1e40af; }
        """)
        self.control_btn.clicked.connect(self.toggle_server)
        tab1_layout.addWidget(self.control_btn)

        self.status_frame = QFrame()
        self.status_frame.setFrameShape(QFrame.StyledPanel)
        self.status_frame.setStyleSheet("QFrame { background-color: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 8px; }")
        self.status_layout = QVBoxLayout(self.status_frame)
        self.status_layout.setContentsMargins(12, 12, 12, 12)
        self.status_layout.setSpacing(8)
        
        status_header = QLabel("服务访问地址:")
        status_header.setFont(QFont("Microsoft YaHei", 9, QFont.Bold))
        status_header.setStyleSheet("color: #166534; border: none; background: transparent;")
        self.status_layout.addWidget(status_header)

        self.links_widget = QWidget()
        self.links_widget.setStyleSheet("border: none; background: transparent;")
        self.links_layout = QVBoxLayout(self.links_widget)
        self.links_layout.setContentsMargins(0, 0, 0, 0)
        self.links_layout.setSpacing(6)
        self.status_layout.addWidget(self.links_widget)

        tab1_layout.addWidget(self.status_frame)
        self.status_frame.setVisible(False)

        log_label = QLabel("传输日志:")
        log_label.setFont(QFont("Microsoft YaHei", 9, QFont.Bold))
        log_label.setStyleSheet("color: #475569;")
        tab1_layout.addWidget(log_label)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setStyleSheet("""
            QTextEdit { 
                background-color: #1e293b; 
                color: #f8fafc; 
                font-family: 'Consolas', 'Courier New', monospace; 
                font-size: 11px; 
                border-radius: 6px; 
                border: 1px solid #334155;
                padding: 10px;
            }
        """)
        tab1_layout.addWidget(self.log_text)

        footer_layout = QHBoxLayout()
        self.open_dir_btn = QPushButton("打开接收目录")
        self.open_dir_btn.setStyleSheet("""
            QPushButton { padding: 6px 12px; background-color: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 4px; color: #334155; }
            QPushButton:hover { background-color: #e2e8f0; }
        """)
        self.open_dir_btn.clicked.connect(self.open_upload_dir)
        
        self.clear_log_btn = QPushButton("清空日志")
        self.clear_log_btn.setStyleSheet("""
            QPushButton { padding: 6px 12px; background-color: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 4px; color: #334155; }
            QPushButton:hover { background-color: #e2e8f0; }
        """)
        self.clear_log_btn.clicked.connect(self.log_text.clear)

        footer_layout.addWidget(self.open_dir_btn)
        footer_layout.addStretch()
        footer_layout.addWidget(self.clear_log_btn)
        tab1_layout.addLayout(footer_layout)

        tab2 = QWidget()
        tab2_layout = QVBoxLayout(tab2)
        tab2_layout.setContentsMargins(15, 15, 15, 15)
        tab2_layout.setSpacing(12)

        clip_title = QLabel("共享剪贴板 (双向实时同步)")
        clip_title.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        clip_title.setStyleSheet("color: #1e3a8a;")
        tab2_layout.addWidget(clip_title)

        self.clip_text_edit = QTextEdit()
        self.clip_text_edit.setPlaceholderText("在此输入或粘贴文本，局域网内的其他设备刷新网页即可看到；网页端修改后，这里会实时同步。")
        self.clip_text_edit.setStyleSheet("""
            QTextEdit { 
                padding: 10px; 
                border: 1px solid #cbd5e1; 
                border-radius: 6px; 
                background: white; 
                font-family: 'Microsoft YaHei';
                font-size: 12px;
            }
        """)
        tab2_layout.addWidget(self.clip_text_edit)

        clip_btn_layout = QHBoxLayout()
        self.clip_copy_btn = QPushButton("复制内容")
        self.clip_copy_btn.setStyleSheet("""
            QPushButton { padding: 6px 15px; background-color: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 4px; color: #334155; }
            QPushButton:hover { background-color: #e2e8f0; }
        """)
        self.clip_copy_btn.clicked.connect(self.copy_clipboard_to_local)
        
        self.clip_save_btn = QPushButton("保存并广播")
        self.clip_save_btn.setStyleSheet("""
            QPushButton { padding: 6px 15px; background-color: #2563eb; border: none; border-radius: 4px; color: white; font-weight: bold; }
            QPushButton:hover { background-color: #1d4ed8; }
        """)
        self.clip_save_btn.clicked.connect(self.save_clipboard_from_gui)

        clip_btn_layout.addWidget(self.clip_copy_btn)
        clip_btn_layout.addStretch()
        clip_btn_layout.addWidget(self.clip_save_btn)
        tab2_layout.addLayout(clip_btn_layout)

        self.tabs.addTab(tab1, "文件传输控制台")
        self.tabs.addTab(tab2, "共享剪贴板")

    def update_clipboard_text_from_web(self, text):
        if self.clip_text_edit.toPlainText() != text:
            self.clip_text_edit.blockSignals(True)
            self.clip_text_edit.setPlainText(text)
            self.clip_text_edit.blockSignals(False)
            self.add_log("[剪贴板] 收到来自网页端的内容更新")

    def save_clipboard_from_gui(self):
        text = self.clip_text_edit.toPlainText()
        ServerState.clipboard_text = text
        self.add_log("[剪贴板] 本地内容已保存并广播")

    def copy_clipboard_to_local(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(self.clip_text_edit.toPlainText())
        self.add_log("[剪贴板] 内容已复制到本地系统剪切板")

    def load_defaults(self):
        try:
            if getattr(sys, 'frozen', False):
                base_dir = os.path.dirname(sys.executable)
            else:
                base_dir = os.path.dirname(os.path.abspath(__file__))
        except Exception:
            base_dir = os.path.abspath(".")
        
        default_dir = os.path.join(base_dir, "uploads")
        os.makedirs(default_dir, exist_ok=True)
        self.dir_input.setText(default_dir)
        ServerState.upload_dir = default_dir
        self.add_log(f"[系统初始化] 默认接收目录: {default_dir}")

    def browse_directory(self):
        selected_dir = QFileDialog.getExistingDirectory(self, "选择接收保存目录", self.dir_input.text())
        if selected_dir:
            self.dir_input.setText(selected_dir)
            ServerState.upload_dir = selected_dir
            self.add_log(f"[目录变更] 接收目录已设置为: {selected_dir}")

    def add_log(self, text):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {text}")

    def open_upload_dir(self):
        path = self.dir_input.text()
        if os.path.exists(path):
            QDesktopServices.openUrl(f"file:///{path}")
        else:
            QMessageBox.warning(self, "警告", "目录不存在，无法打开！")

    def toggle_server(self):
        if self.worker is None:
            self.start_server()
        else:
            self.stop_server()

    def start_server(self):
        port = self.port_spin.value()
        
        try:
            test_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            test_socket.bind(("0.0.0.0", port))
            test_socket.close()
        except Exception:
            QMessageBox.critical(self, "错误", f"端口 {port} 已被占用，请更换端口！")
            return

        self.worker = ServerWorker("0.0.0.0", port)
        try:
            self.worker.start()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"无法启动服务: {str(e)}")
            self.worker = None
            return

        self.port_spin.setEnabled(False)
        self.browse_btn.setEnabled(False)
        self.control_btn.setText("停止服务")
        self.control_btn.setStyleSheet("""
            QPushButton { background-color: #dc2626; color: white; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #b91c1c; }
            QPushButton:pressed { background-color: #991b1b; }
        """)

        self.update_links_ui(port)
        self.status_frame.setVisible(True)
        self.add_log(f"[服务已启动] 正在监听端口: {port}")

    def stop_server(self):
        if self.worker:
            self.worker.stop()
            self.worker = None

        self.port_spin.setEnabled(True)
        self.browse_btn.setEnabled(True)
        self.control_btn.setText("启动服务")
        self.control_btn.setStyleSheet("""
            QPushButton { background-color: #2563eb; color: white; border-radius: 6px; border: none; }
            QPushButton:hover { background-color: #1d4ed8; }
            QPushButton:pressed { background-color: #1e40af; }
        """)
        
        self.status_frame.setVisible(False)
        self.add_log("[服务已停止]")

    def update_links_ui(self, port):
        while self.links_layout.count():
            item = self.links_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        links = []
        links.append(f"http://127.0.0.1:{port}")
        for ip in get_local_ips():
            links.append(f"http://{ip}:{port}")

        for link in links:
            h_layout = QHBoxLayout()
            h_layout.setContentsMargins(0, 0, 0, 0)
            
            link_label = QLabel(f'<a href="{link}" style="color: #2563eb; font-weight: bold; text-decoration: none;">{link}</a>')
            link_label.setOpenExternalLinks(True)
            link_label.setFont(QFont("Microsoft YaHei", 10))
            h_layout.addWidget(link_label)
            
            copy_btn = QPushButton("复制")
            copy_btn.setFixedWidth(50)
            copy_btn.setStyleSheet("""
                QPushButton { padding: 2px 5px; background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 4px; font-size: 11px; }
                QPushButton:hover { background-color: #f1f5f9; }
            """)
            copy_btn.clicked.connect(lambda checked, l=link: self.copy_to_clipboard(l))
            h_layout.addWidget(copy_btn)
            
            container = QWidget()
            container.setLayout(h_layout)
            container.setStyleSheet("border: none; background: transparent;")
            self.links_layout.addWidget(container)

    def copy_to_clipboard(self, text):
        clipboard = QApplication.clipboard()
        clipboard.setText(text)
        self.add_log(f"[系统] 已复制地址到剪贴板: {text}")

    def closeEvent(self, event):
        self.stop_server()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    font = QFont("Microsoft YaHei", 9)
    app.setFont(font)
    
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
