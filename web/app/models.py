from app import db
from datetime import datetime


class User(db.Model):
    __tablename__ = 'User'

    user_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20), unique=True)
    password = db.Column(db.String(200))
    role = db.Column(db.String(20), nullable=True)
    address = db.Column(db.String(200))
    rating = db.Column(db.Float, default=5.0)
    
    def __repr__(self):
        return f"<User {self.name}>"


class Applications(db.Model):
    __tablename__ = 'Applications'

    applications_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id_id = db.Column(db.Integer, db.ForeignKey('User.user_id'), nullable=False)
    phone = db.Column(db.String(15), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    address = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    name = db.Column(db.String(100), nullable=False)

    # Связь с пользователем
    user = db.relationship('User', backref=db.backref('applications', lazy=True))

    def __repr__(self):
        return f'<Applications {self.id}>'


class Pet(db.Model):
    __tablename__ = 'Pet'

    pet_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(100))
    type = db.Column(db.String(50))
    breed = db.Column(db.String(100))
    age = db.Column(db.Integer)
    special_needs = db.Column(db.Text)
    user_id = db.Column(db.Integer, db.ForeignKey('User.user_id'))
    photo = db.Column(db.String(255))

    # Связь с пользователем
    user = db.relationship('User', backref=db.backref('pet', lazy=True))

    def __repr__(self):
        return f'<Pet {self.name}>'

class Booking(db.Model):
    __tablename__ = 'Booking'

    booking_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('User.user_id'), nullable=False)  # Ситтер
    status = db.Column(db.String(20), default='ожидание')
    application_id = db.Column(db.Integer, db.ForeignKey('Applications.applications_id'), nullable=False)  # Новый внешний ключ

    application = db.relationship('Applications', backref=db.backref('booking', uselist=False))  # связь с заявкой
    user = db.relationship('User', backref=db.backref ('booking', lazy=True))
 
    def __repr__(self):
        return f'<Booking {self.booking_id}>'

class Review(db.Model):
    __tablename__ = 'Review'

    review_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('Booking.booking_id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False)

    booking = db.relationship('Booking', backref=db.backref('review', uselist=False))

    def __repr__(self):
        return f'<Review {self.review_id} | Booking {self.booking_id}>'

class Messages(db.Model):
    __tablename__ = 'Messages'

    message_id = db.Column(db.Integer, primary_key=True, autoincrement=True)  # ID сообщения
    sender_id = db.Column(db.Integer, db.ForeignKey('User.user_id'), nullable=False)    # Отправитель
    receiver_id = db.Column(db.Integer, db.ForeignKey('User.user_id'), nullable=False)  # Получатель
    application_id = db.Column(db.Integer, db.ForeignKey('Applications.applications_id'), nullable=False)  # Связь с заявкой
    text = db.Column(db.Text, nullable=False)           # Текст сообщения
    sent_at = db.Column(db.DateTime, default=datetime.utcnow)  # Время отправки
    is_read = db.Column(db.Boolean, default=False)      # Прочитано или нет

    sender = db.relationship('User', foreign_keys=[sender_id], backref=db.backref('sent_messages', lazy=True))
    receiver = db.relationship('User', foreign_keys=[receiver_id], backref=db.backref('received_messages', lazy=True))
    application = db.relationship('Applications', foreign_keys=[application_id], backref=db.backref('messages', lazy=True))

    def __repr__(self):
        return f'<Messages {self.message_id} from {self.sender_id} to {self.receiver_id} app={self.application_id} read={self.is_read}>'









