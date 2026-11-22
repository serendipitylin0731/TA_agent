"""Offline provisioning after an operator has verified the user's identity."""
import argparse
import getpass
import sqlite3
import time

from dotenv import load_dotenv
from app import db
from app.main import email_address


def main():
    parser = argparse.ArgumentParser(description='本地核实校园身份后创建账号；不发送邮件')
    parser.add_argument('--email', required=True)
    parser.add_argument('--username', required=True)
    parser.add_argument('--role', choices=['student', 'teacher'], default='student')
    args = parser.parse_args()
    load_dotenv()
    if not 2 <= len(args.username.strip()) <= 32:
        parser.error('用户名需要2至32个字符')
    email = email_address(args.email)
    password = getpass.getpass('初始密码（至少12位）: ')
    if len(password) < 12 or password == db.DEMO_PASSWORD:
        parser.error('请使用至少12位的独立密码')
    if password != getpass.getpass('再次输入: '):
        parser.error('两次密码不一致')
    db.init_db()
    try:
        with db.connect() as conn:
            conn.execute('INSERT INTO users(email,username,password,role,created_at) VALUES(?,?,?,?,?)',
                         (email, args.username.strip(), db.password_hash(password), args.role, time.time()))
    except sqlite3.IntegrityError:
        parser.error('邮箱或用户名已存在；脚本不会覆盖已有账户')
    print(f'已创建{args.role}账号：{email}')


if __name__ == '__main__':
    main()
