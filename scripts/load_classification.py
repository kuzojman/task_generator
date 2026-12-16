#!/usr/bin/env python3
"""Загрузка классификации задач из CSV в локальную БД.

CSV должен иметь колонки: task_id,exam_id,topic_id,chapter,condition_snippet.
Скрипт удаляет корневую заглушку topics_id=1 и добавляет связи exam/topic.
По умолчанию работает в режиме --dry-run (ROLLBACK). Для применения нужен
явный флаг --apply. Вся операция выполняется в одной транзакции.

Примеры использования:
    python3 scripts/load_classification.py .kilo/reference/chapters1-7-classification.csv --dry-run
    python3 scripts/load_classification.py .kilo/reference/chapters1-7-classification.csv --dry-run --verbose
    python3 scripts/load_classification.py --dry-run
    python3 scripts/load_classification.py .kilo/reference/chapters1-7-classification.csv --apply
"""
import argparse
import csv
import logging
import os
import sys

import psycopg2

DEFAULT_CSV = ".kilo/reference/chapters1-7-classification.csv"
EXPECTED_HEADER = ["task_id", "exam_id", "topic_id", "chapter", "condition_snippet"]
VALID_CHAPTERS = {"I", "II", "III", "IV", "V", "VI", "VII"}

DELETE_SQL = "DELETE FROM tasks_topics WHERE task_id = %s AND topics_id = 1"
INSERT_EXAM_SQL = (
    "INSERT INTO tasks_exams (task_id, exam_id) VALUES (%s, %s) "
    "ON CONFLICT DO NOTHING"
)
INSERT_TOPIC_SQL = (
    "INSERT INTO tasks_topics (task_id, topics_id) VALUES (%s, %s) "
    "ON CONFLICT DO NOTHING"
)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Загрузка классификации задач из CSV в локальную БД"
    )
    parser.add_argument(
        "csv_path",
        nargs="?",
        default=DEFAULT_CSV,
        help=f"Путь к CSV-файлу (по умолчанию: {DEFAULT_CSV})",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Выполнить SQL в транзакции и сделать ROLLBACK (режим по умолчанию)",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Применить изменения и выполнить COMMIT (без этого флага — dry-run)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Выводить каждую операцию",
    )
    return parser


def db_params():
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", "mathdatabase"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", "postgres"),
    }


def parse_row(row):
    if len(row) != 5:
        raise ValueError(f"ожидается 5 колонок, получено {len(row)}")
    task_s, exam_s, topic_s, chapter, _snippet = row
    task_id = int(task_s.strip())
    if task_id <= 0:
        raise ValueError("task_id должен быть положительным")

    def parse_optional_int(value, name):
        value = value.strip()
        if value == "":
            return None
        result = int(value)
        if result <= 0:
            raise ValueError(f"{name} должен быть положительным")
        return result

    exam_id = parse_optional_int(exam_s, "exam_id")
    topic_id = parse_optional_int(topic_s, "topic_id")
    chapter = chapter.strip()
    if chapter not in VALID_CHAPTERS:
        raise ValueError(f"некорректная глава: {chapter!r}")
    return task_id, exam_id, topic_id


