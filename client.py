"""Command-line entry point and public client imports."""
import json
import sys
import urllib.error

from src.client import JobHunterClient, JobHunterError, main

__all__ = ['JobHunterClient', 'JobHunterError', 'main']

if __name__ == '__main__':
    try:
        sys.exit(main())
    except JobHunterError as exc:
        print(json.dumps(exc.payload, ensure_ascii=True))
        sys.exit(2)
    except (urllib.error.URLError, FileNotFoundError, ValueError, RuntimeError) as exc:
        print(json.dumps({'error': {'code': 'CLIENT_ERROR', 'message': str(exc)}}, ensure_ascii=True))
        sys.exit(3)
