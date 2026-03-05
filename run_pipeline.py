# Последовательный запуск всего пайплайна.

import sys
import subprocess
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger("pipeline")


def run_script(script, args=None):
    cmd = [sys.executable, script]
    if args:
        cmd.extend(args)
    logger.info(f"Запуск: {' '.join(cmd)}")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        logger.error(f"Ошибка в {script}:\n{res.stderr}")
        sys.exit(res.returncode)
    else:
        logger.info(f"Скрипт {script} выполнен успешно")
        if res.stdout:
            logger.info(f"Вывод:\n{res.stdout}")


def main():
    if len(sys.argv) != 2:
        print("Использование: python run_pipeline.py <путь_к_excel>")
        sys.exit(1)

    excel = sys.argv[1]

    run_script("parser.py", [excel])
    run_script("db_loader.py")
    run_script("calculator.py")
    run_script("plotter.py")

    logger.info("Пайплайн полностью выполнен. Графики в ./plots/")


if __name__ == "__main__":
    main()