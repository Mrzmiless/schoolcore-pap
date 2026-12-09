"""Compatible entry point for the SchoolCore server and commands."""
from backend.app import app
from backend.cli import main


if __name__ == '__main__':
    main()
