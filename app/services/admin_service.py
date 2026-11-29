"""Servicios administrativos y estadísticas."""
from flask import current_app
from mysql.connector import IntegrityError

from datetime import datetime

from app.db import get_db_connection
from app.errors import respuesta_error, es_respuesta_error
from app.integrations.peliculas_api import buscar_peliculas as buscar_en_tmdb
from app.integrations.peliculas_api import obtener_pelicula as obtener_de_tmdb
from app.repositories import servicios_repository
from app.repositories.peliculas_repository import (
    actualizar_pelicula as guardar_cambios_pelicula,
    buscar_pelicula_por_id,
    buscar_pelicula_por_id_externo,
    crear_pelicula as insertar_pelicula,
    listar_peliculas as consultar_peliculas_repository,
)
from app.repositories.estadisticas_repository import (
    obtener_ocupacion_por_funcion,
    obtener_ocupacion_por_pelicula,
    obtener_ventas_por_genero,
    obtener_ventas_por_franja,
    obtener_total_cancelaciones,
    obtener_funciones_canceladas,
)

from app.repositories.categorias_repository import (
    existen_categorias,
    listar_categorias,
    listar_categorias_pelicula,
    reemplazar_categorias_pelicula,
)

CATEGORIAS_TMDB = {
    18: "Drama",
    28: "Acción",
    12: "Aventura",
    878: "Ciencia Ficción",
    27: "Terror / Horror",
    35: "Comedia",
    53: "Suspenso / Thriller",
    16: "Animación / Infantil",
    10751: "Animación / Infantil",
    99: "Documental",
    10749: "Romance",
}

def listar_servicios():
    """Lista todos los servicios adicionales."""
    servicios = servicios_repository.obtener_todos_los_servicios()
    for servicio in servicios:
        servicio["activo"] = bool(servicio["activo"])
    return {"servicios": servicios}


def crear_servicio(data):
    """Crea un nuevo servicio adicional verificando que no exista duplicación."""
    nombre = data["nombre"].strip()
    if servicios_repository.obtener_servicio_por_nombre(nombre):
        return respuesta_error(
            409,
            "CONFLICTO_SERVICIO",
            "Servicio existente",
            "Ya existe un servicio con ese nombre.",
        )

    descripcion = data.get("descripcion", "").strip()
    precio = data["precio"]
    nuevo_id = servicios_repository.crear_servicio(nombre, descripcion, precio, activo=True)
    return {
        "id": nuevo_id,
        "mensaje": "Servicio creado exitosamente"
    }


def modificar_servicio(servicio_id, data):
    """Actualiza la información de un servicio verificando su existencia."""
    servicio = servicios_repository.obtener_servicio_por_id(servicio_id)
    if not servicio:
        return respuesta_error(
            404,
            "SERVICIO_NO_ENCONTRADO",
            "Servicio no encontrado",
            "El servicio especificado no existe.",
        )

    campos = {}
    if "nombre" in data:
        campos["nombre"] = data["nombre"].strip()
    if "descripcion" in data:
        campos["descripcion"] = data["descripcion"].strip()
    if "precio" in data:
        campos["precio"] = data["precio"]

    if campos:
        servicios_repository.actualizar_servicio(servicio_id, campos)


def eliminar_servicio(servicio_id):
    """Desactiva lógicamente un servicio verificando su existencia."""
    servicio = servicios_repository.obtener_servicio_por_id(servicio_id)
    if not servicio:
        return respuesta_error(
            404,
            "SERVICIO_NO_ENCONTRADO",
            "Servicio no encontrado",
            "El servicio especificado no existe.",
        )

    servicios_repository.dar_de_baja_servicio(servicio_id)




def _serializar_pelicula(pelicula):
    resultado = dict(pelicula)
    if resultado.get("id_externo") is not None:
        resultado["id_externo"] = int(resultado["id_externo"])
    resultado["duracion_minutos"] = int(resultado["duracion_minutos"])
    resultado["activa"] = bool(resultado["activa"])
    return resultado


def _validar_categorias_pelicula(conexion, categoria_ids):
    if not existen_categorias(conexion, categoria_ids):
        return respuesta_error(
            400,
            "CATEGORIA_INVALIDA",
            "Categoría inválida",
            "Una o más categorías seleccionadas no existen.",
            campo="categoria_ids",
        )


def _pelicula_con_categorias(conexion, pelicula):
    resultado = _serializar_pelicula(pelicula)
    categorias = listar_categorias_pelicula(conexion, pelicula["id"])
    resultado["categorias"] = categorias
    resultado["categoria_ids"] = [
        categoria["id"] for categoria in categorias
    ]
    return resultado


