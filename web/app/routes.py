import os
from pathlib import Path
import random
import io
import smtplib
import subprocess
from io import BytesIO
from sqlalchemy import or_, and_, desc, func, asc
from PIL import Image, ImageDraw, ImageFont
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app, send_file, make_response, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from app import db
from app.models import User
from app.models import Applications
from app.models import Pet
from app.models import Booking
from app.models import Review
from app.models import Messages
from datetime import datetime
from weasyprint import HTML
from email.message import EmailMessage
from collections import defaultdict


main = Blueprint('main', __name__)

UPLOAD_FOLDER = Path(__file__).resolve().parent / "static" / "uploads"
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
UPLOAD_FOLDER = str(UPLOAD_FOLDER)
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

# Проверка расширения файла
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@main.route('/download_pdf/<int:booking_id>')
def download_pdf(booking_id):
    booking = Booking.query.get_or_404(booking_id)

    html = render_template('booking_pdf.html', booking=booking)
    
    html_path = f'/tmp/booking_{booking_id}.html'
    pdf_path = f'/tmp/booking_{booking_id}.pdf'

    # Сохраняем HTML во временный файл
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html)

    # Генерируем PDF из HTML
    subprocess.run(['wkhtmltopdf', html_path, pdf_path], check=True)

    # Отдаём файл клиенту
    return send_file(pdf_path, as_attachment=True, download_name=f'Бронь_{booking_id}.pdf')



def update_user_rating(user_id):
    try:
        avg_rating = (
            db.session.query(func.avg(Review.rating))
            .join(Booking, Review.booking_id == Booking.booking_id)
            .join(Applications, Booking.application_id == Applications.applications_id)
            .filter(Applications.user_id_id == user_id)
            .scalar()
        )

        avg_rating = round(avg_rating or 5, 2)

        user = User.query.get(user_id)
        if user:
            print(f"[INFO] Обновляем рейтинг пользователя {user_id}: {avg_rating}")
            user.rating = avg_rating
            db.session.commit()
        else:
            print(f"[WARNING] Пользователь с id={user_id} не найден")

    except Exception as e:
        print(f"[ERROR] Ошибка при обновлении рейтинга: {e}")


@main.route('/')
def index():
    if not current_app.config.get('DB_AVAILABLE', False):
        return render_template('db_error.html')
    return render_template('login.html')  # или главная страница после авторизации


@main.route('/health')
def health_check():
    return jsonify({'db': current_app.config.get('DB_AVAILABLE', False)})

@main.route('/db_error')
def db_error():
    return render_template('db_error.html')

@main.route('/complete_booking/<int:booking_id>', methods=['POST'])
def complete_booking(booking_id):
    booking = Booking.query.get_or_404(booking_id)

    if booking.status == 'завершена':
        flash('Бронь уже завершена.', 'info')
    else:
        booking.status = 'завершена'
        db.session.commit()
        flash('Бронь успешно завершена.', 'success')

    return redirect(url_for('main.my_bookings'))


@main.route('/add_review/<int:booking_id>', methods=['GET', 'POST'])
def add_review(booking_id):
    booking = Booking.query.get_or_404(booking_id)

    # Проверка статуса брони
    if booking.status != 'завершена':
        flash("Отзыв можно оставить только после завершения брони.", "warning")
        return redirect(url_for('main.my_bookings'))

    # Проверка, что отзыв еще не оставлен
    existing_review = Review.query.filter_by(booking_id=booking_id).first()
    if existing_review:
        flash("Отзыв для этой брони уже оставлен.", "info")
        return redirect(url_for('main.my_bookings'))

    if request.method == 'POST':
        rating = int(request.form['rating'])
        comment = request.form.get('comment', '')
        created_at = datetime.now()

        review = Review(
            booking_id=booking_id,
            rating=rating,
            comment=comment,
            created_at=created_at
        )
        db.session.add(review)
        db.session.commit()

        # Обновляем рейтинг ситтера (user_id берём из заявки по booking.application_id)
        application = Applications.query.get(booking.application_id)
        user_id = application.user_id_id
        update_user_rating(user_id)

        flash("Отзыв успешно добавлен!", "success")
        return redirect(url_for('main.sitter_reviews', user_id=user_id))  # после добавления показываем отзывы ситтера

    # Метод GET — показываем форму добавления отзыва
    return render_template('add_review.html', booking=booking)


