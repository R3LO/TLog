import sqlite3
import re

class Database():
    def __init__(self, db_name):
        self.connection = sqlite3.connect(db_name)
        self.cursor = self.connection.cursor()
        self.create_db()

    def select_user_by_call_sign(self, call_sign: str):
        """Поиск пользователя по позывному"""
        with self.connection:
            return self.cursor.execute(
                "SELECT * FROM users WHERE user_call = ?",
                (call_sign,)
            ).fetchone()




    def quote_ident(self, identifier):
        """Безопасное экранирование идентификаторов"""
        return '"' + identifier.replace('"', '""') + '"'

    # Добавьте эти методы в utils/database.py

    def edit_user(self, user_call, user_name) -> bool:
        try:
            # Простой и надежный параметризованный запрос
            query = "UPDATE users SET user_name = ? WHERE user_call = ?"
            self.cursor.execute(query, (user_name, user_call))
            self.connection.commit()

            # Не проверяем результат, просто возвращаем успех
            print(f"✅ User {user_call} name updated to '{user_name}'")
            return True

        except Exception as e:
            print(f"Error in edit_user: {e}")
            self.connection.rollback()
            return False

    def get_all_lotw_tables(self):
        """Получить все таблицы LoTW"""
        try:
            query = "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%_lotw' ORDER BY name"
            result = self.cursor.execute(query)
            return [table[0] for table in result.fetchall()]
        except Exception as e:
            print(f"Error getting LoTW tables: {e}")
            return []

    def get_rus_regions_count(self, table_name):
        """Получить количество регионов России для таблицы"""
        try:
            safe_table = self.safe_table_name(table_name)
            query = f'''
                SELECT COUNT(*) FROM (
                    SELECT state FROM {self.quote_ident(safe_table)}
                    WHERE country IN ('EUROPEAN RUSSIA', 'ASIATIC RUSSIA')
                    GROUP BY state
                    HAVING state <> ''
                    UNION
                    SELECT state FROM {self.quote_ident(safe_table)}
                    WHERE country = 'KALININGRAD'
                    GROUP BY state
                )
            '''
            result = self.cursor.execute(query)
            return result.fetchone()[0] or 0
        except Exception as e:
            print(f"Error getting RUS regions for {table_name}: {e}")
            return 0

    def get_dxcc_count(self, table_name):
        """Получить количество DXCC стран для таблицы"""
        try:
            safe_table = self.safe_table_name(table_name)
            query = f'''
                SELECT COUNT(*) FROM (
                    SELECT country FROM {self.quote_ident(safe_table)}
                    WHERE country IS NOT NULL AND call != 'TJ1GD'
                    GROUP BY country
                )
            '''
            result = self.cursor.execute(query)
            return result.fetchone()[0] or 0
        except Exception as e:
            print(f"Error getting DXCC count for {table_name}: {e}")
            return 0

    def get_locator_count(self, table_name):
        """Получить количество локаторов для таблицы"""
        try:
            safe_table = self.safe_table_name(table_name)
            query = f'''
                SELECT COUNT(*) FROM (
                    SELECT substr(gridsquare, 1, 4) as loc
                    FROM {self.quote_ident(safe_table)}
                    WHERE loc IS NOT NULL AND call != 'TJ1GD'
                    GROUP BY loc
                )
            '''
            result = self.cursor.execute(query)
            return result.fetchone()[0] or 0
        except Exception as e:
            print(f"Error getting locator count for {table_name}: {e}")
            return 0

    def get_unique_calls_count(self, table_name):
        """Получить количество уникальных позывных для таблицы"""
        try:
            safe_table = self.safe_table_name(table_name)
            query = f'''
                SELECT COUNT(*) FROM (
                    SELECT call FROM {self.quote_ident(safe_table)}
                    WHERE call != 'TJ1GD'
                    GROUP BY call
                )
            '''
            result = self.cursor.execute(query)
            return result.fetchone()[0] or 0
        except Exception as e:
            print(f"Error getting unique calls count for {table_name}: {e}")
            return 0

    def get_full_log(self, user_call):
        try:
            safe_user_call = self.safe_table_name(user_call)
            if not self.check_exist_table(safe_user_call):
                return []

            query = f'''
                SELECT qso_date, time_on, band, mode, call, gridsquare, operator, rst_rcvd, rst_sent
                FROM {self.quote_ident(safe_user_call)}
                WHERE band = '13CM'
                ORDER BY qso_date ASC, time_on ASC;
            '''
            qsos = self.cursor.execute(query)
            return qsos.fetchall()
        except Exception as e:
            print(f"Error in get_full_log: {e}")
            return []

    def get_total_qso_log(self, user_call):
        try:
            safe_user_call = self.safe_table_name(user_call)
            if not self.check_exist_table(safe_user_call):
                return [(0,)]

            query = f'SELECT count(*) FROM {self.quote_ident(safe_user_call)};'
            qsos = self.cursor.execute(query)
            return qsos.fetchall()
        except Exception as e:
            print(f"Error in get_total_qso_log: {e}")
            return [(0,)]
    def get_cosmos_uniq_log(self, user_call):
        query_qsos = f'''
            SELECT
                IIF({user_call}.gridsquare IS NULL,
                    t2.gridsquare,
                    IIF({user_call}.gridsquare = '', t2.gridsquare,
                        IIF({user_call}.gridsquare = 'None', t2.gridsquare, {user_call}.gridsquare)
                    )
                ) AS grid,
                {user_call}.qso_date,
                {user_call}.band,
                {user_call}.time_on,
                {user_call}.mode,
                {user_call}.call,
                {user_call}.rst_sent,
                {user_call}.rst_rcvd
            FROM {user_call}
            LEFT JOIN {user_call+'_lotw'} AS t2
                ON date({user_call}.qso_date) = date(t2.qso_date)
                AND {user_call}.call = t2.call
                AND {user_call}.band = t2.band
                AND {user_call}.time_on = t2.mode
                AND time({user_call}.time_on) BETWEEN time(t2.time_on) AND time(t2.time_on)
            WHERE
                {user_call}.call IS NOT NULL
                AND {user_call}.band = '13CM'
                AND {user_call}.call NOT IN ('TJ1GD')  -- ✅ Указали таблицу явно
            GROUP BY {user_call}.call
            ORDER BY {user_call}.qso_date ASC;
        '''
        qsos = self.cursor.execute(query_qsos)
        return qsos.fetchall()


    def get_total_qso_lotw(self, user_call):
        try:
            safe_lotw = self.safe_table_name(user_call + '_lotw')
            if not self.check_exist_table(safe_lotw):
                return [(0,)]

            query = f'SELECT count(*) FROM {self.quote_ident(safe_lotw)};'
            qsos = self.cursor.execute(query)
            return qsos.fetchall()
        except Exception as e:
            print(f"Error in get_total_qso_lotw: {e}")
            return [(0,)]

    def get_stat_states(self, user_call):
        try:
            safe_lotw = self.safe_table_name(user_call + '_lotw')
            if not self.check_exist_table(safe_lotw):
                return []

            query = f'''
                SELECT country, call, count(*) as QSOs FROM {self.quote_ident(safe_lotw)}
                WHERE country IS NOT NULL AND band = '13CM' AND prop_mode = 'SAT'
                AND sat_name = 'QO-100' AND call NOT IN ('TJ1GD')
                GROUP BY country
                ORDER BY country ASC;
            '''
            stat = self.cursor.execute(query)
            return stat.fetchall()
        except Exception as e:
            print(f"Error in get_stat_states: {e}")
            return []

    def get_stat_loc(self, user_call):
        try:
            safe_lotw = self.safe_table_name(user_call + '_lotw')
            if not self.check_exist_table(safe_lotw):
                return []

            query = f'''
                SELECT substr(gridsquare, 1, 4) as loc, call FROM {self.quote_ident(safe_lotw)}
                WHERE loc IS NOT NULL AND band = '13CM' AND prop_mode = 'SAT'
                AND sat_name = 'QO-100' AND call NOT IN ('TJ1GD')
                GROUP BY loc
                ORDER BY loc ASC;
            '''
            stat = self.cursor.execute(query)
            return stat.fetchall()
        except Exception as e:
            print(f"Error in get_stat_loc: {e}")
            return []

    def get_stat_cqz(self, user_call):
        try:
            safe_lotw = self.safe_table_name(user_call + '_lotw')
            if not self.check_exist_table(safe_lotw):
                return []

            query = f'''
                SELECT cqz, call FROM {self.quote_ident(safe_lotw)}
                WHERE cqz IS NOT NULL AND band = '13CM' AND prop_mode = 'SAT'
                AND sat_name = 'QO-100' AND call NOT IN ('TJ1GD')
                GROUP BY cqz
                ORDER BY cqz ASC;
            '''
            stat = self.cursor.execute(query)
            return stat.fetchall()
        except Exception as e:
            print(f"Error in get_stat_cqz: {e}")
            return []

    def get_stat_ituz(self, user_call):
        try:
            safe_lotw = self.safe_table_name(user_call + '_lotw')
            if not self.check_exist_table(safe_lotw):
                return []

            query = f'''
                SELECT ituz, call FROM {self.quote_ident(safe_lotw)}
                WHERE ituz IS NOT NULL AND band = '13CM' AND prop_mode = 'SAT'
                AND sat_name = 'QO-100' AND call NOT IN ('TJ1GD')
                GROUP BY ituz
                ORDER BY ituz ASC;
            '''
            stat = self.cursor.execute(query)
            return stat.fetchall()
        except Exception as e:
            print(f"Error in get_stat_ituz: {e}")
            return []

    def get_stat_bands(self, user_call):
        try:
            safe_user_call = self.safe_table_name(user_call)
            if not self.check_exist_table(safe_user_call):
                return []

            query = f'''
                SELECT band, mode, count(*) as QSOs FROM {self.quote_ident(safe_user_call)}
                GROUP BY band, mode
                ORDER BY band, mode ASC;
            '''
            stat = self.cursor.execute(query)
            return stat.fetchall()
        except Exception as e:
            print(f"Error in get_stat_bands: {e}")
            return []

    def get_total_uniq_log(self, user_call):
        try:
            safe_user_call = self.safe_table_name(user_call)
            if not self.check_exist_table(safe_user_call):
                return []

            query = f'''
                SELECT call, qso_date, substr(time_on, 1, 5), band, mode
                FROM {self.quote_ident(safe_user_call)}
                WHERE call IS NOT NULL AND band = '13CM' AND call NOT IN ('TJ1GD')
                GROUP BY call
                ORDER BY call ASC;
            '''
            qsos = self.cursor.execute(query)
            return qsos.fetchall()
        except Exception as e:
            print(f"Error in get_total_uniq_log: {e}")
            return []

    def get_total_uniq_lotw(self, user_call):
        try:
            safe_lotw = self.safe_table_name(user_call + '_lotw')
            if not self.check_exist_table(safe_lotw):
                return []

            query = f'''
                SELECT call, qso_date, substr(time_on, 1, 5), band, mode
                FROM {self.quote_ident(safe_lotw)}
                WHERE call IS NOT NULL AND band = '13CM' AND prop_mode = 'SAT'
                AND sat_name = 'QO-100' AND call NOT IN ('TJ1GD')
                GROUP BY call
                ORDER BY call ASC;
            '''
            qsos = self.cursor.execute(query)
            return qsos.fetchall()
        except Exception as e:
            print(f"Error in get_total_uniq_lotw: {e}")
            return []

    def get_stat_ruru(self, user_call):
        try:
            safe_lotw = self.safe_table_name(user_call + '_lotw')
            if not self.check_exist_table(safe_lotw):
                return []

            query = f'''
                SELECT rr.description, call FROM {self.quote_ident(safe_lotw)}
                LEFT JOIN rda_reg_ru rr ON {self.quote_ident(safe_lotw)}.state = rr.rda
                WHERE country in ('EUROPEAN RUSSIA', 'ASIATIC RUSSIA', 'KALININGRAD')
                GROUP BY state
                HAVING state <> ''
                UNION
                SELECT 'Калининградская обл.', call FROM {self.quote_ident(safe_lotw)}
                WHERE country = 'KALININGRAD'
                GROUP BY state
                ORDER BY description ASC;
            '''
            stat = self.cursor.execute(query)
            return stat.fetchall()
        except Exception as e:
            print(f"Error in get_stat_ruru: {e}")
            return []

    def get_stat_ruen(self, user_call):
        try:
            safe_lotw = self.safe_table_name(user_call + '_lotw')
            if not self.check_exist_table(safe_lotw):
                return []

            query = f'''
                SELECT rr.description, call FROM {self.quote_ident(safe_lotw)}
                LEFT JOIN rda_reg_en rr ON {self.quote_ident(safe_lotw)}.state = rr.rda
                WHERE country in ('EUROPEAN RUSSIA', 'ASIATIC RUSSIA', 'KALININGRAD')
                GROUP BY state
                HAVING state <> ''
                UNION
                SELECT 'Kaliningrad', call FROM {self.quote_ident(safe_lotw)}
                WHERE country = 'KALININGRAD'
                GROUP BY state
                ORDER BY description ASC;
            '''
            stat = self.cursor.execute(query)
            return stat.fetchall()
        except Exception as e:
            print(f"Error in get_stat_ruen: {e}")
            return []

    def safe_table_name(self, table_name):
        """Создание безопасного имени таблицы"""
        # Заменяем недопустимые символы на подчеркивания
        safe_name = re.sub(r'[^a-zA-Z0-9_]', '_', table_name)
        # Убеждаемся, что имя не начинается с цифры
        if safe_name and safe_name[0].isdigit():
            safe_name = 't_' + safe_name
        return safe_name

    def create_db(self):
        try:
            query = ('CREATE TABLE IF NOT EXISTS users('
                     'id INTEGER PRIMARY KEY,'
                     'user_call TEXT UNIQUE,'
                     'user_name TEXT,'
                     'telegram_id TEXT UNIQUE,'
                     'operator TEXT,'
                     'blocked TEXT NOT NULL DEFAULT "N");'

                     'CREATE TABLE IF NOT EXISTS w100c('
                     'call TEXT UNIQUE PRIMARY KEY,'
                     'number INTEGER NOT NULL DEFAULT 0);'

                     'CREATE TABLE IF NOT EXISTS w100l('
                     'call TEXT UNIQUE PRIMARY KEY,'
                     'number INTEGER NOT NULL DEFAULT 0);'

                     'CREATE TABLE IF NOT EXISTS w1000b('
                     'call TEXT UNIQUE PRIMARY KEY,'
                     'number INTEGER NOT NULL DEFAULT 0);'

                     'CREATE TABLE IF NOT EXISTS w1000u('
                     'call TEXT UNIQUE PRIMARY KEY,'
                     'number INTEGER NOT NULL DEFAULT 0);'

                     'CREATE TABLE IF NOT EXISTS w25r('
                     'call TEXT UNIQUE PRIMARY KEY,'
                     'number INTEGER NOT NULL DEFAULT 0);')

            self.cursor.executescript(query)
            self.connection.commit()
        except sqlite3.Error as Error:
            print('Ошибка при создании БД: ', Error)


    def delete_all_logs(self, user_call):
        try:
            safe_user_call = self.safe_table_name(user_call)
            safe_lotw = self.safe_table_name(user_call + '_lotw')

            print(f"Deleting from tables: {safe_user_call}, {safe_lotw}")

            query = f'''
                DELETE FROM {self.quote_ident(safe_user_call)};
                DELETE FROM {self.quote_ident(safe_lotw)} WHERE paper_qsl = 'N';
            '''
            self.cursor.executescript(query)
            self.connection.commit()
            print("Delete successful")
            return True
        except Exception as e:
            print(f"Error in delete_all_logs: {e}")
            return False

    def delete_lotw_log(self, user_call):
        try:
            safe_lotw = self.safe_table_name(user_call + '_lotw')
            query = f'DELETE FROM {self.quote_ident(safe_lotw)} WHERE paper_qsl = "N";'
            self.cursor.execute(query)
            self.connection.commit()
            return True
        except Exception as e:
            print(f"Error in delete_lotw_log: {e}")
            return False

    def delete_main_log(self, user_call):
        try:
            safe_user_call = self.safe_table_name(user_call)
            query = f'DELETE FROM {self.quote_ident(safe_user_call)};'
            self.cursor.execute(query)
            self.connection.commit()
            return True
        except Exception as e:
            print(f"Error in delete_main_log: {e}")
            return False

    def search_qso_data(self, user_call, data):
        try:
            # Экранируем имя таблицы
            safe_user_call = self.safe_table_name(user_call)
            safe_lotw = self.safe_table_name(user_call + '_lotw')

            # Проверяем существование основной таблицы
            if not self.check_exist_table(safe_user_call):
                print(f"Table {safe_user_call} does not exist")
                return []

            # Проверяем существование таблицы LOTW
            if not self.check_exist_table(safe_lotw):
                print(f"Table {safe_lotw} does not exist")
                # Если таблицы LOTW нет, используем только основную таблицу
                query = f'''
                    SELECT date({self.quote_ident(safe_user_call)}.qso_date),
                           time({self.quote_ident(safe_user_call)}.time_on),
                           {self.quote_ident(safe_user_call)}.call,
                           {self.quote_ident(safe_user_call)}.band,
                           {self.quote_ident(safe_user_call)}.mode,
                           substr(IIF({self.quote_ident(safe_user_call)}.gridsquare IS NULL OR
                                      {self.quote_ident(safe_user_call)}.gridsquare = '' OR
                                      {self.quote_ident(safe_user_call)}.gridsquare = 'None',
                                    '',
                                    {self.quote_ident(safe_user_call)}.gridsquare), 1, 4) AS grid,
                           'N' AS qsl
                    FROM {self.quote_ident(safe_user_call)}
                    WHERE {self.quote_ident(safe_user_call)}.call LIKE ?
                       OR {self.quote_ident(safe_user_call)}.gridsquare LIKE ?
                    GROUP BY date({self.quote_ident(safe_user_call)}.qso_date),
                             {self.quote_ident(safe_user_call)}.call,
                             {self.quote_ident(safe_user_call)}.band,
                             {self.quote_ident(safe_user_call)}.mode, grid
                    ORDER BY date({self.quote_ident(safe_user_call)}.qso_date) DESC
                    LIMIT 80'''
                qsos = self.cursor.execute(query, (f'%{data}%', f'%{data}%'))
            else:
                # Если обе таблицы существуют, делаем JOIN
                query = f'''
                    SELECT date({self.quote_ident(safe_user_call)}.qso_date),
                           time({self.quote_ident(safe_user_call)}.time_on),
                           {self.quote_ident(safe_user_call)}.call,
                           {self.quote_ident(safe_user_call)}.band,
                           {self.quote_ident(safe_user_call)}.mode,
                           substr(
                               IIF(t2.gridsquare NOT NULL AND t2.gridsquare != '' AND t2.gridsquare != 'None',
                                   t2.gridsquare,
                                   IIF({self.quote_ident(safe_user_call)}.gridsquare IS NULL OR
                                       {self.quote_ident(safe_user_call)}.gridsquare = '' OR
                                       {self.quote_ident(safe_user_call)}.gridsquare = 'None',
                                       '',
                                       {self.quote_ident(safe_user_call)}.gridsquare)
                               ), 1, 4) AS grid,
                           IIF(t2.qsl_rcvd = 'Y', 'Y', 'N') AS qsl
                    FROM {self.quote_ident(safe_user_call)}
                    LEFT JOIN {self.quote_ident(safe_lotw)} AS t2 ON
                        date({self.quote_ident(safe_user_call)}.qso_date) = date(t2.qso_date)
                        AND {self.quote_ident(safe_user_call)}.call = t2.call
                        AND {self.quote_ident(safe_user_call)}.band = t2.band
                        AND {self.quote_ident(safe_user_call)}.mode = t2.mode
                        AND time({self.quote_ident(safe_user_call)}.time_on)
                            BETWEEN time(t2.time_on, '-30 minutes') AND time(t2.time_on, '+30 minutes')
                    WHERE {self.quote_ident(safe_user_call)}.call LIKE ?
                       OR {self.quote_ident(safe_user_call)}.gridsquare LIKE ?
                    GROUP BY date({self.quote_ident(safe_user_call)}.qso_date),
                             {self.quote_ident(safe_user_call)}.call,
                             {self.quote_ident(safe_user_call)}.band,
                             {self.quote_ident(safe_user_call)}.mode, grid, qsl
                    ORDER BY date({self.quote_ident(safe_user_call)}.qso_date) DESC
                    LIMIT 80'''
                qsos = self.cursor.execute(query, (f'%{data}%', f'%{data}%'))

            return qsos.fetchall()

        except Exception as e:
            print(f"Error in search_qso_data: {e}")
            return []

    def check_call_diplomas(self, user, table):
        try:
            safe_table = self.safe_table_name(table)
            query = f'SELECT number FROM {self.quote_ident(safe_table)} WHERE call = ? LIMIT 1'
            numbers = self.cursor.execute(query, (user,))
            res = numbers.fetchone()
            return res if res else (0,)
        except Exception as e:
            print(f"Error in check_call_diplomas: {e}")
            return (0,)

    def get_last_number_diplomas(self, table):
        try:
            safe_table = self.safe_table_name(table)
            query = f'SELECT * FROM {self.quote_ident(safe_table)} ORDER BY number DESC LIMIT 1'
            numbers = self.cursor.execute(query)
            last_number = numbers.fetchone()
            return last_number if last_number else (0, 0)
        except Exception as e:
            print(f"Error in get_last_number_diplomas: {e}")
            return (0, 0)

    def add_call_diplomas(self, user, table, number):
        try:
            safe_table = self.safe_table_name(table)
            query = f'INSERT OR REPLACE INTO {self.quote_ident(safe_table)} (call, number) VALUES (?, ?)'
            self.cursor.execute(query, (user, number))
            self.connection.commit()
        except Exception as e:
            print(f"Error in add_call_diplomas: {e}")

    def add_user(self, call_sign: str, user_name: str, telegram_id: int, operator: str = None):
        """Добавление нового пользователя"""
        with self.connection:
            self.cursor.execute(
                """INSERT INTO users (user_call, user_name, telegram_id, operator, blocked)
                VALUES (?, ?, ?, ?, 'N')""",
                (call_sign, user_name, str(telegram_id), operator or call_sign)
            )
            self.connection.commit()

    def add_table_user(self, user_call) -> None:
        try:
            safe_user_call = self.safe_table_name(user_call)
            safe_lotw = self.safe_table_name(user_call + '_lotw')

            query = f'''
                CREATE TABLE IF NOT EXISTS {self.quote_ident(safe_user_call)}(
                    qso_date TEXT,
                    time_on TEXT,
                    band TEXT,
                    mode TEXT,
                    call TEXT,
                    gridsquare TEXT,
                    operator TEXT,
                    rst_rcvd TEXT,
                    rst_sent TEXT,
                    PRIMARY KEY(qso_date, band, mode, call)
                );

                CREATE TABLE IF NOT EXISTS {self.quote_ident(safe_lotw)}(
                    qso_date TEXT,
                    time_on TEXT,
                    band TEXT,
                    mode TEXT,
                    call TEXT,
                    gridsquare TEXT,
                    prop_mode TEXT,
                    sat_name TEXT,
                    qsl_rcvd TEXT,
                    dxcc TEXT,
                    country TEXT,
                    state TEXT,
                    cqz INTEGER,
                    ituz INTEGER,
                    operator TEXT,
                    paper_qsl TEXT DEFAULT "N",
                    PRIMARY KEY(qso_date, time_on, band, mode, call, gridsquare)
                );
            '''
            self.cursor.executescript(query)
            self.connection.commit()
        except sqlite3.Error as Error:
            print('Ошибка при создании таблицы пользователя: ', Error)

    def select_user_id(self, telegram_id: int):
        """Поиск пользователя по Telegram ID"""
        with self.connection:
            return self.cursor.execute(
                "SELECT * FROM users WHERE telegram_id = ?",
                (str(telegram_id),)
            ).fetchone()
            
    def is_user_blocked(self, telegram_id: int) -> bool:
        """Проверка блокировки пользователя"""
        user = self.select_user_id(telegram_id)
        return user and user[5] == 'Y'

    def add_user_qso_data(self, user_call, data):
        try:
            safe_user_call = self.safe_table_name(user_call)
            query = f'''
                INSERT OR REPLACE INTO {self.quote_ident(safe_user_call)}
                (call, qso_date, time_on, band, mode, gridsquare, operator, rst_rcvd, rst_sent)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            '''
            self.cursor.executemany(query, data)
            self.connection.commit()
        except Exception as e:
            print(f"Error in add_user_qso_data: {e}")

    def add_user_lotw_data(self, user_call, data):
        try:
            # Используем safe_table_name для безопасного имени таблицы
            safe_user_call = self.safe_table_name(user_call)

            query = f'''
                INSERT OR REPLACE INTO {self.quote_ident(safe_user_call)}
                (call, band, mode, qso_date, time_on, prop_mode, sat_name, qsl_rcvd,
                dxcc, country, gridsquare, state, cqz, ituz, operator)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            '''
            self.cursor.executemany(query, data)
            self.connection.commit()
            print(f"Successfully added {len(data)} records to {safe_user_call}")
            return True
        except Exception as e:
            print(f"Error in add_user_lotw_data: {e}")
            return False

    def check_for_tlog(self, user, call, date, time, band, mode):
        try:
            safe_call = self.safe_table_name(call)
            query = f'''
                SELECT * FROM {self.quote_ident(safe_call)}
                WHERE call = ?
                AND date(qso_date) = date(?)
                AND band = ?
                AND mode = ?
                AND time(time_on) BETWEEN time(?, "-30 minutes") AND time(?, "+30 minutes")
            '''
            chk = self.cursor.execute(query, (user, date, band, mode, time, time))
            result = chk.fetchall()
            return len(result) > 0
        except Exception as e:
            print(f"Error in check_for_tlog: {e}")
            return False

    def check_exist_table(self, table_name):
        try:
            safe_table_name = self.safe_table_name(table_name)
            query = "SELECT name FROM sqlite_master WHERE type='table' AND name=?"
            result = self.cursor.execute(query, (safe_table_name,)).fetchone()
            return result is not None
        except Exception as e:
            print(f"Error checking table existence: {e}")
            return False

    def __del__(self):
        try:
            self.cursor.close()
            self.connection.close()
        except:
            pass