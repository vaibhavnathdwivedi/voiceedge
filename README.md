# VocalEdge AI

## Prerequisites

- Python 3.11+
- PostgreSQL 14+
- Redis 6+

## Setup

1) Create a virtualenv and install deps

```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

2) Create `.env` from `.env.example` and fill values (PostgreSQL, Redis, API keys).

3) Set up PostgreSQL database

```sql
CREATE DATABASE voiceedge;
CREATE USER postgres WITH PASSWORD 'vocaledge';
GRANT ALL PRIVILEGES ON DATABASE voiceedge TO postgres;
```

4) Django (from `backend/` folder)

```powershell
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

This runs Django with Channels; the ASGI app at `vocaledge_ai.asgi:application` will handle both HTTP and WebSockets.

5) Celery worker (Windows, from `backend/` folder)

```powershell
celery -A vocaledge worker --loglevel=info --pool=solo
```

6) Streamlit Frontend (from project root)

```powershell
streamlit run streamlit_app.py
```

## URLs

- Django API: `http://127.0.0.1:8000/api/`
- WebSocket: `ws://127.0.0.1:8000/ws/live/<session_id>/`
- Streamlit Frontend: `http://127.0.0.1:8501/`

## Features

- **Streamlit Frontend**: Modern web interface replacing HTML/CSS/JS
- **PostgreSQL Database**: Production-ready database backend
- **Real-time Audio**: WebRTC-based audio streaming
- **AI Integration**: Voice AI with multiple personas
- **WebSocket Communication**: Real-time bidirectional communication