@main.route('/sitter_reviews/<int:user_id>')
def sitter_reviews(user_id):
    # Получаем все отзывы по ситтеру
    reviews = (
        db.session.query(Review, Booking, Applications)
        .join(Booking, Review.booking_id == Booking.booking_id)
        .join(Applications, Booking.application_id == Applications.applications_id)
        .filter(Applications.user_id_id == user_id)
        .order_by(Review.created_at.desc())
        .all()
    )
    user = User.query.get(user_id)
    return render_template('sitter_reviews.html', reviews=reviews, user=user)



# Админ-панель: главная страница
@main.route('/admin')
def admin_panel():
    return render_template('admin_panel.html')


# Страница: список пользователей
@main.route('/admin/users')
def admin_users():
    users = User.query.all()
    return render_template('users.html', users=users)


# Редактирование пользователя (POST)
@main.route('/admin/users/edit', methods=['POST'])
def admin_edit_user():
    user_id = request.form.get('user_id')
    user = User.query.get(user_id)

    if not user:
        flash('Пользователь не найден', 'error')
        return redirect(url_for('main.admin_users'))

    user.name = request.form.get('name')
    user.email = request.form.get('email')
    user.phone = request.form.get('phone')
    user.role = request.form.get('role')
    user.address = request.form.get('address')

    try:
        user.rating = float(request.form.get('rating'))
    except (TypeError, ValueError):
        flash('Некорректный рейтинг', 'error')
        return redirect(url_for('main.admin_users'))

    db.session.commit()
    flash('Пользователь успешно обновлён', 'success')
    return redirect(url_for('main.admin_users'))


# Удаление пользователя (POST)
@main.route('/admin/users/delete', methods=['POST'])
def admin_delete_user():
    user_id = request.form.get('user_id')
    user = User.query.get(user_id)

    if not user:
        flash('Пользователь не найден', 'error')
        return redirect(url_for('main.admin_users'))

    db.session.delete(user)
    db.session.commit()
    flash('Пользователь успешно удалён', 'success')
    return redirect(url_for('main.admin_users'))

# Отображение страницы с питомцами
@main.route('/admin/admin_pets')
def admin_pets():
    pets = Pet.query.all()
    return render_template('admin_pets.html', pets=pets)

# Обработка редактирования питомца
@main.route('/admin/edit_pet', methods=['POST'])
def admin_edit_pet():
    pet_id = request.form['pet_id']
    pet = Pet.query.get(pet_id)

    if pet:
        pet.name = request.form['name']
        pet.type = request.form['type']
        pet.breed = request.form['breed']
        pet.age = request.form['age']
        pet.special_needs = request.form['special_needs']
        pet.photo = request.form['photo']
        db.session.commit()
        flash("Данные питомца обновлены", "success")
    else:
        flash("Питомец не найден", "error")

    return redirect(url_for('main.admin_pets'))

# Обработка удаления питомца
@main.route('/admin/delete_pet/<int:pet_id>', methods=['POST'])
def admin_delete_pet(pet_id):
    pet = Pet.query.get(pet_id)
    if pet:
        db.session.delete(pet)
        db.session.commit()
        flash("Питомец удалён", "success")
    else:
        flash("Питомец не найден", "error")
    return redirect(url_for('main.admin_pets'))

# Страница с заявками
@main.route('/admin/applications')
def admin_applications():
    applications = Applications.query.all()
    return render_template('admin_applications.html', applications=applications)

# Редактирование заявки
@main.route('/admin/applications/edit', methods=['POST'])
def admin_edit_application():
    app_id = request.form.get('application_id')
    application = Applications.query.get(app_id)
    if application:
        application.name = request.form.get('name')
        application.phone = request.form.get('phone')
        application.start_date = request.form.get('start_date')
        application.end_date = request.form.get('end_date')
        application.description = request.form.get('description')
        application.price = request.form.get('price')
        application.address = request.form.get('address')
        db.session.commit()
        flash("Заявка обновлена", "success")
    else:
        flash("Заявка не найдена", "error")
    return redirect(url_for('main.admin_applications'))

