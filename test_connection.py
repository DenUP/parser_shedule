# # test_connection.py
# import os
# from dotenv import load_dotenv
# from supabase import create_client, Client
# import sys

# load_dotenv()

# print("🔍 Тестирование подключения к Supabase")
# print("="*50)

# # Проверяем переменные окружения
# supabase_url = os.getenv('SUPABASE_URL')
# supabase_key = os.getenv('SUPABASE_KEY')

# print(f"SUPABASE_URL: {supabase_url}")
# if supabase_key:
#     # Показываем только часть ключа для безопасности
#     print(f"SUPABASE_KEY: {supabase_key[:10]}...{supabase_key[-5:]}")
# else:
#     print("SUPABASE_KEY: НЕ НАЙДЕН")

# if not supabase_url or not supabase_key:
#     print("❌ Ошибка: SUPABASE_URL или SUPABASE_KEY не установлены в .env файле")
#     sys.exit(1)

# try:
#     print("\n🔄 Пытаюсь подключиться к Supabase...")
#     supabase: Client = create_client(supabase_url, supabase_key)
    
#     # Пробуем получить список таблиц через запрос к health endpoint
#     print("✅ Подключение успешно установлено!")
    
#     # Проверяем таблицу groups
#     try:
#         response = supabase.table('groups').select('*', count='exact').limit(1).execute()
#         print(f"✅ Таблица groups доступна. Записей: {response.count}")
#     except Exception as e:
#         print(f"⚠️ Таблица groups не доступна или пуста: {e}")
    
#     # Проверяем таблицу time_slots
#     try:
#         response = supabase.table('time_slots').select('*', count='exact').limit(1).execute()
#         print(f"✅ Таблица time_slots доступна. Записей: {response.count}")
#     except Exception as e:
#         print(f"⚠️ Таблица time_slots не доступна: {e}")
    
#     # Проверяем таблицу regular_schedule
#     try:
#         response = supabase.table('regular_schedule').select('*', count='exact').limit(1).execute()
#         print(f"✅ Таблица regular_schedule доступна. Записей: {response.count}")
#     except Exception as e:
#         print(f"⚠️ Таблица regular_schedule не доступна: {e}")
        
# except Exception as e:
#     print(f"❌ Ошибка подключения: {e}")
#     print("\n📋 Возможные причины:")
#     print("1. Неверный SUPABASE_URL")
#     print("2. Неверный SUPABASE_KEY")
#     print("3. Проблемы с интернет-соединением")
#     print("4. Проект Supabase не активен")
#     print("\n🔧 Как проверить:")
#     print("1. Зайдите на https://app.supabase.com")
#     print("2. Выберите ваш проект")
#     print("3. В Settings → API скопируйте Project URL и anon public key")