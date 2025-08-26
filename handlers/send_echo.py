from aiogram import Bot, Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from keyboards.inline_menu_kb import interlinemenu
from utils.database import Database
from fluentogram import TranslatorRunner
import os
import asyncio
import re

router = Router()

# Хранилище для пагинации
user_search_data = {}

@router.message()
async def send_echo(message: Message, i18n: TranslatorRunner, bot: Bot, state: FSMContext):
    # Проверяем, находится ли пользователь в состоянии обратной связи
    current_state = await state.get_state()

    # Если пользователь в состоянии обратной связи, пропускаем обработку
    if current_state and "SupportState" in current_state:
        return  # Пропускаем обработку, даем возможность обработаться другим обработчикам

    db = Database(os.getenv('DATABASE_NAME'))
    user = db.select_user_id(message.from_user.id)

    if not user:
        await bot.send_message(message.from_user.id, f'⚠️ {i18n.start.first()}')
        return

    user_call = user[1].upper()
    raw_text = message.text.strip() if message.text else ''

    search_query = None

    # === 1. Поиск по @call (берём первое)
    at_match = re.search(r'@([A-Z0-9]{2,})', raw_text.upper())
    if at_match:
        search_query = at_match.group(1)
    else:
        # === 2. Поиск по режиму: FT4/FT8, FT8, FT4, CW, SSB, DIGI
        if 'FT4/FT8' in raw_text.upper():
            parts = raw_text.split()
            search_query = parts[3].upper()
        elif 'FT8' in raw_text.upper():
            parts = raw_text.split()
            if len(parts) > 5:
                search_query = parts[5].upper()
        elif 'FT4' in raw_text.upper():
            parts = raw_text.split()
            if len(parts) > 5:
                search_query = parts[5].upper()
        elif 'CW' in raw_text.upper() or 'SSB' in raw_text.upper() or 'DIGI' in raw_text.upper():
            parts = raw_text.split()
            if len(parts) >= 4:
                search_query = parts[3].upper()

        # === 3. Простой ввод: первое слово из 2+ символов
        else:
            clean = re.search(r'[A-Z0-9]{2,}', raw_text.upper())
            if clean:
                search_query = clean.group()

    # === Удаляем сообщение пользователя сразу после обработки (если это не команда)
    try:
        await bot.delete_message(chat_id=message.chat.id, message_id=message.message_id)
    except:
        pass  # Сообщение не удаляется, если бот не может (например, в личке)

    # === Если нашли запрос — ищем ===
    if search_query:
        try:
            q = db.search_qso_data(user_call, search_query)
            if not q:
                # ❌ Ничего не найдено
                sent = await bot.send_message(
                    message.from_user.id,
                    i18n.search.notfound(call=user_call, query=search_query)
                )
                await asyncio.sleep(5)
                try:
                    await bot.delete_message(chat_id=message.from_user.id, message_id=sent.message_id)
                except:
                    pass
                return

            # Подготавливаем результаты
            all_results = []
            for row in q:
                date, time, call, band, mode, loc, qsl = row[:7]
                formatted_date = f"{date[8:10]}-{date[5:7]}-{date[:4]}"
                loc = loc[:4] if loc and len(loc) >= 4 else "-"
                qsl_tag = "L" if qsl == 'Y' else ""
                tlog_tag = ""
                chk_tlog = db.check_for_tlog(user_call, call, date, time, band, mode)
                tlog_tag = "T" if chk_tlog else ""

                all_results.append({
                    'call': call,
                    'date': formatted_date,
                    'mode': mode,
                    'loc': loc,
                    'qsl': qsl_tag,
                    'tlog': tlog_tag
                })

            # Сортируем по дате: сначала свежие
            all_results.sort(
                key=lambda x: x['date'][6:10] + x['date'][3:5] + x['date'][:2],
                reverse=True
            )

            # Сохраняем для пагинации
            user_id = message.from_user.id
            user_search_data[user_id] = {
                'all_results': all_results,
                'current_page': 0,
                'search_query': search_query,
                'user': user_call,
                'total_results': len(all_results),
                'message_id': None
            }

            await send_page(user_id, bot, i18n)

        except Exception as e:
            print(f"Error in search: {e}")
            sent = await bot.send_message(
                message.from_user.id,
                i18n.search.error(call=user_call)
            )
            await asyncio.sleep(5)
            try:
                await bot.delete_message(chat_id=message.from_user.id, message_id=sent.message_id)
            except:
                pass

    # === Если ничего не распознано ===
    else:
        await bot.send_message(
            message.from_user.id,
            i18n.wwrong(),
            # reply_markup=interlinemenu(i18n)
        )


