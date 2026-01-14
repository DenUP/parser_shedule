#!/bin/bash
# run_pipeline.sh - поддержка CSV файлов

echo "🚀 ЗАПУСК ПАЙПЛАЙНА ОБРАБОТКИ РАСПИСАНИЯ"
echo "========================================"

# Используем python3
PYTHON_CMD=python3

# Создаем папки
mkdir -p data/input

# 1. Проверяем, передан ли файл как аргумент
if [ $# -eq 1 ]; then
    INPUT_FILE="$1"
    echo "📂 Используем указанный файл: $INPUT_FILE"
else
    # 2. Ищем файлы в папке data/input
    echo "🔍 Ищу файлы расписания в data/input..."
    
    # Ищем все подходящие файлы
    INPUT_FILES=$(find data/input -name "*.csv" -o -name "*.xls" -o -name "*.xlsx" 2>/dev/null)
    
    if [ -z "$INPUT_FILES" ]; then
        echo "❌ Не найдены файлы расписания в папке data/input"
        echo "Доступные варианты:"
        echo "1. Положите файл в data/input/"
        echo "2. Укажите путь к файлу: ./run_pipeline.sh /путь/к/файлу.csv"
        exit 1
    fi
    
    # Берем первый CSV файл (приоритет) или первый Excel файл
    CSV_FILE=$(echo "$INPUT_FILES" | grep -i "\.csv$" | head -1)
    
    if [ -n "$CSV_FILE" ]; then
        INPUT_FILE="$CSV_FILE"
        echo "📂 Найден CSV файл: $(basename "$INPUT_FILE")"
    else
        INPUT_FILE=$(echo "$INPUT_FILES" | head -1)
        echo "📂 Найден файл: $(basename "$INPUT_FILE")"
    fi
fi

# 3. Проверяем существование файла
if [ ! -f "$INPUT_FILE" ]; then
    echo "❌ Файл не найден: $INPUT_FILE"
    exit 1
fi

# 4. Определяем тип файла
EXTENSION="${INPUT_FILE##*.}"
if [[ "$EXTENSION" == "csv" ]] || [[ "$EXTENSION" == "CSV" ]]; then
    FILE_TYPE="csv"
    echo "📄 Тип файла: CSV"
elif [[ "$EXTENSION" == "xls" ]] || [[ "$EXTENSION" == "xlsx" ]]; then
    FILE_TYPE="excel"
    echo "📊 Тип файла: Excel"
else
    echo "❌ Неподдерживаемый формат файла: .$EXTENSION"
    echo "Поддерживаются: .csv, .xls, .xlsx"
    exit 1
fi

# 5. Запускаем основной скрипт
echo "\n🔄 Запускаем обработку..."
$PYTHON_CMD supabase_pipeline.py "$INPUT_FILE"

echo ""
echo "✅ ПАЙПЛАЙН ЗАВЕРШЕН!"
echo "📁 Проверьте файлы в папке data/input/"
echo "📊 Проверьте таблицу changed_schedule в Supabase"