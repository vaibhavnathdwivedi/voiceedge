#!/usr/bin/env python
"""ASGI server runner for Django Channels"""
import os
import sys

# Add the backend directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Set Django settings
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vocaledge_ai.settings')

if __name__ == '__main__':
    import uvicorn
    print("Starting ASGI server with Uvicorn...")
    uvicorn.run('vocaledge_ai.asgi:application', host='0.0.0.0', port=8000, reload=True)
