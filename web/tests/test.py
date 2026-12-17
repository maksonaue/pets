import mysql.connector

conn = mysql.connector.connect(
    host="192.168.0.102",
    user="shelter_user",
    password="your_password",
    database="animal_shelter"
)

print("Успешное подключение!" if conn.is_connected() else "Ошибка подключения.")
conn.close()

