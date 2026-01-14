# smart_parser.py - Исправленный парсер с правильной логикой строк
import os
import sys
import pandas as pd
import numpy as np
from datetime import datetime
import re
import chardet
from collections import defaultdict
from dotenv import load_dotenv
from supabase import create_client, Client
import time
from functools import wraps
import json

load_dotenv()

def retry_with_backoff(max_retries=3, backoff_factor=2):
    """Декоратор для повторных попыток с экспоненциальной задержкой"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt == max_retries - 1:
                        raise e
                    wait_time = backoff_factor ** attempt
                    print(f"   ⏳ Повторная попытка через {wait_time} сек... (попытка {attempt + 1}/{max_retries})")
                    time.sleep(wait_time)
            return None
        return wrapper
    return decorator

def clean_nan_values(data):
    """Рекурсивно очищает данные от NaN значений"""
    if isinstance(data, dict):
        return {k: clean_nan_values(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [clean_nan_values(item) for item in data]
    elif isinstance(data, float) and (pd.isna(data) or np.isnan(data)):
        return None
    elif data == 'nan' or data == 'NaN' or data == 'null':
        return None
    else:
        return data

class SmartScheduleParser:
    def __init__(self):
        # Инициализация Supabase
        self.supabase_url = os.getenv('SUPABASE_URL')
        self.supabase_key = os.getenv('SUPABASE_KEY')
        
        if not self.supabase_url or not self.supabase_key:
            raise ValueError("Не установлены SUPABASE_URL и SUPABASE_KEY в .env файле")
        
        self.supabase: Client = create_client(self.supabase_url, self.supabase_key)
        
        self.data_folder = "data/input"
        os.makedirs(self.data_folder, exist_ok=True)
        
        # Дни недели
        self.days_map = {
            'понедельник': 1,
            'вторник': 2,
            'среда': 3,
            'четверг': 4,
            'пятница': 5,
            'суббота': 6
        }
        
        # Целевые группы
        self.target_groups = ['11', '12', '21', '22', '22-27ТМ', '22-2ИСП', 
                            '23-29ТМ', '23-3ИСП', '24-31ТМ', '25-33ТМ']
        
        # Данные
        self.df = None
        self.header_row = None  # Строка с заголовком таблицы
        self.day_columns = {}  # Словарь: (неделя, день) -> БАЗОВАЯ колонка
        self.group_locations = []  # (row, group_col, pair_col, group_name, pair_number)
        self.group_id_map = {}
        self.schedule_table_name = "regular_schedule"
        self.time_slot_map = {}

    @retry_with_backoff(max_retries=3, backoff_factor=2)
    def safe_supabase_delete(self, table_name, condition=None):
        """Безопасное удаление с повторными попытками"""
        table = self.supabase.table(table_name)
        if condition:
            return table.delete().eq(*condition).execute()
        else:
            return table.delete().neq('id', 0).execute()
    
    @retry_with_backoff(max_retries=3, backoff_factor=2)
    def safe_supabase_insert(self, table_name, data):
        """Безопасная вставка с повторными попытками"""
        cleaned_data = clean_nan_values(data)
        return self.supabase.table(table_name).insert(cleaned_data).execute()
    
    def load_time_slot_mapping(self):
        """Загружает маппинг временных слотов из базы данных"""
        print("🕐 Загружаю маппинг временных слотов...")
        try:
            response = self.supabase.table('time_slots').select('id, day_of_week, pair_number').execute()
            if response.data:
                for slot in response.data:
                    day_of_week = slot['day_of_week']
                    pair_number = slot['pair_number']
                    key = (day_of_week, pair_number)
                    self.time_slot_map[key] = slot['id']
                print(f"✅ Загружено {len(self.time_slot_map)} временных слотов")
                return True
            else:
                print("⚠️ В таблице time_slots нет данных")
                return False
        except Exception as e:
            print(f"❌ Ошибка загрузки временных слотов: {e}")
            return False
    
    def detect_file_encoding(self, file_path: str) -> str:
        """Определяет кодировку файла"""
        with open(file_path, 'rb') as f:
            raw_data = f.read(10000)
            result = chardet.detect(raw_data)
            encoding = result['encoding'] or 'utf-8'
            print(f"📊 Определена кодировка: {encoding} (уверенность: {result['confidence']:.2%})")
            return encoding
    
    def load_schedule_file(self, file_path: str):
        """Загружает файл расписания"""
        print(f"📂 Загружаю файл: {os.path.basename(file_path)}")
        
        encoding = self.detect_file_encoding(file_path)
        
        if file_path.endswith('.csv'):
            # Пробуем разные разделители
            separators = [';', ',', '\t', '|']
            for sep in separators:
                try:
                    self.df = pd.read_csv(file_path, sep=sep, header=None, dtype=str, encoding=encoding)
                    print(f"✅ Загружен с разделителем: '{sep}'")
                    break
                except Exception as e:
                    continue
            
            if self.df is None:
                try:
                    self.df = pd.read_csv(file_path, header=None, dtype=str, encoding=encoding)
                    print("✅ Загружен (автоопределение разделителя)")
                except Exception as e:
                    print(f"❌ Не удалось загрузить CSV: {e}")
                    return False
        else:
            try:
                self.df = pd.read_excel(file_path, header=None, dtype=str)
                print("✅ Excel файл загружен")
            except Exception as e:
                print(f"❌ Не удалось загрузить Excel: {e}")
                return False
        
        self.df = self.df.fillna('')
        print(f"📏 Размер: {self.df.shape[0]} строк, {self.df.shape[1]} колонок")
        return True
    
    def analyze_structure(self):
        """Анализирует структуру файла"""
        print("\n🔍 АНАЛИЗ СТРУКТУРЫ ФАЙЛА")
        print("="*60)
        
        # 1. Находим строку с заголовком (содержит "ГРУППА" и дни недели)
        for row_idx in range(min(20, len(self.df))):
            row_text = ' '.join(str(cell) for cell in self.df.iloc[row_idx] if str(cell).strip())
            row_lower = row_text.lower()
            
            if 'группа' in row_lower and 'понедельник' in row_lower:
                self.header_row = row_idx
                print(f"📅 Строка заголовка найдена: {self.header_row}")
                break
        
        if self.header_row is None:
            print("❌ Не найдена строка с заголовком")
            return False
        
        # 2. Парсим заголовок для определения структуры колонок - ИСПРАВЛЕНО
        self._parse_header()
        
        # 3. Находим все группы
        print("\n🔎 ПОИСК ГРУПП:")
        self.group_locations = []
        
        current_group = None
        current_group_row = None
        
        # Проходим по строкам после заголовка
        for row_idx in range(self.header_row + 1, len(self.df)):
            # Проверяем первую колонку на наличие группы
            cell0 = str(self.df.iloc[row_idx, 0]).strip()
            
            # Проверяем, является ли это группой
            is_group_row = False
            group_name = None
            
            # Проверяем на простые двухзначные группы
            if re.match(r'^[12]\d$', cell0):
                is_group_row = True
                group_name = cell0
            # Проверяем на группы с дефисом (например, 22-27ТМ, 23-3ИСП)
            elif re.match(r'^[12]\d-\d+[А-ЯЁа-яёA-Za-z]+$', cell0):
                is_group_row = True
                group_name = cell0
            
            # Если нашли новую группу, обновляем текущую
            if is_group_row:
                current_group = group_name
                current_group_row = row_idx
                print(f"   Найдена группа {group_name} на строке {row_idx}")
            
            # Проверяем вторую колонку на номер пары (для текущей группы)
            if current_group and row_idx >= current_group_row:
                cell1 = str(self.df.iloc[row_idx, 1]).strip()
                
                # Проверяем, является ли это номером пары
                if cell1.isdigit() and 1 <= int(cell1) <= 4:
                    pair_num = int(cell1)
                    # Сохраняем: (row_idx, group_col, pair_col, group_name, pair_number)
                    # group_col = 0, pair_col = 1
                    self.group_locations.append((row_idx, 0, 1, current_group, pair_num))
                    print(f"      Пара {pair_num} для группы {current_group} на строке {row_idx}")
                # Если в первой колонке пусто, но во второй есть номер пары - это продолжение текущей группы
                elif not cell0 and cell1.isdigit() and 1 <= int(cell1) <= 4:
                    pair_num = int(cell1)
                    self.group_locations.append((row_idx, 0, 1, current_group, pair_num))
                    print(f"      Пара {pair_num} для группы {current_group} на строке {row_idx} (продолжение)")
        
        print(f"✅ Найдено {len(self.group_locations)} вхождений групп")
        
        # Фильтруем целевые группы
        filtered = []
        for loc in self.group_locations:
            if loc[3] in self.target_groups:
                filtered.append(loc)
        
        self.group_locations = filtered
        print(f"🎯 Целевых групп: {len(self.group_locations)}")
        
        return True
    
    def _parse_header(self):
        """Парсит заголовок таблицы - ИСПРАВЛЕННАЯ ВЕРСИЯ"""
        print("\n📋 ПАРСИНГ ЗАГОЛОВКА:")
        
        header_row = self.header_row
        week_type = 'odd'  # Начинаем с нечетной недели
        pair_marker_seen = False  # Первый маркер "№ пары" относится к нечетной неделе
        
        # Проходим по колонкам заголовка
        for col_idx in range(self.df.shape[1]):
            cell = str(self.df.iloc[header_row, col_idx]).strip().lower()
            
            # Если видим "№ пары" - это разделитель недель
            if '№ пары' in cell:
                if not pair_marker_seen:
                    # Первый маркер: остаемся на нечетной неделе
                    pair_marker_seen = True
                else:
                    # Второй маркер: переходим на четную неделю
                    print(f"   Начало четной недели в колонке {col_idx}")
                    week_type = 'even'
                continue
            
            # Проверяем, является ли ячейка днем недели
            for day_name, day_num in self.days_map.items():
                if day_name in cell:
                    # Сохраняем БАЗОВУЮ колонку дня (где начинается дисциплина)
                    # Для каждого дня: колонка дисциплины и колонка кабинета (следующая)
                    self.day_columns[(week_type, day_num)] = col_idx
                    print(f"   {week_type} неделя: {day_name} → колонка дисциплины {col_idx}, кабинет {col_idx + 1}")
                    break
        
        # Проверяем строку с подписями (дисциплина/кабинет)
        if header_row + 1 < len(self.df):
            print(f"\n📝 Строка подписей (строка {header_row + 1}):")
            for col_idx in range(min(30, self.df.shape[1])):
                cell = str(self.df.iloc[header_row + 1, col_idx]).strip()
                if cell:
                    print(f"   Колонка {col_idx}: '{cell}'")
    
    def create_groups_dataframe(self):
        """Создает DataFrame для групп"""
        print("\n📊 СОЗДАНИЕ DATAFRAME ДЛЯ ГРУПП:")
        
        unique_groups = set()
        for location in self.group_locations:
            unique_groups.add(location[3])
        
        for group in self.target_groups:
            unique_groups.add(group)
        
        # Загружаем существующие группы
        existing_file = os.path.join(self.data_folder, "groups_rows.csv")
        next_id = 1
        
        if os.path.exists(existing_file):
            try:
                existing_df = pd.read_csv(existing_file)
                if not existing_df.empty:
                    existing_map = {}
                    for _, row in existing_df.iterrows():
                        existing_map[str(row['name']).strip()] = int(row['id'])
                    next_id = max(existing_map.values()) + 1
                    print(f"📁 Загружено {len(existing_map)} существующих групп")
            except:
                pass
        
        # Создаем маппинг ID
        self.group_id_map = {}
        for group_name in sorted(unique_groups):
            if group_name in self.group_id_map:
                continue
            
            if 'existing_map' in locals() and group_name in existing_map:
                self.group_id_map[group_name] = existing_map[group_name]
            else:
                self.group_id_map[group_name] = next_id
                next_id += 1
        
        # Создаем DataFrame
        data = []
        for group_name, group_id in self.group_id_map.items():
            count = len([loc for loc in self.group_locations if loc[3] == group_name])
            data.append({
                'id': group_id,
                'name': group_name,
                'found_count': count,
                'created_at': datetime.now().isoformat()
            })
        
        self.groups_df = pd.DataFrame(data)
        print(f"✅ Создано {len(self.groups_df)} групп")
        
        groups_file = os.path.join(self.data_folder, "processed_groups.csv")
        self.groups_df.to_csv(groups_file, index=False, encoding='utf-8')
        print(f"💾 Группы сохранены в: {groups_file}")
        
        return self.groups_df
    
    def parse_schedule(self):
        """Парсит расписание - ИСПРАВЛЕННАЯ ВЕРСИЯ"""
        print("\n📊 ПАРСИНГ РАСПИСАНИЯ")
        print("="*60)
        
        if not self.group_locations:
            print("❌ Нет данных групп для парсинга")
            return pd.DataFrame()
        
        results = []
        schedule_id = 1
        
        print(f"🔍 Обрабатываю {len(self.group_locations)} вхождений групп...")
        
        # Для каждой найденной группы
        for location in self.group_locations:
            group_row, group_col, pair_col, group_name, pair_number = location
            
            if group_name not in self.group_id_map:
                print(f"⚠️ Группа '{group_name}' не найдена в маппинге ID")
                continue
            
            group_id = self.group_id_map[group_name]
            
            print(f"\n👥 Группа '{group_name}', пара {pair_number}:")
            print(f"   Строка группы: {group_row}")
            
            # ИСПРАВЛЕННАЯ ЛОГИКА СТРОК:
            # Согласно структуре CSV файла:
            # строка X     → группа + № пары + дисциплины (нечетная неделя) + дисциплины (четная неделя)
            # строка X+1   → преподаватели (нечетная неделя) + преподаватели (четная неделя)
            # строка X+2   → следующая пара (если есть) или следующая группа
            
            discipline_row = group_row  # Дисциплины в той же строке, что и группа
            teacher_row = group_row + 1  # Преподаватели в следующей строке
            
            if teacher_row >= len(self.df):
                print(f"⚠️ Недостаточно строк для группы {group_name}")
                continue
            
            print(f"   Дисциплины: строка {discipline_row}")
            print(f"   Преподаватели: строка {teacher_row}")
            
            # ИСПРАВЛЕННЫЙ ЦИКЛ: Парсим и нечетную, и четную недели
            # Обе недели в одних и тех же строках, но разных колонках
            print(f"\n   📅 ОБРАБОТКА НЕДЕЛЬ (нечетная и четная):")
            
            for (week_type, day_of_week), base_col in self.day_columns.items():
                # Получаем дисциплину из строки дисциплин
                cell_value = self.df.iloc[discipline_row, base_col]
                
                # Обрабатываем различные типы данных
                if pd.isna(cell_value):
                    discipline = ""
                else:
                    discipline = str(cell_value).strip()
                    # Убираем лишние кавычки
                    if discipline.startswith('"') and discipline.endswith('"'):
                        discipline = discipline[1:-1]
                
                # Пропускаем пустые значения
                if not discipline or discipline.lower() in ('nan', 'none', ''):
                    continue
                
                # Получаем кабинет из следующей колонки
                cabinet = ""
                if base_col + 1 < self.df.shape[1]:
                    cabinet_cell = self.df.iloc[discipline_row, base_col + 1]
                    if not pd.isna(cabinet_cell):
                        cabinet = str(cabinet_cell).strip()
                        if cabinet.lower() in ('nan', 'none', ''):
                            cabinet = ""
                
                # Если в дисциплине есть разделитель ';', разделяем
                if ';' in discipline:
                    parts = [p.strip() for p in discipline.split(';') if p.strip()]
                    if len(parts) >= 2:
                        discipline = parts[0]
                        # Если кабинета еще нет, берем из второй части
                        if not cabinet:
                            cabinet = parts[1]
                    elif len(parts) == 1:
                        discipline = parts[0]
                
                # Получаем преподавателя из строки преподавателей
                teacher = ""
                if base_col < self.df.shape[1]:
                    teacher_cell = self.df.iloc[teacher_row, base_col]
                    if not pd.isna(teacher_cell):
                        teacher = str(teacher_cell).strip()
                        if teacher.lower() in ('nan', 'none', ''):
                            teacher = ""
                
                # Фильтруем некорректных преподавателей
                if teacher:
                    # Убираем лишние точки и пробелы в конце
                    teacher = teacher.rstrip('. ')
                    if teacher.isdigit() or 'преподаватель' in teacher.lower() or len(teacher) < 2:
                        teacher = None
                    elif teacher:
                        teacher = teacher[:100]
                
                # Ищем time_slot_id
                time_slot_key = (day_of_week, int(pair_number))
                time_slot_id = self.time_slot_map.get(time_slot_key)
                
                if not time_slot_id:
                    print(f"      ⚠️ Не найден time_slot для дня {day_of_week}, пара {pair_number}")
                    time_slot_id = 1  # Значение по умолчанию
                
                # Создаем запись только если есть дисциплина
                if discipline:
                    record = clean_nan_values({
                        'id': schedule_id,
                        'group_id': group_id,
                        'time_slot_id': time_slot_id,
                        'week_parity': week_type,
                        'subject_name': discipline[:100],
                        'teacher_name': teacher if teacher else None,
                        'classroom': cabinet[:20] if cabinet else None,
                        'created_at': datetime.now().isoformat()
                    })
                    
                    results.append(record)
                    schedule_id += 1
                    
                    # Выводим для отладки
                    day_name = [k for k, v in self.days_map.items() if v == day_of_week][0]
                    week_str = 'нечетная' if week_type == 'odd' else 'четная'
                    print(f"      {week_str} неделя, {day_name}: {discipline[:30]}{'...' if len(discipline) > 30 else ''} "
                          f"{'(каб. ' + cabinet + ')' if cabinet else ''} "
                          f"{'(преп. ' + teacher + ')' if teacher else ''}")
        
        result_df = pd.DataFrame(results)
        result_df = result_df.replace({np.nan: None, 'nan': None, 'NaN': None, 'null': None})
        
        print(f"\n✅ Распарсено {len(result_df)} занятий")
        
        # Группируем по группам
        if not result_df.empty:
            grouped = result_df.groupby('group_id').size()
            print("\n📊 РАСПРЕДЕЛЕНИЕ ПО ГРУППАМ:")
            for group_id, count in grouped.items():
                group_name = [k for k, v in self.group_id_map.items() if v == group_id][0]
                print(f"   Группа '{group_name}' (ID: {group_id}): {count} занятий")
        
        # Сохраняем результат
        if not result_df.empty:
            schedule_file = os.path.join(self.data_folder, "parsed_schedule_detailed.csv")
            result_df.to_csv(schedule_file, index=False, encoding='utf-8', na_rep='')
            print(f"💾 Расписание сохранено в: {schedule_file}")
        
        return result_df
    
    def check_supabase_connection(self):
        """Проверяет соединение с Supabase"""
        print("🔗 Проверка соединения с Supabase...")
        try:
            response = self.supabase.table('groups').select('count').limit(1).execute()
            print("✅ Соединение с Supabase установлено")
            return True
        except Exception as e:
            print(f"❌ Ошибка соединения с Supabase: {e}")
            return False
    
    def upload_to_supabase(self):
        """Загружает данные в Supabase"""
        print("\n📤 ЗАГРУЗКА В SUPABASE")
        print("="*60)
        
        try:
            # 1. Загружаем группы
            print("1. Загружаю группы...")
            if hasattr(self, 'groups_df') and not self.groups_df.empty:
                print("   Удаляю старые записи для целевых групп...")
                for group_name in self.target_groups:
                    try:
                        self.safe_supabase_delete('groups', ('name', group_name))
                        print(f"   Удалена группа: {group_name}")
                        time.sleep(1)
                    except Exception as e:
                        print(f"   ⚠️ Не удалось удалить группу {group_name}: {e}")
                
                # Загружаем пачками
                records = self.groups_df[['id', 'name', 'created_at']].to_dict('records')
                cleaned_records = [clean_nan_values(record) for record in records]
                batch_size = 5
                
                for i in range(0, len(cleaned_records), batch_size):
                    batch = cleaned_records[i:i + batch_size]
                    try:
                        self.safe_supabase_insert('groups', batch)
                        print(f"   Загружено {min(i + batch_size, len(cleaned_records))}/{len(cleaned_records)} групп")
                        time.sleep(2)
                    except Exception as e:
                        print(f"   ❌ Ошибка загрузки групп {i}-{i+batch_size}: {e}")
                
                print("✅ Группы загружены")
            else:
                print("⚠️ Нет данных групп для загрузки")
            
            # 2. Загружаем расписание
            print("\n2. Загружаю расписание в regular_schedule...")
            schedule_file = os.path.join(self.data_folder, "parsed_schedule_detailed.csv")
            if os.path.exists(schedule_file):
                schedule_df = pd.read_csv(schedule_file, keep_default_na=False)
                schedule_df = schedule_df.replace({'': None, 'nan': None, 'NaN': None, 'null': None})
                schedule_df = schedule_df.where(pd.notnull(schedule_df), None)
                
                if not schedule_df.empty:
                    # Проверяем таблицу
                    print("   Проверяю доступность таблицы regular_schedule...")
                    try:
                        test_response = self.supabase.table(self.schedule_table_name).select("count").limit(1).execute()
                        print(f"   ✅ Таблица '{self.schedule_table_name}' доступна")
                    except Exception as e:
                        print(f"   ❌ Таблица '{self.schedule_table_name}' не доступна: {e}")
                        return False
                    
                    # Удаляем старые записи
                    print("   Удаляю старые записи для целевых групп...")
                    target_group_ids = []
                    for group_name in self.target_groups:
                        if group_name in self.group_id_map:
                            target_group_ids.append(self.group_id_map[group_name])
                    
                    for group_id in target_group_ids:
                        try:
                            self.safe_supabase_delete(self.schedule_table_name, ('group_id', group_id))
                            print(f"   Удалены записи для группы ID: {group_id}")
                            time.sleep(2)
                        except Exception as e:
                            print(f"   ⚠️ Ошибка удаления для группы {group_id}: {e}")
                    
                    # Загружаем новые записи
                    print("   Загружаю новые записи...")
                    records_for_upload = []
                    for _, row in schedule_df.iterrows():
                        record = clean_nan_values({
                            'id': int(row['id']) if pd.notnull(row['id']) else None,
                            'group_id': int(row['group_id']) if pd.notnull(row['group_id']) else None,
                            'time_slot_id': int(row['time_slot_id']) if pd.notnull(row['time_slot_id']) else None,
                            'week_parity': row['week_parity'] if pd.notnull(row['week_parity']) else None,
                            'subject_name': row['subject_name'] if pd.notnull(row['subject_name']) else None,
                            'teacher_name': row['teacher_name'] if pd.notnull(row['teacher_name']) else None,
                            'classroom': row['classroom'] if pd.notnull(row['classroom']) else None,
                            'created_at': row['created_at'] if pd.notnull(row['created_at']) else None
                        })
                        
                        if record['id'] and record['group_id'] and record['time_slot_id'] and record['subject_name']:
                            records_for_upload.append(record)
                        else:
                            print(f"⚠️ Пропущена запись с ID {record.get('id')}: отсутствуют обязательные поля")
                    
                    print(f"   Подготовлено {len(records_for_upload)} записей для загрузки")
                    
                    # Загружаем пачками
                    batch_size = 20
                    success_count = 0
                    error_count = 0
                    
                    for i in range(0, len(records_for_upload), batch_size):
                        batch = records_for_upload[i:i + batch_size]
                        try:
                            self.safe_supabase_insert(self.schedule_table_name, batch)
                            success_count += len(batch)
                            print(f"   Загружено {min(i + batch_size, len(records_for_upload))}/{len(records_for_upload)} занятий")
                            time.sleep(3)
                        except Exception as e:
                            error_count += len(batch)
                            print(f"   ⚠️ Ошибка загрузки батча {i//batch_size + 1}: {e}")
                            
                            # Пробуем по одному
                            for record in batch:
                                try:
                                    self.safe_supabase_insert(self.schedule_table_name, [record])
                                    success_count += 1
                                    time.sleep(1)
                                except Exception as single_error:
                                    error_count += 1
                                    print(f"     ❌ Ошибка записи {record.get('id')}: {single_error}")
                    
                    print(f"✅ Расписание загружено в {self.schedule_table_name}: {success_count} успешно, {error_count} с ошибками")
                else:
                    print("⚠️ Нет данных расписания для загрузки")
            else:
                print("⚠️ Файл расписания не найден")
            
            return True
            
        except Exception as e:
            print(f"❌ Ошибка загрузки в Supabase: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def process_file(self, file_path: str):
        """Обрабатывает файл"""
        print(f"\n{'='*80}")
        print(f"🚀 ОБРАБОТКА ФАЙЛА: {os.path.basename(file_path)}")
        print(f"{'='*80}")
        
        # 1. Загружаем файл
        if not self.load_schedule_file(file_path):
            return False
        
        # 2. Анализируем структуру
        if not self.analyze_structure():
            print("❌ Не удалось проанализировать структуру файла")
            return False
        
        # 3. Создаем группы
        self.create_groups_dataframe()
        
        # 4. Загружаем маппинг временных слотов
        if not self.load_time_slot_mapping():
            print("⚠️ Не удалось загрузить временные слоты, но продолжаю...")
        
        # 5. Парсим расписание
        schedule_df = self.parse_schedule()
        
        if schedule_df.empty:
            print("⚠️ Не удалось распарсить расписание")
        
        # 6. Проверяем соединение
        if not self.check_supabase_connection():
            print("⚠️ Проблемы с соединением, но продолжаю обработку...")
        
        # 7. Загружаем в Supabase
        self.upload_to_supabase()
        
        print(f"\n{'='*80}")
        print("✅ ОБРАБОТКА ЗАВЕРШЕНА!")
        print(f"{'='*80}")
        
        return True

def main():
    """Основная функция"""
    print("🔍 Запускаю расширенную диагностику...")
    os.system("python advanced_diagnosis.py")
    
    print("\n" + "="*80)
    print("🚀 Запускаю умный парсер...")
    print("="*80)
    
    file_path = "data/input/raspisanie.csv"
    
    if not os.path.exists(file_path):
        print(f"❌ Файл не найден: {file_path}")
        return
    
    try:
        parser = SmartScheduleParser()
        parser.process_file(file_path)
    except Exception as e:
        print(f"❌ Критическая ошибка: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()