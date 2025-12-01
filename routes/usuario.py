import logging, os
from datetime import datetime
from flask import Blueprint, request, jsonify, g, current_app
from models.usuario import UsuarioModel
from tools.jwt_utils import generar_token
from tools.jwt_required import jwt_token_requerido
from werkzeug.utils import secure_filename

ws_usuario = Blueprint("ws_usuario", __name__)
modelo = UsuarioModel()
logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'bmp'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def ok(data=None, message="OK", status=200):
    return jsonify({"status": True, "data": data, "message": message}), status

def err(message="Error", status=400, data=None):
    return jsonify({"status": False, "data": data, "message": message}), status

def validar_json_request():
    if not request.is_json:
        return False, "El cuerpo debe ser JSON"
    return True, (request.get_json(silent=True) or {})

@ws_usuario.route("/usuario/registrar", methods=["POST"])
def registrar_usuario():
    try:
        es_valido, data = validar_json_request()
        if not es_valido:
            return err(data, 400)

        nombre   = data.get("nombre")
        apellido = data.get("apellido")
        numero   = data.get("numero")
        email    = data.get("email") or data.get("correo_electronico")
        password = data.get("password") or data.get("contrasena")
        rol      = data.get("rol", "docente")

        if not nombre:
            return err("El campo nombre es obligatorio", 400)
        if not apellido:
            return err("El campo apellido es obligatorio", 400)
        if not email:
            return err("El campo email es obligatorio", 400)
        if not password:
            return err("El campo password es obligatorio", 400)

        nuevo = modelo.registrar_usuario(nombre, apellido, numero, email, password, rol)
        return ok(nuevo, "Usuario registrado correctamente", 201)

    except ValueError as ve:
        msg = str(ve)
        if "registrado" in msg.lower():
            return err(msg, 409)
        return err(msg, 400)
    except Exception as e:
        logger.exception("Error en registrar_usuario")
        return err(f"Error interno: {str(e)}", 500)

@ws_usuario.route("/usuario/login", methods=["POST"])
def login():
    es_valido, data = validar_json_request()
    if not es_valido:
        return err(data, 400)

    email    = data.get("email") or data.get("correo_electronico")
    password = data.get("password") or data.get("contrasena")
    if not email or not password:
        return err("Faltan datos obligatorios", 400)

    try:
        u = modelo.login_usuario(email, password)
        if not u:
            return err("Credenciales inválidas", 401)

        # Generar el token JWT usando la función generar_token
        payload = {
            "id_usuario": u["id"],
            "nombre": u["nombre"],
            "apellido": u["apellido"],
            "numero": u["numero"],
            "email": u["email"],
            "rol": u["rol"],
        }
        token = generar_token(payload, exp_seconds=60*60*4)

        # Crear el objeto de salida con el token
        salida = {
            "id_usuario": u["id"],
            "nombre": u["nombre"],
            "apellido": u["apellido"],
            "numero": u["numero"],
            "email": u["email"],
            "rol": u["rol"],
            "activo": bool(u["activo"]),
            "creado_en": u["creado_en"].isoformat() if isinstance(u["creado_en"], datetime) else u["creado_en"],
            "token": token  # Agregar el token al JSON de respuesta
        }

        return ok(salida, "Inicio de sesión satisfactorio", 200)

    except Exception as e:
        logger.exception("Error en login")
        return err(f"Error interno: {str(e)}", 500)

@ws_usuario.route("/usuario/listar", methods=["GET"])
@jwt_token_requerido
def listar_usuarios():
    # Parámetros de limit y offset desde la query string
    limit = request.args.get("limit", default=50, type=int)
    offset = request.args.get("offset", default=0, type=int)

    try:
        # Llamada al modelo para obtener la lista de usuarios
        usuarios = modelo.listar(limit=limit, offset=offset)

        # Verificar si se encontraron usuarios
        if not usuarios:
            return err("No se encontraron usuarios", 404)

        # Devolver los datos de usuarios como respuesta
        return ok(usuarios, "Usuarios listados correctamente", 200)

    except Exception as e:
        logger.exception("Error en listar_usuarios")
        return err(f"Error interno: {str(e)}", 500)
    
@ws_usuario.route("/usuario/actualizar", methods=["POST"])
@jwt_token_requerido  
def actualizar_usuario():
    usuario_id = g.user['id_usuario']  

    nombre = request.form.get("nombre")
    apellido = request.form.get("apellido")
    email = request.form.get("email")
    numero = request.form.get("numero")
    password = request.form.get("password")

    datos_usuario = {
        'nombre': nombre,
        'apellido': apellido,
        'email': email,
        'numero': numero,
        'password': password,
    }

    try:
        resultado = modelo.actualizar_usuario(usuario_id, datos_usuario)

        if resultado:
            payload = {
                "id_usuario": resultado["id"],  
                "nombre": resultado["nombre"],
                "apellido": resultado["apellido"],
                "email": resultado["email"],
                "numero": resultado["numero"],
                "password": resultado["password"],
                "rol": resultado["rol"],
            }
            new_token = generar_token(payload, exp_seconds=60*60*4) 

            return ok({
                "usuario": resultado,
                "token": new_token  
            }, "Usuario actualizado correctamente", 200)
        else:
            return err("No se pudo actualizar el usuario", 500)

    except Exception as e:
        logger.exception("Error al actualizar usuario")
        return err(f"Error interno: {str(e)}", 500)


