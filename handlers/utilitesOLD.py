# -*- coding: UTF-8 -*-
from aiogram import Bot, types
from aiogram.types import Message
from aiogram import F
from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.filters import Command, CommandStart, StateFilter
from state.register import RegisterState
from keyboards.inline_menu_kb import interlinemenu
from utils.database import Database
from aiogram.types import CallbackQuery
from fluentogram import TranslatorRunner
from aiogram.utils.keyboard import InlineKeyboardBuilder
from state.uload_log import Upload_logState
from state.upload_lotw import Upload_lotwState
from aiogram.types import FSInputFile
from aiogram.fsm.state import default_state
from state.register import PaperQSLState
from state.search_logs import SearchLogsState
from handlers.create_pdf import create_w100c_pdf, create_w100l_pdf, create_w1000b_pdf, create_w1000u_pdf, create_w25r_pdf
import sqlite3
import os
import re

# Инициализируем роутер уровня модуля
router = Router()

@router.callback_query(F.data == 'menu_utilites')
async def menu_utilites(callback: CallbackQuery, i18n: TranslatorRunner, bot: Bot):
    await callback.message.delete()
    kb = InlineKeyboardBuilder()
    kb.button(text="🔄 Конвертировать лог", callback_data='conv_log')
    kb.button(text="🔍 Поиск по всем логам", callback_data='search_logs')
    kb.button(text="🚀 Космос лог", callback_data='app_cosmos')
    kb.button(text="↩️ Назад", callback_data='back_main_menu')
    kb.adjust(1)

    menu_text = """
🛠 <b>Утилиты</b>

Выберите нужную утилиту:

• 🔄 <b>Конвертировать лог</b> - преобразование форматов
• 🔍 <b>Поиск по всем логам</b> - поиск позывного во всех базах
• 🚀 <b>Космос лог</b> - экспорт данных для космических связей
"""

    await bot.send_message(
        callback.from_user.id,
        menu_text,
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )

@router.callback_query(F.data == 'search_logs')
async def search_logs_start(callback: CallbackQuery, i18n: TranslatorRunner, state: FSMContext, bot: Bot):
    await callback.message.delete()

    instruction_text = """
🔍 <b>Поиск по всем логам</b>

Введите позывной для поиска по всем базам данных.

📋 <b>Поиск будет выполнен в:</b>
• Всех пользовательских логах
• Исключая системные таблицы (LoTW, дипломы)
• Только в основных таблицах QSO

⚠️ <b>Формат:</b> Позывной (например: R3LO, UA3TOP)
"""

    kb = InlineKeyboardBuilder()
    kb.button(text="↩️ Отмена", callback_data='menu_utilites')

    await bot.send_message(
        callback.from_user.id,
        instruction_text,
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )

    await state.set_state(SearchLogsState.waiting_for_callsign)

