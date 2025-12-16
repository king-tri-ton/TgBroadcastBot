from datetime import datetime, timedelta
from contextlib import contextmanager
from config import UTC
import sqlite3

DB_PATH = 'broadcast.db'

@contextmanager
def get_db():
	"""Создает новое соединение для каждой операции"""
	conn = sqlite3.connect(DB_PATH, timeout=10)
	try:
		yield conn
		conn.commit()
	except Exception as e:
		conn.rollback()
		print(f"Database error: {e}")
		raise
	finally:
		conn.close()


def init_db():
	with get_db() as conn:
		cur = conn.cursor()

		# --- USERS ---
		cur.execute("""
			CREATE TABLE IF NOT EXISTS users (
				id INTEGER PRIMARY KEY AUTOINCREMENT,
				tgid INTEGER UNIQUE,
				is_active INTEGER DEFAULT 1,
				registered_at TEXT
			);
		""")

		# --- broadcast ---
		cur.execute("""
			CREATE TABLE IF NOT EXISTS broadcasts (
				id INTEGER PRIMARY KEY AUTOINCREMENT,
				title TEXT,
				type TEXT, -- text | photo
				text TEXT,
				photo_file_id TEXT,
				status TEXT, -- draft | waiting | sending | finished | error
				created_at DATETIME DEFAULT CURRENT_TIMESTAMP
			);
		""")

		# --- broadcast STEPS ---
		cur.execute("""
			CREATE TABLE IF NOT EXISTS broadcast_steps (
				user_id INTEGER PRIMARY KEY,
				step TEXT,
				broadcast_id INTEGER
			);
		""")

		# --- broadcast STEPS ---
		cur.execute("""
			CREATE TABLE IF NOT EXISTS broadcast_logs (
				broadcast_id INTEGER,
				user_id INTEGER,
				status TEXT, -- success | error
				error TEXT
			);
		""")

		conn.commit()

		# Индексы
		cur.execute("CREATE INDEX IF NOT EXISTS idx_users_tgid ON users(tgid);")

init_db()


# ==================== ФУНКЦИЯ РЕГИСТРАЦИИ ПОЛЬЗОВАТЕЛЯ ====================

def tgidregister(tid):
	"""Регистрация пользователя"""
	with get_db() as conn:
		cur = conn.cursor()
		now = datetime.utcnow() + timedelta(hours=UTC)
		cur.execute("""
			INSERT OR IGNORE INTO users (tgid, registered_at)
			VALUES (?, ?);
		""", (tid, now.isoformat()))

def countusers():
	"""Для админа"""
	with get_db() as conn:
		cur = conn.cursor()
		cur.execute("SELECT COUNT(*) FROM users;")
		return cur.fetchone()[0]  # возвращаем int


# ==================== ФУНКЦИЯ РАССЫЛКИ ====================

def create_broadcast_draft(user_id: int) -> int:
	with get_db() as conn:
		cur = conn.cursor()

		cur.execute("""
			INSERT INTO broadcasts (status)
			VALUES ('draft')
		""")
		broadcast_id = cur.lastrowid

		cur.execute("""
			INSERT OR REPLACE INTO broadcast_steps (user_id, step, broadcast_id)
			VALUES (?, 'title', ?)
		""", (user_id, broadcast_id))

		return broadcast_id


def get_step(user_id: int):
	with get_db() as conn:
		cur = conn.cursor()
		cur.execute("""
			SELECT step FROM broadcast_steps WHERE user_id = ?
		""", (user_id,))
		row = cur.fetchone()
		return row[0] if row else None


def get_broadcast_id(user_id: int):
	with get_db() as conn:
		cur = conn.cursor()
		cur.execute("""
			SELECT broadcast_id FROM broadcast_steps WHERE user_id = ?
		""", (user_id,))
		row = cur.fetchone()
		return row[0] if row else None


def set_broadcast_title(broadcast_id: int, title: str):
	with get_db() as conn:
		cur = conn.cursor()
		cur.execute("""
			UPDATE broadcasts SET title = ?
			WHERE id = ?
		""", (title, broadcast_id))


def set_broadcast_type(user_id: int, broadcast_id: int, nl_type: str):
	with get_db() as conn:
		cur = conn.cursor()

		cur.execute("""
			UPDATE broadcasts SET type = ?
			WHERE id = ?
		""", (nl_type, broadcast_id))

		cur.execute("""
			UPDATE broadcast_steps SET step = 'content'
			WHERE user_id = ?
		""", (user_id,))


def finalize_broadcast(user_id: int, broadcast_id: int, text=None, photo_id=None):
	with get_db() as conn:
		cur = conn.cursor()

		cur.execute("""
			UPDATE broadcasts
			SET text = ?, photo_file_id = ?, status = 'waiting'
			WHERE id = ?
		""", (text, photo_id, broadcast_id))

		cur.execute("""
			DELETE FROM broadcast_steps WHERE user_id = ?
		""", (user_id,))


def set_broadcast_status(broadcast_id: int, status: str):
	with get_db() as conn:
		cur = conn.cursor()
		cur.execute("""
			UPDATE broadcasts SET status = ?
			WHERE id = ?
		""", (status, broadcast_id))


def get_broadcast(broadcast_id: int):
	with get_db() as conn:
		conn.row_factory = sqlite3.Row
		cur = conn.cursor()
		cur.execute("""
			SELECT * FROM broadcasts WHERE id = ?
		""", (broadcast_id,))
		return cur.fetchone()


def get_active_users():
	with get_db() as conn:
		cur = conn.cursor()
		cur.execute("""
			SELECT tgid FROM users WHERE is_active = 1
		""")
		return [row[0] for row in cur.fetchall()]


def get_all_broadcasts():
	"""Возвращает все рассылки с их id, title и статусом"""
	with get_db() as conn:
		conn.row_factory = sqlite3.Row
		cur = conn.cursor()
		cur.execute("""
			SELECT id, title, status FROM broadcasts
			ORDER BY created_at DESC
		""")
		return cur.fetchall()


def get_broadcast_stats(broadcast_id: int):
	"""Возвращает количество успешных и неудачных отправок"""
	with get_db() as conn:
		cur = conn.cursor()
		cur.execute("""
			SELECT COUNT(*) FROM broadcast_logs
			WHERE broadcast_id = ? AND status = 'success'
		""", (broadcast_id,))
		success = cur.fetchone()[0]

		cur.execute("""
			SELECT COUNT(*) FROM broadcast_logs
			WHERE broadcast_id = ? AND status = 'error'
		""", (broadcast_id,))
		errors = cur.fetchone()[0]

		return success, errors


def log_status(broadcast_id: int, user_id: int, status: str, error: str = None):
    """Сохраняет результат отправки сообщения пользователю"""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO broadcast_logs (broadcast_id, user_id, status, error)
            VALUES (?, ?, ?, ?)
        """, (broadcast_id, user_id, status, error))

