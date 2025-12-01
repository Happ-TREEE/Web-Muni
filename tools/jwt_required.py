from functools import wraps
from flask import request, jsonify, g
from tools.jwt_utils import verificar_token

def jwt_token_requerido(f):
    @wraps(f)
    def envoltura(*args, **kwargs):
        token = None
        
        # Verificar si el encabezado de autorización está presente
        if not request.headers.get("Authorization"):
            return jsonify({'status': False, 'data': None, 'message': 'Cabecera no válida'}), 401

        # Extraer el token del encabezado (eliminar 'Bearer ')
        token = request.headers.get("Authorization").split('Bearer ')[1]  # Obtener el token
        if not token:
            return jsonify({'message': 'Token requerido'}), 401

        payload = verificar_token(token)
        
        # Si el token no es válido o ha expirado
        if not payload:
            return jsonify({'message': 'Token inválido o expirado'}), 401

        # Guardar el payload en g.user para acceso en la solicitud
        g.user = payload

        return f(*args, **kwargs)

    return envoltura
