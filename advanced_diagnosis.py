import csv
import re
from collections import Counter
from datetime import datetime
from pathlib import Path


INPUT_FILE = Path("data/input/raspisanie.csv")
OUTPUT_FILE = Path("data/input/processed_groups.csv")


# Основной паттерн группы:
# - начинается с цифры
# - может содержать дефис
# - может содержать кириллицу / латиницу
GROUP_REGEX = re.compile(
    r'^([0-9]{2}(?:-[0-9A-Za-zА-Яа-я]+)?)\s*;\s*1\s*;',
    re.UNICODE
)


def extract_groups_from_file(path: Path) -> Counter:
    """
    Читает файл построчно и извлекает группы по устойчивому паттерну.
    Возвращает Counter {group_name: count}
    """
    groups = Counter()

    with path.open("r", encoding="utf-8", errors="ignore") as f:
        for raw_line in f:
            line = raw_line.strip()

            if not line:
                continue

            match = GROUP_REGEX.match(line)
            if not match:
                continue

            group_name = match.group(1).strip()

            # Минимальная валидация
            if len(group_name) < 2:
                continue

            groups[group_name] += 1

    return groups


def save_groups_to_csv(groups: Counter, output_path: Path):
    """
    Сохраняет группы в CSV:
    id,name,found_count,created_at
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    now = datetime.utcnow().isoformat()

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "name", "found_count", "created_at"])

        for idx, (name, count) in enumerate(sorted(groups.items()), start=1):
            writer.writerow([idx, name, count, now])


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Файл не найден: {INPUT_FILE}")

    groups = extract_groups_from_file(INPUT_FILE)

    if not groups:
        print("⚠️ Группы не найдены")
        return

    save_groups_to_csv(groups, OUTPUT_FILE)

    print(f"✅ Найдено групп: {len(groups)}")
    print(f"📁 Результат сохранён в: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
