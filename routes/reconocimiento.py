import logging
import os
import base64
import math
from datetime import datetime
from flask import Blueprint, request, jsonify
from tools.jwt_required import jwt_token_requerido
from PIL import Image
import io
import cv2
import numpy as np
from conexionBD import Conexion

ws_reconocimiento = Blueprint("ws_reconocimiento", __name__)
logger = logging.getLogger(__name__)

UPLOAD_FOLDER = 'uploads/fotos_reconocimiento'
MODELO_PATH = 'D:/Programas/GIT HUB/WEB MUNI/modeloLBPHFace.xml'

# Ajusta los números según el orden en que entrenaste el modelo
NOMBRES_PERSONAS = {
    0: "Fenco",
    1: "Fenco Anciano",
    # 2: "Otra Persona",
    # 3: "Nombre Apellido",
}

# Definición de tipos de asistencia
TIPOS_ASISTENCIA = {
    0: {"nombre": "Entrada", "descripcion": "Registro de entrada al trabajo", "max_por_dia": 1},
    1: {"nombre": "Salida", "descripcion": "Registro de salida del trabajo", "max_por_dia": 1},
    2: {"nombre": "Salida Pre-registrada", "descripcion": "Salida avisada con anticipación", "max_por_dia": None}  # None = ilimitado
}

CUADRANTES_PERMITIDOS = [
    {
        "nombre": "Casita",
        "descripcion": "Local anexo - Av. Balta 789",
        "lat_min": -6.552042,
        "lat_max": -6.551577,
        "lon_min": -79.866467,
        "lon_max": -79.866254
    }
]

# Variables globales para el modelo
face_recognizer = None
faceClassif = None

# ============================================================================
# 🔍 FUNCIONES DE VALIDACIÓN GPS
# ============================================================================

def validar_coordenadas_en_cuadrante(latitud, longitud):
    if latitud == 0.0 or longitud == 0.0:
        logger.warning("⚠️ GPS no disponible o coordenadas en 0,0")
        return {
            "valido": False,
            "cuadrante": None,
            "mensaje": "GPS no disponible. Active la ubicación en su dispositivo.",
            "distancia_metros": None
        }
    
    logger.info("")
    logger.info("╔════════════════════════════════════════════════╗")
    logger.info("║  🔍 VALIDANDO UBICACIÓN GPS                    ║")
    logger.info("╚════════════════════════════════════════════════╝")
    logger.info(f"📍 Coordenadas recibidas:")
    logger.info(f"   Latitud:  {latitud}")
    logger.info(f"   Longitud: {longitud}")
    logger.info("")
    
    # Verificar cada cuadrante configurado
    for idx, cuadrante in enumerate(CUADRANTES_PERMITIDOS, 1):
        logger.info(f"🔎 Verificando cuadrante {idx}/{len(CUADRANTES_PERMITIDOS)}: {cuadrante['nombre']}")
        
        esta_dentro = (
            cuadrante["lat_min"] <= latitud <= cuadrante["lat_max"] and
            cuadrante["lon_min"] <= longitud <= cuadrante["lon_max"]
        )
        
        if esta_dentro:
            logger.info("")
            logger.info("╔════════════════════════════════════════════════╗")
            logger.info("║  ✅ UBICACIÓN VÁLIDA - DENTRO DE CUADRANTE     ║")
            logger.info("╚════════════════════════════════════════════════╝")
            logger.info(f"📍 Cuadrante: {cuadrante['nombre']}")
            logger.info(f"📝 {cuadrante['descripcion']}")
            logger.info(f"🌍 Coordenadas: ({latitud}, {longitud})")
            logger.info(f"🔗 Google Maps: https://www.google.com/maps?q={latitud},{longitud}")
            logger.info("════════════════════════════════════════════════")
            logger.info("")
            
            return {
                "valido": True,
                "cuadrante": cuadrante["nombre"],
                "mensaje": f"Ubicación válida: {cuadrante['nombre']}",
                "distancia_metros": 0.0
            }
    
    # Si no está en ningún cuadrante, buscar el más cercano
    cuadrante_cercano = obtener_cuadrante_mas_cercano(latitud, longitud)
    
    logger.warning("")
    logger.warning("╔════════════════════════════════════════════════╗")
    logger.warning("║  ❌ UBICACIÓN RECHAZADA - FUERA DE ZONA        ║")
    logger.warning("╚════════════════════════════════════════════════╝")
    logger.warning(f"🌍 Coordenadas: ({latitud}, {longitud})")
    logger.warning(f"📍 Cuadrante más cercano: {cuadrante_cercano['nombre']}")
    logger.warning(f"📏 Distancia aproximada: {cuadrante_cercano['distancia']:.0f} metros")
    logger.warning(f"🔗 Ver ubicación: https://www.google.com/maps?q={latitud},{longitud}")
    logger.warning("")
    logger.warning("💡 Zonas permitidas:")
    for c in CUADRANTES_PERMITIDOS:
        logger.warning(f"   • {c['nombre']}: {c['descripcion']}")
    logger.warning("════════════════════════════════════════════════")
    logger.warning("")
    
    return {
        "valido": False,
        "cuadrante": None,
        "mensaje": f"Fuera de zona permitida. Más cercano: {cuadrante_cercano['nombre']} (~{cuadrante_cercano['distancia']:.0f}m)",
        "distancia_metros": cuadrante_cercano['distancia']
    }

