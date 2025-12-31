import os
import sys
from typing import NoReturn


def main() -> NoReturn:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vocaledge_ai.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
