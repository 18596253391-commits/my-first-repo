import os
import shutil
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import web_app  # noqa: E402

# Vercel 无服务器环境仅 /tmp 可写：冷启动时将 5 个数据库目录复制到 /tmp
if os.environ.get("VERCEL"):
    tmp_root = "/tmp/minidb_data"
    os.makedirs(tmp_root, exist_ok=True)
    for key, cfg in web_app.SYSTEMS.items():
        src_dir = cfg["data_dir"]
        dst_dir = os.path.join(tmp_root, key)
        if not os.path.exists(dst_dir):
            if os.path.exists(src_dir):
                shutil.copytree(src_dir, dst_dir)
            else:
                os.makedirs(dst_dir, exist_ok=True)
        cfg["data_dir"] = dst_dir
    web_app.DB_CACHE.clear()

app = web_app.app
