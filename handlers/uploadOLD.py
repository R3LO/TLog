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
from state.register import PaperQSLState
from aiogram.fsm.state import default_state
from handlers.create_pdf import create_w100c_pdf, create_w100l_pdf, create_w1000b_pdf, create_w1000u_pdf, create_w25r_pdf
import sqlite3
import os
import re

# Инициализируем роутер уровня модуля
router = Router()

@router.callback_query(F.data == 'upload')
async def main_menu_upload(callback: CallbackQuery, i18n: TranslatorRunner, bot: Bot):
    await callback.message.delete()
    kb = InlineKeyboardBuilder()
    kb.button(text=i18n.upload.main.log(), callback_data='main_log'),
    kb.button(text=i18n.upload.lotw.sync(), callback_data='lotw_log')
    kb.button(text=i18n.upload.paper.qsl(), callback_data='paper_qsl')
    kb.button(text=i18n.back(), callback_data='back_main_menu')
    kb.adjust(2, 1)
    await bot.send_message(callback.from_user.id, i18n.upload.title(), reply_markup=kb.as_markup())

@router.callback_query(F.data == 'main_log')
async def main_log_upload(callback: CallbackQuery, i18n: TranslatorRunner, state: FSMContext, bot: Bot):
    await callback.message.delete()
    await callback.message.answer(i18n.upload.file())
    await state.clear()
    await state.set_state(Upload_logState.upload_adif)

@router.message(StateFilter(Upload_logState.upload_adif))
async def upload_adif(message: Message, i18n: TranslatorRunner, state: FSMContext, bot: Bot):
    db = Database(os.getenv('DATABASE_NAME'))
    user = db.select_user_id(message.from_user.id)[1]
    if message.document:
        file = 'logs/' + user + '_' + str(message.from_user.id) +'.txt'
        file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), file)
        await message.bot.download(message.document, destination=file_path)
        file_size = os.path.getsize(file_path)
        if (file_size > 12 * 1024 * 1024):
            await bot.send_message(message.from_user.id, i18n.upload.bigfile())
            await state.clear()
            return
        # обраюботка ADIF
        await adif(file_path, message, i18n, bot)
        await state.clear()
        await bot.send_message(message.from_user.id, i18n.upload.ok())
        await bot.send_message(message.from_user.id, i18n.main.menu(), reply_markup=interlinemenu(i18n))
    else:
        await state.clear()
        kb = InlineKeyboardBuilder()
        kb.button(text=i18n.back(), callback_data='back_main_menu')
        kb.adjust(1)
        await message.reply(i18n.upload.cancel(), reply_markup=kb.as_markup())