# Удаление заявки
@main.route('/admin/applications/delete', methods=['POST'])
def admin_delete_application():
    app_id = request.form.get('application_id')
    application = Applications.query.get(app_id)
    if application:
        db.session.delete(application)
        db.session.commit()
        flash("Заявка удалена", "success")
    else:
        flash("Заявка не найдена", "error")
    return redirect(url_for('main.admin_applications'))

@main.route('/admin/bookings')
def admin_bookings():
    # Подгружаем брони с данными пользователей и заявок для отображения
    bookings = Booking.query.all()
    return render_template('admin_bookings.html', bookings=bookings)

@main.route('/admin/bookings/edit', methods=['POST'])
def admin_edit_booking():
    booking_id = request.form.get('booking_id')
    booking = Booking.query.get(booking_id)
    if booking:
        booking.status = request.form.get('status')
        # Можно добавить изменение других полей по необходимости
        db.session.commit()
        flash('Бронь успешно обновлена', 'success')
    else:
        flash('Бронь не найдена', 'error')
    return redirect(url_for('main.admin_bookings'))

@main.route('/admin/bookings/delete/<int:booking_id>', methods=['POST'])
def admin_delete_booking(booking_id):
    booking = Booking.query.get(booking_id)
    if booking:
        db.session.delete(booking)
        db.session.commit()
        flash('Бронь удалена', 'success')
    else:
        flash('Бронь не найдена', 'error')
    return redirect(url_for('main.admin_bookings'))

# Страница с отзывами
@main.route('/admin/reviews')
def admin_reviews():
    reviews = Review.query.all()
    return render_template('admin_reviews.html', reviews=reviews)

# Редактирование отзыва
@main.route('/admin/reviews/edit', methods=['POST'])
def admin_edit_review():
    review_id = request.form.get('review_id')
    review = Review.query.get(review_id)
    if review:
        review.rating = request.form.get('rating')
        review.comment = request.form.get('comment')
        db.session.commit()
        flash("Отзыв обновлён", "success")
    else:
        flash("Отзыв не найден", "error")
    return redirect(url_for('main.admin_reviews'))

# Удаление отзыва
@main.route('/admin/reviews/delete', methods=['POST'])
def admin_delete_review():
    review_id = request.form.get('review_id')
    review = Review.query.get(review_id)
    if review:
        db.session.delete(review)
        db.session.commit()
        flash("Отзыв удалён", "success")
    else:
        flash("Отзыв не найден", "error")
    return redirect(url_for('main.admin_reviews'))


@main.route('/captcha')
def captcha():
    # Генерируем два случайных числа от 1 до 9
    a = random.randint(1, 9)
    b = random.randint(1, 9)
    answer = a + b

    # Сохраняем правильный ответ в сессии
    session['captcha_answer'] = answer

    # Создаем изображение с текстом вида "3 + 7 = ?"
    img = Image.new('RGB', (120, 40), color=(255, 255, 255))
    d = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype("arial.ttf", 24)
    except:
        font = ImageFont.load_default()

    text = f"{a} + {b} = ?"
    d.text((10, 5), text, font=font, fill=(0, 0, 0))

    # Возвращаем картинку как ответ
    buf = BytesIO()
    img.save(buf, 'PNG')
    buf.seek(0)

    response = make_response(send_file(buf, mimetype='image/png'))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

@main.route('/check_captcha', methods=['POST'])
def check_captcha():
    data = request.get_json()
    user_answer = data.get('captcha_answer', '').strip()

    if not user_answer.isdigit():
        return jsonify({'success': False})

    correct_answer = session.get('captcha_answer')
    if correct_answer is None:
        return jsonify({'success': False})

    if int(user_answer) == correct_answer:
        return jsonify({'success': True})
    else:
        return jsonify({'success': False})

@main.route('/choose_role')
def choose_role():
    return render_template('choose_role.html')


