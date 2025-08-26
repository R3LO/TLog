from utils.database import Database
import os

async def is_user_blocked(user_id: int) -> bool:
    """Проверяет, заблокирован ли пользователь"""
    db = Database(os.getenv('DATABASE_NAME'))
    user = db.select_user_id(user_id)
    return user and user[5] == 'Y'

async def is_user_registered(user_id: int) -> bool:
    """Проверяет, зарегистрирован ли пользователь"""
    db = Database(os.getenv('DATABASE_NAME'))
    user = db.select_user_id(user_id)
    return user is not None

async def get_user_status(user_id: int) -> dict:
    """Возвращает статус пользователя"""
    db = Database(os.getenv('DATABASE_NAME'))
    user = db.select_user_id(user_id)

    if not user:
        return {"registered": False, "blocked": False}

    return {
        "registered": True,
        "blocked": user[5] == 'Y',
        "user_call": user[1],
        "user_name": user[2]
    }