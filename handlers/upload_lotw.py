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
from state.upload_lotw import Upload_lotwState
import os
import re

router = Router()

def parse_adif_record(record: str) -> dict:
    """Парсинг одной записи ADIF"""
    qso = {}
    try:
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

        # Установка значений по умолчанию для LoTW полей
        qso.setdefault('gridsquare', None)
        qso.setdefault('state', None)
        qso.setdefault('dxcc', None)
        qso.setdefault('country', None)
        qso.setdefault('cqz', 0)
        qso.setdefault('ituz', 0)
        qso.setdefault('prop_mode', None)
        qso.setdefault('sat_name', None)

    except Exception as e:
        print(f"Error parsing ADIF record: {e}")

    return qso

def is_valid_lotw_qso(qso: dict) -> bool:
    """Проверка валидности QSO записи из LoTW"""
    required_fields = ['call', 'qso_date', 'time_on', 'band', 'mode', 'qsl_rcvd']
    if not all(qso.get(field) for field in required_fields):
        return False

    # Проверяем что QSL подтвержден
    if qso.get('qsl_rcvd') != 'Y':
        return False

    return True

def format_date(adif_date: str) -> str:
    """Форматирование даты из ADIF в SQL формат"""
    if len(adif_date) == 8 and adif_date.isdigit():
        return f"{adif_date[:4]}-{adif_date[4:6]}-{adif_date[6:]}"
    return adif_date

def format_time_full(adif_time: str) -> str:
    """Форматирование времени из ADIF с секундами"""
    if len(adif_time) >= 6 and adif_time.isdigit():
        return f"{adif_time[:2]}:{adif_time[2:4]}:{adif_time[4:6]}"
    elif len(adif_time) >= 4 and adif_time.isdigit():
        return f"{adif_time[:2]}:{adif_time[2:4]}:00"
    return adif_time

async def process_lotw_adif(file_path: str, message: Message, user: str, bot: Bot, status_msg: Message) -> bool:
    """Обработка ADIF файла LoTW"""
    try:
        db = Database(os.getenv('DATABASE_NAME'))

        # Чтение и парсинг файла
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read().upper()

        raw = re.split('<EOR>|<EOH>', content, flags=re.IGNORECASE)

        if len(raw) < 2:
            await status_msg.edit_text("❌ Файл не содержит данных или поврежден")
            return False

        logbook = []
        valid_records = 0

        await status_msg.edit_text("⏳ Анализ подтвержденных QSO...")

        for record in raw[1:]:
            if not record.strip():
                continue

            try:
                qso = parse_adif_record(record)
                if qso and is_valid_lotw_qso(qso):
                    # Обработка VUCC grids
                    if 'vucc_grids' in qso and qso['vucc_grids']:
                        for grid in qso['vucc_grids'].split(','):
                            if grid.strip():
                                qso_copy = qso.copy()
                                qso_copy['gridsquare'] = grid.strip()
                                logbook.append(qso_copy)
                                valid_records += 1
                    else:
                        logbook.append(qso)
                        valid_records += 1

            except Exception as e:
                print(f"Error parsing LoTW record: {e}")
                continue

        print(f"Found {valid_records} valid LoTW records")

        if not logbook:
            await status_msg.edit_text("❌ Не найдено подходящих QSO в файле")
            return False

        await status_msg.edit_text(f"📋 Найдено {valid_records} подтвержденных QSO\n⏳ Фильтрация 13CM QO-100...")

        # Фильтрация только 13CM QO-100 QSO
        filtered_data = []
        for qso in logbook:
            if (qso.get('band') == '13CM' and
                qso.get('prop_mode') == 'SAT' and
                qso.get('sat_name') == 'QO-100' and
                qso.get('qsl_rcvd') == 'Y'):

                qso_date = format_date(qso.get('qso_date', ''))
                time_on = format_time_full(qso.get('time_on', ''))

                filtered_data.append([
                    qso.get('call'),
                    qso.get('band'),
                    qso.get('mode'),
                    qso_date,
                    time_on,
                    qso.get('prop_mode'),
                    qso.get('sat_name'),
                    qso.get('qsl_rcvd'),
                    qso.get('dxcc'),
                    qso.get('country'),
                    qso.get('gridsquare'),
                    qso.get('state'),
                    qso.get('cqz', 0),
                    qso.get('ituz', 0),
                    user  # operator
                ])

        print(f"Filtered to {len(filtered_data)} 13CM QO-100 QSO")

        if not filtered_data:
            await status_msg.edit_text("❌ Не найдено QSO на 13CM через QO-100")
            return False

        await status_msg.edit_text(f"⏳ Сохранение {len(filtered_data)} QSO 13CM QO-100...")

        # Сохранение в базу
        db.add_table_user(user)

        # Проверяем существование таблицы LoTW
        lotw_table_name = user + '_lotw'
        if not db.check_exist_table(lotw_table_name):
            print(f"Table {lotw_table_name} doesn't exist, creating...")
            db.add_table_user(user)

        success = db.add_user_lotw_data(lotw_table_name, filtered_data)

        if success:
            await status_msg.edit_text(f"✅ Успешно сохранено {len(filtered_data)} подтвержденных QSO 13CM QO-100")

            # Показываем статистику
            stats_text = f"""
📊 <b>Статистика загрузки:</b>
• Всего QSO в файле: {valid_records}
• 13CM QO-100: {len(filtered_data)}
• Успешно сохранено: {len(filtered_data)}

✅ <b>Данные успешно загружены в базу!</b>
"""
            await bot.send_message(message.from_user.id, stats_text, parse_mode='HTML')
            return True
        else:
            await status_msg.edit_text("❌ Ошибка при сохранении данных в базу")
            return False

    except Exception as e:
        print(f"Process LoTW ADIF error: {e}")
        await status_msg.edit_text("❌ Ошибка при обработке файла LoTW")
        return False

