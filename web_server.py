import os
import sys
import re
from flask import Flask, request, jsonify, render_template, send_from_directory

def get_resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

template_dir = get_resource_path('templates')
app = Flask(__name__, template_folder=template_dir)

class ServerState:
    upload_dir = os.path.join(os.path.expanduser("~"), "Downloads")
    log_callback = None
    clipboard_text = ""
    clipboard_callback = None

def safe_unicode_filename(filename):
    filename = os.path.basename(filename)
    filename = re.sub(r'[\\/*?:"<>|]', '_', filename)
    return filename

def sanitize_relative_path(rel_path):
    if not rel_path:
        return ""
    parts = rel_path.replace("\\", "/").split("/")
    sanitized_parts = []
    for part in parts:
        part = part.strip()
        if not part or part == "." or part == "..":
            continue
        sanitized_parts.append(safe_unicode_filename(part))
    return os.path.join(*sanitized_parts) if sanitized_parts else ""

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    rel_path = request.form.get('relative_path', '')
    sanitized_rel_path = sanitize_relative_path(rel_path)
    if not sanitized_rel_path:
        sanitized_rel_path = safe_unicode_filename(file.filename)
        
    dest_path = os.path.join(ServerState.upload_dir, sanitized_rel_path)
    dest_dir = os.path.dirname(dest_path)
    
    try:
        os.makedirs(dest_dir, exist_ok=True)
        file.save(dest_path)
        
        size = os.path.getsize(dest_path)
        size_str = format_bytes(size)
        msg = f"[已保存] {sanitized_rel_path} ({size_str})"
        if ServerState.log_callback:
            ServerState.log_callback(msg)
            
        return jsonify({'success': True, 'path': sanitized_rel_path}), 200
    except Exception as e:
        error_msg = f"[上传错误] {sanitized_rel_path}: {str(e)}"
        if ServerState.log_callback:
            ServerState.log_callback(error_msg)
        return jsonify({'error': str(e)}), 500

@app.route('/api/files', methods=['GET'])
def list_files():
    file_list = []
    base_dir = ServerState.upload_dir
    if not os.path.exists(base_dir):
        return jsonify([])
    for root, dirs, files in os.walk(base_dir):
        for name in files:
            full_path = os.path.join(root, name)
            rel_path = os.path.relpath(full_path, base_dir)
            rel_path_web = rel_path.replace("\\", "/")
            try:
                stat = os.stat(full_path)
                size = stat.st_size
                mtime = stat.st_mtime
                file_list.append({
                    'name': name,
                    'path': rel_path_web,
                    'size': size,
                    'size_str': format_bytes(size),
                    'mtime': mtime
                })
            except Exception:
                pass
    file_list.sort(key=lambda x: x['mtime'], reverse=True)
    return jsonify(file_list)

@app.route('/api/download/<path:filename>')
def download_file_api(filename):
    try:
        return send_from_directory(ServerState.upload_dir, filename, as_attachment=True)
    except Exception as e:
        return jsonify({'error': str(e)}), 404

@app.route('/api/clipboard', methods=['GET', 'POST'])
def clipboard_api():
    if request.method == 'POST':
        data = request.get_json() or {}
        text = data.get('text', '')
        ServerState.clipboard_text = text
        if ServerState.clipboard_callback:
            ServerState.clipboard_callback(text)
        return jsonify({'success': True, 'text': text})
    else:
        return jsonify({'text': ServerState.clipboard_text})

def format_bytes(bytes):
    if bytes == 0:
        return '0 B'
    k = 1024
    sizes = ['B', 'KB', 'MB', 'GB', 'TB']
    import math
    i = int(math.floor(math.log(bytes) / math.log(k)))
    return f"{round(bytes / (k ** i), 2)} {sizes[i]}"
