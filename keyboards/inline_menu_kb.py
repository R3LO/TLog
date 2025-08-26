from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardMarkup
from fluentogram import TranslatorRunner


def interlinemenu(i18n: TranslatorRunner) -> InlineKeyboardMarkup:
    """Главное меню с эмодзи и поддержкой двух языков"""
    kb = InlineKeyboardBuilder()

    # Первый ряд - Загрузка/скачивание
    kb.button(text=i18n.upload.log(), callback_data='upload')
    kb.button(text=i18n.download.log(), callback_data='download')

    # Второй ряд - Рейтинги и награды
    kb.button(text=i18n.users.ratings(), callback_data='ranking')
    kb.button(text=i18n.my.awards(), callback_data='awards')

    # Третий ряд - Статистика и профиль
    kb.button(text=i18n.worked.statistics(), callback_data='log_info')
    kb.button(text=i18n.profile(), callback_data='profile')

    # Четвертый ряд - Утилиты
    kb.button(text=i18n.utilites.title(), callback_data='menu_utilites')
    kb.button(text=i18n.wipe.log(), callback_data='wipe_log')

    # Пятый ряд - Помощь и конвертация
    kb.button(text=i18n.menu.help(), callback_data='menu_help')
    kb.button(text=i18n.support(), callback_data='support')

    # Шестой ряд - Внешняя ссылка
    kb.button(text=i18n.telegram.channel(), url='https://t.me/QO100RUSSIA/2')

    # Настройка расположения кнопок (2 в ряд)
    kb.adjust(2, 2, 2, 2, 2, 1)

    return kb.as_markup()


def main_menu(i18n: TranslatorRunner) -> InlineKeyboardMarkup:
    """Альтернативная версия главного меню (если нужно)"""
    return interlinemenu(i18n)