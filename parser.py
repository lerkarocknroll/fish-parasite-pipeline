# Парсинг исходного Excel-файла, очистка и валидация данных.

import pandas as pd
import logging
import os
import sys
from pathlib import Path

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("pipeline.log"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("parser")


def clean_fish_data(df):
    """
    Очистка данных листа "Рыбы":
    - удаление дубликатов
    - приведение названий видов к единому регистру (первая заглавная)
    - обработка пропусков (пол = unknown, масса интерполируется средним по возрасту)
    - преобразование типов
    """
    logger.info(f"Очистка рыб: исходная форма {df.shape}")

    # Удаление дубликатов
    orig_len = len(df)
    df = df.drop_duplicates()
    logger.info(f"Удалено дубликатов: {orig_len - len(df)}")

    # Стандартизация названия вида рыбы
    if "Вид_рыбы" in df.columns:
        df["Вид_рыбы"] = df["Вид_рыбы"].astype(str).str.capitalize()
        df["Вид_рыбы"].replace("Nan", pd.NA, inplace=True)

    # Заполнение пропущенного пола
    if "Пол" in df.columns:
        df["Пол"] = df["Пол"].fillna("unknown").astype(str)

    # Обработка массы: интерполяция средним по возрасту
    if "Масса" in df.columns and "Возраст" in df.columns:
        df["Масса"] = pd.to_numeric(df["Масса"], errors='coerce')
        mean_by_age = df.groupby("Возраст")["Масса"].transform('mean')
        overall_mean = df["Масса"].mean()
        df["Масса"] = df["Масса"].fillna(mean_by_age).fillna(overall_mean)
        logger.info("Пропуски массы заполнены средними по возрастной группе")

    # Возраст: преобразование в число и удаление строк с пропущенным возрастом
    if "Возраст" in df.columns:
        df["Возраст"] = pd.to_numeric(df["Возраст"], errors='coerce')
        age_nan = df["Возраст"].isna().sum()
        if age_nan:
            df = df.dropna(subset=["Возраст"])
            logger.warning(f"Удалено строк с неверным возрастом: {age_nan}")
        df["Возраст"] = df["Возраст"].astype(int)  # целочисленный возраст

    # Длина: числовой тип
    if "Длина" in df.columns:
        df["Длина"] = pd.to_numeric(df["Длина"], errors='coerce')

    # Дата: преобразование в datetime
    if "Дата" in df.columns:
        df["Дата"] = pd.to_datetime(df["Дата"], errors='coerce')
        bad_date = df["Дата"].isna().sum()
        if bad_date:
            df = df.dropna(subset=["Дата"])
            logger.warning(f"Удалено строк с неверной датой: {bad_date}")

    # Удаление строк без ID пробы
    if "ID_пробы" in df.columns:
        id_nan = df["ID_пробы"].isna().sum()
        if id_nan:
            df = df.dropna(subset=["ID_пробы"])
            logger.warning(f"Удалено строк без ID_пробы: {id_nan}")

    logger.info(f"Очистка рыб завершена: конечная форма {df.shape}")
    return df


def clean_parasite_data(df, valid_fish_ids):
    """
    Очистка данных листа "Паразиты":
    - удаление дубликатов
    - стандартизация названий паразитов
    - проверка количества (числовой тип)
    - удаление записей без соответствующей рыбы (сирот)
    """
    logger.info(f"Очистка паразитов: исходная форма {df.shape}")

    orig_len = len(df)
    df = df.drop_duplicates()
    logger.info(f"Удалено дубликатов: {orig_len - len(df)}")

    if "Вид_паразита" in df.columns:
        df["Вид_паразита"] = df["Вид_паразита"].astype(str).str.capitalize()
        df["Вид_паразита"].replace("Nan", pd.NA, inplace=True)

    # Количество паразитов
    if "Количество_экз" in df.columns:
        df["Количество_экз"] = pd.to_numeric(df["Количество_экз"], errors='coerce')
        invalid = df["Количество_экз"].isna().sum()
        if invalid:
            df = df.dropna(subset=["Количество_экз"])
            logger.warning(f"Удалено строк с неверным количеством: {invalid}")
        df["Количество_экз"] = df["Количество_экз"].astype(int)

    # Удаление записей без ID пробы
    if "ID_пробы" in df.columns:
        id_nan = df["ID_пробы"].isna().sum()
        if id_nan:
            df = df.dropna(subset=["ID_пробы"])
            logger.warning(f"Удалено строк без ID_пробы: {id_nan}")

    # Удаление сирот (ID нет в списке рыб)
    orphan = ~df["ID_пробы"].isin(valid_fish_ids)
    orphan_cnt = orphan.sum()
    if orphan_cnt:
        df = df[~orphan]
        logger.warning(f"Удалено записей паразитов без соответствующей рыбы: {orphan_cnt}")

    logger.info(f"Очистка паразитов завершена: конечная форма {df.shape}")
    return df


def main(excel_path):
    logger.info(f"Запуск парсера для файла: {excel_path}")

    if not os.path.exists(excel_path):
        logger.error(f"Файл не найден: {excel_path}")
        sys.exit(1)

    try:
        # Проверяем наличие нужных листов
        xl = pd.ExcelFile(excel_path)
        if "Рыбы" not in xl.sheet_names or "Паразиты" not in xl.sheet_names:
            logger.error("В файле отсутствуют листы 'Рыбы' или 'Паразиты'")
            sys.exit(1)
        df_fish = pd.read_excel(excel_path, sheet_name="Рыбы")
        df_para = pd.read_excel(excel_path, sheet_name="Паразиты")
    except Exception as e:
        logger.exception(f"Ошибка чтения Excel: {e}")
        sys.exit(1)

    df_fish_clean = clean_fish_data(df_fish)
    valid_ids = set(df_fish_clean["ID_пробы"].unique())
    df_para_clean = clean_parasite_data(df_para, valid_ids)

    # Сохранение в CSV
    out_dir = Path(".")
    df_fish_clean.to_csv(out_dir / "fishes_clean.csv", index=False)
    df_para_clean.to_csv(out_dir / "parasites_clean.csv", index=False)
    logger.info("Сохранены очищенные данные: fishes_clean.csv, parasites_clean.csv")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Использование: python parser.py <путь_к_excel>")
        sys.exit(1)
    main(sys.argv[1])