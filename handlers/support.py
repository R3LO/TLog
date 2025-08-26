# handlers/support.py

from aiogram import Router, types, F
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter, Command
from state.support import SupportState
from utils.database import Database
from fluentogram import TranslatorRunner
import os
import html  # ← Перенесён наверх

# Создаем роутер
support_router = Router()

# Инициализируем БД (глобально)
# db = Database('tgbot_QO100.db')
db = Database(os.getenv('DATABASE_NAME'))

# ID администратора
ADMIN_ID = 537513849

# Хранилище для ответов
user_feedback_messages = {}

# === Обработчик: инлайн-кнопка "Обратная связь" ===
@support_router.callback_query(F.data == 'support')
async def support_callback_handler(callback: types.CallbackQuery, state: FSMContext, i18n: TranslatorRunner):
    await callback.answer()
    await callback.message.answer(
        i18n.feedback_title() + "\n\n" + i18n.feedback_description(),
        parse_mode="HTML"
    )
    await state.set_state(SupportState.waiting_for_message)


# === Обработчик: текстовая кнопка "Обратная связь" ===
@support_router.message(F.text == "Обратная связь")
async def feedback_command(message: types.Message, state: FSMContext, i18n: TranslatorRunner):
    await message.answer(
        i18n.feedback_title() + "\n\n" + i18n.feedback_description(),
        parse_mode="HTML"
    )
    await state.set_state(SupportState.waiting_for_message)


# === Обработчик: сообщение от пользователя в состоянии ===
@support_router.message(StateFilter(SupportState.waiting_for_message))
async def process_feedback_message(
    message: types.Message,
    state: FSMContext,
    i18n: TranslatorRunner
):
    print(f"[DEBUG] Вход в обработчик от {message.from_user.id}")

    if not message.text:
        await message.answer(i18n.feedback_invalid_format(), parse_mode="HTML")
        return

    # Используем глобальный db
    user_info = db.select_user_id(message.from_user.id)
    print(f"[DB] user_info = {user_info}")

    if not user_info:
        await message.answer(i18n.feedback_error(), parse_mode="HTML")
        await state.clear()
        return

    user_id, user_call, user_name, telegram_id, operator, blocked = user_info
    print(f"[BLOCK] blocked = {blocked}")

    if blocked == 'Y':
        await message.answer(i18n.feedback_blocked(), parse_mode="HTML")
        await state.clear()
        return

    # Формируем сообщение для админа с экранированием
    admin_message = i18n.admin_new_feedback(
        user_call=html.escape(user_call or 'Не указан'),
        telegram_id=telegram_id,
        user_name=html.escape(user_name or 'Не указан'),
        operator=html.escape(operator or 'Не указан'),
        message_text=html.escape(message.text),
        send_time=message.date.strftime('%Y-%m-%d %H:%M:%S')
    )

    print(f"[i18n] admin_message = {admin_message}")
    print(f"[ADMIN] Отправляю админу {ADMIN_ID}")

    try:
        sent_message = await message.bot.send_message(
            chat_id=ADMIN_ID,
            text=admin_message,
            parse_mode="HTML"
        )
        print(f"[OK] Сообщение отправлено, message_id = {sent_message.message_id}")

        # Сохраняем для возможности ответа
        user_feedback_messages[sent_message.message_id] = {
            'user_id': message.from_user.id,
            'user_call': user_call,
            'original_message_id': message.message_id
        }

        await message.answer(i18n.feedback_sent(), parse_mode="HTML")

    except Exception as e:
        print(f"[ERROR] Ошибка отправки: {e}")
        await message.answer(i18n.feedback_send_error(), parse_mode="HTML")

    await state.clear()


# === Обработчик: ответ администратора ===
@support_router.message(F.reply_to_message, F.chat.id == ADMIN_ID)
async def handle_admin_reply(message: types.Message, i18n: TranslatorRunner):
    if not message.reply_to_message:
        return

    replied_message_id = message.reply_to_message.message_id

    if replied_message_id in user_feedback_messages:
        user_data = user_feedback_messages[replied_message_id]

        try:
            reply_text = i18n.reply_to_feedback(user_call=user_data['user_call']) + f"\n\n💬 {message.text}"
            await message.bot.send_message(
                chat_id=user_data['user_id'],
                text=reply_text,
                parse_mode="HTML"
            )
            await message.answer(i18n.admin_reply_sent(), parse_mode="HTML")
        except Exception as e:
            await message.answer(i18n.admin_reply_error(), parse_mode="HTML")
            print(f"[ERROR] Отправка ответа: {e}")


# === Обработчик: отмена ===
@support_router.message(
    F.text.in_(["Отмена", "отмена", "cancel", "Cancel"]),
    StateFilter(SupportState.waiting_for_message)
)
async def cancel_feedback(message: types.Message, state: FSMContext, i18n: TranslatorRunner):
    await message.answer(i18n.feedback_cancelled(), parse_mode="HTML")
    await state.clear()


# === Команда: /feedback_list ===
@support_router.message(Command("feedback_list"), F.chat.id == ADMIN_ID)
async def show_feedback_list(message: types.Message, i18n: TranslatorRunner):
    if not user_feedback_messages:
        await message.answer("📋 Список сообщений обратной связи пуст")
        return

    response = "📋 <b>Активные сообщения обратной связи:</b>\n\n"
    for msg_id, data in user_feedback_messages.items():
        response += f"• ID: {msg_id} - {data['user_call']} (User ID: {data['user_id']})\n"

    await message.answer(response, parse_mode="HTML")