def listar_peliculas(filtros, es_administrador=False):
    conexion = get_db_connection()
    try:
        peliculas = consultar_peliculas_repository(
            conexion,
            **filtros,
            solo_publicadas=not es_administrador,
        )
        return {
            "peliculas": [
                _pelicula_con_categorias(conexion, pelicula)for pelicula in peliculas]
        }
    finally:
        conexion.close()


def buscar_peliculas_externas(titulo):
    api_key = current_app.config.get("MOVIES_API_KEY")
    if not api_key:
        return respuesta_error(
            503,
            "CATALOGO_NO_CONFIGURADO",
            "Catálogo externo no disponible",
            "Falta configurar MOVIES_API_KEY.",
        )

    peliculas = buscar_en_tmdb(titulo, api_key)
    if peliculas is None:
        return respuesta_error(
            502,
            "ERROR_CATALOGO_EXTERNO",
            "Catálogo externo no disponible",
            "No fue posible consultar el catálogo externo.",
        )

    return {"peliculas": peliculas}


def obtener_pelicula_externa(id_externo):
    api_key = current_app.config.get("MOVIES_API_KEY")
    if not api_key:
        return respuesta_error(
            503,
            "CATALOGO_NO_CONFIGURADO",
            "Catálogo externo no disponible",
            "Falta configurar MOVIES_API_KEY.",
        )

    pelicula = obtener_de_tmdb(id_externo, api_key)
    if pelicula is None:
        return respuesta_error(
            502,
            "ERROR_CATALOGO_EXTERNO",
            "Catálogo externo no disponible",
            "No fue posible obtener los datos de la película.",
        )

    nombres_categorias = {
        CATEGORIAS_TMDB[genero_id]
        for genero_id in pelicula.pop("generos_tmdb", [])
        if genero_id in CATEGORIAS_TMDB
    }

    conexion = get_db_connection()
    try:
        categorias = listar_categorias(conexion)
        pelicula["categoria_ids"] = [
            categoria["id"]
            for categoria in categorias
            if categoria["nombre"] in nombres_categorias
        ]
    finally:
        conexion.close()

    return {"pelicula": pelicula}


def _conflicto_pelicula():
    return respuesta_error(
        409,
        "CONFLICTO_PELICULA",
        "No fue posible guardar la película",
        "La película entra en conflicto con los datos existentes.",
    )


def crear_pelicula(datos):
    conexion = get_db_connection()

    try:
        categoria_ids = datos.get("categoria_ids", [])
        error = _validar_categorias_pelicula(conexion, categoria_ids)
        if es_respuesta_error(error):
            return error

        id_externo = datos.get("id_externo")
        if id_externo is not None and buscar_pelicula_por_id_externo(
            conexion, id_externo
        ):
            return respuesta_error(
                409,
                "PELICULA_DUPLICADA",
                "Película ya registrada",
                "Ya existe una película con ese id_externo.",
            )

        pelicula_id = insertar_pelicula(conexion, datos)
        if categoria_ids:
            reemplazar_categorias_pelicula(
                conexion, pelicula_id, categoria_ids
            )

        pelicula = buscar_pelicula_por_id(conexion, pelicula_id)
        resultado = _pelicula_con_categorias(conexion, pelicula)
        conexion.commit()
        return resultado
    except IntegrityError:
        conexion.rollback()
        return _conflicto_pelicula()
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


def actualizar_pelicula(pelicula_id, cambios):
    conexion = get_db_connection()
    try:
        pelicula = buscar_pelicula_por_id(conexion, pelicula_id)
        if pelicula is None:
            return respuesta_error(
                404,
                "PELICULA_NO_ENCONTRADA",
                "Película no encontrada",
                "No existe una película con ese identificador.",
            )

        if "categoria_ids" in cambios:
            error = _validar_categorias_pelicula(
                conexion, cambios["categoria_ids"]
            )
            if es_respuesta_error(error):
                return error
        
        guardar_cambios_pelicula(conexion, pelicula_id, cambios)

        if "categoria_ids" in cambios:
            reemplazar_categorias_pelicula(
                conexion, pelicula_id, cambios["categoria_ids"]
            )

        pelicula = buscar_pelicula_por_id(conexion, pelicula_id)
        resultado = _pelicula_con_categorias(conexion, pelicula)
        conexion.commit()
        return resultado
    except IntegrityError:
        conexion.rollback()
        return _conflicto_pelicula()
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()

def _calcular_porcentaje(vendidas, capacidad):
    if capacidad <= 0:
        return 0.0

    return round((vendidas / capacidad) * 100, 2)


def _serializar_ocupacion_funcion(funcion):
    vendidas = int(funcion["butacas_vendidas"])
    capacidad = int(funcion["capacidad"])

    return {
        "funcion_id": int(funcion["funcion_id"]),
        "butacas_vendidas": vendidas,
        "capacidad": capacidad,
        "porcentaje": _calcular_porcentaje(
            vendidas,
            capacidad,
        ),
    }

