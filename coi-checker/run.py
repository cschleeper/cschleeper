#!/usr/bin/env python3
"""
Run script for COI Compliance Checker.

Usage:
    python run.py           # Run development server
    python run.py --port 8080  # Run on custom port
"""

import argparse
import uvicorn


def main():
    parser = argparse.ArgumentParser(description="COI Compliance Checker")
    parser.add_argument(
        "--host", default="127.0.0.1", help="Host to bind to (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="Port to bind to (default: 8000)"
    )
    parser.add_argument(
        "--reload", action="store_true", help="Enable auto-reload for development"
    )
    args = parser.parse_args()

    print(f"\n{'='*50}")
    print("COI Compliance Checker")
    print(f"{'='*50}")
    print(f"Starting server at http://{args.host}:{args.port}")
    print("Press Ctrl+C to stop\n")

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
