CREATE DATABASE IF NOT EXISTS municipalidad
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE municipalidad;

CREATE TABLE IF NOT EXISTS usuario (
  id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  nombre          VARCHAR(150) NOT NULL,
  apellido        VARCHAR(150) NOT NULL,
  numero          VARCHAR(20) UNIQUE,
  email           VARCHAR(190) UNIQUE,
  rol             ENUM('admin','jefe de área','secretario'),
  password        VARCHAR(255),
  activo          TINYINT(1) NOT NULL DEFAULT 1,
  creado_en       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS asistencia (
  id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,   
  usuario_id      BIGINT UNSIGNED NOT NULL,                     
  fecha_asistencia DATE NOT NULL,                               
  hora_asistencia  TIME,
  tipo_asistencia INT DEFAULT 0 COMMENT '0=Entrada, 1=Salida, 2=Salida Pre-registrada',                                       
  FOREIGN KEY (usuario_id) REFERENCES usuario(id) ON DELETE CASCADE,   
  INDEX (fecha_asistencia) 
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS detalle_reconocimiento (
  id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  asistencia_id       BIGINT UNSIGNED NOT NULL,
  label               INT NOT NULL COMMENT 'ID del label del modelo LBPH',
  confianza           DECIMAL(5,2) NOT NULL COMMENT 'Confianza normalizada (0-100)',
  confidence_raw      DECIMAL(10,2) NOT NULL COMMENT 'Confidence raw del modelo LBPH',
  latitud             DECIMAL(10,8) DEFAULT NULL COMMENT 'Latitud GPS',
  longitud            DECIMAL(11,8) DEFAULT NULL COMMENT 'Longitud GPS',
  ruta_imagen         VARCHAR(255) NOT NULL COMMENT 'Ruta del archivo de imagen',
  nombre_archivo      VARCHAR(255) NOT NULL COMMENT 'Nombre del archivo',
  timestamp           BIGINT NOT NULL COMMENT 'Timestamp en milisegundos',
  fecha_registro      DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (asistencia_id) REFERENCES asistencia(id) ON DELETE CASCADE,
  
  INDEX idx_asistencia (asistencia_id),
  INDEX idx_fecha (fecha_registro),
  INDEX idx_gps (latitud, longitud)
  
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;