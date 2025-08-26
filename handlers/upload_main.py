# -*- coding: UTF-8 -*-
from aiogram import Bot, types
from aiogram.types import Message
from aiogram import F
from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from keyboards.inline_menu_kb import interlinemenu
from utils.database import Database
from aiogram.types import CallbackQuery
from fluentogram import TranslatorRunner
from aiogram.utils.keyboard import InlineKeyboardBuilder
from state.uload_log import Upload_logState
import os
import re

router = Router()

@router.callback_query(F.data == 'main_log')
async def main_log_upload(callback: CallbackQuery, i18n: TranslatorRunner, state: FSMContext, bot: Bot):
    await callback.message.delete()

    instruction_text = """
📋 <b>Загрузка основного лога</b>

Пожалуйста, отправьте ADIF файл с вашими QSO.

⚠️ <b>Требования:</b>
• Формат: ADIF
• Максимальный размер: 12MB
• Данные должны содержать обязательные поля: CALL, QSO_DATE, TIME_ON, BAND, MODE
"""

    await bot.send_message(
        callback.from_user.id,
        instruction_text,
        parse_mode='HTML'
    )
    await state.clear()
    await state.set_state(Upload_logState.upload_adif)

@router.message(StateFilter(Upload_logState.upload_adif))
async def upload_adif(message: Message, i18n: TranslatorRunner, state: FSMContext, bot: Bot):
    if not message.document:
        await state.clear()
        kb = InlineKeyboardBuilder()
        kb.button(text="↩️ Назад", callback_data='upload')
        await message.reply("❌ Пожалуйста, отправьте ADIF файл", reply_markup=kb.as_markup())
        return

    # Показываем статус загрузки
    status_msg = await bot.send_message(message.from_user.id, "⏳ Загрузка файла...")

    db = Database(os.getenv('DATABASE_NAME'))
    user_data = db.select_user_id(message.from_user.id)

    if not user_data:
        await status_msg.edit_text("❌ Пользователь не найден. Зарегистрируйтесь сначала.")
        await state.clear()
        return

    user = user_data[1]

    # Создаем директорию для логов если не существует
    os.makedirs('logs', exist_ok=True)

    file = f'logs/{user}_{message.from_user.id}.txt'
    file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', file)

    try:
        await message.bot.download(message.document, destination=file_path)
        file_size = os.path.getsize(file_path)

        if file_size > 12 * 1024 * 1024:
            await status_msg.edit_text("❌ Файл слишком большой (макс. 12MB)")
            os.remove(file_path)
            await state.clear()
            return

        await status_msg.edit_text("⏳ Обработка ADIF файла...")

        # Обработка ADIF
        success = await process_adif(file_path, message, user, bot, status_msg)

        if success:
            await status_msg.edit_text("✅ Основной лог успешно загружен!")
            await bot.send_message(
                message.from_user.id,
                "📊 Данные сохранены в базу данных",
                reply_markup=interlinemenu(i18n)
            )
        else:
            await status_msg.edit_text("❌ Ошибка при обработке ADIF файла")

    except Exception as e:
        await status_msg.edit_text(f"❌ Ошибка: {str(e)}")
        print(f"Upload error: {e}")

    finally:
        await state.clear()
        # Удаляем временный файл
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except:
            pass


async def process_adif(file_path: str, message: Message, user: str, bot: Bot, status_msg: Message) -> bool:
    """Обработка ADIF файла основного лога"""
    try:
        db = Database(os.getenv('DATABASE_NAME'))

        # Чтение и парсинг файла
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read().upper()

        raw = re.split('<EOR>|<EOH>', content, flags=re.IGNORECASE)

        if len(raw) < 2:
            return False

        logbook = []
        valid_records = 0

        await status_msg.edit_text("⏳ Анализ записей QSO...")

        for record in raw[1:]:
            if not record.strip():
                continue

            try:
                qso = parse_adif_record(record)
                if qso and is_valid_qso(qso):
                    logbook.append(qso)
                    valid_records += 1

            except Exception as e:
                print(f"Error parsing record: {e}")
                continue

        if not logbook:
            return False

        await status_msg.edit_text(f"📋 Найдено {valid_records} записей QSO\n⏳ Сохранение в базу...")

        # Подготовка данных для базы
        data = []
        for qso in logbook:
            if qso.get('band') == '13CM':  # Фильтр для 13CM
                qso_date = format_date(qso.get('qso_date', ''))
                time_on = format_time(qso.get('time_on', ''))

                data.append([
                    qso.get('call'),
                    qso_date,
                    time_on,
                    qso.get('band'),
                    qso.get('mode'),
                    qso.get('gridsquare'),
                    user,  # operator
                    qso.get('rst_rcvd'),
                    qso.get('rst_sent')
                ])

        # Сохранение в базу
        db.add_table_user(user)
        db.add_user_qso_data(user, data)

        await status_msg.edit_text(f"✅ Успешно сохранено {len(data)} записей 13CM")
        return True

    except Exception as e:
        print(f"Process ADIF error: {e}")
        return False

def parse_adif_record(record: str) -> dict:
    """Парсинг одной записи ADIF"""
    qso = {}
    ADIF_REC_RE = re.compile(r'<(.*?):(\d+).*?>([^<\t\f\v]+)')
    tags = ADIF_REC_RE.findall(record)

    for tag in tags:
        field_name = tag[0].lower()
        field_length = int(tag[1])
        field_value = tag[2][:field_length]

        # Нормализация значений
        if field_value == 'MFSK':
            field_value = 'FT4'

        qso[field_name] = field_value

    # Установка значений по умолчанию
    qso.setdefault('gridsquare', None)
    qso.setdefault('rst_rcvd', None)
    qso.setdefault('rst_sent', None)

    return qso

def is_valid_qso(qso: dict) -> bool:
    """Проверка валидности QSO записи"""
    required_fields = ['call', 'qso_date', 'time_on', 'band', 'mode']
    return all(qso.get(field) for field in required_fields)

def format_date(adif_date: str) -> str:
    """Форматирование даты из ADIF в SQL формат"""
    if len(adif_date) == 8 and adif_date.isdigit():
        return f"{adif_date[:4]}-{adif_date[4:6]}-{adif_date[6:]}"
    return adif_date

def format_time(adif_time: str) -> str:
    """Форматирование времени из ADIF"""
    if len(adif_time) >= 4 and adif_time.isdigit():
        return f"{adif_time[:2]}:{adif_time[2:4]}"
    return adif_time



