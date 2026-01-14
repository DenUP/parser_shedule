#!/bin/bash
# setup.sh - автоматическая установка зависимостей

echo "🔧 Установка зависимостей для парсера расписания"
echo "================================================"

# Проверка Python3
if ! command -v python3 &> /dev/null; then
    echo "❌ Python3 не найден"
    echo "Установите Python3: https://www.python.org/downloads/"
    exit 1
fi

echo "✅ Python3 установлен: $(python3 --version)"

# Проверка pip3
if ! command -v pip3 &> /dev/null; then
    echo "❌ pip3 не найден, устанавливаем..."
    python3 -m ensurepip --upgrade
fi

echo "✅ pip3 установлен: $(pip3 --version)"

# Создаем виртуальное окружение
echo "🐍 Создаю виртуальное окружение..."
python3 -m venv venv

# Активируем
source venv/bin/activate

echo "📦 Устанавливаю зависимости..."
pip3 install pandas openpyxl python-dotenv supabase

# Проверяем установку
echo "🔍 Проверяю установку..."
python3 -c "import pandas; print(f'✅ pandas: {pandas.__version__}')"
python3 -c "import openpyxl; print(f'✅ openpyxl: {openpyxl.__version__}')"
python3 -c "import supabase; print('✅ supabase: OK')"

echo ""
echo "✅ Все зависимости установлены!"
echo ""
echo "📝 Как использовать:"
echo "1. Активируйте виртуальное окружение: source venv/bin/activate"
echo "2. Запустите парсер: ./run_pipeline.sh"
echo ""
echo "🚀 Быстрый запуск:"
echo "source venv/bin/activate && ./run_pipeline.sh data/input/raspisanie.csv"