@main.route('/register', methods=['GET', 'POST'])
def register():
    role = request.args.get('role') or request.form.get('role')

    # Проверка: если роль не указана — отправляем выбрать её
    if not role:
        flash("Не выбрана роль регистрации. Пожалуйста, начните с выбора роли", "Ошибка")
        return redirect(url_for('main.choose_role'))

    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash("Адрес электронной почты уже зарегистрирован.", "Ошибка")
            return redirect(url_for('main.register', role=role))

        if password != confirm_password:
            flash("Пароли не совпадают!", "Ошибка")
            return redirect(url_for('main.register', role=role))

        hashed_password = generate_password_hash(password)
        new_user = User(email=email, password=hashed_password, role=role)

        db.session.add(new_user)
        db.session.commit()

        session['user_id'] = new_user.user_id
        session['role'] = new_user.role
        flash("Регистрация прошла успешно!")
        return redirect(url_for('main.login'))

    return render_template('register.html', role=role)





@main.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.user_id
            session['role'] = user.role



            # С существующей ролью → на страницу по роли
            if user.role == 'sitter':
                return redirect(url_for('main.sitter'))
            elif user.role == 'owner':
                return redirect(url_for('main.owner'))
            elif user.role == 'admin':
                return redirect(url_for('main.admin_users'))

        else:
            return render_template('login.html', error='Неверные данные')

    return render_template('login.html')

