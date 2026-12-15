# -*- coding: utf-8 -*-
"""L0 路径常量、DEFAULT_SETTINGS、安全常量、能力白名单。

本文件是 svc_dashboard.py 按职责切分后的源码正本之一；install() 按 _segments.json 的顺序把各 SEGMENT 注入同一命名空间。
"""

import os as _os
import sys as _sys
if getattr(_sys, 'frozen', False):
    # PyInstaller 冻结模式：ROOT 锚定 exe 所在目录（config 与 exe 同级，便携式），
    # 只读资源（i18n）在解包目录 _MEIPASS 内
    __file__ = _sys.executable
    _RESOURCE_ROOT = _os.path.dirname(_os.path.abspath(_sys.executable)) if not getattr(_sys, '_MEIPASS', '') else _sys._MEIPASS
else:
    __file__ = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "svc_dashboard.py")
    _RESOURCE_ROOT = ''
del _os


from app import kernel as K  # noqa: F401

# <<<SEGMENT:S001|21-116>>>
import collections
import copy
import html as html_lib
import hashlib
import hmac
import http.client
import ipaddress
import json
import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from pathlib import Path
ROOT = Path(__file__).resolve().parent
I18N_DIR = (Path(_RESOURCE_ROOT) if _RESOURCE_ROOT else ROOT) / 'i18n'
del _sys
del _RESOURCE_ROOT
PLUGIN_DIR = ROOT / 'config' / 'plugins'
INSTANCE_DIR = ROOT / 'config' / 'instances'
INSTANCE_BACKUP_DIR = ROOT / 'config' / 'instance_backups'
SETTINGS_FILE = ROOT / 'config' / 'settings.json'
CARDS_DIR = ROOT / 'config' / 'cards'
QUERIES_FILE = ROOT / 'config' / 'queries.json'
SCHEMES_DIR = ROOT / 'config' / 'schemes'
TARGET_CACHE_DIR = ROOT / 'config' / 'cache' / 'targets'
BACKUP_ROOT = ROOT / 'config' / 'backups'
CARD_BACKUP_DIR = BACKUP_ROOT / 'cards'
SCHEME_BACKUP_DIR = BACKUP_ROOT / 'schemes'
MIGRATION_BACKUP_DIR = BACKUP_ROOT / 'migration'
QUERY_BACKUP_DIR = BACKUP_ROOT / 'queries'
THEME_DIR = ROOT / 'config' / 'themes'
THEME_BACKUP_DIR = ROOT / 'config' / 'theme_backups'
BACKUP_DIR = ROOT / 'config' / 'plugin_backups'
APP_VERSION = '1.0.26'
CONFIG_VERSION = 3
CARD_SCHEMA_VERSION = 3
QUERY_SCHEMA_VERSION = 1
CARD_BACKUP_LIMIT = 20
BACKUP_RETENTION_LIMIT = 200
BACKUP_RETENTION_DAYS = 30
BACKUP_TRASH_DIR = ROOT / 'config' / 'trash'
_PRUNE_BATCH = 20
REPOS_FILE = ROOT / 'config' / 'repositories.json'
LEGACY_PLUGIN_REPOS_FILE = ROOT / 'config' / 'plugin_repos.json'
LEGACY_THEME_REPOS_FILE = ROOT / 'config' / 'theme_repos.json'
DEFAULT_SETTINGS = {'host': '127.0.0.1', 'port': 8765, 'refreshMs': 15000, 'openBrowser': True, 'defaultWidth': 360, 'masonryMinColWidth': 280, 'configVersion': CONFIG_VERSION, 'instanceOrder': [], 'pluginGroupOrder': [], 'lanAccess': False, 'requireToken': True, 'accessTokenHash': '', 'allowedReadPaths': [], 'allowedHosts': ['ipinfo.io', 'api.ipify.org', 'api.open-meteo.com', 'api.github.com'], 'requireSha256': False, 'allowRemotePluginEdits': False, 'allowLanRestart': False, 'tray': True, '_securityMigrated': False}
SECURITY_SETTING_KEYS = ('lanAccess', 'requireToken', 'accessTokenHash', 'password', 'allowedReadPaths', 'allowedHosts', 'requireSha256', 'allowRemotePluginEdits', 'allowLocalArbitraryCommands', 'allowLanRestart')
CAPABILITY_STEP_TYPES = ('command', 'service', 'file', 'http', 'foreach')
ALLOW_LOCAL_CAPABILITY_KEY = 'allowLocalArbitraryCommands'
REMOTE_ALWAYS_DENY_PATHS = ('/api/plugin/update', '/api/theme/update', '/api/restore', '/api/plugin/restore-default', '/api/theme/restore', '/api/instance/restore', '/api/scheme/restore', '/api/backup/cleanup')
REMOTE_COMMAND_CHECK_PATHS = ()
# <<<END:S001>>>

