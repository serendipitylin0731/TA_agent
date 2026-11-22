"""Run with: python -m scripts.cleanup"""
from dotenv import load_dotenv
from app import db

if __name__ == '__main__':
    load_dotenv()
    db.init_db()
    db.cleanup()
    print('已完成过期会话、消息、附件和审计清理。')