@main.route('/sitter', methods=['GET', 'POST'])
def sitter():
    if request.method == 'POST':
        # Получаем данные из формы (они теперь все с name)
        name = request.form['name']
        phone = request.form['phone']
        start_date = request.form['start_date']
        end_date = request.form['end_date']
        description = request.form['description']
        price = request.form['price']
        address = request.form['address']

        # Проверим даты
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d')
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
            if start_date_obj >= end_date_obj:
                flash('Дата начала должна быть раньше даты конца!', 'danger')
                return redirect(url_for('main.sitter'))
        except ValueError:
            flash('Неверный формат даты!', 'danger')
            return redirect(url_for('main.sitter'))

        # Получаем user_id из сессии
        user_id = session.get('user_id')
        if not user_id:
            flash('Вы не авторизованы!', 'danger')
            return redirect(url_for('main.login'))  # Перенаправляем на страницу входа, если нет user_id в сессии

        # Сохраняем заявку в БД
        new_application = Applications(
            user_id_id=user_id,
            name=name,
            phone=phone,
            start_date=start_date_obj,
            end_date=end_date_obj,
            description=description,
            price=price,
            address=address
        )

        try:
            db.session.add(new_application)
            db.session.commit()
            flash('Заявка успешно отправлена!', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Ошибка при сохранении заявки: {str(e)}', 'danger')

        return redirect(url_for('main.applications'))  # Перенаправление на профиль

    return render_template('sitter.html')

@main.route('/owner')
def owner():
    if 'user_id' not in session:
        flash("Please log in to access this page.", "error")
        return redirect(url_for('main.login'))

    user = User.query.get(session['user_id'])
    # Получаем заявки для хозяина
    applications = Applications.query.all()


    return render_template('owner.html', user=user, applications=applications)

@main.route('/book/<int:application_id>', methods=['POST'])
def book_sitter(application_id):
    user_id = session.get('user_id')  # Хозяин
    new_booking = Booking(
        user_id=user_id,
        application_id=application_id,
        status='ожидание'
    )
    db.session.add(new_booking)
    db.session.commit()
    return redirect(url_for('main.my_bookings'))


@main.route('/my_bookings')
def my_bookings():
    user_id = session.get('user_id')
    bookings = Booking.query.filter_by(user_id=user_id).all()
    return render_template('my_bookings.html', bookings=bookings)

@main.route('/booking_requests')
def booking_requests():
    sitter_id = session.get('user_id')  # Это ситтер, который залогинен

    # Ищем все брони, где заявка принадлежит этому ситтеру
    bookings = Booking.query.join(Applications).filter(
        Applications.user_id_id == sitter_id,
        Booking.status == 'ожидание'
    ).all()

    owner_ids = list(set([b.user_id for b in bookings]))
    owners = User.query.filter(User.user_id.in_(owner_ids)).all()
    users_dict = {u.user_id: u for u in owners}

    return render_template('booking_requests.html', bookings=bookings, users_dict=users_dict)


@main.route('/confirm_booking/<int:booking_id>', methods=['POST'])
def confirm_booking(booking_id):
    booking = Booking.query.get(booking_id)
    if booking:
        booking.status = 'принято'
        db.session.commit()
    return redirect(url_for('main.booking_requests'))

@main.route('/decline_booking/<int:booking_id>', methods=['POST'])
def decline_booking(booking_id):
    booking = Booking.query.get(booking_id)
    if booking:
        booking.status = 'отклонено'
        db.session.commit()
    return redirect(url_for('main.booking_requests'))

@main.route('/sitter_bookings')
def sitter_bookings():
    sitter_id = session.get('user_id')

    # Получаем все брони, где заявка принадлежит текущему ситтеру
    all_bookings = Booking.query.join(Applications, Booking.application_id == Applications.applications_id)\
        .filter(Applications.user_id_id == sitter_id).all()

    # Разделяем по статусам
    accepted = [b for b in all_bookings if b.status == 'принято']
    completed = [b for b in all_bookings if b.status == 'завершена']
    rejected = [b for b in all_bookings if b.status == 'отклонено']

    return render_template(
        'sitter_bookings.html',
        accepted=accepted,
        completed=completed,
        rejected=rejected
    )

@main.route('/search_sitters', methods=['GET'])
def search_sitters():
    price = request.args.get('price')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    address = request.args.get('address')

    # Формируем запрос к базе данных
    query = db.session.query(Applications)

    # Фильтруем по стоимости
    if price:
        query = query.filter(Applications.price <= price)

    # Фильтруем по датам
    if start_date:
        query = query.filter(Applications.start_date >= start_date)
    if end_date:
        query = query.filter(Applications.end_date <= end_date)

    # Фильтруем по адресу
    if address:
        query = query.filter(Applications.address.ilike(f'%{address}%'))

    # Получаем результат
    applications = query.all()

    # Отправляем результат в шаблон
    return render_template('owner.html', applications=applications)



@main.route('/profile')
def profile():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('main.login'))

    user = User.query.get(user_id)
    if not user:
        return "Пользователь не найден", 404

    total_earned = 0
    pet_type_counts = defaultdict(int)  # {'Собака': 3, 'Кошка': 1, ...}

    if user.role == 'sitter':
        # Все заявки ситтера
        applications = Applications.query.filter_by(user_id_id=user_id).all()
        application_ids = [app.applications_id for app in applications]

        # Все завершённые брони по этим заявкам
        completed_bookings = Booking.query.filter(
            Booking.application_id.in_(application_ids),
            Booking.status == 'завершена'
        ).all()

        for booking in completed_bookings:
            if booking.application and booking.application.price:
                total_earned += float(booking.application.price)

            # Находим владельца и всех его питомцев
            owner = booking.user
            if owner and owner.pet:
                for pet in owner.pet:
                    if pet.type:
                        pet_type_counts[pet.type] += 1

    return render_template('profile.html',
                           user=user,
                           total_earned=total_earned,
                           pet_type_counts=pet_type_counts)


@main.route('/edit_profile', methods=['POST'])
def edit_profile():
    if 'user_id' not in session:
        return redirect('/login')

    user = User.query.filter_by(user_id=session['user_id']).first()
    if not user:
        return redirect('/login')


    user.name = request.form['name']
    user.email = request.form['email']
    user.phone = request.form['phone']
    user.address = request.form['address']
  

    db.session.commit()
    return redirect('/profile')

@main.route('/applications', methods=['GET'])
def applications():
    # Проверяем, что пользователь авторизован и имеет роль "sitter"
    if 'user_id' not in session:
        flash('Пожалуйста, войдите в систему.', 'danger')
        return redirect(url_for('main.login'))

    user_id = session['user_id']
    user = User.query.get(user_id)

    if user.role != 'sitter':
        flash('Вы не можете просматривать эту страницу, так как не являетесь ситтером.', 'danger')
        return redirect(url_for('main.profile'))  # или перенаправление на другую страницу

    # Получаем все заявки этого пользователя (ситтера)
    applications = Applications.query.filter_by(user_id_id=user_id).all()

    # Отправляем заявки в шаблон
    return render_template('applications.html', applications=applications, profile_phone=user.phone, profile_address=user.address)