@ws_usuario.route("/usuario/verificar_asistencia", methods=["POST"])
@jwt_token_requerido 
def verificar_asistencia():
    try:
        # Validar que el cuerpo de la solicitud esté presente
        es_valido, data = validar_json_request()
        if not es_valido:
            return err(data, 400)

        # Obtener el ID del usuario y tipo de asistencia desde la solicitud
        usuario_id = data.get("usuario_id")
        tipo_asistencia = data.get("tipo_asistencia", 0)  # Por defecto 0 (Entrada)
        
        if not usuario_id:
            return err("El campo usuario_id es obligatorio", 400)

        # Validar que tipo_asistencia sea válido (0, 1, o 2)
        if tipo_asistencia not in [0, 1, 2]:
            return err("El tipo_asistencia debe ser 0 (Entrada), 1 (Salida) o 2 (Salida Pre-registrada)", 400)

        # Verificar si el usuario ha marcado asistencia hoy para el tipo específico
        resultado = modelo.verificar_asistencia(usuario_id, tipo_asistencia)
        
        if resultado:
            return ok({
                "asistencia_hoy": True,
                "datos_asistencia": resultado
            }, f"El usuario ya ha marcado asistencia de tipo {tipo_asistencia} hoy.", 200)
        else:
            return ok({
                "asistencia_hoy": False,
                "datos_asistencia": None
            }, f"El usuario no ha marcado asistencia de tipo {tipo_asistencia} hoy.", 200)

    except ValueError as ve:
        return err(str(ve), 400)
    except Exception as e:
        logger.exception("Error en verificar_asistencia")
        return err(f"Error interno: {str(e)}", 500)

@ws_usuario.route("/usuario/historial_asistencia", methods=["POST"])
@jwt_token_requerido 
def obtener_historial_asistencia():
    try:
        # Validar que el cuerpo de la solicitud esté presente
        es_valido, data = validar_json_request()
        if not es_valido:
            return err(data, 400)

        # Obtener parámetros de la solicitud
        usuario_id = data.get("usuario_id")
        fecha_desde = data.get("fecha_desde")  # Formato: "YYYY-MM-DD"
        fecha_hasta = data.get("fecha_hasta")  # Formato: "YYYY-MM-DD"
        limit = data.get("limit", 100)
        offset = data.get("offset", 0)
        
        if not usuario_id:
            return err("El campo usuario_id es obligatorio", 400)

        # Validar formato de fechas si se proporcionan
        if fecha_desde:
            try:
                datetime.strptime(fecha_desde, "%Y-%m-%d")
            except ValueError:
                return err("El formato de fecha_desde debe ser YYYY-MM-DD", 400)
        
        if fecha_hasta:
            try:
                datetime.strptime(fecha_hasta, "%Y-%m-%d")
            except ValueError:
                return err("El formato de fecha_hasta debe ser YYYY-MM-DD", 400)

        # Obtener el historial de asistencias
        historial = modelo.obtener_historial_asistencia(
            usuario_id=usuario_id,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
            limit=limit,
            offset=offset
        )

        # Obtener estadísticas
        estadisticas = modelo.obtener_estadisticas_asistencia(
            usuario_id=usuario_id,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta
        )

        return ok({
            "historial": historial,
            "estadisticas": estadisticas,
            "total_registros": len(historial),
            "limit": limit,
            "offset": offset
        }, "Historial obtenido correctamente", 200)

    except ValueError as ve:
        return err(str(ve), 400)
    except Exception as e:
        logger.exception("Error en obtener_historial_asistencia")
        return err(f"Error interno: {str(e)}", 500)
    
@ws_usuario.route("/usuario/resumen_mensual", methods=["POST"])
@jwt_token_requerido 
def obtener_resumen_mensual():
    try:
        # Validar que el cuerpo de la solicitud esté presente
        es_valido, data = validar_json_request()
        if not es_valido:
            return err(data, 400)

        # Obtener el ID del usuario desde la solicitud
        usuario_id = data.get("usuario_id")
        
        if not usuario_id:
            return err("El campo usuario_id es obligatorio", 400)

        # Obtener el resumen mensual
        resumen = modelo.obtener_resumen_mensual(usuario_id)

        return ok(resumen, "Resumen mensual obtenido correctamente", 200)

    except ValueError as ve:
        return err(str(ve), 400)
    except Exception as e:
        logger.exception("Error en obtener_resumen_mensual")
        return err(f"Error interno: {str(e)}", 500)