def obtener_cuadrante_mas_cercano(latitud, longitud):
    distancia_minima = float('inf')
    cuadrante_cercano = None
    
    for cuadrante in CUADRANTES_PERMITIDOS:
        # Calcular el centro del cuadrante
        centro_lat = (cuadrante["lat_min"] + cuadrante["lat_max"]) / 2
        centro_lon = (cuadrante["lon_min"] + cuadrante["lon_max"]) / 2
        
        # Distancia euclidiana (aproximada)
        distancia_grados = math.sqrt(
            (latitud - centro_lat) ** 2 + 
            (longitud - centro_lon) ** 2
        )
        
        if distancia_grados < distancia_minima:
            distancia_minima = distancia_grados
            cuadrante_cercano = cuadrante
    
    # Convertir grados a metros (1 grado ≈ 111 km en el ecuador)
    distancia_metros = distancia_minima * 111000
    
    return {
        "nombre": cuadrante_cercano["nombre"],
        "descripcion": cuadrante_cercano["descripcion"],
        "distancia": distancia_metros
    }

def listar_cuadrantes_disponibles():
    """
    Retorna información legible de todos los cuadrantes configurados
    """
    return [
        {
            "nombre": c["nombre"],
            "descripcion": c["descripcion"],
            "centro": {
                "latitud": (c["lat_min"] + c["lat_max"]) / 2,
                "longitud": (c["lon_min"] + c["lon_max"]) / 2
            },
            "google_maps": f"https://www.google.com/maps?q={(c['lat_min'] + c['lat_max']) / 2},{(c['lon_min'] + c['lon_max']) / 2}"
        }
        for c in CUADRANTES_PERMITIDOS
    ]

# ============================================================================
# 🤖 FUNCIONES DEL MODELO DE RECONOCIMIENTO FACIAL
# ============================================================================

def inicializar_modelo():
    """Inicializa el modelo LBPH y el clasificador Haar Cascade"""
    global face_recognizer, faceClassif
    
    try:
        logger.info("")
        logger.info("╔════════════════════════════════════════════════╗")
        logger.info("║  🤖 INICIALIZANDO MODELO DE RECONOCIMIENTO     ║")
        logger.info("╚════════════════════════════════════════════════╝")
        
        # Cargar el reconocedor LBPH
        face_recognizer = cv2.face.LBPHFaceRecognizer_create()
        face_recognizer.read(MODELO_PATH)
        logger.info(f"✅ Modelo LBPH cargado desde:")
        logger.info(f"   {MODELO_PATH}")
        
        # Cargar el clasificador Haar Cascade
        faceClassif = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        logger.info("✅ Haar Cascade cargado correctamente")
        
        # Mostrar nombres registrados
        logger.info("")
        logger.info("👥 Personas registradas en el sistema:")
        for label, nombre in NOMBRES_PERSONAS.items():
            logger.info(f"   Label {label}: {nombre}")
        
        # Mostrar tipos de asistencia configurados
        logger.info("")
        logger.info("📋 Tipos de asistencia configurados:")
        for tipo_id, info in TIPOS_ASISTENCIA.items():
            max_texto = f"{info['max_por_dia']} por día" if info['max_por_dia'] else "Ilimitado"
            logger.info(f"   Tipo {tipo_id}: {info['nombre']} - {info['descripcion']} (Máx: {max_texto})")
        
        # Mostrar cuadrantes configurados
        logger.info("")
        logger.info(f"📍 Cuadrantes GPS configurados: {len(CUADRANTES_PERMITIDOS)}")
        for c in CUADRANTES_PERMITIDOS:
            logger.info(f"   • {c['nombre']}: {c['descripcion']}")
        
        logger.info("════════════════════════════════════════════════")
        logger.info("")
        
    except Exception as e:
        logger.error("")
        logger.error("╔════════════════════════════════════════════════╗")
        logger.error("║  ❌ ERROR AL CARGAR MODELO                     ║")
        logger.error("╚════════════════════════════════════════════════╝")
        logger.error(f"❌ Error: {str(e)}")
        logger.error(f"📁 Verifica que el archivo existe en:")
        logger.error(f"   {MODELO_PATH}")
        logger.error("════════════════════════════════════════════════")
        logger.error("")
        raise

# Inicializar el modelo al cargar el módulo
inicializar_modelo()

def ok(data=None, message="OK", status=200):
    return jsonify({"status": True, "data": data, "message": message}), status

def err(message="Error", status=400, data=None):
    return jsonify({"status": False, "data": data, "message": message}), status

def crear_carpeta_si_no_existe(ruta):
    """Crea la carpeta si no existe"""
    if not os.path.exists(ruta):
        os.makedirs(ruta)
        logger.info(f"📁 Carpeta creada: {ruta}")

def guardar_imagen_base64(imagen_base64, nombre_archivo):
    """Guarda una imagen desde Base64 en el sistema de archivos"""
    try:
        crear_carpeta_si_no_existe(UPLOAD_FOLDER)
        
        # Decodificar Base64
        imagen_bytes = base64.b64decode(imagen_base64)
        
        # Convertir a imagen PIL
        imagen = Image.open(io.BytesIO(imagen_bytes))
        imagen = imagen.rotate(90, expand=True)
        
        # Ruta completa
        ruta_completa = os.path.join(UPLOAD_FOLDER, nombre_archivo)
        
        # Guardar imagen
        imagen.save(ruta_completa)
        
        logger.info(f"✅ Imagen guardada: {nombre_archivo} ({len(imagen_bytes)} bytes)")
        
        return ruta_completa
        
    except Exception as e:
        logger.error(f"❌ Error al guardar imagen: {str(e)}")
        raise