@main.route('/delete_application/<int:app_id>', methods=['POST'])
def delete_application(app_id):
    applications = Applications.query.get_or_404(app_id)
    db.session.delete(applications)
    db.session.commit()
    return redirect(url_for('main.applications'))  # Переход на список заявок с префиксом main


@main.route('/edit_application', methods=['POST'])
def edit_application():
    if 'user_id' not in session:
        return redirect('/login')  # Неавторизованный пользователь

    application_id = request.form['application_id']
    application = Applications.query.get_or_404(application_id)

    application.name = request.form['name']
    application.phone = request.form['phone']
    application.start_date = request.form['start_date']
    application.end_date = request.form['end_date']
    application.description = request.form['description']
    application.price = request.form['price']
    application.address = request.form['address']

    db.session.commit()

    return redirect(url_for('main.applications'))  # Переход на список заявок


@main.route('/pet', methods=['GET', 'POST'])
def pet():
    if 'user_id' not in session:
        flash('Пожалуйста, войдите в аккаунт.', 'warning')
        return redirect(url_for('main.login'))

    user_id = session['user_id']

    if request.method == 'POST':
        # Получаем данные из формы
        name = request.form.get('name')
        type_ = request.form.get('type')
        breed = request.form.get('breed')

        # Получаем возраст: переводим из лет и месяцев в месяцы
        years = int(request.form.get('age_years', 0))
        months = int(request.form.get('age_months', 0))
        total_months = years * 12 + months

        special_needs = request.form.get('special_needs')
        
        # Обработка фото
        photo_filename = None
        if 'photo' in request.files:
            file = request.files['photo']
            if file and allowed_file(file.filename):
                photo_filename = secure_filename(file.filename)
                file.save(os.path.join(UPLOAD_FOLDER, photo_filename))

        # Создаём нового питомца
        new_pet = Pet(
            name=name,
            type=type_,
            breed=breed,
            age=total_months,  # Сохраняем возраст в месяцах
            special_needs=special_needs,
            user_id=user_id,
            photo=photo_filename
        )

        db.session.add(new_pet)
        db.session.commit()

        flash('Питомец успешно добавлен!', 'success')
        return redirect(url_for('main.pet'))

    # Показываем всех питомцев текущего пользователя
    pets = Pet.query.filter_by(user_id=user_id).all()

    return render_template('pet.html', pets=pets)


# Удаление питомца
@main.route('/delete_pet/<int:pet_id>', methods=['POST'])
def delete_pet(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.user_id != session.get('user_id'):
        flash('Вы не можете удалить этого питомца.', 'danger')
        return redirect(url_for('main.pet'))

    db.session.delete(pet)
    db.session.commit()
    flash('Питомец успешно удалён.', 'success')
    return redirect(url_for('main.pet'))

# Редактирование питомца
@main.route('/edit_pet/<int:pet_id>', methods=['GET', 'POST'])
def edit_pet(pet_id):
    pet = Pet.query.get_or_404(pet_id)

    if request.method == 'POST':
        pet.name = request.form['name']
        pet.type = request.form['type']
        pet.breed = request.form['breed']
        pet.age = int(request.form['age'])
        pet.special_needs = request.form['special_needs']

        # Если загружено новое фото
        photo = request.files.get('photo')
        if photo and photo.filename != '':
            filename = secure_filename(photo.filename)
            photo.save(os.path.join(current_app.root_path, 'static/uploads', filename))
            pet.photo = filename  # обновляем имя файла в БД

        db.session.commit()
        flash('Питомец успешно обновлён!')
        return redirect(url_for('main.pet'))

    return render_template('edit_pet.html', pet=pet)


@main.route('/logout')
def logout():
    session.clear()
    flash("Вы вышли из аккаунта.", "info")
    return redirect(url_for('main.login'))