async def adif(file_log: str, message: Message, i18n: TranslatorRunner, bot: Bot):
    '''
    Обработка ADIF основного лога
    '''
    db = Database(os.getenv('DATABASE_NAME'))
    user = db.select_user_id(message.from_user.id)[1]
    error = False
    file = 'logs/' + user + '_bad_log.txt'
    bad_file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), file)
    with open(bad_file_path, 'w'):   pass
    logbook = []
    try:
        raw = re.split('<EOR>|<EOH>', open(file_log, encoding="utf8", errors='ignore').read().upper(), flags=re.IGNORECASE)
    except:
        await bot.send_message(message.from_user.id, i18n.upload.wrong())
        return
    try:
        for record in raw[1:-1]:
            if (':0><' in record): record = record.replace(':0><', ':1> <')
            qso = {}
            ADIF_REC_RE = re.compile(r'<(.*?):(\d+).*?>([^<\t\f\v]+)')
            tags = ADIF_REC_RE.findall(record)
            for tag in tags:
                qso[tag[0].lower()] = tag[2][:int(tag[1])]
                if (qso[tag[0].lower()] == 'MFSK'):
                    qso[tag[0].lower()] = 'FT4'
            if ('gridsquare' not in qso): qso['gridsquare'] = None
            if ('rst_rcvd' not in qso): qso['rst_rcvd'] = None
            if ('rst_sent' not in qso): qso['rst_sent'] = None
            logbook.append(qso)
    except:
        await bot.send_message(message.from_user.id, i18n.upload.wrong())

    if len(logbook) > 0:
        sum_qso = len(logbook)
        await bot.send_message(message.from_user.id, i18n.upload.found.qso(sum_qso=sum_qso))
        data = []
        n = 0
        for i in range(len(logbook)):
            if (logbook[i].get('call') is not None) and (logbook[i].get('qso_date') is not None) and (logbook[i].get('time_on') is not None) and (logbook[i].get('band') is not None) and (logbook[i].get('mode') is not None):
                qso_date = logbook[i].get('qso_date')[:4] + '-' + logbook[i].get('qso_date')[4:6] + '-' + logbook[i].get('qso_date')[6:]
                time_on = logbook[i].get('time_on')[:2] + ':' + logbook[i].get('time_on')[2:4]
                logbook[i]['operator'] = user
                if (logbook[i].get('band') == '13CM'):
                    data.append([logbook[i].get('call'), qso_date, time_on, logbook[i].get('band'), logbook[i].get('mode'), logbook[i].get('gridsquare'), logbook[i].get('operator'), logbook[i].get('rst_rcvd'), logbook[i].get('rst_sent')])
                    n += 1
            else:
                error = True
                txt = '---=== Wrong QSO ===---\n' + '; '.join([f'{key.capitalize()}: {value}' for key, value in logbook[i].items()]) + '\n\n'
                with open(bad_file_path, 'a', encoding='utf-8') as f:
                    f.write(txt)
        db.add_table_user(user)
        db.add_user_qso_data(user, data)
        await bot.send_message(message.from_user.id, i18n.upload.db(n=n))
        if error:
            await bot.send_message(message.from_user.id, i18n.upload.errors())
            document = FSInputFile(bad_file_path)
            await bot.send_document(message.from_user.id, document)
    else:
        await bot.send_message(message.from_user.id, i18n.upload.wrong())
        return

# ------------------------------------------------------------------------------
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
    if not message.document:
        await state.clear()
        kb = InlineKeyboardBuilder()
        kb.button(text="↩️ Назад", callback_data='upload')
        await message.reply("❌ Пожалуйста, отправьте ADIF файл из LoTW", reply_markup=kb.as_markup())
        return

    # Показываем статус загрузки
    status_msg = await bot.send_message(message.from_user.id, "⏳ Загрузка файла LoTW...")

    db = Database(os.getenv('DATABASE_NAME'))
    user_data = db.select_user_id(message.from_user.id)

    if not user_data:
        await status_msg.edit_text("❌ Пользователь не найден. Зарегистрируйтесь сначала.")
        await state.clear()
        return

    user = user_data[1]

    # Создаем директорию для логов если не существует
    os.makedirs('logs', exist_ok=True)

    file = f'logs/{user}_{message.from_user.id}_lotw.txt'
    file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', file)

    try:
        await message.bot.download(message.document, destination=file_path)
        file_size = os.path.getsize(file_path)

        if file_size > 12 * 1024 * 1024:
            await status_msg.edit_text("❌ Файл слишком большой (макс. 12MB)")
            os.remove(file_path)
            await state.clear()
            return

        await status_msg.edit_text("⏳ Проверка файла LoTW...")

        # Проверяем что это файл от LoTW
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            first_line = f.readline().strip()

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
            await bot.send_message(
                message.from_user.id,
                "📊 QSO подтверждения сохранены в базу данных",
                reply_markup=interlinemenu(i18n)
            )
        else:
            await status_msg.edit_text("❌ Ошибка при обработке файла LoTW")

    except Exception as e:
        await status_msg.edit_text(f"❌ Ошибка: {str(e)}")
        print(f"LoTW upload error: {e}")

    finally:
        await state.clear()
        # Удаляем временный файл
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except:
            pass