def obtener_nombre_por_label(label):
    """
    Obtiene el nombre real de la persona según el label
    """
    if label in NOMBRES_PERSONAS:
        return NOMBRES_PERSONAS[label]
    else:
        # Si el label no está registrado
        return f"Desconocido (Label {label})"

def reconocer_rostro_en_imagen(ruta_imagen):
    """
    Procesa la imagen y reconoce el rostro usando el modelo LBPH
    """
    try:
        logger.info("")
        logger.info("╔════════════════════════════════════════════════╗")
        logger.info("║  🔍 PROCESANDO RECONOCIMIENTO FACIAL           ║")
        logger.info("╚════════════════════════════════════════════════╝")
        
        # Leer la imagen con OpenCV
        frame = cv2.imread(ruta_imagen)
        
        if frame is None:
            logger.error("❌ No se pudo leer la imagen")
            return {
                "nombre": "Error al leer imagen",
                "confianza": 0.0,
                "label": -1,
                "detectado": False
            }
        
        logger.info(f"📐 Dimensiones: {frame.shape[1]}x{frame.shape[0]} px")
        
        # Convertir a escala de grises
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        logger.info("✅ Imagen convertida a escala de grises")
        
        # Detectar rostros con Haar Cascade
        logger.info("🔎 Detectando rostros...")
        faces = faceClassif.detectMultiScale(gray, 1.3, 5)
        
        logger.info(f"👤 Rostros detectados: {len(faces)}")
        
        if len(faces) == 0:
            logger.warning("")
            logger.warning("⚠️  NO SE DETECTARON ROSTROS EN LA IMAGEN")
            logger.warning("")
            return {
                "nombre": "Sin rostro detectado",
                "confianza": 0.0,
                "label": -1,
                "detectado": False
            }
        
        # Procesar el primer rostro detectado
        (x, y, w, h) = faces[0]
        logger.info(f"📍 Posición del rostro:")
        logger.info(f"   x={x}, y={y}, ancho={w}, alto={h}")
        
        # Extraer el rostro
        rostro = gray[y:y + h, x:x + w]
        
        # Redimensionar a 150x150 (mismo tamaño que el entrenamiento)
        rostro = cv2.resize(rostro, (150, 150), interpolation=cv2.INTER_CUBIC)
        logger.info("✅ Rostro extraído y redimensionado a 150x150")
        
        # Reconocer el rostro con el modelo LBPH
        logger.info("🤖 Ejecutando predicción del modelo LBPH...")
        label, confidence = face_recognizer.predict(rostro)
        
        logger.info("")
        logger.info("╔════════════════════════════════════════════════╗")
        logger.info("║  📊 RESULTADO DEL RECONOCIMIENTO               ║")
        logger.info("╚════════════════════════════════════════════════╝")
        logger.info(f"🏷️  Label (ID): {label}")
        logger.info(f"📊 Confidence: {confidence:.2f}")
        
        # Obtener el nombre real de la persona
        nombre = obtener_nombre_por_label(label)
        confianza_normalizada = 1.0 - (confidence / 100.0)
        
        # Si la confianza normalizada es negativa, la dejamos en 0
        if confianza_normalizada < 0:
            confianza_normalizada = 0.0
        
        logger.info("┌────────────────────────────────────────────────┐")
        logger.info("│  ✅ ROSTRO IDENTIFICADO                        │")
        logger.info("└────────────────────────────────────────────────┘")
        logger.info(f"👤 Identificado como: {nombre}")
        logger.info(f"🏷️  Label del modelo: {label}")
        logger.info(f"📈 Confianza: {confianza_normalizada * 100:.2f}%")
        logger.info(f"🎯 Confidence Raw: {confidence:.2f}")
        logger.info("════════════════════════════════════════════════")
        logger.info("")
        
        return {
            "nombre": nombre,
            "confianza": confianza_normalizada,
            "label": int(label),
            "confidence_raw": float(confidence),
            "detectado": True
        }
        
    except Exception as e:
        logger.error("")
        logger.error("╔════════════════════════════════════════════════╗")
        logger.error("║  ❌ ERROR EN EL RECONOCIMIENTO                 ║")
        logger.error("╚════════════════════════════════════════════════╝")
        logger.error(f"Tipo: {type(e).__name__}")
        logger.error(f"Mensaje: {str(e)}")
        logger.error("════════════════════════════════════════════════")
        logger.error("", exc_info=True)
        
        return {
            "nombre": "Error en reconocimiento",
            "confianza": 0.0,
            "label": -1,
            "detectado": False
        }