def _fecha_iso(valor):
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.isoformat(timespec="minutes")
    return str(valor)

def _serializar_ocupacion_pelicula(pelicula):
    vendidas = int(pelicula["butacas_vendidas"])
    capacidad = int(pelicula["capacidad_total_funciones"] or 0)

    return {
        "pelicula_id": int(pelicula["pelicula_id"]),
        "titulo": pelicula["titulo"],
        "butacas_vendidas": vendidas,
        "capacidad_total_funciones": capacidad,
        "porcentaje": _calcular_porcentaje(
            vendidas,
            capacidad,
        ),
        
    }


def _serializar_ventas_genero(genero):
    return {
        "genero": genero["genero"],
        "total_ventas": int(genero["total_ventas"]),
    }


def _serializar_franja(hora_inicio, entradas_vendidas):
    hora_fin = (hora_inicio + 3) % 24

    return {
        "franja": f"{hora_inicio:02d}:00-{hora_fin:02d}:00",
        "hora_inicio": hora_inicio,
        "entradas_vendidas": entradas_vendidas,
    }

def _completar_franjas(filas):
    por_hora = {
        int(fila["hora_inicio"]): int(fila["entradas_vendidas"])
        for fila in filas
    }
    if not por_hora:
        return []

    return [
        _serializar_franja(hora, por_hora.get(hora, 0))
        for hora in range(min(por_hora), max(por_hora) + 1, 3)
    ]

def _serializar_funcion_cancelada(funcion):
    return {
        "funcion_id": int(funcion["funcion_id"]),
        "fecha_hora": _fecha_iso(funcion.get("fecha_hora")),
        "pelicula_titulo": funcion.get("pelicula_titulo"),
        "sala_nombre": funcion.get("sala_nombre"),
        "compras_afectadas": int(funcion.get("compras_afectadas") or 0),
    }


def _serializar_compra_cancelada(compra):
    return {
        "compra_id": int(compra["compra_id"]),
        "funcion_id": int(compra["funcion_id"]),
        "funcion_fecha_hora": _fecha_iso(compra.get("funcion_fecha_hora")),
        "pelicula_titulo": compra.get("pelicula_titulo"),
        "fecha_cancelacion": _fecha_iso(compra.get("fecha_cancelacion")),
        "motivo": compra.get("motivo_cancelacion") or "Sin motivo informado",
        "cantidad_entradas": int(compra.get("cantidad_entradas") or 0),
    }


def _armar_resumen(funciones, generos, franjas, canceladas, cancelaciones):
    vendidas = sum(f["butacas_vendidas"] for f in funciones)
    capacidad = sum(f["capacidad"] for f in funciones)
    franjas_con_ventas = [f for f in franjas if f["entradas_vendidas"] > 0]

    return {
        "entradas_vendidas": vendidas,
        "capacidad_total": capacidad,
        "ocupacion_promedio": _calcular_porcentaje(vendidas, capacidad),
        "total_funciones": len(funciones),
        "funciones_canceladas": len(canceladas),
        "compras_canceladas": cancelaciones,
        "genero_mas_vendido": generos[0]["genero"] if generos else None,
        "franja_mas_vendida": (
            max(franjas_con_ventas, key=lambda f: f["entradas_vendidas"])["franja"]
            if franjas_con_ventas else None
        ),
    }


def obtener_estadisticas(filtros):
    conexion = get_db_connection()

    try:
        funciones = [
            _serializar_ocupacion_funcion(funcion)
            for funcion in obtener_ocupacion_por_funcion(conexion, filtros)
        ]
        peliculas = sorted(
            (
                _serializar_ocupacion_pelicula(pelicula)
                for pelicula in obtener_ocupacion_por_pelicula(conexion, filtros)
            ),
            key=lambda p: (-p["porcentaje"], p["titulo"] or ""),
        )
        generos = [
            _serializar_ventas_genero(genero)
            for genero in obtener_ventas_por_genero(conexion, filtros)
        ]
        franjas = _completar_franjas(obtener_ventas_por_franja(conexion, filtros))
        canceladas = [
            _serializar_funcion_cancelada(funcion)
            for funcion in obtener_funciones_canceladas(conexion, filtros)
        ]
        compras_canceladas = [
            _serializar_compra_cancelada(compra)
            for compra in obtener_total_cancelaciones(conexion, filtros)
        ]
        cancelaciones = len(compras_canceladas)

        return {
            "resumen": _armar_resumen(
                funciones, generos, franjas, canceladas, cancelaciones
            ),
            "ocupacion_por_funcion": funciones,
            "ocupacion_por_pelicula": peliculas,
            "ventas_por_genero": generos,
            "franjas_horarias": franjas,
            "funciones_canceladas": canceladas,
            "compras_canceladas": compras_canceladas,
            "cancelaciones": cancelaciones,
        }

    finally:
        conexion.close()
