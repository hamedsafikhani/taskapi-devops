import json
import logging
from contextlib import asynccontextmanager, contextmanager
#amm
import redis
from fastapi import FastAPI, HTTPException, Request
from psycopg2.pool import ThreadedConnectionPool
from pydantic import BaseModel, Field

from app.config import get_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

settings = get_settings()

_db_pool: ThreadedConnectionPool | None = None
_redis_client: redis.Redis | None = None

CACHE_KEY = "tasks:all"


def init_pools() -> None:
    global _db_pool, _redis_client

    _db_pool = ThreadedConnectionPool(
        minconn=1,
        maxconn=10,
        host=settings.db_host,
        port=settings.db_port,
        dbname=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
    )

    _redis_client = redis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        password=settings.redis_password,
        decode_responses=True,
        socket_connect_timeout=3,
    )


def close_pools() -> None:
    if _db_pool is not None:
        _db_pool.closeall()


@contextmanager
def db_cursor(commit: bool = False):
    conn = _db_pool.getconn()
    try:
        with conn.cursor() as cur:
            yield cur
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        _db_pool.putconn(conn)


def create_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                title TEXT NOT NULL,
                done BOOLEAN NOT NULL DEFAULT FALSE
            )
            """
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up with %s", settings)
    init_pools()
    create_schema()
    yield
    logger.info("Shutting down")
    close_pools()


app = FastAPI(title="Task API", debug=settings.debug, lifespan=lifespan)


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    done: bool = False


@app.get("/health")
def health():
    """Liveness probe: process is up."""
    return {"status": "ok", "host": "laptop-mint"}


@app.get("/ready")
def ready():
    """Readiness probe: dependencies are actually reachable."""
    checks = {"database": "down", "redis": "down"}

    try:
        with db_cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        checks["database"] = "up"
    except Exception as exc:
        logger.warning("Database check failed: %s", exc)

    try:
        _redis_client.ping()
        checks["redis"] = "up"
    except Exception as exc:
        logger.warning("Redis check failed: %s", exc)

    healthy = all(v == "up" for v in checks.values())
    if not healthy:
        raise HTTPException(status_code=503, detail=checks)
    return {"status": "ready", "checks": checks}


@app.get("/tasks")
def list_tasks():
    try:
        cached = _redis_client.get(CACHE_KEY)
        if cached:
            return {"source": "cache", "data": json.loads(cached)}
    except redis.RedisError as exc:
        logger.warning("Cache read failed, falling back to db: %s", exc)

    with db_cursor() as cur:
        cur.execute("SELECT id, title, done FROM tasks ORDER BY id")
        rows = cur.fetchall()

    data = [{"id": r[0], "title": r[1], "done": r[2]} for r in rows]

    try:
        _redis_client.setex(CACHE_KEY, settings.cache_ttl, json.dumps(data))
    except redis.RedisError as exc:
        logger.warning("Cache write failed: %s", exc)

    return {"source": "db", "data": data}


@app.post("/tasks", status_code=201)
def create_task(task: TaskIn):
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO tasks (title, done) VALUES (%s, %s) RETURNING id",
            (task.title, task.done),
        )
        task_id = cur.fetchone()[0]

    try:
        _redis_client.delete(CACHE_KEY)
    except redis.RedisError as exc:
        logger.warning("Cache invalidation failed: %s", exc)

    return {"id": task_id, "title": task.title, "done": task.done}
# trivial change


@app.get("/whoami")
def whoami(request: Request):
    return {
        "client": request.client.host if request.client else None,
        "x_real_ip": request.headers.get("x-real-ip"),
        "x_forwarded_for": request.headers.get("x-forwarded-for"),
        "x_forwarded_proto": request.headers.get("x-forwarded-proto"),
        "host": request.headers.get("host"),
    }