def verificar_asistencia_existente_hoy(usuario_id, tipo_asistencia):
    """
    Verifica si ya existe una asistencia del tipo especificado para el usuario hoy
    
    Args:
        usuario_id: ID del usuario
        tipo_asistencia: 0 (entrada), 1 (salida), 2 (salida pre-registrada)
    
    Returns:
        bool: True si ya existe, False si no existe o si el tipo permite múltiples registros
    """
    conexion = None
    try:
        # Tipo 2 (salida pre-registrada) permite múltiples registros
        if tipo_asistencia == 2:
            logger.info(f"✅ Tipo {tipo_asistencia} permite múltiples registros por día")
            return False
        
        conexion = Conexion()
        cursor = conexion.open.cursor()
        
        sql = """
            SELECT COUNT(*) as total
            FROM asistencia
            WHERE usuario_id = %s 
            AND fecha_asistencia = CURDATE()
            AND tipo_asistencia = %s
        """
        
        cursor.execute(sql, (usuario_id, tipo_asistencia))
        resultado = cursor.fetchone()
        
        cursor.close()
        
        ya_existe = resultado['total'] > 0
        
        tipo_nombre = TIPOS_ASISTENCIA[tipo_asistencia]["nombre"]
        
        if ya_existe:
            logger.warning("")
            logger.warning("╔════════════════════════════════════════════════╗")
            logger.warning("║  ⚠️ ASISTENCIA DUPLICADA DETECTADA             ║")
            logger.warning("╚════════════════════════════════════════════════╝")
            logger.warning(f"👤 Usuario ID: {usuario_id}")
            logger.warning(f"📅 Fecha: {datetime.now().strftime('%Y-%m-%d')}")
            logger.warning(f"📋 Tipo: {tipo_asistencia} - {tipo_nombre}")
            logger.warning(f"🔒 Ya existe registro de este tipo hoy")
            logger.warning("════════════════════════════════════════════════")
            logger.warning("")
        else:
            logger.info(f"✅ Usuario {usuario_id} puede registrar {tipo_nombre} hoy")
        
        return ya_existe
        
    except Exception as e:
        logger.error(f"❌ Error al verificar asistencia: {str(e)}")
        return False  # En caso de error, permitir el registro
        
    finally:
        if conexion:
            conexion.cerrar()

def guardar_registro_gps(nombre, latitud, longitud, confianza, timestamp, cuadrante, tipo_asistencia):
    """
    Guarda el registro GPS en un archivo TXT
    """
    try:
        carpeta_logs = 'logs/gps'
        crear_carpeta_si_no_existe(carpeta_logs)
        
        fecha_actual = datetime.now().strftime("%Y-%m-%d")
        archivo_txt = os.path.join(carpeta_logs, f"registros_gps_{fecha_actual}.txt")
        
        fecha_hora_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        tipo_nombre = TIPOS_ASISTENCIA[tipo_asistencia]["nombre"]
        
        # Crear línea de registro
        linea = f"""
╔════════════════════════════════════════════════════════════════════
║ 📍 REGISTRO DE UBICACIÓN
╠════════════════════════════════════════════════════════════════════
║ Fecha/Hora: {fecha_hora_str}
║ Persona: {nombre}
║ Tipo Asistencia: {tipo_asistencia} - {tipo_nombre}
║ Confianza: {confianza * 100:.2f}%
║ 📍 Cuadrante: {cuadrante}
║ 🌍 Latitud: {latitud}
║ 🌍 Longitud: {longitud}
║ 🔗 Google Maps: https://www.google.com/maps?q={latitud},{longitud}
║ Timestamp: {timestamp}
╚════════════════════════════════════════════════════════════════════

"""
        
        # Guardar en archivo
        with open(archivo_txt, 'a', encoding='utf-8') as f:
            f.write(linea)
        
        logger.info(f"📝 Registro GPS guardado en: {archivo_txt}")
        
        return archivo_txt
        
    except Exception as e:
        logger.error(f"❌ Error al guardar registro GPS: {str(e)}")
        return None

def guardar_reconocimiento_en_bd(nombre, label, confianza, confidence_raw, latitud, longitud, 
                                  ruta_imagen, nombre_archivo, timestamp, usuario_id, cuadrante, tipo_asistencia):
    """
    Guarda el reconocimiento en la base de datos MySQL
    Crea registro en asistencia y detalle_reconocimiento
    """
    conexion = None
    try:
        logger.info("💾 Guardando en base de datos...")
        
        tipo_nombre = TIPOS_ASISTENCIA[tipo_asistencia]["nombre"]
        
        conexion = Conexion()
        cursor = conexion.open.cursor()
        
        # 1. INSERTAR EN TABLA ASISTENCIA
        sql_asistencia = """
            INSERT INTO asistencia 
            (usuario_id, fecha_asistencia, hora_asistencia, tipo_asistencia)
            VALUES (%s, CURDATE(), CURTIME(), %s)
        """
        
        cursor.execute(sql_asistencia, (usuario_id, tipo_asistencia))
        asistencia_id = cursor.lastrowid
        
        logger.info(f"✅ Asistencia registrada - ID: {asistencia_id} - Tipo: {tipo_nombre}")
        
        # 2. INSERTAR EN TABLA DETALLE_RECONOCIMIENTO
        sql_detalle = """
            INSERT INTO detalle_reconocimiento 
            (asistencia_id, label, confianza, confidence_raw, latitud, longitud, 
             ruta_imagen, nombre_archivo, timestamp, fecha_registro)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
        """
        
        valores_detalle = (
            asistencia_id,
            label,
            confianza * 100,  # Convertir a porcentaje
            confidence_raw,
            latitud,
            longitud,
            ruta_imagen,
            nombre_archivo,
            timestamp
        )
        
        cursor.execute(sql_detalle, valores_detalle)
        detalle_id = cursor.lastrowid
        
        # 3. COMMIT
        conexion.open.commit()
        
        logger.info("")
        logger.info("╔════════════════════════════════════════════════╗")
        logger.info("║  ✅ GUARDADO EN BASE DE DATOS                  ║")
        logger.info("╚════════════════════════════════════════════════╝")
        logger.info(f"🆔 Asistencia ID: {asistencia_id}")
        logger.info(f"🆔 Detalle ID: {detalle_id}")
        logger.info(f"👤 Usuario ID: {usuario_id}")
        logger.info(f"👤 Nombre: {nombre}")
        logger.info(f"📋 Tipo: {tipo_asistencia} - {tipo_nombre}")
        logger.info(f"📊 Confianza: {confianza * 100:.2f}%")
        logger.info(f"📍 Cuadrante: {cuadrante}")
        logger.info(f"📍 GPS: ({latitud}, {longitud})")
        logger.info(f"📁 Archivo: {nombre_archivo}")
        logger.info("════════════════════════════════════════════════")
        logger.info("")
        
        cursor.close()
        
        return {
            "asistencia_id": asistencia_id,
            "detalle_id": detalle_id
        }
        
    except Exception as e:
        logger.error("")
        logger.error("╔════════════════════════════════════════════════╗")
        logger.error("║  ❌ ERROR AL GUARDAR EN BD                     ║")
        logger.error("╚════════════════════════════════════════════════╝")
        logger.error(f"Error: {str(e)}")
        logger.error("════════════════════════════════════════════════")
        logger.error("", exc_info=True)
        
        if conexion:
            conexion.open.rollback()
        
        return None
        
    finally:
        if conexion:
            conexion.cerrar()

