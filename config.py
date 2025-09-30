import os
from dotenv import load_dotenv

load_dotenv()

# Конфигурация
BOT_TOKEN = os.getenv('BOT_TOKEN', '8205029743:AAGT2IfQjOtDxKTsinVlSeWmujGgS61sZqE')
ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', 'admin123')
ADMIN_USER_IDS = [int(x) for x in os.getenv('ADMIN_USER_IDS', '5955361145').split(',') if x]

# Состояния для FSM
(
    MAIN_MENU,
    AWAITING_PASSWORD,
    ADMIN_MENU,
    ADD_TRIGGER_WORD,
    ADD_CONTENT_TYPE,
    ADD_TEXT_CONTENT,
    ADD_PHOTO_CONTENT,
    ADD_VIDEO_CONTENT,
    ADD_DOCUMENT_CONTENT,
    DELETE_TRIGGER
) = range(10)