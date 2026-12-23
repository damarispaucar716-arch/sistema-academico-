import os
from decimal import Decimal, InvalidOperation

import libsql
from flask import Flask, redirect, render_template, request, url_for

app = Flask(__name__)

DB_URL = os.environ.get(
    "TURSO_DATABASE_URL",
    "libsql://sistema-academico-damarispaucar716-arch.aws-us-east-1.turso.io",
)
DB_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "")

TABLA = """
CREATE TABLE IF NOT EXISTS estudiantes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    apellido TEXT NOT NULL,
    medio REAL NOT NULL,
    fin REAL NOT NULL,
    asistencia REAL NOT NULL,
    recuperacion REAL,
    promedio REAL,
    aprobado INTEGER NOT NULL,
    resultado TEXT NOT NULL
)
"""


def ejecutar(sql, params=()):
    """Abre la conexión, crea la tabla si falta, ejecuta y devuelve las filas."""
    conn = libsql.connect(database=DB_URL, auth_token=DB_TOKEN)
    try:
        conn.execute(TABLA)
        cursor = conn.execute(sql, params)
        filas = cursor.fetchall() if cursor.description else []
        conn.commit()
        return filas
    finally:
        conn.close()


def leer_numero(datos, campo, etiqueta, maximo):
    texto = datos.get(campo, "").strip().replace(",", ".")
    try:
        valor = Decimal(texto)
    except InvalidOperation:
        raise ValueError(f"Escribe un número en «{etiqueta}».")
    if not valor.is_finite() or not 0 <= valor <= maximo:
        raise ValueError(f"«{etiqueta}» debe estar entre 0 y {maximo}.")
    if valor != round(valor, 2):
        raise ValueError(f"«{etiqueta}» admite máximo 2 decimales.")
    return valor


def evaluar(medio, fin, asistencia, recuperacion):
    """Pasos 7 a 13 del algoritmo. Devuelve (promedio, recuperación, aprobado, resultado)."""
    if asistencia < 75:
        return None, None, False, "Reprueba por faltas"
    promedio = (medio + fin) / 2
    if promedio < 4:
        return promedio, None, False, "Reprueba por notas"
    if promedio >= 7:
        return promedio, None, True, "Aprueba con las notas de medio y fin de ciclo"
    if recuperacion is None:
        raise ValueError(
            f"El promedio es {float(promedio):.7g}: ingresa la nota de recuperación."
        )
    nuevo = (promedio + recuperacion) / 2
    if nuevo >= 7:
        return nuevo, recuperacion, True, "Aprueba con el examen de recuperación"
    return nuevo, recuperacion, False, "Reprueba con el examen de recuperación"


def guardar_estudiante(datos):
    nombre = datos.get("nombre", "").strip()
    apellido = datos.get("apellido", "").strip()
    if not nombre or not apellido:
        raise ValueError("Escribe el nombre y el apellido.")
    medio = leer_numero(datos, "medio", "Medio ciclo", 10)
    fin = leer_numero(datos, "fin", "Fin de ciclo", 10)
    asistencia = leer_numero(datos, "asistencia", "Asistencia", 100)

    recuperacion = None
    necesita = asistencia >= 75 and 4 <= (medio + fin) / 2 < 7
    if necesita and datos.get("recuperacion", "").strip():
        recuperacion = leer_numero(datos, "recuperacion", "Recuperación", 10)

    promedio, recuperacion, aprobado, resultado = evaluar(medio, fin, asistencia, recuperacion)
    ejecutar(
        "INSERT INTO estudiantes (nombre, apellido, medio, fin, asistencia,"
        " recuperacion, promedio, aprobado, resultado) VALUES (?,?,?,?,?,?,?,?,?)",
        (
            nombre, apellido, float(medio), float(fin), float(asistencia),
            None if recuperacion is None else float(recuperacion),
            None if promedio is None else float(promedio),
            int(aprobado), resultado,
        ),
    )
    return f"Guardado: {nombre} {apellido}. {resultado}."


@app.route("/", methods=["GET", "POST"])
def inicio():
    error = None
    if request.method == "POST":
        try:
            mensaje = guardar_estudiante(request.form)
            return redirect(url_for("inicio", mensaje=mensaje))
        except ValueError as e:
            error = str(e)
        except Exception:
            app.logger.exception("Error al guardar")
            error = "No se pudo guardar. Revisa la conexión y el token de Turso."

    estudiantes = None
    try:
        estudiantes = ejecutar(
            "SELECT nombre, apellido, medio, fin, asistencia, recuperacion,"
            " promedio, aprobado, resultado FROM estudiantes ORDER BY id"
        )
    except Exception:
        app.logger.exception("Error al leer")
        error = "No se pudo conectar con la base de datos. Revisa TURSO_AUTH_TOKEN."

    total = len(estudiantes or [])
    aprobados = sum(1 for e in estudiantes or [] if e[7])
    return render_template(
        "index.html",
        estudiantes=estudiantes, total=total, aprobados=aprobados,
        reprobados=total - aprobados, error=error,
        mensaje=request.args.get("mensaje"),
        datos=request.form,
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