def read_csv_rows(path):
    raw_rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        try:
            first = next(reader)
        except StopIteration:
            return raw_rows
        if [c.strip() for c in first] == EXPECTED_HEADER:
            pass
        else:
            logging.warning("Заголовок CSV не совпадает с ожидаемым: %r", first)
            raw_rows.append((reader.line_num, first))
        while True:
            try:
                row = next(reader)
            except StopIteration:
                break
            except csv.Error as exc:
                logging.warning("Ошибка разбора CSV около строки %d: %s", reader.line_num, exc)
                raw_rows.append((reader.line_num, None))
                continue
            raw_rows.append((reader.line_num, row))
    return raw_rows


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    dry_run = not args.apply

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(message)s",
        stream=sys.stdout,
    )

    if not os.path.exists(args.csv_path):
        logging.error("Файл CSV не найден: %s", args.csv_path)
        return 1

    raw_rows = read_csv_rows(args.csv_path)
    total = len(raw_rows)
    logging.info("Строк для обработки: %d (режим: %s)", total, "dry-run" if dry_run else "apply")

    stats = {
        "delete_ops": 0,
        "delete_rows": 0,
        "exam_attempts": 0,
        "exam_inserted": 0,
        "topic_attempts": 0,
        "topic_inserted": 0,
        "conflicts": 0,
        "broken": 0,
    }

    conn = None
    try:
        conn = psycopg2.connect(**db_params())
        conn.autocommit = False
        cur = conn.cursor()
        cur.execute("BEGIN")
        if args.verbose:
            logging.debug("BEGIN")

        processed = 0
        for line_no, row in raw_rows:
            processed += 1
            if row is None:
                stats["broken"] += 1
                logging.warning("Строка %d пропущена: ошибка разбора CSV", line_no)
            else:
                try:
                    task_id, exam_id, topic_id = parse_row(row)
                except (ValueError, TypeError) as exc:
                    stats["broken"] += 1
                    logging.warning("Строка %d пропущена: %s", line_no, exc)
                    task_id = exam_id = topic_id = None

                if task_id is not None:
                    sql_params = (task_id,)
                    if dry_run:
                        logging.info("[dry-run] SQL: %s; params=%s", DELETE_SQL, sql_params)
                    if args.verbose:
                        logging.debug("Операция DELETE task_id=%s topics_id=1", task_id)
                    cur.execute(DELETE_SQL, sql_params)
                    stats["delete_ops"] += 1
                    stats["delete_rows"] += max(cur.rowcount, 0)
                    if cur.rowcount == 0:
                        stats["conflicts"] += 0
                    if args.verbose:
                        logging.debug("  затронуто строк: %s", cur.rowcount)

                    if exam_id is not None:
                        sql_params = (task_id, exam_id)
                        if dry_run:
                            logging.info("[dry-run] SQL: %s; params=%s", INSERT_EXAM_SQL, sql_params)
                        if args.verbose:
                            logging.debug("Операция INSERT tasks_exams task_id=%s exam_id=%s", task_id, exam_id)
                        cur.execute(INSERT_EXAM_SQL, sql_params)
                        stats["exam_attempts"] += 1
                        if cur.rowcount == 0:
                            stats["conflicts"] += 1
                        else:
                            stats["exam_inserted"] += max(cur.rowcount, 0)
                        if args.verbose:
                            logging.debug("  затронуто строк: %s", cur.rowcount)

                    if topic_id is not None:
                        sql_params = (task_id, topic_id)
                        if dry_run:
                            logging.info("[dry-run] SQL: %s; params=%s", INSERT_TOPIC_SQL, sql_params)
                        if args.verbose:
                            logging.debug("Операция INSERT tasks_topics task_id=%s topics_id=%s", task_id, topic_id)
                        cur.execute(INSERT_TOPIC_SQL, sql_params)
                        stats["topic_attempts"] += 1
                        if cur.rowcount == 0:
                            stats["conflicts"] += 1
                        else:
                            stats["topic_inserted"] += max(cur.rowcount, 0)
                        if args.verbose:
                            logging.debug("  затронуто строк: %s", cur.rowcount)

            if processed % 100 == 0:
                logging.info("обработано %d из %d", processed, total)

        if dry_run:
            conn.rollback()
            logging.debug("ROLLBACK")
            mode_text = "dry-run (ROLLBACK)"
        else:
            conn.commit()
            logging.debug("COMMIT")
            mode_text = "apply (COMMIT)"

        logging.info("Статистика:")
        logging.info("  DELETE: %d операций, удалено строк: %d", stats["delete_ops"], stats["delete_rows"])
        logging.info(
            "  INSERT tasks_exams: %d попыток, вставлено строк: %d",
            stats["exam_attempts"], stats["exam_inserted"],
        )
        logging.info(
            "  INSERT tasks_topics: %d попыток, вставлено строк: %d",
            stats["topic_attempts"], stats["topic_inserted"],
        )
        logging.info("  пропущено (ON CONFLICT): %d", stats["conflicts"])
        logging.info("  битых строк CSV пропущено: %d", stats["broken"])
        logging.info("  режим: %s", mode_text)
        return 0
    except Exception as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                logging.exception("Ошибка при ROLLBACK")
        logging.error("Ошибка выполнения, транзакция откачена: %s", exc)
        if args.verbose:
            logging.exception("Подробности ошибки")
        return 1
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