@router.message(StateFilter(SearchLogsState.waiting_for_callsign))
async def process_search_logs(message: Message, i18n: TranslatorRunner, state: FSMContext, bot: Bot):
    callsign = message.text.strip().upper()

    # Проверяем что введен валидный позывной
    if not re.match(r'^[A-Z0-9]{2,}$', callsign):
        kb = InlineKeyboardBuilder()
        kb.button(text="↩️ Назад", callback_data='menu_utilites')

        await message.reply(
            "❌ <b>Неверный формат позывного!</b>\n\n"
            "Пожалуйста, введите корректный позывной (только буквы и цифры, минимум 2 символа).",
            reply_markup=kb.as_markup(),
            parse_mode='HTML'
        )
        return

    # Показываем статус поиска
    status_msg = await message.reply("🔍 <b>Поиск позывного по всем логам...</b>\n\n⏳ Это может занять несколько секунд", parse_mode='HTML')

    try:
        db = Database(os.getenv('DATABASE_NAME'))

        # Получаем список всех таблиц в базе
        cursor = db.connection.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        all_tables = [table[0] for table in cursor.fetchall()]

        # Фильтруем таблицы: исключаем системные и LoTW
        excluded_tables = {'users', 'w100c', 'w100l', 'w1000b', 'w1000u', 'w25r', 'rda_reg_ru', 'rda_reg_en'}
        user_tables = [
            table for table in all_tables
            if not table.endswith('_lotw') and
               table not in excluded_tables and
               not table.startswith('sqlite_')
        ]

        search_results = []
        total_mentions = 0

        # Ищем позывной в каждой таблице
        for table in user_tables:
            try:
                safe_table = db.safe_table_name(table)
                query = f"SELECT COUNT(*) FROM {db.quote_ident(safe_table)} WHERE call LIKE ?"
                cursor.execute(query, (f'%{callsign}%',))
                count = cursor.fetchone()[0]

                if count > 0:
                    search_results.append((table, count))
                    total_mentions += count

            except Exception as e:
                print(f"Error searching in table {table}: {e}")
                continue

        # Формируем результат
        if search_results:
            # Сортируем по количеству упоминаний (по убыванию)
            search_results.sort(key=lambda x: x[1], reverse=True)

            result_text = f"""
🔍 <b>Результаты поиска для позывного {callsign}</b>

📊 <b>Общая статистика:</b>
• Найдено в {len(search_results)} базах данных
• Всего упоминаний: <b>{total_mentions}</b>

📋 <b>Детали по базам:</b>
"""

            for i, (table_name, count) in enumerate(search_results, 1):
                result_text += f"{i}. {table_name}: <b>{count}</b> упоминаний\n"

            result_text += f"\n✅ <b>Поиск завершен успешно!</b>"

        else:
            result_text = f"""
🔍 <b>Результаты поиска для позывного {callsign}</b>

😔 <b>Позывной не найден</b>

Позывной <b>{callsign}</b> не обнаружен ни в одной из пользовательских баз данных.

ℹ️ <b>Возможные причины:</b>
• Позывной отсутствует в логах
• Возможно, он есть в LoTW базах (не включены в поиск)
• Проверьте правильность написания позывного
"""

        kb = InlineKeyboardBuilder()
        kb.button(text="🔍 Новый поиск", callback_data='search_logs')
        kb.button(text="🛠 Утилиты", callback_data='menu_utilites')
        kb.button(text="↩️ Главное меню", callback_data='back_main_menu')
        kb.adjust(2, 1)

        await status_msg.edit_text(result_text, reply_markup=kb.as_markup(), parse_mode='HTML')

    except Exception as e:
        print(f"Error in search logs: {e}")
        error_text = """
❌ <b>Ошибка при поиске</b>

Произошла ошибка при выполнении поиска. Попробуйте позже или обратитесь к администратору.
"""
        kb = InlineKeyboardBuilder()
        kb.button(text="🛠 Утилиты", callback_data='menu_utilites')
        kb.button(text="↩️ Главное меню", callback_data='back_main_menu')
        kb.adjust(1)

        await status_msg.edit_text(error_text, reply_markup=kb.as_markup(), parse_mode='HTML')

    finally:
        await state.clear()

@router.callback_query(F.data == 'app_cosmos')
async def app_cosmos(callback: CallbackQuery, i18n: TranslatorRunner, bot: Bot):
    await callback.message.delete()
    kb = InlineKeyboardBuilder()
    kb.button(text="↩️ Назад", callback_data='menu_utilites')

    db = Database(os.getenv('DATABASE_NAME'))
    user_data = db.select_user_id(callback.from_user.id)

    if not user_data:
        await bot.send_message(callback.from_user.id, "❌ Пользователь не найден", reply_markup=kb.as_markup())
        return

    user = user_data[1]

    try:
        cosmos_log = db.get_cosmos_uniq_log(user)
        if not cosmos_log:
            await bot.send_message(
                callback.from_user.id,
                "❌ Нет данных для космического лога",
                reply_markup=kb.as_markup()
            )
            return

        file = f'logs/{user}_cosmos_log.csv'
        file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', file)

        # Создаем директорию если не существует
        os.makedirs(os.path.dirname(file_path), exist_ok=True)

        # Заголовок CSV
        txt = "№;Locator;Date;Time;Band;Mode;Call;RST_Sent;RST_Rcvd\n"

        for i, record in enumerate(cosmos_log, 1):
            loc = record[0][:4] if record[0] and record[0] != 'None' else 'NONE'
            txt += f'{i};{loc};{record[1]};{record[2]};{record[3]};{record[4]};{record[5]};{record[6]};{record[7]}\n'

        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(txt)

        success_text = f"""
🚀 <b>Космический лог создан!</b>

✅ Файл успешно сгенерирован
• Пользователь: <b>{user}</b>
• Записей: <b>{len(cosmos_log)}</b>
• Формат: CSV

📁 Файл готов к загрузке...
"""

        await bot.send_message(callback.from_user.id, success_text, parse_mode='HTML')
        document = FSInputFile(file_path)
        await bot.send_document(callback.from_user.id, document)
        await bot.send_message(callback.from_user.id, "✅ Готово!", reply_markup=kb.as_markup())

    except Exception as e:
        print(f"Error in app_cosmos: {e}")
        await bot.send_message(
            callback.from_user.id,
            "❌ Ошибка при создании космического лога",
            reply_markup=kb.as_markup()
        )