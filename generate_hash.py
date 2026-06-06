from werkzeug.security import generate_password_hash

print(generate_password_hash("hospt@221", method="pbkdf2:sha256"))