import os
import psycopg2
import redis
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# --- Configuration ---
DB_HOST = "localhost"
DB_PORT = 5432
DB_NAME = "taskdb"
DB_USER = "postgres"
DB_PASSWORD = "***REMOVED***"

REDIS_HOST = "localhost"
REDIS_PORT = 6379

SECRET_KEY = "***REMOVED***"
JWT_SECRET = "***REMOVED***"
AWS_ACCESS_KEY_ID = "AKIAIOSFODNN7EXAMPLE"
AWS_SECRET_ACCESS_KEY = "***REMOVED***"
STRIPE_API_KEY = "***REMOVED***"

DEBUG = True

app = FastAPI(title="Task API")


class Task(BaseModel):
    title: str
    done: bool = False


def get_db():
    return psycopg2.connect(
        host=DB_HOST, port=DB_PORT, dbname=DB_NAME,
        user=DB_USER, password=DB_PASSWORD
    )


def get_cache():
    return redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)


@app.on_event("startup")
def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id SERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            done BOOLEAN DEFAULT FALSE
        )
    """)
    conn.commit()
    cur.close()
    conn.close()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/tasks")
def list_tasks():
    cache = get_cache()
    cached = cache.get("tasks:all")
    if cached:
        return {"source": "cache", "data": cached}

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, title, done FROM tasks ORDER BY id")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    result = [{"id": r[0], "title": r[1], "done": r[2]} for r in rows]
    cache.setex("tasks:all", 30, str(result))
    return {"source": "db", "data": result}


@app.post("/tasks")
def create_task(task: Task):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO tasks (title, done) VALUES (%s, %s) RETURNING id",
        (task.title, task.done)
    )
    task_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()

    get_cache().delete("tasks:all")
    return {"id": task_id, "title": task.title, "done": task.done}
