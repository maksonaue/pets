import os
from pathlib import Path
from flask import Flask
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import create_engine
import pymysql
import sqlalchemy.exc  # Для отлова ошибок SQLAlchemy
import threading
import time

pymysql.install_as_MySQLdb()

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

# Создание объекта SQLAlchemy
db = SQLAlchemy()

# Проверка подключения к базе данных
def check_db_connection(uri):
    try:
        engine = create_engine(uri)
        connection = engine.connect()
        connection.close()
        return True
    except sqlalchemy.exc.SQLAlchemyError as e:
        print("❌ Ошибка подключения к базе данных:", e)
        return False

# Фоновый мониторинг состояния базы данных
def start_db_monitor(app):
    def monitor():
        while True:
            time.sleep(5)
            try:
                engine = create_engine(app.config['SQLALCHEMY_DATABASE_URI'])
                connection = engine.connect()
                connection.close()
                app.config['DB_AVAILABLE'] = True
            except sqlalchemy.exc.SQLAlchemyError:
                app.config['DB_AVAILABLE'] = False

    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()

# Фабрика приложения Flask
def create_app():
    app = Flask(
        __name__,
        template_folder=str(TEMPLATES_DIR),
        static_folder=str(STATIC_DIR),
    )
    CORS(app)

    db_uri = os.getenv("DATABASE_URI")
    if not db_uri:
        db_user = os.getenv("MYSQL_USER", "root")
        db_password = os.getenv("MYSQL_PASSWORD", "password")
        db_host = os.getenv("MYSQL_HOST", "localhost")
        db_port = os.getenv("MYSQL_PORT", "3306")
        db_name = os.getenv("MYSQL_DATABASE", "pets")
        db_uri = f"mysql+pymysql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"

    # Конфигурация базы данных
    app.config['SQLALCHEMY_DATABASE_URI'] = db_uri
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'change-me')

    # Первичная проверка подключения
    app.config['DB_AVAILABLE'] = check_db_connection(app.config['SQLALCHEMY_DATABASE_URI'])

    # Инициализация SQLAlchemy
    db.init_app(app)

    # Запуск фонового потока мониторинга
    start_db_monitor(app)

    # Регистрация маршрутов
    from app.routes import main
    app.register_blueprint(main)

    with app.app_context():
        db.create_all()        # ← создаёт все таблицы из моделей, если их ещё нет
        print("Таблицы базы данных успешно созданы/проверены")



    return app
