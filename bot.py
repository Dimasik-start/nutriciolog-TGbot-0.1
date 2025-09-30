import logging
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters,
    ContextTypes, CallbackQueryHandler
)

from config import *
from database import Database

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Инициализация базы данных
db = Database()

class TelegramBot:
    def __init__(self):
        self.application = Application.builder().token(BOT_TOKEN).build()
        self.setup_handlers()

    def setup_handlers(self):
        """Настройка обработчиков"""
        # Команды
        self.application.add_handler(CommandHandler("start", self.start))
        self.application.add_handler(CommandHandler("admin", self.admin_login))
        
        # Обработчики админ-панели
        self.application.add_handler(MessageHandler(filters.TEXT & filters.Regex(r'^➕ Добавить триггер$'), self.add_trigger_start))
        self.application.add_handler(MessageHandler(filters.TEXT & filters.Regex(r'^📋 Список триггеров$'), self.list_triggers))
        self.application.add_handler(MessageHandler(filters.TEXT & filters.Regex(r'^🗑️ Удалить триггер$'), self.delete_trigger_start))
        self.application.add_handler(MessageHandler(filters.TEXT & filters.Regex(r'^🚪 Выйти$'), self.admin_logout))
        
        # Callback обработчики
        self.application.add_handler(CallbackQueryHandler(self.handle_content_type, pattern="^(text|photo|video|document)$"))
        
        # Обработчики контента
        self.application.add_handler(MessageHandler(filters.PHOTO, self.handle_photo))
        self.application.add_handler(MessageHandler(filters.VIDEO, self.handle_video))
        self.application.add_handler(MessageHandler(filters.Document.ALL, self.handle_document))
        
        # Обработчик обычных сообщений (должен быть последним)
        self.application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик команды /start"""
        user = update.message.from_user
        welcome_text = f"""👋 Привет, {user.first_name}!

Я бот, который отвечает на специальные слова.

