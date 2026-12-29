"""Create or reset an admin account.   python tools/create_admin.py <username> [password]"""
import os as _os
_ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_os.chdir(_ROOT)

import sys, os, getpass
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from werkzeug.security import generate_password_hash
import db
db.init()
user = sys.argv[1] if len(sys.argv) > 1 else input("username: ")
pw = sys.argv[2] if len(sys.argv) > 2 else getpass.getpass("password (min 8 chars): ")
if len(pw) < 8: sys.exit("password too short")
db.run("INSERT INTO admins(username,pw_hash,created) VALUES(?,?,?) ON CONFLICT(username) DO UPDATE SET pw_hash=excluded.pw_hash",
       (user, generate_password_hash(pw), db.now()))
print("saved admin", user)
