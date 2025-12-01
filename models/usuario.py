import logging, re
from datetime import datetime
from typing import Optional, Dict, Any, List
from pymysql.err import IntegrityError
from conexionBD import Conexion

logger = logging.getLogger(__name__)

class UsuarioModel:
    def __init__(self):
        pass  # texto plano (solo pruebas)

    # Validaciones
    def _validar_email(self, email: str) -> bool:
        patron = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return re.match(patron, email or "") is not None

    def _validar_password(self, password: str):
        if len(password or "") < 5:
            return False, "La contraseña debe tener al menos 5 caracteres"
        if not re.search(r'[A-Z]', password):
            return False, "La contraseña debe contener letras mayúsculas"
        if not re.search(r'\d', password):
            return False, "La contraseña debe contener números"
        if not re.search(r'[!@#%^&*(),.=?\":{}$¿?¡]', password):
            return False, "La contraseña debe contener caracteres especiales"
        return True, "OK"

    def _validar_numero(self, numero: str) -> bool:
        if not numero:
            return True
        patron = r'^\+?[\d\s\-\(\)]{7,20}$'
        return re.match(patron, numero) is not None

    def _conn(self):
        return Conexion().open  # PyMySQL (DictCursor)

    # CRUD
    def registrar_usuario(self, nombre: str, apellido: str, numero: str,
                          email: str, password: str, rol: str = "docente") -> Dict[str, Any]:
        if not nombre or not apellido or not email or not password:
            raise ValueError("nombre, apellido, email y password son obligatorios")
        if not self._validar_email(email):
            raise ValueError("Email inválido")
        if not self._validar_numero(numero):
            raise ValueError("Número telefónico inválido")
        ok, msg = self._validar_password(password)
        if not ok:
            raise ValueError(msg)
        if rol not in ("admin", "docente", "investigador"):
            rol = "docente"

        con = None
        cur = None
        try:
            con = self._conn()
            cur = con.cursor()

            cur.execute("SELECT email, numero FROM usuario WHERE email=%s OR numero=%s LIMIT 1", (email, numero))
            dup = cur.fetchone()
            if dup:
                if dup.get("email") == email:
                    raise ValueError("El email ya está registrado")
                if numero and dup.get("numero") == numero:
                    raise ValueError("El número ya está registrado")

            cur.execute(
                "INSERT INTO usuario (nombre, apellido, numero, email, rol, password, activo) "
                "VALUES (%s,%s,%s,%s,%s,%s,1)",
                (nombre, apellido, numero, email, rol, password),
            )
            con.commit()

            nuevo_id = cur.lastrowid
            cur.execute("""SELECT id, nombre, apellido, numero, email, rol, activo, creado_en
                           FROM usuario WHERE id=%s LIMIT 1""", (nuevo_id,))
            r = cur.fetchone()
            return {
                "id_usuario": r["id"],
                "nombre":     r["nombre"],
                "apellido":   r["apellido"],
                "numero":     r["numero"],
                "email":      r["email"],
                "rol":        r["rol"],
                "activo":     bool(r["activo"]),
                "creado_en":  r["creado_en"].isoformat() if isinstance(r["creado_en"], datetime) else r["creado_en"]
            }

        except IntegrityError as ie:
            if con: con.rollback()
            if ie.args and ie.args[0] == 1062:
                msg = str(ie)
                if "email" in msg:
                    raise ValueError("El email ya está registrado")
                if "numero" in msg:
                    raise ValueError("El número ya está registrado")
                raise ValueError("Registro duplicado")
            logger.exception("IntegrityError al registrar usuario")
            raise
        except Exception:
            if con: con.rollback()
            logger.exception("Error al registrar usuario")
            raise
        finally:
            if cur: cur.close()
            if con: con.close()

    def obtener_por_email(self, email: str) -> Optional[Dict[str, Any]]:
        con = self._conn(); cur = con.cursor()
        try:
            cur.execute("""SELECT id, nombre, apellido, numero, email, rol, password, activo, creado_en
                           FROM usuario WHERE email=%s LIMIT 1""", (email,))
            return cur.fetchone() or None
        finally:
            cur.close(); con.close()

    def obtener_por_id(self, id_usuario: int) -> Optional[Dict[str, Any]]:
        con = self._conn(); cur = con.cursor()
        try:
            cur.execute("""SELECT id, nombre, apellido, numero, email, rol, activo, creado_en
                           FROM usuario WHERE id=%s LIMIT 1""", (id_usuario,))
            return cur.fetchone() or None
        finally:
            cur.close(); con.close()

    def login_usuario(self, email: str, password: str) -> Optional[Dict[str, Any]]:
        u = self.obtener_por_email(email)
        if not u or not u.get("activo"):
            return None
        if u["password"] != password:  # texto plano
            return None
        u.pop("password", None)
        return u

    def listar(self, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        con = self._conn(); cur = con.cursor()
        try:
            cur.execute("""SELECT id, nombre, apellido, numero, email, rol, activo, creado_en
                           FROM usuario ORDER BY apellido ASC LIMIT %s OFFSET %s""",
                        (int(limit), int(offset)))
            return cur.fetchall()
        finally:
            cur.close(); con.close()

    def actualizar_usuario(self, usuario_id: int, datos: dict) -> Dict[str, Any]:
        con = self._conn()
        cur = con.cursor()

        try:
            cur.execute("SELECT id, nombre, apellido, email, numero, password, rol FROM usuario WHERE id = %s", (usuario_id,))
            usuario_actual = cur.fetchone()

            if not usuario_actual:
                return None 

            nombre = datos.get('nombre', usuario_actual['nombre']) if datos.get('nombre') else usuario_actual['nombre']
            apellido = datos.get('apellido', usuario_actual['apellido']) if datos.get('apellido') else usuario_actual['apellido']
            email = datos.get('email', usuario_actual['email']) if datos.get('email') else usuario_actual['email']
            numero = datos.get('numero', usuario_actual['numero']) if datos.get('numero') else usuario_actual['numero']
            password = datos.get('password', usuario_actual['password']) if datos.get('password') else usuario_actual['password']
            rol = datos.get('rol', usuario_actual['rol']) if datos.get('rol') else usuario_actual['rol']  

            query = """
                UPDATE usuario
                SET nombre = %s, apellido = %s, email = %s, rol = %s, numero = %s, password = %s
                WHERE id = %s
            """
            cur.execute(query, (nombre, apellido, email, rol, numero, password, usuario_id))
            con.commit()

            cur.execute("SELECT id, nombre, apellido, email, numero, password, rol FROM usuario WHERE id = %s", (usuario_id,))
            usuario_actualizado = cur.fetchone()

            if not usuario_actualizado:
                return None 

            return usuario_actualizado

        except Exception as e:
            logger.exception("Error al actualizar usuario")
            return None
        finally:
            cur.close()
            con.close()

    def verificar_asistencia(self, usuario_id: int, tipo_asistencia: int = 0) -> Optional[Dict[str, Any]]:
        if not usuario_id:
            raise ValueError("El ID de usuario es obligatorio")

        con = None
        cur = None
        try:
            con = self._conn()
            cur = con.cursor()

            # Verificar si el usuario ya ha marcado asistencia hoy para el tipo específico
            cur.execute("""
                SELECT id, usuario_id, fecha_asistencia, hora_asistencia, tipo_asistencia
                FROM asistencia
                WHERE usuario_id = %s 
                AND fecha_asistencia = CURDATE()
                AND tipo_asistencia = %s
                LIMIT 1
            """, (usuario_id, tipo_asistencia))
            
            asistencia = cur.fetchone()
            
            if asistencia:
                return {
                    "id": asistencia["id"],
                    "usuario_id": asistencia["usuario_id"],
                    "fecha_asistencia": asistencia["fecha_asistencia"].isoformat() if hasattr(asistencia["fecha_asistencia"], 'isoformat') else str(asistencia["fecha_asistencia"]),
                    "hora_asistencia": str(asistencia["hora_asistencia"]) if asistencia["hora_asistencia"] else None,
                    "tipo_asistencia": asistencia["tipo_asistencia"]
                }
            
            return None

        except Exception as e:
            logger.exception("Error al verificar asistencia")
            raise
        finally:
            if cur: cur.close()
            if con: con.close()

    def obtener_historial_asistencia(
        self, 
        usuario_id: int, 
        fecha_desde: Optional[str] = None,
        fecha_hasta: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        if not usuario_id:
            raise ValueError("El ID de usuario es obligatorio")

        con = None
        cur = None
        try:
            con = self._conn()
            cur = con.cursor()
            query = """
                SELECT 
                    a.id AS asistencia_id,
                    a.usuario_id,
                    a.fecha_asistencia,
                    a.hora_asistencia,
                    a.tipo_asistencia,
                    dr.id AS detalle_id,
                    dr.label,
                    dr.confianza,
                    dr.confidence_raw,
                    dr.latitud,
                    dr.longitud,
                    dr.ruta_imagen,
                    dr.nombre_archivo,
                    dr.timestamp,
                    dr.fecha_registro,
                    u.nombre,
                    u.apellido,
                    u.email
                FROM asistencia a
                LEFT JOIN detalle_reconocimiento dr ON a.id = dr.asistencia_id
                INNER JOIN usuario u ON a.usuario_id = u.id
                WHERE a.usuario_id = %s
            """
            
            params = [usuario_id]

            # Agregar filtros de fecha si se proporcionan
            if fecha_desde:
                query += " AND a.fecha_asistencia >= %s"
                params.append(fecha_desde)
            
            if fecha_hasta:
                query += " AND a.fecha_asistencia <= %s"
                params.append(fecha_hasta)

            # Ordenar por fecha y hora descendente (más recientes primero)
            query += " ORDER BY a.fecha_asistencia DESC, a.hora_asistencia DESC"
            
            # Agregar paginación
            query += " LIMIT %s OFFSET %s"
            params.extend([int(limit), int(offset)])

            cur.execute(query, tuple(params))
            registros = cur.fetchall()

            # Procesar y formatear los resultados
            resultado = []
            for registro in registros:
                asistencia_dict = {
                    "asistencia_id": registro["asistencia_id"],
                    "usuario_id": registro["usuario_id"],
                    "nombre_completo": f"{registro['nombre']} {registro['apellido']}",
                    "email": registro["email"],
                    "fecha_asistencia": registro["fecha_asistencia"].isoformat() if hasattr(registro["fecha_asistencia"], 'isoformat') else str(registro["fecha_asistencia"]),
                    "hora_asistencia": str(registro["hora_asistencia"]) if registro["hora_asistencia"] else None,
                    "tipo_asistencia": registro["tipo_asistencia"],
                    "tipo_asistencia_texto": self._obtener_texto_tipo_asistencia(registro["tipo_asistencia"]),
                    "detalle_reconocimiento": None
                }

                # Agregar detalles de reconocimiento si existen
                if registro.get("detalle_id"):
                    asistencia_dict["detalle_reconocimiento"] = {
                        "detalle_id": registro["detalle_id"],
                        "label": registro["label"],
                        "confianza": float(registro["confianza"]) if registro["confianza"] else None,
                        "confidence_raw": float(registro["confidence_raw"]) if registro["confidence_raw"] else None,
                        "latitud": float(registro["latitud"]) if registro["latitud"] else None,
                        "longitud": float(registro["longitud"]) if registro["longitud"] else None,
                        "ruta_imagen": registro["ruta_imagen"],
                        "nombre_archivo": registro["nombre_archivo"],
                        "timestamp": registro["timestamp"],
                        "fecha_registro": registro["fecha_registro"].isoformat() if hasattr(registro["fecha_registro"], 'isoformat') else str(registro["fecha_registro"])
                    }

                resultado.append(asistencia_dict)

            return resultado

        except Exception as e:
            logger.exception("Error al obtener historial de asistencia")
            raise
        finally:
            if cur: cur.close()
            if con: con.close()

    def _obtener_texto_tipo_asistencia(self, tipo: int) -> str:
        """Convierte el código de tipo de asistencia a texto legible"""
        tipos = {
            0: "Entrada",
            1: "Salida",
            2: "Salida Pre-registrada"
        }
        return tipos.get(tipo, "Desconocido")

    def obtener_estadisticas_asistencia(self, usuario_id: int, fecha_desde: Optional[str] = None, fecha_hasta: Optional[str] = None) -> Dict[str, Any]:
        """
        Obtiene estadísticas de asistencia del usuario en un rango de fechas.
        
        Returns:
            Dict con total de días trabajados, entradas, salidas, etc.
        """
        if not usuario_id:
            raise ValueError("El ID de usuario es obligatorio")

        con = None
        cur = None
        try:
            con = self._conn()
            cur = con.cursor()

            query = """
                SELECT 
                    COUNT(DISTINCT fecha_asistencia) AS dias_trabajados,
                    COUNT(CASE WHEN tipo_asistencia = 0 THEN 1 END) AS total_entradas,
                    COUNT(CASE WHEN tipo_asistencia = 1 THEN 1 END) AS total_salidas,
                    COUNT(CASE WHEN tipo_asistencia = 2 THEN 1 END) AS total_salidas_preregistradas,
                    MIN(fecha_asistencia) AS primera_asistencia,
                    MAX(fecha_asistencia) AS ultima_asistencia
                FROM asistencia
                WHERE usuario_id = %s
            """
            
            params = [usuario_id]

            if fecha_desde:
                query += " AND fecha_asistencia >= %s"
                params.append(fecha_desde)
            
            if fecha_hasta:
                query += " AND fecha_asistencia <= %s"
                params.append(fecha_hasta)

            cur.execute(query, tuple(params))
            stats = cur.fetchone()

            return {
                "dias_trabajados": stats["dias_trabajados"] or 0,
                "total_entradas": stats["total_entradas"] or 0,
                "total_salidas": stats["total_salidas"] or 0,
                "total_salidas_preregistradas": stats["total_salidas_preregistradas"] or 0,
                "primera_asistencia": stats["primera_asistencia"].isoformat() if stats["primera_asistencia"] else None,
                "ultima_asistencia": stats["ultima_asistencia"].isoformat() if stats["ultima_asistencia"] else None
            }

        except Exception as e:
            logger.exception("Error al obtener estadísticas de asistencia")
            raise
        finally:
            if cur: cur.close()
            if con: con.close()

    
    def obtener_resumen_mensual(self, usuario_id: int) -> Dict[str, Any]:
        """
        Obtiene un resumen completo del mes actual para el dashboard.
        Incluye: asistencias, tardanzas, faltas, últimas marcaciones.
        """
        if not usuario_id:
            raise ValueError("El ID de usuario es obligatorio")

        con = None
        cur = None
        try:
            con = self._conn()
            cur = con.cursor()

            # Obtener primer y último día del mes actual
            query_rango = """
                SELECT 
                    DATE_FORMAT(CURDATE(), '%Y-%m-01') AS primer_dia,
                    LAST_DAY(CURDATE()) AS ultimo_dia
            """
            cur.execute(query_rango)
            rango = cur.fetchone()
            fecha_desde = rango["primer_dia"]
            fecha_hasta = rango["ultimo_dia"]

            # 1. Contar días trabajados (días con entrada registrada)
            cur.execute("""
                SELECT COUNT(DISTINCT fecha_asistencia) AS dias_trabajados
                FROM asistencia
                WHERE usuario_id = %s
                AND fecha_asistencia BETWEEN %s AND %s
                AND tipo_asistencia = 0
            """, (usuario_id, fecha_desde, fecha_hasta))
            dias_trabajados = cur.fetchone()["dias_trabajados"] or 0

            # 2. Contar total de entradas
            cur.execute("""
                SELECT COUNT(*) AS total_entradas
                FROM asistencia
                WHERE usuario_id = %s
                AND fecha_asistencia BETWEEN %s AND %s
                AND tipo_asistencia = 0
            """, (usuario_id, fecha_desde, fecha_hasta))
            total_entradas = cur.fetchone()["total_entradas"] or 0

            # 3. Contar total de salidas
            cur.execute("""
                SELECT COUNT(*) AS total_salidas
                FROM asistencia
                WHERE usuario_id = %s
                AND fecha_asistencia BETWEEN %s AND %s
                AND tipo_asistencia IN (1, 2)
            """, (usuario_id, fecha_desde, fecha_hasta))
            total_salidas = cur.fetchone()["total_salidas"] or 0

            # 4. Últimas 5 marcaciones
            cur.execute("""
                SELECT 
                    a.id AS asistencia_id,
                    a.fecha_asistencia,
                    a.hora_asistencia,
                    a.tipo_asistencia,
                    dr.confianza
                FROM asistencia a
                LEFT JOIN detalle_reconocimiento dr ON a.id = dr.asistencia_id
                WHERE a.usuario_id = %s
                ORDER BY a.fecha_asistencia DESC, a.hora_asistencia DESC
                LIMIT 5
            """, (usuario_id,))
            
            ultimas_marcaciones = []
            for row in cur.fetchall():
                ultimas_marcaciones.append({
                    "asistencia_id": row["asistencia_id"],
                    "fecha_asistencia": row["fecha_asistencia"].isoformat() if hasattr(row["fecha_asistencia"], 'isoformat') else str(row["fecha_asistencia"]),
                    "hora_asistencia": str(row["hora_asistencia"]) if row["hora_asistencia"] else None,
                    "tipo_asistencia": row["tipo_asistencia"],
                    "tipo_texto": self._obtener_texto_tipo_asistencia(row["tipo_asistencia"]),
                    "confianza": float(row["confianza"]) if row["confianza"] else None
                })

            # 5. Calcular días hábiles del mes (aproximado: lunes a viernes)
            cur.execute("""
                SELECT COUNT(*) AS dias_habiles
                FROM (
                    SELECT DATE_ADD(%s, INTERVAL n DAY) AS fecha
                    FROM (
                        SELECT a.N + b.N * 10 AS n
                        FROM (SELECT 0 AS N UNION SELECT 1 UNION SELECT 2 UNION SELECT 3 UNION SELECT 4 
                            UNION SELECT 5 UNION SELECT 6 UNION SELECT 7 UNION SELECT 8 UNION SELECT 9) a
                        CROSS JOIN (SELECT 0 AS N UNION SELECT 1 UNION SELECT 2 UNION SELECT 3) b
                    ) numbers
                    WHERE DATE_ADD(%s, INTERVAL n DAY) BETWEEN %s AND %s
                ) dates
                WHERE DAYOFWEEK(fecha) BETWEEN 2 AND 6
            """, (fecha_desde, fecha_desde, fecha_desde, fecha_hasta))
            dias_habiles = cur.fetchone()["dias_habiles"] or 0

            # Calcular faltas (días hábiles - días trabajados)
            faltas = max(0, dias_habiles - dias_trabajados)

            # 6. Calcular tardanzas (asumiendo que entrada antes de 08:30 es puntual)
            cur.execute("""
                SELECT COUNT(*) AS tardanzas
                FROM asistencia
                WHERE usuario_id = %s
                AND fecha_asistencia BETWEEN %s AND %s
                AND tipo_asistencia = 0
                AND hora_asistencia > '08:30:00'
            """, (usuario_id, fecha_desde, fecha_hasta))
            tardanzas = cur.fetchone()["tardanzas"] or 0

            return {
                "periodo": {
                    "fecha_desde": fecha_desde.isoformat() if hasattr(fecha_desde, 'isoformat') else str(fecha_desde),
                    "fecha_hasta": fecha_hasta.isoformat() if hasattr(fecha_hasta, 'isoformat') else str(fecha_hasta),
                    "mes_nombre": self._obtener_nombre_mes(fecha_desde)
                },
                "metricas": {
                    "dias_trabajados": dias_trabajados,
                    "dias_habiles": dias_habiles,
                    "faltas": faltas,
                    "tardanzas": tardanzas,
                    "total_entradas": total_entradas,
                    "total_salidas": total_salidas,
                    "porcentaje_asistencia": round((dias_trabajados / dias_habiles * 100) if dias_habiles > 0 else 0, 1)
                },
                "ultimas_marcaciones": ultimas_marcaciones
            }

        except Exception as e:
            logger.exception("Error al obtener resumen mensual")
            raise
        finally:
            if cur: cur.close()
            if con: con.close()

    def _obtener_nombre_mes(self, fecha) -> str:
        """Convierte una fecha al nombre del mes en español"""
        meses = {
            1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril",
            5: "Mayo", 6: "Junio", 7: "Julio", 8: "Agosto",
            9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre"
        }
        if hasattr(fecha, 'month'):
            return meses.get(fecha.month, "Desconocido")
        return "Desconocido"