"""
        await update.message.reply_text(welcome_text)

    async def admin_login(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Вход в админ-панель"""
        user_id = update.message.from_user.id
        
        # Проверка сессии
        if db.is_admin_session_valid(user_id):
            await self.show_admin_menu(update, context)
            return
        
        await update.message.reply_text(
            "🔐 Введите пароль для доступа к админ-панели:",
            reply_markup=ReplyKeyboardRemove()
        )
        # Сохраняем состояние ожидания пароля
        context.user_data['waiting_for_password'] = True

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка обычных сообщений"""
        user_id = update.message.from_user.id
        text = update.message.text.strip()
        
        # Проверяем, ожидаем ли мы пароль
        if context.user_data.get('waiting_for_password'):
            if text == ADMIN_PASSWORD or user_id in ADMIN_USER_IDS:
                db.add_admin_session(user_id)
                context.user_data['waiting_for_password'] = False
                await update.message.reply_text("✅ Пароль верный! Добро пожаловать в админ-панель.")
                await self.show_admin_menu(update, context)
                return
            else:
                await update.message.reply_text("❌ Неверный пароль! Попробуйте снова или введите /start для выхода.")
                return
        
        # Проверяем, находимся ли мы в процессе добавления триггера
        if context.user_data.get('adding_trigger'):
            await self.add_trigger_word(update, context, text)
            return
            
        # Проверяем, находимся ли мы в процессе удаления триггера
        if context.user_data.get('deleting_trigger'):
            await self.delete_trigger_execute(update, context, text)
            return
            
        # Проверяем, находимся ли мы в процессе добавления текстового контента
        if context.user_data.get('adding_text_content'):
            await self.add_text_content(update, context, text)
            return
        
        # Обычная обработка триггерных слов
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
                logger.error(f"Error sending content: {e}")
        else:
            await update.message.reply_text("🤷‍♂️ Для этого слова нет привязанного контента")

    async def show_admin_menu(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать меню администратора"""
        keyboard = [
            ['➕ Добавить триггер', '📋 Список триггеров'],
            ['🗑️ Удалить триггер', '🚪 Выйти']
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        
        await update.message.reply_text(
            "👨‍💻 Админ-панель:\nВыберите действие:",
            reply_markup=reply_markup
        )

    async def add_trigger_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Начало добавления триггера"""
        context.user_data['adding_trigger'] = True
        await update.message.reply_text(
            "Введите слово-триггер:",
            reply_markup=ReplyKeyboardRemove()
        )

    async def add_trigger_word(self, update: Update, context: ContextTypes.DEFAULT_TYPE, word: str):
        """Добавление триггерного слова"""
        word = word.strip().lower()
        
        # Проверяем, существует ли уже такое слово
        existing_trigger = db.get_trigger(word)
        if existing_trigger:
            await update.message.reply_text(
                f"❌ Триггер '{word}' уже существует! Введите другое слово:"
            )
            return
        
        context.user_data['new_trigger_word'] = word
        context.user_data['adding_trigger'] = False
        
        # Показываем выбор типа контента
        keyboard = [
            [
                InlineKeyboardButton("📝 Текст", callback_data="text"),
                InlineKeyboardButton("🖼️ Фото", callback_data="photo"),
            ],
            [
                InlineKeyboardButton("🎥 Видео", callback_data="video"),
                InlineKeyboardButton("📎 Файл", callback_data="document"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            f"Выберите тип контента для слова '{word}':",
            reply_markup=reply_markup
        )

    async def handle_content_type(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка выбора типа контента"""
        query = update.callback_query
        await query.answer()
        
        content_type = query.data
        word = context.user_data.get('new_trigger_word')
        
        if not word:
            await query.edit_message_text("❌ Ошибка: слово не найдено")
            return
        
        context.user_data['new_trigger_type'] = content_type
        
        if content_type == 'text':
            await query.edit_message_text("Введите текст:")
            context.user_data['adding_text_content'] = True
        else:
            await query.edit_message_text(f"Отправьте {content_type}:")

    async def add_text_content(self, update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
        """Добавление текстового контента"""
        word = context.user_data.get('new_trigger_word')
        content_type = context.user_data.get('new_trigger_type')
        
        if db.add_trigger(word, content_type, text):
            await update.message.reply_text(f"✅ Триггер '{word}' успешно добавлен!")
        else:
            await update.message.reply_text("❌ Ошибка при добавлении триггера")
        
        # Очищаем состояние
        context.user_data.pop('new_trigger_word', None)
        context.user_data.pop('new_trigger_type', None)
        context.user_data.pop('adding_text_content', None)
        
        await self.show_admin_menu(update, context)

    async def handle_photo(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка фото"""
        if context.user_data.get('new_trigger_type') == 'photo':
            photo = update.message.photo[-1]
            file_id = photo.file_id
            word = context.user_data.get('new_trigger_word')
            
            if db.add_trigger(word, 'photo', file_id):
                await update.message.reply_text(f"✅ Триггер '{word}' с фото успешно добавлен!")
            else:
                await update.message.reply_text("❌ Ошибка при добавлении триггера")
            
            # Очищаем состояние
            context.user_data.pop('new_trigger_word', None)
            context.user_data.pop('new_trigger_type', None)
            
            await self.show_admin_menu(update, context)

    async def handle_video(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка видео"""
        if context.user_data.get('new_trigger_type') == 'video':
            video = update.message.video
            file_id = video.file_id
            word = context.user_data.get('new_trigger_word')
            
            if db.add_trigger(word, 'video', file_id):
                await update.message.reply_text(f"✅ Триггер '{word}' с видео успешно добавлен!")
            else:
                await update.message.reply_text("❌ Ошибка при добавлении триггера")
            
            # Очищаем состояние
            context.user_data.pop('new_trigger_word', None)
            context.user_data.pop('new_trigger_type', None)
            
            await self.show_admin_menu(update, context)

    async def handle_document(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка файла"""
        if context.user_data.get('new_trigger_type') == 'document':
            document = update.message.document
            file_id = document.file_id
            word = context.user_data.get('new_trigger_word')
            
            if db.add_trigger(word, 'document', file_id):
                await update.message.reply_text(f"✅ Триггер '{word}' с файлом успешно добавлен!")
            else:
                await update.message.reply_text("❌ Ошибка при добавлении триггера")
            
            # Очищаем состояние
            context.user_data.pop('new_trigger_word', None)
            context.user_data.pop('new_trigger_type', None)
            
            await self.show_admin_menu(update, context)

    async def list_triggers(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать список триггеров"""
        triggers = db.get_all_triggers()
        if triggers:
            trigger_list = "\n".join([f"• {word} ({type})" for word, type in triggers])
            await update.message.reply_text(f"📋 Список триггеров:\n{trigger_list}")
        else:
            await update.message.reply_text("📭 Триггеры не найдены")

    async def delete_trigger_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Начало удаления триггера"""
        context.user_data['deleting_trigger'] = True
        await update.message.reply_text(
            "Введите слово-триггер для удаления:",
            reply_markup=ReplyKeyboardRemove()
        )

    async def delete_trigger_execute(self, update: Update, context: ContextTypes.DEFAULT_TYPE, word: str):
        """Удаление триггера"""
        word = word.strip().lower()
        
        if db.delete_trigger(word):
            await update.message.reply_text(f"✅ Триггер '{word}' успешно удален!")
        else:
            await update.message.reply_text("❌ Триггер не найден!")
        
        # Очищаем состояние
        context.user_data.pop('deleting_trigger', None)
        
        await self.show_admin_menu(update, context)

    async def admin_logout(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Выход из админ-панели"""
        user_id = update.message.from_user.id
        db.clear_admin_session(user_id)
        
        # Очищаем все состояния
        for key in list(context.user_data.keys()):
            del context.user_data[key]
        
        await update.message.reply_text(
            "✅ Вы вышли из админ-панели",
            reply_markup=ReplyKeyboardRemove()
        )
        await self.start(update, context)

    def run(self):
        """Запуск бота"""
        print("Бот запущен...")
        self.application.run_polling(drop_pending_updates=True)

if __name__ == '__main__':
    bot = TelegramBot()
    bot.run()