def obtener_usuario_id_por_nombre(nombre):
    conexion = None
    try:
        conexion = Conexion()
        cursor = conexion.open.cursor()
        
        sql = "SELECT id FROM usuario WHERE nombre = %s LIMIT 1"
        cursor.execute(sql, (nombre,))
        
        resultado = cursor.fetchone()
        cursor.close()
        
        if resultado:
            logger.info(f"✅ Usuario encontrado: {nombre} (ID: {resultado['id']})")
            return resultado['id']
        else:
            logger.warning(f"⚠️ Usuario no encontrado en BD: {nombre}")
            return None
            
    except Exception as e:
        logger.error(f"❌ Error al buscar usuario: {str(e)}")
        return None
        
    finally:
        if conexion:
            conexion.cerrar()

def validar_tipo_asistencia(tipo_asistencia):
    """
    Valida que el tipo de asistencia sea válido
    """
    if tipo_asistencia not in TIPOS_ASISTENCIA:
        return False, f"Tipo de asistencia inválido. Valores permitidos: {list(TIPOS_ASISTENCIA.keys())}"
    
    return True, TIPOS_ASISTENCIA[tipo_asistencia]["nombre"]

# ============================================================================
# 🌐 ENDPOINTS DE LA API
# ============================================================================

@ws_reconocimiento.route("/reconocimiento/verificar_rostro", methods=["POST"])
@jwt_token_requerido
def verificar_rostro():
    try:
        # Validar que sea JSON
        if not request.is_json:
            return err("El cuerpo debe ser JSON", 400)
        
        data = request.get_json()
        
        # Validar campo imagen
        imagen_base64 = data.get("imagen")
        if not imagen_base64:
            return err("El campo 'imagen' es obligatorio", 400)
        
        # Validar tipo de asistencia
        tipo_asistencia = data.get("tipo_asistencia", 0)
        
        es_valido, mensaje_tipo = validar_tipo_asistencia(tipo_asistencia)
        if not es_valido:
            return err(mensaje_tipo, 400)
        
        # Obtener datos GPS
        timestamp = data.get("timestamp", int(datetime.now().timestamp() * 1000))
        latitud = data.get("latitud", 0.0)
        longitud = data.get("longitud", 0.0)
        
        logger.info("")
        logger.info("╔════════════════════════════════════════════════╗")
        logger.info("║  🎯 NUEVA SOLICITUD DE RECONOCIMIENTO          ║")
        logger.info("╚════════════════════════════════════════════════╝")
        logger.info(f"📋 Tipo Asistencia: {tipo_asistencia} - {mensaje_tipo}")
        logger.info(f"⏰ Timestamp: {timestamp}")
        logger.info(f"📦 Tamaño imagen: {len(imagen_base64)} caracteres")
        logger.info(f"📍 GPS recibido: Lat {latitud}, Lon {longitud}")
        logger.info("════════════════════════════════════════════════")
        logger.info("")
        
        # ═══════════════════════════════════════════════════════════
        # ⭐ PASO 1: VALIDAR UBICACIÓN GPS
        # ═══════════════════════════════════════════════════════════
        
        validacion_gps = validar_coordenadas_en_cuadrante(latitud, longitud)
        
        if not validacion_gps["valido"]:
            logger.error("❌ Asistencia rechazada: Fuera de zona permitida")
            return err(
                validacion_gps["mensaje"], 
                403,
                {
                    "latitud": latitud,
                    "longitud": longitud,
                    "distancia_metros": validacion_gps.get("distancia_metros"),
                    "cuadrantes_disponibles": listar_cuadrantes_disponibles()
                }
            )
        
        cuadrante_nombre = validacion_gps["cuadrante"]
        logger.info(f"✅ Ubicación aprobada en: {cuadrante_nombre}")
        
        # ═══════════════════════════════════════════════════════════
        # 📸 PASO 2: GUARDAR Y PROCESAR IMAGEN
        # ═══════════════════════════════════════════════════════════
        
        fecha_hora = datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre_archivo = f"captura_tipo{tipo_asistencia}_{fecha_hora}_{timestamp}.jpg"
        ruta_imagen = guardar_imagen_base64(imagen_base64, nombre_archivo)
        logger.info(f"💾 Imagen guardada: {ruta_imagen}")
        
        # ═══════════════════════════════════════════════════════════
        # 🤖 PASO 3: RECONOCIMIENTO FACIAL
        # ═══════════════════════════════════════════════════════════
        
        resultado = reconocer_rostro_en_imagen(ruta_imagen)
        
        nombre = resultado.get("nombre", "Desconocido")
        confianza = resultado.get("confianza", 0.0)
        label = resultado.get("label", -1)
        confidence_raw = resultado.get("confidence_raw", 0.0)
        detectado = resultado.get("detectado", False)
        
        if not detectado:
            logger.warning("⚠️ No se detectó rostro en la imagen")
            return err(
                "No se detectó ningún rostro en la imagen",
                400,
                {"archivo_guardado": nombre_archivo}
            )
        
        # ═══════════════════════════════════════════════════════════
        # 👤 PASO 4: VALIDAR USUARIO EN BASE DE DATOS
        # ═══════════════════════════════════════════════════════════
        
        usuario_id = obtener_usuario_id_por_nombre(nombre)
        
        if not usuario_id:
            logger.error(f"❌ Usuario '{nombre}' no existe en la base de datos")
            return err(
                f"Usuario '{nombre}' no registrado en el sistema",
                404,
                {"nombre_detectado": nombre}
            )
        
        # ═══════════════════════════════════════════════════════════
        # 🔒 PASO 5: VALIDAR ASISTENCIA DUPLICADA (SEGÚN TIPO)
        # ═══════════════════════════════════════════════════════════
        
        if verificar_asistencia_existente_hoy(usuario_id, tipo_asistencia):
            fecha_actual = datetime.now().strftime("%Y-%m-%d")
            tipo_nombre = TIPOS_ASISTENCIA[tipo_asistencia]["nombre"]
            
            logger.error("")
            logger.error("╔════════════════════════════════════════════════╗")
            logger.error("║  ❌ ASISTENCIA DUPLICADA - REGISTRO RECHAZADO  ║")
            logger.error("╚════════════════════════════════════════════════╝")
            logger.error(f"⚠️ Ya existe asistencia tipo {tipo_asistencia} ({tipo_nombre}) hoy")
            logger.error("════════════════════════════════════════════════")
            logger.error("")
            
            return err(
                f"Ya registraste tu {tipo_nombre.lower()} hoy, {nombre}. Solo se permite una vez por día.",
                409,  # HTTP 409 Conflict
                {
                    "nombre": nombre,
                    "usuario_id": usuario_id,
                    "fecha": fecha_actual,
                    "tipo_asistencia": tipo_asistencia,
                    "tipo_nombre": tipo_nombre,
                    "mensaje_adicional": f"La {tipo_nombre.lower()} ya fue registrada"
                }
            )
        
        # ═══════════════════════════════════════════════════════════
        # 💾 PASO 6: GUARDAR REGISTRO COMPLETO
        # ═══════════════════════════════════════════════════════════
        
        archivo_gps = guardar_registro_gps(
            nombre, 
            latitud, 
            longitud, 
            confianza, 
            timestamp,
            cuadrante_nombre,
            tipo_asistencia
        )
        
        resultado_bd = guardar_reconocimiento_en_bd(
            nombre=nombre,
            label=label,
            confianza=confianza,
            confidence_raw=confidence_raw,
            latitud=latitud,
            longitud=longitud,
            ruta_imagen=ruta_imagen,
            nombre_archivo=nombre_archivo,
            timestamp=timestamp,
            usuario_id=usuario_id,
            cuadrante=cuadrante_nombre,
            tipo_asistencia=tipo_asistencia
        )
        
        if not resultado_bd:
            logger.error("❌ Error al guardar en base de datos")
            return err("Error al guardar la asistencia en BD", 500)
        
        id_registro = resultado_bd.get("asistencia_id")
        tipo_nombre = TIPOS_ASISTENCIA[tipo_asistencia]["nombre"]
        
        # ═══════════════════════════════════════════════════════════
        # ✅ PASO 7: RESPUESTA EXITOSA
        # ═══════════════════════════════════════════════════════════
        
        logger.info("")
        logger.info("╔════════════════════════════════════════════════╗")
        logger.info("║  ✅ ASISTENCIA REGISTRADA EXITOSAMENTE         ║")
        logger.info("╚════════════════════════════════════════════════╝")
        logger.info(f"👤 Usuario: {nombre}")
        logger.info(f"🆔 ID Registro: {id_registro}")
        logger.info(f"📋 Tipo: {tipo_asistencia} - {tipo_nombre}")
        logger.info(f"📍 Cuadrante: {cuadrante_nombre}")
        logger.info(f"📊 Confianza: {confianza * 100:.2f}%")
        logger.info(f"🌍 GPS: ({latitud}, {longitud})")
        logger.info("════════════════════════════════════════════════")
        logger.info("")
        
        return ok({
            "nombre": nombre,
            "confianza": confianza,
            "label": label,
            "confidence_raw": confidence_raw,
            "detectado": True,
            "cuadrante": cuadrante_nombre,
            "latitud": latitud,
            "longitud": longitud,
            "id_registro": id_registro,
            "archivo": nombre_archivo,
            "tipo_asistencia": tipo_asistencia,
            "tipo_nombre": tipo_nombre,
            "fecha_hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }, f"✅ {tipo_nombre} registrada exitosamente en {cuadrante_nombre}", 200)
        
    except Exception as e:
        logger.exception("❌ Error crítico en verificar_rostro")
        return err(f"Error interno del servidor: {str(e)}", 500)

@ws_reconocimiento.route("/reconocimiento/tipos_asistencia", methods=["GET"])
@jwt_token_requerido
def obtener_tipos_asistencia():
    """
    Endpoint para consultar los tipos de asistencia disponibles
    """
    try:
        tipos_info = [
            {
                "id": tipo_id,
                "nombre": info["nombre"],
                "descripcion": info["descripcion"],
                "max_por_dia": info["max_por_dia"] if info["max_por_dia"] else "Ilimitado"
            }
            for tipo_id, info in TIPOS_ASISTENCIA.items()
        ]
        
        logger.info(f"📋 Consultados {len(tipos_info)} tipos de asistencia")
        
        return ok({
            "total": len(tipos_info),
            "tipos": tipos_info
        }, "Tipos de asistencia obtenidos correctamente", 200)
        
    except Exception as e:
        logger.error(f"❌ Error al obtener tipos de asistencia: {str(e)}")
        return err(f"Error: {str(e)}", 500)
    
@ws_reconocimiento.route("/reconocimiento/cuadrantes", methods=["GET"])
@jwt_token_requerido
def obtener_cuadrantes():
    """
    Endpoint para consultar los cuadrantes GPS configurados
    Útil para mostrar en la app móvil las zonas permitidas
    """
    try:
        cuadrantes_info = listar_cuadrantes_disponibles()
        
        logger.info(f"📍 Consultados {len(cuadrantes_info)} cuadrantes")
        
        return ok({
            "total": len(cuadrantes_info),
            "cuadrantes": cuadrantes_info
        }, "Cuadrantes obtenidos correctamente", 200)
        
    except Exception as e:
        logger.error(f"❌ Error al obtener cuadrantes: {str(e)}")
        return err(f"Error: {str(e)}", 500)

@ws_reconocimiento.route("/reconocimiento/validar_ubicacion", methods=["POST"])
@jwt_token_requerido
def validar_ubicacion():
    try:
        if not request.is_json:
            return err("El cuerpo debe ser JSON", 400)
        
        data = request.get_json()
        latitud = data.get("latitud", 0.0)
        longitud = data.get("longitud", 0.0)
        
        validacion = validar_coordenadas_en_cuadrante(latitud, longitud)
        
        if validacion["valido"]:
            return ok({
                "valido": True,
                "cuadrante": validacion["cuadrante"],
                "mensaje": validacion["mensaje"]
            }, "Ubicación válida", 200)
        else:
            return ok({
                "valido": False,
                "cuadrante": None,
                "mensaje": validacion["mensaje"],
                "distancia_metros": validacion.get("distancia_metros"),
                "cuadrantes_disponibles": listar_cuadrantes_disponibles()
            }, "Ubicación fuera de zona", 200)
            
    except Exception as e:
        logger.error(f"❌ Error en validar_ubicacion: {str(e)}")
        return err(f"Error: {str(e)}", 500)

@ws_reconocimiento.route("/reconocimiento/historial", methods=["GET"])
@jwt_token_requerido
def obtener_historial():
    conexion = None
    try:
        # Obtener parámetros de query
        limite = request.args.get('limite', 50, type=int)
        usuario_id_filtro = request.args.get('usuario_id', None, type=int)
        fecha_filtro = request.args.get('fecha', None)
        tipo_filtro = request.args.get('tipo_asistencia', None, type=int)
        
        conexion = Conexion()
        cursor = conexion.open.cursor()
        
        # Usar la vista creada
        sql = """
            SELECT * FROM vista_asistencias_completa
            WHERE 1=1
        """
        
        params = []
        
        if usuario_id_filtro:
            sql += " AND usuario_id = %s"
            params.append(usuario_id_filtro)
        
        if fecha_filtro:
            sql += " AND fecha_asistencia = %s"
            params.append(fecha_filtro)
        
        if tipo_filtro is not None:
            sql += " AND tipo_asistencia = %s"
            params.append(tipo_filtro)
        
        sql += " ORDER BY fecha_asistencia DESC, hora_asistencia DESC LIMIT %s"
        params.append(limite)
        
        cursor.execute(sql, params)
        registros = cursor.fetchall()
        
        logger.info(f"📊 Historial consultado: {len(registros)} registros")
        
        cursor.close()
        
        return ok({
            "total": len(registros),
            "registros": registros
        }, "Historial obtenido correctamente", 200)
        
    except Exception as e:
        logger.error(f"❌ Error al obtener historial: {str(e)}")
        return err(f"Error: {str(e)}", 500)
        
    finally:
        if conexion:
            conexion.cerrar()

@ws_reconocimiento.route("/reconocimiento/estadisticas", methods=["GET"])
@jwt_token_requerido
def obtener_estadisticas():
    conexion = None
    try:
        conexion = Conexion()
        cursor = conexion.open.cursor()
        
        # Total de asistencias
        cursor.execute("SELECT COUNT(*) as total FROM asistencia")
        total = cursor.fetchone()['total']
        
        # Por tipo de asistencia
        cursor.execute("""
            SELECT 
                tipo_asistencia,
                COUNT(*) as cantidad
            FROM asistencia
            GROUP BY tipo_asistencia
            ORDER BY tipo_asistencia
        """)
        por_tipo = cursor.fetchall()
        
        # Agregar nombres de tipo
        por_tipo_detallado = []
        for registro in por_tipo:
            tipo_id = registro['tipo_asistencia']
            por_tipo_detallado.append({
                "tipo_id": tipo_id,
                "tipo_nombre": TIPOS_ASISTENCIA.get(tipo_id, {}).get("nombre", "Desconocido"),
                "cantidad": registro['cantidad']
            })
        
        # Por usuario
        cursor.execute("""
            SELECT 
                u.id,
                u.nombre,
                COUNT(a.id) as total_asistencias,
                SUM(CASE WHEN a.tipo_asistencia = 0 THEN 1 ELSE 0 END) as entradas,
                SUM(CASE WHEN a.tipo_asistencia = 1 THEN 1 ELSE 0 END) as salidas,
                SUM(CASE WHEN a.tipo_asistencia = 2 THEN 1 ELSE 0 END) as salidas_preregistradas,
                AVG(dr.confianza) as confianza_promedio,
                COUNT(dr.latitud) as asistencias_con_gps
            FROM usuario u
            LEFT JOIN asistencia a ON u.id = a.usuario_id
            LEFT JOIN detalle_reconocimiento dr ON a.id = dr.asistencia_id
            GROUP BY u.id, u.nombre
            ORDER BY total_asistencias DESC
        """)
        por_usuario = cursor.fetchall()
        
        # Por día (últimos 7 días)
        cursor.execute("""
            SELECT 
                a.fecha_asistencia as fecha, 
                a.tipo_asistencia,
                COUNT(*) as cantidad,
                AVG(dr.confianza) as confianza_promedio
            FROM asistencia a
            LEFT JOIN detalle_reconocimiento dr ON a.id = dr.asistencia_id
            WHERE a.fecha_asistencia >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)
            GROUP BY a.fecha_asistencia, a.tipo_asistencia
            ORDER BY a.fecha_asistencia DESC, a.tipo_asistencia
        """)
        por_dia = cursor.fetchall()
        
        # Con GPS vs Sin GPS
        cursor.execute("""
            SELECT 
                COUNT(*) as total_detalles,
                SUM(CASE WHEN latitud IS NOT NULL THEN 1 ELSE 0 END) as con_gps,
                SUM(CASE WHEN latitud IS NULL THEN 1 ELSE 0 END) as sin_gps
            FROM detalle_reconocimiento
        """)
        gps_stats = cursor.fetchone()
        
        # Asistencias de hoy
        cursor.execute("""
            SELECT 
                tipo_asistencia,
                COUNT(*) as cantidad
            FROM asistencia
            WHERE fecha_asistencia = CURDATE()
            GROUP BY tipo_asistencia
        """)
        hoy_por_tipo = cursor.fetchall()
        
        hoy_detallado = []
        total_hoy = 0
        for registro in hoy_por_tipo:
            tipo_id = registro['tipo_asistencia']
            cantidad = registro['cantidad']
            total_hoy += cantidad
            hoy_detallado.append({
                "tipo_id": tipo_id,
                "tipo_nombre": TIPOS_ASISTENCIA.get(tipo_id, {}).get("nombre", "Desconocido"),
                "cantidad": cantidad
            })
        
        cursor.close()
        
        logger.info("📈 Estadísticas generadas correctamente")
        
        return ok({
            "total_asistencias": total,
            "asistencias_hoy": {
                "total": total_hoy,
                "por_tipo": hoy_detallado
            },
            "por_tipo_asistencia": por_tipo_detallado,
            "por_usuario": por_usuario,
            "ultimos_7_dias": por_dia,
            "gps": gps_stats
        }, "Estadísticas obtenidas correctamente", 200)
        
    except Exception as e:
        logger.error(f"❌ Error al obtener estadísticas: {str(e)}")
        return err(f"Error: {str(e)}", 500)
        
    finally:
        if conexion:
            conexion.cerrar()

@ws_reconocimiento.route("/reconocimiento/asistencias_hoy", methods=["GET"])
@jwt_token_requerido
def obtener_asistencias_hoy():
    conexion = None
    try:
        tipo_filtro = request.args.get('tipo_asistencia', None, type=int)
        
        conexion = Conexion()
        cursor = conexion.open.cursor()
        
        sql = """
            SELECT * FROM vista_asistencias_completa
            WHERE fecha_asistencia = CURDATE()
        """
        
        params = []
        
        if tipo_filtro is not None:
            sql += " AND tipo_asistencia = %s"
            params.append(tipo_filtro)
        
        sql += " ORDER BY hora_asistencia DESC"
        
        cursor.execute(sql, tuple(params) if params else None)
        registros = cursor.fetchall()
        
        cursor.close()
        
        logger.info(f"📅 Asistencias de hoy: {len(registros)}")
        
        return ok({
            "fecha": datetime.now().strftime("%Y-%m-%d"),
            "total": len(registros),
            "asistencias": registros
        }, f"Asistencias de hoy obtenidas: {len(registros)}", 200)
        
    except Exception as e:
        logger.error(f"❌ Error al obtener asistencias de hoy: {str(e)}")
        return err(f"Error: {str(e)}", 500)
        
    finally:
        if conexion:
            conexion.cerrar()