@router.callback_query(F.data == 'lotw_log')
async def lotw_log_upload(callback: CallbackQuery, i18n: TranslatorRunner, state: FSMContext, bot: Bot):
    await callback.message.delete()

    instruction_text = """
📤 <b>Синхронизация с LoTW</b>

Пожалуйста, отправьте ADIF файл из LoTW.

⚠️ <b>Требования:</b>
• Формат: ADIF из ARRL LoTW
• Максимальный размер: 12MB
• Файл должен содержать подтвержденные QSO
• Только QSO на диапазоне 13CM через QO-100
"""

    await bot.send_message(
        callback.from_user.id,
        instruction_text,
        parse_mode='HTML'
    )
    await state.clear()
    await state.set_state(Upload_lotwState.upload_adif_lotw)

@router.message(StateFilter(Upload_lotwState.upload_adif_lotw))
async def upload_adif_lotw(message: Message, i18n: TranslatorRunner, state: FSMContext, bot: Bot):
    """Обработка загруженного ADIF LoTW"""
    print("LoTW upload started")

    if not message.document:
        await state.clear()
        kb = InlineKeyboardBuilder()
        kb.button(text="↩️ Назад", callback_data='upload')
        await message.reply("❌ Пожалуйста, отправьте ADIF файл из LoTW", reply_markup=kb.as_markup())
        return

    # Показываем статус загрузки
    status_msg = await bot.send_message(message.from_user.id, "⏳ Загрузка файла LoTW...")

    try:
        db = Database(os.getenv('DATABASE_NAME'))
        user_data = db.select_user_id(message.from_user.id)

        if not user_data:
            await status_msg.edit_text("❌ Пользователь не найден. Зарегистрируйтесь сначала.")
            await state.clear()
            return

        user = user_data[1]
        print(f"Processing LoTW for user: {user}")

        # Создаем директорию для логов если не существует
        os.makedirs('logs', exist_ok=True)

        file = f'logs/{user}_{message.from_user.id}_lotw.txt'
        file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', file)

        await message.bot.download(message.document, destination=file_path)
        file_size = os.path.getsize(file_path)

        print(f"File downloaded: {file_size} bytes")

        if file_size > 12 * 1024 * 1024:
            await status_msg.edit_text("❌ Файл слишком большой (макс. 12MB)")
            os.remove(file_path)
            await state.clear()
            return

        await status_msg.edit_text("⏳ Проверка файла LoTW...")

        # Проверяем что это файл от LoTW
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            first_line = f.readline().strip()

        print(f"First line: {first_line[:100]}...")

        if 'ARRL LOGBOOK OF THE WORLD' not in first_line.upper():
            await status_msg.edit_text("❌ Это не файл из LoTW. Пожалуйста, загрузите файл из ARRL LoTW.")
            os.remove(file_path)
            await state.clear()
            return

        await status_msg.edit_text("⏳ Обработка данных LoTW...")

        # Обработка LoTW ADIF
        success = await process_lotw_adif(file_path, message, user, bot, status_msg)

        if success:
            await status_msg.edit_text("✅ Данные LoTW успешно обработаны!")
        else:
            await status_msg.edit_text("❌ Ошибка при обработке файла LoTW")

    except Exception as e:
        print(f"LoTW upload error: {e}")
        await status_msg.edit_text(f"❌ Ошибка: {str(e)}")

    finally:
        await state.clear()
        # Удаляем временный файл
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
                print("Temporary file removed")
        except Exception as e:
            print(f"Error removing temp file: {e}")