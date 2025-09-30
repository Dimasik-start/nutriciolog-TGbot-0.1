import os
import logging
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters,
    ContextTypes, CallbackQueryHandler
)

# Настройки из переменных окружения
BOT_TOKEN = os.environ['BOT_TOKEN']  # Обязательная переменная
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'admin123')
ADMIN_USER_IDS = [int(x) for x in os.environ.get('ADMIN_USER_IDS', '').split(',') if x]

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

class Database:
    def __init__(self):
        import sqlite3
        self.conn = sqlite3.connect('bot.db', check_same_thread=False)
        self.init_db()

    def init_db(self):
        cursor = self.conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS triggers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                word TEXT UNIQUE NOT NULL,
                content_type TEXT NOT NULL,
                content_data TEXT NOT NULL
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS admin_sessions (
                user_id INTEGER PRIMARY KEY,
                expires_at TIMESTAMP
            )
        ''')
        self.conn.commit()

    def add_trigger(self, word, content_type, content_data):
        try:
            cursor = self.conn.cursor()
            cursor.execute(
                'INSERT INTO triggers (word, content_type, content_data) VALUES (?, ?, ?)',
                (word.lower(), content_type, content_data)
            )
            self.conn.commit()
            return True
        except:
            return False

    def get_trigger(self, word):
        cursor = self.conn.cursor()
        cursor.execute(
            'SELECT content_type, content_data FROM triggers WHERE word = ?',
            (word.lower(),)
        )
        result = cursor.fetchone()
        return {'content_type': result[0], 'content_data': result[1]} if result else None

    def delete_trigger(self, word):
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM triggers WHERE word = ?', (word.lower(),))
        self.conn.commit()
        return cursor.rowcount > 0

    def get_all_triggers(self):
        cursor = self.conn.cursor()
        cursor.execute('SELECT word, content_type FROM triggers ORDER BY word')
        return cursor.fetchall()

    def add_admin_session(self, user_id):
        from datetime import datetime, timedelta
        cursor = self.conn.cursor()
        expires = datetime.now() + timedelta(hours=24)
        cursor.execute(
            'INSERT OR REPLACE INTO admin_sessions (user_id, expires_at) VALUES (?, ?)',
            (user_id, expires)
        )
        self.conn.commit()

    def is_admin_session_valid(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute(
            'SELECT 1 FROM admin_sessions WHERE user_id = ? AND expires_at > datetime("now")',
            (user_id,)
        )
        return cursor.fetchone() is not None

    def clear_admin_session(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM admin_sessions WHERE user_id = ?', (user_id,))
        self.conn.commit()

db = Database()

class TelegramBot:
    def __init__(self):
        self.application = Application.builder().token(BOT_TOKEN).build()
        self.setup_handlers()

    def setup_handlers(self):
        self.application.add_handler(CommandHandler("start", self.start))
        self.application.add_handler(CommandHandler("admin", self.admin_login))
        
        self.application.add_handler(MessageHandler(filters.TEXT & filters.Regex(r'^➕ Добавить триггер$'), self.add_trigger_start))
        self.application.add_handler(MessageHandler(filters.TEXT & filters.Regex(r'^📋 Список триггеров$'), self.list_triggers))
        self.application.add_handler(MessageHandler(filters.TEXT & filters.Regex(r'^🗑️ Удалить триггер$'), self.delete_trigger_start))
        self.application.add_handler(MessageHandler(filters.TEXT & filters.Regex(r'^🚪 Выйти$'), self.admin_logout))
        
        self.application.add_handler(CallbackQueryHandler(self.handle_content_type, pattern="^(text|photo|video|document)$"))
        self.application.add_handler(MessageHandler(filters.PHOTO, self.handle_photo))
        self.application.add_handler(MessageHandler(filters.VIDEO, self.handle_video))
        self.application.add_handler(MessageHandler(filters.Document.ALL, self.handle_document))
        self.application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.message.from_user
        welcome_text = f"""👋 Привет, {user.first_name}!

Я бот, который отвечает на специальные слова.

Просто напиши любое слово, и если для него есть привязанный контент - я его отправлю!

Для доступа к админ-панели используй /admin
"""
        await update.message.reply_text(welcome_text)

    async def admin_login(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.message.from_user.id
        
        if db.is_admin_session_valid(user_id):
            await self.show_admin_menu(update, context)
            return
        
        await update.message.reply_text("🔐 Введите пароль для доступа к админ-панели:")
        context.user_data['waiting_for_password'] = True

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.message.from_user.id
        text = update.message.text.strip()
        
        if context.user_data.get('waiting_for_password'):
            if text == ADMIN_PASSWORD or user_id in ADMIN_USER_IDS:
                db.add_admin_session(user_id)
                context.user_data['waiting_for_password'] = False
                await update.message.reply_text("✅ Пароль верный! Добро пожаловать в админ-панель.")
                await self.show_admin_menu(update, context)
                return
            else:
                await update.message.reply_text("❌ Неверный пароль! Попробуйте снова.")
                return
        
        if context.user_data.get('adding_trigger'):
            await self.add_trigger_word(update, context, text)
            return
            
        if context.user_data.get('deleting_trigger'):
            await self.delete_trigger_execute(update, context, text)
            return
            
        if context.user_data.get('adding_text_content'):
            await self.add_text_content(update, context, text)
            return
        
        trigger = db.get_trigger(text.lower())
        
        if trigger:
            content_type = trigger['content_type']
            content_data = trigger['content_data']
            
            try:
                if content_type == 'text':
                    await update.message.reply_text(content_data)
                elif content_type == 'photo':
                    await update.message.reply_photo(content_data)
                elif content_type == 'video':
                    await update.message.reply_video(content_data)
                elif content_type == 'document':
                    await update.message.reply_document(content_data)
            except Exception as e:
                await update.message.reply_text("❌ Ошибка при отправке контента")
        else:
            await update.message.reply_text("🤷‍♂️ Для этого слова нет привязанного контента")

    async def show_admin_menu(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        keyboard = [
            ['➕ Добавить триггер', '📋 Список триггеров'],
            ['🗑️ Удалить триггер', '🚪 Выйти']
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        await update.message.reply_text("👨‍💻 Админ-панель:", reply_markup=reply_markup)

    async def add_trigger_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        context.user_data['adding_trigger'] = True
        await update.message.reply_text("Введите слово-триггер:")

    async def add_trigger_word(self, update: Update, context: ContextTypes.DEFAULT_TYPE, word: str):
        word = word.strip().lower()
        
        if db.get_trigger(word):
            await update.message.reply_text(f"❌ Триггер '{word}' уже существует!")
            return
        
        context.user_data['new_trigger_word'] = word
        context.user_data['adding_trigger'] = False
        
        keyboard = [
            [InlineKeyboardButton("📝 Текст", callback_data="text"), InlineKeyboardButton("🖼️ Фото", callback_data="photo")],
            [InlineKeyboardButton("🎥 Видео", callback_data="video"), InlineKeyboardButton("📎 Файл", callback_data="document")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(f"Выберите тип контента для '{word}':", reply_markup=reply_markup)

    async def handle_content_type(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        
        content_type = query.data
        word = context.user_data.get('new_trigger_word')
        
        if not word:
            await query.edit_message_text("❌ Ошибка")
            return
        
        context.user_data['new_trigger_type'] = content_type
        
        if content_type == 'text':
            await query.edit_message_text("Введите текст:")
            context.user_data['adding_text_content'] = True
        else:
            await query.edit_message_text(f"Отправьте {content_type}:")

    async def add_text_content(self, update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
        word = context.user_data.get('new_trigger_word')
        content_type = context.user_data.get('new_trigger_type')
        
        if word and content_type and db.add_trigger(word, content_type, text):
            await update.message.reply_text(f"✅ Триггер '{word}' добавлен!")
        else:
            await update.message.reply_text("❌ Ошибка")
        
        context.user_data.clear()
        await self.show_admin_menu(update, context)

    async def handle_photo(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if context.user_data.get('new_trigger_type') == 'photo':
            photo = update.message.photo[-1]
            word = context.user_data.get('new_trigger_word')
            
            if word and db.add_trigger(word, 'photo', photo.file_id):
                await update.message.reply_text(f"✅ Триггер '{word}' с фото добавлен!")
            else:
                await update.message.reply_text("❌ Ошибка")
            
            context.user_data.clear()
            await self.show_admin_menu(update, context)

    async def handle_video(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if context.user_data.get('new_trigger_type') == 'video':
            video = update.message.video
            word = context.user_data.get('new_trigger_word')
            
            if word and db.add_trigger(word, 'video', video.file_id):
                await update.message.reply_text(f"✅ Триггер '{word}' с видео добавлен!")
            else:
                await update.message.reply_text("❌ Ошибка")
            
            context.user_data.clear()
            await self.show_admin_menu(update, context)

    async def handle_document(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if context.user_data.get('new_trigger_type') == 'document':
            document = update.message.document
            word = context.user_data.get('new_trigger_word')
            
            if word and db.add_trigger(word, 'document', document.file_id):
                await update.message.reply_text(f"✅ Триггер '{word}' с файлом добавлен!")
            else:
                await update.message.reply_text("❌ Ошибка")
            
            context.user_data.clear()
            await self.show_admin_menu(update, context)

    async def list_triggers(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        triggers = db.get_all_triggers()
        if triggers:
            trigger_list = "\n".join([f"• {word} ({type})" for word, type in triggers])
            await update.message.reply_text(f"📋 Триггеры:\n{trigger_list}")
        else:
            await update.message.reply_text("📭 Триггеры не найдены")

    async def delete_trigger_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        context.user_data['deleting_trigger'] = True
        await update.message.reply_text("Введите слово для удаления:")

    async def delete_trigger_execute(self, update: Update, context: ContextTypes.DEFAULT_TYPE, word: str):
        word = word.strip().lower()
        
        if db.delete_trigger(word):
            await update.message.reply_text(f"✅ Триггер '{word}' удален!")
        else:
            await update.message.reply_text("❌ Триггер не найден!")
        
        context.user_data.clear()
        await self.show_admin_menu(update, context)

    async def admin_logout(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        db.clear_admin_session(update.message.from_user.id)
        context.user_data.clear()
        await update.message.reply_text("✅ Вы вышли из админ-панели")
        await self.start(update, context)

def main():
    bot = TelegramBot()
    bot.application.run_polling()

if __name__ == '__main__':
    main()