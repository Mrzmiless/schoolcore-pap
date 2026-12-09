"""Create an account in the configured SQLite database."""
from backend.cli import main


if __name__ == '__main__':
    main(['create-user'])
