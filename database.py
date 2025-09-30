import sqlite3
import json
from typing import Optional, Dict, Any
from datetime import datetime, timedelta

class Database:
    def __init__(self, db_path='bot_database.db'):
        self.db_path = db_path
        self.init_db()

    def init_db(self):
        """Инициализация базы данных"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Таблица для триггерных слов и контента
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS triggers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    word TEXT UNIQUE NOT NULL,
                    content_type TEXT NOT NULL,
                    content_data TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Таблица для сессий администраторов
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS admin_sessions (
                    user_id INTEGER PRIMARY KEY,
                    expires_at TIMESTAMP
                )
            ''')
            
            conn.commit()

    def add_trigger(self, word: str, content_type: str, content_data: str) -> bool:
        """Добавление нового триггера"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    'INSERT INTO triggers (word, content_type, content_data) VALUES (?, ?, ?)',
                    (word.lower(), content_type, content_data)
                )
                conn.commit()
                return True
        except sqlite3.IntegrityError:
            return False

    def get_trigger(self, word: str) -> Optional[Dict[str, Any]]:
        """Получение триггера по слову"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                'SELECT content_type, content_data FROM triggers WHERE word = ?',
                (word.lower(),)
            )
            result = cursor.fetchone()
            
            if result:
                return {
                    'content_type': result[0],
                    'content_data': result[1]
                }
            return None

    def delete_trigger(self, word: str) -> bool:
        """Удаление триггера"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM triggers WHERE word = ?', (word.lower(),))
            conn.commit()
            return cursor.rowcount > 0

    def get_all_triggers(self) -> list:
        """Получение всех триггеров"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT word, content_type FROM triggers ORDER BY word')
            return cursor.fetchall()

    def add_admin_session(self, user_id: int, expires_hours: int = 24):
        """Добавление сессии администратора"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            # Исправленный запрос
            expires_time = datetime.now() + timedelta(hours=expires_hours)
            cursor.execute(
                'INSERT OR REPLACE INTO admin_sessions (user_id, expires_at) VALUES (?, ?)',
                (user_id, expires_time)
            )
            conn.commit()

    def is_admin_session_valid(self, user_id: int) -> bool:
        """Проверка валидности сессии администратора"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                'SELECT 1 FROM admin_sessions WHERE user_id = ? AND expires_at > datetime("now")',
                (user_id,)
            )
            return cursor.fetchone() is not None

    def clear_admin_session(self, user_id: int):
        """Очистка сессии администратора"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM admin_sessions WHERE user_id = ?', (user_id,))
            conn.commit()