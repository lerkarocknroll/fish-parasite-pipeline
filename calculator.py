# Расчёт паразитологических индексов по данным из БД.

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
logger = logging.getLogger("calculator")


def get_engine():
    db = os.getenv("DB_NAME")
    user = os.getenv("DB_USER")
    pwd = os.getenv("DB_PASSWORD")
    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT")
    conn_str = f"postgresql://{user}:{pwd}@{host}:{port}/{db}"
    return create_engine(conn_str)


def load_joined_data(engine):
    """Загрузка объединённых данных рыб и инфекций (LEFT JOIN)."""
    query = """
    SELECT 
        f.id_proby,
        f.vid_ryby,
        f.vozrast,
        f.dlina,
        f.massa,
        f.pol,
        f.mesto_lova,
        f.data,
        i.vid_parazita,
        i.organ_lokalizacii,
        i.kolichestvo_exz
    FROM fishes f
    LEFT JOIN infections i ON f.id_proby = i.id_proby
    """
    df = pd.read_sql(query, engine)
    logger.info(f"Загружено строк: {len(df)}")
    return df


def calculate_indices(df):
    """
    Расчёт:
    - по видам рыб и местам лова: ЭИ, индекс обилия, интенсивность (min,max,mean), частота встречаемости паразитов
    - по возрастным группам: те же показатели
    Возвращает словарь с тремя DataFrame.
    """
    # Множество заражённых рыб (хотя бы один паразит)
    infected_fish = df.dropna(subset=['kolichestvo_exz']).groupby('id_proby').size().index
    infected_set = set(infected_fish)

    # Общее число рыб по группам (вид + место)
    fish_group = df.groupby(['vid_ryby', 'mesto_lova']).agg(
        total_fish=('id_proby', 'nunique')
    ).reset_index()

    # Число заражённых по группам
    infected_group = df[df['id_proby'].isin(infected_set)].groupby(['vid_ryby', 'mesto_lova']).agg(
        infected_fish=('id_proby', 'nunique')
    ).reset_index()

    indices = pd.merge(fish_group, infected_group, on=['vid_ryby', 'mesto_lova'], how='left')
    indices['infected_fish'] = indices['infected_fish'].fillna(0).astype(int)
    indices['prevalence'] = (indices['infected_fish'] / indices['total_fish']) * 100

    # Сумма паразитов по группам
    total_par = df.dropna(subset=['kolichestvo_exz']).groupby(['vid_ryby', 'mesto_lova']).agg(
        total_parasites=('kolichestvo_exz', 'sum')
    ).reset_index()
    indices = pd.merge(indices, total_par, on=['vid_ryby', 'mesto_lova'], how='left')
    indices['total_parasites'] = indices['total_parasites'].fillna(0).astype(int)
    indices['mean_abundance'] = indices['total_parasites'] / indices['total_fish']

    # Статистика интенсивности (только по заражённым)
    intensity_stats = df[df['id_proby'].isin(infected_set)].groupby(['vid_ryby', 'mesto_lova', 'id_proby']).agg(
        fish_par=('kolichestvo_exz', 'sum')
    ).reset_index().groupby(['vid_ryby', 'mesto_lova']).agg(
        int_min=('fish_par', 'min'),
        int_max=('fish_par', 'max'),
        int_mean=('fish_par', 'mean')
    ).reset_index()

    indices = pd.merge(indices, intensity_stats, on=['vid_ryby', 'mesto_lova'], how='left')

    # Частота встречаемости каждого вида паразита
    freq = df.dropna(subset=['vid_parazita']).groupby(['vid_ryby', 'mesto_lova', 'vid_parazita']).agg(
        fish_with_par=('id_proby', 'nunique')
    ).reset_index()
    freq = pd.merge(freq, fish_group, on=['vid_ryby', 'mesto_lova'])
    freq['frequency'] = (freq['fish_with_par'] / freq['total_fish']) * 100
    freq = freq[['vid_ryby', 'mesto_lova', 'vid_parazita', 'frequency']]

    # Индексы по возрасту
    fish_age = df.groupby('vozrast').agg(total_fish=('id_proby', 'nunique')).reset_index()
    infected_age = df[df['id_proby'].isin(infected_set)].groupby('vozrast').agg(
        infected_fish=('id_proby', 'nunique')
    ).reset_index()
    age = pd.merge(fish_age, infected_age, on='vozrast', how='left')
    age['infected_fish'] = age['infected_fish'].fillna(0).astype(int)
    age['prevalence'] = (age['infected_fish'] / age['total_fish']) * 100

    total_par_age = df.dropna(subset=['kolichestvo_exz']).groupby('vozrast').agg(
        total_parasites=('kolichestvo_exz', 'sum')
    ).reset_index()
    age = pd.merge(age, total_par_age, on='vozrast', how='left')
    age['total_parasites'] = age['total_parasites'].fillna(0).astype(int)
    age['mean_abundance'] = age['total_parasites'] / age['total_fish']

    int_age = df[df['id_proby'].isin(infected_set)].groupby(['vozrast', 'id_proby']).agg(
        fish_par=('kolichestvo_exz', 'sum')
    ).reset_index().groupby('vozrast').agg(
        int_min=('fish_par', 'min'),
        int_max=('fish_par', 'max'),
        int_mean=('fish_par', 'mean')
    ).reset_index()
    age = pd.merge(age, int_age, on='vozrast', how='left')

    return {
        'by_species_location': indices,
        'by_age': age,
        'parasite_frequency': freq
    }


def main():
    logger.info("Запуск калькулятора индексов")

    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as e:
        logger.exception(f"Ошибка подключения: {e}")
        sys.exit(1)

    try:
        df = load_joined_data(engine)
        if df.empty:
            logger.error("Нет данных в БД")
            sys.exit(1)

        res = calculate_indices(df)

        res['by_species_location'].to_csv('indices_by_species_location.csv', index=False)
        res['by_age'].to_csv('indices_by_age.csv', index=False)
        res['parasite_frequency'].to_csv('parasite_frequency.csv', index=False)
        logger.info("Индексы сохранены в CSV")
    except Exception as e:
        logger.exception(f"Ошибка расчёта: {e}")
        sys.exit(1)

    logger.info("Калькулятор завершён")


if __name__ == "__main__":
    main()