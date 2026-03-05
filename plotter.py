# Построение графиков по данным из БД.

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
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
logger = logging.getLogger("plotter")

PLOT_DIR = "./plots"
os.makedirs(PLOT_DIR, exist_ok=True)


def get_engine():
    db = os.getenv("DB_NAME")
    user = os.getenv("DB_USER")
    pwd = os.getenv("DB_PASSWORD")
    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT")
    conn_str = f"postgresql://{user}:{pwd}@{host}:{port}/{db}"
    return create_engine(conn_str)


def load_abundance_by_age(engine):
    """Загрузка обилия паразитов для каждой рыбы по возрастам."""
    query = """
    SELECT 
        f.id_proby,
        f.vozrast,
        COALESCE(SUM(i.kolichestvo_exz), 0) AS total_parasites
    FROM fishes f
    LEFT JOIN infections i ON f.id_proby = i.id_proby
    GROUP BY f.id_proby, f.vozrast
    """
    return pd.read_sql(query, engine)


def load_heatmap_data(engine):
    """Загрузка данных для тепловой карты: хозяин, паразит, ID пробы."""
    query = """
    SELECT 
        f.vid_ryby AS host,
        i.vid_parazita AS parasite,
        f.id_proby
    FROM fishes f
    LEFT JOIN infections i ON f.id_proby = i.id_proby
    """
    df = pd.read_sql(query, engine)
    # Удаляем строки без паразита для кросс-табуляции
    df_pres = df.dropna(subset=['parasite']).drop_duplicates(subset=['id_proby', 'parasite'])
    # Число заражённых рыб по комбинациям хозяин-паразит
    pivot = pd.crosstab(df_pres['host'], df_pres['parasite'])
    # Общее число рыб каждого вида
    total_fish = df.groupby('host')['id_proby'].nunique()
    # Превалентность в процентах
    prevalence = pivot.div(total_fish, axis=0) * 100
    return prevalence


def load_intensity_by_age(engine):
    """Загрузка интенсивности (только заражённые рыбы) по возрастам."""
    query = """
    SELECT 
        f.vozrast,
        f.id_proby,
        SUM(i.kolichestvo_exz) AS intensity
    FROM fishes f
    JOIN infections i ON f.id_proby = i.id_proby
    GROUP BY f.vozrast, f.id_proby
    """
    return pd.read_sql(query, engine)


def plot_age_dynamics(df):
    """Точечный график с линией регрессии."""
    if df.empty:
        logger.warning("Нет данных для графика возрастной динамики")
        return
    plt.figure(figsize=(10, 6))
    sns.regplot(data=df, x='vozrast', y='total_parasites',
                scatter_kws={'alpha': 0.5}, line_kws={'color': 'red'})
    plt.title('Возрастная динамика обилия паразитов')
    plt.xlabel('Возраст')
    plt.ylabel('Обилие (экз. на рыбу)')
    plt.tight_layout()
    plt.savefig(os.path.join(PLOT_DIR, 'age_dynamics.png'), dpi=150)
    plt.close()
    logger.info("Сохранён график age_dynamics.png")


def plot_heatmap(prevalence_df):
    """Тепловая карта встречаемости паразитов у разных видов хозяев."""
    if prevalence_df.empty:
        logger.warning("Нет данных для тепловой карты")
        return
    plt.figure(figsize=(12, 8))
    sns.heatmap(prevalence_df, annot=True, fmt='.1f', cmap='YlOrRd',
                cbar_kws={'label': 'Превалентность (%)'})
    plt.title('Встречаемость паразитов у разных видов рыб (%)')
    plt.xlabel('Вид паразита')
    plt.ylabel('Вид рыбы')
    plt.tight_layout()
    plt.savefig(os.path.join(PLOT_DIR, 'heatmap_prevalence.png'), dpi=150)
    plt.close()
    logger.info("Сохранён график heatmap_prevalence.png")


def plot_intensity_boxplot(df):
    """Ящик с усами распределения интенсивности по возрастам."""
    if df.empty:
        logger.warning("Нет данных для графика интенсивности")
        return
    plt.figure(figsize=(12, 6))
    df['vozrast'] = df['vozrast'].astype(int)
    sns.boxplot(data=df, x='vozrast', y='intensity')
    plt.title('Распределение интенсивности инвазии по возрастам')
    plt.xlabel('Возраст')
    plt.ylabel('Интенсивность (экз.)')
    plt.tight_layout()
    plt.savefig(os.path.join(PLOT_DIR, 'intensity_by_age_boxplot.png'), dpi=150)
    plt.close()
    logger.info("Сохранён график intensity_by_age_boxplot.png")


def main():
    logger.info("Запуск построения графиков")

    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as e:
        logger.exception(f"Ошибка подключения: {e}")
        sys.exit(1)

    try:
        df_age = load_abundance_by_age(engine)
        plot_age_dynamics(df_age)

        prev = load_heatmap_data(engine)
        plot_heatmap(prev)

        df_int = load_intensity_by_age(engine)
        plot_intensity_boxplot(df_int)

    except Exception as e:
        logger.exception(f"Ошибка построения графиков: {e}")
        sys.exit(1)

    logger.info("Построение графиков завершено")


if __name__ == "__main__":
    main()