"""Commands to start the server and create users."""
import argparse
import getpass
import os
from datetime import datetime, timezone

import uvicorn

from .app import app
from .auth import hasher
from .config import ROLES
from .database import client, db, ensure_indexes
from .errors import DatabaseError, DuplicateKeyError


def main(argv=None):
    print(f"ISTO FUNCIONA AAAAAAAAAAA\n")
    parser = argparse.ArgumentParser(description='SchoolCore')
    parser.add_argument('command', choices=['serve', 'create-user', 'init-db'], nargs='?', default='serve')
    args = parser.parse_args(argv)
    if args.command == 'init-db':
        path = db.path
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            parser.error('The database already exists and will not be replaced.')
        os.close(descriptor)
        try:
            ensure_indexes()
        except DatabaseError:
            parser.error('Could not initialize the database.')
        print(f'Database created: {path}')
    elif args.command == 'create-user':
        # Collect and validate the data before writing anything to the database.
        username = input('Username: ').strip()
        first_name = input('First name: ').strip()
        last_name = input('Last name: ').strip()
        email = input('Email (optional): ').strip()
        phone_number = input('Phone (optional): ').strip()
        grade_text = input('School year, as a number (optional): ').strip()
        school_class = input('Class (optional): ').strip()
        if grade_text and (not grade_text.isascii() or not grade_text.isdigit() or not 1 <= int(grade_text) <= 99):
            parser.error('The school year must be a number between 1 and 99.')
        grade = int(grade_text) if grade_text else None
        if ((email and (len(email) > 254 or email.count('@') != 1 or any(c.isspace() for c in email)
                        or not all(email.split('@'))))
                or len(phone_number) > 30 or len(school_class) > 30):
            parser.error('Invalid email, phone, or class.')
        role = input('Role (aluno/professor/admin): ').strip().lower()
        date_text = input('Date of birth (DD/MM/YYYY): ').strip()
        try:
            birth_date = datetime.strptime(date_text, '%d/%m/%Y').replace(tzinfo=timezone.utc)
            if birth_date.date() > datetime.now(timezone.utc).date():
                raise ValueError
        except ValueError:
            parser.error('Invalid or future date of birth.')
        password = getpass.getpass('Password: ')
        confirmation = getpass.getpass('Confirm password: ')
        if (not username or len(username) > 100 or not first_name or len(first_name) > 100
                or not last_name or len(last_name) > 100 or role not in ROLES
                or not 12 <= len(password) <= 256 or password != confirmation):
            parser.error('Invalid data: check the names, role, and passwords (at least 12 characters).')
        try:
            ensure_indexes()
            db.users.insert_one({'username': username, 'password_hash': hasher.hash(password),
                                 'first_name': first_name, 'last_name': last_name, 'role': role,
                                 'email': email or None, 'phone_number': phone_number or None,
                                 'grade': grade, 'class': school_class or None,
                                 'date_of_birth': birth_date, 'is_active': True,
                                 'is_first_login_done': False, 'created_at': datetime.now(timezone.utc)})
        except DuplicateKeyError:
            parser.error('This user already exists.')
        except DatabaseError:
            parser.error('Could not access the database.')
        print('User created.')
    else:
        # Failing at startup avoids advertising an app without an accessible database.
        try:
            ensure_indexes()
        except DatabaseError:
            parser.error('Could not access the database.')
        try:
            uvicorn.run(app, host=os.getenv('HOST', '127.0.0.1'),
                        port=int(os.getenv('PORT', '8080')), timeout_graceful_shutdown=5,
                        proxy_headers=False)
        finally:
            client.close()
