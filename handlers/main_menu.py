from aiogram import Bot
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from state.register import RegisterState
from utils.database import Database
from keyboards.inline_menu_kb import interlinemenu
from fluentogram import TranslatorRunner
import re
import os
import asyncio


async def main_menu(message: Message, state: FSMContext, bot: Bot, i18n: TranslatorRunner):
    """
    📱 Главное меню бота с проверкой регистрации и блокировки пользователя
    """
    try:
        # Инициализация базы данных
        db = Database(os.getenv('DATABASE_NAME'))

        # Проверка существования пользователя в базе
        user = db.select_user_id(message.from_user.id)

        if user:
            # 🔒 Проверка блокировки аккаунта
            if user[5] == 'Y':  # user[5] - это поле blocked
                blocked_text = i18n.main.menu.blocked()

                await bot.send_message(
                    chat_id=message.from_user.id,
                    text=blocked_text,
                    parse_mode='HTML'
                )
                return

            # 📊 Пользователь зарегистрирован и не заблокирован - показываем главное меню
            welcome_text = i18n.main.menu.welcome(
                user=message.from_user.first_name,
                username=f"@{message.from_user.username}" if message.from_user.username else ""
            )

            await bot.send_message(
                chat_id=message.from_user.id,
                text=welcome_text,
                reply_markup=interlinemenu(i18n),
                parse_mode='HTML'
            )

        else:
            # ⚠️ Пользователь не найден - просим зарегистрироваться
            registration_text = i18n.main.menu.registration.required()

            await bot.send_message(
                chat_id=message.from_user.id,
                text=registration_text,
                parse_mode='HTML'
            )

    except Exception as e:
        # 🚨 Обработка ошибок
        error_text = i18n.main.menu.error()

        await bot.send_message(
            chat_id=message.from_user.id,
            text=error_text,
            parse_mode='HTML'
        )

        # Логирование ошибки
        print(f"❌ Ошибка в main_menu: {e}")


async def quick_main_menu(call, bot: Bot, i18n: TranslatorRunner):
    """
    ⚡ Быстрый вызов главного меню для callback обработчиков с проверкой блокировки
    """
    try:
        db = Database(os.getenv('DATABASE_NAME'))
        user = db.select_user_id(call.from_user.id)

        if user:
            # 🔒 Проверка блокировки аккаунта
            if user[5] == 'Y':
                blocked_text = i18n.main.menu.blocked()

                await bot.send_message(
                    chat_id=call.from_user.id,
                    text=blocked_text,
                    parse_mode='HTML'
                )
                await call.answer("🚫 Аккаунт заблокирован")
                return

            welcome_text = i18n.main.menu.welcome(
                user=call.from_user.first_name,
                username=f"@{call.from_user.username}" if call.from_user.username else ""
            )

            await bot.send_message(
                chat_id=call.from_user.id,
                text=welcome_text,
                reply_markup=interlinemenu(i18n),
                parse_mode='HTML'
            )
        else:
            await bot.send_message(
                chat_id=call.from_user.id,
                text=i18n.main.menu.registration.required(),
                parse_mode='HTML'
            )

    except Exception as e:
        await bot.send_message(
            chat_id=call.from_user.id,
            text=i18n.main.menu.error(),
            parse_mode='HTML'
        )
        print(f"❌ Ошибка в quick_main_menu: {e}")


async def edit_to_main_menu(call, bot: Bot, i18n: TranslatorRunner):
    """
    ✏️ Редактирование сообщения для перехода в главное меню с проверкой блокировки
    """
    try:
        db = Database(os.getenv('DATABASE_NAME'))
        user = db.select_user_id(call.from_user.id)

        if user:
            # 🔒 Проверка блокировки аккаунта
            if user[5] == 'Y':
                blocked_text = i18n.main.menu.blocked()

                await call.message.edit_text(
                    text=blocked_text,
                    parse_mode='HTML'
                )
                await call.answer("🚫 Аккаунт заблокирован")
                return

            welcome_text = i18n.main.menu.welcome(
                user=call.from_user.first_name,
                username=f"@{call.from_user.username}" if call.from_user.username else ""
            )

            await call.message.edit_text(
                text=welcome_text,
                reply_markup=interlinemenu(i18n),
                parse_mode='HTML'
            )
        else:
            await call.message.edit_text(
                text=i18n.main.menu.registration.required(),
                parse_mode='HTML'
            )

    except Exception as e:
        await call.message.edit_text(
            text=i18n.main.menu.error(),
            parse_mode='HTML'
        )
        print(f"❌ Ошибка при редактировании в главное меню: {e}")


async def check_user_blocked(user_id: int) -> bool:
    """
    🔍 Проверка блокировки пользователя
    Возвращает True если пользователь заблокирован, False если нет
    """
    try:
        db = Database(os.getenv('DATABASE_NAME'))
        user = db.select_user_id(user_id)

        if user and user[5] == 'Y':
            return True
        return False

    except Exception as e:
        print(f"❌ Ошибка при проверке блокировки: {e}")
        return False


async def check_user_registered(user_id: int) -> bool:
    """
    🔍 Проверка регистрации пользователя
    Возвращает True если пользователь зарегистрирован, False если нет
    """
    try:
        db = Database(os.getenv('DATABASE_NAME'))
        user = db.select_user_id(user_id)
        return user is not None

    except Exception as e:
        print(f"❌ Ошибка при проверке регистрации: {e}")
        return False