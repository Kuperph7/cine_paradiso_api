"""Consultas SQL relacionadas con usuarios."""
from app.db import get_db_connection


def obtener_usuario_por_email(email):
    """Busca un usuario por su correo electrónico."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        query = "SELECT id, nombre, email, password_hash, rol FROM usuarios WHERE email = %s"
        cursor.execute(query, (email,))
        return cursor.fetchone()
    finally:
        cursor.close()
        conn.close()


def crear_usuario(nombre, email, password_hash, rol):
    """Inserta un nuevo usuario en la base de datos y retorna su id."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        query = """
            INSERT INTO usuarios (nombre, email, password_hash, rol)
            VALUES (%s, %s, %s, %s)
        """
        cursor.execute(query, (nombre, email, password_hash, rol))
        conn.commit()
        return cursor.lastrowid
    finally:
        cursor.close()
        conn.close()


def obtener_usuario_por_id(usuario_id):
    """Busca un usuario por su identificador único."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        query = "SELECT id, nombre, email, rol FROM usuarios WHERE id = %s"
        cursor.execute(query, (usuario_id,))
        return cursor.fetchone()
    finally:
        cursor.close()
        conn.close()


def actualizar_password_usuario(usuario_id, password_hash):
    """Actualiza el hash de la contraseña de un usuario existente."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        query = "UPDATE usuarios SET password_hash = %s WHERE id = %s"
        cursor.execute(query, (password_hash, usuario_id))
        conn.commit()
        return cursor.rowcount > 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

def actualizar_nombre_usuario(usuario_id, nombre):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        query = "UPDATE usuarios SET nombre = %s WHERE id = %s"
        cursor.execute(query, (nombre, usuario_id))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()