async def process_lotw_adif(file_path: str, message: Message, user: str, bot: Bot, status_msg: Message) -> bool:
    """Обработка ADIF файла LoTW"""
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

        await status_msg.edit_text(f"⏳ Сохранение {len(filtered_data)} QSO 13CM QO-100...")

        # Сохранение в базу
        db.add_table_user(user)  # Создаем таблицы если не существуют
        db.add_user_lotw_data(user + '_lotw', filtered_data)

        await status_msg.edit_text(f"✅ Успешно сохранено {len(filtered_data)} подтвержденных QSO 13CM QO-100")

        # Показываем статистику
        stats_text = f"""
📊 <b>Статистика загрузки:</b>
• Всего QSO в файле: {valid_records}
• 13CM QO-100: {len(filtered_data)}
• Успешно сохранено: {len(filtered_data)}
"""
        await bot.send_message(message.from_user.id, stats_text, parse_mode='HTML')

        return True

    except Exception as e:
        print(f"Process LoTW ADIF error: {e}")
        await status_msg.edit_text("❌ Ошибка при обработке файла LoTW")
        return False

def is_valid_lotw_qso(qso: dict) -> bool:
    """Проверка валидности QSO записи из LoTW"""
    required_fields = ['call', 'qso_date', 'time_on', 'band', 'mode', 'qsl_rcvd']
    if not all(qso.get(field) for field in required_fields):
        return False

    # Проверяем что QSL подтвержден
    if qso.get('qsl_rcvd') != 'Y':
        return False

    return True

def format_time_full(adif_time: str) -> str:
    """Форматирование времени из ADIF с секундами"""
    if len(adif_time) >= 6 and adif_time.isdigit():
        return f"{adif_time[:2]}:{adif_time[2:4]}:{adif_time[4:6]}"
    elif len(adif_time) >= 4 and adif_time.isdigit():
        return f"{adif_time[:2]}:{adif_time[2:4]}:00"
    return adif_time

# Добавьте эту функцию в существующие хелперы
def format_date(adif_date: str) -> str:
    """Форматирование даты из ADIF в SQL формат"""
    if len(adif_date) == 8 and adif_date.isdigit():
        return f"{adif_date[:4]}-{adif_date[4:6]}-{adif_date[6:]}"
    return adif_date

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

    # Установка значений по умолчанию для LoTW полей
    qso.setdefault('gridsquare', None)
    qso.setdefault('state', None)
    qso.setdefault('dxcc', None)
    qso.setdefault('country', None)
    qso.setdefault('cqz', 0)
    qso.setdefault('ituz', 0)
    qso.setdefault('prop_mode', None)
    qso.setdefault('sat_name', None)

    return qso
# ---------------------------------------------------------------------------------------------------

@router.callback_query(F.data == 'paper_qsl')
async def paper_qsl(callback: CallbackQuery, i18n: TranslatorRunner, state: FSMContext, bot: Bot):
    await callback.message.delete()
    await bot.send_message(callback.from_user.id, i18n.upload.paperqsl.title())
    await state.set_state(PaperQSLState.msg)

@router.message(StateFilter(PaperQSLState.msg))
async def paper_qsl_msg(message: types.Message, i18n: TranslatorRunner, state: FSMContext, bot: Bot):
    db = Database(os.getenv('DATABASE_NAME'))
    user = 'From ' + db.select_user_id(message.from_user.id)[1]


    if message.text is not None:
        if message.text == '/cancel':
           await state.clear()
           await message.reply(i18n.upload.cancel())
        else:
            await bot.send_message(537513849, user + '\n'+ message.text)

    elif message.photo is not None:
        await bot.send_photo(537513849, photo=message.photo[-1].file_id,
                             caption=user)

    elif message.document is not None:
        await bot.send_document(537513849, document=message.document.file_id,
                                caption=user)
    await state.clear()
    kb = InlineKeyboardBuilder()
    kb.button(text=i18n.upload.paper.qsl2(), callback_data='paper_qsl')
    kb.button(text=i18n.back(), callback_data='back_main_menu')
    kb.adjust(1)
    await bot.send_message(message.from_user.id, i18n.upload.paper.ok(), reply_markup=kb.as_markup())