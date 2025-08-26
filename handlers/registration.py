from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from state.register import RegisterState
from utils.database import Database
from fluentogram import TranslatorRunner
import os
import re

router = Router()

@router.callback_query(F.data == "start_registration")
async def start_registration_handler(callback: CallbackQuery, state: FSMContext, bot: Bot, i18n: TranslatorRunner):
    """Обработчик кнопки регистрации с проверкой блокировки"""
    try:
        db = Database(os.getenv('DATABASE_NAME'))

        # Проверяем, не заблокирован ли пользователь
        user = db.select_user_id(callback.from_user.id)
        if user and user[5] == 'Y':  # user[5] - поле blocked
            blocked_text = i18n.get("registration-blocked")
            await callback.message.edit_text(blocked_text, parse_mode='HTML')
            await callback.answer("🚫 Аккаунт заблокирован", show_alert=True)
            return

        # Проверяем, не зарегистрирован ли уже пользователь
        if user:
            already_registered_text = i18n.get(
                "registration-already-registered",
                call_sign=user[1],  # user[1] - поле user_call
                user_name=user[2]   # user[2] - поле user_name
            )
            await callback.message.edit_text(already_registered_text, parse_mode='HTML')
            await callback.answer("✅ Вы уже зарегистрированы")
            return

        # Начинаем процесс регистрации
        await state.set_state(RegisterState.call_sign)

        instruction_text = i18n.get("registration-enter-call-sign")
        await callback.message.edit_text(instruction_text, parse_mode='HTML')
        await callback.answer()

    except Exception as e:
        error_text = i18n.get("registration-error")
        await callback.message.edit_text(error_text, parse_mode='HTML')
        await callback.answer("❌ Ошибка при регистрации")
        print(f"❌ Ошибка в start_registration_handler: {e}")

@router.message(RegisterState.call_sign)
async def process_call_sign(message: Message, state: FSMContext, i18n: TranslatorRunner):
    """Обработка ввода позывного с проверкой блокировки"""
    try:
        # Проверяем, не заблокирован ли пользователь во время регистрации
        db = Database(os.getenv('DATABASE_NAME'))
        user = db.select_user_id(message.from_user.id)
        if user and user[5] == 'Y':
            blocked_text = i18n.get("registration-blocked")
            await message.answer(blocked_text, parse_mode='HTML')
            await state.clear()
            return

        call_sign = message.text.strip().upper()

        # Валидация позывного
        if not re.match(r'^[A-Z0-9]{3,15}$', call_sign):
            error_text = i18n.get("registration-invalid-call-sign")
            await message.answer(error_text, parse_mode='HTML')
            return

        # Проверяем, не занят ли позывной
        existing_user = db.select_user_by_call_sign(call_sign)
        if existing_user:
            # Проверяем, не заблокирован ли пользователь с этим позывным
            if existing_user[5] == 'Y':
                error_text = i18n.get("registration-call-sign-blocked")
                await message.answer(error_text, parse_mode='HTML')
            else:
                error_text = i18n.get("registration-call-sign-taken")
                await message.answer(error_text, parse_mode='HTML')
            return

        # Сохраняем позывной и запрашиваем имя
        await state.update_data(call_sign=call_sign)
        await state.set_state(RegisterState.waiting_for_user_name)

        instruction_text = i18n.get("registration-enter-name")
        await message.answer(instruction_text, parse_mode='HTML')

    except Exception as e:
        error_text = i18n.get("registration-error")
        await message.answer(error_text, parse_mode='HTML')
        print(f"❌ Ошибка в process_call_sign: {e}")

@router.message(RegisterState.user_name)
async def process_user_name(message: Message, state: FSMContext, bot: Bot, i18n: TranslatorRunner):
    """Обработка ввода имени и завершение регистрации с проверкой блокировки"""
    try:
        # Проверяем, не заблокирован ли пользователь во время регистрации
        db = Database(os.getenv('DATABASE_NAME'))
        user = db.select_user_id(message.from_user.id)
        if user and user[5] == 'Y':
            blocked_text = i18n.get("registration-blocked")
            await message.answer(blocked_text, parse_mode='HTML')
            await state.clear()
            return

        user_name = message.text.strip()

        # Валидация имени
        if len(user_name) < 2 or len(user_name) > 50:
            error_text = i18n.get("registration-invalid-name")
            await message.answer(error_text, parse_mode='HTML')
            return

        # Получаем данные из состояния
        data = await state.get_data()
        call_sign = data.get('call_sign')

        if not call_sign:
            error_text = i18n.get("registration-error")
            await message.answer(error_text, parse_mode='HTML')
            await state.clear()
            return

        # Проверяем, не заняли ли позывной пока пользователь вводил имя
        existing_user = db.select_user_by_call_sign(call_sign)
        if existing_user:
            error_text = i18n.get("registration-call-sign-taken")
            await message.answer(error_text, parse_mode='HTML')
            await state.clear()
            return

        # Сохраняем пользователя в базу
        db.add_user(
            call_sign=call_sign,
            user_name=user_name,
            telegram_id=message.from_user.id,
            operator=call_sign
        )

        # Завершаем регистрацию
        await state.clear()

        success_text = i18n.get(
            "registration-success",
            call_sign=call_sign,
            user_name=user_name
        )

        await message.answer(success_text, parse_mode='HTML')

        # Отправляем в главное меню
        from main_menu import main_menu
        await main_menu(message, state, bot, i18n)

    except Exception as e:
        error_text = i18n.get("registration-error")
        await message.answer(error_text, parse_mode='HTML')
        print(f"❌ Ошибка в process_user_name: {e}")

# Обработчик отмены регистрации
@router.callback_query(F.data == "cancel_registration")
async def cancel_registration_handler(callback: CallbackQuery, state: FSMContext, i18n: TranslatorRunner):
    """Отмена процесса регистрации"""
    try:
        current_state = await state.get_state()
        if current_state:
            await state.clear()
            cancelled_text = i18n.get("registration-cancelled")
            await callback.message.edit_text(cancelled_text, parse_mode='HTML')
        await callback.answer()
    except Exception as e:
        print(f"❌ Ошибка при отмене регистрации: {e}")
        await callback.answer("❌ Ошибка при отмене")