async def send_page(user_id: int, bot: Bot, i18n: TranslatorRunner):
    if user_id not in user_search_data:
        return

    data = user_search_data[user_id]
    all_results = data['all_results']
    current_page = data['current_page']
    results_per_page = 25
    total_pages = (len(all_results) + results_per_page - 1) // results_per_page

    start_idx = current_page * results_per_page
    end_idx = min(start_idx + results_per_page, len(all_results))
    page_results = all_results[start_idx:end_idx]

    # Формируем сообщение
    msg = f"<b>{data['user']}</b>: {i18n.search.results(count=data['total_results'])}\n\n"
    msg += f"<b>{i18n.search.by(query=data['search_query'].upper())}</b>\n"
    msg += "─" * 33 + "\n"

    for i, result in enumerate(page_results, start=start_idx + 1):
        call = result['call'].ljust(10) if len(result['call']) <= 10 else result['call'][:10]
        date = result['date'].rjust(10)
        mode = result['mode'].ljust(4)
        loc = result['loc'].ljust(4)
        qsl = result['qsl']
        tlog = result['tlog']

        line = f"{str(i).rjust(2)}. {call} {date} {mode} {loc} {qsl}{tlog}"
        msg += f"<code>{line}</code>\n"

    msg += "─" * 33 + "\n"
    msg += i18n.page.info(current=current_page + 1, total=total_pages)

    # Клавиатура с эмодзи
    kb = InlineKeyboardBuilder()
    if current_page > 0:
        kb.button(text=f"◀️ {i18n.pagination.prev()}", callback_data=f"search_prev_{user_id}")
    if current_page < total_pages - 1:
        kb.button(text=f"{i18n.pagination.next()} ▶️", callback_data=f"search_next_{user_id}")
    kb.button(text=f"❌ {i18n.pagination.close()}", callback_data=f"search_delete_{user_id}")
    kb.adjust(2, 1)

    # Отправка или редактирование
    try:
        if data['message_id'] is None:
            # Первая отправка сообщения
            sent = await bot.send_message(
                user_id,
                msg,
                reply_markup=kb.as_markup(),
                parse_mode='HTML'
            )
            user_search_data[user_id]['message_id'] = sent.message_id
        else:
            # Редактирование существующего сообщения
            await bot.edit_message_text(
                chat_id=user_id,
                message_id=data['message_id'],
                text=msg,
                reply_markup=kb.as_markup(),
                parse_mode='HTML'
            )
    except Exception as e:
        print(f"Error editing message: {e}")
        # Если редактирование не удалось (например, сообщение было удалено), отправляем новое
        sent = await bot.send_message(
            user_id,
            msg,
            reply_markup=kb.as_markup(),
            parse_mode='HTML'
        )
        user_search_data[user_id]['message_id'] = sent.message_id


@router.callback_query(F.data.startswith("search_"))
async def handle_search_pagination(callback: CallbackQuery, bot: Bot, i18n: TranslatorRunner):
    user_id = callback.from_user.id
    action = callback.data.split('_')[1]

    if user_id not in user_search_data:
        await callback.answer(i18n.search.expired())
        try:
            await bot.delete_message(chat_id=user_id, message_id=callback.message.message_id)
        except:
            pass
        return

    if action == "prev":
        user_search_data[user_id]['current_page'] -= 1
        await send_page(user_id, bot, i18n)
        await callback.answer()
    elif action == "next":
        user_search_data[user_id]['current_page'] += 1
        await send_page(user_id, bot, i18n)
        await callback.answer()
    elif action == "delete":
        try:
            await bot.delete_message(chat_id=user_id, message_id=user_search_data[user_id]['message_id'])
        except:
            pass
        if user_id in user_search_data:
            del user_search_data[user_id]
        await callback.answer()


async def check_tlog(user, call, date, time, band, mode):
    db = Database(os.getenv('DATABASE_NAME'))
    chck_table = db.check_exist_table(call)
    if chck_table:
        return db.check_for_tlog(user, call, date, time, band, mode)
    return False


@router.startup()
async def start_cleanup():
    asyncio.create_task(cleanup_old_searches())


async def cleanup_old_searches():
    while True:
        await asyncio.sleep(3600)  # каждые 60 минут
        user_search_data.clear()
        print("✅ Очистка старых данных поиска выполнена.")