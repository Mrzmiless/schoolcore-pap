"""Save screenshots of all screens to a chosen folder."""
import argparse
import sys
import time
from datetime import datetime
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(
        description='Save a screenshot every two minutes.'
    )
    parser.add_argument('folder', type=Path, help='Folder where screenshots are saved')
    args = parser.parse_args()

    try:
        from PIL import ImageGrab
    except ImportError:
        print('Install the dependency first: python -m pip install Pillow', file=sys.stderr)
        return 1

    if sys.platform != 'win32':
        print('This script is designed to capture all screens on Windows.', file=sys.stderr)
        return 1

    try:
        args.folder.mkdir(parents=True, exist_ok=True)
        print(f'Screenshots in: {args.folder.resolve()}')
        print('Capture starts now and repeats every 2 minutes. Press Ctrl+C to stop.')
        while True:
            name = datetime.now().strftime('capture_%Y-%m-%d_%H-%M-%S_%f.png')
            path = args.folder / name
            with ImageGrab.grab(all_screens=True) as image:
                image.save(path)
            print(f'Saved: {path}', flush=True)
            time.sleep(120)
    except KeyboardInterrupt:
        print('\nCapture finished.')
        return 0
    except OSError as error:
        print(f'Could not create or save the screenshot: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
