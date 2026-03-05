# Загрузка очищенных CSV в PostgreSQL.

import pandas as pd
from sqlalchemy import create_engine, text
import logging
import os
import sys
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("pipeline.log"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("db_loader")


def get_engine():
    """Создание подключения к БД из переменных окружения."""
    db = os.getenv("DB_NAME")
    user = os.getenv("DB_USER")
    pwd = os.getenv("DB_PASSWORD")
    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT")
    conn_str = f"postgresql://{user}:{pwd}@{host}:{port}/{db}"
    return create_engine(conn_str)


def create_tables(engine):
    """Создание таблиц fishes и infections, если они не существуют."""
    with engine.connect() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS fishes (
                id_proby VARCHAR(50) PRIMARY KEY,
                vid_ryby VARCHAR(100),
                vozrast INTEGER,
                dlina FLOAT,
                massa FLOAT,
                pol VARCHAR(20),
                mesto_lova VARCHAR(200),
                data DATE
            );
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS infections (
                id SERIAL PRIMARY KEY,
                id_proby VARCHAR(50) REFERENCES fishes(id_proby) ON DELETE CASCADE,
                vid_parazita VARCHAR(100),
                organ_lokalizacii VARCHAR(200),
                kolichestvo_exz INTEGER
            );
        """))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_infections_id_proby ON infections(id_proby);"))
        conn.commit()
    logger.info("Таблицы созданы или уже существуют")


def load_data(engine, fish_csv, para_csv):
    """Чтение CSV и вставка данных в БД в одной транзакции."""
    df_fish = pd.read_csv(fish_csv)
    df_para = pd.read_csv(para_csv)
    logger.info(f"Загружено рыб: {len(df_fish)}, паразитов: {len(df_para)}")

    with engine.begin() as conn:
        df_fish.to_sql('fishes', conn, if_exists='append', index=False, method='multi')
        df_para.to_sql('infections', conn, if_exists='append', index=False, method='multi')
    logger.info("Данные успешно вставлены в БД")


def main():
    logger.info("Запуск загрузчика БД")

    if not os.path.exists("fishes_clean.csv") or not os.path.exists("parasites_clean.csv"):
        logger.error("CSV файлы не найдены. Сначала выполните parser.py")
        sys.exit(1)

    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("Подключение к БД успешно")
    except Exception as e:
        logger.exception(f"Ошибка подключения к БД: {e}")
        sys.exit(1)

    try:
        create_tables(engine)
        load_data(engine, "fishes_clean.csv", "parasites_clean.csv")
    except Exception as e:
        logger.exception(f"Ошибка загрузки: {e}")
        sys.exit(1)

    logger.info("Загрузчик завершён")


if __name__ == "__main__":
    main()